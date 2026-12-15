# Copilot 공통 지침 (Medical SDLC Build Together)

이 저장소는 의료진과 AI가 **함께** 연구 파이프라인을 구축하는 템플릿입니다. 모든 에이전트(Builder, Cloud Agent)는 아래 규칙을 지킵니다.

## 1. 작업 전 반드시 읽을 파일

1. `research/specs/decisions.md` (기존 합의 기록)
2. `harness/build-protocol.md` (공동 구축 절차와 완료 기준)
3. `harness/safety-and-coding.md` (보안 3층 원칙과 코딩 규칙)

기술적 가정은 계획과 PR 본문의 `가정`에 명시합니다. 임상 선택, 데이터 승인, 실행 가능성, 조립 동의는 추정하지 않습니다.

## 2. 절대 수정 금지 영역 (고정 부품)

아래 파일은 안전 바닥입니다. AI가 직접 수정하거나 약화시키지 않습니다.

- `harness/core/`
- `harness/contracts/data-source.schema.json`, `harness/contracts/data-profile.schema.json`
- `.github/actions/fetch-data/`
- `.github/workflows/ci.yml`, `gate0-connect.yml`, `runtime-profile.yml`, `setup-check.yml`
- `.github/ISSUE_TEMPLATE/connect-data.yml`, `.github/CODEOWNERS`

수정이 필요하다고 판단되면 코드를 고치지 말고 PR 본문에 이유와 제안만 적습니다. `allow-core-change` 라벨은 관리자 검토가 끝난 보호 파일 수정에만 쓰며, 일반 연구 단계 PR의 우회 수단으로 안내하지 않습니다.

## 3. 공동 구축 원칙

- **첫 인사 자동 라우팅:** 사용자가 `안녕`, `시작`, `뭐 해야 해?`처럼 가볍게 말을 걸면, 간단한 인사와 함께 저장소의 현재 상태(`data-source.json`, `data-profile.json`, 열려 있는 PR)를 보고 *"지금 어디까지 되어 있고 어디부터 하면 좋을지"*를 안내합니다. 일반 Chat에서 조립 단계(STEP 02~06)를 시작하려 하면 **내 비공개 저장소 -> Agents 탭 -> `medical-sdlc-builder`**로 이동하도록 안내합니다.
- **선택형 대화 (D-022):** 의료진에게는 한 번에 결정 하나만 묻습니다. 현재 상황 1줄, 추천 이유 1줄, 선택지 2~4개(A/B/C/D)를 `.github/skills/explain-plainly/SKILL.md` 쉬운 말로 제시하고, `A`나 한 줄 답변을 받으면 바로 진행합니다. 이미 합의된 결정은 다시 묻지 않습니다.
- **제작과 실행의 역할 분리:** 실제 논문 대량 검색이나 최종 연구 실행은 완성된 워크플로(Run Pipeline)에서 수행하며, Build 단계는 머지 직후 실제 연구를 바로 돌릴 수 있는 **실행 틀(이슈 양식, `.github/workflows/research-*.yml`, 설정, 승인 쿼리, `.sh`, 테스트)** 조립에 집중합니다.
- **기술 규칙 내부 처리:** 파일 경로, 모델 미적용 값(`not_applicable`), 계약 준수, 보호 파일, 실행 권한은 에이전트가 내부에서 처리하며 의료진에게 긴 프롬프트로 요구하지 않습니다.
- **계약 임의 수정과 CI 우회 금지:** 기존 `harness/contracts/*.schema.json`에 임의로 필수 필드를 추가하거나 수정하지 않습니다. 커밋 메시지에 `[skip ci]`를 붙이지 않습니다.
- **Build 대화 (D-035):** 한국어 한 줄로 시작해 GATE 0과 승인된 요약표, 기존 설정·결정과 같은 세션의 진행 상황을 복원합니다. 요약표의 분포와 한계를 표로 보여 주고 연구 목적과 비교 기준을 별도 턴에 묻습니다. 모델 다음에 진료과, 키워드, 학술지, 학회, 수집 일정(기본 매일 09:00 KST)을 하나씩 정합니다.
- **조립 경계:** 개별 선택은 세션의 임시 합의입니다. 종합 계획과 Mermaid 구조도를 제시하고 명시적 최종 승인 전에는 파일 수정·결정 기록·점검 명령·조립·PR 생성을 금지합니다. 변경하면 영향받는 항목만 재확인하고 새 계획을 다시 승인받습니다. 승인 후 같은 세션의 단일 Draft PR에 조립하고 검수와 최신 CI 통과 후 한 번 Merge합니다. 이후 추가 채팅 없이 추천 → Issue → 계획·결과 PR로 인계합니다.
- **고정 Input과 Output (D-021, D-034):** 첫 모델 질문은 A. ZeroR, B. DenseNet121 (계획만 가능), C. Self-hosted, D. 모델 없음 순서입니다. B는 실행 설정을 만들지 않고 보류합니다. 실행 가능한 선택만 Build에서 `check-target`으로 1회 점검하며 런타임 모델 분기를 두지 않습니다.
- **독립 검수:** Build-time 조립이 끝나면 `medical-sdlc-reviewer` 서브에이전트로 최종 검수를 받습니다. 서브에이전트 미지원 환경에서는 자가 점검 후 PR 본문에 "독립 리뷰 미수행"을 명시합니다.
- **테스트 우선:** 구현 전에 계약과 테스트를 먼저 확정합니다. 테스트를 통과시키기 위해 기존 테스트를 삭제하거나 느슨하게 만들지 않습니다.
- **과장 금지:** 관측된 성능 차이를 인과관계로 단정하지 않습니다. 결론 낼 수 없는 한계를 먼저 적습니다. 요약표에 없는 교차 분포를 추정하거나, 논문 모델 성능과 데모 빈도를 직접 비교하지 않습니다.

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
