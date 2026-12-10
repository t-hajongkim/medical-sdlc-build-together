# Medical SDLC Build Together 실습 안내

**GitHub 웹페이지에서 진행합니다.** 개인 PC에 프로그램을 설치하거나 코드를 직접 쓸 필요는 없습니다.
AI와 쉬운 말로 연구 방향을 합의하고, AI가 만든 결과를 확인한 뒤 최종 반영(Merge)하며 우리 과에 맞는 연구 파이프라인을 완성합니다.

화면 이미지는 실제 실습 예시입니다. 저장소 이름과 번호는 본인 화면의 값을 사용하세요. 이미지를 누르면 크게 볼 수 있습니다.

처음이라면 **1장부터 순서대로** 따라 하세요.
중간에 멈췄다면 **7. 자동 안전 검사 승인하고 최종 반영하기**와 **10. 막혔을 때 확인하기**를 먼저 보세요.

> **주의:** 실제 환자 데이터를 연결할 때는 반드시 **비공개(Private)** 저장소에서만 진행하세요.
> 계획을 반영하거나 실행이 끝나더라도 실제 진료에 바로 쓸 수 있는 임상 검증이 완료된 것은 아닙니다.

## 목차

- [0. 전체 순서와 버튼 정리](#0-전체-순서와-버튼-정리)
- [1. 내 비공개 저장소 만들기](#1-내-비공개-저장소-만들기)
- [2. 기본 설정 확인 (처음 한 번만)](#2-기본-설정-확인-처음-한-번만)
- [3. 환경 점검 실행하기 (Setup check)](#3-환경-점검-실행하기-setup-check)
- [4. 데이터 고르기 (GATE 0)](#4-데이터-고르기-gate-0)
- [5. 데이터 요약표 확인하고 승인하기 (STEP 01)](#5-데이터-요약표-확인하고-승인하기-step-01)
- [6. Agents 채팅으로 우리 과 파이프라인 조립하기 (STEP 02~06)](#6-agents-채팅으로-우리-과-파이프라인-조립하기-step-0206)
- [7. 자동 안전 검사 승인하고 최종 반영하기 (1회 Merge)](#7-자동-안전-검사-승인하고-최종-반영하기-1회-merge)
- [8. 완성된 파이프라인으로 실제 연구 돌리기 (GATE 1~3)](#8-완성된-파이프라인으로-실제-연구-돌리기-gate-13)
- [9. 비공개 결과 대시보드 확인하기](#9-비공개-결과-대시보드-확인하기)
- [10. 막혔을 때 확인하기](#10-막혔을-때-확인하기)
- [11. 마지막 확인표](#11-마지막-확인표)

---

## 0. 전체 순서와 버튼 정리

### 0-1. 전체 흐름 한눈에 보기

![Medical SDLC Build Together 실습 전체 순서](site/walkthrough-flow.svg)

- **AI는 환자 원본을 보지 않습니다.** 3번에서 사람이 승인한 요약표와 허락된 집계 결과만 봅니다.
- **최종 반영(Merge)이 곧 의료진의 승인입니다.** AI는 제안만 올리고 스스로 저장소에 반영하지 않습니다.

### 0-2. 자주 누르는 버튼 정리

| 화면 버튼 | 하는 일 |
|---|---|
| **Run workflow** | 선택한 자동 작업을 수동으로 한 번 실행합니다 |
| **Approve workflows to run** (또는 **Approve and run workflows**) | 대기 중인 자동 안전 검사가 돌도록 허락합니다 |
| **Ready for review** | 임시 작성 상태(Draft)를 검토 가능 상태로 바꿉니다 |
| **Merge pull request -> Confirm merge** | 검토를 마친 내용을 내 저장소에 최종 반영합니다 |

### 0-3. 브라우저 탭은 세 개만 열어 두세요

| 탭 | 열어 둘 화면 | 언제 보나요 |
|---|---|---|
| **탭 1 (작업)** | 내 저장소의 Issues 또는 Pull requests | 데이터 선택, 검토 요청(PR) 확인, 최종 반영(Merge) |
| **탭 2 (진행 확인)** | 같은 저장소의 Actions | 자동 작업 진행 상태, 비공개 결과 파일 다운로드 |
| **탭 3 (대화)** | [GitHub Agents](https://github.com/copilot/agents) | Builder와 쉬운 말로 연구 단계를 조립할 때 |

---

## 1. 내 비공개 저장소 만들기

**현재 화면: 원본 템플릿 저장소**

1. GitHub에 로그인되어 있는지 확인합니다.
2. 오른쪽 위 초록색 **Use this template** -> **Create a new repository**를 누릅니다.

초록색 `Use this template` 메뉴에서 `Create a new repository`를 선택합니다.

[![Use this template 메뉴에서 Create a new repository 선택](site/img/01-01-use-this-template.png)](site/img/01-01-use-this-template.png)

3. **Owner**에서 본인 계정을 선택하고, **Repository name**에 공백 없는 이름을 적습니다 (예: `my-medical-sdlc`).
4. 공개 범위를 반드시 **Private**로 선택한 뒤 **Create repository**를 누릅니다.

`Private`이 선택되어 있는지 확인한 뒤 생성 버튼을 누릅니다.

[![Private 비공개 저장소 생성 화면](site/img/01-02-create-private-repository.png)](site/img/01-02-create-private-repository.png)

저장소가 만들어지면 주소가 `github.com/본인계정/방금만든이름`인지 확인합니다.
여기부터는 원본이 아니라 방금 만든 내 저장소에서 진행합니다.

---

## 2. 기본 설정 확인 (처음 한 번만)

원본의 설정은 복사본에 자동으로 넘어오지 않습니다. 아래 2가지를 확인합니다.

### 2-1. 검토 요청(PR) 자동 생성 허용하기

**현재 화면: 내 저장소 -> Settings -> Actions -> General**

1. 맨 아래 **Workflow permissions**로 내려갑니다.
2. **Allow GitHub Actions to create and approve pull requests**를 체크하고 **Save**를 누릅니다.

아래 체크박스에 표시하고 바로 밑 `Save` 버튼을 누릅니다.

[![Actions의 PR 자동 생성 허용 체크박스와 Save 버튼](site/img/02-01-workflow-permissions.png)](site/img/02-01-workflow-permissions.png)

### 2-2. 외부 공개 웹(Pages)이 꺼져 있는지 확인하기

**현재 화면: 내 저장소 -> Settings -> Pages**

1. 내 데이터를 쓸 때는 Pages가 **꺼져 있어야** 정상입니다.
2. 켜져 있다면 끄세요. 우리 결과는 공개 웹사이트가 아니라 **비공개 결과 파일**로 내려받아 확인합니다.

GitHub Pages가 비활성화(꺼짐) 상태인지 확인합니다.

[![GitHub Pages가 꺼져 있는 상태 확인](site/img/02-02-pages-disabled.png)](site/img/02-02-pages-disabled.png)

> 참고: 복사 직후에는 `connect-data`, `build-step` 라벨이 없습니다. 라벨이 없어도 모든 기능이 정상 동작하므로, 분류가 필요할 때만 **Issues -> Labels**에서 만드세요.

---

## 3. 환경 점검 실행하기 (Setup check)

복사한 저장소가 잘 준비되었는지 확인합니다. 환경 점검 성공과 데이터 선택 완료는 별개입니다.

**현재 화면: 탭 2 (내 저장소 -> Actions)**

1. 왼쪽 목록에서 **Setup check**를 선택합니다.
2. 오른쪽 **Run workflow** -> 펼쳐진 창의 **Run workflow**를 누릅니다.
3. 실행이 끝나면(초록 체크) 실행 제목을 눌러 요약표를 확인합니다.

데모 연결이 초록 체크이고, 데이터 선택이 `아직 안 함`으로 나오면 정상입니다.

[![Setup check 실행 요약표](site/img/03-02-setup-check-summary.png)](site/img/03-02-setup-check-summary.png)

---

## 4. 데이터 고르기 (GATE 0)

데이터를 고르기 전에는 아무 분석도 시작되지 않습니다. 데모로 몰래 넘어가지도 않습니다.

**현재 화면: 탭 1 (내 저장소 -> Issues)**

1. **New issue** -> **데이터 연결 (GATE 0)**을 선택합니다.
2. **"실제 데이터가 있나요?"**에서 하나를 고릅니다.
   - **처음 체험할 때 (테스트 데모):** `아니요 - 데모 데이터로 시작` 선택 (체크리스트 없이 바로 등록)
   - **내 데이터를 연결할 때:** `예 - 가명 처리한 내 데이터를 연결` 선택 후 아래 6개 확인 항목을 직접 읽고 **모두 체크** (현재 Azure Blob 연결은 미검증 상태)
3. **Submit new issue**를 누릅니다.

처음 체험할 때는 데모 데이터 항목을 고르고 바로 제출합니다.

[![합성 데모 데이터 선택 화면](site/img/04-02-select-synthetic-demo.png)](site/img/04-02-select-synthetic-demo.png)

### 데모를 골랐을 때
잠시 뒤 **Pull requests** 탭에 `Data: 데모 데이터로 시작` 검토 요청(PR)이 자동으로 열립니다.
이 PR을 열어 **Merge pull request -> Confirm merge**를 눌러야 데이터 선택이 기록됩니다.

<details>
<summary>내 데이터(CSV, JSON)를 연결할 때 지켜야 할 3가지</summary>

1. **삭제:** 이름, 전화번호, 주소는 파일에서 완전히 지웁니다.
2. **가명화:** 등록번호처럼 같은 환자를 묶어야 하는 번호는 지우지 말고 병원 내부 키로 가명 번호로 바꿉니다.
3. **일반화:** 생년월일과 날짜는 나이, 나이 구간, 경과 일수로 바꿉니다.

가명화한 파일은 이 저장소에 올리지 말고 기관이 승인한 저장소에 둡니다. 열 이름과 타입을 손으로 적기 번거로우면 아래 명령으로 `data/data-source.json` 초안을 자동으로 뽑을 수 있습니다(원본 값은 초안에 남지 않습니다).

```bash
pip install -r requirements.txt
python -m harness.core draft-spec my_clean_data.csv --out data/data-source.json --record-unit "수술 1건" --approval "#1"
```

자세한 가명화 기준은 `data/README.md`를 참고하세요.

</details>

---

## 5. 데이터 요약표 확인하고 승인하기 (STEP 01)

데이터 선택을 반영(Merge)하면, 고정 프로그램이 AI 없이 안전한 요약표를 만들어 **`Profile: 우리 데이터 요약`** 검토 요청(PR)을 자동으로 엽니다.
정식 저장 경로는 `research/analysis/_profile/data-profile.json`입니다.

**현재 화면: 탭 1 (Pull requests -> Profile: 우리 데이터 요약)**

PR 본문의 표를 읽고 아래 4가지를 확인합니다.

- [ ] **영상 단위와 환자 단위:** 기록 1건의 단위가 맞나요? (예: 흉부 X선 영상 272장 vs 환자 153명)
- [ ] **자동 추출 라벨과 임상 정답:** 자동 추출된 소견을 임상에서 확인한 정답으로 오인하지 않았나요?
- [ ] **집계할 열과 하위군:** 비교에 쓸 하위군 열이 빠지지 않았나요?
- [ ] **숨겨야 할 열:** 개인정보나 판독문 원문이 분포에 나와 있지 않나요?

<details>
<summary>화면 예시 보기: STEP 01 데이터 요약표 PR (세로로 긴 화면)</summary>

열별 역할, 결측률, 분포와 숨김 사유가 표로 정리되어 나옵니다.

[![STEP 01 데이터 요약표 PR 확인 화면](site/img/05-01-profile-review.png)](site/img/05-01-profile-review.png)

</details>

모두 맞으면 **Merge pull request -> Confirm merge**를 누릅니다.
이제부터 AI는 여기서 승인된 요약표만 보고 일합니다.

---

## 6. Agents 채팅으로 우리 과 파이프라인 조립하기 (STEP 02~06)

이제 우리 과에 맞는 연구 단계를 **채팅으로 대화하며 하나의 임시 작업함(Draft PR)에 차례로 조립**합니다.

**현재 화면: 탭 3 (GitHub Agents — https://github.com/copilot/agents)**

> **일반 Chat과 Agents는 다른 화면입니다.** 상단 Copilot 아이콘으로 여는 일반 Chat에서는 사용자 지정 에이전트가 보이지 않을 수 있습니다. `medical-sdlc-builder`는 **GitHub Agents** 화면에서 여세요.

1. [GitHub Agents](https://github.com/copilot/agents)를 열고 대상 저장소에서 **내 비공개 저장소**를 고릅니다.
2. 입력창의 에이전트 메뉴에서 **`medical-sdlc-builder`**를 선택합니다.
   - 목록에 보이지 않으면 선택한 저장소의 `main`에 `.github/agents/medical-sdlc-builder.agent.md`가 있는지 확인하세요.

에이전트 선택 메뉴에서 `medical-sdlc-builder`를 고릅니다.

[![에이전트 선택 메뉴에서 medical-sdlc-builder 선택](site/img/06-01-select-builder.png)](site/img/06-01-select-builder.png)

3. 첫 메시지로 아래 문장을 입력합니다.

```text
medical sdlc 같이 만들자. 지금은 파일 수정이나 PR 생성 없이, 현재 단계 확인과 합의만 진행해 주세요.
```

4. Builder가 승인된 요약표를 읽고 **현황, 이유, 비교표, 추천 선택지**를 쉬운 말로 먼저 보여 줍니다.
   - 채팅 앞단에서 **Input(데이터·학술지 소스)**과 **Output(고정 모델 옵션)**을 먼저 확정합니다.
     - **모델 안 씀 (`none`):** 후보 논문(Candidate) + 논문 딥다이브 + 승인 쿼리 분석만 수행
     - **기본 데모 모델 (실습 해피 패스):** 데모 데이터셋에 맞게 미리 준비된 기본 모델 1종을 `.sh` 스크립트로 세팅
     - **내 모델 지참 (`Actions CPU` 또는 `Azure AI Foundry`):** 실제 연구에서 연구자가 가져온 모델 1종을 고정하고, 연결 상태를 1회 점검(`check-target`)한 뒤 데이터-모델 변환 스크립트(`.sh`)를 생성
   - 만약 `hook errored` 등으로 요약표를 읽지 못하면 **원자료를 채팅에 붙여 넣지 말고 즉시 중단**하세요.
5. 의료진은 임상 관점으로 선택지만 고르고 **"진행해"**라고 답합니다.
   - Builder가 **하나의 임시 작업함(Draft PR)**에 STEP 02 -> 03 -> 04 -> 05(모델 선택 시) -> 06을 차례로 누적합니다.
   - 조립이 모두 끝나면 읽기 전용 **`medical-sdlc-reviewer`**로 최종 검수를 돌리고 결과를 PR 본문에 담아 보고합니다. (서브에이전트 미지원 환경에서는 자가 점검 후 "독립 리뷰 미수행"을 명시합니다.)

---

## 7. 자동 안전 검사 승인하고 최종 반영하기 (1회 Merge)

조립이 끝나면 Builder가 만든 **단일 검토 요청(PR)** 화면에서 딱 1번 확인하고 반영합니다.

**현재 화면: 탭 1 (Pull requests -> Builder가 만든 작업 PR)**

### 7-1. 변경 내용과 검수 결과 확인하기
1. PR 본문 맨 위의 **진행 현황**, **한눈에 보기**, **독립 검수 결과**, **가정 사항**을 읽습니다.
2. 상단 **Files changed** 탭에서 안전 바닥(`harness/core/`와 기본 보안 파일)을 건드리지 않았는지 확인합니다.
3. 고치고 싶은 내용이 있으면 **Conversation 탭에 `@copilot`을 붙여 새 댓글**로 남깁니다. (예전 댓글을 수정하면 AI가 다시 읽지 않을 수 있습니다.)

Builder가 올린 임시 작업함(Draft PR)의 제목과 본문을 먼저 확인합니다.

[![Builder가 생성한 작업 Draft PR 화면](site/img/07-04-copilot-draft-pr.png)](site/img/07-04-copilot-draft-pr.png)

### 7-2. 자동 안전 검사 승인 후 최종 반영(Merge)
1. PR이 임시 상태(Draft)라면 **Ready for review**를 누릅니다.
2. 아래쪽에 **Approve workflows to run** 버튼이 보이면 누릅니다.

자동 안전 검사를 시작하려면 `Approve workflows to run` 버튼을 누릅니다.

[![PR에서 자동 검사 실행을 허용하는 Approve workflows to run 버튼](site/img/08-01-copilot-approve-ci.png)](site/img/08-01-copilot-approve-ci.png)

3. **최신 커밋의 `pull_request` 검사**가 초록 체크로 끝나는지 기다립니다. (약 2~3분)
   - 완료된 검사 요약 화면에서 전체 파이프라인 진행 현황 표를 바로 볼 수 있습니다.
   - **대기 시간 줄이기:** `Settings -> General -> Allow auto-merge`를 켜 두면 PR에서 **Enable auto-merge**를 눌러 놓고 닫아도 검사 통과 즉시 자동 반영됩니다.

완료된 자동 안전 검사 요약 화면에서 단계별 진행 현황 표를 확인할 수 있습니다.

[![CI 실행 요약 화면의 연구 파이프라인 진행 현황 표](site/img/08-02-ci-pipeline-progress.png)](site/img/08-02-ci-pipeline-progress.png)

4. 초록 체크 확인 후 **Merge pull request -> Confirm merge**를 누릅니다.

> 자동 생성 PR에서는 `workflow_dispatch`(수동 실행)와 `pull_request` 검사가 함께 뜰 수 있습니다. **안전 바닥 보호 검사는 `pull_request` 검사에서만 실행**되므로 수동 실행만 성공한 상태에서는 반영하지 마세요.

---

## 8. 완성된 파이프라인으로 실제 연구 돌리기 (GATE 1~3)

레포 제작은 단일 PR로 간편하게 끝냈지만, **실제 데이터로 연구를 돌릴 때**는 중요한 결정마다 의료진이 직접 확인하고 반영(Merge)합니다. 실행 중에는 모델이나 환경을 동적으로 바꾸지 않고, Build-time에 고정한 파이프라인 그대로 실행합니다. (데이터 스키마나 모델을 바꾸고 싶으면 채팅으로 새 파이프라인을 다시 만듭니다.)

- **GATE 1 (후보 논문 선택):** STEP 02 후보 목록(Candidate)에서 임상 질문 1문장 선택
- **GATE 2 (계획 승인):** STEP 03 계획 PR에서 비교 조건과 **결론 낼 수 없는 한계** 확인 후 Merge
- **GATE 3 (검증 승인):** STEP 04a 딥다이브·승인 쿼리 분석과 STEP 04b 독립 검증 PR 확인 후 Merge
- **주의:** 연구 계획이나 보고서를 Merge하는 것은 저장소 반영이며, **실제 진료 사용 승인이 아닙니다.**

---

## 9. 비공개 결과 대시보드 확인하기

연구 실행이 끝나면 외부 웹(Pages)에 올리지 않고 **비공개 결과 파일(Artifacts)**로 내려받습니다. (Pages는 꺼진 상태를 유지하며, 결과 파일은 GitHub 보존 기간이 지나면 만료되므로 필요하면 PC에 보관하세요.)

**현재 화면: 탭 2 (Actions -> 완료된 실행 -> Artifacts)**

1. 완료된 실행 화면 맨 아래 **Artifacts**에서 결과 묶음을 내려받습니다.

실행 화면 하단의 `Artifacts` 영역에서 비공개 대시보드 묶음을 내려받습니다.

[![Actions 실행 화면 하단의 비공개 대시보드 아티팩트 다운로드 예시](site/img/10-06-dashboard-artifact.png)](site/img/10-06-dashboard-artifact.png)

2. 압축을 풀고 **`index.html`**을 브라우저로 엽니다. (인터넷 없이 오프라인으로 열립니다.)
3. 연구 유형에 맞춰 **왼쪽(논문 딥다이브) vs 오른쪽(우리 결과)**을 나란히 비교하며 확인합니다.
   - **모델 미적용 (`none`):** 논문 딥다이브 요약·차이점 vs 우리 데이터 승인 쿼리 집계 결과(분모, 비율, 최소 숨김 기준 데모 `k=2` / 실데이터 `k>=5` 권고)
   - **고정 모델 적용:** 논문 딥다이브 결과 vs 우리 고정 모델 실행 결과(조건별 지표, 오류 사례, 원 논문 재현이 아닌 비교 실험 명시)
   - **공통 확인:** 독립 검증 결과, 다음 개선 제안, 결론 낼 수 없는 한계가 누락되지 않았는지 확인

<details>
<summary>화면 예시 보기: 오프라인 결과 대시보드 index.html (세로로 긴 화면)</summary>

압축을 풀고 `index.html`을 열면 단계별 수치, 차트, 해석 한계가 오프라인 화면으로 표시됩니다.

[![오프라인 대시보드 index.html 실행 화면 예시](site/img/10-07-offline-dashboard.png)](site/img/10-07-offline-dashboard.png)

</details>

---

## 10. 막혔을 때 확인하기

### 10-1. 자동 작업(Actions) 상태 읽기

| 상태 표시 | 뜻 | 할 일 |
|---|---|---|
| `queued` | 실행 순서를 기다리는 중입니다 | 같은 버튼을 또 누르지 말고 기다립니다 |
| `in progress` | 지금 실행 중입니다 | 클릭해서 어느 단계가 도는지 볼 수 있습니다 |
| `action required` | 실행 허락이 필요합니다 | 7-2처럼 **Approve workflows to run**을 누릅니다 |
| `success` | 정상 완료되었습니다 | PR 내용이나 결과 파일을 확인합니다 |
| `failure` | 오류가 났습니다 | 빨간 X 단계를 눌러 오류 문구를 확인합니다 |
| `skipped` | 조건에 맞지 않아 건너뛰었습니다 | 바뀌지 않은 요약표 등 정상 건너뜀인지 확인합니다 |

### 10-2. 자주 멈추는 상황과 해결법

| 상황 | 먼저 확인할 것 |
|---|---|
| `medical-sdlc-builder`가 목록에 안 보입니다 | 일반 Chat이 아니라 [GitHub Agents](https://github.com/copilot/agents)에서 **내 비공개 저장소**를 선택했는지, `main`에 `.github/agents/medical-sdlc-builder.agent.md`가 있는지 확인합니다 |
| `hook errored`가 뜨며 파일 읽기가 막힙니다 | **원자료를 채팅에 붙여 넣지 말고 중단**하세요. `.github/hooks/harness.json`이 `python3`를 우선 호출하는지 운영자와 확인합니다 |
| **Settings** 탭이 안 보입니다 | 원본 저장소가 아니라 **내 저장소**인지 확인합니다 |
| 자동 PR 생성이 `403` 오류로 실패합니다 | **2-1**의 PR 자동 생성 허용 체크와 **Save**를 다시 확인합니다 |
| Copilot PR 실행 승인이 API `403`으로 거절됩니다 | PR 생성 권한 오류와 다릅니다. GitHub PR 웹 화면의 **Approve workflows to run** 버튼을 직접 누르세요 |
| 자동 안전 검사에서 `no merge base` 오류가 납니다 | `ci.yml`이 PR 이력(`fetch-depth: 0`)과 기준 커밋(`BASE_SHA`)을 쓰는지 확인합니다 |
| 새 자동 작업을 반영한 직후 `404`가 뜹니다 | GitHub 목록 등록에 수십 초 걸릴 수 있습니다. 잠시 뒤 새로고침 후 다시 실행하세요 |
| GATE 0 이슈를 올렸는데 반응이 없습니다 | 내 저장소 소유자/멤버 계정인지, 이슈 제목이 `Connect data`로 시작하는지 확인합니다 |
| 내 데이터 점검에서 **Pages 오류**로 멈춥니다 | **2-2**처럼 Settings -> Pages가 꺼져 있는지 확인합니다 |
| **Ready for review**나 검사 승인을 눌렀는데 반영이 안 됩니다 | 아직 반영 전입니다. 최신 검사 통과 후 **Merge pull request**를 누르세요 |
| PR에서 댓글을 고쳤는데 AI가 반응하지 않습니다 | 댓글 수정(Edit) 대신 `@copilot`을 붙여 **새 댓글**로 요청하세요 |
| 완료한 PR이 목록에서 사라졌습니다 | Pull requests 상단의 **Closed** 탭을 누르면 보입니다 |

<details>
<summary>화면 예시 보기: hook errored로 작업이 중단됐을 때</summary>

요약표를 읽지 못한 채 중단되면 원자료를 채팅에 붙여 넣지 말고 운영자에게 오류를 전달합니다.

[![hook 오류로 작업이 중단된 화면 예시](site/img/11-01-builder-hook-stopped.png)](site/img/11-01-builder-hook-stopped.png)

</details>

### 10-3. 운영자에게 도움 요청할 때

해결되지 않으면 아래 항목을 채워 전달하세요. (비밀번호나 환자 정보는 절대 포함하지 마세요.)

```text
내 저장소 주소:
현재 Issue 또는 PR 주소:
멈춘 Actions 실행 주소:
화면에 나온 오류 문구:
마지막으로 누른 버튼:
```

---

## 11. 마지막 확인표

각 단계는 **완료 / 미적용 / 미완료**로 구분해 확인합니다. (집계 전용 연구에서 STEP 05 모델 실행은 **미적용**이 정상입니다.)

- [ ] 원본이 아니라 내 **비공개(Private)** 저장소에서 진행했고, Pages가 꺼져 있습니다.
- [ ] GATE 0 PR과 STEP 01 요약표 PR(`research/analysis/_profile/data-profile.json`)을 확인한 뒤 반영(Merge)했습니다.
- [ ] Builder와 합의해 조립한 PR에서 **최신 커밋의 `pull_request` 검사, 안전 바닥 보호, 검수 결과**를 확인한 뒤 반영했습니다.
- [ ] 실제 연구 실행 시 STEP 04b 독립 검증이 통과했고, 최소 숨김 기준(데모 `k=2`, 실데이터 `k>=5`)을 지켰습니다.
- [ ] 비공개 오프라인 결과 파일(`index.html`)을 내려받아 수치와 출처를 확인했습니다.
- [ ] 모델 미적용 여부, 자동 추출 라벨의 한계, 실제 진료 승인이 아님을 확인했습니다.

전체 그림으로 돌아가려면 **[README.md](README.md)**를 여세요.
