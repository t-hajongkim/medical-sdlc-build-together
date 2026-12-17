"""임상 요청과 분리한 공개 논문 한 편의 입력과 해설 검사."""
import json
import os
import sys
from pathlib import Path

from harness.core.bundle import scan_for_identifiers
from harness.core.paper_dive import validate_dive
from harness.recommend.dive import (FULL, LIMITED, NOTES, NOTICE, CitationError, check_public_text,
                                    sections, unwrap_summaries, validate_sections)
from harness.recommend.public_text import abstract_only, acquire, title_key
from harness.recommend.probing import fields, read, save, select


def selection(issue: dict) -> dict:
    _, paper = select(*fields(issue, selection_only=True))
    public = {key: paper[key] for key in ("id", "url", "title", "abstract")}
    if scan_for_identifiers(json.dumps(public, ensure_ascii=False)):
        raise ValueError("공개 자료에 식별 정보로 의심되는 내용이 있습니다.")
    return public


def normalize_output(output: dict) -> dict:
    if not isinstance(output, dict):
        raise ValueError("공개 논문 해설 형식은 JSON 객체여야 합니다.")
    normalized = output.copy()
    detail = normalized.get("eli5")
    if isinstance(detail, dict) and isinstance(detail.get("why"), dict):
        why = detail["why"]
        check_public_text(why)
        rows = why.get("comparison")
        if (set(why) == {"alternative", "comparison"} and isinstance(why["alternative"], str)
                and why["alternative"].strip() and isinstance(rows, list) and rows
                and all(isinstance(row, dict) and set(row) == {"alternative", "comparison"}
                        and all(isinstance(s, str) and s.strip() for s in row.values()) for row in rows)):
            normalized["eli5"] = detail | {"why": rows}
    notes = normalized.get("critique")
    if isinstance(notes, dict):
        block = {k: normalized.pop(k) for k in ("references", "comparisons", "unavailable") if k in normalized}
        check_public_text(block)
        normalized["critique"] = block | notes
    check_public_text(normalized.get("evidence"))
    if not isinstance(normalized.get("evidence"), str):
        normalized["evidence"] = ""
    return normalized


def validate(paper: dict, output: dict, number: int, *, approved=False, source=None) -> dict:
    output = normalize_output(output)
    if output.get("id") != paper["id"] or output.get("url") != paper["url"]:
        raise CitationError("선택 논문 불일치", "공개 논문과 근거가 일치하지 않습니다.")
    if "title" in output:
        title = output.pop("title")
        if not isinstance(title, str) or title_key(title) != title_key(paper["title"]):
            raise CitationError("선택 논문 제목 불일치", "해설의 논문 제목이 검색한 제목과 다릅니다.")
    if not approved and source is None:
        source = abstract_only(paper) if output.get("scope") == LIMITED else acquire(paper)
    keys = {"id", "url", "scope", "eli5", "evidence"}
    legacy = approved and set(output) == keys
    if not legacy:
        keys.update(("overview5", "paper_results"))
    critical = not approved or "critique" in output
    if critical:
        keys.add("critique")
    if critical and output.get("scope") == FULL:
        keys.add("source_url")
    if (set(output) != keys or output["scope"] not in ((LIMITED, FULL) if critical else ("공개 초록", FULL))):
        raise ValueError("공개 논문 해설 형식 오류: 최상위 항목과 근거 범위를 확인하세요.")
    check_public_text([output["eli5"], output["scope"]])
    doc = dict(paper, **output, issue_number=number, generated_by="ai-deep-dive",
               sources=[{"label": paper["title"], "url": output.get("source_url", paper["url"])}])
    if legacy:
        if validate_dive(doc):
            raise ValueError("기존 해설을 확인하세요.")
    else:
        validate_sections(doc, source)
    return doc


def public_output(doc: dict) -> dict:
    return {k: doc[k] for k in ("id", "url", "scope", "source_url", "eli5", "evidence",
                                "overview5", "paper_results", "critique") if k in doc}


def _run() -> None:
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
            raise CitationError("선택 논문 불일치", "선택한 논문이 변경됐습니다.")
        path = temp / "answer" / "paper.json"
        output = read(path)
        doc = validate(paper, unwrap_summaries(output), issue["number"], source=source)
        validated = public_output(doc)
        if validated != output:
            save(path, validated)
        save(temp / "paper-dive.json", doc)
        _, source = select(*fields(issue, selection_only=True))
        lines = [paper["title"], paper["id"], paper["url"], ", ".join(source.get("authors") or []) or "저자 미확인",
                 f"{source.get('venue') or '매체 미확인'} · {source.get('year') or '연도 미확인'}", doc["scope"], NOTICE]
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
        if doc["evidence"]:
            lines.extend(["", "AI가 제시한 초록 발췌", doc["evidence"]])
        (temp / "논문해설.txt").write_text("\n".join(lines), encoding="utf-8")
    else:
        raise ValueError("지원하지 않는 작업입니다.")


def main() -> None:
    env = os.environ.get("GITHUB_ENV")
    if sys.argv[1] != "validate" or not env:
        return _run()
    try:
        _run()
    except (ValueError, KeyError, TypeError, OSError) as exc:
        reason = exc.reason if isinstance(exc, CitationError) else "논문 해설 형식 또는 입력 확인 실패"
        with Path(env).open("a", encoding="utf-8") as stream:
            print(f"PAPER_ERROR={reason}", file=stream)
        raise ValueError(reason) from None


if __name__ == "__main__":
    main()
