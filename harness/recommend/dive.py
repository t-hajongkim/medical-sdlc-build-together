"""논문 해설의 표시 구조와 공개 안전을 확인한다. 논문 내용은 검증하지 않는다."""
import json
import re
from urllib.parse import urlsplit

from harness.core.bundle import scan_for_identifiers
from harness.core.paper_dive import validate_dive


FULL = "공개 초록과 원문"
LIMITED = "초록 기반 제한 분석"
NOTICE = "AI 해설·인용·논문 수치는 미검증입니다. 원문과 대조해 주세요."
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


def check_public_text(value: object) -> None:
    text = json.dumps(value, ensure_ascii=False)
    if scan_for_identifiers(text) or has_mention(text) or re.search(r"https?://|[<>]", text, re.I):
        raise CitationError("해설에 허용되지 않는 정보 포함", "해설과 근거에는 식별 정보, 링크, 태그를 넣지 마세요.")


def _rows(value: object) -> list[dict]:
    return [row for row in value if isinstance(row, dict)] if isinstance(value, list) else []


def check_critique(doc: dict, source: dict | None) -> None:
    c = doc.get("critique")
    if (not isinstance(c, dict) or set(c) - {*NOTES, "references", "comparisons", "unavailable"}
            or any(not isinstance(c.get(k), str) or not c[k].strip() for k in NOTES)):
        raise ValueError("비판적 해설 항목이 누락되었거나 허용된 형식이 아닙니다.")
    if doc["scope"] not in (FULL, LIMITED):
        raise ValueError("해설 범위를 확인하세요.")
    if source and (len(doc["sources"]) != 1 or doc["sources"][0]["url"] != source["url"] or
                   (doc["scope"] == FULL) != (len(source["units"]) > 1)):
        raise CitationError("논문 출처 또는 범위 불일치", "열람한 자료와 출처 또는 근거 범위가 다릅니다.")
    # 표시할 수 없는 선택 항목도 제외하기 전에 원본 전체를 검사한다.
    check_public_text(c)
    refs = []
    for ref in _rows(c.get("references")):
        parts = ref.get("parts")
        if isinstance(ref.get("quote"), str):
            refs.append({"quote": ref["quote"], "unit": ref.get("unit") if isinstance(ref.get("unit"), str) else "위치 미제공",
                         "parts": [i for i in parts if type(i) is int] if isinstance(parts, list) else []})
        else:
            refs = []
            break
    cells = ("condition", "metric", "baseline", "result", "ref")
    rows = [{key: row.get(key, "") for key in cells} for row in _rows(c.get("comparisons"))
            if "result" in row and all(isinstance(row.get(k, ""), (str, int, float)) for k in cells)]
    doc["critique"] = c | {"references": refs, "comparisons": rows,
                           "unavailable": c["unavailable"] if isinstance(c.get("unavailable"), str) else ""}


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


def markdown_dive(original: dict, text: str, source: dict) -> dict:
    from harness.recommend.narrative import parse

    article = parse(text, "paper")
    units = source["units"]
    if (not units or not all(isinstance(v, str) and v.strip() for v in units.values())
            or units.get("Abstract") != " ".join(original["abstract"].split())):
        raise ValueError("선택 논문의 공개 근거를 확인할 수 없습니다.")
    doc = dict(original, generated_by="ai-deep-dive", markdown=article.text,
               scope=FULL if len(units) > 1 else LIMITED, diffs=[], requirements=[],
               sources=[{"label": original["title"], "url": source["url"]}],
               summary="AI 해설 · 미검증" + (" · 미완료: " + ", ".join(article.missing) if article.missing else ""))
    validate_sections(doc, source)
    return doc


def validate_sections(doc: dict, source=None) -> None:
    if validate_dive(doc) or not doc.get("sources") or not doc["scope"].strip():
        raise ValueError("해설 형식과 근거 범위를 확인하세요.")
    if "markdown" in doc:
        from harness.recommend.narrative import parse

        parse(doc["markdown"], "paper")
        link, = doc["sources"]
        url = link["url"]
        if (link["label"] != doc["title"] or doc["scope"] not in (FULL, LIMITED)
                or any(k in doc for k in ("overview5", "paper_results", "critique", "eli5"))
                or (source is not None and (source["url"] != url or (len(source["units"]) > 1) != (doc["scope"] == FULL)))
                or (doc["scope"] == LIMITED and url != doc["url"])
                or (doc["scope"] == FULL and not (
                    url == doc["url"].replace("https://arxiv.org/abs/", "https://arxiv.org/pdf/") and
                    url.startswith("https://arxiv.org/pdf/") or
                    re.fullmatch(r"https://pmc\.ncbi\.nlm\.nih\.gov/articles/PMC\d+/", url) or
                    re.fullmatch(r"https://journals\.plos\.org/[a-z]+/article\?id=10\.1371/journal\.[a-z]+\.\d+", url)))):
            raise ValueError("공개 논문과 설명의 출처 또는 범위가 다릅니다.")
        check_public_text([doc.get("summary"), doc.get("requirements"), doc.get("diffs")])
        return
    detail = doc["eli5"]
    for lines in (doc.get("overview5"), detail["summary5"]):
        if (not isinstance(lines, list) or len(lines) != 5 or
                any(not isinstance(s, str) or not s.strip() or len(s.splitlines()) != 1 for s in lines)):
            raise ValueError("시작과 끝 요약은 각각 다섯 줄이어야 합니다.")
    if (not isinstance(doc.get("paper_results"), str) or not doc["paper_results"].strip()
            or any(not step[k].strip() for step in detail["steps"] for k in ("title", "kid", "expert"))):
        raise ValueError("논문 결과와 단계별 두 설명을 확인하세요.")
    for item in doc["sources"]:
        url = urlsplit(item["url"])
        if url.scheme != "https" or not url.hostname or url.username or not item["label"].strip():
            raise ValueError("공개 근거 링크가 필요합니다.")
    check_public_text([doc["overview5"], detail, doc["paper_results"], doc.get("summary"),
                       doc.get("diffs"), doc.get("requirements")])
    if source is not None or "critique" in doc:
        check_critique(doc, source)


def sections(doc: dict) -> list[tuple[str, list[str]]]:
    if "markdown" in doc:
        from harness.recommend.narrative import parse

        return parse(doc["markdown"], "paper").display()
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
