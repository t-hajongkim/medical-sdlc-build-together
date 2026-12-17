# Medical SDLC Build Together

의료진이 Copilot과 함께 연구 절차를 만들고, 관심 논문에서 떠올린 질문을 공개 흉부 X선 자료로 살펴보는 실습입니다. 연구자가 분석 계획을 승인하고, 결과를 공개할지 결정합니다.

**[Build · 처음 설정하기](instructions-build.md) | [Run · 논문 한 편으로 연구하기](instructions-run.md) | [Research Atlas · 공개 데모 체험하기](https://t-hajongkim.github.io/12172/)**

데모는 **읽기 전용**으로 둘러보세요. 분석 요청은 본인의 복사본에서 제출합니다.

[![Research Atlas의 연구 결과 화면. 흉부 X선 272장 중 AP 88장과 PA 184장의 분포를 보여 줍니다.](site/img/research-atlas-demo.png)](https://t-hajongkim.github.io/12172/)

## 3분 소개: 촬영 방향에 따라 오류율이 다를까요?

같은 사람이 여러 번 촬영한 경우를 포함해 **153명의 흉부 X선 272장**을 영상 한 장씩 셉니다.

| 촬영 방향 | 전체 영상 중 해당 방향의 영상 수 | 오류율을 구할 때의 분모 |
|---|---:|---:|
| AP (앞에서 뒤로) | 88장 / 272장 | AP 88장 |
| PA (뒤에서 앞으로) | 184장 / 272장 | PA 184장 |

첫 실습에서는 **ZeroR**을 사용합니다. 영상은 읽지 않고, 전체 자료에서 더 흔한 답 하나를 모든 영상에 똑같이 적용합니다.

> 이렇게 같은 답만 내놓아도 AP와 PA에서 실제 기록과 다른 답을 낸 비율이 달라질까요?

결과표에서 각 그룹의 정확도를 확인하고 100%에서 빼면 그 그룹의 오류율입니다. 차이가 있어도 촬영 방향이 오류의 원인이라거나 논문 속 영상 판독 모델의 성능이 다르다고 결론 내릴 수 없습니다.

## Research Atlas의 주요 기능

| 메뉴 | 확인할 내용 |
|---|---|
| **논문 탐색** | 관심 분야의 공개 논문과 초록을 읽고, 분석 요청이 가능한 논문과 참고용 논문을 구분합니다. |
| **연구 진행** | 선택한 논문의 사전 조사 상태와 보류 사유를 확인하고, 요청이나 계획 검토 화면으로 이동합니다. |
| **연구 결과** | 승인한 논문 해설과 실습 집계를 구분해 읽고, 비교 기준과 해석의 한계를 확인합니다. |

## 전체 구조

[![데이터 선택과 요약표 승인부터 연구 절차 구축, 논문 추천과 선택, 계획 승인 후 분석, 결과 검토까지의 전체 구조](site/architecture.svg)](site/architecture.svg)

**Build · 한 번 준비하기** — [제공 데모 실습 (GATE 0)](instructions-build.md#data)에서 제공 데이터를 선택합니다. 데이터 선택과 요약표를 각각 검토해 반영한 뒤, Copilot과 연구 조건을 정하고 구축안을 검토해 반영합니다.

**Run · 논문 한 편마다 진행하는 7단계** — [실행 안내서](instructions-run.md)

1. **자동 추천** — 실행 권한이 있으면 설정 반영 직후와 이후 정해진 일정에 관심 분야의 논문을 찾습니다.
2. **논문 선택 (GATE 1)** — 내 복사본의 [논문 추천함](instructions-run.md#inbox)에서 논문 한 편을 골라 분석을 요청합니다.
3. **사전 조사** — 승인한 자료로 답할 수 있는지 확인하고, 가능한 범위에서 논문 해설과 계획을 제안합니다.
4. **계획 승인 (GATE 2)** — 연구자가 [분석 계획](instructions-run.md#plan)의 질문과 실제 비교 범위를 확인하고 반영해야 본 분석이 시작됩니다.
5. **본 분석** — 승인한 조건으로 분석하고 결과를 검토 요청으로 올립니다.
6. **결과 검토 (GATE 3)** — 연구자가 [최신 결과](instructions-run.md#review)의 수치와 근거를 검토하고 공개할 때만 반영합니다.
7. **연구 결과** — 원래 요청에서 [웹 대시보드](instructions-run.md#web-results)를 열거나 [최종 보고서](instructions-run.md#download)를 내려받습니다.

## AI와 사람의 역할

**AI**는 검색어와 비교 방법을 제안하고 논문 근거와 해석을 정리합니다. **연구자**는 연구 질문과 비교 기준을 정하고, 분석 계획과 결과 공개를 각각 승인합니다.

GitHub에서 요청과 상담은 **Issue**, 변경안 검토는 **Pull Request(PR)** 화면에서 합니다. **Merge**는 검토한 내용을 최종 반영하는 버튼입니다. 상담만으로 분석을 승인할 수는 없습니다.

## 내 복사본에서 시작하기

GitHub 계정과 Copilot의 **Agents**, 자동 실행 작업(**Actions**)을 사용할 권한이 필요합니다. 병원 자료나 별도 영상 파일은 준비하지 마세요.

1. **원본에서는 Actions를 켜거나 실행하지 마세요.** **Use this template → Create a new repository**에서 개인 또는 조직의 Public·Private, 지원되는 조직의 Internal 중 선택합니다.
2. 내 복사본에서 [기본 권한](instructions-build.md#permissions)을 확인하고 **Actions → Setup check**를 실행합니다.
3. **Issues → New issue → 제공 데모 실습 (GATE 0)** 순서로 이동해 [Build 안내서](instructions-build.md#data)를 따릅니다.

Pages는 선택 사항입니다. **Settings → Pages → Source: GitHub Actions**에서 Public은 공개 게시, Private·Internal은 접근 제한 게시만 사용합니다. 지원되지 않거나 사용하지 않으면 추천함에서 직접 요청하고 결과 반영 후 원 Issue의 Artifact를 내려받으세요. **Internal은 기관 자료용 Private을 대신하지 않습니다.**

GATE 0은 Issue 작성자와 제출·수정한 사람의 현재 저장소 쓰기 권한을 각각 확인합니다. PR이 생기지 않으면 [점검 방법](instructions-build.md#data)을 확인하세요.

## 참고 문서

- [연구 조건 정하기](instructions-build.md#builder)와 [모델 선택하기](instructions-build.md#models)
- [연구 요청이 보류됐을 때 상담하기](instructions-run.md#cloud-agent)와 [Research Atlas 이용하기](instructions-run.md#research-atlas)
- [데이터 취급 기준](data/README.md)과 [안전 원칙](harness/safety-and-coding.md)

## 주의사항: AI 안전성 및 신뢰성

- **공개 실습은 제공 데모만 사용하세요.** `demo-postgres`는 NIH 공개 흉부 X선과 합성 운영 정보로 구성됩니다. 기관 자료는 사용 승인을 받고 Pages를 끈 별도 Private 저장소에서만 다룹니다.
- **환자 정보, 개별 데이터 행, 영상, 점수를 올리거나 AI에 보내지 마세요.** Issue, PR, Actions 로그와 결과 파일(Artifact)은 공개될 수 있습니다.
- **원문과 초록에서 확인한 사실을 AI 해석과 구분하세요.** 초록만 확인했다면 원문 전체에서 검증한 내용으로 인용하지 마세요.
- **논문 수치는 원문 표와, 실습 집계는 승인한 요약표와 대조하세요.** 각각의 대상, 단위와 분모를 확인하고 논문 성능과 실습 영상 비중을 직접 비교하지 마세요.
- **근거가 부족하거나 민감정보 노출이 의심되면 승인을 보류하세요.** 자동 검사 통과나 AI 검토는 사람의 승인을 대신하지 않습니다. 최신 분석에 대한 AI 의견이 없다면 미검토 상태입니다.
- **이 실습은 임상 진단이나 치료 결정을 위한 도구가 아닙니다.**
