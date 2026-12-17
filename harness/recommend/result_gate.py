"""사람이 승인한 입력과 같은 실행에서 검증한 공개 데모 집계만 이어서 사용한다."""
import base64
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory

from harness.core.bundle import BUNDLE_FILES, create_bundle, scan_for_identifiers
from harness.core.query import check_publishability
from harness.demo_model import baseline, densenet
from harness.demo_model.prepare_build import PRESETS
from harness.recommend import probing, result_review, run_followup


class GateError(ValueError):
    pass


def fail(code: str) -> None:
    if os.environ.get("GITHUB_ENV"):
        with open(os.environ["GITHUB_ENV"], "a", encoding="utf-8") as out:
            print(f"GATE_ERROR={code}", file=out)
    raise GateError(code) from None


def evidence_failure(exc: Exception) -> None:
    code = str(exc).partition(":")[0]
    if code not in {"SCHEMA", "PRIVACY", "SCOPE", "MODEL", "CHECK", "PAPER"}:
        code = "EVIDENCE"
    fail(f"{code}: 결과 근거 검사 실패")


def check_outputs(analysis: dict, execution: dict) -> None:
    for name, doc in (("analysis", analysis), ("execution-result", execution)):
        try:
            probing.check(doc, name)
        except ValueError:
            fail(f"SCHEMA: {name}.json")


def approval_digest(base: Path) -> str:
    return hashlib.sha256(b"".join(hashlib.sha256(path.read_bytes()).digest()
                                   for path in result_review.approval_paths(base))).hexdigest()


def unique(items: list) -> dict:
    if len(dict(items)) != len(items):
        fail("BINDING: JSON 중복 항목")
    return dict(items)


def mask_hashes(basis: dict, *, files_only: bool = False) -> None:
    if not isinstance(basis, dict) or not isinstance(basis.get("inputs"), dict) or not basis["inputs"]:
        fail("BINDING: 승인 근거 입력 형식 오류")
    if files_only:
        expected = probing.approval_files(probing.read(probing.CONFIG))
        if (any(not p.is_file() or not p.resolve().is_relative_to(Path.cwd()) for p in expected)
                or basis["inputs"] != {p.as_posix(): hashlib.sha256(p.read_bytes()).hexdigest() for p in expected}):
            fail("BINDING: 승인한 입력 파일과 해시가 다릅니다.")
    for key, value in basis["inputs"].items():
        if not isinstance(value, str) or not re.fullmatch("[0-9a-f]{64}", value):
            fail("BINDING: 승인 근거 해시 형식 오류")
        basis["inputs"][key] = "검증된 SHA256"
    if files_only:
        return
    for key in ("issue_hash", "request_hash"):
        if not isinstance(basis.get(key), str) or not re.fullmatch("[0-9a-f]{64}", basis[key]):
            fail("BINDING: 승인 근거 해시 형식 오류")
        basis[key] = "검증된 SHA256"
    if "build_sha" in basis:
        if not isinstance(basis["build_sha"], str) or not re.fullmatch("[0-9a-f]{40}", basis["build_sha"]):
            fail("BINDING: 구축 버전 형식 오류")
        basis["build_sha"] = "검증된 구축 버전"


def bundle(base: Path, out: Path) -> None:
    plan = json.loads((base / "plan.json").read_bytes(), object_pairs_hook=unique)
    if "approval_basis" not in plan:
        create_bundle(base, out)
        return
    # 재빌드에는 resolve의 지문이 없으므로 실제 입력 파일과 대조한 값만 검사 사본에서 구분한다.
    mask_hashes(plan["approval_basis"], files_only=True)
    with TemporaryDirectory() as temp:
        stage = Path(temp) / "analysis" / base.name
        stage.mkdir(parents=True)
        probing.save(stage / "plan.json", plan)
        for name in (*BUNDLE_FILES, "figure.svg"):
            if name != "plan.json" and (base / name).is_file():
                shutil.copyfile(base / name, stage / name)
        create_bundle(stage, out, profile_path=probing.PROFILE, recommended_dir=base.parent.parent / "recommended")


def privacy_scan(base: Path) -> str:
    # resolve에서 사람의 병합과 재계산 결과를 대조한 파일의 해시만 제외한다.
    if approval_digest(base) != os.environ.get("APPROVED_INPUTS"):
        fail("BINDING: plan.json 또는 probing.json 승인 버전 불일치")
    basis_path = result_review.approval_paths(base)[-1]
    texts = []
    for path in sorted(base.glob("*.json")):
        raw = path.read_text(encoding="utf-8")
        doc = json.loads(raw, object_pairs_hook=unique)
        label = path.name if path.stem in {"plan", "probing", "analysis", "execution-result",
                                           "verification", "paper-dive"} else "기타 JSON"
        if path == basis_path:
            mask_hashes(doc.get("approval_basis" if path.name == "plan.json" else "basis"))
            raw = json.dumps(doc, ensure_ascii=False)
        decoded = json.dumps(doc, ensure_ascii=False)
        if scan_for_identifiers(raw) or scan_for_identifiers(decoded):
            fail(f"PRIVACY: {label} 식별 정보 의심")
        texts.append(raw)
    return "\n".join(texts)


def expand(plan: dict, data: dict) -> dict:
    number = plan["issue_number"]
    comp, = plan["comparisons"]
    query = probing.read(probing.CONFIG)["query_name"]
    preset = query.removeprefix("demo_cohort_by_")
    fixed = plan["planned_model"]
    if (query != "demo_cohort_by_" + preset or preset not in PRESETS
            or (comp["column"], tuple(comp["values"])) != PRESETS[preset][1:]
            or fixed["name"] not in ("none", baseline.MODEL_NAME, densenet.NAME)):
        fail("CHECKPOINT: 제공 데모 승인 설정 불일치")
    rows = data["rows"]
    reason = check_publishability(rows)["reason"]
    summary = f"{len(rows)}행"
    analysis = {"issue_number": number, "generated_at": data["generated"], "verdict": "applicable",
                "verdict_reason": reason, "disclosure_status": "publishable",
                "query_results": [{"query_name": query, "params": {}, "summary": summary, "rows": rows}],
                "evidence": [{"claim": f"승인 쿼리 {query} 결과 ({summary})", "source_ref": f"research/queries/{query}.sql"}],
                "model_request": {"required": fixed["runtime"] != "none", "target_runtime": fixed["runtime"], "conditions": []}}
    execution = {"issue_number": number, "executed_at": data["executed"], "delivery": "artifact",
                 "runtime": fixed["runtime"], "conditions": data["conditions"]}
    if fixed["name"] == baseline.MODEL_NAME:
        execution = baseline.baseline_result(data["conditions"], data["executed"])
    elif fixed["name"] == densenet.NAME:
        execution.update(model=densenet.MODEL, limitations=densenet.LIMITS, status="completed", disclosure_status="publishable")
    else:
        execution.update(model={"name": "none", "version": "0.0.0", "is_substitute": False},
                         status="not_applicable", disclosure_status="not_run",
                         limitations=["모델 실행 없이 승인 집계와 문헌 딥리서치만으로 완료한 연구입니다."])
    return {"analysis.json": analysis, "execution-result.json": execution}


def binding(base: Path, payload: str) -> str:
    context = [os.environ[k] for k in ("GITHUB_REPOSITORY", "GITHUB_SHA", "GITHUB_RUN_ID", "ISSUE_NUM")]
    return hashlib.sha256(json.dumps([context, approval_digest(base), payload]).encode()).hexdigest()


def validated(base: Path, data: dict) -> dict:
    plan = probing.read(base / "plan.json")
    if (str(plan["issue_number"]) != os.environ["ISSUE_NUM"] or set(data) != {"rows", "conditions", "generated", "executed"}
            or any(not re.fullmatch(r"\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d(?:\.\d{1,6})?\+00:00", data[k])
                   for k in ("generated", "executed"))):
        fail("CHECKPOINT: 대상 또는 실행 시각 불일치")
    docs = expand(plan, data)
    analysis, execution = docs["analysis.json"], docs["execution-result.json"]
    check_outputs(analysis, execution)
    paper = {"id": plan["reference_paper"], "url": result_review.plan_url(base, plan), "abstract": ""}
    try:
        result_review.evidence(plan, paper, analysis, execution)
    except (ValueError, KeyError, TypeError, IndexError) as exc:
        evidence_failure(exc)
    if any(set(row) != {"comparison_group", "n_records"} for row in data["rows"]):
        fail("SCOPE: analysis.json 표준 그룹 열 불일치")
    if execution["model"]["name"] == baseline.MODEL_NAME:
        counts = {row["comparison_group"]: row["n_records"] for row in data["rows"]}
        comp, = plan["comparisons"]
        overall, *groups = execution["conditions"]
        if (overall["name"] != "전체" or overall["n_records"] < sum(counts.values())
                or [(item["name"], item["n_records"]) for item in groups] !=
                [(f"{comp['column']}={v}", counts.get(v, 0)) for v in comp["values"]]
                or any(set(item["metrics"]) != result_review.METRICS for item in execution["conditions"])):
            fail("MODEL: execution-result.json 기준선 그룹 또는 지표 불일치")
    if scan_for_identifiers(json.dumps(data, ensure_ascii=False)):
        fail("PRIVACY: 집계 또는 평가 지표")
    return docs


def pack(base: Path) -> tuple[str, str]:
    analysis = probing.read(base / "analysis.json")
    execution = probing.read(base / "execution-result.json")
    check_outputs(analysis, execution)
    data = {"generated": analysis["generated_at"], "executed": execution["executed_at"],
            "rows": analysis["query_results"][0]["rows"], "conditions": execution["conditions"]}
    docs = validated(base, data)
    if json.dumps(docs, sort_keys=True) != json.dumps(
            {"analysis.json": analysis, "execution-result.json": execution}, sort_keys=True):
        fail("CHECKPOINT: analysis.json 또는 execution-result.json 표준 집계 불일치")
    payload = base64.b64encode(json.dumps(data, allow_nan=False).encode()).decode()
    return payload, binding(base, payload)


def unpack(base: Path, payload: str, digest: str) -> dict:
    if not payload or binding(base, payload) != digest:
        fail("CHECKPOINT: 보존 집계 누락 또는 실행 무결성 불일치")
    return validated(base, json.loads(base64.b64decode(payload, validate=True), object_pairs_hook=unique))


def available(issue: str, *, start: bool) -> None:
    root = "repos/" + os.environ["GITHUB_REPOSITORY"]
    if run_followup.api(f"{root}/git/ref/heads/main")["object"]["sha"] != os.environ["GITHUB_SHA"]:
        fail("VERSION: main 변경")
    if run_followup.api(f"{root}/issues/{issue}")["state"] != "open":
        fail("ISSUE: 원 요청 닫힘")
    prs = run_followup.pages(f"{root}/pulls?state=open&base=main&per_page=100")
    if any(p["head"]["ref"].startswith(f"research/result-{issue}-") and
           (p["head"]["repo"] or {}).get("full_name") == os.environ["GITHUB_REPOSITORY"] for page in prs for p in page):
        fail("EXISTING: 열린 결과 PR 확인 필요")
    if start and (Path("research/analysis") / issue / "analysis.json").exists():
        fail("EXISTING: 이미 반영된 결과")


def verify_branch(base: Path) -> None:
    def git(*args: str) -> str:
        return subprocess.check_output(["git", *args]).decode()

    expected = {"analysis.json", "execution-result.json", "verification.json", "paper-dive.json"}
    files = git("diff", "--no-renames", "--name-only", "HEAD", "FETCH_HEAD").splitlines()
    if (git("show", "-s", "--format=%P", "FETCH_HEAD").strip() != os.environ["GITHUB_SHA"]
            or set(files) != {(base / name).as_posix() for name in expected}):
        fail("BINDING: 기존 결과 브랜치 출처 또는 변경 파일 불일치")
    for name in expected:
        path = base / name
        if not git("ls-tree", "FETCH_HEAD", "--", path.as_posix()).startswith("100644 blob "):
            fail("BINDING: 기존 결과 파일 유형 불일치")
        raw = git("show", f"FETCH_HEAD:{path.as_posix()}")
        previous = json.loads(raw, object_pairs_hook=unique)
        current = probing.read(path)
        time_key = {"verification.json": "verified_at", "paper-dive.json": "generated_at"}.get(name)
        if time_key and re.fullmatch(r"\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d\+00:00", previous.get(time_key, "")):
            current[time_key] = previous[time_key]
        if (json.dumps(previous, sort_keys=True) != json.dumps(current, sort_keys=True)
                or scan_for_identifiers(raw)):
            fail(f"BINDING: {name} 기존 결과 불일치")


def main() -> None:
    mode, = sys.argv[1:]
    issue = os.environ["ISSUE_NUM"]
    base = Path("research/analysis") / issue
    if mode == "bundle":
        if not re.fullmatch("[1-9][0-9]*", issue):
            fail("BINDING: 연구 번호 오류")
        bundle(base, Path(os.environ["RUNNER_TEMP"]) / f"research-report-{issue}")
        return
    if mode == "branch":
        verify_branch(base)
        return
    if mode in ("start", "publish"):
        available(issue, start=mode == "start")
        return
    root = "repos/" + os.environ["GITHUB_REPOSITORY"]
    if (not run_followup.is_public_demo(root, run_followup.api(root), run_followup.api)
            or subprocess.check_output(["git", "hash-object", "data/data-source.json"], text=True).strip()
            != run_followup.DEMO_BLOB or approval_digest(base) != os.environ.get("APPROVED_INPUTS")):
        fail("BINDING: 제공 데모 또는 승인 입력 불일치")
    try:
        if mode == "save":
            payload, digest = pack(base)
            with open(os.environ["GITHUB_OUTPUT"], "a", encoding="utf-8") as out:
                print(f"payload={payload}\ndigest={digest}", file=out)
        elif mode == "restore":
            docs = unpack(base, os.environ.get("PAYLOAD", ""), os.environ.get("DIGEST", ""))
            for name, doc in docs.items():
                probing.save(base / name, doc)
        else:
            fail("CHECKPOINT: 지원하지 않는 단계")
    except GateError:
        raise
    except (ValueError, KeyError, TypeError, IndexError):
        fail("CHECKPOINT: analysis.json 집계 또는 execution-result.json 평가 형식 불일치")


if __name__ == "__main__":
    main()
