# 선택 실습: 합성 촬영 기록으로 PostgreSQL 만들기

**처음 연구 흐름을 체험한다면 이 절차를 건너뛰세요.** [GATE 0](../../instructions-build.md#4-데이터-고르기-gate-0)에서 제공된 데모 DB를 고르면 됩니다.

이 예제는 병원 담당자가 데이터를 준비하는 과정을 가상 인물 6명의 촬영 기록 12건으로 보여 줍니다. 기본은 정형 데이터만 사용하며, 선택 실습에서는 도형 PNG를 메모리에서 만듭니다. 실제 환자 자료, 외부 파일, 병원 DB 주소를 입력받지 않습니다.

## 어떤 값이 사라지나요?

첫 가상 인물의 두 촬영 기록을 예로 들었습니다. 아래 가명은 설명용입니다.

| 정제 전 (합성) | 정제 후 | 이유 |
|---|---|---|
| 가상인물0, 가상전화0, 가상주소0, 가상메모0 | 열 자체를 삭제 | 직접 식별 정보와 자유 메모를 전달하지 않습니다. |
| 두 기록 모두 `SYN-MRN-0` | 두 기록 모두 같은 가명 `patient_key` | 한 사람의 촬영을 묶습니다. 실행마다 새 임의 키로 HMAC-SHA256을 계산하고 키는 저장하지 않습니다. |
| 생일 1984-06-01, 촬영일 2024-05-01 / 2024-06-01 | `age` 39 / 40 | 촬영 당시 만 나이만 남깁니다. |
| F, AP / PA, No Finding | `sex`, `view_position`, `findings_label` | 비교에 필요한 범주만 남깁니다. 소견은 가상 값이지 임상 정답이 아닙니다. |

실제 병원에서는 [기존 DB에서 필요한 열을 정제하는 절차](../README.md#병원에-기존-db가-있다면)를 따르세요. 이 예제는 실제 자료의 가명 처리 도구가 아닙니다.

## 내 컴퓨터에서 실행하기

Python 3.12와 로컬 Docker 엔진(Linux 컨테이너)이 필요합니다. 원격 Docker 환경은 사용하지 마세요. 저장소 최상위 폴더에서 실행합니다.

```console
python -m pip install -r requirements.txt
docker version
python -m data.container-example.run
```

`docker version`에 Server가 없으면 Docker Desktop이나 로컬 엔진을 시작하세요. 첫 실행 때 `postgres:16` 이미지가 없으면 내려받습니다.

1. `run.py`가 메모리에서 합성 기록을 만들고 다섯 열만 남깁니다. 이미지를 빌드하지 않아 원본이 빌드 컨텍스트나 이미지에 들어가지 않습니다.
2. `127.0.0.1`의 임의 포트에 일회용 `medical` DB를 띄웁니다. `init.sql`로 만든 `training.images`에 정제한 행만 넣습니다. 관리자와 조회 계정의 비밀번호는 실행마다 새로 만듭니다.
3. 관리자 연결을 닫고 기존 `PostgresSource`로 다시 접속합니다. `llm_reader`는 `llm.hospital` 뷰만 읽습니다. 기존 `run_checks`에서 문제가 나오면 요약하지 않습니다. 통과하면 `profile` 결과만 화면에 출력합니다.
4. 정상 종료하거나 검사에 실패하면 이번 컨테이너를 멈추고 자동 삭제합니다. 강제 종료했다면 `docker ps`로 이번 실행의 컨테이너 ID를 확인해 `docker stop <ID>`로 정리하세요.

**결과 확인:** `source`는 `local-synthetic:llm.hospital`, `n_records`는 12, `n_subjects`는 6입니다. AP와 PA는 각각 6건입니다. 가명 값은 보이지 않지만 소견별 건수는 `No Finding` 6건, `Effusion` 5건, `Nodule` 1건까지 그대로 나옵니다.

## 영상까지 준비하기 (선택)

```console
python -m pip install -r requirements-dev.txt
python -m data.container-example.run --with-images
```

```mermaid
flowchart LR
    A[합성 촬영 기록 12건] --> B[가명 처리와 열 선택]
    A --> C[흑백 또는 RGBA 도형 PNG]
    C --> D[검정 배경 합성 및 흑백 변환]
    D --> E[메타데이터 없이 PNG 재저장]
    B --> F[일회용 PostgreSQL]
    E --> F
    F --> G[읽기 전용 뷰에서 영상 대조]
    G --> H[집계만 출력]
```

각 기록의 다섯 열에 `image_data`가 추가됩니다. 정제한 12장 모두가 DB에서 동일하게 읽혀야 요약이 나옵니다. `image_data`의 `missing_rate`는 0, `withheld`는 `image`입니다. 영상 자체는 요약표에 포함하지 않습니다.

| 입력 | 처리 결과 |
|---|---|
| 더미 텍스트가 든 PNG | 메타데이터 없이 픽셀만 새 PNG로 저장 |
| 흑백 또는 RGBA | 원래 크기의 8비트 흑백. 투명한 부분은 검정 배경과 합성 |
| 손상된 파일이나 지원하지 않는 형식 | 처리 중단 |

**한계:** 픽셀에 직접 새겨진 이름이나 번호는 지워지지 않습니다. DICOM 비식별 처리, 의료영상 판독 또는 모델 추론 실습이 아닙니다.

별도 제공 DB에서 `DEMO_DB=1`로 `harness/tests/test_demo_integration.py`를 실행하면 `llm.hospital`의 전체 272장에도 같은 변환을 적용합니다. 네 장씩 읽어 메모리에서만 검사하고 원본을 수정하거나 내보내지 않습니다.

## 기존 자동 실행과의 경계

제공 DB의 열 정의 중 기본 다섯 개, 영상 포함 시 여섯 개를 재사용합니다. 전체 데모와 열 수가 다르므로 공식 설명서를 그대로 적용하지 않습니다. 로컬 실행은 `data/data-source.json`이나 공식 요약표를 쓰지 않으며 GATE 0을 대신하지 않습니다.

자동 실행의 `demo-postgres`는 실제 GHCR 이미지 주소와 고정된 `@sha256:` digest가 필요합니다. 로컬 태그, 임의 해시, 제공 DB의 digest로 대체할 수 없습니다. 여기서는 이미지를 게시하지 않습니다.

개발자는 `requirements-dev.txt` 설치 후 `python -m pytest -c harness/pytest.ini -q harness/tests/test_container_example.py`로 정제와 요약을 확인할 수 있습니다. Docker까지 확인하려면 같은 명령을 실행하기 전에 PowerShell에서 `$env:SYNTHETIC_DOCKER='1'`을 설정하세요. 기본 데모 테스트용 `DEMO_DB`는 필요 없습니다.
