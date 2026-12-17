"""후보 PR의 최신 커밋에서 실행한 CI가 성공한 경우에만 병합을 허용한다."""
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import time

from harness.recommend.run_followup import api_version


class AlreadyMerged(Exception):
    """사람이 같은 후보를 반영했으므로 main push에서 후속 처리를 맡는다."""


def api(endpoint: str, *args: str) -> dict | list:
    path = f"repos/{os.environ['GITHUB_REPOSITORY']}/{endpoint}"
    return json.loads(subprocess.check_output(
        ["gh", "api", path, "-H", api_version(endpoint), *args], timeout=30))


def check_head(number: str, branch: str, sha: str, *, after_merge: bool = False) -> dict:
    pr = api(f"pulls/{number}")
    repo = os.environ["GITHUB_REPOSITORY"]
    if (pr["base"]["ref"] != "main"
            or pr["draft"] or pr["user"]["login"] != "github-actions[bot]"
            or pr["head"]["repo"]["full_name"] != repo
            or pr["head"]["ref"] != branch or pr["head"]["sha"] != sha):
        raise RuntimeError("후보 PR 상태 또는 커밋 변경")
    if pr["state"] == "open":
        return pr
    merge = pr.get("merge_commit_sha")
    if (pr["state"] != "closed" or pr.get("merged") is not True or not pr.get("merged_at")
            or pr.get("number") != int(number) or pr["base"]["repo"]["full_name"] != repo
            or not re.fullmatch("[a-f0-9]{40}", merge or "")):
        raise RuntimeError("후보 PR 병합 미확인")
    comparison = api(f"compare/{merge}...main")
    if comparison["status"] not in {"ahead", "identical"} or comparison["merge_base_commit"]["sha"] != merge:
        raise RuntimeError("main에 반영된 후보 커밋 미확인")
    actor = pr.get("merged_by") or {}
    if actor.get("type") == "User":
        raise AlreadyMerged
    if after_merge and actor.get("login") == "github-actions[bot]":
        return pr
    raise RuntimeError("후보 PR 병합 주체 미확인")


def validate_run(run: dict, event: str, branch: str, sha: str) -> None:
    if (run["path"] != ".github/workflows/ci.yml" or run["event"] != event
            or run["head_branch"] != branch or run["head_sha"] != sha):
        raise RuntimeError("대상 CI 또는 커밋 불일치")


def passed(run: dict, event: str, branch: str, sha: str) -> bool:
    validate_run(run, event, branch, sha)
    if run["status"] != "completed" and run["conclusion"] is None:
        return False
    if run["status"] != "completed" or run["conclusion"] != "success":
        raise RuntimeError(f"{event} CI {run['id']}: {run['conclusion']}")
    jobs = api(f"actions/runs/{run['id']}/jobs")["jobs"]
    if (len(jobs) != 1 or jobs[0]["name"] != "test" or jobs[0]["status"] != "completed"
            or jobs[0]["conclusion"] != "success"):
        raise RuntimeError(f"{event} CI {run['id']}: test 작업 성공 미확인")
    return True


def lookup(event: str, sha: str) -> dict | None:
    result = api(f"actions/workflows/ci.yml/runs?event={event}&head_sha={sha}&per_page=100")
    runs = result["workflow_runs"]
    if len(runs) != result["total_count"] or len(runs) > 1:
        raise RuntimeError(f"{event} 검사 목록 누락 또는 중복")
    return runs[0] if runs else None


def check(number: str, branch: str, sha: str) -> tuple[int, int] | None:
    check_head(number, branch, sha)
    # 기본 토큰으로 만든 PR은 pull_request 이벤트가 발생하지 않을 수도 있다.
    try:
        dispatch = api("actions/workflows/ci.yml/dispatches", "-X", "POST", "-f", f"ref={branch}")
    except subprocess.CalledProcessError:
        check_head(number, branch, sha)
        raise
    run_id = dispatch.get("workflow_run_id")
    if not isinstance(run_id, int) or run_id <= 0:
        raise RuntimeError("후보 CI 실행 번호 누락")
    print(f"후보 CI: {run_id} ({sha})", flush=True)
    seen = None
    ready = False
    for _ in range(60):
        check_head(number, branch, sha)
        run = api(f"actions/runs/{run_id}")
        if run["id"] != run_id:
            raise RuntimeError("후보 CI 실행 번호 불일치")
        if passed(run, "workflow_dispatch", branch, sha):
            latest = lookup("workflow_dispatch", sha)
            if not latest or latest["id"] != run_id or latest["conclusion"] != "success":
                raise RuntimeError("직접 요청한 최신 CI 성공 미확인")
            pull = lookup("pull_request", sha)
            current = pull["id"] if pull else None
            if seen is not None and current != seen:
                raise RuntimeError("PR 검사 목록 누락")
            if pull and (pull["conclusion"] == "action_required" or pull["status"] == "action_required"):
                validate_run(pull, "pull_request", branch, sha)
                check_head(number, branch, sha)
                return run_id, pull["id"]
            # 늦게 등록된 PR 검사도 병합 직전에 다시 확인한다.
            success = not pull or passed(pull, "pull_request", branch, sha)
            if ready and success and current == seen:
                check_head(number, branch, sha)
                return
            seen, ready = current, success
        else:
            ready = False
        time.sleep(15)
    raise RuntimeError("후보 CI 확인 시간 초과")


def collection_run(collection: str, attempt: str) -> dict:
    # 승인 직후 CI가 먼저 끝나더라도 수집 실행의 대기 기록이 확정될 때까지 기다린다.
    for _ in range(70):
        source = api(f"actions/runs/{collection}")
        if (source["path"] != ".github/workflows/research-collect.yml" or source["head_branch"] != "main"
                or source["event"] not in {"push", "schedule", "workflow_dispatch"}
                or source["head_repository"]["full_name"] != os.environ["GITHUB_REPOSITORY"]
                or source["run_attempt"] != int(attempt)):
            raise RuntimeError("수집 실행 출처 또는 시도 번호 불일치")
        if source["status"] == "completed":
            if source["conclusion"] != "success":
                raise RuntimeError("수집 성공 미확인")
            return source
        time.sleep(15)
    raise RuntimeError("수집 완료 확인 시간 초과")


def resume(event: dict) -> tuple[int, str] | None:
    try:
        return resume_target(event)
    except AlreadyMerged:
        return None


def resume_target(event: dict) -> tuple[int, str] | None:
    branch, sha = event["head_branch"], event["head_sha"]
    match = re.fullmatch(r"research/candidates-([1-9][0-9]*)-([1-9][0-9]*)", branch)
    repo = os.environ["GITHUB_REPOSITORY"]
    validate_run(event, "pull_request", branch, sha)
    if (not match or not re.fullmatch("[a-f0-9]{40}", sha)
            or event["status"] != "completed" or event["conclusion"] != "success"
            or event["head_repository"]["full_name"] != repo):
        raise RuntimeError("후보 CI 출처 또는 성공 여부 불일치")
    collection, attempt = match.groups()
    source = collection_run(collection, attempt)
    # 수집 실행에 귀속된 이름만 읽고 아티팩트나 후보 코드를 내려받지 않는다.
    listing = api(f"actions/runs/{collection}/artifacts?per_page=100")
    artifacts = listing["artifacts"]
    receipts = [a for a in artifacts if a["name"].startswith(f"candidate-{attempt}-")]
    if len(artifacts) != listing["total_count"] or len(receipts) > 1:
        raise RuntimeError("승인 대기 기록 누락 또는 중복")
    if not receipts:
        return None
    record = re.fullmatch(rf"candidate-{attempt}-([1-9][0-9]*)-{sha}-([1-9][0-9]*)-{event['id']}",
                          receipts[0]["name"])
    if not record or receipts[0]["expired"]:
        raise RuntimeError("승인 대기 기록 만료 또는 불일치")
    number, dispatch = record.groups()
    base = source["head_sha"]
    for i in range(2):
        if i:
            time.sleep(15)
        if i and collection_run(collection, attempt)["head_sha"] != base:
            raise RuntimeError("수집 실행 변경")
        pr = check_head(number, branch, sha)
        if pr["base"]["sha"] != base or pr["commits"] != 1:
            raise RuntimeError("수집 기준 또는 후보 커밋 변경")
        files = api(f"pulls/{number}/files")
        paths = {f["filename"] for f in files}
        roots = [p.rsplit("/", 1)[0] for p in paths if re.fullmatch(
            r"research/recommended/[0-9]{4}-[0-9]{2}-[0-9]{2}/candidates.json", p)]
        if (len(roots) != 1 or len(paths) != pr["changed_files"]
                or any(f["status"] not in {"added", "modified"} for f in files)
                or paths - {f"{roots[0]}/candidates.json", f"{roots[0]}/cloud/{collection}-{attempt}/request.json"}):
            raise RuntimeError("후보 외 변경 포함")
        for kind, expected in (("workflow_dispatch", int(dispatch)), ("pull_request", event["id"])):
            run = lookup(kind, sha)
            if (not run or run["id"] != expected or run["head_repository"]["full_name"] != repo
                    or (kind == "pull_request" and run["run_attempt"] != event["run_attempt"])
                    or not passed(run, kind, branch, sha)):
                raise RuntimeError(f"{kind} 최신 검사 성공 미확인")
    if check_head(number, branch, sha)["base"]["sha"] != base:
        raise RuntimeError("수집 기준 변경")
    return int(number), base if source["event"] == "push" else ""


if __name__ == "__main__":
    if sys.argv[1:] == ["resume"]:
        event = json.loads(Path(os.environ["GITHUB_EVENT_PATH"]).read_text(encoding="utf-8"))["workflow_run"]
        target = resume(event)
        if target:
            with Path(os.environ["GITHUB_OUTPUT"]).open("a", encoding="utf-8") as output:
                print(f"number={target[0]}\nbuild_sha={target[1]}", file=output)
    elif sys.argv[1] == "status":
        try:
            pr = check_head(*sys.argv[2:], after_merge=True)
            print("open" if pr["state"] == "open" else "automatic")
        except AlreadyMerged:
            print("manual")
    else:
        try:
            waiting = check(*sys.argv[1:])
        except AlreadyMerged:
            Path(os.environ["RUNNER_TEMP"], "already-merged").write_text(sys.argv[3], encoding="ascii")
        else:
            if waiting:
                Path(os.environ["RUNNER_TEMP"], "approval").write_text(f"{waiting[0]}-{waiting[1]}", encoding="ascii")
