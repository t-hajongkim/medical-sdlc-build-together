---
name: build-model
description: STEP 05 Build-time 고정 모델 1종(Actions CPU Custom 또는 Azure Foundry) 확정, 1회 연결 점검, 데이터 변환 스크립트(.sh) 생성을 구축한다.
---

# STEP 05 고정 모델과 변환 스크립트 구축 (Build Model, 선택 옵션)

## 목표
Build-time 채팅에서 확정한 **고정 모델 1종**과 **데이터-모델 변환·세팅 스크립트(`.sh`)**를 미리 연결해, 런타임 분기 없이 안정적으로 실행되는 경로를 구축한다. (모델 옵션을 `none`으로 선택한 연구는 이 단계를 건너뛰고 `not_applicable`로 기록한다.)

## 합의할 항목 (Build-time 1회 고정, D-021)
1. **고정 모델 1종 선택 및 1회 연결 점검:**
   - **실습 해피 패스 (추천 A):** 템플릿에 미리 내장된 기본 데모 모델(`harness/demo_model/baseline.py`, GitHub Actions CPU)을 고정하고, `harness/demo_model/prepare_model_input.sh`를 참고해 `research/scripts/prepare_model_input.sh`를 스키마에 맞게 세팅한다.
   - **원칙 (연구자 지참 B):** 실제 연구에서는 연구자 본인이 쓸 모델(Actions CPU Custom 또는 Azure AI Foundry)을 가져온다.
   - **모델 미적용 (C):** 모델 없이 문헌 딥다이브와 승인 집계만 진행할 때는 `not_applicable`로 기록한다.
   - 채팅 단계에서 `python -m harness.core check-target <target>`으로 연결 가능 여부를 **1회 사전 점검**하고, 런타임에서는 모델/환경 분기를 하지 않는다.
   - 모델이나 데이터 스키마가 바뀌면 런타임에서 분기하지 않고 채팅으로 새 파이프라인을 다시 생성한다.
2. **데이터-모델 변환 스크립트(`.sh`) 사전 생성:**
   - 고정된 입력 데이터 스키마(`data-profile.json`)와 고정된 모델의 입력 포맷을 맞추는 컨버터 스크립트(`research/scripts/prepare_model_input.sh`)를 Build-time에 생성한다.
   - 스크립트에는 `set -euo pipefail`을 포함하고, 비밀번호·토큰·원본 환자 데이터를 하드코딩하지 않는다.
3. **조건별 실행과 재현성:**
   - 의존성 버전을 고정하고, 모델 가중치 출처와 라이선스를 명시한다.
   - 원 논문 모델 대신 우리 고정 모델을 실행하는 것이므로, 원 논문 재현이 아니라 **우리 고정 모델 결과와 논문 딥다이브 결과의 나란히 비교(Side-by-side)**임을 명시한다.
   - 승인된 조건별 예측 점수와 실행 메타데이터를 `research/analysis/<이슈 번호>/`에 저장하고, 실행 로그에 환자 식별 정보나 원본 텍스트를 출력하지 않는다.

## 산출물과 검증 (Build Together)
- 현재 작업 Draft PR에 아래 항목을 추가하고, 스크립트가 로컬에만 머물지 않고 **`.github/workflows/research-run.yml` 안에서 실행되도록 연결**한다.
  - 모델 옵션 ON 시: `research/scripts/prepare_model_input.sh`, 고정 모델 실행 코드(또는 내장 `harness.demo_model.baseline` 호출), 테스트 데이터 기반 단위 테스트
  - 모델 옵션 OFF 시: `research-run.yml`에서 STEP 05가 `execution-result.json`(`status: "not_applicable"`)을 기록하도록 연결
- CI에서 `.sh` 문법, 안전 규칙과 `pytest` 통과를 확인한 뒤 `build-report`로 넘긴다.
