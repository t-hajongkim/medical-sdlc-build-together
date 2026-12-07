---
name: build-research
description: STEP 02 진료과별 학술지 매체와 연구 선제시 기준을 설계하고, GATE 1 연구 선택 흐름을 구축한다.
---

# STEP 02 연구 선제시 구축 (Build Research)

## 목표
우리 데이터 요약표(`research/analysis/_profile/data-profile.json`)와 진료과 학술지를 대조해 **수행 가능한 연구 후보를 선제시**하는 단계를 함께 만든다.

## 합의할 항목
1. **진료과별 검색 매체:** 영상의학(Radiology, MICCAI 등) vs 흉부외과(JTCS, Annals of Thoracic Surgery 등)처럼 실제로 읽는 학술지와 학회 목록을 설정 파일로 정한다.
2. **추천 출력 형식:** 추천 결과는 `research/recommended/`에 저장하며 아래 3가지를 반드시 분리해 적는다.
   - 임상적 관련성 (우리 데이터 열과 맞는지)
   - 데이터 적합성 (표본 수와 라벨 유무)
   - 현재 실행 가능성 (Actions CPU 가능 vs GPU/Foundry 필요)
3. **실행 불가 모델 원칙:** 현재 환경에서 바로 못 돌리는 모델이라도 추천 목록에서 빼지 않고, 필요한 인프라를 함께 안내한다.

## 산출물과 검증
- `build-step.yml` 이슈를 만들어 Cloud Agent에 할당 (`One Stage -> One Issue -> One PR`)
- `research/recommended/` 출력 계약 검증 테스트를 `harness/tests/`에 추가하고 pytest 통과 확인
- GATE 1에서 의료진이 연구 주제 1개와 핵심 질문 1문장을 고정하면 `build-analysis`로 넘긴다.
