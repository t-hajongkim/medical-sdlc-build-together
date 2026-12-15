"""선택 논문 딥리서치(paper-dive.json) 만들기와 검사.

Run은 먼저 자리 표시본(generated_by=placeholder)을 만든다. 공개 초록과 후보 목록만 옮긴다.
그 뒤 AI 딥리서치 워크플로(research-deep-dive)가 같은 파일을 ELI5 6단계로 채운다
(generated_by=ai-deep-dive). 두 경우 모두 이 모듈의 validate_dive 로 형식을 확인한다.
"""
import json
import re
from datetime import datetime, timezone
from pathlib import Path

import jsonschema

SCHEMA_PATH = Path(__file__).resolve().parents[1] / "contracts" / "paper-dive.schema.json"
INTRO_MAX_CHARS = 320

DEFAULT_DIFFS = [
    {"ok": True, "text": "승인된 요약표와 비교 그룹 열을 보유함"},
    {"ok": False, "text": "원본 영상 픽셀 또는 전문의 확정 정답 라벨 추가 확인 필요"},
]
DEFAULT_REQUIREMENTS = [
    "비식별 원천 데이터 추가 열 확인",
    "전문의 검증 라벨 확보",
    "필요 시 Azure AI Foundry 추론 환경 연결",
]


class PaperDiveError(ValueError):
    pass


def _load_candidates(rec_root: Path) -> list[dict]:
    if not rec_root.is_dir():
        return []
    for cf in sorted(rec_root.rglob("candidates.json"), reverse=True):
        try:
            items = json.loads(cf.read_text(encoding="utf-8")).get("candidates") or []
        except (OSError, ValueError):
            continue
        if items:
            return [it for it in items if isinstance(it, dict)]
    return []


def _matches(item: dict, ref: str) -> bool:
    return bool(ref) and ref in (item.get("title", ""), item.get("url", ""), item.get("id", ""))


def intro_of(item: dict) -> str:
    """후보 논문의 Introduction 수준 소개: 초록 앞 문장들, 없으면 관련성 설명."""
    text = (item.get("abstract") or "").strip()
    if text:
        sentences = re.split(r"(?<=[.!?。])\s+", text)
        out = ""
        for s in sentences:
            if out and len(out) + len(s) + 1 > INTRO_MAX_CHARS:
                break
            out = f"{out} {s}".strip()
        return out[:INTRO_MAX_CHARS]
    return (item.get("relevance") or item.get("takeaway") or "공개 초록이 없어 소개를 만들지 못했습니다.").strip()


def build_placeholder(issue_number: int, reference: str, rec_root: str | Path = "research/recommended") -> dict:
    candidates = _load_candidates(Path(rec_root))
    matched = next((it for it in candidates if _matches(it, reference)), {})
    others = [it for it in candidates if it is not matched]
    return {
        "issue_number": issue_number,
        "generated_by": "placeholder",
        "generated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "title": matched.get("title") or reference or "선택 논문",
        "authors": matched.get("authors") or [],
        "venue": matched.get("venue") or "",
        "year": matched.get("year") or "",
        "url": matched.get("url") or "",
        "abstract": matched.get("abstract") or "",
        "scope": "공개 초록과 승인 요약표 기준 (AI 딥리서치 실행 전)",
        "summary": matched.get("relevance")
        or "우리 모델과 승인 집계 결과를 나란히 두고, 선택 논문을 우리 데이터에 적용하기 위해 추가로 필요한 요건을 정리했습니다.",
        "diffs": DEFAULT_DIFFS,
        "requirements": DEFAULT_REQUIREMENTS,
        "other_candidates": [
            {
                "id": it.get("id", ""),
                "title": it.get("title", ""),
                "venue": it.get("venue", ""),
                "year": it.get("year", ""),
                "url": it.get("url", ""),
                "intro": intro_of(it),
            }
            for it in others
            if it.get("title")
        ],
    }


def validate_dive(doc: dict) -> list[str]:
    validator = jsonschema.Draft202012Validator(json.loads(SCHEMA_PATH.read_text(encoding="utf-8")))
    problems = []
    for err in sorted(validator.iter_errors(doc), key=lambda e: list(e.path)):
        where = "/".join(str(p) for p in err.path) or "(최상위)"
        problems.append(f"{where}: {err.message}")
    return problems


def write_placeholder(issue_dir: str | Path, rec_root: str | Path = "research/recommended") -> Path:
    base = Path(issue_dir)
    plan_path = base / "plan.json"
    plan = json.loads(plan_path.read_text(encoding="utf-8")) if plan_path.is_file() else {}
    num = plan.get("issue_number")
    if not isinstance(num, int):
        try:
            num = int(base.name)
        except ValueError as error:
            raise PaperDiveError(f"이슈 번호를 알 수 없습니다: {base}") from error
    doc = build_placeholder(num, plan.get("reference_paper", ""), rec_root)
    problems = validate_dive(doc)
    if problems:
        raise PaperDiveError("paper-dive 자리 표시본 형식 오류:\n" + "\n".join(problems))
    out = base / "paper-dive.json"
    out.write_text(json.dumps(doc, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return out
