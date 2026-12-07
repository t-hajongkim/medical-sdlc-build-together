"""요약표 (core/profile.py): 세기만 하고, 숨길 것은 처음부터 내보내지 않는다."""
import json

from harness.core.checks import run_checks
from harness.core.profile import profile, same_content, summary_markdown
from harness.core.sources import CsvSource


def _col(prof, name):
    return next(c for c in prof["columns"] if c["name"] == name)


def test_counts_records_and_subjects(tiny_source, tiny_spec):
    prof = profile(tiny_source, tiny_spec)
    assert prof["n_records"] == 8
    assert prof["n_subjects"] == 7  # S07 이 두 번 나온다
    assert prof["record_unit"] == "수술 1건 (테스트용 합성)"


def test_small_categories_are_grouped_without_names(tiny_source, tiny_spec):
    prof = profile(tiny_source, tiny_spec)
    assert _col(prof, "surgery_type")["distribution"] == {"lobectomy": 5, "segmentectomy": 2, "기타 (1개 항목)": "<2"}
    assert _col(prof, "complication")["distribution"] == {"none": 5, "air_leak": 2, "기타 (1개 항목)": "<2"}
    text = json.dumps(prof, ensure_ascii=False)
    assert "pneumonectomy" not in text and "pneumonia" not in text


def test_misclassified_name_column_does_not_leak_rare_names(tmp_path):
    """리뷰에서 재현된 문제: 식별 열을 other 로 잘못 두면 이름이 범주 값으로 나갔다."""
    path = tmp_path / "x.csv"
    path.write_text("subject_id,doctor\nS1,김철수\nS2,김철수\nS3,이영희\n", encoding="utf-8")
    spec = {"type": "azure-blob", "format": "csv", "record_unit": "테스트 1건", "min_cell_size": 3, "approval": "#1",
            "location": {"account_var": "A", "container_var": "B", "path_var": "C"},
            "columns": [{"name": "subject_id", "type": "string", "role": "subject_key"},
                        {"name": "doctor", "type": "string", "role": "other"}]}
    source = CsvSource(path)
    assert run_checks(source, spec) == []  # 식별 의심 검사로는 못 잡는 경우다
    text = json.dumps(profile(source, spec), ensure_ascii=False)
    assert "김철수" not in text and "이영희" not in text


def test_free_text_never_exported(tiny_source, tiny_spec):
    prof = profile(tiny_source, tiny_spec)
    assert _col(prof, "op_note")["withheld"] == "free_text"
    assert "distribution" not in _col(prof, "op_note")
    assert "synthetic note" not in json.dumps(prof)


def test_subject_key_values_never_exported(tiny_source, tiny_spec):
    prof = profile(tiny_source, tiny_spec)
    assert _col(prof, "subject_id")["withheld"] == "identifier"
    assert "S01" not in json.dumps(prof)


def test_numbers_only_by_bins(tiny_source, tiny_spec, clone):
    prof = profile(tiny_source, tiny_spec)
    assert _col(prof, "age")["distribution"] == {"0-49": "<2", "50-64": 2, "65-79": 4, "80+": "<2"}
    spec = clone(tiny_spec)
    del next(c for c in spec["columns"] if c["name"] == "age")["bins"]
    assert _col(profile(tiny_source, spec), "age")["withheld"] == "no_bins"
    assert "82" not in json.dumps(profile(tiny_source, spec))  # 최댓값이 나가지 않는다


def test_descriptions_are_carried_into_profile(tiny_source, tiny_spec):
    assert _col(profile(tiny_source, tiny_spec), "surgery_type")["description"] == "수술 종류"


def test_same_input_same_output(tiny_source, tiny_spec):
    assert profile(tiny_source, tiny_spec, generated_at="t") == profile(tiny_source, tiny_spec, generated_at="t")


def test_only_time_changed_counts_as_same(tiny_source, tiny_spec):
    first = profile(tiny_source, tiny_spec, generated_at="2026-12-01T00:00:00+00:00")
    later = profile(tiny_source, tiny_spec, generated_at="2026-12-02T00:00:00+00:00")
    assert same_content(first, later)
    later["n_records"] += 1
    assert not same_content(first, later)


def test_summary_is_readable_by_physician(tiny_source, tiny_spec):
    text = summary_markdown(profile(tiny_source, tiny_spec))
    assert "| 열 | 역할 | 의미 | 결측 | 분포 또는 숨긴 이유 |" in text
    assert "기록 1건 = 수술 1건" in text
    assert "결과" in text and "하위군" in text and "숨김 · 자유 텍스트" in text and "수술 종류" in text
    assert "### 확인해 주세요" in text
    assert "synthetic note" not in text
