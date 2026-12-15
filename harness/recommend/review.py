"""Cloud agent용 공개 입력을 만들고 후보와 대조한 검토만 반영한다."""
import argparse
import json
import re
import sys
from pathlib import Path

FIELDS = {
    "introduction": "Introduction (배경과 목표)", "reason": "추천 이유",
    "clinical": "임상 관련성", "variables": "보유 변수와 적합성",
    "model": "고정 모델과 적합성", "requirements": "추가 요건",
    "limitations": "한계", "question": "제안 연구 질문",
}
ALLOWED_COLUMNS = {"age", "sex", "view_position", "findings_label", "visit_type", "followup_no",
                   "img_width", "img_height", "pixel_spacing_x", "pixel_spacing_y", "complication"}
PENDING = "AI 미검토"
REVIEWED = "Copilot cloud agent 사전 검토"
AUTOMATIC = "gh-aw Copilot 사전 검토"
FAILURES = {
    "upload": "검토 요청 전달 실패",
    "dispatch": "검토 워크플로 호출 실패 또는 권한 없음",
    "job": "검토 작업 실패 또는 정책 차단",
    "timeout": "검토 작업 시간 초과",
    "missing": "검토 응답 파일 없음",
    "invalid": "응답 형식 또는 후보 ID·출처 검증 실패",
}


def context(config: dict, profile: dict, items: list[dict]) -> dict:
    fixed = config.get("fixed_model") or {}
    columns = [col["name"] for col in profile.get("columns", [])
               if col.get("name") in ALLOWED_COLUMNS and "distribution" in col and "withheld" not in col
               and col.get("role") in {"label", "outcome", "group", "subgroup", "other"}]
    name = fixed.get("name")
    model = {"demo-cpu-majority-baseline": "ZeroR", "ZeroR": "ZeroR", "none": "none"}.get(name)
    public = []
    for item in items:
        paper = {k: item.get(k) for k in ("id", "url", "title", "year", "abstract")}
        paper["venue"] = "arXiv 프리프린트" if item["id"].startswith("arxiv:") else item["venue"]
        public.append(paper)
    comparison = (config.get("comparison") or {}).get("column")
    return {
        "fixed_model": model or ("custom" if name else "unknown"),
        "comparison_column": comparison if comparison in columns else None,
        "columns": columns,
        "papers": public,
    }


def validate(items: list[dict], answers: list[dict]) -> dict:
    expected = {item["id"]: item["url"] for item in items}
    if not items or len(items) != len(expected) or not isinstance(answers, list) or len(answers) != len(expected):
        raise ValueError("후보 수 불일치")
    verified = {}
    for answer in answers:
        if not isinstance(answer, dict) or set(answer) != {"id", "url", *FIELDS}:
            raise ValueError("사전 검토 형식 오류")
        cid = answer["id"]
        if not isinstance(cid, str) or cid in verified or cid not in expected or expected[cid] != answer["url"]:
            raise ValueError("후보 ID 또는 출처 불일치")
        for key in FIELDS:
            value = answer[key]
            if (not isinstance(value, str) or not 5 <= len(value) <= 110 or not re.search("[가-힣]", value)
                    or re.search(r"[\x00-\x1f<>@#]|https?://|\]\(", value, re.I)):
                raise ValueError("사전 검토 문장 오류")
        verified[cid] = {k: answer[k] for k in FIELDS}
    return verified


def batch_items(request: Path, doc: dict) -> list[dict]:
    batches = [b for b in doc["batches"] if b.get("review_request") == request.as_posix()]
    if len(batches) != 1:
        raise ValueError("검토 요청과 수집 이력 불일치")
    ids = batches[0]["ids"]
    items = [item for item in doc["candidates"] if item["id"] in ids]
    data = json.loads(request.read_text(encoding="utf-8"))
    if [i["id"] for i in items] != ids or context({}, {}, items)["papers"] != data["papers"]:
        raise ValueError("검토 대상 또는 공개 출처가 변경되었습니다.")
    return items


def apply_reviews(request: Path, answers: list[dict], repo: str) -> None:
    from harness.recommend.pr_report import render

    if not re.fullmatch(r"research/recommended/\d{4}-\d{2}-\d{2}/cloud/\d+-\d+/request\.json", request.as_posix()):
        raise ValueError("검토 요청 경로 오류")
    path = request.parents[2] / "candidates.json"
    doc = json.loads(path.read_text(encoding="utf-8"))
    items = batch_items(request, doc)
    verified = validate(items, answers)
    if any(not item.get("review_status", "").startswith(PENDING) or "review" in item for item in items):
        raise ValueError("이미 검토했거나 대상이 변경되었습니다.")
    for item in items:
        item.update(review=verified[item["id"]], review_status=REVIEWED)
    report = render({"candidates": items, "warnings": []}, repo)
    request.with_name("review.md").write_text(report, encoding="utf-8")
    path.write_text(json.dumps(doc, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("request", type=Path)
    parser.add_argument("--repo", required=True)
    args = parser.parse_args()
    apply_reviews(args.request, json.load(sys.stdin), args.repo)
