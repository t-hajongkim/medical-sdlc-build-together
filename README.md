# Medical SDLC Build Together

### 주의
이 템플릿은 의료진과 AI가 연구 파이프라인을 함께 만들어 보는 출발점입니다. 공개 템플릿에는 환자 데이터가 들어 있지 않으며, 실제 데이터를 연결할 때는 반드시 **Private** 저장소로 복사한 뒤 기관 보안 기준에 맞춰 운영하셔야 합니다.

---

완성된 특정 과 파이프라인을 그대로 가져다 쓰는 대신, **안전한 데이터 바닥과 협업 규칙**만 미리 깔아 두고 우리 과에 맞는 연구 단계를 의료진과 AI가 한 단계씩 함께 채워 가는 템플릿입니다.

코드를 직접 쓰지 않으셔도 됩니다. 의료진은 GitHub Agents에서 Builder 에이전트와 쉬운 말로 방향을 합의해 **하나의 작업 PR**에 연구 단계를 차례로 채우고, 검수 결과를 확인한 뒤 마지막에 한 번 승인(Merge)합니다. 머지가 곧 의사의 승인입니다.

> 따라 하기 실습 안내는 **[instructions.md](instructions.md)**를 참고해 주세요.

## 어떻게 함께 만드나요

Builder가 먼저 현황과 선택지 비교표를 쉬운 말로 보여 주고, **데이터 소스(Input)와 고정 모델 옵션(Output: 없음 / 기본 데모 모델 / 연구자 지참 모델)**을 채팅 단계에서 먼저 확정합니다. 합의된 단계는 하나의 임시 작업함(Draft PR)에 차례로 누적하고, 조립이 끝나면 독립 검수를 거쳐 마지막에 한 번 승인(Merge)합니다.

![Medical SDLC Build Together 함께 만들기 흐름](site/build-loop.svg)

## 완성되는 연구 파이프라인

앞의 데이터 연결과 요약은 AI 없이 정해진 프로그램이 먼저 처리해 환자 원본 정보를 가립니다. AI는 요약표와 허락된 결과만 보고 연구를 돕습니다. 실행 단계에서는 모델 분기 없이 **논문 딥다이브 결과와 우리 데이터·고정 모델 결과를 나란히 비교**합니다. (데이터 스키마나 모델을 바꾸고 싶으면 채팅으로 새 파이프라인을 다시 만듭니다.)

![Medical SDLC Build Together 연구 파이프라인](site/pipeline.svg)

## 미리 들어 있는 것과 같이 채우는 것

| 구분 | 내용 | 누가 만드나 |
|---|---|---|
| **미리 깔린 안전 바닥** | 비공개 보안 점검, 개인정보 가림 요약, 허락된 데이터 조회, Build-time 연결 점검(`check-target`), 비공개 결과 저장, 자동 안전 검사 | 템플릿에 포함 (AI가 임의로 못 바꿈) |
| **미리 깔린 협업 가이드** | 단계별 대화 도우미(Builder), 독립 검수관(Reviewer), 진료과별 예시(영상의학과, 흉부외과), 파일 양식 | 템플릿에 포함 |
| **함께 채우는 연구 단계** | 데이터·학술지 소스, 후보 논문(Candidate)과 딥다이브, 고정 모델 1종(선택)과 `.sh` 변환 스크립트, 나란히 비교 리포트 | 의료진과 AI가 함께 제작 |

## 주요 문서

- **[instructions.md](instructions.md)**: 템플릿 복사부터 첫 PR 머지까지 단계별 실습 안내
- **[data/README.md](data/README.md)**: 가명화 기준과 `data-source.json` 작성 방법
- **[harness/build-protocol.md](harness/build-protocol.md)**: Build-time과 Runtime 분리 절차
- **[harness/safety-and-coding.md](harness/safety-and-coding.md)**: 보안 3층 방어선과 코딩 규칙
- **[research/specs/decisions.md](research/specs/decisions.md)**: 프로젝트 합의 기록

