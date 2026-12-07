"""데모 컨테이너로 실제처럼 (완료 기준 3 · 5). CI 에서 항상, 로컬은 DEMO_DB=1 일 때만."""
import json

import pytest

from harness.core.checks import run_checks
from harness.core.profile import profile
from harness.core.sources import open_source
from harness.core.spec import load

pytestmark = pytest.mark.integration

MASKED_PREFIXES = ("NAME_", "MRN_", "PHONE_", "BIRTH_DATE_", "ACCESSION_", "CLINICIAN_", "PATIENT_", "SEED_", "IMAGE_")


@pytest.fixture(scope="module")
def demo():
    spec = load("data/demo/data-source.json")
    source = open_source(spec)
    yield spec, source
    source.close()


def test_demo_passes_checks(demo):
    spec, source = demo
    assert run_checks(source, spec) == []


def test_demo_profile_matches_record(demo):
    """HANDOVER 기록값: 272행 · 153명 · AP 88 · PA 184. 바뀌면 데모 데이터나 프로파일러가 바뀐 것이다."""
    spec, source = demo
    prof = profile(source, spec)
    assert prof["n_records"] == 272
    assert prof["n_subjects"] == 153
    view = next(c for c in prof["columns"] if c["name"] == "view_position")
    assert view["distribution"] == {"PA": 184, "AP": 88}


def test_demo_profile_has_no_text_or_identifier_values(demo):
    spec, source = demo
    prof = profile(source, spec)
    text = json.dumps(prof, ensure_ascii=False)
    for prefix in MASKED_PREFIXES:
        assert prefix not in text
    hidden = {"identifier", "subject_key", "free_text", "image", "date"}
    for col in prof["columns"]:
        if col["role"] in hidden:
            assert "distribution" not in col
