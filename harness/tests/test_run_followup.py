import json
import sys
from pathlib import Path

import pytest

from harness.recommend import paper_only, probing, run_followup
from harness.tests.test_paper_dive import _ai_dive, critique


def test_explicit_scope_commands_only():
    assert run_followup.resume_axis("@copilot 그러면 기존에 승인한 성별 기준으로 진행해줘") == "sex"
    for text in ("그냥 진행", "그럼 어떤 분석이 가능해?", "기존에 승인한 성별 기준으로 진행해줘?", "기존 승인 범위로 진행하지 마",
                 "촬영 방향으로 변경해서 진행해줘?", "촬영 방향으로 변경해서 진행하지 마"):
        assert not run_followup.resume_axis("@copilot " + text)
        if text != "그냥 진행":
            assert not run_followup.task(7, 31, "@copilot " + text)["create_pull_request"]
    change = run_followup.task(7, 31, "@copilot 나는 촬영 방향이 더 궁금해. 촬영 방향으로 변경해서 진행해줘")
    assert change["create_pull_request"] and "[Build #7:31:view_position]" in change["prompt"]
    assert "나는" not in change["prompt"]


def test_retry_uses_only_bot_selection_after_latest_hold(monkeypatch):
    issue = {"number": 7, "body": "unchanged"}
    digest = run_followup.fingerprint(issue["body"])
    bot = {"login": "github-actions[bot]"}
    hold = {"id": 30, "user": bot, "body": f"<!-- study-hold:{digest}:{digest} -->"}
    resume = {"id": 32, "user": bot, "body": f"<!-- study-resume:31:{digest}:{digest} -->"}
    history = [[hold], [resume | {"user": {"login": "other"}}]]
    monkeypatch.setattr(run_followup, "pages", lambda path: history)
    assert run_followup.retry_selection(issue, "o/r", digest) == ""
    history[1].append(resume)
    assert run_followup.retry_selection(issue, "o/r", digest) == "31"
    assert not run_followup.retry_selection(issue, "o/r", "a" * 64)
    history[1].append(hold | {"id": 34})
    assert not run_followup.retry_selection(issue, "o/r", digest)


@pytest.mark.parametrize("text, action", [
    ("@copilot 그러면 기존에 승인한 성별 기준으로 진행해줘", "resume"),
    ("@copilot 기존 승인 범위로 진행해줘?", "consult"),
    ("@copilot 촬영 방향으로 변경해서 진행해줘?", "consult"),
    ("@copilot 그럼 어떤 분석이 가능해?", "consult"),
    ("@copilot 그냥 진행", "talk"), ("@copilot 촬영 방향으로 변경해서 진행해줘", "talk"),
    ("/retry", "retry"), ("/retry-anything", ""), ("/resume-approved", "resume")])
def test_only_explicit_choices_route_to_plan(text, action):
    assert run_followup.route({"issue": {"number": 8}, "comment": {"body": text}}) == ("8", action)


def test_change_bound_to_merged_build_and_exact_delta():
    pr = {"merged": True, "merged_by": {"type": "User"}, "title": "[Build #7:31:view_position]",
          "base": {"ref": "main"}, "head": {"repo": {"full_name": "o/r"}}, "merge_commit_sha": "abc"}
    before = {"comparison": {"column": "sex"}, "fixed_model": {"name": "none"}, "query_name": "old"}
    after = before | {"comparison": {"column": "view_position"}, "query_name": "new"}
    files = ["research/config.json", "research/queries/new.sql"]
    def check(p=pr, cfg=after, paths=files):
        run_followup.check_delta(p, "o/r", "abc", 7, "31", "view_position", before, cfg, paths)
    check()
    for patch in ({"merged": False}, {"merged_by": {"type": "Bot"}}, {"title": "[Build #8:31:view_position]"},
                  {"title": "[Build #7:31:age]"}, {"merge_commit_sha": "later"}):
        with pytest.raises(ValueError):
            check(pr | patch)
    for cfg in (before, after | {"fixed_model": {"name": "other"}}):
        with pytest.raises(ValueError):
            check(cfg=cfg)
    with pytest.raises(ValueError):
        check(paths=files + ["research/analysis/7/plan.json"])


def test_paper_dive_without_clinical_inputs(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    paper = {"id": "pubmed:123", "title": "Study", "url": "https://pubmed.ncbi.nlm.nih.gov/123/",
             "abstract": "Public study on chest radiographs and age.", "review": {"question": "private"}}
    history = Path("research/recommended/2026-01-01/candidates.json")
    history.parent.mkdir(parents=True)
    history.write_text(json.dumps({"candidates": [paper]}))
    issue = {"state": "open", "title": "[논문 분석 요청] 연구", "number": 7,
             "body": "### 후보 ID\npubmed:123\n### 논문 제목 또는 링크\nStudy\n### 집중해서 비교할 임상 질문과 범위\nprivate"}
    public = paper_only.selection(issue)
    assert paper_only.selection(issue | {"body": issue["body"] + "\n### Additional notes\nprivate"}) == public
    assert set(public) == {"id", "title", "abstract", "url"} and "private" not in json.dumps(public)
    with pytest.raises(ValueError):
        paper_only.selection(issue | {"body": issue["body"].replace("Study", "other")})
    output = {"id": paper["id"], "url": paper["url"], "evidence": "Public study on chest radiographs",
              "eli5": _ai_dive()["eli5"], "scope": "초록 기반 제한 분석", "critique": critique(paper["abstract"]),
              "overview5": _ai_dive()["overview5"], "paper_results": "초록에서 확인하지 못함"}
    assert "summary5" in paper_only.validate(public, output, 7)["eli5"]
    legacy = {k: v for k, v in output.items() if k not in ("overview5", "paper_results", "critique")} | {"scope": "공개 초록"}
    with pytest.raises(ValueError):
        paper_only.validate(public, legacy, 7)
    assert probing.validated_dive(issue, legacy, approved=True)["id"] == public["id"]
    monkeypatch.setenv("RUNNER_TEMP", str(tmp_path))
    monkeypatch.setenv("ISSUE_NUM", "7")
    probing.save(tmp_path / "paper-issue.json", issue)
    monkeypatch.setattr(sys, "argv", ["paper_only", "prepare"])
    monkeypatch.setattr(paper_only, "acquire", lambda p: {"url": p["url"], "units": {"Abstract": p["abstract"]}})
    paper_only.main()
    assert probing.read(tmp_path / "public.json") == public | {"source": paper_only.acquire(public)}
    (tmp_path / "answer").mkdir()
    wrapped = output | {"overview5": ["연구\n배경", *output["overview5"][1:]],
                        "eli5": output["eli5"] | {"summary5": ["결론\r\n요약", "2", "3", "4", "5"]}}
    probing.save(tmp_path / "answer/paper.json", wrapped)
    monkeypatch.setattr(sys, "argv", ["paper_only", "validate"])
    paper_only.main()
    report = (tmp_path / "논문해설.txt").read_text(encoding="utf-8")
    saved = probing.read(tmp_path / "answer/paper.json")
    assert saved["overview5"] == ["연구 배경", *output["overview5"][1:]]
    assert saved["eli5"]["summary5"] == ["결론 요약", "2", "3", "4", "5"]
    assert "연구 배경" in report and "결론 요약" in report
    assert [line[:3] for line in report.splitlines() if line.startswith("[")] == [f"[{n}]" for n in range(7)]
    assert "12살" in report and "전문가" in report and "초록에서 확인하지 못함" in report
    for bad in ({"overview5": ["한 줄"]}, {"paper_results": " "}, {"overview5": ["a\nb"] * 5}):
        with pytest.raises(ValueError):
            paper_only.validate(public, output | bad, 7)
    assert "미검증" in report
    for change in ({"id": "other"}, {"evidence": "@copilot"}, {"eli5": {}}, {"scope": "@copilot"}):
        with pytest.raises(ValueError):
            paper_only.validate(public, output | change, 7)


def test_issue_handoff_requires_explicit_user_and_never_forwards_raw_text():
    assert run_followup.intent("@copilot 그냥 진행해줘") is None
    task = run_followup.task(7, 31, "@copilot 기존 승인 범위로 진행해줘")
    assert task["custom_agent"] == "medical-sdlc-run" and not task["create_pull_request"]
    assert "기존 승인 범위로 진행해줘" not in task["prompt"] and "31" in task["prompt"]
    assert run_followup.intent("@copilot 모델을 새로 바꿔줘") == "change"
    assert not run_followup.allowed("alice", "bob", "write")
    assert not run_followup.allowed("alice", "alice", "read")
    assert run_followup.allowed("alice", "alice", "write")


@pytest.mark.parametrize("mode", ["configured", "manual", "unclear", "mismatch", "denied", "change", "duplicate", "sensitive"])
def test_issue_conversation_routing(tmp_path, monkeypatch, mode):
    monkeypatch.chdir(tmp_path)
    actor = "alice"
    issue = {"number": 7, "state": "open", "title": "[논문 분석 요청] 연구", "url": "https://api.github.com/repos/o/r/issues/7"}
    body = "@copilot 그냥 진행해줘" if mode == "unclear" else "@copilot 비교 기준을 설명해 주세요"
    if mode in ("change", "duplicate", "manual", "mismatch"):
        body = "@copilot 나는 촬영 방향이 더 궁금해. 촬영 방향으로 변경해서 진행해줘"
        config = Path("research/config.json")
        config.parent.mkdir()
        config.write_text(json.dumps({"comparison": {"column": "sex"}}))
        monkeypatch.setattr(run_followup, "held_scope", lambda *args: (run_followup.fingerprint(config.read_text()), 30))
        monkeypatch.setattr(run_followup.subprocess, "check_output",
                            lambda *args, **kwargs: b'[[{"title":"[Build #7:30:age]"}]]' if mode == "duplicate" else b'[[]]')
    if mode == "sensitive":
        body = "@copilot 확인 example@example.org"
    event = {"repository": {"full_name": "o/r"}, "action": "created", "issue": issue,
             "comment": {"id": 31, "body": body, "user": {"type": "User", "login": actor}}}
    path = tmp_path / "event.json"
    path.write_text(json.dumps(event))
    for key, value in {"EVENT_PATH": str(path), "ACTOR": actor, "RUN_ATTEMPT": "1",
                       "REF": "refs/heads/main", "REPOSITORY": "o/r"}.items():
        monkeypatch.setenv("GITHUB_" + key, value)
    monkeypatch.setenv("RUN_AGENT_USER", actor)
    monkeypatch.setenv("RUN_AGENT_TOKEN", "" if mode == "manual" else "test-only")
    writes = []

    def api(endpoint, *, payload=None, token=""):
        if payload:
            writes.append((endpoint, payload, token))
            return {"html_url": "https://github.com/copilot/tasks/42"}
        return {"repos/o/r": {"private": True, "visibility": "private", "has_pages": False},
                "repos/o/r/issues/comments/31": event["comment"] | {"issue_url": issue["url"], "created_at": "t", "updated_at": "t"},
                "repos/o/r/issues/7": issue, "user": {"login": "bob" if mode == "mismatch" else actor},
                "repos/o/r/collaborators/alice/permission": {"permission": "read" if mode == "denied" else "write"}}[endpoint]

    monkeypatch.setattr(run_followup, "api", api)
    if mode == "mismatch":
        with pytest.raises(ValueError):
            run_followup.main()
    else:
        run_followup.main()
    if mode == "denied":
        assert not writes
        return
    if mode == "configured":
        assert not writes
        return
    if mode == "change":
        assert writes[0][0] == "agents/repos/o/r/tasks" and writes[0][2] == "test-only"
        assert writes[0][1]["create_pull_request"] is True
        assert "tasks/42" in writes[-1][1]["body"]
    elif mode in ("duplicate", "sensitive"):
        assert len(writes) == 1 and "위임하지 않았습니다" in writes[0][1]["body"]
    else:
        assert len(writes) == 1
        assert ("기존 승인" if mode == "unclear" else "Assignees") in writes[0][1]["body"]
    assert writes[-1][0] == "repos/o/r/issues/7/comments" and not writes[-1][2]


def test_resume_scope_is_bound_to_live_comment_and_permission(monkeypatch):
    monkeypatch.setenv("GITHUB_REPOSITORY", "o/r")
    monkeypatch.setenv("GITHUB_API_URL", "https://api.github.com")
    comment = {"issue_url": "https://api.github.com/repos/o/r/issues/7", "body": "@copilot 기존 승인 범위로 진행해줘",
               "user": {"type": "User", "login": "owner"}, "created_at": "t", "updated_at": "t"}
    permission = {"permission": "write"}
    monkeypatch.setattr(probing.subprocess, "check_output",
                        lambda args: json.dumps(permission if args[-1].endswith("permission") else comment))
    for role in ("write", "maintain", "admin"):
        permission["permission"] = role
        probing.resume_comment(7, "31")
    for field, bad in (("body", "@copilot 그냥 진행해줘"), ("updated_at", "later"),
                       ("issue_url", "https://api.github.com/repos/o/r/issues/8")):
        original = comment[field]
        comment[field] = bad
        with pytest.raises(ValueError):
            probing.resume_comment(7, "31")
        comment[field] = original
    permission["permission"] = "read"
    with pytest.raises(ValueError):
        probing.resume_comment(7, "31")
