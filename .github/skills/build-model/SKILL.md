---
name: build-model
description: STEP 05에서 ZeroR, DenseNet121(계획만), Self-hosted 지참 모델, 모델 없음 중 하나를 안내하고 승인된 실행 경로만 연결한다.
---

# STEP 05 고정 모델과 변환 스크립트 구축 (Build Model, 선택 옵션)

## 목표
Build-time 채팅에서 확정한 **고정 모델 1종**과 **데이터-모델 변환·세팅 스크립트(`.sh`)**를 미리 연결해, 런타임 분기 없이 안정적으로 실행되는 경로를 구축한다. (모델 옵션을 `none`으로 선택한 연구는 이 단계를 건너뛰고 `not_applicable`로 기록한다.)

## 처음 선택할 때 (D-034)
이미 합의한 모델이 있으면 다시 묻지 않는다. 이전 선택은 당시의 모델명과 설명으로 해석하고, 과거의 B/C를 새 번호로 바꾸지 않는다. 아직 정하지 않았다면 아래처럼 한 번에 한 가지를 묻는다.

> 이번 연구에서 어떤 모델을 쓸지 정할 차례입니다.
>
> 제공된 데모로 처음 실습한다면 결과를 이해하기 쉬운 A를 추천합니다.
>
> - **A. ZeroR (데모 추천)** — 가장 흔한 답을 모두에게 적용하는 비교 기준입니다. 영상을 판독하지 않습니다.
> - **B. DenseNet121 (계획만)** — 영상의 픽셀을 보는 모델입니다. 아직 실행할 수 없어 계획만 남기고 멈춥니다.
> - **C. Self-hosted (기관에서 실행)** — 기관 컴퓨터에서 연구자가 준비한 모델을 씁니다. 어떤 모델인지 따로 확인합니다.
> - **D. 모델 없음** — 모델 예측 없이 논문 검토와 승인된 집계만 진행합니다.
>
> A/B/C/D 중 하나를 골라 주세요.

## 선택 처리와 승인
- **B는 여기서 중단한다.** DenseNet121은 흉부 X선 픽셀에서 여러 층의 특징을 연결해 소견별 점수를 내는 구상이다. Actions CPU 추론은 미구현이다. 가중치 사용 조건·학습 자료 중복·라벨 대응·실행 시간을 확인하기 전에는 소견별 평가도 할 수 없다. 영상 정제는 추론이 아니다. 보류 이유는 세션에만 남기고 파일 기록, `check-target`, 조립, 완료 처리를 하지 않는다. A/C/D로 명시적 재선택하기 전에는 자동 대체하지 않는다.
- **A:** 제공된 흉부 X선 데모의 `demo-cpu-majority-baseline`은 다수 클래스 분류기(ZeroR)다. `No Finding` 라벨이 절반 이상이면 모든 영상에 그 라벨을, 아니면 모두 반대를 예측한다. 그룹 열은 평가용이며 영상 픽셀이나 환자 특성은 학습하지 않는다. GitHub Actions CPU는 실행 환경이다.
- **C:** 한 번에 하나씩 정확한 모델명·버전, 필요한 입력 열과 형식, 기관 실행기(러너) 준비 상태를 확인한다. 승인된 열 정의와 대조하고 라벨, 대상자 번호, 식별 정보, 자유 텍스트는 예측 입력에서 제외한다. 기관 담당자와 `MEDICAL_DATA_RUNNER`의 라벨, 해당 러너의 가용성, 모델 파일 접근 가능 여부를 확인한다. 확인되지 않으면 보류한다. `self-hosted`는 실행 위치이지 모델명이나 `check-target` 값이 아니다. `self-hosted-file`은 파일 위치이며 러너를 지정하지 않는다.
- **D:** `fixed_model.name`과 `fixed_model.target`은 모두 `none`이다. 변환 스크립트를 만들지 않고 모델 결과는 `not_applicable`로 기록한다. 보류나 실행 실패와 구분한다.
- **기존 지참 모델:** 명시적으로 선택한 Actions CPU Custom 또는 Azure AI Foundry는 기존 모델명과 승인된 실행 경로를 유지한다. 기관 실행기로 강제 변경하거나 예시 모델로 대체하지 않는다.

모델 선택은 세션 임시 합의다. 별도 조립 승인을 묻지 말고 **입력 → 구조와 출력 → 실행 위치 → 평가 → 한계**를 종합 계획에 포함한다. ZeroR은 전체·그룹별 정답률과 양성·음성을 각각 맞힌 비율을 살핀다. 같은 자료에서 답을 정하므로 새 환자의 예측력을 뜻하지 않는다. C는 확인한 모델 구조와 0/1 출력, 평가 기준과 적용 한계를 적는다. 양성 확률(`score`)과 양성·음성 사례가 모두 있을 때만 구분 능력(AUC)을 안내한다. D는 승인된 자료를 그룹별로 세며 예측 구조·실행 위치·성능 평가가 없다.

## Mermaid 종합 계획 최종 승인 후 연결 (Builder와 같은 1회 점검, D-021)
1. **실행 환경 1회 점검:**
   - 승인된 경로에만 `python -m harness.core check-target <target>`을 한 번 실행한다. A와 C의 D-030 CPU 경로는 `github-actions-cpu`, 기존 Foundry 경로는 `azure-ai-foundry`, D는 `none`이다. CPU 점검 통과는 기관 러너 연결이나 실제 추론 성공을 보장하지 않는다. 준비되지 않았으면 중단하고 런타임에서 모델이나 환경을 바꾸지 않는다.
   - 모델이나 데이터 스키마가 바뀌면 런타임에서 분기하지 않고 채팅으로 새 파이프라인을 다시 생성한다.
2. **모델을 실행할 때만 데이터-모델 변환 스크립트(`.sh`) 사전 생성:**
   - 내장 데모의 연령대, 성별, 촬영 방향 비교는 `python -m harness.demo_model.prepare_build`가 기존 `harness/demo_model/prepare_model_input.sh`를 호출하는 연결 스크립트를 생성한다. 내장 경로에서는 `.sh`를 새로 작성하지 않는다.
   - 고정된 입력 데이터 스키마(`data-profile.json`)와 고정된 모델의 입력 포맷을 맞추는 컨버터 스크립트(`research/scripts/prepare_model_input.sh`)를 Build-time에 생성한다.
   - **C와 기존 D-030 지참 모델은 공통 실행기를 유지한다.** 기존 연결 파일은 덮어쓰지 않는다. 새로 연결할 때만 `harness/examples/external-zeror/`의 `model.json`, `predict.py`를 `research/model/`로, `prepare_model_input.sh`를 `research/scripts/`로 복사한다. 실제 모델명, 입력 열, 라벨, 모델 파일 위치와 어댑터의 예측 부분을 맞춘다. `fixed_model.name`은 `model.json`의 `name`과 일치시킨다. 모델 파일은 `repo`(작은 파일), `self-hosted-file`(`MODEL_LOCAL_PATH`), `azure-blob`(`MODEL_STORAGE_PATH`) 중 하나이며 pickle, joblib, torch 형식은 쓰지 않는다. `python -m harness.model_runner check`로 점검한다. (D-030, `harness/build-protocol.md`)
   - 스크립트에는 `set -euo pipefail`을 포함하고, 비밀번호·토큰·원본 환자 데이터를 하드코딩하지 않는다.
3. **조건별 실행과 재현성:**
   - 의존성 버전을 고정하고, 모델 가중치 출처와 라이선스를 명시한다.
   - 원 논문 모델 대신 우리 고정 모델을 실행하는 것이므로, 원 논문 재현이 아니라 **우리 고정 모델 결과와 논문 딥다이브 결과의 나란히 비교(Side-by-side)**임을 명시한다.
   - 사람이 계획 PR을 반영한 뒤에만 실행한다. `research/analysis/<이슈 번호>/`에는 조건별 집계 지표와 실행 정보만 남긴다. 개별 예측 점수나 원본 텍스트, 식별 정보는 게시하지 않는다.

## 산출물과 검증 (Build Together)
- 현재 작업 Draft PR에 아래 항목을 추가하고, 스크립트가 로컬에만 머물지 않고 **`.github/workflows/research-run.yml` 안에서 실행되도록 연결**한다.
  - 모델 옵션 ON 시: `research/scripts/prepare_model_input.sh`, 고정 모델 실행 코드(또는 내장 `harness.demo_model.baseline` 호출), 테스트 데이터 기반 단위 테스트
  - 모델 옵션 OFF 시: `research-run.yml`에서 STEP 05가 `execution-result.json`(`status: "not_applicable"`)을 기록하도록 연결
- CI에서 `.sh` 문법, 안전 규칙과 `pytest` 통과를 확인한 뒤 `build-report`로 넘긴다.
