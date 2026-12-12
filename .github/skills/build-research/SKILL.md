---
name: build-research
description: STEP 02 진료과별 학술지 매체와 연구 선제시 기준을 설계하고, GATE 1 연구 선택 흐름을 구축한다.
---

# STEP 02 연구 선제시 구축 (Build Research)

## 목표
우리 데이터 요약표(`research/analysis/_profile/data-profile.json`)와 진료과 학술지를 대조해 **수행 가능한 연구 후보를 선제시**하는 단계를 함께 만든다.

## 합의할 항목 (선택형 1질문)
1. **진료과별 검색 매체 (추천 + 자유 추가):** 영상의학(Radiology, MICCAI, RSNA) 또는 흉부외과(JTCS, Annals of Thoracic Surgery) 기본 추천 목록을 A/B 선택지로 먼저 제시하고, 추가하고 싶은 저널이나 웹사이트가 있을 때만 받는다.
2. **후보(Candidate) 출력 형식:** 기존 계약 스키마(`harness/contracts/recommendation.schema.json`)에 새 필수 필드를 임의로 추가하지 않고, 기존 필드를 사용해 `research/recommended/`에 저장한다.
   - 임상적 관련성 (우리 데이터 열과 맞는지)
   - 데이터 적합성 (표본 수, 라벨 유무, 요약표에 없는 교차 분포는 추정 금지)
   - 비교 관점 (논문은 비교 방법의 배경으로만 쓰고, 논문 모델 성능과 데모 빈도를 직접 비교하지 않음)
3. **논문 후보와 모델 실행의 분리 (D-021):** 추천 논문의 모델을 런타임에 그대로 복제 실행하지 않는다. 현재 환경에서 바로 못 돌리는 모델의 논문이라도 **임상적 가치가 높으면 후보에 포함**하고, 딥다이브에서 *"우리 데이터와의 차이점과 추가 필요 요건"*을 정리한다.

## 산출물과 검증
- 합의가 끝나면 현재 작업 Draft PR에 STEP 02 코드와 `research/recommended/` 출력 검증 테스트(`harness/tests/`)를 추가하고 pytest 통과를 확인한다. (팀 비동기 요청 시에만 `build-step.yml` 이슈 사용)
- 이어서 추천 후보 표를 의료진에게 보여 주고 `build-analysis`(STEP 03) 합의로 넘긴다.
