import json
import subprocess
from pathlib import Path

import pytest
import yaml

from harness.recommend import result_review as review
from harness.core.pr_report import result_pr_body
from harness.recommend.scaffold import scaffold_workflows


@pytest.fixture
def inputs():
    return (
        {"reference_paper": "pubmed:123", "comparisons": [{"column": "sex", "values": ["F", "PRIVATE"]}],
         "planned_model": {"name": "none", "runtime": "none"}, "research_question": "PRIVATE"},
        {"id": "pubmed:123", "url": "https://pubmed.ncbi.nlm.nih.gov/123/",
         "abstract": "We studied radiographs grouped by sex.", "authors": ["PRIVATE"]},
        {"disclosure_status": "publishable", "evidence": [{"source_ref": "research/queries/approved.sql"}],
         "query_results": [{"query_name": "approved", "params": {},
         "rows": [{"comparison_group": "PRIVATE", "n_records": 4}]}], "data_sha256": "PRIVATE"},
        {"status": "not_applicable", "runtime": "none", "model": {"name": "none"},
         "disclosure_status": "not_run", "conditions": [], "limitations": ["PRIVATE"]},
    )


def test_minimal_input_and_model(inputs):
    request = review.evidence(*inputs)
    assert "PRIVATE" not in json.dumps(request)
    assert request["counts"] == [{"group": "G2", "n_records": 4}]
    assert request["model"] == "none" and not request["conditions"]
    inputs[0]["planned_model"].update(name="PRIVATE", runtime="github-actions-cpu")
    inputs[3].update(status="completed", runtime="github-actions-cpu", model={"name": "PRIVATE"},
                     disclosure_status="publishable", conditions=[
                         {"name": "전체", "n_records": 4, "metrics": {"accuracy": 0.75, "positive_rate": 0.25,
                                                                  "sensitivity": 0, "specificity": 1}},
                         {"name": "sex=PRIVATE", "n_records": 4, "metrics": {"accuracy": 0.75, "positive_rate": 0.25,
                                                                           "sensitivity": 0, "specificity": 1}}])
    request = review.evidence(*inputs)
    assert "PRIVATE" not in json.dumps(request)
    assert request["conditions"][1]["group"] == "G2"
    assert request["conditions"][1]["metrics"]["accuracy"] == 0.75
    inputs[3]["conditions"][0]["metrics"]["patient_id"] = 123
    with pytest.raises(ValueError):
        review.evidence(*inputs)


def test_requested_count_display_uses_only_returned_groups(tmp_path):
    review.save(tmp_path / "probing.json", {"answer": {"visual": "그룹별 건수와 비율을 함께 표시합니다."}})
    review.save(tmp_path / "plan.json", {"comparisons": [{"values": ["F", "M"]}]})
    rows = [{"comparison_group": "F", "n_records": 3}, {"comparison_group": "M", "n_records": 1}]
    analysis = {"disclosure_status": "publishable", "query_results": [{"query_name": "demo_cohort_by_sex", "rows": rows}]}
    review.save(tmp_path / "analysis.json", analysis)
    table = review.count_display(tmp_path)
    assert "3 / 4" in table and "75.0%" in table and "25.0%" in table
    rows[0]["n_records"] = rows[1]["n_records"] = 0
    review.save(tmp_path / "analysis.json", analysis)
    assert "계산 불가" in review.count_display(tmp_path)
    review.save(tmp_path / "analysis.json", analysis | {"disclosure_status": "withheld"})
    assert not review.count_display(tmp_path)


@pytest.mark.parametrize("change", [{"disclosure_status": "withheld"}, {"query_results": []},
                                    {"evidence": [{"source_ref": "other"}]},
                                    {"query_results": [{"query_name": "approved", "params": {},
                                                        "rows": [{"patient_id": 7, "n_records": 1}]}]}])
def test_no_unapproved_rows(inputs, change):
    inputs[2].update(change)
    with pytest.raises(ValueError):
        review.evidence(*inputs)


def test_bound_findings(inputs):
    request = review.evidence(*inputs) | {"fingerprint": "a" * 64}
    answer = {"id": "pubmed:123", "url": inputs[1]["url"], "fingerprint": request["fingerprint"],
              "quote": "radiographs grouped by sex", "counts": request["counts"], "conditions": [],
              "findings": {k: {"status": "uncertain", "reason": "초록만으로는 확인할 수 없습니다"} for k in review.TOPICS}}
    text = review.render(request, answer, "b" * 40)
    assert "판단 보류" in text and "b" * 40 in text and "통과" not in text
    for change in ({"quote": "made up text here"}, {"counts": []}, {"conditions": [{}]}, {"fingerprint": "old"}, {"url": "wrong"},
                   {"findings": {}}, {"passed": True}, {"findings": answer["findings"] | {
                       "numbers": {"status": "ok", "reason": "이메일 test@example.org"}}}):
        with pytest.raises(ValueError):
            review.render(request, answer | change, "b" * 40)


def test_generated_review_is_separate(tmp_path):
    config = tmp_path / "config.json"
    config.write_text("{}")
    scaffold_workflows(config, root=tmp_path)
    workflows = tmp_path / ".github/workflows"
    run = yaml.safe_load((workflows / "research-run.yml").read_text(encoding="utf-8"))["jobs"]
    job = run["result_review"]
    assert "run" in job["needs"] and "result-review.lock.yml" in str(job)
    assert "fetch-data" not in str(job) and "pr merge" not in str(job)
    assert "result_review" not in str(run["run"].get("needs"))
    assert "result_review label" in str(run["run"])
    assert "result_review check-public" in str(run["run"])
    assert "result_review check-public" in (workflows / "research-report.yml").read_text(encoding="utf-8")
    assert "result_review label" in (workflows / "research-report.yml").read_text(encoding="utf-8")
    lock = Path(__file__).resolve().parents[2] / ".github/workflows/result-review.lock.yml"
    compiled = yaml.safe_load(lock.read_text(encoding="utf-8"))
    assert "actions/checkout" not in str(compiled["jobs"]["agent"])
    assert "result-input-" in str(compiled) and "ai-verification.json" in str(compiled)


def test_code_check_is_not_ai_review(tmp_path):
    path = tmp_path / "pr.md"
    path.write_text(result_pr_body({}, verification={"passed": True}), encoding="utf-8")
    review.label(path)
    text = path.read_text(encoding="utf-8")
    assert "코드 검사 결과: PASS" in text and "미검토" in text and "독립 검증 결과" not in text


def test_snapshot_rejects_changed_result_but_not_paper_only_update(inputs, tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    for k, v in {"REPOSITORY": "o/r", "RUN_ID": "12", "RUN_ATTEMPT": "1"}.items():
        monkeypatch.setenv("GITHUB_" + k, v)

    def git(*args):
        return subprocess.check_output(["git", *args], text=True).strip()

    def commit():
        git("add", "research")
        git("commit", "--no-gpg-sign", "-qm", "fixture")
        return git("rev-parse", "HEAD")

    git("init", "-q")
    git("config", "user.name", "Test")
    git("config", "user.email", "test@example.org")
    git("remote", "add", "origin", ".")
    plan, paper, analysis, execution = inputs
    base = Path("research/analysis/8")
    base.mkdir(parents=True)
    history = Path("research/recommended/2026-01-01")
    history.mkdir(parents=True)
    review.save(history / "candidates.json", {"candidates": [paper | {"title": "Public study"}]})
    review.save(review.CONFIG, {"query_name": "approved"})
    plan["comparisons"][0]["name"] = "group"
    plan["planned_model"]["is_substitute"] = False
    review.save(base / "plan.json", plan | {"issue_number": 8, "created_at": "2026-01-01", "record_unit": "영상",
                "metrics": ["건수"], "limitations": ["집계만 확인합니다"], "cannot_conclude": ["인과관계 미확인"],
                "cohort_criteria": {"inclusion": ["전체"], "exclusion": []}})
    review.save(base / "probing.json", {"answer": {"url": paper["url"]}})
    analysis["query_results"][0]["summary"] = "1행"
    analysis["evidence"][0]["claim"] = "승인 조회"
    analysis.pop("data_sha256")
    review.save(base / "analysis.json", analysis | {"issue_number": 8, "generated_at": "2026-01-01",
                "verdict": "applicable", "verdict_reason": "승인 집계 완료",
                "model_request": {"required": False, "target_runtime": "none", "conditions": []}})
    execution["model"].update(version="0.0.0", is_substitute=False)
    review.save(base / "execution-result.json", execution | {"issue_number": 8, "executed_at": "2026-01-01",
                                                           "delivery": "artifact"})
    review.save(base / "verification.json", {"issue_number": 8, "verified_at": "2026-01-01",
                "target_file": "research/analysis/8/analysis.json", "passed": True, "blocking_issues": [],
                "checks": [{"id": "v-scope", "category": "scope_compliance", "passed": True, "detail": "확인"}]})
    review.check_public_result("8")
    original_analysis = review.read(base / "analysis.json")
    changed = review.read(base / "analysis.json")
    changed["query_results"][0]["rows"][0]["score"] = 0.75
    review.save(base / "analysis.json", changed)
    with pytest.raises(ValueError):
        review.check_public_result("8")
    review.save(base / "analysis.json", original_analysis)
    sha = commit()
    review.save(base / "paper-dive.json", {"text": "PRIVATE"})
    updated = commit()
    git("update-ref", "refs/pull/9/head", updated)
    head = {"repo": {"full_name": "o/r"}, "ref": "research/result-8-12", "sha": updated}
    original = subprocess.check_output

    def local(args, **kwargs):
        if args[0] == "gh":
            return json.dumps({"state": "open", "base": {"ref": "main"}, "head": head,
                               "user": {"login": "github-actions[bot]"}})
        return original(args, **kwargs)

    monkeypatch.setattr(subprocess, "check_output", local)
    request, current = review.snapshot("8", "9", sha)
    assert current == updated and "PRIVATE" not in json.dumps(request)
    monkeypatch.setenv("GITHUB_RUN_ATTEMPT", "2")
    assert review.snapshot("8", "9", sha)[0]["fingerprint"] != request["fingerprint"]
    review.save(base / "analysis.json", {"changed": True})
    head["sha"] = commit()
    git("update-ref", "refs/pull/9/head", head["sha"])
    with pytest.raises(subprocess.CalledProcessError):
        review.snapshot("8", "9", sha)
