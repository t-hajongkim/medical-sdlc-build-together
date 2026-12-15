"""명령줄: python -m harness.core <명령>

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

from harness.core import gates
from harness.core.bundle import BundleError, create_bundle
from harness.core.capability import assess_capability, check_build_time_target
from harness.core.checks import role_counts, run_checks
from harness.core.paper_dive import PaperDiveError, validate_dive, write_placeholder
from harness.core.papers import collect_papers
from harness.core.profile import profile, same_content, summary_markdown
from harness.core.pr_report import (
    candidates_pr_body,
    issue_comment_markdown,
    plan_pr_body,
    result_pr_body,
)
from harness.core.query import QueryError, check_publishability, run_approved_query
from harness.core.scaffold import scaffold_workflows
from harness.core.sources import NotVerified, open_source
from harness.core.spec import SpecError, draft_spec, load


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
    p = argparse.ArgumentParser(prog="python -m harness.core")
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

    q = sub.add_parser("query")
    q.add_argument("spec")
    q.add_argument("name")
    q.add_argument("--file")
    q.add_argument("--queries-dir", default="research/queries")
    q.add_argument("--param", action="append", default=[])

    ds = sub.add_parser("draft-spec")
    ds.add_argument("file")
    ds.add_argument("--out", required=True)
    ds.add_argument("--record-unit", default="기록 1건 (확인 후 수정)")
    ds.add_argument("--approval", default="#1")

    cap = sub.add_parser("capability")
    cap.add_argument("analysis")

    ct = sub.add_parser("check-target")
    ct.add_argument("target", choices=["none", "github-actions-cpu", "azure-ai-foundry"])

    ve = sub.add_parser("verify-execution")
    ve.add_argument("spec")
    ve.add_argument("--plan-id", required=True)
    ve.add_argument("--merge-sha", required=True)
    ve.add_argument("--private", required=True, choices=["true", "false", "unknown"])
    ve.add_argument("--pages", required=True, choices=list(gates.PAGES_STATES))
    ve.add_argument("--expected-demo-image", default=None)

    cp = sub.add_parser("check-publish")
    cp.add_argument("rows_json")
    cp.add_argument("--min-cell-size", type=int, default=None,
                    help="사용하지 않음 (D-031). 예전 실행 틀 호환용으로만 받고 무시합니다.")

    pb = sub.add_parser("pr-body")
    pb.add_argument("kind", choices=["candidates", "plan", "result"])
    pb.add_argument("input_json")
    pb.add_argument("--profile", default=None)
    pb.add_argument("--paper", default=None)
    pb.add_argument("--execution", default=None)
    pb.add_argument("--verification", default=None)
    pb.add_argument("--paper-dive", default=None)
    pb.add_argument("--artifact-name", default=None)
    pb.add_argument("--run-url", default=None)
    pb.add_argument("--out", default=None)

    ic = sub.add_parser("issue-comment")
    ic.add_argument("stage", choices=["plan", "result"])
    ic.add_argument("--pr-number", required=True)
    ic.add_argument("--pr-url", default="")
    ic.add_argument("--summary", default="")
    ic.add_argument("--run-url", default="")
    ic.add_argument("--out", default=None)

    col = sub.add_parser("collect-papers")
    col.add_argument("config")
    col.add_argument("--limit", type=int, default=20)
    col.add_argument("--out", required=True)

    sc = sub.add_parser("scaffold-workflows")
    sc.add_argument("config")
    sc.add_argument("--root", default=".")

    pd = sub.add_parser("paper-dive")
    pd.add_argument("action", choices=["placeholder", "check"])
    pd.add_argument("target", help="placeholder: 이슈 폴더, check: paper-dive.json")
    pd.add_argument("--recommended", default="research/recommended")
    pd.add_argument("--require-ai", action="store_true", help="check 시 generated_by=ai-deep-dive 여야 통과")

    bn = sub.add_parser("bundle")
    bn.add_argument("issue_dir")
    bn.add_argument("--out", required=True)

    pg = sub.add_parser("progress")
    pg.add_argument("--root", default=".")

    g = sub.add_parser("gate0")
    g.add_argument("--comment-file", default="gate0-comment.md")

    r = sub.add_parser("setup-report")
    r.add_argument("--demo-ok", required=True)
    r.add_argument("--demo-checked", default="true", choices=["true", "false"])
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
        actual_hash = source.sha256()
    finally:
        source.close()
    if problems:
        _fail("데이터 점검 실패:\n" + "\n".join(f"- {x}" for x in problems))
    roles = ", ".join(f"{k} {v}" for k, v in sorted(role_counts(spec).items()))
    print(f"OK 열 {len(spec['columns'])}개 ({roles})")
    if actual_hash:
        print(f"기록 데이터 파일 sha256 {actual_hash}")
        if spec.get("sha256") and spec["sha256"] != actual_hash:
            print("참고: 설명서의 sha256과 다른 파일입니다. 기록 모드라 실행은 계속합니다.")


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


def _parse_params(items: list[str]) -> dict:
    out = {}
    for item in items:
        if "=" not in item:
            _fail(f"매개변수는 이름=값 형식이어야 합니다: {item}")
        k, v = item.split("=", 1)
        out[k] = v
    return out


def _cmd_query(a: argparse.Namespace) -> None:
    spec, source = _open(a.spec, a.file)
    try:
        result = run_approved_query(
            source, spec, a.name, _parse_params(a.param), queries_dir=a.queries_dir
        )
    except QueryError as error:
        _fail(str(error))
    finally:
        source.close()
    print(json.dumps(result, ensure_ascii=False, indent=2))


def _cmd_draft_spec(a: argparse.Namespace) -> None:
    try:
        doc = draft_spec(a.file, record_unit=a.record_unit, approval=a.approval)
    except SpecError as error:
        _fail(str(error))
    out = Path(a.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(doc, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"OK {out} · 열 {len(doc['columns'])}개 추론 완료 (역할과 의미를 확인해 주세요)")


def _cmd_capability(a: argparse.Namespace) -> None:
    doc = json.loads(Path(a.analysis).read_text(encoding="utf-8"))
    verdict = assess_capability(doc.get("model_request", {}))
    print(json.dumps(verdict, ensure_ascii=False, indent=2))


def _cmd_check_target(a: argparse.Namespace) -> None:
    verdict = check_build_time_target(a.target)
    print(json.dumps(verdict, ensure_ascii=False, indent=2))
    if not verdict["ready"]:
        sys.exit(1)


def _cmd_verify_execution(a: argparse.Namespace) -> None:
    try:
        spec = load(a.spec)
    except SpecError as error:
        _fail(str(error))
    problems = gates.verify_approved_execution(
        spec,
        plan_id=a.plan_id,
        merge_sha=a.merge_sha,
        private=a.private,
        pages=a.pages,
        expected_demo_image=a.expected_demo_image,
    )
    if problems:
        _fail("승인 실행 검증 실패:\n" + "\n".join(f"- {x}" for x in problems))
    print("OK 승인 실행 검증")


def _cmd_check_publish(a: argparse.Namespace) -> None:
    raw = json.loads(Path(a.rows_json).read_text(encoding="utf-8"))
    rows = raw.get("rows", []) if isinstance(raw, dict) else raw
    verdict = check_publishability(rows)
    print(json.dumps(verdict, ensure_ascii=False, indent=2))


def _load_opt_json(path: str | None) -> dict | None:
    if not path:
        return None
    p = Path(path)
    if not p.is_file():
        return None
    return json.loads(p.read_text(encoding="utf-8"))


def _cmd_pr_body(a: argparse.Namespace) -> None:
    doc = json.loads(Path(a.input_json).read_text(encoding="utf-8"))
    if a.kind == "candidates":
        body = candidates_pr_body(doc)
    elif a.kind == "plan":
        body = plan_pr_body(doc, profile=_load_opt_json(a.profile), paper=_load_opt_json(a.paper))
    else:
        body = result_pr_body(
            doc,
            execution=_load_opt_json(a.execution),
            verification=_load_opt_json(a.verification),
            paper_dive=_load_opt_json(a.paper_dive),
            artifact_name=a.artifact_name,
            run_url=a.run_url,
        )
    if a.out:
        out = Path(a.out)
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(body, encoding="utf-8")
    else:
        print(body)


def _cmd_issue_comment(a: argparse.Namespace) -> None:
    body = issue_comment_markdown(
        a.stage, pr_number=a.pr_number, pr_url=a.pr_url, summary=a.summary, run_url=a.run_url
    )
    if a.out:
        out = Path(a.out)
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(body, encoding="utf-8")
    else:
        print(body)


def _cmd_collect_papers(a: argparse.Namespace) -> None:
    cfg = json.loads(Path(a.config).read_text(encoding="utf-8"))
    doc = collect_papers(cfg, limit=a.limit)
    out = Path(a.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(doc, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"OK {out} · 후보 {len(doc['candidates'])}편 ({doc['source']})")


def _cmd_scaffold_workflows(a: argparse.Namespace) -> None:
    created = scaffold_workflows(a.config, root=a.root)
    print(f"OK 실행 틀 {len(created)}개 생성: {', '.join(created)}")


def _cmd_paper_dive(a: argparse.Namespace) -> None:
    if a.action == "placeholder":
        try:
            out = write_placeholder(a.target, a.recommended)
        except PaperDiveError as error:
            _fail(str(error))
        print(f"OK {out} (자리 표시본, AI 딥리서치 전)")
        return
    target = Path(a.target)
    if target.is_dir():
        target = target / "paper-dive.json"
    if not target.is_file():
        _fail(f"paper-dive.json이 없습니다: {target}")
    doc = json.loads(target.read_text(encoding="utf-8"))
    problems = validate_dive(doc)
    if a.require_ai and doc.get("generated_by") != "ai-deep-dive":
        problems.append("generated_by: AI 딥리서치 결과(ai-deep-dive)가 아닙니다.")
    if problems:
        _fail("paper-dive 형식 오류:\n" + "\n".join(f"- {x}" for x in problems))
    print(f"OK {a.target} ({doc.get('generated_by')})")


def _cmd_bundle(a: argparse.Namespace) -> None:
    try:
        manifest = create_bundle(a.issue_dir, a.out)
    except BundleError as error:
        _fail(str(error))
    print(f"OK {a.out} · 파일 {len(manifest['included_files'])}개 묶음 완료")


def _cmd_progress(a: argparse.Namespace) -> None:
    print(gates.progress_markdown(a.root))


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
        demo_checked=a.demo_checked == "true",
    )
    print(text)
    sys.exit(0 if ok else 1)


HANDLERS = {
    "validate": _cmd_validate,
    "preflight": _cmd_preflight,
    "check": _cmd_check,
    "profile": _cmd_profile,
    "summary": _cmd_summary,
    "query": _cmd_query,
    "draft-spec": _cmd_draft_spec,
    "capability": _cmd_capability,
    "check-target": _cmd_check_target,
    "verify-execution": _cmd_verify_execution,
    "check-publish": _cmd_check_publish,
    "pr-body": _cmd_pr_body,
    "issue-comment": _cmd_issue_comment,
    "collect-papers": _cmd_collect_papers,
    "scaffold-workflows": _cmd_scaffold_workflows,
    "paper-dive": _cmd_paper_dive,
    "bundle": _cmd_bundle,
    "progress": _cmd_progress,
    "gate0": _cmd_gate0,
    "setup-report": _cmd_setup_report,
}


def main(argv: list[str] | None = None) -> None:
    args = _build_parser().parse_args(argv)
    HANDLERS[args.cmd](args)


if __name__ == "__main__":
    main()
