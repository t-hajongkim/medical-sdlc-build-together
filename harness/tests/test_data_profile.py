"""요약표 규격 (contracts/data-profile.schema.json)."""
import jsonschema
import pytest

from harness.core.profile import profile
from harness.tests.conftest import read_json


@pytest.fixture
def validator():
    schema = read_json("harness/contracts/data-profile.schema.json")
    jsonschema.Draft202012Validator.check_schema(schema)
    return jsonschema.Draft202012Validator(schema)


def _base():
    return {"source": "x", "record_unit": "수술 1건", "n_records": 3, "n_subjects": 3,
            "suppressed_below": 2, "generated_at": "2026-12-02T00:00:00+00:00", "columns": []}


def test_profiler_output_matches_contract(validator, tiny_source, tiny_spec):
    validator.validate(profile(tiny_source, tiny_spec))


def test_requires_record_unit(validator):
    doc = _base()
    del doc["record_unit"]
    assert not validator.is_valid(doc)


def test_rejects_value_in_withheld_column(validator):
    doc = _base()
    doc["columns"] = [{"name": "op_note", "role": "free_text", "missing_rate": 0,
                       "withheld": "free_text", "distribution": {"synthetic note": 1}}]
    assert not validator.is_valid(doc)


def test_rejects_column_without_distribution_or_reason(validator):
    doc = _base()
    doc["columns"] = [{"name": "sex", "role": "subgroup", "missing_rate": 0}]
    assert not validator.is_valid(doc)


@pytest.mark.parametrize("cell,ok", [(5, True), ("<2", True), ("1명", False), (-1, False)])
def test_small_cell_format(validator, cell, ok):
    doc = _base()
    doc["columns"] = [{"name": "sex", "role": "subgroup", "missing_rate": 0, "distribution": {"F": cell}}]
    assert validator.is_valid(doc) is ok
