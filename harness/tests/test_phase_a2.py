"""Phase A-2 공통 부품 테스트 (draft-spec, capability, bundle)."""
import json

import jsonschema
import pytest

from harness.core.bundle import BundleError, create_bundle
from harness.core.capability import assess_capability, build_blocked_result
from harness.core.spec import SpecError, draft_spec, validate
from harness.tests.conftest import read_json


# ---- draft_spec (CSV / JSON / JSONL 자동 추론) ----

def test_draft_spec_infers_types_and_safe_roles_from_csv(tmp_path):
    csv_file = tmp_path / "cohort.csv"
    csv_file.write_text(
        "patient_pseudo,age,bmi,has_complication,op_date,phone_col,op_note\n"
        "P001,62,23.5,true,2026-01-05,010-1234-5678," + ("A" * 60) + "\n"
        "P002,55,21.0,false,2026-01-06,010-9876-5432," + ("B" * 60) + "\n",
        encoding="utf-8",
    )
    doc = draft_spec(csv_file, record_unit="수술 1건", approval="#7")
    validate(doc)  # data-source.schema.json 규격 통과 필수

    by_name = {c["name"]: c for c in doc["columns"]}
    assert by_name["patient_pseudo"]["role"] == "subject_key"
    assert by_name["age"]["type"] == "integer"
    assert by_name["bmi"]["type"] == "number"
    assert by_name["has_complication"]["type"] == "boolean"
    assert by_name["op_date"] == {
        "name": "op_date",
        "type": "date",
        "role": "date",
        "description": "의미 확인 필요",
    }
    assert by_name["phone_col"]["role"] == "identifier"
    assert by_name["op_note"]["role"] == "free_text"
    # 원본 값이 초안 JSON에 절대 남지 않아야 한다
    dumped = json.dumps(doc, ensure_ascii=False)
    assert "010-1234-5678" not in dumped
    assert "P001" not in dumped


def test_draft_spec_supports_json_and_jsonl(tmp_path):
    js = tmp_path / "data.json"
    js.write_text(
        json.dumps([{"subject_id": "S1", "score": 0.85, "flag": True}]),
        encoding="utf-8",
    )
    doc_js = draft_spec(js, record_unit="검사 1건", approval="#8")
    validate(doc_js)
    assert {c["name"]: c["type"] for c in doc_js["columns"]} == {
        "subject_id": "string",
        "score": "number",
        "flag": "boolean",
    }

    jl = tmp_path / "data.jsonl"
    jl.write_text('{"pid": "1", "days": 14}\n{"pid": "2", "days": 7}\n', encoding="utf-8")
    doc_jl = draft_spec(jl, record_unit="입원 1건", approval="#9")
    validate(doc_jl)
    assert doc_jl["columns"][0]["role"] == "subject_key"
    assert doc_jl["columns"][1]["type"] == "integer"


def test_draft_spec_rejects_unsupported_extension(tmp_path):
    bad = tmp_path / "raw.xlsx"
    bad.write_bytes(b"fake")
    with pytest.raises(SpecError):
        draft_spec(bad)


# ---- capability (STEP 05 실행 가능성 판단) ----

def test_capability_cpu_runnable_and_foundry_blocked():
    cpu_req = {"required": True, "target_runtime": "github-actions-cpu", "conditions": []}
    res_cpu = assess_capability(cpu_req, env={"github-actions-cpu": True, "azure-ai-foundry": False})
    assert res_cpu["status"] == "runnable_now"
    assert res_cpu["can_run"] is True

    gpu_req = {"required": True, "target_runtime": "azure-ai-foundry", "conditions": []}
    res_gpu = assess_capability(gpu_req, env={"github-actions-cpu": True, "azure-ai-foundry": False})
    assert res_gpu["status"] == "blocked_capability"
    assert res_gpu["can_run"] is False
    assert "Azure AI Foundry" in res_gpu["guidance"]

    blocked_doc = build_blocked_result(
        issue_number=12,
        model_name="med-vlm-70b",
        guidance=res_gpu["guidance"],
    )
    validator = jsonschema.Draft202012Validator(read_json("harness/contracts/execution-result.schema.json"))
    assert list(validator.iter_errors(blocked_doc)) == []


def test_capability_foundry_connected_allows_run():
    gpu_req = {"required": True, "target_runtime": "azure-ai-foundry", "conditions": []}
    res = assess_capability(gpu_req, env={"github-actions-cpu": True, "azure-ai-foundry": True})
    assert res["status"] == "runnable_now"
    assert res["can_run"] is True


# ---- bundle (STEP 06 Private 아티팩트 묶음) ----

def test_bundle_packs_outputs_and_generates_report(tmp_path):
    issue_dir = tmp_path / "issue-12"
    issue_dir.mkdir()
    (issue_dir / "plan.json").write_text(
        json.dumps(
            {
                "research_question": "AP와 PA 성능 비교",
                "record_unit": "영상 1장",
                "cannot_conclude": ["인과 단정 금지"],
            },
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )
    (issue_dir / "execution-result.json").write_text(
        json.dumps(
            {
                "status": "completed",
                "runtime": "github-actions-cpu",
                "delivery": "artifact",
                "conditions": [{"name": "AP", "n_records": 88, "metrics": {"auroc": 0.702}}],
                "limitations": ["단일 기관 데이터"],
            },
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )

    out_dir = tmp_path / "dist"
    manifest = create_bundle(issue_dir, out_dir)
    assert manifest["delivery"] == "artifact"
    assert manifest["modality"] == "tabular"
    assert "report.md" in manifest["included_files"]
    assert "index.html" in manifest["included_files"]
    html_text = (out_dir / "index.html").read_text(encoding="utf-8")
    assert "__PAYLOAD__" not in html_text
    assert "AP와 PA 성능 비교" in html_text
    assert "AP와 PA 성능 비교" in (out_dir / "report.md").read_text(encoding="utf-8")


def test_bundle_detects_image_modality_from_profile(tmp_path):
    issue_dir = tmp_path / "issue-cxr"
    issue_dir.mkdir()
    (issue_dir / "data-profile.json").write_text(
        json.dumps(
            {
                "source": "demo",
                "record_unit": "영상 1장",
                "n_records": 272,
                "n_subjects": 153,
                "suppressed_below": 5,
                "generated_at": "2026-12-07T00:00:00Z",
                "columns": [{"name": "image_data", "role": "image", "missing_rate": 0.0, "withheld": "image"}],
            },
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )
    manifest = create_bundle(issue_dir, tmp_path / "dist-img")
    assert manifest["modality"] == "image"


def test_bundle_blocks_if_identifier_pattern_found(tmp_path):
    issue_dir = tmp_path / "issue-bad"
    issue_dir.mkdir()
    (issue_dir / "analysis.json").write_text(
        json.dumps({"note": "연락처 010-1234-5678"}), encoding="utf-8"
    )
    with pytest.raises(BundleError):
        create_bundle(issue_dir, tmp_path / "out")
