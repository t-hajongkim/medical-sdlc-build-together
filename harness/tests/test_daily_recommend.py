import json
import shutil
import subprocess
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

import pytest
import yaml

from harness.recommend import papers, review
from harness.demo_model.prepare_build import prepare_build
from harness.recommend.__main__ import finish, prepare
from harness.recommend.pr_report import render
from harness.recommend.scaffold import scaffold_workflows


CFG = {"preset": "radiology", "keywords": ["one", "two", "three"],
       "extra_keywords": ["four"], "extra_venues": ["Extra Journal"],
       "extra_conferences": ["CVPR", "CustomConf"], "fixed_model": {"name": "ZeroR"}}


def test_sources_and_filters():
    urls = []

    def get(url):
        urls.append(url)
        if "openalex.org" in url:
            return json.dumps({"results": [
                {"id": f"W{i}", "title": f"Paper {i}", "primary_location": {
                    "source": {"display_name": journal}}}
                for i, journal in enumerate(["Other", "Extra Journal", "Radiology"])]})
        if "arxiv.org" in url:
            return """<feed xmlns="http://www.w3.org/2005/Atom" xmlns:a="http://arxiv.org/schemas/atom">
            <entry><id>https://arxiv.org/abs/2501.12345v1</id><title>New method</title>
            <a:comment>Submitted to CustomConf</a:comment><a:doi>10.1234/x</a:doi></entry>
            <entry><id>https://arxiv.org/abs/2501.12346</id><title>Study</title></entry></feed>"""
        if "esearch" in url:
            return '{"esearchresult":{"idlist":["123"]}}'
        return """<PubmedArticleSet><PubmedArticle><MedlineCitation><PMID>123</PMID><Article>
        <ArticleTitle>Clinical <i>trial</i></ArticleTitle><Journal><Title>Radiology</Title></Journal>
        <Abstract><AbstractText>Public abstract</AbstractText></Abstract>
        </Article></MedlineCitation></PubmedArticle></PubmedArticleSet>"""

    doc = papers.collect(CFG, [], 5, get)
    items = doc["candidates"]
    assert [i["id"] for i in items[:3]] == ["openalex:W1", "arxiv:2501.12345v1", "pubmed:123"]
    assert items[2]["abstract"] == "Public abstract"
    assert "CustomConf" in items[1]["venue"] and "프리프린트" in items[1]["venue"]
    assert "프리프린트" in items[-1]["venue"]
    queries = [str(parse_qs(urlsplit(url).query)) for url in urls]
    assert all("four" in q for q in queries[:3])
    assert "CustomConf" in queries[1] and "Extra Journal" in queries[2]
    assert not any(i["id"] == "openalex:W0" for i in items)


def test_history_and_failures(tmp_path):
    old = [{"id": "arxiv:1234.12345v1", "title": "Paper A", "url": "https://doi.org/10.1234/X"}]
    path = tmp_path / "2026-01-01" / "candidates.json"
    path.parent.mkdir()
    path.write_text(json.dumps({"candidates": old}))
    assert papers.history(tmp_path) == old
    new = [{"id": "arxiv:1234.12345v2", "title": "Revised"},
           {"id": "pubmed:2", "title": "Paper-A"},
           {"id": "pubmed:3", "title": "Translation", "doi": "10.1234/x"},
           {"id": "pubmed:4", "title": "New"}]
    assert papers.unique(new, old, 5) == new[-1:]
    papers.save(path, {"candidates": new[-1:], "generated_at": "now", "warnings": []})
    assert papers.history(tmp_path) == old + new[-1:]
    assert papers.unique(new, papers.history(tmp_path), 5) == []

    def empty(url):
        if "arxiv.org" in url:
            return '<feed xmlns="http://www.w3.org/2005/Atom"/>'
        return '{"results":[],"esearchresult":{"idlist":[]}}'

    assert not papers.collect(CFG, [], 3, empty)["warnings"]
    with pytest.raises(RuntimeError, match="실패"):
        papers.collect(CFG, [], 3, lambda url: "{}")
    with pytest.raises(RuntimeError, match="OpenAlex"):
        papers.collect(CFG, [], 3, lambda url: "{}" if "openalex" in url else empty(url))


def test_review_boundary_and_link():
    item = {"id": "pubmed:123", "title": "Paper [A]", "url": "https://pubmed.ncbi.nlm.nih.gov/123/",
            "venue": "Journal", "abstract": "Public", "private": "SECRET"}
    profile = {"n_records": 12345, "columns": [
                           {"name": "age", "role": "group", "distribution": {"SECRET": 9}, "missing_rate": 0.987},
                           {"name": "institution_code", "role": "subgroup", "distribution": {}},
                           {"name": "SECRET", "withheld": "identifier"}], "source": "SECRET"}
    payload = review.context(CFG | {"raw": "SECRET"}, profile, [item])
    assert "SECRET" not in str(payload) and "ZeroR" in str(payload) and "age" in str(payload)
    assert all(value not in str(payload) for value in ("12345", "0.987", "institution_code"))
    assert review.context({"fixed_model": {"name": "SECRET"}}, {}, [])["fixed_model"] == "custom"
    answer = dict.fromkeys(review.FIELDS, "초록 기준 추가 확인 필요")
    answer.update(id=item["id"], url=item["url"])
    for bad in ([], [answer, answer], [answer | {"id": "unknown"}],
                [answer | {"url": "https://other"}], [answer | {"question": ""}]):
        with pytest.raises(ValueError):
            review.validate([item], bad)
    item["review"] = review.validate([item], [answer])[item["id"]]
    text = render({"candidates": [item], "warnings": []}, "https://github.com/o/r")
    params = parse_qs(urlsplit(text.split("](")[-1].split(")")[0]).query)
    assert params["candidate_id"] == [item["id"]]
    assert params["focus_question"] == [answer["question"]]
    assert params["target_paper"] == [item["url"]]
    assert "Introduction" in text
    assert item["abstract"] == "Public"


@pytest.mark.parametrize("owner", ["individual", "organization"])
@pytest.mark.parametrize("failure", list(review.FAILURES))
def test_run_partial_search_cloud_delegation_and_replay(tmp_path, monkeypatch, owner, failure):
    monkeypatch.chdir(tmp_path)
    root = tmp_path / "research"
    profile_dir = root / "analysis" / "_profile"
    profile_dir.mkdir(parents=True)
    (root / "config.json").write_text(json.dumps(CFG))
    (profile_dir / "data-profile.json").write_text(json.dumps({
        "source": "PRIVATE", "columns": [{"name": "age", "role": "subgroup",
                                         "distribution": {"PRIVATE": 1}}]}))
    for name, value in {"GITHUB_RUN_ID": "101", "GITHUB_RUN_ATTEMPT": "1", "GITHUB_ENV": "env",
                        "GITHUB_REPOSITORY": owner + "/repo", "GITHUB_SERVER_URL": "https://github.com"}.items():
        monkeypatch.setenv(name, value)
    hits = []

    def openalex(plan, limit, get):
        assert "four" in plan["keywords"]
        return [dict(item) for item in hits]

    def unavailable(*args):
        raise TimeoutError

    monkeypatch.setattr(papers, "_openalex", openalex)
    monkeypatch.setattr(papers, "_arxiv", unavailable)
    monkeypatch.setattr(papers, "_pubmed", lambda *args: [])
    body = tmp_path / "pr.md"
    hits.append({"id": "openalex:W1", "title": "First", "venue": "Journal", "url": "https://openalex.org/W1"})
    prepare(5, tmp_path)
    output = tmp_path / "review-output/reviews.json"
    output.parent.mkdir()
    if failure == "invalid":
        output.write_text('[{"id":"forged"}]')
    monkeypatch.setenv("AI_FAILURE", "downloaded" if failure in {"missing", "invalid"} else failure)
    finish(tmp_path, body)
    text = body.read_text(encoding="utf-8")
    assert review.FAILURES[failure] in text
    assert "arXiv 조회 실패" in text and "Assignees → Copilot" in text
    request, = Path("research/recommended").rglob("request.json")
    payload = json.loads(request.read_text(encoding="utf-8"))
    assert "PRIVATE" not in str(payload) and payload["fixed_model"] == "ZeroR"
    issue = parse_qs(urlsplit(text.split("Issue 열기](")[1].split(")")[0]).query)
    assert request.as_posix() in issue["body"][0]
    assert not issue["title"][0].startswith("[논문 분석 요청]")
    assert not {"labels", "template", "assignees"} & issue.keys()
    monkeypatch.setenv("GITHUB_RUN_ATTEMPT", "2")
    hits.append({"id": "openalex:W2", "title": "Second", "venue": "Journal", "url": "https://openalex.org/W2"})
    prepare(5, tmp_path)
    answer = dict.fromkeys(review.FIELDS, "검토 질문입니다")
    answer.update(id=hits[1]["id"], url=hits[1]["url"])
    output.write_text(json.dumps([answer]))
    monkeypatch.setenv("AI_FAILURE", "downloaded")
    finish(tmp_path, body)
    text = body.read_text(encoding="utf-8")
    assert "First" not in text
    assert review.AUTOMATIC in text and "candidate_id=openalex%3AW2" in text
    assert "Assignees" not in text
    history_file, = (root / "recommended").rglob("candidates.json")
    before = history_file.read_bytes()
    answer.update(id=hits[0]["id"], url=hits[0]["url"])
    repo = f"https://github.com/{owner}/repo"
    with pytest.raises(ValueError, match="출처"):
        review.apply_reviews(request, [answer | {"id": hits[1]["id"]}], repo)
    assert history_file.read_bytes() == before and not request.with_name("review.md").exists()
    review.apply_reviews(request, [answer], repo)
    report = request.with_name("review.md").read_text(encoding="utf-8")
    assert "Introduction" in report and "candidate_id=openalex%3AW1" in report
    assert "Second" not in report
    with pytest.raises(ValueError, match="이미 검토"):
        review.apply_reviews(request, [answer], repo)
    before = history_file.read_bytes()
    doc = json.loads(before)
    assert len(doc["batches"]) == 2
    first, second = doc["candidates"]
    assert first["review"]["question"] == "검토 질문입니다"
    assert second["review_status"] == review.AUTOMATIC
    monkeypatch.setattr(papers, "_arxiv", lambda *args: [])
    prepare(5, tmp_path)
    assert "신규 후보 없음" in (tmp_path / "env").read_text(encoding="utf-8")
    assert history_file.read_bytes() == before


def test_cloud_review_history_matches_requests():
    for request in Path("research/recommended").glob("*/cloud/*/request.json"):
        doc = json.loads((request.parents[2] / "candidates.json").read_text(encoding="utf-8"))
        items = review.batch_items(request, doc)
        if request.with_name("review.md").exists():
            assert all(item["review_status"] == review.REVIEWED for item in items)
            review.validate(items, [{**item["review"], "id": item["id"], "url": item["url"]} for item in items])
        else:
            assert all(item["review_status"].startswith(review.PENDING) and "review" not in item for item in items)


@pytest.mark.parametrize("cron", ["0 0 * * *", "30 1 * * 1-5"])
def test_daily_scaffold(tmp_path, cron):
    cfg = tmp_path / "config.json"
    cfg.write_text(json.dumps({} if cron.startswith("0 ") else {"collect_schedule": cron}))
    assert len(scaffold_workflows(cfg, root=tmp_path)) == 5
    wf = yaml.safe_load((tmp_path / ".github/workflows/research-collect.yml").read_text(encoding="utf8"))
    triggers = wf.get("on") or wf[True]
    assert triggers["schedule"] == [{"cron": cron}]
    assert triggers["push"] == {"branches": ["main"], "paths": ["research/config.json"]}
    assert "${{" not in wf["name"]
    assert "copilot-requests" not in wf["permissions"]
    steps = str(wf["jobs"]["collect"]["steps"])
    assert "owner.type" not in steps and "copilot-requests" not in steps
    dispatch = next(s for s in wf["jobs"]["collect"]["steps"] if "recommend-review.lock.yml" in s.get("run", ""))
    assert dispatch["continue-on-error"] and "-n reviews.json" in dispatch["run"]
    lock = yaml.safe_load(Path(".github/workflows/recommend-review.lock.yml").read_text(encoding="utf-8"))
    assert "${{" not in lock["name"] and "inputs.collection" in lock["run-name"]
    agent = lock["jobs"]["agent"]
    assert agent["permissions"]["copilot-requests"] == "write"
    assert agent["permissions"]["contents"] == "read"
    assert not any("actions/checkout@" in s.get("uses", "") for s in agent["steps"])
    assert "review-input-" in str(agent["steps"]) and "github-mcp-server" not in str(agent["steps"])
    for part in ("harness.recommend", "gh pr merge", "gh workflow run ci.yml", "gh pr comment"):
        assert part in steps


@pytest.mark.skipif(not shutil.which("bash"), reason="GitHub Actions bash 필요")
@pytest.mark.parametrize("result", ["denied", "failure", "success"])
def test_gh_aw_dispatch(tmp_path, result):
    template = Path("harness/recommend/research-collect.yml.in").read_text(encoding="utf-8")
    steps = yaml.safe_load(template)["jobs"]["collect"]["steps"]
    script = next(s["run"] for s in steps if "recommend-review.lock.yml" in s.get("run", ""))
    stub = r"""
    export GITHUB_ENV=env GITHUB_STEP_SUMMARY=summary GITHUB_REPOSITORY=o/r
    gh() {
      echo "$*" >> calls
      case "$1 $2" in
        "api -X") if [ "$OUTCOME" = denied ]; then return 1; fi; echo 123 ;;
        "api repos/o/r/actions/runs/123") echo "$OUTCOME" ;;
        "run download") return 0 ;;
        *) return 1 ;;
      esac
    }
    """
    proc = subprocess.run([shutil.which("bash"), "-e", "-c", f"OUTCOME={result}\n" + stub + script],
                          cwd=tmp_path, capture_output=True)
    assert (proc.returncode == 0) == (result == "success")
    calls = (tmp_path / "calls").read_text(encoding="utf-8")
    assert ("run download 123 -n reviews.json" in calls) == (result == "success")
    reason = {"denied": "dispatch", "failure": "job", "success": "downloaded"}[result]
    assert (tmp_path / "env").read_text().splitlines()[-1] == f"AI_FAILURE={reason}"


@pytest.mark.parametrize("demo", [True, False])
def test_build_handoff(tmp_path, demo):
    config = CFG | {"specialty": "영상의학과", "research_question": '촬영 방향 "AP" 비교',
                    "venues": ["European Radiology"], "conferences": ["MIDL"],
                    "collect_schedule": "15 0 * * *", "comparison_preset": "view",
                    "fixed_model": {"name": "demo-cpu-majority-baseline", "target": "github-actions-cpu"}}
    cfg = tmp_path / "research/config.json"
    cfg.parent.mkdir()
    cfg.write_text(json.dumps(config))
    if demo:
        shutil.copytree("data/demo", tmp_path / "data/demo")
        shutil.copyfile("data/demo/data-source.json", tmp_path / "data/data-source.json")
        prepare_build(tmp_path)
    else:
        scaffold_workflows(cfg, root=tmp_path)
    saved = json.loads(cfg.read_text(encoding="utf-8"))
    assert all(saved[key] == value for key, value in config.items())
    if demo:
        assert saved["query_name"] and saved["comparison"]["column"] == "view_position"
    workflow = (tmp_path / ".github/workflows/research-collect.yml").read_text(encoding="utf-8")
    assert "15 0 * * *" in workflow and "harness.recommend" in workflow
    form = yaml.safe_load((tmp_path / ".github/ISSUE_TEMPLATE/paper-analysis.yml").read_text(encoding="utf-8"))
    assert form["body"][-1]["attributes"]["value"] == config["research_question"]


@pytest.mark.skipif(not shutil.which("bash"), reason="GitHub Actions bash 필요")
@pytest.mark.parametrize("scenario", ["published", "pr-denied", "protected"])
def test_workflow_local_branches(tmp_path, scenario):
    template = Path("harness/recommend/research-collect.yml.in").read_text(encoding="utf-8")
    steps = yaml.safe_load(template)["jobs"]["collect"]["steps"]
    script = next(s["run"] for s in steps if s.get("id") == "publish")
    stub = r"""
    export RUNNER_TEMP=. GITHUB_ENV=env GITHUB_STEP_SUMMARY=summary GITHUB_REPOSITORY=o/r
    export GITHUB_RUN_ID=11 GITHUB_RUN_ATTEMPT=1 DAY=2026-01-01 COUNT=1
    git() { return 0; }
    gh() {
      echo "$*" >> calls
      case "$1 $2" in
        "pr create")
          if [ "$SCENARIO" = pr-denied ]; then
            echo 'GitHub Actions is not permitted to create or approve pull requests' >&2
            return 1
          fi
          echo 'https://github.com/o/r/pull/1' ;;
        "pr merge") [ "$SCENARIO" != protected ] ;;
        *) return 0 ;;
      esac
    }
    """
    proc = subprocess.run([shutil.which("bash"), "-e", "-c", f"SCENARIO={scenario}\n" + stub + script],
                          cwd=tmp_path, capture_output=True)
    calls = (tmp_path / "calls").read_text(encoding="utf-8")
    assert (proc.returncode != 0) == (scenario == "pr-denied"), proc.stderr
    env = (tmp_path / "env").read_text(encoding="utf-8")
    if scenario == "pr-denied":
        assert "PR 생성 권한 없음" in env and "pr merge" not in calls
    else:
        ref = "main" if scenario == "published" else "research/candidates-11-1"
        assert f"workflow run ci.yml --ref {ref}" in calls and "pr comment" in calls
