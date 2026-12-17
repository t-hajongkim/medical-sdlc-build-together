"""본 분석 집계와 공개 초록만 독립 검토에 넘기고 같은 버전의 PR에 의견을 남긴다."""
import hashlib
import json
import os
import re
import subprocess
import sys
import unicodedata
from pathlib import Path

from harness.core.bundle import scan_for_identifiers
from harness.demo_model.baseline import MODEL_NAME
from harness.demo_model import densenet
from harness.recommend import narrative
from harness.recommend.dive import NOTICE as PAPER_NOTICE, CitationError, check_public_text, validate_sections
from harness.recommend.pr_report import _plain
from harness.recommend.probing import CONFIG, check, read, save, select
from harness.recommend.review import ALLOWED_COLUMNS
from harness.recommend.run_followup import api, is_public_demo, DEMO_BLOB

TOPICS = {"numbers": "수치", "sources": "출처", "interpretation": "해석 근거", "limitations": "한계"}
STATUS = {"consistent": "근거와 일치", "concern": "수정 검토", "uncertain": "판단 보류"}
METRICS = {"accuracy", "positive_rate", "sensitivity", "specificity"}
NOTICE = ("**본 분석 독립 AI 검토는 별도 PR 댓글에서 확인하세요.** 최신 실행의 의견이 없거나 실패했거나 "
          "분석 파일이 변경됐다면 미검토입니다. 코드 검사와 AI 의견은 승인이 아닙니다. "
          "수치와 출처, 해석 한계를 사람이 확인한 뒤 반영하세요.")


def approval_paths(base: Path) -> list[Path]:
    plan = base / "plan.json"
    return [plan] if "approval_basis" in read(plan) else [plan, base / "probing.json"]


def evidence_paths(base: Path) -> list[Path]:
    return approval_paths(base) + [base / f"{name}.json" for name in ("analysis", "execution-result", "verification")]


def selected_url(plan: dict, probe: dict | None) -> str:
    if "approval_basis" in plan:
        return plan["approval_basis"]["url"]
    if probe is None:
        raise ValueError("기존 계획의 사전 조사 파일이 없습니다.")
    return probe["answer"]["url"]


def plan_url(base: Path, plan: dict) -> str:
    return selected_url(plan, None if "approval_basis" in plan else read(base / "probing.json"))


def count_display(base: Path) -> str:
    from harness.demo_model.prepare_build import PRESETS

    plan = read(base / "plan.json")
    if "approval_basis" in plan or read(base / "probing.json")["answer"].get("visual") != "그룹별 건수와 비율을 함께 표시합니다.":
        return ""
    analysis = read(base / "analysis.json")
    if analysis["disclosure_status"] != "publishable":
        return ""
    query, = analysis["query_results"]
    key = query["query_name"].removeprefix("demo_cohort_by_")
    if key not in PRESETS or query["query_name"] != "demo_cohort_by_" + key:
        return ""
    groups = PRESETS[key][2]
    if plan["comparisons"][0]["values"] != list(groups):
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
        text = text.replace("ELI5 6단계, 대시보드에서 전체 내용 확인", "이 PR의 paper-dive.json에서 전체 내용 확인")
        text = text.replace("### 4. 독립 검증 결과:", "### 4. 코드 검사 결과:")
        text = text.replace("## 3. 독립 검증 (STEP 04b)", "## 3. 코드 검사 (STEP 04b)")
        text = text.replace("이 PR을 Merge하는 것은 검증된 연구 결과", "이 PR을 Merge하는 것은 연구 결과")
        text = NOTICE + "\n\n" + text
        number = os.environ.get("ISSUE_NUM", "")
        if re.fullmatch("[1-9][0-9]*", number):
            base = Path("research/analysis") / number
            if (base / "paper-dive.json").is_file():
                doc = read(base / "paper-dive.json")
                if "markdown" in doc:
                    validate_sections(doc)
                    plan = read(base / "plan.json")
                    _, paper = select(plan["reference_paper"], plan_url(base, plan))
                    if (doc["issue_number"] != int(number) or doc["url"] != paper["url"]
                            or doc["title"] != paper["title"] or doc["abstract"] != paper["abstract"]):
                        raise ValueError("보고서와 선택한 논문이 다릅니다.")
                    article = narrative.parse(doc["markdown"], "paper")
                    text += f"\n\n### 논문 해설 · {doc['scope']}\n\n{PAPER_NOTICE}\n\n{article.markdown()}\n"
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


class ReviewError(ValueError):
    """외부 응답을 포함하지 않는 검토 안내."""


def unique_fields(items: list) -> dict:
    if len(dict(items)) != len(items):
        raise ReviewError("응답에 중복 키가 있습니다. 각 항목을 한 번만 작성해 검토를 다시 요청하세요.")
    return dict(items)


def unsafe_reason(reason: str) -> bool:
    text = unicodedata.normalize("NFKC", reason)
    if (scan_for_identifiers(text) or any(unicodedata.category(c) in {"Cc", "Cf"} for c in text)
            or re.search(r"[<>@#`|\[\]\\]|https?:", text, re.I)):
        return True
    # 승인 범위를 가리키는 명사구만 제외하고 별도의 승인·병합 선언은 차단한다.
    text = re.sub(r"(?<!\w)승인(?:된)? (?:조회|집계|계획|범위|조건|모델)(?=$|[^\w]|[은는이가을를의과와에로만뿐도])", "", text)
    return bool(re.search(r"승인|통과|병합|merge|approv", re.sub(r"\s+", "", text), re.I))


def review_response(path: Path, source: Path) -> dict:
    text = narrative.receive(path, source, "write_review")
    return {"markdown": text, "fingerprint": read(source)["fingerprint"]}


def render(request: dict, answer: dict, sha: str) -> str:
    paper = request["paper"]
    if isinstance(answer, dict) and set(answer) == {"markdown", "fingerprint"}:
        if not request.get("fingerprint") or answer["fingerprint"] != request["fingerprint"]:
            raise ReviewError("이번 요청의 지문과 다릅니다.")
        try:
            article = narrative.parse(answer["markdown"], "review")
            groups = {row["group"] for row in request["counts"]}
            if not set(re.findall(r"\bG[0-9]+", article.text)) <= groups:
                raise ReviewError("승인 집계에 없는 그룹입니다.")
        except ValueError as exc:
            raise ReviewError(str(exc)) from None
        lines = ["### 본 분석 독립 AI 검토 의견 (승인 아님)", "",
                 f"대상 `{sha}` | 공개 초록 `{paper['id']}` | `analysis.json`, `execution-result.json`",
                 "AI 의견은 미검증입니다. 원자료 재계산이나 수치 검증, 승인으로 간주하지 마세요.", ""]
        for title, items in article.display():
            lines.extend(f"- **{_plain(title)}**: {_plain(line)}" for line in items)
        lines.extend(["", "계획이나 결과가 바뀌면 이 의견은 무효입니다. 최종 판단은 연구자가 합니다."])
        return "\n".join(lines)
    common = {"counts", "conditions", "fingerprint", "findings"}
    if isinstance(answer, dict):
        answer = answer.copy()
        quote = answer.pop("quote", "")
        try:
            check_public_text(quote)
        except CitationError as error:
            raise ReviewError(error.reason) from None
    if isinstance(answer, dict) and set(answer) == common | {"paper"}:
        if not isinstance(answer["paper"], dict) or set(answer["paper"]) != {"id", "url"}:
            raise ReviewError("논문 정보는 ID와 URL만 허용합니다. 응답 형식을 확인하세요.")
        answer = {k: answer[k] for k in common} | answer["paper"]
    if not isinstance(answer, dict) or set(answer) != common | {"id", "url"}:
        raise ReviewError("응답 필드가 누락되거나 중복·추가됐습니다. 검토 응답 형식을 확인하세요.")
    if any(answer[k] != paper[k] for k in ("id", "url")):
        raise ReviewError("논문 ID 또는 URL이 다릅니다. 계획에서 선택한 논문을 확인하세요.")
    if answer["fingerprint"] != request["fingerprint"]:
        raise ReviewError("이번 요청의 지문과 다릅니다. 이전 응답을 재사용하지 마세요.")
    for key, label in (("counts", "그룹별 건수"), ("conditions", "평가 조건과 지표")):
        if json.dumps(answer[key], sort_keys=True) != json.dumps(request[key], sort_keys=True):
            raise ReviewError(f"{label} 불일치입니다. 승인 집계와 검토 입력을 대조하세요.")
    if not isinstance(answer["findings"], dict) or set(answer["findings"]) != set(TOPICS):
        raise ReviewError("검토 항목이 다릅니다. 수치, 출처, 해석, 한계 네 항목을 확인하세요.")
    quote = " ".join(quote.replace("`", "'").split()) if isinstance(quote, str) else ""
    lines = ["### 본 분석 독립 AI 검토 의견 (승인 아님)", "",
             f"대상 `{sha}` | 공개 초록 `{paper['id']}` | `analysis.json`, `execution-result.json`",
             PAPER_NOTICE, f"AI가 제시한 발췌: `{quote or '미제공'}`", "",
             "G1부터 승인 계획의 비교 값 순서입니다. 원자료 재계산이나 논문 단독 해설 검증은 하지 않았습니다.", ""]
    for key, title in TOPICS.items():
        finding = answer["findings"][key]
        if (not isinstance(finding, dict) or set(finding) != {"status", "reason"}
                or not isinstance(finding["status"], str) or finding["status"] not in STATUS):
            raise ReviewError(f"{title} 검토의 판정과 이유 형식을 확인하세요.")
        reason = finding["reason"]
        if (not isinstance(reason, str) or not 10 <= len(reason.strip()) <= 240 or not re.search("[가-힣]", reason)
                or unsafe_reason(reason)):
            raise ReviewError(f"{title} 근거는 식별 정보, 링크, 승인 선언 없는 한국어 한 줄로 작성하세요.")
        lines.append(f"- **{title} ({STATUS[finding['status']]})**: {reason}")
    lines += ["", "계획, 집계, 평가 또는 코드 검사 파일이 바뀌면 이 의견은 무효입니다. 최종 판단은 연구자가 합니다."]
    return "\n".join(lines)


def retry_source(repo: str, issue: str, number: str, branch: str) -> str:
    match = re.fullmatch(rf"research/result-{issue}-([1-9]\d*)", branch)
    if not match or os.environ["REVIEW_PR"] != number:
        raise ReviewError("원 Issue에서 생성된 결과 PR 번호를 확인하세요.")
    root = f"repos/{repo}"
    if api(f"{root}/git/ref/heads/main")["object"]["sha"] != os.environ["GITHUB_SHA"]:
        raise ReviewError("main이 변경됐습니다. 최신 main에서 검토만 다시 요청하세요.")
    run = api(f"{root}/actions/runs/{match[1]}")
    first, = api(f"{root}/pulls/{number}/commits?per_page=1")
    sha = first["sha"]
    if (run["path"] != ".github/workflows/research-run.yml" or run["head_branch"] != "main"
            or run["head_repository"]["full_name"] != repo or run["status"] != "completed"
            or run["event"] not in ("push", "workflow_dispatch")
            or (run["event"] == "workflow_dispatch" and run["display_title"] != f"Research run #{issue}")
            or (first.get("author") or {}).get("login") != "github-actions[bot]"
            or [p["sha"] for p in first["parents"]] != [run["head_sha"]]
            or not re.fullmatch("[a-f0-9]{40}", sha)):
        raise ReviewError("원 실행과 자동 생성된 결과 커밋의 출처를 확인하세요.")
    expected = {f"research/analysis/{issue}/{name}.json" for name in
                ("analysis", "execution-result", "verification", "paper-dive")}
    files = api(f"{root}/commits/{sha}")["files"]
    if {f["filename"] for f in files} != expected or any(f["status"] != "added" for f in files):
        raise ReviewError("원 결과 커밋이 표준 결과 파일 네 개와 다릅니다.")
    return sha


def snapshot(issue: str, number: str, sha: str) -> tuple[dict, str]:
    repo = os.environ["GITHUB_REPOSITORY"]
    if not re.fullmatch("[1-9][0-9]*", issue) or not re.fullmatch("[1-9][0-9]*", number):
        raise ValueError("결과 PR과 실행 버전을 확인하세요.")
    pr = json.loads(subprocess.check_output(["gh", "api", f"repos/{repo}/pulls/{number}"]))
    head = pr["head"]
    if (pr["state"] != "open" or pr["base"]["ref"] != "main" or head["repo"]["full_name"] != repo
            or pr["user"]["login"] != "github-actions[bot]"):
        raise ValueError("이번 실행의 열린 결과 PR이 아닙니다.")
    if os.environ.get("REVIEW_PR"):
        sha = retry_source(repo, issue, number, head["ref"])
    elif (head["ref"] != f"research/result-{issue}-{os.environ['GITHUB_RUN_ID']}"
          or not re.fullmatch("[0-9a-f]{40}", sha)):
        raise ReviewError("현재 실행이 만든 결과 PR과 커밋을 확인하세요.")
    subprocess.run(["git", "fetch", "--no-tags", "origin", f"refs/pull/{number}/head"], check=True)
    current = subprocess.check_output(["git", "rev-parse", "FETCH_HEAD"], text=True).strip()
    base = Path("research/analysis") / issue
    paths = [base / f"{name}.json" for name in ("plan", "probing", "analysis", "execution-result", "verification")]
    if current != head["sha"]:
        raise ValueError("PR이 변경됐습니다.")
    subprocess.run(["git", "merge-base", "--is-ancestor", sha, current], check=True)
    subprocess.run(["git", "diff", "--quiet", sha, current, "--", *paths], check=True)
    subprocess.run(["git", "diff", "--quiet", "HEAD", sha, "--", *paths[:2]], check=True)
    def at_commit(path: Path) -> dict:
        return json.loads(subprocess.check_output(["git", "show", f"{sha}:{path.as_posix()}"]))

    plan = at_commit(paths[0])
    probe = None if "approval_basis" in plan else at_commit(paths[1])
    request = checked_evidence(issue, plan, probe, *(at_commit(path) for path in paths[2:]))
    binding = [sha, number, os.environ["GITHUB_RUN_ID"], os.environ["GITHUB_RUN_ATTEMPT"], request]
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
        _, paper = select(plan["reference_paper"], selected_url(plan, probe))
    except (ValueError, KeyError, TypeError):
        raise ValueError("PAPER: 공개 논문 근거 확인 실패") from None
    return evidence(plan, paper, analysis, execution)


def local_evidence(base: Path, files: list[Path]) -> dict:
    plan, *legacy, analysis, execution, verification = map(read, files)
    return checked_evidence(base.name, plan, legacy[0] if legacy else None, analysis, execution, verification)


def check_public_result(issue: str) -> None:
    base = Path("research/analysis") / issue
    local_evidence(base, evidence_paths(base))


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
        raise ReviewError("검토 입력이 바뀌었습니다. 승인 조건과 결과를 대조한 뒤 다시 요청하세요.")
    try:
        answer = review_response(temp / "response/ai-verification.json", temp / "request.json")
    except (ValueError, FileNotFoundError):
        raise ReviewError("이번 검토 입력과 연결된 의견을 확인할 수 없습니다.") from None
    body = render(request, answer, current)
    latest = api(f"repos/{os.environ['GITHUB_REPOSITORY']}/pulls/{number}")
    if latest["state"] != "open" or latest["base"]["ref"] != "main" or latest["head"]["sha"] != current:
        raise ReviewError("검토 직전 PR이 변경됐습니다. 최신 버전으로 검토를 다시 요청하세요.")
    body += f"\n\n[실행 기록]({os.environ['GITHUB_SERVER_URL']}/{os.environ['GITHUB_REPOSITORY']}/actions/runs/{os.environ['GITHUB_RUN_ID']}/attempts/{os.environ['GITHUB_RUN_ATTEMPT']})"
    subprocess.run(["gh", "api", f"repos/{os.environ['GITHUB_REPOSITORY']}/pulls/{number}/reviews",
                    "--input", "-", "--silent"], check=True,
                   input=json.dumps({"event": "COMMENT", "commit_id": current, "body": body}).encode())


if __name__ == "__main__":
    try:
        main()
    except ReviewError as error:
        if os.environ.get("GITHUB_ENV"):
            with open(os.environ["GITHUB_ENV"], "a", encoding="utf-8") as out:
                print(f"REVIEW_ERROR={error}", file=out)
        raise SystemExit(str(error)) from None
