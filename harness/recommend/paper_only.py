"""임상 요청과 분리한 공개 논문 한 편의 입력과 해설 검사."""
import json
import os
import re
import sys
from pathlib import Path

from harness.core.bundle import scan_for_identifiers
from harness.core.paper_dive import validate_dive
from harness.recommend.dive import FULL, LIMITED, NOTES, sections, validate_sections
from harness.recommend.public_text import abstract_only, acquire
from harness.recommend.probing import fields, read, save, select


def selection(issue: dict) -> dict:
    _, paper = select(*fields(issue, selection_only=True))
    public = {key: paper[key] for key in ("id", "url", "title", "abstract")}
    if scan_for_identifiers(json.dumps(public, ensure_ascii=False)):
        raise ValueError("공개 자료에 식별 정보로 의심되는 내용이 있습니다.")
    return public


def normalize_output(output: dict) -> dict:
    block = ("references", "comparisons", "unavailable")
    if not isinstance(output, dict):
        raise ValueError("공개 논문 해설 형식은 JSON 객체여야 합니다.")
    if not any(key in output for key in block):
        return output
    notes = output.get("critique")
    if not isinstance(notes, dict) or set(notes) != set(NOTES) or not all(key in output for key in block):
        raise ValueError("공개 논문 해설 형식 오류: 근거 항목이 누락되거나 중복되었습니다.")
    normalized = output.copy()
    normalized["critique"] = notes | {key: normalized.pop(key) for key in block}
    return normalized


def validate(paper: dict, output: dict, number: int, *, approved=False, source=None) -> dict:
    if not approved:
        output = normalize_output(output)
    keys = {"id", "url", "scope", "eli5", "evidence"}
    legacy = approved and isinstance(output, dict) and set(output) == keys
    if not legacy:
        keys.update(("overview5", "paper_results"))
    critical = not approved or isinstance(output, dict) and "critique" in output
    if critical:
        keys.add("critique")
    if critical and isinstance(output, dict) and output.get("scope") == FULL:
        keys.add("source_url")
    if (not isinstance(output, dict) or set(output) != keys
            or output["scope"] not in ((LIMITED, FULL) if critical else ("공개 초록", FULL))):
        raise ValueError("공개 논문 해설 형식 오류: 최상위 항목과 근거 범위를 확인하세요.")
    if (output["id"] != paper["id"] or output["url"] != paper["url"]
            or not isinstance(output["evidence"], str) or not 12 <= len(output["evidence"]) <= 180
            or output["evidence"] not in paper["abstract"]):
        raise ValueError("공개 논문과 근거가 일치하지 않습니다.")
    text = json.dumps([output["eli5"], output["scope"]], ensure_ascii=False)
    if scan_for_identifiers(text) or re.search(r"@|https?://|[<>]", text):
        raise ValueError("설명에 허용되지 않은 정보가 있습니다.")
    doc = dict(paper, **output, issue_number=number, generated_by="ai-deep-dive",
               sources=[{"label": paper["title"], "url": output.get("source_url", paper["url"])}])
    if legacy:
        if validate_dive(doc):
            raise ValueError("기존 해설을 확인하세요.")
    else:
        if not approved and source is None:
            source = acquire(paper) if output["scope"] == FULL else abstract_only(paper)
        validate_sections(doc, source)
    return doc


def main() -> None:
    temp = Path(os.environ["RUNNER_TEMP"])
    issue = read(temp / "paper-issue.json")
    if str(issue["number"]) != os.environ["ISSUE_NUM"]:
        raise ValueError("논문 요청 번호가 다릅니다.")
    paper = selection(issue)
    if sys.argv[1] == "prepare":
        save(temp / "public.json", paper | {"source": acquire(paper)})
    elif sys.argv[1] == "validate":
        prepared = read(temp / "public.json")
        source = prepared.pop("source")
        if paper != prepared:
            raise ValueError("선택한 논문이 변경됐습니다.")
        doc = validate(paper, read(temp / "answer" / "paper.json"), issue["number"], source=source)
        save(temp / "paper-dive.json", doc)
        _, source = select(*fields(issue, selection_only=True))
        lines = [paper["title"], paper["id"], paper["url"], ", ".join(source.get("authors") or []) or "저자 미확인",
                 f"{source.get('venue') or '매체 미확인'} · {source.get('year') or '연도 미확인'}", doc["scope"]]
        c = doc["critique"]
        for index, (title, items) in enumerate(sections(doc)):
            lines.extend(["", title, " → ".join(items) if index == 2 else "\n".join(items)])
            for key in {1: ("background", "observation", "contribution"), 2: ("example",),
                        5: ("interpretation", "risk", "experiment", "assessment")}.get(index, ()):
                lines.append(f"{NOTES[key]}: {c[key]}")
            if index == 5:
                lines.append(c["unavailable"])
                for row in c["comparisons"]:
                    lines.append(f"{row['condition']} / {row['metric']}: {row['baseline']} → {row['result']} (근거 {row['ref']})")
        lines.extend(["", source["url"]])
        for i, ref in enumerate(c["references"], 1):
            lines.append(f"근거 {i} ({ref['unit']}): {ref['quote']}")
        lines.extend(["", "초록 근거", doc["evidence"]])
        (temp / "논문해설.txt").write_text("\n".join(lines), encoding="utf-8")
    else:
        raise ValueError("지원하지 않는 작업입니다.")


if __name__ == "__main__":
    main()
