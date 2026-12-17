"""GATE 1의 논문과 승인 범위를 고정하고 AI 설명과 실행 계획을 따로 검사한다."""
import base64
import hashlib
import json
import os
import re
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

import jsonschema

from harness.core.bundle import scan_for_identifiers
from harness.core.query import load_query
from harness.demo_model.baseline import MODEL_NAME
from harness.demo_model import densenet
from harness.recommend import narrative, public_text
from harness.recommend.dive import NOTICE, check_public_text, has_mention
from harness.recommend.pr_report import _plain
from harness.recommend.review import AUTOMATIC, REVIEWED, context, validate
from harness.foundry import require_executable
from harness.recommend.scaffold import EXTRA, FOCUS, check_run
from harness.recommend.run_followup import (
    BUILD, api, api_version, change_axis, check_delta, fingerprint, held_scope, resume_axis, retry_selection,
)

CONTRACTS = Path(__file__).resolve().parents[1] / "contracts"
PROFILE = Path("research/analysis/_profile/data-profile.json")
CONFIG = Path("research/config.json")
FIELDS = ("후보 ID", "논문 제목 또는 링크", "집중해서 비교할 임상 질문과 범위", "확인 관점", "추가 요청")
TEXT = {"purpose": "목적", "method": "방법", "unit": "논문 표본 단위", "labels": "정답 기준",
        "metrics": "평가 지표", "mapping": "변수 대응", "reason": "판단 근거", "requirements": "추가 준비",
        "limitations": "해석 한계", "visual": "예상 시각화와 이유"}


def read(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def save(path: Path, doc: dict) -> None:
    path.write_text(json.dumps(doc, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def check(doc: dict, schema: str) -> None:
    if not jsonschema.Draft202012Validator(read(CONTRACTS / f"{schema}.schema.json")).is_valid(doc):
        raise ValueError(f"{schema} 양식을 확인하세요.")


def fields(issue: dict, *, selection_only: bool = False) -> list[str]:
    if ("pull_request" in issue or issue["state"] != "open" or
            not (issue["title"].startswith("[논문 분석 요청]") or
                 any(label["name"] == "paper-analysis" for label in issue.get("labels", [])))):
        raise ValueError("열려 있는 논문 분석 요청 Issue만 가능합니다.")
    headings = "|".join(map(re.escape, FIELDS))
    parts = re.split(rf"(?m)^### ({headings})\n", issue["body"].replace("\r\n", "\n"))
    data = dict(zip(parts[1::2], (v.strip() for v in parts[2::2])))
    if parts[0].strip() or len(data) != len(parts) // 2 or data.keys() - set(FIELDS):
        raise ValueError("중복되거나 알 수 없는 항목입니다.")
    values = [data.get(k, "") for k in FIELDS]
    if selection_only:
        return values[:2]
    for i, options in ((3, FOCUS), (4, EXTRA)):
        if values[i] in ("", "_No response_", "None"):
            values[i] = options[0]
        if values[i] not in options:
            raise ValueError("승인 범위 밖의 요청입니다.")
    return values


def public_reference(cid: str, url: str) -> bool:
    source = cid.partition(":")[2]
    return bool((re.fullmatch(r"pubmed:\d+", cid) and url == f"https://pubmed.ncbi.nlm.nih.gov/{source}/")
             or (re.fullmatch(r"arxiv:(?:\d{4}\.\d{4,5}|[a-zA-Z.-]+/\d{7})(?:v\d+)?", cid)
                 and url == f"https://arxiv.org/abs/{source}")
             or (re.fullmatch(r"openalex:W\d+", cid) and
                 (url == f"https://openalex.org/{source}" or re.fullmatch(r"https://doi\.org/10\.\d{4,9}/[^\s<>]+", url))))


def select(cid: str, target: str) -> tuple[Path, dict]:
    matches = [(path, item) for path in Path("research/recommended").glob("*/candidates.json")
               for item in read(path)["candidates"] if item["id"] == cid]
    if len(matches) != 1:
        raise ValueError("main 후보 이력에서 ID를 하나로 확인할 수 없습니다.")
    path, paper = matches[0]
    url = paper["url"]
    if (not public_reference(cid, url) or not re.fullmatch(r"\d{4}-\d{2}-\d{2}", path.parent.name)
            or (target != url and public_text.title_key(target) != public_text.title_key(paper["title"]))
            or not paper["title"].strip()):
        raise ValueError("논문 제목 또는 링크를 확인하세요.")
    return path, paper | {"abstract": paper.get("abstract") or ""}


GROUPS = {
    "age": ("연령", r"연령|나이|\bage\b|age별"),
    "sex": ("성별", r"성별|남녀|\bsex\b|sex별"),
    "view_position": ("촬영 방향", r"촬영\s*방향|view_position|\bAP\s*/\s*PA"),
}


def conflicting_group(request: dict) -> bool:
    approved = request["comparison_column"]
    if approved not in GROUPS:
        return False
    topics = request.get("interest_topics", [])
    groups = {name for name, (label, pattern) in GROUPS.items()
              if label in topics or re.search(pattern, request.get("suggestion", ""), re.I)}
    return bool(groups - {approved})


def resume_comment(num: int, cid: str, *, change=False) -> dict:
    if not re.fullmatch("[1-9][0-9]*", cid):
        raise ValueError("재개 댓글 번호를 확인하세요.")
    repo = os.environ["GITHUB_REPOSITORY"]
    comment = json.loads(subprocess.check_output(["gh", "api", f"repos/{repo}/issues/comments/{cid}"]))
    if (comment["issue_url"] != f"{os.environ['GITHUB_API_URL']}/repos/{repo}/issues/{num}"
            or comment["user"]["type"] != "User" or not (change_axis if change else resume_axis)(comment["body"])
            or comment["created_at"] != comment["updated_at"]):
        raise ValueError("원 Issue의 명시적인 범위 선택 댓글을 확인하세요.")
    actor = comment["user"]["login"]
    perm = json.loads(subprocess.check_output(["gh", "api", f"repos/{repo}/collaborators/{actor}/permission"]))
    if perm["permission"] not in {"write", "maintain", "admin"}:
        raise ValueError("재개 요청자의 쓰기 권한을 확인하세요.")
    return comment


def build_choice(issue: dict, cfg: dict, held: str, hold_id: int, pr_number: str) -> dict:
    from tempfile import TemporaryDirectory
    from harness.recommend.scaffold import check_build, scaffold_workflows

    repo = os.environ["GITHUB_REPOSITORY"]
    sha = subprocess.check_output(["git", "log", "--first-parent", "-1", "--format=%H", "--", CONFIG.as_posix()],
                                  text=True).strip()
    if not pr_number:
        matches = [str(p["number"]) for p in api(f"repos/{repo}/commits/{sha}/pulls")
                   if p.get("merge_commit_sha") == sha and BUILD.fullmatch(p["title"])]
        if len(matches) != 1:
            raise ValueError("변경된 승인 설정과 연결된 구축 PR을 확인하세요.")
        pr_number = matches[0]
    if not re.fullmatch("[1-9][0-9]*", pr_number):
        raise ValueError("변경 PR 번호 오류")
    pr = api(f"repos/{repo}/pulls/{pr_number}")
    marker = BUILD.fullmatch(pr["title"])
    if not marker or not hold_id or int(marker[2]) <= hold_id or int(marker[1]) != issue["number"]:
        raise ValueError("보류한 원 Issue와 변경 요청을 확인하세요.")
    comment = resume_comment(issue["number"], marker[2], change=True)
    before = subprocess.check_output(["git", "show", f"{sha}^1:research/config.json"]).decode()
    files = subprocess.check_output(["git", "diff", "--no-renames", "--name-only", sha + "^1", sha], text=True).splitlines()
    if fingerprint(before) != held or comment["created_at"] > pr["created_at"]:
        raise ValueError("보류 당시 설정 또는 변경 요청 시점이 다릅니다.")
    check_delta(pr, repo, sha, issue["number"], marker[2], change_axis(comment["body"]), json.loads(before), cfg, files)
    check_build(Path("."))
    form = Path(".github/ISSUE_TEMPLATE/paper-analysis.yml")
    with TemporaryDirectory() as folder:
        scaffold_workflows(CONFIG, root=folder)
        if form.read_bytes() != (Path(folder) / form).read_bytes():
            raise ValueError("변경된 연구 질문과 표준 요청 양식이 다릅니다.")
    return {"build_pr": pr_number, "build_sha": sha, "change_comment": marker[2]}


def prepare(issue: dict, created: str | None = None, resume: str = "", build: str = "") -> tuple[dict, dict, dict]:
    cid, target, question, focus, extra = fields(issue)
    path, paper = select(cid, target)
    cfg, profile = read(CONFIG), read(PROFILE)
    check(profile, "data-profile")
    if not isinstance(cfg.get("research_question"), str) or not cfg["research_question"].strip():
        raise ValueError("구축 때 승인한 연구 질문이 필요합니다.")
    if question in ("_No response_", "비교할 임상 질문을 입력해 주세요."):
        question = ""
    fixed, comp, query = cfg["fixed_model"], cfg["comparison"], cfg["query_name"]
    require_executable(fixed)
    model, runtime = fixed["name"], fixed["target"]
    if (not re.fullmatch(r"[a-z0-9_-]+(?:/[a-z0-9_-]+)*", query) or (model == "none") != (runtime == "none")
            or ("densenet" in re.sub("[^a-z]", "", model.lower()) and model != densenet.NAME)
            or cfg.get("record_unit", profile["record_unit"]) != profile["record_unit"]):
        raise ValueError("승인한 조회·모델·기록 단위를 확인하세요.")
    inputs = [CONFIG, PROFILE, Path(f"research/queries/{query}.sql")]
    if model == densenet.NAME:
        from harness.recommend.scaffold import check_build

        check_build(Path.cwd())
        inputs.extend(map(Path, ("data/data-source.json", "harness/demo_model/densenet.py",
                                 "data/container-example/images.py", "requirements-densenet.txt")))
    if runtime != "none":
        inputs.append(Path("research/scripts/prepare_model_input.sh"))
        inputs.extend(sorted(p for p in Path("research/model").rglob("*") if p.is_file()))
    if any(not p.is_file() or not p.stat().st_size for p in inputs):
        raise ValueError("승인 파일이 없습니다.")
    load_query(query, "research/queries")
    request = context(cfg, profile, [paper])
    choice = {}
    if build or os.environ.get("STUDY_GATE") == "1" or (resume and created):
        held, hold_id = held_scope(issue, os.environ["GITHUB_REPOSITORY"])
        if build or (held and held != hashlib.sha256(CONFIG.read_bytes()).hexdigest()):
            choice = build_choice(issue, cfg, held, hold_id, build)
        if resume and (not hold_id or int(resume) <= hold_id or choice):
            raise ValueError("최신 보류 뒤에 기존 조건을 명시적으로 선택하세요.")
    if resume:
        comment = resume_comment(issue["number"], resume)
        if resume_axis(comment["body"]) not in {"approved", comp["column"]}:
            raise ValueError("재개 댓글의 비교 기준이 기존 승인과 다릅니다.")
        question = "기존 승인 범위 선택 (재개 댓글 " + resume + ")"
    elif choice:
        question = f"변경 승인 PR #{choice['build_pr']} (댓글 {choice['change_comment']})"
    elif (question and question != cfg["research_question"] and paper.get("review_status") in (AUTOMATIC, REVIEWED)
            and question == paper.get("review", {}).get("question")):
        request["suggestion"] = validate([paper], [dict(paper["review"], id=cid, url=paper["url"])])[cid]["question"]
    elif question and question != cfg["research_question"]:
        # 자유 입력은 보관하거나 전달하지 않고 공개된 비교 관점만 분류한다.
        relevant = re.sub(r"(성별|연령대?|촬영\s*방향)(?:이|가)?\s*(?:아닌|말고|대신)", "", question)
        request["interest_topics"] = [label for label, pattern in GROUPS.values() if re.search(pattern, relevant, re.I)]
        request["interest_topics"].extend(topic for topic in ("소견", "오류", "정확도") if topic in question)
        question = "별도 관심사 (원문 비공개)"
    elif not question:
        question = "미입력"
    column = request["comparison_column"]
    cols = {c["name"]: c for c in profile["columns"] if c["name"] in request["columns"]}
    if (not column or not profile["n_records"] or not profile["n_subjects"] or
            not any(isinstance(n, int) and n > 0 for n in cols[column]["distribution"].values())
            or cols[column]["missing_rate"] == 1):
        raise ValueError("비교 열의 허용 집계가 부족합니다.")
    metrics = cfg.get("metrics")
    demo = query in {"demo_cohort_by_age", "demo_cohort_by_view", "demo_cohort_by_sex"}
    if demo:
        metrics = ["그룹별 영상 건수"]
        if model == MODEL_NAME:
            label = cols.get("findings_label")
            if (not label or label["role"] != "label" or not label["distribution"] or label["missing_rate"] == 1):
                raise ValueError("기준선 라벨을 확인할 수 없습니다.")
            metrics += ["소견 없음(No Finding) 라벨 비율", "ZeroR 정확도", "ZeroR 민감도", "ZeroR 특이도"]
        elif model == densenet.NAME:
            metrics.append("전체 및 그룹별 18개 소견 평균 점수(0~1, 2장 이상)")
        elif runtime != "none":
            raise ValueError("데모에 승인된 모델이 아닙니다.")
    unit = profile["record_unit"]
    if not unit.strip() or not cfg["research_question"].strip():
        raise ValueError("승인한 분석 단위와 질문이 필요합니다.")
    request.update(focus=focus, extra=extra, n_records=profile["n_records"], n_subjects=profile["n_subjects"],
                   unit=unit if unit in {"흉부 X선 영상 1장", "영상 한 장", "환자 1명", "방문 1건"} else "미확인",
                   columns_info={k: [v["role"], v["missing_rate"]] for k, v in cols.items()})
    if demo:
        request["approved_metrics"] = metrics
    num = issue["number"]
    plan = {
        "issue_number": num, "study_id": f"study-{num}",
        "created_at": created or datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "reference_paper": cid, "research_question": cfg["research_question"], "record_unit": unit,
        "cohort_criteria": {"inclusion": [f"승인 조회 {query}의 대상"], "exclusion": ["승인 조회 조건 밖의 기록"]},
        "comparisons": [comp], "metrics": metrics,
        "planned_model": {"name": model, "runtime": runtime, "is_substitute": runtime != "none"},
        "limitations": ["요약표만으로 그룹별 교차 분포나 정답의 정확성을 확인할 수 없습니다."],
        "cannot_conclude": ["관찰된 차이가 원인이라는 결론을 내릴 수 없습니다.",
                            "편향의 존재나 원인을 전제하지 않으며 논문 영상 모델의 재현 여부를 판단하지 않습니다.",
                            "라벨 빈도와 기준선 성능은 직접 비교하지 않습니다.",
                            "논문 성능과 집계 빈도 또는 대체 모델 점수를 직접 비교할 수 없습니다."],
    }
    if model == densenet.NAME:
        plan["limitations"] = densenet.LIMITS
    check(plan, "plan")
    meta = {**choice, "issue_hash": fingerprint(issue["body"]), "history": path.as_posix(),
            "question": question, "query": query, "focus": focus, "extra": extra,
            "inputs": {p.as_posix(): hashlib.sha256(p.read_bytes()).hexdigest() for p in inputs},
            "request_hash": hashlib.sha256(json.dumps(request, sort_keys=True).encode()).hexdigest()}
    if scan_for_identifiers(json.dumps([request, plan, question], ensure_ascii=False)):
        raise ValueError("식별 정보 의심 항목이 있습니다.")
    if resume:
        meta["resume_comment"] = resume
    return request, plan, meta


def validated_dive(issue, output, *, approved=False):
    from harness.recommend.paper_only import selection, validate

    prepared = Path(os.environ["RUNNER_TEMP"]) / "public.json" if not approved and "RUNNER_TEMP" in os.environ else None
    source = read(prepared)["source"] if prepared and prepared.is_file() else None
    return validate(selection(issue), output, issue["number"], approved=approved, source=source)


def assessment_warning(answer: dict | narrative.Article) -> str:
    if isinstance(answer, narrative.Article):
        warnings = []
        if "연관성" in answer.missing or re.search(r"범위 밖|미확인|관련성 부족|연관성 부족", answer.text):
            warnings.append("논문과 보유 데이터의 연관성 확인 필요")
        if "수행 가능성" in answer.missing or re.search(r"추가 준비|판단 불가|수행 불가", answer.text):
            warnings.append("수행 가능성 확인 필요")
        return "**사전 조사 경고** · " + " / ".join(warnings) if warnings else ""
    warnings = []
    if answer["scope"] != "범위 내":
        warnings.append(f"논문과 보유 데이터의 연관성: {answer['scope']}")
    if answer["feasibility"] in ("추가 준비", "판단 불가"):
        warnings.append(f"AI의 수행 가능성 평가: {answer['feasibility']}")
    if not warnings:
        return ""
    return (f"**사전 조사 경고** · {' / '.join(warnings)}\n\n"
            f"이유: {_plain(answer['reason'])}\n\n확인할 사항: {_plain(answer['requirements'])}\n\n"
            "기존 승인 범위로만 계획을 제안합니다. 본 분석은 사람이 계획을 검토하고 반영한 뒤에만 시작합니다.")


def report(request: dict, plan: dict, meta: dict, answer: dict | narrative.Article) -> str:
    paper = request["papers"][0]
    if isinstance(answer, narrative.Article):
        comparison, = plan["comparisons"]
        warning = assessment_warning(answer)
        return f"""## 연구 계획 검토 요청 #{plan['issue_number']}

**아직 분석하지 않았습니다.** [선택 논문: {_plain(paper['title'])}](<{paper['url']}>) · `{paper['id']}`

### 승인 설정에서 만든 실행 계획

- 질문: {_plain(plan['research_question'])}
- 비교: {_plain(comparison['name'])} · {_plain(', '.join(comparison['values']))}
- 단위: {_plain(plan['record_unit'])} · 승인 요약표 전체 {request['n_records']:,}건
- 지표: {_plain(', '.join(plan['metrics']))}
- 모델: {_plain(plan['planned_model']['name'])} · 조회: `{meta['query']}`
- 한계: {_plain(' '.join(plan['limitations'] + plan['cannot_conclude']))}

[공개 초록 기록]({meta['history']}) · [승인 요약표]({PROFILE.as_posix()})

### 사전 조사 의견 · 실행 근거 아님

{NOTICE}

{warning}

{answer.markdown()}

**승인 대상은 변경 파일의 `plan.json`뿐입니다.** 다른 비교는 별도 승인이 필요합니다.
동의할 때만 **Merge pull request**를 누르세요. 사람이 반영한 뒤에만 본 분석과 딥리서치를 시작합니다.
"""
    if (not isinstance(answer, dict) or set(answer) - {"evidence"} != {*TEXT, "id", "url", "column", "feasibility", "scope"}
            or answer["id"] != paper["id"] or answer["url"] != paper["url"]
            or answer["column"] != request["comparison_column"]
            or answer["feasibility"] not in ("수행 가능", "부분 가능", "추가 준비", "판단 불가")
            or answer["scope"] not in ("범위 내", "범위 밖", "미확인")
            or scan_for_identifiers(json.dumps(answer, ensure_ascii=False))):
        raise ValueError("응답 형식·출처·근거가 일치하지 않습니다.")
    check_public_text(answer.get("evidence"))
    for key in TEXT:
        value = answer[key]
        if (not isinstance(value, str) or not 5 <= len(value) <= 240 or not re.search("[가-힣]", value)
                or has_mention(value) or re.search(r"[\x00-\x1f<>#`|]|https?://|\]\(", value, re.I)):
            raise ValueError("한국어 설명을 검증하지 못했습니다.")
    comp = plan["comparisons"][0]
    model = plan["planned_model"]
    group = _plain(comp["name"] + " (" + ", ".join(comp["values"]) + ")")
    ai = {k: _plain(answer[k]) for k in TEXT}
    if request["fixed_model"] == "none":
        analysis = "모델 없이 승인된 집계만 사용합니다."
    elif request["fixed_model"] == "DenseNet121":
        analysis = (f"제공 DB 정면 흉부 X선을 224×224로 변환하고 Actions CPU에서 TorchXRayVision "
                    f"{densenet.NAME} ({densenet.REVISION[:12]})으로 전체와 {group}별 소견 점수를 계산합니다. "
                    + " ".join(densenet.LIMITS))
    elif request["fixed_model"] == "ZeroR" and "approved_metrics" in request:
        analysis = f"""1. **소견 분포**: {group}별 영상 건수와 ‘소견 없음’ 라벨 비율을 막대그래프로 제시합니다. 개별 질환별 분포는 승인 조회 범위 밖입니다.
2. **ZeroR 평가**: {group}별 정확도·민감도·특이도는 별도 표로 제시합니다. 전체에서 가장 흔한 결과만 예측하며 영상 판독은 하지 않습니다."""
    else:
        analysis = "기존에 고정한 모델만 사용합니다. 논문 모델을 새로 실행하지 않습니다."
    warning = assessment_warning(answer)
    return f"""## 연구 계획 검토 요청 #{plan['issue_number']} · AI 평가: {answer['feasibility']}

{warning or "**아직 분석하지 않았습니다.** " + ai['reason']}

[선택 논문: {_plain(paper['title'])}](<{paper['url']}>) · [공개 초록 기록]({meta['history']}) · [승인 요약표]({PROFILE.as_posix()})

{NOTICE}

**선택 관심사**: {_plain(meta['question'])} · {request['focus']} / {request['extra']}

**구축 때 승인한 질문**: {_plain(plan['research_question'])}

승인 범위 밖의 비교는 실행에서 제외합니다. 아래 계획은 별도 관심사에 대한 답이 아니며 새 비교에는 변경 승인이 필요합니다.

### 제안 분석 · 승인된 범위

{analysis}

| 비교 항목 | 논문 공개 초록 기준 | 승인된 연구 범위 |
|---|---|---|
| 목적 | {ai['purpose']} | {_plain(plan['research_question'])} |
| 방법 | {ai['method']} | {group} · {_plain(model['name'])} ({model['runtime']}) |
| 표본 | {ai['unit']} | {_plain(plan['record_unit'])} 기준 {request['n_records']:,}건, {request['n_subjects']:,}명 (전체) |
| 라벨 | {ai['labels']} | {ai['mapping']} |
| 지표 | {ai['metrics']} | {_plain(', '.join(plan['metrics']))} |

비교 열 `{answer['column']}` 누락률: {request['columns_info'][answer['column']][1]:.1%}. 그룹별 교차 분포는 미확인입니다.

{"" if warning else "추가 준비: " + ai['requirements']}

해석 한계: {ai['limitations']} {' '.join(plan['cannot_conclude'])}

```mermaid
flowchart LR
  A[선택 논문과 요약표] --> B[사람이 계획 승인] --> C[승인 집계와 고정 설정] --> D[결과 검토와 연구별 보고서]
```

**예상 시각화** (결과 아님): {ai['visual']}

관심사와 다른 경우에도 위 승인 범위만 검토할 수 있습니다. 자료가 부족하거나 이 범위에 동의하지 않으면 반영하지 마세요.
AI 의견은 검토용입니다. Files changed의 `plan.json`만 실행 근거입니다. 실행 조건 변경은 별도 구축 승인이 필요합니다.
사람이 이 계획을 반영한 뒤에만 본 분석과 공개 논문 딥리서치를 진행합니다.
동의할 때만 **Merge pull request**를 누르세요.

<details><summary>출처와 실행 근거</summary>

`{paper['id']}` · `{meta['history']}` · `{PROFILE.as_posix()}` · `research/queries/{meta['query']}.sql`

</details>
"""


def approval(pr: dict, sha: str, num: int, repo: str) -> None:
    if not (pr["merged"] and pr.get("merge_commit_sha") == sha and pr["base"]["ref"] == "main"
            and pr["merged_by"]["type"] == "User" and pr["head"]["repo"]["full_name"] == repo
            and re.fullmatch(rf"research/plan-{num}-\d+-\d+", pr["head"]["ref"])
            and pr["user"]["login"] == "github-actions[bot]" and pr["changed_files"] in (1, 2)):
        raise ValueError("해당 연구 계획을 사람이 main에 반영한 기록이 필요합니다.")


def verify_merge(base: Path, num: int, *, historical: bool = False) -> None:
    repo = os.environ["GITHUB_REPOSITORY"]
    if os.environ["GITHUB_REF"] != "refs/heads/main":
        raise ValueError("main이 아닙니다.")
    sha = subprocess.check_output(
        ["git", "log", "--first-parent", "-1", "--format=%H", "--", str(base / "plan.json")], text=True
    ).strip()
    if not sha or (not historical and os.environ["GITHUB_EVENT_NAME"] == "push" and sha != os.environ["GITHUB_SHA"]):
        raise ValueError("계획 반영 시점이 다릅니다.")
    subprocess.run(["git", "diff", "--exit-code", "--quiet", sha, "HEAD", "--", str(base / "probing.json")],
                   check=True)

    def api(path: str) -> dict | list:
        return json.loads(subprocess.check_output(["gh", "api", "-H", api_version(path), f"repos/{repo}/{path}"]))

    prs = [p for p in api(f"commits/{sha}/pulls") if p.get("merge_commit_sha") == sha and p["base"]["ref"] == "main"]
    if len(prs) != 1:
        raise ValueError("계획 PR 반영 기록을 하나로 확인할 수 없습니다.")
    pr = api(f"pulls/{prs[0]['number']}")
    approval(pr, sha, num, repo)
    files = api(f"pulls/{prs[0]['number']}/files")
    single = "approval_basis" in read(base / "plan.json")
    names = ("plan.json",) if single else ("plan.json", "probing.json")
    if (pr["changed_files"] != len(names) or len(files) != len(names)
            or {f["filename"] for f in files if f["status"] == "added"} != {(base / name).as_posix() for name in names}):
        raise ValueError("자동 생성된 계획 파일만 새로 반영해야 합니다.")
    first, = api(f"pulls/{prs[0]['number']}/commits?per_page=1")
    if (first.get("author") or {}).get("login") != "github-actions[bot]":
        raise ValueError("자동 생성한 계획 원본을 확인할 수 없습니다.")
    path = base / names[-1]
    original = json.loads(base64.b64decode(api(f"contents/{path.as_posix()}?ref={first['sha']}")["content"]))
    current = read(path)
    if single:
        if original != current or (base / "probing.json").exists():
            raise ValueError("자동 생성한 단일 계획 원본과 다릅니다.")
        return
    for key in TEXT:
        original["answer"].pop(key, None)
        current["answer"].pop(key, None)
    if original != current:
        raise ValueError("계획 피드백은 사전 조사 설명만 수정할 수 있습니다.")


def parse_assessment(raw: str, paper: dict) -> dict | narrative.Article:
    from harness.recommend.result_review import unique_fields

    def decode(value: str) -> dict:
        try:
            obj = json.loads(value, object_pairs_hook=unique_fields)
        except json.JSONDecodeError:
            raise ValueError("사전 조사 응답의 JSON 형식이 손상되었습니다.") from None
        if not isinstance(obj, dict):
            raise ValueError("사전 조사 응답은 JSON 객체여야 합니다.")
        return obj

    result = decode(raw)
    items = result.get("items")
    if (result.get("errors") or not isinstance(items, list) or len(items) != 1
            or not isinstance(items[0], dict) or items[0].get("type") != "review_plan"
            or not isinstance(items[0].get("message"), str)):
        raise ValueError("사전 조사 의견을 확인할 수 없습니다.")
    message = items[0]["message"].strip()
    if not message.startswith(("{", '"{', "```json")):
        try:
            return narrative.parse(message, "plan")
        except ValueError as exc:
            raise ValueError(f"사전 조사 의견 오류: {exc}") from None
    answer = decode(message)
    if ("url" in answer or any(not isinstance(v, str) or re.search(r"https?://|/redacted|\r|\n", v, re.I)
                               for v in answer.values())
            or ("evidence" in answer and not 12 <= len(answer["evidence"]) <= 140)):
        raise ValueError("사전 조사 응답에는 링크 없이 한 줄 설명과 허용된 인용만 넣어야 합니다.")
    # 기존 승인본과 같은 내부 형식을 유지하되 출처는 검증된 요청에서만 가져온다.
    return dict(answer, url=paper["url"])


def main() -> None:
    mode, number = sys.argv[1:]
    if not re.fullmatch("[1-9][0-9]*", number):
        raise ValueError("Issue 번호 오류")
    num = int(number)
    temp = Path(os.environ["RUNNER_TEMP"])
    base = Path("research/analysis") / number
    issue = read(temp / "issue.json")
    if issue["number"] != num:
        raise ValueError("요청 Issue 불일치")
    if mode == "verify":
        verify_merge(base, num)
        check_run(read(CONFIG))
        saved = read(base / "plan.json")
        basis = saved.get("approval_basis")
        if basis is None:
            probe = read(base / "probing.json")
            basis = probe["basis"]
        request, plan, meta = prepare(issue, saved["created_at"], basis.get("resume_comment", ""),
                                      basis.get("build_pr", ""))
        if "approval_basis" in saved:
            plan["approval_basis"] = dict(meta, url=request["papers"][0]["url"])
        else:
            validated_dive(issue, probe["public_paper"], approved=True)
            report(request, plan, meta, probe["answer"])
        if plan != saved or ("approval_basis" not in saved and basis != meta):
            raise ValueError("승인 후 선택 논문, 요청 또는 실행 범위가 달라졌습니다.")
        if conflicting_group(request):
            raise ValueError("요청한 비교 기준과 승인된 기준이 다릅니다.")
        if os.environ.get("GITHUB_OUTPUT"):
            from harness.recommend.result_gate import approval_digest

            with open(os.environ["GITHUB_OUTPUT"], "a", encoding="utf-8") as out:
                print(f"approved_inputs={approval_digest(base)}", file=out)
        return
    resume = os.environ.get("RESUME_COMMENT", "")
    if os.environ.get("ACTION") == "retry":
        if mode == "request":
            resume = retry_selection(issue, os.environ["GITHUB_REPOSITORY"], hashlib.sha256(CONFIG.read_bytes()).hexdigest())
        else:
            resume = read(temp / "basis.json").get("resume_comment", "")
    request, plan, meta = prepare(issue, resume=resume, build=os.environ.get("BUILD_PR", ""))
    if mode == "request":
        # 이후 단계는 같은 검색 이력과 요청의 해시를 사용한다. 승인본은 재조회하지 않는다.
        try:
            public_text.verify_identity(request["papers"][0])
        except ValueError as error:
            if os.environ.get("GITHUB_ENV"):
                with open(os.environ["GITHUB_ENV"], "a", encoding="utf-8") as env:
                    print(f"PAPER_ERROR={error}", file=env)
            raise
        save(temp / "request.json", request)
        save(temp / "basis.json", meta)
        if resume:
            marker = f"<!-- study-resume:{resume}:{meta['inputs']['research/config.json']}:{meta['issue_hash']} -->"
            (temp / "resume.md").write_text(f"{marker}\n기존 승인 조건 선택을 확인했습니다(댓글 {resume}). "
                                            "선택한 논문을 다시 조사합니다. 본 분석 승인이 아닙니다.", encoding="utf-8")
        if not conflicting_group(request):
            return
    elif mode not in ("assess", "publish") or read(temp / "basis.json") != meta:
        raise ValueError("사전 조사 중 요청이 변경되었습니다.")
    if conflicting_group(request):
        (temp / "hold.md").write_text(
            f"<!-- study-hold:{meta['inputs']['research/config.json']}:{meta['issue_hash']} -->\n"
            "**비교 기준 선택 필요** · 딥리서치와 계획을 보류했습니다.\n\n"
            "요청한 비교 기준과 승인된 기준이 다릅니다. 기존 기준으로 진행할지 선택해 주세요.\n\n"
            f"기존 승인 질문: {_plain(plan['research_question'])}\n\n"
            "기존 범위로만 다시 조사하려면 쓰기 권한자가 `/resume-approved`를 새 댓글로 남기세요. "
            "새 비교는 `@copilot 촬영 방향으로 변경해서 진행해줘`처럼 요청하고 변경 PR을 검토하세요. 자료를 보완했다면 `/retry`로 다시 요청하세요.",
            encoding="utf-8")
        return
    answer = parse_assessment(os.environ["ASSESSMENT"], request["papers"][0])
    body = report(request, plan, meta, answer)
    if mode == "assess":
        (temp / "warning.md").write_text(assessment_warning(answer), encoding="utf-8")
        return
    plan["approval_basis"] = dict(meta, url=request["papers"][0]["url"])
    check(plan, "plan")
    base.mkdir(parents=True, exist_ok=True)
    save(base / "plan.json", plan)
    (temp / "pr.md").write_text(body, encoding="utf-8")


if __name__ == "__main__":
    main()
