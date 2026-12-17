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
from harness.recommend import inbox, probing, result_review
from harness.recommend.dive import sections, validate_sections
from harness.recommend.papers import SPECIALTY_PRESETS, is_correction, _keys
from harness.recommend.review import AXES
from harness.recommend.run_followup import api, pages, check_repository, is_public_demo, DEMO_BLOB

BOT = "github-actions[bot]"
DEMO = Path(__file__).parents[2] / "data/demo/data-source.json"


def synthetic(path: Path) -> bool:
    return path.is_file() and probing.read(path) == probing.read(DEMO)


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
    info = {"run": run["id"], "message": "수집 진행 중 · 실행이 끝날 때까지 기다리세요."}
    if not run["conclusion"]:
        return info
    # progress가 조회한 동일 저장소 main PR과 실제 표시되는 후보를 실행 회차까지 대조한다.
    branch = f"research/candidates-{run['id']}-{run.get('run_attempt')}"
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


def stage(issue, prs, comments):
    for pr in prs:
        if pr["state"] == "open":
            if pr["head"]["ref"].startswith("research/result-"):
                return "결과 검토", "승인 대기 · 결과 PR의 해설, 집계와 AI 검토 여부를 확인하세요."
            if pr["head"]["ref"].startswith("research/plan-"):
                return "계획 검토", "승인 대기 · 계획 PR의 근거와 범위를 확인하고 동의할 때만 반영하세요."
            return "범위 변경 검토", "변경 부분을 검토하세요. 계획 승인은 별도입니다."
    if issue["state"] == "closed":
        return "종료", "반영 기록을 원 Issue에서 확인하세요."
    if any(p["merged_at"] and p["head"]["ref"].startswith("research/plan-") for p in prs):
        for comment in reversed(comments):
            if comment["user"]["login"] != BOT:
                continue
            if comment["body"].startswith("### 연구 실행에 실패했습니다"):
                return "실행 실패", "원 Issue에서 원인을 해결하고 /retry 로 다시 실행하세요."
            if "연구 실행을 재시도합니다" in comment["body"]:
                return "실행 재시도", "원 Issue에서 실행 기록을 확인하세요."
        return "계획 반영", "원 Issue에서 본 분석의 실행 기록과 결과 PR을 확인하세요."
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
        if text.startswith("공개 논문 딥리서치 완료"):
            return "해설 완료", "원 Issue에서 논문 해설과 계획 PR을 확인하세요."
        if text.startswith("사전 조사 통과"):
            return "논문 해설 중", "공개 논문 근거 검증을 기다리세요."
        if text.startswith("<!-- research-plan-start:"):
            return "사전 조사 중", "승인 범위 확인을 기다리세요."
    return "요청 접수", "원 Issue에서 실행 기록을 확인하세요."


def git(*args):
    return subprocess.check_output(["git", *args], encoding="utf-8").strip()


def result(number, pr, comments):
    sha = pr["merge_commit_sha"]
    base = f"research/analysis/{number}"
    names = ("plan", "probing", "analysis", "execution-result", "verification", "paper-dive")
    paths = [f"{base}/{name}.json" for name in names]
    if git("log", "--first-parent", "-1", "--format=%H", "--", paths[2]) != sha:
        raise ValueError("현재 집계와 사람이 반영한 결과가 다릅니다.")
    subprocess.run(["git", "diff", "--quiet", sha, "HEAD", "--", *paths], check=True)
    docs = [json.loads(git("show", f"{sha}:{path}")) for path in paths]
    plan, probe, analysis, execution, checks, dive = docs
    for name, doc in zip(names, docs):
        if name != "probing":
            probing.check(doc, name)
            if doc.get("issue_number", number) != number:
                raise ValueError("결과 Issue 불일치")
    if (not checks["passed"] or not all(c["passed"] for c in checks["checks"])
            or checks["target_file"] != paths[2] or dive["generated_by"] != "ai-deep-dive"
            or dive["url"] != probe["answer"]["url"] or validate_dive(dive)):
        raise ValueError("반영된 코드 검사 또는 논문 근거를 확인하세요.")
    if "overview5" in dive or "paper_results" in dive or "critique" in dive:
        validate_sections(dive)
    _, paper = probing.select(plan["reference_paper"], dive["url"])
    data = result_review.evidence(plan, paper, analysis, execution)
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
                  "sections": sections(dive), "critique": dive.get("critique"),
                  "model": data["model"], "runtime": plan["planned_model"]["runtime"],
                  "column": AXES[data["column"]], "unit": plan["record_unit"], "conditions": data["conditions"],
                  "counts": [row | {"label": labels[int(row["group"][1:]) - 1]} for row in data["counts"]],
                  "diffs": [d["text"] for d in dive.get("diffs", [])], "requirements": dive.get("requirements", []),
                  "limits": plan["limitations"] + plan["cannot_conclude"], "review": review,
                  "query": analysis["query_results"][0]["query_name"], "date": pr["merged_at"][:10]})


def reviewed_result(root, number, pr):
    endpoint = f"{root}/pulls/{pr['number']}/reviews?per_page=100"
    comments = f"{root}/issues/{pr['number']}/comments?per_page=100"
    history = [c for path in (endpoint, comments) for group in pages(path) for c in group]
    history.sort(key=lambda c: c.get("submitted_at") or c.get("created_at", ""))
    return result(number, pr, history)


def final_report(repo, pr_number, folder):
    root = f"repos/{repo}"
    public = is_public_demo(root, api(root), api)
    pr = api(f"{root}/pulls/{pr_number}")
    match = re.fullmatch(r"research/result-([1-9]\d*)-\d+", pr["head"]["ref"])
    if not match or pr["number"] != pr_number or not approved(pr, repo, int(match[1])):
        raise ValueError("사람이 반영한 결과 PR을 확인하세요.")
    if public and git("rev-parse", f"{pr['merge_commit_sha']}:data/data-source.json") != DEMO_BLOB:
        raise ValueError("결과 반영 시점의 제공 데모를 확인하세요.")
    number = int(match[1])
    data = reviewed_result(root, number, pr)
    folder.mkdir(parents=True, exist_ok=False)
    (folder / "index.html").write_text(render_final(number, data), encoding="utf-8")
    return number


def render_final(number, data):
    return render({"studies": [{"number": number, "result": data}]}, offline=True)


def progress(root, repo):
    studies = []
    pulls = [p for page in pages(f"{root}/pulls?state=all&base=main&per_page=100") for p in page
             if (p["head"].get("repo") or {}).get("full_name") == repo]
    for page in pages(f"{root}/issues?state=all&per_page=100"):
        for issue in page:
            if "pull_request" in issue or not (issue["title"].startswith("[논문 분석 요청]") or
                    any(label["name"] == "paper-analysis" for label in issue["labels"])):
                continue
            n = issue["number"]
            linked = [p for p in pulls if p["title"].startswith(f"[Build #{n}:") or
                      (p["user"]["login"] == BOT and re.fullmatch(rf"research/(plan|result)-{n}-[\d-]+", p["head"]["ref"]))]
            comments = [c for group in pages(f"{root}/issues/{n}/comments?per_page=100") for c in group]
            status, action = stage(issue, linked, comments)
            studies.append({"number": n, "status": status, "next": action, "prs": [p["number"] for p in linked]})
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
    studies, pulls = progress(root, repo)
    for study in studies:
        n = study["number"]
        for p in pulls:
            if p["number"] in study["prs"] and p["merged_at"] and p["head"]["ref"].startswith("research/result-"):
                pr = api(f"{root}/pulls/{p['number']}")
                if approved(pr, repo, n):
                    study.update(status="반영 완료", next="승인된 결과와 해석 한계를 확인하세요.",
                                 result=reviewed_result(root, n, pr))
                break
    rows = candidates(inbox.batches(), url)
    return {"repo": url, "restricted": restricted, "updated": datetime.now(timezone.utc).isoformat(timespec="minutes"),
            "papers": rows, "studies": studies, "collection": collection(root, pulls, rows),
            "environment": {"자료": "제공 데모" if demo else "비공개 자료 · 외부 게시 금지",
                            "분야": cfg.get("specialty") or cfg.get("preset") or "미확인",
                            "비교 기준": AXES.get(cfg["comparison"]["column"], "승인된 비교 기준"),
                            "수집 주기 (UTC)": _collect_schedule(cfg)}}


def render(model, *, offline=False):
    payload = json.dumps(clean(model), ensure_ascii=False, allow_nan=False).replace("<", "\\u003c")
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
            print(f"number={number}", file=out)
        sys.exit(0)
    folder = Path(sys.argv[1])
    if not check_repository("repos/" + os.environ["GITHUB_REPOSITORY"], api):
        print("Pages 미설정: 연구 현황을 게시하지 않습니다. 최종 결과 파일은 별도 생성됩니다.")
        sys.exit(0)
    model = snapshot(os.environ["GITHUB_REPOSITORY"])
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "index.html").write_text(render(model), encoding="utf-8")
    if "GITHUB_OUTPUT" in os.environ:
        with open(os.environ["GITHUB_OUTPUT"], "a", encoding="utf-8") as out:
            print(f"restricted={str(model['restricted']).lower()}", file=out)
