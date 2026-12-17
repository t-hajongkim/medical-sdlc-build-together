import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import sys

import pytest
import yaml

from harness.recommend import atlas, narrative, probing, result_preflight, result_review
from harness.tests.test_atlas import demo_snapshot


ROOT = Path(__file__).resolve().parents[2]
TEXT = '## 결과부터\n- "영상" 차이는 2%입니다.\n\n## 새 관점\nA & B | C, 경로 \\ 예시\n## 방법\n'


def test_flexible_sections_and_public_safety():
    body = narrative.parse(TEXT, "paper")
    assert "방법" in body.missing and "결과" not in body.missing
    assert "새 관점" in body.text and "A & B" in body.text
    assert narrative.parse("정해진 제목 없이도 안전하게 설명합니다.", "paper").missing
    assert narrative.parse("## 제한점\n해석에 주의합니다.\n## 방법\n영상을 비교했습니다.", "paper").missing == ["목적", "결과"]


@pytest.mark.parametrize("value", [
    "", " \n## 결과\n## 방법\n", "미확인", "## 방법\n- **미확인**\n## 결과\n없음", "참조 (redacted)",
    "```json\n{}\n```", "확인했습니다. <script>alert(1)</script>",
    "메일 user@example.org", "환자 010-1234-5678", "참조 (example.org/redacted)", "출처 https://example.org",
    "도움말 [보기](javascript:alert(1))", "연구 승인 완료", "수치 검증 통과", "참고 pubmed:456", "자료\u202e숨김",
])
def test_bad_text_never_becomes_a_report(value):
    with pytest.raises(ValueError):
        narrative.parse(value, "paper")


@pytest.mark.parametrize("workflow,tool,name,input_name", [
    ("paper-only", "write_paper", "paper.json", "public.json"),
    ("result-review", "write_review", "ai-verification.json", "request.json"),
])
def test_generated_delivery_binds_exact_input(tmp_path, monkeypatch, workflow, tool, name, input_name):
    lock = yaml.safe_load((ROOT / f".github/workflows/{workflow}.lock.yml").read_bytes())
    job = lock["jobs"][tool]
    assert "detection_conclusion == 'success'" in job["if"]
    assert "write" not in job["permissions"].values()
    assert "actions/checkout@" not in str(lock["jobs"]["agent"])
    assert "upload_artifact" not in str(lock["jobs"]["agent"]["steps"][-1:])
    script, = [s["run"] for s in job["steps"] if "hashlib.sha256" in s.get("run", "")]
    monkeypatch.setenv("RUNNER_TEMP", str(tmp_path))
    output = tmp_path / "agent_output.json"
    monkeypatch.setenv("GH_AW_AGENT_OUTPUT", str(output))
    source = tmp_path / input_name
    probing.save(source, {"fingerprint": "f" * 64, "paper": {"id": "pubmed:123"}, "counts": [{"group": "G1"}]})
    text = TEXT if tool == "write_paper" else "## 근거\nG1의 표본에 주의하세요."
    raw = {"items": [{"type": tool, "message": text}], "errors": []}
    probing.save(output, raw)
    command = [sys.executable, "-c", script.split("<<'PY'\n")[1].split("\nPY")[0]]
    subprocess.run(command, check=True)
    path = tmp_path / name
    assert narrative.receive(path, source, tool) == text
    if tool == "write_review":
        answer = result_review.review_response(path, source)
        assert "G1의 표본" in result_review.render(probing.read(source), answer, "a" * 40)
    source.write_bytes(b"{}")
    with pytest.raises(ValueError):
        narrative.receive(path, source, tool)
    for invalid in (raw | {"errors": ["bad"]}, raw | {"items": raw["items"] * 2}, {"items": []}):
        probing.save(output, invalid)
        assert subprocess.run(command, capture_output=True).returncode != 0


def test_review_never_claims_numeric_verification():
    request = {"paper": {"id": "pubmed:123"}, "fingerprint": "a" * 64, "counts": [], "conditions": []}
    answer = {"markdown": "## 한계\n반복 촬영 가능성을 고려하세요.", "fingerprint": request["fingerprint"]}
    body = result_review.render(request, answer, "c" * 40)
    assert "미완료" in body and "승인 아님" in body and "반복 촬영" in body and "근거와 일치" not in body
    for invalid in (answer | {"fingerprint": "b" * 64}, answer | {"markdown": "G1은 999건입니다."},
                    answer | {"markdown": "G9의 분모에 주의하세요."}, answer | {"markdown": "원자료를 검증했습니다."}):
        with pytest.raises(ValueError):
            result_review.render(request, invalid, "c" * 40)


def test_partial_paper_to_atlas_and_offline(tmp_path, monkeypatch):
    demo_snapshot(tmp_path, monkeypatch, True, embedded=True)
    base = Path("research/analysis/8")
    path = base / "paper-dive.json"
    old = probing.read(path)
    paper = {"id": probing.read(base / "plan.json")["reference_paper"], "title": old["title"],
             "url": old["url"], "abstract": "합성 예시 초록입니다."}
    probing.save(path, paper | {"generated_by": "placeholder", "issue_number": 8, "other_candidates": []})
    probing.save(tmp_path / "public.json", paper | {"source": {"url": paper["url"], "units": {"Abstract": paper["abstract"]}}})
    result_preflight.apply_paper(base, tmp_path, TEXT)
    doc = probing.read(path)
    assert doc["sources"][0]["url"] == paper["url"] and doc["markdown"] == TEXT.strip()
    assert not atlas.validate_dive(doc)
    monkeypatch.setenv("ISSUE_NUM", "8")
    pr_body = tmp_path / "pr.md"
    pr_body.write_text("## 연구 결과와 독립 검증 보고", encoding="utf-8")
    result_review.label(pr_body)
    report = pr_body.read_text(encoding="utf-8")
    assert "새 관점" in report and "미완료" in report and "미검증" in report
    analysis = base / "analysis.json"
    probing.save(analysis, probing.read(analysis) | {"generated_at": "2026-12-18"})
    atlas.git("-c", "user.name=Test", "-c", "user.email=test@example.org", "commit", "--no-gpg-sign", "-qam", "partial")
    pr = atlas.api("repos/example/demo/pulls/9")
    pr["merge_commit_sha"] = atlas.git("rev-parse", "HEAD")
    model = atlas.snapshot("example/demo")
    assert "새 관점" in atlas.render(model)
    assert atlas.final_report("example/demo", 9, tmp_path / "final") == 8
    html = (tmp_path / "final/index.html").read_text(encoding="utf-8")
    assert "새 관점" in html and "미완료" in html and "HIDDEN" not in html
    if shutil.which("node"):
        script = """
const assert = require('node:assert/strict'), elements = {};
const document = {getElementById: id => elements[id] ??= {value:'0'}, addEventListener(){}};
document.getElementById('data').textContent = PAYLOAD;
""".replace("PAYLOAD", json.dumps(html.split('id="data">')[1].split("</script>")[0]))
        script += html.split("<script>")[1].split("</script>")[0]
        script += """
for (let i=0; i<6; ++i) assert(report(i).length > 0);
assert(report(1).includes('새 관점') && report(1).includes('A &amp; B') && report(1).includes('미완료'));
"""
        subprocess.run([shutil.which("node")], input=script.encode(), check=True)
    for change in ({"markdown": "<script>이것은 삽입입니다.</script>"}, {"sources": [{"url": "https://other.invalid", "label": "다른 논문"}]}):
        with pytest.raises(ValueError):
            atlas.validate_sections(doc | change)
