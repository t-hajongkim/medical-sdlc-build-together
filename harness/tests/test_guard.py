"""고정 부품 보호 가드(harness/core/guard.py) 테스트."""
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

    ok_read, _ = check_hook_payload({
        "tool_name": "view",
        "tool_input": {"path": "harness/core/profile.py"},
    })
    assert ok_read

    ok_research, _ = check_hook_payload({
        "tool_name": "create",
        "tool_input": {"path": "research/analysis/12/plan.json"},
    })
    assert ok_research
