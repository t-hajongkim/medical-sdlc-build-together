# 연구 실행 워크플로 표준 청사진 (Run Pipeline Blueprint)

Build Together 단계에서 `medical-sdlc-builder`가 실제 연구 실행 틀(Run Pipeline)을 조립할 때 참고하는 표준 구조입니다.
YAML 4개를 백지에서 타이핑하지 말고, `research/config.json`을 작성한 뒤 **`python -m harness.core scaffold-workflows research/config.json`**을 실행하면 아래 5개 파일이 검증된 형태로 1초 만에 생성됩니다. (필요한 부분만 진료과에 맞게 미세 조정합니다.)

## 1. `.github/ISSUE_TEMPLATE/paper-analysis.yml` (GATE 1 연구 요청 양식)
- **역할:** `research-collect.yml`이 자유롭게 추천한 논문 목록 중 의료진이 딥리서치할 **논문 1편**을 고르는 화면.
- **필수 입력 필드:**
  - `target_paper`: 추천받은 후보 논문 제목 또는 링크
  - `focus_question`: 집중해서 비교할 임상 질문과 범위 (기본값은 `research/config.json`)
- **라벨:** `["paper-analysis"]`

## 2. `.github/workflows/research-collect.yml` (STEP 02 자유 논문 조사와 추천)
- **트리거:** `push` (main의 `research/config.json` 변경, 즉 Build PR 머지 직후) + `schedule` (기본 매일 `0 0 * * *` UTC, `research/config.json`의 `collect_schedule`로 변경) + `workflow_dispatch` (수동 재실행)
- **권한:** `contents: write`, `pull-requests: write`, `actions: write`
- **동시 실행:** `concurrency: research-collect`로 한 번에 하나만 실행
- **동작 순서:**
  1. `actions/checkout@v4`
  2. `research/analysis/_profile/data-profile.json`과 `research/config.json`(진료과, 학술지) 읽기
  3. 설정된 학술지(OpenAlex, arXiv 등 공개 메타데이터)에서 데이터셋에 어울리는 최신 논문을 **실제로 조회**해 `research/recommended/<날짜>/candidates.json` 생성 (빈 배열만 저장하는 스텁 금지, 후보가 0편이면 실패로 끝냄)
  4. **한국어 상세 PR 본문 생성:** `python -m harness.core pr-body candidates <candidates.json> --out "$RUNNER_TEMP/pr.md"` 실행 (후보 논문 전체 표와 GATE 1 복사용 ID 포함)
  5. 한국어 제목(`[후보 논문] ...`)과 생성된 본문(`--body-file "$RUNNER_TEMP/pr.md"`)으로 PR을 열고 **`gh pr merge --squash --delete-branch`로 main에 자동 반영** (D-026). 계획과 결과 단계가 main의 `research/recommended/**/candidates.json`에서 논문 정보를 찾기 때문이다. 같은 날 같은 내용이면 PR을 열지 않는다.
  6. 기본 토큰으로 연 PR과 머지에는 CI가 자동으로 돌지 않으므로 `gh workflow run ci.yml`을 직접 호출 (반영 성공 시 `main`, 브랜치 보호로 반영 실패 시 후보 브랜치에서 실행하고 PR을 열어 둠)
  7. `push`로 실행된 경우 머지된 Build PR에 결과 댓글 (성공: 후보 PR 링크와 다음 단계, 실패: 실패한 단계, 다음 할 일, 실행 기록 링크)
  8. **실패 처리 (D-028):** 논문 조회는 일시적 오류에 대비해 30초 뒤 1회 자동 재시도한다. 정기 수집이나 수동 실행이 실패하면 `collect-failure` 라벨 이슈를 만들고, 이미 열려 있으면 그 이슈에 댓글을 단다. 권한에 `issues: write`가 필요하다.

## 3. `.github/workflows/research-plan.yml` (STEP 03 연구 계획 PR -> GATE 2)
- **트리거:** `issues` (`types: [opened]`, `paper-analysis` 양식 등록), `issue_comment` (`types: [created]`, `/retry` 댓글) 또는 `workflow_dispatch`
- **권한:** `contents: write`, `pull-requests: write`, `issues: write`, `actions: write`
- **`/retry` 작업 (D-028):** 분석 요청 이슈(PR 아님)에 저장소 소유자, 멤버, 협업자가 첫 줄이 정확히 `/retry`인 댓글을 남기면 실행한다. main에 `research/analysis/<번호>/plan.json`이 있으면 `research-run.yml`을, 계획 PR이 열려 있으면 다시 실행하지 않고 안내만, 둘 다 없으면 `research-plan.yml`을 `gh workflow run`으로 실행하고 이슈에 댓글을 단다. `/retry`는 다시 실행만 하며, 원인은 사람이 먼저 고쳐야 한다.
- **동작 순서:**
  1. 이슈 본문 읽기(이벤트 본문, 수동 실행이면 `gh issue view` 2회 시도) 후 의료진이 고른 `target_paper`와 비교 범위 파싱
  2. `research/analysis/<이슈 번호>/plan.json` 생성 (`harness/contracts/plan.schema.json` 준수, `cannot_conclude` 한계 필수)
  3. **한국어 상세 PR 본문 생성:** `python -m harness.core pr-body plan <plan.json> --profile research/analysis/_profile/data-profile.json --out "$RUNNER_TEMP/pr.md"`
  4. 한국어 제목(`[연구 계획] ...`)과 생성된 본문으로 GATE 2 PR 열기
  5. **원본 Issue에 봇 자동 댓글 작성:** `python -m harness.core issue-comment plan --pr-number <PR번호> --pr-url <URL> --out "$RUNNER_TEMP/comment.md"` 후 `gh issue comment` 실행
  6. **실패 댓글:** 어느 단계든 실패하면 원본 Issue에 실패한 단계, 원인 종류(일시적 오류 또는 수정 필요), 다음 할 일(`/retry` 안내), 실행 기록 링크를 댓글로 단다.

## 4. `.github/workflows/research-run.yml` (STEP 04~06 딥리서치, 고정 모델 비교, 독립 검증 -> GATE 3)
- **트리거:** `push` (main의 `research/analysis/*/plan.json` 변경, 즉 계획 PR 머지) 또는 `workflow_dispatch` (`issue_number` 입력). `pull_request: closed`처럼 모든 PR에 깨어나는 트리거는 쓰지 않는다.
- **권한:** `contents: write`, `pull-requests: write`, `issues: write`
- **동작 순서:**
  0. **이슈 번호 파악 (별도 `resolve` 작업, PR 제목 사용 금지):** 이번 push에서 추가되거나 바뀐 `research/analysis/<번호>/plan.json` 경로에서 번호를 읽는다. 해당 계획이 없으면(삭제만 된 경우 등) 실패 없이 건너뛴다. 2개 이상이거나, 번호가 숫자가 아니거나, `plan.json`이 없거나, 파일 안의 `issue_number`가 경로와 다르면 중단한다. 기본값(예: 1번)으로 대신 실행하지 않는다. 수동 실행 입력도 환경 변수로만 받아 같은 검사를 한다. 실제 실행(`run` 작업)은 번호가 있을 때만 돈다.
  1. **실제 레포 공개 설정 조회 (하드코딩 금지):** GitHub API로 현재 저장소의 `private`와 `pages` 상태를 직접 읽어 `python -m harness.core verify-execution data/data-source.json --plan-id ... --merge-sha ... --private ... --pages ...` 실행
  2. **안전 데이터 연결:** `uses: ./.github/actions/fetch-data` (원본 데이터 보호 및 레포 정책 점검)
  3. **승인 쿼리와 공개 가능성 판정:**
     - `python -m harness.core query ...` (읽기 전용 집계) -> `analysis.json`
     - `python -m harness.core check-publish ...` -> `not_run` / `publishable` 판정 (작은 숫자는 가리지 않음, D-031)
  4. **고정 모델 실행 (런타임 분기 0):**
     - 모델 ON: `bash research/scripts/prepare_model_input.sh` 실행 -> `execution-result.json`
     - 모델 OFF: `execution-result.json` (`status: "not_applicable"`) 기록
  5. **선택 논문 자리 표시본과 자동 검사:**
     - `harness.core.paper_dive.write_placeholder`로 `paper-dive.json` 자리 표시본(`generated_by: placeholder`) 생성: 고른 논문의 공개 초록, `diffs`(`ok: true/false`), 나머지 후보의 Introduction 수준 소개(`other_candidates`)
     - `verification.json`에는 **실제로 수행한 검사 결과만** 기록한다. 고정값 `passed: true` 금지.
       - `v-scope`: 계획의 이슈 번호와 승인 쿼리 이름이 실행 내용과 일치하는가
       - `v-privacy`: 주민번호와 전화, 이메일 패턴이 없는가 (`bundle.scan_for_identifiers` 재사용)
       - `passed`는 위 검사가 모두 통과일 때만 `true`, 실패 항목은 `blocking_issues`에 기록
  6. **비공개 오프라인 대시보드 생성과 업로드:**
     - `python -m harness.core bundle research/analysis/<이슈 번호> --out "$RUNNER_TEMP/report"` (요약표, 후보 논문 21편, `paper-dive.json`, `figure.svg` 자동 인라인)
     - `uses: actions/upload-artifact@v4` (이름: `research-report-<이슈 번호>`, 비공개 아티팩트 전용)
  7. **한국어 상세 GATE 3 PR 열기와 Issue 댓글:**
     - `python -m harness.core pr-body result <analysis.json> --execution <execution-result.json> --verification <verification.json> --paper-dive <paper-dive.json> --artifact-name research-report-<이슈> --out "$RUNNER_TEMP/pr.md"`
     - 본문 끝에 `Closes #<이슈 번호>`를 덧붙여 결과 PR 머지 시 원본 Issue가 자동으로 닫히게 한다
     - 한국어 제목(`[연구 결과와 검증] ...`)으로 PR 생성 + `issue-comment result`로 원본 Issue에 자동 안내 댓글 작성
     - `.github/workflows/research-deep-dive.lock.yml`이 있으면 `gh workflow run research-deep-dive.lock.yml -f issue_number -f pr_number -f pr_branch`로 AI 딥리서치를 시작한다 (이 때문에 `permissions.actions: write`)
  8. **재시도와 실패 댓글 (D-028):** 저장소 설정 조회는 10초 뒤 1회, 데이터 연결(`fetch-data`)은 30초 뒤 1회 자동 재시도한다. 어느 단계든 실패하면 원본 Issue에 실패한 단계, 원인 종류, 다음 할 일, 실행 기록 링크를 댓글로 단다. 수동 실행에서 이슈 번호 확인이 실패한 경우에도 입력한 번호의 Issue에 댓글을 단다.

## 5. `.github/workflows/research-report.yml` (AI 딥리서치 뒤 PR 본문과 대시보드 재생성)
- **역할:** `workflow_dispatch` 입력 `issue_number`, 선택 `pr_number`, 선택 `branch`. `branch`(없으면 기본 브랜치)를 체크아웃해 `paper-dive check` -> `bundle` -> `upload-artifact`(덮어쓰기). `pr_number`가 있으면 `pr-body result`로 PR 본문을 다시 쓰고, AI 딥리서치 결과면 Issue에 댓글을 단다. `research-deep-dive`가 끝날 때 자동으로 부르고, 사람이 수동으로 돌려도 된다.

## 6. `.github/workflows/research-deep-dive.md` (고정 파일, gh-aw 소스 -> `.lock.yml`)
- Build 때 만들지 않고 템플릿에 들어 있다. 고치면 `gh aw compile research-deep-dive`로 `.lock.yml`을 다시 만든다 (컴파일 시 `research-report.yml`이 있어야 함).
- Copilot 엔진이 공개 논문 자료(OpenAlex, DOI, arXiv, PubMed/PMC, Europe PMC, Semantic Scholar)만 읽어 `research/analysis/<이슈>/paper-dive.json` 한 파일을 ELI5 6단계(`eli5`)와 근거(`sources`)로 채운다. 우리 데이터 원본은 읽지 않고 이미 있는 집계 JSON만 참고한다.
- safe-outputs: `push-to-pull-request-branch`(제목 `[연구 결과와 검증]` PR, 허용 파일 `paper-dive.json`만) -> `dispatch-workflow`(`research-report`).
- 형식: `harness/contracts/paper-dive.schema.json`. `generated_by: ai-deep-dive`이면 `eli5`와 `sources`가 필수.
