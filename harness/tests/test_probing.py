import json
import shutil
import subprocess
import sys
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

import pytest
import yaml

from harness.recommend import probing
from harness.recommend import review
from harness.demo_model.prepare_build import prepare_build
from harness.recommend.pr_report import render
from harness.recommend.scaffold import scaffold_workflows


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
                                   {"evidence": "not in the abstract"}, {"query": "new"}, {"scope": "범위 밖"}])
def test_reject_unverified_response(study, change):
    with pytest.raises(ValueError):
        probing.report(*probing.prepare(ISSUE), answer() | change)


@pytest.mark.parametrize("body", [ISSUE["body"].replace("123/", "456/"), ISSUE["body"] + "\n### 후보 ID\npubmed:123",
                                  ISSUE["body"] + "\n### 추가 요청\n새로운 모델 실행",
                                  ISSUE["body"].replace("연령대별", "수술군별")])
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


def invoke(monkeypatch, mode):
    monkeypatch.setattr(sys, "argv", ["probing", mode, "8"])
    probing.main()


def test_versioned_candidate_and_ct_hold(study, monkeypatch):
    # 전달된 D-036 서지 사항만 실제 값이다. 초록·판단은 테스트용이다.
    cid = "arxiv:2612.22637v1"
    item = PAPER | {"id": cid, "url": "https://arxiv.org/abs/2612.22637v1",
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
    monkeypatch.setenv("RUNNER_TEMP", str(study))
    invoke(monkeypatch, "request")
    assert probing.read(study / "request.json")["focus"] == "라벨과 지표"
    save(study / "response/probing.json", answer() | {"id": cid, "url": item["url"],
         "evidence": "CT requirements for chest radiographs", "scope": "미확인",
         "feasibility": "추가 준비", "requirements": "CT 보유 여부 미확인"})
    invoke(monkeypatch, "publish")
    assert "CT 보유 여부 미확인" in (study / "hold.md").read_text(encoding="utf-8")
    assert not (study / "research/analysis/8/plan.json").exists() and not (study / "pr.md").exists()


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


def test_human_merge_and_retry_recheck(study, monkeypatch):
    scaffold_workflows("research/config.json")
    save(study / "issue.json", ISSUE)
    monkeypatch.setenv("RUNNER_TEMP", str(study))
    invoke(monkeypatch, "request")
    with pytest.raises(FileNotFoundError):
        invoke(monkeypatch, "publish")
    assert not (study / "research/analysis/8").exists()
    save(study / "response/probing.json", answer())
    invoke(monkeypatch, "publish")
    base = Path("research/analysis/8")
    assert {p.name for p in base.iterdir()} == {"plan.json", "probing.json"}
    pr = {"number": 22, "merge_commit_sha": "abc", "merged": True, "merged_by": {"type": "User"},
          "base": {"ref": "main"}, "head": {"repo": {"full_name": "o/r"}, "ref": "research/plan-8-42-1"},
          "user": {"login": "github-actions[bot]"}, "changed_files": 2}
    files = [{"filename": p.as_posix(), "status": "added"} for p in base.iterdir()]
    replies = {"commits/abc/pulls": [pr], "pulls/22": pr, "pulls/22/files": files}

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
    assert run(retry).returncode == 0 and "workflow run research-run.yml" in Path("calls").read_text()
