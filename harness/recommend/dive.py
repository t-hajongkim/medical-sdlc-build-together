"""신규 논문 해설의 추가 계약. 기존 paper-dive 문서의 읽기 계약은 유지한다."""
import json
import re
from urllib.parse import urlsplit

from harness.core.bundle import scan_for_identifiers
from harness.core.paper_dive import validate_dive


FULL = "공개 초록과 원문"
LIMITED = "초록 기반 제한 분석"
NOTES = {"background": "연구 배경과 기존 접근의 문제", "observation": "연구진의 관찰",
         "contribution": "핵심 기여", "example": "작동 사례", "interpretation": "AI 해석",
         "risk": "AI의 리뷰어 관점과 혼란변수", "experiment": "추가 검증 제안", "assessment": "종합 평가"}
METRIC = re.compile(r"(?<![\w.%+@-])(?:Recall|Precision|NDCG|MAP|MRR|HitRate|Hits)@[1-9][0-9]{0,3}"
                    r"(?![a-z0-9_@-]|\.[a-z0-9])", re.I | re.ASCII)


def has_mention(text: str) -> bool:
    return "@" in METRIC.sub("", text)


class CitationError(ValueError):
    def __init__(self, reason: str, message: str):
        super().__init__(message)
        self.reason = reason


class MissingUnit(CitationError):
    def __init__(self, index: int):
        super().__init__("원문 근거 위치 누락", "원문 발췌의 근거 위치가 누락되었습니다.")
        self.index = index


_GLYPHS = str.maketrans({"ﬁ": "fi", "ﬂ": "fl", "ﬀ": "ff", "ﬃ": "ffi", "ﬄ": "ffl", "−": "-"})
_NUMBER = re.compile(r"(?<![\w.+-])(?<!\d,)[+-]?(?:\d+(?:[.,]\d+)+%?|\d+%)")
_TABLE = re.compile(r"\bTable \d+[.:]", re.I)
_PERCENT_HEADER = re.compile(r"\bTable \d+[.:][^.\n]{0,120}?\(\s*%\s*\)", re.I)


def _layout(text: str) -> str:
    text = " ".join(text.translate(_GLYPHS).split())
    text = re.sub(r"(?<=[A-Za-z])\u00ad *(?=[A-Za-z])", "", text)
    text = re.sub(r"(?<!\w)([+-]) (?=\d)", r"\1", text)
    return re.sub(r"(?<=\d) %", "%", text)


def matches_quote(text: str, quote: str, limit: int = 180) -> bool:
    if not isinstance(quote, str) or len(quote.strip()) > limit:
        return False
    quote = _layout(quote)
    if len(quote) < 12:
        return False
    text = _layout(text)
    # PDF 줄 끝 분철과 실제 복합어를 구별할 수 없어 하이픈을 유지한 표기도 대조한다.
    for replacement in ("-", ""):
        pattern = r"(?<=[A-Za-z])[-‐] (?=[A-Za-z])"
        part = re.sub(pattern, replacement, quote)
        before = r"(?<![\d.,+-])" if part[0].isdigit() else r"(?<!\d)"
        after = r"(?!\d|[.,]\d|%)" if part[-1].isdigit() else r"(?!\d)"
        if re.search(before + re.escape(part) + after, re.sub(pattern, replacement, text)):
            return True
    return False


def contains_number(text: str, value: str) -> re.Match | None:
    return re.search(rf"(?<![\w.+-])(?<!\d,){re.escape(value)}(?!\d|[.,]\d|%)", text)


def _number_spans(text: str, value: str) -> list[tuple[int, int]]:
    match = contains_number(text, value)
    if match:
        return [match.span()]
    if not value.endswith("%"):
        return []
    # 단위 없는 낱개 수치를 백분율로 바꾸지 않는다. 같은 표의 표제와 숫자 행을 함께 보존한다.
    row = re.compile(r"(?<!\S)\d+\.\d+ " + re.escape(value[:-1]) + r" \d+\.\d+(?![\d.%])")
    for header in _PERCENT_HEADER.finditer(text):
        following = _TABLE.search(text, header.end())
        cells = row.search(text, header.end(), following.start() if following else len(text))
        if cells:
            return [header.span(), cells.span()]
    return []


def _excerpts(text: str, spans: list[tuple[int, int]]) -> list[str]:
    # 가까운 수치는 한 발췌로 묶고 단어나 숫자 중간에서 자르지 않는다.
    groups = []
    for start, stop in sorted(spans):
        if groups and stop - groups[-1][0] <= 140:
            start, previous = groups.pop()
            stop = max(stop, previous)
        groups.append((start, stop))
    excerpts = []
    for start, stop in groups:
        left = text.find(" ", start - 20, start) + 1 if start >= 20 else 0
        right = text.rfind(" ", stop, stop + 20) if stop + 20 < len(text) else len(text)
        if start - left > 20 or right < stop or not 12 <= len(text[left:right].strip()) <= 180:
            raise CitationError("결과 수치 근거 불일치", "수치가 포함된 짧은 원문 발췌를 확인하세요.")
        excerpts.append(text[left:right].strip())
    return excerpts


def _result_refs(results: str, refs: list[dict], source: dict | None) -> list[dict]:
    evidence = {}
    for ref in refs:
        if 5 in ref["parts"]:
            evidence.setdefault(ref["unit"], []).append(_layout(ref["quote"]))
    missing = {m[0] for m in _NUMBER.finditer(_layout(results))}
    additions = []
    # 먼저 저장된 발췌로 확인한다. 부족할 때만 [5]가 가리킨 같은 위치에서 짧은 근거를 남긴다.
    for quotes in evidence.values():
        text = "\n".join(quotes)
        missing = {value for value in missing if not _number_spans(text, value)}
    for unit in evidence:
        if not missing or not source:
            break
        text = _layout(source["units"][unit])
        spans = []
        for value in sorted(missing):
            found = _number_spans(text, value)
            if found:
                spans.extend(found)
                missing.remove(value)
        additions.extend(dict(unit=unit, quote=quote, parts=[5]) for quote in _excerpts(text, spans))
    if missing or len(refs) + len(additions) > 30:
        raise CitationError("결과 수치 근거 불일치", "논문 결과의 소수와 백분율은 결과 발췌로 확인할 수 있어야 합니다.")
    return additions


def check_critique(doc, source):
    c = doc.get("critique")
    if not isinstance(c, dict) or set(c) != {*NOTES, "references", "comparisons", "unavailable"}:
        raise ValueError("비판적 해설 항목이 누락되었거나 허용된 형식이 아닙니다.")
    if (doc["scope"] not in (FULL, LIMITED) or
            any(not isinstance(c[k], str) or not c[k].strip() for k in NOTES) or
            len({c[k].strip() for k in NOTES}) != len(NOTES)):
        raise ValueError("배경, 관찰, 해석, 한계와 후속 실험을 구분하세요.")
    full = doc["scope"] == FULL
    if source and (len(doc["sources"]) != 1 or doc["sources"][0]["url"] != source["url"] or
                   full != (len(source["units"]) > 1)):
        raise CitationError("논문 출처 또는 범위 불일치", "열람한 자료와 출처 또는 근거 범위가 다릅니다.")
    refs, rows = c["references"], c["comparisons"]
    if not isinstance(refs, list) or not 1 <= len(refs) <= 30 or not isinstance(rows, list) or len(rows) > 30:
        raise CitationError("근거 또는 비교표 형식 오류", "근거와 비교표 배열을 확인하세요.")
    covered, units = set(), set()
    for index, ref in enumerate(refs):
        if isinstance(ref, dict) and set(ref) == {"quote", "parts"}:
            raise MissingUnit(index)
        if (not isinstance(ref, dict) or set(ref) != {"unit", "quote", "parts"}
                or not isinstance(ref["unit"], str) or not ref["unit"].strip()
                or not isinstance(ref["quote"], str) or not 12 <= len(ref["quote"].strip()) <= 180
                or not isinstance(ref["parts"], list) or not ref["parts"]
                or any(type(i) is not int or not 1 <= i <= 5 for i in ref["parts"])
                or (not full and ref["unit"] != "Abstract")
                or (source and not matches_quote(source["units"].get(ref["unit"], ""), ref["quote"]))):
            raise CitationError("원문 발췌 불일치", "근거 위치와 해당 위치의 원문 발췌를 대조하세요.")
        covered.update(ref["parts"])
        units.add(ref["unit"])
    if covered != set(range(1, 6)) or (full and len(units - {"Abstract"}) < 2):
        reason = "절별 근거 누락" if covered != set(range(1, 6)) else "서로 다른 원문 근거 위치 부족"
        raise CitationError(reason, "각 절의 근거와 원문 내 서로 다른 근거 위치를 확인하세요.")
    if not isinstance(c["unavailable"], str) or bool(rows) == bool(c["unavailable"].strip()):
        raise ValueError("결과표 또는 수치가 없는 이유 중 하나가 필요합니다.")
    additions = _result_refs(doc["paper_results"], refs, source)
    for row in rows:
        if (not isinstance(row, dict) or set(row) != {"condition", "metric", "baseline", "result", "ref"}
                or any(not isinstance(row[k], str) or not row[k].strip() for k in row if k != "ref")
                or type(row["ref"]) is not int or not 1 <= row["ref"] <= len(refs)):
            raise ValueError("실험 조건, 지표, 기준값, 결과와 출처 번호를 확인하세요.")
        ref = refs[row["ref"] - 1]
        if 5 not in ref["parts"]:
            raise ValueError("비교표는 결과 근거만 인용하세요.")
        for key in ("baseline", "result"):
            value = _layout(row[key])
            if key == "baseline" and value == "미보고":
                continue
            if not value.endswith("%") and re.search(r"\(\s*%\s*\)", row["metric"]):
                value += "%"
            if not re.fullmatch(r"[+-]?\d+(?:[.,]\d+)*%?", value) or not contains_number(_layout(ref["quote"]), value):
                raise CitationError("비교표 수치 근거 불일치", "비교표 수치가 인용한 원문과 다릅니다.")
    detail = doc["eli5"]
    if (doc["overview5"] == detail["summary5"] or any(s["kid"] == s["expert"] for s in detail["steps"])
            or (full and (len(detail["steps"]) < 2 or len(detail["why"]) < 2))):
        raise ValueError("도입과 결론, 설명 난이도, 대안별 비교를 구별하세요.")
    if additions:
        c = c | {"references": refs + additions}
        _result_refs(doc["paper_results"], c["references"], None)
    text = json.dumps(c, ensure_ascii=False)
    if scan_for_identifiers(text) or has_mention(text) or re.search(r"https?://|[<>]", text, re.I):
        raise CitationError("해설에 허용되지 않는 정보 포함", "해설과 근거에는 식별 정보, 링크, 태그를 넣지 마세요.")
    if additions:
        doc["critique"] = c


def unwrap_summaries(doc: dict) -> dict:
    """새 AI 응답에서만 요약 항목 안의 줄바꿈을 정리한다."""
    if not isinstance(doc, dict):
        return doc
    result = doc.copy()
    if isinstance(doc.get("eli5"), dict):
        result["eli5"] = doc["eli5"].copy()
    for parent, key in ((result, "overview5"), (result.get("eli5"), "summary5")):
        if isinstance(parent, dict) and isinstance(parent.get(key), list):
            parent[key] = [" ".join(s.splitlines()) if isinstance(s, str) else s for s in parent[key]]
    return result


def validate_sections(doc: dict, source=None) -> None:
    if validate_dive(doc) or not doc.get("sources") or not doc["scope"].strip():
        raise ValueError("해설 형식과 근거 범위를 확인하세요.")
    detail = doc["eli5"]
    for lines in (doc.get("overview5"), detail["summary5"]):
        if (not isinstance(lines, list) or len(lines) != 5 or
                any(not isinstance(s, str) or not s.strip() or len(s.splitlines()) != 1 for s in lines)):
            raise ValueError("시작과 끝 요약은 각각 다섯 줄이어야 합니다.")
    if (not isinstance(doc.get("paper_results"), str) or not doc["paper_results"].strip()
            or [_layout(s) for s in detail["flow"]["process"]] != [_layout(step["title"]) for step in detail["steps"]]
            or any(not step[k].strip() for step in detail["steps"] for k in ("title", "kid", "expert"))):
        raise ValueError("논문 결과와 단계별 두 설명을 확인하세요.")
    for item in doc["sources"]:
        url = urlsplit(item["url"])
        if url.scheme != "https" or not url.hostname or url.username or not item["label"].strip():
            raise ValueError("공개 근거 링크가 필요합니다.")
    text = json.dumps([doc["overview5"], detail, doc["paper_results"], doc.get("summary"),
                       doc.get("diffs"), doc.get("requirements")], ensure_ascii=False)
    if scan_for_identifiers(text) or has_mention(text) or re.search(r"https?://|[<>]", text, re.I):
        raise CitationError("해설에 허용되지 않는 정보 포함", "해설에 허용되지 않은 정보가 있습니다.")
    if source is not None or "critique" in doc:
        check_critique(doc, source)


def sections(doc: dict) -> list[tuple[str, list[str]]]:
    d = doc["eli5"]
    return [
        ("[0] 전체 요약 5줄", doc.get("overview5", d["summary5"])),
        ("[1] 논문의 핵심 목표", [d["goal"]]),
        ("[2] 구조 및 로직 흐름도", [d["flow"]["input"], *d["flow"]["process"], d["flow"]["output"]]),
        ("[3] 단계별 설명", [line for s in d["steps"] for line in
                       (s["title"], "12살 버전: " + s["kid"], "전문가 버전: " + s["expert"])]),
        ("[4] 왜 이렇게 해야 하는가? (다른 방법과의 비교)", [f"{s['alternative']}: {s['comparison']}" for s in d["why"]]),
        ("[5] 논문의 결과", [doc.get("paper_results", "기존 해설에서 결과 미확인"),
                         *(f"한계 · {s['case']}: {s['reason']}" for s in d["failures"])]),
        ("[6] 전체 요약 5줄", d["summary5"]),
    ]
