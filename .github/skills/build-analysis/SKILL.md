---
name: build-analysis
description: STEP 03 연구 설계, STEP 04a 승인 쿼리 사전 분석, STEP 04b 독립 검증을 함께 구축한다.
---

# STEP 03~04 설계, 사전 분석, 독립 검증 구축 (Build Analysis)

## 목표
GATE 1에서 고른 연구 질문을 바탕으로 **설계(03) -> 사전 분석과 모델 실행 요청(04a) -> 독립 검증(04b)**을 `research/analysis/<이슈 번호>/`에 쌓는 구조를 만든다.

## 단계별 규칙
Build에서는 종합 계획 최종 승인 전까지 조건과 한계만 세션에 정리한다. 아래 파일 생성은 승인 후, 개별 논문의 분석은 Merge 이후 Run의 일이다.

1. **STEP 03 (연구 조건 설계 -> GATE 2):**
   - 비교 조건, 대상자 기준, 평가지표, **결론 낼 수 없는 한계**를 `plan.json`에 먼저 적는다.
   - 요약표에 없는 교차 분포를 미리 추정하지 않는다. 전체 합계만 봐도 일부 그룹의 건수가 너무 적어 비교 의미가 약할 가능성이 보이면, 조회 전에 비교 범위를 좁힐지 A/B/C 선택지로 먼저 의료진에게 묻는다. 결과는 집계 수치만 내보내며 작은 숫자도 가리지 않는다 (D-031).
   - 계획 PR이 머지(GATE 2)되기 전에는 사전 분석으로 넘어가지 않는다.
2. **STEP 04a (사전 분석과 논문 딥다이브):**
   - AI가 자유 SQL을 직접 실행하지 않는다. 사람이 승인한 쿼리 목록(`queries/`) 또는 허용 열만 쓰는 구조화 조회만 사용한다.
   - 내장 데모는 `comparison_preset`(`age`, `sex`, `view`)을 선택하면 `python -m harness.demo_model.prepare_build`가 해당 그룹의 영상 건수를 세는 SQL을 조립한다. 그 외 분석은 승인 쿼리를 별도로 준비한다.
   - 판정은 `적용 가능`, `조건부`, `불충분` 중 하나로 내린다.
   - **딥다이브 범위 (D-021):** 논문의 방법론과 결과를 비교 배경으로 요약하고 *"우리 데이터와의 차이점(예: 동영상 vs 정지 영상, 추가로 필요한 피처)"*을 정리한다. 논문 모델 성능과 데모 빈도를 직접 비교하지 않는다. 매 연구마다 새 모델을 동적으로 요청하지 않고, 모델 옵션을 껐으면 `required: false`(`not_applicable`), 켰으면 Build-time에 고정한 모델 1종을 참조한다.
3. **STEP 04b (독립 검증 -> GATE 3):**
   - 분석 에이전트와 분리된 검증 단계가 수치 일치, 근거 누락, 과장된 인과 해석 여부를 재검증한다.
   - 검증 PR이 머지(GATE 3)되면 모델 옵션 OFF 시 `build-report`로, ON 시 `build-model`로 넘긴다.

## 산출물과 검증 (Build Together)
- 합의된 STEP 03~04 실행 틀과 계약, 안전 테스트를 현재 작업 Draft PR에 누적 추가하고 `pytest` 통과를 확인한다.
  - `research/queries/*.sql` (사람이 승인하는 읽기 전용 SELECT/WITH 쿼리)
  - `.github/workflows/research-plan.yml` (GATE 1 이슈 등록 시 `plan.json` 계획 PR을 열어 GATE 2 승인을 받는 워크플로)
  - `.github/workflows/research-run.yml` (GATE 2 계획 PR 머지(main의 `plan.json` 변경) 또는 수동 실행 시 `verify-execution` -> `fetch-data` -> `query` -> `check-publish` -> 논문 정보 정리와 실제 자동 검사를 실행하는 워크플로. 일반 조립은 `python -m harness.recommend.scaffold research/config.json`을 사용하며 PR 제목으로 이슈 번호를 추정하거나 검증 결과를 고정값으로 쓰지 않는다)
- 실제 연구 실행 시에는 GATE 2, GATE 3 PR 머지로 단계별 승인을 진행한다.
