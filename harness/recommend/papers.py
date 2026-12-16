"""공개 문헌 검색과 날짜별 추천 이력."""
import json
import re
import time
import unicodedata
import xml.etree.ElementTree as ET
from datetime import datetime, timezone
from http.client import HTTPException
from itertools import zip_longest
from pathlib import Path
from urllib.parse import urlencode, unquote, urlsplit

from harness.core.papers import (
    ATOM_NS, SPECIALTY_PRESETS, _dedup_keep_order, _http_get, parse_arxiv_response, parse_openalex_response,
    resolve_search_plan as preset_plan,
)


def resolve_search_plan(config: dict) -> dict:
    specialty = config.get("specialty") or ""
    preset = config.get("preset")
    if not isinstance(specialty, str) or re.search(r'[\x00-\x1f"$`\\]', specialty):
        raise ValueError("검색 분야는 한 줄의 공개 명칭으로 입력하세요.")
    if preset != "custom":
        if "search_sources" in config or "specialty_en" in config or (preset and preset not in SPECIALTY_PRESETS):
            raise ValueError("검색 설정을 확인하세요. 새 분야는 preset: custom으로 지정하세요.")
        if specialty and (not preset or preset == "medical-ai"):
            aliases = {v["label"].lower(): k for k, v in SPECIALTY_PRESETS.items()}
            aliases.update({"영상의학": "radiology", "cxr": "radiology", "흉부 x선": "radiology",
                            "thoracic surgery": "thoracic-surgery", "심장내과": "cardiology",
                            "응급의학과": "emergency-icu", "중환자의학": "emergency-icu", "medical ai": "medical-ai"})
            key = specialty.strip().lower()
            resolved = aliases.get(key, key)
            if resolved not in SPECIALTY_PRESETS or (preset and resolved != preset):
                raise ValueError("검색 분야 미등록: Builder에서 분야별 공개 근거와 검색 목록을 확인하세요.")
            preset = resolved
        return preset_plan(config | {"preset": preset})

    english = config.get("specialty_en")
    if not specialty.strip() or not isinstance(english, str) or not re.search("[A-Za-z]", english):
        raise ValueError("검색 분야명과 확인한 영문명이 필요합니다.")
    plan = {"specialty": specialty.strip(), "preset": "custom"}
    sources = config.get("search_sources")
    terms = [english]
    for key, field in (("venues", "journals"), ("conferences", "conferences"), ("keywords", "keywords")):
        values = []
        for name in (key, "extra_" + key):
            entries = config.get(name, [])
            if not isinstance(entries, list) or any(not isinstance(s, str) or not s.strip() or
                                                    re.search(r'[\x00-\x1f"]', s) for s in entries):
                raise ValueError(f"검색 설정 {name}: 비어 있지 않은 명칭 목록이 필요합니다.")
            values.extend(entries)
        if not values:
            raise ValueError(f"검색 설정 {key}: 공개 근거를 확인한 후보가 없습니다. Builder에서 확인하세요.")
        plan[field] = _dedup_keep_order(values)
        terms.extend(plan[field])
    for term in terms:
        url = sources.get(term) if isinstance(sources, dict) else None
        if not isinstance(url, str) or not re.fullmatch(r"https://[^\s]+", url) or not urlsplit(url).hostname:
            raise ValueError("검색 근거 누락: 영문명과 각 학술지·학회·키워드의 공개 출처를 Builder에서 확인하세요.")
    return plan


def _norm(value: str) -> str:
    return "".join(ch for ch in unicodedata.normalize("NFKC", value).casefold() if ch.isalnum())


_CORRECTION_TYPES = {"erratum", "published erratum", "corrigendum", "correction",
                     "author correction", "publisher correction", "errata", "corrigenda"}
_CORRECTION_TITLE = re.compile(
    r"^[\[(]?\s*(?:(?:author|publisher)(?:['’]s)?\s+)?"
    r"(?:(?:erratum|errata|corrigendum|corrigenda)\b|correction\b"
    r"(?:\s*(?:$|[:.\])–—])|\s+-\s+|\s+to\b|\s+for\s*[:\"“]))",
    re.IGNORECASE,
)


def is_correction(item: dict) -> bool:
    types = item.get("publication_types") or []
    if isinstance(types, str):
        types = [types]
    kinds = [item.get("type"), item.get("type_crossref"), item.get("publication_type"), *types]
    if any(str(kind).strip().casefold() in _CORRECTION_TYPES for kind in kinds):
        return True
    title = unicodedata.normalize("NFKC", item.get("display_name") or item.get("title") or "").strip()
    return bool(_CORRECTION_TITLE.match(title))


def _keys(item: dict) -> set:
    identifier = (item.get("id") or "").casefold()
    if identifier.startswith("arxiv:"):
        identifier = re.sub(r"v\d+$", "", identifier)
    keys = {("id", identifier), ("title", _norm(item.get("title") or ""))}
    for field in ("doi", "url", "id"):
        match = re.search(r"10\.\d{4,9}/\S+", unquote(item.get(field) or "").casefold())
        if match:
            keys.add(("doi", match[0].rstrip("/")))
    return {key for key in keys if key[1]}


def unique(items, previous: list[dict], limit: int) -> list[dict]:
    seen = {key for item in previous for key in _keys(item)}
    result = []
    for item in items:
        keys = _keys(item)
        if keys.isdisjoint(seen):
            result.append(item)
        seen.update(keys)
        if len(result) >= limit:
            break
    return result


def history(root: Path) -> list[dict]:
    items = []
    for path in sorted(root.rglob("*.json")):
        if path.name in {"candidates.json", "paper.json", "recommendation.json"}:
            doc = json.loads(path.read_text(encoding="utf-8"))
            if path.name == "paper.json":
                items.append(doc)
            else:
                items.extend(doc["candidates"] if "candidates" in doc else doc["papers"])
    return items


def save(path: Path, doc: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    old = json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}
    batch = {k: v for k, v in doc.items() if k != "candidates"}
    batch["ids"] = [item["id"] for item in doc["candidates"]]
    combined = {**old, **doc, "candidates": old.get("candidates", old.get("papers", [])) + doc["candidates"],
                "batches": old.get("batches", []) + [batch]}
    if "review_request" not in doc:
        combined.pop("review_request", None)
    path.write_text(json.dumps(combined, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def _terms(words: list[str], prefix="", suffix="") -> str:
    clean = (word.replace('"', " ") for word in words)
    return " OR ".join(f'{prefix}"{word}"{suffix}' for word in clean)


def _openalex(plan, limit, get):
    params = urlencode({"search": _terms(plan["keywords"]), "per-page": limit,
                        "sort": "publication_date:desc", "filter": "type:article"})
    data = json.loads(get("https://api.openalex.org/works?" + params))
    if not isinstance(data["results"], list):
        raise ValueError("OpenAlex results")
    journals = {_norm(j) for j in plan["journals"]}
    items = []
    for raw in data["results"]:
        oid = (raw.get("id") or "").split("/")[-1]
        if not re.fullmatch(r"W\d+", oid) or is_correction(raw):
            continue
        parsed = parse_openalex_response({"results": [raw]})
        if parsed and _norm(parsed[0]["venue"]) in journals:
            item = parsed[0]
            item["doi"] = raw.get("doi") or ""
            if not re.fullmatch(r"https://doi\.org/10\.\d{4,9}/\S+", item["url"]):
                item["url"] = "https://openalex.org/" + oid
            items.append(item)
    return items


def _arxiv(plan, limit, get):
    topic = _terms(plan["keywords"], "all:")
    conferences = _terms(plan["conferences"], "co:")
    query = (f"({topic}) AND ({conferences})" if plan["preset"] == "custom" else
             f"({topic}) AND (({conferences}) OR cat:cs.CV OR cat:q-bio.* OR cat:eess.IV)")
    params = urlencode({"search_query": query, "max_results": limit, "sortBy": "submittedDate",
                        "sortOrder": "descending"})
    root = ET.fromstring(get("https://export.arxiv.org/api/query?" + params))
    if root.tag != "{http://www.w3.org/2005/Atom}feed":
        raise ValueError("arXiv feed")
    items = []
    for entry in root.findall("atom:entry", ATOM_NS):
        aid = entry.findtext("atom:id", "", ATOM_NS).split("/abs/")[-1]
        if not re.fullmatch(r"(?:\d{4}\.\d{4,5}|[a-zA-Z.-]+/\d{7})(?:v\d+)?", aid):
            raise ValueError("arXiv id")
        feed = ET.Element("feed")
        feed.append(entry)
        parsed = parse_arxiv_response(ET.tostring(feed), conferences=[])
        # arXiv Atom의 category는 분야라서 정정문 여부는 제목으로 판별한다.
        if not parsed or is_correction(parsed[0]):
            continue
        item = parsed[0]
        comment = entry.findtext("arxiv:comment", "", ATOM_NS)
        conf = next((c for c in plan["conferences"]
                     if re.search(rf"(?<!\w){re.escape(c)}(?!\w)", comment, re.I)), "")
        item.update(id="arxiv:" + aid, url="https://arxiv.org/abs/" + aid,
                    doi=entry.findtext("arxiv:doi", "", ATOM_NS),
                    venue="arXiv 프리프린트" + (f" ({conf} 언급, 채택 미확인)" if conf else ""),
                    relevance="프리프린트로 동료 심사 여부 확인 필요")
        items.append(item)
    return items


def _pubmed(plan, limit, get):
    base = "https://eutils.ncbi.nlm.nih.gov/entrez/eutils/"
    topic = _terms(plan["keywords"], suffix="[Title/Abstract]")
    journals = _terms(plan["journals"], suffix="[Journal]")
    params = urlencode({"db": "pubmed", "term": f"({topic}) AND ({journals})",
                        "retmode": "json", "sort": "pub date", "retmax": limit})
    result = json.loads(get(base + "esearch.fcgi?" + params))["esearchresult"]
    ids = result["idlist"]
    if not isinstance(ids, list) or result.get("errorlist", {}).get("fieldsnotfound"):
        raise ValueError("PubMed search")
    if not ids:
        return []
    time.sleep(0.35)
    params = urlencode({"db": "pubmed", "id": ",".join(ids), "retmode": "xml"})
    root = ET.fromstring(get(base + "efetch.fcgi?" + params))
    if (root.tag != "PubmedArticleSet" or root.find(".//ERROR") is not None
            or not root.findall("PubmedArticle")):
        raise ValueError("PubMed fetch")
    items = []
    for record in root.findall("PubmedArticle"):
        pmid = record.findtext("MedlineCitation/PMID", "")
        article = record.find("MedlineCitation/Article")
        if pmid not in ids or not pmid.isdigit() or article is None:
            raise ValueError("PubMed record")
        title_node = article.find("ArticleTitle")
        title = "".join(title_node.itertext()).strip() if title_node is not None else ""
        types = [node.text for node in article.findall("PublicationTypeList/PublicationType")]
        # ErratumIn은 정정문을 가리키는 원 논문이다. ErratumFor만 정정문으로 제외한다.
        erratum = record.find("MedlineCitation/CommentsCorrectionsList/CommentsCorrections[@RefType='ErratumFor']")
        if not title or erratum is not None or is_correction({"title": title, "publication_types": types}):
            continue
        year = article.findtext("Journal/JournalIssue/PubDate/Year", "")
        abstract = " ".join("".join(p.itertext()) for p in article.findall("Abstract/AbstractText"))
        items.append({
            "id": "pubmed:" + pmid, "title": title, "source": "PubMed",
            "venue": article.findtext("Journal/Title") or "PubMed",
            "year": int(year) if year.isdigit() else None,
            "authors": [a.text for a in article.findall("AuthorList/Author/LastName")[:5] if a.text],
            "doi": record.findtext(".//ArticleId[@IdType='doi']", ""),
            "url": f"https://pubmed.ncbi.nlm.nih.gov/{pmid}/", "abstract": abstract[:1500],
            "relevance": "PubMed 검색 조건 일치, 임상 적용 가능성 별도 확인 필요",
        })
    return items


def collect(config: dict, previous: list[dict], limit: int, get=_http_get) -> dict:
    if not 1 <= limit <= 20:
        raise ValueError("한 번에 1~20편을 지정하세요.")
    plan = resolve_search_plan(config)
    sources, warnings = {}, []
    for name, fetch in (("OpenAlex", _openalex), ("arXiv", _arxiv), ("PubMed", _pubmed)):
        try:
            sources[name] = fetch(plan, 100 if name == "OpenAlex" else 50, get)
        except (OSError, HTTPException, ET.ParseError, ValueError, KeyError, TypeError, AttributeError) as exc:
            warnings.append(f"{name} 조회 실패 ({type(exc).__name__})")
    rows = (item for group in zip_longest(*sources.values()) for item in group if item)
    candidates = unique(rows, previous, limit)
    if not candidates and warnings:
        raise RuntimeError("; ".join(warnings))
    return {"generated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
            "specialty": plan["specialty"], "preset": plan["preset"],
            "query": _terms(plan["keywords"]), "venues": plan["journals"] + plan["conferences"],
            "source": " + ".join(sources), "warnings": warnings, "candidates": candidates}
