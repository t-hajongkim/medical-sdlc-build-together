# 처음 한 번, 우리 과의 연구 환경 만들기

[처음 화면](README.md) → **1. 함께 만들기** → [2. 논문으로 실습하기](instructions-run.md)

**준비물은 GitHub 계정과 Copilot을 쓸 수 있는 환경입니다.** 개인 Public 복사본과 제공 데모로 진행합니다. Enterprise 가입, 병원 자료, 서명이나 키 준비는 필요 없습니다.

[내 복사본](#1-내-저장소-만들기) → [Pages 확인](#pages) → [검토 요청 허용](#permissions) → [환경 점검](#setup) → [데모 선택](#data) → [요약표](#profile) → [Builder 대화](#builder) → [최종 반영](#finish)

## 1. 내 저장소 만들기

1. [원본 템플릿](https://github.com/t-hajongkim/medical-sdlc-build-together) 오른쪽 위 **Use this template → Create a new repository**를 누르세요. [버튼 위치 보기](site/img/01-01-use-this-template.png)
2. **Owner**에서 내 계정을 고르고 **Repository name**에 `my-medical-sdlc`처럼 공백 없는 이름을 적으세요.
3. **Public → Create repository**를 누르세요. 상단에 **내 계정 / 내가 지은 이름**과 **Public**이 보이면 내 복사본입니다. 원본의 Actions는 켜거나 실행하지 마세요.

> **Public에서는 제공 데모 `demo-postgres`만 사용합니다.** NIH 공개 흉부 X선과 합성 운영 정보로 구성됩니다. 요청, 댓글, 검토 내용, 실행 기록과 파일이 공개될 수 있습니다. 공개 논문과 허용된 집계 외에 개별 영상, 행, 점수, 환자 정보나 비밀 설정을 올리거나 AI에 보내지 마세요.

<a id="pages"></a>
## 2. 웹사이트가 꺼져 있는지 확인하기

내 복사본 상단 **Settings**를 누르세요. 왼쪽 **Code and automation** 아래의 **Pages**를 선택한 뒤 오른쪽 **GitHub Pages**를 봅니다.

[![Settings에서 Pages를 선택합니다. 현재 비활성 문구와 Branch None은 꺼짐 예시입니다. 게시 주소가 있거나 상태가 불명확하면 멈춥니다.](site/pages-check.svg)](site/pages-check.svg)

- **꺼짐:** `GitHub Pages is currently disabled`처럼 비활성 상태가 명시되면 그대로 두세요. **Save**를 누르거나 게시할 위치를 고르지 않습니다.
- **켜짐 또는 불명확:** `Your site is live at`과 주소가 보이거나, 메뉴가 없거나, 게시 방식만 보이면 진행하지 마세요. 운영자에게 내 복사본의 Pages 상태 확인을 요청하세요. **화면을 찾을 수 없다는 메시지만으로 꺼졌다고 판단하지 않습니다.**

<details>
<summary>운영자용 | Pages 상태가 명확하지 않을 때</summary>

`GET /repos/{owner}/{repo}`에서 공개 범위와 `has_pages=false`를 함께 확인합니다. 이때 `/pages`의 404만으로 중단하지 않습니다. 반대로 404만으로 꺼짐을 확정할 수도 없습니다. 활성 또는 미확인이면 보류하고 임의로 설정을 바꾸지 않습니다. [기존 Upgrade 화면](site/img/02-02-pages-disabled.png)은 Private 플랜 안내이며 Public의 꺼짐 근거가 아닙니다.

</details>

<a id="permissions"></a>
### 검토 요청을 자동으로 만들 수 있게 하기

**정책상 허용된 본인 실습 복사본에서만** 확인하세요. **Settings → Actions → General**을 열고 아래쪽 **Workflow permissions**로 내려가세요. [체크란과 Save 위치 보기](site/img/02-01-workflow-permissions.png)

**Allow GitHub Actions to create and approve pull requests**가 이미 체크돼 있으면 그대로 두세요. 비어 있으면 체크하고 **Save**를 누르세요. 체크가 유지되면 준비된 것입니다. 선택이나 저장이 막혀 있으면 운영자에게 문의하세요. 이 설정은 사람의 연구 승인을 대신하지 않습니다.

<a id="setup"></a>
## 3. 데모를 열 수 있는지 확인하기

**내가 누를 곳:** 내 복사본 **Actions → Setup check → Run workflow**. 펼쳐진 창에서 `main`을 확인하고 **Run workflow**를 한 번 더 누르세요.

**자동으로 하는 일:** 데모 연결과 현재 설정을 확인합니다. 실행 중이면 다시 누르지 마세요.

**완료 표시:** 초록 체크가 뜨면 실행 제목을 열어 [요약 화면](site/img/03-02-setup-check-summary.png)을 봅니다. **데모 연결**에 초록 체크가 있고 첫 실습에서 **데이터 선택 → 아직 안 함**이면 정상입니다. 실패하거나 상태가 불명확하면 운영자에게 실행 화면 링크를 보내세요.

<a id="data"></a>
## 4. 데이터 고르기 (GATE 0)

1. **Issues → New issue → 데이터 연결 (GATE 0)**을 여세요.
2. **실제 데이터가 있나요?**에서 **아니요 — 데모 데이터로 시작 (합성 데이터, 설정 불필요)**을 선택하세요. 내 데이터용 체크란은 비워 둡니다. [선택 화면 보기](site/img/04-02-select-synthetic-demo.png)
3. 제목 앞부분을 유지해 `Connect data: 데모 실습`으로 적고 **Submit new issue**를 누르세요. 이 요청 화면을 열어 두세요.

**자동으로 하는 일:** 데이터 선택에 대한 검토 요청(PR)이 생깁니다. **Pull requests**에서 열고 내가 고른 제공 데모가 맞는지 확인하세요.

**직접 반영:** 검사가 통과하고 내용이 맞을 때 **Merge pull request → Confirm merge**를 누릅니다. **Merged**가 보이면 선택이 끝나고 요약표 작성이 시작됩니다. `Approved`는 아직 반영 전입니다.

<a id="profile"></a>
## 5. 요약표에서 영상 수와 환자 수 확인하기

**Pull requests**에 새로 생긴 **STEP 01** [요약표 검토 요청](site/img/05-01-profile-review.png)을 여세요. 앞에서 반영한 데이터 선택과는 다른 요청입니다.

| 확인할 항목 | 제공 데모에서 읽는 법 |
|---|---|
| 한 건의 의미 | 환자 153명의 영상 272장입니다. 한 사람이 여러 번 촬영할 수 있어 한 건은 환자 한 명이 아니라 영상 한 장입니다. |
| 비교할 그룹 | 촬영 방향, 성별, 연령대별 건수와 누락을 보세요. 표에 없는 그룹 조합의 수는 추정하지 않습니다. |
| 소견의 의미 | 자동으로 추출한 표시입니다. 의료진이 확정한 진단이 아닙니다. |

자료와 단위가 맞고 검사도 통과했다면 **Merge pull request → Confirm merge**를 누르세요. **데이터 선택과 요약표 모두 Merged**여야 다음으로 넘어갑니다. 다르면 반영하지 말고 운영자에게 알리세요.

<a id="6-agents-채팅으로-우리-과-파이프라인-틀-조립하기"></a>
<a id="builder"></a>
## 6. Copilot과 우리 과에 맞게 만들기

일반 Chat이 아니라 **내 복사본 → Agents → `medical-sdlc-builder`**를 선택하세요. [선택 위치 보기](site/img/build-08-select-builder.png) 아래 한 문장만 보내세요.

```text
우리 과에 맞는 연구 환경을 만들어줘
```

[![한 번에 한 질문씩 진료과, 목적과 비교 기준, 모델을 고릅니다. 마지막에는 계획을 읽고 조립 또는 수정을 선택합니다.](site/builder-choices.svg)](site/builder-choices.svg)

**[질문 카드](site/img/build-10-question-choices.png)가 하나씩 나옵니다.** 해당 선택지를 누르거나 짧게 답하세요. 이미 정한 내용은 건너뛰며, 준비가 더 필요한 경우만 추가로 묻습니다.

1. **어느 과인가요?** 예: `영상의학과`. 목록에 없으면 `피부과`처럼 직접 적으세요. 다른 과의 학술지로 대신하지 않습니다.
2. **무엇을 비교할까요?** 예: `촬영 방향별 영상 수와 예측 오류 비교`. 성별로 비교하거나 연령대별 자료 구성만 볼 수도 있습니다. 작은 그룹은 차이를 해석하기 어렵습니다.
3. **어떻게 분석할까요?** 처음 오류 비교를 연습한다면 A, 건수만 본다면 D를 고르세요.

<a id="models"></a>

| 선택지 | 무엇을 알 수 있나요? |
|---|---|
| **A. ZeroR** | 가장 흔한 답을 모든 영상에 적용해 맞고 틀린 비율을 봅니다. 영상을 판독하지 않습니다. |
| **B. DenseNet121** | 제공 DB의 정면 흉부 영상을 GitHub Actions CPU에서 읽고 18개 소견별 평균 점수를 봅니다. 질환 확률이나 정확도는 아닙니다. 학습 자료와 겹칠 수 있어 비상업 연구로만 사용합니다. [영상과 모델 준비 조건](harness/build-protocol.md#d-041)이 맞지 않으면 멈춥니다. |
| **C. Self-hosted 또는 Azure Foundry GPU** | 기관 장비를 쓰거나 [Foundry 준비 점검](harness/build-protocol.md#azure-foundry-gpu)을 선택합니다. Foundry를 골랐을 때만 배포 여부를 묻습니다. 점검을 통과해도 Foundry에서 분석할 수 없습니다. |
| **D. 모델 없음** | 예측하지 않고 그룹별 집계만 봅니다. |

**마지막 카드에서 결정하세요.** 앞의 세 답은 임시 합의입니다. 종합 계획과 흐름도(Mermaid)에서 자료, 비교 그룹, 모델, 결과 예시와 한계를 확인하세요. 학술지, 학회, 검색어의 출처와 일정도 봅니다. 기본은 매일 한국 시간 09:00입니다.

- 바꾸려면 **학술지 수정**, **주기 변경**, **기타 수정** 중 하나를 누르세요. 바뀐 부분을 확인한 뒤 새 계획을 읽습니다.
- 동의할 때만 **이 계획대로 조립해 주세요**를 누르거나 그대로 보내세요. 이것이 조립의 최종 승인입니다. `A` 한 글자나 도구 허용으로 대신할 수 없습니다.

<a id="finish"></a>
## 7. 완성된 연구 환경 반영하기

**자동으로 하는 일:** Builder가 승인한 내용을 [임시 검토 요청(Draft)](site/img/07-04-copilot-draft-pr.png) 하나에 모읍니다. 대화에서 동의했다고 연구가 시작되지는 않습니다.

1. **Pull requests**에서 구축 요청을 열고 **한눈에 보기**, **검수 결과**, **가정 사항**을 읽으세요. 내가 고른 조건과 다른 부분, 수정 요청, 판단 보류가 있으면 먼저 확인하세요. 자가 점검은 독립 검수가 아닙니다.
2. 작성과 검수가 끝났는데 `Draft`라면 **Ready for review**를 누르세요. [최신 검사](site/img/08-02-ci-pipeline-progress.png)가 모두 초록 체크인지 확인하세요. 실행 허용이 필요하면 운영자에게 알리세요.
3. 내용에 동의하면 **Merge pull request → Confirm merge**를 누르세요. 앞의 데이터 선택, 요약표와 별개로 **구축 요청은 한 번만** 반영합니다.

**Merged**가 보이고 실행 권한이 있으면 추가 채팅 없이 첫 논문 검색이 시작됩니다. 구축 요청 댓글에서 진행 상황을 확인하고 **[논문 추천함으로 이동하세요 →](instructions-run.md#inbox)**

<a id="8-build-단계에서-막혔을-때"></a>
## 8. 다음 화면이 나타나지 않으면

| 보이는 상태 | 다음 행동 |
|---|---|
| 데이터 선택이나 요약표 요청이 없음 | 처음 제출한 요청의 댓글과 앞 단계의 **Merged** 표시를 확인하세요. 새 요청을 만들지 마세요. |
| Builder가 안 보이거나 같은 질문을 반복함 | 내 복사본의 **Agents**인지 확인하고, 같은 대화에 반영한 요청 링크를 알려 주세요. |
| `Needs attention`, 검사 대기, 빨간 표시 | 해당 화면 링크와 멈춘 단계를 운영자에게 보내세요. 서명이나 키를 직접 만들지 마세요. |
| `Connection paused` | 다시 연결한 뒤 같은 대화와 검토 요청에서 이어가세요. 같은 오류가 반복되면 중단하세요. |

<details>
<summary>운영자용 | 작업 대기와 오류 구분</summary>

- **데이터:** `GATE 0 connect data`와 `Runtime profile` 기록을 확인합니다. Public에서는 `main`의 `data/data-source.json`이 `data/demo/data-source.json`과 정확히 일치하고 해당 선택 PR과 요약표 PR이 모두 반영돼야 합니다. 이름만으로 승인하지 않습니다.
- **권한:** 403이면 위의 검토 요청 생성 권한을 확인합니다. [Approve once](site/img/build-12-approve-once.png)는 개별 도구 실행, [Approve workflows to run](site/img/08-01-copilot-approve-ci.png)은 검사 실행 허용입니다. 둘 다 Merge가 아닙니다.
- **검사:** `Files changed`에서 보호 파일 변경 여부를 보고 최신 `pull_request` 검사와 독립 검수 결과를 확인합니다. `NEEDS_FIX`는 수정, `CANNOT_JUDGE`는 근거 보완이 필요합니다. [훅 중단 예시](site/img/11-01-builder-hook-stopped.png)나 서명 오류가 보이면 [공동 구축 절차](harness/build-protocol.md)에 따라 원인을 해결한 뒤 기존 요청에서 실패한 단계부터 재개합니다. 검사를 끄지 않습니다.

</details>

<details>
<summary>별도 실습 | 기관 자료 또는 직접 만든 자료를 쓰려면</summary>

Public에 기관 자료, 외부 자료, 출처가 불명확한 자료를 넣지 않습니다. 출처와 사용 승인을 확인한 **별도 Private 저장소**에서 Pages를 꺼 두세요. 기관 담당자와 [정제 및 가명화 기준](data/README.md#병원에-기존-db가-있다면)을 확인하고 내 데이터 체크리스트를 작성합니다. 원자료 대신 [데이터 설명서](data/README.md)를 검토하고 반영해야 요약이 시작됩니다.

[합성 자료로 DB 만들기](data/container-example/README.md) / [합성 도형으로 영상 준비 연습](data/container-example/README.md#영상까지-준비하기-선택)

</details>
