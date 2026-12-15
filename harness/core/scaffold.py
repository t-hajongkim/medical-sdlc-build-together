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
        중간에 실패하면 실패한 단계와 다음 할 일이 이 이슈에 댓글로 달립니다. 문제를 고친 뒤 이 이슈에 `/retry` 댓글을 남기면 이어서 다시 실행합니다.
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


DEFAULT_COLLECT_SCHEDULE = "0 0 * * *"

TRANSIENT = "transient"
NEEDS_FIX = "fix"
RETRY_WAIT_SECONDS = 30


def _failure_stage_script(stages: list[tuple[str, str, str]], indent: int = 10) -> str:
    """실패한 단계 id 를 찾아 STAGE(단계 이름)와 KIND(일시 오류인지 수정이 필요한지)를 정하는 bash."""
    lines = ['STAGE="알 수 없는 단계"', f'KIND="{NEEDS_FIX}"']
    keyword = "if"
    for step_id, label, kind in stages:
        lines.append(
            keyword + ' [ "${{ steps.' + step_id + '.outcome }}" = "failure" ]; then STAGE="'
            + label + '"; KIND="' + kind + '"'
        )
        keyword = "elif"
    lines.append("fi")
    pad = " " * indent
    return "\n".join(pad + line for line in lines)


def _issue_failure_step(
    stages: list[tuple[str, str, str]], what: str, issue_expr: str, *, condition: str = "failure()"
) -> str:
    """연구 이슈에 실패한 단계와 다음 할 일을 남기는 단계 (계획, 실행 워크플로 공용)."""
    return (
        "      - name: 실패 안내 댓글 (연구 이슈)\n"
        "        if: " + condition + "\n"
        "        env:\n"
        "          GH_TOKEN: ${{ secrets.GITHUB_TOKEN }}\n"
        "          FAIL_ISSUE: " + issue_expr + "\n"
        "        run: |\n"
        + _failure_stage_script(stages) + "\n"
        "          RUN_URL=\"${{ github.server_url }}/${{ github.repository }}/actions/runs/${{ github.run_id }}\"\n"
        "          if [ \"$KIND\" = \"" + TRANSIENT + "\" ]; then\n"
        "            HINT=\"일시적인 오류로 보입니다. 자동으로 한 번 다시 시도했지만 실패했습니다.\"\n"
        "            NEXT=\"잠시 후 이 이슈에 **/retry** 댓글을 남기면 다시 실행합니다.\"\n"
        "          else\n"
        "            HINT=\"다시 실행만으로는 해결되지 않을 가능성이 높습니다.\"\n"
        "            NEXT=\"실행 기록에서 원인을 확인하고, 파이프라인을 고치는 Build PR을 머지한 뒤 이 이슈에 **/retry** 댓글을 남겨 주세요.\"\n"
        "          fi\n"
        "          printf '%s\\n' \\\n"
        "            \"### 연구 " + what + "에 실패했습니다\" \\\n"
        "            \"\" \\\n"
        "            \"- 실패한 단계: $STAGE\" \\\n"
        "            \"- $HINT\" \\\n"
        "            \"- 다음 할 일: $NEXT\" \\\n"
        "            \"\" \\\n"
        "            \"실행 기록: $RUN_URL\" > \"$RUNNER_TEMP/failure.md\"\n"
        "          gh issue comment \"$FAIL_ISSUE\" --repo \"$GITHUB_REPOSITORY\" --body-file \"$RUNNER_TEMP/failure.md\"\n"
    )


COLLECT_STAGES = [
    ("collect", "학술지와 학회에서 논문 수집", TRANSIENT),
    ("candidates", "후보 논문 수 확인 (0편)", NEEDS_FIX),
    ("body", "후보 논문 PR 본문 생성", NEEDS_FIX),
    ("publish", "후보 논문 PR 열기와 반영", TRANSIENT),
]


def _collect_schedule(config: dict) -> str:
    value = str(config.get("collect_schedule") or "").strip()
    if len(value.split()) != 5 or any(ch in value for ch in "\"'\n"):
        return DEFAULT_COLLECT_SCHEDULE
    return value


def _research_collect_workflow(config: dict) -> str:
    specialty = config.get("specialty") or "의료 연구"
    schedule = _collect_schedule(config)
    stage_script = _failure_stage_script(COLLECT_STAGES)
    return f"""name: Research collect

on:
  push:
    branches: [main]
    paths: [research/config.json]
  workflow_dispatch:
    inputs:
      limit:
        description: "수집할 최대 후보 논문 수"
        required: false
        default: "20"
        type: string
  schedule:
    - cron: "{schedule}"

permissions:
  contents: write
  pull-requests: write
  issues: write
  actions: write

concurrency:
  group: research-collect
  cancel-in-progress: false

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
        id: collect
        run: |
          DAY="$(date -u +%Y-%m-%d)"
          OUT="research/recommended/${{DAY}}/candidates.json"
          for attempt in 1 2; do
            if python -m harness.core collect-papers research/config.json --limit "${{{{ inputs.limit || '20' }}}}" --out "$OUT"; then
              break
            fi
            if [ "$attempt" = "2" ]; then
              exit 1
            fi
            echo "::warning::논문 검색에 실패해 {RETRY_WAIT_SECONDS}초 뒤 한 번 다시 시도합니다."
            sleep {RETRY_WAIT_SECONDS}
          done
          echo "OUT_PATH=$OUT" >> "$GITHUB_ENV"
      - name: 후보 논문 수 확인
        id: candidates
        run: |
          python -c "import json,sys; n=len(json.load(open(sys.argv[1],encoding='utf-8')).get('candidates') or []); print(f'후보 {{n}}편'); sys.exit(0 if n else '수집된 후보 논문이 0편이라 반영하지 않습니다.')" "$OUT_PATH"
      - name: 한국어 후보 논문 PR 본문 생성
        id: body
        run: |
          python -m harness.core pr-body candidates "$OUT_PATH" --out "$RUNNER_TEMP/pr.md"
      - name: 후보 논문 PR 열고 main에 자동 반영
        id: publish
        env:
          GH_TOKEN: ${{{{ secrets.GITHUB_TOKEN }}}}
        run: |
          BRANCH="research/candidates-${{GITHUB_RUN_ID}}"
          git config user.name "github-actions[bot]"
          git config user.email "41898282+github-actions[bot]@users.noreply.github.com"
          git switch -c "$BRANCH"
          git add "$OUT_PATH"
          if git diff --cached --quiet; then
            echo "오늘 후보 목록이 이미 같은 내용으로 반영되어 있어 새 PR을 열지 않습니다."
            echo "NO_CHANGE=1" >> "$GITHUB_ENV"
            exit 0
          fi
          git commit -m "[후보 논문] {specialty} 최신 논문 수집"
          git push -u origin "$BRANCH"
          PR_URL="$(gh pr create --base main --head "$BRANCH" \\
            --title "[후보 논문] {specialty} ($(date -u +%Y-%m-%d))" \\
            --body-file "$RUNNER_TEMP/pr.md")"
          echo "PR_URL=$PR_URL" >> "$GITHUB_ENV"
          if gh pr merge "$PR_URL" --squash --delete-branch; then
            echo "MERGED=1" >> "$GITHUB_ENV"
            gh workflow run ci.yml --ref main
          else
            echo "::warning::자동 반영에 실패해 후보 PR을 열어 둡니다. 저장소의 브랜치 보호 규칙을 확인해 주세요."
            echo "MERGED=0" >> "$GITHUB_ENV"
            gh workflow run ci.yml --ref "$BRANCH"
          fi
      - name: Build PR에 수집 결과 안내 댓글
        if: always() && github.event_name == 'push'
        env:
          GH_TOKEN: ${{{{ secrets.GITHUB_TOKEN }}}}
          JOB_STATUS: ${{{{ job.status }}}}
        run: |
          BUILD_PR="$(gh api "repos/${{{{ github.repository }}}}/commits/${{{{ github.sha }}}}/pulls" --jq '.[0].number // empty')"
          if [ -z "$BUILD_PR" ]; then
            echo "머지된 Build PR을 찾지 못해 댓글을 생략합니다."
            exit 0
          fi
          RUN_URL="${{{{ github.server_url }}}}/${{{{ github.repository }}}}/actions/runs/${{{{ github.run_id }}}}"
          if [ "$JOB_STATUS" = "success" ] && [ -n "${{PR_URL:-}}" ]; then
            if [ "${{MERGED:-0}}" = "1" ]; then
              STATE="main에 자동 반영됨"
            else
              STATE="자동 반영 실패, PR에서 직접 Merge 필요"
            fi
            printf '%s\\n' \\
              "### Build 완료, 후보 논문이 수집되었습니다" \\
              "" \\
              "- 후보 논문 PR: $PR_URL ($STATE)" \\
              "- 다음 단계: 후보 표에서 논문 1편을 고른 뒤 **Issues -> New issue -> 논문 분석 요청**을 올려 주세요." \\
              "- 이후에도 후보 논문은 정해진 주기(\\`{schedule}\\`, UTC)로 자동 수집되고 main에 자동 반영됩니다." \\
              "" \\
              "실행 기록: $RUN_URL" > "$RUNNER_TEMP/comment.md"
          elif [ "$JOB_STATUS" = "success" ] && [ "${{NO_CHANGE:-0}}" = "1" ]; then
            printf '%s\\n' \\
              "### Build 완료, 오늘 후보 논문은 이미 반영되어 있습니다" \\
              "" \\
              "- 새로 바뀐 후보가 없어 PR을 열지 않았습니다." \\
              "- 다음 단계: 후보 표에서 논문 1편을 고른 뒤 **Issues -> New issue -> 논문 분석 요청**을 올려 주세요." \\
              "" \\
              "실행 기록: $RUN_URL" > "$RUNNER_TEMP/comment.md"
          else
{stage_script}
            if [ "$KIND" = "{TRANSIENT}" ]; then
              NEXT="일시적인 오류로 보입니다. 다음 정기 수집에서 자동으로 다시 시도합니다."
            else
              NEXT="설정을 고치는 Build PR을 머지하면 자동으로 다시 수집합니다."
            fi
            printf '%s\\n' \\
              "### 후보 논문 수집에 실패했습니다" \\
              "" \\
              "- 실패한 단계: $STAGE" \\
              "- 다음 할 일: $NEXT" \\
              "" \\
              "실행 기록: $RUN_URL" > "$RUNNER_TEMP/comment.md"
          fi
          gh pr comment "$BUILD_PR" --body-file "$RUNNER_TEMP/comment.md"
      - name: 정기 수집 실패 알림 이슈
        if: failure() && github.event_name != 'push'
        env:
          GH_TOKEN: ${{{{ secrets.GITHUB_TOKEN }}}}
        run: |
{stage_script}
          RUN_URL="${{{{ github.server_url }}}}/${{{{ github.repository }}}}/actions/runs/${{{{ github.run_id }}}}"
          if [ "$KIND" = "{TRANSIENT}" ]; then
            NEXT="일시적인 오류로 보입니다. 다음 정기 수집에서 자동으로 다시 시도합니다."
          else
            NEXT="설정을 고치는 Build PR을 머지하면 자동으로 다시 수집합니다."
          fi
          printf '%s\\n' \\
            "### 후보 논문 수집에 실패했습니다 ($(date -u +%Y-%m-%d))" \\
            "" \\
            "- 실패한 단계: $STAGE" \\
            "- 다음 할 일: $NEXT" \\
            "" \\
            "실행 기록: $RUN_URL" > "$RUNNER_TEMP/failure.md"
          gh label create collect-failure --color B60205 --description "후보 논문 자동 수집 실패" --force
          OPEN="$(gh issue list --repo "$GITHUB_REPOSITORY" --label collect-failure --state open --limit 1 --json number --jq '.[0].number // empty')"
          if [ -n "$OPEN" ]; then
            gh issue comment "$OPEN" --repo "$GITHUB_REPOSITORY" --body-file "$RUNNER_TEMP/failure.md"
          else
            gh issue create --repo "$GITHUB_REPOSITORY" --title "[자동 수집 실패] 후보 논문 수집" --label collect-failure --body-file "$RUNNER_TEMP/failure.md"
          fi
"""


PLAN_STAGES = [
    ("issue", "분석 요청 이슈 읽기", TRANSIENT),
    ("plan", "연구 계획서(plan.json) 생성", NEEDS_FIX),
    ("plan_body", "계획 PR 본문 생성", NEEDS_FIX),
    ("plan_pr", "계획 PR 열기와 이슈 안내", TRANSIENT),
]

RETRY_AUTHORS = '["OWNER","MEMBER","COLLABORATOR"]'


def _research_plan_workflow(config: dict) -> str:
    specialty = config.get("specialty") or "의료 연구"
    failure_step = _issue_failure_step(PLAN_STAGES, "계획 생성", "${{ inputs.issue_number || github.event.issue.number }}")
    return f"""name: Research plan

on:
  issues:
    types: [opened]
  issue_comment:
    types: [created]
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
  actions: write

jobs:
  retry:
    if: >-
      github.event_name == 'issue_comment' && !github.event.issue.pull_request &&
      startsWith(github.event.comment.body, '/retry') &&
      contains(fromJSON('{RETRY_AUTHORS}'), github.event.comment.author_association) &&
      (contains(github.event.issue.labels.*.name, 'paper-analysis') || startsWith(github.event.issue.title, '[논문 분석 요청]'))
    runs-on: ubuntu-latest
    concurrency:
      group: research-retry-${{{{ github.event.issue.number }}}}
      cancel-in-progress: false
    steps:
      - uses: actions/checkout@v4
      - name: /retry 요청한 단계 다시 실행
        env:
          GH_TOKEN: ${{{{ secrets.GITHUB_TOKEN }}}}
          ISSUE_NUM: ${{{{ github.event.issue.number }}}}
          COMMENT_BODY: ${{{{ github.event.comment.body }}}}
        run: |
          FIRST_LINE="$(printf '%s\\n' "$COMMENT_BODY" | head -n 1 | tr -d '\\r' | sed 's/^[[:space:]]*//; s/[[:space:]]*$//')"
          if [ "$FIRST_LINE" != "/retry" ]; then
            echo "첫 줄이 /retry 가 아니라 다시 실행하지 않습니다."
            exit 0
          fi
          export PLAN_PREFIX="research/plan-${{ISSUE_NUM}}-"
          OPEN_PLAN="$(gh pr list --repo "$GITHUB_REPOSITORY" --state open --limit 100 --json number,headRefName --jq '[.[] | select(.headRefName | startswith($ENV.PLAN_PREFIX))][0].number // empty')"
          if [ -s "research/analysis/${{ISSUE_NUM}}/plan.json" ]; then
            gh workflow run research-run.yml --repo "$GITHUB_REPOSITORY" --ref main -f issue_number="$ISSUE_NUM"
            STAGE="연구 실행"
          elif [ -n "$OPEN_PLAN" ]; then
            printf '%s\\n' \\
              "### 다시 실행하지 않았습니다" \\
              "" \\
              "- 계획 PR #$OPEN_PLAN 이 이미 열려 있습니다. 내용을 확인하고 Merge하면 연구가 실행됩니다." > "$RUNNER_TEMP/retry.md"
            gh issue comment "$ISSUE_NUM" --repo "$GITHUB_REPOSITORY" --body-file "$RUNNER_TEMP/retry.md"
            exit 0
          else
            gh workflow run research-plan.yml --repo "$GITHUB_REPOSITORY" --ref main -f issue_number="$ISSUE_NUM"
            STAGE="연구 계획 생성"
          fi
          printf '%s\\n' \\
            "### /retry 요청을 받아 다시 실행합니다" \\
            "" \\
            "- 다시 실행하는 단계: $STAGE" \\
            "- 끝나면 결과를 이 이슈에 댓글로 알려 드립니다." \\
            "" \\
            "실행 목록: ${{{{ github.server_url }}}}/${{{{ github.repository }}}}/actions" > "$RUNNER_TEMP/retry.md"
          gh issue comment "$ISSUE_NUM" --repo "$GITHUB_REPOSITORY" --body-file "$RUNNER_TEMP/retry.md"

  plan:
    if: >-
      github.event_name == 'workflow_dispatch' ||
      (github.event_name == 'issues' &&
       (contains(github.event.issue.labels.*.name, 'paper-analysis') || startsWith(github.event.issue.title, '[논문 분석 요청]')))
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4
      - uses: actions/setup-python@v5
        with:
          python-version: "3.12"
      - run: pip install -q -r requirements.txt
      - name: 분석 요청 이슈 본문 읽기
        id: issue
        env:
          GH_TOKEN: ${{{{ secrets.GITHUB_TOKEN }}}}
          ISSUE_NUM: ${{{{ inputs.issue_number || github.event.issue.number }}}}
          EVENT_BODY: ${{{{ github.event.issue.body || '' }}}}
        run: |
          case "$ISSUE_NUM" in
            ''|*[!0-9]*) echo "::error::이슈 번호가 올바르지 않습니다."; exit 1 ;;
          esac
          if [ -n "$EVENT_BODY" ]; then
            printf '%s' "$EVENT_BODY" > "$RUNNER_TEMP/issue-body.md"
          else
            for attempt in 1 2; do
              if gh issue view "$ISSUE_NUM" --repo "$GITHUB_REPOSITORY" --json body --jq .body > "$RUNNER_TEMP/issue-body.md"; then
                break
              fi
              if [ "$attempt" = "2" ]; then
                exit 1
              fi
              sleep {RETRY_WAIT_SECONDS}
            done
          fi
      - name: GATE 2 연구 계획서(plan.json) 생성
        id: plan
        env:
          ISSUE_NUM: ${{{{ inputs.issue_number || github.event.issue.number }}}}
        run: |
          python - <<'PY'
          import json, os, re
          from datetime import datetime, timezone
          from pathlib import Path

          cfg = json.loads(Path("research/config.json").read_text(encoding="utf-8"))
          num = int(os.environ["ISSUE_NUM"])
          body = Path(os.environ["RUNNER_TEMP"], "issue-body.md").read_text(encoding="utf-8")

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
        id: plan_body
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
        id: plan_pr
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
{failure_step}"""


RUN_STAGES = [
    ("verify", "승인 실행 검증 (저장소 공개 설정, 승인 정보)", NEEDS_FIX),
    ("fetch_retry", "데이터 연결 (fetch-data)", TRANSIENT),
    ("query", "승인 쿼리 실행과 공개 가능성 판정", NEEDS_FIX),
    ("model", "고정 모델 실행", NEEDS_FIX),
    ("checks", "논문 정보 정리와 자동 검사", NEEDS_FIX),
    ("bundle", "비공개 대시보드 묶음 생성", NEEDS_FIX),
    ("upload", "결과 아티팩트 업로드", TRANSIENT),
    ("report", "결과 PR 열기와 이슈 안내", TRANSIENT),
]


def _research_run_workflow(config: dict) -> str:
    specialty = config.get("specialty") or "의료 연구"
    fixed = config.get("fixed_model") or {}
    model_target = fixed.get("target") or "none"
    query_name = config.get("query_name") or "cohort_by_view"

    if model_target == "none":
        model_step = """      - name: STEP 05 모델 미적용 기록 (none)
        id: model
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
              "delivery": "artifact",
              "conditions": [],
              "limitations": ["모델 실행 없이 승인 집계와 문헌 딥리서치만으로 완료한 연구입니다."],
          }
          out.write_text(json.dumps(doc, ensure_ascii=False, indent=2) + "\\n", encoding="utf-8")
          PY"""
    else:
        model_step = """      - name: STEP 05 고정 모델 실행 (.sh, 런타임 분기 0)
        id: model
        env:
          DATA_FILE: ${{ steps.fetch_retry.outputs.file || steps.fetch_first.outputs.file }}
        run: |
          bash research/scripts/prepare_model_input.sh data/data-source.json "research/analysis/${ISSUE_NUM}/execution-result.json\""""

    run_failure_step = _issue_failure_step(RUN_STAGES, "실행", "${{ env.ISSUE_NUM }}")
    resolve_failure_step = _issue_failure_step(
        [("num", "승인된 계획 확인", NEEDS_FIX)], "실행", "${{ inputs.issue_number }}",
        condition="failure() && github.event_name == 'workflow_dispatch'",
    )

    return f"""name: Research run

on:
  push:
    branches: [main]
    paths: ["research/analysis/*/plan.json"]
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
  actions: write
  id-token: write

jobs:
  resolve:
    runs-on: ubuntu-latest
    outputs:
      issue_num: ${{{{ steps.num.outputs.issue_num }}}}
    steps:
      - uses: actions/checkout@v4
        with:
          fetch-depth: 0
      - name: 승인된 계획의 이슈 번호 파악
        id: num
        env:
          INPUT_NUM: ${{{{ inputs.issue_number }}}}
          BEFORE_SHA: ${{{{ github.event.before }}}}
        run: |
          if [ "$GITHUB_EVENT_NAME" = "workflow_dispatch" ]; then
            NUM="$INPUT_NUM"
          else
            NUMS="$(git diff --name-only --diff-filter=AM "$BEFORE_SHA" "$GITHUB_SHA" | sed -n 's#^research/analysis/\\([0-9][0-9]*\\)/plan\\.json$#\\1#p' | sort -u)"
            COUNT="$(printf '%s\\n' "$NUMS" | grep -c . || true)"
            if [ "$COUNT" = "0" ]; then
              echo "::notice::새로 추가되거나 바뀐 연구 계획이 없어 실행을 건너뜁니다."
              exit 0
            fi
            if [ "$COUNT" != "1" ]; then
              echo "::error::이번 반영에서 바뀐 연구 계획(plan.json)이 ${{COUNT}}개입니다. 계획 PR 하나에는 계획 파일이 1개만 있어야 합니다."
              exit 1
            fi
            NUM="$NUMS"
          fi
          case "$NUM" in
            ''|*[!0-9]*) echo "::error::이슈 번호가 올바르지 않습니다."; exit 1 ;;
          esac
          PLAN="research/analysis/${{NUM}}/plan.json"
          if [ ! -s "$PLAN" ]; then
            echo "::error::승인된 계획 파일($PLAN)이 main에 없습니다. 계획 PR을 먼저 머지해 주세요."
            exit 1
          fi
          python -c "import json,sys; p=json.load(open(sys.argv[1],encoding='utf-8')); sys.exit(0 if p.get('issue_number')==int(sys.argv[2]) else '계획 파일의 이슈 번호가 경로와 다릅니다.')" "$PLAN" "$NUM"
          echo "issue_num=$NUM" >> "$GITHUB_OUTPUT"
{resolve_failure_step}
  run:
    needs: resolve
    if: needs.resolve.outputs.issue_num != ''
    runs-on: ${{{{ fromJSON(vars.MEDICAL_DATA_RUNNER || '["ubuntu-latest"]') }}}}
    env:
      ISSUE_NUM: ${{{{ needs.resolve.outputs.issue_num }}}}
      DATA_LOCAL_PATH: ${{{{ vars.DATA_LOCAL_PATH }}}}
      DATA_STORAGE_ACCOUNT: ${{{{ vars.DATA_STORAGE_ACCOUNT }}}}
      DATA_STORAGE_CONTAINER: ${{{{ vars.DATA_STORAGE_CONTAINER }}}}
      DATA_STORAGE_PATH: ${{{{ vars.DATA_STORAGE_PATH }}}}
      MODEL_LOCAL_PATH: ${{{{ vars.MODEL_LOCAL_PATH }}}}
      MODEL_STORAGE_PATH: ${{{{ vars.MODEL_STORAGE_PATH }}}}
      AZURE_CLIENT_ID: ${{{{ vars.AZURE_CLIENT_ID }}}}
      AZURE_TENANT_ID: ${{{{ vars.AZURE_TENANT_ID }}}}
      AZURE_SUBSCRIPTION_ID: ${{{{ vars.AZURE_SUBSCRIPTION_ID }}}}
    steps:
      - uses: actions/checkout@v4
      - name: 실제 저장소 공개 설정 조회 및 승인 실행 검증
        id: verify
        env:
          GH_TOKEN: ${{{{ secrets.GITHUB_TOKEN }}}}
        run: |
          repo_field() {{
            gh api "repos/${{{{ github.repository }}}}" --jq "$1" || {{ sleep 10; gh api "repos/${{{{ github.repository }}}}" --jq "$1"; }}
          }}
          PRIVATE="$(repo_field '.private')"
          PAGES="$(repo_field 'if .has_pages then "enabled" else "disabled" end')"
          pip install -q -r requirements.txt
          python -m harness.core verify-execution data/data-source.json \\
            --plan-id "study-${{ISSUE_NUM}}" \\
            --merge-sha "${{{{ github.sha }}}}" \\
            --private "$PRIVATE" \\
            --pages "$PAGES"
      - name: 안전 바닥 데이터 연결 (fetch-data)
        id: fetch_first
        continue-on-error: true
        uses: ./.github/actions/fetch-data
      - name: 데이터 연결 재시도 대기
        if: steps.fetch_first.outcome == 'failure'
        run: |
          echo "::warning::데이터 연결에 실패해 {RETRY_WAIT_SECONDS}초 뒤 한 번 다시 시도합니다."
          sleep {RETRY_WAIT_SECONDS}
      - name: 안전 바닥 데이터 연결 재시도 (fetch-data)
        id: fetch_retry
        if: steps.fetch_first.outcome == 'failure'
        uses: ./.github/actions/fetch-data
      - name: STEP 04a 승인 쿼리 실행과 공개 가능성 판정
        id: query
        env:
          DATA_FILE: ${{{{ steps.fetch_retry.outputs.file || steps.fetch_first.outputs.file }}}}
        run: |
          mkdir -p "research/analysis/${{ISSUE_NUM}}"
          python -m harness.core query data/data-source.json {query_name} --queries-dir research/queries --file "$DATA_FILE" > "$RUNNER_TEMP/query.json"
          python -m harness.core check-publish "$RUNNER_TEMP/query.json" > "$RUNNER_TEMP/publish.json"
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
              "query_results": [qres],
              "evidence": [{{"claim": f"승인 쿼리 {query_name} 결과 ({{qres.get('summary', '')}})", "source_ref": "research/queries/{query_name}.sql"}}],
              "model_request": {{"required": {"True" if model_target != "none" else "False"}, "target_runtime": "{model_target}", "conditions": []}},
          }}
          data_file = os.environ.get("DATA_FILE", "")
          if data_file:
              import hashlib
              analysis["data_sha256"] = hashlib.sha256(Path(data_file).read_bytes()).hexdigest()
          Path(f"research/analysis/{{num}}/analysis.json").write_text(json.dumps(analysis, ensure_ascii=False, indent=2) + "\\n", encoding="utf-8")
          PY
{model_step}
      - name: Azure에서 받은 원본 데이터 정리
        if: always()
        run: python -m harness.data_access cleanup --spec data/data-source.json
      - name: STEP 04b 선택 논문 자리 표시본과 자동 검사
        id: checks
        run: |
          python - <<'PY'
          import json, os
          from datetime import datetime, timezone
          from pathlib import Path
          num = int(os.environ["ISSUE_NUM"])
          base = Path(f"research/analysis/{{num}}")
          plan = json.loads((base / "plan.json").read_text(encoding="utf-8")) if (base / "plan.json").is_file() else {{}}
          from harness.core.paper_dive import write_placeholder
          write_placeholder(base)
          from harness.core.bundle import scan_for_identifiers
          analysis = json.loads((base / "analysis.json").read_text(encoding="utf-8"))
          texts = "\\n".join(p.read_text(encoding="utf-8") for p in sorted(base.glob("*.json")))
          id_hits = scan_for_identifiers(texts)
          query_file = Path("research/queries/{query_name}.sql")
          scope_ok = plan.get("issue_number") == num and query_file.is_file() and (analysis.get("query_results") or [{{}}])[0].get("query_name") == "{query_name}"
          checks = [
              {{"id": "v-scope", "category": "scope_compliance", "passed": scope_ok,
                "detail": "승인 계획의 이슈 번호와 승인 쿼리({query_name}) 실행 일치" if scope_ok else "승인 계획 또는 승인 쿼리와 실행 내용이 일치하지 않음"}},
              {{"id": "v-privacy", "category": "privacy_suppression", "passed": not id_hits,
                "detail": "주민번호와 전화, 이메일 패턴 없음" if not id_hits
                else f"식별자 패턴 {{', '.join(id_hits)}}"}},
          ]
          verif = {{
              "issue_number": num,
              "verified_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
              "target_file": f"research/analysis/{{num}}/analysis.json",
              "verifier": "자동 코드 검사 (AI 독립 검토 미수행)",
              "passed": all(c["passed"] for c in checks),
              "checks": checks,
              "blocking_issues": [c["detail"] for c in checks if not c["passed"]],
          }}
          (base / "verification.json").write_text(json.dumps(verif, ensure_ascii=False, indent=2) + "\\n", encoding="utf-8")
          PY
      - name: STEP 06 비공개 오프라인 대시보드(index.html) 묶음 생성
        id: bundle
        run: |
          python -m harness.core bundle "research/analysis/${{ISSUE_NUM}}" --out "$RUNNER_TEMP/research-report-${{ISSUE_NUM}}"
      - name: 비공개 결과 아티팩트 업로드
        id: upload
        uses: actions/upload-artifact@v4
        with:
          name: research-report-${{{{ env.ISSUE_NUM }}}}
          path: ${{{{ runner.temp }}}}/research-report-${{{{ env.ISSUE_NUM }}}}
      - name: 한국어 GATE 3 PR 본문 생성 및 Issue 안내 댓글
        id: report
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
          printf '\\nCloses #%s\\n' "$ISSUE_NUM" >> "$RUNNER_TEMP/pr.md"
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
          if [ -f .github/workflows/research-deep-dive.lock.yml ]; then
            gh workflow run research-deep-dive.lock.yml --ref "${{{{ github.event.repository.default_branch }}}}" \\
              -f issue_number="$ISSUE_NUM" -f pr_number="$PR_NUM" -f pr_branch="$BRANCH" \\
              && echo "::notice::선택 논문 AI 딥리서치를 시작했습니다. 끝나면 결과 PR과 대시보드가 다시 만들어집니다." \\
              || echo "::warning::AI 딥리서치를 시작하지 못했습니다. 결과 PR에는 자리 표시본이 남습니다."
          else
            echo "::notice::AI 딥리서치 워크플로가 없어 자리 표시본으로 둡니다."
          fi
{run_failure_step}"""


def _research_report_workflow() -> str:
    return """name: Research report rebuild

on:
  workflow_dispatch:
    inputs:
      issue_number:
        description: "대시보드를 다시 묶을 이슈 번호"
        required: true
        type: string
      pr_number:
        description: "(선택) 본문을 다시 만들 연구 결과 PR 번호. AI 딥리서치가 끝나면 자동으로 채워집니다."
        required: false
        type: string
      branch:
        description: "(선택) 결과를 읽을 브랜치. 비우면 기본 브랜치"
        required: false
        type: string

permissions:
  contents: read
  pull-requests: write
  issues: write

jobs:
  rebuild:
    runs-on: ubuntu-latest
    env:
      ISSUE_NUM: ${{ inputs.issue_number }}
      PR_NUM: ${{ inputs.pr_number }}
    steps:
      - uses: actions/checkout@v4
        with:
          ref: ${{ inputs.branch || github.event.repository.default_branch }}
      - uses: actions/setup-python@v5
        with:
          python-version: "3.12"
      - run: pip install -q -r requirements.txt
      - name: 입력 확인
        run: |
          case "$ISSUE_NUM" in ''|*[!0-9]*) echo "::error::이슈 번호가 올바르지 않습니다."; exit 1 ;; esac
          case "$PR_NUM" in *[!0-9]*) echo "::error::PR 번호가 올바르지 않습니다."; exit 1 ;; esac
      - name: 딥리서치 형식 확인
        run: |
          DIVE="research/analysis/${ISSUE_NUM}/paper-dive.json"
          if [ -f "$DIVE" ]; then python -m harness.core paper-dive check "$DIVE"; fi
      - name: 검증된 JSON으로 오프라인 대시보드 재빌드
        run: |
          python -m harness.core bundle "research/analysis/${ISSUE_NUM}" --out "$RUNNER_TEMP/research-report-${ISSUE_NUM}"
      - name: 비공개 결과 아티팩트 업로드
        uses: actions/upload-artifact@v4
        with:
          name: research-report-${{ inputs.issue_number }}
          path: ${{ runner.temp }}/research-report-${{ inputs.issue_number }}
          overwrite: true
      - name: 연구 결과 PR 본문 다시 만들기와 Issue 안내
        if: inputs.pr_number != ''
        env:
          GH_TOKEN: ${{ secrets.GITHUB_TOKEN }}
        run: |
          RUN_URL="${{ github.server_url }}/${{ github.repository }}/actions/runs/${{ github.run_id }}"
          D="research/analysis/${ISSUE_NUM}"
          python -m harness.core pr-body result "$D/analysis.json" \\
            --execution "$D/execution-result.json" \\
            --verification "$D/verification.json" \\
            --paper-dive "$D/paper-dive.json" \\
            --artifact-name "research-report-${ISSUE_NUM}" \\
            --run-url "$RUN_URL" \\
            --out "$RUNNER_TEMP/pr.md"
          printf '\\nCloses #%s\\n' "$ISSUE_NUM" >> "$RUNNER_TEMP/pr.md"
          gh pr edit "$PR_NUM" --repo "$GITHUB_REPOSITORY" --body-file "$RUNNER_TEMP/pr.md"
          SOURCE="$(python -c "import json,sys; print(json.load(open(sys.argv[1],encoding='utf-8')).get('generated_by',''))" "$D/paper-dive.json" 2>/dev/null || true)"
          if [ "$SOURCE" = "ai-deep-dive" ]; then
            printf '선택 논문 AI 딥리서치(ELI5 6단계)를 결과 PR #%s 에 반영했습니다.\\n\\n- 새 대시보드: [실행 기록](%s)의 아티팩트 `research-report-%s`\\n' "$PR_NUM" "$RUN_URL" "$ISSUE_NUM" > "$RUNNER_TEMP/comment.md"
            gh issue comment "$ISSUE_NUM" --repo "$GITHUB_REPOSITORY" --body-file "$RUNNER_TEMP/comment.md"
          fi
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
