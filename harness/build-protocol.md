# 공동 구축 절차 (Build Protocol)

이 문서는 의료진과 AI가 STEP 02 이후 연구 파이프라인을 한 단계씩 함께 만드는 표준 절차입니다.

## 1. Build-time과 Runtime의 분리

- **Build-time (함께 만들기):** 의료진과 Builder가 요구사항을 합의하고, Cloud Agent가 이슈를 받아 코드와 테스트를 PR로 제출합니다.
- **PR 이후 CI:** Cloud Agent가 자체 환경에서 돌린 테스트와 별개로, 권한자가 `Approve and run workflows`를 눌러 저장소 CI를 실행하고 사람이 직접 리뷰 후 머지합니다.
- **Runtime (연구 실행):** 머지된 파이프라인이 `GATE 0 -> STEP 00~06` 순서로 실제 연구 데이터를 처리합니다.

## 2. 한 단계 제작 루프 (One Stage -> One Issue -> One PR)

1. **ELI5 설명:** Builder가 이번 단계의 목표와 선택지를 쉬운 말과 표로 설명합니다.
2. **합의 기록:** 결정된 내용을 `research/specs/decisions.md`에 추가합니다. 기존 결정은 수정하지 않고 새 번호로 대체 기록을 남깁니다.
3. **이슈 작성:** `.github/ISSUE_TEMPLATE/build-step.yml` 양식으로 목표, 입출력 계약, 완료 조건, 건드리지 않을 범위를 적어 Cloud Agent에 할당합니다.
4. **테스트 우선 구현:** Cloud Agent는 합의된 계약과 pytest 테스트를 먼저 맞추고 구현합니다.
5. **사람 검토와 머지:** PR 본문의 ELI5 요약, 가정 목록, 테스트 통과 결과를 사람이 확인하고 머지합니다.

## 3. 단계 완료 기준

- 기존 안전 테스트(75개)와 새로 추가한 단계 테스트가 모두 통과한다.
- 고정 부품(`harness/core/` 등)을 AI가 임의로 수정하지 않았다.
- 합의 기록에 없는 가정은 PR 본문의 `가정` 섹션에 명시했다.
- 출력 결과에 식별 정보, 원문 텍스트, 소규모 칸 위반이 없다.
