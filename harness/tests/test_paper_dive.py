"""선택 논문 딥리서치(paper-dive.json) 계약과 자리 표시본 생성 테스트."""
import json

import jsonschema

from harness.core.paper_dive import build_placeholder, intro_of, validate_dive, write_placeholder
from harness.tests.conftest import read_json


def _candidates(tmp_path):
    rec = tmp_path / "research" / "recommended" / "2026-12-01"
    rec.mkdir(parents=True)
    (rec / "candidates.json").write_text(json.dumps({"candidates": [
        {"id": "p1", "title": "Chest X-ray triage", "url": "https://doi.org/10.1/a",
         "abstract": "We study triage. A CNN ranks films. It reduces delay.", "venue": "Radiology", "year": 2024},
        {"id": "p2", "title": "Pneumonia labels", "relevance": "라벨 품질을 다룹니다."},
    ]}, ensure_ascii=False), encoding="utf-8")
    return tmp_path / "research" / "recommended"


def _ai_dive():
    return {
        "issue_number": 3, "generated_by": "ai-deep-dive", "title": "T", "url": "u", "scope": "공개 초록만",
        "sources": [{"label": "OpenAlex", "url": "https://api.openalex.org/works/W1"}],
        "eli5": {
            "goal": "g",
            "flow": {"input": "영상", "process": ["전처리", "분류"], "output": "위험도"},
            "steps": [{"title": "전처리", "kid": "k", "expert": "e"}],
            "why": [{"alternative": "규칙 기반", "comparison": "c"}],
            "failures": [{"case": "저선량", "reason": "r"}],
            "summary5": ["1", "2", "3", "4", "5"],
        },
    }


def test_schema_is_valid():
    jsonschema.Draft202012Validator.check_schema(read_json("harness/contracts/paper-dive.schema.json"))


def test_placeholder_matches_reference_and_lists_other_candidates(tmp_path):
    doc = build_placeholder(3, "Chest X-ray triage", _candidates(tmp_path))
    assert doc["generated_by"] == "placeholder"
    assert doc["url"] == "https://doi.org/10.1/a"
    assert [c["title"] for c in doc["other_candidates"]] == ["Pneumonia labels"]
    assert doc["other_candidates"][0]["intro"] == "라벨 품질을 다룹니다."
    assert validate_dive(doc) == []


def test_write_placeholder_reads_plan(tmp_path):
    rec = _candidates(tmp_path)
    issue = tmp_path / "research" / "analysis" / "3"
    issue.mkdir(parents=True)
    (issue / "plan.json").write_text(json.dumps({"issue_number": 3, "reference_paper": "p2"}), encoding="utf-8")
    out = write_placeholder(issue, rec)
    doc = json.loads(out.read_text(encoding="utf-8"))
    assert doc["title"] == "Pneumonia labels"
    assert [c["id"] for c in doc["other_candidates"]] == ["p1"]


def test_intro_keeps_whole_sentences():
    long = "First sentence here. " + "x" * 400 + "."
    assert intro_of({"abstract": long}) == "First sentence here."


def test_ai_dive_requires_six_sections_and_exactly_five_summary_lines():
    assert validate_dive(_ai_dive()) == []
    bad = _ai_dive()
    bad["eli5"]["summary5"] = ["1", "2", "3", "4"]
    assert validate_dive(bad)
    missing = _ai_dive()
    del missing["eli5"]["failures"]
    assert validate_dive(missing)
    no_eli5 = _ai_dive()
    del no_eli5["eli5"]
    assert any("eli5" in p for p in validate_dive(no_eli5))


def test_cli_check_accepts_issue_folder(tmp_path, capsys):
    from harness.core.__main__ import main as cli_main
    import sys
    (tmp_path / "paper-dive.json").write_text(json.dumps(_ai_dive(), ensure_ascii=False), encoding="utf-8")
    argv = sys.argv
    sys.argv = ["harness.core", "paper-dive", "check", str(tmp_path), "--require-ai"]
    try:
        cli_main()
    finally:
        sys.argv = argv
    assert "ai-deep-dive" in capsys.readouterr().out
