"""고정 실행 틀에 D-036 추천과 D-037 계획 승인을 연결한다."""
import argparse
import json
from itertools import zip_longest
from pathlib import Path

from harness.core.query import QueryError, load_query
from harness.core.scaffold import _collect_schedule, _research_run_workflow, scaffold_workflows as base_scaffold
from harness.core.spec import SpecError, load
from harness.demo_model.baseline import MODEL_NAME
from harness.model_runner import ModelRunError, load_model_config
from harness.recommend.papers import resolve_search_plan

EXTRA = ("없음", "누락 자료 설명", "추가 준비 사항 설명")
FOCUS = ("전체 비교", "표본과 변수", "라벨과 지표", "해석 한계")
RUN = Path(".github/workflows/research-run.yml")


def _replace_once(text: str, before: str, after: str) -> str:
    if text.count(before) != 1:
        raise ValueError("기본 실행 틀이 변경되어 D-037을 연결할 수 없습니다.")
    return text.replace(before, after)


def _label_results(text: str) -> str:
    for marker, path in (
        ("          printf '\\nCloses", '"$RUNNER_TEMP/pr.md"'),
        ('      - name: 비공개 결과 아티팩트 업로드', '"$RUNNER_TEMP/research-report-${ISSUE_NUM}/report.md"'),
    ):
        text = _replace_once(text, marker, f"          python -m harness.recommend.result_review label {path}\n" + marker)
    return text


def _guard_run(text: str) -> str:
    text = _label_results(text)
    text = _replace_once(text, "  run:\n    needs: resolve", """  run:
    outputs:
      pr_number: ${{ steps.report.outputs.pr_number }}
      result_sha: ${{ steps.report.outputs.result_sha }}
    needs: resolve""")
    marker = '          gh issue comment "$ISSUE_NUM" --body-file "$RUNNER_TEMP/comment.md"'
    text = _replace_once(text, marker, """          echo "pr_number=$PR_NUM" >> "$GITHUB_OUTPUT"
          echo "result_sha=$(git rev-parse HEAD)" >> "$GITHUB_OUTPUT"
          PR_NUM="$PR_NUM" python -m harness.recommend.result_review label "$RUNNER_TEMP/comment.md"
""" + marker)
    text += Path(__file__).with_name("result-review.yml.in").read_text(encoding="utf-8")
    marker = '          echo "issue_num=$NUM" >> "$GITHUB_OUTPUT"'
    text = _replace_once(text, marker, """          test "$GITHUB_REF" = refs/heads/main
          echo "PLAN_ISSUE=$NUM" >> "$GITHUB_ENV"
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
          probe = json.loads((base / "probing.json").read_text(encoding="utf-8"))
          history, _ = select(plan["reference_paper"], probe["answer"]["url"])
          write_placeholder(base, rec_root=history.parent)""")


def standard_run(config: dict) -> str:
    return _guard_run(_research_run_workflow(config))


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
        if preset not in PRESETS or cfg.get("comparison_preset", preset) != preset:
            raise ValueError("research/config.json: 데모 비교 기준과 조회 이름이 다릅니다.")
        _, column, values = PRESETS[preset]
        comp = cfg.get("comparison") or {}
        if (comp.get("column") != column or comp.get("values") != list(values)
                or (target != "none" and (target != "github-actions-cpu" or model != MODEL_NAME))):
            raise ValueError("research/config.json: 데모 비교 열·그룹 또는 모델을 확인하세요.")
        for file, content in [(root / f"research/queries/{query}.sql", _query(preset)),
                              (script, _model_script(preset) if target != "none" else None)]:
            if content is not None and file.read_text(encoding="utf-8") != content:
                raise ValueError(f"{file.relative_to(root).as_posix()}: 승인한 데모 프리셋과 다릅니다. 표준본을 확인하세요.")
    elif target != "none" and (root / "research/model/model.json").is_file():
        external = load_model_config(root / "research/model/model.json", load(root / "data/data-source.json"))
        if external["name"] != model:
            raise ValueError("research/config.json: 고정 모델명과 research/model/model.json이 다릅니다.")


def scaffold_workflows(config_path: str | Path, *, root: str | Path = ".") -> list[str]:
    config = json.loads(Path(config_path).read_text(encoding="utf-8"))
    resolve_search_plan(config)
    template = Path(__file__).with_name("research-collect.yml.in").read_text(encoding="utf-8")
    created = base_scaffold(config_path, root=root)
    workflow = Path(root) / ".github/workflows/research-collect.yml"
    workflow.write_text(template.replace("__SCHEDULE__", _collect_schedule(config)), encoding="utf-8")
    workflow.with_name("research-plan.yml").write_text(
        Path(__file__).with_name("research-plan.yml.in").read_text(encoding="utf-8"), encoding="utf-8")
    (Path(root) / RUN).write_text(standard_run(config), encoding="utf-8")
    report = workflow.with_name("research-report.yml")
    report.write_text(_label_results(report.read_text(encoding="utf-8")), encoding="utf-8")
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
                        "공개 논문 딥리서치와 승인 범위의 연구 계획 검토는 따로 진행됩니다. 환자나 기관 정보는 넣지 마세요.")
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
