---
name: define-requirements
description: 진료과, 연구 주제, 핵심 질문, 성공 기준을 의료진과 ELI5로 합의하고 research/specs/decisions.md에 기록한다.
---

# 요구사항 합의 (Define Requirements)

## 언제 사용하나
- 처음 "medical sdlc 같이 만들자"로 시작할 때
- 새 진료과나 새 연구 주제의 방향을 잡을 때

## 진행 순서
1. 파이프라인 순서는 고정(`STEP 00 -> 01 -> 02 -> 03 -> 04a -> 04b -> 05 -> 06`)임을 짧게 안내한다. 단계 자체를 고르게 하지 않는다.
2. 아래 4가지만 쉬운 말로 묻는다.
   - 어떤 진료과와 데이터인가 (예: 흉부외과 수술 기록, 영상의학 CXR)
   - 기록 1건의 단위가 무엇인가 (환자 1명, 영상 1장, 수술 1건)
   - 가장 확인하고 싶은 임상 질문 1문장
   - 어떤 결과가 나오면 성공이라고 볼지 (평가지표와 한계)
3. 합의된 내용을 `research/specs/decisions.md`에 새 항목(`D-0XX`)으로 추가한다. 기존 항목은 덮어쓰지 않는다.
4. 다음 단계인 `connect-data`로 넘긴다.

## 참고 예시
- `harness/examples/01-radiology/README.md`
- `harness/examples/02-thoracic-surgery/README.md`
