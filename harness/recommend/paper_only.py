"""임상 요청과 분리한 공개 논문 한 편의 입력과 해설 검사."""
import json
import os
import re
import sys
from pathlib import Path

from harness.core.bundle import scan_for_identifiers
from harness.core.paper_dive import validate_dive
from harness.recommend.dive import sections, validate_sections
from harness.recommend.probing import fields, read, save, select


def selection(issue: dict) -> dict:
    _, paper = select(*fields(issue, selection_only=True))
    public = {key: paper[key] for key in ("id", "url", "title", "abstract")}
    if scan_for_identifiers(json.dumps(public, ensure_ascii=False)):
        raise ValueError("공개 자료에 식별 정보로 의심되는 내용이 있습니다.")
    return public


def validate(paper: dict, output: dict, number: int, *, approved=False) -> dict:
    keys = {"id", "url", "scope", "eli5", "evidence"}
    legacy = approved and isinstance(output, dict) and set(output) == keys
    if not legacy:
        keys.update(("overview5", "paper_results"))
    if (not isinstance(output, dict) or set(output) != keys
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
    if legacy:
        if validate_dive(doc):
            raise ValueError("기존 해설을 확인하세요.")
    else:
        validate_sections(doc)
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
        _, source = select(*fields(issue, selection_only=True))
        lines = [paper["title"], paper["id"], paper["url"], ", ".join(source.get("authors") or []) or "저자 미확인",
                 f"{source.get('venue') or '매체 미확인'} · {source.get('year') or '연도 미확인'}", doc["scope"]]
        for index, (title, items) in enumerate(sections(doc)):
            lines.extend(["", title, " → ".join(items) if index == 2 else "\n".join(items)])
        lines.extend(["", "초록 근거", doc["evidence"]])
        (temp / "논문해설.txt").write_text("\n".join(lines), encoding="utf-8")
    else:
        raise ValueError("지원하지 않는 작업입니다.")


if __name__ == "__main__":
    main()
