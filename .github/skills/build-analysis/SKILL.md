---
name: build-analysis
description: 선택 논문 사전 조사, 사람의 계획 승인, 승인 조회와 결과 코드 검사를 연결한다.
---

# STEP 03~04 연구 계획과 승인 후 분석 (Build Analysis)

## 목표
선택 논문 사전 조사와 실행 계획을 `research/analysis/<이슈 번호>/`에 분리한다. 계획을 사람이 반영한 뒤에만 승인 조회와 고정 모델 평가, 코드 검사로 이어진다.

## 단계별 규칙
Build에서는 종합 계획 최종 승인 전까지 조건과 한계만 세션에 정리한다. 아래 파일 생성은 승인 후, 개별 논문의 분석은 Merge 이후 Run의 일이다.

1. **STEP 03 (연구 조건 설계 -> GATE 2):**
   - Public·Private·Internal 제공 데모는 같은 승인 절차를 따른다. Internal에는 기관 자료를 연결하지 않는다. `/retry`는 원 Issue의 쓰기 권한을 확인하며, 개인 Public 전용 자동 배정을 전제하지 않는다.
   - Public은 승인된 제공 데모만 허용하며 GitHub Actions 방식의 Pages 활성화로 중단하지 않는다. 개별 영상, 행, 점수를 공개하거나 AI에 보내지 않는다. GATE 1은 연구자가 제출한 `[논문 분석 요청]` Issue다. `main`의 날짜별 후보 이력에서 버전 포함 ID 한 건과 링크 또는 제목을 함께 대조한다. 임상 질문은 선택 관심사다. 사전 조사에서 승인 범위 내 수행 또는 부분 가능일 때만 `paper-only.lock.yml`은 공개 논문 한 편만 읽고 원 Issue에 해설 링크를 남긴다. 임상 질문과 요약표를 보내지 않는다.
   - `paper-probing.lock.yml`은 공개 초록 한 편과 허용한 요약 정보만 사용한다. 원자료 조회나 모델 실행은 하지 않는다. 사전 조사 시작 시 공식 출처의 논문 ID와 검색 제목을 확인한다. 해설, 인용과 논문 수치는 미검증이며 사람이 원문과 대조한다. 질문 원문과 제안 분석을 구분하고 `probing.json`의 AI 설명으로 실행 범위를 변경하지 않는다.
   - 관심사가 비면 승인 조건을 제안한다. 결과 차이는 설명하되 선택이 필요한 범위 충돌, 자료 부족이나 검증 실패는 원 Issue에 사유와 대안을 안내한다. 상담 후 사람이 `/resume-approved`를 남기면 기존 범위만 재조사한다. 변경은 Builder에서 별도로 승인받는다. `/retry`는 열린 요청 Issue에서만 사용하며 같은 단계의 열린 PR이 있으면 링크를 안내한다. Cloud Agent 상담은 승인이나 실행이 아니다.
   - 비교 조건, 대상자 기준, 평가지표, **결론 낼 수 없는 한계**를 `plan.json`에 먼저 적는다.
   - 요약표에 없는 교차 분포를 미리 추정하지 않는다. 전체 합계만 봐도 일부 그룹의 건수가 너무 적어 비교 의미가 약할 가능성이 보이면, 조회 전에 비교 범위를 좁힐지 A/B/C 선택지로 먼저 의료진에게 묻는다. 결과는 집계 수치만 내보내며 작은 숫자도 가리지 않는다 (D-031).
   - 계획 PR이 머지(GATE 2)되기 전에는 사전 분석으로 넘어가지 않는다.
2. **STEP 04a (사람이 계획을 Merge한 뒤에만 실행):**
   - AI가 자유 SQL을 직접 실행하지 않는다. 사람이 승인한 쿼리 목록(`queries/`) 또는 허용 열만 쓰는 구조화 조회만 사용한다.
   - 내장 데모는 `comparison_preset`(`age`, `sex`, `view`)을 선택하면 `python -m harness.demo_model.prepare_build`가 해당 그룹의 영상 건수를 세는 SQL을 조립한다. 그 외 분석은 승인 쿼리를 별도로 준비한다.
   - 자동 실행과 수동 재시도 모두 `main`의 사람 Merge 기록과 두 계획 파일, 승인 설정과 조회 일치를 확인한다.
   - **딥다이브 범위 (D-021):** 논문의 방법론과 결과를 비교 배경으로 요약하고 *"우리 데이터와의 차이점(예: 동영상 vs 정지 영상, 추가로 필요한 피처)"*을 정리한다. 논문 모델 성능과 데모 빈도를 직접 비교하지 않는다. 매 연구마다 새 모델을 동적으로 요청하지 않고, 모델 옵션을 껐으면 `required: false`(`not_applicable`), 켰으면 Build-time에 고정한 모델 1종을 참조한다.
3. **STEP 04b (코드 검사와 결과 PR → GATE 3):**
   - 승인 조회와 선택한 모델 단계 후 코드가 Issue 번호와 조회 이름, 식별 정보 패턴을 검사한다. 이와 별도로 결과 PR에서 Copilot이 공개 초록과 승인 집계·지표를 검토한다. 최신 의견이 없으면 AI 미검토다. 수치와 해석, 근거 누락은 사람이 검토한다.
   - 결과 PR과 첫 보고서가 먼저 나온다. 이후 `선택 논문 AI 딥리서치`와 `Research report rebuild`의 갱신 여부를 확인하고 최신 보고서를 검토한 뒤에만 사람이 결과를 반영한다.

## 산출물과 검증 (Build Together)
- 합의된 STEP 03~04 실행 틀과 계약, 안전 테스트를 현재 작업 Draft PR에 누적 추가하고 `pytest` 통과를 확인한다.
  - `research/queries/*.sql` (사람이 승인하는 읽기 전용 SELECT/WITH 쿼리)
  - `.github/workflows/research-plan.yml` (GATE 1 이후 검증된 `probing.json`과 승인 설정에서 만든 `plan.json` 두 파일만 계획 PR로 제안)
  - `.github/workflows/research-run.yml` (GATE 2 계획 PR 머지(main의 `plan.json` 변경) 또는 수동 실행 시 `verify-execution` -> `fetch-data` -> `query` -> `check-publish` -> 논문 정보 정리와 실제 자동 검사를 실행하는 워크플로. 일반 조립은 `python -m harness.recommend.scaffold research/config.json`을 사용하며 PR 제목으로 이슈 번호를 추정하거나 검증 결과를 고정값으로 쓰지 않는다)
- 실제 연구 실행 시에는 GATE 2, GATE 3 PR 머지로 단계별 승인을 진행한다.
