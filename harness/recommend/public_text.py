"""선택 논문의 공개 식별자만으로 임시 근거 단위를 만든다."""
import hashlib
import json
import re
import subprocess
import sys
import unicodedata
import xml.etree.ElementTree as ET
from http.client import HTTPException
from pathlib import Path
from urllib.parse import urlencode
from urllib.error import HTTPError
from urllib.request import HTTPRedirectHandler, build_opener


class PublicRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        if req.full_url.startswith("https://journals.plos.org/") and newurl.startswith(
                "https://plos-corpus-prod.storage.googleapis.com/10.1371/"):
            return super().redirect_request(req, fp, code, msg, headers, newurl)
        return None


def fetch(url, limit=8_000_000):
    with build_opener(PublicRedirect()).open(url, timeout=15) as response:
        body = response.read(limit + 1)
    if len(body) > limit:
        raise ValueError("원문 크기 제한 초과")
    return body


def plain(node):
    return " ".join("".join(node.itertext()).split()) if node is not None else ""


def title_key(title: str) -> str:
    return " ".join(unicodedata.normalize("NFKC", title).casefold().split())


def _official_record(kind: str, identifier: str) -> tuple[str, str, str] | None:
    if kind == "openalex":
        work = json.loads(fetch("https://api.openalex.org/works/" + identifier))
        return (work["id"].removeprefix("https://openalex.org/"),
                work.get("display_name") or work["title"], work.get("doi") or "")
    if kind == "pubmed":
        query = urlencode({"db": "pubmed", "id": identifier, "retmode": "xml"})
        root = ET.fromstring(fetch("https://eutils.ncbi.nlm.nih.gov/entrez/eutils/efetch.fcgi?" + query))
        if root.tag != "PubmedArticleSet" or root.find(".//ERROR") is not None:
            raise ValueError("PubMed")
        record = root.find("PubmedArticle/MedlineCitation")
        if record is None:
            return None
        return record.findtext("PMID", ""), plain(record.find("Article/ArticleTitle")), ""
    query = urlencode({"id_list": identifier})
    root = ET.fromstring(fetch("https://export.arxiv.org/api/query?" + query))
    ns = "{http://www.w3.org/2005/Atom}"
    if root.tag != ns + "feed":
        raise ValueError("arXiv")
    entry = root.find(ns + "entry")
    if entry is None:
        return None
    match = re.fullmatch(r"https?://arxiv\.org/abs/(.+)", entry.findtext(ns + "id", ""))
    if not match:
        raise ValueError("arXiv")
    return match[1], plain(entry.find(ns + "title")), ""


def verify_identity(paper: dict) -> None:
    """선택 시 공식 서비스에 공개 ID만 보내고, AI 응답이 아닌 검색 제목과 대조한다."""
    kind, _, identifier = paper["id"].partition(":")
    formats = {"openalex": r"W[0-9]+", "pubmed": r"[0-9]+",
               "arxiv": r"(?:[0-9]{4}\.[0-9]{4,5}|[a-zA-Z.-]+/[0-9]{7})(?:v[0-9]+)?"}
    missing = "공식 출처에서 선택한 논문 ID를 찾지 못했습니다."
    unavailable = "공식 논문 정보 조회가 불가능합니다. 잠시 후 다시 시도하세요."
    if kind not in formats or not re.fullmatch(formats[kind], identifier):
        raise ValueError(missing)
    try:
        record = _official_record(kind, identifier)
    except HTTPError as error:
        raise ValueError(missing if error.code == 404 else unavailable) from None
    except (OSError, HTTPException, ET.ParseError, ValueError, KeyError, TypeError, AttributeError):
        raise ValueError(unavailable) from None
    if record is None:
        raise ValueError(missing)
    found, title, doi = record
    if not found or not isinstance(title, str) or not title.strip():
        raise ValueError(unavailable)
    if kind == "arxiv" and not re.search(r"v\d+$", identifier):
        found = re.sub(r"v\d+$", "", found)
    if found != identifier:
        raise ValueError(missing)
    if kind == "openalex" and paper["url"].startswith("https://doi.org/") and (
            not isinstance(doi, str) or doi.casefold() != paper["url"].casefold()):
        raise ValueError("공식 논문 ID와 선택한 DOI 링크가 다릅니다.")
    if title_key(title) != title_key(paper["title"]):
        raise ValueError("공식 논문 제목과 검색한 제목이 다릅니다.")


def jats(raw, doi, pmid):
    if b"<!ENTITY" in raw.upper():
        raise ValueError("외부 엔터티를 허용하지 않습니다.")
    root = ET.fromstring(raw)
    ids = {n.get("pub-id-type"): plain(n).lower() for n in root.findall("./front/article-meta/article-id")}
    if not ((doi and ids.get("doi") == doi) or (pmid and ids.get("pmid") == pmid)):
        raise ValueError("원문 식별자 불일치")
    units = {}
    for index, sec in enumerate(root.findall("./body//sec"), 1):
        name = plain(sec.find("title"))
        if name.lower().startswith(("supporting", "supplement", "acknowledg")):
            continue
        paragraphs = [plain(p) for p in sec.findall("p")]
        if paragraphs:
            units[f"Section {index}: {name}"] = " ".join(paragraphs)
    for tag in ("fig", "table-wrap"):
        for item in root.findall(f"./body//{tag}"):
            label = plain(item.find("label")).rstrip(".")
            if label:
                rows = [" | ".join(plain(c) for c in row) for row in item.findall(".//tr")]
                units[label] = " ".join([plain(item.find("caption")), *rows])
    return units


def resolve(url):
    arxiv = re.fullmatch(r"https://arxiv.org/(?:abs|pdf)/(\d{4}\.\d{4,5}(?:v\d+)?)(?:\.pdf)?", url)
    if arxiv:
        pdf = f"https://arxiv.org/pdf/{arxiv[1]}"
        script = """import io, json, sys
from pypdf import PdfReader
pages = PdfReader(io.BytesIO(sys.stdin.buffer.read())).pages
print(json.dumps({f'Page {i}': ' '.join(page.extract_text().split())[:12000]
                  for i, page in enumerate(pages[:30], 1)}))
"""
        text = subprocess.run([sys.executable, "-I", "-c", script], input=fetch(pdf, 20_971_520),
                              capture_output=True, timeout=45, check=True)
        return pdf, json.loads(text.stdout)
    work = re.fullmatch(r"https://openalex.org/(W\d+)/?", url)
    if work:
        meta = json.loads(fetch(f"https://api.openalex.org/works/{work[1]}"))
        if meta.get("id") != url.rstrip("/"):
            raise ValueError("OpenAlex 식별자 불일치")
        url = meta.get("doi") or ""
    match = re.fullmatch(r"https://doi.org/(10\.\d{4,9}/[a-zA-Z0-9._;()/-]+)", url)
    pubmed = re.fullmatch(r"https://pubmed.ncbi.nlm.nih.gov/(\d+)/?", url)
    doi = match[1].lower() if match else ""
    pmid = pubmed[1] if pubmed else ""
    if doi.startswith("10.1371/"):
        journal = re.fullmatch(r"10\.1371/journal\.(pmed|pone|pgen|pcbi|ppat|pbio|pntd)\.\d+", doi)
        if journal:
            slug = dict(pmed="medicine", pone="one", pgen="genetics", pcbi="compbiol",
                        ppat="pathogens", pbio="biology", pntd="ntds")[journal[1]]
            base = f"https://journals.plos.org/plos{slug}/article"
            raw = fetch(f"{base}/file?id={doi}&type=manuscript")
            return f"{base}?id={doi}", jats(raw, doi, "")
    if not (doi or pmid):
        raise ValueError("지원하는 공개 원문 식별자가 없습니다.")
    query = f'DOI:"{doi}"' if doi else f"EXT_ID:{pmid} AND SRC:MED"
    base = "https://www.ebi.ac.uk/europepmc/webservices/rest"
    hits = json.loads(fetch(f"{base}/search?"+urlencode({"query": query, "format": "json"})))
    for hit in hits["resultList"]["result"]:
        pmc = hit.get("pmcid", "")
        if hit.get("isOpenAccess") == "Y" and re.fullmatch(r"PMC\d+", pmc):
            return f"https://pmc.ncbi.nlm.nih.gov/articles/{pmc}/", jats(fetch(f"{base}/{pmc}/fullTextXML"), doi, pmid)
    raise ValueError("공개 이용 가능한 원문 없음")


def abstract_only(paper):
    return {"url": paper["url"], "units": {"Abstract": " ".join(paper["abstract"].split())}}


def acquire(paper):
    from harness.core.bundle import scan_for_identifiers

    source = abstract_only(paper)
    try:
        url, units = resolve(paper["url"])
        remaining = 100_000
        for name, text in units.items():
            if not text or scan_for_identifiers(name + " " + text) or len(text) > remaining:
                continue
            source["units"][name] = text
            remaining -= len(text)
        if len(source["units"]) < 3 or not any(k.startswith(("Section ", "Page ")) for k in source["units"]):
            raise ValueError("열람 가능한 본문 없음")
        source["url"] = url
        return source
    except (OSError, HTTPException, ET.ParseError, ValueError, KeyError, TypeError, subprocess.SubprocessError) as error:
        print(f"::warning::공개 원문 확인 불가 ({type(error).__name__}). 초록 기반 제한 분석으로 표시합니다.", file=sys.stderr)
        return abstract_only(paper)


def source_id(url: str) -> str:
    return hashlib.sha256(url.encode()).hexdigest()


if __name__ == "__main__":
    doc = json.loads(Path(sys.argv[1]).read_bytes())
    source = acquire(doc)
    print(json.dumps(source | {"source_id": source_id(source["url"])}, ensure_ascii=False))
