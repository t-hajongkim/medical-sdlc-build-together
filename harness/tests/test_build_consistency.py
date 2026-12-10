"""D-021 Build-time Input/Output 고정 및 CI 정합성 검사 테스트."""
import re
from pathlib import Path

from harness.core.capability import check_build_time_target

REPO_ROOT = Path(__file__).resolve().parents[2]

SECRET_PATTERNS = [
    re.compile(r"(?:api[_-]?key|secret|password|token)\s*=\s*['\"][^'\"$]{8,}['\"]", re.IGNORECASE),
    re.compile(r"ghp_[A-Za-z0-9]{20,}"),
    re.compile(r"AccountKey=[A-Za-z0-9+/=]{20,}"),
]


def test_check_build_time_target_none():
    verdict = check_build_time_target("none")
    assert verdict["model_mode"] == "literature-only"
    assert verdict["ready"] is True
    assert verdict["requires_converter_script"] is False


def test_check_build_time_target_cpu():
    verdict = check_build_time_target("github-actions-cpu", env={"github-actions-cpu": True})
    assert verdict["model_mode"] == "fixed-model"
    assert verdict["ready"] is True
    assert verdict["requires_converter_script"] is True


def test_check_build_time_target_foundry_ready_and_missing():
    ready = check_build_time_target("azure-ai-foundry", env={"azure-ai-foundry": True})
    assert ready["model_mode"] == "fixed-model"
    assert ready["ready"] is True
    assert ready["requires_converter_script"] is True

    missing = check_build_time_target("azure-ai-foundry", env={"azure-ai-foundry": False})
    assert missing["model_mode"] == "fixed-model"
    assert missing["ready"] is False
    assert "AZURE_FOUNDRY_ENDPOINT" in missing["guidance"]


def test_check_build_time_target_unknown():
    verdict = check_build_time_target("gpu-cluster")
    assert verdict["ready"] is False
    assert verdict["model_mode"] == "unknown"


def test_d021_guidance_consistency():
    decisions = (REPO_ROOT / "research" / "specs" / "decisions.md").read_text(encoding="utf-8")
    builder = (REPO_ROOT / ".github" / "agents" / "medical-sdlc-builder.agent.md").read_text(encoding="utf-8")
    build_model = (REPO_ROOT / ".github" / "skills" / "build-model" / "SKILL.md").read_text(encoding="utf-8")

    assert "## D-021" in decisions
    assert "단일 파이프라인" in builder
    assert "check-target" in builder and "check-target" in build_model
    assert "prepare_model_input.sh" in build_model


def test_research_shell_scripts_follow_safety_rules():
    """Build-time 에 생성된 research/scripts/*.sh 가 안전 규칙을 지키는지 CI 에서 검사한다."""
    scripts_dir = REPO_ROOT / "research" / "scripts"
    if not scripts_dir.exists():
        return

    for script in scripts_dir.glob("*.sh"):
        text = script.read_text(encoding="utf-8")
        assert "set -euo pipefail" in text, f"{script.name} 에 'set -euo pipefail' 이 필요합니다."
        for pat in SECRET_PATTERNS:
            assert not pat.search(text), f"{script.name} 에 비밀 값 하드코딩 의심 패턴이 있습니다."
