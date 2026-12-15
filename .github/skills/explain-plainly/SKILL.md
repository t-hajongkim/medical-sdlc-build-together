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
3. **쉬운 용어 사전(불릿) 함께 제공:** 논문 초록이나 결과에 AI·개발 용어가 불가피하게 들어가면 답변이나 PR 본문 맨 아래에 **불릿 포인트 사전**으로 한 줄씩 풀어 적는다.
   ```markdown
   ### 쉬운 용어 풀이 (사전)
   - **연합학습 (Federated Learning):** 환자 영상을 한 곳에 모으지 않고 각 병원에서 따로 학습한 결과만 합치는 방식
   - **AUC:** 정상과 이상을 얼마나 잘 가려내는지 보는 점수 (1.0에 가까울수록 좋음)
   ```
4. **개발자용 근거는 접기:** 파일 경로와 줄 번호는 본문에 늘어놓지 않고 아래 접이식에 넣는다.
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
| Aggregate | 집계 수치 (그룹별 건수와 지표, 작은 숫자도 그대로 표시) |
| subject_key | 가명 환자 번호 |
| withheld | 공개 보류 (예전 결과에만 나타남) |
| blocked_capability | 현재 장비로 실행 불가 (GPU 필요) |
| 403 / 404 오류 | 권한 없음 / 파일이나 설정을 찾을 수 없음 |

## AI와 머신러닝 용어 쉬운 풀이표

논문 초록이나 모델 결과를 설명할 때 AI 전문 용어가 나오면 반드시 아래 쉬운 말로 풀어 쓴다.

| AI / ML 용어 (그대로 쓰지 않음) | 의료진용 쉬운 풀이 |
|---|---|
| Federated Learning (연합학습) | 환자 영상을 한 곳에 모으지 않고 각 병원에서 따로 학습한 결과만 합치는 방식 |
| FedAvg / Aggregation | 여러 병원에서 학습한 모델 설정을 평균 내어 하나로 합치는 방법 |
| CNN / Deep Learning Model | 영상을 보고 특징을 스스로 찾아 분류하는 영상 AI 모델 |
| AUC / AUROC | 정상과 이상을 얼마나 잘 가려내는지 보는 점수 (1.0에 가까울수록 좋음) |
| Calibration (보정) | AI가 예측한 확률(예: 70%)이 실제 발생 비율과 얼마나 맞는지 보는 지표 |
| Baseline / Majority-class Baseline | 비교용 단순 기준 모델 (가장 흔한 결과만 예측해 비교 기준선으로만 사용) |
| Single-node (단일 노드) | 병원 한 곳의 컴퓨터에서만 학습하는 기존 방식 |
| Inference (추론) | 이미 학습된 AI 모델에 새 데이터를 넣어 결과를 뽑는 과정 |
| Fine-tuning (파인튜닝) | 이미 만들어진 AI 모델을 우리 병원 데이터에 맞게 추가로 다듬는 과정 |
| Confusion Matrix (혼동행렬) | AI가 맞춘 건수, 놓친 건수(거짓음성), 과잉 판독(거짓양성)을 정리한 표 |
| External Validation (외부 검증) | 학습에 쓰지 않은 다른 병원 데이터에서도 성능이 유지되는지 확인하는 과정 |
