import json
import sys
from pathlib import Path

import pytest

from harness.recommend import paper_only, probing, run_followup
from harness.tests.test_paper_dive import _ai_dive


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
              "eli5": _ai_dive()["eli5"], "scope": "공개 초록"}
    assert "summary5" in paper_only.validate(public, output, 7)["eli5"]
    monkeypatch.setenv("RUNNER_TEMP", str(tmp_path))
    monkeypatch.setenv("ISSUE_NUM", "7")
    probing.save(tmp_path / "paper-issue.json", issue)
    monkeypatch.setattr(sys, "argv", ["paper_only", "prepare"])
    paper_only.main()
    assert probing.read(tmp_path / "public.json") == public
    (tmp_path / "answer").mkdir()
    probing.save(tmp_path / "answer/paper.json", output)
    monkeypatch.setattr(sys, "argv", ["paper_only", "validate"])
    paper_only.main()
    assert "6. 요약" in (tmp_path / "논문해설.txt").read_text(encoding="utf-8")
    for change in ({"id": "other"}, {"evidence": "fictional evidence"}, {"eli5": {}}, {"scope": "@copilot"}):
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


@pytest.mark.parametrize("mode", ["configured", "manual", "unclear", "mismatch", "denied"])
def test_issue_conversation_routing(tmp_path, monkeypatch, mode):
    actor = "alice"
    issue = {"number": 7, "state": "open", "title": "[논문 분석 요청] 연구"}
    body = "@copilot 그냥 진행해줘" if mode == "unclear" else "@copilot 비교 기준을 설명해 주세요"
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
        return {"repos/o/r": {"private": True, "has_pages": False},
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
        assert writes[0][0] == "agents/repos/o/r/tasks" and writes[0][2] == "test-only"
        assert "tasks/42" in writes[-1][1]["body"]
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
