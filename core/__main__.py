"""명령줄: python -m core <명령>

  validate <설명서>                               설명서 규격 · 의미 검사
  preflight <설명서> --private P --pages S        레포 정책 사전 점검 (내 데이터면 private, Pages 꺼짐)
  check <설명서> [--file 경로]                    연결 · 열 구성 · 식별 열 검사
  profile <설명서> --out <경로> [--file 경로]     요약표 생성 (생성 시각 말고 바뀐 게 없으면 파일을 그대로 둠)
  summary <요약표>                                의사용 PR 본문 출력
  gate0 [--comment-file 경로]                     환경 변수 BODY(이슈 본문)를 읽어 GITHUB_OUTPUT 형식으로 출력
  setup-report ...                                setup-check 요약 출력, 실패면 종료 코드 1
"""
import argparse
import json
import os
import sys
from pathlib import Path

from core import gates
from core.checks import role_counts, run_checks
from core.profile import profile, same_content, summary_markdown
from core.sources import NotVerified, open_source
from core.spec import SpecError, load


def _fail(message: str) -> None:
    print(message, file=sys.stderr)
    sys.exit(1)


def _open(spec_path: str, file_path: str | None):
    try:
        spec = load(spec_path)
        return spec, open_source(spec, file_path=file_path)
    except (SpecError, NotVerified, ConnectionError) as error:
        _fail(str(error))


def _build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="python -m core")
    sub = p.add_subparsers(dest="cmd", required=True)
    sub.add_parser("validate").add_argument("spec")

    pf = sub.add_parser("preflight")
    pf.add_argument("spec")
    pf.add_argument("--private", required=True, choices=["true", "false", "unknown"])
    pf.add_argument("--pages", required=True, choices=list(gates.PAGES_STATES))

    c = sub.add_parser("check")
    c.add_argument("spec")
    c.add_argument("--file")

    pr = sub.add_parser("profile")
    pr.add_argument("spec")
    pr.add_argument("--out", required=True)
    pr.add_argument("--file")

    sub.add_parser("summary").add_argument("profile")

    g = sub.add_parser("gate0")
    g.add_argument("--comment-file", default="gate0-comment.md")

    r = sub.add_parser("setup-report")
    r.add_argument("--demo-ok", required=True)
    r.add_argument("--chosen", required=True)
    r.add_argument("--type", default="")
    r.add_argument("--private", default="unknown")
    r.add_argument("--pages", default="unknown")
    r.add_argument("--chosen-ok", default="")
    return p


def _cmd_validate(a: argparse.Namespace) -> None:
    try:
        load(a.spec)
    except SpecError as error:
        _fail(str(error))
    print("OK 설명서 규격")


def _cmd_preflight(a: argparse.Namespace) -> None:
    try:
        spec = load(a.spec)
    except SpecError as error:
        _fail(str(error))
    problems = gates.preflight(spec["type"], private=a.private, pages=a.pages)
    if problems:
        _fail("사전 점검 실패:\n" + "\n".join(f"- {x}" for x in problems))
    print("OK 사전 점검")


def _cmd_check(a: argparse.Namespace) -> None:
    spec, source = _open(a.spec, a.file)
    try:
        problems = run_checks(source, spec)
    finally:
        source.close()
    if problems:
        _fail("데이터 점검 실패:\n" + "\n".join(f"- {x}" for x in problems))
    roles = ", ".join(f"{k} {v}" for k, v in sorted(role_counts(spec).items()))
    print(f"OK 열 {len(spec['columns'])}개 ({roles})")


def _cmd_profile(a: argparse.Namespace) -> None:
    spec, source = _open(a.spec, a.file)
    try:
        result = profile(source, spec)
    finally:
        source.close()
    out = Path(a.out)
    if out.is_file() and same_content(json.loads(out.read_text(encoding="utf-8")), result):
        print(f"변경 없음: {out} (생성 시각 말고 바뀐 내용이 없어 그대로 둡니다)")
        return
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"OK {out} · 기록 {result['n_records']} · 대상자 {result['n_subjects']}")


def _cmd_summary(a: argparse.Namespace) -> None:
    print(summary_markdown(json.loads(Path(a.profile).read_text(encoding="utf-8"))))


def _cmd_gate0(a: argparse.Namespace) -> None:
    result = gates.parse_issue(os.environ.get("BODY", ""))
    with open(a.comment_file, "w", encoding="utf-8") as f:
        f.write(gates.issue_comment(result, os.environ.get("NUMBER", "")))
    print(f"choice={result['choice'] or 'none'}")
    print(f"checklist_ok={'true' if gates.checklist_ok(result) else 'false'}")


def _cmd_setup_report(a: argparse.Namespace) -> None:
    text, ok = gates.setup_report(
        demo_ok=a.demo_ok == "success",
        chosen=a.chosen == "yes",
        source_type=a.type,
        private=a.private,
        pages=a.pages,
        chosen_ok=a.chosen_ok == "success",
    )
    print(text)
    sys.exit(0 if ok else 1)


HANDLERS = {
    "validate": _cmd_validate,
    "preflight": _cmd_preflight,
    "check": _cmd_check,
    "profile": _cmd_profile,
    "summary": _cmd_summary,
    "gate0": _cmd_gate0,
    "setup-report": _cmd_setup_report,
}


def main(argv: list[str] | None = None) -> None:
    args = _build_parser().parse_args(argv)
    HANDLERS[args.cmd](args)


if __name__ == "__main__":
    main()
