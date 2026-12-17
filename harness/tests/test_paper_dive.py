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


def critique(quote):
    return {"background": "기존 비교에는 표본 구성이 빠졌습니다.", "observation": "자료의 구성을 먼저 살펴봅니다.",
            "contribution": "자료의 구성과 성능을 구분합니다.", "example": "설명용으로 같은 조건의 두 집단을 생각합니다.",
            "interpretation": "집계만으로 효과를 확정할 수 없습니다.", "risk": "표본 선택 과정이 불명확합니다.",
            "experiment": "선정 기준을 고정하고 외부 집단에서 확인합니다.", "assessment": "추가 근거가 필요한 탐색 연구입니다.",
            "references": [{"unit": "Abstract", "quote": quote, "parts": [1, 2, 3, 4, 5]}],
            "comparisons": [], "unavailable": "초록에서 비교 수치를 확인하지 못했습니다."}


def test_critical_reading_binds_values_to_specific_units():
    from harness.recommend.dive import validate_sections
    text = "Model AUC was 0.81 versus baseline 0.72."
    doc = _ai_dive()
    source = {"url": doc["url"], "units": {"Abstract": text}}
    extra = critique(text)
    extra.update(comparisons=[dict(condition="동일 자료", metric="AUC", baseline="0.72", result="0.81", ref=1)],
                 unavailable="")
    doc.update(scope="초록 기반 제한 분석", critique=extra, sources=[dict(label="초록", url=doc["url"])])
    validate_sections(doc, source)
    with pytest.raises(ValueError, match="발췌"):
        validate_sections(doc | {"paper_results": "모델은 0.90을 기록했습니다."}, source)
    for change in ({"result": "0.82"}, {"result": "0.8"}, {"ref": 2}, {"baseline": "0.73"}):
        with pytest.raises(ValueError):
            validate_sections(doc | {"critique": extra | {"comparisons": [extra["comparisons"][0] | change]}}, source)
    for change in ({"risk": ""}, {"references": []}, {"experiment": extra["risk"]}):
        with pytest.raises(ValueError):
            validate_sections(doc | {"critique": extra | change}, source)
    for bad in ({"url": "https://other.org"}, {"units": {"Table 1": text}}, {"units": {"Abstract": "other"}}):
        with pytest.raises(ValueError):
            validate_sections(doc, source | bad)
    with pytest.raises(ValueError):
        validate_sections(doc | {"scope": "공개 초록과 원문"}, source)


def test_pdf_results_keep_short_evidence_for_later_checks():
    from harness.recommend.dive import FULL, validate_sections

    doc = _ai_dive()
    doc["eli5"]["why"].append({"alternative": "대안", "comparison": "비교"})
    extra = critique("The critical facts were verified.")
    extra["references"][0]["unit"] = "Page 6"
    extra["references"].append(dict(unit="Page 8", quote="Accuracy rose from 48.5% to 73.4%", parts=[5]))
    extra.update(comparisons=[dict(condition="A", metric="정확도 (%)", baseline="48.5", result="73.4", ref=2)],
                 unavailable="")
    doc.update(scope=FULL, critique=extra, sources=[dict(label="본문", url=doc["url"])],
               paper_results="GPT-6.1 변화 -1.4~+0.3점, 정확도 76.2%")
    source = {"url": doc["url"], "units": {
        "Abstract": "Unrelated value 99.9%",
        "Page 6": "The crit- ical facts were veriﬁed. GPT-6.1 changed by −1.4 to +0.3 points.",
        "Page 8": "Table 4. Accuracy (%). Model A 12.3 76.2 80.5 Accuracy rose\nfrom 48.5 % to 73.4%"}}
    validate_sections(doc, source)
    validate_sections(doc)
    assert len(doc["critique"]["references"]) > 2
    for bad in ("1.4점", "-0.3점", "99.9%", "76.3%", "6.1점"):
        with pytest.raises(ValueError, match="발췌"):
            validate_sections(doc | {"paper_results": bad}, source)
    for metric in ("정확도", "시간 (초)"):
        row = extra["comparisons"][0] | {"metric": metric}
        with pytest.raises(ValueError, match="비교표 수치"):
            validate_sections(doc | {"critique": doc["critique"] | {"comparisons": [row]}}, source)


def test_quote_formatting_does_not_change_content():
    from harness.recommend.dive import matches_quote

    assert matches_quote("The sig\u00ad\nnificant\tchange was 12.5 %.", "The significant change was 12.5%.")
    assert matches_quote("The long-\nterm result", "The long-term result")
    for bad in ("A gain of 1.2%", "A gain of +1.2%", "A gain of -1.2", "A gain of -1.3%",
                "A gain of -1.2mg", "A loss of -1.2%"):
        assert not matches_quote("A gain of −1.2%", bad)
    assert not matches_quote("non-linear model", "nonlinear model")
    assert not matches_quote("The dose was 12 mg", "The dose was 1")


def test_public_units_preserve_locations_and_reject_another_paper(monkeypatch):
    from harness.recommend import public_text

    paper = {"url": "https://doi.org/10.1371/journal.pmed.1234567", "abstract": "An open abstract."}
    xml = b"""<article><front><article-meta><article-id pub-id-type="doi">10.1371/journal.pmed.1234567</article-id>
    </article-meta></front><body><sec><title>Results</title><p>AUC was <bold>0.85</bold>.</p>
    <table-wrap><label>Table 1.</label><table><tr><td>Model</td><td>0.85</td></tr></table></table-wrap>
    <fig><label>Fig 2</label><caption>The curve.</caption></fig></sec></body></article>"""
    monkeypatch.setattr(public_text, "fetch", lambda url: xml)
    source = public_text.acquire(paper)
    assert source["units"] == {"Abstract": paper["abstract"], "Section 1: Results": "AUC was 0.85.",
                               "Table 1": " Model | 0.85", "Fig 2": "The curve."}
    other = paper | {"url": paper["url"][:-1]+"8"}
    assert public_text.acquire(other) == public_text.abstract_only(other)
    def unavailable(url):
        raise TimeoutError
    monkeypatch.setattr(public_text, "fetch", unavailable)
    assert public_text.acquire(paper) == public_text.abstract_only(paper)


def test_schema_is_valid():
    jsonschema.Draft202012Validator.check_schema(read_json("harness/contracts/paper-dive.schema.json"))


@pytest.mark.parametrize("fault", [
    "wrong_issue", "wrong_branch", "placeholder", "missing", "extra", "rejected",
    "unexpected_diff", "stale", "diverged", "lagging", "ok", "source_id", "wrong_source", "truncated",
])
def test_publish_only_existing_dive_before_report(fault, monkeypatch):
    from base64 import b64encode, b64decode
    from harness.publish_dive import publish

    branch = "research/result-3-456"
    path = "research/analysis/3/paper-dive.json"
    doc = _ai_dive()
    original = {k: doc[k] for k in ("title", "url", "issue_number")}
    original.update(generated_by="placeholder", abstract="Study of chest radiographs.")
    doc.update(scope="초록 기반 제한 분석", sources=[dict(label="초록", url=doc["url"])],
               critique=critique(original["abstract"]))
    fields = {k: doc[k] for k in ("scope", "eli5", "sources", "overview5", "paper_results", "critique")}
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
        if endpoint == "git/ref/heads/main" and fault == "truncated":
            return {"object": {"sha": "main-sha"}}
        if endpoint == f"git/ref/heads/{branch}" and fault == "truncated":
            return {"object": {"sha": "old"}}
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

    if fault in ("source_id", "wrong_source"):
        from harness.recommend.public_text import source_id
        fields["sources"] = [{"label": "초록", "source_id": source_id(doc["url"]) if fault == "source_id" else "wrong"}]
    items = [{"type": "publish_dive", "document": json.dumps(fields)}]
    if fault == "extra":
        items.append({"type": "publish_dive", "document": "{}"})
    args = (api, "o/r", "main", "3", "8", "research/result-4-456" if fault == "wrong_branch" else branch, items)
    if fault == "truncated":
        monkeypatch.setenv("GITHUB_SHA", "main-sha")
        items[0]["document"] = '{"sources":[{"url":"(redacted)'
        with pytest.raises(ValueError, match="한 번 요청"):
            publish(*args, allow_retry=True)
        assert writes == [("actions/workflows/research-deep-dive.lock.yml/dispatches",
                           {"ref": "main", "inputs": {"issue_number": "3", "pr_number": "8",
                                                       "pr_branch": branch, "retry_sha": "old"}})]
        writes.clear()
        for retry in ({"allow_retry": True, "retry_sha": "old"}, {}, {"retry_sha": "changed"}):
            with pytest.raises(ValueError):
                publish(*args, **retry)
        assert not writes
        return
    if fault not in {"ok", "lagging", "source_id"}:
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
