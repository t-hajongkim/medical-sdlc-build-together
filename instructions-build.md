# Part 1. Build Together 실습 안내 (파이프라인 함께 만들기)

[![전체 구조: 제공 데모와 요약표 승인, 연구 절차 구축, 논문 선택, 계획 승인 후 분석과 결과 검토 후 게시](site/architecture.svg)](site/architecture.svg)

내 복사본에서 데이터 선택, 요약표, 연구 절차를 **세 번에 나누어 반영**합니다. 10단계에서 구축을 마치고 11~12단계에서 웹 게시와 첫 수집을 확인합니다.
화면을 누르면 크게 볼 수 있습니다. 저장소 이름과 번호는 본인 화면을 기준으로 보세요.

> **원본 템플릿에서는 Actions를 켜지 마세요.** Public·Private·Internal 복사본에서 제공 데모 `demo-postgres`(NIH 공개 흉부 X선과 합성 운영 정보)로 실습합니다. Internal은 기업 내 다른 구성원도 볼 수 있으므로 기관 자료를 넣지 마세요.
>
> Issue, PR, Actions 로그와 Artifact는 공개될 수 있습니다. 공개 논문과 허용된 집계만 남기세요. 개별 영상, 행, 점수와 민감정보는 올리거나 AI에 보내지 마세요. 기관 자료는 사용 승인을 받은 별도 Private 저장소에서만 다루며 이번 실습에는 넣지 않습니다.

## 목차

- [0. 전체 순서와 버튼 정리](#0-전체-순서와-버튼-정리)
- [1. 내 저장소 만들기](#1-내-저장소-만들기)
- [2. 기본 설정 확인 (처음 한 번만)](#2-기본-설정-확인-처음-한-번만)
- [3. 환경 점검 실행하기 (Setup check)](#3-환경-점검-실행하기-setup-check)
- [4. 데이터 고르기 (GATE 0)](#4-데이터-고르기-gate-0)
- [5. 데이터 요약표 확인하고 승인하기 (STEP 01)](#5-데이터-요약표-확인하고-승인하기-step-01)
- [6. Agents 채팅으로 우리 과 파이프라인 틀 조립하기](#6-agents-채팅으로-우리-과-파이프라인-틀-조립하기)
- [7. 종합 계획과 구조도 검토 후 조립 승인하기](#approval)
- [8. 구축안 한 건과 검사 결과 확인하기](#draft)
- [9. 최신 변경분의 독립 검수 확인하기](#review)
- [10. 자동 안전 검사 확인 후 구축안 반영하기](#finish)
- [11. GitHub Pages 게시 설정하기](#pages)
- [12. 첫 수집과 논문 추천함 확인하기](#collect)
- [Build 단계에서 막혔을 때](#8-build-단계에서-막혔을-때)

---

## 0. 전체 순서와 버튼 정리

### 0-1. 전체 흐름 한눈에 보기

- **화면 용어:** Issue는 요청을 남기는 곳, 검토 요청(PR)은 변경안을 확인하는 곳입니다. Merge는 검토한 내용을 내 저장소에 반영하는 동작입니다.
- **처음이라면** 제공 데모를 고르고 촬영 방향을 비교해 보세요. 모델은 영상을 판독하지 않는 단순 비교 기준인 ZeroR을 추천합니다.
- **준비:** 데이터 선택과 요약표는 AI 없이 처리합니다. 두 검토 요청(PR)을 각각 확인하고 반영합니다. Builder는 승인된 요약표로 연구 조건을 논의합니다.
- **구축:** 채팅에서 계획을 승인하면 Builder가 연구 요청 양식과 자동 작업을 하나의 구축 PR에 모읍니다. **1회 Merge는 이 구축 PR만** 뜻합니다.

### 0-2. 화면별로 할 일

| 탭 | 열어 둘 화면 | 언제 보나요 |
|---|---|---|
| **탭 1 (작업)** | 내 저장소의 Issues 또는 Pull requests | 데이터 선택, 검토 요청(PR) 확인, 최종 반영(Merge) |
| **탭 2 (진행 확인)** | 같은 저장소의 Actions | 자동 작업 진행 상태 확인 |
| **탭 3 (대화)** | 내 저장소의 **Agents 탭** | Builder의 질문에 답해 파이프라인 틀을 조립할 때 |

---

## 1. 내 저장소 만들기

**현재 화면: 원본 템플릿 저장소**

1. GitHub에 로그인하고 [원본 템플릿](https://github.com/t-hajongkim/medical-sdlc-build-together)을 여세요.
2. 오른쪽 위 초록색 **Use this template** → **Create a new repository**를 누릅니다.

[![Use this template 메뉴에서 Create a new repository 선택](site/img/01-01-use-this-template.png)](site/img/01-01-use-this-template.png)

3. **Owner**에서 본인 계정 또는 조직을 선택하고, **Repository name**에 공백 없는 이름을 적습니다 (예: `my-medical-sdlc`).
4. 개인은 **Public** 또는 **Private**, 조직은 정책상 허용된 **Public**, **Private**, **Internal** 중 하나를 선택한 뒤 **Create repository**를 누릅니다.

**완료 확인:** 상단에 선택한 소유자, 저장소 이름과 공개 범위가 보입니다.

여기부터는 원본이 아니라 방금 만든 **내 저장소**에서 진행합니다.

---

## 2. 기본 설정 확인 (처음 한 번만)

복사본의 **Actions** 탭에서 자동 작업을 사용할 수 있는지 확인합니다. 사용이 제한돼 있으면 저장소 관리자에게 문의하세요. 원본의 설정은 복사되지 않습니다.

<a id="permissions"></a>
### 2-1. 검토 요청(PR) 자동 생성 허용하기

**현재 화면: 내 저장소 → Settings → Actions → General**

1. 맨 아래 **Workflow permissions**로 내려갑니다.
2. **Allow GitHub Actions to create and approve pull requests**가 비어 있을 때만 체크하고 **Save**를 누르세요. 이미 체크되어 있으면 그대로 두세요.

이 설정은 자동 작업이 검토 요청을 만들 수 있게 합니다. 연구 계획을 대신 승인하지는 않습니다. 선택할 수 없다면 조직 관리자에게 문의하세요.

[![Actions의 PR 자동 생성 허용 체크박스와 Save 버튼](site/img/02-01-workflow-permissions.png)](site/img/02-01-workflow-permissions.png)

### 2-2. Pages 설정 위치 확인하기

**현재 화면: 내 저장소 → Settings → Pages**

아래는 아직 설정하지 않은 화면 예시입니다. 이미 **GitHub Actions**를 선택했다면 그대로 두세요. [환경 점검](#setup)부터 진행하고 [Build 마무리](#pages)에서 게시 방식을 확인합니다.

[![GitHub Pages 설정 전 화면 예시](site/img/02-02-pages-disabled.png)](site/img/02-02-pages-disabled.png)

**완료 확인:** 자동 작업의 PR 생성 허용란이 체크되어 있습니다. Pages 게시 방식은 [11단계](#pages)에서 설정해도 됩니다.

---

<a id="setup"></a>
## 3. 환경 점검 실행하기 (Setup check)

**현재 화면: 탭 2 (내 저장소 → Actions)**

1. 왼쪽 목록에서 **Setup check**를 선택합니다.
2. 오른쪽 **Run workflow**를 누르고 `main`을 확인한 뒤 펼쳐진 창에서 **Run workflow**를 한 번 더 누릅니다.
3. 실행이 끝나면 실행 제목을 누릅니다.

**완료 확인:** 데모 연결에 초록 체크가 보입니다. 처음 시작할 때 데이터 선택은 `아직 안 함`이 맞습니다.

[![Setup check 실행 요약표](site/img/03-02-setup-check-summary.png)](site/img/03-02-setup-check-summary.png)

---

<a id="data"></a>
## 4. 데이터 고르기 (GATE 0)

제공된 데모 DB는 따로 설치할 필요가 없습니다.

**현재 화면: 탭 1 (내 저장소 → Issues)**

1. **New issue → 제공 데모 실습 (GATE 0)** 양식을 엽니다. Private 확인란이 보이면 일반 양식을 연 것입니다. 체크하지 말고 데모 전용 양식으로 돌아가세요.
2. “**실제 데이터가 있나요?**”에서 “**아니요 — 데모 데이터로 시작 (합성 데이터, 설정 불필요)**”를 고르세요. 다른 자료를 입력하거나 첨부하지 마세요.
3. 제목 `Connect data: 데모 실습`을 그대로 두고 **Create** 또는 **Submit new issue**를 누르세요.

**PR이 생기지 않으면** Actions → GATE 0 connect data → `check-access`를 확인하세요. 작성자 표시가 `CONTRIBUTOR`여도 Issue 작성자와 제출·수정한 사람이 모두 현재 저장소의 `write`, `maintain`, `admin` 중 하나이면 진행합니다. 권한 조회 실패나 읽기 전용이면 중단됩니다. Setup check 성공은 요청 권한이나 Pages 접근 제한을 보장하지 않습니다. 두 PR이 반영되기 전에는 구축하지 마세요.

아래는 기존 양식에서 같은 데모 항목을 선택하는 예시입니다. 전용 양식에는 데모 항목만 있습니다.

[![제공 데모 데이터 선택 화면](site/img/demo-choice.png)](site/img/demo-choice.png)

### 4-1. 데이터 선택 PR 반영하기

원 Issue 댓글의 링크 또는 **Pull requests → Data: 데모 데이터로 시작**을 여세요.

1. **Files changed**에서 제공 데모 `demo-postgres`를 선택한 변경만 있는지 확인하세요.
2. **Conversation** 아래에 **1 workflow awaiting approval**이 보이면 **Approve workflows to run**을 누르세요. 이 버튼은 검사만 시작합니다. 이미 실행 중이면 기다리세요.

[![검사 대기 표시와 Approve workflows to run 버튼](site/img/08-01-copilot-approve-ci.png)](site/img/08-01-copilot-approve-ci.png)

3. **All checks have passed**가 표시되면 **Merge pull request → Confirm merge**를 누르세요. 검사가 실패하면 반영하지 마세요.

**완료 확인:** 데이터 선택 PR에 **Merged**가 보이면 첫 번째 반영이 끝났습니다. **Actions → Runtime profile**이 자동으로 요약표를 만들고 새 PR을 엽니다.

---

<a id="profile"></a>
## 5. 데이터 요약표 확인하고 승인하기 (STEP 01)

데이터 선택 PR을 Merge하면, 고정 프로그램이 AI 없이 안전한 요약표(`research/analysis/_profile/data-profile.json`)를 만들어 **`Profile: 우리 데이터 요약`** PR을 자동으로 엽니다.

**현재 화면: 탭 1 (Pull requests → Profile: 우리 데이터 요약)**

PR 본문의 표에서 아래 4가지를 확인합니다. 잘못된 값이나 식별 정보가 보이면 반영하지 말고 담당자에게 알리세요.

- [ ] **영상 수와 환자 수:** 데모의 기록 1건은 영상 한 장입니다. 같은 환자가 여러 번 촬영할 수 있어 환자 153명의 영상은 총 272장입니다. 표의 단위와 건수를 확인하세요.
- [ ] **자동 추출 라벨과 임상 정답:** 자동 추출된 소견을 임상에서 확인한 정답으로 오인하지 않았나요?
- [ ] **비교 기준:** 촬영 방향별 분포가 AP(앞에서 뒤로) 88장, PA(뒤에서 앞으로) 184장으로 총 272장인지 확인하세요. 비교에 필요한 정보와 누락 건수도 살펴보세요.
- [ ] **숨겨야 할 열:** 개인정보나 판독문 원문이 분포에 나와 있지 않나요?

[![요약표 PR 상단에서 영상 272장과 대상자 153명 확인](site/img/profile-counts.png)](site/img/profile-counts.png)

### 5-1. 요약표 PR 반영하기

1. **Files changed**에서 요약표만 추가됐는지 확인하세요. 표에 없는 그룹 조합의 건수는 추정하지 마세요.
2. **Conversation** 아래에 **1 workflow awaiting approval**이 보이면 **Approve workflows to run**을 누르세요. 이 버튼은 검사만 시작합니다. 이미 실행 중이면 기다리세요.

[![검사 대기 표시와 Approve workflows to run 버튼](site/img/08-01-copilot-approve-ci.png)](site/img/08-01-copilot-approve-ci.png)

3. **All checks have passed**가 표시되면 **Merge pull request → Confirm merge**를 누르세요. 검사가 실패하면 반영하지 마세요.

**완료 확인:** 데이터 선택과 요약표 PR이 모두 **Merged**이면 두 번째 반영까지 끝났습니다. 이제 직접 **Agents**를 여세요. 대화가 자동으로 시작되지는 않습니다.

---

<a id="builder"></a>
## 6. Agents 채팅으로 우리 과 파이프라인 틀 조립하기

1. 일반 Chat 대신 내 저장소 상단의 **Agents** 탭을 열고 `medical-sdlc-builder`를 선택합니다.

[![내 저장소 Agents 탭에서 medical-sdlc-builder 선택](site/img/build-08-select-builder.png)](site/img/build-08-select-builder.png)

2. 아래 한 문장만 보내세요.

```text
우리 과에 맞는 연구 환경을 만들어줘
```

3. Builder가 승인된 데이터와 요약표, 기존 설정을 확인합니다. 기본 질문 세 가지 중 이미 정한 항목은 건너뜁니다. 질문 카드에서 원하는 항목 하나를 누르세요. 카드가 없을 때만 `A`처럼 한 글자나 한 줄로 답하세요.

질문마다 선택지가 다르므로 현재 카드의 내용을 읽고 고르세요.

<a id="models"></a>

   - **진료과 또는 연구 분야:** 여섯 분야는 예시입니다. 예를 들어 목록에 피부과가 없다면 `피부과`라고 입력하세요. 영문명과 학술지 목록을 직접 준비할 필요가 없습니다.
   - **연구 목적과 비교 기준:** 요약표를 보고 한 조합을 고릅니다. 예: 촬영 방향별 영상 수와 예측 오류 비교, 성별 영상 수와 오류 비교, 연령대별 자료 구성만 보기. 작은 그룹은 차이 해석이 어렵습니다.

     [![촬영 방향과 성별 등 비교 기준 선택 예시](site/img/build-10-question-choices.png)](site/img/build-10-question-choices.png)

   - **모델과 실행 환경:** 선택 전에 역할과 한계, 지원 여부를 확인합니다. 처음 오류를 비교한다면 A, 자료 구성만 보려면 D를 추천합니다.
     - **A. ZeroR (제공 데모 추천)**: 그룹별 영상 수를 집계하고 가장 흔한 답을 모든 영상에 적용해 얼마나 맞고 틀리는지 봅니다. 영상을 판독하지 않습니다.
     - **B. DenseNet121 (제공 DB 영상, Actions CPU)**: 사람이 연구 계획을 반영한 뒤 정면 흉부 X선을 읽고 18개 소견별 평균 점수를 비교합니다. 점수는 질환 확률이나 정확도가 아닙니다. 학습 자료와 겹칠 수 있어 비상업 연구 실습에서만 사용하세요. 합성 도형과 CSV는 지원하지 않습니다. 영상 또는 가중치가 없거나 맞지 않으면 멈춥니다. [준비 조건](harness/build-protocol.md#d-041)을 확인하거나 다른 방식을 직접 선택하세요.
     - **C. Self-hosted 또는 Azure Foundry GPU**: 기관 컴퓨터에서 지참 모델을 실행하려면 Self-hosted를 고르세요. 모델명과 입력, 기관 컴퓨터의 준비 여부를 확인합니다. **Foundry는 준비 점검만 가능**합니다.
     - **D. 모델 없음**: A와 같은 영상 수 집계만 합니다. 예측이나 성능 평가는 하지 않습니다.

**Foundry를 고른 경우에만** 이미 배포된 GPU 모델이 있는지 묻습니다. 없거나 모르면 모델을 다시 선택하세요. 있다면 기관 담당자가 [모델 버전, 입출력과 권한](harness/build-protocol.md#azure-foundry-gpu)을 확인합니다. 주소, 키, 환자 자료는 채팅에 넣지 마세요. 점검을 통과해도 Azure에서 분석할 수 없습니다. 보류하거나 지원 방식을 직접 고르세요. 다른 답은 유지됩니다.

**완료 확인:** 분야, 목적과 비교 기준 한 조합, 모델과 실행 환경이 내 선택과 맞습니다. 여기까지의 답변은 **임시 합의**입니다.

---

<a id="approval"></a>
## 7. 종합 계획과 구조도 검토 후 조립 승인하기

1. 채팅에 나온 종합 계획과 구조도(Mermaid)에서 선택한 데이터, 비교 기준, 모델과 실행 환경을 대조하세요.
2. 학술지, 학회, 검색어와 각각의 출처, 수집 주기(기본 매일 09:00 KST)를 확인하세요. `학술지 수정`, `주기 변경`, `기타 수정`을 고르면 변경 부분만 다시 확인합니다.
3. 수정한 내용을 포함해 계획에 동의하면 **이 계획대로 조립해 주세요** 버튼을 누릅니다. 카드가 없으면 같은 문구를 그대로 입력하세요. `A`만으로는 최종 승인되지 않습니다.

질문 중에는 외부 사이트를 열지 않습니다. 기본 목록과 이미 승인한 목록은 다시 검색하지 않습니다. 최종 계획 승인 후 추가 요청한 항목만 공식 링크를 찾아 넣습니다. 알려주신 공개 공식 주소는 그대로 쓰며, 본문을 열거나 링크마다 승인을 요청하지 않습니다. 불분명한 주소는 추측하지 않습니다. 연구 범위가 달라지면 변경분만 다시 승인받습니다. 실제 논문 조사는 Run에서 진행합니다.

**완료 확인:** 대화에 최종 승인 문구가 남고 Builder가 조립을 시작합니다. 이는 개별 논문의 분석 승인이 아닙니다.

---

<a id="draft"></a>
## 8. 구축안 한 건과 검사 결과 확인하기

조립 중 `Needs attention`이 보이면 작업 운영자가 도구의 작업 내용을 확인한 후 `Approve once`로 이번 실행만 허용합니다.

[![Builder 도구 실행 허용 Approve once 화면](site/img/build-12-approve-once.png)](site/img/build-12-approve-once.png)

Builder가 알려 준 임시 검토 요청(Draft PR)을 엽니다. **Files changed**에서 다음 내용이 한 건에 모였는지 확인하세요.

- 연구 설정, 승인된 데이터 조회 방법, 선택한 모델 또는 모델 없음
- 논문 분석 요청 양식과 네 가지 자동 작업(논문 수집, 계획, 분석, 보고서 갱신)

조립 직후와 구축 PR 검사에서 실행 파일을 표준본과 대조합니다. 다르면 표시된 파일과 첫 차이 위치를 Builder에게 알려 같은 PR에서 고치세요. 연구 범위, 데이터, 모델이나 권한이 달라지면 바뀐 계획을 다시 승인합니다. 같은 계획의 문구나 테스트 보완에는 재승인이 필요 없습니다.

**완료 확인:** 구축 PR이 한 건이고, 조립한 파일의 표준본 대조와 테스트 통과 기록이 있습니다. 아직 반영하지 마세요.

---

<a id="review"></a>
## 9. 최신 변경분의 독립 검수 확인하기

구축 PR 본문의 **검수 결과**에서 `medical-sdlc-reviewer`가 검수한 버전(커밋 SHA)이 **Commits**의 마지막 변경과 일치하는지 확인하세요. 이 검수는 실행 절차와 안전 규칙을 확인하며, 연구 결과를 검증하는 절차가 아닙니다.

| 판정 | 다음 행동 |
|---|---|
| `PASS` | 검수 대상이 최신 변경분이면 10단계로 이동합니다. |
| `NEEDS_FIX` | 같은 Draft에서 수정을 요청하고 검사와 독립 검수를 다시 받습니다. |
| `CANNOT_JUDGE` | 부족한 비교 근거를 보완한 뒤 다시 검수받습니다. |
| 독립 리뷰 미수행(자가 점검) 또는 이전 버전의 `PASS` | Draft를 유지하고 담당자에게 최신 변경분의 독립 검수를 요청합니다. |

**완료 확인:** 최신 변경분의 독립 검수가 `PASS`입니다. 그 전에는 병합하지 마세요.

---

<a id="finish"></a>
<a id="7-자동-안전-검사-승인하고-최종-반영하기-1회-merge"></a>
## 10. 자동 안전 검사 확인 후 구축안 반영하기

<a id="7-0-채팅의-계획-승인과-별개인-버튼-3가지"></a>
### 채팅의 계획 승인과 별개인 버튼 3가지

| 화면과 버튼 | 하는 일 | 누가 언제 누르나요 |
|---|---|---|
| **Agents 세션 → `Approve once`** | Builder가 개별 도구를 실행하도록 허용 | 작업 운영자 (조립 중 `Needs attention` 대기 시) |
| **PR 화면 → `Approve workflows to run`** | GitHub Actions 자동 안전 검사(CI) 실행 허용 | 저장소 소유자 (조립 완료 후 PR 검토 시) |
| **PR 화면 → `Merge pull request`** | 검토를 마친 내용을 저장소에 최종 반영 | 반영 권한이 있는 담당자 (구축 PR 한 건) |

**현재 화면: 탭 1 (Pull requests → Builder가 만든 작업 PR)**

1. PR 본문의 **진행 현황**, **한눈에 보기**, **검수 결과**, **가정 사항**을 승인한 계획과 대조하세요.
2. 상단 **Files changed** 탭에서 기본 안전 설정을 건드리지 않았는지 확인합니다.

아래는 **Draft** 표시 위치 예시입니다. 제목은 내 요청과 다를 수 있습니다.

[![구축 요청 제목 아래 Draft 표시](site/img/07-04-copilot-draft-pr.png)](site/img/07-04-copilot-draft-pr.png)

3. 조립이 끝난 Draft라면 **Ready for review**를 누릅니다. 검사 실행 허용이 필요할 때만 권한자가 **Approve workflows to run**을 누릅니다. 이 버튼은 데이터 선택이나 요약표 PR에서도 나타날 수 있습니다.

[![PR에서 자동 검사 실행을 허용하는 Approve workflows to run 버튼](site/img/08-01-copilot-approve-ci.png)](site/img/08-01-copilot-approve-ci.png)

4. 최신 변경분의 독립 검수 `PASS`와 자동 안전 검사(CI) **All checks have passed**를 모두 확인한 뒤 **Merge pull request → Confirm merge**를 누릅니다. 변경이 추가됐다면 [9단계](#review)부터 다시 확인하세요.

**완료 확인:** 구축 PR에 **Merged**가 보이면 세 번째 반영으로 구축이 끝났습니다. 첫 논문 수집이나 웹 게시까지 끝났다는 뜻은 아닙니다.

[![CI 실행 요약 화면의 연구 파이프라인 진행 현황 표](site/img/08-02-ci-pipeline-progress.png)](site/img/08-02-ci-pipeline-progress.png)

---

<a id="pages"></a>
<a id="build-마무리-웹-대시보드-게시-설정"></a>
## 11. GitHub Pages 게시 설정하기

**웹 게시를 사용하지 않거나 지원하지 않는 경우** 이 단계를 건너뛰세요. Pages가 꺼져 있으면 추천함에서 직접 요청하고 [결과 Artifact](instructions-run.md#web-results)를 받습니다. 설정 조회 실패는 꺼짐을 의미하지 않습니다.

1. 복사본의 **Settings → Pages**를 엽니다. Public은 공개 게시, Private과 Internal은 접근 제한 게시만 허용합니다. 접근 제한이 불가능하면 게시하지 마세요.
2. **Build and deployment → Source**에서 **GitHub Actions**를 선택합니다. 브랜치나 별도 사이트 템플릿은 선택하지 마세요.
3. 이미 선택되어 있으면 그대로 두세요. 아래에 보이는 **Configure**는 누르지 않습니다. 메뉴를 변경할 권한이 없다면 저장소 관리자에게 요청하세요.

**완료 확인:** Source에 **GitHub Actions**가 표시됩니다. 첫 후보가 반영되기 전에는 웹 주소가 없어도 됩니다.

[![Settings에서 Pages의 Source를 GitHub Actions로 선택](site/pages-check.svg)](site/pages-check.svg)

> 세 환경 모두 `main`의 데모 설명서가 제공본과 정확히 일치하고 데이터 선택 PR과 요약표 PR이 모두 반영되어야 합니다. 사람의 계획 승인과 결과 검토는 그대로 필요합니다.

---

<a id="collect"></a>
## 12. 첫 수집과 논문 추천함 확인하기

1. **구축 PR 댓글**에서 첫 수집 상태를 확인하세요. 실행 권한이 있으면 설정 반영 직후 추가 채팅 없이 **Actions → Research collect**가 시작됩니다. 이후에는 정한 일정에 OpenAlex, arXiv, PubMed를 검색합니다.
2. 새 논문이 있으면 AI 사전 검토를 시도합니다. 후보 PR에서 **AI 미검토** 여부와 반영 상태를 따로 보세요. 최신 CI 통과 후에만 자동 반영을 시도합니다. **Open**이면 상태 댓글을 읽고, **Closed**에서는 **Merged** 표시를 확인하세요.
3. 첫 후보 반영 후 **Issues → 논문 추천함**을 여세요. 웹 게시가 끝나면 **Research Atlas에서 논문 탐색** 링크가 나타납니다.

| 화면에 보이는 상태 | 확인할 내용 |
|---|---|
| 신규 후보 없음 | 검색은 성공했지만 새 PR은 열리지 않습니다. 이전 목록은 유지되며, 첫 후보가 없으면 추천함도 아직 없습니다. |
| 수집 실패 또는 시작 기록 없음 | 구축 PR 댓글과 **Actions → Research collect**에서 실행 권한과 실패한 단계를 확인하세요. |
| 후보 반영 후 게시 지연 또는 실패 | 추천함에서 직접 요청할 수 있습니다. **Actions → Research atlas** 상태를 확인하고, Pages를 뒤늦게 설정했다면 내 복사본에서 **Research atlas → Run workflow → main**으로 게시만 다시 실행하세요. |

**완료 확인:** 첫 수집에서 신규 후보가 없었는지, 또는 반영된 후보가 추천함에 있는지 확인했습니다. 후보가 있다면 [Part 2. 연구 실행](instructions-run.md#choose)에서 한 편을 골라 별도 Issue를 제출하세요. 임상 질문은 비워도 됩니다.

**연구 요청이 보류되면** 원래 Issue에서 사유와 대안을 확인하고 [같은 요청에서 상담](instructions-run.md#cloud-agent)하세요. 기존 조건이면 권한자가 `/resume-approved`로 재조사를 요청합니다. 비교 기준 변경은 별도 승인 후 재조사하며, 근거가 부족하면 보완 전까지 보류합니다.

사전 조사를 통과한 뒤 공개 논문 해설을 검증하고 계획 PR을 엽니다. 사람이 계획을 반영해야 본 분석이 시작됩니다. 결과 PR의 코드 검사와 AI 검토 의견은 사람의 승인을 대신하지 않습니다. 최신 보고서를 사람이 검토하고 반영한 뒤에만 실습 결과를 게시합니다.

---

<a id="8-build-단계에서-막혔을-때"></a>
## Build 단계에서 막혔을 때

| 상황 | 할 일 |
|---|---|
| `medical-sdlc-builder`가 안 보입니다 | 전역 링크 대신 **내 저장소 → Agents 탭**에서 열었는지 확인합니다 |
| 데이터 PR이 보이지 않습니다 | 원 Issue의 `Connect data` 제목과 댓글, **Actions → GATE 0 connect data**를 확인합니다. |
| 요약표 PR이 보이지 않습니다 | 데이터 설명서가 `main`에 반영됐는지 확인합니다. **Actions → Runtime profile**에서 대기 중이면 기다리고 실패하면 해당 단계의 기록을 확인합니다 |
| 채팅이 멈춘 채 진행되지 않습니다 | `Needs attention`이 보이면 PR이 아니라 **Builder 세션 화면**에서 `Approve once` 대기인지 확인합니다. `Connection paused`면 재연결 후 같은 세션과 같은 PR로 이어갑니다 |
| 이미 승인한 PR을 또 묻습니다 | 해당 PR의 `Merged` 표시를 확인하세요. `Approved`는 검토 동의일 뿐입니다. 이미 반영했다면 같은 대화에 PR 링크를 주고 다음 단계부터 이어가세요 |
| 요약표를 찾지 못합니다 | 5장의 PR과 현재 `main`에 요약표가 있는지 확인하세요. 반영됐다면 경로나 읽기 권한을 확인합니다. 원자료는 채팅에 넣지 마세요 |
| 조립이나 검사가 반복됩니다 | 기존 구축 PR에서 마지막으로 끝난 단계와 오류를 확인합니다. 새 PR을 만들지 말고 원인을 고친 뒤 멈춘 단계만 이어가세요 |
| 자동 PR 생성이 `403`으로 실패합니다 | 2-1의 **Allow GitHub Actions to create and approve pull requests** 체크와 **Save**를 확인하세요 |

`hook errored`가 보이면 새 요청을 만들지 말고 멈춘 단계와 화면 링크를 담당자에게 보내세요.

[![Builder 작업이 중단된 화면 예시](site/img/11-01-builder-hook-stopped.png)](site/img/11-01-builder-hook-stopped.png)
