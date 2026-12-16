"""AI가 제출한 문서만 기존 결과 PR에 저장한 뒤 보고서를 요청한다."""
import base64
import json
import os
import re
import subprocess
import time
from collections.abc import Callable
from datetime import datetime, timezone
from pathlib import Path

from harness.recommend.dive import FULL, validate_sections
from harness.recommend.public_text import abstract_only, acquire


def github(endpoint: str, payload: dict | None = None) -> dict:
    command = ["gh", "api", f"repos/{os.environ['GITHUB_REPOSITORY']}/{endpoint}"]
    data = None
    if payload is not None:
        command.extend(["--method", "PUT" if endpoint.startswith("contents/") else "POST", "--input", "-"])
        data = json.dumps(payload).encode()
    response = subprocess.run(command, input=data, stdout=subprocess.PIPE, check=True)
    return json.loads(response.stdout) if response.stdout else {}


def publish(api: Callable[..., dict], repo: str, default: str, issue: str, number: str, branch: str, items: list[dict]) -> None:
    if not all(re.fullmatch(r"[1-9][0-9]*", n) for n in (issue, number)):
        raise ValueError("이슈와 PR 번호를 확인하세요.")
    if not re.fullmatch(rf"research/result-{issue}-[0-9]+", branch):
        raise ValueError("이슈와 결과 브랜치가 다릅니다.")
    if len(items) != 1 or items[0]["type"] != "publish_dive":
        raise ValueError("딥리서치 문서 하나만 제출해야 합니다.")
    fields = json.loads(items[0]["document"])
    if not isinstance(fields, dict) or set(fields) != {"scope", "summary", "overview5", "paper_results",
                                                      "eli5", "diffs", "requirements", "sources", "critique"}:
        raise ValueError("딥리서치 해설과 근거 필드만 제출해야 합니다.")

    pr = api(f"pulls/{number}")
    head = pr["head"]
    if (pr["state"] != "open" or pr["base"]["ref"] != default or head["repo"]["full_name"] != repo
            or head["ref"] != branch or pr["user"]["login"] != "github-actions[bot]"
            or not pr["title"].startswith("[연구 결과와 검증]") or not pr["title"].endswith(f"(#{issue})")):
        raise ValueError("자동 생성된 같은 저장소의 연구 결과 PR이 아닙니다.")

    path = f"research/analysis/{issue}/paper-dive.json"
    current = api(f"contents/{path}?ref={head['sha']}")
    original = json.loads(base64.b64decode(current["content"]))
    if current["type"] != "file" or original["issue_number"] != int(issue) or original["generated_by"] != "placeholder":
        raise ValueError("해당 이슈의 딥리서치 자리 표시본이 아닙니다.")
    doc = dict(original, **fields, generated_by="ai-deep-dive",
               generated_at=datetime.now(timezone.utc).isoformat(timespec="seconds"))
    source = acquire(original) if doc["scope"] == FULL else abstract_only(original)
    validate_sections(doc, source)

    # 작업 폴더나 패치를 전송하지 않고 기존 파일의 blob SHA로 교체만 허용한다.
    content = (json.dumps(doc, ensure_ascii=False, indent=2) + "\n").encode()
    result = api(f"contents/{path}", {
        "branch": branch, "sha": current["sha"], "message": f"[딥리서치] 선택 논문 [0]~[6] #{issue}",
        "content": base64.b64encode(content).decode(),
    })
    sha = result["commit"]["sha"]
    commit = api(f"commits/{sha}")
    if ([p["sha"] for p in commit["parents"]] != [head["sha"]]
            or [(f["filename"], f["status"]) for f in commit["files"]] != [(path, "modified")]):
        raise RuntimeError("결과 PR에서 딥리서치 한 파일 변경을 확인하지 못해 보고서 생성을 중단합니다.")
    # PR 조회가 브랜치보다 늦게 갱신될 때만 기다린다. 쓰기는 재시도하지 않는다.
    for delay in (1, 2, 4, 8, 0):
        latest = api(f"pulls/{number}")
        if latest["state"] != "open" or latest["head"]["ref"] != branch:
            raise RuntimeError("결과 PR이 닫혔거나 대상 브랜치가 변경됐습니다.")
        if latest["head"]["sha"] == sha:
            break
        if latest["head"]["sha"] != head["sha"] or not delay:
            raise RuntimeError("PR의 최신 커밋이 저장한 딥리서치와 다릅니다.")
        time.sleep(delay)
    if api(f"git/ref/heads/{branch}")["object"]["sha"] != sha:
        raise RuntimeError("보고서 요청 전에 결과 브랜치가 변경됐습니다.")
    api("actions/workflows/research-report.yml/dispatches", {
        "ref": default, "inputs": {"issue_number": issue, "pr_number": number, "branch": branch},
    })


if __name__ == "__main__":
    if os.getenv("GH_AW_SAFE_OUTPUTS_STAGED") == "true":
        raise RuntimeError("미리보기에서는 결과를 게시할 수 없습니다.")
    event = json.loads(Path(os.environ["GITHUB_EVENT_PATH"]).read_bytes())
    inputs = event["inputs"]
    output = json.loads(Path(os.environ["GH_AW_AGENT_OUTPUT"]).read_bytes())
    publish(github, os.environ["GITHUB_REPOSITORY"], event["repository"]["default_branch"],
            inputs["issue_number"], inputs["pr_number"], inputs["pr_branch"], output["items"])
