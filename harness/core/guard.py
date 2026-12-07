"""고정 부품 보호 가드 (preToolUse 훅 + CI diff 검사 공용).

에이전트가 안전 바닥 파일을 직접 수정하려 하면 실행 전에 차단하고,
PR 단계에서도 보호 경로 변경 여부를 자동으로 감지한다.
"""
import argparse
import json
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
WRITE_TOOLS = {"edit", "create", "write_file", "apply_patch"}


def is_protected(path: str) -> bool:
    norm = path.replace("\\", "/")
    while norm.startswith("./"):
        norm = norm[2:]
    return norm in PROTECTED_FILES or any(norm.startswith(p) for p in PROTECTED_PREFIXES)


def check_hook_payload(payload: dict) -> tuple[bool, str]:
    tool = str(payload.get("tool_name") or payload.get("tool") or "").lower()
    if tool and tool not in WRITE_TOOLS:
        return True, ""
    args = payload.get("tool_input") or payload.get("arguments") or {}
    target = str(args.get("path") or args.get("file_path") or "")
    if target and is_protected(target):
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
        ok, msg = check_hook_payload(json.loads(raw))
        if not ok:
            print(msg, file=sys.stderr)
            sys.exit(2)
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
