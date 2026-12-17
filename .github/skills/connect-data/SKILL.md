---
name: connect-data
description: GATE 0 체크리스트, 데이터 가명화 원칙, data-source.json 작성과 STEP 01 요약표 확인을 안내한다.
---

# 데이터 연결과 요약 확인 (Connect Data)

## 언제 사용하나
- `data/data-source.json`이 아직 없을 때
- `research/analysis/_profile/data-profile.json` 요약표를 의료진과 함께 검토할 때

## 진행 순서
1. 원본의 Actions는 켜지 않는다. 개인·조직 Public/Private과 조직 Internal에서 `Setup check`와 별도로 `visibility`를 확인한다. `has_pages=false`면 Artifact로 진행한다. Pages를 쓰면 GitHub Actions 방식으로 Public은 공개, Private·Internal은 접근 제한이어야 한다. `/pages` 404만으로 판단하지 않는다. 상태가 불명확하거나 다른 방식이면 설정 변경 없이 보류한다. 연결이 없으면 데모로 가정하지 않는다. **Issues → New issue → 제공 데모 실습 (GATE 0)** 양식에서 직접 선택하고 제목의 `Connect data`를 유지한다. 작성자와 제출·수정자 모두 실제 저장소 쓰기 권한이 필요하다. Internal은 제공 데모만 허용한다. 승인된 실제 자료는 별도 Private 저장소에서 기존 **데이터 연결 (GATE 0)** 양식을 사용한다.
   양식을 안내할 때는 **제공 데모 실습**과 **기관 승인 자료 연결**로 먼저 구분하고 화면의 실제 양식 이름을 함께 적는다. Private은 저장소 공개 범위이지 양식 이름이나 자료 승인 표시가 아니다. Public은 제공 `demo-postgres`(NIH 공개 X선과 합성 운영 정보)만 허용한다. 설명서를 제공본과 대조한다. 외부 자료와 출처 미확인 자료, 일반 실데이터는 별도 Private 저장소에서 출처, 기관 승인과 Pages 꺼짐 확인 전에는 연결하지 않는다.
2. **데이터·문헌 소스 조합 확인 (D-021):**
   - **기본 해피 패스(추천):** 미리 준비된 데모 DB(`demo-postgres`)로 바로 시작한다.
   - **기존 병원 DB:** 여러 표는 기관 안에서 연결하고 정제한 CSV만 내부 실행기로 전달한다(`data/README.md`). 원본이나 계정 대신 열 정의만 논의한다. DB 직접 연결을 약속하거나 Azure Blob을 기본으로 제안하지 않는다. 참고 웹사이트·학술지는 문헌 출처로 따로 정한다.
   - **DB 준비 선택 실습:** `data/container-example/README.md`에서 합성 자료만 사용한다. 로컬 결과로 공식 요약표를 대체하거나 로컬 이미지를 공용 데모로 등록하지 않는다.
3. 실제 데이터를 연결할 때는 아래 3가지 원칙만 분명히 확인한다.
   - 이름, 전화번호, 주소는 삭제
   - 등록번호 같은 연결용 키는 기관 내부 키로 가명화 (`role: subject_key`)
   - 생년월일과 날짜는 나이, 구간, 경과 일수로 일반화
4. 데모는 `Data: 데모 데이터로 시작` PR을 검토하고 반영한다. 실제 데이터는 원 Issue의 안내를 따라 담당자가 설명서(`data/data-source.json`) PR을 별도로 준비한다. 위치는 `Settings → Secrets and variables → Actions → Variables`에 넣고 설명서에 비밀번호나 키를 적지 않는다. 반영 후 `Actions → Runtime profile`을 기다린다.
5. `Profile: 우리 데이터 요약` PR이 열리면 아래 네 가지를 검토하고 사람이 직접 반영하도록 안내한다. 승인했다는 답을 받으면 데이터 선택과 요약표 PR의 실제 반영 여부를 각각 조회한다. 이미 반영한 사항은 다시 묻지 않는다. 미반영이면 해당 링크와 필요한 행동 하나만 안내한다.
   - `record_unit` (기록 1건의 단위)
   - `label`과 `outcome` 열의 임상적 의미
   - 선택한 기준으로 영상을 나눌 수 있는지와 누락 건수(예: 촬영 방향별 영상 수)
   - 숨겨야 할 식별 정보가 분포에 나오지 않았는지
6. 현재 `main`에서 해당 원천과 최신 요약표를 대조한다. 저장소 이름을 앞에 붙이지 않고 루트 상대 경로로 읽는다. 최초 구축 전 설정 부재와 요약표 누락이나 읽기 실패를 구별한다. 후자는 원인을 알리고 중단한다. 승인된 표의 `record_unit`, `n_records`, `n_subjects`를 구별한다. 예를 들어 153명, 272장이라면 영상 한 장이 기록 한 건이며 한 사람을 여러 번 촬영할 수 있다고 설명한다. `distribution` 건수와 `missing_rate`는 표로 보여 주고 `withheld`는 복원하지 않는다. 가능한 비교와 한계를 설명하고 `define-requirements`로 넘긴다. 이 단계에서 Build 파일을 쓰지 않는다.
