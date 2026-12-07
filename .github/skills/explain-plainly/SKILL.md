---
name: explain-plainly
description: 의료진(비개발자)에게 계획, PR 요약, 설정 변경을 개발 용어 없이 쉬운 한국어로 설명한다.
---

# 쉬운 말로 설명하기 (Explain Plainly)

## 언제 쓰나요
- 단계 합의 전 의료진에게 선택지를 설명할 때
- PR 본문의 '한눈에 보기'를 작성할 때
- 설정이나 결과가 바뀌어 이유를 알려 줄 때

## 기본 규칙
1. **결론부터 짧게:** 한 문장은 25단어 이내로 쓰고, 표와 짧은 항목을 우선한다.
2. **화면에 보이는 버튼은 원문 병기:** 실제로 눌러야 하는 버튼(Merge, Run workflow, Private 등)은 괄호로 원문을 함께 적는다.
3. **개발자용 근거는 접기:** 파일 경로와 줄 번호는 본문에 늘어놓지 않고 아래 접이식에 넣는다.
   ```markdown
   <details><summary>개발자용 근거</summary>
   - harness/core/profile.py:42
   </details>
   ```

## 용어 치환표

| 개발 용어 (쓰지 않음) | 의료진용 쉬운 표현 |
|---|---|
| Repository / Repo | 저장소 |
| Pull Request / PR | 검토 요청 (또는 제안) |
| Merge | 최종 반영 (승인) |
| Draft PR | 임시 작성 상태 |
| Commit / Push | 저장 / 올리기 |
| Branch | 작업 공간 |
| GitHub Actions / Workflow | 자동 실행 작업 |
| CI / pytest 통과 | 자동 안전 검사 통과 |
| Artifact | 비공개 결과 파일 묶음 |
| GitHub Pages | 외부 공개 웹사이트 |
| OIDC / Secrets | 기관 계정 로그인 / 비밀 설정 |
| JSON Schema / Contract | 파일 양식 (정해진 양식) |
| Mock / Fixture / Synthetic | 테스트 데이터 |
| min_cell_size / Suppression | 소규모 인원 가리기 (5명 미만 숨김) |
| subject_key | 가명 환자 번호 |
| withheld | 비공개 숨김 항목 |
| blocked_capability | 현재 장비로 실행 불가 (GPU 필요) |
| 403 / 404 오류 | 권한 없음 / 파일이나 설정을 찾을 수 없음 |
