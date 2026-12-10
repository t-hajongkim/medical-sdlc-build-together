"""STEP 05 실행 환경 점검기 (고정 부품).

D-021 원칙에 따라 모델 선택과 환경 연결 확인(Actions CPU Custom vs Azure AI Foundry)은
Build-time 채팅 시점에 `check_build_time_target()` 으로 1회 확정·고정한다.
기존 `assess_capability()` 와 `build_blocked_result()` 는 하위 호환성과
계약(`execution-result.schema.json`) 검증을 위해 유지한다.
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


def check_build_time_target(target: str, env: dict | None = None) -> dict:
    """Build-time 채팅에서 선택한 고정 모델 옵션의 연결 상태를 1회 점검한다."""
    avail = env if env is not None else detect_environment()
    if target == "none":
        return {
            "model_mode": "literature-only",
            "target": "none",
            "ready": True,
            "requires_converter_script": False,
            "guidance": "모델 없음(문헌 딥다이브 전용): 모델 실행 없이 후보 논문(Candidate)과 딥다이브·승인 쿼리 분석으로 고정합니다.",
        }
    if target == "github-actions-cpu":
        return {
            "model_mode": "fixed-model",
            "target": "github-actions-cpu",
            "ready": bool(avail.get("github-actions-cpu", True)),
            "requires_converter_script": True,
            "guidance": "고정 모델(Actions CPU Custom): GitHub Actions Ubuntu CPU 러너에서 바로 실행할 수 있습니다. Build-time에 데이터-모델 변환 스크립트(.sh)를 생성해 고정하세요.",
        }
    if target == "azure-ai-foundry":
        connected = bool(avail.get("azure-ai-foundry", False))
        if connected:
            return {
                "model_mode": "fixed-model",
                "target": "azure-ai-foundry",
                "ready": True,
                "requires_converter_script": True,
                "guidance": "고정 모델(Azure AI Foundry): AZURE_FOUNDRY_ENDPOINT 연결이 확인되었습니다. Build-time에 변환 스크립트(.sh)를 생성해 고정하세요.",
            }
        return {
            "model_mode": "fixed-model",
            "target": "azure-ai-foundry",
            "ready": False,
            "requires_converter_script": True,
            "guidance": "AZURE_FOUNDRY_ENDPOINT가 설정되지 않았습니다. Settings -> Secrets/Variables에 Foundry 연결 정보를 먼저 등록하거나, Actions CPU Custom(또는 모델 없음)으로 고정해 주세요.",
        }
    return {
        "model_mode": "unknown",
        "target": target,
        "ready": False,
        "requires_converter_script": False,
        "guidance": f"지원하지 않는 실행 환경입니다({target}). none, github-actions-cpu, azure-ai-foundry 중 하나를 선택하세요.",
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
