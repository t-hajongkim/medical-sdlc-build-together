"""신규 논문 해설의 추가 계약. 기존 paper-dive 문서의 읽기 계약은 유지한다."""
import json
import re
from urllib.parse import urlsplit

from harness.core.bundle import scan_for_identifiers
from harness.core.paper_dive import validate_dive


def validate_sections(doc: dict) -> None:
    if validate_dive(doc) or not doc.get("sources") or not doc["scope"].strip():
        raise ValueError("해설 형식과 근거 범위를 확인하세요.")
    detail = doc["eli5"]
    for lines in (doc.get("overview5"), detail["summary5"]):
        if (not isinstance(lines, list) or len(lines) != 5 or
                any(not isinstance(s, str) or not s.strip() or len(s.splitlines()) != 1 for s in lines)):
            raise ValueError("시작과 끝 요약은 각각 다섯 줄이어야 합니다.")
    if (not isinstance(doc.get("paper_results"), str) or not doc["paper_results"].strip()
            or detail["flow"]["process"] != [step["title"] for step in detail["steps"]]
            or any(not step[k].strip() for step in detail["steps"] for k in ("title", "kid", "expert"))):
        raise ValueError("논문 결과와 단계별 두 설명을 확인하세요.")
    for source in doc["sources"]:
        url = urlsplit(source["url"])
        if url.scheme != "https" or not url.hostname or url.username or not source["label"].strip():
            raise ValueError("공개 근거 링크가 필요합니다.")
    text = json.dumps([doc["overview5"], detail, doc["paper_results"]], ensure_ascii=False)
    if scan_for_identifiers(text) or re.search(r"@|https?://|[<>]", text):
        raise ValueError("해설에 허용되지 않은 정보가 있습니다.")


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
