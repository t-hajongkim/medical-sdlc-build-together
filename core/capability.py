"""STEP 05 실행 가능성 판단기 (고정 부품).

STEP 04a 의 모델 실행 요청서(model_request)와 현재 실행 환경
(GitHub Actions CPU 기본 vs Azure AI Foundry 연결 여부)을 비교한다.
실행할 수 없는 모델은 에러로 중단하지 않고, execution-result.schema.json 규격의
blocked_capability 결과와 필요한 인프라 안내를 만든다.
"""
import os
from datetime import datetime, timezone

SUPPORTED_RUNTIMES = ("github-actions-cpu", "azure-ai-foundry", "none")


def detect_environment() -> dict:
    """현재 실행 환경의 사용 가능 자원을 확인한다."""
    foundry_connected = bool(os.environ.get("AZURE_FOUNDRY_ENDPOINT", "").strip())
    return {
        "github-actions-cpu": True,
        "azure-ai-foundry": foundry_connected,
        "none": True,
    }


def assess_capability(model_request: dict, env: dict | None = None) -> dict:
    """모델 실행 요청이 현재 환경에서 가능한지 판정한다."""
    avail = env if env is not None else detect_environment()
    if not model_request.get("required", False):
        return {
            "status": "analysis_only",
            "can_run": False,
            "runtime": "none",
            "guidance": "이 연구는 사전 SQL 분석만으로 완료되며 별도 모델 추론이 필요하지 않습니다.",
        }

    target = model_request.get("target_runtime", "github-actions-cpu")
    if target not in SUPPORTED_RUNTIMES:
        return {
            "status": "blocked_capability",
            "can_run": False,
            "runtime": "none",
            "guidance": f"알 수 없는 실행 환경입니다({target}). github-actions-cpu 또는 azure-ai-foundry 중 하나를 지정하세요.",
        }

    if target == "github-actions-cpu" and avail.get("github-actions-cpu", True):
        return {
            "status": "runnable_now",
            "can_run": True,
            "runtime": "github-actions-cpu",
            "guidance": "GitHub Actions CPU 러너에서 바로 실행할 수 있습니다.",
        }

    if target == "azure-ai-foundry" and avail.get("azure-ai-foundry", False):
        return {
            "status": "runnable_now",
            "can_run": True,
            "runtime": "azure-ai-foundry",
            "guidance": "연결된 Azure AI Foundry 엔드포인트로 실행할 수 있습니다.",
        }

    return {
        "status": "blocked_capability",
        "can_run": False,
        "runtime": target,
        "guidance": (
            "이 모델은 GPU 또는 외부 추론 환경이 필요해 기본 GitHub Actions CPU 러너에서는 실행할 수 없습니다. "
            "Azure AI Foundry 엔드포인트(AZURE_FOUNDRY_ENDPOINT)를 연결하거나, "
            "CPU 경량 대체 모델로 별도 비교 실험을 설계해 주세요."
        ),
    }


def build_blocked_result(
    *,
    issue_number: int,
    model_name: str,
    model_version: str = "unspecified",
    is_substitute: bool = False,
    suppressed_below: int = 5,
    delivery: str = "artifact",
    guidance: str,
    runtime: str = "azure-ai-foundry",
    executed_at: str | None = None,
) -> dict:
    """실행 불가 시 contracts/execution-result.schema.json 규격에 맞는 결과를 생성한다."""
    return {
        "issue_number": issue_number,
        "executed_at": executed_at or datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "status": "blocked_capability",
        "runtime": runtime if runtime in SUPPORTED_RUNTIMES else "none",
        "model": {
            "name": model_name,
            "version": model_version,
            "is_substitute": is_substitute,
        },
        "suppressed_below": suppressed_below,
        "delivery": delivery,
        "capability_guidance": guidance,
        "conditions": [],
        "limitations": ["현재 실행 환경의 연산 자원 제약으로 모델 추론을 수행하지 못했습니다."],
    }
