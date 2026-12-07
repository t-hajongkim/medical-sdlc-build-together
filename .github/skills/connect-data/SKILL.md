---
name: connect-data
description: GATE 0 체크리스트, 데이터 가명화 원칙, data-source.json 작성과 STEP 01 요약표 확인을 안내한다.
---

# 데이터 연결과 요약 확인 (Connect Data)

## 언제 사용하나
- `data/data-source.json`이 아직 없을 때
- `research/analysis/_profile/data-profile.json` 요약표를 의료진과 함께 검토할 때

## 진행 순서
1. `data/data-source.json` 존재 여부를 먼저 확인한다. 없으면 데모로 가정하지 말고 **GATE 0 (`데이터 연결`) 이슈**를 열도록 안내한다.
2. 실제 데이터를 연결할 때는 아래 3가지 원칙만 분명히 확인한다.
   - 이름, 전화번호, 주소는 삭제
   - 등록번호 같은 연결용 키는 기관 내부 키로 가명화 (`role: subject_key`)
   - 생년월일과 날짜는 나이, 구간, 경과 일수로 일반화
3. 저장소 위치는 `Settings -> Variables`에 넣고, 설명서(`data/data-source.json`)에는 변수 이름만 적는다. 비밀번호나 키는 절대 적지 않는다.
4. `Profile: 우리 데이터 요약` PR이 열리면 아래 4가지를 의료진과 함께 확인한 뒤 머지한다.
   - `record_unit` (기록 1건의 단위)
   - `label`과 `outcome` 열의 임상적 의미
   - `subgroup` (비교에 쓸 열) 누락 여부
   - 숨겨야 할 식별 정보가 분포에 나오지 않았는지
5. 머지가 끝나면 `build-research`로 넘긴다.
