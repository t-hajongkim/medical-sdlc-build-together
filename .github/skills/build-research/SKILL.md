---
name: build-research
description: STEP 02 진료과별 학술지 매체와 연구 선제시 기준을 설계하고, GATE 1 연구 선택 흐름을 구축한다.
---

# STEP 02 연구 선제시 구축 (Build Research)

## 목표
우리 데이터 요약표(`research/analysis/_profile/data-profile.json`)와 진료과 학술지를 대조해 **수행 가능한 연구 후보(Candidate)를 수집하고 GATE 1 연구 요청을 받는 실행 틀**을 함께 만든다. (실제 논문 대량 수집은 Build 단계가 아니라 완성된 워크플로에서 실행한다.)

## 합의할 항목 (선택형 1질문)
각 답은 세션 임시 합의다. 기존 선택은 복원하고 미정인 항목만 아래 순서로 **서로 다른 턴**에 묻는다. 상황과 추천 이유를 한 줄씩 붙인다.

1. **진료과:** 연구 목적과 맞는 기본 목록을 추천한다. 예: A. 영상의학과 / B. 공통 의료 AI / C. 다른 과 직접 입력. `harness/core/papers.py`의 `radiology`, `thoracic-surgery`, `cardiology`, `oncology`, `emergency-icu`, `medical-ai` 중 실제로 맞는 목록을 사용한다.
2. **키워드:** 연구 질문과 관련된 검색어를 보여 주고 A. 기본 유지 / B. 한 줄 추가 중 고른다.
3. **학술지:** 기본 학술지 이름을 보여 주고 A. 유지 / B. 추가를 묻는다.
4. **학회:** 기본 학회 목록을 따로 보여 주고 A. 유지 / B. 추가를 묻는다. 검색어에 포함해도 모든 발표가 수집되는 것은 아니다.
5. **수집 일정:** A. 매일 09:00 KST(아침에 새 후보 확인) / B. 다른 주기·시각. 한국 시각을 UTC로 변환해 요일 이동까지 대조한다. 정시 도착을 보장하지 않는다.

종합 계획에는 `resolve_search_plan` 기준으로 합쳐진 실제 목록을 표시한다. Mermaid를 포함한 계획의 명시적 최종 승인 후에만 `research/config.json`에 `specialty`, `preset`, `research_question`, `extra_keywords`, `extra_venues`, `extra_conferences`(추가분은 문자열 배열), `collect_schedule`(기본 `0 0 * * *`)을 반영한다. 기존 `keywords`, `venues`, `conferences`와 다른 설정을 덮어쓰지 않는다.

## 후보 기준
개인·조직 모두 신규 후보에 gh-aw Copilot 자동 사전 검토를 시도한다. 허용된 열 이름과 모델 구분, 공개 논문 정보만 검토 입력에 넣는다. 실패 시 미검토 사유와 분석 요청 링크를 유지하고, 필요하면 별도 Cloud agent 검토 Issue에서 보완한다. `[후보 사전 검토]`는 GATE 1이 아니다.

1. **후보(Candidate) 출력 형식:** 기존 계약 스키마(`harness/contracts/recommendation.schema.json`)에 새 필수 필드를 임의로 추가하지 않고, 기존 필드를 사용해 `research/recommended/`에 저장되도록 구성한다.
   - 임상적 관련성 (우리 데이터 열과 맞는지)
   - 데이터 적합성은 허용된 열 이름과 모델 구분만으로 설명한다. 표본 수나 누락률을 후보 검토에 보내지 않는다. 승인한 집계 범위나 교차 분포를 추정하지 않는다.
   - 제안 질문은 쉬운 말로 하나만 쓴다. 예: “흉부 X선 촬영 방향에 따라 소견 없음의 비율에 차이가 있나요?” 편향을 전제하거나 라벨 빈도와 모델 성능을 직접 비교하지 않는다.
   - 비교 관점 (논문은 비교 방법의 배경으로만 쓰고, 논문 모델 성능과 데모 빈도를 직접 비교하지 않음)
2. **논문 후보와 모델 실행의 분리 (D-021):** 추천 논문의 모델을 런타임에 그대로 복제 실행하지 않는다. 현재 환경에서 바로 못 돌리는 모델의 논문이라도 **임상적 가치가 높으면 후보에 포함**하고, 딥다이브에서 *"우리 데이터와의 차이점과 추가 필요 요건"*을 정리한다.

## 산출물과 검증 (Build Together)
- 현재 작업 Draft PR에 아래 실행 틀과 검증 테스트(`harness/tests/`)를 추가하고 `pytest` 통과를 확인한다.
  - `research/config.json` (진료과, 학술지, 비교 범위, 고정 모델 옵션 설정)
  - `.github/workflows/research-collect.yml`은 설정이 `main`에 반영된 직후와 설정한 주기에 OpenAlex, arXiv, PubMed를 검색한다. 첫 결과는 구축 PR 댓글에서 확인한다. 신규 없음과 조회 실패를 구분한다. 새 후보 PR은 자동 반영을 시도하며 실패하면 직접 검토하고 반영해야 한다. 채팅에서 대신 실행하지 않는다.
  - `.github/ISSUE_TEMPLATE/paper-analysis.yml` (GATE 1: 의료진이 후보 논문을 골라 연구를 요청하는 이슈 양식)
- 승인 전에는 `build-analysis`의 비교 조건과 한계만 계획에 반영한다. 조립 후에는 설정과 생성된 수집 일정·이슈 양식을 대조한다. Merge 이후 추가 채팅 없이 추천 → 의료진 선택 Issue → 계획·결과 PR로 이어지도록 안내한다.
