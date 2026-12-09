"""고정 부품 보호 가드 (preToolUse 훅 + CI diff 검사 공용).

에이전트가 안전 바닥 파일을 직접 수정하려 하면 실행 전에 차단하고,
PR 단계에서도 보호 경로 변경 여부를 자동으로 감지한다.

Copilot preToolUse 훅 규격:
- 입력 JSON: toolName / tool_name, toolArgs / tool_input (dict 또는 JSON 문자열)
- 차단 응답: 종료 코드 0 + stdout JSON {"permissionDecision": "deny", "permissionDecisionReason": "..."}
- 읽기 도구이거나 입력을 해석할 수 없는 일반 호출은 작업 흐름을 막지 않고 허용한다.
"""
import argparse
import json
import re
import subprocess
import sys

PROTECTED_PREFIXES = (
    "harness/core/",
    ".github/actions/fetch-data/",
    ".github/hooks/",
)
PROTECTED_FILES = {
    "harness/contracts/data-source.schema.json",
    "harness/contracts/data-profile.schema.json",
    ".github/CODEOWNERS",
    ".github/ISSUE_TEMPLATE/connect-data.yml",
    ".github/workflows/ci.yml",
    ".github/workflows/gate0-connect.yml",
    ".github/workflows/runtime-profile.yml",
    ".github/workflows/setup-check.yml",
}
WRITE_TOOLS = {"edit", "create", "write", "write_file", "str_replace_editor", "apply_patch"}
SHELL_TOOLS = {"bash", "powershell", "shell"}
PATH_KEYS = ("path", "file_path", "filePath", "file")
PATCH_TARGET = re.compile(r"^\*\*\* (?:Update|Add|Delete) File: (.+)$", re.M)
SKIPS_HOOKS = re.compile(r"--no-verify|core\.hooksPath")
SHELL_WRITE_OP = re.compile(
    r"(>>?|tee\b|sed\s+-i|\b(mv|cp|rm|truncate|Set-Content|Add-Content|Out-File|Remove-Item|Move-Item)\b)",
    re.IGNORECASE,
)


def is_protected(path: str) -> bool:
    norm = path.strip().replace("\\", "/")
    while norm.startswith("./"):
        norm = norm[2:]
    return norm in PROTECTED_FILES or any(norm.startswith(p) for p in PROTECTED_PREFIXES)


def _extract_strings(value):
    if isinstance(value, str):
        try:
            parsed = json.loads(value)
            if isinstance(parsed, (dict, list)):
                yield from _extract_strings(parsed)
                return
        except ValueError:
            pass
        yield value
    elif isinstance(value, dict):
        for item in value.values():
            yield from _extract_strings(item)
    elif isinstance(value, list):
        for item in value:
            yield from _extract_strings(item)


def _edited_paths(args) -> list[str]:
    if isinstance(args, str):
        try:
            args = json.loads(args)
        except ValueError:
            return PATCH_TARGET.findall(args)
    if not isinstance(args, dict):
        return []
    paths = [str(args[k]) for k in PATH_KEYS if k in args and args[k]]
    for value in args.values():
        if isinstance(value, str):
            paths += PATCH_TARGET.findall(value)
    return paths


def _shell_touches_protected(text: str) -> str | None:
    if not SHELL_WRITE_OP.search(text):
        return None
    norm = text.replace("\\", "/")
    for target in PROTECTED_FILES:
        if target in norm:
            return target
    for prefix in PROTECTED_PREFIXES:
        if prefix in norm:
            return prefix
    return None


def check_hook_payload(payload: dict) -> tuple[bool, str]:
    if not isinstance(payload, dict):
        return True, ""
    tool = str(payload.get("toolName") or payload.get("tool_name") or payload.get("tool") or "").lower()
    args = payload.get("toolArgs")
    if args is None:
        args = payload.get("tool_input")
    if args is None:
        args = payload.get("arguments")

    if tool in SHELL_TOOLS:
        text = " ".join(_extract_strings(args))
        if SKIPS_HOOKS.search(text):
            return False, "커밋 훅 우회(--no-verify 또는 core.hooksPath)는 허용되지 않습니다."
        hit = _shell_touches_protected(text)
        if hit:
            return False, (
                f"셸 명령으로 보호된 안전 바닥({hit})을 수정할 수 없습니다. "
                "변경이 필요하면 코드를 고치지 말고 PR 본문에 제안만 남겨 주세요."
            )
        return True, ""

    if tool and tool not in WRITE_TOOLS:
        return True, ""

    for target in _edited_paths(args):
        if is_protected(target):
            return False, (
                f"보호된 안전 바닥 파일({target})은 에이전트가 직접 수정할 수 없습니다. "
                "변경이 필요하면 코드를 고치지 말고 PR 본문에 제안만 남겨 주세요."
            )
    return True, ""


def check_git_diff(base_ref: str) -> list[str]:
    out = subprocess.check_output(
        ["git", "diff", "--name-only", f"{base_ref}...HEAD"],
        text=True,
        encoding="utf-8",
    )
    return [line.strip() for line in out.splitlines() if line.strip() and is_protected(line.strip())]


def main(argv: list[str] | None = None) -> None:
    p = argparse.ArgumentParser(prog="python -m harness.core.guard")
    p.add_argument("--hook", action="store_true", help="stdin 의 preToolUse JSON 검사")
    p.add_argument("--diff-base", help="지정 브랜치 대비 보호 파일 변경 여부 검사")
    a = p.parse_args(argv)

    if a.hook:
        raw = sys.stdin.read().strip()
        if not raw:
            sys.exit(0)
        try:
            payload = json.loads(raw)
        except json.JSONDecodeError:
            # 해석할 수 없는 입력으로 읽기 도구까지 막지 않는다.
            sys.exit(0)
        ok, msg = check_hook_payload(payload)
        if not ok:
            print(json.dumps({"permissionDecision": "deny", "permissionDecisionReason": msg}, ensure_ascii=False))
        sys.exit(0)

    if a.diff_base:
        touched = check_git_diff(a.diff_base)
        if touched:
            print("보호된 안전 바닥 파일이 변경되었습니다 (관리자 확인 필요):", file=sys.stderr)
            for item in touched:
                print(f"- {item}", file=sys.stderr)
            sys.exit(1)
        print("OK 보호 경로 변경 없음")


if __name__ == "__main__":
    main()
