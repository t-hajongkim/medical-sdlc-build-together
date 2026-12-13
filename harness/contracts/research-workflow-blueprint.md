# 연구 실행 워크플로 표준 청사진 (Run Pipeline Blueprint)

Build Together 단계에서 `medical-sdlc-builder`가 실제 연구 실행 틀(8장 GATE 1~3)을 조립할 때 참고하는 표준 구조입니다.
이 청사진을 따르면 PR 머지 직후 Actions와 Issues에서 바로 **자유 논문 추천 -> 1편 선택(GATE 1) -> 계획 승인(GATE 2) -> 딥리서치와 고정 모델 비교 및 독립 검증(GATE 3) -> 비공개 대시보드(`index.html`)**까지 이어집니다.

## 1. `.github/ISSUE_TEMPLATE/paper-analysis.yml` (GATE 1 연구 요청 양식)
- **역할:** `research-collect.yml`이 자유롭게 추천한 논문 목록 중 의료진이 딥리서치할 **논문 1편**을 고르는 화면.
- **필수 입력 필드:**
  - `target_paper`: 추천받은 후보 논문 제목 또는 링크
  - `focus_question`: 집중해서 비교할 임상 질문과 범위 (기본값은 `research/config.json`)
- **라벨:** `["paper-analysis"]`

## 2. `.github/workflows/research-collect.yml` (STEP 02 자유 논문 조사와 추천)
- **트리거:** `workflow_dispatch` (수동 실행) + 선택적 `schedule`
- **권한:** `contents: write`, `pull-requests: write`
- **동작 순서:**
  1. `actions/checkout@v4`
  2. `research/analysis/_profile/data-profile.json`과 `research/config.json`(진료과, 학술지) 읽기
  3. 설정된 학술지(OpenAlex, arXiv 등 공개 메타데이터)에서 데이터셋에 어울리는 최신 논문을 자유롭게 조사해 `research/recommended/<날짜>/candidates.json` 생성
  4. 후보 목록 PR 열기 (자동 머지 금지, 의료진이 제목과 요약을 보고 1편 선택)

## 3. `.github/workflows/research-plan.yml` (STEP 03 연구 계획 PR -> GATE 2)
- **트리거:** `issues` (`types: [opened]`, `paper-analysis` 양식 등록) 또는 `workflow_dispatch`
- **권한:** `contents: write`, `pull-requests: write`, `issues: write`
- **동작 순서:**
  1. 이슈에서 의료진이 고른 `target_paper`와 비교 범위 파싱
  2. `research/analysis/<이슈 번호>/plan.json` 생성 (`harness/contracts/plan.schema.json` 준수, `cannot_conclude` 한계 필수)
  3. GATE 2 계획 PR 열기 -> 의료진이 한계와 비교 조건을 확인한 뒤 Merge

## 4. `.github/workflows/research-run.yml` (STEP 04~06 딥리서치, 고정 모델 비교, 독립 검증 -> GATE 3)
- **트리거:** `pull_request` (`types: [closed]`, 계획 PR 머지 시) 또는 `workflow_dispatch` (`issue_number` 입력)
- **권한:** `contents: write`, `pull-requests: write`
- **동작 순서:**
  1. **승인 실행 검증:** `python -m harness.core verify-execution data/data-source.json --plan-id ... --merge-sha ... --private ... --pages ...`
  2. **안전 데이터 연결:** `uses: ./.github/actions/fetch-data` (원본 데이터 보호 및 레포 정책 점검)
  3. **승인 쿼리와 공개 가능성 판정:**
     - `python -m harness.core query ...` (`<k` 자동 숨김) -> `analysis.json`
     - `python -m harness.core check-publish ... --min-cell-size <k>` -> `not_run` / `withheld` / `publishable` 3상태 판정
  4. **고정 모델 실행 (런타임 분기 0):**
     - 모델 ON: `bash research/scripts/prepare_model_input.sh` 실행 -> `execution-result.json`
     - 모델 OFF: `execution-result.json` (`status: "not_applicable"`) 기록
  5. **논문 딥리서치와 독립 검증:**
     - 고른 논문 1편을 깊게 조사("우리 고정 모델 결과와 비교했을 때, 이 논문을 우리 데이터에 돌리려면 어떤 데이터 열, 라벨, 연산 환경이 더 필요한지")
     - 독립 검증(`verification.json`) 생성
  6. **비공개 오프라인 대시보드 생성과 업로드:**
     - `python -m harness.core bundle research/analysis/<이슈 번호> --out "$RUNNER_TEMP/report"`
     - `uses: actions/upload-artifact@v4` (이름: `research-report-<이슈 번호>`, 비공개 아티팩트 전용)
  7. **GATE 3 검증 PR 열기:** 환자 원본 없이 검증된 JSON만 포함해 PR 생성 -> 의료진 확인 후 Merge
