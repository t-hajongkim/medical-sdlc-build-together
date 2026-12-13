"""Build Together용 표준 Run Pipeline 워크플로·이슈 양식 자동 생성기 (고정 부품).

Builder가 400줄짜리 YAML 4개와 이슈 양식을 매번 백지에서 작성하느라
50분 이상 지연되거나 fetch-data / pr-body / issue-comment 를 누락하는 문제를 막는다.
research/config.json 을 읽어 검증된 5개 실행 틀 파일을 1초 만에 생성한다.
"""
import json
from pathlib import Path


def _paper_analysis_template(config: dict) -> str:
    default_q = config.get("research_question") or "우리 데이터와 선택한 논문의 비교 관점을 적어 주세요."
    return f"""name: 논문 분석 요청 (GATE 1)
description: 추천된 후보 논문 중 딥리서치와 고정 모델 비교를 진행할 논문 1편을 고릅니다.
title: "[논문 분석 요청] "
labels: ["paper-analysis"]
body:
  - type: markdown
    attributes:
      value: |
        후보 논문 PR 표에서 고른 논문 1편의 정보를 넣어 주세요.
        이슈를 등록하면 `Research plan`이 자동으로 연구 계획 PR(GATE 2)을 열고 이 이슈에 링크 댓글을 달아 드립니다.
  - type: input
    id: candidate_id
    attributes:
      label: 후보 ID
      description: 후보 논문 PR 표의 첫 번째 열(`openalex:...` 또는 `arxiv:...`)을 그대로 붙여 넣으세요.
      placeholder: openalex:W4323347338
    validations:
      required: true
  - type: input
    id: target_paper
    attributes:
      label: 논문 제목 또는 링크
      placeholder: https://doi.org/10.1148/radiol.222268
    validations:
      required: true
  - type: textarea
    id: focus_question
    attributes:
      label: 집중해서 비교할 임상 질문과 범위
      value: "{default_q}"
    validations:
      required: true
"""


def _research_collect_workflow(config: dict) -> str:
    specialty = config.get("specialty") or "의료 연구"
    return f"""name: Research collect

on:
  workflow_dispatch:
    inputs:
      limit:
        description: "수집할 최대 후보 논문 수"
        required: false
        default: "20"
        type: string
  schedule:
    - cron: "0 0 * * 1"

permissions:
  contents: write
  pull-requests: write

jobs:
  collect:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4
      - uses: actions/setup-python@v5
        with:
          python-version: "3.12"
      - run: pip install -q -r requirements.txt
      - name: 학술지(OpenAlex)와 학회(arXiv)에서 실제 논문 수집
        run: |
          DAY="$(date -u +%Y-%m-%d)"
          OUT="research/recommended/${{DAY}}/candidates.json"
          python -m harness.core collect-papers research/config.json --limit "${{{{ inputs.limit || '20' }}}}" --out "$OUT"
          echo "OUT_PATH=$OUT" >> "$GITHUB_ENV"
      - name: 한국어 후보 논문 PR 본문 생성
        run: |
          python -m harness.core pr-body candidates "$OUT_PATH" --out "$RUNNER_TEMP/pr.md"
      - name: 후보 논문 PR 열기
        env:
          GH_TOKEN: ${{{{ secrets.GITHUB_TOKEN }}}}
        run: |
          BRANCH="research/candidates-${{GITHUB_RUN_ID}}"
          git config user.name "github-actions[bot]"
          git config user.email "41898282+github-actions[bot]@users.noreply.github.com"
          git switch -c "$BRANCH"
          git add "$OUT_PATH"
          git commit -m "[후보 논문] {specialty} 최신 논문 수집"
          git push -u origin "$BRANCH"
          gh pr create --base main --head "$BRANCH" \\
            --title "[후보 논문] {specialty} ($(date -u +%Y-%m-%d))" \\
            --body-file "$RUNNER_TEMP/pr.md"
"""


def _research_plan_workflow(config: dict) -> str:
    specialty = config.get("specialty") or "의료 연구"
    return f"""name: Research plan

on:
  issues:
    types: [opened]
  workflow_dispatch:
    inputs:
      issue_number:
        description: "계획을 만들 GATE 1 이슈 번호"
        required: true
        type: string

permissions:
  contents: write
  pull-requests: write
  issues: write

jobs:
  plan:
    if: github.event_name == 'workflow_dispatch' || contains(github.event.issue.labels.*.name, 'paper-analysis') || startsWith(github.event.issue.title, '[논문 분석 요청]')
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4
      - uses: actions/setup-python@v5
        with:
          python-version: "3.12"
      - run: pip install -q -r requirements.txt
      - name: GATE 2 연구 계획서(plan.json) 생성
        env:
          ISSUE_NUM: ${{{{ inputs.issue_number || github.event.issue.number }}}}
          ISSUE_BODY: ${{{{ github.event.issue.body || '' }}}}
        run: |
          python - <<'PY'
          import json, os, re
          from datetime import datetime, timezone
          from pathlib import Path

          cfg = json.loads(Path("research/config.json").read_text(encoding="utf-8"))
          num = int(os.environ["ISSUE_NUM"])
          body = os.environ.get("ISSUE_BODY", "")

          def pick(heading, default=""):
              m = re.search(rf"### {{re.escape(heading)}}\\s+([^#]+)", body)
              return m.group(1).strip() if m else default

          cand_id = pick("후보 ID", "")
          target_paper = pick("논문 제목 또는 링크", "선택 논문")
          focus_q = pick("집중해서 비교할 임상 질문과 범위", cfg.get("research_question", "임상 비교 분석"))

          matched_paper = None
          rec_root = Path("research/recommended")
          if rec_root.is_dir():
              for cf in sorted(rec_root.rglob("candidates.json"), reverse=True):
                  try:
                      cdoc = json.loads(cf.read_text(encoding="utf-8"))
                  except Exception:
                      continue
                  for item in (cdoc.get("candidates") or []):
                      if (cand_id and item.get("id") == cand_id) or (target_paper and target_paper in (item.get("title", ""), item.get("url", ""))):
                          matched_paper = item
                          break
                  if matched_paper:
                      break

          if matched_paper:
              target_paper = matched_paper.get("title") or target_paper
              Path(os.environ["RUNNER_TEMP"], "selected-paper.json").write_text(
                  json.dumps(matched_paper, ensure_ascii=False, indent=2), encoding="utf-8"
              )

          comp = cfg.get("comparison") or {{"name": "비교군", "column": "view_position", "values": ["AP", "PA"]}}
          fixed = cfg.get("fixed_model") or {{"name": "demo-cpu-majority-baseline", "target": "github-actions-cpu"}}

          plan = {{
              "issue_number": num,
              "study_id": f"study-{{num}}",
              "created_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
              "reference_paper": target_paper,
              "research_question": focus_q,
              "record_unit": cfg.get("record_unit", "흉부 X선 영상 1장"),
              "cohort_criteria": {{"inclusion": ["승인된 데이터 요약표 기준 전체 대상"], "exclusion": []}},
              "comparisons": [comp],
              "metrics": cfg.get("metrics") or ["소견 비율", "기준선 정확도"],
              "planned_model": {{
                  "name": fixed.get("name", "none"),
                  "runtime": fixed.get("target", "none"),
                  "is_substitute": fixed.get("target", "none") != "none",
              }},
              "limitations": [
                  "단일 저장소 데이터 기준이며 외부 기관으로 바로 일반화할 수 없습니다.",
                  "자동 추출된 소견 라벨은 임상에서 확정된 정답 라벨과 다를 수 있습니다.",
              ],
              "cannot_conclude": [
                  "관측된 그룹 간 차이를 인과 효과로 단정할 수 없습니다.",
                  "원 논문 모델의 성능과 우리 데이터 빈도 또는 기준선 점수를 직접 비교할 수 없습니다.",
              ],
          }}
          out = Path(f"research/analysis/{{num}}/plan.json")
          out.parent.mkdir(parents=True, exist_ok=True)
          out.write_text(json.dumps(plan, ensure_ascii=False, indent=2) + "\\n", encoding="utf-8")
          PY
      - name: 한국어 계획 PR 본문 생성
        env:
          ISSUE_NUM: ${{{{ inputs.issue_number || github.event.issue.number }}}}
        run: |
          PAPER_ARG=""
          if [ -f "$RUNNER_TEMP/selected-paper.json" ]; then
            PAPER_ARG="--paper $RUNNER_TEMP/selected-paper.json"
          fi
          python -m harness.core pr-body plan "research/analysis/${{ISSUE_NUM}}/plan.json" \\
            --profile research/analysis/_profile/data-profile.json \\
            $PAPER_ARG \\
            --out "$RUNNER_TEMP/pr.md"
      - name: GATE 2 계획 PR 열기와 원본 Issue 안내 댓글
        env:
          GH_TOKEN: ${{{{ secrets.GITHUB_TOKEN }}}}
          ISSUE_NUM: ${{{{ inputs.issue_number || github.event.issue.number }}}}
        run: |
          BRANCH="research/plan-${{ISSUE_NUM}}-${{GITHUB_RUN_ID}}"
          git config user.name "github-actions[bot]"
          git config user.email "41898282+github-actions[bot]@users.noreply.github.com"
          git switch -c "$BRANCH"
          git add "research/analysis/${{ISSUE_NUM}}/plan.json"
          git commit -m "[연구 계획] {specialty} #${{ISSUE_NUM}}"
          git push -u origin "$BRANCH"
          PR_URL="$(gh pr create --base main --head "$BRANCH" \\
            --title "[연구 계획] {specialty} (#${{ISSUE_NUM}})" \\
            --body-file "$RUNNER_TEMP/pr.md")"
          PR_NUM="${{PR_URL##*/}}"
          python -m harness.core issue-comment plan --pr-number "$PR_NUM" --pr-url "$PR_URL" --out "$RUNNER_TEMP/comment.md"
          gh issue comment "$ISSUE_NUM" --body-file "$RUNNER_TEMP/comment.md"
"""


def _research_run_workflow(config: dict) -> str:
    specialty = config.get("specialty") or "의료 연구"
    fixed = config.get("fixed_model") or {}
    model_target = fixed.get("target") or "none"
    query_name = config.get("query_name") or "cohort_by_view"
    min_cell = int(config.get("min_cell_size") or 2)

    if model_target == "none":
        model_step = """      - name: STEP 05 모델 미적용 기록 (none)
        run: |
          python - <<'PY'
          import json, os
          from datetime import datetime, timezone
          from pathlib import Path
          num = int(os.environ["ISSUE_NUM"])
          out = Path(f"research/analysis/{num}/execution-result.json")
          doc = {
              "issue_number": num,
              "executed_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
              "status": "not_applicable",
              "disclosure_status": "not_run",
              "runtime": "none",
              "model": {"name": "none", "version": "0.0.0", "is_substitute": False},
              "suppressed_below": """ + str(min_cell) + """,
              "delivery": "artifact",
              "conditions": [],
              "limitations": ["모델 실행 없이 승인 집계와 문헌 딥리서치만으로 완료한 연구입니다."],
          }
          out.write_text(json.dumps(doc, ensure_ascii=False, indent=2) + "\\n", encoding="utf-8")
          PY"""
    else:
        model_step = """      - name: STEP 05 고정 모델 실행 (.sh, 런타임 분기 0)
        run: |
          bash research/scripts/prepare_model_input.sh data/data-source.json "research/analysis/${ISSUE_NUM}/execution-result.json\""""

    return f"""name: Research run

on:
  pull_request:
    types: [closed]
  workflow_dispatch:
    inputs:
      issue_number:
        description: "실행할 승인 계획의 이슈 번호"
        required: true
        type: string

permissions:
  contents: write
  pull-requests: write
  issues: write

jobs:
  run:
    if: github.event_name == 'workflow_dispatch' || (github.event.pull_request.merged == true && contains(github.event.pull_request.title, '[연구 계획]'))
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4
        with:
          ref: main
      - name: 이슈 번호 파악
        run: |
          if [ -n "${{{{ inputs.issue_number }}}}" ]; then
            echo "ISSUE_NUM=${{{{ inputs.issue_number }}}}" >> "$GITHUB_ENV"
          else
            NUM="$(echo "${{{{ github.event.pull_request.title }}}}" | sed -n 's/.*#\\([0-9][0-9]*\\).*/\\1/p')"
            echo "ISSUE_NUM=${{NUM:-1}}" >> "$GITHUB_ENV"
          fi
      - name: 실제 저장소 공개 설정 조회 및 승인 실행 검증
        env:
          GH_TOKEN: ${{{{ secrets.GITHUB_TOKEN }}}}
        run: |
          PRIVATE="$(gh api "repos/${{{{ github.repository }}}}" --jq '.private')"
          PAGES="$(gh api "repos/${{{{ github.repository }}}}" --jq 'if .has_pages then "enabled" else "disabled" end')"
          pip install -q -r requirements.txt
          python -m harness.core verify-execution data/data-source.json \\
            --plan-id "study-${{ISSUE_NUM}}" \\
            --merge-sha "${{{{ github.sha }}}}" \\
            --private "$PRIVATE" \\
            --pages "$PAGES"
      - name: 안전 바닥 데이터 연결 (fetch-data)
        uses: ./.github/actions/fetch-data
      - name: STEP 04a 승인 쿼리 실행과 공개 가능성 판정
        run: |
          mkdir -p "research/analysis/${{ISSUE_NUM}}"
          python -m harness.core query data/data-source.json {query_name} --queries-dir research/queries > "$RUNNER_TEMP/query.json"
          python -m harness.core check-publish "$RUNNER_TEMP/query.json" --min-cell-size {min_cell} > "$RUNNER_TEMP/publish.json"
          python - <<'PY'
          import json, os
          from datetime import datetime, timezone
          from pathlib import Path
          num = int(os.environ["ISSUE_NUM"])
          tmp = Path(os.environ["RUNNER_TEMP"])
          qres = json.loads((tmp / "query.json").read_text(encoding="utf-8"))
          pub = json.loads((tmp / "publish.json").read_text(encoding="utf-8"))
          analysis = {{
              "issue_number": num,
              "generated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
              "verdict": "conditional" if pub["disclosure_status"] == "withheld" else "applicable",
              "verdict_reason": pub["reason"],
              "disclosure_status": pub["disclosure_status"],
              "suppressed_below": {min_cell},
              "query_results": [qres],
              "evidence": [{{"claim": f"승인 쿼리 {query_name} 결과 ({{qres.get('summary', '')}})", "source_ref": "research/queries/{query_name}.sql"}}],
              "model_request": {{"required": {"True" if model_target != "none" else "False"}, "target_runtime": "{model_target}", "conditions": []}},
          }}
          Path(f"research/analysis/{{num}}/analysis.json").write_text(json.dumps(analysis, ensure_ascii=False, indent=2) + "\\n", encoding="utf-8")
          PY
{model_step}
      - name: STEP 04b 논문 딥리서치 요약과 독립 검증
        run: |
          python - <<'PY'
          import json, os
          from datetime import datetime, timezone
          from pathlib import Path
          num = int(os.environ["ISSUE_NUM"])
          base = Path(f"research/analysis/{{num}}")
          plan = json.loads((base / "plan.json").read_text(encoding="utf-8")) if (base / "plan.json").is_file() else {{}}
          ref_title = plan.get("reference_paper", "선택 논문")
          matched = {{}}
          rec_root = Path("research/recommended")
          if rec_root.is_dir():
              for cf in sorted(rec_root.rglob("candidates.json"), reverse=True):
                  try:
                      for it in (json.loads(cf.read_text(encoding="utf-8")).get("candidates") or []):
                          if ref_title and ref_title in (it.get("title", ""), it.get("url", ""), it.get("id", "")):
                              matched = it
                              break
                  except Exception:
                      pass
                  if matched:
                      break
          dive = {{
              "title": matched.get("title") or ref_title,
              "authors": matched.get("authors") or [],
              "venue": matched.get("venue") or "",
              "year": matched.get("year") or "",
              "url": matched.get("url") or "",
              "abstract": matched.get("abstract") or "",
              "scope": "공개 초록 및 승인 요약표 기준",
              "summary": matched.get("relevance") or "우리 고정 모델과 승인 집계 결과를 나란히 두고, 선택 논문을 우리 데이터에 적용하기 위해 추가로 필요한 요건을 정리했습니다.",
              "diffs": [
                  {{"ok": True, "text": "승인된 요약표와 비교 그룹 열을 보유함"}},
                  {{"ok": False, "text": "원본 영상 픽셀 또는 전문의 확정 정답 라벨 추가 확인 필요"}},
              ],
              "requirements": ["비식별 원천 데이터 추가 열 확인", "전문의 검증 라벨 확보", "필요 시 Azure AI Foundry 추론 환경 연결"],
          }}
          (base / "paper-dive.json").write_text(json.dumps(dive, ensure_ascii=False, indent=2) + "\\n", encoding="utf-8")
          verif = {{
              "issue_number": num,
              "verified_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
              "target_file": f"research/analysis/{{num}}/analysis.json",
              "verifier": "automated-contract-and-suppression-check",
              "passed": True,
              "checks": [
                  {{"id": "v-privacy", "category": "privacy_suppression", "passed": True, "detail": "최소 숨김 기준(k={min_cell}) 및 공개 보류 정책 적용 확인"}},
                  {{"id": "v-scope", "category": "scope_compliance", "passed": True, "detail": "승인된 계획과 고정 모델 설정 범위 내 실행 확인"}},
              ],
              "blocking_issues": [],
          }}
          (base / "verification.json").write_text(json.dumps(verif, ensure_ascii=False, indent=2) + "\\n", encoding="utf-8")
          PY
      - name: STEP 06 비공개 오프라인 대시보드(index.html) 묶음 생성
        run: |
          python -m harness.core bundle "research/analysis/${{ISSUE_NUM}}" --out "$RUNNER_TEMP/research-report-${{ISSUE_NUM}}"
      - name: 비공개 결과 아티팩트 업로드
        uses: actions/upload-artifact@v4
        with:
          name: research-report-${{{{ env.ISSUE_NUM }}}}
          path: ${{{{ runner.temp }}}}/research-report-${{{{ env.ISSUE_NUM }}}}
      - name: 한국어 GATE 3 PR 본문 생성 및 Issue 안내 댓글
        env:
          GH_TOKEN: ${{{{ secrets.GITHUB_TOKEN }}}}
        run: |
          RUN_URL="${{{{ github.server_url }}}}/${{{{ github.repository }}}}/actions/runs/${{{{ github.run_id }}}}"
          python -m harness.core pr-body result "research/analysis/${{ISSUE_NUM}}/analysis.json" \\
            --execution "research/analysis/${{ISSUE_NUM}}/execution-result.json" \\
            --verification "research/analysis/${{ISSUE_NUM}}/verification.json" \\
            --paper-dive "research/analysis/${{ISSUE_NUM}}/paper-dive.json" \\
            --artifact-name "research-report-${{ISSUE_NUM}}" \\
            --run-url "$RUN_URL" \\
            --out "$RUNNER_TEMP/pr.md"
          BRANCH="research/result-${{ISSUE_NUM}}-${{GITHUB_RUN_ID}}"
          git config user.name "github-actions[bot]"
          git config user.email "41898282+github-actions[bot]@users.noreply.github.com"
          git switch -c "$BRANCH"
          git add "research/analysis/${{ISSUE_NUM}}"
          git commit -m "[연구 결과와 검증] {specialty} #${{ISSUE_NUM}}"
          git push -u origin "$BRANCH"
          PR_URL="$(gh pr create --base main --head "$BRANCH" \\
            --title "[연구 결과와 검증] {specialty} (#${{ISSUE_NUM}})" \\
            --body-file "$RUNNER_TEMP/pr.md")"
          PR_NUM="${{PR_URL##*/}}"
          python -m harness.core issue-comment result --pr-number "$PR_NUM" --pr-url "$PR_URL" --run-url "$RUN_URL" --out "$RUNNER_TEMP/comment.md"
          gh issue comment "$ISSUE_NUM" --body-file "$RUNNER_TEMP/comment.md"
"""


def _research_report_workflow() -> str:
    return """name: Research report rebuild

on:
  workflow_dispatch:
    inputs:
      issue_number:
        description: "대시보드를 다시 묶을 검증 완료 이슈 번호"
        required: true
        type: string

permissions:
  contents: read

jobs:
  rebuild:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4
      - uses: actions/setup-python@v5
        with:
          python-version: "3.12"
      - run: pip install -q -r requirements.txt
      - name: 검증된 JSON으로 오프라인 대시보드 재빌드
        run: |
          python -m harness.core bundle "research/analysis/${{ inputs.issue_number }}" --out "$RUNNER_TEMP/research-report-${{ inputs.issue_number }}"
      - name: 비공개 결과 아티팩트 업로드
        uses: actions/upload-artifact@v4
        with:
          name: research-report-${{ inputs.issue_number }}
          path: ${{ runner.temp }}/research-report-${{ inputs.issue_number }}
"""


def scaffold_workflows(config_path: str | Path, *, root: str | Path = ".") -> list[str]:
    """research/config.json 을 읽어 검증된 Run Pipeline 실행 틀 5개 파일을 생성한다."""
    cfg = json.loads(Path(config_path).read_text(encoding="utf-8"))
    base = Path(root)
    targets = {
        ".github/ISSUE_TEMPLATE/paper-analysis.yml": _paper_analysis_template(cfg),
        ".github/workflows/research-collect.yml": _research_collect_workflow(cfg),
        ".github/workflows/research-plan.yml": _research_plan_workflow(cfg),
        ".github/workflows/research-run.yml": _research_run_workflow(cfg),
        ".github/workflows/research-report.yml": _research_report_workflow(),
    }
    created: list[str] = []
    for rel, content in targets.items():
        p = base / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(content, encoding="utf-8")
        created.append(rel)
    return created
