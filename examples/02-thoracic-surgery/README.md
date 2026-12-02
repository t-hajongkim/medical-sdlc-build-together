# 예시 02: 흉부외과 (폐절제술 후 합병증 위험 요인 비교)

영상 데이터가 아닌 **임상 테이블(CSV) 데이터**에 이 템플릿을 적용할 때의 Few-shot 모범 답안입니다.

## 1. 데이터 요약 (STEP 01)
- 기록 단위(`record_unit`): 폐절제술 수술 1건
- 주요 열 예시:
  - `patient_pseudo_id` (`subject_key`, 병원 비밀 키로 가명화)
  - `age_group` (`subgroup`, 10세 구간)
  - `approach` (`subgroup`, VATS vs 개흉술)
  - `postop_complication_30d` (`outcome`, 수술 후 30일 이내 합병증 여부)
  - `op_note` (`free_text`, 요약표에서 완전 숨김)

## 2. 좋은 임상 질문 (GATE 1)
> "우리 과 폐절제술 코호트에서 접근법(VATS vs 개흉술)과 연령대별로 30일 이내 합병증 발생률에 차이가 있으며, 기존 위험 예측 모델이 우리 데이터에서도 보정(Calibration)을 유지하는가?"

## 3. 검색 학술지와 평가지표 (STEP 02, STEP 06)
- 학술지 매체: *Journal of Thoracic and Cardiovascular Surgery (JTCS)*, *Annals of Thoracic Surgery*, *European Journal of Cardio-Thoracic Surgery*
- 평가지표: 합병증 발생률, AUROC, Calibration, 하위군별 표본 수(`n < min_cell_size`는 숨김)

## 4. 결론 낼 수 없는 것 먼저 명시 (STEP 04a)
- 수술 접근법 선택에는 종양 크기와 기저질환 등 교란변수가 작용하므로, 단순 합병증률 차이를 **수술법 우열의 인과적 증거로 해석하지 않는다.**
- 소규모 하위군(`n < 5`)은 개인 식별 방지를 위해 `<5`와 "기타"로 묶어 보고한다.
