"""고정 실행 틀에 D-036 추천과 D-037 계획 승인을 연결한다."""
import argparse
import json
import shlex
from itertools import zip_longest
from pathlib import Path
from textwrap import indent

from harness.core.query import QueryError, load_query
from harness.core.scaffold import _collect_schedule, _research_run_workflow, scaffold_workflows as base_scaffold
from harness.core.spec import SpecError, load
from harness.demo_model.baseline import MODEL_NAME
from harness.demo_model import densenet
from harness.foundry import require_executable
from harness.model_runner import ModelRunError, load_model_config
from harness.recommend.papers import resolve_search_plan
from harness.recommend.gate_guidance import GUIDANCE

EXTRA = ("없음", "누락 자료 설명", "추가 준비 사항 설명")
FOCUS = ("전체 비교", "표본과 변수", "라벨과 지표", "해석 한계")
RUN = Path(".github/workflows/research-run.yml")


def _replace_once(text: str, before: str, after: str) -> str:
    if text.count(before) != 1:
        raise ValueError("기본 실행 틀이 변경되어 D-037을 연결할 수 없습니다.")
    return text.replace(before, after)


def _label_results(text: str) -> str:
    text = _replace_once(text, 'python -m harness.core bundle "research/analysis/${ISSUE_NUM}" --out "$RUNNER_TEMP/research-report-${ISSUE_NUM}"',
                         "python -m harness.recommend.result_gate bundle")
    marker = "          python -m harness.core pr-body result"
    text = _replace_once(text, marker, "          python -m harness.recommend.result_review check-public\n" + marker)
    marker = "          printf '\\nCloses"
    text = _replace_once(text, marker, '          python -m harness.recommend.result_review label "$RUNNER_TEMP/pr.md"\n' + marker)
    text = _replace_once(text, '            --artifact-name "research-report-${ISSUE_NUM}" \\\n', "")
    # Keep the core bundle checks, not the pre-approval download.
    start = text.index("      - name: 비공개 결과 아티팩트 업로드")
    end = text.index("      - name:", start + 1)
    return text[:start] + text[end:]


def _report_workflow(text: str) -> str:
    text = _label_results(text)
    text = _replace_once(text, "on:\n", "on:\n  pull_request:\n    types: [closed]\n    branches: [main]\n")
    text = _replace_once(text, "  rebuild:\n", "  rebuild:\n    if: github.event_name == 'workflow_dispatch'\n")
    notice = next(line for line in text.splitlines() if "새 대시보드:" in line)
    text = _replace_once(text, notice, '            echo "논문 해설 [0]~[6]을 결과 PR #$PR_NUM 에 반영했습니다. '
                         '결과와 근거를 검토하세요. 최종 파일은 사람의 반영 후 제공합니다." > "$RUNNER_TEMP/comment.md"')
    return text + "\n" + Path(__file__).with_name("final-result.yml.in").read_text(encoding="utf-8")


def _guard_run(text: str) -> str:
    text = _label_results(text)
    text = _replace_once(text, "name: Research run\n",
                         """name: Research run
run-name: >-
  ${{ inputs.review_pr != '' && format('Research review #{0} PR #{1}', inputs.issue_number, inputs.review_pr) ||
      format('Research run #{0}', inputs.issue_number || github.sha) }}
""")
    text = _replace_once(text, "      issue_number:\n", """      review_pr:
        description: "독립 AI 검토만 재시도할 결과 PR 번호 (비우면 본 분석 실행)"
        required: false
        type: string
      issue_number:
""")
    text = _replace_once(text, "      issue_num: ${{ steps.num.outputs.issue_num }}",
                         "      issue_num: ${{ steps.num.outputs.issue_num }}\n"
                         "      approved_inputs: ${{ steps.num.outputs.approved_inputs }}")
    text = _replace_once(text, '          texts = "\\n".join(p.read_text(encoding="utf-8") for p in sorted(base.glob("*.json")))',
                         "          from harness.recommend.result_gate import privacy_scan\n"
                         "          texts = privacy_scan(base)")
    text = _replace_once(text, "      ISSUE_NUM: ${{ needs.resolve.outputs.issue_num }}",
                         "      ISSUE_NUM: ${{ needs.resolve.outputs.issue_num }}\n"
                         "      APPROVED_INPUTS: ${{ needs.resolve.outputs.approved_inputs }}")
    text = _replace_once(text, '            --pages "$PAGES"', '            --pages "$PAGES"\n'
                         '          python -m harness.recommend.result_gate start')
    text = _replace_once(text, "          python -m harness.recommend.result_review check-public",
                         """          python -m harness.recommend.result_review check-public
          python -m harness.recommend.result_gate publish
          echo 'PUBLISHING=true' >> "$GITHUB_ENV" """.rstrip())
    marker = "      - name: STEP 06 비공개 오프라인"
    preflight = Path(__file__).with_name("result-preflight.yml.in").read_text(encoding="utf-8")
    text = _replace_once(text, marker, preflight.rstrip() + "\n" + marker)
    start = text.index("          if [ -f .github/workflows/research-deep-dive.lock.yml ]; then")
    end = text.index("      - name: 실패 안내 댓글", start)
    text = text[:start] + text[end:]
    start = text.index('          git switch -c "$BRANCH"')
    end = text.index('          PR_URL="$(gh pr create', start)
    text = (text[:start] + """          REMOTE="$(git ls-remote --heads origin "refs/heads/$BRANCH")"
          if [ -n "$REMOTE" ]; then
            git fetch --no-tags origin "refs/heads/$BRANCH"
            python -m harness.recommend.result_gate branch
            git branch "$BRANCH" FETCH_HEAD
          else
""" + indent(text[start:end], "  ") + "          fi\n" + text[end:])
    start = text.index('          PR_URL="$(gh pr create')
    end = text.index('          PR_NUM="${PR_URL##*/}"', start)
    text = text[:start] + """          export RESULT_SHA="$(git rev-parse "refs/heads/$BRANCH")"
          python -m harness.recommend.result_preflight assemble
          python -m harness.recommend.result_gate publish
          if ! """ + text[start:end].strip() + """ || [ -z "$PR_URL" ]; then
            PR_URL="$(gh pr list --base main --head "$BRANCH" --state open --json url,headRefOid,isCrossRepository,author \\
              --jq '[.[] | select(.isCrossRepository == false and (.author.login == "app/github-actions" or .author.login == "github-actions[bot]") and .headRefOid == "'"$RESULT_SHA"'")] | if length == 1 then .[0].url else empty end')"
            if [ -z "$PR_URL" ]; then
              echo "::error::결과 PR 생성 여부를 확인하지 못했습니다. $BRANCH 의 기존 PR과 Settings → Actions → General → Allow GitHub Actions to create and approve pull requests 정책을 확인하세요."
              exit 1
            fi
          fi
""" + text[end:]
    text = _replace_once(text, '          git add "research/analysis/${ISSUE_NUM}"',
                         '          git add "research/analysis/${ISSUE_NUM}/"{analysis,execution-result,verification,paper-dive}.json')
    text = _replace_once(text, "STEP 06 비공개 오프라인", "STEP 06 오프라인")
    upload_failure = next(line for line in text.splitlines() if "steps.upload.outcome" in line)
    text = _replace_once(text, upload_failure + "\n", "")
    text = _replace_once(text, "  resolve:\n    runs-on:", """  resolve:
    if: inputs.review_pr == ''
    permissions:
      contents: read
      issues: write
      pull-requests: read
      pages: read
    runs-on:""")
    text = _replace_once(text, "  run:\n    needs: resolve", """  run:
    outputs:
      pr_number: ${{ steps.report.outputs.pr_number }}
      result_sha: ${{ steps.report.outputs.result_sha }}
    needs: resolve""")
    marker = '          PR_NUM="${PR_URL##*/}"'
    text = _replace_once(text, marker, marker + '\n          gh workflow run research-atlas.yml --ref main || '
                         'echo "::warning::결과 PR 생성 직후 Atlas 갱신 요청 실패. 실행 종료 시 다시 갱신합니다."\n'
                         '          PR_NUM="$PR_NUM" python -m harness.recommend.result_preflight attach')
    marker = '          gh issue comment "$ISSUE_NUM" --body-file "$RUNNER_TEMP/comment.md"'
    text = _replace_once(text, marker, """          echo "pr_number=$PR_NUM" >> "$GITHUB_OUTPUT"
          echo "result_sha=$(git rev-parse "refs/heads/$BRANCH")" >> "$GITHUB_OUTPUT"
          PR_NUM="$PR_NUM" python -m harness.recommend.result_review label "$RUNNER_TEMP/comment.md"
""" + marker)
    text += Path(__file__).with_name("result-review.yml.in").read_text(encoding="utf-8")
    marker = '          echo "issue_num=$NUM" >> "$GITHUB_OUTPUT"'
    text = _replace_once(text, marker, """          test "$GITHUB_REF" = refs/heads/main
          echo "PLAN_ISSUE=$NUM" >> "$GITHUB_ENV"
          python -m harness.recommend.run_followup policy
          pip install -q -r requirements.txt
          gh api "repos/$GITHUB_REPOSITORY/issues/$NUM" > "$RUNNER_TEMP/issue.json"
          python -m harness.recommend.probing verify "$NUM"
""" + marker)
    text = _replace_once(text, "          INPUT_NUM:", "          GH_TOKEN: ${{ github.token }}\n          INPUT_NUM:")
    text = _replace_once(text, "failure() && github.event_name == 'workflow_dispatch'",
                         "failure() && env.PLAN_ISSUE != ''")
    text = _replace_once(text, "FAIL_ISSUE: ${{ inputs.issue_number }}", "FAIL_ISSUE: ${{ env.PLAN_ISSUE }}")
    text = _replace_once(text, "    needs: resolve", """    needs: resolve
    concurrency:
      group: research-run-${{ needs.resolve.outputs.issue_num }}
      cancel-in-progress: false""")
    return _replace_once(text, "          write_placeholder(base)", """          from harness.recommend.probing import select
          from harness.recommend.result_gate import fail
          from harness.recommend.result_review import plan_url
          try:
              history, _ = select(plan["reference_paper"], plan_url(base, plan))
              write_placeholder(base, rec_root=history.parent)
          except (ValueError, KeyError, TypeError, FileNotFoundError):
              fail("PAPER: 공개 논문 근거 확인 실패")""")


def standard_run(config: dict) -> str:
    require_executable(config.get("fixed_model", {}))
    text = _guard_run(_research_run_workflow(config))
    if config.get("fixed_model", {}).get("name") == densenet.NAME:
        if config["fixed_model"]["target"] != "github-actions-cpu" or not config.get("query_name", "").startswith("demo_cohort_by_"):
            raise ValueError("DenseNet121은 제공 DB와 Actions CPU 전용입니다.")
        runner = next(line for line in text.splitlines() if "runs-on:" in line and "MEDICAL_DATA_RUNNER" in line)
        text = _replace_once(text, runner, "    runs-on: ubuntu-latest")
        marker = "      - name: 안전 바닥 데이터 연결 (fetch-data)"
        text = _replace_once(text, marker, """      - uses: actions/setup-python@v5
        with:
          python-version: "3.12"
      - name: DenseNet121 CPU 환경과 공개 가중치 확인
        id: dense_setup
        run: |
          python -m pip install -q -r requirements.txt -r requirements-densenet.txt
          python -m harness.demo_model.densenet download
""" + marker)
        marker = '          elif [ "${{ steps.fetch_retry.outcome }}"'
        text = _replace_once(text, marker, """          elif [ "${{ steps.dense_setup.outcome }}" = failure ]; then STAGE="DenseNet121 CPU 환경 또는 가중치 준비"
""" + marker)
        text = _replace_once(text, 'STAGE="고정 모델 실행"', 'STAGE="DenseNet121 영상 추론"')
        marker = "          verif = {"
        text = _replace_once(text, marker, """          from harness.demo_model.densenet import verify_dense
          from harness.recommend.probing import check
          try:
              execution = json.loads((base / "execution-result.json").read_text(encoding="utf-8"))
              check(execution, "execution-result")
          except ValueError:
              fail("SCHEMA: execution-result.json")
          try:
              verify_dense(plan, analysis, execution)
          except (ValueError, KeyError, TypeError, IndexError):
              fail("MODEL: DenseNet121")
          checks.append({"id": "v-dense", "category": "numeric_match", "passed": True,
                         "detail": "승인 가중치 정보, 그룹별 영상 수와 18개 소견 평균 점수 형식 확인"})
""" + marker)
    return _result_jobs(text, config.get("query_name", "").startswith("demo_cohort_by_"))


def _result_jobs(text: str, demo: bool) -> str:
    end = '          PY\n      - name: 공개 논문과 승인 집계의 검토 입력 분리'
    text = _replace_once(text, end, """          if not verif["passed"]:
              if id_hits:
                  fail("PRIVACY: verification.json")
              if not scope_ok:
                  fail("SCOPE: verification.json")
              fail("CHECK: verification.json")
""" + end)
    cases = "\n".join(f"  {key}) REASON={shlex.quote(reason)}; ACTION={shlex.quote(action)} ;;"
                      for key, (reason, action) in GUIDANCE.items())
    script = Path(__file__).with_name("result-failure.sh").read_text(encoding="utf-8").strip()
    failure = indent(_replace_once(script, "  # GATE_GUIDANCE", cases), "          ")
    prefix, review = text.split("\n  result_review:\n")
    resolve, run = prefix.split("\n  run:\n")
    hint = '          if [ "$KIND" = "transient" ]; then'
    resolve = resolve[:resolve.index(hint)] + failure
    run = run[:run.index(hint)]
    run += '          ANALYZED="${{ steps.model.outcome == \'success\' }}"\n' + failure
    text = resolve + "\n\n  run:\n" + run
    if demo:
        text = _replace_once(text, "    outputs:\n      pr_number:", """    outputs:
      payload: ${{ steps.retain.outputs.payload }}
      digest: ${{ steps.retain.outputs.digest }}
      pr_number:""")
        start = text.index("      - name: STEP 04b")
        end = text.index("      - name: 실패 안내 댓글", start)
        tail = text[start:end]
        private = tail.replace("        id: ", "        if: github.event.repository.private == true\n        id: ")
        retain = """      - name: 같은 실행의 공개 가능 데모 집계만 보존
        id: retain
        if: github.event.repository.private == false
        env:
          GH_TOKEN: ${{ github.token }}
        run: python -m harness.recommend.result_gate save
"""
        text = text[:start] + retain + private + text[end:]
        text = _replace_once(text, '          ANALYZED=', """          if [ "${{ steps.retain.outcome }}" = failure ]; then STAGE="데모 집계 보존 전 검증"; fi
          ANALYZED=""")
        text += "\n\n" + Path(__file__).with_name("publish-result.yml.in").read_text(encoding="utf-8").rstrip() + "\n"
        text += tail + """      - name: 결과 검증 또는 게시 중단 안내
        if: failure() && env.ISSUE_NUM != ''
        env:
          GH_TOKEN: ${{ github.token }}
          FAIL_ISSUE: ${{ env.ISSUE_NUM }}
          ANALYZED: 'true'
          RECOVERABLE: ${{ steps.restore.outcome == 'success' }}
        run: |
          RUN_URL="$GITHUB_SERVER_URL/$GITHUB_REPOSITORY/actions/runs/$GITHUB_RUN_ID"
          STAGE="승인 버전 및 보존 집계 확인"
          if [ "${{ steps.checks.outcome }}" = failure ]; then STAGE="논문 정보와 자동 검사"; fi
          if [ "${{ steps.bundle.outcome }}" = failure ]; then STAGE="보고서 묶음 검증"; fi
          if [ "${{ steps.report.outcome }}" = failure ]; then STAGE="공개 근거 확인 및 결과 PR 게시"; fi
""" + failure
        review = review.replace("needs: [resolve, run]", "needs: [resolve, run, publish]")
        for field in ("pr_number", "result_sha"):
            review = review.replace(f"needs.run.outputs.{field}", f"(needs.publish.outputs.{field} || needs.run.outputs.{field})")
    return text + "\n\n  result_review:\n" + review


def check_run(config: dict, root: Path = Path(".")) -> None:
    path = root / RUN
    fix = ("승인된 설정을 유지하고 python -m harness.recommend.scaffold research/config.json --root <빈_임시폴더> "
           "명령으로 표준본을 생성해 다른 부분만 복원하세요. 별도 단계는 직접 추가하지 마세요.")
    if not path.is_file():
        raise ValueError(f"{RUN.as_posix()} 누락. {fix}")
    expected = standard_run(config).splitlines(keepends=True)
    actual = path.read_text(encoding="utf-8").splitlines(keepends=True)
    for number, (left, right) in enumerate(zip_longest(expected, actual), 1):
        if left != right:
            raise ValueError(f"{RUN.as_posix()}:{number} 고정 실행 틀과 현재 연구 설정이 다릅니다. {fix}")


def check_build(root: Path) -> None:
    config = root / "research/config.json"
    if not config.is_file():
        raise ValueError("research/config.json 누락: 승인된 설정을 복원하세요.")
    cfg = json.loads(config.read_text(encoding="utf-8"))
    resolve_search_plan(cfg)
    check_run(cfg, root)
    fixed = cfg.get("fixed_model") or {}
    model, target = fixed.get("name"), fixed.get("target")
    query = cfg.get("query_name")
    if (not model or target not in ("none", "github-actions-cpu", "azure-ai-foundry")
            or (model == "none") != (target == "none") or not query):
        raise ValueError("research/config.json: 승인 조회 이름과 고정 모델·실행 환경을 확인하세요.")
    load_query(query, root / "research/queries")
    script = root / "research/scripts/prepare_model_input.sh"
    if target != "none" and (not script.is_file() or not script.stat().st_size):
        raise ValueError("research/scripts/prepare_model_input.sh 누락: 승인된 모델 연결을 복원하세요.")
    if query.startswith("demo_cohort_by_"):
        from harness.demo_model.prepare_build import PRESETS, _model_script, _query

        preset = query.removeprefix("demo_cohort_by_")
        if model == densenet.NAME:
            densenet.check_inputs(root)
        if preset not in PRESETS or cfg.get("comparison_preset", preset) != preset:
            raise ValueError("research/config.json: 데모 비교 기준과 조회 이름이 다릅니다.")
        _, column, values = PRESETS[preset]
        comp = cfg.get("comparison") or {}
        if (comp.get("column") != column or comp.get("values") != list(values)
                or (target != "none" and (target != "github-actions-cpu" or model not in (MODEL_NAME, densenet.NAME)))):
            raise ValueError("research/config.json: 데모 비교 열·그룹 또는 모델을 확인하세요.")
        for file, content in [(root / f"research/queries/{query}.sql", _query(preset)),
                              (script, _model_script(preset, model) if target != "none" else None)]:
            if content is not None and file.read_text(encoding="utf-8") != content:
                raise ValueError(f"{file.relative_to(root).as_posix()}: 승인한 데모 프리셋과 다릅니다. 표준본을 확인하세요.")
    elif target != "none" and (root / "research/model/model.json").is_file():
        external = load_model_config(root / "research/model/model.json", load(root / "data/data-source.json"))
        if external["name"] != model:
            raise ValueError("research/config.json: 고정 모델명과 research/model/model.json이 다릅니다.")


def scaffold_workflows(config_path: str | Path, *, root: str | Path = ".") -> list[str]:
    config = json.loads(Path(config_path).read_text(encoding="utf-8"))
    require_executable(config.get("fixed_model", {}))
    resolve_search_plan(config)
    template = Path(__file__).with_name("research-collect.yml.in").read_text(encoding="utf-8")
    created = base_scaffold(config_path, root=root)
    workflow = Path(root) / ".github/workflows/research-collect.yml"
    for name in ("research-atlas.yml", "research-atlas-pr.yml"):
        workflow.with_name(name).write_bytes(Path(__file__).with_name(name + ".in").read_bytes())
        created.append(f".github/workflows/{name}")
    workflow.write_text(template.replace("__SCHEDULE__", _collect_schedule(config)), encoding="utf-8")
    plan = Path(__file__).with_name("research-plan.yml.in").read_text(encoding="utf-8")
    wait = Path(__file__).with_name("wait-child.sh").read_text(encoding="utf-8").strip()
    workflow.with_name("research-plan.yml").write_text(
        plan.replace("          __WAIT_CHILD__", indent(wait, "          ")), encoding="utf-8")
    (Path(root) / RUN).write_text(standard_run(config), encoding="utf-8")
    report = workflow.with_name("research-report.yml")
    report.write_text(_report_workflow(report.read_text(encoding="utf-8")), encoding="utf-8")
    form = Path(root) / ".github/ISSUE_TEMPLATE/paper-analysis.yml"
    text = form.read_text(encoding="utf-8").replace(
        "후보 논문 PR 표의 첫 번째 열(`openalex:...` 또는 `arxiv:...`)을 그대로 붙여 넣으세요.",
        "후보 PR에 표시된 ID(예시 openalex:W123, pubmed:123, arxiv:2501.12345)를 확인하세요.",
    ).replace("후보 논문 PR 표에서", "후보 PR에서")
    question = config.get("research_question") or "우리 데이터와 선택한 논문의 비교 관점을 적어 주세요."
    text = _replace_once(text, f'      value: "{question}"\n    validations:\n      required: true',
                         f'      placeholder: {json.dumps(question, ensure_ascii=False)}\n    validations:\n      required: false')
    options = ""
    for key, label, values in (("perspective", "확인 관점", FOCUS), ("extra_request", "추가 요청", EXTRA)):
        options += f"""  - type: dropdown
    id: {key}
    attributes:
      label: {label}
      options: {json.dumps(values, ensure_ascii=False)}
      default: 0
"""
    text = _replace_once(text, "  - type: textarea", options + "  - type: textarea")
    text = text.replace("이슈를 등록하면 `Research plan`이 자동으로 연구 계획 PR(GATE 2)을 열고 이 이슈에 링크 댓글을 달아 드립니다.",
                        "‘이 논문을 우리 데이터로 분석해줘’라는 요청은 이 양식을 제출하면 됩니다. "
                        "사전 조사 의견은 계획 PR 본문에 표시합니다. 사람이 계획을 반영한 뒤에만 딥리서치와 분석을 진행합니다. 환자나 기관 정보는 넣지 마세요.")
    text = text.replace("      label: 집중해서 비교할 임상 질문과 범위",
                        "      label: 집중해서 비교할 임상 질문과 범위\n"
                        "      description: 선택 사항입니다. 비워도 됩니다. 관심사는 참고만 하며 실제 분석은 구축 때 승인한 조건으로만 제안합니다.")
    form.write_text(text, encoding="utf-8")
    check_run(config, Path(root))
    return created


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("config")
    parser.add_argument("--root", default=".")
    parser.add_argument("--check", action="store_true", help="파일을 고치지 않고 조립 결과를 검사합니다.")
    args = parser.parse_args()
    try:
        if args.check:
            if Path(args.config).resolve() != (Path(args.root) / "research/config.json").resolve():
                parser.error("--check는 해당 저장소의 research/config.json만 검사합니다.")
            check_build(Path(args.root))
            print("OK 승인 설정과 표준 실행 틀 일치")
        else:
            print(*scaffold_workflows(args.config, root=args.root), sep="\n")
    except (OSError, ValueError, QueryError, ModelRunError, SpecError) as error:
        parser.exit(1, f"Build 실패: {error}\n")
