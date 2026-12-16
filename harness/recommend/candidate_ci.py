"""후보 PR의 최신 커밋에서 실행한 CI가 성공한 경우에만 병합을 허용한다."""
import json
import os
import subprocess
import sys
import time


def api(endpoint: str, *args: str) -> dict:
    path = f"repos/{os.environ['GITHUB_REPOSITORY']}/{endpoint}"
    return json.loads(subprocess.check_output(
        ["gh", "api", path, "-H", "X-GitHub-Api-Version: 2026-03-10", *args], timeout=30))


def check_head(number: str, branch: str, sha: str) -> None:
    pr = api(f"pulls/{number}")
    if (pr["state"] != "open" or pr["base"]["ref"] != "main"
            or pr["head"]["ref"] != branch or pr["head"]["sha"] != sha):
        raise RuntimeError("후보 PR 상태 또는 커밋 변경")


def passed(run: dict, event: str, branch: str, sha: str) -> bool:
    if (run["path"] != ".github/workflows/ci.yml" or run["event"] != event
            or run["head_branch"] != branch or run["head_sha"] != sha):
        raise RuntimeError("대상 CI 또는 커밋 불일치")
    if run["status"] != "completed" and run["conclusion"] is None:
        return False
    if run["status"] != "completed" or run["conclusion"] != "success":
        raise RuntimeError(f"{event} CI {run['id']}: {run['conclusion']}")
    jobs = api(f"actions/runs/{run['id']}/jobs")["jobs"]
    if not any(j["name"] == "test" and j["status"] == "completed" and j["conclusion"] == "success"
               for j in jobs):
        raise RuntimeError(f"{event} CI {run['id']}: test 작업 성공 미확인")
    return True


def check(number: str, branch: str, sha: str) -> None:
    check_head(number, branch, sha)
    # 기본 토큰으로 만든 PR은 pull_request 이벤트가 발생하지 않을 수도 있다.
    dispatch = api("actions/workflows/ci.yml/dispatches", "-X", "POST", "-f", f"ref={branch}")
    run_id = dispatch.get("workflow_run_id")
    if not isinstance(run_id, int) or run_id <= 0:
        raise RuntimeError("후보 CI 실행 번호 누락")
    print(f"후보 CI: {run_id} ({sha})", flush=True)
    seen = set()
    ready = False
    for _ in range(60):
        check_head(number, branch, sha)
        run = api(f"actions/runs/{run_id}")
        if run["id"] != run_id:
            raise RuntimeError("후보 CI 실행 번호 불일치")
        if passed(run, "workflow_dispatch", branch, sha):
            result = api(f"actions/workflows/ci.yml/runs?event=pull_request&head_sha={sha}&per_page=100")
            runs = result["workflow_runs"]
            ids = {r["id"] for r in runs}
            if len(ids) != result["total_count"] or not seen.issubset(ids):
                raise RuntimeError("PR 검사 목록 누락")
            # 늦게 등록된 PR 검사도 병합 직전에 다시 확인한다.
            success = all(passed(r, "pull_request", branch, sha) for r in runs)
            if ready and success and ids == seen:
                check_head(number, branch, sha)
                return
            seen, ready = ids, success
        else:
            ready = False
        time.sleep(15)
    raise RuntimeError("후보 CI 확인 시간 초과")


if __name__ == "__main__":
    check(*sys.argv[1:])
