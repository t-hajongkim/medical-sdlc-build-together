# 공동 구축 절차 (Build Protocol)

이 문서는 의료진과 AI가 STEP 02 이후 연구 파이프라인을 함께 만드는 표준 절차입니다.

개인과 조직의 Public·Private, 조직의 Internal 복사본에서 제공 DB `demo-postgres`(NIH 공개 흉부 X선과 합성 운영 정보)로 실습합니다. 세 환경 모두 `main`의 제공본 일치와 데이터 선택 및 요약표 PR 반영을 확인합니다. Internal에는 기관 자료를 연결하지 않습니다.

Pages는 선택입니다. `has_pages=false`면 추천함에서 직접 요청하고 결과 Artifact를 받습니다. 게시 시 Settings → Pages → Source: GitHub Actions에서 Public은 공개, Private·Internal은 접근 제한을 확인합니다. 비공개 링크는 같은 저장소 안에서만 안내합니다.

Build 질문 및 임시 합의 과정에서는 외부 웹 검색이나 URL 접속을 수행하지 않습니다. 저장소 내부의 진료과별 기본 목록을 활용합니다.

내장 목록과 같은 분야에서 이미 승인한 목록은 마무리와 재개 시에도 재검색하지 않습니다. 최종 승인 후 명시적으로 추가 요청한 항목만 공식 링크를 검색해 추가합니다. 제공된 공개 공식 URL은 그대로 사용하고 불명확한 링크는 추측하지 않습니다. 본문 열기, Web Fetch, URL 재승인 없이 링크만 기록하며 본문 검증으로 표시하지 않습니다. 수집 주기만 바꾸면 외부 확인은 없습니다. 승인한 검색 대상이나 연구 범위가 달라지면 변경분에 한해 수정 계획을 승인받습니다.

Public에서는 `main`의 `data/data-source.json`이 `data/demo/data-source.json` 제공본과 정확히 일치하고 데이터 선택 PR과 요약표 PR이 모두 반영된 경우에만 연구 실행을 허용합니다. 이름이나 `type`만으로 승인하지 않습니다.

Run 단계에서는 실제 논문 수집, 사전 조사, 분석 및 결과 검토를 수행합니다. 개인 Public 제공 데모는 첫 후보 반영 후 GitHub Pages에 Research Atlas를 자동 게시합니다. 별도 Configure는 필요 없습니다. 논문 추천함에서 게시된 화면을 열고 요청과 상담은 GitHub Issue에서, 승인은 PR에서 진행합니다. 결과 PR 검토와 병합 뒤 같은 사이트에 공개 허용 집계만 추가하고 게시 성공 시 원 Issue에 링크를 제공합니다.

기관 자료와 출처 미확인 자료는 Public에서 금지합니다. 실제 병원 데이터는 별도 Private 저장소에서 Pages를 꺼 두고 처리합니다.

Public에서는 Issue, PR, Actions 로그와 Artifact가 공개될 수 있습니다. 개별 영상, 행, 점수와 민감정보는 공개하거나 외부 AI에 전송하지 않습니다. 사람의 계획 승인과 결과 검토는 그대로 유지합니다.

## 1. Build-time(제작)과 Runtime(실제 연구)의 분리

- **Build-time:** 의료진이 내 복사본의 Agents 탭에서 `medical-sdlc-builder`와 데이터, 검색 조건, 모델 사용 여부를 정합니다. `harness/contracts/research-workflow-blueprint.md`에 따라 GATE 1 이슈 양식, 연구 워크플로, 설정, 승인 쿼리, 필요한 모델 연결과 테스트를 하나의 Draft PR에 모아 `medical-sdlc-reviewer`가 검수합니다.
- **PR 이후 CI:** 로컬 테스트와 별개로 최신 커밋의 `pull_request` CI(보호 경로 검사와 안전 테스트)를 확인합니다. GitHub가 실행 허용을 요구할 때만 권한자가 `Approve workflows to run`을 누릅니다. 한 번만 한다는 것은 구축 PR의 최종 반영(Merge)입니다.
- **Runtime (실제 연구 실행):** 의료진이 추천함에서 논문 한 편을 골라 요청 Issue를 제출합니다(GATE 1). 임상 질문은 선택 사항입니다. AI가 연관성을 낮게 보거나 추가 준비·판단 불가로 평가하면 이유를 경고하고 기존 승인 범위로 해설과 계획을 제안합니다. 요청한 비교 기준이 실제로 충돌하면 계획을 보류하고 원 Issue에 사유와 대안을 남깁니다. 상담 후 쓰기 권한자가 `/resume-approved`로 기존 조건을 재검토할 수 있습니다. 새 비교, 데이터 구조나 모델 변경은 다시 승인받습니다. 사람이 계획 PR을 반영해야(GATE 2) 승인 집계와 고정 모델 단계가 시작됩니다. 결과 PR의 코드 검사와 별도 AI 의견을 구분하고 최신 보고서를 사람이 검토합니다(GATE 3). 최신 의견이 없으면 AI 미검토입니다.

### 첫 모델 질문과 조립 조건 (D-034)

| 선택 | 구축 계획에 기록할 내용 | 조립 조건 |
|---|---|---|
| A. ZeroR (제공 데모 추천) | D와 같은 그룹별 영상 수 집계에 가장 흔한 답을 적용한 예측 평가를 추가. 영상 판독 아님 | 내장 데모는 `github-actions-cpu`와 `demo-cpu-majority-baseline` |
| B. DenseNet121 | 제공 DB의 흉부 X선 영상으로 18개 소견별 평균 점수 비교 | [D-041](#d-041) 조건에서 `github-actions-cpu`와 `densenet121-res224-all`. 준비되지 않으면 보류하고 자동 전환하지 않음 |
| C. Self-hosted 또는 Azure Foundry GPU | 기관 모델명, 입력 열, 지표와 한계 | Self-hosted는 D-030에 따라 `MEDICAL_DATA_RUNNER` 지정과 가용성을 확인. `self-hosted-file`은 파일 위치일 뿐 러너를 지정하지 않음. Foundry는 준비 점검만 지원 |
| D. 모델 없음 | 승인된 집계와 문헌 분석만 수행. 예측 지표 없음 | `target`과 `name` 모두 `none`, 결과 `not_applicable` |

선택 문자는 해당 질문에서만 해석합니다. 이전 Build의 저장된 모델과 실행 환경은 그대로 유지합니다. 이전 선택 문자만 남아 혼동될 때는 모델명을 확인합니다.

### Azure Foundry GPU

기본 실행은 GitHub Actions CPU입니다. Foundry를 직접 선택한 경우에만 이미 배포된 GPU 모델이 있는지 묻습니다. 없거나 모르면 추가 정보를 받지 말고 모델 선택으로 돌아갑니다. 배포가 있어도 **현재 템플릿에는 Azure 호출 기능이 없습니다.** 기존 설정을 덮어쓰거나 CPU로 자동 전환하지 않습니다.

관리자는 승인된 요약표에서 모델 입력과 누락을 확인합니다. 별도로 점검을 승인한 기관 환경에서만 `python -m harness.foundry`에 아래 형식의 JSON을 표준 입력으로 전달합니다. 저장소에 저장하거나 채팅에 붙이지 않습니다. `AZURE_FOUNDRY_ENDPOINT`는 이미 설정된 Azure 관리형 온라인 엔드포인트의 HTTPS `/score` 주소만 지원합니다. 주소나 인증 정보는 입력에 포함하지 않습니다.

```jsonc
{
  "fixed_model": {"target": "azure-ai-foundry", "name": "risk", "version": "v1"},
  "foundry": {
    "deployment": "risk-gpu", "model": "risk", "version": "v1",
    "gpu": true, "invoke_allowed": true, "transfer_approved": true,
    "inputs": {"age": "integer"}, "output": "binary"
  }
}
```

확인한 항목만 `true`로 표시합니다. 입력은 승인 설명서의 `subgroup` 또는 `other` 중 수치와 참거짓 열만, 출력은 `binary`(0/1) 또는 `binary_with_score`(0/1과 점수)만 대조합니다. 실제 배포, 권한, 비용, 통신이나 예측을 확인하지 않습니다. `check-target`은 주소 설정 여부만 확인합니다.

`configuration: checked`는 선언 형식 일치이며 `executable: false`입니다. 표준 실행본 생성, 계획 준비와 실행 전 재검사에서 Foundry를 차단합니다. 실제 연동에는 기관 승인, 합성 입력으로 검증한 호출기, 응답 검사와 집계 검토가 별도로 필요합니다. 지금 연구를 진행하려면 지원 경로를 다시 선택하고 변경한 계획을 승인하세요.

### 내장 흉부 X선 데모 조립

GATE 0에서 내장 데모를 승인하고 **2절의 종합 계획 최종 승인 후에만** `research/config.json`에 반영합니다. 아래는 예시이며 기존 선택을 예시 값으로 바꾸지 않습니다.

```json
{
  "specialty": "영상의학과",
  "preset": "radiology",
  "research_question": "연령대별로 소견 없음 기준선의 오류 비율이 어떻게 다른가요?",
  "extra_keywords": ["majority baseline"],
  "extra_venues": ["Korean Journal of Radiology"],
  "extra_conferences": ["RSNA"],
  "collect_schedule": "0 0 * * *",
  "comparison_preset": "age",
  "fixed_model": {"target": "github-actions-cpu", "name": "demo-cpu-majority-baseline"}
}
```

`comparison_preset`은 `age`(0~39세, 40~79세, 80세 이상), `sex`(F/M), `view`(AP/PA) 중 하나입니다. 모델을 쓰지 않으면 `fixed_model`의 두 값을 `none`으로 지정합니다.

저장소 루트에서 `python -m harness.demo_model.prepare_build`를 실행하면 비교 설정, 그룹별 영상 건수 SQL, 내장 모델 연결 스크립트(모델 사용 시), 요청 양식과 워크플로 5개가 생성됩니다. 누락되거나 프리셋 범위 밖인 값은 그룹 비교에서 제외되며, 모델 결과의 전체 행에는 포함됩니다. SQL과 연결 스크립트도 Build PR에서 검토합니다. 지참 모델, 실제 데이터와 그 밖의 비교는 일반 조립 경로를 사용합니다. 결과는 집계 수치만 내보내며 작은 숫자도 가리지 않습니다 (D-031).

### D-041

**제공 DB 전용 DenseNet121.** 승인된 내장 DB의 정면 흉부 X선만 사용합니다. 설명서의 `image_data`(binary/image), 요약표의 영상 숨김과 누락률 0, AP/PA 합계와 전체 수를 확인합니다. 요약표는 영상이 제대로 읽히는지 보장하지 않습니다. 합성 도형, CSV, 사용자 DB, 누락 또는 비호환 영상은 지원하지 않습니다. 준비되지 않았다면 이유를 안내하고 보류 또는 명시적 재선택을 받습니다. 과거 계획만 선택한 기록은 실행 승인이 아닙니다.

- **출처 및 조건:** [TorchXRayVision 공식 모델 카드](https://huggingface.co/torchxrayvision/densenet121-res224-all/tree/588eadcc6a744da71f8dce768bc974ec629443f5)는 Apache-2.0으로 표시합니다. [학습 자료와 연구](https://arxiv.org/abs/2002.02497)의 조건까지 상업 이용이 허용된다는 뜻은 아닙니다. 기관에서 사용 조건을 확인한 비상업 연구 실습에만 연결하고 가중치를 저장소에 재배포하지 않습니다. NIH를 포함한 여러 자료로 학습해 데모와 중복될 수 있습니다.
- **재현성:** 위 리비전 `model.pt`의 SHA-256은 `56524913dd16a906422e8d8b66a7a5c46be1d82eb7ac012d8103776f1aa68899`입니다. 새 가중치는 별도 검토가 필요합니다. 고정 해시를 확인한 뒤 `pickletools`로 저장소 순서만 읽고 텐서 727개를 직접 복사합니다. 저장된 객체나 코드를 실행하지 않습니다. D-030 사용자 파일 허용 범위는 바뀌지 않습니다.
- **조립:** 종합 계획 승인 후 `fixed_model`을 `{"name":"densenet121-res224-all","target":"github-actions-cpu"}`로 정하고 다른 내장 프리셋과 동일하게 `prepare_build`를 사용합니다. 사람이 계획 PR을 반영한 후에만 전용 Ubuntu CPU 작업에서 Python 3.12와 `requirements-densenet.txt`를 사용합니다. 공개 가중치 다운로드와 무결성 확인은 DB 연결 전이며 외부 추론 서비스는 사용하지 않습니다. 단계 실패 시 추론 결과를 게시하거나 다른 모델로 전환하지 않습니다.
- **전처리와 출력:** 1024×1024 단일 8비트 L/RGBA PNG를 검정 배경 회색조로 정제합니다. 정사각형이므로 중앙 자르기는 필요 없습니다. −1024~1024로 변환한 뒤 안티앨리어싱 양선형 보간으로 224×224로 줄입니다. [소견 순서와 소견별 기준점](https://huggingface.co/torchxrayvision/densenet121-res224-all/blob/588eadcc6a744da71f8dce768bc974ec629443f5/config.json)에 따라 sigmoid 출력의 각 기준점이 0.5가 되도록 구간별 선형 변환합니다. 점수가 높을수록 해당 소견과 닮았다고 모델이 평가한 것입니다. 18개 점수의 합은 1이 아니며 소견끼리 크기를 비교하지 않습니다.
- **해석:** 전체와 그룹별로 영상 수와 각 소견의 평균(`mean_score_…`)만 기록합니다. 2장 미만이면 건수는 유지하고 개별 점수가 드러나지 않도록 평균을 비웁니다. 누락된 비교 값은 전체에만 포함합니다. NIH 14개 라벨과 출력 18개가 일치하지 않고 `No Finding` 출력도 없으므로 정답 비교를 하지 않습니다. 반복 촬영, 자료 중복과 촬영 조건 차이가 있어 유병률·진단 확률·정확도·인과효과·독립 성능을 추정할 수 없습니다.
- **로컬 검증:** 별도 환경에서 위 의존성을 설치하고 체크포인트 경로를 `DENSENET_TEST_WEIGHTS`로 지정해 `python -m pytest -c harness/pytest.ini harness/tests/test_densenet.py -q`를 실행합니다. 가중치가 없으면 실제 CPU 시험은 건너뜁니다. 합성 그라데이션 272장 반복으로 전처리·추론·집계만 로컬에서 약 45초였으며 실제 DB 및 Actions 실행 시간은 미측정입니다.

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

실행기는 라벨, 대상자 번호, 식별 정보, 자유 텍스트 열을 어댑터에 넘기지 않고, 어댑터에는 Azure 로그인 정보와 GitHub 토큰을 넘기지 않습니다. pickle, joblib, torch 형식은 받지 않습니다. 지표는 하네스가 계산하며 결과에는 모델 파일 SHA-256이 기록됩니다. `artifact.integrity`를 `block`으로 두면 승인된 해시와 다를 때 실행을 멈춥니다. `research/config.json`의 `fixed_model`은 `{"target": "github-actions-cpu", "name": "<model.json의 name>"}`으로 두고 `python -m harness.model_runner check`로 설명서를 점검합니다. 지참 모델 등 일반 조립은 승인 쿼리의 `query_name`을 맞추고 `python -m harness.recommend.scaffold research/config.json`을 사용합니다. D-036 모듈이 없으면 중단합니다.

## 2. 채팅에서 계획하고 승인 후 조립하기 (D-035)

데모 연결 전이라면 **Issues → New issue → 제공 데모 실습 (GATE 0)** 양식으로 안내합니다. 실제 자료의 확인 항목은 별도 Private 저장소의 기존 데이터 연결 양식에서만 작성합니다.

Builder는 `ask_user` 또는 동등한 질문 도구를 호출해 한 번에 단일 선택 질문 하나를 제시합니다. 도구를 지원하지 않을 때만 본문에 선택지와 짧은 문자 답변 방법을 안내합니다. 마지막 조립 승인은 기본 선택 없이 별도로 받고, 글자 하나를 승인으로 해석하지 않습니다.

1. **복원:** 저장소 루트 상대 경로로 현재 `main`의 GATE 0과 STEP 01, 기존 결정, 설정, 세션과 Draft를 대조합니다. 중복된 저장소 경로는 바로잡고 최초 구축 전 설정 부재와 읽기 실패를 구별합니다. 미승인, 불일치, 읽기 실패면 중단합니다. 승인 요약표의 기록 단위, 대상자 수, 분포와 누락은 다시 묻지 않습니다. 예를 들어 153명의 영상 272장은 반복 촬영을 포함하며 한 장이 기록 한 건입니다. 없는 교차 분포는 추정하지 않습니다.
2. **임시 합의(D-048):** 기본 세 질문은 진료과·연구 분야 → 연구 목적과 비교 기준 한 조합 → 모델과 실행 환경입니다. 기존 합의는 복원합니다. 자료 구성만 보기와 직접 입력을 허용합니다. 선택 전에 모델 역할·한계·실행 가능성을 설명합니다. 여섯 분야는 예시입니다. [공개 근거 확인 절차](../.github/skills/build-research/SKILL.md)에 따라 확인한 영문명과 학술지·학회·검색어의 출처, 수집 일정(기본 매일 09:00 KST, UTC `0 0 * * *`)을 최종 계획에 제안합니다. 근거가 불충분하면 보류하고 다른 분야를 섞지 않습니다. 사용자 모델·외부 장비 등 필요한 조건만 추가 확인합니다. 수정 시 변경 부분만 재확인하고 승인받습니다. 질문 카드에는 평문 질문 하나와 선택지 2~4개만 넣습니다.
3. **명시적 최종 승인:** 데이터와 활용 한계, 목적·성공 기준, 비교군, 모델 입력·구조·출력·위치·평가·한계, 실제 검색 목록과 일정, 결과물·검수·가정을 종합 계획으로 제시합니다. Builder의 Mermaid 구조도를 선택에 맞게 함께 보여 줍니다. “이 계획대로 조립해 주세요”와 같은 명시적 동의 전에는 세션에서만 정리하며 파일 수정, 결정 기록, 명령 실행을 통한 점검·조립, PR 생성·수정을 금지합니다. 보류는 승인이 아닙니다. 승인 후 기록에 계획과 동의 근거를 추가하고 기존 계약·테스트를 먼저 확인한 뒤 승인 경로만 `check-target`으로 한 번 점검하고 단일 Draft PR에 조립합니다.
4. **조립 검사(D-042):** 조립 직후와 보정 후 `python -m harness.recommend.scaffold research/config.json --check`를 실행합니다. 파일을 수정하지 않고 실제 `research-run.yml`을 Run과 같은 표준본에 대조합니다. 승인 조회, 고정 모델과 연결 파일도 검사합니다. `python -m pytest -c harness/pytest.ini -q -m "not integration"`으로 합성 입력과 생성본을 확인합니다. Build PR에서도 이 테스트를 실행합니다.
5. **완료 직전 자동 검수:** 모든 단계 조립이 끝나면 `medical-sdlc-reviewer` 서브에이전트로 최종 검수를 받습니다. 서브에이전트 미지원 환경에서는 자가 점검 후 PR 본문에 "독립 리뷰 미수행"을 명시합니다.
5. **최종 반영 (1회 Merge):** 의료진이 PR 본문의 한눈에 보기, 검수 결과, 최신 CI 통과를 확인하고 Merge합니다. 실행 권한을 충족하면 추가 채팅 없이 논문 추천 → 의료진의 연구 요청 Issue → 계획·결과 PR 검토로 인계합니다.

## 3. 대기 상태 5종 구분과 세션 연속성

작업이 멈춘 것처럼 보일 때는 아래 5가지 대기 상태를 구분해 담당자가 확인합니다.

- **의료진 선택 대기:** Builder가 제시한 A/B/C/D 선택지에 의료진이 답할 차례
- **Builder 도구 권한 대기 (`Approve once`):** 공개 문헌 검색이나 파일 추가 등 개별 도구 실행을 작업 운영자가 확인
- **Actions 실행 승인 대기 (`Approve workflows to run`):** CI가 `action_required`이면 테스트 실패로 기록하지 않고 필요한 조치를 확인합니다. 실행 승인 대기라면 저장소 소유자가 허용합니다.
- **머지 대기 (`Merge pull request`):** 검수와 CI 통과 후 의료진이 최종 반영
- **연구 실행 승인 대기 (GATE 1~3):** 구축 PR 머지 후 실제 연구 실행 시 단계별 승인

### 멈춘 단계에서 이어가기

진행, 오류, 재시도, 검수 보류와 완료 안내는 `explain-plainly`에 따라 상태, 이유, 직접 할 일 하나 또는 AI가 처리할 일을 쉬운 한국어로 먼저 씁니다. 불가피한 용어는 첫 사용 때 풀고 실제 눌러야 할 버튼만 원문을 병기합니다. 작업 버전과 반영 버전의 번호 차이만으로 내용 오류를 단정하지 않습니다. 변경 내용과 검사 대상이 일치하는지 대조하고, 근거가 부족하면 검수를 보류합니다.

- **승인:** 계획과 동의 근거를 확인합니다. 근거 없이 동의를 추정하지 않습니다. 연구 범위, 데이터, 조회, 모델, 실행 환경, 권한이나 공개 범위 등 실질 변경에만 쓰기를 멈추고 영향받는 결정과 수정 계획을 재승인받습니다.
- **조립:** 같은 세션의 파일과 작업 브랜치, 기존 PR을 먼저 대조합니다. 같은 계획이면 완료한 조립과 결정을 반복하지 않습니다. 검수 보완, 문구나 테스트는 필요한 부분만 고치고 검사와 재검수로 이어갑니다.
- **실행 틀 불일치:** 오류에 표시된 파일과 줄부터 대조합니다. `python -m harness.recommend.scaffold research/config.json --root <빈 임시 폴더>`로 표준본을 따로 만들고 기존 설정과 승인된 작업을 보존하며 잘못된 부분만 복원합니다. `label_code_checks.py`를 따로 호출하지 않습니다. 코드 검사 표시는 표준 `result_review label`에 이미 포함됩니다. 같은 계획의 기술 보정은 기존 Draft에서 재승인 없이 확인합니다.
- **검사:** 최종 승인 후 첫 `check-target` 전이나 재개 시 검사 환경이 사라졌을 때 Builder가 `python -m harness.builder_python`을 실행합니다. 현재 Python에서 `jsonschema` 등 의존성을 가져올 수 없으면 임시 가상환경에 `requirements-dev.txt`를 설치하고 다시 확인합니다. 실패하면 중단합니다. 성공 시 출력된 절대 경로로 남은 Python 명령을 실행합니다. 테스트용 독립 저장소의 합성 커밋만 서명 없이 만듭니다. 실제 작업 커밋과 전역 설정, 서명 정책, 훅, 테스트와 CI는 변경하지 않습니다. 참가자에게 환경 복구나 키 생성을 요청하지 않습니다. 원인 해결 후 실패한 검사부터 재개하고 전체 필수 검사 통과를 확인합니다.
- **검수:** 최신 변경분의 판정과 근거를 확인합니다. 검사 실패를 검수 통과로 처리하지 않습니다. 같은 오류가 반복되면 단계, 원인, 담당자와 다음 행동 하나를 안내하고 멈춥니다.
- **PR:** 승인했다는 답이나 연결 중단 후에는 현재 PR과 `main`을 다시 조회합니다. `Approved`는 `Merged`가 아닙니다. 이미 반영된 단계는 건너뛰고, 열린 PR은 재사용합니다. 조회 실패나 반영 없이 닫힌 경우는 자동 재생성하지 않습니다. 완료하면 기존 PR 링크와 다음 행동 하나만 안내하고 종료합니다. 도구 허용과 CI 실행 승인은 저장소 지침으로 없앨 수 없으며 대신 승인하거나 Merge하지 않습니다.

## 4. 완료 기준

- 기존 안전 테스트와 새로 추가한 단계 테스트가 모두 통과한다.
- 고정 부품(`harness/core/` 등)을 AI가 임의로 수정하지 않았다.
- 합의 기록에 없는 가정과 독립 리뷰 수행 여부를 PR 본문에 명시했다.
- 출력 결과에 식별 정보와 원문 텍스트가 없고 집계 수치만 있다.
- 승인 계획과 설정, 승인 쿼리, 필요한 모델 연결, `paper-analysis.yml`과 `research-collect.yml`, `research-plan.yml`, `research-run.yml`, `research-report.yml`이 일치한다. 계획·미구현·미실행 상태를 완료로 표시하지 않는다.
