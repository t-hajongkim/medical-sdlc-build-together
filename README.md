# Medical SDLC Build Together

### 주의
이 템플릿은 의료진과 AI가 연구 파이프라인을 함께 만들어 보는 출발점입니다. 공개 템플릿에는 환자 데이터가 들어 있지 않으며, 실제 데이터를 연결할 때는 반드시 **Private** 저장소로 복사한 뒤 기관 보안 기준에 맞춰 운영하셔야 합니다.

---

완성된 특정 과 파이프라인을 그대로 가져다 쓰는 대신, **안전한 데이터 바닥과 협업 규칙**만 미리 깔아 두고 우리 과에 맞는 연구 파이프라인 실행 틀을 의료진과 AI가 채팅으로 함께 조립하는 템플릿입니다.

코드를 직접 쓰지 않으셔도 됩니다. **1단계(Build Together)**에서 `안녕` 또는 `같이 만들어줘` 한 줄로 시작해 A/B/C 선택지만 고르면 실행 워크플로가 하나의 Draft PR로 조립되고, **2단계(Run Pipeline)**에서 실제 논문 추천, 딥리서치, 고정 모델 비교, 비공개 대시보드까지 단계별 승인으로 실행합니다.

> **실습 안내 (2단계 분리):**
> - **[Part 1. Build Together (instructions-build.md)](instructions-build.md)** — 저장소 복사부터 채팅으로 파이프라인 틀 조립 및 1회 Merge까지
> - **[Part 2. Run Pipeline (instructions-run.md)](instructions-run.md)** — 완성된 워크플로로 자유 논문 추천, 딥리서치, 고정 모델 비교, 비공개 대시보드 확인까지

## 1단계: 어떻게 함께 만드나요 (Build Together)

내 비공개 저장소의 **Agents 탭(`medical-sdlc-builder`)**에서 한 번에 한 질문씩 A/B/C 선택지로 **데이터 소스(Input)와 고정 모델 옵션(Output: 기본 데모 모델 / 내 모델 / 모델 없음)**을 확정합니다. Builder가 실제 연구를 돌릴 **이슈 양식과 실행 워크플로(`.github/workflows/research-*.yml`), 승인 쿼리, `.sh` 변환 스크립트, 테스트**를 하나의 Draft PR에 누적하고, 독립 검수(`medical-sdlc-reviewer`)를 거쳐 딱 1번 승인(Merge)합니다.

![Medical SDLC Build Together 함께 만들기 흐름](site/build-loop.svg)

## 2단계: 완성된 파이프라인은 어떻게 돌아가나요 (Run Pipeline)

앞의 데이터 연결과 요약은 AI 없이 정해진 프로그램이 먼저 처리해 환자 원본 정보를 가립니다. 완성된 워크플로는 런타임 모델 분기 없이 **자유 논문 추천 -> 1편 선택(GATE 1) -> 계획 승인(GATE 2) -> 딥리서치와 우리 고정 모델 결과 나란히 비교 및 독립 검증(GATE 3) -> 비공개 오프라인 대시보드(`index.html`)** 순으로 실행됩니다. (데이터 스키마나 모델을 바꾸고 싶으면 채팅으로 새 파이프라인을 다시 만듭니다.)

![Medical SDLC Build Together 연구 파이프라인](site/pipeline.svg)

## 미리 들어 있는 것과 같이 채우는 것

| 구분 | 내용 | 누가 만드나 |
|---|---|---|
| **미리 깔린 안전 바닥** | 비공개 보안 점검, 개인정보 가림 요약, 허락된 데이터 조회, Build-time 연결 점검(`check-target`), 승인 실행 검증(`verify-execution`), 공개 보류 판정(`check-publish`), 진료과 프리셋 논문 수집기(`collect-papers`, OpenAlex와 arXiv), 실행 틀 자동 조립기(`scaffold-workflows`), 한국어 PR/Issue 자동 보고(`pr-body`, `issue-comment`), 기본 CPU 데모 모델, 비공개 아티팩트 묶음, 자동 안전 검사 | 템플릿에 포함 (AI가 임의로 못 바꿈) |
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

