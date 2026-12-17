import json
import shutil
import subprocess
from pathlib import Path

import pytest
import yaml

from harness.recommend import atlas, run_followup
from harness.recommend.run_followup import DEMO_BLOB, check_repository
from harness.recommend.scaffold import scaffold_workflows
from harness.tests.test_paper_dive import _ai_dive


def sample():
    papers = [{"id": f"pubmed:{i}", "title": f"영상 연구 {i}", "venue": "Journal", "year": 2026,
               "url": f"https://pubmed.ncbi.nlm.nih.gov/{i}/", "abstract": "공개 초록",
               "review": {"introduction": "치료 후 변화 연구", "reason": "비교 기준 관련성"}} for i in range(1, 24)]
    return [(5, "2026-12-16", {"candidates": papers})]


def test_real_links_limit_and_no_private_fields():
    batches = sample()
    batches[0][2]["candidates"][0].update(abstract="", patient_key="HIDDEN")
    rows = atlas.candidates(batches, "https://github.com/o/r")
    assert len(rows) == 20 and not rows[0]["request"] and "HIDDEN" not in json.dumps(rows)
    assert "candidate_id=pubmed%3A2" in rows[1]["request"] and "focus_question" not in rows[1]["request"]
    assert rows[1]["date"] == "2026-12-16" and rows[1]["reason"] == "비교 기준 관련성"
    batches[0][2]["candidates"][1]["title"] = "name@example.org"
    with pytest.raises(ValueError):
        atlas.candidates(batches, "https://github.com/o/r")


def test_only_confirmed_demo(tmp_path):
    ref = Path("data/demo/data-source.json")
    assert atlas.synthetic(ref)
    assert not atlas.synthetic(tmp_path / "missing")
    path = tmp_path / "spec.json"
    spec = json.loads(ref.read_bytes())
    for patch in ({"type": "csv"}, {"demo": {}}, {"approval": "unknown"}):
        path.write_text(json.dumps(spec | patch))
        assert not atlas.synthetic(path)


def test_public_demo_requires_exact_source_and_separate_public_deploy(monkeypatch):
    root = "repos/example/demo"
    source = root + "/contents/data/data-source.json?ref=main"
    project = {"private": False, "visibility": "public", "has_pages": False}
    info = {root: project, source: {"sha": DEMO_BLOB}}
    assert check_repository(root, info.__getitem__) is False
    enabled = info | {root: project | {"has_pages": True},
                      root + "/pages": {"public": True, "build_type": "workflow"}}
    assert check_repository(root, enabled.__getitem__) is False
    for site in ({"public": False, "build_type": "workflow"}, {"public": True, "build_type": "legacy"}, {}):
        with pytest.raises(ValueError):
            check_repository(root, (enabled | {root + "/pages": site}).__getitem__)
    monkeypatch.setenv("GITHUB_REPOSITORY", "example/demo")
    monkeypatch.setattr(run_followup, "api", enabled.__getitem__)
    monkeypatch.setattr(run_followup.sys, "argv", ["run_followup", "deploy"])
    with pytest.raises(ValueError, match="Pages"):
        run_followup.main()
    for patch in ({"private": None}, {"private": 0}, {"visibility": "internal"},
                  {"visibility": None}, {"has_pages": None}, {"has_pages": 0}):
        with pytest.raises(ValueError):
            check_repository(root, (info | {root: project | patch}).__getitem__)
    for key in project:
        with pytest.raises(ValueError):
            check_repository(root, (info | {root: {k: v for k, v in project.items() if k != key}}).__getitem__)
    for descriptor in ({}, {"sha": "other"}):
        with pytest.raises(ValueError):
            check_repository(root, (info | {source: descriptor}).__getitem__)
    with pytest.raises(KeyError):
        check_repository(root, {root: project}.__getitem__)


@pytest.mark.parametrize("name", ["recommend-review", "paper-only", "paper-probing", "paper-consult", "result-review"])
def test_checkout_free_reviews_check_public_source_before_download(name):
    root = Path(".github/workflows")
    source = (root / f"{name}.md").read_text(encoding="utf-8").split("---")[1]
    compiled = yaml.safe_load((root / f"{name}.lock.yml").read_bytes())
    steps = compiled["jobs"]["agent"]["steps"]
    download = next(i for i, step in enumerate(steps) if "actions/download-artifact@" in step.get("uses", "")
                    and "run-id" in step["with"])
    guard, = [step["run"] for step in steps[:download] if DEMO_BLOB in step.get("run", "")]
    assert guard == yaml.safe_load(source)["steps"][0]["run"]
    assert '.private == false and .visibility == "public"' in guard
    assert '.has_pages | type == "boolean"' in guard and ".has_pages == false" not in guard
    assert '.build_type == "workflow"' in guard and 'pages' in compiled["jobs"]["agent"]["permissions"]
    assert "contents/data/data-source.json?ref=main" in guard
    assert '.head_branch' in guard and '.status' in guard and '.path' in guard


@pytest.mark.parametrize("visibility", ["private", "internal"])
def test_private_pages_requires_pinned_demo_and_restricted_site(visibility):
    root = "repos/example/demo"
    source = root + "/contents/data/data-source.json?ref=main"
    site = root + "/pages"
    project = {"private": True, "visibility": visibility, "has_pages": True, "owner": {"type": "Organization"}}
    info = {root: project, source: {"sha": DEMO_BLOB},
            site: {"public": False, "build_type": "workflow"}}
    assert check_repository(root, info.get)
    offline = {root: project | {"has_pages": False}}
    if visibility == "internal":
        offline[source] = {"sha": DEMO_BLOB}
        with pytest.raises(ValueError):
            check_repository(root, (offline | {source: {"sha": "other"}}).__getitem__)
        with pytest.raises(ValueError):
            check_repository(root, (info | {root: project | {"owner": {"type": "User"}}}).__getitem__)
    assert not check_repository(root, offline.__getitem__)
    for key, patch in [(root, {"private": False}), (root, {"has_pages": None}), (root, {"visibility": None}),
                       (source, {"sha": "real"}), (source, {"sha": None}),
                       (site, {"public": True}), (site, {"public": None}), (site, {"build_type": "legacy"})]:
        with pytest.raises(ValueError):
            check_repository(root, (info | {key: info[key] | patch}).get)
    assert subprocess.check_output(["git", "hash-object", "data/demo/data-source.json"], text=True).strip() == DEMO_BLOB


def test_approved_result_only_and_hold():
    issue = {"number": 8, "state": "open"}
    bot = {"login": "github-actions[bot]"}
    pr = {"number": 9, "user": bot, "head": {"ref": "research/result-8-22", "repo": {"full_name": "o/r"}},
          "base": {"ref": "main"}, "state": "closed", "merged_at": "2026-12-16", "merge_commit_sha": "abc",
          "merged_by": {"type": "User"}}
    hold = [{"user": bot, "body": "<!-- research-plan-result:attempt:1 -->\n연구 계획 보류"}]
    assert atlas.stage(issue, [], hold)[0] == "보류"
    for reason, state in (("공개 논문 딥리서치와 근거 확인", "딥리서치 실패"), ("PR 생성 권한 없음", "권한 부족")):
        comment = {"user": bot, "body": f"<!-- research-plan-result:attempt:3 -->\n중단: {reason}"}
        assert atlas.stage(issue, [], [comment])[0] == state
        assert atlas.stage(issue, [], [comment | {"user": {"login": "other"}}])[0] == "요청 접수"
    restart = {"user": bot, "body": "<!-- research-plan-start:1:2 -->\n기존 조건 재개 요청"}
    assert atlas.stage(issue, [], [*hold, restart])[0] == "사전 조사 중"
    plan = pr | {"head": {"ref": "research/plan-8-21-1"}}
    assert atlas.stage(issue, [plan], [{"user": bot, "body": "### 연구 실행에 실패했습니다"}])[0] == "실행 실패"
    assert atlas.stage(issue, [pr | {"state": "open", "merged_at": None}], hold)[0] == "결과 검토"
    assert atlas.approved(pr, "o/r", 8)
    for patch in ({"merged_by": {"type": "Bot"}}, {"merged_at": None}, {"base": {"ref": "dev"}}):
        assert not atlas.approved(pr | patch, "o/r", 8)
    assert not atlas.approved(pr, "o/r", 80)


def test_plan_markers_follow_live_attempt_not_stale_comments(monkeypatch):
    issue = {"number": 8, "title": "[논문 분석 요청] HIDDEN", "state": "open"}
    bot = {"login": atlas.BOT}
    comments = [{"user": bot, "body": f"<!-- research-{key}:100:{attempt} -->\nHIDDEN"}
                for key, attempt in (("plan-start", 2), ("paper-start", 1))]
    run = {"id": 100, "run_attempt": 2, "status": "in_progress", "head_branch": "main",
           "head_repository": {"full_name": "o/r"}, "created_at": "2026-12-15"}

    def pages(path):
        if "workflows/" in path:
            return [{"workflow_runs": [run]}]
        return [[issue]] if "/issues?" in path else [comments] if "/comments?" in path else [[]]

    monkeypatch.setattr(atlas, "pages", pages)
    assert atlas.progress("repos/o/r", "o/r")[0][0]["status"] == "사전 조사 중"
    comments.append({"user": bot, "body": "<!-- research-paper-start:100:2 -->\nHIDDEN"})
    assert atlas.progress("repos/o/r", "o/r")[0][0]["status"] == "딥리서치 중"
    run.update(status="completed", conclusion="cancelled")
    assert atlas.progress("repos/o/r", "o/r")[0][0]["status"] == "중단"


def test_execution_requires_matching_run_and_attempt():
    issue = {"number": 8, "state": "open"}
    plan = {"head": {"ref": "research/plan-8-21-1"}, "state": "closed",
            "merged_at": "2026-12-13", "merge_commit_sha": "approved"}
    run = {"event": "push", "head_sha": "approved", "id": 22, "run_attempt": 1,
           "created_at": "2026-12-14", "status": "completed", "conclusion": "failure"}
    comment = {"user": {"login": atlas.BOT}, "body": "### 연구 실행에 실패했습니다\n"
               "<!-- research-run-failure:22:1:verification -->\nHIDDEN"}
    assert atlas.execution(issue, plan, [run | {"head_sha": "other"}]) is None
    manual = run | {"event": "workflow_dispatch", "display_title": "Research run #8", "id": 23,
                    "created_at": "2026-12-15", "status": "in_progress", "conclusion": None}
    assert atlas.execution(issue, plan, [manual, run]) == manual
    assert atlas.execution(issue, plan, [manual | {"display_title": "Research run #80"}]) is None
    assert atlas.stage(issue, [plan], [comment], run)[0] == "분석 완료 후 검증 보류"
    publication = comment | {"body": comment["body"].replace("verification", "publication")}
    assert "결과 게시" in atlas.stage(issue, [plan], [publication], run)[1]
    assert atlas.stage(issue, [plan], [comment], manual)[0] == "실행 중"
    assert atlas.stage(issue, [plan], [comment], run | {"run_attempt": 2})[0] == "실행 실패"
    assert atlas.stage(issue, [plan], [comment | {"user": {"login": "other"}}], run)[0] == "실행 실패"
    assert atlas.stage(issue | {"state": "closed"}, [plan], [comment], run)[0] == "중단"


def test_legacy_failure_requires_successful_query_and_model_in_same_attempt(monkeypatch):
    run = {"id": 22, "run_attempt": 2}
    steps = [{"name": name, "conclusion": "success"} for name in ("STEP 04a 승인 쿼리", "STEP 05 고정 모델")]
    steps.append({"name": "한국어 GATE 3 PR 본문 생성 및 Issue 안내 댓글", "conclusion": "failure"})

    def pages(path):
        assert "/runs/22/attempts/2/jobs?" in path
        return [{"jobs": [{"name": "run", "steps": steps}]}]

    monkeypatch.setattr(atlas, "pages", pages)
    assert atlas.analysis_completed("repos/o/r", run)
    steps[1]["conclusion"] = "skipped"
    assert not atlas.analysis_completed("repos/o/r", run)


def test_failure_guidance_is_bound_to_attempt_and_never_quotes_comments():
    run = {"id": 22, "run_attempt": 2, "status": "completed", "conclusion": "failure"}
    plan = {"state": "closed", "merged_at": "today", "head": {"ref": "research/plan-8-21-1"}}
    body = ("### 연구 실행에 실패했습니다\n<!-- research-run-failure:22:2:verification -->\n"
            "<!-- gate-check:PRIVACY -->\nHIDDEN")
    for code, expected in (("PRIVACY", "식별"), ("MODEL", "모델"), ("SCOPE", "조회"), ("OTHER", "원인 미확인")):
        comment = {"user": {"login": atlas.BOT}, "body": body.replace("PRIVACY", code)}
        action = atlas.stage({"state": "open"}, [plan], [comment], run)[1]
        assert expected in action and "HIDDEN" not in action
        assert "식별" not in atlas.stage({"state": "open"}, [plan], [comment], run | {"run_attempt": 3})[1]


def test_ai_review_needs_current_attempt_and_matching_evidence(monkeypatch):
    root = "repos/o/r"
    sha = "a" * 40
    pr = {"number": 9, "head": {"ref": "research/result-8-22", "sha": sha}}
    run = {"id": 22, "run_attempt": 2, "status": "in_progress"}
    job = {"name": "result_review", "status": "in_progress", "conclusion": None}
    review = {"user": {"login": atlas.BOT}, "commit_id": sha, "state": "COMMENTED",
              "body": f"### 본 분석 독립 AI 검토 의견 (승인 아님)\n\n대상 `{sha}` | HIDDEN\n\n"
                      "[실행 기록](https://github.com/o/r/actions/runs/22/attempts/1)"}

    def pages(path):
        if "/jobs?" in path:
            assert "/22/attempts/2/" in path
            return [{"jobs": [job]}]
        assert "/pulls/9/reviews?" in path
        return [[review]]

    monkeypatch.setattr(atlas, "pages", pages)
    assert atlas.review_state(root, pr, run) == "AI 검토 중"
    job.update(status="completed", conclusion="failure")
    assert atlas.review_state(root, pr, run) == "AI 검토 실패"
    job.update(conclusion="success")
    assert atlas.review_state(root, pr, run) == "AI 미검토"
    review["body"] = review["body"].replace("attempts/1", "attempts/2")
    assert atlas.review_state(root, pr, run) == "AI 검토 완료"
    assert atlas.review_state(root, pr, run | {"id": 23}) == "AI 미검토"
    retry = run | {"id": 23, "event": "workflow_dispatch", "display_title": "Research review #8 PR #9",
                   "created_at": "2026-12-16"}
    pr["created_at"] = "2026-12-15"
    assert atlas.review_retry(pr, retry)
    assert not atlas.review_retry(pr, retry | {"display_title": "Research review #8 PR #90"})
    assert not atlas.review_retry(pr, retry | {"created_at": "2026-12-14"})
    with monkeypatch.context() as m:
        m.setattr(atlas, "pages", lambda path: [{"jobs": [job]}] if "/23/attempts/2/jobs?" in path else [[review]])
        assert atlas.review_state(root, pr, retry) == "AI 미검토"
        review["body"] = review["body"].replace("/runs/22/", "/runs/23/")
        assert atlas.review_state(root, pr, retry) == "AI 검토 완료"
        review["body"] = review["body"].replace("/runs/23/", "/runs/22/")
    pr["head"]["sha"] = "b" * 40
    diff = {"status": "ahead", "files": [{"filename": "research/analysis/8/paper-dive.json"}]}
    monkeypatch.setattr(atlas, "api", lambda path: diff)
    assert atlas.review_state(root, pr, run) == "AI 검토 완료"
    diff["files"][0]["filename"] = "research/analysis/8/analysis.json"
    assert atlas.review_state(root, pr, run) == "AI 미검토"


def test_progress_retry_only_for_open_failed_request_without_review(monkeypatch):
    issue = {"number": 8, "state": "open", "title": "[논문 분석 요청] HIDDEN"}
    bot = {"login": atlas.BOT}
    plan = {"user": bot, "head": {"ref": "research/plan-8-21-1", "repo": {"full_name": "o/r"}},
            "number": 9, "state": "open", "merged_at": None, "title": "HIDDEN"}
    pulls = []
    run = {"id": 22, "event": "push", "head_sha": "approved", "head_branch": "main",
           "head_repository": {"full_name": "o/r"}, "created_at": "2026-12-12", "run_attempt": 1,
           "status": "completed", "conclusion": "failure"}
    comment = {"user": bot, "body": "### 연구 실행에 실패했습니다\n<!-- research-run-failure:22:1:verification -->\n"
               "<!-- gate-check:SCOPE -->\nHIDDEN"}

    def pages(path):
        if "workflows/" in path:
            return [{"workflow_runs": [run]}]
        if "/jobs?" in path:
            return [{"jobs": []}]
        return [pulls] if "/pulls?" in path else [[issue]] if "/issues?" in path else [[comment]]

    monkeypatch.setattr(atlas, "pages", pages)
    monkeypatch.setattr(atlas, "git", lambda *args: "approved")
    monkeypatch.setattr(atlas, "api", lambda path: plan)
    monkeypatch.setattr(atlas.probing, "approval", lambda *args: None)

    def current():
        study, = atlas.progress("repos/o/r", "o/r", require_demo=False)[0]
        assert "HIDDEN" not in str(study)
        return study

    assert current()["status"] == "요청 접수"
    pulls.append(plan)
    assert current()["reviewPr"] == 9 and current()["status"] == "계획 검토"
    plan.update(state="closed", merged_at="2026-12-11", merge_commit_sha="approved")
    assert current()["retry"] and "조회" in current()["next"]
    issue["state"] = "closed"
    assert "retry" not in current()
    issue["state"] = "open"
    run["status"] = "in_progress"
    assert "retry" not in current()
    pulls.append(plan | {"number": 10, "state": "open", "merged_at": None,
                         "head": plan["head"] | {"ref": "research/result-8-22"}})
    pulls[-1]["draft"] = True
    assert current()["status"] == "결과 준비 중" and "reviewPr" not in current()
    pulls[-1]["draft"] = False
    assert current()["status"] == "결과 검토" and "result" not in current()
    issue["state"] = "closed"
    assert current()["status"] == "중단"
    issue["state"] = "open"
    pulls[-1]["state"] = "closed"
    assert current()["status"] == "실행 중"
    pulls[-1]["state"] = "open"
    assert current()["status"] == "결과 검토"
    run["status"] = "completed"
    assert current()["reviewPr"] == 10 and "retry" not in current()
    run["id"] = 50109853260
    pulls[-1].update(created_at="2026-12-12")
    pulls[-1]["head"]["ref"] = "research/result-8-50109853260"
    retry = run | {"id": 50109853261, "created_at": "2026-12-13", "event": "workflow_dispatch",
                   "display_title": "Research review #8 PR #10"}
    monkeypatch.setattr(atlas, "workflow_runs", lambda *args: [run, retry])
    study = current()
    assert study["run"] == run["id"] and study["reviewRun"] == retry["id"]
    assert "50109853261" in atlas.render({"studies": [study]})


@pytest.mark.parametrize("embedded", [False, True])
def test_pending_paper_requires_matching_request_and_verified_candidate(monkeypatch, embedded):
    import base64

    paper = atlas.candidates(sample(), "https://github.com/o/r")[0]
    issue = {"number": 37, "state": "open", "title": "[논문 분석 요청] HIDDEN",
             "body": f"### 후보 ID\n{paper['id']}\n### 논문 제목 또는 링크\n{paper['url']}\n### 집중해서 비교할 임상 질문과 범위\nHIDDEN"}
    pr = {"number": 42, "state": "open", "merged_at": None, "title": "HIDDEN", "user": {"login": atlas.BOT},
          "head": {"ref": "research/plan-37-123-1", "repo": {"full_name": "o/r"}, "sha": "a" * 40}}
    probe = {"basis": {"issue_hash": run_followup.fingerprint(issue["body"])},
             "answer": {"id": paper["id"], "url": paper["url"], "reason": "HIDDEN"}}
    plan = {"issue_number": 37, "reference_paper": paper["id"]}
    if embedded:
        plan["approval_basis"] = probe["basis"] | {"url": paper["url"]}
    monkeypatch.setattr(atlas, "pages", lambda path: [[pr]] if "/pulls?" in path else [[issue]] if "/issues?" in path else [[]])

    def api(path):
        doc = plan
        if not embedded and "/probing.json?" in path:
            doc = probe
        name = "plan" if doc is plan else "probing"
        assert path == f"repos/o/r/contents/research/analysis/37/{name}.json?ref={pr['head']['sha']}"
        return {"type": "file", "content": base64.b64encode(json.dumps(doc).encode()).decode()}

    monkeypatch.setattr(atlas, "api", api)

    def current():
        study, = atlas.progress("repos/o/r", "o/r", candidates_rows=[paper])[0]
        assert "HIDDEN" not in str(study) and "result" not in study
        return study

    assert current()["reviewPaper"] == paper["id"]
    for obj, key, value in ((plan.get("approval_basis", probe["answer"]), "url", "other"),
                            (plan.get("approval_basis", probe["basis"]), "issue_hash", "old"),
                            (plan, "reference_paper", "pubmed:999"),
                            (paper, "id", "pubmed:999"), (paper, "request", "")):
        with monkeypatch.context() as m:
            m.setitem(obj, key, value)
            assert "reviewPaper" not in current() and current()["reviewPr"] == 42
    pr["state"] = "closed"
    assert "reviewPr" not in current()


def test_run_id_exemption_is_only_for_github_metadata(monkeypatch):
    run = {"id": 50109853259, "conclusion": None}
    monkeypatch.setattr(atlas, "api", lambda path: {"workflow_runs": [run]})
    collection = atlas.collection("repos/o/r")
    assert "휴대전화 형식" in atlas.scan_for_identifiers(str(run["id"]))
    model = {"collection": collection, "studies": []}
    html = atlas.render(model)
    assert json.loads(html.split('id="data">')[1].split("</script>")[0]) == model
    for field in ({"run": run["id"]}, {"reviewRun": str(run["id"])}, {"number": collection["run"]},
                  {"result": {"counts": [{"n_records": run["id"]}]}},
                  {"result": {"run": collection["run"]}}, {"next": "010-1234-5678"}, {"title": "name@example.org"}):
        with pytest.raises(ValueError, match="식별 정보"):
            atlas.render(model | {"studies": [field]})
    with pytest.raises(ValueError, match="식별 정보"):
        atlas.render(model | {"collection": collection | {"message": str(run["id"])}})
    for invalid in ("50109853259", True, -50109853259, 0, 50109853259.0):
        run["id"] = invalid
        with pytest.raises(ValueError, match="실행 번호"):
            atlas.collection("repos/o/r")


@pytest.mark.skipif(not shutil.which("node"), reason="Node.js 필요")
def test_pending_review_links_with_and_without_published_results(monkeypatch):
    papers = atlas.candidates(sample(), "https://github.com/o/r")[:2]
    studies = [{"number": 37, "reviewPr": 42, "status": "계획 검토", "reviewPaper": papers[0]["id"], "prs": [42]},
               {"number": 56, "reviewPr": 61, "status": "결과 검토", "prs": [61]}]
    ids = iter([50109853259, 50109853260, 50109853261])
    monkeypatch.setattr(atlas, "api", lambda path: {"workflow_runs": [{"id": next(ids), "conclusion": None}]})
    collection = atlas.collection("repos/o/r")
    studies[0].update(run=atlas.collection("repos/o/r")["run"], reviewRun=atlas.collection("repos/o/r")["run"])
    html = atlas.render({"repo": "https://github.com/o/r", "studies": studies, "papers": papers, "collection": collection})
    script = """
const assert=require('node:assert/strict'), elements={};
const document={getElementById:id=>elements[id]??={value:'',insertAdjacentHTML(pos,html){this.innerHTML=html+this.innerHTML},
  setAttribute(){},classList:{remove(){}}},
  querySelector:()=>({}),querySelectorAll:()=>[],addEventListener(){}}, location={hash:''}, window={scrollTo(){}};
document.getElementById('data').textContent=PAYLOAD;
""".replace("PAYLOAD", json.dumps(html.split('id="data">')[1].split("</script>")[0]))
    script += "\n".join(part.split("</script>")[0] for part in html.split("<script>")[1:])
    script += """
show(0);
assert(notice.includes('https://github.com/o/r/actions/runs/50109853259'));
assert(refs(studies[0]).includes('https://github.com/o/r/actions/runs/50109853260'));
assert(refs(studies[0]).includes('https://github.com/o/r/actions/runs/50109853261'));
assert($('body').innerHTML.includes('검토 대기') && $('body').innerHTML.includes('반영된 결과 없음'));
assert($('body').innerHTML.includes('/pull/42') && $('body').innerHTML.includes('/pull/61'));
show(-2);
assert.equal($('papers').innerHTML.split('/pull/42').length,2);
assert(!$('papers').innerHTML.includes('/pull/61'));
done.push({number:99,prs:[],result:{title:'published',authors:[],counts:[],sections:[['',[]]],limits:[],sources:[]}});
$('study').value='0';show(0);
assert($('body').innerHTML.includes('/pull/42') && $('body').innerHTML.includes('published'));
"""
    subprocess.run([shutil.which("node")], input=script.encode(), check=True)


def test_gate2_paper_only_survives_closed_issue(tmp_path, monkeypatch):
    from harness.tests.test_paper_dive import critique
    from harness.recommend import public_site

    demo_snapshot(tmp_path, monkeypatch)
    repo = "example/demo"
    history = atlas.inbox.batches()
    paper = history[0][2]["candidates"][0]
    paper["abstract"] = "We studied radiographs grouped by patient age."
    atlas.probing.save(Path("research/recommended/2026-12-16/candidates.json"), history[0][2])
    output = {"id": paper["id"], "url": paper["url"], "scope": "초록 기반 제한 분석",
              "critique": critique(paper["abstract"]), "evidence": paper["abstract"],
              "eli5": _ai_dive()["eli5"], "overview5": _ai_dive()["overview5"], "paper_results": "결과 미확인"}
    probe = {"answer": {"url": paper["url"], "id": paper["id"], "reason": "HIDDEN"},
             "basis": {"question": "HIDDEN"}, "public_paper": output}
    path = Path("research/analysis/8/probing.json")
    atlas.probing.save(path, probe)
    pr = atlas.api("repos/example/demo/pulls/9")
    plan = pr | {"head": pr["head"] | {"ref": "research/plan-8-21-1"}, "changed_files": 2, "merged": True}
    issue = {"number": 8, "state": "closed", "title": "[논문 분석 요청] HIDDEN"}
    monkeypatch.setattr(atlas.inbox, "batches", lambda *, verified: history)
    def pages(path):
        if "workflows/" in path:
            return [{"workflow_runs": []}]
        return [[plan]] if "/pulls?" in path else [[issue]] if "/issues?" in path else [[]]
    monkeypatch.setattr(atlas, "pages", pages)
    monkeypatch.setattr(atlas, "api", lambda p: plan if "/pulls/" in p else {"workflow_runs": []})
    monkeypatch.setattr(public_site, "verify_demo", lambda repo: None)
    verified = []
    monkeypatch.setattr(atlas.probing, "verify_merge", lambda base, n, *, historical: verified.append((n, historical)))
    folder = tmp_path / "gate2"
    assert public_site.build(repo, folder) == [] and verified == [(8, True)]
    html = (folder / "index.html").read_text(encoding="utf-8")
    study, = json.loads(html.split('id="data">')[1].split('</script>')[0])["studies"]
    assert study["status"] == "중단" and "/retry" in study["next"]
    assert "result" not in study and not (folder / "studies").exists() and "HIDDEN" not in html
    assert study["reading"]["critique"] == output["critique"] and len(study["reading"]["sections"]) == 7
    atlas.probing.save(path, probe | {"public_paper": output | {"evidence": "Evidence outside the approved abstract"}})
    assert public_site.build(repo, tmp_path / "unverified") == []
    atlas.probing.save(path, probe | {"public_paper": output | {"id": "pubmed:999999"}})
    with pytest.raises(ValueError):
        public_site.build(repo, tmp_path / "mismatch")
    atlas.probing.save(path, probe)
    plan["merged_by"] = {"type": "Bot"}
    with pytest.raises(ValueError):
        public_site.build(repo, tmp_path / "unapproved")


@pytest.mark.parametrize("step,status,expected", [
    ("신규 후보 없음", "success", "신규 후보 없음"),
    ("공개 논문 수집과 중복 제외", "failure", "검색 실패"),
    ("PR 생성 권한 없음", "success", "권한 부족"),
    ("신규 후보 없음", "skipped", "수집 완료"),
])
def test_collection_status_from_actual_steps(monkeypatch, step, status, expected):
    workflow = yaml.safe_load(Path("harness/recommend/research-collect.yml.in").read_bytes())
    assert step in [s.get("name") for s in workflow["jobs"]["collect"]["steps"]]
    run = {"id": 51, "conclusion": "failure" if expected in ("검색 실패", "권한 부족") else "success"}
    monkeypatch.setattr(atlas, "api", lambda path: {"workflow_runs": [run]} if "workflows/" in path
                        else {"jobs": [{"steps": [{"name": step, "conclusion": status}]}]})
    info = atlas.collection("repos/example/demo")
    assert info["run"] == 51 and expected in info["message"]


@pytest.mark.parametrize("ref,merged,number", [
    ("research/candidates-51-1", True, 5),
    ("research/candidates-510-2", True, 5),
    ("research/candidates-51-2", False, 5),
    ("research/candidates-51-2", True, 6),
])
def test_unrelated_papers_do_not_resolve_failed_collection(monkeypatch, ref, merged, number):
    run = {"id": 51, "run_attempt": 2, "conclusion": "failure"}
    monkeypatch.setattr(atlas, "api", lambda path: {"workflow_runs": [run]} if "workflows/" in path else {"jobs": []})
    pr = {"number": number, "head": {"ref": ref}, "merged_at": merged, "user": {"login": atlas.BOT}}
    info = atlas.collection("repos/example/demo", [pr], atlas.candidates(sample(), "https://github.com/example/demo"))
    assert "미완료" in info["message"] and "published" not in info


def test_open_candidate_before_checks_only_shows_review_status(monkeypatch):
    run = {"id": 51, "run_attempt": 2, "conclusion": None}
    monkeypatch.setattr(atlas, "api", lambda path: {"workflow_runs": [run]})
    pr = {"number": 7, "state": "open", "head": {"ref": "research/candidates-51-2"},
          "user": {"login": atlas.BOT}, "title": "HIDDEN", "merged_at": None}
    info = atlas.collection("repos/example/demo", [pr])
    assert "후보 PR #7" in info["message"] and "HIDDEN" not in str(info) and "published" not in info
    pr["state"] = "closed"
    assert "수집 진행 중" in atlas.collection("repos/example/demo", [pr])["message"]


def test_atlas_preserves_daily_history_and_deduplicates_sources():
    history = sample()
    extra = dict(history[0][2]["candidates"][0], id="pubmed:99", title="New study",
                 url="https://pubmed.ncbi.nlm.nih.gov/99/", authors=["Kim"], abstract="")
    rows = atlas.candidates(history + [(7, "2026-12-17", {"candidates": [extra, extra]})],
                            "https://github.com/o/r")
    assert len(rows) == 21 and rows[0]["authors"] == ["Kim"]
    assert not rows[0]["request"] and rows[0]["intro"] == "공개 초록 없음"
    assert len({r["id"] for r in rows}) == 21


def test_atlas_refresh_on_pr_without_ci(tmp_path):
    cfg = tmp_path / "config.json"
    cfg.write_text('{"query_name":"demo_cohort_by_age"}')
    scaffold_workflows(cfg, root=tmp_path)

    def workflow(name):
        return yaml.safe_load((tmp_path / f".github/workflows/research-{name}.yml").read_bytes())

    relay = workflow("atlas-pr")
    assert relay[True] == {"pull_request_target": {"types": ["opened", "reopened"], "branches": ["main"]}}
    assert relay["permissions"] == {"actions": "write"}
    job, = relay["jobs"].values()
    assert "github.event.pull_request.head.repo.full_name == github.repository" in job["if"]
    assert "github.event.action == 'reopened'" in job["if"] and "github-actions[bot]" in job["if"]
    dispatch = "gh workflow run research-atlas.yml --ref main"
    step, = job["steps"]
    assert step["run"] == dispatch and "uses" not in step
    for name, key in (("collect", "collect"), ("plan", "plan"), ("run", "run"), ("run", "publish")):
        source = workflow(name)
        creator = source["jobs"][key]
        assert creator.get("permissions", source["permissions"])["actions"] == "write"
        create = "gh pr view" if name == "plan" else "gh pr create"
        script, = [s["run"] for s in creator["steps"] if create in s.get("run", "")]
        assert script.count(dispatch) == 1 and script.index(create) < script.index(dispatch)
        if name == "plan":
            child = Path(__file__).parents[2] / ".github/workflows/paper-probing.lock.yml"
            publish = yaml.safe_load(child.read_bytes())["jobs"]["publish"]
            assert str(publish["steps"]).count("gh pr create --base main") == 1
            assert script.index("paper-probing.lock.yml/dispatches") < script.index(create)
            assert script.index("PLAN_URL=$URL") < script.index(dispatch)
        if key == "collect":
            assert script.index(dispatch) < script.index("candidate_ci")
        if name == "run":
            assert "gh pr create --base main" in script and "--draft" not in script
            assert script.index(create) < script.index("gh pr list") < script.index(dispatch)
            assert script.index("result_preflight assemble") < script.index(create)
            assert script.count(create) == 1 and "research-deep-dive.lock.yml" not in script
            assert "git push" not in script[script.index(create):]
            flow = str(creator["steps"])
            assert flow.index("result_preflight collect") < flow.index("result_gate bundle") < flow.index(create)
            assert "result_gate publish" in script[script.index("result_preflight assemble"):script.index(create)]
    run = workflow("run")["jobs"]
    assert run["publish"]["if"].startswith("github.event.repository.private == false")
    assert all(s["if"] == "github.event.repository.private == true" for s in run["run"]["steps"]
               if s.get("id") in ("inputs_ai", "paper_input", "review_input", "independent", "report"))
    assert "needs.run.result == 'success'" not in run["result_review"]["if"]
    atlas_wf = workflow("atlas")
    assert "Research atlas" not in atlas_wf[True]["workflow_run"]["workflows"]
    assert "Research atlas PR refresh" not in atlas_wf[True]["workflow_run"]["workflows"]
    assert {"opened", "reopened"} <= set(atlas_wf[True]["issues"]["types"])
    assert "github.event.comment.user.type == 'User'" in atlas_wf["jobs"]["snapshot"]["if"]


def test_workflow_and_standalone_dashboard(tmp_path):
    cfg = tmp_path / "config.json"
    cfg.write_text("{}")
    scaffold_workflows(cfg, root=tmp_path)
    wf = yaml.safe_load((tmp_path / ".github/workflows/research-atlas.yml").read_bytes())
    assert "workflow_run" in wf[True] and set(wf["permissions"].values()) == {"read"}
    assert {"pull_request", "pull_request_target"}.isdisjoint(wf[True])
    assert {"workflow_dispatch", "issues", "issue_comment"} <= wf[True].keys()
    assert wf[True]["push"]["branches"] == ["main"]
    assert {"research/recommended/**", "research/analysis/**"} <= set(wf[True]["push"]["paths"])
    snapshot = wf["jobs"]["snapshot"]
    deploy = wf["jobs"]["deploy"]
    assert "concurrency" not in wf
    assert snapshot["concurrency"] == {"group": "research-atlas-snapshot", "queue": "max"}
    assert deploy["needs"] == "snapshot"
    assert deploy["concurrency"] == {"group": "research-atlas", "cancel-in-progress": False, "queue": "max"}
    for job in (snapshot, deploy):
        assert "github.ref == 'refs/heads/main'" in job["if"]
    assert snapshot["steps"][0]["with"]["ref"] == "main"
    assert "resumed_merge" in str(snapshot["steps"])
    assert "research/plan-" in snapshot["if"] and "research/result-" in snapshot["if"]
    assert wf["jobs"]["deploy"]["permissions"] == {
        "contents": "read", "pull-requests": "read", "pages": "write", "id-token": "write"}
    assert "restricted" in wf["jobs"]["deploy"]["if"]
    assert "actions/upload-artifact@" not in str(wf)
    report = yaml.safe_load((tmp_path / ".github/workflows/research-report.yml").read_bytes())
    assert "pull_request" in report[True] and "merged" in report["jobs"]["final"]["if"]
    assert "github.event.repository.private" not in report["jobs"]["final"]["if"]
    assert {"Candidate CI resume", "Research collect"} <= set(wf[True]["workflow_run"]["workflows"])
    assert {"선택 논문 AI 사전 조사", "공개 논문 딥리서치", "Research run"} <= set(wf[True]["workflow_run"]["workflows"])
    assert {"in_progress", "completed"} <= set(wf[True]["workflow_run"]["types"])
    assert "본 분석 독립 AI 검토" in wf[True]["workflow_run"]["workflows"]
    assert "본 분석 독립 AI 검토" in wf["jobs"]["snapshot"]["if"]
    assert "upload-artifact" not in str(report["jobs"]["rebuild"])
    assert set(report["jobs"]) == {"rebuild", "final"}
    assert "recovery_run" not in report[True]["workflow_dispatch"]["inputs"]
    upload, = [s for s in report["jobs"]["final"]["steps"] if "upload-artifact" in s.get("uses", "")]
    assert upload["with"]["path"] == "${{ runner.temp }}/final/index.html"
    assert "deploy-pages" not in str(report) and "upload-pages-artifact" not in str(report)
    assert "public" in wf["jobs"]["deploy"]["if"]
    assert wf["jobs"]["notify"]["needs"] == ["snapshot", "deploy"]
    notify = wf["jobs"]["notify"]
    assert "page_url" in str(notify) and "restricted" in notify["if"]
    assert "needs.deploy.result" in str(notify) and "needs.snapshot.outputs.restricted" in str(notify)
    assert wf["jobs"]["snapshot"]["permissions"]["pages"] == "read"
    run = yaml.safe_load((tmp_path / ".github/workflows/research-run.yml").read_bytes())
    assert [s["with"]["path"] for s in run["jobs"]["run"]["steps"] if "upload-artifact" in s.get("uses", "")] == [
        "${{ runner.temp }}/public.json", "${{ runner.temp }}/request.json"]
    assert "result-input-" in str(run["jobs"]["result_review"])
    model = {"repo": "https://github.com/o/r", "papers": atlas.candidates(sample(), "https://github.com/o/r"),
             "studies": [], "environment": {"분야": "</script><img src=x>"}, "updated": "2026-12-16"}
    page = atlas.render(model)
    assert "</script><img" not in page and "https://cdn." not in page and "fetch(" not in page
    assert len(atlas.sections(_ai_dive())) == 7


def demo_snapshot(tmp_path, monkeypatch, restricted=False, *, embedded=False):
    monkeypatch.chdir(tmp_path)
    root = Path("research/analysis/8")
    root.mkdir(parents=True)
    history = sample()
    paper = history[0][2]["candidates"][0]
    paper.update(title="연령대별 기록 분포를 어떻게 비교할까?", abstract="합성 예시 초록입니다.", authors=["예시 연구팀"])
    directory = Path("research/recommended/2026-12-16")
    directory.mkdir(parents=True)
    save = atlas.probing.save
    save(directory / "candidates.json", history[0][2])
    Path("data").mkdir()
    Path("data/data-source.json").write_bytes(atlas.DEMO.read_bytes().replace(b"\r\n", b"\n"))
    save(Path("research/config.json"), {"specialty": "합성 실습", "comparison": {"column": "age"}})
    labels = ["0-39", "40-79", "80+"]
    save(root / "plan.json", {"reference_paper": paper["id"], "research_question": "연령대별 기록 수 비교",
         "comparisons": [{"column": "age", "name": "연령대", "values": labels}],
         "planned_model": {"name": "none", "runtime": "none", "is_substitute": False},
         "issue_number": 8, "created_at": "2026-12-16", "record_unit": "영상 한 장",
         "metrics": ["건수"], "limitations": ["합성 자료로 실제 환자의 분포를 추정할 수 없습니다."],
         "cannot_conclude": ["분포의 차이는 원인을 설명하지 않습니다."],
         "cohort_criteria": {"inclusion": ["전체"], "exclusion": []}})
    if embedded:
        basis = {"url": paper["url"], "issue_hash": "a" * 64, "request_hash": "b" * 64,
                 "history": (directory / "candidates.json").as_posix(), "query": "approved",
                 "inputs": {"research/config.json": "c" * 64}, "question": "HIDDEN", "focus": "", "extra": ""}
        save(root / "plan.json", atlas.probing.read(root / "plan.json") | {"approval_basis": basis})
    else:
        save(root / "probing.json", {"answer": {"url": paper["url"]}})
    save(root / "analysis.json", {"disclosure_status": "publishable", "issue_number": 8, "generated_at": "2026-12-16",
         "verdict": "applicable", "verdict_reason": "승인 집계 완료", "evidence": [{"claim": "그룹별 건수", "source_ref": "research/queries/approved.sql"}],
         "model_request": {"required": False, "target_runtime": "none", "conditions": []},
         "query_results": [{"query_name": "approved", "params": {}, "summary": "그룹별 기록 수",
                            "rows": [{"comparison_group": k, "n_records": n} for k, n in zip(labels, [27, 52, 21])]}]})
    save(root / "execution-result.json", {"issue_number": 8, "status": "not_applicable", "runtime": "none",
         "model": {"name": "none", "version": "0.0.0", "is_substitute": False}, "disclosure_status": "not_run",
         "conditions": [], "limitations": ["HIDDEN"], "executed_at": "2026-12-16", "delivery": "artifact"})
    save(root / "verification.json", {"issue_number": 8, "verified_at": "2026-12-16", "target_file": "research/analysis/8/analysis.json",
         "passed": True, "blocking_issues": [], "checks": [{"id": "v-scope", "category": "scope_compliance", "passed": True, "detail": "확인"}]})
    summary = ["연령대별 기록 수를 살핍니다.", "입력은 합성 영상 기록입니다.", "기록을 세 그룹으로 나눕니다.",
               "각 그룹의 기록 수를 셉니다.", "그룹 차이의 원인은 판단하지 않습니다."]
    dive = _ai_dive() | {"issue_number": 8, "title": paper["title"], "url": paper["url"], "overview5": summary,
                         "sources": [{"label": "예시 서지", "url": paper["url"]}], "paper_results": "합성 예시로 실제 논문 결과는 없습니다.",
                         "diffs": [{"ok": False, "text": "현황 설명용 합성 자료입니다."}]}
    dive["eli5"].update(goal=summary[0], summary5=summary, flow={"input": "합성 기록", "process": ["연령대 구분", "그룹 집계"], "output": "건수"},
                        steps=[{"title": "연령대 구분", "kid": "나이별로 상자를 나눕니다.", "expert": "지정된 연령 구간으로 분류합니다."},
                               {"title": "그룹 집계", "kid": "상자마다 몇 개가 있는지 셉니다.", "expert": "구간별 기록 수를 집계합니다."}],
                        why=[{"alternative": "전체 합계", "comparison": "그룹별 분포를 알 수 없습니다."}],
                        failures=[{"case": "누락", "reason": "연령이 없으면 분류할 수 없습니다."}])
    save(root / "paper-dive.json", dive)
    def run(*args):
        return subprocess.check_output(["git", *args], text=True).strip()
    run("init", "-q")
    run("add", "research", "data")
    run("-c", "user.name=Test", "-c", "user.email=test@example.org", "commit", "--no-gpg-sign", "-qm", "synthetic")
    sha = run("rev-parse", "HEAD")
    bot = {"login": "github-actions[bot]"}
    pr = {"number": 9, "title": "[연구 결과와 검증] 실습 (#8)", "user": bot, "state": "closed", "base": {"ref": "main"},
          "head": {"ref": "research/result-8-22", "repo": {"full_name": "example/demo"}, "sha": sha},
          "merged_at": "2026-12-16", "merged_by": {"type": "User"}, "merge_commit_sha": sha}
    def pages(path):
        if "/pulls?" in path:
            return [[pr]]
        if "/issues?" in path:
            return [[{"number": n, "title": "[논문 분석 요청] HIDDEN", "state": "open"} for n in (8, 10)]]
        if "/issues/10/" in path:
            return [[{"user": bot, "body": "<!-- research-plan-result:attempt:1 -->\n연구 계획 보류"}]]
        return [[]]
    monkeypatch.setattr(atlas, "pages", pages)
    endpoints = {"repos/example/demo": {"private": True, "visibility": "private", "has_pages": restricted},
                 "repos/example/demo/actions/workflows/research-collect.yml/runs?branch=main&per_page=1": {"workflow_runs": []},
                 "repos/example/demo/pulls/9": pr,
                 "repos/example/demo/pages": {"public": False, "build_type": "workflow"},
                 "repos/example/demo/contents/data/data-source.json?ref=main": {"sha": DEMO_BLOB}}
    monkeypatch.setattr(atlas, "api", endpoints.__getitem__)
    monkeypatch.setattr(atlas.inbox, "batches", lambda *, verified=False: history if verified == restricted else pytest.fail())
    return atlas.snapshot("example/demo")


@pytest.mark.parametrize("restricted", [False, True])
@pytest.mark.parametrize("embedded", [False, True])
def test_merged_snapshot_end_to_end(tmp_path, monkeypatch, restricted, embedded):
    model = demo_snapshot(tmp_path, monkeypatch, restricted, embedded=embedded)
    assert 'name="referrer" content="no-referrer"' in atlas.render(model)
    assert model["restricted"] is restricted
    assert len(model["papers"]) == 20 and model["studies"][1]["status"] == "보류"
    result = model["studies"][0]["result"]
    assert len(result["sections"]) == 7 and sum(r["n_records"] for r in result["counts"]) == 100
    assert "HIDDEN" not in atlas.render(model)
    assert "AI 미검토" in result["review"]


def test_early_merge_demo_counts_without_unfinished_dive(tmp_path, monkeypatch):
    from harness.recommend import public_site

    demo_snapshot(tmp_path, monkeypatch, True)
    path = Path("research/analysis/8/paper-dive.json")
    original = atlas.probing.read(path)
    atlas.probing.save(path, original | {"generated_by": "placeholder"})
    analysis = path.with_name("analysis.json")
    atlas.probing.save(analysis, atlas.probing.read(analysis) | {"generated_at": "2026-12-17"})
    subprocess.run(["git", "-c", "user.name=Test", "-c", "user.email=test@example.org",
                    "commit", "--no-gpg-sign", "-qam", "pending"], check=True)
    pr = atlas.api("repos/example/demo/pulls/9")
    pr["merge_commit_sha"] = atlas.git("rev-parse", "HEAD")
    study, other = atlas.snapshot("example/demo")["studies"]
    assert study["status"] == "해설 미완료" and not study["result"]["sections"] and other["status"] == "보류"
    assert sum(r["n_records"] for r in study["result"]["counts"]) == 100
    monkeypatch.setattr(public_site, "api", atlas.api)
    monkeypatch.setattr(atlas.probing, "verify_merge", lambda *args, **kwargs: None)
    studies = {}
    assert public_site.results("example/demo", [pr], tmp_path, studies, {}) == []
    assert studies[8]["status"] == "결과 확인 필요" and not (tmp_path / "studies").exists()
    assert atlas.final_report("example/demo", 9, tmp_path / "final") == 8
    assert "해설 미완료" in (tmp_path / "final/index.html").read_text(encoding="utf-8")
    with pytest.raises(atlas.IncompleteDive):
        atlas.result(8, pr, [])


def test_pages_rejects_mixed_history(tmp_path, monkeypatch):
    demo_snapshot(tmp_path, monkeypatch, True)
    source = Path("data/data-source.json")
    original = source.read_bytes()
    for contents in (b'{"type":"csv"}', original):
        source.write_bytes(contents)
        subprocess.run(["git", "-c", "user.name=Test", "-c", "user.email=test@example.org",
                        "commit", "--no-gpg-sign", "-qam", "switch"], check=True)
    with pytest.raises(ValueError, match="합성 전용"):
        atlas.snapshot("example/demo")


@pytest.mark.parametrize("visibility,owner", [("public", "User"), ("public", "Organization"),
                                             ("private", "User"), ("private", "Organization"),
                                             ("internal", "Organization")])
def test_pages_needs_both_approval_records(tmp_path, monkeypatch, visibility, owner):
    from harness.recommend import public_site

    demo_snapshot(tmp_path, monkeypatch)
    source = atlas.git("rev-parse", "HEAD")
    atlas.probing.PROFILE.parent.mkdir()
    atlas.probing.save(atlas.probing.PROFILE, {})
    atlas.git("add", atlas.probing.PROFILE.as_posix())
    atlas.git("-c", "user.name=Test", "-c", "user.email=test@example.org",
              "commit", "--no-gpg-sign", "-qm", "profile")
    profile = atlas.git("rev-parse", "HEAD")
    repo = "example/demo"
    root = "repos/" + repo
    restricted = visibility != "public"
    info = {root: {"private": restricted, "visibility": visibility, "has_pages": True, "owner": {"type": owner}},
            root + "/pages": {"public": not restricted, "build_type": "workflow"},
            root + "/contents/data/data-source.json?ref=main": {"sha": DEMO_BLOB}}
    for i, (sha, branch) in enumerate(((source, "gate0/demo-1"), (profile, "profile/data-profile")), 1):
        pr = {"number": i, "merged": True, "merge_commit_sha": sha, "base": {"ref": "main"},
              "head": {"ref": branch, "repo": {"full_name": repo}},
              "user": {"login": atlas.BOT}, "merged_by": {"type": "User"}}
        info[f"{root}/commits/{sha}/pulls"] = [pr]
        info[f"{root}/pulls/{i}"] = pr
    monkeypatch.setattr(public_site, "api", info.__getitem__)
    public_site.verify_demo(repo, restricted=restricted)
    with pytest.raises(ValueError):
        public_site.verify_demo(repo, restricted=not restricted)
    for i in (1, 2):
        key = f"{root}/pulls/{i}"
        monkeypatch.setattr(public_site, "api", (info | {key: info[key] | {"merged": False}}).__getitem__)
        with pytest.raises(ValueError):
            public_site.verify_demo(repo, restricted=restricted)
        for path in (key, f"{root}/commits/{(source, profile)[i - 1]}/pulls"):
            missing = {k: v for k, v in info[key].items() if k != "merge_commit_sha"}
            monkeypatch.setattr(public_site, "api", (info | {path: missing if path == key else [missing]}).__getitem__)
            with pytest.raises(ValueError):
                public_site.verify_demo(repo, restricted=restricted)


def test_merge_lookup_uses_api_with_merge_sha(monkeypatch):
    from harness.recommend import candidate_ci

    def gh(args, **kwargs):
        if "X-GitHub-Api-Version: 2022-11-28" in args:
            return b'{"merge_commit_sha":"abc"}'
        assert "X-GitHub-Api-Version: 2026-03-10" in args
        return b'{"workflow_run_id":71}'

    monkeypatch.setenv("GITHUB_REPOSITORY", "o/r")
    monkeypatch.setattr(subprocess, "check_output", gh)
    for endpoint in ("commits/abc/pulls", "pulls/5"):
        assert run_followup.api("repos/o/r/" + endpoint)["merge_commit_sha"] == "abc"
    assert candidate_ci.api("pulls/5")["merge_commit_sha"] == "abc"
    assert candidate_ci.api("actions/workflows/ci.yml/dispatches")["workflow_run_id"] == 71


@pytest.mark.parametrize("conclusion,expected", [("skipped", False), ("success", True), ("failure", True)])
def test_resume_requires_post_merge_step(monkeypatch, conclusion, expected):
    steps = [{"name": "반영 후 main 검사", "conclusion": conclusion}]
    monkeypatch.setattr(atlas, "api", lambda path: {"jobs": [{"name": "resume", "steps": steps}]})
    assert atlas.resumed_merge("example/demo", "12", "1") is expected
    steps.clear()
    assert not atlas.resumed_merge("example/demo", "12", "1")


@pytest.mark.parametrize("restricted", [True, False])
def test_only_confirmed_deployment_notifies_once(monkeypatch, restricted):
    from harness.recommend import public_site

    site = "https://example.github.io/demo/"
    checks = []
    monkeypatch.setattr(public_site, "verify_demo", lambda repo, **kw: checks.append(kw["restricted"]))
    monkeypatch.setattr(public_site, "api", lambda path: {"html_url": site})
    notices, comments = [], []
    monkeypatch.setattr(atlas.inbox, "sync", notices.append)
    monkeypatch.setattr(atlas.inbox, "listing", lambda path: comments)
    monkeypatch.setattr(atlas.inbox, "write", lambda method, path, **fields: comments.append(fields))
    with pytest.raises(ValueError):
        public_site.notify("example/demo", "https://example.github.io/other/", [8], restricted=restricted)
    assert not notices and not comments
    public_site.notify("example/demo", site, [], restricted=restricted)
    assert notices == [site] and not comments
    for _ in range(2):
        public_site.notify("example/demo", site, [8], restricted=restricted)
    assert checks == [restricted] * 4
    link = f"{site}#study-8" if restricted else f"{site}studies/8/"
    assert len(comments) == 1 and link in comments[0]["body"]
    if restricted:
        assert "studies/" not in comments[0]["body"]


def test_first_atlas_requires_merged_candidates(tmp_path, monkeypatch):
    from harness.recommend import public_site

    monkeypatch.chdir(tmp_path)
    folder = tmp_path / "web"
    history = []
    monkeypatch.setattr(atlas.inbox, "batches", lambda *, verified: history if verified else pytest.fail())
    assert public_site.build("example/demo", folder) is None and not folder.exists()
    history.extend(sample())
    monkeypatch.setattr(public_site, "verify_demo", lambda repo: None)
    history[0][2]["candidates"][0]["abstract"] = " "
    extra = dict(history[0][2]["candidates"][0], id="pubmed:99", title="New study",
                 url="https://pubmed.ncbi.nlm.nih.gov/99/")
    history.append((6, "2026-12-16", {"candidates": [extra]}))
    pr = {"number": 6, "head": {"ref": "research/candidates-42-1"}, "merged_at": True,
          "user": {"login": atlas.BOT}}
    monkeypatch.setattr(atlas, "progress", lambda root, repo, *, candidates_rows: ([], [pr]))
    run = {"id": 42, "run_attempt": 1, "conclusion": "failure"}
    monkeypatch.setattr(atlas, "api", lambda path: {"workflow_runs": [run]} if "workflows/" in path else {"jobs": []})
    atlas.probing.CONFIG.parent.mkdir()
    atlas.probing.save(atlas.probing.CONFIG, {"comparison": {"column": "age"}, "research_question": "HIDDEN"})
    assert public_site.build("example/demo", folder) == []
    html = (folder / "index.html").read_text(encoding="utf-8")
    model = json.loads(html.split('id="data">')[1].split('</script>')[0])
    assert len(model["papers"]) == 20 and not model["studies"] and "HIDDEN" not in html
    assert model["collection"]["published"] == "해당 수집분 게시 완료 · 분석 요청 가능 0편, 참고용 1편"
    assert "실패" in model["collection"]["message"] and "미완료" not in model["collection"]["message"]


def test_public_site_rebuilds_only_human_merged_counts(tmp_path, monkeypatch):
    from harness.recommend import public_site

    demo_snapshot(tmp_path, monkeypatch)
    repo = "example/demo"
    pr = atlas.api("repos/example/demo/pulls/9")
    previous = pr | {"number": 6, "head": pr["head"] | {"ref": "research/result-5-12"}}
    history = atlas.inbox.batches()
    monkeypatch.setattr(atlas.inbox, "batches", lambda *, verified: history)
    monkeypatch.setattr(atlas, "progress", lambda root, repo, *, candidates_rows: ([], [pr, previous]))
    Path("research/analysis/5").mkdir()
    atlas.probing.save(Path("research/analysis/5/plan.json"), atlas.probing.read(Path("research/analysis/8/plan.json")))
    monkeypatch.setattr(public_site, "api", lambda path: pr if path.endswith("/9") else previous)
    monkeypatch.setattr(public_site, "verify_demo", lambda repo: None)
    monkeypatch.setattr(atlas.probing, "verify_merge", lambda base, number, *, historical: None)
    data = atlas.result(8, pr, []) | {"query": "demo_cohort_by_age", "title": "<script>HIDDEN</script>"}
    monkeypatch.setattr(atlas, "result", lambda number, pr, history, *, demo: data if demo else pytest.fail())
    folder = tmp_path / "web"
    assert public_site.build(repo, folder) == [8, 5]
    assert "HIDDEN" not in (folder / "index.html").read_text(encoding="utf-8")
    assert {p.relative_to(folder).as_posix() for p in folder.rglob("*.html")} == {
        "index.html", "studies/5/index.html", "studies/8/index.html"}
    html = (folder / "studies/8/index.html").read_text(encoding="utf-8")
    assert "27.0%" in html and "52.0%" in html and "21.0%" in html
    assert all(s not in html for s in ("HIDDEN", "<script", "AI 미검토", "pubmed", "conditions"))
    for i, patch in enumerate(({"merged_at": None}, {"merged_by": {"type": "Bot"}}, {"user": {"login": "other"}})):
        monkeypatch.setattr(public_site, "api", lambda path: pr | patch)
        with pytest.raises(ValueError):
            public_site.build(repo, tmp_path / f"invalid{i}")
    for patch in ({"label": "<img>"}, {"n_records": True}, {"n_records": -1}):
        with pytest.raises(ValueError):
            public_site.render(8, data | {"counts": [data["counts"][0] | patch]})


@pytest.mark.parametrize("visibility", ["private", "internal", "public"])
def test_final_file_is_independent_of_portal_and_pages(tmp_path, monkeypatch, visibility):
    demo_snapshot(tmp_path, monkeypatch)
    monkeypatch.setattr(atlas.inbox, "batches", lambda: pytest.fail("추천 목록 조회"))
    read = atlas.api
    def api(path):
        assert "/pages" not in path
        if path == "repos/example/demo":
            return {"private": visibility != "public", "visibility": visibility, "has_pages": False,
                    "owner": {"type": "Organization"}}
        return read(path)
    monkeypatch.setattr(atlas, "api", api)
    folder = tmp_path / "final"
    assert atlas.final_report("example/demo", 9, folder) == 8
    assert list(folder.iterdir()) == [folder / "index.html"]
    html = (folder / "index.html").read_text(encoding="utf-8")
    for text in ("[0] 전체 요약", "[6] 전체 요약", "AI 미검토", "분포의 차이", "전문가 버전", "분석 근거표"):
        assert text in html
    for text in ("HIDDEN", "영상 연구 2", "논문 탐색", "연구 진행", "issues/new", "보류 상담", "fetch(", "script src"):
        assert text not in html
    payload = json.loads(html.split('id="data">')[1].split('</script>')[0])
    assert set(payload) == {"studies"} and len(payload["studies"]) == 1
    study, = payload["studies"]
    assert set(study) == {"number", "result"} and study["number"] == 8
    assert [row["n_records"] for row in study["result"]["counts"]] == [27, 52, 21]
    portal = atlas.render(payload | {"papers": [], "repo": "https://github.com/example/demo"})
    for tag in ("style", "script"):
        assert html.split(f"<{tag}>")[1].split(f"</{tag}>")[0] == portal.split(f"<{tag}>")[1].split(f"</{tag}>")[0]
    assert "default-src 'none'" in html and "script-src 'sha256-" in html
    for patch in ({"merged_at": None}, {"merged_by": {"type": "Bot"}}, {"user": {"login": "other"}}):
        monkeypatch.setattr(atlas, "api", lambda path: api(path) | patch if "/pulls/" in path else api(path))
        with pytest.raises(ValueError):
            atlas.final_report("example/demo", 9, tmp_path / "reject")
        assert not (tmp_path / "reject").exists()
