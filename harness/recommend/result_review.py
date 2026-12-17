"""본 분석 집계와 공개 초록만 독립 검토에 넘기고 같은 버전의 PR에 의견을 남긴다."""
import hashlib
import json
import os
import re
import subprocess
import sys
from pathlib import Path

from harness.core.bundle import scan_for_identifiers
from harness.demo_model.baseline import MODEL_NAME
from harness.demo_model import densenet
from harness.recommend.probing import CONFIG, check, read, save, select
from harness.recommend.review import ALLOWED_COLUMNS
from harness.recommend.run_followup import api, is_public_demo, DEMO_BLOB

TOPICS = {"numbers": "수치", "sources": "출처", "interpretation": "해석 근거", "limitations": "한계"}
STATUS = {"consistent": "근거와 일치", "concern": "수정 검토", "uncertain": "판단 보류"}
METRICS = {"accuracy", "positive_rate", "sensitivity", "specificity"}
NOTICE = ("**본 분석 독립 AI 검토는 별도 PR 댓글에서 확인하세요.** 최신 실행의 의견이 없거나 실패했거나 "
          "분석 파일이 변경됐다면 미검토입니다. 코드 검사와 AI 의견은 승인이 아닙니다. "
          "수치와 출처, 해석 한계를 사람이 확인한 뒤 반영하세요.")


def count_display(base: Path) -> str:
    from harness.demo_model.prepare_build import PRESETS

    if read(base / "probing.json")["answer"].get("visual") != "그룹별 건수와 비율을 함께 표시합니다.":
        return ""
    analysis = read(base / "analysis.json")
    if analysis["disclosure_status"] != "publishable":
        return ""
    query, = analysis["query_results"]
    key = query["query_name"].removeprefix("demo_cohort_by_")
    if key not in PRESETS or query["query_name"] != "demo_cohort_by_" + key:
        return ""
    groups = PRESETS[key][2]
    if read(base / "plan.json")["comparisons"][0]["values"] != list(groups):
        raise ValueError("승인된 비교 그룹이 다릅니다.")
    counts = {}
    for row in query["rows"]:
        if (set(row) != {"comparison_group", "n_records"} or row["comparison_group"] not in groups
                or row["comparison_group"] in counts or type(row["n_records"]) is not int or row["n_records"] < 0):
            raise ValueError("승인된 그룹별 건수를 확인하세요.")
        counts[row["comparison_group"]] = row["n_records"]
    total = sum(counts.values())
    lines = ["### 승인 조회에 포함된 영상 중 그룹별 비율", "", "| 그룹 | 건수 / 합계 | 비율 |", "|---|---:|---:|"]
    for group, n in counts.items():
        percent = f"{n / total:.1%}" if total else "계산 불가"
        lines.append(f"| {group} | {n} / {total} | {percent} |")
    return "\n".join([*lines, "", "출처: `analysis.json`의 승인 집계. 환자 수나 모델 정답률이 아닙니다.", ""])


def label(path: Path) -> None:
    text = path.read_text(encoding="utf-8")
    if path.name == "comment.md":
        link = f"{os.environ['GITHUB_SERVER_URL']}/{os.environ['GITHUB_REPOSITORY']}/actions/runs/{os.environ['GITHUB_RUN_ID']}"
        text = f"연구 결과 PR #{os.environ['PR_NUM']}이 열렸습니다. [실행 기록]({link})\n\n{NOTICE}\n"
    else:
        text = text.replace("## 연구 결과와 독립 검증 보고", "## 연구 결과와 코드 검사 보고")
        text = text.replace("ELI5 6단계, 대시보드에서 전체 내용 확인", "[0]~[6], 이 PR의 paper-dive.json에서 전체 내용 확인")
        text = text.replace("### 4. 독립 검증 결과:", "### 4. 코드 검사 결과:")
        text = text.replace("## 3. 독립 검증 (STEP 04b)", "## 3. 코드 검사 (STEP 04b)")
        text = text.replace("이 PR을 Merge하는 것은 검증된 연구 결과", "이 PR을 Merge하는 것은 연구 결과")
        text = NOTICE + "\n\n" + text
        number = os.environ.get("ISSUE_NUM", "")
        if re.fullmatch("[1-9][0-9]*", number):
            base = Path("research/analysis") / number
            if (base / "execution-result.json").is_file() and read(base / "execution-result.json")["model"]["name"] == densenet.NAME:
                text = text.replace("원 논문 재현이 아닌 기준선 비교", "사전 학습 영상 모델, 원 논문 재현 아님")
                text += "\n\n### DenseNet121 점수 해석\n\n" + " ".join(densenet.LIMITS)
            if (base / "probing.json").is_file():
                text += "\n\n" + count_display(base)
    path.write_text(text, encoding="utf-8")


def evidence(plan: dict, paper: dict, analysis: dict, execution: dict) -> dict:
    comparison, = plan["comparisons"]
    column = comparison["column"]
    groups = {str(value): f"G{i}" for i, value in enumerate(comparison["values"], 1)}
    if (column not in ALLOWED_COLUMNS or len(groups) != len(comparison["values"])
            or paper["id"] != plan["reference_paper"] or analysis["disclosure_status"] != "publishable"):
        raise ValueError("승인된 비교와 공개 가능한 집계가 필요합니다.")
    query, = analysis["query_results"]
    if [e["source_ref"] for e in analysis["evidence"]] != [f"research/queries/{query['query_name']}.sql"]:
        raise ValueError("집계 근거와 승인 조회가 다릅니다.")
    counts = []
    for row in query["rows"]:
        field = "comparison_group" if "comparison_group" in row else column
        if (set(row) != {field, "n_records"} or str(row[field]) not in groups
                or type(row["n_records"]) is not int or row["n_records"] < 0):
            raise ValueError("승인된 그룹별 기록 수만 검토할 수 있습니다.")
        counts.append({"group": groups[str(row[field])], "n_records": row["n_records"]})
    if not counts or query["params"] or len({c["group"] for c in counts}) != len(counts):
        raise ValueError("집계가 없거나 중복된 그룹 또는 조회 인자가 있습니다.")

    fixed = plan["planned_model"]
    model = {"none": "none", MODEL_NAME: "ZeroR", densenet.NAME: "DenseNet121"}.get(fixed["name"], "custom")
    if model == "DenseNet121":
        try:
            densenet.verify_dense(plan, analysis, execution)
        except (ValueError, KeyError, TypeError, IndexError):
            raise ValueError("MODEL: DenseNet121 평가 불일치") from None
    state = ("not_applicable", "not_run") if model == "none" else ("completed", "publishable")
    if (execution["model"]["name"] != fixed["name"] or execution["runtime"] != fixed["runtime"]
            or (execution["status"], execution["disclosure_status"]) != state
            or bool(execution["conditions"]) != (model != "none")):
        raise ValueError("MODEL: 승인 모델과 공개 가능한 평가 결과가 일치하지 않습니다.")
    conditions = []
    names = {f"{column}={value}": alias for value, alias in groups.items()}
    names["전체"] = "all"
    for item in execution["conditions"]:
        metrics = item["metrics"]
        if (item["name"] not in names or type(item["n_records"]) is not int or item["n_records"] < 0
                or (model != "DenseNet121" and set(metrics) not in (METRICS, METRICS | {"auc"}))
                or any(v is not None and (type(v) not in (float, int) or not 0 <= v <= 1) for v in metrics.values())):
            raise ValueError("MODEL: 허용한 그룹별 평가 지표만 검토할 수 있습니다.")
        conditions.append({"group": names[item["name"]], "n_records": item["n_records"], "metrics": metrics})
    if len({c["group"] for c in conditions}) != len(conditions):
        raise ValueError("MODEL: 평가 그룹이 중복됐습니다.")
    result = {"paper": {k: paper[k] for k in ("id", "url", "abstract")}, "column": column,
              "counts": counts, "model": model, "conditions": conditions}
    if scan_for_identifiers(json.dumps(result, ensure_ascii=False)):
        raise ValueError("PRIVACY: 검토 입력에 식별 정보 의심 항목이 있습니다.")
    return result


def render(request: dict, answer: dict, sha: str) -> str:
    paper = request["paper"]
    if (not isinstance(answer, dict) or set(answer) != {"id", "url", "quote", "counts", "conditions", "fingerprint", "findings"}
            or any(answer[k] != paper[k] for k in ("id", "url"))
            or answer["fingerprint"] != request["fingerprint"]
            or any(json.dumps(answer[k], sort_keys=True) != json.dumps(request[k], sort_keys=True)
                   for k in ("counts", "conditions"))
            or not isinstance(answer["quote"], str) or not 12 <= len(answer["quote"].strip()) <= 160
            or answer["quote"] not in paper["abstract"] or not isinstance(answer["findings"], dict)
            or set(answer["findings"]) != set(TOPICS)):
        raise ValueError("검토 대상, 표본 수, 초록 근거 또는 응답 항목이 다릅니다.")
    quote = answer["quote"].replace("`", "'").replace("\n", " ").replace("\r", " ")
    lines = ["### 본 분석 독립 AI 검토 의견 (승인 아님)", "",
             f"대상 `{sha}` | 공개 초록 `{paper['id']}` | `analysis.json`, `execution-result.json`",
             f"초록 근거: `{quote}`", "",
             "G1부터 승인 계획의 비교 값 순서입니다. 원자료 재계산이나 논문 단독 해설 검증은 하지 않았습니다.", ""]
    for key, title in TOPICS.items():
        finding = answer["findings"][key]
        if (not isinstance(finding, dict) or set(finding) != {"status", "reason"}
                or not isinstance(finding["status"], str) or finding["status"] not in STATUS):
            raise ValueError("판정 또는 이유가 없습니다.")
        reason = finding["reason"]
        if (not isinstance(reason, str) or not 10 <= len(reason.strip()) <= 240 or not re.search("[가-힣]", reason)
                or scan_for_identifiers(reason) or re.search(r"[\x00-\x1f<>@#`|\[\]\\]|https?:|승인|통과|merge", reason, re.I)):
            raise ValueError("검토 근거 문장을 확인하세요.")
        lines.append(f"- **{title} ({STATUS[finding['status']]})**: {reason}")
    lines += ["", "계획, 집계, 평가 또는 코드 검사 파일이 바뀌면 이 의견은 무효입니다. 최종 판단은 연구자가 합니다."]
    return "\n".join(lines)


def snapshot(issue: str, number: str, sha: str) -> tuple[dict, str]:
    repo = os.environ["GITHUB_REPOSITORY"]
    if not re.fullmatch("[1-9][0-9]*", issue) or not re.fullmatch("[1-9][0-9]*", number) or not re.fullmatch("[0-9a-f]{40}", sha):
        raise ValueError("결과 PR과 실행 버전을 확인하세요.")
    pr = json.loads(subprocess.check_output(["gh", "api", f"repos/{repo}/pulls/{number}"]))
    head = pr["head"]
    if (pr["state"] != "open" or pr["base"]["ref"] != "main" or head["repo"]["full_name"] != repo
            or head["ref"] != f"research/result-{issue}-{os.environ['GITHUB_RUN_ID']}"
            or pr["user"]["login"] != "github-actions[bot]"):
        raise ValueError("이번 실행의 열린 결과 PR이 아닙니다.")
    subprocess.run(["git", "fetch", "--no-tags", "origin", f"refs/pull/{number}/head"], check=True)
    current = subprocess.check_output(["git", "rev-parse", "FETCH_HEAD"], text=True).strip()
    base = Path("research/analysis") / issue
    paths = [base / f"{name}.json" for name in ("plan", "probing", "analysis", "execution-result", "verification")]
    if current != head["sha"]:
        raise ValueError("PR이 변경됐습니다.")
    subprocess.run(["git", "merge-base", "--is-ancestor", sha, current], check=True)
    subprocess.run(["git", "diff", "--quiet", sha, current, "--", *paths], check=True)
    subprocess.run(["git", "diff", "--quiet", "HEAD", sha, "--", *paths[:2]], check=True)
    plan, probe, analysis, execution, verification = [
        json.loads(subprocess.check_output(["git", "show", f"{sha}:{path.as_posix()}"])) for path in paths]
    request = checked_evidence(issue, plan, probe, analysis, execution, verification)
    binding = [sha, number, os.environ["GITHUB_RUN_ATTEMPT"], request]
    request["fingerprint"] = hashlib.sha256(json.dumps(binding, sort_keys=True).encode()).hexdigest()
    return request, current


def checked_evidence(issue, plan, probe, analysis, execution, verification):
    for name, doc in (("plan", plan), ("analysis", analysis), ("execution-result", execution), ("verification", verification)):
        try:
            check(doc, name)
        except ValueError as exc:
            raise ValueError(f"SCHEMA: {name}.json 양식 불일치") from exc
    for item in verification["checks"]:
        if item["passed"] is not True:
            reason = {"v-privacy": "PRIVACY: verification.json 식별 정보 검사",
                      "v-scope": "SCOPE: analysis.json 승인 조회",
                      "v-dense": "MODEL: execution-result.json 모델 평가"}
            raise ValueError(reason.get(item["id"], "CHECK: verification.json 코드 검사 실패"))
    if verification["passed"] is not True or verification["blocking_issues"]:
        raise ValueError("CHECK: verification.json 차단 항목")
    if (any(doc["issue_number"] != int(issue) for doc in (plan, analysis, verification))
            or execution.get("issue_number", int(issue)) != int(issue)
            or verification["target_file"] != f"research/analysis/{issue}/analysis.json"
            or analysis["query_results"][0]["query_name"] != read(CONFIG)["query_name"]):
        raise ValueError("SCOPE: verification.json 검사 또는 analysis.json 승인 조회가 일치하지 않습니다.")
    try:
        _, paper = select(plan["reference_paper"], probe["answer"]["url"])
    except (ValueError, KeyError, TypeError):
        raise ValueError("PAPER: 공개 논문 근거 확인 실패") from None
    return evidence(plan, paper, analysis, execution)


def check_public_result(issue: str) -> None:
    base = Path("research/analysis") / issue
    names = ("plan", "probing", "analysis", "execution-result", "verification")
    checked_evidence(issue, *(read(base / f"{name}.json") for name in names))


def main() -> None:
    mode = sys.argv[1]
    if mode == "check-public":
        root = "repos/" + os.environ["GITHUB_REPOSITORY"]
        if is_public_demo(root, api(root), api):
            if subprocess.check_output(["git", "hash-object", "data/data-source.json"], text=True).strip() != DEMO_BLOB:
                from harness.recommend.result_gate import fail

                fail("BINDING: 현재 작업의 데이터 설명서가 제공본과 다릅니다.")
            try:
                check_public_result(os.environ["ISSUE_NUM"])
            except (ValueError, KeyError, TypeError, IndexError) as exc:
                from harness.recommend.result_gate import evidence_failure

                evidence_failure(exc)
        return
    if mode == "label":
        label(Path(sys.argv[2]))
        return
    temp = Path(os.environ["RUNNER_TEMP"])
    number = os.environ["PR_NUM"]
    request, current = snapshot(os.environ["ISSUE_NUM"], number, os.environ["RESULT_SHA"])
    if mode == "request":
        save(temp / "request.json", request)
        return
    if mode != "publish" or request != read(temp / "request.json"):
        raise ValueError("검토 요청이 변경됐습니다.")
    body = render(request, read(temp / "response/ai-verification.json"), current)
    body += f"\n\n[실행 기록]({os.environ['GITHUB_SERVER_URL']}/{os.environ['GITHUB_REPOSITORY']}/actions/runs/{os.environ['GITHUB_RUN_ID']}/attempts/{os.environ['GITHUB_RUN_ATTEMPT']})"
    subprocess.run(["gh", "api", f"repos/{os.environ['GITHUB_REPOSITORY']}/pulls/{number}/reviews",
                    "--input", "-", "--silent"], check=True,
                   input=json.dumps({"event": "COMMENT", "commit_id": current, "body": body}).encode())


if __name__ == "__main__":
    main()
