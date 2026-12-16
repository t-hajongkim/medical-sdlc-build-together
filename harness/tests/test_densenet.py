import io
import json
import os
import shutil
from pathlib import Path

import pytest

from harness.demo_model import densenet as dense
from harness.demo_model.prepare_build import prepare_build
from harness.recommend import probing, result_review
from harness.tests.conftest import ROOT
from harness.tests.test_probing import ISSUE, PAPER, answer, save, study


def test_densenet_plan_and_aggregate_only_evidence(study):
    for name in ("data/demo/data-source.json", "data/data-source.json", "harness/demo_model/densenet.py",
                 "data/container-example/images.py", "requirements-densenet.txt"):
        Path(name).parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(ROOT / ("data/demo/data-source.json" if name == "data/data-source.json" else name), name)
    save(probing.CONFIG, {"comparison_preset": "age", "research_question": "연령대별 영상 점수를 비교합니다.",
                          "fixed_model": {"name": dense.NAME, "target": "github-actions-cpu"}})
    profile = probing.read(probing.PROFILE)
    profile.update(source="demo-postgres:llm.hospital", record_unit="흉부 X선 영상 1장", n_records=3, n_subjects=2)
    profile["columns"] = [
        {"name": "age", "role": "subgroup", "missing_rate": 0, "distribution": {"0-39": 2, "40-79": 1}},
        {"name": "view_position", "role": "subgroup", "missing_rate": 0, "distribution": {"AP": 3}},
        {"name": "image_data", "role": "image", "missing_rate": 0, "withheld": "image"}]
    save(probing.PROFILE, profile)
    prepare_build(study)
    request, plan, meta = probing.prepare(ISSUE)
    assert "image_data" not in json.dumps(request) and request["fixed_model"] == "DenseNet121"
    assert "requirements-densenet.txt" in meta["inputs"]
    assert "18개" in probing.report(request, plan, meta, answer())
    rows = [(b"a", "AP", 10), (b"b", "AP", 30), (b"a", "AP", 70)]
    conditions = dense.aggregate(rows, lambda b: [0.1 if b == b"a" else 0.5] * 18, "age", ("0-39", "40-79", "80+"), 3)
    assert [c["metrics"][dense.KEYS[0]] for c in conditions] == [0.233333, 0.3, None, None]
    query = {"query_name": "demo_cohort_by_age", "params": {}, "rows": [
        {"comparison_group": "0-39", "n_records": 2}, {"comparison_group": "40-79", "n_records": 1}]}
    analysis = {"disclosure_status": "publishable", "query_results": [query],
                "evidence": [{"source_ref": "research/queries/demo_cohort_by_age.sql"}]}
    execution = {"issue_number": 8, "executed_at": "2026-12-16", "status": "completed", "delivery": "artifact",
                 "model": dense.MODEL, "conditions": conditions, "limitations": dense.LIMITS,
                 "runtime": "github-actions-cpu", "disclosure_status": "publishable"}
    probing.check(execution, "execution-result")
    data = result_review.evidence(plan, PAPER, analysis, execution)
    assert data["model"] == "DenseNet121" and data["conditions"][1]["group"] == "G1"
    for change in ({"model": dense.MODEL | {"version": "other"}}, {"conditions": conditions[:-1]}):
        with pytest.raises(ValueError):
            result_review.evidence(plan, PAPER, analysis, execution | change)
    conditions[2]["metrics"][dense.KEYS[0]] = 0.1
    with pytest.raises(ValueError):
        result_review.evidence(plan, PAPER, analysis, execution)
    query["rows"][1]["n_records"] = 2
    execution["conditions"] = dense.aggregate(rows + [rows[-1]], lambda _: [0.2] * 18, "age", ("0-39", "40-79", "80+"), 4)
    dense.verify_dense(plan, analysis, execution)
    execution["conditions"][0]["metrics"][dense.KEYS[0]] = 0.3
    with pytest.raises(ValueError, match="평균 점수"):
        dense.verify_dense(plan, analysis, execution)


def test_weight_and_input_failures_never_fall_back():
    with pytest.raises(ValueError, match="SHA-256"):
        dense.load_network(b"invalid weights")
    for bad in ([(None, "AP", 10)], [(b"x", "lateral", 10)], []):
        with pytest.raises(ValueError, match="영상"):
            dense.aggregate(bad, lambda _: pytest.fail("incompatible input"), "age", ("0-39",), 2)


@pytest.mark.skipif(not os.environ.get("DENSENET_TEST_WEIGHTS"), reason="공식 CPU 가중치 경로 미지정")
def test_pinned_cpu_inference_synthetic_pixels_only():
    from PIL import Image

    net = dense.load_network(Path(os.environ["DENSENET_TEST_WEIGHTS"]).read_bytes())
    outputs = []
    for image in (Image.linear_gradient("L"), Image.radial_gradient("L")):
        buffer = io.BytesIO()
        image.resize((1024, 1024)).save(buffer, format="PNG")
        outputs.append(dense.score(net, buffer.getvalue()))
    assert len(outputs[0]) == 18 and outputs[0][:3] == pytest.approx([0.652216, 0.535408, 0.552019], abs=1e-4)
    assert outputs[0] != outputs[1]
    with pytest.raises(ValueError):
        dense.score(net, b"invalid PNG")
