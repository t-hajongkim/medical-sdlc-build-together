"""STEP 02~06 입출력 계약(contracts/*.schema.json) 규격 테스트."""
import jsonschema
import pytest

from harness.tests.conftest import read_json

STAGE_SCHEMAS = [
    "harness/contracts/recommendation.schema.json",
    "harness/contracts/plan.schema.json",
    "harness/contracts/analysis.schema.json",
    "harness/contracts/verification.schema.json",
    "harness/contracts/execution-result.schema.json",
]


def _validator(path: str) -> jsonschema.Draft202012Validator:
    return jsonschema.Draft202012Validator(read_json(path))


@pytest.mark.parametrize("path", STAGE_SCHEMAS)
def test_stage_schema_is_valid(path):
    jsonschema.Draft202012Validator.check_schema(read_json(path))


def test_recommendation_valid_and_requires_feasibility():
    v = _validator("harness/contracts/recommendation.schema.json")
    doc = {
        "generated_at": "2026-12-03T00:00:00Z",
        "profile_source": "analysis/_profile/data-profile.json",
        "specialty": "흉부외과",
        "venues": ["JTCS", "Annals of Thoracic Surgery"],
        "candidates": [
            {
                "id": "cand-1",
                "title": "Postoperative complication risk after lobectomy",
                "venue": "JTCS",
                "year": 2025,
                "clinical_question": "VATS와 개흉술 간 30일 합병증률 차이가 관찰되는가?",
                "clinical_relevance": "수술 전 위험 설명에 활용 가능",
                "data_fit": {
                    "status": "fit",
                    "matched_columns": ["approach", "postop_complication_30d"],
                    "reason": "필수 열과 표본 수 충족",
                },
                "execution_feasibility": {
                    "status": "needs_gpu_or_foundry",
                    "runtime": "azure-ai-foundry",
                    "note": "대형 모델 추론은 Azure AI Foundry 연결 필요",
                },
            }
        ],
    }
    assert list(v.iter_errors(doc)) == []

    del doc["candidates"][0]["execution_feasibility"]
    assert list(v.iter_errors(doc)) != []


def test_plan_requires_cannot_conclude_and_limitations():
    v = _validator("harness/contracts/plan.schema.json")
    doc = {
        "issue_number": 12,
        "created_at": "2026-12-03T00:00:00Z",
        "research_question": "AP와 PA 촬영 방향에 따라 DenseNet121 AUROC 차이가 관찰되는가?",
        "record_unit": "흉부 X선 영상 1장",
        "cohort_criteria": {"inclusion": ["흉부 X선 보유"], "exclusion": ["라벨 결측"]},
        "comparisons": [{"name": "촬영 방향", "column": "view_position", "values": ["AP", "PA"]}],
        "metrics": ["AUROC"],
        "limitations": ["단일 기관 합성 데이터 272장으로 일반화 제한"],
        "cannot_conclude": ["촬영 방향 자체의 인과적 효과로 단정할 수 없음"],
    }
    assert list(v.iter_errors(doc)) == []

    doc["cannot_conclude"] = []
    assert list(v.iter_errors(doc)) != []


def test_analysis_requires_verdict_and_approved_query_name():
    v = _validator("harness/contracts/analysis.schema.json")
    doc = {
        "issue_number": 12,
        "generated_at": "2026-12-03T00:00:00Z",
        "verdict": "conditional",
        "verdict_reason": "표본은 충분하나 AP/PA 불균형 주의",
        "suppressed_below": 5,
        "query_results": [
            {"query_name": "cohort_by_view", "summary": "AP 88, PA 184", "rows": [{"view": "AP", "n": 88}]}
        ],
        "evidence": [{"claim": "AP 88장, PA 184장", "source_ref": "queries/cohort_by_view.sql"}],
        "model_request": {
            "required": True,
            "adapter": "cxr_densenet",
            "target_runtime": "github-actions-cpu",
            "conditions": [{"name": "AP", "filter": {"view_position": "AP"}}],
        },
    }
    assert list(v.iter_errors(doc)) == []

    doc["query_results"][0]["query_name"] = "SELECT * FROM patients"
    assert list(v.iter_errors(doc)) != []


def test_verification_blocks_inconsistent_passed_and_issues():
    v = _validator("harness/contracts/verification.schema.json")
    ok_doc = {
        "issue_number": 12,
        "verified_at": "2026-12-03T00:00:00Z",
        "target_file": "analysis/12/analysis.json",
        "passed": True,
        "checks": [
            {"id": "c1", "category": "no_overclaim", "passed": True, "detail": "인과 단정 없음"}
        ],
        "blocking_issues": [],
    }
    assert list(v.iter_errors(ok_doc)) == []

    # passed=False 인데 blocking_issues 가 비어 있으면 실패
    bad_fail = dict(ok_doc, passed=False, blocking_issues=[])
    assert list(v.iter_errors(bad_fail)) != []

    # passed=True 인데 blocking_issues 가 남아 있으면 실패
    bad_pass = dict(ok_doc, passed=True, blocking_issues=["수치 불일치"])
    assert list(v.iter_errors(bad_pass)) != []


def test_execution_result_completed_and_blocked_capability():
    v = _validator("harness/contracts/execution-result.schema.json")
    completed = {
        "issue_number": 12,
        "executed_at": "2026-12-03T00:00:00Z",
        "status": "completed",
        "runtime": "github-actions-cpu",
        "model": {"name": "densenet121", "version": "1.5.7", "is_substitute": False},
        "suppressed_below": 5,
        "delivery": "artifact",
        "conditions": [{"name": "AP", "n_records": 88, "metrics": {"auroc": 0.702}}],
        "limitations": ["관측된 성능 차이는 환자 중증도 차이와 혼재될 수 있음"],
    }
    assert list(v.iter_errors(completed)) == []

    blocked = {
        "issue_number": 12,
        "executed_at": "2026-12-03T00:00:00Z",
        "status": "blocked_capability",
        "runtime": "azure-ai-foundry",
        "model": {"name": "med-vlm-70b", "version": "1.0", "is_substitute": False},
        "suppressed_below": 5,
        "delivery": "artifact",
        "capability_guidance": "GPU가 필요하므로 Azure AI Foundry 엔드포인트 연결이 필요합니다.",
        "conditions": [],
        "limitations": ["현재 CPU 러너에서는 미실행"],
    }
    assert list(v.iter_errors(blocked)) == []

    del blocked["capability_guidance"]
    assert list(v.iter_errors(blocked)) != []
