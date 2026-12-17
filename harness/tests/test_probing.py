import base64
import json
import shutil
import subprocess
import sys
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

import pytest
import yaml

from harness.recommend import consultation, paper_only, probing, public_text, result_review
from harness.recommend import review
from harness.demo_model.prepare_build import prepare_build
from harness.recommend.pr_report import render
from harness.recommend.scaffold import scaffold_workflows
from harness.tests.test_paper_dive import _ai_dive, critique


def save(path, doc):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(doc), encoding="utf-8")


PAPER = {"id": "pubmed:123", "url": "https://pubmed.ncbi.nlm.nih.gov/123/", "title": "First",
         "venue": "Radiology", "abstract": "We studied radiographs grouped by patient age."}
ISSUE = {"number": 8, "title": "[논문 분석 요청] pubmed:123", "state": "open",
         "body": "### 후보 ID\n\npubmed:123\n\n### 논문 제목 또는 링크\n\n" + PAPER["url"]
         + "\n\n### 집중해서 비교할 임상 질문과 범위\n\n연령대별 건수를 비교합니다."}


@pytest.fixture
def study(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(public_text, "fetch", lambda url: b"""<PubmedArticleSet><PubmedArticle>
        <MedlineCitation><PMID>123</PMID><Article><ArticleTitle>FIRST</ArticleTitle></Article>
        </MedlineCitation></PubmedArticle></PubmedArticleSet>""")
    save(Path("research/recommended/2026-01-01/candidates.json"), {"candidates": [PAPER]})
    save(Path("research/recommended/2026-01-02/candidates.json"),
         {"candidates": [PAPER | {"id": "pubmed:456", "title": "Latest", "url": "https://pubmed.ncbi.nlm.nih.gov/456/"}]})
    save(Path("research/config.json"), {"comparison": {"column": "age", "name": "연령대", "values": ["0~39", "40+"]},
         "research_question": "연령대별 건수를 비교합니다.", "metrics": ["건수"], "query_name": "approved",
         "fixed_model": {"name": "none", "target": "none"}})
    sql = Path("research/queries/approved.sql")
    sql.parent.mkdir()
    sql.write_text("SELECT count(*) FROM llm.hospital")
    save(Path("research/analysis/_profile/data-profile.json"),
         {"record_unit": "영상 한 장", "source": "PRIVATE_SITE", "n_records": 10, "n_subjects": 8,
          "generated_at": "2026-01-01", "columns": [
              {"name": "age", "role": "subgroup", "missing_rate": 0, "distribution": {"PRIVATE_SITE": 10}},
              {"name": "institution_code", "role": "other", "missing_rate": 0, "distribution": {"PRIVATE_SITE": 10}}]})
    return tmp_path


def answer():
    return dict.fromkeys(probing.TEXT, "연령대별 영상 건수 확인") | {
        "id": PAPER["id"], "url": PAPER["url"], "evidence": "radiographs grouped by patient age",
        "column": "age", "feasibility": "부분 가능", "scope": "범위 내"}


def test_official_identity_before_request(study, monkeypatch):
    monkeypatch.setenv("RUNNER_TEMP", str(study))
    save(study / "issue.json", ISSUE | {"body": ISSUE["body"].replace(PAPER["url"], "fIrSt")})
    invoke(monkeypatch, "request")
    for payload, reason in ((b"<PubmedArticleSet/>", "ID"), (b"bad", "조회"),
                            (b"<PubmedArticleSet><PubmedArticle><MedlineCitation><PMID>123</PMID>"
                             b"<Article><ArticleTitle>Other</ArticleTitle></Article></MedlineCitation>"
                             b"</PubmedArticle></PubmedArticleSet>", "제목")):
        monkeypatch.setattr(public_text, "fetch", lambda url: payload)
        with pytest.raises(ValueError, match=reason):
            invoke(monkeypatch, "request")


def test_official_version_and_title(monkeypatch):
    paper = {"id": "arxiv:2612.12345v1", "title": "A study: MRI", "url": "https://arxiv.org/abs/2612.12345v1"}
    monkeypatch.setattr(public_text, "fetch", lambda url: b'<feed xmlns="http://www.w3.org/2005/Atom">'
                        b'<entry><id>http://arxiv.org/abs/2612.12345v1</id><title>A   STUDY: MRI</title></entry></feed>')
    public_text.verify_identity(paper)
    with pytest.raises(ValueError, match="ID"):
        public_text.verify_identity(paper | {"id": "arxiv:2612.12345v2", "url": paper["url"][:-1] + "2"})
    monkeypatch.setattr(public_text, "fetch", lambda url: b'{"id":"https://openalex.org/W123","title":"A study: MRI"}')
    public_text.verify_identity(paper | {"id": "openalex:W123", "url": "https://openalex.org/W123"})
    with pytest.raises(ValueError, match="제목"):
        public_text.verify_identity({"id": "openalex:W123", "url": "https://openalex.org/W123", "title": "Other"})


def test_foundry_never_enters_plan_as_local_model(study):
    cfg = probing.read(probing.CONFIG)
    cfg["fixed_model"] = {"target": "azure-ai-foundry", "name": "risk"}
    save(probing.CONFIG, cfg)
    with pytest.raises(ValueError, match="호출"):
        probing.prepare(ISSUE)


def test_historical_choice_and_frozen_plan(study):
    request, plan, meta = probing.prepare(ISSUE)
    assert request["papers"][0]["title"] == "First"
    assert "PRIVATE_SITE" not in json.dumps(request) and "institution_code" not in json.dumps(request)
    assert plan["research_question"] not in json.dumps(request, ensure_ascii=False)
    assert plan["planned_model"]["name"] == "none" and plan["metrics"] == ["건수"]
    report = probing.report(request, plan, meta, answer())
    assert "```mermaid" in report and "Merge" in report and "부분 가능" in report
    assert "2026-01-01" in report
    assert probing.prepare(ISSUE | {"body": ISSUE["body"].replace(PAPER["url"], "First")})[0] == request


@pytest.mark.parametrize("change", [{"id": "pubmed:456"}, {"url": "https://example.org"},
                                   {"column": "sex"}, {"method": "unknown"}, {"method": "링크 https://x.org"},
                                   {"evidence": "name@example.org"}, {"query": "new"}, {"scope": "임의"},
                                   {"feasibility": "자동 승인"}])
def test_reject_unverified_response(study, change):
    with pytest.raises(ValueError):
        probing.report(*probing.prepare(ISSUE), answer() | change)


@pytest.mark.parametrize("body", [ISSUE["body"].replace("123/", "456/"), ISSUE["body"] + "\n### 후보 ID\npubmed:123",
                                  ISSUE["body"] + "\n### 추가 요청\n새로운 모델 실행",
                                  ISSUE["body"] + "\n### 확인 관점\n임의 분석"])
def test_reject_mismatched_request(study, body):
    with pytest.raises(ValueError):
        probing.prepare(ISSUE | {"body": body})


def test_generated_gate(study):
    scaffold_workflows("research/config.json")
    workflows = Path(".github/workflows")
    plan = yaml.safe_load((workflows / "research-plan.yml").read_text(encoding="utf-8"))
    run = yaml.safe_load((workflows / "research-run.yml").read_text(encoding="utf-8"))
    assert "paper-probing.lock.yml" in str(plan) and "fetch-data" not in str(plan)
    retry = next(step for step in plan["jobs"]["plan"]["steps"] if step.get("id") == "retry")
    assert "research-run.yml" in retry["run"] and "pr merge" not in str(plan)
    assert "probing verify" in str(run["jobs"]["resolve"])
    assert "rec_root=" in str(run["jobs"]["run"])
    steps = plan["jobs"]["plan"]["steps"]
    assert "public_paper" not in plan["jobs"]
    assert "paper-only.lock.yml" not in str(plan) and "probing.json" not in str(plan)
    child = yaml.safe_load((Path(__file__).parents[2] / ".github/workflows/paper-probing.lock.yml").read_bytes())
    publish = child["jobs"]["publish"]
    assert {"agent", "detection", "safe_outputs"} <= set(publish["needs"])
    assert "detection_conclusion == 'success'" in publish["if"]
    assert "needs.agent.outputs.output" in str(publish) and "gh pr create" in str(publish)
    assert "probing.json" not in str(publish) and "plan.json" in str(publish)
    assert "RUN_AGENT_TOKEN" not in str(plan["jobs"]["plan"])
    assign = plan["jobs"]["assign"]
    assert "github.event_name == 'issues'" in assign["if"] and "github.run_attempt == '1'" in assign["if"]
    assert "repository.visibility == 'public'" in assign["if"] and "repository.owner.type == 'User'" in assign["if"]
    route = next(step["run"] for step in steps if step.get("id") == "route")
    assert "collaborators/$GITHUB_ACTOR/permission" in route and "maintain" in route
    assert "author_association" not in route
    assert "assign" in plan["jobs"]["plan"]["needs"] and "needs.assign.outputs.note" in str(steps)
    assert "COPILOT_ASSIGN_TOKEN" in str(assign)
    assert all("COPILOT_ASSIGN_TOKEN" not in str(job) for key, job in plan["jobs"].items() if key != "assign")
    consult = plan["jobs"]["consult"]
    assert "paper-consult.lock.yml" in str(consult) and "RUN_AGENT" not in str(consult)
    assert "research-run.yml" not in str(consult) and "Assignees" not in str(plan)
    assert consult["permissions"]["contents"] == "read"
    assert "consult" not in plan["jobs"]["plan"]["if"]


def test_consultation_uses_only_public_context(study):
    doc = consultation.request(ISSUE, "@copilot PRIVATE_TEXT 촬영 방향으로 변경하면 정확도도 비교할 수 있어?")
    assert doc["comparison_column"] == "age" and doc["intent"] == "change"
    assert doc["topics"] == ["촬영 방향", "정확도"]
    for private in ("PRIVATE_TEXT", "PRIVATE_SITE", "연령대별 건수를 비교합니다.", "institution_code"):
        assert private not in json.dumps(doc, ensure_ascii=False)
    assert consultation.request(ISSUE, "@copilot 그럼 어떤 분석이 가능해?")["topics"] == ["가능한 분석"]
    assert consultation.request(ISSUE, "@copilot 왜 보류됐어?")["topics"] == ["보류 사유"]
    result = {"column": "age", "answer": "연령대별로 비교할 수 있습니다.", "limit": "원인은 알 수 없습니다."}
    assert result["answer"] in consultation.render(doc, result)
    answer_text = "촬영 방향은 view_position으로 표시합니다. ".ljust(385, "가")
    assert answer_text in consultation.render(doc, result | {"answer": answer_text})
    assert "findings_label" in consultation.render(doc, result | {"limit": "findings_label의 한계입니다."})
    for blocked in ("승인_완료", "실행_했습니다", "변수 view_position@example.org", "변수 view_position.org",
                    "변수 @copilot", "변수 view_position 010-1234-5678", "변수 __name__", "변수 x_12345"):
        with pytest.raises(ValueError):
            consultation.render(doc, result | {"answer": blocked})
    for bad in ({"column": "sex"}, {"extra": "text"}, {"answer": "@copilot"}, {"answer": "a@example.org"},
                {"limit": "https://example.org"}, {"answer": "승인 완료\n/retry"}, {"answer": "<!-- study-hold: -->"}):
        with pytest.raises(ValueError):
            consultation.render(doc, result | bad)


def test_issue_consult_rechecks_before_posting_once(study, monkeypatch):
    from harness.recommend import run_followup

    issue = ISSUE | {"url": "https://api.github.com/repos/o/r/issues/8"}
    comment = {"id": 42, "body": "@copilot 그럼 어떤 분석이 가능해?", "user": {"type": "User", "login": "alice"}}
    event = {"repository": {"full_name": "o/r"}, "action": "created", "issue": issue, "comment": comment}
    save(study / "event", event)
    for name, value in {"GITHUB_REPOSITORY": "o/r", "GITHUB_ACTOR": "alice", "GITHUB_RUN_ATTEMPT": "1",
                        "GITHUB_REF": "refs/heads/main", "GITHUB_EVENT_PATH": "event", "GITHUB_OUTPUT": "out",
                        "RUNNER_TEMP": str(study)}.items():
        monkeypatch.setenv(name, value)
    live = comment | {"issue_url": issue["url"], "created_at": "t", "updated_at": "t"}
    permission = {"permission": "write"}
    _, _, meta = probing.prepare(issue)
    bot = {"login": "github-actions[bot]"}
    hold = f"<!-- study-hold:{meta['inputs']['research/config.json']}:{meta['issue_hash']} -->"
    history = [{"user": bot, "body": f"<!-- research-plan-result:attempt:1:1 -->\n{hold}\n**추가 준비**\nPRIVATE"}]

    def api(endpoint, *, payload=None):
        if payload:
            assert endpoint == "repos/o/r/issues/8/comments"
            history.append({"user": bot, **payload})
            return
        return {"repos/o/r": {"private": True, "visibility": "private", "has_pages": False}, "repos/o/r/issues/8": issue,
                "repos/o/r/issues/comments/42": live, "repos/o/r/collaborators/alice/permission": permission}[endpoint]

    monkeypatch.setattr(run_followup, "api", api)
    monkeypatch.setattr(run_followup, "pages", lambda path: [history])
    monkeypatch.setattr(sys, "argv", ["consultation", "prepare"])
    consultation.main()
    doc = probing.read(study / "consult-input.json")
    assert doc["hold"] == "추가 준비" and "PRIVATE" not in str(doc)
    assert Path("out").read_text() == "ready=true\n"
    save(study / "response/consult.json", {"column": "age", "answer": "연령대 비교입니다.", "limit": "원인은 모릅니다."})
    monkeypatch.setattr(sys, "argv", ["consultation", "publish"])
    permission["permission"] = "read"
    consultation.main()
    permission["permission"] = "admin"
    live["updated_at"] = "later"
    with pytest.raises(ValueError, match="변경"):
        consultation.main()
    live["updated_at"] = "t"
    assert len(history) == 1
    consultation.main()
    consultation.main()
    assert len(history) == 2 and "연령대 비교입니다." in history[-1]["body"]
    assert "Assignees" not in history[-1]["body"]


@pytest.mark.skipif(not shutil.which("bash"), reason="실행 틀은 Bash 사용")
@pytest.mark.parametrize("status", ["success", "failure"])
def test_generated_consult_dispatch(study, status):
    scaffold_workflows("research/config.json")
    jobs = yaml.safe_load(Path(".github/workflows/research-plan.yml").read_bytes())["jobs"]
    script, = [s["run"] for s in jobs["consult"]["steps"] if "paper-consult.lock.yml" in s.get("run", "")]
    stub = """
    export GITHUB_REPOSITORY=o/r GITHUB_RUN_ID=123 GITHUB_RUN_ATTEMPT=1 RUNNER_TEMP=temp GITHUB_ENV=env
    gh() {
      echo "$*" >> calls
      case "$*" in
        *dispatches*) echo 456 ;;
        *runs/456*) echo "$STATUS" ;;
        "run download 456 -n consult.json -D temp/response") return 0 ;;
        *) exit 2 ;;
      esac
    }
    """
    run = subprocess.run([shutil.which("bash"), "-e", "-c", f"STATUS={status}\n" + stub + script], capture_output=True)
    calls = Path("calls").read_text()
    assert calls.count("dispatches") == 1 and "inputs[plan_run]=123" in calls and "inputs[attempt]=1" in calls
    assert (run.returncode == 0) == ("run download" in calls) == (status == "success")


@pytest.mark.skipif(not shutil.which("bash"), reason="실행 틀은 Bash 사용")
@pytest.mark.parametrize("child", ["paper-consult", "paper-probing"])
@pytest.mark.parametrize("outcome,count", [("404", 13), ("recover", 3), ("503", 13), ("403", 1), ("cancelled", 1)])
def test_child_visibility(study, child, outcome, count):
    scaffold_workflows("research/config.json")
    jobs = yaml.safe_load(Path(".github/workflows/research-plan.yml").read_bytes())["jobs"]
    script, = [s["run"] for j in jobs.values() for s in j["steps"] if child + ".lock.yml" in s.get("run", "")]
    stub = r"""
    export GITHUB_REPOSITORY=o/r GITHUB_RUN_ID=123 GITHUB_RUN_ATTEMPT=1 RUNNER_TEMP=. GITHUB_ENV=env
    export ISSUE_NUM=8 GITHUB_SERVER_URL=https://github.com
    sleep() { echo "$1" >> sleeps; }
    python() { :; }
    gh() {
      echo "$*" >> calls
      case "$*" in
        *dispatches*) echo 456 ;;
        *runs/456*)
          if [ "$MODE" = recover ]; then
            if [ "$(wc -l < calls)" -ge 4 ]; then echo success; return 0; fi
            echo 'gh: Not Found (HTTP 404)' >&2; return 1
          fi
          if [ "$MODE" = cancelled ]; then echo cancelled; return 0; fi
          echo "gh: error (HTTP $MODE)" >&2; return 1 ;;
        "pr view research/plan-8-123-1 "*) echo https://github.com/o/r/pull/12 ;;
        "workflow run research-atlas.yml "*) return 0 ;;
        "run download 456 "*|*"issues/"*) return 0 ;;
        *) return 2 ;;
      esac
    }
    """
    run = subprocess.run([shutil.which("bash"), "-e", "-c", f"MODE={outcome}\n" + stub + script], capture_output=True)
    calls = Path("calls").read_text()
    assert calls.count("dispatches") == 1 and calls.count("runs/456") == count
    action = "pr view" if child == "paper-probing" else "run download"
    assert (run.returncode == 0) == (action in calls) == (outcome == "recover"), run.stderr
    if child == "paper-probing":
        assert "run download" not in calls
    if count > 1:
        assert Path("sleeps").read_text().splitlines() == ["5"] * (count - 1)
    if outcome != "recover":
        assert outcome in Path("env").read_text(encoding="utf-8")


@pytest.mark.parametrize("case", ["ok", "existing", "comment", "free", "missing", "denied", "unknown", "prior", "changed",
                                  "403", "private", "mismatch"])
def test_assignment_is_additive_and_once(study, monkeypatch, case):
    from harness.recommend import assignment as a

    monkeypatch.setenv("GITHUB_REPOSITORY", "o/r")
    monkeypatch.setenv("GITHUB_ACTOR", "owner")
    monkeypatch.setenv("COPILOT_ASSIGN_TOKEN", "" if case == "missing" else "test-only")
    issue = ISSUE | {"assignees": [{"login": "owner"}], "comments": int(case == "comment"),
                     "user": {"type": "User", "login": "owner"}}
    if case == "existing":
        issue["assignees"].append({"login": a.BOT})
    if case == "free":
        issue["body"] += " 임의 입력"
    writes = []

    def api(path, *, token="", payload=None):
        if payload:
            assert path == "repos/o/r/issues/8/assignees" and token == "test-only"
            writes.append(payload)
            if case == "unknown":
                raise subprocess.CalledProcessError(1, "gh")
            if case == "403":
                raise subprocess.CalledProcessError(1, "gh", stderr=b"gh: Forbidden (HTTP 403)")
            return issue | {"assignees": issue["assignees"] + [{"login": a.BOT}]}
        if path == "user":
            return {"login": "other" if case == "mismatch" else "owner"}
        if path.endswith("/permission"):
            return {"permission": "read" if case == "denied" else "admin"}
        if path.endswith("/issues/8"):
            return issue | {"body": "changed"} if case == "changed" else issue
        if path == "repos/o/r":
            if case == "private":
                return dict(private=True, visibility="private", has_pages=False, owner={"type": "User"})
            return dict(private=False, visibility="public", has_pages=False, owner={"type": "User"})
        if "data-source" in path:
            return {"sha": a.run_followup.DEMO_BLOB}
        raise AssertionError(path)

    monkeypatch.setattr(a.run_followup, "api", api)
    monkeypatch.setattr(a.run_followup, "pages", lambda path: [[{"event": "assigned", "assignee": {"login": a.BOT}}]
                                                              if case == "prior" else []])
    reply = a.assign(issue)
    assert len(writes) == int(case in ("ok", "unknown", "403"))
    assert "임의 입력" not in reply
    if writes:
        assert writes[0]["assignees"] == [a.BOT]
        assert writes[0]["agent_assignment"]["custom_agent"] == "medical-sdlc-run"
        assert "병합" in writes[0]["agent_assignment"]["custom_instructions"]
    if case == "unknown":
        assert "미확인" in reply
    if case == "403":
        assert "HTTP 403" in reply and "Assignees" in reply
    if case == "ok":
        assert "배정했습니다" in reply


def test_held_issue_build_merge_and_recheck(study, monkeypatch):
    from harness.recommend import run_followup
    demo = Path(__file__).parents[2] / "data/demo/data-source.json"
    for name in ("data/demo/data-source.json", "data/data-source.json"):
        path = Path(name)
        path.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(demo, path)
    cfg = probing.read(probing.CONFIG)
    cfg.update(comparison_preset="sex", research_question="성별 비교")
    save(probing.CONFIG, cfg)
    prepare_build(study)
    before = probing.CONFIG.read_bytes().decode()
    profile = probing.read(probing.PROFILE)
    profile["record_unit"] = probing.read(probing.CONFIG)["record_unit"]
    profile["columns"] = [{"name": c, "role": "subgroup", "missing_rate": 0, "distribution": {"A": 4}}
                          for c in ("sex", "view_position")]
    save(probing.PROFILE, profile)
    issue = ISSUE | {"body": ISSUE["body"].replace("연령대별", "촬영 방향별")}
    assert probing.conflicting_group(probing.prepare(issue)[0])
    cfg = probing.read(probing.CONFIG)
    save(probing.CONFIG, cfg | {"comparison_preset": "view", "research_question": "촬영 방향별 비교"})
    prepare_build(study)
    pr = {"merged": True, "merged_by": {"type": "User"}, "title": "[Build #8:31:view_position]",
          "base": {"ref": "main"}, "head": {"repo": {"full_name": "o/r"}}, "merge_commit_sha": "abc",
          "created_at": "2026-12-16T12:00:00Z"}
    monkeypatch.setenv("GITHUB_REPOSITORY", "o/r")
    monkeypatch.setenv("STUDY_GATE", "1")
    monkeypatch.setattr(probing, "api", lambda path: pr)
    monkeypatch.setattr(probing, "held_scope", lambda *args: (run_followup.fingerprint(before), 30))
    monkeypatch.setattr(probing, "resume_comment", lambda *args, **kw: {
        "body": "@copilot 촬영 방향으로 변경해서 진행해줘", "created_at": "2026-12-16T11:00:00Z"})
    monkeypatch.setattr(subprocess, "check_output", lambda args, **kw: {
        "log": "abc", "show": before.encode(), "diff": "research/config.json\nresearch/queries/demo_cohort_by_view.sql\n"
        ".github/workflows/research-run.yml\n.github/ISSUE_TEMPLATE/paper-analysis.yml"}[args[1]])
    request, plan, meta = probing.prepare(issue, build="42")
    assert request["comparison_column"] == "view_position" and meta["change_comment"] == "31"
    assert plan["research_question"] == "촬영 방향별 비교" and not probing.conflicting_group(request)
    pr["merged_by"]["type"] = "Bot"
    with pytest.raises(ValueError):
        probing.prepare(issue, build="42")


def test_named_resume_cannot_choose_another_column(study, monkeypatch):
    monkeypatch.setattr(probing, "resume_comment", lambda *args: {"body": "@copilot 기존에 승인한 성별 기준으로 진행해줘"})
    with pytest.raises(ValueError, match="기존 승인"):
        probing.prepare(ISSUE, resume="123")


@pytest.mark.parametrize("interest", ["", "_No response_", "다른 질문입니다. 별도 자료를 사용해 주세요.", "성별이 아닌 연령대별 건수"])
def test_optional_interest_never_changes_the_approved_plan(study, interest):
    original = probing.prepare(ISSUE, "2026-12-16T00:00:00+00:00")[1]
    issue = ISSUE | {"body": ISSUE["body"].replace(original["research_question"], interest)}
    request, plan, meta = probing.prepare(issue, original["created_at"])
    assert plan == original
    assert not probing.conflicting_group(request)
    assert "다른 질문" not in json.dumps([request, meta], ensure_ascii=False)
    assert "승인" in probing.report(request, plan, meta, answer())


def assessment(monkeypatch, response):
    message = json.dumps({k: v for k, v in response.items() if k != "url"}, ensure_ascii=False)
    review_message(monkeypatch, message)


def review_message(monkeypatch, message):
    item = {"type": "review_plan", "message": message}
    monkeypatch.setenv("ASSESSMENT", json.dumps({"items": [item], "errors": []}))


def invoke(monkeypatch, mode):
    monkeypatch.setattr(sys, "argv", ["probing", mode, "8"])
    probing.main()


def dive(study):
    save(study / "answer/paper.json", {"id": PAPER["id"], "url": PAPER["url"], "scope": "초록 기반 제한 분석",
         "critique": critique(PAPER["abstract"]),
         "evidence": "radiographs grouped by patient age", "eli5": _ai_dive()["eli5"],
         "overview5": _ai_dive()["overview5"], "paper_results": "결과 미확인"})


def test_plan_and_approved_reading_allow_unverified_excerpts(study):
    quote = "An AI paraphrase"
    probing.report(*probing.prepare(ISSUE), answer() | {"evidence": quote})
    dive(study)
    output = probing.read(study / "answer/paper.json")
    del output["evidence"]
    ref = output["critique"]["references"][0]
    del ref["unit"]
    ref["quote"] = quote
    public = paper_only.selection(ISSUE)
    doc = paper_only.validate(public, output, 8)
    assert not doc["evidence"]
    assert doc["critique"]["references"][0]["quote"] == quote
    assert doc["critique"]["references"][0]["unit"] != "Abstract"
    paper_only.validate(public, paper_only.public_output(doc), 8, approved=True)


def test_paper_why_unwraps_only_safe_complete_comparisons(study):
    dive(study)
    output = probing.read(study / "answer/paper.json")
    rows = [{"alternative": "기준선", "comparison": "비교 내용"}]
    wrapper = {"alternative": "비교 방법", "comparison": rows}
    output["eli5"]["why"] = wrapper
    assert paper_only.validate(PAPER, output, 8)["eli5"]["why"] == rows
    assert output["eli5"]["why"] == wrapper
    for bad in (wrapper | {"alternative": "user@example.org"}, wrapper | {"unexpected": "값"},
                wrapper | {"comparison": []}, wrapper | {"comparison": [*rows, {"alternative": "누락"}]},
                wrapper | {"comparison": [rows[0] | {"comparison": "https://example.org"}]}):
        output["eli5"]["why"] = bad
        with pytest.raises(ValueError):
            paper_only.validate(PAPER, output, 8)


def test_result_paper_before_pr_uses_only_selected_evidence(study):
    from harness.core.paper_dive import write_placeholder
    from harness.recommend import result_preflight

    base = study / "research/analysis/8"
    save(base / "plan.json", {"issue_number": 8, "reference_paper": PAPER["id"]})
    history, _ = probing.select(PAPER["id"], PAPER["url"])
    path = write_placeholder(base, rec_root=history.parent)
    public = paper_only.selection(ISSUE)
    save(study / "public.json", public | {"source": paper_only.abstract_only(public)})
    dive(study)
    response = probing.read(study / "answer/paper.json")
    with pytest.raises(ValueError):
        result_preflight.apply_paper(base, study, response | {"id": "pubmed:456"})
    assert probing.read(path)["generated_by"] == "placeholder"
    result_preflight.apply_paper(base, study, response)
    final = probing.read(path)
    assert final["generated_by"] == "ai-deep-dive" and final["critique"] == response["critique"]
    assert final["url"] == public["url"] and final["issue_number"] == 8


def test_publish_uses_only_selected_url(study, monkeypatch):
    save(study / "issue.json", ISSUE)
    monkeypatch.setenv("RUNNER_TEMP", str(study))
    invoke(monkeypatch, "request")
    response = answer()
    del response["url"], response["evidence"]
    response["reason"] = '논문에서 "영상" 단위로 비교합니다.'
    message = json.dumps(response, ensure_ascii=False)
    for invalid in (
        '{"url":"(pubmed.ncbi.nlm.nih.gov/redacted),"column":"view_position"}',
        json.dumps(response | {"url": PAPER["url"]}),
        json.dumps(response | {"evidence": PAPER["url"]}),
        json.dumps(response | {"evidence": ["중첩된 근거"]}),
        json.dumps(response | {"reason": "가려진 링크 (example.org/redacted)"}),
        '{"id":"pubmed:456",' + message[1:],
        json.dumps(message), response,
    ):
        review_message(monkeypatch, invalid)
        with pytest.raises(ValueError, match="사전 조사|중복"):
            invoke(monkeypatch, "publish")
        assert not (study / "pr.md").exists()
        assert not (study / "research/analysis/8/plan.json").exists()
    review_message(monkeypatch, message)
    invoke(monkeypatch, "publish")
    assert PAPER["url"] in (study / "pr.md").read_text()
    assert probing.read(study / "research/analysis/8/plan.json")["approval_basis"]["url"] == PAPER["url"]


def test_probe_requires_matching_paper_and_unchanged_request(study, monkeypatch):
    save(study / "issue.json", ISSUE)
    monkeypatch.setenv("RUNNER_TEMP", str(study))
    invoke(monkeypatch, "request")
    assessment(monkeypatch, answer())
    invoke(monkeypatch, "assess")
    assert not (study / "research/analysis/8").exists()
    assessment(monkeypatch, answer() | {"id": "pubmed:456"})
    with pytest.raises(ValueError):
        invoke(monkeypatch, "publish")
    assessment(monkeypatch, answer())
    save(study / "issue.json", ISSUE | {"body": ISSUE["body"] + " 수정"})
    with pytest.raises(ValueError):
        invoke(monkeypatch, "publish")
    assert not (study / "research/analysis/8").exists()


def test_paper_evidence_is_optional_and_never_verified(study):
    dive(study)
    original = probing.read(study / "answer/paper.json")
    public = paper_only.selection(ISSUE)
    notes = original["critique"].copy()
    block = {key: notes.pop(key) for key in ("references", "comparisons", "unavailable")}
    flat = original | {"critique": notes} | block
    assert paper_only.validate(public, flat, 8) == paper_only.validate(public, original, 8)
    assert paper_only.validate(public, flat | {"title": " FIRST "}, 8)["title"] == PAPER["title"]
    with pytest.raises(ValueError, match="제목"):
        paper_only.validate(public, flat | {"title": "Second"}, 8)
    assert "references" in flat and "references" not in notes
    for bad in (flat | {"extra": True}, flat | {"critique": notes | {"extra": True}}):
        with pytest.raises(ValueError, match="형식"):
            paper_only.validate(public, bad, 8)
    for change in ({"evidence": "not in the abstract"}, {"references": []}, {"comparisons": "no table"},
                   {"references": [{"quote": "short"}] * 31}, {"paper_results": "결과는 99%입니다."}):
        paper_only.validate(public, flat | change, 8)
    with pytest.raises(ValueError):
        paper_only.validate(public, flat | {"references": ["name@example.org"]}, 8)


def test_metric_cutoffs_in_reports_and_original_quotes(study):
    dive(study)
    output = probing.read(study / "answer/paper.json")
    request, plan, meta = probing.prepare(ISSUE)
    for text in ("Recall@5", "Precision@10", "nDCG@20", "@copilot", "user@5", "Recall@5-team",
                 "Recall@5.example.org", "x.Recall@5", "Recall@05", "Recall@5 @user", "Recall@5user"):
        quote = f"The study used {text} for retrieval."
        paper = paper_only.selection(ISSUE) | {"abstract": quote}
        request["papers"][0]["abstract"] = quote
        response = answer() | {"evidence": quote, "metrics": f"검색 지표는 {text}입니다."}
        doc = output | {"critique": critique(quote), "evidence": quote, "paper_results": text,
                        "eli5": output["eli5"] | {"goal": text}}
        if text in ("Recall@5", "Precision@10", "nDCG@20"):
            assert paper_only.validate(paper, doc, 8)["evidence"] == quote
            probing.report(request, plan, meta, response)
        else:
            with pytest.raises(ValueError):
                paper_only.validate(paper, doc, 8)
            with pytest.raises(ValueError):
                probing.report(request, plan, meta, response)


def test_missing_citations_are_not_invented(study, monkeypatch):
    dive(study)
    path = study / "answer/paper.json"
    output = probing.read(path)
    public = paper_only.selection(ISSUE)
    ref = output["critique"]["references"][0]
    del output["evidence"]
    del ref["unit"]
    doc = paper_only.validate(public, output, 8)
    assert not doc["evidence"]
    assert doc["critique"]["references"][0]["unit"] != "Abstract"
    assert "unit" not in ref and "evidence" not in output
    save(path, output)
    save(study / "issue.json", ISSUE)
    assessment(monkeypatch, answer())
    monkeypatch.setenv("RUNNER_TEMP", str(study))
    invoke(monkeypatch, "request")
    invoke(monkeypatch, "publish")
    assert not (study / "research/analysis/8/probing.json").exists()
    assert paper_only.validate(public, paper_only.public_output(doc), 8, approved=True) == doc


@pytest.mark.parametrize("fault,reason", [
    ("valid", ""), ("repair", ""), ("coverage", ""), ("invalid", ""), ("missing", ""),
    ("unsafe", "해설에 허용되지 않는 정보 포함"),
])
def test_paper_cli_exports_only_safe_status(study, monkeypatch, fault, reason):
    monkeypatch.setenv("RUNNER_TEMP", str(study))
    monkeypatch.setenv("ISSUE_NUM", "8")
    env = study / "status"
    monkeypatch.setenv("GITHUB_ENV", str(env))
    save(study / "paper-issue.json", ISSUE)
    monkeypatch.setattr(paper_only, "acquire", paper_only.abstract_only)
    monkeypatch.setattr(sys, "argv", ["paper_only", "prepare"])
    paper_only.main()
    assert not env.exists()
    dive(study)
    path = study / "answer/paper.json"
    output = probing.read(path)
    ref = output["critique"]["references"][0]
    if fault in ("repair", "coverage", "missing"):
        del output["evidence"]
    if fault == "repair":
        del ref["unit"]
    if fault == "coverage":
        ref["parts"].remove(2)
    if fault in ("invalid", "missing"):
        ref["quote"] = "NEVER_PRINT_THIS\nPAPER_ERROR=unsafe"
    if fault == "unsafe":
        ref["quote"] = "name@example.org\nPAPER_ERROR=unsafe"
    save(path, output)
    monkeypatch.setattr(sys, "argv", ["paper_only", "validate"])
    if reason:
        with pytest.raises(ValueError):
            paper_only.main()
        assert probing.read(path) == output
    else:
        paper_only.main()
        paper_only.validate(paper_only.selection(ISSUE), probing.read(path), 8, approved=True)
    if reason:
        assert env.read_text(encoding="utf-8").splitlines() == [f"PAPER_ERROR={reason}"]
    else:
        assert not env.exists()


def test_blank_question_keeps_same_historical_paper_through_result_review(study, monkeypatch):
    issue = ISSUE | {"body": ISSUE["body"].replace("연령대별 건수를 비교합니다.", "_No response_")}
    public = paper_only.selection(issue)
    save(study / "issue.json", issue)
    monkeypatch.setenv("RUNNER_TEMP", str(study))
    invoke(monkeypatch, "request")
    assessment(monkeypatch, answer())
    invoke(monkeypatch, "publish")
    base = study / "research/analysis/8"
    plan = probing.read(base / "plan.json")
    _, paper = probing.select(plan["reference_paper"], plan["approval_basis"]["url"])
    analysis = {"disclosure_status": "publishable", "evidence": [{"source_ref": "research/queries/approved.sql"}],
                "query_results": [{"query_name": "approved", "params": {},
                                   "rows": [{"comparison_group": "40+", "n_records": 4}]}]}
    execution = {"model": {"name": "none"}, "runtime": "none", "status": "not_applicable",
                 "disclosure_status": "not_run", "conditions": []}
    payload = result_review.evidence(plan, paper, analysis, execution)
    assert payload["paper"] == {k: public[k] for k in ("id", "url", "abstract")}
    assert payload["counts"] == [{"group": "G2", "n_records": 4}]
    assert plan["research_question"] not in json.dumps(payload, ensure_ascii=False)


@pytest.mark.parametrize("interest", ["촬영 방향별", "view_position별", "성별", "연령대와 촬영 방향별"])
def test_conflicting_group_cannot_be_replaced_by_positive_ai_answer(study, monkeypatch, interest):
    save(study / "issue.json", ISSUE | {"body": ISSUE["body"].replace("연령대별", interest)})
    monkeypatch.setenv("RUNNER_TEMP", str(study))
    invoke(monkeypatch, "request")
    assessment(monkeypatch, answer())
    invoke(monkeypatch, "assess")
    assert "비교 기준 선택 필요" in (study / "hold.md").read_text(encoding="utf-8")
    invoke(monkeypatch, "publish")
    assert "/resume-approved" in (study / "hold.md").read_text(encoding="utf-8")
    assert not (study / "pr.md").exists()


def test_outside_comparison_waits_for_explicit_resume(study, monkeypatch):
    save(study / "issue.json", ISSUE | {"body": ISSUE["body"].replace("연령대별", "촬영 방향별")})
    monkeypatch.setenv("RUNNER_TEMP", str(study))
    invoke(monkeypatch, "request")
    assessment(monkeypatch, answer() | {
        "scope": "범위 밖", "feasibility": "추가 준비", "reason": "비교 기준이 일치하지 않습니다",
    })
    invoke(monkeypatch, "publish")
    assert "요청한 비교 기준과 승인된 기준이 다릅니다" in (study / "hold.md").read_text(encoding="utf-8")
    assert not (study / "research/analysis/8/plan.json").exists()
    (study / "hold.md").unlink()
    monkeypatch.setenv("RESUME_COMMENT", "123")
    monkeypatch.setattr(probing, "resume_comment", lambda num, cid: {"id": 123, "body": "@copilot 그러면 기존에 승인한 연령대 기준으로 진행해줘"})
    invoke(monkeypatch, "request")
    request = probing.read(study / "request.json")
    assert "interest_topics" not in request and "suggestion" not in request
    assessment(monkeypatch, answer())
    dive(study)
    invoke(monkeypatch, "publish")
    assert probing.read(study / "research/analysis/8/plan.json")["comparisons"][0]["column"] == "age"
    body = (study / "pr.md").read_text(encoding="utf-8")
    assert "123" in body and "실행에서 제외" in body
    assert "촬영 방향별 건수" not in body


def test_versioned_candidate_and_ct_warning(study, monkeypatch):
    # 전달된 D-036 서지 사항만 실제 값이다. 초록·판단은 테스트용이다.
    cid = "arxiv:2612.22637v1"
    item = PAPER | {"id": cid, "url": "https://arxiv.org/abs/2612.22637v1",
                    "review": dict.fromkeys(review.FIELDS, "연령대별 건수를 비교합니다."),
                    "title": "Text-Bridged Contrastive Pretraining with Privileged CT Information for Chest Radiographs",
                    "abstract": "Synthetic test of CT requirements for chest radiographs."}
    save(Path("research/recommended/2026-01-01/candidates.json"), {"candidates": [item]})
    report = render({"warnings": [], "candidates": [item], "approved_question": "연령대별 건수를 비교합니다."}, "https://github.com/o/r")
    params = parse_qs(urlsplit(report.split("](")[-1].split(")")[0]).query)
    body = "\n\n".join(f"### {heading}\n\n{params[key][0]}" for heading, key in
                       zip(probing.FIELDS, ("candidate_id", "target_paper", "focus_question")))
    body += "\n\n### 확인 관점\n\n라벨과 지표\n\n### 추가 요청\n\n추가 준비 사항 설명"
    with pytest.raises(ValueError):
        probing.prepare(ISSUE | {"body": body.replace("/2612.22637v1", "/2612.22637")})
    save(study / "issue.json", ISSUE | {"body": body})
    monkeypatch.setattr(public_text, "verify_identity", lambda paper: None)
    monkeypatch.setenv("RUNNER_TEMP", str(study))
    invoke(monkeypatch, "request")
    assert probing.read(study / "request.json")["focus"] == "라벨과 지표"
    assessment(monkeypatch, answer() | {"id": cid, "url": item["url"],
         "evidence": "CT requirements for chest radiographs", "scope": "미확인",
         "feasibility": "추가 준비", "requirements": "CT 보유 여부 미확인"})
    invoke(monkeypatch, "assess")
    assert not (study / "hold.md").exists()
    assert "CT 보유 여부 미확인" in (study / "warning.md").read_text(encoding="utf-8")
    dive(study)
    path = study / "answer/paper.json"
    save(path, probing.read(path) | {"id": cid, "url": item["url"]})
    invoke(monkeypatch, "publish")
    assert "CT 보유 여부 미확인" in (study / "pr.md").read_text(encoding="utf-8")
    assert probing.read(study / "research/analysis/8/plan.json")["reference_paper"] == cid


def test_demo_separates_original_question_from_approved_metrics(study):
    demo = Path(__file__).resolve().parents[2] / "data/demo"
    shutil.copytree(demo, study / "data/demo")
    shutil.copyfile(demo / "data-source.json", study / "data/data-source.json")
    save(probing.CONFIG, {"comparison_preset": "view", "research_question": "촬영 방향별로 어떤 차이가 관찰되나요?",
                          "fixed_model": {"name": "demo-cpu-majority-baseline", "target": "github-actions-cpu"}})
    prepare_build(study)
    profile = probing.read(probing.PROFILE)
    profile.update(record_unit="흉부 X선 영상 1장", columns=[
        {"name": "view_position", "role": "subgroup", "missing_rate": 0, "distribution": {"AP": 4, "PA": 6}},
        {"name": "findings_label", "role": "label", "missing_rate": 0, "distribution": {"No Finding": 7, "Other": 3}}])
    save(probing.PROFILE, profile)
    question = "view_position별 findings_label 분포를 ZeroR 기준선과 비교하면 어떤 편향이 드러나는가?"
    item = PAPER | {"review_status": review.AUTOMATIC,
                    "review": dict.fromkeys(review.FIELDS, "공개 초록 기준 확인") | {"question": question}}
    save(Path("research/recommended/2026-01-01/candidates.json"), {"candidates": [item]})
    request, plan, meta = probing.prepare(ISSUE | {"body": ISSUE["body"].replace("연령대별 건수를 비교합니다.", question)})
    assert request["suggestion"] == meta["question"] == question != plan["research_question"]
    body = probing.report(request, plan, meta, answer() | {"column": "view_position"})
    assert all(word in body for word in ("AP, PA", "소견 분포", "별도 표", "편향의 존재나 원인", "직접 비교하지"))
    assert "소견 없음(No Finding) 라벨 비율" in plan["metrics"]
    assert "교차 분포" in body and "AP: 4" not in body


@pytest.mark.parametrize("scope,feasibility", [
    ("범위 내", "부분 가능"), ("범위 밖", "부분 가능"), ("범위 내", "추가 준비"),
    ("범위 내", "판단 불가"), ("미확인", "판단 불가"), ("범위 밖", "추가 준비"),
])
def test_human_merge_and_retry_recheck(study, monkeypatch, scope, feasibility):
    cfg = probing.read(probing.CONFIG)
    if (scope, feasibility) == ("범위 밖", "추가 준비"):
        cfg.update(comparison={"column": "view_position", "name": "촬영 방향", "values": ["AP", "PA"]},
                   research_question="촬영 방향별 건수를 비교합니다.")
        save(probing.CONFIG, cfg)
        profile = probing.read(probing.PROFILE)
        profile["columns"][0].update(name="view_position", distribution={"AP": 6, "PA": 4})
        save(probing.PROFILE, profile)
    issue = ISSUE | {"body": ISSUE["body"].replace("연령대별 건수를 비교합니다.", cfg["research_question"])}
    scaffold_workflows("research/config.json")
    save(study / "issue.json", issue)
    monkeypatch.setenv("RUNNER_TEMP", str(study))
    invoke(monkeypatch, "request")
    request = probing.read(study / "request.json")
    assert not request.get("interest_topics") and "suggestion" not in request
    with pytest.raises(KeyError, match="ASSESSMENT"):
        invoke(monkeypatch, "publish")
    assert not (study / "research/analysis/8").exists()
    response = answer() | {"scope": scope, "feasibility": feasibility, "reason": "영상 종류가 다릅니다",
                           "column": cfg["comparison"]["column"]}
    assessment(monkeypatch, response)
    invoke(monkeypatch, "assess")
    assert not (study / "hold.md").exists()
    dive(study)
    invoke(monkeypatch, "publish")
    body = (study / "pr.md").read_text(encoding="utf-8")
    warning = (study / "warning.md").read_text(encoding="utf-8")
    assert not (study / "hold.md").exists()
    if scope == "범위 내" and feasibility == "부분 가능":
        assert not warning and "경고" not in body
    else:
        assert warning in body and "경고" in warning and response["reason"] in warning
        assert ("연관성" in warning) == (scope != "범위 내")
        assert ("수행 가능성" in warning) == (feasibility in ("추가 준비", "판단 불가"))
    base = Path("research/analysis/8")
    saved = probing.read(base / "plan.json")
    assert saved.pop("approval_basis") == dict(probing.prepare(issue, saved["created_at"])[2], url=PAPER["url"])
    assert saved == probing.prepare(issue, saved["created_at"])[1]
    assert saved["comparisons"] == [cfg["comparison"]]
    assert {p.name for p in base.iterdir()} == {"plan.json"}
    pr = {"number": 22, "merge_commit_sha": "abc", "merged": True, "merged_by": {"type": "User"},
          "base": {"ref": "main"}, "head": {"repo": {"full_name": "o/r"}, "ref": "research/plan-8-42-1"},
          "user": {"login": "github-actions[bot]"}, "changed_files": 2}
    files = [{"filename": p.as_posix(), "status": "added"} for p in base.iterdir()]
    pr["changed_files"] = 1
    initial = (base / "plan.json").read_bytes()
    replies = {"commits/abc/pulls": [pr], "pulls/22": pr, "pulls/22/files": files,
               "pulls/22/commits?per_page=1": [{"sha": "first", "author": {"login": "github-actions[bot]"}}],
               "contents/research/analysis/8/plan.json?ref=first": {"content": base64.b64encode(initial).decode()}}

    def fake(args, **kwargs):
        if args[0] == "git":
            assert args[1] == "log"
            return "abc\n"
        return json.dumps(replies[args[-1].removeprefix("repos/o/r/")])

    monkeypatch.setattr(subprocess, "check_output", fake)
    monkeypatch.setattr(subprocess, "run", lambda *args, **kwargs: None)
    for key, value in {"REF": "refs/heads/main", "SHA": "abc", "EVENT_NAME": "push", "REPOSITORY": "o/r"}.items():
        monkeypatch.setenv("GITHUB_" + key, value)
    invoke(monkeypatch, "verify")
    save(base / "plan.json", json.loads(initial) | {"metrics": ["다른 지표"]})
    with pytest.raises(ValueError, match="원본"):
        invoke(monkeypatch, "verify")
    # 기존 두 파일 승인본도 과거의 설명 수정 범위로만 허용한다.
    save(base / "plan.json", saved)
    probe = {"basis": probing.read(study / "basis.json"), "answer": response,
             "public_paper": paper_only.public_output(probing.read(study / "answer/paper.json"))}
    save(base / "probing.json", probe)
    initial = (base / "probing.json").read_bytes()
    pr["changed_files"] = 2
    files.append({"filename": (base / "probing.json").as_posix(), "status": "added"})
    replies["contents/research/analysis/8/probing.json?ref=first"] = {"content": base64.b64encode(initial).decode()}
    probe["answer"]["visual"] = "그룹별 건수와 비율을 함께 표시합니다."
    save(base / "probing.json", probe)
    invoke(monkeypatch, "verify")
    probe["answer"]["feasibility"] = "수행 가능"
    save(base / "probing.json", probe)
    with pytest.raises(ValueError, match="설명"):
        invoke(monkeypatch, "verify")
    (base / "probing.json").write_bytes(initial)
    for change in ({"merged": False}, {"merged_by": {"type": "Bot"}}, {"changed_files": 3},
                   {"head": pr["head"] | {"ref": "research/plan-80-42-1"}}):
        replies["pulls/22"] = pr | change
        with pytest.raises(ValueError):
            invoke(monkeypatch, "verify")
    replies["pulls/22"] = pr
    monkeypatch.setenv("GITHUB_EVENT_NAME", "workflow_dispatch")
    monkeypatch.setenv("GITHUB_SHA", "later")
    invoke(monkeypatch, "verify")
    Path("research/queries/approved.sql").write_text("SELECT 1")
    with pytest.raises(ValueError, match="승인 후"):
        invoke(monkeypatch, "verify")


@pytest.mark.skipif(not shutil.which("bash"), reason="실행 틀은 Bash 사용")
def test_plan_completion_is_a_separate_issue_comment(study, monkeypatch):
    scaffold_workflows("research/config.json")
    steps = yaml.safe_load(Path(".github/workflows/research-plan.yml").read_text(encoding="utf-8"))["jobs"]["plan"]["steps"]
    publish = next(s["run"] for s in steps if "gh pr view" in s.get("run", "")).split("__WAIT_CHILD__")[-1]
    publish = publish[publish.index('echo "STAGE=사전 조사 계획 PR 확인"'):]
    retry = next(s["run"] for s in steps if s.get("id") == "retry")
    notify = steps[-1]["run"]
    stub = """
    export ISSUE_NUM=8 GITHUB_REPOSITORY=o/r GITHUB_ENV=env RUNNER_TEMP=. RESULT=success
    export GITHUB_SERVER_URL=https://github.com RUN_URL=https://github.com/o/r/actions/runs/42
    export GITHUB_RUN_ID=42 GITHUB_RUN_ATTEMPT=1
    git() { :; }
    python() { :; }
    jq() { if [ "$1" = -er ]; then echo research/recommended/2026-01-01/candidates.json; else cat; fi; }
    gh() {
      case "$*" in
        "api repos/o/r/issues/8") echo '{}' ;;
        "pr view "*) echo https://github.com/o/r/pull/12 ;;
        *"pulls?state=open"*) echo https://github.com/o/r/pull/12 ;;
        *"comments?per_page="*) if [ -f posted ]; then sed -n '/^<!-- /p' posted; fi ;;
        "issue comment "*) printf '%s %s %s\\n%s\\n' "$1" "$2" "$3" "${!#}" >> posted ;;
        *) return 1 ;;
      esac
    }
    """

    def run(script):
        return subprocess.run([shutil.which("bash"), "-e", "-c", stub + script], capture_output=True, check=True)

    start = next(s["run"] for s in steps if s.get("name") == "사전 조사 시작 안내")
    run(start)
    posted = Path("posted")
    initial = posted.read_text(encoding="utf-8")
    assert "사전 조사 시작" in initial and "대조하고 있습니다" not in initial
    run(start)
    assert posted.read_text(encoding="utf-8") == initial
    run(publish)
    load_env = 'while IFS= read -r line; do export "$line"; done < env\n'
    run(load_env + notify)
    body = posted.read_text(encoding="utf-8")
    assert body.startswith(initial) and body.count("issue comment 8") == 2 and "PATCH" not in body
    assert "딥리서치 완료" not in body and "artifacts/" not in body
    assert "사전 조사" in body and "계획 PR 생성 완료" in body and "본 분석" in body and "Merge" in body
    assert "https://github.com/o/r/pull/12" in body and "https://github.com/o/r/actions/runs/42" in body
    run(load_env + notify)
    Path("env").unlink()
    run(retry)
    run(load_env + notify)
    assert posted.read_text(encoding="utf-8") == body
    save(study / "issue.json", ISSUE | {"body": ISSUE["body"].replace("연령대별", "성별")})
    monkeypatch.setenv("RUNNER_TEMP", str(study))
    invoke(monkeypatch, "request")
    assessment(monkeypatch, answer() | {
        "scope": "미확인", "feasibility": "추가 준비", "reason": "자료 확인 필요",
        "requirements": "필수 자료를 확인하세요",
    })
    invoke(monkeypatch, "publish")
    assert not Path("research/analysis/8/plan.json").exists()
    for result, expected in (("success", "사전 조사 완료 — 연구 계획 보류"), ("failure", "중단")):
        posted.unlink()
        run(f"RESULT={result}\n" + notify)
        body = posted.read_text(encoding="utf-8")
        assert "issue comment 8" in body and expected in body and "생성 완료" not in body
        if result == "success":
            assert "비교 기준 선택 필요" in body and "/retry" in body
            run(notify)
            assert posted.read_text(encoding="utf-8") == body
        else:
            assert "사전 조사 완료" not in body
    for stage, hint in (("PR 생성 권한 없음", "/settings/actions"), ("사전 조사 계획 PR 확인", "실행 기록")):
        posted.unlink()
        run(f'RESULT=failure\nSTAGE="{stage}"\n' + notify)
        body = posted.read_text(encoding="utf-8")
        assert hint in body and "/retry" in body and "연구 계획 보류" not in body
    posted.unlink()
    run('RESULT=failure\nSTAGE="공개 논문 딥리서치와 근거 확인"\nCHILD_ID=456\nCHILD_RETRIES=12\n'
        'CHILD_ERROR="실행 등록 확인 지연 (HTTP 404)"\n' + notify)
    body = posted.read_text(encoding="utf-8")
    assert "HTTP 404" in body and "재조회 12회" in body and "actions/runs/456" in body and "기다리고" in body


@pytest.mark.skipif(not shutil.which("bash"), reason="실행 틀은 Bash 사용")
def test_local_retry_and_ai_failure(study):
    scaffold_workflows("research/config.json")
    steps = yaml.safe_load(Path(".github/workflows/research-plan.yml").read_text(encoding="utf-8"))["jobs"]["plan"]["steps"]
    retry = next(s["run"] for s in steps if s.get("id") == "retry")
    dispatch = next(s["run"] for s in steps if "paper-probing.lock.yml" in s.get("run", ""))
    stub = """
    export ISSUE_NUM=8 GITHUB_REPOSITORY=o/r GITHUB_OUTPUT=out GITHUB_ENV=env GITHUB_EVENT_NAME=issue_comment
    gh() {
      echo "$*" >> calls
      case "$*" in
        *dispatches*) echo 100 ;;
        *runs/100*) echo failure ;;
      esac
    }
    jq() { cat; echo "$OPEN_URL"; }
    """
    def run(script):
        return subprocess.run([shutil.which("bash"), "-e", "-c", stub + script], capture_output=True)
    assert run("OPEN_URL=https://github.com/o/r/pull/1\n" + retry).returncode == 0
    assert "이미 열린 계획" in Path("env").read_text(encoding="utf-8") and not Path("out").exists()
    assert run(retry).returncode == 0 and "start=true" in Path("out").read_text()
    assert run(dispatch).returncode != 0
    assert "run download" not in Path("calls").read_text() and "workflow run" not in Path("calls").read_text()
    save(Path("research/analysis/8/plan.json"), {"issue_number": 8})
    assert run("RESUME_COMMENT=31\n" + retry).returncode == 0
    assert "workflow run" not in Path("calls").read_text()
    assert run(retry).returncode == 0 and "workflow run research-run.yml" in Path("calls").read_text()
