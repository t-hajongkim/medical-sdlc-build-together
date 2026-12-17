import json
import os
import shutil
import subprocess
import sys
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


CUSTOM = {"preset": "custom", "specialty": "피부과", "specialty_en": "Dermatology",
          "venues": ["Skin Journal"], "conferences": ["SkinConf"], "keywords": ["eczema"],
          "extra_keywords": ["dermatitis"], "search_sources": {
              name: "https://example.org/dermatology" for name in
              ("Dermatology", "Skin Journal", "SkinConf", "eczema", "dermatitis")}}


def test_collect_without_model_dependencies(tmp_path):
    from harness.demo_model.densenet import NAME

    (tmp_path / "research").mkdir()
    (tmp_path / "research/config.json").write_text(json.dumps({"fixed_model": {"name": NAME}}))
    script = """
import os, runpy, sys
from harness.recommend import papers
papers.collect = lambda *_: {"candidates": [{"id": "arxiv:1"}], "warnings": []}
os.chdir(os.environ["RUNNER_TEMP"])
runpy.run_module("harness.recommend", run_name="__main__")
assert "harness.demo_model.densenet" not in sys.modules
"""
    subprocess.run([sys.executable, "-ES", "-c", script, "--limit", "1"], check=True,
                   cwd=Path(__file__).resolve().parents[2],
                   env={**os.environ, "RUNNER_TEMP": str(tmp_path), "GITHUB_ENV": str(tmp_path / "env")})
    assert json.loads((tmp_path / "request.json").read_text(encoding="utf-8"))["fixed_model"] == "DenseNet121"


def test_custom_build_reaches_all_collectors_without_generic_defaults(tmp_path):
    cfg = tmp_path / "config.json"
    cfg.write_text(json.dumps(CUSTOM), encoding="utf-8")
    scaffold_workflows(cfg, root=tmp_path)
    queries = []

    def get(url):
        queries.append(str(parse_qs(urlsplit(url).query)))
        if "openalex" in url:
            return json.dumps({"results": [{"id": f"W{i}", "title": f"Study {i}",
                    "primary_location": {"source": {"display_name": name}}}
                    for i, name in enumerate(("Nature Medicine", "Skin Journal"))]})
        if "arxiv" in url:
            return '<feed xmlns="http://www.w3.org/2005/Atom"/>'
        return '{"esearchresult":{"idlist":[]}}'

    doc = papers.collect(json.loads(cfg.read_text(encoding="utf-8")), [], 5, get)
    assert [item["id"] for item in doc["candidates"]] == ["openalex:W1"]
    assert doc["specialty"] == "피부과" and doc["venues"] == ["Skin Journal", "SkinConf"]
    assert len(queries) == 3 and all("eczema" in q and "dermatitis" in q for q in queries)
    assert "SkinConf" in queries[1] and "Skin Journal" in queries[2]
    assert all(x not in str(queries) for x in ("clinical AI", "Nature Medicine", "MICCAI", "cs.CV", "example.org"))


@pytest.mark.parametrize("key, preset", papers.SPECIALTY_PRESETS.items())
def test_existing_specialty_label_without_preset(key, preset):
    plan = papers.resolve_search_plan({"specialty": preset["label"]})
    assert plan["preset"] == key and plan["keywords"] == preset["keywords"]


@pytest.mark.parametrize("config", [{"specialty": "피부과"}, {"preset": "typo"}, {"specialty": "Neurosurgery"},
                                    {"specialty_en": "Dermatology"}, {"preset": "medical-ai", "specialty": "피부과"},
                                    CUSTOM | {"search_sources": {}}, CUSTOM | {"keywords": "eczema"},
                                    CUSTOM | {"venues": []}, CUSTOM | {"specialty_en": ""},
                                    CUSTOM | {"preset": "medical-ai"}])
def test_unconfirmed_search_fails_before_any_provider_request(config):
    with pytest.raises(ValueError, match="검색"):
        papers.collect(config, [], 5, lambda _: pytest.fail("unconfirmed search"))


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


def test_corrections_removed_before_limit_and_ai(monkeypatch):
    monkeypatch.setattr(papers.time, "sleep", lambda _: None)

    def get(url):
        if "openalex.org" in url:
            return json.dumps({"results": [
                {"id": f"W{i}", "type": kind, "title": title,
                 "primary_location": {"source": {"display_name": "Radiology"}}}
                for i, (kind, title) in enumerate([("erratum", "Updated imaging data"),
                                                   ("article", "Publisher Correction: Results"),
                                                   ("article", "Error correction in MRI")])]})
        if "arxiv.org" in url:
            return """<feed xmlns="http://www.w3.org/2005/Atom">
            <entry><id>https://arxiv.org/abs/2501.12345</id><title>Corrigendum to: Methods</title>
            <summary>Public abstract</summary></entry>
            <entry><id>https://arxiv.org/abs/2501.12346</id><title>Correction of motion artifacts</title></entry>
            </feed>"""
        if "esearch" in url:
            return '{"esearchresult":{"idlist":["42971889","2","3","4"]}}'
        records = [("42971889", "Corrigendum to a study", "Published Erratum", "ErratumFor"),
                   ("2", "Updated report", "Published Erratum", ""),
                   ("3", "New data", "Journal Article", "ErratumFor"),
                   ("4", "Original report", "Journal Article", "ErratumIn")]
        return "<PubmedArticleSet>" + "".join(
            f"""<PubmedArticle><MedlineCitation><PMID>{pmid}</PMID><Article>
            <ArticleTitle>{title}</ArticleTitle><Abstract><AbstractText>Available</AbstractText></Abstract>
            <PublicationTypeList><PublicationType>{kind}</PublicationType></PublicationTypeList></Article>
            <CommentsCorrectionsList><CommentsCorrections RefType="{ref}"/></CommentsCorrectionsList>
            </MedlineCitation></PubmedArticle>""" for pmid, title, kind, ref in records) + "</PubmedArticleSet>"

    doc = papers.collect(CFG, [], 3, get)
    assert not doc["warnings"]
    request = review.context(CFG, {}, doc["candidates"])
    assert [p["id"] for p in request["papers"]] == ["openalex:W2", "arxiv:2501.12346", "pubmed:4"]


@pytest.mark.parametrize("title", ["CORRIGENDUM TO “Study”", "[Erratum]", "Correction: A study",
                                   "Author Correction – Findings", "Erratum for a study", "Correction to: Paper"])
def test_correction_title(title):
    assert papers.is_correction({"title": title, "abstract": "Available"})


def test_correction_is_not_a_topic_filter():
    assert not papers.is_correction({"title": "Correction-based reconstruction of chest radiographs"})
    assert not papers.is_correction({"title": "Correction for respiratory motion in CT"})
    assert papers.is_correction({"title": "Imaging results", "type_crossref": "correction"})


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
    text = render({"candidates": [item], "warnings": [], "approved_question": answer["question"]}, "https://github.com/o/r")
    params = parse_qs(urlsplit(text.split("](")[-1].split(")")[0]).query)
    assert params["candidate_id"] == [item["id"]]
    assert params["focus_question"] == [answer["question"]]
    assert params["target_paper"] == [item["url"]]
    assert "Introduction" in text
    assert item["abstract"] == "Public"


def test_only_approved_comparison_reaches_recommendations():
    question = "성별(F와 M)에 따라 흉부 X선 자료 구성이 어떻게 다른가요?"
    cfg = CFG | {"research_question": question, "comparison_preset": "sex", "query_name": "demo_cohort_by_sex",
                 "comparison": {"column": "sex", "values": ["F", "M"]}}
    profile = {"columns": [{"name": c, "role": "label" if c == "findings_label" else "subgroup",
                            "distribution": {"PRIVATE": 8}} for c in ("sex", "age", "view_position", "findings_label")]}
    item = {"id": "pubmed:123", "title": "Example", "venue": "Journal", "abstract": "Public",
            "url": "https://pubmed.ncbi.nlm.nih.gov/123/"}
    data = review.recommendation_context(cfg, profile, [item])
    assert data["columns"] == ["sex", "findings_label"] and data["comparison_column"] == "sex"
    assert not any(s in str(data) for s in ("PRIVATE", question, "view_position", "values"))
    answer = dict.fromkeys(review.FIELDS, "공개 논문 기준 검토")
    answer.update(id=item["id"], url=item["url"], question="촬영 방향별 소견 차이가 있나요?")
    for marker, linked in [(data["question_key"], True), (review.UNRELATED, False), (answer["question"], False)]:
        result = review.validate_recommendations([item], [answer | {"question": marker}], data, question)
        assert result[item["id"]]["question"] == (question if linked else review.UNRELATED)
        doc = {"candidates": [item | {"review": result[item["id"]]}], "warnings": [], "approved_question": question}
        text = render(doc, "https://github.com/o/r")
        params = parse_qs(urlsplit(text.split("](")[-1].split(")")[0]).query)
        assert params["candidate_id"] == [item["id"]] and params["target_paper"] == [item["url"]]
        assert params.get("focus_question") == ([question] if linked else None)
        assert (question in text) == linked
        if not linked:
            assert "딥리서치" in text and "관련성 확인 불가" in text
    for change in ({"comparison": {}}, {"comparison_preset": "view"}, {"query_name": "demo_cohort_by_view"},
                   {"research_question": ""}, {"research_question": "촬영 방향별 소견을 비교하나요?"}):
        assert review.approved_question(cfg | change, profile) is None
    assert review.approved_question(cfg, {}) is None
    old = item | {"review": answer}
    text = render({"candidates": [old], "warnings": [], "approved_question": question}, "https://github.com/o/r")
    assert "촬영 방향" not in text and question in text
    for candidate in (old, item):
        text = render({"candidates": [candidate], "warnings": [], "approved_question": question}, "https://github.com/o/r")
        assert "focus_question=" not in text and "candidate_id=pubmed%3A123" in text
    held = render({"candidates": [old], "warnings": []}, "https://github.com/o/r")
    assert "paper-analysis.yml" in held and "승인 범위" in held and "딥리서치" in held
    assert "focus_question=" not in held and "촬영 방향" not in held


def test_mixed_questions_keep_other_reviews_and_both_paper_links():
    items = [{"id": f"pubmed:{n}", "title": f"Paper {n}", "url": f"https://pubmed.ncbi.nlm.nih.gov/{n}/",
              "venue": "Journal", "abstract": "Public"} for n in (1, 2)]
    question = "성별에 따라 자료 구성이 다른가요?"
    cfg = {"comparison": {"column": "sex", "values": ["F", "M"]}, "research_question": question}
    profile = {"columns": [{"name": "sex", "role": "group", "distribution": {"F": 1}}]}
    data = review.recommendation_context(cfg, profile, items)
    answers = [dict.fromkeys(review.FIELDS, "공개 초록에 근거한 검토") |
               {"id": i["id"], "url": i["url"], "question": key}
               for i, key in zip(items, ("촬영 방향에 따라 다른가요?", data["question_key"]))]
    for invalid in ({"question": ""}, {"url": "https://other"}, {"id": "pubmed:3"}):
        with pytest.raises(ValueError):
            review.validate_recommendations(items, [answers[0] | invalid, answers[1]], data, question)
    verified = review.validate_recommendations(items, answers, data, question)
    for item, answer, expected in zip(items, answers, (review.UNRELATED, question)):
        item["review"] = verified[item["id"]]
        assert item["review"] == {k: answer[k] for k in review.FIELDS} | {"question": expected}
    text = render({"candidates": items, "warnings": [], "approved_question": question}, "https://github.com/o/r")
    links = [parse_qs(urlsplit(line.split("](")[1][:-1]).query) for line in text.splitlines()
             if line.startswith("[이 논문으로 분석 요청]")]
    assert [link["candidate_id"][0] for link in links] == ["pubmed:1", "pubmed:2"]
    assert "focus_question" not in links[0] and links[1]["focus_question"] == [question]
    assert "촬영 방향" not in text and "기본 질문 제외" in text


@pytest.mark.parametrize("owner", ["individual", "organization"])
@pytest.mark.parametrize("failure", list(review.FAILURES))
def test_run_partial_search_cloud_delegation_and_replay(tmp_path, monkeypatch, owner, failure):
    monkeypatch.chdir(tmp_path)
    root = tmp_path / "research"
    profile_dir = root / "analysis" / "_profile"
    profile_dir.mkdir(parents=True)
    (root / "config.json").write_text(json.dumps(CFG | {"research_question": "검토 질문입니다",
                                                       "comparison": {"column": "age", "values": ["A", "B"]}}))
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
    hits.append({"id": "openalex:W1", "title": "First", "venue": "Journal", "url": "https://openalex.org/W1", "abstract": "Public"})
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
    hits.append({"id": "openalex:W2", "title": "Second", "venue": "Journal", "url": "https://openalex.org/W2", "abstract": "Public"})
    prepare(5, tmp_path)
    answer = dict.fromkeys(review.FIELDS, "검토 질문입니다")
    answer.update(id=hits[1]["id"], url=hits[1]["url"], question=payload["question_key"])
    output.write_text(json.dumps([answer]))
    monkeypatch.setenv("AI_FAILURE", "downloaded")
    finish(tmp_path, body)
    text = body.read_text(encoding="utf-8")
    assert "First" not in text
    assert review.AUTOMATIC in text and "openalex:W2" in text
    assert "paper-analysis.yml" not in text and "논문 추천함" in text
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
    generated = scaffold_workflows(cfg, root=tmp_path)
    assert len(generated) == 7
    assert {".github/workflows/research-atlas.yml", ".github/workflows/research-atlas-pr.yml"} <= set(generated)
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
    question = form["body"][-1]
    assert question["id"] == "focus_question" and not question["validations"]["required"]
    assert "value" not in question["attributes"]
    assert question["attributes"]["placeholder"] == config["research_question"]
    assert "이 논문을 우리 데이터로 분석해줘" in str(form)


@pytest.mark.skipif(not shutil.which("bash"), reason="GitHub Actions bash 필요")
@pytest.mark.parametrize("result,count,stage,expected", [
    ("success", "0", "", "신규 후보 없음"),
    ("failure", "", "공개 논문 수집 및 추천 작성", "검색 실패"),
    ("failure", "2", "PR 생성 권한 없음", "권한 부족"),
])
def test_collect_notice_distinguishes_empty_and_failure(tmp_path, result, count, stage, expected):
    steps = yaml.safe_load(Path("harness/recommend/research-collect.yml.in").read_bytes())["jobs"]["collect"]["steps"]
    notice = steps[-1]["run"]
    stub = """
    export RUNNER_TEMP=. GITHUB_STEP_SUMMARY=summary GITHUB_EVENT_NAME=push RUN_URL=https://github.com/o/r/actions/runs/1
    gh() { :; }
    """
    subprocess.run([shutil.which("bash"), "-e", "-c", stub + notice], cwd=tmp_path, check=True,
                   env=dict(os.environ, RESULT=result, COUNT=count, STAGE=stage))
    summary = (tmp_path / "summary").read_text(encoding="utf-8")
    assert expected in summary and "https://github.com/o/r/actions/runs/1" in summary
    assert ("신규 후보 없음" in summary) == (result == "success")


@pytest.mark.skipif(not shutil.which("bash"), reason="GitHub Actions bash 필요")
@pytest.mark.parametrize("scenario", ["published", "pr-denied", "protected", "ci-held", "approval", "manual", "race"])
def test_workflow_local_branches(tmp_path, scenario):
    template = Path("harness/recommend/research-collect.yml.in").read_text(encoding="utf-8")
    steps = yaml.safe_load(template)["jobs"]["collect"]["steps"]
    script = next(s["run"] for s in steps if s.get("id") == "publish")
    stub = r"""
    export RUNNER_TEMP=. GITHUB_ENV=env GITHUB_OUTPUT=output GITHUB_STEP_SUMMARY=summary GITHUB_REPOSITORY=o/r
    export GITHUB_RUN_ID=11 GITHUB_RUN_ATTEMPT=1 DAY=2026-01-01 COUNT=1
    git() { if [ "$1" = rev-parse ]; then echo abc123; fi; }
    timeout() {
      echo "$*" >> calls
      if [ "$SCENARIO" = approval ]; then echo '71-72' > ./approval; fi
      if [ "$SCENARIO" = manual ]; then echo abc123 > ./already-merged; fi
      [ "$SCENARIO" != ci-held ]
    }
    python() {
      case "$SCENARIO" in
        race) echo manual ;;
        protected) echo open ;;
        *) echo automatic ;;
      esac
    }
    gh() {
      echo "$*" >> calls
      case "$1 $2" in
        "pr create")
          if [ "$SCENARIO" = pr-denied ]; then
            echo 'GitHub Actions is not permitted to create or approve pull requests' >&2
            return 1
          fi
          echo 'https://github.com/o/r/pull/1' ;;
        "pr merge") [ "$SCENARIO" != protected ] && [ "$SCENARIO" != race ] ;;
        "pr view") echo MERGED ;;
        *) return 0 ;;
      esac
    }
    """
    proc = subprocess.run([shutil.which("bash"), "-e", "-c", f"SCENARIO={scenario}\n" + stub + script],
                          cwd=tmp_path, capture_output=True)
    calls = (tmp_path / "calls").read_text(encoding="utf-8")
    assert (proc.returncode != 0) == (scenario in {"pr-denied", "ci-held"}), proc.stderr
    env = (tmp_path / "env").read_text(encoding="utf-8")
    refresh = "workflow run research-atlas.yml --ref main"
    assert calls.count(refresh) == (0 if scenario == "pr-denied" else 1)
    if scenario == "pr-denied":
        assert "PR 생성 권한 없음" in env and "pr merge" not in calls
        return
    gate = "harness.recommend.candidate_ci 1 research/candidates-11-1 abc123"
    assert calls.index("pr create") < calls.index(refresh) < calls.index(gate)
    if scenario in ("manual", "race"):
        assert ("pr merge" in calls) == (scenario == "race")
        assert calls.count("workflow run") == 1 and "pr comment" not in calls
        assert "이미 반영" in env and not (tmp_path / "output").exists()
        return
    assert "pr comment" in calls
    if scenario == "approval":
        assert "pr merge" not in calls and "Approve workflows to run" in calls
        assert "receipt=candidate-1-1-abc123-71-72" in (tmp_path / "output").read_text()
        assert calls.count("workflow run") == 1
        return
    if scenario == "ci-held":
        assert "pr merge" not in calls and "자동 반영 보류" in calls
    else:
        assert calls.index(gate) < calls.index("pr merge") and "--match-head-commit abc123" in calls
    assert ("workflow run ci.yml --ref main" in calls) == (scenario == "published")
    assert (tmp_path / "output").exists() == (scenario == "published")


@pytest.mark.parametrize("case", [
    "dispatch-only", "both", "no-id", "wrong-sha", "wrong-workflow", "failure", "cancelled",
    "no-jobs", "skipped", "timeout", "changed", "pr-failure", "pr-waiting", "pr-missing-jobs",
    "late-pending", "lookup-error", "disappeared", "last-change", "duplicate-dispatch", "duplicate-pr",
])
def test_candidate_ci(monkeypatch, case):
    from harness.recommend import candidate_ci

    monkeypatch.setenv("GITHUB_REPOSITORY", "o/r")
    monkeypatch.setattr(candidate_ci.time, "sleep", lambda _: None)
    run = dict(id=71, head_sha="abc", head_branch="candidate", event="workflow_dispatch",
               path=".github/workflows/ci.yml", status="completed", conclusion="success")
    pr_run = dict(run, id=72, event="pull_request")
    calls = []

    def api(endpoint, *args):
        calls.append(endpoint)
        if endpoint == "pulls/5":
            changed = (case == "changed" and len(calls) > 1
                       or case == "last-change" and calls.count("actions/runs/72/jobs") == 2)
            sha = "def" if changed else "abc"
            return dict(state="open", base={"ref": "main"}, draft=False, user={"login": "github-actions[bot]"},
                        head={"ref": "candidate", "sha": sha, "repo": {"full_name": "o/r"}})
        if endpoint.endswith("/dispatches"):
            assert "ref=candidate" in args
            return {} if case == "no-id" else {"workflow_run_id": 71}
        if endpoint == "actions/runs/71":
            if case == "timeout" or calls.count(endpoint) == 1:
                return dict(run, status="in_progress", conclusion=None)
            if case == "wrong-sha":
                return dict(run, head_sha="old")
            if case == "wrong-workflow":
                return dict(run, path=".github/workflows/other.yml")
            return dict(run, conclusion=case) if case in {"failure", "cancelled"} else run
        if endpoint.startswith("actions/workflows/ci.yml/runs?"):
            if "event=workflow_dispatch" in endpoint:
                runs = [run, dict(run, id=73)] if case == "duplicate-dispatch" else [run]
                return {"workflow_runs": runs, "total_count": len(runs)}
            assert "head_sha=abc" in endpoint and "event=pull_request" in endpoint
            runs = [] if case == "dispatch-only" else [pr_run]
            if case == "duplicate-pr":
                runs.append(dict(pr_run, id=73))
            if case in {"late-pending", "lookup-error"}:
                if calls.count(endpoint) == 1:
                    runs = []
                elif case == "lookup-error":
                    raise RuntimeError("API error")
                else:
                    runs = [dict(pr_run, status="queued", conclusion=None)]
            if case == "disappeared" and calls.count(endpoint) > 1:
                runs = []
            if case in {"pr-failure", "pr-waiting"}:
                runs = [dict(pr_run, conclusion="failure" if case == "pr-failure" else "action_required")]
            return {"workflow_runs": runs, "total_count": len(runs)}
        assert endpoint in {"actions/runs/71/jobs", "actions/runs/72/jobs"}
        if case == "no-jobs" or (case == "pr-missing-jobs" and "72" in endpoint):
            return {"jobs": []}
        return {"jobs": [{"name": "test", "status": "completed",
                          "conclusion": "skipped" if case == "skipped" else "success"}]}

    monkeypatch.setattr(candidate_ci, "api", api)
    if case == "pr-waiting":
        assert candidate_ci.check("5", "candidate", "abc") == (71, 72)
        assert "actions/runs/72/jobs" not in calls
    elif case in {"dispatch-only", "both"}:
        candidate_ci.check("5", "candidate", "abc")
        assert calls[-1] == "pulls/5" and calls.count("actions/runs/71") >= 2
        assert sum("/runs?" in c for c in calls) >= 2
        assert ("actions/runs/72/jobs" in calls) == (case == "both")
    else:
        with pytest.raises(RuntimeError):
            candidate_ci.check("5", "candidate", "abc")


@pytest.mark.parametrize("case", ["manual", "closed", "changed", "wrong-base", "wrong-repo", "wrong-pr",
                                  "no-sha", "unrelated", "bot"])
def test_candidate_manual_merge_during_poll(monkeypatch, case):
    from harness.recommend import candidate_ci

    monkeypatch.setenv("GITHUB_REPOSITORY", "o/r")
    branch, sha, merge = "research/candidates-11-1", "a" * 40, "b" * 40
    repo = {"full_name": "o/r"}
    pr = dict(number=5, state="open", draft=False, user={"login": "github-actions[bot]"},
              head={"ref": branch, "sha": sha, "repo": repo}, base={"ref": "main", "repo": repo})
    calls = []

    def api(path, *args):
        calls.append(path)
        if path.endswith("/dispatches"):
            return {"workflow_run_id": 71}
        if path == f"compare/{merge}...main":
            return {"status": "diverged" if case == "unrelated" else "ahead", "merge_base_commit": {"sha": merge}}
        assert path == "pulls/5"
        if len(calls) == 1:
            return pr
        return dict(pr, state="closed", merged=case != "closed", merged_at="2026-12-17",
                    number=6 if case == "wrong-pr" else 5,
                    head=pr["head"] | {"sha": "c" * 40 if case == "changed" else sha},
                    base={"ref": "other" if case == "wrong-base" else "main",
                          "repo": {"full_name": "other/r"} if case == "wrong-repo" else repo},
                    merged_by={"type": "Bot" if case == "bot" else "User", "login": "other"},
                    merge_commit_sha=None if case == "no-sha" else merge)

    monkeypatch.setattr(candidate_ci, "api", api)
    with pytest.raises(candidate_ci.AlreadyMerged if case == "manual" else RuntimeError):
        candidate_ci.check("5", branch, sha)
    assert calls.count("actions/workflows/ci.yml/dispatches") == 1
    if case == "manual":
        with pytest.raises(candidate_ci.AlreadyMerged):
            candidate_ci.check_head("5", branch, sha, after_merge=True)
        merged = api("pulls/5")
        merged["merged_by"] = {"type": "Bot", "login": "github-actions[bot]"}
        monkeypatch.setattr(candidate_ci, "api", lambda path: merged if path == "pulls/5" else api(path))
        assert candidate_ci.check_head("5", branch, sha, after_merge=True) == merged


@pytest.mark.parametrize("case", [
    "ok", "fork", "wrong-author", "closed", "old-sha", "old-main", "old-attempt", "manual",
    "wrong-source", "expired", "duplicate", "duplicate-ci", "wrong-file", "failure",
    "dispatch-failure", "missing-job", "changed", "stale-event", "no-receipt", "old-run", "early-ci",
])
def test_candidate_resume(monkeypatch, case):
    from harness.recommend import candidate_ci

    monkeypatch.setenv("GITHUB_REPOSITORY", "o/r")
    monkeypatch.setattr(candidate_ci.time, "sleep", lambda _: None)
    branch, sha = "research/candidates-11-1", "a" * 40
    run = dict(id=72, run_attempt=1, head_sha=sha, head_branch=branch, event="pull_request",
               path=".github/workflows/ci.yml", status="completed", conclusion="success",
               head_repository={"full_name": "o/r"})
    source = dict(run, id=11, head_branch="main", head_sha="base", event="push",
                  path=".github/workflows/research-collect.yml")
    pr = dict(number=5, state="open", draft=False, commits=1, changed_files=1,
              user={"login": "github-actions[bot]"}, base={"ref": "main", "sha": "base"},
              head={"ref": branch, "sha": sha, "repo": {"full_name": "o/r"}})
    receipt = dict(name=f"candidate-1-5-{sha}-71-72", expired=case == "expired")
    if case == "fork":
        pr["head"]["repo"]["full_name"] = "elsewhere/r"
    if case == "wrong-author":
        pr["user"]["login"] = "other"
    if case == "closed":
        pr["state"] = "closed"
    if case == "old-sha":
        pr["head"]["sha"] = "stale"
    if case == "old-main":
        pr["base"]["sha"] = "other"
    if case == "old-attempt":
        source["run_attempt"] = 2
    if case == "wrong-source":
        source["path"] = ".github/workflows/other.yml"
    calls = []

    def api(endpoint, *args):
        assert not args and "dispatches" not in endpoint
        calls.append(endpoint)
        if endpoint == "actions/runs/11":
            if case == "early-ci" and calls.count(endpoint) == 1:
                return dict(source, status="in_progress", conclusion=None)
            return source
        if endpoint.startswith("actions/runs/11/artifacts"):
            receipts = [receipt] * (2 if case == "duplicate" else 1)
            if case == "no-receipt":
                receipts = []
            return {"artifacts": receipts, "total_count": len(receipts)}
        if endpoint == "pulls/5":
            if case == "manual":
                return dict(pr, state="closed", merged=True, merged_at="2026-12-17", merge_commit_sha="b" * 40,
                            merged_by={"type": "User"}, base={"ref": "main", "repo": {"full_name": "o/r"}})
            if case == "changed" and calls.count(endpoint) > 1:
                return dict(pr, head=dict(pr["head"], sha="other"))
            return pr
        if endpoint == "compare/" + "b" * 40 + "...main":
            return {"status": "identical", "merge_base_commit": {"sha": "b" * 40}}
        if endpoint == "pulls/5/files":
            name = "other" if case == "wrong-file" else "research/recommended/2026-01-01/candidates.json"
            return [{"filename": name, "status": "added"}]
        if endpoint.startswith("actions/workflows/ci.yml/runs?"):
            if "event=workflow_dispatch" in endpoint:
                runs = [dict(run, id=71, event="workflow_dispatch",
                             conclusion="failure" if case == "dispatch-failure" else "success")]
            else:
                runs = [dict(run, id=76 if case == "old-run" else 72, run_attempt=2 if case == "stale-event" else 1,
                             conclusion="failure" if case == "failure" else "success")]
            if case == "duplicate-ci":
                runs.append(dict(runs[0], id=75))
            return {"total_count": len(runs), "workflow_runs": runs}
        assert endpoint in {"actions/runs/71/jobs", "actions/runs/72/jobs"}
        return {"jobs": [] if case == "missing-job" else [
            dict(name="test", status="completed", conclusion="success")]}

    monkeypatch.setattr(candidate_ci, "api", api)
    if case in ("ok", "early-ci"):
        assert candidate_ci.resume(run) == (5, "base")
        assert calls.count("actions/runs/72/jobs") == 2
        if case == "early-ci":
            assert calls[:2] == ["actions/runs/11"] * 2
    elif case == "manual":
        assert candidate_ci.resume(run) is None
        assert "pulls/5/files" not in calls
    elif case == "no-receipt":
        assert candidate_ci.resume(run) is None
        assert "pulls/5" not in calls
    else:
        with pytest.raises(RuntimeError):
            candidate_ci.resume(run)


@pytest.mark.skipif(not shutil.which("bash"), reason="GitHub Actions bash 필요")
@pytest.mark.parametrize("state", ["MERGED", "OPEN", "MANUAL"])
def test_resume_workflow(tmp_path, state):
    workflow = yaml.safe_load(Path(".github/workflows/candidate-resume.yml").read_bytes())
    assert workflow[True]["workflow_run"] == {
        "workflows": ["CI"], "branches": ["research/candidates-*"], "types": ["completed"]}
    job = workflow["jobs"]["resume"]
    assert "head_repository.full_name == github.repository" in job["if"]
    assert job["steps"][0]["with"] == {"ref": "main", "persist-credentials": False}
    assert "candidate_ci resume" in job["steps"][1]["run"]
    merge = next(s for s in job["steps"] if s.get("id") == "merge")
    assert "steps.gate.outputs.number != ''" in merge["if"]
    stub = """
    export GITHUB_OUTPUT=output GITHUB_SERVER_URL=https://github.com GITHUB_REPOSITORY=o/r PR=5 HEAD_SHA=abc
    python() {
      case "$STATE" in
        MANUAL) echo manual ;;
        OPEN) echo open ;;
        MERGED) echo automatic ;;
      esac
    }
    gh() {
      echo "$*" >> calls
      if [ "$2" = view ]; then echo "$STATE"; fi
    }
    """
    subprocess.run([shutil.which("bash"), "-e", "-c", stub + merge["run"]], cwd=tmp_path,
                   env=dict(os.environ, STATE=state, BUILD_SHA=""), check=True)
    calls = (tmp_path / "calls").read_text(encoding="utf-8")
    assert "pr merge https://github.com/o/r/pull/5 --squash --delete-branch --match-head-commit abc" in calls
    assert (tmp_path / "output").exists() == (state == "MERGED")
    if state == "MANUAL":
        assert "pr comment" not in calls
    inbox = workflow["jobs"]["inbox"]
    assert "needs.resume.outputs.merged == 'true'" in inbox["if"]
    assert inbox["uses"] == "./.github/workflows/recommend-inbox.yml"
