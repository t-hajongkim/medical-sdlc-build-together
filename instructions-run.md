# Part 2. Run Pipeline 실습 안내 (완성된 파이프라인으로 실제 연구 실행)

이 문서는 **[Part 1. Build Together (instructions-build.md)](instructions-build.md)**에서 조립한 파이프라인을 **실제 연구에 반복 실행하는 과정(Run Pipeline)** 안내입니다.

> **주의:** Part 1에서 구축 PR을 Merge해도 실제 연구가 자동으로 실행되지는 않습니다. 실제 연구는 아래 순서대로 의료진이 중요한 결정마다 직접 확인하고 승인(Merge)하며 진행합니다.
> 계획을 반영하거나 실행이 끝나더라도 **실제 진료에 바로 쓸 수 있는 임상 검증이 완료된 것은 아닙니다.**

## 목차

- [1. 실행 흐름 한눈에 보기](#1-실행-흐름-한눈에-보기)
- [2. 자유 논문 추천 받기 (Research collect)](#2-자유-논문-추천-받기-research-collect)
- [3. 깊게 볼 논문 1편 고르기 (GATE 1)](#3-깊게-볼-논문-1편-고르기-gate-1)
- [4. 연구 계획 확인하고 승인하기 (GATE 2)](#4-연구-계획-확인하고-승인하기-gate-2)
- [5. 딥리서치, 고정 모델 비교와 독립 검증 승인 (GATE 3)](#5-딥리서치-고정-모델-비교와-독립-검증-승인-gate-3)
- [6. 비공개 오프라인 대시보드 확인하기](#6-비공개-오프라인-대시보드-확인하기)
- [7. Run 단계에서 막혔을 때와 마지막 확인표](#7-run-단계에서-막혔을-때와-마지막-확인표)

---

## 1. 실행 흐름 한눈에 보기

![Medical SDLC Build Together 연구 파이프라인](site/pipeline.svg)

`자유 논문 추천 (Research collect) -> 1편 선택 (GATE 1) -> 계획 승인 (GATE 2) -> 딥리서치와 고정 모델 비교 및 독립 검증 (GATE 3) -> 비공개 대시보드 확인`

- 실행 중에는 모델이나 실행 환경을 동적으로 바꾸지 않고, Build 단계에서 고정한 데이터와 모델(`.sh`) 그대로 실행합니다.
- **데이터 스키마나 모델을 바꾸고 싶다면?** 런타임에서 분기하지 말고, 다시 **Agents 탭(`medical-sdlc-builder`)**에서 새 파이프라인을 만드세요.

---

## 2. 자유 논문 추천 받기 (Research collect)

**현재 화면: 내 비공개 저장소 -> Pull requests**

1. Build 설정이 `main`에 반영되면 **`Research collect`가 바로 시작**합니다. 이후 채팅을 닫거나 다른 연구가 진행 중이어도 기본 매일 **한국 시간 오전 9시**에 예약 실행됩니다. GitHub 상황에 따라 시작이 늦어질 수 있습니다.
2. 첫 결과는 Build PR 댓글에서 확인합니다. OpenAlex와 PubMed에서는 설정한 학술지와 키워드로, arXiv에서는 키워드와 학회 언급 또는 관련 분야로 찾습니다. 학회 이름이 적힌 프리프린트도 채택이 확인된 논문은 아닙니다.
3. 새 논문이 있으면 **후보 PR**을 열고 자동 반영합니다. **Pull requests → Closed**에서 출처, 한국어 소개, 추천 이유, 임상 관련성, 보유 변수와 고정 모델의 적합성, 추가 요건과 한계를 확인하세요. 자동 반영이 막히면 열린 PR의 상태 댓글을 보고 직접 반영합니다.
4. **이 논문으로 분석 요청**을 누르면 후보 ID, 링크와 제안 질문이 채워집니다. 질문을 검토해 제출해야 연구 계획이 시작됩니다. 매일 하는 사전 검토는 선택한 논문 1편을 나중에 깊게 읽는 딥리서치와 다릅니다.

추천 이력은 `research/recommended/한국날짜/candidates.json`에 쌓입니다. 같은 날 다시 실행해도 기존 목록은 남고, `main`에 이미 반영한 DOI, ID 또는 제목은 다시 추천하지 않습니다. **신규 후보 없음**은 검색에 성공했지만 새 후보가 없어 PR을 열지 않았다는 뜻입니다. 일부 검색이 실패하면 PR에 표시하고, 검색 실패로 신규 여부를 판단할 수 없으면 실패로 알립니다.

**자동 사전 검토:** 개인·조직 저장소 모두 새 논문이 있으면 별도 GitHub Agentic Workflows(gh-aw)의 Copilot 엔진으로 검토를 시도합니다. 개인 계정을 일괄 제외하지 않습니다. 계정의 이용 조건과 사용 한도, 조직·저장소 정책에 따라 실행 여부와 비용이 달라집니다. 권한 거부, 시간 초과, 응답 검증 실패 시 **AI 미검토**와 이유가 표시되며, 공개 수집분과 분석 요청 링크는 그대로 남습니다.

**미검토 후보를 보완하려면:** 후보 PR이 반영된 뒤 **검토 PR 찾기**로 중복을 확인합니다. 검토 PR이 없으면 **Cloud agent 사전 검토 Issue 열기 → 등록 → Assignees → Copilot**으로 지정합니다. [GitHub Copilot cloud agent](https://docs.github.com/en/copilot/how-tos/copilot-on-github/use-copilot-agents/kick-off-a-task)가 별도의 검토 PR을 제안합니다. 변경 파일과 검사를 확인하고 반영합니다. 담당자 목록에 Copilot이 없으면 권한과 사용 정책을 확인하세요. 이 Issue는 연구를 시작하지 않으며, 검토 없이도 아래 GATE 1을 진행할 수 있습니다.

Copilot에는 공개 제목·초록·출처와 미리 허용한 변수 이름, 비교 열, 고정 모델 구분만 전달합니다. 건수, 결측률, 분포, 기관 정보, 개별 자료, 연구 질문과 지참 모델명은 보내지 않습니다. 출처 대조는 수집 ID와 링크가 일치하는지 확인하는 절차이며 논문 주장 자체를 검증하지 않습니다.

> 운영자: 내장 데모는 `python -m harness.demo_model.prepare_build`, 일반 조립은 `python -m harness.recommend.scaffold research/config.json`으로 실행 틀 5개를 생성합니다. 이전 조립본은 다시 생성해 검토 후 반영하세요. `collect_schedule`은 UTC 기준입니다. 자동 검토는 `recommend-review.md`를 `gh aw compile recommend-review`로 컴파일한 고정 이름의 `recommend-review.lock.yml`을 호출합니다. 수집과 분리된 AI 작업은 저장소를 체크아웃하지 않습니다.
>
> **직접 위임과의 차이:** [Cloud agent API](https://docs.github.com/en/copilot/how-tos/use-copilot-agents/cloud-agent/use-cloud-agent-via-the-api)는 사용자 인증이 필요합니다. 기본 `GITHUB_TOKEN`은 사용자 토큰이 아닙니다. 기관이 별도로 승인한 사용자 인증과 [Agent tasks 쓰기 권한](https://docs.github.com/en/rest/agent-tasks/agent-tasks)을 갖춘 경우에만 별도 연동을 설계할 수 있습니다. 이 템플릿은 해당 자격증명을 추가하거나 사용하지 않습니다. 별도 [Cloud agent 예약 자동화](https://docs.github.com/en/copilot/how-tos/use-copilot-agents/cloud-agent/create-automations)가 허용된 환경이라면 [미검토 건 처리 절차](harness/recommend/cloud-review.md)를 사용할 수 있습니다. 직접 위임 시 Cloud agent는 저장소에 접근할 수 있으므로 기관 정책상 허용된 저장소에서만 사용하세요.

> 바로 다시 수집하고 싶을 때만 **Actions -> Research collect -> Run workflow**를 누릅니다.

[![Research collect 워크플로 실행 화면](site/img/run-01-collect-dispatch.png)](site/img/run-01-collect-dispatch.png)

---

## 3. 깊게 볼 논문 1편 고르기 (GATE 1)

**현재 화면: 내 비공개 저장소 -> Issues**

1. 후보 PR의 링크를 쓰거나 **New issue** -> **`논문 분석 요청 (paper-analysis)`**을 선택합니다.
2. **이 논문으로 분석 요청**에서 후보 ID와 링크(또는 정확한 제목)를 확인합니다. 버전 번호도 그대로 두세요. 질문은 후보의 제안이나 구축 때 승인한 문장을 사용합니다. 확인 관점과 추가 설명은 선택 사항입니다. 환자·기관 정보는 적지 마세요.
3. **Submit new issue**를 누릅니다. (이후 계획 PR과 결과 PR이 열릴 때마다 **봇이 이 이슈에 안내 댓글과 링크를 자동으로 달아 드립니다.**)

[![GATE 1 논문 분석 요청 이슈 작성 화면](site/img/run-03-gate1-paper-choice.png)](site/img/run-03-gate1-paper-choice.png)

---

## 4. 연구 계획 확인하고 승인하기 (GATE 2)

이슈를 등록하면 **Research plan**이 진행 상황을 원래 이슈에 알립니다. Copilot은 선택한 논문의 공개 초록과 허용한 요약 정보만 대조합니다. 환자 기록을 조회하거나 모델을 실행하지 않습니다.

- **수행 가능 / 부분 가능**: 승인한 범위 안에서만 계획을 제안합니다. 부분 가능이면 답하지 못하는 부분을 먼저 확인하세요.
- **추가 준비 / 판단 불가**: 필요한 자료를 확인하세요. 예를 들어 CT가 요약표에 없으면 보유 여부를 알 수 없습니다. 계획을 열지 않습니다.
- **중단**: 후보가 반영됐는지, ID와 링크·질문이 일치하는지, 공개 초록과 Copilot 권한이 있는지 확인하세요. 문제를 고친 뒤 원래 이슈에 `/retry`를 남깁니다. 다른 논문이나 모델로 대신 실행하지 않습니다.

**현재 화면: 내 비공개 저장소 -> Pull requests**

아래 3가지를 확인한 뒤 **Merge pull request -> Confirm merge**를 누릅니다.

- [ ] **임상 질문과 비교 범위:** 내가 고른 논문과 비교 조건(예: AP vs PA)이 맞나요?
- [ ] **집계 범위:** 결과가 그룹별 건수와 지표 같은 집계 수치만 내보내고, 식별 정보 열은 쓰지 않나요?
- [ ] **결론 낼 수 없는 한계 (`cannot_conclude`):** 인과 단정 금지 등 한계가 빠짐없이 적혀 있나요?

설명은 `probing.json`, 실행 조건은 `plan.json`입니다. 설명만 바꿀 때는 검토 댓글을 남기세요. Copilot이 지원되는 저장소에서 `@copilot probing.json의 설명만 출처와 대조해 수정해 주세요`를 시도할 수 있습니다. 자동 응답과 같은 작업 공간 반영은 미검증이며 별도 수정 제안이 생길 수 있습니다. **원래 계획의 Files changed**에서 최종 내용을 확인하세요. 본문은 자동 갱신되지 않습니다. 질문을 바꾸려면 반영 전 계획을 닫고 원 이슈를 수정한 뒤 `/retry`를 사용하세요. 새 조회나 모델은 별도 구축 승인이 필요합니다.

---

## 5. 딥리서치, 고정 모델 비교와 독립 검증 승인 (GATE 3)

사람이 계획 PR을 `main`에 Merge하면 **Research run**이 승인 기록과 실행 조건을 다시 확인합니다. 직접 올린 파일, 봇의 Merge, 승인 후 바뀐 조회나 설정은 실행하지 않습니다. 수동 재시도도 같은 확인을 거칩니다. 이전 방식으로 작성해 사전 조사 기록이 없는 계획은 새 요청이 필요합니다.

1. **승인 실행 검증과 안전 데이터 연결:** Merge된 계획 파일(`research/analysis/<이슈 번호>/plan.json`)로 어느 연구인지 확인하고, `verify-execution`과 `fetch-data`가 머지 커밋과 비공개 정책을 확인합니다. 계획 파일을 찾지 못하면 실행하지 않고 멈춥니다.
2. **승인 쿼리와 집계 결과 기록:** 승인된 SQL만 실행하고 `check-publish`가 집계 결과가 있는지 판정합니다. 작은 숫자도 가리지 않고 그대로 보고합니다.
3. **고정 모델 실행 (분기 0):** Build 단계에서 연결한 `prepare_model_input.sh`로 고정 모델을 실행합니다. (모델 미적용 연구는 `not_applicable`로 기록)
4. **선택 논문 자리 표시본과 자동 검사:** 고른 논문 1편의 공개 초록과 나머지 후보의 소개(Introduction 수준)를 `paper-dive.json` 자리 표시본으로 정리하고, 실행 범위와 개인정보 노출을 실제로 검사해 결과(`verification.json`)를 기록한 뒤 **GATE 3 검증 PR**을 엽니다. 검사에 실패한 항목은 PR에 "수정 필요"로 표시됩니다.
5. **AI 딥리서치 (자동, 별도 실행):** 검증 PR이 열리면 **`Research deep dive`**(gh-aw, Copilot 엔진)가 자동으로 시작됩니다. 공개 논문 자료를 읽고 ELI5 6단계(문제와 목표, 입력→과정→출력, 단계별 12살/전문가 설명, 다른 방법과 비교, 실패 사례, 5줄 요약)를 `paper-dive.json`에 채워 검증 PR에 커밋합니다. 끝나면 `Research report`가 PR 본문과 대시보드를 다시 만들고 Issue에 댓글을 답니다. 저장소에서 Copilot 요청을 쓸 수 없으면 자리 표시본만 남고, PR에 "자리 표시본"으로 표시됩니다.

**Pull requests** 탭에서 검증 PR의 수치 일치, 한계 문구, 개인정보 미노출을 확인한 뒤 **Merge pull request -> Confirm merge**를 누릅니다.

---

## 6. 비공개 오프라인 대시보드 확인하기

연구 실행이 끝나면 외부 웹(Pages)에 올리지 않고 **비공개 결과 파일(Artifacts)**로 내려받습니다. (결과 파일은 GitHub 보존 기간이 지나면 만료되므로 필요하면 PC에 보관하세요.)

> **헷갈리기 쉬운 위치 주의:** 저장소 메인 화면 오른쪽의 **`Packages`에는 들어가지 않습니다!**
> 반드시 **상단 `Actions` 탭 -> 완료된 `Research run` 클릭 -> 화면 맨 아래 `Artifacts`**에서 내려받거나, GATE 3 PR 본문과 Issue 댓글에 붙은 **`Actions 실행 페이지 열기`** 링크를 바로 클릭하세요.

**현재 화면: 내 비공개 저장소 -> 상단 Actions 탭 -> 완료된 `Research run` 실행 -> 맨 아래 Artifacts**

1. 실행 화면 맨 아래 **Artifacts**에서 결과 묶음(`research-report-<이슈>.zip`)을 내려받습니다.

[![Actions 실행 화면 하단의 비공개 대시보드 아티팩트 다운로드 예시](site/img/run-07-private-artifact.png)](site/img/run-07-private-artifact.png)

2. 압축을 풀고 **`index.html`**을 브라우저로 엽니다. (인터넷 없이 오프라인으로 열립니다.)
3. 결과 화면의 **3가지 공개 상태**와 **나란히 비교** 내용을 확인합니다.
   - **집계 미실행 (`not_run`):** 아직 실제 연구 실행 전 상태
   - **공개 보류 (`withheld`):** 예전 버전에서 만든 결과에만 나타납니다. 지금은 작은 숫자를 가리지 않으므로 새 결과에는 나오지 않습니다
   - **공개 가능한 집계 (`publishable`):** 집계가 끝나 **왼쪽(우리 고정 모델 또는 승인 집계 결과) vs 오른쪽(논문 딥리서치와 이 논문을 돌리려면 추가로 필요한 요건)**을 나란히 비교할 수 있는 결과
   - **모델 미적용 (`not_applicable`):** 모델 없이 문헌 딥다이브와 승인 집계만 수행한 연구 (오류가 아님)

<details>
<summary>화면 예시 보기: 오프라인 결과 대시보드 index.html</summary>

[![오프라인 대시보드 index.html 실행 화면 예시](site/img/run-09-offline-dashboard.png)](site/img/run-09-offline-dashboard.png)

</details>

---

## 7. Run 단계에서 막혔을 때와 마지막 확인표

### 7-1. 자주 확인하는 상황

| 상황 | 확인할 것 |
|---|---|
| Actions 목록에 `Research collect / plan / run`이 안 보입니다 | Part 1 구축 PR에 실행 워크플로가 포함되지 않았거나 아직 Merge 전입니다. Agents 탭에서 워크플로 추가를 요청하세요 |
| Actions에 `action required`가 뜹니다 | 봇이 연 PR의 자동 실행 대기입니다. 해당 실행이나 PR에서 **Approve and run**을 누르세요 |
| 대시보드에 "표 공개 보류 안내"가 뜹니다 | 예전 버전에서 만든 결과입니다. 연구를 다시 실행하면 집계 수치가 모두 표시됩니다 |
| 분석 요청 이슈에 "실행 실패" 댓글이 달렸습니다 | 댓글에 적힌 실패 단계와 다음 할 일을 확인합니다. 일시적 오류면 바로, 수정이 필요하면 고친 뒤 이슈에 `/retry` 댓글을 남기면 멈춘 단계(계획 또는 연구 실행)를 다시 실행합니다 |
| `/retry`를 남겼는데 반응이 없습니다 | 첫 줄이 정확히 `/retry`인지, 저장소 멤버나 협업자 계정인지, 분석 요청 이슈인지 확인합니다. `/retry`는 다시 실행만 하며 원인을 고쳐 주지는 않습니다 |
| `collect-failure` 이슈가 생겼습니다 | 정기 논문 수집이 실패했다는 알림입니다. 일시적 오류면 다음 날 자동으로 다시 수집합니다 |
| 후보 PR 생성 권한이 없습니다 | 실습 저장소 **Settings → Actions → General → Workflow permissions**에서 관리자가 **Allow GitHub Actions to create and approve pull requests**를 확인합니다. 이미 열린 PR의 자동 반영 실패는 별개로 브랜치 보호와 필수 검사를 확인합니다 |

<details>
<summary>운영자용 상세 확인 (Actions 상태, 아티팩트 경로, Node.js 20 경고)</summary>

| 상태 표시 | 뜻 | 할 일 |
|---|---|---|
| `queued` / `in progress` | 대기 또는 실행 중 | 중복 실행하지 말고 기다립니다 |
| `action required` | 실행 허락 필요 | 웹 화면에서 **Approve workflows to run** 클릭 |
| `success` / `failure` | 완료 또는 오류 | `failure` 시 빨간 X 로그 확인 |

- 아티팩트 zip 해제 시 하위 폴더와 `runner.temp` 경로를 확인합니다.
- Node.js 20 지원 종료 경고는 실행 실패가 아니며 GitHub Actions 런타임 업그레이드 시 해소됩니다.

</details>

### 7-2. 마지막 확인표

- [ ] 내 **비공개(Private)** 저장소에서 진행했고, Pages가 꺼져 있습니다.
- [ ] `Research collect` 추천 논문 중 1편을 골라 GATE 1 -> GATE 2 -> GATE 3 승인을 거쳤습니다.
- [ ] 독립 검증이 통과했고, 결과에 식별 정보가 없습니다. 기관에 작은 숫자 공개 기준이 있으면 공유 전에 직접 확인했습니다.
- [ ] 비공개 오프라인 대시보드(`index.html`)에서 우리 결과와 논문 딥리서치(추가 필요 요건), 결론 낼 수 없는 한계를 확인했습니다.
- [ ] 자동 추출 라벨의 한계와 실제 진료 승인이 아님을 확인했습니다.

처음 안내로 돌아가려면 **[README.md](README.md)** 또는 **[Part 1. Build Together (instructions-build.md)](instructions-build.md)**를 여세요.
