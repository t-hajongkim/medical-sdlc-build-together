# Medical SDLC Build Together 실습 안내 (목차)

처음이면 [내 저장소 만들기](instructions-build.md#1-내-저장소-만들기), 이미 구축했다면 [논문 추천함](instructions-run.md#2-자유-논문-추천-받기-research-collect)부터 시작하세요. 원본의 Actions와 복사본의 Pages는 꺼 두세요. 개인 Public 복사본에서 제공 DB `demo-postgres`(NIH 공개 흉부 X선과 합성 운영 정보)로 실습하는 것이 기본입니다. Enterprise는 필요 없으며 Private 복사본도 가능합니다. 기관 자료를 포함한 일반 실데이터, 외부 자료와 출처 미확인 자료는 Public에서 금지합니다. 별도 Private 저장소에서 출처와 사용 승인을 확인하고 Pages를 꺼 두세요.

| 순서 | 문서 | 하는 일 |
|---|---|---|
| **Part 1 (최초 준비)** | [설정과 데이터 선택](instructions-build.md) | 환경을 점검하고 데모를 선택합니다. 데이터 선택 PR과 요약표 PR을 순서대로 검토하고 각각 반영합니다. |
| **Part 1 (구축)** | [Builder와 대화하기](instructions-build.md#6-agents-채팅으로-우리-과-파이프라인-틀-조립하기) | `우리 과에 맞는 연구 환경을 만들어줘`로 시작합니다. 분야, 목적과 비교 조합, 모델과 실행 환경을 고르고 출처·일정을 포함한 계획을 별도로 승인합니다. 검사와 검수 뒤 구축 PR을 한 번 반영합니다. |
| **Part 2 (논문마다)** | [추천과 연구 요청](instructions-run.md) | 논문 추천함에서 한 편을 골라 Issue를 제출합니다. 임상 질문은 선택 사항입니다. 사전 조사 통과 후 공개 논문 해설과 계획 PR을 확인합니다. |
| **Part 2 (승인과 결과)** | [계획 검토](instructions-run.md#4-연구-계획-확인하고-승인하기-gate-2) | 사람이 계획을 반영하면 본 분석이 시작됩니다. 결과 PR에서 최신 해설과 수치를 검토하고 반영한 뒤 [최종 결과](instructions-run.md#6-오프라인-대시보드-확인하기)를 내려받으세요. |
| **연구 현황** | [Research atlas](instructions-run.md#research-atlas) | Private 데모 전용 접근 제한 화면에서 추천과 진행 상황을 확인합니다. 결과 파일에는 반영된 연구 한 건의 최종 결과만 담습니다. |

멈춘 것 같다면 [구축 중 대기 화면](instructions-build.md#8-build-단계에서-막혔을-때) 또는 [연구 요청 후 실패와 재시도](instructions-run.md#7-run-단계에서-막혔을-때와-마지막-확인표)를 확인하세요.

![Medical SDLC Build Together 실습 전체 순서](site/walkthrough-flow.svg)

[전체 소개로 돌아가기](README.md)
