---
name: build-model
description: STEP 05에서 CPU 모델, 지참 모델, Azure Foundry GPU 준비 점검과 모델 없음을 구분하고 승인된 실행 경로만 연결한다.
---

# STEP 05 고정 모델과 변환 스크립트 구축 (Build Model, 선택 옵션)

## 목표
Build-time 채팅에서 확정한 **고정 모델 1종**과 **데이터-모델 변환·세팅 스크립트(`.sh`)**를 미리 연결해, 런타임 분기 없이 안정적으로 실행되는 경로를 구축한다. (모델 옵션을 `none`으로 선택한 연구는 이 단계를 건너뛰고 `not_applicable`로 기록한다.)

## 처음 선택할 때 (D-034)
분야와 목적·비교 조합 다음 세 번째 질문이다. 이미 합의한 모델이 있으면 다시 묻지 않는다. 이전 선택은 당시의 모델명과 설명으로 해석하고, 과거의 B/C를 새 번호로 바꾸지 않는다. 선택 전에 아래 역할, 실행 위치, 실제 지원 여부와 한계를 설명한다. 외부 GPU나 지참 모델 준비는 필요한 경우에만 확인한다. 미지원 시 보류하거나 지원 방식으로 재선택한다.

제공 데모에서는 A가 D와 같은 그룹별 영상 수 집계에 단순 예측 평가를 더한다고 먼저 설명한다. 영상을 판독하지 않는다. 자료 구성만 원하면 A 대신 D를 추천한다. 목적과 충돌하면 해당 항목만 조정한다. 질문 카드에는 다음 문장과 선택지만 평문으로 보낸다.

> 어떤 방식으로 비교할까요?
>
> A. ZeroR (데모 추천): 집계와 단순 예측 평가
>
> B. DenseNet121: 제공 DB 영상에서 소견별 점수 비교 (CPU)
>
> C. Self-hosted 또는 Azure Foundry GPU(준비 점검만)
>
> D. 모델 없음: 집계만

## 선택 처리와 승인
- **B (D-041):** [사용 조건과 검증](../../../harness/build-protocol.md#d-041)을 안내한다. 제공 DB와 승인 요약표의 영상 열(영상 숨김, 누락 0)과 AP/PA 전체, 비상업 연구 용도를 확인한다. 원본은 열지 않는다. 정면 흉부 X선 → 회색조 224×224 → 사전 학습한 DenseNet121 → 전체와 그룹별 18개 소견 평균 점수(2장 이상)다. NIH 등 학습 자료와 중복 가능성이 있고 라벨이 일치하지 않아 성능 평가·진단은 하지 않는다. 합성 도형·CSV·영상 부족이면 이유를 알리고 보류 또는 A/C/D를 명시적으로 다시 선택받는다. 실행 중 영상 또는 가중치가 맞지 않아도 자동 대체하지 않는다.
- **A:** 제공된 흉부 X선 데모의 `demo-cpu-majority-baseline`은 다수 클래스 분류기(ZeroR)다. `No Finding` 라벨이 절반 이상이면 모든 영상에 그 라벨을, 아니면 모두 반대를 예측한다. 그룹 열은 평가용이며 영상 픽셀이나 환자 특성은 학습하지 않는다. GitHub Actions CPU는 실행 환경이다.
- **C의 Self-hosted:** 모델명과 버전, 입력 열과 형식, 기관 실행기(러너) 준비 상태를 하나씩 확인한다. 승인된 열 정의와 대조하고 라벨, 대상자 번호, 식별 정보, 자유 텍스트는 예측 입력에서 제외한다. 기관 담당자와 `MEDICAL_DATA_RUNNER`의 라벨, 러너 가용성, 모델 파일 접근 가능 여부를 확인한다. 확인되지 않으면 보류한다. `self-hosted`는 실행 위치이지 모델명이나 `check-target` 값이 아니다. `self-hosted-file`은 파일 위치이며 러너를 지정하지 않는다.
- **D:** `fixed_model.name`과 `fixed_model.target`은 모두 `none`이다. 변환 스크립트를 만들지 않고 모델 결과는 `not_applicable`로 기록한다. 보류나 실행 실패와 구분한다.
- **C에서 환경을 지정하지 않은 경우** 먼저 기관 컴퓨터와 Azure Foundry GPU 준비 점검 중 하나를 고르게 한다. 위 기관 실행기 절차는 Self-hosted에만 적용한다. 기존 모델과 환경을 임의로 바꾸지 않는다.
- **Foundry를 선택한 경우에만** “기관에 이미 배포한 GPU 모델이 있나요? A. 있음 / B. 없음 / C. 모름”을 묻는다. 없음 또는 모름이면 즉시 이유를 알리고 모델 선택으로 돌아간다. 있음이면 고정 모델명과 버전, 승인 열과 입출력 형식, 호출 권한, 기관의 외부 처리 승인을 하나씩 확인한다. 주소, 키, 원자료는 받지 않는다.
- 관리자가 [준비 점검](../../../harness/build-protocol.md#azure-foundry-gpu)을 별도로 승인한 경우에만 기관 환경에서 선언 정보를 대조한다. 확인 결과만 받는다. `configuration=checked`여도 `executable=false`다. 기존 Foundry 설정도 보류하고 실행 가능한 모델 재선택 또는 중단을 안내한다. 조립, PR 생성, 외부 전송을 하지 않는다.

모델 선택은 세션 임시 합의다. 별도 조립 승인을 묻지 말고 **입력 → 구조와 출력 → 실행 위치 → 평가 → 한계**를 종합 계획에 포함한다. ZeroR은 전체·그룹별 정답률과 양성·음성을 각각 맞힌 비율을 살핀다. 같은 자료에서 답을 정하므로 새 환자의 예측력을 뜻하지 않는다. C는 확인한 모델 구조와 0/1 출력, 평가 기준과 적용 한계를 적는다. 양성 확률(`score`)과 양성·음성 사례가 모두 있을 때만 구분 능력(AUC)을 안내한다. D는 승인된 자료를 그룹별로 세며 예측 구조·실행 위치·성능 평가가 없다.

## Mermaid 종합 계획 최종 승인 후 연결 (Builder와 같은 1회 점검, D-021)
1. **실행 환경 1회 점검:**
   - Builder가 `python -m harness.builder_python`으로 준비한 Python 절대 경로를 이후 모든 `python` 자리에 사용한다. 준비하지 않았다면 먼저 실행하고 실패 시 중단한다.
   - 승인된 경로에만 `python -m harness.core check-target <target>`을 한 번 실행한다. A, B와 C의 D-030 CPU 경로는 `github-actions-cpu`, D는 `none`이다. CPU 점검 통과는 기관 러너 연결이나 실제 추론 성공을 보장하지 않는다. 준비되지 않았으면 중단하고 런타임에서 모델이나 환경을 바꾸지 않는다.
   - 모델이나 데이터 스키마가 바뀌면 런타임에서 분기하지 않고 채팅으로 새 파이프라인을 다시 생성한다.
2. **모델을 실행할 때만 데이터-모델 변환 스크립트(`.sh`) 사전 생성:**
   - 내장 데모의 연령대, 성별, 촬영 방향 비교는 `python -m harness.demo_model.prepare_build`로 조립한다. A는 기존 `harness/demo_model/prepare_model_input.sh`, B는 `fixed_model.name`을 `densenet121-res224-all`로 설정하여 `harness.demo_model.densenet` 호출을 생성한다. 내장 경로에서는 `.sh`를 새로 작성하지 않는다.
   - 고정된 입력 데이터 스키마(`data-profile.json`)와 고정된 모델의 입력 포맷을 맞추는 컨버터 스크립트(`research/scripts/prepare_model_input.sh`)를 Build-time에 생성한다.
   - **Self-hosted와 기존 D-030 지참 모델은 공통 실행기를 유지한다.** 기존 연결 파일은 덮어쓰지 않는다. 새로 연결할 때만 `harness/examples/external-zeror/`의 `model.json`, `predict.py`를 `research/model/`로, `prepare_model_input.sh`를 `research/scripts/`로 복사한다. 실제 모델명, 입력 열, 라벨, 모델 파일 위치와 어댑터의 예측 부분을 맞춘다. `fixed_model.name`은 `model.json`의 `name`과 일치시킨다. 모델 파일은 `repo`(작은 파일), `self-hosted-file`(`MODEL_LOCAL_PATH`), `azure-blob`(`MODEL_STORAGE_PATH`) 중 하나이며 pickle, joblib, torch 형식은 쓰지 않는다. `python -m harness.model_runner check`로 점검한다. (D-030, `harness/build-protocol.md`)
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
