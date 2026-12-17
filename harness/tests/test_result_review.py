import hashlib
import json
import shutil
import subprocess
from pathlib import Path

import pytest
import yaml

from harness.recommend import result_review as review
from harness.core.pr_report import result_pr_body
from harness.recommend.scaffold import scaffold_workflows


@pytest.mark.skipif(not shutil.which("bash"), reason="실행 틀은 Bash 사용")
@pytest.mark.parametrize("case", ["success", "lost", "absent"])
def test_single_result_creation(tmp_path, case):
    config = tmp_path / "config.json"
    config.write_text("{}")
    scaffold_workflows(config, root=tmp_path)
    steps = yaml.safe_load((tmp_path / ".github/workflows/research-run.yml").read_bytes())["jobs"]["run"]["steps"]
    script, = [s["run"] for s in steps if s.get("id") == "report"]
    command = script[script.index("if ! PR_URL="):script.index('PR_NUM="${PR_URL')]
    stub = """
    set -e
    gh() {
      echo "$1 $2" >&2
      if [ "$2" = create ]; then [ "$1_CASE" = success ] || return 1; fi
      if [ "$1_CASE" != absent ]; then echo https://github.com/o/r/pull/7; fi
    }
    """.replace("$1_CASE", case)
    result = subprocess.run([shutil.which("bash"), "-c", stub + command + 'echo "$PR_URL"'], capture_output=True)
    assert result.stderr.count(b"pr create") == 1
    assert result.stderr.count(b"pr list") == int(case != "success")
    assert (result.returncode == 0) == (case != "absent")
    assert (b"/pull/7" in result.stdout) == (case != "absent")


@pytest.mark.parametrize("first", ["paper-only.lock.yml", "result-review.lock.yml"])
@pytest.mark.parametrize("job", ["run", "publish"])
def test_generated_result_waits_for_both(tmp_path, monkeypatch, first, job):
    from concurrent.futures import ThreadPoolExecutor
    from threading import Event
    from harness.recommend import result_preflight as pre
    from harness.recommend.scaffold import standard_run

    steps = yaml.safe_load(standard_run({"query_name": "demo_cohort_by_age"}))["jobs"][job]["steps"]
    ready, release = Event(), Event()
    events = []

    def receive(root, mode, temp):
        if mode != first:
            assert release.wait(5)
        events.append(mode)
        ready.set()
        return {}

    def execute():
        for step in steps:
            script = step.get("run", "")
            if "result_preflight collect" in script:
                pre.collect("repos/o/r", tmp_path, tmp_path)
            events.extend(["create"] * script.count("gh pr create"))

    monkeypatch.setenv("GITHUB_SHA", "a" * 40)
    monkeypatch.setattr(pre, "receive", receive)
    monkeypatch.setattr(pre, "request", lambda base: {})
    monkeypatch.setattr(pre, "apply_paper", lambda *args: events.append("validated paper"))
    monkeypatch.setattr(review, "render", lambda *args: events.append("validated review"))
    with ThreadPoolExecutor(max_workers=1) as pool:
        pending = pool.submit(execute)
        assert ready.wait(5)
        assert events[0] == first and "create" not in events and not pending.done()
        release.set()
        pending.result(timeout=5)
    assert events[-1] == "create" and events.count("create") == 1
    assert set(events[:-1]) == {"paper-only.lock.yml", "result-review.lock.yml", "validated review", "validated paper"}


@pytest.mark.parametrize("demo", [True, False])
def test_parallel_preflight_failure_is_demo_only(tmp_path, monkeypatch, demo):
    from threading import Barrier
    from harness.recommend import result_preflight as pre

    barrier = Barrier(2, timeout=5)
    monkeypatch.setenv("RESULT_DEMO", str(demo).lower())
    monkeypatch.setenv("GITHUB_SHA", "a" * 40)

    def receive(root, workflow, temp):
        barrier.wait()
        if workflow.startswith("paper"):
            raise TimeoutError
        return {"answer": "checked"}

    monkeypatch.setattr(pre, "receive", receive)
    monkeypatch.setattr(pre, "request", lambda base: {})
    monkeypatch.setattr(review, "render", lambda *args: "review")
    if demo:
        pre.collect("repos/o/r", tmp_path, tmp_path)
        assert review.read(tmp_path / "checked-review.json") == {"answer": "checked"}
    else:
        with pytest.raises(TimeoutError):
            pre.collect("repos/o/r", tmp_path, tmp_path)


@pytest.mark.parametrize("workflow,name", [("paper-only", "paper.json"), ("result-review", "ai-verification.json")])
def test_upload_command_uses_named_path(workflow, name):
    source = Path(__file__).resolve().parents[2] / ".github/workflows" / f"{workflow}.md"
    _, config, prompt = source.read_text(encoding="utf-8").split("---", 2)
    upload = yaml.safe_load(config)["safe-outputs"]["upload-artifact"]
    assert upload["allowed-paths"] == [name] and upload["max-uploads"] == 1
    assert prompt.count("safeoutputs upload_artifact") == 1
    assert f"`safeoutputs upload_artifact --path {name}`" in prompt


def test_bundle_checks_real_inputs_without_modifying_plan(tmp_path, monkeypatch):
    from harness.recommend import result_gate as gate, probing
    from harness.core.bundle import BundleError, scan_for_identifiers

    monkeypatch.chdir(tmp_path)
    base = Path("research/analysis/8")
    base.mkdir(parents=True)
    probing.PROFILE.parent.mkdir()
    query = Path("research/queries/approved.sql")
    query.parent.mkdir()
    query.write_bytes(b"SELECT 1")
    review.save(review.CONFIG, {"query_name": "approved", "fixed_model": {"name": "none", "target": "none"}})
    for i in range(100000):
        data = json.dumps({"n_records": i}).encode()
        if scan_for_identifiers(hashlib.sha256(data).hexdigest()):
            break
    probing.PROFILE.write_bytes(data)
    inputs = {p.as_posix(): hashlib.sha256(p.read_bytes()).hexdigest() for p in (review.CONFIG, probing.PROFILE, query)}
    path = base / "plan.json"
    plan = {"issue_number": 8, "approval_basis": {"inputs": inputs}}
    review.save(path, plan)
    original = path.read_bytes()
    assert scan_for_identifiers(original.decode())
    gate.bundle(base, tmp_path / "out")
    assert path.read_bytes() == original and (tmp_path / "out/index.html").is_file()
    assert (tmp_path / "out/data-profile.json").is_file()
    assert (tmp_path / "out/report.md").is_file()
    for change in ({"inputs": inputs | {probing.PROFILE.as_posix(): "a" * 64}},
                   {"inputs": inputs | {"other": "a" * 64}},
                   {"question": inputs[probing.PROFILE.as_posix()]}, {"question": "user@example.org"}):
        review.save(path, {"issue_number": 8, "approval_basis": {"inputs": inputs, **change}})
        with pytest.raises((gate.GateError, BundleError)):
            gate.bundle(base, tmp_path / "bad")
        assert not (tmp_path / "bad").exists()


@pytest.mark.parametrize("embedded", [False, True])
def test_generated_privacy_scan_only_trusts_recomputed_basis(tmp_path, monkeypatch, embedded):
    from harness.recommend import result_gate as gate
    from harness.recommend.scaffold import standard_run
    from harness.core.bundle import scan_for_identifiers

    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("ISSUE_NUM", "8")
    monkeypatch.setenv("GITHUB_ENV", str(tmp_path / "env"))
    base = Path("research/analysis/8")
    base.mkdir(parents=True)
    query = Path("research/queries/demo_cohort_by_sex.sql")
    query.parent.mkdir()
    query.write_text("SELECT 1")
    cfg = {"query_name": query.stem, "fixed_model": {"name": "none", "target": "none"}}
    review.save(review.CONFIG, cfg)
    history = Path("research/recommended/2026-01-01")
    history.mkdir(parents=True)
    paper = {"id": "pubmed:123", "url": "https://pubmed.ncbi.nlm.nih.gov/123/", "title": "Demo", "abstract": "Public study"}
    review.save(history / "candidates.json", {"candidates": [paper]})
    review.save(base / "plan.json", {"issue_number": 8, "reference_paper": paper["id"]})
    review.save(base / "analysis.json", {"query_results": [{"query_name": query.stem}]})
    digest = next(h for i in range(100000) if scan_for_identifiers(h := hashlib.sha256(str(i).encode()).hexdigest()))
    basis = {"request_hash": digest, "issue_hash": digest, "inputs": {"research/config.json": digest}}
    key = "approval_basis" if embedded else "basis"
    path = base / ("plan.json" if embedded else "probing.json")
    if embedded:
        basis.update(url=paper["url"], build_sha="a" * 40)
        probe = review.read(path) | {key: basis}
    else:
        probe = {key: basis, "answer": {"url": paper["url"]}}
    review.save(path, probe)
    assert scan_for_identifiers(path.read_text())
    monkeypatch.setenv("APPROVED_INPUTS", gate.approval_digest(base))
    jobs = yaml.safe_load(standard_run(cfg))["jobs"]
    code = next(s["run"] for s in jobs["publish"]["steps"] if s.get("id") == "checks")
    exec(code.split("<<'PY'\n")[1].rsplit("\nPY", 1)[0], {})
    assert review.read(base / "verification.json")["passed"]
    review.save(base / "analysis.json", {"query_results": [{"query_name": "other"}]})
    with pytest.raises(gate.GateError, match="SCOPE"):
        exec(code.split("<<'PY'\n")[1].rsplit("\nPY", 1)[0], {})
    assert not review.read(base / "verification.json")["passed"]
    review.save(path, probe | {key: basis | {"request_hash": "a" * 64}})
    with pytest.raises(ValueError, match="BINDING"):
        gate.privacy_scan(base)
    for invalid in ({"issue_hash": "A" * 64}, {"request_hash": 1}, {"inputs": {"file": "a" * 63}}):
        review.save(path, probe | {key: basis | invalid})
        monkeypatch.setenv("APPROVED_INPUTS", gate.approval_digest(base))
        with pytest.raises(ValueError, match="BINDING"):
            gate.privacy_scan(base)
    for field in ("question", "other"):
        review.save(path, probe | {key: basis | {field: digest}})
        monkeypatch.setenv("APPROVED_INPUTS", gate.approval_digest(base))
        with pytest.raises(ValueError, match="PRIVACY"):
            gate.privacy_scan(base)
    review.save(path, probe | {"answer": {"url": paper["url"], "visual": "a@example.org"}})
    monkeypatch.setenv("APPROVED_INPUTS", gate.approval_digest(base))
    with pytest.raises(ValueError, match="PRIVACY"):
        gate.privacy_scan(base)
    log = (tmp_path / "env").read_text(encoding="utf-8")
    assert "a@example.org" not in log and digest not in log


def test_public_resume_revalidates_same_run_only(tmp_path, monkeypatch):
    from harness.recommend import result_gate as gate
    from harness.demo_model import baseline
    from harness.recommend.scaffold import standard_run

    monkeypatch.chdir(tmp_path)
    for name, value in {"GITHUB_REPOSITORY": "o/r", "GITHUB_RUN_ID": "22", "GITHUB_SHA": "a" * 40,
                        "ISSUE_NUM": "8", "GITHUB_ENV": "env"}.items():
        monkeypatch.setenv(name, value)
    base = Path("research/analysis/8")
    base.mkdir(parents=True)
    cfg = {"query_name": "demo_cohort_by_sex", "fixed_model": {"name": baseline.MODEL_NAME, "target": "github-actions-cpu"}}
    review.save(review.CONFIG, cfg)
    plan = {"issue_number": 8, "reference_paper": "pubmed:123", "comparisons": [{"column": "sex", "values": ["F", "M"]}],
            "planned_model": {"name": baseline.MODEL_NAME, "runtime": "github-actions-cpu", "is_substitute": True}}
    review.save(base / "plan.json", plan)
    review.save(base / "probing.json", {"answer": {"url": "https://pubmed.ncbi.nlm.nih.gov/123/"}})
    data = {"generated": "2026-12-17T01:00:00+00:00", "executed": "2026-12-17T01:00:01+00:00",
            "rows": [{"comparison_group": "F", "n_records": 4}],
            "conditions": [{"name": name, "n_records": n, "metrics": dict.fromkeys(review.METRICS, 0.5 if n else None)}
                           for name, n in (("전체", 4), ("sex=F", 4), ("sex=M", 0))]}
    docs = gate.expand(plan, data)
    for key, doc in docs.items():
        review.save(base / key, doc)
    saved, digest = gate.pack(base)
    assert gate.unpack(base, saved, digest) == docs
    with pytest.raises(ValueError, match="MODEL"):
        gate.validated(base, data | {"conditions": data["conditions"][:1]})
    for name in ("GITHUB_SHA", "GITHUB_RUN_ID", "GITHUB_REPOSITORY"):
        with monkeypatch.context() as m:
            m.setenv(name, "changed")
            with pytest.raises(ValueError, match="CHECKPOINT"):
                gate.unpack(base, saved, digest)
    for payload in ("", saved + "x"):
        with pytest.raises(ValueError, match="CHECKPOINT"):
            gate.unpack(base, payload, digest)
    for change in ({"query_results": [{"rows": [{"score": 0.2}]}]}, {"verdict_reason": "임의 문구"}):
        review.save(base / "analysis.json", docs["analysis.json"] | change)
        with pytest.raises(ValueError):
            gate.pack(base)
    jobs = yaml.safe_load(standard_run(cfg))["jobs"]
    assert "fetch-data" not in str(jobs["publish"])
    assert [s["with"]["path"] for s in jobs["publish"]["steps"] if "upload-artifact" in s.get("uses", "")] == [
        "${{ runner.temp }}/public.json", "${{ runner.temp }}/request.json"]
    assert "probing verify" in str(jobs["publish"]) and "result_gate restore" in str(jobs["publish"])
    assert "result_review check-public" in str(jobs["publish"])
    assert "자동으로 한 번 다시 시도" not in str(jobs)
    assert "Re-run failed jobs" in str(jobs["publish"])


def test_failure_comment_distinguishes_missing_outputs_and_deduplicates(tmp_path):
    bash = shutil.which("bash")
    if not bash:
        pytest.skip("bash 필요")
    script = Path("harness/recommend/result-failure.sh").read_text(encoding="utf-8")
    shell = """
set -e
RUNNER_TEMP=. GITHUB_RUN_ID=22 GITHUB_RUN_ATTEMPT=2 FAIL_ISSUE=8
ANALYZED=true RECOVERABLE=true
gh() {
  if [ "$1" = api ]; then
    if [ -f posted ]; then sed -n '2p' posted; fi
  else
    cat failure.md >> posted
  fi
}
"""
    for i, error in enumerate(("", "CHECKPOINT: missing")):
        for _ in range(2):
            subprocess.run([bash, "-e"], cwd=tmp_path, check=True,
                           input=(shell + f"GATE_ERROR='{error}'\n" + script).encode())
        text = (tmp_path / "posted").read_text(encoding="utf-8")
        assert text.count("research-run-failure:22:2:verification") == 1
        assert ("Re-run failed jobs" in text) == (i == 0)
        assert "/retry" not in text and "Research run" in text
        (tmp_path / "posted").unlink()


def test_generated_failure_summary_precedes_issue_api_and_redacts_details(tmp_path):
    from harness.recommend.scaffold import standard_run

    bash = shutil.which("bash")
    if not bash:
        pytest.skip("bash 필요")
    jobs = yaml.safe_load(standard_run({"query_name": "demo_cohort_by_sex",
                                       "fixed_model": {"name": "none", "target": "none"}}))["jobs"]
    script = jobs["publish"]["steps"][-1]["run"]
    shell = """RUNNER_TEMP=. GITHUB_STEP_SUMMARY=summary GITHUB_RUN_ID=22 GITHUB_RUN_ATTEMPT=2
ANALYZED=true RECOVERABLE=true FAIL_ISSUE=8 STAGE="논문 정보와 자동 검사"
GATE_ERROR="PRIVACY: HIDDEN@example.org"
gh() { if [ "$1" = api ]; then test -s summary; else cat failure.md > posted; fi; }
"""
    subprocess.run([bash, "-e"], cwd=tmp_path, check=True,
                   input=(shell + script[script.index("PHASE=execution"):]).encode())
    for name in ("summary", "posted"):
        text = (tmp_path / name).read_text(encoding="utf-8")
        assert "PRIVACY" in text and "식별" in text and "HIDDEN" not in text
        assert "Re-run failed jobs" not in text and "모델 단계 완료" in text


def test_publication_rechecks_main_issue_and_existing_pr(monkeypatch, tmp_path):
    from harness.recommend import result_gate as gate

    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("GITHUB_REPOSITORY", "o/r")
    monkeypatch.setenv("GITHUB_SHA", "a" * 40)
    monkeypatch.setenv("GITHUB_ENV", "env")
    ref, issue, prs = {"object": {"sha": "a" * 40}}, {"state": "open"}, []
    monkeypatch.setattr(gate.run_followup, "api", lambda p: issue if p.endswith("/issues/8") else ref)
    monkeypatch.setattr(gate.run_followup, "pages", lambda p: [prs])
    gate.available("8", start=True)
    prs.append({"head": {"ref": "research/result-8-23", "repo": {"full_name": "o/r"}}})
    with pytest.raises(ValueError, match="EXISTING"):
        gate.available("8", start=False)
    issue["state"] = "closed"
    with pytest.raises(ValueError, match="ISSUE"):
        gate.available("8", start=False)
    ref["object"]["sha"] = "b" * 40
    with pytest.raises(ValueError, match="VERSION"):
        gate.available("8", start=False)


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
    review.render(request, answer | {"quote": "radiographs\ngrouped  by sex"}, "b" * 40)
    assert "판단 보류" in text and "b" * 40 in text and "통과" not in text
    nested = dict(answer)
    nested["paper"] = {k: nested.pop(k) for k in ("id", "url")}
    assert review.render(request, nested, "b" * 40) == text
    for invalid in (nested | {"id": answer["id"]}, nested | {"url": "wrong"},
                    nested | {"paper": nested["paper"] | {"abstract": "extra"}},
                    nested | {"paper": nested["paper"] | {"url": "wrong"}}, nested | {"paper": None}):
        with pytest.raises(ValueError):
            review.render(request, invalid, "b" * 40)
    reason = nested["findings"]["sources"]
    reason["reason"] = "수치 근거는 승인 조회뿐이다."
    assert reason["reason"] in review.render(request, nested, "b" * 40)
    for invalid_reason in ("승인 조회 결과를 최종 승인합니다", "검토가 끝나 승 인 완료입니다",
                           "검증을 통과했습니다", "연구를 병합해 주세요", "승인 조회 a@example.org"):
        reason["reason"] = invalid_reason
        with pytest.raises(ValueError):
            review.render(request, nested, "b" * 40)
    with pytest.raises(review.ReviewError, match="중복"):
        json.loads('{"paper":{"id":"x","id":"y"}}', object_pairs_hook=review.unique_fields)
    reason["reason"] = "초록만으로는 확인할 수 없습니다"
    assert "미검증" in review.render(request, answer | {"quote": "AI paraphrase"}, "b" * 40)
    for change in ({"quote": "name@example.org"}, {"counts": []}, {"conditions": [{}]}, {"fingerprint": "old"}, {"url": "wrong"},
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
    assert "inputs.review_pr == ''" in run["resolve"]["if"]
    assert "inputs.review_pr != ''" in job["if"] and "needs.resolve.result == 'skipped'" in job["if"]
    assert "probing verify" in str(job) and "fetch-depth" in str(job)
    assert "result_review label" in str(run["run"])
    assert "result_review check-public" in str(run["run"])
    assert "result_review check-public" in (workflows / "research-report.yml").read_text(encoding="utf-8")
    assert "result_review label" in (workflows / "research-report.yml").read_text(encoding="utf-8")
    assert "result_gate bundle" in (workflows / "research-report.yml").read_text(encoding="utf-8")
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


def test_review_only_uses_original_bot_commit_not_current_head(monkeypatch):
    monkeypatch.setenv("REVIEW_PR", "16")
    monkeypatch.setenv("GITHUB_SHA", "current")
    sha = "a" * 40
    run = {"path": ".github/workflows/research-run.yml", "head_branch": "main",
           "head_repository": {"full_name": "o/r"}, "status": "completed", "conclusion": "failure",
           "event": "workflow_dispatch", "display_title": "Research run #8", "head_sha": "original"}
    first = {"author": {"login": "github-actions[bot]"}, "sha": sha, "parents": [{"sha": "original"}]}
    files = [{"filename": f"research/analysis/8/{name}.json", "status": "added"}
             for name in ("analysis", "execution-result", "verification", "paper-dive")]
    main = {"sha": "current"}
    monkeypatch.setattr(review, "api", {"repos/o/r/actions/runs/22": run,
                        "repos/o/r/pulls/16/commits?per_page=1": [first], "repos/o/r/git/ref/heads/main": {"object": main},
                        f"repos/o/r/commits/{sha}": {"files": files}}.__getitem__)
    args = ("o/r", "8", "16", "research/result-8-22")
    assert review.retry_source(*args) == sha
    for obj, key, value in ((main, "sha", "moved"), (first, "parents", [{"sha": "wrong"}]),
                            (run, "display_title", "Research run #80"), (files[0], "status", "modified")):
        with monkeypatch.context() as m:
            m.setitem(obj, key, value)
            with pytest.raises(review.ReviewError):
                review.retry_source(*args)


@pytest.mark.parametrize("embedded", [False, True])
def test_snapshot_rejects_changed_result_but_not_paper_only_update(inputs, tmp_path, monkeypatch, embedded):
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
    if embedded:
        plan["approval_basis"] = {"url": paper["url"], "issue_hash": "a" * 64, "request_hash": "b" * 64,
                                  "history": (history / "candidates.json").as_posix(), "query": "approved",
                                  "inputs": {"research/config.json": "c" * 64}, "question": "PRIVATE", "focus": "", "extra": ""}
    else:
        review.save(base / "probing.json", {"answer": {"url": paper["url"]}})
    review.save(base / "plan.json", plan | {"issue_number": 8, "created_at": "2026-01-01", "record_unit": "영상",
                "metrics": ["건수"], "limitations": ["집계만 확인합니다"], "cannot_conclude": ["인과관계 미확인"],
                "cohort_criteria": {"inclusion": ["전체"], "exclusion": []}})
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
    from harness.recommend import result_preflight

    monkeypatch.setenv("GITHUB_SHA", "d" * 40)
    preflight = result_preflight.request(base)
    assert preflight["paper"]["url"] == paper["url"] and "PRIVATE" not in json.dumps(preflight)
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
