---
name: build-research
description: STEP 02 진료과별 학술지 매체와 연구 선제시 기준을 설계하고, GATE 1 연구 선택 흐름을 구축한다.
---

# STEP 02 연구 선제시 구축 (Build Research)

## 목표
우리 데이터 요약표(`research/analysis/_profile/data-profile.json`)와 진료과 학술지를 대조해 **수행 가능한 연구 후보(Candidate)를 수집하고 GATE 1 연구 요청을 받는 실행 틀**을 함께 만든다. (실제 논문 대량 수집은 Build 단계가 아니라 완성된 워크플로에서 실행한다.)

## 합의할 항목 (선택형 1질문)
1. **진료과별 검색 매체 (내장 프리셋 6종 + 의사 자유 추가):** `harness/core/papers.py`에 미리 내장된 프리셋(`radiology`, `thoracic-surgery`, `cardiology`, `oncology`, `emergency-icu`, `medical-ai`)을 A/B 선택지로 먼저 제시하고, 의료진이 추가로 보고 싶은 학술지·학회·키워드를 `research/config.json`의 `extra_venues` / `extra_conferences` / `extra_keywords`에 덧붙인다. (학술지는 OpenAlex, 학회는 arXiv를 함께 조회)
2. **후보(Candidate) 출력 형식:** 기존 계약 스키마(`harness/contracts/recommendation.schema.json`)에 새 필수 필드를 임의로 추가하지 않고, 기존 필드를 사용해 `research/recommended/`에 저장되도록 구성한다.
   - 임상적 관련성 (우리 데이터 열과 맞는지)
   - 데이터 적합성 (표본 수, 라벨 유무, 요약표에 없는 교차 분포는 추정 금지)
   - 비교 관점 (논문은 비교 방법의 배경으로만 쓰고, 논문 모델 성능과 데모 빈도를 직접 비교하지 않음)
3. **논문 후보와 모델 실행의 분리 (D-021):** 추천 논문의 모델을 런타임에 그대로 복제 실행하지 않는다. 현재 환경에서 바로 못 돌리는 모델의 논문이라도 **임상적 가치가 높으면 후보에 포함**하고, 딥다이브에서 *"우리 데이터와의 차이점과 추가 필요 요건"*을 정리한다.

## 산출물과 검증 (Build Together)
- 현재 작업 Draft PR에 아래 실행 틀과 검증 테스트(`harness/tests/`)를 추가하고 `pytest` 통과를 확인한다.
  - `research/config.json` (진료과, 학술지, 비교 범위, 고정 모델 옵션 설정)
  - `.github/workflows/research-collect.yml` (Build PR 머지 직후와 정해진 주기(기본 매일)에 자동으로 후보 논문을 수집해 PR을 열고, 머지 직후 실행이면 Build PR에 결과 댓글을 남기는 워크플로. 채팅에서 대신 실행하지 않는다)
  - `.github/ISSUE_TEMPLATE/paper-analysis.yml` (GATE 1: 의료진이 후보 논문을 골라 연구를 요청하는 이슈 양식)
- 완료 후 `build-analysis`(STEP 03~04) 합의로 넘긴다.
