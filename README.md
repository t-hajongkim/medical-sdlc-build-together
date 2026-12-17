# Medical SDLC Build Together

의료진이 연구 질문과 비교 기준을 정하면 Copilot이 논문 추천과 분석 절차를 준비합니다. 처음이라면 **제공 데모와 ZeroR**으로 시작하세요. 영상을 판독하지 않고 가장 흔한 답을 모든 영상에 적용해 보는 실습입니다.

## 전체 아키텍처

[![데이터와 요약표 승인부터 연구 절차 구축, 논문 추천과 선택, 계획 승인 후 분석, 최신 보고서 검토까지의 전체 구조](site/architecture.svg)](site/architecture.svg)

**[처음 시작하기 → Part 1](instructions-build.md)**　|　[이미 구축했다면 → Part 2](instructions-run.md)

> 원본에서는 Actions를 켜거나 실행하지 마세요. **Use this template → Create a new repository → Public**으로 시작합니다. 개인 Public 복사본에서는 제공 데모 `demo-postgres`(NIH 공개 흉부 X선과 합성 운영 정보)만 사용하세요. Build 마무리에서 **Settings → Pages → Source: GitHub Actions**를 선택합니다.
>
> Issue, PR, Actions 로그와 Artifact는 공개될 수 있습니다. 공개 논문과 허용된 집계만 남기세요. 개별 영상, 행, 점수와 민감정보는 올리거나 AI에 보내지 마세요. 기관 자료는 사용 승인을 받은 별도 Private 저장소에서만 다루며 이번 실습에는 넣지 않습니다.

**[Research Atlas 열기](instructions-run.md#research-atlas)** — 첫 후보가 `main`에 반영되면 GitHub Pages에 논문 탐색 화면이 자동으로 게시됩니다. **Issues → 논문 추천함**에서 게시된 링크를 여세요. 연구 요청과 상담은 Issue에서, 승인은 PR에서 진행합니다. 결과 PR 반영 후에는 원 Issue에서 **연구별 웹 대시보드**와 오프라인 보고서 **Artifact**를 확인하세요.

GitHub에서 **Issue**는 요청을 남기는 곳이고 **PR**은 변경 내용을 검토하는 곳입니다. **Merge**를 누르면 검토한 내용이 최종 반영됩니다.

## 1단계: 어떻게 함께 만드나요 (Build Together)

1. 내 복사본에서 [Actions 권한](instructions-build.md#permissions)을 확인하고 **Actions → Setup check**를 실행합니다. **Issues → New issue → Public 데모 실습 (GATE 0)** 양식에서 [제공 데모를 선택해 제출](instructions-build.md#data)합니다. Private 확인란은 없습니다.
2. **Pull requests**에서 [데이터 선택 PR](instructions-build.md#data)을 반영하면 [요약표 PR](instructions-build.md#profile)이 자동으로 열립니다. 각 PR에서 변경을 확인하고 승인 요청이 보이면 **Approve workflows to run**을 누르세요. **All checks have passed → Merge pull request → Confirm merge → Merged**를 두 번 각각 확인합니다.
3. **Agents**에서 `medical-sdlc-builder`를 선택하고 채팅에 `우리 과에 맞는 연구 환경을 만들어줘`라고 입력합니다. 기본 세 질문은 **분야 → 목적과 비교 기준 한 조합 → 모델과 실행 환경**입니다. 기존 답은 다시 묻지 않습니다. 마지막에 학술지, 학회, 검색어의 출처와 수집 주기(기본 매일 09:00 KST)를 확인하거나 변경하세요.
4. 종합 계획에 동의하면 “**이 계획대로 조립해 주세요**”라고 답합니다. 조립 직후와 검토 요청을 올린 뒤에 실제 실행 파일이 표준본과 같은지 검사합니다. 검수와 최신 검사를 확인한 뒤 **구축 PR 하나**를 반영합니다. 검사 실행 허용은 최종 반영이 아닙니다.
5. [웹 게시 설정](instructions-build.md#pages)에서 **Settings → Pages → Source: GitHub Actions**를 확인하세요.

목록에 없는 분야도 직접 입력하세요. 기본 목록과 이미 승인한 목록은 다시 검색하지 않습니다. 최종 계획 승인 후 추가 요청한 항목만 공식 링크를 찾아 넣습니다. 알려주신 공개 공식 주소는 그대로 쓰며, 페이지를 열거나 링크마다 승인을 요청하지 않습니다. 출처가 불분명하면 추측하거나 다른 분야로 대체하지 않습니다.

**모델 선택:** 기본은 GitHub Actions CPU입니다. [DenseNet121](harness/build-protocol.md#d-041)은 제공 DB의 정면 흉부 X선에서 18개 소견별 평균 점수를 냅니다. 질환 확률이나 정확도가 아닙니다. 영상이나 가중치가 맞지 않으면 중단합니다. 집계만 보려면 **모델 없음**을 고르세요. 다른 환경을 검토하려면 [Self-hosted 또는 Azure Foundry GPU 준비 점검](instructions-build.md#6-agents-채팅으로-우리-과-파이프라인-틀-조립하기)을 선택합니다. Foundry에서 실제 분석은 지원하지 않습니다.

![Medical SDLC Build Together 함께 만들기 흐름](site/build-loop.svg)

## 2단계: 완성된 파이프라인은 어떻게 돌아가나요 (Run Pipeline)

실행 권한이 있으면 설정 반영 직후, 이후 기본 매일 **한국 시간 오전 9시**에 OpenAlex, arXiv, PubMed를 검색합니다. 채팅을 닫거나 다른 연구를 진행해도 검색 일정은 유지됩니다. 새 논문은 AI 사전 검토를 시도하고, 실패하면 **AI 미검토**로 후보 PR에 남깁니다. 최신 변경본의 자동 검사(CI)를 통과한 뒤에만 자동 반영을 시도합니다. 첫 실행 상태는 구축 PR 댓글에서 확인하세요.

**Issues → 논문 추천함 → Research Atlas에서 논문 탐색**으로 이동하세요. 게시 전이거나 게시에 실패했다면 추천함에서 바로 요청할 수 있습니다. 댓글에는 날짜별 목록과 반영된 PR이 남습니다. 처음 반영될 때 추천함 하나를 만들고 상단 고정을 시도합니다. 고정되지 않으면 제목으로 찾으세요. 논문을 읽는 것만으로 연구가 시작되지는 않습니다.

| 단계 | 내가 할 일 |
|---|---|
| GATE 1 | 공개 초록이 있는 논문 한 편의 **이 논문으로 분석 요청**을 눌러 별도 Issue를 제출합니다. **임상 질문은 비워 두셔도 됩니다.** 사전 조사 통과 후 공개 논문 해설과 계획 PR을 같은 Issue에서 확인합니다. |
| GATE 2 | 계획 PR의 질문과 실제 실행 범위를 대조합니다. **사람이 계획을 Merge하기 전에는 본 분석이 시작되지 않습니다.** 반영 후 Research Atlas에서 승인된 논문 해설을 먼저 읽을 수 있습니다. 우리 결과는 GATE 3 이후에만 게시됩니다. |
| GATE 3 | 결과 PR에서 **코드 검사**와 **별도 AI 검토 의견**을 구분하세요. 이번 분석에 대한 의견이 없으면 AI 미검토입니다. 논문 설명 갱신 후 PR의 수치와 근거를 직접 확인하고 반영을 결정합니다. 반영 후 원 Issue에서 웹 집계를 확인하거나 최종 결과를 내려받아 `index.html`을 엽니다. |

**보류되면** 원 Issue의 사유와 대안을 읽고 `@copilot 그럼 어떤 분석이 가능해?`라고 물어보세요. 상담은 승인이 아닙니다. 사전 조사를 통과하기 전에는 공개 논문 딥리서치도 시작하지 않습니다.

Atlas의 **분석 요청 가능**과 **참고용** 건수는 구분됩니다. 수집 기록에 이전 실패가 있어도 해당 후보가 반영되어 게시됐다면 다시 수집할 필요가 없습니다. [Copilot 담당자 배정](instructions-run.md#copilot-assignment)으로 열린 별도 검토 PR은 병합하지 말고, 원 Issue에서 Research plan이 연결한 계획 PR을 검토하세요.

[상담 답변](instructions-run.md#cloud-agent)은 담당자 지정 없이 같은 Issue에 올라옵니다. 기존 조건이면 쓰기 권한자가 `/resume-approved`를 남깁니다. 새 비교는 `@copilot 촬영 방향으로 변경해서 진행해줘`처럼 요청하고 사람이 변경 PR을 반영한 뒤 다시 조사합니다. 변경 위임이 설정되지 않았다면 Builder를 이용하세요. 연구 계획 승인은 별도입니다.

![Medical SDLC Build Together 연구 파이프라인](site/pipeline.svg)

## 논문 딥리서치 읽기

공개 원문을 확보하면 연구 배경부터 설계, 대안, 실험별 결과와 한계까지 [0]~[6] 순서로 읽을 수 있습니다. **논문 결과와 AI 해석을 구분**하고 `근거`에서 본문, 표, 그림의 발췌를 확인하세요. 원문을 확인하지 못하면 **초록 기반 제한 분석**으로 표시합니다. [결과 화면 안내](instructions-run.md#6-오프라인-대시보드-확인하기)

## 주요 문서

- **[instructions-build.md](instructions-build.md)**: Part 1. Build Together (저장소 준비, 데이터 요약, 채팅으로 실행 틀 조립과 1회 Merge)
- **[instructions-run.md](instructions-run.md)**: Part 2. Run Pipeline (자유 논문 추천, 1편 선택, 딥리서치와 고정 모델 비교, 웹 집계와 오프라인 대시보드)
- **[harness/contracts/research-workflow-blueprint.md](harness/contracts/research-workflow-blueprint.md)**: Run Pipeline 워크플로 표준 청사진
- **[data/README.md](data/README.md)**: 가명화 기준과 `data-source.json` 작성 방법
- **[harness/build-protocol.md](harness/build-protocol.md)**: Build-time과 Runtime 분리 절차
- **[harness/safety-and-coding.md](harness/safety-and-coding.md)**: 보안 3층 방어선과 코딩 규칙
- **[research/specs/decisions.md](research/specs/decisions.md)**: 프로젝트 합의 기록
