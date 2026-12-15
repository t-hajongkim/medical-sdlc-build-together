# 공동 구축 절차 (Build Protocol)

이 문서는 의료진과 AI가 STEP 02 이후 연구 파이프라인을 함께 만드는 표준 절차입니다.

## 1. Build-time(제작)과 Runtime(실제 연구)의 분리

- **Build-time (함께 만들기 — 실행 틀 조립과 Input/Output 고정):** 의료진이 내 비공개 저장소의 Agents 탭에서 `medical-sdlc-builder`와 대화하며 단일 파이프라인의 **Input(데이터와 학술지 소스)**과 **Output(고정 모델 옵션: 기본 데모 모델 / 연구자 지참 모델 / 없음 + `.sh` 변환 스크립트)**을 확정합니다. 실제 연구 실행은 완성된 워크플로에 맡기고, Build 단계는 `harness/contracts/research-workflow-blueprint.md`를 참고해 **GATE 1 이슈 양식과 연구 실행 워크플로(`.github/workflows/research-*.yml`), 설정, 승인 쿼리, `.sh`, 테스트**를 **하나의 작업 Draft PR**에 누적합니다. 조립이 끝나면 `medical-sdlc-reviewer`로 검수를 받은 뒤 **마지막에 1번**만 CI 실행 승인과 Merge를 진행합니다.
- **PR 이후 CI:** 에이전트가 자체 환경에서 돌린 테스트와 별개로, 권한자가 `Approve workflows to run`을 눌러 최신 커밋의 `pull_request` CI(보호 경로 검사 + 정합성·안전 `pytest`)를 통과시킨 뒤 머지합니다.
- **Runtime (실제 연구 실행 — 분기 0):** 완성된 워크플로를 실제 데이터에 돌릴 때는 런타임 모델 분기 없이 `Research collect(자유 논문 추천) -> GATE 1(논문 1편 선택) -> GATE 2(계획 PR 승인) -> GATE 3(딥리서치 + 고정 모델 비교 + 독립 검증 PR 승인)` 순으로 의료진이 확인하고 Merge합니다. 결과는 **우리 고정 모델/데이터 결과 vs 논문 딥리서치(추가 필요 요건)**를 나란히 비교합니다. 데이터 스키마나 모델을 바꾸고 싶으면 채팅으로 새 파이프라인을 다시 생성합니다.

### 첫 모델 질문과 조립 조건 (D-034)

| 선택 | 구축 계획에 기록할 내용 | 조립 조건 |
|---|---|---|
| A. ZeroR | 제공 데모의 소견 라벨, Actions CPU, 다수 클래스 기준선 평가. 영상 판독 아님 | 내장 데모는 `github-actions-cpu`와 `demo-cpu-majority-baseline` |
| B. DenseNet121 | 흉부 X선 입력, 소견별 점수 예측 예정. 추론 미구현 | 계획만 기록하고 보류. `fixed_model` 생성, `check-target`, 실행 틀 조립 금지. 다른 선택으로 자동 전환하지 않음 |
| C. Self-hosted | 기관 러너에서 사용할 실제 모델명, 입력 열, 지표와 한계 | D-030 연결 절차. `MEDICAL_DATA_RUNNER`의 기관 러너 지정과 사용 가능 여부를 확인하기 전에는 보류. `self-hosted-file`은 파일 위치일 뿐 러너를 지정하지 않음 |
| D. 모델 없음 | 승인된 집계와 문헌 분석만 수행. 예측 지표 없음 | `target`과 `name` 모두 `none`, 결과 `not_applicable` |

선택 문자는 해당 질문에서만 해석합니다. 이전 Build의 저장된 모델과 실행 환경은 그대로 유지합니다. 이전 선택 문자만 남아 혼동될 때는 모델명을 확인합니다.

### 내장 흉부 X선 데모 조립

GATE 0에서 내장 데모를 승인한 경우, `research/config.json`에 아래 두 항목을 추가합니다. 진료과와 연구 질문 등 기존 설정은 그대로 둡니다.

```json
{
  "comparison_preset": "age",
  "fixed_model": {"target": "github-actions-cpu", "name": "demo-cpu-majority-baseline"}
}
```

`comparison_preset`은 `age`(0~39세, 40~79세, 80세 이상), `sex`(F/M), `view`(AP/PA) 중 하나입니다. 모델을 쓰지 않으면 `fixed_model`의 두 값을 `none`으로 지정합니다.

저장소 루트에서 `python -m harness.demo_model.prepare_build`를 실행하면 비교 설정, 그룹별 영상 건수 SQL, 내장 모델 연결 스크립트(모델 사용 시), 실행 틀 5개가 생성됩니다. 누락되거나 프리셋 범위 밖인 값은 그룹 비교에서 제외되며, 모델 결과의 전체 행에는 포함됩니다. SQL과 연결 스크립트도 Build PR에서 검토합니다. 지참 모델, 실제 데이터와 그 밖의 비교는 일반 조립 경로를 사용합니다. 결과는 집계 수치만 내보내며 작은 숫자도 가리지 않습니다 (D-031).

### 연구자 지참 모델 연결 (D-030)

연구자 모델은 코드를 새로 짜지 않고 파일 3개와 레포 변수만 맞춥니다. `harness/examples/external-zeror/`를 그대로 복사해 시작합니다.

| 파일 | 위치 | 내용 |
|---|---|---|
| `model.json` | `research/model/model.json` | 모델 이름, 입력 열, 라벨, 비교 그룹, 모델 파일 위치 (`harness/contracts/model.schema.json`) |
| `predict.py` | `research/model/predict.py` | 입력 CSV(`row_id` + 입력 열)를 읽어 `row_id,prediction`(0/1) CSV를 쓰는 어댑터. 양성 확률 `score`(0~1) 열을 더하면 AUC도 계산하고, 없으면 AUC는 비워 둠 |
| `prepare_model_input.sh` | `research/scripts/prepare_model_input.sh` | `python -m harness.model_runner run` 호출 |

모델 파일 위치(`artifact.source`)는 세 가지입니다.

- `repo`: `research/model/` 안의 작은 모델 파일 (`artifact.path`)
- `self-hosted-file`: 내부 러너의 저장소 밖 경로. 레포 변수 `MODEL_LOCAL_PATH`
- `azure-blob`: 데이터와 같은 Storage 계정/컨테이너의 Blob. 레포 변수 `MODEL_STORAGE_PATH` (fetch-data의 Azure 로그인을 이어서 사용)

실행기는 라벨, 대상자 번호, 식별 정보, 자유 텍스트 열을 어댑터에 넘기지 않고, 어댑터에는 Azure 로그인 정보와 GitHub 토큰을 넘기지 않습니다. pickle, joblib, torch 형식은 받지 않습니다. 지표는 하네스가 계산하며 결과에는 모델 파일 SHA-256이 기록됩니다. `artifact.integrity`를 `block`으로 두면 승인된 해시와 다를 때 실행을 멈춥니다. `research/config.json`의 `fixed_model`은 `{"target": "github-actions-cpu", "name": "<model.json의 name>"}`으로 두고 `python -m harness.core scaffold-workflows research/config.json`로 실행 틀을 만듭니다. Build 중에는 `python -m harness.model_runner check`로 설명서를 점검합니다.

## 2. 채팅 중심 제작 루프 (1단계 = 1합의, 단일 Draft PR 누적)

1. **현황과 비교표 제시:** Builder가 먼저 이번 단계의 필요성과 선택지 비교표(추천안 포함)를 개발 용어 없이 설명합니다. 합의 전에는 파일을 수정하지 않습니다.
2. **합의 기록과 테스트 우선 구현:** 의료진이 승인하면 Builder가 `research/specs/decisions.md`에 합의를 추가하고, 파일 양식(계약)과 `pytest` 테스트를 먼저 맞춘 뒤 현재 작업 Draft PR에 구현을 누적합니다.
3. **다음 단계 이어서 합의:** 매 단계마다 PR을 따로 머지하지 않고, 같은 채팅에서 다음 단계를 이어서 합의합니다. (팀 비동기 협업이 필요할 때만 `.github/ISSUE_TEMPLATE/build-step.yml` 이슈를 선택적으로 사용합니다.)
4. **완료 직전 자동 검수:** 모든 단계 조립이 끝나면 `medical-sdlc-reviewer` 서브에이전트로 최종 검수를 받습니다. 서브에이전트 미지원 환경에서는 자가 점검 후 PR 본문에 "독립 리뷰 미수행"을 명시합니다.
5. **사람 최종 승인 (1회 Merge):** 의료진이 PR 본문의 한눈에 보기, 검수 결과, CI 통과를 확인하고 Merge합니다.

## 3. 대기 상태 5종 구분과 세션 연속성

작업이 멈춘 것처럼 보일 때는 아래 5가지 대기 상태를 구분해 담당자가 확인합니다.

- **의료진 선택 대기:** Builder가 제시한 A/B/C/D 선택지에 의료진이 답할 차례
- **Builder 도구 권한 대기 (`Approve once`):** 공개 문헌 검색이나 파일 추가 등 개별 도구 실행을 작업 운영자가 확인
- **Actions 실행 승인 대기 (`Approve workflows to run`):** PR의 자동 안전 검사(CI) 실행을 저장소 소유자가 허용
- **머지 대기 (`Merge pull request`):** 검수와 CI 통과 후 의료진이 최종 반영
- **연구 실행 승인 대기 (GATE 1~3):** 구축 PR 머지 후 실제 연구 실행 시 단계별 승인

연결이 끊겼다가(`Connection paused`) 재개되면 새 세션이나 새 PR을 중복 생성하지 않고 기존 세션과 기존 Draft PR에 이어서 작업합니다.

## 4. 완료 기준

- 기존 안전 테스트와 새로 추가한 단계 테스트가 모두 통과한다.
- 고정 부품(`harness/core/` 등)을 AI가 임의로 수정하지 않았다.
- 합의 기록에 없는 가정과 독립 리뷰 수행 여부를 PR 본문에 명시했다.
- 출력 결과에 식별 정보와 원문 텍스트가 없고 집계 수치만 있다.
