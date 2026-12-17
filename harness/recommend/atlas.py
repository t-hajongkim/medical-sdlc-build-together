"""main의 추천 이력과 사람이 반영한 연구 결과만 HTML로 구성한다."""
import base64
import hashlib
import json
import os
import re
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urlencode

from harness.core.bundle import scan_for_identifiers
from harness.core.scaffold import _collect_schedule
from harness.core.paper_dive import validate_dive
from harness.recommend import inbox, paper_only, probing, result_review
from harness.recommend.dive import LIMITED, sections, validate_sections
from harness.recommend.gate_guidance import GUIDANCE
from harness.recommend.papers import SPECIALTY_PRESETS, is_correction, _keys
from harness.recommend.review import AXES
from harness.recommend.run_followup import api, pages, check_repository, fingerprint, requires_demo, DEMO_BLOB

BOT = "github-actions[bot]"
DEMO = Path(__file__).parents[2] / "data/demo/data-source.json"


class IncompleteDive(ValueError):
    """사람이 반영한 결과에 임시 소개만 남았습니다."""


class ResultMismatch(ValueError):
    """승인 계획과 결과의 연결을 확인하지 못했습니다."""


def demo_checkout(root, read):
    return (git("rev-parse", "HEAD:data/data-source.json") == DEMO_BLOB
            and read(f"{root}/contents/data/data-source.json?ref=main").get("sha") == DEMO_BLOB)


def unavailable(study):
    study.update(status="결과 확인 필요", next="계획과 결과의 연결을 확인하지 못해 해당 연구의 수치를 표시하지 않습니다.")
    study.pop("retry", None)


def show_result(study, data):
    if data.get("incomplete"):
        study.update(status="해설 미완료", next="사람이 반영한 집계만 표시합니다. 논문 해설은 아직 없습니다.", result=data)
    else:
        study.update(status="반영 완료", next="승인된 결과와 해석 한계를 확인하세요.", result=data)


def synthetic(path: Path) -> bool:
    return path.is_file() and probing.read(path) == probing.read(DEMO)


class _GitHubRunId(int):
    """GitHub 실행 조회에서 얻은 번호만 일반 집계 숫자와 구분한다."""

    def __new__(cls, value):
        if type(value) is not int or value <= 0:
            raise ValueError("GitHub 실행 번호는 양의 정수여야 합니다.")
        return super().__new__(cls, value)


def clean(data):
    text = json.dumps(data, ensure_ascii=False, allow_nan=False)
    if scan_for_identifiers(text):
        raise ValueError("식별 정보 의심 항목이 있어 대시보드 생성을 중단합니다.")
    return data


def field_name(doc):
    return SPECIALTY_PRESETS.get(doc.get("preset"), {}).get("label", "기타 분야")


def candidates(history, repo):
    rows, seen, daily = [], set(), {}
    for pr, day, batch in sorted(history, key=lambda b: (b[1], b[2].get("generated_at", ""), b[0]), reverse=True):
        for item in batch["candidates"]:
            cid, url = item["id"], item["url"]
            keys = _keys(item)
            if daily.get(day, 0) >= 20 or not seen.isdisjoint(keys) or is_correction(item):
                continue
            if not probing.public_reference(cid, url):
                raise ValueError("후보 공개 주소를 확인하세요.")
            seen.update(keys)
            daily[day] = daily.get(day, 0) + 1
            question = {"template": "paper-analysis.yml", "title": f"[논문 분석 요청] {cid}",
                        "candidate_id": cid, "target_paper": url}
            abstract = (item.get("abstract") or "").strip()
            review = (item.get("review") or {}) if abstract else {}
            rows.append({"id": cid, "url": url, "date": day, "title": item["title"], "pr": pr,
                         "venue": item.get("venue"), "year": item.get("year"), "field": field_name(batch),
                         "authors": item.get("authors") or [],
                         "clinical": review.get("clinical"), "variables": review.get("variables"),
                         "model": review.get("model"), "limitations": review.get("limitations"),
                         "requirements": review.get("requirements"),
                         "intro": review.get("introduction") or abstract[:300] or "공개 초록 없음",
                         "reason": review.get("reason") or "AI 미검토 · 추천 이유 미확인",
                         "request": f"{repo}/issues/new?{urlencode(question)}" if abstract else ""})
    return clean(rows)


def approved(pr, repo, number):
    return bool(pr["merged_at"] and pr.get("merge_commit_sha") and (pr.get("merged_by") or {}).get("type") == "User"
                and pr["user"]["login"] == BOT and pr["base"]["ref"] == "main"
                and pr["head"]["repo"]["full_name"] == repo
                and re.fullmatch(rf"research/result-{number}-\d+", pr["head"]["ref"]))


def resumed_merge(repo, run, attempt):
    # 이 단계는 병합을 확인한 뒤에만 실행된다. main 검사 요청 자체의 실패와 구분한다.
    jobs = api(f"repos/{repo}/actions/runs/{run}/attempts/{attempt}/jobs")["jobs"]
    return any(step["name"] == "반영 후 main 검사" and step["conclusion"] in ("success", "failure")
               for job in jobs if job["name"] == "resume" for step in job.get("steps", []))


def request_counts(rows: list[dict]) -> str:
    available = sum(bool(row["request"]) for row in rows)
    return f"분석 요청 가능 {available}편, 참고용 {len(rows) - available}편"


def collection(root, pulls=(), rows=()):
    runs = api(f"{root}/actions/workflows/research-collect.yml/runs?branch=main&per_page=1")["workflow_runs"]
    if not runs:
        return {"run": None, "message": "첫 수집 대기 · 구축 설정이 반영됐는지 확인하세요."}
    run = runs[0]
    info = {"run": _GitHubRunId(run["id"]), "message": "수집 진행 중 · 실행이 끝날 때까지 기다리세요."}
    # progress가 조회한 동일 저장소 main PR과 실제 표시되는 후보를 실행 회차까지 대조한다.
    branch = f"research/candidates-{run['id']}-{run.get('run_attempt')}"
    pending = next((p for p in pulls if p["head"]["ref"] == branch and p.get("state") == "open"
                    and p["user"]["login"] == BOT), None)
    if pending:
        info["message"] = f"후보 PR #{pending['number']} 검토 대기 · 검사와 반영 여부를 확인하세요."
        return info
    if not run["conclusion"]:
        return info
    merged = {p["number"] for p in pulls if p["head"]["ref"] == branch
              and p["merged_at"] and p["user"]["login"] == BOT}
    published = [row for row in rows if row["pr"] in merged]
    if published:
        info["published"] = f"해당 수집분 게시 완료 · {request_counts(published)}"
        info["message"] = {"success": "수집 실행 완료", "failure": "당시 수집 실행 실패",
                           "cancelled": "당시 수집 실행 취소"}.get(run["conclusion"], "당시 수집 실행 미완료")
        return info
    jobs = api(f"{root}/actions/runs/{run['id']}/jobs?per_page=100")["jobs"]
    steps = {step["name"]: step["conclusion"] for job in jobs for step in job.get("steps", [])}
    if steps.get("PR 생성 권한 없음") == "success":
        info["message"] = "권한 부족 · 관리자가 Actions의 PR 생성 권한을 확인한 뒤 다시 실행하세요."
    elif steps.get("공개 논문 수집과 중복 제외") == "failure":
        info["message"] = "검색 실패 · 실행 기록에서 출처 응답과 검색 조건을 확인하고 다시 실행하세요."
    elif run["conclusion"] != "success":
        info["message"] = "수집 절차 미완료 · 실행 기록에서 멈춘 단계와 후보 PR을 확인하세요."
    elif steps.get("신규 후보 없음") == "success":
        info["message"] = "신규 후보 없음 · 기존 추천을 보거나 다음 수집을 기다리세요."
    else:
        info["message"] = "수집 완료 · 후보 PR이 반영된 논문만 표시합니다."
    return info


def latest(runs):
    return max(runs, key=lambda r: (r.get("run_started_at") or r["created_at"], r["id"]), default=None)


def workflow_runs(root, repo, workflow):
    path = f"{root}/actions/workflows/research-{workflow}.yml/runs?branch=main&per_page=100"
    return [r for group in pages(path) for r in group["workflow_runs"]
            if r["head_branch"] == "main" and (r.get("head_repository") or {}).get("full_name") == repo]


def execution(issue, plan, runs):
    matches = [r for r in runs if r["created_at"] >= plan["merged_at"] and (
        (r["event"] == "push" and r["head_sha"] == plan["merge_commit_sha"]) or
        (r["event"] == "workflow_dispatch" and r["display_title"] == f"Research run #{issue['number']}"))]
    return latest(matches)


def review_retry(pr: dict, run: dict) -> bool:
    match = re.fullmatch(r"research/result-([1-9]\d*)-\d+", pr["head"]["ref"])
    return bool(match and run.get("event") == "workflow_dispatch"
                and run.get("display_title") == f"Research review #{match[1]} PR #{pr['number']}"
                and run["created_at"] >= pr["created_at"])


def review_state(root: str, pr: dict, run: dict | None) -> str:
    missing = "AI 미검토"
    if not run:
        return missing
    branch = re.fullmatch(r"research/result-([1-9]\d*)-(\d+)", pr["head"]["ref"])
    if not branch or (branch[2] != str(run["id"]) and not review_retry(pr, run)):
        return missing
    attempt = f"actions/runs/{run['id']}/attempts/{run['run_attempt']}"
    all_jobs = [j for page in pages(f"{root}/{attempt}/jobs?per_page=100") for j in page["jobs"]]
    jobs = [j for j in all_jobs if j["name"] == "result_review" and j["conclusion"] != "skipped"]
    if not jobs and not review_retry(pr, run):
        jobs = [j for j in all_jobs if j["name"] in ("run", "publish") and any(
            step["name"] == "최종 PR 전 독립 AI 검토" and step["conclusion"] == "success" for step in j.get("steps", []))]
    if len(jobs) != 1:
        return missing
    job, = jobs
    if job["status"] != "completed":
        return "AI 검토 중" if run["status"] != "completed" and job["status"] == "in_progress" else missing
    if job["conclusion"] != "success":
        return "AI 검토 실패" if job["conclusion"] in {"failure", "timed_out", "cancelled"} else missing
    link = f"[실행 기록](https://github.com/{root.removeprefix('repos/')}/{attempt})"
    head = pr["head"]["sha"]
    for page in pages(f"{root}/pulls/{pr['number']}/reviews?per_page=100"):
        for review in page:
            sha = review.get("commit_id") or ""
            body = (review.get("body") or "").strip().replace("\r\n", "\n")
            if (review["user"]["login"] != BOT or review["state"] != "COMMENTED"
                    or not re.fullmatch("[a-f0-9]{40}", sha)
                    or not body.startswith(f"### 본 분석 독립 AI 검토 의견 (승인 아님)\n\n대상 `{sha}` | ")
                    or not body.endswith("\n\n" + link)):
                continue
            if sha != head:
                diff = api(f"{root}/compare/{sha}...{head}")
                paper = f"research/analysis/{branch[1]}/paper-dive.json"
                if diff["status"] != "ahead" or any(
                        f["filename"] != paper or "previous_filename" in f for f in diff["files"]):
                    return missing
            return "AI 검토 일부 미완료" if "- **미완료**:" in body else "AI 검토 완료"
    return missing


def failure_record(run: dict, comments: list) -> tuple[str, str]:
    marker = (rf"### 연구 실행에 실패했습니다\r?\n<!-- research-run-failure:{run['id']}:"
              rf"{run['run_attempt']}:(execution|verification|publication) -->(?:\r?\n|$)"
              r"(?:<!-- gate-check:([A-Z]+) -->(?:\r?\n|$))?")
    for comment in reversed(comments):
        if (comment["user"]["login"] == BOT and comment.get("created_at") == comment.get("updated_at")
                and (match := re.match(marker, comment["body"]))):
            return match[1], match[2] if match[2] in GUIDANCE else "UNKNOWN"
    return "", "UNKNOWN"


def analysis_completed(root, run):
    path = f"{root}/actions/runs/{run['id']}/attempts/{run['run_attempt']}/jobs?per_page=100"
    for page in pages(path):
        for job in page["jobs"]:
            if job["name"] != "run":
                continue
            steps = job.get("steps", [])
            return all(any(s["name"].startswith(prefix) and s["conclusion"] == "success" for s in steps)
                       for prefix in ("STEP 04a ", "STEP 05 ")) and any(
                s["name"].startswith(("STEP 04b ", "STEP 06 ", "한국어 GATE 3 ", "같은 실행의 공개 가능 데모 집계"))
                and s["conclusion"] == "failure" for s in steps)
    return False


PLAN_MARKER = re.compile(r"^<!-- research-(?:plan-start|paper-start|paper-done|plan-result:attempt):(\d+):(\d+) -->")


def plan_attempt(comments, runs):
    marked = [(c, m.groups()) for c in comments if c["user"]["login"] == BOT
              and (m := PLAN_MARKER.match(c["body"]))]
    if not marked:
        return None, comments
    attempts = {key for _, key in marked}
    run = latest(r for r in runs() if (str(r["id"]), str(r["run_attempt"])) in attempts)
    if not run:
        return None, []
    return run, [c for c, key in marked if key == (str(run["id"]), str(run["run_attempt"]))]


def stage(issue, prs, comments, run=None):
    if issue["state"] == "closed":
        if any(p["state"] == "open" for p in prs):
            return "중단", "반영된 결과가 없습니다. 원 Issue를 다시 열고 이미 열린 PR의 검토를 이어가세요."
        if any(p["merged_at"] and p["head"]["ref"].startswith("research/plan-") for p in prs):
            return "중단", "반영된 결과가 없습니다. 원 Issue를 다시 열고 실패 안내와 실행 기록을 확인하세요. /retry는 분석부터 다시 실행합니다."
        return "중단", "반영된 결과가 없습니다. 원 Issue를 다시 열고 계획 보류라면 기존 조건으로 /resume-approved, 실패라면 원인을 해결한 뒤 /retry 하세요."
    for pr in prs:
        if pr["state"] == "open":
            if pr["head"]["ref"].startswith("research/result-"):
                if pr.get("draft"):
                    return "결과 준비 중", "논문 해설과 보고서, 최신 검사가 끝나면 결과 PR을 검토하세요."
                return "결과 검토", "승인 대기 · 결과 PR의 해설, 집계와 AI 검토 여부를 확인하세요."
            if pr["head"]["ref"].startswith("research/plan-"):
                return "계획 검토", "승인 대기 · 계획 PR의 근거와 범위를 확인하고 동의할 때만 반영하세요."
            return "범위 변경 검토", "변경 부분을 검토하세요. 계획 승인은 별도입니다."
    if any(p["merged_at"] and p["head"]["ref"].startswith("research/plan-") for p in prs):
        if run:
            if run["status"] != "completed":
                return "실행 중", "승인한 계획의 실행이 끝날 때까지 기다리세요."
            if run["conclusion"] == "success":
                return "실행 종료", "반영된 결과가 없습니다. 실행 기록과 결과 PR을 확인하세요."
            if run["conclusion"] == "failure":
                phase, code = failure_record(run, comments)
                reason, action = GUIDANCE[code]
                if phase in ("verification", "publication"):
                    step = "검증" if phase == "verification" else "결과 게시"
                    return "분석 완료 후 검증 보류", f"{step} 중단 · {reason}. {action} 원 Issue에서 재개 조건을 확인하세요."
                if phase:
                    return "실행 실패", f"{reason}. {action}"
            return "실행 실패", "원인 미확인. 원 Issue와 실행 기록에서 마지막 완료 단계와 필요한 조치를 확인하세요."
        for comment in reversed(comments):
            if comment["user"]["login"] != BOT:
                continue
            if comment["body"].strip() == "### 연구 실행에 실패했습니다":
                return "실행 실패", "원인 미확인. 원 Issue와 실행 기록을 확인하세요."
        return "계획 반영", "본 분석 실행 대기 · 원 Issue에서 실행 기록을 확인하세요."
    for comment in reversed(comments):
        if comment["user"]["login"] != BOT:
            continue
        text = comment["body"]
        if text.startswith("<!-- research-plan-result:"):
            if "연구 계획 보류" in text:
                return "보류", "원 Issue에서 사유와 대안을 확인하세요. 상담: @copilot 그럼 어떤 분석이 가능해? 기존 조건만 재조사: /resume-approved"
            if "중단: PR 생성 권한 없음" in text:
                return "권한 부족", "관리자가 Actions의 PR 생성 권한을 확인한 뒤 원 Issue에서 /retry 하세요."
            if "중단: 공개 논문 딥리서치" in text:
                return "딥리서치 실패", "원 Issue의 실행 기록에서 초록과 응답을 확인하고 원인을 해결한 뒤 /retry 하세요."
            if "중단:" in text:
                return "중단", "원인을 해결한 뒤 원 Issue에서 /retry 하세요."
        if text.startswith(("<!-- research-paper-done:", "공개 논문 딥리서치 완료")):
            return "해설 완료", "원 Issue에서 논문 해설과 계획 PR을 확인하세요."
        if text.startswith(("<!-- research-paper-start:", "사전 조사 통과")):
            return "딥리서치 중", "공개 논문 해설을 준비하고 있습니다."
        if text.startswith("<!-- research-plan-start:"):
            return "사전 조사 중", "승인 범위 확인을 기다리세요."
    return "요청 접수", "원 Issue에서 실행 기록을 확인하세요."


def git(*args):
    return subprocess.check_output(["git", *args], encoding="utf-8").strip()


def result(number, pr, comments, *, demo=False):
    sha = pr["merge_commit_sha"]
    base = f"research/analysis/{number}"
    names = ("plan", "probing", "analysis", "execution-result", "verification", "paper-dive")
    paths = [f"{base}/{name}.json" for name in names]
    if git("log", "--first-parent", "-1", "--format=%H", "--", paths[2]) != sha:
        raise ResultMismatch("현재 집계와 사람이 반영한 결과가 다릅니다.")
    if git("diff", "--name-only", sha, "HEAD", "--", *paths):
        raise ResultMismatch("반영 후 계획 또는 결과가 변경됐습니다.")
    plan = json.loads(git("show", f"{sha}:{paths[0]}"))
    probe = None if "approval_basis" in plan else json.loads(git("show", f"{sha}:{paths[1]}"))
    docs = [plan, probe, *(json.loads(git("show", f"{sha}:{path}")) for path in paths[2:])]
    analysis, execution, checks, dive = docs[2:]
    for name, doc in zip(names, docs):
        if name != "probing":
            probing.check(doc, name)
            if doc.get("issue_number", number) != number:
                raise ResultMismatch("결과 Issue 불일치")
    if (not checks["passed"] or not all(c["passed"] for c in checks["checks"])
            or checks["target_file"] != paths[2] or dive["url"] != result_review.selected_url(plan, probe)):
        raise ResultMismatch("반영된 코드 검사 또는 논문 근거를 확인하세요.")
    incomplete = dive["generated_by"] == "placeholder"
    if incomplete and not demo:
        raise IncompleteDive("임시 소개는 결과로 게시할 수 없습니다.")
    if ((not incomplete and dive["generated_by"] != "ai-deep-dive") or dive["issue_number"] != number
            or validate_dive(dive)):
        raise ValueError("반영된 논문 근거를 확인하세요.")
    if not incomplete and ("markdown" in dive or "overview5" in dive or "paper_results" in dive or "critique" in dive):
        validate_sections(dive)
    try:
        _, paper = probing.select(plan["reference_paper"], dive["url"])
        if "markdown" in dive and (paper["title"] != dive["title"] or paper["abstract"] != dive["abstract"]):
            raise ValueError("선택 논문의 서지 정보가 다릅니다.")
        data = result_review.evidence(plan, paper, analysis, execution)
    except ValueError as exc:
        raise ResultMismatch("승인 논문 또는 집계 근거 불일치") from exc
    if incomplete:
        dive = {"url": paper["url"], "scope": "논문 해설 미완료", "sources": []}
    labels = plan["comparisons"][0]["values"]
    review = "AI 미검토 · 최신 집계와 일치하는 의견 없음"
    for c in reversed(comments):
        if c["user"]["login"] != BOT or not c.get("body"):
            continue
        if c["body"].startswith("본 분석 AI 미검토"):
            break
        match = re.match(r"### 본 분석 독립 AI 검토 의견 .*?\n\n대상 `([a-f0-9]{40})`", c["body"])
        if match and c.get("commit_id") == match[1]:
            if (subprocess.run(["git", "merge-base", "--is-ancestor", match[1], pr["head"]["sha"]]).returncode == 0
                    and subprocess.run(["git", "diff", "--quiet", match[1], sha, "--", *paths[:5]]).returncode == 0):
                review = "\n".join(line.replace("**", "") for line in c["body"].splitlines() if line.startswith("- **"))
            break
    return clean({"title": paper["title"], "url": dive["url"], "authors": paper.get("authors") or [],
                  "venue": paper.get("venue"), "year": paper.get("year"), "scope": dive["scope"],
                  "sources": [{"label": s["label"], "url": s["url"]} for s in dive["sources"]],
                  "sections": [] if incomplete else sections(dive), "critique": dive.get("critique"),
                  "incomplete": incomplete, "article": "markdown" in dive,
                  "model": data["model"], "runtime": plan["planned_model"]["runtime"],
                  "column": AXES[data["column"]], "unit": plan["record_unit"], "conditions": data["conditions"],
                  "counts": [row | {"label": labels[int(row["group"][1:]) - 1]} for row in data["counts"]],
                  "diffs": [d["text"] for d in dive.get("diffs", [])], "requirements": dive.get("requirements", []),
                  "limits": plan["limitations"] + plan["cannot_conclude"], "review": review,
                  "query": analysis["query_results"][0]["query_name"], "date": pr["merged_at"][:10]})


def reviewed_result(root, number, pr, *, demo=False):
    endpoint = f"{root}/pulls/{pr['number']}/reviews?per_page=100"
    comments = f"{root}/issues/{pr['number']}/comments?per_page=100"
    history = [c for path in (endpoint, comments) for group in pages(path) for c in group]
    history.sort(key=lambda c: c.get("submitted_at") or c.get("created_at", ""))
    return result(number, pr, history, demo=demo)


def final_report(repo, pr_number, folder):
    root = f"repos/{repo}"
    demo_only = requires_demo(root, api(root), api)
    pr = api(f"{root}/pulls/{pr_number}")
    match = re.fullmatch(r"research/result-([1-9]\d*)-\d+", pr["head"]["ref"])
    if not match or pr["number"] != pr_number or not approved(pr, repo, int(match[1])):
        raise ValueError("사람이 반영한 결과 PR을 확인하세요.")
    if demo_only and git("rev-parse", f"{pr['merge_commit_sha']}:data/data-source.json") != DEMO_BLOB:
        raise ValueError("결과 반영 시점의 제공 데모를 확인하세요.")
    number = int(match[1])
    demo = demo_checkout(root, api) and git("rev-parse", f"{pr['merge_commit_sha']}:data/data-source.json") == DEMO_BLOB
    try:
        data = reviewed_result(root, number, pr, demo=demo)
    except ResultMismatch:
        if not demo:
            raise
        print("::warning::계획과 결과가 일치하지 않아 이 연구의 다운로드를 생략했습니다.")
        return None
    folder.mkdir(parents=True, exist_ok=False)
    (folder / "index.html").write_text(render_final(number, data), encoding="utf-8")
    return number


def render_final(number, data):
    return render({"studies": [{"number": number, "result": data}]}, offline=True)


def add_readings(studies, history):
    papers = {p["id"]: p for _, _, batch in history for p in batch["candidates"]}
    for study in studies:
        if "planPr" not in study:
            continue
        n = study["number"]
        base = Path("research/analysis") / str(n)
        probing.verify_merge(base, n, historical=True)
        plan = probing.read(base / "plan.json")
        probing.check(plan, "plan")
        if "approval_basis" in plan:
            paper = papers[plan["reference_paper"]]
            if (plan["issue_number"] != n or plan["approval_basis"]["url"] != paper["url"]
                    or not probing.public_reference(paper["id"], paper["url"])):
                raise ValueError("계획과 공개 논문이 일치하지 않습니다.")
            continue
        probe = probing.read(base / "probing.json")
        if "public_paper" not in probe:
            continue
        paper = papers[plan["reference_paper"]]
        if (plan["issue_number"] != n or probe["answer"]["id"] != paper["id"]
                or probe["answer"]["url"] != paper["url"] or not probing.public_reference(paper["id"], paper["url"])):
            raise ValueError("계획과 공개 논문이 일치하지 않습니다.")
        public = {k: paper[k] for k in ("id", "title", "url")}
        public["abstract"] = paper.get("abstract") or ""
        output = probe["public_paper"]
        source = paper_only.abstract_only(public) if output["scope"] == LIMITED else None
        doc = paper_only.validate(public, output, n, approved=True, source=source)
        study["reading"] = clean({"title": paper["title"], "url": paper["url"], "scope": doc["scope"],
                                  "authors": paper.get("authors") or [], "venue": paper.get("venue"),
                                  "year": paper.get("year"), "sources": [], "sections": sections(doc),
                                  "critique": doc.get("critique")})
    return papers


def review_paper(root: str, issue: dict, pr: dict, rows: list[dict]) -> str | None:
    body = issue.get("body")
    sha = pr["head"].get("sha", "")
    if not body or not re.fullmatch("[a-f0-9]{40}", sha):
        return None
    try:
        cid, target = probing.fields(issue, selection_only=True)
    except ValueError:
        return None
    matches = [p for p in rows if p["id"] == cid and p["request"] and target in (p["url"], p["title"])]
    if len(matches) != 1:
        return None
    paper, = matches

    def load(name: str) -> dict:
        path = f"research/analysis/{issue['number']}/{name}.json"
        if pr["head"]["ref"].startswith("research/plan-"):
            blob = api(f"{root}/contents/{path}?ref={sha}")
            if blob["type"] != "file":
                raise ValueError("계획 파일을 확인하세요.")
            return json.loads(base64.b64decode(blob["content"]))
        return probing.read(Path(path))

    try:
        plan = load("plan")
        if plan["issue_number"] != issue["number"] or plan["reference_paper"] != cid:
            return None
        probe = None if "approval_basis" in plan else load("probing")
        if probe is not None and probe["answer"]["id"] != cid:
            return None
        basis = plan["approval_basis"] if probe is None else probe["basis"]
        if basis["issue_hash"] == fingerprint(body) and result_review.selected_url(plan, probe) == paper["url"]:
            return paper["id"]
    except (subprocess.CalledProcessError, FileNotFoundError, KeyError, TypeError, ValueError):
        print("검토 대상 논문을 확인할 수 없어 논문 탐색 연결을 생략합니다.", file=sys.stderr)
    return None


def progress(root, repo, *, require_demo=True, candidates_rows=()):
    studies = []
    pulls = [p for page in pages(f"{root}/pulls?state=all&base=main&per_page=100") for p in page
             if (p["head"].get("repo") or {}).get("full_name") == repo]
    runs = {}

    def history(workflow):
        if workflow not in runs:
            runs[workflow] = workflow_runs(root, repo, workflow)
        return runs[workflow]

    requests = {}
    for pr in pulls:
        match = re.fullmatch(r"research/(?:plan-([1-9]\d*)-\d+-\d+|result-([1-9]\d*)-\d+)", pr["head"]["ref"])
        if match and pr["user"]["login"] == BOT:
            requests.setdefault(int(match[1] or match[2]), []).append(pr)
    for page in pages(f"{root}/issues?state=all&per_page=100"):
        for issue in page:
            n = issue["number"]
            if "pull_request" in issue or not (n in requests or issue["title"].startswith("[논문 분석 요청]") or
                    any(label["name"] == "paper-analysis" for label in issue["labels"])):
                continue
            linked = requests.get(n, []) + [p for p in pulls if probing.BUILD.fullmatch(p["title"])
                                             and p["title"].startswith(f"[Build #{n}:")
                                             and not p["head"]["ref"].startswith(("research/plan-", "research/result-"))]
            comments = [c for group in pages(f"{root}/issues/{n}/comments?per_page=100") for c in group
                        if c["user"]["login"] == BOT and c.get("created_at") == c.get("updated_at")]
            study = {"number": n, "prs": [p["number"] for p in linked]}
            run = None
            plans = [p for p in requests.get(n, []) if p["merged_at"] and p["head"]["ref"].startswith("research/plan-")]
            if plans:
                sha = git("log", "--first-parent", "-1", "--format=%H", "--", f"research/analysis/{n}/plan.json")
                plan, = [p for p in plans if p["merge_commit_sha"] == sha]
                probing.approval(api(f"{root}/pulls/{plan['number']}"), sha, n, repo)
                if require_demo and git("rev-parse", f"{sha}:data/data-source.json") != DEMO_BLOB:
                    raise ValueError("계획 반영 시점의 제공 데모를 확인하세요.")
                study["planPr"] = plan["number"]
                run = execution(issue, plan, history("run"))
            else:
                run, comments = plan_attempt(comments, lambda: history("plan"))
            if run:
                study["run"] = _GitHubRunId(run["id"])
            status, action = stage(issue, linked, comments, run)
            if (status == "실행 실패" and run and run["conclusion"] == "failure"
                    and analysis_completed(root, run)):
                status, action = "분석 완료 후 검증 보류", "검증 또는 게시 중단 · 원인 미확인. 실행 기록과 기존 결과 PR을 확인하세요."
            if (not plans and run and run["status"] == "completed"
                    and status in ("사전 조사 중", "딥리서치 중", "해설 완료")):
                status, action = "중단", "계획 실행이 끝났습니다. 원 Issue와 실행 기록에서 계획 PR과 중단 사유를 확인한 뒤 필요하면 /retry 하세요."
            active = next((p for p in linked if p["state"] == "open"), None)
            if status in ("계획 검토", "결과 검토"):
                study["reviewPr"] = active["number"]
                if candidates_rows and (status == "계획 검토" or plans):
                    paper_id = review_paper(root, issue, active, candidates_rows)
                    if paper_id:
                        study["reviewPaper"] = paper_id
            results = [p for p in requests.get(n, []) if p["head"]["ref"].startswith("research/result-")
                       and (p["state"] == "open" or p["merged_at"])]
            if results:
                result_pr = max(results, key=lambda p: p["merged_at"] or "")
                review_run = None
                if plans:
                    review_run = latest(r for r in history("run") if r is run or review_retry(result_pr, r))
                    if review_run and review_run is not run:
                        study["reviewRun"] = _GitHubRunId(review_run["id"])
                study["aiReview"] = review_state(root, result_pr, review_run)
            elif (not active and issue["state"] == "open" and run and run["status"] == "completed"
                  and run["conclusion"] == "failure" and status in
                  ("중단", "딥리서치 실패", "권한 부족", "실행 실패", "분석 완료 후 검증 보류")
                  and failure_record(run, comments)[1] not in ("ISSUE", "EXISTING")):
                study["retry"] = True
            study.update(status=status, next=action)
            studies.append(study)
    return studies, pulls


def snapshot(repo):
    root = f"repos/{repo}"
    restricted = check_repository(root, api)
    url = f"https://github.com/{repo}"
    cfg = probing.read(probing.CONFIG)
    demo = synthetic(Path("data/data-source.json"))
    if restricted:
        history = git("log", "--first-parent", "--format=%H", "--", "data/data-source.json").splitlines()
        if not demo or not history or any(git("rev-parse", f"{rev}:data/data-source.json") != DEMO_BLOB for rev in history):
            raise ValueError("합성 전용 이력이 아닙니다. Pages를 끄고 비공개 파일을 사용하세요.")
    history = list(inbox.batches(verified=restricted))
    rows = candidates(history, url)
    studies, pulls = progress(root, repo, require_demo=restricted, candidates_rows=rows)
    for study in studies:
        n = study["number"]
        for p in pulls:
            if p["number"] in study["prs"] and p["merged_at"] and p["head"]["ref"].startswith("research/result-"):
                pr = api(f"{root}/pulls/{p['number']}")
                if approved(pr, repo, n):
                    try:
                        verified_demo = (demo and demo_checkout(root, api)
                                         and git("rev-parse", f"{pr['merge_commit_sha']}:data/data-source.json") == DEMO_BLOB)
                        data = reviewed_result(root, n, pr, demo=verified_demo)
                    except ResultMismatch:
                        if not verified_demo:
                            raise
                        unavailable(study)
                        break
                    if study.get("aiReview") not in ("AI 검토 완료", "AI 검토 일부 미완료"):
                        data["review"] = study.get("aiReview", "AI 미검토")
                    show_result(study, data)
                break
    if demo:
        add_readings(studies, history)
    return {"repo": url, "restricted": restricted, "updated": datetime.now(timezone.utc).isoformat(timespec="minutes"),
            "papers": rows, "studies": studies, "collection": collection(root, pulls, rows),
            "environment": {"자료": "제공 데모" if demo else "비공개 자료 · 외부 게시 금지",
                            "분야": cfg.get("specialty") or cfg.get("preset") or "미확인",
                            "비교 기준": AXES.get(cfg["comparison"]["column"], "승인된 비교 기준"),
                            "수집 주기 (UTC)": _collect_schedule(cfg)}}


def render(model, *, offline=False):
    # 링크의 실행 번호만 검사 사본에서 가린다. 화면에는 원래 숫자를 그대로 쓴다.
    def scan_copy(row, fields):
        return {key: None if key in fields and isinstance(value, _GitHubRunId) else value
                for key, value in row.items()}

    checked = model.copy()
    if "collection" in model:
        checked["collection"] = scan_copy(model["collection"], ("run",))
    if "studies" in model:
        checked["studies"] = [scan_copy(s, ("run", "reviewRun")) for s in model["studies"]]
    clean(checked)
    payload = json.dumps(model, ensure_ascii=False, allow_nan=False).replace("<", "\\u003c")
    root = Path(__file__).parent
    template = (root / "atlas.html").read_text(encoding="utf-8")
    portal = "" if offline else (root / "atlas-portal.js").read_text(encoding="utf-8")
    template = template.replace("__PORTAL__", portal).replace("__CSS__", (root / "atlas.css").read_text(encoding="utf-8"))
    scripts = re.findall(r"<script>(.*?)</script>", template, re.S)
    hashes = " ".join("'sha256-" + base64.b64encode(hashlib.sha256(js.encode()).digest()).decode() + "'"
                      for js in scripts)
    return template.replace("__HASHES__", hashes).replace("__MODEL__", payload)


if __name__ == "__main__":
    if sys.argv[1] == "final":
        number = final_report(os.environ["GITHUB_REPOSITORY"], int(os.environ["PR_NUM"]), Path(sys.argv[2]))
        with open(os.environ["GITHUB_OUTPUT"], "a", encoding="utf-8") as out:
            print(f"number={number or ''}", file=out)
        sys.exit(0)
    folder = Path(sys.argv[1])
    if not check_repository("repos/" + os.environ["GITHUB_REPOSITORY"], api):
        print("Pages 미설정: 연구 현황을 게시하지 않습니다. 최종 결과 파일은 별도 생성됩니다.")
        sys.exit(0)
    model = snapshot(os.environ["GITHUB_REPOSITORY"])
    if not model["restricted"] or not model["papers"]:
        sys.exit(0)
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "index.html").write_text(render(model), encoding="utf-8")
    if "GITHUB_OUTPUT" in os.environ:
        with open(os.environ["GITHUB_OUTPUT"], "a", encoding="utf-8") as out:
            numbers = [s["number"] for s in model["studies"] if "result" in s]
            print(f"restricted=true\nstudies={json.dumps(numbers)}", file=out)
