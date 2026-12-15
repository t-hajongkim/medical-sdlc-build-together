"""STEP 02~06 한국어 상세 PR 본문 및 Issue 댓글 생성기 테스트."""
import json

from harness.core.__main__ import main as cli_main
from harness.core.pr_report import (
    candidates_pr_body,
    issue_comment_markdown,
    plan_pr_body,
    result_pr_body,
)


def test_candidates_pr_body_renders_korean_table_and_gate1_hint():
    doc = {
        "specialty": "영상의학과 (흉부 X선)",
        "source": "OpenAlex",
        "venues": ["Radiology", "RSNA"],
        "generated_at": "2026-12-13",
        "candidates": [
            {
                "id": "openalex:W4323347338",
                "title": "Autonomous Chest Radiograph Reporting",
                "venue": "Radiology",
                "year": 2023,
                "url": "https://doi.org/10.1148/radiol.222268",
                "relevance": "AP/PA 촬영 방향별 소견 없음 비율 비교에 참고 가능",
            }
        ],
    }
    md = candidates_pr_body(doc)
    assert "후보 논문 수집 결과" in md
    assert "`openalex:W4323347338`" in md
    assert "[Autonomous Chest Radiograph Reporting](https://doi.org/10.1148/radiol.222268)" in md
    assert "논문 분석 요청 (paper-analysis)" in md


def test_plan_pr_body_includes_comparisons_and_cannot_conclude():
    plan = {
        "study_id": "cxr-ap-pa",
        "reference_paper": "Autonomous Chest Radiograph Reporting",
        "research_question": "합성 흉부 X선에서 AP와 PA의 소견 없음 비율 차이는 어떠한가?",
        "record_unit": "흉부 X선 영상 1장",
        "cohort_criteria": {"inclusion": ["전체 합성 영상"], "exclusion": []},
        "comparisons": [{"name": "촬영 방향", "column": "view_position", "values": ["AP", "PA"]}],
        "metrics": ["소견 없음 비율", "기준선 정확도"],
        "planned_model": {"name": "demo-cpu-majority-baseline", "runtime": "github-actions-cpu", "is_substitute": True},
        "limitations": ["합성 데모 데이터임"],
        "cannot_conclude": ["관측된 차이를 인과 효과로 단정할 수 없음"],
    }
    prof = {"n_records": 272, "n_subjects": 153, "record_unit": "흉부 X선 영상 1장"}
    paper = {
        "title": "Autonomous Chest Radiograph Reporting",
        "authors": ["Kim J", "Lee S"],
        "venue": "Radiology",
        "year": 2023,
        "url": "https://doi.org/10.1148/radiol.222268",
        "abstract": "Multi-center Federated Learning CNN validation with AUC improvement.",
    }
    md = plan_pr_body(plan, profile=prof, paper=paper)
    assert "연구 계획 검토 요청 (GATE 2)" in md
    assert "선택 논문 상세 소개 및 우리 연구와의 차이" in md
    assert "Kim J, Lee S" in md
    assert "k = " not in md and "가리기" not in md
    assert "쉬운 용어 풀이 (사전)" in md
    assert "연합학습 (Federated Learning)" in md
    assert "AUC / AUROC" in md
    assert "272" in md and "153" in md
    assert "`view_position`" in md
    assert "결론 불가:" in md


def test_result_pr_body_renders_numbers_diffs_and_verification():
    analysis = {
        "verdict": "conditional",
        "verdict_reason": "일부 소견은 최소 건수 미만으로 공개 보류",
        "disclosure_status": "withheld",
        "suppressed_below": 2,
        "query_results": [
            {
                "query_name": "records_by_view",
                "summary": "2행",
                "rows": [
                    {"view_position": "AP", "n_records": 88, "no_finding_rate": "48.9%"},
                    {"view_position": "PA", "n_records": 184, "no_finding_rate": "55.4%"},
                ],
            }
        ],
    }
    execution = {
        "status": "completed",
        "runtime": "github-actions-cpu",
        "model": {"name": "demo-cpu-majority-baseline", "version": "1.0.0", "is_substitute": True},
        "conditions": [{"name": "view_position=AP", "n_records": 88, "metrics": {"positive_rate": 0.4886}}],
        "limitations": ["임상 진단 성능이 아닙니다."],
    }
    verification = {
        "passed": True,
        "checks": [{"id": "c1", "category": "numeric_match", "passed": True, "detail": "272장 일치"}],
        "blocking_issues": [],
    }
    paper_dive = {
        "title": "Autonomous Chest Radiograph Reporting",
        "scope": "공개 초록 기준",
        "diffs": [
            {"ok": True, "text": "AP/PA 촬영 방향 열 보유"},
            {"ok": False, "text": "원본 X선 영상 픽셀 및 전문의 확정 정답 라벨 없음"},
        ],
    }
    md = result_pr_body(
        analysis,
        execution=execution,
        verification=verification,
        paper_dive=paper_dive,
        artifact_name="research-report-6",
    )
    assert "연구 결과와 독립 검증 보고 (GATE 3)" in md
    assert "48.9%" in md and "55.4%" in md
    assert "❌ 추가 필요" in md and "✅ 있음" in md
    assert "PASS (통과)" in md
    assert "research-report-6" in md


def test_issue_comment_and_cli_pr_body(tmp_path, capsys):
    c_plan = issue_comment_markdown("plan", pr_number=7, pr_url="https://example.com/pr/7", summary="AP/PA 비교")
    assert "[PR #7](https://example.com/pr/7)" in c_plan and "GATE 2" in c_plan

    c_res = issue_comment_markdown("result", pr_number=9, pr_url="https://example.com/pr/9")
    assert "GATE 3" in c_res and "index.html" in c_res

    cand_file = tmp_path / "candidates.json"
    cand_file.write_text(json.dumps({"specialty": "영상의학과", "candidates": [{"id": "w1", "title": "Paper A"}]}), encoding="utf-8")
    out_md = tmp_path / "pr.md"
    cli_main(["pr-body", "candidates", str(cand_file), "--out", str(out_md)])
    assert "`w1`" in out_md.read_text(encoding="utf-8")

    cli_main(["issue-comment", "plan", "--pr-number", "7"])
    assert "PR #7" in capsys.readouterr().out


def test_bundle_auto_collects_profile_candidates_paper_dive_and_svg(tmp_path):
    from harness.core.bundle import create_bundle

    research = tmp_path / "research"
    prof_dir = research / "analysis" / "_profile"
    prof_dir.mkdir(parents=True)
    (prof_dir / "data-profile.json").write_text(
        json.dumps({"n_records": 272, "n_subjects": 153, "suppressed_below": 2, "columns": []}),
        encoding="utf-8",
    )

    rec_dir = research / "recommended" / "2026-12-13"
    rec_dir.mkdir(parents=True)
    (rec_dir / "candidates.json").write_text(
        json.dumps({"specialty": "영상의학과", "candidates": [{"id": "w1", "title": "Paper 1", "venue": "Radiology", "year": 2025}]}),
        encoding="utf-8",
    )

    issue_dir = research / "analysis" / "6"
    issue_dir.mkdir(parents=True)
    (issue_dir / "analysis.json").write_text(
        json.dumps({
            "study_id": "cxr-6",
            "verdict": "conditional",
            "verdict_reason": "일부 보류",
            "suppressed_below": 2,
            "query_results": [{"query_name": "by_view", "summary": "2행", "rows": [{"view": "AP", "n": 88}]}],
        }),
        encoding="utf-8",
    )
    (issue_dir / "paper-dive.json").write_text(
        json.dumps({"title": "Paper 1", "diffs": [{"ok": False, "text": "원본 영상 픽셀 없음"}]}),
        encoding="utf-8",
    )
    (issue_dir / "figure.svg").write_text("<svg><text>AP 88</text></svg>", encoding="utf-8")

    out_dir = tmp_path / "bundle_out"
    manifest = create_bundle(issue_dir, out_dir)
    assert "data-profile.json" in manifest["included_files"]
    assert "recommendation.json" in manifest["included_files"]
    assert "paper-dive.json" in manifest["included_files"]
    assert "figure.svg" in manifest["included_files"]

    html = (out_dir / "index.html").read_text(encoding="utf-8")
    assert "Paper 1" in html
    assert "원본 영상 픽셀 없음" in html
    assert "AP 88" in html


def test_result_pr_body_shows_ai_deep_dive_sections():
    paper_dive = {
        "title": "T", "scope": "공개 초록", "generated_by": "ai-deep-dive",
        "eli5": {"goal": "조기 발견", "flow": {"input": "영상", "process": ["전처리", "분류"], "output": "위험도"},
                 "summary5": ["가", "나", "다", "라", "마"]},
    }
    md = result_pr_body({"verdict": "go", "query_results": []}, paper_dive=paper_dive)
    assert "AI 딥리서치" in md
    assert "조기 발견" in md
    assert "영상 → 전처리 → 분류 → 위험도" in md
    assert "5. 마" in md
