# Part 1. Build Together 실습 안내 (파이프라인 함께 만들기)

이 문서는 **최초 1회, 우리 과에 맞는 연구 파이프라인 실행 틀을 조립하는 과정(Build Together)** 안내입니다.
조립이 끝나고 최종 반영(Merge)까지 마치면 **[Part 2. Run Pipeline 실습 안내 (instructions-run.md)](instructions-run.md)**로 넘어가 실제 연구를 실행합니다.

**GitHub 웹페이지에서 진행합니다.** 개인 PC에 프로그램을 설치하거나 코드를 직접 쓸 필요는 없습니다.
화면 이미지는 실제 실습 예시입니다. 저장소 이름과 번호는 본인 화면의 값을 사용하세요. 이미지를 누르면 크게 볼 수 있습니다.

> **원본 템플릿은 Actions를 켜지 않습니다.** 데모도 내 비공개(Private) 복사본에서만 진행하세요. 기관 자료는 기관의 승인을 먼저 받고, 환자 원본이나 접속 정보는 GitHub에 올리지 마세요.

## 목차

- [0. 전체 순서와 버튼 정리](#0-전체-순서와-버튼-정리)
- [1. 내 비공개 저장소 만들기](#1-내-비공개-저장소-만들기)
- [2. 기본 설정 확인 (처음 한 번만)](#2-기본-설정-확인-처음-한-번만)
- [3. 환경 점검 실행하기 (Setup check)](#3-환경-점검-실행하기-setup-check)
- [4. 데이터 고르기 (GATE 0)](#4-데이터-고르기-gate-0)
- [5. 데이터 요약표 확인하고 승인하기 (STEP 01)](#5-데이터-요약표-확인하고-승인하기-step-01)
- [6. Agents 채팅으로 우리 과 파이프라인 틀 조립하기](#6-agents-채팅으로-우리-과-파이프라인-틀-조립하기)
- [7. 자동 안전 검사 승인하고 최종 반영하기 (1회 Merge)](#7-자동-안전-검사-승인하고-최종-반영하기-1회-merge)
- [8. Build 단계에서 막혔을 때](#8-build-단계에서-막혔을-때)

---

## 0. 전체 순서와 버튼 정리

### 0-1. 전체 흐름 한눈에 보기

![Medical SDLC Build Together 실습 전체 순서](site/walkthrough-flow.svg)

- **처음이라면** 제공 데모를 고르고 촬영 방향을 비교해 보세요. 모델은 영상을 판독하지 않는 단순 비교 기준인 ZeroR을 추천합니다.
- **준비:** 데이터 선택과 요약표는 AI 없이 처리합니다. 두 검토 요청(PR)을 각각 확인하고 반영합니다. Builder는 승인된 요약표로 연구 조건을 논의합니다.
- **구축:** 채팅에서 종합 계획에 동의하면 Builder가 연구 요청 양식과 네 가지 자동 작업(추천, 계획, 실행, 보고서 갱신), 설정, 승인 조회, 필요한 모델 연결과 테스트를 한 PR에 모읍니다. **1회 Merge는 이 구축 PR만** 뜻합니다. 대화 목표는 약 25분이며 시간 제한은 없습니다.

### 0-2. 브라우저 탭은 세 개만 열어 두세요

| 탭 | 열어 둘 화면 | 언제 보나요 |
|---|---|---|
| **탭 1 (작업)** | 내 저장소의 Issues 또는 Pull requests | 데이터 선택, 검토 요청(PR) 확인, 최종 반영(Merge) |
| **탭 2 (진행 확인)** | 같은 저장소의 Actions | 자동 작업 진행 상태 확인 |
| **탭 3 (대화)** | 내 비공개 저장소의 **Agents 탭** | Builder의 질문에 답해 파이프라인 틀을 조립할 때 |

---

## 1. 내 비공개 저장소 만들기

**현재 화면: 원본 템플릿 저장소**

1. GitHub에 로그인되어 있는지 확인합니다.
2. 오른쪽 위 초록색 **Use this template** -> **Create a new repository**를 누릅니다.

[![Use this template 메뉴에서 Create a new repository 선택](site/img/01-01-use-this-template.png)](site/img/01-01-use-this-template.png)

3. **Owner**에서 본인 계정을 선택하고, **Repository name**에 공백 없는 이름을 적습니다 (예: `my-medical-sdlc`).
4. 공개 범위를 반드시 **Private**로 선택한 뒤 **Create repository**를 누릅니다.

[![Private 비공개 저장소 생성 화면](site/img/01-02-create-private-repository.png)](site/img/01-02-create-private-repository.png)

여기부터는 원본이 아니라 방금 만든 **내 비공개 저장소**에서 진행합니다.

---

## 2. 기본 설정 확인 (처음 한 번만)

복사본의 **Actions** 탭에서 자동 작업을 사용할 수 있는지 확인합니다. 사용이 제한돼 있으면 저장소 관리자에게 문의하세요. 원본의 설정은 복사되지 않습니다.

### 2-1. 검토 요청(PR) 자동 생성 허용하기

**현재 화면: 내 저장소 -> Settings -> Actions -> General**

1. 맨 아래 **Workflow permissions**로 내려갑니다.
2. **Allow GitHub Actions to create and approve pull requests**를 체크하고 **Save**를 누릅니다.

이 설정은 자동 작업이 검토 요청을 만들 수 있게 합니다. 연구 계획을 대신 승인하지는 않습니다. 선택할 수 없다면 조직 관리자에게 문의하세요.

[![Actions의 PR 자동 생성 허용 체크박스와 Save 버튼](site/img/02-01-workflow-permissions.png)](site/img/02-01-workflow-permissions.png)

### 2-2. 외부 공개 웹(Pages)이 꺼져 있는지 확인하기

**현재 화면: 내 저장소 -> Settings -> Pages**

1. 데모를 포함해 Pages가 **꺼져 있어야** 합니다.
2. 켜져 있다면 끄세요. 우리 결과는 공개 웹사이트가 아니라 **비공개 결과 파일**로 내려받아 확인합니다.

[![GitHub Pages가 꺼져 있는 상태 확인](site/img/02-02-pages-disabled.png)](site/img/02-02-pages-disabled.png)

---

## 3. 환경 점검 실행하기 (Setup check)

**현재 화면: 탭 2 (내 저장소 -> Actions)**

1. 왼쪽 목록에서 **Setup check**를 선택합니다.
2. 오른쪽 **Run workflow** -> 펼쳐진 창의 **Run workflow**를 누릅니다.
3. 완료(초록 체크) 후 실행 제목을 눌러 데모 연결이 초록 체크이고, 데이터 선택이 `아직 안 함`으로 나오는지 확인합니다.

[![Setup check 실행 요약표](site/img/03-02-setup-check-summary.png)](site/img/03-02-setup-check-summary.png)

---

## 4. 데이터 고르기 (GATE 0)

처음에는 **제공된 데모 DB**를 그대로 쓰세요. 따로 설치할 필요가 없습니다. [합성 데이터로 직접 DB 만들기](data/container-example/README.md)는 선택 실습입니다. [영상 준비 과정](data/container-example/README.md#영상까지-준비하기-선택)은 실제 환자 영상 대신 합성 도형으로 체험합니다. [병원에 기존 DB가 있는 경우](data/README.md#병원에-기존-db가-있다면)에는 병원 안에서 정제한 파일을 준비합니다.

**현재 화면: 탭 1 (내 저장소 -> Issues)**

1. **New issue** -> **데이터 연결 (GATE 0)**을 선택합니다.
2. **"실제 데이터가 있나요?"**에서 하나를 고릅니다.
   - **처음 체험할 때 (테스트 데모):** `아니요 - 데모 데이터로 시작` 선택 (체크리스트 없이 바로 등록)
   - **내 데이터를 연결할 때:** `예 - 가명 처리한 내 데이터를 연결` 선택 후 아래 6개 확인 항목을 직접 읽고 **모두 체크**
3. 제목 앞의 `Connect data`를 유지하고 뒤에 `데모 실습`처럼 목적을 짧게 적습니다. **Submit new issue**를 누릅니다.

[![합성 데모 데이터 선택 화면](site/img/04-02-select-synthetic-demo.png)](site/img/04-02-select-synthetic-demo.png)

**데모를 골랐다면** 원래 Issue의 댓글과 **Pull requests → Data: 데모 데이터로 시작**을 확인합니다. 선택한 데이터가 맞고 검사가 통과하면 **Merge pull request → Confirm merge**를 누릅니다. 이제 **Actions → Runtime profile**에서 요약표가 만들어지기를 기다립니다.

**내 데이터를 골랐다면** 데모 PR은 열리지 않습니다. 원래 Issue의 안내를 따라 기관 담당자와 [데이터 설명서](data/README.md)를 준비합니다. 정제한 파일 자체가 아니라 설명서 변경을 PR로 검토하고 반영해야 요약이 시작됩니다. 체크가 빠졌다면 원 Issue를 수정하세요.

<details>
<summary>내 데이터(CSV, JSON)를 연결할 때 지켜야 할 3가지</summary>

1. **삭제:** 이름, 전화번호, 주소는 파일에서 완전히 지웁니다.
2. **가명화:** 등록번호처럼 같은 환자를 묶어야 하는 번호는 병원 내부 키로 가명 번호로 바꿉니다.
3. **일반화:** 생년월일과 날짜는 나이, 나이 구간, 경과 일수로 바꿉니다.

가명화한 파일은 기관이 승인한 저장소에 두고, `data/data-source.json` 초안은 아래 명령으로 자동 추론할 수 있습니다(원본 값은 초안에 남지 않습니다).

```bash
pip install -r requirements.txt
python -m harness.core draft-spec my_clean_data.csv --out data/data-source.json --record-unit "수술 1건" --approval "#1"
```

위 `#1`은 예시입니다. 실제 데이터 연결 Issue 번호를 사용하세요. 자세한 기준은 [가명화 안내](data/README.md)를 참고하세요.

</details>

---

## 5. 데이터 요약표 확인하고 승인하기 (STEP 01)

데이터 선택 PR을 Merge하면, 고정 프로그램이 AI 없이 안전한 요약표(`research/analysis/_profile/data-profile.json`)를 만들어 **`Profile: 우리 데이터 요약`** PR을 자동으로 엽니다.

**현재 화면: 탭 1 (Pull requests -> Profile: 우리 데이터 요약)**

PR 본문의 표에서 아래 4가지를 확인합니다. 잘못된 값이나 식별 정보가 보이면 반영하지 말고 담당자에게 알리세요. 문제가 없고 검사가 통과하면 **Merge pull request → Confirm merge**를 누릅니다. 이때부터 Builder를 시작합니다.

- [ ] **영상 단위와 환자 단위:** 기록 1건의 단위가 맞나요? (예: 흉부 X선 영상 272장 vs 환자 153명)
- [ ] **자동 추출 라벨과 임상 정답:** 자동 추출된 소견을 임상에서 확인한 정답으로 오인하지 않았나요?
- [ ] **집계할 열과 하위군:** 비교에 쓸 하위군 열이 빠지지 않았나요?
- [ ] **숨겨야 할 열:** 개인정보나 판독문 원문이 분포에 나와 있지 않나요?

<details>
<summary>화면 예시 보기: STEP 01 데이터 요약표 PR</summary>

[![STEP 01 데이터 요약표 PR 확인 화면](site/img/05-01-profile-review.png)](site/img/05-01-profile-review.png)

</details>

---

## 6. Agents 채팅으로 우리 과 파이프라인 틀 조립하기

이제 우리 과에 맞는 연구 파이프라인 실행 틀을 **채팅으로 대화하며 하나의 임시 작업함(Draft PR)에 조립**합니다.
의료진은 연구 방향과 비교 기준, 모델, 논문 추천 조건을 정합니다. 파일 경로나 명령을 입력할 필요는 없습니다.

**현재 화면: 탭 3 (내 비공개 저장소 -> Agents 탭)**

> **진입 경로 주의:** 전역 링크(`/copilot/agents`)가 일반 Chat 화면으로 이동할 수 있습니다. 가장 확실한 방법은 **내 비공개 저장소 상단의 `Agents` 탭**에서 `medical-sdlc-builder`를 여는 것입니다.

1. 내 비공개 저장소 상단에서 **Agents** 탭을 열고, 에이전트 메뉴에서 **`medical-sdlc-builder`**를 선택합니다.

[![내 비공개 저장소 Agents 탭에서 medical-sdlc-builder 선택](site/img/build-08-select-builder.png)](site/img/build-08-select-builder.png)

2. 첫 메시지는 **`안녕`** 또는 **`같이 만들어줘`** 한 줄만 입력합니다.
3. Builder가 간단한 인사와 함께 현재 단계를 확인하고, **한 번에 결정 하나씩** 상황 1줄, 추천 이유 1줄, 선택지 2~4개를 쉬운 말로 제시합니다.

[![Builder의 선택형 질문과 A/B/C 선택지 화면](site/img/build-10-question-choices.png)](site/img/build-10-question-choices.png)

   - **시작과 재개:** 데이터 연결과 승인된 요약표, 이전 선택을 확인합니다. 요약표가 없으면 5장부터 마칩니다. Builder가 기록 수와 환자 수를 구별하고 비교할 수 있는 그룹의 건수와 누락을 표로 보여 줍니다. 표에 없는 조합은 알 수 없습니다.
   - **연구 목적:** 먼저 알고 싶은 것을 고릅니다. 예: 자료 구성을 살펴보기, 예측 오류를 비교하기, 직접 설명하기.
   - **비교 기준:** 다음 질문에서 실제 자료에 맞는 기준을 고릅니다. 예: 연령대, 성별, 촬영 방향. 건수가 적은 그룹은 차이를 해석하기 어려울 수 있습니다.
   - **이번 연구에서 어떤 방식으로 결과를 비교할까요?**
     - **A. ZeroR (제공 데모 추천)**: 영상 대신 가장 흔한 소견 여부를 모두에게 동일하게 예측합니다. GitHub Actions CPU에서 실행하는 단순 비교 기준입니다.
     - **B. DenseNet121 (계획만 가능)**: 흉부 X선을 읽어 소견별 점수를 내는 모델입니다. 아직 추론은 지원하지 않습니다. 선택하면 대화에만 계획을 남기고 조립을 보류합니다. 지금 실행하려면 A, C, D 중 하나를 직접 다시 선택하세요.
     - **C. Self-hosted**: 기관에서 관리하는 실행 환경에 연구자가 준비한 모델을 연결합니다. 실제 모델명과 필요한 입력, 기관 실행기 준비 여부를 확인합니다.
     - **D. 모델 없음**: 예측과 성능 평가 없이 논문 분석과 데이터 집계만 진행합니다.
   - **논문 추천:** 진료과를 고른 뒤 검색어, 학술지, 학회, 수집 시각을 하나씩 정합니다. 각 목록은 그대로 쓰거나 한 줄로 추가할 수 있습니다. OpenAlex, arXiv, PubMed를 검색합니다. 기본 일정은 매일 09:00 KST(한국 시각)입니다.
   - 만약 `hook errored` 등으로 요약표를 읽지 못하면 **원자료를 채팅에 붙여 넣지 말고 즉시 중단**하세요.
4. 글자 하나나 짧은 답변은 대화 안의 **임시 합의**입니다. 종합 계획에서 연구 목적, 비교 기준, 모델이 무엇을 받아 어떻게 답하는지, 실행 위치, 평가와 한계, 추천 목록과 일정, 결과물을 확인하세요. Builder가 선택에 맞는 흐름도(Mermaid)를 함께 보여 줍니다.

```mermaid
flowchart LR
  A[요약표와 연구 질문] --> B[계획 승인] --> C[조립과 검수] --> D[최종 반영]
  D --> E[논문 추천] --> F[연구 요청 Issue] --> G[AI 사전 조사]
  G -->|근거 부족| P[Issue 안내 후 보류]
  G -->|가능한 범위 확인| H[계획 PR] -->|사람이 Merge| I[본 분석과 결과 검토]
```

5. **“이 계획대로 조립해 주세요”**라고 명시적으로 최종 승인해야 파일을 바꾸고 조립을 시작합니다. `비교 기준만 바꿀게요` 또는 `보류`도 가능합니다. 변경하면 수정된 계획을 다시 확인하고 승인합니다. 재연결하면 같은 대화에서 실제로 끝난 일과 남은 일을 확인하세요.
   - 조립 중 `Approve once` 도구 실행 허용 팝업이 뜨면 작업 운영자가 확인 후 허용합니다.

[![Builder 도구 실행 허용 Approve once 화면](site/img/build-12-approve-once.png)](site/img/build-12-approve-once.png)

   - 내장 데모에서 연령대, 성별, 촬영 방향 중 하나를 고르면 Builder가 미리 준비한 집계와 모델 연결을 불러옵니다. 직접 연결하는 데이터나 지참 모델은 별도 검토를 거쳐 조립합니다. 실행 틀 5개(`paper-analysis.yml`, `research-collect/plan/run/report.yml`)와 설정을 **하나의 Draft PR**에 모읍니다.
   - 조립 후 Builder가 **`medical-sdlc-reviewer`**에 실행 틀과 안전 규칙 검수를 요청합니다. 지원되지 않으면 PR 본문에 **독립 리뷰 미수행 (자가 점검)**이라고 표시합니다. 이는 연구 결과 검증과 다른 절차입니다.

---

## 7. 자동 안전 검사 승인하고 최종 반영하기 (1회 Merge)

### 7-0. 채팅의 계획 승인과 별개인 버튼 3가지

| 화면과 버튼 | 하는 일 | 누가 언제 누르나요 |
|---|---|---|
| **Agents 세션 -> `Approve once`** | Builder가 개별 도구를 실행하도록 허용 | 작업 운영자 (조립 중 `Needs attention` 대기 시) |
| **PR 화면 -> `Approve workflows to run`** | GitHub Actions 자동 안전 검사(CI) 실행 허용 | 저장소 소유자 (조립 완료 후 PR 검토 시) |
| **PR 화면 -> `Merge pull request`** | 검토를 마친 내용을 저장소에 최종 반영 | 반영 권한이 있는 담당자 (구축 PR 한 건) |

**현재 화면: 탭 1 (Pull requests -> Builder가 만든 작업 PR)**

1. PR 본문의 **진행 현황**, **한눈에 보기**, **검수 결과**, **가정 사항**을 읽습니다. `NEEDS_FIX`는 수정, `CANNOT_JUDGE`는 근거 보완을 요청하세요. 자가 점검은 독립 검수 통과가 아닙니다.
2. 상단 **Files changed** 탭에서 안전 바닥(`harness/core/`와 기본 보안 파일)을 건드리지 않았는지 확인합니다.

[![Builder가 생성한 작업 Draft PR 화면](site/img/07-04-copilot-draft-pr.png)](site/img/07-04-copilot-draft-pr.png)

3. 조립이 끝난 Draft라면 **Ready for review**를 누릅니다. 검사 실행 허용이 필요할 때만 권한자가 **Approve workflows to run**을 누릅니다. 이 버튼은 데이터 선택이나 요약표 PR에서도 나타날 수 있습니다.

[![PR에서 자동 검사 실행을 허용하는 Approve workflows to run 버튼](site/img/08-01-copilot-approve-ci.png)](site/img/08-01-copilot-approve-ci.png)

4. **최신 커밋의 `pull_request` 검사**가 초록 체크로 끝나면 **Merge pull request -> Confirm merge**를 누릅니다.

[![CI 실행 요약 화면의 연구 파이프라인 진행 현황 표](site/img/08-02-ci-pipeline-progress.png)](site/img/08-02-ci-pipeline-progress.png)

> **Merge 후에는 추가 채팅 없이** 구축 PR 댓글에서 첫 추천을 확인하세요. 설정이 `main`에 반영되면 **Actions → Research collect**가 시작됩니다. 후보가 반영된 뒤 **이 논문으로 분석 요청**을 눌러야 사전 조사가 시작됩니다. 본 분석은 아직 시작되지 않습니다. [Part 2. Run Pipeline 실습 안내](instructions-run.md)

---

## 8. Build 단계에서 막혔을 때

| 상황 | 할 일 |
|---|---|
| `medical-sdlc-builder`가 안 보입니다 | 전역 링크 대신 **내 비공개 저장소 -> Agents 탭**에서 열었는지 확인합니다 |
| 데이터 PR이 보이지 않습니다 | 원 Issue의 `Connect data` 제목과 댓글, **Actions → GATE 0 connect data**를 확인합니다. 내 데이터는 설명서 PR을 따로 준비합니다 |
| 요약표 PR이 보이지 않습니다 | 데이터 설명서가 `main`에 반영됐는지 확인합니다. **Actions → Runtime profile**에서 대기 중이면 기다리고 실패하면 해당 단계의 기록을 확인합니다 |
| 채팅이 멈춘 채 진행되지 않습니다 | `Needs attention`이 보이면 PR이 아니라 **Builder 세션 화면**에서 `Approve once` 대기인지 확인합니다. `Connection paused`면 재연결 후 같은 세션과 같은 PR로 이어갑니다 |
| `data-profile.json does not exist`가 뜹니다 | 5장의 **`Profile: 우리 데이터 요약` PR을 아직 Merge하지 않은 상태**입니다. 먼저 Merge한 뒤 다시 시작하세요 |
| 자동 PR 생성이 `403`으로 실패합니다 | 2-1의 **Allow GitHub Actions to create and approve pull requests** 체크와 **Save**를 확인하세요 |

<details>
<summary>운영자용 상세 트러블슈팅 (훅, API 403, 404, 인코딩, 라벨)</summary>

- `hook errored` 발생 시 원자료를 채팅에 붙여 넣지 말고 중단하고 `.github/hooks/harness.json`의 `python3` 호출을 확인합니다.
- Copilot PR 실행 승인은 REST API `403`으로 거절되므로 GitHub PR 웹 화면의 **Approve workflows to run** 버튼을 직접 누릅니다.
- 새 워크플로 반영 직후 `404`가 뜨면 수십 초 뒤 새로고침합니다.
- 로컬 Windows에서 `pytest` 인코딩 오류가 나면 `$env:PYTHONUTF8='1'`을 설정합니다.
- 템플릿 복사 후 Actions 권한과 사용자 지정 라벨은 복사되지 않으며(라벨은 선택 사항), 비공개 저장소 브랜치 보호는 GitHub 플랜에 따라 다릅니다.

[![hook 오류로 작업이 중단된 화면 예시](site/img/11-01-builder-hook-stopped.png)](site/img/11-01-builder-hook-stopped.png)

</details>
