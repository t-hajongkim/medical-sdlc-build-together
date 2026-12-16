"""D-025 진료과 프리셋 논문 수집기(OpenAlex+arXiv) 및 워크플로 스캐폴더 테스트."""
import json
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

import pytest
import yaml

from harness.core.__main__ import main as cli_main
from harness.core.papers import (
    SPECIALTY_PRESETS,
    collect_papers,
    parse_arxiv_response,
    parse_openalex_response,
    resolve_search_plan,
)
from harness.core.scaffold import scaffold_workflows

SAMPLE_OPENALEX = {
    "results": [
        {
            "id": "https://openalex.org/W4323347338",
            "display_name": "Autonomous Chest Radiograph Reporting",
            "doi": "https://doi.org/10.1148/radiol.222268",
            "publication_year": 2023,
            "primary_location": {"source": {"display_name": "Radiology"}},
            "authorships": [{"author": {"display_name": "Kim J"}}],
            "abstract_inverted_index": {"Chest": [0], "X-ray": [1], "validation": [2]},
        }
    ]
}

SAMPLE_ARXIV = """<?xml version="1.0" encoding="UTF-8"?>
<feed xmlns="http://www.w3.org/2005/Atom" xmlns:arxiv="http://arxiv.org/schemas/atom">
  <entry>
    <id>http://arxiv.org/abs/2501.00001v1</id>
    <published>2025-01-10T00:00:00Z</published>
    <title>External Validation for Chest Radiographs at MICCAI</title>
    <summary>Multi-center study on AP and PA views.</summary>
    <author><name>Lee S</name></author>
    <arxiv:comment>Accepted at MICCAI 2025</arxiv:comment>
  </entry>
  <entry>
    <id>http://arxiv.org/abs/2501.00002v1</id>
    <published>2025-01-11T00:00:00Z</published>
    <title>Autonomous Chest Radiograph Reporting</title>
    <summary>Duplicate title should be deduplicated.</summary>
    <author><name>Kim J</name></author>
    <arxiv:comment>Accepted at MICCAI 2025</arxiv:comment>
  </entry>
</feed>
"""


def test_presets_and_doctor_extensions_merge():
    assert len(SPECIALTY_PRESETS) == 6
    plan = resolve_search_plan({
        "specialty": "영상의학과",
        "extra_venues": ["Korean Journal of Radiology"],
        "extra_conferences": ["CVPR"],
        "extra_keywords": ["AP PA view"],
    })
    assert plan["preset"] == "radiology"
    assert "Radiology" in plan["journals"]
    assert "Korean Journal of Radiology" in plan["journals"]
    assert "MICCAI" in plan["conferences"] and "CVPR" in plan["conferences"]
    assert plan["keywords"][0] == "AP PA view"


def test_collect_papers_combines_openalex_and_arxiv_with_dedup():
    oa = parse_openalex_response(SAMPLE_OPENALEX)
    ax = parse_arxiv_response(SAMPLE_ARXIV, conferences=["MICCAI"])
    assert oa[0]["abstract"] == "Chest X-ray validation"
    assert ax[0]["venue"] == "MICCAI"

    doc = collect_papers(
        {"specialty": "영상의학과", "extra_keywords": ["chest radiograph"]},
        openalex_fn=lambda q, limit, timeout: oa,
        arxiv_fn=lambda q, conferences, limit, timeout: ax,
    )
    assert doc["source"] == "OpenAlex + arXiv"
    assert len(doc["candidates"]) == 2
    ids = {c["id"] for c in doc["candidates"]}
    assert "openalex:W4323347338" in ids
    assert "arxiv:2501.00001v1" in ids


def test_deep_dive_workflow_name_is_static():
    workflows = Path(__file__).resolve().parents[2] / ".github" / "workflows"
    lock = yaml.safe_load((workflows / "research-deep-dive.lock.yml").read_text(encoding="utf-8"))
    assert "${{" not in lock["name"]
    assert "github.event.inputs.issue_number" in lock["run-name"]


def test_scaffold_workflows_creates_valid_yaml_with_all_required_steps(tmp_path):
    cfg = tmp_path / "research" / "config.json"
    cfg.parent.mkdir(parents=True)
    cfg.write_text(
        json.dumps({
            "specialty": "영상의학과",
            "preset": "radiology",
            "research_question": "AP와 PA 비교",
            "record_unit": "흉부 X선 영상 1장",
            "query_name": "cohort_by_view",
            "fixed_model": {"target": "github-actions-cpu", "name": "demo-cpu-majority-baseline"},
            "min_cell_size": 2,
        }, ensure_ascii=False),
        encoding="utf-8",
    )

    created = scaffold_workflows(cfg, root=tmp_path)
    assert len(created) == 5

    for rel in created:
        text = (tmp_path / rel).read_text(encoding="utf-8")
        parsed = yaml.safe_load(text)
        assert isinstance(parsed, dict), f"{rel} YAML 파싱 실패"

    collect_yml = (tmp_path / ".github/workflows/research-collect.yml").read_text(encoding="utf-8")
    plan_yml = (tmp_path / ".github/workflows/research-plan.yml").read_text(encoding="utf-8")
    run_yml = (tmp_path / ".github/workflows/research-run.yml").read_text(encoding="utf-8")

    assert "collect-papers" in collect_yml and "pr-body candidates" in collect_yml
    collect_wf = yaml.safe_load(collect_yml)
    collect_on = collect_wf.get("on") or collect_wf.get(True)
    assert collect_on["push"] == {"branches": ["main"], "paths": ["research/config.json"]}
    assert collect_on["schedule"] == [{"cron": "0 0 * * *"}]
    assert collect_wf["permissions"]["actions"] == "write"
    collect_steps = {s.get("id") or s.get("name"): s for s in collect_wf["jobs"]["collect"]["steps"]}
    merge_step = collect_steps["publish"]["run"]
    assert 'gh pr merge "$PR_URL" --squash --delete-branch' in merge_step
    assert "gh workflow run ci.yml --ref main" in merge_step
    assert 'gh workflow run ci.yml --ref "$BRANCH"' in merge_step
    assert "git diff --cached --quiet" in merge_step
    build_comment = collect_steps["Build PR에 수집 결과 안내 댓글"]
    assert build_comment["if"] == "always() && github.event_name == 'push'"
    assert "gh pr comment" in build_comment["run"]
    assert "for attempt in 1 2" in collect_steps["collect"]["run"]
    failure_issue = collect_steps["정기 수집 실패 알림 이슈"]
    assert failure_issue["if"] == "failure() && github.event_name != 'push'"
    assert "--label collect-failure" in failure_issue["run"]
    assert "pr-body plan" in plan_yml and "issue-comment plan" in plan_yml
    for required_tok in (
        "./.github/actions/fetch-data",
        "verify-execution",
        "check-publish",
        "prepare_model_input.sh",
        "harness.core bundle",
        "actions/upload-artifact@v4",
        "pr-body result",
        "issue-comment result",
    ):
        assert required_tok in run_yml, f"research-run.yml 에 {required_tok} 누락"


def test_cli_scaffold_workflows(tmp_path, capsys):
    cfg = tmp_path / "config.json"
    cfg.write_text(json.dumps({"specialty": "흉부외과", "fixed_model": {"target": "none"}}), encoding="utf-8")
    cli_main(["scaffold-workflows", str(cfg), "--root", str(tmp_path)])
    assert "실행 틀 5개 생성" in capsys.readouterr().out
    run_yml = (tmp_path / ".github/workflows/research-run.yml").read_text(encoding="utf-8")
    assert "not_applicable" in run_yml
    workflow = yaml.safe_load(run_yml)
    assert workflow["permissions"]["id-token"] == "write"
    assert "MEDICAL_DATA_RUNNER" in run_yml


def test_scaffold_collect_schedule_from_config(tmp_path):
    cfg = tmp_path / "config.json"
    cfg.write_text(json.dumps({"specialty": "영상의학과", "collect_schedule": "30 1 * * 1-5"}), encoding="utf-8")
    scaffold_workflows(cfg, root=tmp_path)
    collect_yml = (tmp_path / ".github/workflows/research-collect.yml").read_text(encoding="utf-8")
    collect_wf = yaml.safe_load(collect_yml)
    assert (collect_wf.get("on") or collect_wf.get(True))["schedule"] == [{"cron": "30 1 * * 1-5"}]

    cfg.write_text(json.dumps({"specialty": "영상의학과", "collect_schedule": "매일"}), encoding="utf-8")
    scaffold_workflows(cfg, root=tmp_path)
    collect_wf = yaml.safe_load((tmp_path / ".github/workflows/research-collect.yml").read_text(encoding="utf-8"))
    assert (collect_wf.get("on") or collect_wf.get(True))["schedule"] == [{"cron": "0 0 * * *"}]


def _run_steps(tmp_path, config: dict) -> tuple[dict, dict]:
    tmp_path.mkdir(parents=True, exist_ok=True)
    cfg = tmp_path / "config.json"
    cfg.write_text(json.dumps(config, ensure_ascii=False), encoding="utf-8")
    scaffold_workflows(cfg, root=tmp_path)
    wf = yaml.safe_load((tmp_path / ".github/workflows/research-run.yml").read_text(encoding="utf-8"))
    return wf, {s.get("name"): s for job in wf["jobs"].values() for s in job["steps"]}


def test_research_run_triggers_only_on_plan_merge(tmp_path):
    wf, steps = _run_steps(tmp_path, {"specialty": "영상의학과"})
    on = wf.get("on") or wf.get(True)
    assert "pull_request" not in on
    assert on["push"] == {"branches": ["main"], "paths": ["research/analysis/*/plan.json"]}
    assert wf["jobs"]["run"]["needs"] == "resolve"
    assert wf["jobs"]["run"]["if"] == "needs.resolve.outputs.issue_num != ''"
    assert wf["jobs"]["run"]["env"]["ISSUE_NUM"] == "${{ needs.resolve.outputs.issue_num }}"
    text = (tmp_path / ".github/workflows/research-run.yml").read_text(encoding="utf-8")
    assert "github.event.pull_request.title" not in text
    assert "NUM:-1" not in text


@pytest.mark.skipif(os.name == "nt" or not shutil.which("bash") or not shutil.which("git"), reason="bash 와 git 필요")
def test_research_run_issue_number_from_changed_plan(tmp_path):
    _, steps = _run_steps(tmp_path, {"specialty": "영상의학과"})
    script = steps["승인된 계획의 이슈 번호 파악"]["run"]
    repo = tmp_path / "repo"
    repo.mkdir()

    def git(*args):
        return subprocess.run(["git", "-C", str(repo), *args], check=True, capture_output=True, text=True).stdout.strip()

    git("init", "-q")
    git("config", "user.email", "t@example.com")
    git("config", "user.name", "t")
    (repo / "README.md").write_text("x", encoding="utf-8")
    git("add", "-A")
    git("commit", "--no-gpg-sign", "-qm", "base")
    base = git("rev-parse", "HEAD")
    plan = repo / "research/analysis/7/plan.json"
    plan.parent.mkdir(parents=True)
    plan.write_text(json.dumps({"issue_number": 7}), encoding="utf-8")
    git("add", "-A")
    git("commit", "--no-gpg-sign", "-qm", "plan")
    with_plan = git("rev-parse", "HEAD")
    (repo / "other.txt").write_text("y", encoding="utf-8")
    git("add", "-A")
    git("commit", "--no-gpg-sign", "-qm", "other")
    without_plan = git("rev-parse", "HEAD")
    plan.unlink()
    git("add", "-A")
    git("commit", "--no-gpg-sign", "-qm", "remove plan")
    removed = git("rev-parse", "HEAD")

    def run(event, before="", sha="", num="", at=None):
        git("checkout", "-q", at or sha)
        env_file = tmp_path / f"env-{event}-{num}-{sha[:7]}-{(at or '')[:7]}"
        env = dict(os.environ, GITHUB_EVENT_NAME=event, BEFORE_SHA=before, GITHUB_SHA=sha,
                   INPUT_NUM=num, GITHUB_OUTPUT=str(env_file), PYTHONIOENCODING="utf-8")
        proc = subprocess.run([shutil.which("bash"), "-e", "-c", script], cwd=repo, env=env, capture_output=True, text=True, encoding="utf-8")
        return proc.returncode, env_file.read_text(encoding="utf-8") if env_file.exists() else ""

    assert run("push", base, with_plan) == (0, "issue_num=7\n")
    assert run("push", with_plan, without_plan) == (0, "")
    assert run("push", without_plan, removed) == (0, "")
    assert run("workflow_dispatch", num="7", at=with_plan) == (0, "issue_num=7\n")
    assert run("workflow_dispatch", num="7", at=removed)[0] != 0
    assert run("workflow_dispatch", num="8", at=with_plan)[0] != 0
    assert run("workflow_dispatch", num="7; echo x", at=with_plan)[0] != 0

    two = repo / "research/analysis/8/plan.json"
    git("checkout", "-q", with_plan)
    plan.write_text(json.dumps({"issue_number": 7, "v": 2}), encoding="utf-8")
    two.parent.mkdir(parents=True)
    two.write_text(json.dumps({"issue_number": 8}), encoding="utf-8")
    git("add", "-A")
    git("commit", "--no-gpg-sign", "-qm", "two plans")
    assert run("push", with_plan, git("rev-parse", "HEAD"))[0] != 0


def _verification_doc(tmp_path, analysis_rows, *, query_name="cohort_by_view", candidates=True):
    _, steps = _run_steps(tmp_path, {"specialty": "영상의학과", "query_name": "cohort_by_view", "min_cell_size": 2})
    script = steps["STEP 04b 선택 논문 자리 표시본과 자동 검사"]["run"]
    code = script.split("<<'PY'\n", 1)[1].rsplit("\nPY", 1)[0]
    work = tmp_path / "work"
    base = work / "research/analysis/5"
    base.mkdir(parents=True)
    (work / "research/queries").mkdir(parents=True)
    (work / "research/queries/cohort_by_view.sql").write_text("SELECT 1", encoding="utf-8")
    (base / "plan.json").write_text(json.dumps({"issue_number": 5, "reference_paper": "Paper A"}), encoding="utf-8")
    (base / "analysis.json").write_text(json.dumps({"query_results": [{"query_name": query_name, "rows": analysis_rows}]}), encoding="utf-8")
    if candidates:
        rec = work / "research/recommended/2026-12-14"
        rec.mkdir(parents=True)
        (rec / "candidates.json").write_text(json.dumps({"candidates": [{"id": "x", "title": "Paper A"}]}), encoding="utf-8")
    env = dict(os.environ, ISSUE_NUM="5", PYTHONPATH=str(Path(__file__).resolve().parents[2]), PYTHONIOENCODING="utf-8")
    subprocess.run([sys.executable, "-c", code], cwd=work, env=env, check=True)
    return json.loads((base / "verification.json").read_text(encoding="utf-8"))


def test_research_run_verification_reflects_real_checks(tmp_path):
    ok = _verification_doc(tmp_path / "ok", [{"view": "AP", "n": 10}])
    assert ok["passed"] is True and ok["blocking_issues"] == []
    assert {c["id"]: c["passed"] for c in ok["checks"]} == {"v-scope": True, "v-privacy": True}
    assert "미수행" in ok["verifier"]

    small = _verification_doc(tmp_path / "small", [{"view": "AP", "n": 1}])
    assert small["passed"] is True and small["blocking_issues"] == []

    leak = _verification_doc(tmp_path / "leak", [{"view": "AP", "n": 10, "memo": "a@b.com"}])
    assert {c["id"]: c["passed"] for c in leak["checks"]}["v-privacy"] is False

    scope = _verification_doc(tmp_path / "scope", [{"view": "AP", "n": 10}], query_name="other")
    assert {c["id"]: c["passed"] for c in scope["checks"]}["v-scope"] is False

    nopaper = _verification_doc(tmp_path / "nopaper", [{"view": "AP", "n": 10}], candidates=False)
    assert nopaper["passed"] is True

def _scaffold_all(tmp_path, config=None) -> dict:
    tmp_path.mkdir(parents=True, exist_ok=True)
    cfg = tmp_path / "config.json"
    cfg.write_text(json.dumps(config or {"specialty": "영상의학과"}, ensure_ascii=False), encoding="utf-8")
    scaffold_workflows(cfg, root=tmp_path)
    return {
        p.name: yaml.safe_load(p.read_text(encoding="utf-8"))
        for p in (tmp_path / ".github/workflows").glob("*.yml")
    }


def test_failure_comments_point_to_existing_steps(tmp_path):
    for target in ("none", "github-actions-cpu"):
        wfs = _scaffold_all(tmp_path / target, {"specialty": "영상의학과", "fixed_model": {"target": target}})
        for name in ("research-collect.yml", "research-plan.yml", "research-run.yml"):
            for job_name, job in wfs[name]["jobs"].items():
                ids = {s.get("id") for s in job["steps"]}
                refs = set(re.findall(r"steps\.([a-z_]+)\.outcome", yaml.safe_dump(job, allow_unicode=True)))
                assert refs <= ids, f"{name}:{job_name} 에 없는 단계 참조 {refs - ids}"
        plan_steps = wfs["research-plan.yml"]["jobs"]["plan"]["steps"]
        run_steps = wfs["research-run.yml"]["jobs"]["run"]["steps"]
        assert plan_steps[-1]["if"] == "failure()" and "gh issue comment" in plan_steps[-1]["run"]
        assert run_steps[-1]["if"] == "failure()" and "gh issue comment" in run_steps[-1]["run"]
        assert "Closes #%s" in next(s["run"] for s in run_steps if s.get("id") == "report")


def test_research_run_retries_data_connection_once(tmp_path):
    workflows = _scaffold_all(tmp_path)
    assert workflows["research-run.yml"]["permissions"]["id-token"] == "write"
    assert "id-token" not in workflows["research-plan.yml"]["permissions"]
    run_env = workflows["research-run.yml"]["jobs"]["run"]["env"]
    assert run_env["DATA_LOCAL_PATH"] == "${{ vars.DATA_LOCAL_PATH }}"
    assert run_env["AZURE_CLIENT_ID"] == "${{ vars.AZURE_CLIENT_ID }}"
    steps = {s.get("id"): s for s in workflows["research-run.yml"]["jobs"]["run"]["steps"]}
    assert steps["fetch_first"]["continue-on-error"] is True
    assert steps["fetch_first"]["uses"] == steps["fetch_retry"]["uses"] == "./.github/actions/fetch-data"
    assert steps["fetch_retry"]["if"] == "steps.fetch_first.outcome == 'failure'"


def test_retry_job_only_for_trusted_comments_on_analysis_issues(tmp_path):
    wf = _scaffold_all(tmp_path)["research-plan.yml"]
    on = wf.get("on") or wf.get(True)
    assert on["issue_comment"] == {"types": ["created"]}
    assert wf["permissions"]["actions"] == "write"
    retry_if = wf["jobs"]["retry"]["if"]
    for token in ("github.event_name == 'issue_comment'", "!github.event.issue.pull_request",
                  "startsWith(github.event.comment.body, '/retry')", "OWNER", "COLLABORATOR",
                  "github.event.comment.author_association", "paper-analysis"):
        assert token in retry_if
    plan_if = wf["jobs"]["plan"]["if"]
    assert "github.event_name == 'issues'" in plan_if and "issue_comment" not in plan_if


def _fake_gh(tmp_path, *, open_plan=""):
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir(parents=True, exist_ok=True)
    log = tmp_path / "gh.log"
    gh = bin_dir / "gh"
    gh.write_text(
        "#!/usr/bin/env bash\n"
        f'echo "$*" >> "{log.as_posix()}"\n'
        'prev=""\n'
        'for a in "$@"; do\n'
        f'  if [ "$prev" = "--body-file" ]; then cat "$a" >> "{log.as_posix()}"; fi\n'
        '  prev="$a"\n'
        "done\n"
        f'if [ "$1 $2" = "pr list" ]; then echo "{open_plan}"; fi\n',
        encoding="utf-8",
    )
    gh.chmod(0o755)
    return bin_dir, log


def _run_bash(script, cwd, bin_dir, **env):
    full_env = dict(os.environ, PATH=f"{bin_dir}{os.pathsep}{os.environ['PATH']}", GITHUB_REPOSITORY="o/r",
                    RUNNER_TEMP=str(cwd), GH_TOKEN="x", **env)
    return subprocess.run([shutil.which("bash"), "-e", "-c", script], cwd=cwd, env=full_env,
                          capture_output=True, text=True, encoding="utf-8")


@pytest.mark.skipif(os.name == "nt" or not shutil.which("bash"), reason="bash 필요")
def test_retry_comment_reruns_the_right_stage(tmp_path):
    script = _scaffold_all(tmp_path / "wf")["research-plan.yml"]["jobs"]["retry"]["steps"][-1]["run"]
    script = script.replace("${{ github.server_url }}/${{ github.repository }}", "https://github.com/o/r")

    def case(name, comment, *, plan=False, open_plan=""):
        work = tmp_path / name
        work.mkdir()
        if plan:
            (work / "research/analysis/6").mkdir(parents=True)
            (work / "research/analysis/6/plan.json").write_text('{"issue_number": 6}', encoding="utf-8")
        bin_dir, log = _fake_gh(work, open_plan=open_plan)
        proc = _run_bash(script, work, bin_dir, ISSUE_NUM="6", COMMENT_BODY=comment)
        assert proc.returncode == 0, proc.stderr
        return log.read_text(encoding="utf-8") if log.exists() else ""

    ran = case("run", "/retry\n고쳤습니다", plan=True)
    assert "workflow run research-run.yml --repo o/r --ref main -f issue_number=6" in ran
    assert "연구 실행" in ran

    planned = case("plan", "  /retry  ")
    assert "workflow run research-plan.yml --repo o/r --ref main -f issue_number=6" in planned

    waiting = case("open", "/retry", open_plan="11")
    assert "workflow run" not in waiting and "#11" in waiting

    assert case("other", "/retryplease") == ""


@pytest.mark.skipif(os.name == "nt" or not shutil.which("bash"), reason="bash 필요")
def test_failure_comment_names_stage_and_next_action(tmp_path):
    steps = _scaffold_all(tmp_path / "wf")["research-run.yml"]["jobs"]["run"]["steps"]
    script = steps[-1]["run"].replace("${{ github.server_url }}/${{ github.repository }}/actions/runs/${{ github.run_id }}", "RUN")

    def comment_for(failed_id):
        body = re.sub(r"\$\{\{ steps\.([a-z_]+)\.outcome \}\}", lambda m: "failure" if m.group(1) == failed_id else "success", script)
        work = tmp_path / failed_id
        work.mkdir()
        bin_dir, log = _fake_gh(work)
        proc = _run_bash(body, work, bin_dir, FAIL_ISSUE="6")
        assert proc.returncode == 0, proc.stderr
        return log.read_text(encoding="utf-8")

    query = comment_for("query")
    assert "issue comment 6" in query
    assert "승인 쿼리 실행과 공개 가능성 판정" in query and "Build PR을 머지한 뒤" in query and "/retry" in query

    fetch = comment_for("fetch_retry")
    assert "데이터 연결 (fetch-data)" in fetch and "일시적인 오류" in fetch


def test_research_run_dispatches_ai_deep_dive_and_report_accepts_pr(tmp_path):
    wf, _ = _run_steps(tmp_path, {"specialty": "영상의학과"})
    text = (tmp_path / ".github/workflows/research-run.yml").read_text(encoding="utf-8")
    assert wf["permissions"]["actions"] == "write"
    assert "write_placeholder" in text
    assert "gh workflow run research-deep-dive.lock.yml" in text
    report = yaml.safe_load((tmp_path / ".github/workflows/research-report.yml").read_text(encoding="utf-8"))
    inputs = (report.get("on") or report.get(True))["workflow_dispatch"]["inputs"]
    assert {"issue_number", "pr_number", "branch"} <= set(inputs)
    assert "paper-dive check" in (tmp_path / ".github/workflows/research-report.yml").read_text(encoding="utf-8")
