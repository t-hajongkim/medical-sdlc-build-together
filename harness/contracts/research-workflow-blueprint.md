# 연구 실행 워크플로 표준 청사진 (Run Pipeline Blueprint)

Build Together 단계에서 `medical-sdlc-builder`가 실제 연구 실행 틀(Run Pipeline)을 조립할 때 참고하는 표준 구조입니다.
계획 승인 후 일반 조립은 `research/config.json`을 작성한 뒤 **`python -m harness.recommend.scaffold research/config.json`**으로 요청 양식과 워크플로 5개를 생성합니다. 내장 데모는 `python -m harness.demo_model.prepare_build`로 같은 틀을 생성합니다.
기존 `scaffold-workflows`만 직접 실행하면 D-036 수집과 D-037 사전 조사·승인 확인이 빠지므로 일반 조립 명령을 대신할 수 없습니다.

## 1. `.github/ISSUE_TEMPLATE/paper-analysis.yml` (GATE 1 연구 요청 양식)
- **역할:** `research-collect.yml`이 자유롭게 추천한 논문 목록 중 의료진이 딥리서치할 **논문 1편**을 고르는 화면.
- **필수 입력 필드:**
  - `candidate_id`: 버전 포함 원본 후보 ID
  - `target_paper`: 추천받은 후보 논문 제목 또는 링크
- **선택 관심사:** `focus_question`은 직접 연 양식에서는 예시만 표시한다. 추천 링크는 승인 비교와 논문의 관련성이 확인될 때만 승인 질문을 채운다. 빈칸과 `_No response_`, 자유 입력을 허용한다. 공개 논문 해설은 질문과 무관하며 실제 계획은 `research/config.json`의 승인 질문만 사용한다.
- **선택 항목:** `perspective`, `extra_request`는 설명 관점을 정하는 고정 선택지다. 과거 3항목 요청도 지원한다.
- **라벨:** `["paper-analysis"]`

## 2. `.github/workflows/research-collect.yml` (STEP 02 자유 논문 조사와 추천)
- **트리거:** `push` (main의 `research/config.json` 변경, 즉 Build PR 머지 직후) + `schedule` (기본 매일 `0 0 * * *` UTC, `research/config.json`의 `collect_schedule`로 변경) + `workflow_dispatch` (수동 재실행)
- **권한:** `contents: write`, `pull-requests: write`, `actions: write`
- **동시 실행:** `concurrency: research-collect`로 한 번에 하나만 실행
- **동작 순서:**
  1. `actions/checkout@v4`
  2. `research/analysis/_profile/data-profile.json`과 `research/config.json`(진료과, 학술지) 읽기
  3. `python -m harness.recommend --limit "$LIMIT"`로 OpenAlex, arXiv, PubMed에서 실제 조회한다. 문헌 유형·제목과 PubMed `ErratumFor`로 확인한 정정문은 편수 제한과 AI 검토 전에 제외한다. `ErratumIn`만 있는 원 논문은 유지한다. 기존 DOI, ID, 제목을 제외한다. 정상 조회 후 신규 없음은 PR 없이 종료하고, 일부 실패에 신규도 없으면 수집 실패로 알린다.
  4. 신규가 있으면 개인·조직 모두 `recommend-review.lock.yml`(gh-aw Copilot)에 허용된 입력만 아티팩트로 전달한다. `python -m harness.recommend --pr-body "$RUNNER_TEMP/pr.md"`로 응답과 출처를 대조하고 한국 날짜별 `research/recommended/<날짜>/candidates.json`에 추가한다. 미검토 시 별도 Cloud agent 검토 Issue 링크와 이유를 제공한다. 후보마다 GATE 1 양식을 사전 입력한다.
  5. 한국어 제목(`[후보 논문] ...`)과 생성된 본문(`--body-file "$RUNNER_TEMP/pr.md"`)으로 PR을 연다. 같은 날 같은 내용이면 PR을 열지 않는다.
  6. 기본 토큰의 PR 이벤트가 없을 수 있어 `harness.recommend.candidate_ci`로 후보 브랜치의 `ci.yml`을 직접 호출한다. 반환된 실행 ID와 최신 head SHA에 해당하는 `test` 성공을 확인한다. 별도 `pull_request` CI가 등록됐다면 그 검사도 통과해야 한다. 직접 호출은 PR 전용 보호 경로 검사를 실행하지 않는다. 조회 오류, 검사 누락·실패·취소, 15분 시간 초과, head 변경 시 PR을 열어 둔다. 통과 시에만 `gh pr merge --squash --delete-branch --match-head-commit`으로 검사한 커밋을 반영하고 `main` CI를 추가 호출한다.
     `pull_request`의 `action_required`는 실패가 아니다. 수집 실행에 후보 PR 번호, head SHA와 두 검사 ID를 묶어 승인 대기를 기록한다. 권한자가 후보 PR에서 `Approve workflows to run`을 누른 뒤 `candidate-resume.yml`은 원래 수집 실행의 대기 기록과 현재 main, 후보 변경 범위, 최신 검사 성공을 다시 확인한다. 중복, 변경, 누락이나 실패 시 자동 반영하지 않는다. 후보 브랜치 코드를 실행하거나 승인하지 않는다.
     검사나 승인 재개 중 사람이 먼저 반영하면 같은 저장소의 후보 PR 번호, 브랜치, 최신 head SHA와 병합 커밋의 `main` 포함 여부를 확인한다. 확인되면 자동 병합과 후속 호출을 반복하지 않는다. PR 병합 기록 조회는 `merge_commit_sha`를 제공하는 `2022-11-28` API를 사용한다.
  7. `push`로 실행된 경우 머지된 Build PR에 수집 시작, 후보 PR과 검사 진행, 결과 댓글 (성공: 후보 PR 링크와 다음 단계, 실패: 실패한 단계, 다음 할 일, 실행 기록 링크)
     자동 병합 후 또는 신규 후보가 없을 때 기존 `recommend-inbox.yml`을 호출한다. 수동 병합은 `main`의 날짜별 후보 파일 변경으로 같은 작업을 실행한다. 추천함은 실행 경로와 관계없이 직렬로 동기화한다. 실제 병합된 후보 PR만 대상으로 본문과 PR별 이력 댓글을 복원하며, AI 호출과 연구 요청 제출은 하지 않는다.
  8. **실패 처리 (D-028):** 논문 조회는 일시적 오류에 대비해 30초 뒤 1회 자동 재시도한다. 정기 수집이나 수동 실행이 실패하면 `collect-failure` 라벨 이슈를 만들고, 이미 열려 있으면 그 이슈에 댓글을 단다. 권한에 `issues: write`가 필요하다.

## 3. `.github/workflows/research-plan.yml` (STEP 03 연구 계획 PR -> GATE 2)
- **최초 배정:** 개인 Public 제공 데모의 새 요청에서만 별도 사용자 인증으로 Copilot을 담당자에 추가한다. 배정 결과를 확인한 후 시작 댓글을 작성한다. 배정 전용 검토 PR을 계획으로 사용하지 않는다. 상담과 승인에는 배정 인증을 사용하지 않는다.
- **하위 실행 확인:** 사전 조사, 공개 해설, 상담을 각각 한 번 요청한다. 초기 404와 일시적인 429, 5xx만 같은 실행 번호로 5초 간격, 최대 60초 재조회한다. 조회 실패와 하위 실행 종료를 구분하고 검증 전에는 진행하지 않는다.
- **트리거:** `issues` (`types: [opened]`, `paper-analysis` 양식 등록), `issue_comment` (`types: [created]`, `/retry`, `/resume-approved` 또는 `@copilot `으로 시작하는 댓글) 또는 `workflow_dispatch`
- **권한:** `contents: write`, `pull-requests: write`, `issues: write`, `actions: write`
- **`/retry` 작업 (D-028):** 소유자·멤버·협업자가 열린 요청 Issue 첫 줄에 `/retry`를 남기면 같은 번호의 작업을 직렬화한다. 해당 단계의 열린 계획·결과 PR은 링크만 안내한다. `main`에 계획이 있으면 `research-run.yml`의 승인 확인부터, 없으면 같은 작업에서 사전 조사부터 다시 시작한다.
- **순차 경로:** `probing assess`는 실제 비교 기준 충돌을 보류한다. AI가 연관성을 범위 밖·미확인으로 평가하거나 수행 가능성을 추가 준비·판단 불가로 평가하면 원 Issue와 계획 PR에 경고와 이유를 남긴다. 경고만으로는 해설, 계획 제안이나 승인 후 검증을 중단하지 않는다. `paper-only.lock.yml`에는 공개 ID, 제목, URL, 초록만 전달한다. 표시 형식과 공개 안전을 확인한 해설을 `probing.json`의 `public_paper`에 보존한다. 해설 실패 시 계획 PR을 열지 않는다.
- **변경 재개:** 보류 기록과 원문 지문, 쓰기 권한자의 수정되지 않은 명시적 댓글, `[Build #이슈번호:댓글번호:열]` 형식의 변경 PR과 사람의 `main` 병합(`pull_request.closed`)을 대조한다. 변경 전후 설정·허용 파일·표준 생성본을 검사하고 같은 Issue에서 다시 조사한다. 변경 PR은 연구 계획 승인이 아니다.
- **후속 대화:** 열린 연구 Issue의 쓰기 권한자 `@copilot ` 질문은 `consult`에서 `gh aw compile paper-consult --strict`로 생성한 `paper-consult.lock.yml`을 호출한다. 질문 원문 대신 분류와 공개 논문, 승인 범위만 전달하고 응답과 원 댓글을 검증해 같은 Issue에 게시한다. 명시적인 기존 범위 재개는 `plan`, 모호한 진행 요청과 명시적 비교 변경은 `conversation`에서 처리한다. 사용자 인증을 확인한 변경 요청만 Agent tasks API로 위임한다. PR 댓글은 GitHub의 기본 Cloud Agent 기능을 사용한다. [설정과 한계](../../instructions-run.md#cloud-agent)를 따른다.
- **동작 순서:**
  1. 저장소 공개 범위와 Pages 정책(개인 Public 실습은 승인된 제공 `demo-postgres`와 GitHub Actions 방식 Pages 또는 미설정만 허용, 실행 권한 검사 유지), 원 Issue를 확인한다. `harness.recommend.probing request`가 날짜별 `candidates.json`에서 후보 ID 하나와 정확한 링크 또는 제목을 대조한다. 초록·요약표·승인 범위가 부족하면 중단한다.
  2. `paper-probing.md`를 `gh aw compile paper-probing`으로 컴파일한 `paper-probing.lock.yml`에 실행·시도 번호만 보낸다. 입력 파일에는 공개 논문 1편, 공개 제안 질문(해당 시), 선택지, 허용 열·역할·누락률·전체 건수·대상자 수·허용 단위·모델 구분만 담는다. 원자료, 기관명, 자유 입력, 실제 분포값, 사용자 모델명은 제외한다.
  3. `probing publish`가 최신 요청, 후보 ID·URL, 열, 범위와 한국어 형식을 대조한다. 의미와 임상 타당성은 사람이 확인한다. 예상과 다른 결과만으로 중단하지 않는다. 범위 선택이 필요하거나 자료 부족, 미확인, 검증 실패면 계획 없이 원 Issue에 사유와 대안을 안내한다. `/resume-approved`는 쓰기 권한자의 원 Issue 댓글을 다시 대조한 뒤 기존 승인 기준으로만 재조사한다. 댓글 번호를 계획 근거에 보존한다. 이미 반영된 계획은 이 명령으로 실행하지 않는다.
  4. 가능 범위에 한해 `research/analysis/<번호>/probing.json`(설명·근거)과 `plan.json`(기존 계약, 승인 설정만 사용)을 계획 PR로 제안한다. 비교표와 그림, 예상 시각화, 수정·승인 방법을 표시한다. 원 Issue의 시작 기록은 보존하고 별도 댓글에 계획 PR 링크, 실행 기록과 사람의 승인 조건을 남긴다. 보류 시 사유와 다음 행동을 안내하고 실패는 중단으로 구분한다. 자동 Merge하지 않는다.
  5. 일반 조립은 `research_question`, `comparison`(name, column, values), `metrics`, `query_name`, `fixed_model`과 해당 승인 파일이 필요하다. 데모는 프리셋 기준 지표만 사용한다. `none`은 모델 점수가 없다. 승인하지 않은 임의 질문은 별도 Build로 돌린다.

## 4. `.github/workflows/research-run.yml` (STEP 04~06 승인 집계와 고정 모델 평가, 코드 검사 및 사람 검토 → GATE 3)
- **트리거:** `push` (main의 `research/analysis/*/plan.json` 변경, 즉 계획 PR 머지) 또는 `workflow_dispatch` (`issue_number` 입력). 선택 입력 `review_pr`가 있으면 본 분석과 결과 게시를 건너뛰고 최신 main에서 독립 검토만 수행한다. `pull_request: closed`처럼 모든 PR에 깨어나는 트리거는 쓰지 않는다.
- **권한:** `contents: write`, `pull-requests: write`, `issues: write`
- **동작 순서:**
  0. **이슈 번호 파악 (별도 `resolve` 작업, PR 제목 사용 금지):** 이번 push에서 추가되거나 바뀐 `research/analysis/<번호>/plan.json` 경로에서 번호를 읽는다. 해당 계획이 없으면(삭제만 된 경우 등) 실패 없이 건너뛴다. 2개 이상이거나, 번호가 숫자가 아니거나, `plan.json`이 없거나, 파일 안의 `issue_number`가 경로와 다르면 중단한다. 기본값(예: 1번)으로 대신 실행하지 않는다. 수동 실행 입력도 환경 변수로만 받아 같은 검사를 한다. 실제 실행(`run` 작업)은 번호가 있을 때만 돈다.
  1. **승인 재확인:** 자동·수동 모두 `probing verify`에서 `main` 계획 반영 커밋의 연결 PR, 사람 Merge, 두 파일 추가, 요청·설정·조회·요약표와 계획 일치를 확인한다. 선택 후보 날짜의 목록으로 후속 논문 소개를 만든다. GitHub API로 현재 저장소의 `private`와 `pages` 상태를 직접 읽어 `python -m harness.core verify-execution data/data-source.json --plan-id ... --merge-sha ... --private ... --pages ...` 실행
  2. **안전 데이터 연결:** `uses: ./.github/actions/fetch-data` (원본 데이터 보호 및 레포 정책 점검)
  3. **승인 쿼리와 공개 가능성 판정:**
     - `python -m harness.core query ...` (읽기 전용 집계) -> `analysis.json`
     - `python -m harness.core check-publish ...` -> `not_run` / `publishable` 판정 (작은 숫자는 가리지 않음, D-031)
  4. **고정 모델 실행 (런타임 분기 0):**
     - 모델 ON: `bash research/scripts/prepare_model_input.sh` 실행 -> `execution-result.json`
     - 모델 OFF: `execution-result.json` (`status: "not_applicable"`) 기록
  5. **선택 논문 자리 표시본과 자동 검사:**
     - `harness.core.paper_dive.write_placeholder`로 `paper-dive.json` 자리 표시본(`generated_by: placeholder`) 생성: 고른 논문의 공개 초록, `diffs`(`ok: true/false`), 나머지 후보의 Introduction 수준 소개(`other_candidates`)
     - `verification.json`에는 **실제로 수행한 검사 결과만** 기록한다. 고정값 `passed: true` 금지. 독립 AI 검증이 아니며 수치, 근거, 해석은 사람이 검토한다.
       - `v-scope`: 계획의 이슈 번호와 승인 쿼리 이름이 실행 내용과 일치하는가
       - `v-privacy`: 주민번호와 전화, 이메일 패턴이 없는가 (`bundle.scan_for_identifiers` 재사용)
       - `passed`는 위 검사가 모두 통과일 때만 `true`, 실패 항목은 `blocking_issues`에 기록
  6. **논문 해설과 독립 검토 후 오프라인 결과 사전 점검:**
     - `paper-only.lock.yml`과 `result-review.lock.yml`을 병렬로 호출한다. 공개 논문과 검토용 승인 집계 입력은 분리하며 각 실행의 응답을 대조한다. 제공 데모에서만 실패한 작업을 해설 미완료 또는 AI 미검토로 표시한다.
     - `python -m harness.core bundle research/analysis/<이슈 번호> --out "$RUNNER_TEMP/report"` (검사한 결과 파일과 논문 설명을 묶는다. 후보 수는 고정하지 않는다.)
     - 이 임시 묶음은 업로드하지 않는다. 내부 검증용 전달 파일은 별도로 보존한다.
  7. **한국어 상세 GATE 3 PR 열기와 Issue 댓글:**
     - `python -m harness.core pr-body result <analysis.json> --execution <execution-result.json> --verification <verification.json> --paper-dive <paper-dive.json> --out "$RUNNER_TEMP/pr.md"`
     - 본문 끝에 `Closes #<이슈 번호>`를 덧붙여 결과 PR 머지 시 원본 Issue가 자동으로 닫히게 한다
     - 한국어 제목(`[연구 결과와 검증] ...`)으로 PR 생성 + `issue-comment result`로 원본 Issue에 자동 안내 댓글 작성
     - 최종본으로 `gh pr create`를 한 번 호출한다. 응답이 불명확하면 같은 브랜치와 커밋의 열린 PR만 조회한다. PR 생성 뒤 별도 해설 커밋은 하지 않는다.
  8. **재시도와 실패 댓글 (D-028):** 저장소 설정 조회는 10초 뒤 1회, 데이터 연결(`fetch-data`)은 30초 뒤 1회 자동 재시도한다. 요청 Issue가 확인된 뒤 실패하면 해당 Issue에 단계, 다음 행동과 실행 링크를 안내한다. 번호를 확인하지 못한 경우 Actions 기록을 확인한다.
  9. **본 분석 독립 AI 검토 (D-038):** 6단계에서 선택한 공개 초록, 승인 집계(`comparison_group` 또는 승인 비교 열과 `n_records`), 고정 모델의 그룹별 표본 수와 허용 지표만 검토한다. 임의 그룹명은 순번으로 대체한다. 응답은 요청 지문, 논문 ID와 URL, 승인 집계와 평가 수치, 해석과 한계별 의견의 형식을 대조한다. 결과 PR에 해당 버전의 참고 의견만 게시한다. 누락, 실패, 변경은 미검토다. `verification.json`, 논문 단독 딥리서치, 결과 열람과 분리하며 자동 승인하지 않는다.
     - 논문 식별자는 최상위 `id`, `url` 또는 `paper` 안의 같은 두 키만 허용한다. 중복·혼용은 거부한다. 검토 전용 실행은 요청과 게시 전에 계획 승인과 입력을 재검증하고 원 실행의 자동 생성 커밋부터 현재 PR까지 검토 대상 파일을 대조한다. Atlas는 본 분석과 검토 전용 실행을 구분하고 최신 회차의 작업과 의견을 연결한다.

## 5. `.github/workflows/research-report.yml` (AI 딥리서치 뒤 PR 본문과 대시보드 재생성)
- `workflow_dispatch`는 `issue_number`, 선택 `pr_number`, 선택 `branch`를 받아 `paper-dive check`와 `bundle` 검사 후 결과 PR을 갱신한다. 이때는 다운로드를 제공하지 않는다.
- `main`에 사람이 결과 PR을 반영하면 별도 `final` 작업이 해당 연구의 근거와 반영 기록을 확인한다. `actions/upload-artifact@v4`로 `research-report-<이슈 번호>`에 `index.html` 하나만 7일간 저장하고 원 Issue에 안내한다. Pages 작업이나 추천함 조회에 의존하지 않는다.
- `research-atlas.yml`은 개인 Public 제공 데모에서 데이터 선택과 요약표 반영을 확인하고 첫 후보 반영부터 공개 논문과 정해진 진행 상태를 표시한다. 계획과 결과의 반영을 확인한 뒤에만 연구별 공개 집계를 같은 사이트에 추가한다. GitHub Actions Pages 배포 성공 후 추천함과 원 Issue에 링크를 알린다.
  후보·계획·결과의 수동 병합은 PR 종료가 아니라 `main`의 `push`로 감지한다. 자동 병합으로 `push` 이벤트가 발생하지 않을 때는 `Research collect` 또는 `Candidate CI resume` 완료 후 `main`을 확인한다. 게시할 화면이 준비된 `deploy` 작업만 대기열에 넣어 무관한 실행이 기존 게시 대기를 취소하지 않도록 한다.
  연구 Issue 생성·재개는 `issues`로 감지한다. 기본 토큰으로 만든 PR의 이벤트가 생략되거나 검사 승인을 기다려도 후보·계획·결과 생성 작업이 직접 `main`의 Atlas를 호출한다. `research-atlas-pr.yml`은 같은 저장소의 관련 PR 생성·재개만 감지하고 자동 생성과 중복되지 않게 한다. PR 코드를 체크아웃하지 않고 고정된 `main` 갱신만 요청한다. 화면 생성은 순차 처리하며 PR 검토 상태와 사람이 반영한 결과를 구분한다.
- Private 웹 게시에는 제공 데모 전용 이력과 접근 제한이 필요하다. Pages 배포용 임시 묶음은 결과 파일로 안내하지 않는다.

## 6. `.github/workflows/research-deep-dive.md` (고정 파일, gh-aw 소스 -> `.lock.yml`)
- Build 때 만들지 않고 템플릿에 들어 있다. 고치면 `gh aw compile research-deep-dive --strict`로 `.lock.yml`을 다시 만든다. 실행할 때는 조립된 `research-report.yml`이 필요하다.
- 워크플로 이름(`name`)은 고정한다. 이슈 번호 같은 실행 시점 값은 `run-name`에만 넣는다. `name`에 식을 넣으면 GitHub가 작업을 시작하기 전에 파일을 거부한다.
- Copilot 엔진이 공개 논문 자료(OpenAlex, DOI, arXiv, PubMed/PMC, Europe PMC, Semantic Scholar)를 읽어 `research/analysis/<이슈>/paper-dive.json`에 [0]~[6] 해설(`overview5`, `eli5`, `paper_results`)과 근거(`sources`)를 적는다. 우리 데이터 원본은 읽지 않고 이미 있는 집계 JSON만 참고한다.
- `probing request`에서 공개 ID만 OpenAlex, PubMed 또는 arXiv에 보내 존재와 검색 제목을 확인한다. 링크 선택도 같은 절차를 거친다. 제목은 유니코드 표기, 대소문자와 연속 공백을 정리해 비교한다. 조회 장애와 ID 누락, 제목 차이를 구별하고 이후 단계는 해시로 고정한 같은 요청을 사용한다.
- **AI 해설·인용·논문 수치는 미검증이다.** 발췌, 페이지, 수치나 비교표를 원문과 대조하거나 자동 보완하지 않는다. 표시할 수 없는 선택 항목은 제외한다. 필수 해설 구조, 개인정보와 출력 안전, 승인 조회·모델 평가 수치 확인 및 사람의 승인은 그대로 유지한다.
- arXiv 정규 주소는 실행기가 공개 PDF 앞 30쪽까지 준비하고, 실패하면 공개 초록을 시도한다. AI는 준비된 자료와 기존 초록, 사용 가능한 경우 `web_fetch`를 참고해 `publish_dive`에 문서 하나만 제출한다. 본문과 초록을 모두 읽지 못하면 중단한다. AI에게 브랜치 쓰기나 보고서 호출 도구를 주지 않는다.
- 기본 브랜치의 `harness/publish_dive.py`가 결과 PR과 이슈, 선택 논문, AI 형식을 검증한다. PR 전체 이력을 패치로 보내지 않고 해당 이슈의 기존 `paper-dive.json`만 교체한다. 새 커밋의 부모와 단일 변경, PR 최신 커밋이 일치해야 `research-report`를 호출한다. 미제출·거부 시 `verify_delivery`가 실패한다.
- 전달 중 URL 가림으로 JSON이 깨지지 않도록 `sources`에는 공개 근거 URL의 SHA-256인 `source_id`와 `label`을 제출한다. 동일 출처를 재확인한 뒤 기존 URL 계약으로 검증한다. 문서 JSON 구문 오류에만 최초 시도에서 한 번 `retry_sha`로 대상 커밋을 고정해 새 문서를 요청한다. 잘린 내용을 보충하거나 게시·보고서 쓰기를 재시도하지 않는다.
- 형식: `harness/contracts/paper-dive.schema.json`. `generated_by: ai-deep-dive`이면 `eli5`와 `sources`가 필수.
