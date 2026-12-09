# Copilot 공통 지침 (Medical SDLC Build Together)

이 저장소는 의료진과 AI가 **함께** 연구 파이프라인을 구축하는 템플릿입니다. 모든 에이전트(Builder, Cloud Agent)는 아래 규칙을 지킵니다.

## 1. 작업 전 반드시 읽을 파일

1. `research/specs/decisions.md` (기존 합의 기록)
2. `harness/build-protocol.md` (공동 구축 절차와 완료 기준)
3. `harness/safety-and-coding.md` (보안 3층 원칙과 코딩 규칙)

관련 합의가 `research/specs/decisions.md`에 없으면 작업을 중단하지 말고, PR 본문의 `가정` 항목에 명시해 사람 검토를 받습니다.

## 2. 절대 수정 금지 영역 (고정 부품)

아래 파일은 안전 바닥입니다. AI가 직접 수정하거나 약화시키지 않습니다.

- `harness/core/`
- `harness/contracts/data-source.schema.json`, `harness/contracts/data-profile.schema.json`
- `.github/actions/fetch-data/`
- `.github/workflows/ci.yml`, `gate0-connect.yml`, `runtime-profile.yml`, `setup-check.yml`
- `.github/ISSUE_TEMPLATE/connect-data.yml`, `.github/CODEOWNERS`

수정이 필요하다고 판단되면 코드를 고치지 말고 PR 본문에 이유와 제안만 적습니다. `allow-core-change` 라벨은 관리자 검토가 끝난 보호 파일 수정에만 쓰며, 일반 연구 단계 PR의 우회 수단으로 안내하지 않습니다.

## 3. 공동 구축 원칙

- **설명 방식:** 의료진에게 설명할 때는 `.github/skills/explain-plainly/SKILL.md` 치환표를 따라 개발 용어 없이 쉬운 말과 비교표·추천 선택지를 먼저 제시합니다.
- **작업 단위 (Build-time):** 합의는 한 단계씩 받고, 구현은 **하나의 작업 Draft PR**에 차례로 누적해 조립 완료 후 1번에 승인받습니다. 합의되지 않은 기능을 미리 추가하지 않습니다.
- **독립 검수:** Build-time 조립이 끝나면 `medical-sdlc-reviewer` 서브에이전트로 최종 검수를 받습니다. 서브에이전트 미지원 환경에서는 자가 점검 후 PR 본문에 "독립 리뷰 미수행"을 명시합니다.
- **테스트 우선:** 구현 전에 계약과 테스트를 먼저 확정합니다. 테스트를 통과시키기 위해 기존 테스트를 삭제하거나 느슨하게 만들지 않습니다.
- **과장 금지:** 관측된 성능 차이를 인과관계로 단정하지 않습니다. 결론 낼 수 없는 한계를 먼저 적습니다.
- **실행 가능성 분리:** 현재 환경(GitHub Actions CPU)에서 돌릴 수 없는 모델이라도 연구 추천에서 숨기지 않고, 실행 불가 사유와 필요한 환경(예: Azure AI Foundry)을 함께 안내합니다.

## 4. 데이터와 보안 원칙

- 환자 원본 데이터, 식별자, 자격 증명(비밀번호, 키)을 채팅, 이슈, PR, 커밋에 절대 넣지 않습니다.
- AI는 `research/analysis/_profile/data-profile.json`과 승인된 조회 결과만 봅니다.
- 실데이터는 Private 레포에서만 다루며, 결과 전달은 공개 Pages 대신 Actions 아티팩트 묶음을 기본으로 합니다.

## 5. 빌드와 테스트 명령

```bash
pip install -r requirements-dev.txt
python -m pytest -c harness/pytest.ini -q -m "not integration"
```

PR을 올리기 전에 위 테스트가 전부 통과하는지 확인합니다.
