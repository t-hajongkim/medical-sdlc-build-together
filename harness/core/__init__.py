"""고정 부품. AI(Builder, Cloud Agent, 런타임 에이전트)가 만들거나 고치지 않는다.

바꿔야 할 이유가 있으면 PR 본문에 제안만 하고 사람이 리뷰한다.

파일 구성 (한 가지 일 = 파일 하나):
  spec.py       데이터 원천 설명서 읽기 · 규격/의미 검사 · 파일에서 초안 자동 추론
  sources.py    데이터 원천 연결 (CSV, 데모 Postgres)
  checks.py     열 구성 · 해시 · 식별 의심 열 검사
  gates.py      실행해도 되는지 판단 (GATE 0, 사전 점검, setup-check 요약)
  profile.py    요약표와 의사용 표
  query.py      STEP 04a 승인 쿼리 실행과 소규모 칸 숨김
  capability.py STEP 05 실행 가능성 판단 (Actions CPU vs Azure AI Foundry)
  bundle.py     STEP 06 Private 아티팩트 리포트 묶음 생성
  __main__.py   명령줄 (python -m harness.core <명령>)
"""
