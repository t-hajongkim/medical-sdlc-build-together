# Medical SDLC Build Together

의료진과 AI가 함께 우리 과에 맞는 연구 파이프라인(Medical SDLC)을 한 단계씩 만들어 쓰는 템플릿입니다.

완성된 특정 과 파이프라인을 그대로 복사해 쓰는 대신, **안전한 바닥과 제작 규칙(Skeleton + Harness)**만 미리 깔아 두고 **STEP 02 이후의 연구 내용(학술지, SQL, 모델, 평가지표)**은 ELI5 대화와 합의를 거쳐 함께 채웁니다.

## 3계층 구조

| 계층 | 포함 내용 | 누가 만드나 |
|---|---|---|
| **Layer 1 (Skeleton)** | 폴더 구조, 입출력 계약(`contracts/`), 합의 기록(`specs/decisions.md`), 산출물 자리(`analysis/`, `recommended/`) | 템플릿에 포함 |
| **Layer 2a (기본 하네스)** | 고정 안전 코드(`core/`), `fetch-data`, GATE 0, `setup-check`, STEP 00과 01 실행, CI, pytest | 템플릿에 포함 (AI 수정 금지) |
| **Layer 2b (방법 하네스)** | 공통 지침, Builder Agent, 6개 Skills, 개발 이슈 양식, 규칙 문서(`harness/`), Few-shot 예시(`examples/`) | 템플릿에 포함 |
| **Layer 3 (연구별 내용)** | 진료과별 학술지와 추천 기준, 승인 쿼리, 모델 어댑터, 평가지표와 리포트 | 의료진과 AI가 함께 구축 |

## 시작 순서

1. **Private 레포로 복사:** 이 Public 템플릿에서 **Private** 저장소를 만듭니다. 실데이터는 절대 Public 레포에 연결하지 않습니다.
2. **Actions 권한 켜기:** `Settings -> Actions -> General -> Allow GitHub Actions to create and approve pull requests`를 체크합니다.
3. **환경 점검:** `Actions -> Setup check -> Run workflow`를 실행해 데모 연결과 레포 정책을 확인합니다.
4. **데이터 선택 (GATE 0):** `Issues -> New issue -> 데이터 연결 (GATE 0)`에서 데모 또는 가명화한 내 데이터를 선택합니다.
5. **데이터 요약 확인 (STEP 01):** 자동으로 열린 `Profile: 우리 데이터 요약` PR에서 기록 단위와 열 역할을 확인하고 머지합니다.
6. **함께 만들기 시작:** Copilot에서 `medical-sdlc-builder` 에이전트를 열고 **"medical sdlc 같이 만들자"**라고 시작합니다.

## 전체 파이프라인

```
GATE 0 (데이터 선택과 보안 체크)
  -> STEP 00 (데이터 원천 연결과 사전 점검, 코드 실행)
  -> STEP 01 (요약표 생성, 코드 실행) -> 사람 검토
  -> STEP 02 (연구 선제시) -> GATE 1 (연구 선택과 질문)
  -> STEP 04a (연구 설계) -> GATE 2 (계획 PR 승인)
  -> STEP 04b (사전 분석과 모델 실행 요청) -> STEP 04c (독립 검증) -> GATE 3
  -> STEP 05 (모델 실행: Actions CPU 기본, GPU 필요 시 Foundry 안내)
  -> STEP 06 (평가와 아티팩트 결과 묶음)
```

자세한 협업 절차는 `harness/build-protocol.md`, 보안과 코딩 규칙은 `harness/safety-and-coding.md`를 참고하세요.
