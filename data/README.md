# 데이터 원천

파이프라인은 `data/data-source.json` (데이터 원천 설명서)에 적힌 대로만 데이터를 봅니다.
이 파일이 없으면 아무 단계도 시작하지 않습니다. **데모 데이터로 자동 대체하지 않습니다.**

## 처음 시작할 때: GATE 0 "데이터 연결" 이슈

Issues → New issue → **데이터 연결 (GATE 0)** 에서 "실제 데이터가 있나요?"에 답합니다.

| 답 | 다음에 일어나는 일 |
|---|---|
| 아니요, 데모로 시작 | 데모 설명서(`data/demo/data-source.json`)를 `data/data-source.json` 으로 넣는 PR이 자동으로 열립니다. 머지하면 선택이 기록됩니다. |
| 예, 내 데이터 연결 | 체크리스트를 모두 확인한 뒤, 아래 "내 데이터 준비"를 따라 설명서를 PR로 올립니다. |

## 내 데이터 준비

운영 DB에는 아무것도 추가하지 않습니다. 필요한 열만 정제한 파일을 기관이 승인한 저장소에 두고, 파이프라인은 그 파일을 봅니다.

1. **필요한 열만** 내보냅니다.
2. 식별 정보를 쓰임새에 따라 다르게 처리합니다.

   | 종류 | 예 | 처리 |
   |---|---|---|
   | 연결에 필요한 번호 | 등록번호, 검사번호 | **병원만 아는 키로 가명 번호로 바꿉니다.** 같은 사람은 항상 같은 가명이 됩니다. 여러 파일이면 같은 키를 씁니다. 설명서에서 역할은 `subject_key` 입니다. |
   | 필요 없는 직접 식별자 | 이름, 전화번호, 주소 | 삭제합니다. |
   | 간접 식별자 | 생년월일, 날짜 | 나이·나이 구간·기준일로부터 경과 일수로 바꿉니다. |

   가명 처리한 데이터도 법적으로는 개인정보로 다뤄질 수 있습니다. 보관과 처리는 기관 규정을 따르세요.
3. 저장 방식과 실행 위치를 선택합니다.

   | 방식 | 실행 위치와 준비 |
   |---|---|
   | 내부 파일 (`self-hosted-file`) | 내부 Linux self-hosted runner에서 실행합니다. CSV 원본을 runner의 레포 밖 경로에 두고, Settings → Variables의 `DATA_LOCAL_PATH`에 절대 경로를 넣습니다. `MEDICAL_DATA_RUNNER`에는 runner label 배열을 JSON으로 넣습니다. 예: `["self-hosted","linux","x64","medical-data"]`. Runner에 Python 3.12, `git`, `gh`, `jq`를 준비합니다. |
   | Azure Blob (`azure-blob`) | GitHub-hosted runner 또는 내부 runner에서 실행합니다. Blob은 실행 중 `RUNNER_TEMP`로만 내려받고 마지막에 정리합니다. Settings → Variables에 `DATA_STORAGE_ACCOUNT`, `DATA_STORAGE_CONTAINER`, `DATA_STORAGE_PATH`, `AZURE_CLIENT_ID`, `AZURE_TENANT_ID`, `AZURE_SUBSCRIPTION_ID`를 설정합니다. Azure federated credential에 GitHub OIDC를 등록하고 읽기 전용 권한을 부여합니다. 내부 runner에는 Azure CLI도 준비합니다. |

   **이 레포, PR, Actions artifact에 원본 CSV를 올리지 않습니다.** 내부 runner를 쓸 때는 기관이 승인한 네트워크, 계정과 디스크 정책으로 runner를 격리하세요. 실행이 강제 종료되면 작업 종료 cleanup이 실행되지 않을 수 있으므로 runner 차원의 임시 디스크 정리도 필요합니다.
   `MEDICAL_DATA_RUNNER`를 설정하면 setup-check는 데모 DB를 건너뜁니다. 데모 연결을 시험할 때는 변수를 비우고 GitHub-hosted runner에서 실행하세요.
4. `data/data-source.example.json` (Azure) 또는 `data/data-source.self-hosted.example.json` (내부 파일)을 참고해 `data/data-source.json` 을 작성합니다.
   - `location` 에는 값이 아니라 레포 변수의 **이름**만 적습니다. 실제 경로와 리소스 정보는 Settings → Variables 에 넣습니다.
   - Azure 인증은 OIDC를 사용하므로 비밀번호나 키를 파일에 적지 않습니다.
   - `sha256` 은 선택 항목입니다. 기본(`integrity` 생략 또는 `"record"`)은 실행한 CSV의 해시를 요약표와 분석 결과에 **기록만** 하고 실행은 계속합니다. 승인한 추출본 외에는 실행을 막아야 하면 `"integrity": "block"` 과 승인한 파일의 `sha256` 을 함께 적습니다.
   - `approval` 은 GATE 0 이슈 번호(`#번호`)입니다.
   - `record_unit` 에 기록(행) 1건이 무엇인지 적습니다. 예: "폐암 수술 1건", "흉부 X선 영상 1장". 영상 단위 분석인지 환자 단위 분석인지를 가르는 정보입니다.
   - 열마다 역할(`role`)과 임상적 의미(`description`)를 적습니다. 의미는 이후 단계 AI가 연구를 추천할 때 읽습니다.
   - 식별 의심 검사에 걸렸지만 식별 정보가 아닌 열은 `not_identifier_reason` 에 이유를 적습니다.
5. GATE 0 승인 뒤 설명서만 PR로 올리고, 사람이 확인한 뒤 머지합니다.

> 현재는 CSV 파일의 내부 runner 경로 확인과 Azure Blob 다운로드 연결까지 구현되어 있습니다. 합성 CSV 테스트만으로 확인했으며 실제 병원 데이터와 Azure 계정 연결은 검증하지 않았습니다. 실행 모델 업로드와 모델 환경 실행은 별도 구현 대상이며, 이 경로에서 아직 제공하지 않습니다.

## 열 역할

| role | 뜻 | 요약표에서 |
|---|---|---|
| `subject_key` | 가명 처리한 대상자 번호 | 대상자 수만 셈, 값은 숨김 |
| `identifier` | 식별 정보 | 숨김 |
| `label` | 정답 라벨 | 건수 |
| `subgroup` | 하위군 비교에 쓰는 열 | 건수 |
| `outcome` | 결과 변수 | 건수 |
| `free_text` | 판독문 같은 자유 텍스트 | 숨김 |
| `image` | 영상 | 숨김 |
| `date` | 날짜 | 숨김 |
| `other` | 그 밖의 열 | 건수 |

요약표(`analysis/_profile/data-profile.json`)를 만들 때의 규칙:

- 숫자 열은 `bins` (구간 경계)가 있을 때만 구간별 건수로 셉니다. 최솟값·최댓값은 내보내지 않습니다.
  구간 경계는 겹치지 않는 오름차순이고, `null`(열린 끝, 예: 80+)은 마지막에만 씁니다.
- 건수가 `min_cell_size` 미만인 칸은 `<k` 로 가립니다.
- 건수가 `min_cell_size` 미만인 **범주는 이름까지 숨기고** `기타 (n개 항목)` 으로 묶습니다.
  역할을 잘못 분류해도 사람 이름 같은 값이 요약표에 나가지 않게 하기 위해서입니다.
