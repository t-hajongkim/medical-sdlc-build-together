# 실습 안내

이 문서는 템플릿을 복사한 뒤, 의료진과 AI가 함께 우리 과 연구 파이프라인을 처음부터 채워 가는 순서를 정리한 안내서입니다. 코드를 직접 쓰지 않아도 됩니다. 버튼을 누르고, 요약표를 읽고, PR에서 승인하면 됩니다.

---

## 미리 알아두실 것

- **실제 환자 데이터는 반드시 Private 저장소에서만 연결합니다.** 이 공개 템플릿에는 환자 정보가 전혀 들어 있지 않습니다.
- **데모 데이터로 먼저 체험할 수 있습니다.** 별도 데이터 없이도 흉부 X선 272장, 환자 153명의 합성 데모 데이터로 전체 흐름을 돌려볼 수 있습니다.
- **AI는 환자 원본 행이나 비밀번호를 볼 수 없습니다.** STEP 00과 STEP 01은 AI 없이 고정 Python 코드가 실행되어, 5명 미만 소규모 칸을 `<5`와 "기타"로 가린 요약표만 만들어 줍니다.
- **머지가 곧 의사의 승인입니다.** 에이전트는 PR을 열기만 하고 스스로 머지하지 않습니다.

---

## 1. 준비 (약 5분)

### 1-1. 내 Private 저장소 만들기

1. 이 저장소 상단의 초록색 **Use this template** -> **Create a new repository**를 누릅니다.
2. 저장소 이름을 적고, 공개 범위를 반드시 **Private**로 선택합니다.
3. **Create repository**를 누릅니다.

### 1-2. Actions PR 권한 켜기

데이터 선택 PR과 요약표 PR을 자동으로 열려면 아래 설정이 필요합니다.

1. 복사한 내 저장소에서 **Settings** -> **Actions** -> **General**로 들어갑니다.
2. 맨 아래 **Workflow permissions**에서 **Allow GitHub Actions to create and approve pull requests**를 체크하고 저장합니다.

### 1-3. 환경 점검 실행

1. 상단 **Actions** 탭 -> 왼쪽 목록에서 **Setup check** 선택 -> **Run workflow**를 누릅니다.
2. 완료된 실행 화면의 요약표에서 데모 연결이 정상인지 확인합니다.

---

## 2. 데이터 연결과 요약표 확인 (GATE 0, STEP 00과 01)

데이터를 선택하기 전에는 어떤 단계도 자동으로 시작되지 않습니다. 데모 데이터로 몰래 대체하지도 않습니다.

### 2-1. 데이터 연결 이슈 열기 (GATE 0)

1. 상단 **Issues** -> **New issue** -> **데이터 연결 (GATE 0)**을 선택합니다.
2. **"실제 데이터가 있나요?"** 항목에서 하나를 고릅니다.
   - **데모로 시작:** 체크리스트를 건너뛰고 바로 이슈를 등록합니다.
   - **내 데이터 연결:** 아래 6개 확인 항목을 직접 읽고 모두 체크해야 진행됩니다.
3. 이슈를 등록합니다.

### 2-2. 요약표 PR 검토와 머지 (STEP 01)

- 데모를 고르면 `data/data-source.json`을 추가하는 PR이 자동으로 열립니다. 이 PR을 머지하면 STEP 01 요약 작업이 자동으로 실행됩니다.
- 잠시 뒤 **`Profile: 우리 데이터 요약`** PR이 열립니다. PR 본문의 표에서 아래 4가지를 확인한 뒤 머지합니다.
  - 기록 1건의 단위가 맞는지 (영상 1장, 환자 1명, 수술 1건 등)
  - 정답 라벨과 결과 열의 임상적 의미가 맞는지
  - 비교에 쓸 하위군 열이 빠지지 않았는지
  - 숨겨야 할 식별 정보가 분포에 나와 있지 않은지

이때 머지된 `research/analysis/_profile/data-profile.json`이 이후 단계 AI가 보는 데이터의 전부입니다.

---

## 3. AI와 함께 연구 단계 채우기 (STEP 02부터 06까지)

데이터 요약이 끝나면 우리 과에 맞는 연구 단계를 한 번에 하나씩 만듭니다.

1. Copilot에서 **`medical-sdlc-builder`** 에이전트를 엽니다.
2. 첫 메시지로 **`medical sdlc 같이 만들자`**라고 입력합니다.
3. Builder가 현재 완료된 단계를 확인하고, 지금 만들 단계의 선택지를 쉬운 말로 묻습니다.
4. 방향이 합의되면 Builder가 아래 두 가지를 준비해 줍니다.
   - `research/specs/decisions.md`에 남길 합의 기록
   - **단계 구축 요청 (`build-step.yml`)** 이슈 초안
5. 이슈를 등록하고 **Copilot(Cloud Agent)**에 할당합니다.
6. Cloud Agent가 테스트와 코드를 작성해 PR을 올리면 아래 순서로 마무리합니다.
   - PR 화면에서 **Approve and run workflows**를 눌러 CI 테스트를 실행합니다.
   - PR 본문의 쉬운 요약과 테스트 통과 여부를 확인하고 **Merge**합니다.
   - 머지가 끝나면 Builder에게 다음 단계로 넘어가자고 말합니다.

---

## 4. 내 데이터(CSV, JSON) 설명서 초안 자동으로 뽑기 (선택)

직접 내보낸 가명화 파일(CSV, TSV, JSON, JSONL)이 있다면 열 이름과 타입, 해시를 손으로 적지 않고 초안을 자동으로 만들 수 있습니다. 이 과정은 원본 값을 파일에 남기지 않습니다.

```bash
pip install -r requirements.txt
python -m harness.core draft-spec my_clean_data.csv --out data/data-source.json --record-unit "수술 1건" --approval "#1"
```

1. 이름, 전화번호, 주소는 미리 삭제하고 등록번호는 기관 내부 키로 가명화합니다.
2. 위 명령으로 생성된 `data/data-source.json`에서 `subject_key`, `label`, `outcome`, `description`만 확인하고 보완합니다.
3. 저장소 위치는 `Settings -> Variables`에 넣고, 설명서에는 변수 이름만 적은 뒤 PR로 올립니다.

자세한 데이터 가명화 기준은 `data/README.md`, 협업과 보안 규칙은 `harness/build-protocol.md`와 `harness/safety-and-coding.md`에 정리되어 있습니다.
