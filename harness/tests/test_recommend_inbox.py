import json
import subprocess
from pathlib import Path

import yaml
import pytest

from harness.recommend import inbox, papers, review


def test_inbox_workflow():
    workflow = yaml.safe_load(Path(".github/workflows/recommend-inbox.yml").read_text(encoding="utf-8"))
    triggers = workflow.get("on") or workflow[True]
    assert triggers["push"] == {"branches": ["main"], "paths": ["research/recommended/*/candidates.json"]}
    assert "workflow_call" in triggers and "workflow_dispatch" in triggers
    assert workflow["concurrency"]["cancel-in-progress"] is False
    assert workflow["permissions"] == {"contents": "read", "pull-requests": "read", "issues": "write", "pages": "read"}
    collector = yaml.safe_load(Path("harness/recommend/research-collect.yml.in").read_text(encoding="utf-8"))
    job = collector["jobs"]["inbox"]
    assert job["needs"] == "collect" and job["uses"] == "./.github/workflows/recommend-inbox.yml"
    assert "needs.collect.outputs.sync_inbox" in job["if"]


def test_merged_batches_only(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    subprocess.run(["git", "init", "-q", "-b", "main"], check=True)
    path = Path("research/recommended/2026-12-16/candidates.json")
    pulls = []
    monkeypatch.setattr(inbox, "merged_pulls", lambda: dict(pulls))
    for n in range(1, 4):
        item = {"id": f"pubmed:{n}", "title": f"Paper {n}", "venue": "Radiology",
                "url": f"https://pubmed.ncbi.nlm.nih.gov/{n}/"}
        correction = {"id": f"pubmed:9{n}", "title": 'Corrigendum to "Study"', "abstract": "Available"}
        papers.save(path, {"candidates": [item, correction], "warnings": [], "specialty": "영상의학과",
                           "generated_at": f"2026-12-16T0{n}:00:00+00:00"})
        subprocess.run(["git", "add", "."], check=True)
        subprocess.run(["git", "-c", "user.name=Test", "-c", "user.email=test@example.org",
                        "commit", "--no-gpg-sign", "-qm", "fixture"], check=True)
        sha = subprocess.check_output(["git", "rev-parse", "HEAD"], text=True).strip()
        if n < 3:
            pulls.append((sha, n))
    assert [(pr, day, [i["id"] for i in doc["candidates"]]) for pr, day, doc in inbox.batches()] == [
        (1, "2026-12-16", ["pubmed:1"]), (2, "2026-12-16", ["pubmed:2"])]
    monkeypatch.setenv("GITHUB_REPOSITORY", "o/r")
    endpoints = {}
    for sha, number in pulls:
        root = f"repos/o/r/pulls/{number}"
        blob = subprocess.check_output(["git", "rev-parse", f"{sha}:{path.as_posix()}"], text=True).strip()
        endpoints[root] = {"head": {"sha": sha}}
        endpoints[root + "/commits?per_page=1"] = [{"sha": sha, "author": {"login": "github-actions[bot]"}}]
        endpoints[root + "/files"] = [{"filename": path.as_posix(), "sha": blob}]
    monkeypatch.setattr("harness.recommend.run_followup.api", endpoints.__getitem__)
    assert [pr for pr, _, _ in inbox.batches(verified=True)] == [1, 2]
    endpoints["repos/o/r/pulls/2"]["head"]["sha"] = "changed"
    with pytest.raises(ValueError, match="자동 수집"):
        list(inbox.batches(verified=True))
    pulls.clear()
    assert not list(inbox.batches())


def test_sync_reuses_closed_issue_and_history(monkeypatch, capsys, tmp_path):
    monkeypatch.chdir(tmp_path)
    profile = Path("research/analysis/_profile/data-profile.json")
    profile.parent.mkdir(parents=True)
    profile.write_text(json.dumps({"columns": [{"name": "sex", "role": "group", "distribution": {"F": 1}}]}))
    Path("research/config.json").write_text(json.dumps({"research_question": "성별에 따른 구성은 어떤가요?",
                                                       "comparison": {"column": "sex", "values": ["F", "M"]}}))
    monkeypatch.setenv("GITHUB_SERVER_URL", "https://github.com")
    monkeypatch.setenv("GITHUB_REPOSITORY", "o/r")
    issues = [{"number": 9, "title": "논문 추천함", "body": "개인 메모", "state": "open"}]
    comments = []
    updates = []
    rows = []
    monkeypatch.setattr(inbox, "batches", lambda: iter(rows))

    def listing(path, query=""):
        if path == "issues":
            assert "state=all" in query
            return issues
        assert path == "issues/10/comments"
        return comments

    def write(method, path, **fields):
        updates.append((method, path))
        if path == "issues":
            issues.append(dict(number=10, state="open", **fields))
        elif path == "issues/10":
            issues[-1].update(fields)
        else:
            assert path == "issues/10/comments"
            comments.append(fields)
        return issues[-1]

    monkeypatch.setattr(inbox, "listing", listing)
    monkeypatch.setattr(inbox, "write", write)
    monkeypatch.setattr(inbox, "pin", lambda n: False)
    inbox.sync()
    assert not updates
    for num in (1, 2):
        item = {"id": f"pubmed:{num}", "title": f"Example {num}", "venue": "Radiology", "abstract": "Public",
                "url": f"https://pubmed.ncbi.nlm.nih.gov/{num}/",
                "review": dict.fromkeys(review.FIELDS, "실제 검토 질문입니다") | {"question": "촬영 방향을 비교하나요?"}}
        rows.append((num, "2026-12-16", {"candidates": [item], "warnings": [],
                                         "generated_at": f"2026-12-16T0{num}:00:00+00:00"}))
        inbox.sync()
        if num == 1:
            issues[-1]["state"] = "closed"
    body = issues[-1]["body"]
    assert issues[-1]["state"] == "open" and len(issues) == 2 and issues[0]["body"] == "개인 메모"
    assert "Example 1" not in body and "Example 2" in body and "실제 검토 질문입니다" in body
    assert "template=paper-analysis.yml" in body and "candidate_id=pubmed%3A2" in body
    assert "성별에 따른 구성은 어떤가요?" in body and "촬영 방향" not in body
    assert "https://pubmed.ncbi.nlm.nih.gov/2/" in body
    assert "고정" in capsys.readouterr().out
    inbox.sync()
    assert len(comments) == 2 and issues[-1]["body"] == body
    for num, comment in enumerate(comments, 1):
        assert "2026-12-16" in comment["body"] and f"/pull/{num}" in comment["body"]
        assert f"Example {num}" in comment["body"]
    assert updates.count(("POST", "issues")) == 1
    rows.append((3, "2026-12-15", rows[0][2]))
    inbox.sync()
    assert issues[-1]["body"] == body and len(comments) == 3
    assert "2026-12-15" in comments[-1]["body"]
    inbox.sync("https://o.github.io/r/")
    published = issues[-1]["body"]
    assert "https://o.github.io/r/#papers" in published and "분석 요청 가능 2편, 참고용 0편" in published
    assert "paper-analysis.yml" not in published
    inbox.sync()
    assert issues[-1]["body"] == published and len(comments) == 3
    inbox.sync(failed=True)
    assert "웹 게시 미완료" in issues[-1]["body"] and "paper-analysis.yml" in issues[-1]["body"]


def test_pin_denied_never_unpins_another_issue(monkeypatch):
    monkeypatch.setenv("GITHUB_REPOSITORY", "o/r")
    commands = []

    def denied(args, **kwargs):
        commands.append(args)
        raise subprocess.CalledProcessError(1, args)

    monkeypatch.setattr(subprocess, "check_output", lambda args: b'{"isPinned":false}')
    monkeypatch.setattr(subprocess, "run", denied)
    assert not inbox.pin(7)
    assert commands == [["gh", "issue", "pin", "7", "--repo", "o/r"]]
    monkeypatch.setattr(subprocess, "check_output", lambda args: b'{"isPinned":true}')
    assert inbox.pin(7) and len(commands) == 1


def test_only_merged_candidate_branches(monkeypatch):
    def pulls(path, query):
        assert path == "pulls" and "base=main" in query and "state=closed" in query
        candidate = {"merged_at": "2026-12-16", "merge_commit_sha": "abc", "number": 8,
                     "head": {"ref": "research/candidates-11-1"}}
        return [candidate, dict(candidate, merged_at=None, merge_commit_sha="unmerged"),
                dict(candidate, head={"ref": "other"}, merge_commit_sha="other")]
    monkeypatch.setattr(inbox, "listing", pulls)
    assert inbox.merged_pulls() == {"abc": 8}


def test_inbox_without_public_abstract():
    paper = {"id": "pubmed:123", "title": "A study", "venue": "Journal",
             "url": "https://pubmed.ncbi.nlm.nih.gov/123/", "review": dict.fromkeys(review.FIELDS, "기존 검토입니다")}
    for abstract in ("", None, " \n "):
        doc = {"candidates": [dict(paper, abstract=abstract)], "warnings": []}
        text = inbox.render(doc, "https://github.com/o/r")
        assert "공개 초록 없음 — 분석 요청 불가" in text and paper["url"] in text and "기존 검토입니다" in text
        assert "paper-analysis.yml" not in text and "이 논문으로 분석 요청" not in text
