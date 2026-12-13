"""D-025 진료과 프리셋 논문 수집기(OpenAlex+arXiv) 및 워크플로 스캐폴더 테스트."""
import json

import yaml

from harness.core.__main__ import main as cli_main
from harness.core.papers import (
    SPECIALTY_PRESETS,
    collect_papers,
    parse_arxiv_response,
    parse_openalex_response,
    resolve_search_plan,
)
from harness.core.scaffold import scaffold_workflows

SAMPLE_OPENALEX = {
    "results": [
        {
            "id": "https://openalex.org/W4323347338",
            "display_name": "Autonomous Chest Radiograph Reporting",
            "doi": "https://doi.org/10.1148/radiol.222268",
            "publication_year": 2023,
            "primary_location": {"source": {"display_name": "Radiology"}},
            "authorships": [{"author": {"display_name": "Kim J"}}],
            "abstract_inverted_index": {"Chest": [0], "X-ray": [1], "validation": [2]},
        }
    ]
}

SAMPLE_ARXIV = """<?xml version="1.0" encoding="UTF-8"?>
<feed xmlns="http://www.w3.org/2005/Atom" xmlns:arxiv="http://arxiv.org/schemas/atom">
  <entry>
    <id>http://arxiv.org/abs/2501.00001v1</id>
    <published>2025-01-10T00:00:00Z</published>
    <title>External Validation for Chest Radiographs at MICCAI</title>
    <summary>Multi-center study on AP and PA views.</summary>
    <author><name>Lee S</name></author>
    <arxiv:comment>Accepted at MICCAI 2025</arxiv:comment>
  </entry>
  <entry>
    <id>http://arxiv.org/abs/2501.00002v1</id>
    <published>2025-01-11T00:00:00Z</published>
    <title>Autonomous Chest Radiograph Reporting</title>
    <summary>Duplicate title should be deduplicated.</summary>
    <author><name>Kim J</name></author>
    <arxiv:comment>Accepted at MICCAI 2025</arxiv:comment>
  </entry>
</feed>
"""


def test_presets_and_doctor_extensions_merge():
    assert len(SPECIALTY_PRESETS) == 6
    plan = resolve_search_plan({
        "specialty": "영상의학과",
        "extra_venues": ["Korean Journal of Radiology"],
        "extra_conferences": ["CVPR"],
        "extra_keywords": ["AP PA view"],
    })
    assert plan["preset"] == "radiology"
    assert "Radiology" in plan["journals"]
    assert "Korean Journal of Radiology" in plan["journals"]
    assert "MICCAI" in plan["conferences"] and "CVPR" in plan["conferences"]
    assert plan["keywords"][0] == "AP PA view"


def test_collect_papers_combines_openalex_and_arxiv_with_dedup():
    oa = parse_openalex_response(SAMPLE_OPENALEX)
    ax = parse_arxiv_response(SAMPLE_ARXIV, conferences=["MICCAI"])
    assert oa[0]["abstract"] == "Chest X-ray validation"
    assert ax[0]["venue"] == "MICCAI"

    doc = collect_papers(
        {"specialty": "영상의학과", "extra_keywords": ["chest radiograph"]},
        openalex_fn=lambda q, limit, timeout: oa,
        arxiv_fn=lambda q, conferences, limit, timeout: ax,
    )
    assert doc["source"] == "OpenAlex + arXiv"
    assert len(doc["candidates"]) == 2
    ids = {c["id"] for c in doc["candidates"]}
    assert "openalex:W4323347338" in ids
    assert "arxiv:2501.00001v1" in ids


def test_scaffold_workflows_creates_valid_yaml_with_all_required_steps(tmp_path):
    cfg = tmp_path / "research" / "config.json"
    cfg.parent.mkdir(parents=True)
    cfg.write_text(
        json.dumps({
            "specialty": "영상의학과",
            "preset": "radiology",
            "research_question": "AP와 PA 비교",
            "record_unit": "흉부 X선 영상 1장",
            "query_name": "cohort_by_view",
            "fixed_model": {"target": "github-actions-cpu", "name": "demo-cpu-majority-baseline"},
            "min_cell_size": 2,
        }, ensure_ascii=False),
        encoding="utf-8",
    )

    created = scaffold_workflows(cfg, root=tmp_path)
    assert len(created) == 5

    for rel in created:
        text = (tmp_path / rel).read_text(encoding="utf-8")
        parsed = yaml.safe_load(text)
        assert isinstance(parsed, dict), f"{rel} YAML 파싱 실패"

    collect_yml = (tmp_path / ".github/workflows/research-collect.yml").read_text(encoding="utf-8")
    plan_yml = (tmp_path / ".github/workflows/research-plan.yml").read_text(encoding="utf-8")
    run_yml = (tmp_path / ".github/workflows/research-run.yml").read_text(encoding="utf-8")

    assert "collect-papers" in collect_yml and "pr-body candidates" in collect_yml
    assert "pr-body plan" in plan_yml and "issue-comment plan" in plan_yml
    for required_tok in (
        "./.github/actions/fetch-data",
        "verify-execution",
        "check-publish",
        "prepare_model_input.sh",
        "harness.core bundle",
        "actions/upload-artifact@v4",
        "pr-body result",
        "issue-comment result",
    ):
        assert required_tok in run_yml, f"research-run.yml 에 {required_tok} 누락"


def test_cli_scaffold_workflows(tmp_path, capsys):
    cfg = tmp_path / "config.json"
    cfg.write_text(json.dumps({"specialty": "흉부외과", "fixed_model": {"target": "none"}}), encoding="utf-8")
    cli_main(["scaffold-workflows", str(cfg), "--root", str(tmp_path)])
    assert "실행 틀 5개 생성" in capsys.readouterr().out
    run_yml = (tmp_path / ".github/workflows/research-run.yml").read_text(encoding="utf-8")
    assert "not_applicable" in run_yml
