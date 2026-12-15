"""데이터 받기 (core/spec.py · core/sources.py · core/checks.py). 작은 합성 CSV, Docker 없이."""
import pytest

from harness.core.checks import run_checks
from harness.core.sources import CsvSource, NotVerified, open_source
from harness.core.spec import SpecError, load


def _csv(tmp_path, header, rows):
    path = tmp_path / "data.csv"
    path.write_text("\n".join([header] + rows) + "\n", encoding="utf-8")
    return CsvSource(path)


def _spec(columns, k=2):
    return {"type": "azure-blob", "format": "csv", "record_unit": "테스트 1건", "min_cell_size": k, "approval": "#1",
            "columns": [{"name": "subject_id", "type": "string", "role": "subject_key"}] + columns}


def test_fixture_passes(tiny_source, tiny_spec):
    assert run_checks(tiny_source, tiny_spec) == []


def test_missing_spec_stops_without_demo_fallback(tmp_path):
    with pytest.raises(SpecError) as error:
        load(tmp_path / "data-source.json")
    assert "자동 대체하지 않습니다" in str(error.value)


def test_column_mismatch_stops(tiny_source, tiny_spec, clone):
    spec = clone(tiny_spec)
    spec["columns"] = [c for c in spec["columns"] if c["name"] != "sex"]
    problems = run_checks(tiny_source, spec)
    assert any("설명서에 없는 열" in p and "sex" in p for p in problems)


def test_hash_mismatch_is_recorded_by_default_and_stops_in_block_mode(tiny_source, tiny_spec, clone):
    spec = clone(tiny_spec)
    spec["sha256"] = "f" * 64
    assert run_checks(tiny_source, spec) == []
    spec["integrity"] = "block"
    assert any("sha256" in p for p in run_checks(tiny_source, spec))


def test_profile_records_data_file_hash(tiny_source, tiny_spec):
    from harness.core.profile import profile

    assert profile(tiny_source, tiny_spec)["data_sha256"] == tiny_source.sha256()


def test_flags_undeclared_rrn_values_without_echoing_them(tmp_path):
    rrn = "900101-1234567"
    src = _csv(tmp_path, "subject_id,memo", [f"S{i},note" for i in range(5)] + [f"S9,{rrn}"])
    problems = run_checks(src, _spec([{"name": "memo", "type": "string", "role": "other"}]))
    assert any("주민등록번호 형식" in p for p in problems)
    assert all(rrn not in p for p in problems)


def test_flags_undeclared_phone_values(tmp_path):
    src = _csv(tmp_path, "subject_id,contact", ["S1,010-1234-5678", "S2,none"])
    problems = run_checks(src, _spec([{"name": "contact", "type": "string", "role": "other"}]))
    assert any("휴대전화 형식" in p for p in problems)


def test_flags_name_like_column(tmp_path):
    src = _csv(tmp_path, "subject_id,patient_name", ["S1,A", "S2,B"])
    problems = run_checks(src, _spec([{"name": "patient_name", "type": "string", "role": "other"}]))
    assert any("patient_name" in p and "식별 정보처럼" in p for p in problems)


def test_flags_mostly_unique_text_column(tmp_path):
    src = _csv(tmp_path, "subject_id,code", [f"S{i},X{i:04d}" for i in range(30)])
    problems = run_checks(src, _spec([{"name": "code", "type": "string", "role": "other"}]))
    assert any("거의 모두 다릅니다" in p for p in problems)


def test_reviewed_column_is_not_flagged(tmp_path):
    src = _csv(tmp_path, "subject_id,code", [f"S{i},X{i:04d}" for i in range(30)])
    col = {"name": "code", "type": "string", "role": "other", "not_identifier_reason": "장비 번호, 사람 아님"}
    assert run_checks(src, _spec([col])) == []


def test_declared_identifier_is_not_scanned(tmp_path):
    src = _csv(tmp_path, "subject_id,mrn", ["S1,010-1234-5678", "S2,010-9999-0000"])
    assert run_checks(src, _spec([{"name": "mrn", "type": "string", "role": "identifier"}])) == []


def test_blob_without_file_is_marked_unverified(tiny_spec):
    with pytest.raises(NotVerified) as error:
        open_source(tiny_spec)
    assert "미검증" in str(error.value)
