"""main에 병합된 후보 묶음으로 저장소의 논문 추천함을 복원한다."""
import json
import os
import re
import subprocess
from pathlib import Path

from harness.recommend.papers import is_correction
from harness.recommend.pr_report import _plain, render
from harness.recommend.review import current_scope
from harness.recommend.run_followup import api_version

TITLE = "논문 추천함"
MARKER = "<!-- medical-sdlc:recommendation-inbox -->"


def listing(path: str, query: str = "") -> list[dict]:
    endpoint = f"repos/{os.environ['GITHUB_REPOSITORY']}/{path}?per_page=100{query}"
    fields = ('{merge_commit_sha,number,merged_at,head:{ref:.head.ref}}' if path == "pulls"
              else 'select(.pull_request == null) | {number,title,state,body}')
    output = subprocess.check_output(["gh", "api", "--paginate", "-H", api_version(endpoint), endpoint, "--jq",
                                      '.[] | select(.user.login == "github-actions[bot]") | ' + fields + ' | @json'])
    return [json.loads(line) for line in output.splitlines()]


def write(method: str, path: str, **fields) -> dict:
    endpoint = f"repos/{os.environ['GITHUB_REPOSITORY']}/{path}"
    return json.loads(subprocess.check_output(
        ["gh", "api", "-X", method, endpoint, "--input", "-"], input=json.dumps(fields).encode()))


def pin(number: int) -> bool:
    args = [str(number), "--repo", os.environ["GITHUB_REPOSITORY"]]
    try:
        status = subprocess.check_output(["gh", "issue", "view", *args, "--json", "isPinned"])
        if not json.loads(status)["isPinned"]:
            subprocess.run(["gh", "issue", "pin", *args], check=True)
    except subprocess.CalledProcessError:
        return False
    return True


def merged_pulls() -> dict[str, int]:
    return {pr["merge_commit_sha"]: pr["number"] for pr in listing("pulls", "&state=closed&base=main")
            if pr["merged_at"] and re.fullmatch(r"research/candidates-\d+-\d+", pr["head"]["ref"] or "")}


def batches(*, verified=False):
    # 닫힌 PR의 수정 가능한 본문 대신 main에 실제로 들어온 커밋의 마지막 묶음만 읽는다.
    pulls = merged_pulls()
    history = subprocess.check_output([
        "git", "log", "--first-parent", "--reverse", "--format=%H", "--name-only", "HEAD", "--",
        ":(glob)research/recommended/*/candidates.json"], encoding="utf-8")
    pr = None
    for line in history.splitlines():
        if re.fullmatch(r"[0-9a-f]{40}", line):
            sha = line
            pr = pulls.get(sha)
        elif pr and re.fullmatch(r"research/recommended/\d{4}-\d{2}-\d{2}/candidates\.json", line):
            if verified:
                from harness.recommend.run_followup import api
                root = f"repos/{os.environ['GITHUB_REPOSITORY']}/pulls/{pr}"
                first, = api(root + "/commits?per_page=1")
                files = api(root + "/files")
                original = subprocess.check_output(["git", "rev-parse", f"{sha}:{line}"], text=True).strip()
                if ((first.get("author") or {}).get("login") != "github-actions[bot]"
                        or not any(f["filename"] == line and f["sha"] == original for f in files)
                        or api(root)["head"]["sha"] != first["sha"]):
                    raise ValueError("자동 수집한 후보 원본과 반영된 목록이 다릅니다.")
            snapshot = json.loads(subprocess.check_output(["git", "show", f"{sha}:{line}"]))
            if not snapshot.get("batches"):
                continue
            batch = snapshot["batches"][-1]
            items = {item["id"]: item for item in snapshot["candidates"]}
            candidates = [items[cid] for cid in batch["ids"] if not is_correction(items[cid])]
            if candidates:
                yield pr, Path(line).parent.name, {**batch, "candidates": candidates}


def sync(site: str = "", *, failed: bool = False) -> None:
    history = list(batches())
    if not history:
        print("main에 반영된 추천 묶음이 없습니다.")
        return
    repo = f"{os.environ['GITHUB_SERVER_URL']}/{os.environ['GITHUB_REPOSITORY']}"
    matches = [i for i in listing("issues", "&state=all") if (i.get("body") or "").startswith(MARKER)]
    if len(matches) > 1:
        raise RuntimeError("자동 추천함이 여러 개입니다. 기존 Issue를 확인하세요.")
    issue = matches[0] if matches else None
    # 이전 날짜의 보류 PR을 나중에 병합해도 최신 추천을 덮어쓰지 않는다.
    pr, day, latest = max(history, key=lambda row: (row[1], row[2]["generated_at"], row[0]))
    key = ",".join(str(n) for n, _, _ in history)
    published = f"<!-- atlas:{key} -->"
    if not failed and not site and issue and published in issue["body"]:
        if issue["state"] != "open":
            write("PATCH", f"issues/{issue['number']}", state="open")
        return
    header = (f"{MARKER}\n**{day} 추천** · [반영된 후보 PR]({repo}/pull/{pr})\n\n"
              "논문을 골라 별도 요청을 제출하세요. 임상 질문을 비워도 사전 조사를 요청할 수 있습니다. "
              "지난 추천은 아래 날짜별 댓글에서 확인하세요.\n\n")
    if site:
        from harness.recommend.atlas import candidates
        rows = candidates(history, repo)
        today = [r for r in rows if r["date"] == day]
        available = sum(bool(r["request"]) for r in today)
        header = (f"{MARKER}\n{published}\n**{day} 게시 완료** · {len(today)}편 "
                  f"(요청 가능 {available}편, 참고 {len(today) - available}편)\n\n"
                  f"[Research Atlas에서 논문 탐색]({site}#papers) · [후보 PR]({repo}/pull/{pr}) · "
                  f"[게시 기록]({repo}/actions/workflows/research-atlas.yml)\n\n")
        report = "논문을 선택하고 GitHub Issue에서 요청을 확인한 뒤 제출하세요. 상담과 승인은 Issue와 PR에서 진행합니다."
    else:
        _, latest["approved_question"] = current_scope([])
        report = render(latest, repo)
        if failed:
            header += f"[웹 게시 미완료]({repo}/actions/workflows/research-atlas.yml) · 아래에서 바로 요청할 수 있습니다.\n\n"
    body = header + report
    if issue is None:
        issue = write("POST", "issues", title=TITLE, body=body)
    number = issue["number"]
    path = f"issues/{number}"
    if issue["state"] != "open":
        write("PATCH", path, state="open")
    if not pin(number):
        notice = "상단 고정을 확인하지 못했습니다. 관리자는 고정 권한과 개수 한도를 확인하세요."
        print(f"::warning::{notice}")
        body = header + notice + "\n\n" + report
    if issue["body"] != body or issue["title"] != TITLE:
        write("PATCH", path, title=TITLE, body=body)
    comments = f"{path}/comments"
    recorded = {(c.get("body") or "").partition("\n")[0].strip() for c in listing(comments)}
    for pr, day, doc in history:
        marker = f"<!-- medical-sdlc:recommendation-pr:{pr} -->"
        if marker not in recorded:
            titles = "\n".join(f"- {_plain(i['title'][:240])}" for i in doc["candidates"])
            write("POST", comments, body=f"{marker}\n**{day}** · [추천 목록과 검토 내용]({repo}/pull/{pr})\n\n{titles}")
            recorded.add(marker)
    print(f"논문 추천함: {repo}/{path}")


if __name__ == "__main__":
    sync()
