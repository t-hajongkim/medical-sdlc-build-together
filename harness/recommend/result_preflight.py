"""결과 PR을 열기 전 공개 논문 해설과 독립 AI 검토를 각각 완료한다."""
import hashlib
from concurrent.futures import ThreadPoolExecutor
import json
import os
from pathlib import Path
import subprocess
import sys
import time

from harness.core.bundle import scan_for_identifiers
from harness.recommend import atlas, narrative, paper_only, probing, result_review
from harness.recommend.dive import NOTICE, markdown_dive, unwrap_summaries
from harness.recommend.public_text import title_key
from harness.recommend.run_followup import api


def request(base: Path) -> dict:
    files = result_review.evidence_paths(base)
    data = result_review.local_evidence(base, files)
    binding = [os.environ[k] for k in ("GITHUB_REPOSITORY", "GITHUB_SHA", "GITHUB_RUN_ID", "GITHUB_RUN_ATTEMPT")]
    binding.extend(hashlib.sha256(p.read_bytes()).hexdigest() for p in files)
    data["fingerprint"] = hashlib.sha256(json.dumps([binding, data], sort_keys=True).encode()).hexdigest()
    return data


def inputs(base: Path, temp: Path, root: str) -> None:
    review = request(base)
    _, paper = probing.select(probing.read(base / "plan.json")["reference_paper"], review["paper"]["url"])
    public = {k: paper[k] for k in ("id", "url", "title", "abstract")}
    if scan_for_identifiers(json.dumps(public, ensure_ascii=False)):
        raise ValueError("검토 입력에 식별 정보가 의심됩니다.")
    probing.save(temp / "request.json", review)
    probing.save(temp / "public.json", public | {"source": paper_only.acquire(public)})
    with open(os.environ["GITHUB_ENV"], "a", encoding="utf-8") as out:
        print(f"RESULT_DEMO={str(atlas.demo_checkout(root, api)).lower()}", file=out)


def receive(root: str, workflow: str, temp: Path) -> dict | str:
    paper = workflow == "paper-only.lock.yml"
    key, name = ("plan_run", "paper.json") if paper else ("result_run", "ai-verification.json")
    if os.environ["PAPER_INPUT" if paper else "REVIEW_INPUT"] != "success":
        raise ValueError("입력 업로드 실패")
    response = api(f"{root}/actions/workflows/{workflow}/dispatches", payload={
        "ref": "main", "inputs": {key: os.environ["GITHUB_RUN_ID"], "attempt": os.environ["GITHUB_RUN_ATTEMPT"]}})
    run_id = response["workflow_run_id"]
    if type(run_id) is not int or run_id < 1:
        raise ValueError("실행 번호 누락")
    print(f"{workflow}: {run_id}", flush=True)
    for _ in range(120):
        run = api(f"{root}/actions/runs/{run_id}")
        if (run["path"] != f".github/workflows/{workflow}" or run["head_branch"] != "main"
                or run["head_sha"] != os.environ["GITHUB_SHA"] or run["run_attempt"] != 1):
            raise ValueError("하위 실행 버전 불일치")
        if run["conclusion"] is not None:
            if run["conclusion"] != "success":
                raise ValueError("AI 작업 미완료")
            break
        time.sleep(15)
    else:
        raise TimeoutError("AI 작업 종료 미확인")
    folder = temp / f"response-{run_id}"
    subprocess.run(["gh", "run", "download", str(run_id), "-n", name, "-D", str(folder)], check=True)
    if paper:
        return narrative.receive(folder / name, temp / "public.json", "write_paper")
    return result_review.review_response(folder / name, temp / "request.json")


def apply_paper(base: Path, temp: Path, answer: dict | str) -> None:
    paper = probing.read(temp / "public.json")
    source = paper.pop("source")
    path = base / "paper-dive.json"
    original = probing.read(path)
    if (original["generated_by"] != "placeholder" or original["url"] != paper["url"]
            or title_key(original["title"]) != title_key(paper["title"])
            or original["issue_number"] != int(base.name)):
        raise ValueError("선택 논문 불일치")
    if isinstance(answer, str):
        plan = probing.read(base / "plan.json")
        if (paper["id"] != plan["reference_paper"] or paper["url"] != result_review.plan_url(base, plan)
                or not probing.public_reference(paper["id"], paper["url"])
                or original["abstract"] != paper["abstract"]):
            raise ValueError("선택 논문과 해설 입력이 다릅니다.")
        probing.save(path, markdown_dive(original, answer, source))
        return
    doc = paper_only.validate(paper, unwrap_summaries(answer), int(base.name), source=source)
    fields = ("scope", "overview5", "eli5", "paper_results", "critique", "sources", "generated_by")
    final = original | {key: doc[key] for key in fields}
    final.update(summary=" ".join(doc["overview5"]), diffs=[], requirements=[])
    atlas.validate_sections(final, source)
    probing.save(path, final)


def assemble(base: Path, temp: Path) -> None:
    sha = os.environ["RESULT_SHA"]
    if request(base) != probing.read(temp / "request.json"):
        raise ValueError("검토한 집계가 변경됐습니다.")
    for path in [*result_review.evidence_paths(base), base / "paper-dive.json"]:
        if json.loads(atlas.git("show", f"{sha}:{path.as_posix()}")) != probing.read(path):
            raise ValueError("최종 커밋과 검토한 결과가 다릅니다.")
    path = temp / "pr.md"
    body = path.read_text(encoding="utf-8")
    if probing.read(base / "paper-dive.json")["generated_by"] == "placeholder":
        body = "**논문 해설 미완료** · 임시 소개는 논문 근거가 아닙니다.\n\n" + body
    else:
        body = NOTICE + "\n\n" + body
    answer = temp / "checked-review.json"
    review = "**본 분석 AI 미검토** · 검증된 독립 검토 의견이 없습니다."
    if answer.exists():
        review = result_review.render(request(base), probing.read(answer), sha)
        link = (f"{os.environ['GITHUB_SERVER_URL']}/{os.environ['GITHUB_REPOSITORY']}/actions/runs/"
                f"{os.environ['GITHUB_RUN_ID']}/attempts/{os.environ['GITHUB_RUN_ATTEMPT']}")
        review += f"\n\n[실행 기록]({link})"
        (temp / "review.md").write_text(review, encoding="utf-8")
    path.write_text(body.replace(result_review.NOTICE, review, 1), encoding="utf-8")


def attach(root: str, temp: Path) -> None:
    if not (temp / "review.md").exists():
        return
    number, sha = os.environ["PR_NUM"], os.environ["RESULT_SHA"]
    pr = api(f"{root}/pulls/{number}")
    branch = f"research/result-{os.environ['ISSUE_NUM']}-{os.environ['GITHUB_RUN_ID']}"
    if (pr["state"] != "open" or pr["head"]["sha"] != sha or pr["base"]["ref"] != "main"
            or pr["head"]["ref"] != branch
            or pr["head"]["repo"]["full_name"] != os.environ["GITHUB_REPOSITORY"]
            or pr["user"]["login"] != atlas.BOT):
        print("::warning::PR 상태가 달라 별도 검토 댓글을 남기지 않았습니다.")
        return
    try:
        api(f"{root}/pulls/{number}/reviews", payload={"event": "COMMENT", "commit_id": sha,
            "body": (temp / "review.md").read_text(encoding="utf-8")})
    except (subprocess.CalledProcessError, json.JSONDecodeError):
        if os.environ.get("RESULT_DEMO") != "true":
            raise
        print("::warning::검토 댓글 게시를 확인하지 못했습니다. 결과 PR 본문을 확인하세요.")


def collect(root: str, base: Path, temp: Path) -> None:
    paper = "paper-only.lock.yml"
    with ThreadPoolExecutor(max_workers=2) as pool:
        tasks = {mode: pool.submit(receive, root, mode, temp) for mode in (paper, "result-review.lock.yml")}
        for mode, task in tasks.items():
            try:
                answer = task.result()
                if mode == paper:
                    apply_paper(base, temp, answer)
                else:
                    result_review.render(request(base), answer, os.environ["GITHUB_SHA"])
                    probing.save(temp / "checked-review.json", answer)
            except (ValueError, KeyError, TypeError, FileNotFoundError, TimeoutError, subprocess.CalledProcessError) as error:
                if os.environ.get("RESULT_DEMO") != "true":
                    raise
                print(f"::warning::{mode} 미완료 ({type(error).__name__}). 해당 응답을 사용하지 않습니다.")


def main() -> None:
    mode, = sys.argv[1:]
    root = "repos/" + os.environ["GITHUB_REPOSITORY"]
    base = Path("research/analysis") / os.environ["ISSUE_NUM"]
    temp = Path(os.environ["RUNNER_TEMP"])
    if mode == "inputs":
        inputs(base, temp, root)
    elif mode == "assemble":
        assemble(base, temp)
    elif mode == "attach":
        attach(root, temp)
    elif mode == "collect":
        collect(root, base, temp)
    else:
        raise ValueError("지원하지 않는 결과 준비 단계")


if __name__ == "__main__":
    main()
