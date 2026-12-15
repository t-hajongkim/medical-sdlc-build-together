"""데모 컨테이너로 실제처럼 (완료 기준 3 · 5). CI 에서 항상, 로컬은 DEMO_DB=1 일 때만."""
import json
from importlib import import_module
from io import BytesIO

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


def test_demo_png_preparation(demo):
    from PIL import Image

    prepare_png = import_module("data.container-example.images").prepare_png
    _, source = demo
    count = 0
    with source.conn.transaction(), source.conn.cursor("demo_png_batches") as cursor:
        cursor.itersize = 4
        cursor.execute("SELECT image_data FROM llm.hospital")
        for (blob,) in cursor:
            with Image.open(BytesIO(prepare_png(blob))) as image:
                image.load()
                assert image.mode == "L" and image.size == (1024, 1024)
                assert not image.info
            count += 1
    assert count == 272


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


def test_demo_baseline_runs_on_postgres():
    """기본 CPU 데모 모델이 실제 PostgreSQL 데모 컨테이너에서 정상 실행되는지 검증한다."""
    from harness.demo_model.baseline import run_demo_baseline

    result = run_demo_baseline(
        "data/demo/data-source.json",
        label_col="findings_label",
        positive_label="No Finding",
        group_col="view_position",
        group_values=["AP", "PA"],
        study_id="demo-integration-cxr",
    )
    assert result["status"] == "completed"
    assert result["runtime"] == "github-actions-cpu"
    conds = {c["name"]: c for c in result["conditions"]}
    assert conds["전체"]["n_records"] == 272
    assert conds["view_position=AP"]["n_records"] == 88
    assert conds["view_position=PA"]["n_records"] == 184


def test_approved_research_queries_run_on_demo_postgres(demo):
    """Builder 가 추가한 research/queries/*.sql 전부가 실제 데모 DB에서 오류 없이 실행되는지 검증한다."""
    from pathlib import Path
    from harness.core.query import run_approved_query

    spec, source = demo
    qdir = Path("research/queries")
    if not qdir.is_dir():
        return
    for sql_file in sorted(qdir.rglob("*.sql")):
        name = sql_file.relative_to(qdir).with_suffix("").as_posix()
        res = run_approved_query(source, spec, name, queries_dir=qdir)
        assert isinstance(res["rows"], list), f"{name}.sql 실행 결과가 목록이 아닙니다."
