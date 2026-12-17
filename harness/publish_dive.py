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

from harness.recommend.dive import CitationError, FULL, markdown_dive, unwrap_summaries, validate_sections
from harness.recommend.probing import read, select
from harness.recommend.result_review import plan_url, unique_fields
from harness.recommend.public_text import abstract_only, acquire, source_id


def github(endpoint: str, payload: dict | None = None) -> dict:
    command = ["gh", "api", f"repos/{os.environ['GITHUB_REPOSITORY']}/{endpoint}"]
    data = None
    if payload is not None:
        command.extend(["--method", "PUT" if endpoint.startswith("contents/") else "POST", "--input", "-"])
        data = json.dumps(payload).encode()
    response = subprocess.run(command, input=data, stdout=subprocess.PIPE, check=True)
    return json.loads(response.stdout) if response.stdout else {}


def publish(api: Callable[..., dict], repo: str, default: str, issue: str, number: str, branch: str, items: list[dict],
            *, retry_sha: str = "", allow_retry: bool = False) -> None:
    if not all(re.fullmatch(r"[1-9][0-9]*", n) for n in (issue, number)):
        raise ValueError("이슈와 PR 번호를 확인하세요.")
    if not re.fullmatch(rf"research/result-{issue}-[0-9]+", branch):
        raise ValueError("이슈와 결과 브랜치가 다릅니다.")
    if len(items) != 1 or items[0]["type"] != "publish_dive":
        raise ValueError("딥리서치 문서 하나만 제출해야 합니다.")
    pr = api(f"pulls/{number}")
    head = pr["head"]
    if (pr["state"] != "open" or pr["base"]["ref"] != default or head["repo"]["full_name"] != repo
            or head["ref"] != branch or (retry_sha and retry_sha != head["sha"])
            or pr["user"]["login"] != "github-actions[bot]"
            or not pr["title"].startswith("[연구 결과와 검증]") or not pr["title"].endswith(f"(#{issue})")):
        raise ValueError("자동 생성된 같은 저장소의 연구 결과 PR이 아닙니다.")

    path = f"research/analysis/{issue}/paper-dive.json"
    current = api(f"contents/{path}?ref={head['sha']}")
    original = json.loads(base64.b64decode(current["content"]))
    if current["type"] != "file" or original["issue_number"] != int(issue) or original["generated_by"] != "placeholder":
        raise ValueError("해당 이슈의 딥리서치 자리 표시본이 아닙니다.")
    item = items[0]
    if "source_id" in item:
        base = Path("research/analysis") / issue
        plan = read(base / "plan.json")
        _, paper = select(plan["reference_paper"], plan_url(base, plan))
        if plan["issue_number"] != int(issue) or any(original[k] != paper[k] for k in ("url", "title", "abstract")):
            raise ValueError("승인한 논문과 재요청 대상이 다릅니다.")
        source = abstract_only(original)
        if item["source_id"] != source_id(source["url"]):
            source = acquire(original)
        if item["source_id"] != source_id(source["url"]):
            raise ValueError("요청한 공개 근거를 확인할 수 없습니다.")
        doc = markdown_dive(original, item["document"], source)
    else:
        doc = legacy_document(item, original, api, default, issue, number, branch, head, retry_sha, allow_retry)
    doc["generated_at"] = datetime.now(timezone.utc).isoformat(timespec="seconds")
    save_and_rebuild(api, default, issue, number, branch, path, current, head, doc)


def legacy_document(item, original, api, default, issue, number, branch, head, retry_sha, allow_retry):
    try:
        fields = json.loads(item["document"], object_pairs_hook=unique_fields)
    except json.JSONDecodeError:
        if (allow_retry and not retry_sha and default == "main"
                and api("git/ref/heads/main")["object"]["sha"] == os.environ["GITHUB_SHA"]
                and api(f"git/ref/heads/{branch}")["object"]["sha"] == head["sha"]):
            api("actions/workflows/research-deep-dive.lock.yml/dispatches", {
                "ref": default, "inputs": {"issue_number": issue, "pr_number": number,
                                            "pr_branch": branch, "retry_sha": head["sha"]},
            })
            raise ValueError("딥리서치 JSON 전달 형식 오류입니다. 게시하지 않고 같은 PR에 전체 재생성을 한 번 요청했습니다. 새 실행을 확인하세요.") from None
        raise ValueError("딥리서치 JSON이 불완전합니다. 게시하지 않았습니다. 출처 키와 JSON 형식을 확인하고 딥리서치만 다시 요청하세요.") from None
    if not isinstance(fields, dict) or set(fields) != {"scope", "summary", "overview5", "paper_results",
                                                      "eli5", "diffs", "requirements", "sources", "critique"}:
        raise ValueError("딥리서치 해설과 근거 필드만 제출해야 합니다.")
    doc = dict(original, **unwrap_summaries(fields), generated_by="ai-deep-dive")
    source = acquire(original) if doc["scope"] == FULL else abstract_only(original)
    sources = doc["sources"]
    if not isinstance(sources, list) or len(sources) != 1 or not isinstance(sources[0], dict):
        raise ValueError("선택 논문의 출처 한 건만 제출하세요.")
    item = sources[0]
    if set(item) == {"label", "source_id"} and item["source_id"] == source_id(source["url"]):
        doc["sources"] = [{"label": item["label"], "url": source["url"]}]
    elif set(item) != {"label", "url"} or item["url"] != source["url"]:
        raise ValueError("공개 출처가 일치하지 않습니다. 제공된 근거의 source_id를 확인하세요.")
    try:
        validate_sections(doc, source)
    except CitationError as exc:
        raise ValueError(f"딥리서치 게시 보류: {exc.reason}. {exc}") from None
    return doc


def save_and_rebuild(api, default, issue, number, branch, path, current, head, doc):
    # 작업 폴더나 패치를 전송하지 않고 기존 파일의 blob SHA로 교체만 허용한다.
    content = (json.dumps(doc, ensure_ascii=False, indent=2) + "\n").encode()
    result = api(f"contents/{path}", {
        "branch": branch, "sha": current["sha"], "message": f"[딥리서치] 선택 논문 해설 #{issue}",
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
    output = json.loads(Path(os.environ["GH_AW_AGENT_OUTPUT"]).read_bytes(), object_pairs_hook=unique_fields)
    if output.get("errors"):
        raise ValueError("안전 출력 오류로 해설을 게시하지 않습니다.")
    publish(github, os.environ["GITHUB_REPOSITORY"], event["repository"]["default_branch"],
            inputs["issue_number"], inputs["pr_number"], inputs["pr_branch"], output["items"],
            retry_sha=inputs.get("retry_sha", ""), allow_retry=os.environ["GITHUB_RUN_ATTEMPT"] == "1")
