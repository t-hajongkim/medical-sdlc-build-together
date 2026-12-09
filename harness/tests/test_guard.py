"""고정 부품 보호 가드(harness/core/guard.py) 테스트."""
import json
import subprocess
import sys

from harness.core.guard import check_hook_payload, is_protected


def test_protected_paths_match_safety_floor():
    assert is_protected("harness/core/profile.py")
    assert is_protected("harness\\core\\gates.py")
    assert is_protected(".github/hooks/harness.json")
    assert is_protected("harness/contracts/data-source.schema.json")
    assert is_protected(".github/workflows/ci.yml")
    assert not is_protected("research/analysis/12/plan.json")
    assert not is_protected("README.md")


def test_hook_blocks_write_to_protected_path_only():
    ok, msg = check_hook_payload({
        "tool_name": "edit",
        "tool_input": {"path": "harness/core/profile.py"},
    })
    assert not ok
    assert "직접 수정할 수 없습니다" in msg

    # Copilot camelCase + JSON 문자열 toolArgs 형식도 정상 처리되어야 한다
    ok_camel, msg_camel = check_hook_payload({
        "toolName": "edit",
        "toolArgs": json.dumps({"filePath": "harness/core/gates.py"}),
    })
    assert not ok_camel
    assert "gates.py" in msg_camel

    ok_read, _ = check_hook_payload({
        "toolName": "view",
        "toolArgs": json.dumps({"path": "harness/core/profile.py"}),
    })
    assert ok_read

    ok_research, _ = check_hook_payload({
        "tool_name": "create",
        "tool_input": {"path": "research/analysis/12/plan.json"},
    })
    assert ok_research


def test_hook_blocks_shell_bypass_and_allows_shell_read():
    ok_skip, _ = check_hook_payload({
        "toolName": "powershell",
        "toolArgs": json.dumps({"command": "git commit --no-verify -m test"}),
    })
    assert not ok_skip

    ok_redir, _ = check_hook_payload({
        "toolName": "bash",
        "toolArgs": {"command": "echo bad > harness/core/profile.py"},
    })
    assert not ok_redir

    ok_read, _ = check_hook_payload({
        "toolName": "powershell",
        "toolArgs": {"command": "Get-Content harness/core/profile.py"},
    })
    assert ok_read


def test_hook_cli_outputs_copilot_deny_json_with_exit_zero():
    payload = json.dumps({
        "toolName": "edit",
        "toolArgs": json.dumps({"path": "harness/core/profile.py"}),
    })
    proc = subprocess.run(
        [sys.executable, "-m", "harness.core.guard", "--hook"],
        input=payload,
        capture_output=True,
        text=True,
        encoding="utf-8",
    )
    assert proc.returncode == 0
    decision = json.loads(proc.stdout)
    assert decision["permissionDecision"] == "deny"
    assert "profile.py" in decision["permissionDecisionReason"]


def test_hooks_json_prefers_python3_on_bash():
    from harness.tests.conftest import read_json

    cfg = read_json(".github/hooks/harness.json")
    hook = cfg["hooks"]["preToolUse"][0]
    assert "python3" in hook["bash"]
    assert "powershell" in hook
