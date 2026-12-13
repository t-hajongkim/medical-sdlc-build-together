"""STEP 06 Private 아티팩트 리포트 묶음 생성기 (고정 부품).

analysis/<이슈 번호>/ 에 모인 단계별 산출물(plan, analysis, verification, execution-result)을
검사하고, Private 레포에서 GitHub Actions 아티팩트로 안전하게 내려받을 수 있는
요약 리포트(report.md, index.html)와 manifest.json 묶음을 만든다.
"""
import html
import json
import os
import re
import shutil
from datetime import datetime, timezone
from pathlib import Path

from harness.core.checks import VALUE_PATTERNS
from harness.core.spec import ROOT

BUNDLE_FILES = (
    "data-profile.json",
    "recommendation.json",
    "candidates.json",
    "plan.json",
    "analysis.json",
    "paper-dive.json",
    "verification.json",
    "execution-result.json",
)
TEMPLATE_PATH = ROOT / "site" / "dashboard.template.html"


class BundleError(Exception):
    """아티팩트 묶음 생성 중 필수 파일 누락 또는 식별자 노출 위험을 발견함."""


def scan_for_identifiers(text: str) -> list[str]:
    """포장 직전 텍스트에 주민번호·전화번호·이메일 패턴이 섞였는지 최종 검사한다."""
    return [label for label, pat in VALUE_PATTERNS.items() if re.search(pat, text)]


def _read_optional_json(path: Path) -> dict | None:
    if not path.is_file():
        return None
    raw = path.read_text(encoding="utf-8")
    hits = scan_for_identifiers(raw)
    if hits:
        raise BundleError(
            f"{path.name} 에서 식별 정보 의심 패턴({', '.join(hits)})이 발견되어 묶음 생성을 중단합니다."
        )
    return json.loads(raw)


def render_report_markdown(issue_dir: Path, docs: dict[str, dict]) -> str:
    """의료진이 바로 읽을 수 있는 통합 요약 Markdown 리포트를 만든다."""
    lines = [f"# 연구 결과 아티팩트 리포트 ({issue_dir.name})", ""]
    plan = docs.get("plan.json")
    if plan:
        lines += [
            "## 1. 임상 질문과 한계 (STEP 03)",
            f"- 질문: {plan.get('research_question', '—')}",
            f"- 기록 단위: {plan.get('record_unit', '—')}",
            "- 결론 낼 수 없는 한계:",
        ] + [f"  - {x}" for x in plan.get("cannot_conclude", [])] + [""]

    analysis = docs.get("analysis.json")
    if analysis:
        lines += [
            "## 2. 사전 분석 판정 (STEP 04a)",
            f"- 판정: **{analysis.get('verdict', '—')}** ({analysis.get('verdict_reason', '')})",
            f"- 소규모 칸 숨김 기준: `<{analysis.get('suppressed_below', '?')}`",
            "",
        ]

    verif = docs.get("verification.json")
    if verif:
        state = "통과" if verif.get("passed") else "보류"
        lines += [
            "## 3. 독립 검증 (STEP 04b)",
            f"- 결과: **{state}** (항목 {len(verif.get('checks', []))}건)",
            "",
        ]

    res = docs.get("execution-result.json")
    if res:
        lines += [
            "## 4. 모델 실행과 평가 (STEP 05~06)",
            f"- 상태: **{res.get('status', '—')}** / 실행 환경: `{res.get('runtime', '—')}`",
            f"- 전달 방식: `{res.get('delivery', 'artifact')}`",
        ]
        if res.get("capability_guidance"):
            lines.append(f"- 환경 안내: {res['capability_guidance']}")
        if res.get("conditions"):
            lines += ["", "| 조건 | 표본 수 | 지표 |", "|---|---|---|"]
            for c in res["conditions"]:
                m_txt = ", ".join(f"{k}={v}" for k, v in c.get("metrics", {}).items())
                lines.append(f"| {c['name']} | {c['n_records']} | {m_txt} |")
        lines += ["", "- 해석 한계:"] + [f"  - {x}" for x in res.get("limitations", [])]
    return "\n".join(lines) + "\n"


def render_report_html(title: str, markdown_text: str) -> str:
    """오프라인 아티팩트 압축 해제 후 브라우저로 바로 여는 단일 HTML."""
    escaped = html.escape(markdown_text)
    return (
        "<!DOCTYPE html><html lang='ko'><head><meta charset='UTF-8'>"
        f"<title>{html.escape(title)}</title>"
        "<style>body{font-family:-apple-system,BlinkMacSystemFont,'Segoe UI','Malgun Gothic',sans-serif;"
        "max-width:860px;margin:24px auto;padding:0 16px;line-height:1.6;color:#1f2328;}"
        "pre{white-space:pre-wrap;background:#f6f8fa;border:1px solid #d0d7de;padding:18px;border-radius:8px;}"
        "</style></head><body>"
        f"<h1>{html.escape(title)}</h1><pre>{escaped}</pre></body></html>\n"
    )


def detect_modality(docs: dict[str, dict]) -> str:
    """산출물에서 영상(image)인지 CSV 테이블(tabular)인지 자동 판별한다."""
    ex = docs.get("execution-result.json") or {}
    if ex.get("modality") in ("image", "tabular"):
        return ex["modality"]
    if (ex.get("visuals") or {}).get("images"):
        return "image"
    prof = docs.get("data-profile.json") or {}
    for col in prof.get("columns", []):
        if col.get("role") == "image" or col.get("withheld") == "image":
            return "image"
    return "tabular"


def _auto_find_profile(src: Path, explicit: str | Path | None) -> Path | None:
    candidates = []
    if explicit:
        candidates.append(Path(explicit))
    candidates += [
        src.parent / "_profile" / "data-profile.json",
        ROOT / "research" / "analysis" / "_profile" / "data-profile.json",
    ]
    for p in candidates:
        if p.is_file():
            return p
    return None


def _auto_find_recommendations(src: Path, recommended_dir: str | Path | None) -> dict | None:
    """research/recommended/ 아래 최신 candidates.json 또는 paper.json 묶음을 자동 수집한다."""
    search_dirs = []
    if recommended_dir:
        search_dirs.append(Path(recommended_dir))
    search_dirs += [
        src.parent.parent / "recommended",
        ROOT / "research" / "recommended",
    ]
    for rdir in search_dirs:
        if not rdir.is_dir():
            continue
        cand_files = sorted(rdir.rglob("candidates.json"), reverse=True)
        for cf in cand_files:
            doc = _read_optional_json(cf)
            if doc is not None:
                return doc
        paper_files = sorted(rdir.rglob("paper.json"), reverse=True)
        if paper_files:
            papers = []
            for pf in paper_files:
                item = _read_optional_json(pf)
                if item is not None:
                    papers.append(item)
            if papers:
                return {"specialty": "추천 논문", "venues": [], "candidates": papers}
    return None


def render_dashboard_html(
    title: str,
    docs: dict[str, dict],
    manifest: dict,
    *,
    modality: str | None = None,
    figure_svg: str = "",
    template_path: Path = TEMPLATE_PATH,
) -> str:
    """site/dashboard.template.html 에 JSON 페이로드를 주입해 오프라인 단일 대시보드를 만든다."""
    tpl = template_path
    if os.name == "nt" and len(str(tpl)) >= 250:
        tpl = Path("\\\\?\\" + str(tpl))
    payload = {
        "title": title,
        "modality": modality or detect_modality(docs),
        "docs": docs,
        "manifest": manifest,
        "figure_svg": figure_svg,
    }
    serialized = json.dumps(payload, ensure_ascii=False).replace("</", "<\\/")
    return tpl.read_text(encoding="utf-8").replace("__PAYLOAD__", serialized, 1)


def create_bundle(
    issue_dir: str | Path,
    out_dir: str | Path,
    *,
    generated_at: str | None = None,
    profile_path: str | Path | None = None,
    recommended_dir: str | Path | None = None,
    modality: str | None = None,
) -> dict:
    """analysis/<이슈>/ 산출물과 승인 요약표·후보 논문을 자동 수집해 Private 아티팩트 묶음을 생성한다."""
    src = Path(issue_dir)
    if not src.is_dir():
        raise BundleError(f"연구 산출물 폴더를 찾을 수 없습니다: {issue_dir}")

    docs: dict[str, dict] = {}
    for fname in BUNDLE_FILES:
        doc = _read_optional_json(src / fname)
        if doc is not None:
            docs[fname] = doc

    if "candidates.json" in docs and "recommendation.json" not in docs:
        docs["recommendation.json"] = docs["candidates.json"]

    if "data-profile.json" not in docs:
        found_prof = _auto_find_profile(src, profile_path)
        if found_prof is not None:
            prof = _read_optional_json(found_prof)
            if prof is not None:
                docs["data-profile.json"] = prof

    if "recommendation.json" not in docs:
        rec = _auto_find_recommendations(src, recommended_dir)
        if rec is not None:
            docs["recommendation.json"] = rec

    figure_svg = ""
    fig_path = src / "figure.svg"
    if fig_path.is_file():
        raw_svg = fig_path.read_text(encoding="utf-8")
        hits = scan_for_identifiers(raw_svg)
        if hits:
            raise BundleError(f"figure.svg 에서 식별 정보 의심 패턴({', '.join(hits)})이 발견되었습니다.")
        figure_svg = raw_svg

    if not docs:
        raise BundleError(f"묶을 산출물 JSON 파일이 없습니다: {issue_dir}")

    dest = Path(out_dir)
    dest.mkdir(parents=True, exist_ok=True)
    for fname in docs:
        src_file = src / fname
        if src_file.is_file():
            shutil.copy2(src_file, dest / fname)
        else:
            (dest / fname).write_text(json.dumps(docs[fname], ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    if figure_svg:
        (dest / "figure.svg").write_text(figure_svg, encoding="utf-8")

    detected_modality = modality or detect_modality(docs)
    extra = ["figure.svg"] if figure_svg else []
    manifest = {
        "source_dir": str(src.name),
        "generated_at": generated_at or datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "delivery": "artifact",
        "modality": detected_modality,
        "included_files": sorted(list(docs.keys()) + extra + ["report.md", "index.html"]),
    }

    md = render_report_markdown(src, docs)
    (dest / "report.md").write_text(md, encoding="utf-8")
    (dest / "index.html").write_text(
        render_dashboard_html(
            f"연구 결과 ({src.name})",
            docs,
            manifest,
            modality=detected_modality,
            figure_svg=figure_svg,
        ),
        encoding="utf-8",
    )
    (dest / "manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return manifest
