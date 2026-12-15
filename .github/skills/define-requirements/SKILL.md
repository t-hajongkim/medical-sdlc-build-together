---
name: define-requirements
description: 진료과, 연구 주제, 핵심 질문, 성공 기준을 의료진과 ELI5로 합의하고 research/specs/decisions.md에 기록한다.
---

# 요구사항 합의 (Define Requirements)

## 언제 사용하나
- 처음 `같이 만들어줘` 또는 `medical sdlc 같이 만들자`로 시작할 때
- 새 진료과나 새 연구 주제의 방향을 잡을 때

## 진행 순서 (한 번에 한 질문, A/B/C/D 선택형)
1. `data-profile.json`과 `decisions.md`를 먼저 읽고, 이미 확정된 항목(기록 단위, 진료과 등)은 다시 묻지 않는다.
2. 파이프라인 순서는 고정(`STEP 00 -> 01 -> 02 -> 03 -> 04a -> 04b -> 05 -> 06`)임을 한 줄로 안내한다.
3. 아직 정해지지 않은 임상 판단만 **한 턴에 하나씩** 상황 1줄 + 추천 이유 1줄 + 선택지 2~4개로 묻는다.
   - 1턴: 가장 확인하고 싶은 임상 질문과 비교 범위 (예: A. 소견 없음만 비교(추천), B. 전체 소견 비교, C. 다른 소견 선택)
   - 2턴: Builder의 D-034 질문을 사용한다. A. ZeroR (데모 추천), B. DenseNet121 (계획만 가능), C. Self-hosted (기관 러너의 지참 모델), D. 모델 없음. B는 실행 합의가 아니므로 계획에만 기록하고 보류 또는 명시적 재선택 전에는 다음 단계로 넘기지 않는다.
4. 의료진이 `A` 또는 한 줄로 답하면 합의를 `research/specs/decisions.md`에 새 항목(`D-0XX`)으로 추가하고 바로 다음 단계로 넘긴다. 기존 항목은 덮어쓰지 않는다.

## 참고 예시
- `harness/examples/01-radiology/README.md`
- `harness/examples/02-thoracic-surgery/README.md`
