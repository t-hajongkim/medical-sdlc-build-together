"""임상 요청과 분리한 공개 논문 한 편의 입력과 6단계 해설 검사."""
import json
import os
import re
import sys
from pathlib import Path

from harness.core.bundle import scan_for_identifiers
from harness.core.paper_dive import validate_dive
from harness.recommend.probing import fields, read, save, select


def selection(issue: dict) -> dict:
    _, paper = select(*fields(issue, selection_only=True))
    public = {key: paper[key] for key in ("id", "url", "title", "abstract")}
    if scan_for_identifiers(json.dumps(public, ensure_ascii=False)):
        raise ValueError("공개 자료에 식별 정보로 의심되는 내용이 있습니다.")
    return public


def validate(paper: dict, output: dict, number: int) -> dict:
    if (not isinstance(output, dict) or set(output) != {"id", "url", "scope", "eli5", "evidence"}
            or output["id"] != paper["id"] or output["url"] != paper["url"]
            or output["scope"] not in ("공개 초록", "공개 초록과 원문")
            or not isinstance(output["evidence"], str) or not 12 <= len(output["evidence"]) <= 180
            or output["evidence"] not in paper["abstract"]):
        raise ValueError("공개 논문과 근거가 일치하지 않습니다.")
    text = json.dumps([output["eli5"], output["scope"]], ensure_ascii=False)
    if scan_for_identifiers(text) or re.search(r"@|https?://|[<>]", text):
        raise ValueError("설명에 허용되지 않은 정보가 있습니다.")
    doc = dict(paper, **output, issue_number=number, generated_by="ai-deep-dive",
               sources=[{"label": paper["title"], "url": paper["url"]}])
    if validate_dive(doc):
        raise ValueError("6단계 설명을 확인하세요.")
    return doc


def main() -> None:
    temp = Path(os.environ["RUNNER_TEMP"])
    issue = read(temp / "paper-issue.json")
    if str(issue["number"]) != os.environ["ISSUE_NUM"]:
        raise ValueError("논문 요청 번호가 다릅니다.")
    paper = selection(issue)
    if sys.argv[1] == "prepare":
        save(temp / "public.json", paper)
    elif sys.argv[1] == "validate":
        if paper != read(temp / "public.json"):
            raise ValueError("선택한 논문이 변경됐습니다.")
        doc = validate(paper, read(temp / "answer" / "paper.json"), issue["number"])
        save(temp / "paper-dive.json", doc)
        dive = doc["eli5"]
        lines = [paper["title"], paper["url"], doc["scope"], "", "1. 목표", dive["goal"],
                 "2. 과정", " → ".join([dive["flow"]["input"], *dive["flow"]["process"], dive["flow"]["output"]]),
                 "3. 단계별 설명"]
        lines.extend(f"{s['title']}: {s['kid']}\n전문가 설명: {s['expert']}" for s in dive["steps"])
        lines.append("4. 다른 방법과 비교")
        lines.extend(f"{s['alternative']}: {s['comparison']}" for s in dive["why"])
        lines.append("5. 실패 사례와 한계")
        lines.extend(f"{s['case']}: {s['reason']}" for s in dive["failures"])
        lines.extend(["6. 요약", *dive["summary5"], "", "초록 근거", doc["evidence"]])
        (temp / "논문해설.txt").write_text("\n".join(lines), encoding="utf-8")
    else:
        raise ValueError("지원하지 않는 작업입니다.")


if __name__ == "__main__":
    main()
