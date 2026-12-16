"""선택 논문 딥리서치(paper-dive.json) 계약과 자리 표시본 생성 테스트."""
import json

import jsonschema
import pytest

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
        "issue_number": 3, "generated_by": "ai-deep-dive", "title": "T", "url": "https://openalex.org/W1", "scope": "공개 초록만",
        "overview5": ["배경", "질문", "과정", "관찰", "한계"], "paper_results": "원문에서 확인하지 못함",
        "sources": [{"label": "OpenAlex", "url": "https://api.openalex.org/works/W1"}],
        "eli5": {
            "goal": "g",
            "flow": {"input": "영상", "process": ["전처리", "분류"], "output": "위험도"},
            "steps": [{"title": name, "kid": "쉬운 설명", "expert": "전문가 설명"} for name in ("전처리", "분류")],
            "why": [{"alternative": "규칙 기반", "comparison": "c"}],
            "failures": [{"case": "저선량", "reason": "r"}],
            "summary5": ["1", "2", "3", "4", "5"],
        },
    }


def test_schema_is_valid():
    jsonschema.Draft202012Validator.check_schema(read_json("harness/contracts/paper-dive.schema.json"))


@pytest.mark.parametrize("fault", [
    "wrong_issue", "wrong_branch", "placeholder", "missing", "extra", "rejected",
    "unexpected_diff", "stale", "diverged", "lagging", "ok",
])
def test_publish_only_existing_dive_before_report(fault, monkeypatch):
    from base64 import b64encode, b64decode
    from harness.publish_dive import publish

    branch = "research/result-3-456"
    path = "research/analysis/3/paper-dive.json"
    doc = _ai_dive()
    original = {k: doc[k] for k in ("title", "url", "issue_number")}
    original["generated_by"] = "placeholder"
    fields = {k: doc[k] for k in ("scope", "eli5", "sources", "overview5", "paper_results")}
    fields.update(summary="요약", diffs=[], requirements=[])
    if fault == "wrong_issue":
        original["issue_number"] = 4
    if fault == "placeholder":
        fields = original
    writes = []
    waits = []
    monkeypatch.setattr("harness.publish_dive.time.sleep", waits.append)

    def api(endpoint, payload=None):
        if payload is not None:
            writes.append((endpoint, payload))
            if fault == "rejected":
                raise RuntimeError("push rejected")
            return {"commit": {"sha": "new"}}
        if endpoint == "pulls/8":
            latest = "other" if fault == "diverged" else "new"
            if not writes or (fault == "lagging" and not waits):
                latest = "old"
            return {"state": "open", "title": "[연구 결과와 검증] 데모 (#3)", "user": {"login": "github-actions[bot]"},
                    "head": {"ref": branch, "sha": latest, "repo": {"full_name": "o/r"}},
                    "base": {"ref": "main"}}
        if endpoint == f"git/ref/heads/{branch}":
            return {"object": {"sha": "new"}}
        if endpoint == "commits/new":
            return {"parents": [{"sha": "other" if fault == "stale" else "old"}],
                    "files": [{"filename": path, "status": "modified"}] +
                    ([{"filename": "analysis.json", "status": "modified"}] if fault == "unexpected_diff" else [])}
        assert endpoint == f"contents/{path}?ref=old"
        if fault == "missing":
            raise RuntimeError("missing file")
        return {"type": "file", "sha": "blob", "content": b64encode(json.dumps(original).encode()).decode()}

    items = [{"type": "publish_dive", "document": json.dumps(fields)}]
    if fault == "extra":
        items.append({"type": "publish_dive", "document": "{}"})
    args = (api, "o/r", "main", "3", "8", "research/result-4-456" if fault == "wrong_branch" else branch, items)
    if fault not in {"ok", "lagging"}:
        with pytest.raises((ValueError, RuntimeError)):
            publish(*args)
        assert len(writes) == int(fault in {"rejected", "unexpected_diff", "stale", "diverged"})
        return
    publish(*args)
    assert bool(waits) == (fault == "lagging")
    (target, commit), (report, request) = writes
    assert target == f"contents/{path}" and commit["sha"] == "blob" and commit["branch"] == branch
    saved = json.loads(b64decode(commit["content"]))
    assert saved["generated_at"] and saved["generated_by"] == "ai-deep-dive"
    assert all(saved[key] == value for key, value in doc.items())
    assert report == "actions/workflows/research-report.yml/dispatches"
    assert request == {"ref": "main", "inputs": {"branch": branch, "pr_number": "8", "issue_number": "3"}}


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
