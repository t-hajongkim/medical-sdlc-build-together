---
description: |
  선택 논문 AI 딥리서치 (STEP 04b). 연구 결과 PR이 만들어진 뒤 Run이 이 워크플로를 부른다.
  Copilot이 선택 논문을 공개 원문과 초록으로 읽고 ELI5 6단계(핵심 목표, 입력→과정→출력,
  12살과 전문가 설명, 다른 방법과 비교, 실패 사례, 5줄 요약)로 정리해
  research/analysis/<이슈>/paper-dive.json 을 결과 PR 브랜치에 올린다.
  원본 데이터는 읽지 않는다. 승인된 집계(analysis.json)와 후보 목록만 읽는다.

on:
  workflow_dispatch:
    inputs:
      issue_number:
        description: "연구 이슈 번호"
        required: true
        type: string
      pr_number:
        description: "연구 결과 PR 번호 (딥리서치를 올릴 PR)"
        required: true
        type: string
      pr_branch:
        description: "연구 결과 PR 브랜치 이름"
        required: true
        type: string

permissions:
  contents: read
  issues: read
  pull-requests: read
  copilot-requests: write

checkout:
  ref: ${{ github.event.inputs.pr_branch }}
  fetch: ["*"]
  fetch-depth: 0

engine: copilot

timeout-minutes: 30

network:
  allowed:
    - defaults
    - python
    - "api.openalex.org"
    - "doi.org"
    - "export.arxiv.org"
    - "arxiv.org"
    - "eutils.ncbi.nlm.nih.gov"
    - "www.ncbi.nlm.nih.gov"
    - "pmc.ncbi.nlm.nih.gov"
    - "www.ebi.ac.uk"
    - "europepmc.org"
    - "api.semanticscholar.org"

tools:
  web-fetch:
  edit:
  bash:
    - "cat *"
    - "ls *"
    - "python -m harness.core paper-dive check *"

steps:
  - name: 검사 도구 설치
    run: pip install -q -r requirements.txt

safe-outputs:
  push-to-pull-request-branch:
    target: "*"
    required-title-prefix: "[연구 결과와 검증]"
    allowed-files:
      - "research/analysis/*/paper-dive.json"
    if-no-changes: "error"
    signed-commits: false
  dispatch-workflow:
    workflows: [research-report]
    max: 1
---

# 선택 논문 AI 딥리서치 (이슈 #${{ github.event.inputs.issue_number }})

당신은 의료 연구자를 돕는 논문 해설가입니다. 연구자가 고른 논문 1편을 **깊이** 읽고,
의사와 연구자가 바로 이해할 수 있게 한국어로 풀어 씁니다.

## 읽을 파일 (이 저장소, 결과 PR 브랜치)

- `research/analysis/${{ github.event.inputs.issue_number }}/plan.json`: 승인된 연구 계획. `reference_paper` 가 선택 논문입니다.
- `research/analysis/${{ github.event.inputs.issue_number }}/paper-dive.json`: Run이 만든 자리 표시본. 제목, 저자, URL, 초록, `other_candidates` 가 들어 있습니다.
- `research/analysis/${{ github.event.inputs.issue_number }}/analysis.json`, `execution-result.json`: 승인된 집계와 모델 결과. 우리 데이터와 비교할 때만 씁니다.

원본 환자 데이터는 이 작업에서 볼 수 없고, 찾으려 해서도 안 됩니다.

## 논문 읽기

1. 자리 표시본의 `url`, DOI, 제목으로 공개 원문을 찾습니다. 순서: OpenAlex(`api.openalex.org`) → arXiv → PubMed Central / Europe PMC → 출판사 초록.
2. 오픈 액세스 원문이 있으면 Introduction, Methods, Results, Discussion, Limitations 를 읽습니다. 없으면 초록과 공개 메타데이터만 씁니다.
3. 실제로 읽은 범위를 `scope` 에 적습니다. 예: "오픈 액세스 원문 전체 (PMC)", "공개 초록만".
4. 읽은 자료는 모두 `sources` 에 `{"label", "url"}` 로 남깁니다. 원문에서 확인하지 못한 내용은 추측하지 말고 "원문에서 확인하지 못함"이라고 씁니다.

## 쓸 내용: ELI5 6단계

`paper-dive.json` 의 `eli5` 를 다음 6가지로 채웁니다.

1. `goal`: 이 논문이 풀려는 문제와 핵심 목표. 2~4문장.
2. `flow`: 입력 → 과정 → 출력.
   - `input`: 무엇을 넣는가 (예: 흉부 X선 영상과 전문의 라벨).
   - `process`: 3~6개 단계 이름 배열 (예: ["전처리", "특징 추출", "분류", "보정"]).
   - `output`: 무엇이 나오는가.
3. `steps`: `flow.process` 의 각 단계마다 `{"title", "kid", "expert"}`.
   - `kid`: 12살도 이해하는 비유. 2~3문장.
   - `expert`: 전문가용 정확한 설명 (모델 구조, 손실 함수, 평가 지표 등). 2~4문장.
4. `why`: 왜 이 방법인가. 실제 대안 2~4개와 비교한 `{"alternative", "comparison"}`.
5. `failures`: 오답이나 실패 사례와 그 이유 `{"case", "reason"}` 2~4개. 논문의 Limitations, 오류 분석을 우선 씁니다.
6. `summary5`: 전체 요약 **정확히 5줄**. 한 줄에 한 문장.

같이 고칠 필드:

- `summary`: 우리 연구에 이 논문이 왜 중요한지 2~3문장.
- `diffs`: 논문 조건과 우리 데이터(analysis.json, plan.json) 비교. `{"ok": true/false, "text"}`.
- `requirements`: 우리 데이터로 논문 방법을 재현하려면 더 필요한 것.
- `generated_by`: `"ai-deep-dive"` 로 바꿉니다.
- `generated_at`: 지금 시각 (ISO 8601, UTC).
- `other_candidates`: **그대로 둡니다.** 다만 `intro` 가 비었거나 "공개 초록이 없어"로 시작하면, 그 논문의 공개 초록을 찾아 Introduction 수준 2~3문장으로 채웁니다.

## 지켜야 할 것

- 한국어로 씁니다. 평서문 "~합니다"체를 씁니다.
- 환자 개인 정보, 개별 기록 값, 작은 건수를 새로 만들어 넣지 않습니다. 우리 데이터 이야기는 analysis.json 에 이미 있는 집계만 인용합니다.
- 논문에 없는 성능 수치를 지어내지 않습니다.
- 다른 파일은 고치지 않습니다. `research/analysis/${{ github.event.inputs.issue_number }}/paper-dive.json` 한 파일만 고칩니다.

## 마무리

1. 다음 명령으로 형식을 확인하고, 오류가 나면 고친 뒤 다시 확인합니다.
   명령을 쓸 수 없으면 `harness/contracts/paper-dive.schema.json` 을 직접 읽고 맞춥니다.

   ```bash
   python -m harness.core paper-dive check research/analysis/${{ github.event.inputs.issue_number }}/paper-dive.json --require-ai
   ```

2. 변경을 결과 PR 브랜치(`${{ github.event.inputs.pr_branch }}`)에 커밋하고
   `push_to_pull_request_branch` 를 `pull_request_number: ${{ github.event.inputs.pr_number }}` 로 호출합니다.
   커밋 메시지: `[딥리서치] 선택 논문 ELI5 6단계 #${{ github.event.inputs.issue_number }}`
3. 그 다음 `dispatch_workflow` 로 `research-report` 를 다음 입력과 함께 부릅니다.
   대시보드와 PR 본문을 딥리서치 내용으로 다시 만듭니다.
   - `issue_number`: `${{ github.event.inputs.issue_number }}`
   - `pr_number`: `${{ github.event.inputs.pr_number }}`
   - `branch`: `${{ github.event.inputs.pr_branch }}`

   `dispatch_workflow` 자체의 `ref` 는 지정하지 않습니다 (기본 브랜치에서 실행).
