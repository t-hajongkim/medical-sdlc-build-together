# Medical SDLC Build Together

의료진이 연구 질문과 비교 기준을 정하고, Copilot이 그 조건에 맞는 연구 절차를 준비합니다. 처음에는 **제공 데모와 ZeroR**을 추천합니다. 영상을 판독하지 않고 가장 흔한 답을 모든 영상에 적용해 보는 실습입니다.

## 전체 아키텍처

[![데이터와 요약표 승인부터 연구 절차 구축, 논문 추천과 선택, 계획 승인 후 분석, 최신 보고서 검토까지의 전체 구조](site/architecture.svg)](site/architecture.svg)

**[처음 시작하기 → Part 1](instructions-build.md)**　|　[이미 구축했다면 → Part 2](instructions-run.md)

> 원본은 배포용이라 **Actions가 꺼져 있습니다.** 원본에서 켜지 마세요. **Use this template → Create a new repository → Private**로 복사하고, 내 저장소에서만 진행하세요. 처음에는 Pages를 끕니다. 환자 원본과 접속 정보는 채팅이나 GitHub에 올리지 마세요.

**[연구 현황 보기](instructions-run.md#research-atlas)** — 내장 합성 데모의 접근 제한 Pages에서 최근 추천 최대 20편을 검색하고 원 Issue와 검토 요청으로 이동할 수 있습니다. Pages 없이도 추천함과 Issue를 사용할 수 있습니다. 비공개 다운로드는 전체 화면이 아니라 사람이 반영한 **연구 한 건의 최종 결과**입니다.

GitHub에서 **Issue**는 요청을 남기는 곳이고 **PR**은 변경 내용을 검토하는 곳입니다. **Merge**를 누르면 검토한 내용이 최종 반영됩니다.

## 1단계: 어떻게 함께 만드나요 (Build Together)

1. **Actions → Setup check**로 환경을 확인합니다. **Issues → New issue → 데이터 연결 (GATE 0)**에서 데모를 고르고 제출합니다.
2. **Pull requests**에서 데이터 선택 PR을 반영합니다. 그 뒤 자동으로 열리는 요약표 PR에서 영상 수와 환자 수, 라벨의 의미를 확인하고 따로 반영합니다.
3. **Agents → `medical-sdlc-builder`**에 `우리 과에 맞는 연구 환경을 만들어줘`라고 입력합니다. 기본 세 질문은 **분야 → 목적과 비교 기준 한 조합 → 모델과 실행 환경**입니다. 기존 답은 다시 묻지 않습니다. 마지막에 학술지·학회·검색어의 출처와 수집 주기(기본 매일 09:00 KST)를 확인하거나 변경하세요.
4. 종합 계획에 동의하면 **“이 계획대로 조립해 주세요”**라고 답합니다. 조립 직후와 검토 요청을 올린 뒤에 실제 실행 파일이 표준본과 같은지 검사합니다. 검수와 최신 검사를 확인한 뒤 **구축 PR 하나**를 반영합니다. 검사 실행 허용은 최종 반영이 아닙니다.

‘이 논문을 우리 데이터로 분석해줘’라는 요청은 추천함에서 논문을 골라 Issue로 제출하세요. 임상 질문은 비워도 됩니다. 보류되면 같은 Issue에 `@copilot 그럼 어떤 분석이 가능해?`라고 남기세요. 상담은 승인이 아닙니다.

목록에 없는 진료과나 연구 분야도 직접 입력할 수 있습니다. Builder가 공개 출처에서 영문명과 검색 후보를 확인해 제안합니다. 목록을 수정하거나 그대로 선택하세요. 근거가 부족하면 다른 분야로 대신 검색하지 않고 확인이 필요한 항목을 알려 드립니다.

![Medical SDLC Build Together 함께 만들기 흐름](site/build-loop.svg)

## 2단계: 완성된 파이프라인은 어떻게 돌아가나요 (Run Pipeline)

설정이 반영되면 바로, 이후 기본 매일 **한국 시간 오전 9시**에 OpenAlex, arXiv, PubMed를 검색합니다. 채팅을 닫거나 다른 연구를 진행해도 검색 일정은 유지됩니다. 새 논문은 AI 사전 검토를 시도하고, 실패하면 **AI 미검토**로 후보 PR에 남깁니다. 최신 변경본의 자동 검사(CI)를 통과한 뒤에만 자동 반영을 시도합니다. 첫 실행 상태는 구축 PR 댓글에서 확인하세요.

**Issues → 논문 추천함**에서 최신 추천을 읽고, 댓글에서 날짜별 목록과 반영된 PR을 확인하세요. 처음 반영될 때 추천함 하나를 만들고 상단 고정을 시도합니다. 고정되지 않으면 제목으로 찾으세요. 추천함을 읽는 것만으로 연구가 시작되지는 않습니다.

| 단계 | 내가 할 일 |
|---|---|
| GATE 1 | 공개 초록이 있는 논문 한 편의 **이 논문으로 분석 요청**을 눌러 별도 Issue를 제출합니다. **임상 질문은 비워 두셔도 됩니다.** 사전 조사 통과 후 공개 논문 해설과 계획 PR을 같은 Issue에서 확인합니다. |
| GATE 2 | 계획 PR의 질문과 실제 실행 범위를 대조합니다. **사람이 계획을 Merge하기 전에는 본 분석이 시작되지 않습니다.** |
| GATE 3 | 결과 PR에서 **코드 검사**와 **별도 AI 검토 의견**을 구분하세요. 이번 분석에 대한 의견이 없으면 AI 미검토입니다. 논문 설명 갱신 후 PR의 수치와 근거를 직접 확인하고 반영을 결정합니다. 반영 후 원 Issue에서 최종 결과를 내려받아 `index.html`을 엽니다. |

적어 주신 질문은 사전 조사에서 참고하고, 실제 분석 계획은 승인한 범위로 제안합니다. **선택이 필요하면 계획을 보류**하고 원 Issue에 사유와 대안을 남깁니다. 통과하기 전에는 공개 논문 딥리서치도 시작하지 않습니다.

[Cloud Agent 상담](instructions-run.md#cloud-agent)에서 근거와 대안을 확인하세요. 기존 조건이면 쓰기 권한자가 같은 Issue에 `/resume-approved`를 남깁니다. 새 비교는 `@copilot 촬영 방향으로 변경해서 진행해줘`처럼 요청하고 사람이 변경 PR을 반영한 뒤 다시 조사합니다. 자동 위임이 없으면 **Assignees → Copilot** 또는 담당자와 Builder를 이용하세요. 연구 계획 승인은 별도입니다.

![Medical SDLC Build Together 연구 파이프라인](site/pipeline.svg)

## 미리 들어 있는 것과 같이 채우는 것

| 구분 | 내용 | 누가 만드나 |
|---|---|---|
| **기본 기능** | 비공개 설정 확인, 데이터 요약, 승인한 조회만 실행하는 도구, 논문 검색과 사전 조사, 데모 모델, 비공개 보고서 생성 | 템플릿에 포함 |
| **미리 깔린 협업 가이드** | 선택형 대화 도우미(Builder), 독립 검수관(Reviewer), 워크플로 표준 청사진, 진료과별 예시(영상의학과, 흉부외과), 파일 계약 양식 | 템플릿에 포함 |
| **함께 채우는 실행 틀 (Build)** | GATE 1 연구 요청 이슈 양식, 자유 논문 추천과 딥리서치 실행 워크플로(`research-*.yml`), 승인 쿼리, 고정 모델 `.sh` 변환 스크립트, 단위 테스트 | 의료진과 AI가 함께 제작 |

## 주요 문서

- **[instructions-build.md](instructions-build.md)**: Part 1. Build Together (저장소 준비, 데이터 요약, 채팅으로 실행 틀 조립과 1회 Merge)
- **[instructions-run.md](instructions-run.md)**: Part 2. Run Pipeline (자유 논문 추천, 1편 선택, 딥리서치와 고정 모델 비교, 비공개 대시보드)
- **[harness/contracts/research-workflow-blueprint.md](harness/contracts/research-workflow-blueprint.md)**: Run Pipeline 워크플로 표준 청사진
- **[data/README.md](data/README.md)**: 가명화 기준과 `data-source.json` 작성 방법
- **[harness/build-protocol.md](harness/build-protocol.md)**: Build-time과 Runtime 분리 절차
- **[harness/safety-and-coding.md](harness/safety-and-coding.md)**: 보안 3층 방어선과 코딩 규칙
- **[research/specs/decisions.md](research/specs/decisions.md)**: 프로젝트 합의 기록

