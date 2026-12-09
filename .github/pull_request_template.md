## 진행 현황

<!-- 이번 PR이 어느 단계인지 표시합니다. `python -m harness.core progress` 결과를 붙여 넣어도 됩니다. -->
- 현재 단계: `STEP 00~01 (데이터 요약)` -> `STEP 02 (연구 추천)` -> `STEP 03 (계획)` -> `STEP 04a/b (분석과 검증)` -> `STEP 05~06 (실행과 결과)`

## 한눈에 보기

<!-- 의료진이 30초 안에 이해할 수 있게 쉬운 말 3줄로 적습니다 (.github/skills/explain-plainly/SKILL.md 참고). -->
- 무엇이 바뀌었나요:
- 왜 필요한가요:
- 승인(Merge)하면 어떻게 되나요:

## 확인한 내용

<!-- 통과한 자동 안전 검사와 독립 검수 결과를 적습니다. -->
- [ ] 자동 안전 검사 통과
- 독립 검수(`medical-sdlc-reviewer`): PASS / NEEDS_FIX / 독립 리뷰 미수행 (자가 점검)

## 개인정보와 안전 바닥 영향

- 환자 원본 데이터나 식별자 노출 없음 확인: 예 / 아니오
- 안전 바닥(`harness/core/`, 기본 보안 파일) 수정 여부: 없음 / 제안만 기재

## 에이전트가 내린 가정

<!-- research/specs/decisions.md 에 없는 내용을 스스로 정했다면 여기에 적습니다. 없으면 "없음". -->
- 없음

## 아직 확인하지 못한 것

<!-- 이번 단계에서 직접 돌리지 못한 항목과 이유를 적습니다. 없으면 "없음". -->
- 없음

<details>
<summary>개발자용 근거 (변경 파일과 테스트 명령)</summary>

- 변경 파일:
- 실행 명령: `python -m pytest -c harness/pytest.ini -q -m "not integration"`

</details>
