import argparse
import json
import os
from datetime import datetime, timedelta, timezone
from pathlib import Path

from harness.recommend import papers, review
from harness.recommend.pr_report import render


def prepare(limit: int, folder: Path) -> None:
    config = json.loads(Path("research/config.json").read_text(encoding="utf-8"))
    root = Path("research/recommended")
    doc = papers.collect(config, papers.history(root), limit)
    items = doc["candidates"]
    if items:
        profile = Path("research/analysis/_profile/data-profile.json")
        summary = json.loads(profile.read_text(encoding="utf-8")) if profile.exists() else {}
        if not summary:
            doc["warnings"].append("요약표가 없어 변수 적합성 확인이 제한됩니다.")
        data = review.recommendation_context(config, summary, items)
        doc["fixed_model"] = data["fixed_model"]
        doc["profile_source"] = profile.as_posix() if summary else None
        (folder / "request.json").write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        (folder / "batch.json").write_text(json.dumps(doc), encoding="utf-8")
    with Path(os.environ["GITHUB_ENV"]).open("a", encoding="utf-8") as env:
        print(f"COUNT={len(items)}", file=env)
        if not items:
            print("STATUS=신규 후보 없음", file=env)


def finish(folder: Path, pr_body: Path) -> None:
    doc = json.loads((folder / "batch.json").read_text(encoding="utf-8"))
    items = doc["candidates"]
    data, question = review.current_scope(items)
    if data != json.loads((folder / "request.json").read_text(encoding="utf-8")):
        raise ValueError("검토 중 승인 범위가 변경되었습니다.")
    day = datetime.fromisoformat(doc["generated_at"]).astimezone(timezone(timedelta(hours=9))).date()
    root = Path("research/recommended") / day.isoformat()
    failure = os.environ.get("AI_FAILURE", "upload")
    if failure == "downloaded":
        try:
            answers = json.loads((folder / "review-output/reviews.json").read_text(encoding="utf-8"))
            verified = review.validate_recommendations(items, answers, data, question)
        except OSError:
            failure = "missing"
        except (ValueError, TypeError, RecursionError):
            failure = "invalid"
        else:
            for item in items:
                item.update(review=verified[item["id"]], review_status=review.AUTOMATIC)
            failure = ""
    status = f"신규 {len(items)}편 · "
    if failure:
        reason = f"{review.PENDING} ({review.FAILURES[failure]})"
        for item in items:
            item["review_status"] = reason
        batch = f"{os.environ['GITHUB_RUN_ID']}-{os.environ['GITHUB_RUN_ATTEMPT']}"
        request = root / "cloud" / batch / "request.json"
        request.parent.mkdir(parents=True, exist_ok=True)
        request.write_bytes((folder / "request.json").read_bytes())
        doc["review_request"] = request.as_posix()
        status += reason + " · 후보 PR의 검토 Issue 링크 확인"
    else:
        status += review.AUTOMATIC
    if doc["warnings"]:
        status += " · " + "; ".join(doc["warnings"])
    repo = os.environ["GITHUB_SERVER_URL"] + "/" + os.environ["GITHUB_REPOSITORY"]
    pr_body.write_text(render(doc | {"approved_question": question}, repo, candidate_pr=True), encoding="utf-8")
    papers.save(root / "candidates.json", doc)
    with Path(os.environ["GITHUB_ENV"]).open("a", encoding="utf-8") as env:
        print(f"DAY={day}\nSTATUS={status}\nREVIEW_REQUEST={doc.get('review_request', '')}", file=env)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--limit", type=int, default=20)
    parser.add_argument("--pr-body", type=Path)
    args = parser.parse_args()
    folder = Path(os.environ["RUNNER_TEMP"])
    if args.pr_body:
        finish(folder, args.pr_body)
    else:
        prepare(args.limit, folder)
