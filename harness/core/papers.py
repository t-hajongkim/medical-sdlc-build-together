"""STEP 02 진료과 프리셋 + 의사 확장 기반 논문 수집기 (고정 부품).

- 학술지 논문은 OpenAlex 공개 API, 학회 논문(MICCAI, CVPR 등)은 arXiv 공개 API로
  함께 조회하고 제목 기준으로 중복을 제거한다. (외부 패키지·API 키 불필요)
- 주요 진료과 프리셋 6종을 기본 제공하며, research/config.json 에 의료진이 추가한
  extra_venues / extra_keywords / extra_conferences 를 그대로 합쳐 검색한다.
"""
import json
import re
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from datetime import datetime, timezone

SPECIALTY_PRESETS: dict[str, dict] = {
    "radiology": {
        "label": "영상의학과",
        "journals": [
            "Radiology",
            "Radiology: Artificial Intelligence",
            "European Radiology",
            "Medical Image Analysis",
        ],
        "conferences": ["MICCAI", "IPMI", "MIDL"],
        "keywords": ["chest radiograph", "radiology", "clinical validation"],
    },
    "thoracic-surgery": {
        "label": "흉부외과",
        "journals": [
            "Journal of Thoracic and Cardiovascular Surgery",
            "Annals of Thoracic Surgery",
            "European Journal of Cardio-Thoracic Surgery",
        ],
        "conferences": ["MICCAI"],
        "keywords": ["thoracic surgery", "postoperative complication", "clinical outcome"],
    },
    "cardiology": {
        "label": "순환기내과",
        "journals": [
            "Journal of the American College of Cardiology",
            "European Heart Journal",
            "Circulation",
        ],
        "conferences": ["CinC", "MICCAI"],
        "keywords": ["cardiology", "echocardiography", "electrocardiogram"],
    },
    "oncology": {
        "label": "종양내과",
        "journals": [
            "Journal of Clinical Oncology",
            "The Lancet Oncology",
            "Annals of Oncology",
        ],
        "conferences": ["ASCO", "MICCAI"],
        "keywords": ["oncology", "survival prediction", "treatment response"],
    },
    "emergency-icu": {
        "label": "응급·중환자의학",
        "journals": [
            "Intensive Care Medicine",
            "Critical Care",
            "Annals of Emergency Medicine",
        ],
        "conferences": ["MLHC", "NeurIPS"],
        "keywords": ["intensive care", "triage", "early warning"],
    },
    "medical-ai": {
        "label": "공통 의료 AI",
        "journals": [
            "Nature Medicine",
            "npj Digital Medicine",
            "The Lancet Digital Health",
            "NEJM AI",
        ],
        "conferences": ["MICCAI", "NeurIPS", "ICLR", "CVPR"],
        "keywords": ["clinical AI", "external validation", "healthcare"],
    },
}

CONFERENCE_HINTS = {"MICCAI", "IPMI", "MIDL", "CVPR", "NEURIPS", "ICLR", "ICML", "MLHC", "CINC", "ASCO"}
ATOM_NS = {"atom": "http://www.w3.org/2005/Atom", "arxiv": "http://arxiv.org/schemas/atom"}


def _dedup_keep_order(items: list[str]) -> list[str]:
    seen: set[str] = set()
    out: list[str] = []
    for item in items:
        clean = str(item).strip()
        key = clean.lower()
        if clean and key not in seen:
            seen.add(key)
            out.append(clean)
    return out


def _match_preset_key(specialty: str) -> str:
    raw = (specialty or "").strip().lower()
    if raw in SPECIALTY_PRESETS:
        return raw
    if any(k in raw for k in ("영상", "radiol", "cxr", "x-ray", "흉부 x선")):
        return "radiology"
    if any(k in raw for k in ("흉부외", "thoracic", "surgery", "수술")):
        return "thoracic-surgery"
    if any(k in raw for k in ("순환", "심장", "cardio", "ecg")):
        return "cardiology"
    if any(k in raw for k in ("종양", "암", "oncol")):
        return "oncology"
    if any(k in raw for k in ("응급", "중환", "icu", "emergen")):
        return "emergency-icu"
    return "medical-ai"


def resolve_search_plan(config: dict) -> dict:
    """진료과 프리셋과 의료진이 추가한 학술지·학회·키워드를 합쳐 검색 계획을 만든다."""
    preset_key = config.get("preset") or _match_preset_key(config.get("specialty", ""))
    preset = SPECIALTY_PRESETS.get(preset_key, SPECIALTY_PRESETS["medical-ai"])

    raw_venues = list(preset["journals"]) + list(config.get("venues") or []) + list(config.get("extra_venues") or [])
    journals: list[str] = []
    conferences: list[str] = list(preset["conferences"]) + list(config.get("conferences") or []) + list(config.get("extra_conferences") or [])
    for v in raw_venues:
        clean = str(v).strip()
        if clean.upper() in CONFERENCE_HINTS:
            conferences.append(clean)
        elif clean:
            journals.append(clean)

    keywords = (
        list(config.get("keywords") or [])
        + list(config.get("extra_keywords") or [])
        + list(preset["keywords"])
    )
    return {
        "preset": preset_key,
        "specialty": config.get("specialty") or preset["label"],
        "journals": _dedup_keep_order(journals),
        "conferences": _dedup_keep_order(conferences),
        "keywords": _dedup_keep_order(keywords),
    }


def _reconstruct_abstract(inv_index: dict | None) -> str:
    if not isinstance(inv_index, dict) or not inv_index:
        return ""
    pairs: list[tuple[int, str]] = []
    for word, positions in inv_index.items():
        if isinstance(positions, list):
            for pos in positions:
                pairs.append((int(pos), str(word)))
    pairs.sort(key=lambda x: x[0])
    return " ".join(w for _, w in pairs)


def parse_openalex_response(payload: dict, *, relevance_hint: str = "") -> list[dict]:
    """OpenAlex JSON 응답을 표준 후보 논문 목록으로 변환한다."""
    out: list[dict] = []
    for item in payload.get("results") or []:
        title = (item.get("display_name") or item.get("title") or "").strip()
        if not title:
            continue
        oid = str(item.get("id") or "").rsplit("/", 1)[-1]
        doi = item.get("doi") or item.get("id") or ""
        loc = item.get("primary_location") or {}
        src = loc.get("source") or {}
        venue = (src.get("display_name") or "OpenAlex").strip()
        year = item.get("publication_year")
        authors = [
            ((a.get("author") or {}).get("display_name") or "").strip()
            for a in (item.get("authorships") or [])[:5]
        ]
        abstract = _reconstruct_abstract(item.get("abstract_inverted_index"))
        out.append({
            "id": f"openalex:{oid}" if oid else f"openalex:{len(out) + 1}",
            "title": title,
            "authors": [a for a in authors if a],
            "venue": venue,
            "year": year,
            "source": "OpenAlex",
            "url": doi,
            "abstract": abstract[:1500],
            "relevance": relevance_hint or f"{venue} 게재 논문으로 우리 데이터와 비교 관점 검토 후보",
        })
    return out


def parse_arxiv_response(xml_text: str, *, conferences: list[str], relevance_hint: str = "") -> list[dict]:
    """arXiv Atom XML 응답을 표준 후보 논문 목록으로 변환한다."""
    root = ET.fromstring(xml_text)
    conf_upper = [c.upper() for c in conferences]
    out: list[dict] = []
    for entry in root.findall("atom:entry", ATOM_NS):
        title = re.sub(r"\s+", " ", (entry.findtext("atom:title", "", ATOM_NS) or "")).strip()
        if not title:
            continue
        raw_id = (entry.findtext("atom:id", "", ATOM_NS) or "").strip()
        aid = raw_id.rsplit("/", 1)[-1]
        published = (entry.findtext("atom:published", "", ATOM_NS) or "").strip()
        year = int(published[:4]) if len(published) >= 4 and published[:4].isdigit() else None
        abstract = re.sub(r"\s+", " ", (entry.findtext("atom:summary", "", ATOM_NS) or "")).strip()
        comment = (entry.findtext("arxiv:comment", "", ATOM_NS) or "").strip()
        authors = [
            (a.findtext("atom:name", "", ATOM_NS) or "").strip()
            for a in entry.findall("atom:author", ATOM_NS)[:5]
        ]
        matched_conf = next((c for c in conf_upper if c in comment.upper()), "")
        venue = matched_conf or "arXiv"
        out.append({
            "id": f"arxiv:{aid}" if aid else f"arxiv:{len(out) + 1}",
            "title": title,
            "authors": [a for a in authors if a],
            "venue": venue,
            "year": year,
            "source": "arXiv",
            "url": raw_id,
            "abstract": abstract[:1500],
            "relevance": relevance_hint or f"{venue} 학회/프리프린트 후보로 방법론 및 재현 요건 검토 대상",
        })
    return out


def _http_get(url: str, timeout: int = 20) -> str:
    req = urllib.request.Request(
        url,
        headers={"User-Agent": "medical-sdlc-build-together/1.0 (+https://github.com)"},
    )
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return resp.read().decode("utf-8", errors="replace")


def fetch_openalex(query: str, *, limit: int = 15, timeout: int = 20) -> list[dict]:
    params = urllib.parse.urlencode({
        "search": query,
        "per-page": str(max(1, min(limit, 50))),
        "sort": "publication_date:desc",
    })
    raw = _http_get(f"https://api.openalex.org/works?{params}", timeout=timeout)
    return parse_openalex_response(json.loads(raw))


def fetch_arxiv(query: str, *, conferences: list[str], limit: int = 10, timeout: int = 20) -> list[dict]:
    terms = [f'all:"{query}"']
    if conferences:
        conf_clause = " OR ".join(f'co:"{c}"' for c in conferences[:4])
        search_q = f"({terms[0]}) AND ({conf_clause})"
    else:
        search_q = terms[0]
    params = urllib.parse.urlencode({
        "search_query": search_q,
        "start": "0",
        "max_results": str(max(1, min(limit, 30))),
        "sortBy": "submittedDate",
        "sortOrder": "descending",
    })
    raw = _http_get(f"https://export.arxiv.org/api/query?{params}", timeout=timeout)
    return parse_arxiv_response(raw, conferences=conferences)


def _norm_title(title: str) -> str:
    return re.sub(r"[^a-z0-9가-힣]+", "", title.lower())


def collect_papers(
    config: dict,
    *,
    limit: int = 20,
    timeout: int = 20,
    openalex_fn=fetch_openalex,
    arxiv_fn=fetch_arxiv,
) -> dict:
    """학술지(OpenAlex)와 학회(arXiv)를 함께 조회해 중복을 제거한 candidates.json 문서를 반환한다."""
    plan = resolve_search_plan(config)
    query = " ".join(plan["keywords"][:3])
    candidates: list[dict] = []
    sources_used: list[str] = []
    warnings: list[str] = []

    try:
        oa_items = openalex_fn(query, limit=limit, timeout=timeout)
        candidates.extend(oa_items)
        sources_used.append("OpenAlex")
    except Exception as exc:
        warnings.append(f"OpenAlex 조회 실패: {exc}")

    if plan["conferences"]:
        try:
            ax_items = arxiv_fn(query, conferences=plan["conferences"], limit=max(5, limit // 2), timeout=timeout)
            candidates.extend(ax_items)
            sources_used.append("arXiv")
        except Exception as exc:
            warnings.append(f"arXiv 조회 실패: {exc}")

    deduped: list[dict] = []
    seen_titles: set[str] = set()
    for item in candidates:
        key = _norm_title(item.get("title") or "")
        if key and key not in seen_titles:
            seen_titles.add(key)
            deduped.append(item)

    return {
        "generated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "preset": plan["preset"],
        "specialty": plan["specialty"],
        "source": " + ".join(sources_used) if sources_used else "조회 실패",
        "venues": _dedup_keep_order(plan["journals"] + plan["conferences"]),
        "query": query,
        "warnings": warnings,
        "candidates": deduped[:limit],
    }
