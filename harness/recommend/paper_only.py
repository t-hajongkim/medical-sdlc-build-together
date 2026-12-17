"""임상 요청과 분리한 공개 논문 한 편의 입력과 해설 검사."""
import json
import os
import re
import sys
from collections.abc import Callable
from pathlib import Path

from harness.core.bundle import scan_for_identifiers
from harness.core.paper_dive import validate_dive
from harness.recommend.dive import FULL, LIMITED, NOTES, CitationError, MissingUnit, has_mention, sections, validate_sections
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


class MissingEvidence(CitationError):
    def __init__(self):
        super().__init__("초록 근거 누락", "공개 논문 해설 형식 오류: 초록 근거가 누락되었습니다.")


def _validate(paper: dict, output: dict, number: int, approved: bool, source: dict | None) -> dict:
    keys = {"id", "url", "scope", "eli5", "evidence"}
    legacy = approved and isinstance(output, dict) and set(output) == keys
    if not legacy:
        keys.update(("overview5", "paper_results"))
    critical = not approved or isinstance(output, dict) and "critique" in output
    if critical:
        keys.add("critique")
    if critical and isinstance(output, dict) and output.get("scope") == FULL:
        keys.add("source_url")
    if isinstance(output, dict) and (set(output) == keys - {"evidence"}
                                     or set(output) == keys and output["evidence"] == ""):
        raise MissingEvidence()
    if (not isinstance(output, dict) or set(output) != keys
            or output["scope"] not in ((LIMITED, FULL) if critical else ("공개 초록", FULL))):
        raise ValueError("공개 논문 해설 형식 오류: 최상위 항목과 근거 범위를 확인하세요.")
    if (output["id"] != paper["id"] or output["url"] != paper["url"]
            or not isinstance(output["evidence"], str) or not 12 <= len(output["evidence"]) <= 180
            or output["evidence"] not in paper["abstract"]):
        raise CitationError("논문 또는 초록 근거 불일치", "공개 논문과 근거가 일치하지 않습니다.")
    text = json.dumps([output["eli5"], output["scope"], output["evidence"]], ensure_ascii=False)
    if scan_for_identifiers(text) or has_mention(text) or re.search(r"https?://|[<>]", text, re.I):
        raise CitationError("해설에 허용되지 않는 정보 포함", "설명에 허용되지 않은 정보가 있습니다.")
    doc = dict(paper, **output, issue_number=number, generated_by="ai-deep-dive",
               sources=[{"label": paper["title"], "url": output.get("source_url", paper["url"])}])
    if legacy:
        if validate_dive(doc):
            raise ValueError("기존 해설을 확인하세요.")
    else:
        validate_sections(doc, source)
    return doc


def _restore(output: dict, source: dict, error: MissingEvidence | MissingUnit) -> dict | None:
    notes = output.get("critique")
    refs = notes.get("references") if isinstance(notes, dict) else None
    if not isinstance(refs, list) or not 1 <= len(refs) <= 30:
        return None
    units = source["units"]
    if isinstance(error, MissingEvidence):
        quotes = {r["quote"] for r in refs if isinstance(r, dict) and r.get("unit", "Abstract") == "Abstract"
                  and isinstance(r.get("quote"), str) and 12 <= len(r["quote"]) <= 180
                  and r["quote"] in units.get("Abstract", "")}
        return output | {"evidence": quotes.pop()} if len(quotes) == 1 else None
    ref = refs[error.index]
    quote = ref["quote"]
    if not isinstance(quote, str) or not 12 <= len(quote.strip()) <= 180:
        return None
    matches = [unit for unit, text in units.items() if quote in text]
    if len(matches) != 1:
        return None
    updated = refs.copy()
    updated[error.index] = ref | {"unit": matches[0]}
    return output | {"critique": notes | {"references": updated}}


def validate(paper: dict, output: dict, number: int, *, approved=False, source=None,
             on_repair: Callable[[int], None] | None = None) -> dict:
    if approved:
        return _validate(paper, output, number, approved, source)
    output = normalize_output(output)
    if output.get("id") != paper["id"] or output.get("url") != paper["url"]:
        raise CitationError("선택 논문 불일치", "공개 논문과 근거가 일치하지 않습니다.")
    if source is None:
        source = acquire(paper) if output.get("scope") == FULL else abstract_only(paper)
    if not source or not source.get("units"):
        raise CitationError("대조할 공개 자료 없음", "대조할 공개 논문 원문이 없습니다.")
    # 이미 제출한 발췌만 재사용한다. 절 번호, 수치, 기존 근거를 추정하거나 바꾸지 않는다.
    for attempt in (1, 2):
        try:
            return _validate(paper, output, number, approved, source)
        except (MissingEvidence, MissingUnit) as error:
            output = _restore(output, source, error)
            if output is None:
                raise
            if on_repair:
                on_repair(attempt)
    return _validate(paper, output, number, approved, source)


def public_output(doc: dict) -> dict:
    return {k: doc[k] for k in ("id", "url", "scope", "source_url", "eli5", "evidence",
                                "overview5", "paper_results", "critique") if k in doc}


def _run(on_repair=None) -> None:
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
        doc = validate(paper, output, issue["number"], source=source, on_repair=on_repair)
        validated = public_output(doc)
        if validated != output:
            save(path, validated)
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


def main() -> None:
    env = os.environ.get("GITHUB_ENV")
    if sys.argv[1] != "validate" or not env:
        return _run()
    repairs = 0
    reason = ""

    def record(attempt):
        nonlocal repairs
        repairs = attempt

    try:
        _run(record)
    except Exception as exc:
        reason = exc.reason if isinstance(exc, CitationError) else "논문 해설 형식 또는 입력 확인 실패"
        raise ValueError(reason) from None
    finally:
        with Path(env).open("a", encoding="utf-8") as stream:
            print(f"PAPER_REPAIRS={repairs}", file=stream)
            if reason:
                print(f"PAPER_ERROR={reason}", file=stream)


if __name__ == "__main__":
    main()
