# Medical SDLC Build Together

**우리 과의 연구 환경을 Copilot과 함께 만듭니다.** 처음에는 제공된 흉부 X선으로 연습하세요. 코드를 쓰거나 병원 자료를 올릴 필요가 없습니다.

| 지금 어디까지 하셨나요? | 여기서 시작하세요 |
|---|---|
| 처음입니다 | **[내 실습 공간 만들기 →](instructions-build.md#1-내-저장소-만들기)** |
| 데이터 요약표까지 반영했습니다 | **[Agents에서 우리 과에 맞게 만들기 →](instructions-build.md#builder)** |
| 연구 환경을 이미 만들었습니다 | **[논문 추천함에서 한 편 고르기 →](instructions-run.md#inbox)** |
| 분석을 요청했습니다 | **[계획 확인](instructions-run.md#plan) → [결과 검토](instructions-run.md#review) → [보고서 받기](instructions-run.md#download)** |

[![처음 한 번은 내 복사본에서 데모와 연구 조건을 정합니다. 이후 논문마다 계획을 승인하고 최신 결과를 검토합니다.](site/clinician-map.svg)](site/clinician-map.svg)

**예시: 촬영 방향에 따라 영상 수와 예측 오류가 다를까?** [함께 만들기](instructions-build.md)에서 촬영 방향과 ZeroR을 고릅니다. ZeroR은 영상을 읽지 않고 가장 흔한 답만 내는 비교 기준입니다. [논문 한 편으로 실습하기](instructions-run.md)에서는 논문과 같은 질문에 어디까지 답할 수 있는지 먼저 확인합니다. 차이가 보여도 원인까지 알 수는 없습니다.

## 시작 전에 알아둘 두 가지

- **내 복사본에서만 실습하세요.** 원본에서는 Actions를 켜거나 실행하지 않습니다. 개인 Public 복사본은 제공 데모 `demo-postgres`만 사용하고 [Pages는 꺼 둡니다](instructions-build.md#pages). Enterprise는 필요 없습니다.
- **공개될 수 있는 곳입니다.** 요청, 댓글, 검토 화면, 실행 기록과 결과 파일에는 공개 논문과 허용된 집계만 남기세요. 작은 그룹의 수도 그대로 보입니다. 개별 영상, 행, 점수, 식별 정보는 올리거나 AI에 보내지 마세요. 기관 자료나 외부 자료는 출처와 사용 승인을 확인한 별도 Private 저장소에서만 다루고 Pages를 꺼 두세요.

GitHub에서 **Issues**는 요청하고 답을 받는 곳, **Pull requests**는 제안을 검토하는 곳입니다. AI 의견이나 초록 체크는 사람의 승인이 아닙니다. **Merged**가 보여야 반영된 것입니다.

<details>
<summary>전체 흐름과 운영 자료 보기</summary>

[실습 목차](instructions.md) / [전체 구조](site/architecture.svg) / [함께 만들기](site/build-loop.svg) / [연구 실행](site/pipeline.svg) / [화면별 순서](site/walkthrough-flow.svg)

[모델 선택](instructions-build.md#models) / [보류 상담](instructions-run.md#cloud-agent) / [접근 제한 연구 현황](instructions-run.md#research-atlas)

[데이터 준비](data/README.md) / [공동 구축 절차](harness/build-protocol.md) / [안전 기준](harness/safety-and-coding.md) / [실행 표준](harness/contracts/research-workflow-blueprint.md) / [합의 기록](research/specs/decisions.md)

</details>
