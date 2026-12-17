"""공개 논문, 정해진 진행 상태와 사람이 반영한 제공 데모 집계만 게시한다."""
import json
import os
import re
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

from harness.demo_model.prepare_build import PRESETS
from harness.recommend import atlas, inbox, probing
from harness.recommend.dive import FULL, LIMITED
from harness.recommend.run_followup import DEMO_BLOB, api, check_repository, public_pages


def verify_demo(repo: str, *, restricted: bool = False) -> None:
    root = f"repos/{repo}"
    if restricted:
        if not check_repository(root, api):
            raise ValueError("접근 제한 Pages가 확인되지 않습니다.")
    elif not public_pages(root, api(root), api):
        raise ValueError("Public 제공 데모와 GitHub Actions Pages 설정이 필요합니다.")
    source = "data/data-source.json"
    history = atlas.git("log", "--first-parent", "--format=%H", "--", source).splitlines()
    if not history or any(atlas.git("rev-parse", f"{rev}:{source}") != DEMO_BLOB for rev in history):
        raise ValueError("제공 데모 전용 이력이 아닙니다.")
    profile = atlas.git("log", "--first-parent", "-1", "--format=%H", "--", probing.PROFILE.as_posix())
    if not profile or profile == history[0]:
        raise ValueError("데이터 선택 후 반영한 요약표가 필요합니다.")
    subprocess.run(["git", "merge-base", "--is-ancestor", history[0], profile], check=True)
    for sha, branch in ((history[0], r"gate0/demo-[1-9][0-9]*"), (profile, "profile/data-profile")):
        matches = [p for p in api(f"{root}/commits/{sha}/pulls")
                   if p.get("merge_commit_sha") == sha and p["base"]["ref"] == "main"]
        if len(matches) != 1:
            raise ValueError("데이터 선택과 요약표의 반영 기록이 필요합니다.")
        pr = api(f"{root}/pulls/{matches[0]['number']}")
        if not (pr["merged"] and pr.get("merge_commit_sha") == sha and pr["base"]["ref"] == "main"
                and pr["user"]["login"] == atlas.BOT and pr["merged_by"]["type"] == "User"
                and pr["head"]["repo"]["full_name"] == repo and re.fullmatch(branch, pr["head"]["ref"])):
            raise ValueError("사람이 반영한 제공 데모와 요약표만 게시할 수 있습니다.")


def render(number: int, data: dict) -> str:
    key = data["query"].removeprefix("demo_cohort_by_")
    if key not in PRESETS or data["query"] != f"demo_cohort_by_{key}":
        raise ValueError("제공 데모의 승인 조회가 아닙니다.")
    axis, _, labels = PRESETS[key]
    if data["column"] != axis or not data["counts"]:
        raise ValueError("승인 조회와 비교 기준을 확인하세요.")
    counts = {}
    for row in data["counts"]:
        label, n = row["label"], row["n_records"]
        if label not in labels or label in counts or type(n) is not int or n < 0:
            raise ValueError("승인된 그룹별 건수가 아닙니다.")
        counts[label] = n
    total = sum(counts.values())
    rows = []
    for label in labels:
        if label in counts:
            n = counts[label]
            rate = f"{n / total:.1%}" if total else "계산 불가"
            rows.append(f"<tr><th scope='row'>{label}</th><td>{n:,}</td><td>{rate}</td></tr>")
    return f"""<!doctype html><html lang="ko"><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline'; base-uri 'none'">
<title>데모 연구 #{number} | {axis}별 영상 분포</title>
<style>body{{max-width:42rem;margin:8vh auto;padding:1rem;color:#153451;font:1rem/1.7 sans-serif}}
table{{width:100%;border-collapse:collapse;font-variant-numeric:tabular-nums}}
th,td{{padding:.8rem;border-bottom:1px solid #ccdce8;text-align:right}}
th:first-child{{text-align:left}}thead{{background:#e6f6f0}}</style>
<main><a href="../../#study-{number}">Research Atlas에서 논문과 근거 보기</a>
<h1>연구 #{number} | {axis}별 영상 분포</h1>
{'<p>논문 해설 미완료 · 사람이 반영한 집계만 표시합니다.</p>' if data.get('incomplete') else ''}
<p>승인 조회에 포함된 영상 {total:,}장 기준입니다. 환자 수나 모델 성능이 아니며 차이의 원인은 알 수 없습니다.</p>
<table><thead><tr><th>{axis}</th><th>영상 수</th><th>비율</th></tr></thead>
<tbody>{''.join(rows)}</tbody></table><p>출처: 연구 #{number}의 analysis.json 승인 집계</p></main></html>"""


def results(repo, pulls, folder, studies, papers):
    root = f"repos/{repo}"
    merged = {}
    for entry in pulls:
        match = re.fullmatch(r"research/result-([1-9][0-9]*)-[0-9]+", entry["head"]["ref"])
        if not match or not entry["merged_at"] or entry["user"]["login"] != atlas.BOT:
            continue
        number = int(match[1])
        pr = api(f"{root}/pulls/{entry['number']}")
        if not atlas.approved(pr, repo, number):
            raise ValueError("사람이 반영한 결과 PR이 필요합니다.")
        if number not in merged or pr["merged_at"] > merged[number]["merged_at"]:
            merged[number] = pr
    published = []
    for number, pr in merged.items():
        if atlas.git("rev-parse", f"{pr['merge_commit_sha']}:data/data-source.json") != DEMO_BLOB:
            raise ValueError("결과 반영 시점의 제공 데모를 확인하세요.")
        base = Path("research/analysis") / str(number)
        probing.verify_merge(base, number, historical=True)
        study = studies.setdefault(number, {"number": number, "prs": [pr["number"]]})
        try:
            data = atlas.result(number, pr, [], demo=True)
        except atlas.ResultMismatch:
            atlas.unavailable(study)
            continue
        paper = papers.get(probing.read(base / "plan.json")["reference_paper"])
        if not paper or paper["url"] != data["url"] or not paper.get("abstract"):
            atlas.unavailable(study)
            continue
        path = folder / "studies" / str(number)
        path.mkdir(parents=True)
        (path / "index.html").write_text(render(number, data), encoding="utf-8")
        # 계획의 자유 문장, 검토 댓글, 개별 점수와 모델 평가 원본은 포함하지 않는다.
        result = {k: data[k] for k in ("column", "date", "query", "model", "sections", "critique")}
        result["article"] = data.get("article", False)
        result["counts"] = [{k: row[k] for k in ("label", "n_records")} for row in data["counts"]]
        result.update(title=paper["title"], url=paper["url"], authors=paper.get("authors") or [],
                      year=paper.get("year"), venue=paper.get("venue"), sources=[],
                      scope=data["scope"] if data["scope"] in (FULL, LIMITED) else "기존 공개 해설",
                      unit="영상 한 장", runtime="결과 PR에서 확인", conditions=[], diffs=[], requirements=[],
                      limits=["제공 데모의 영상 분포입니다. 환자 수나 인과관계, 논문 모델의 성능을 설명하지 않습니다."],
                      review=study.get("aiReview", "AI 미검토") + " · 의견은 결과 PR에서 확인하세요.")
        if data.get("incomplete"):
            result.update(incomplete=True, scope="논문 해설 미완료")
        atlas.show_result(study, result)
        published.append(number)
    return published


def build(repo: str, folder: Path) -> list[int] | None:
    root = f"repos/{repo}"
    history = list(inbox.batches(verified=True))
    if not history:
        return None
    verify_demo(repo)
    url = f"https://github.com/{repo}"
    rows = atlas.candidates(history, url)
    if not rows:
        return None
    progress, pulls = atlas.progress(root, repo, candidates_rows=rows)
    studies = {s["number"]: s for s in progress}
    papers = atlas.add_readings(progress, history)
    folder.mkdir(exist_ok=False)
    numbers = results(repo, pulls, folder, studies, papers)
    cfg = probing.read(probing.CONFIG)
    schedule = atlas._collect_schedule(cfg)
    model = {"public": True, "repo": url, "updated": datetime.now(timezone.utc).isoformat(timespec="minutes"),
             "papers": rows, "studies": list(studies.values()), "collection": atlas.collection(root, pulls, rows),
             "environment": {"자료": "제공 데모", "분야": atlas.field_name(cfg),
                             "비교 기준": atlas.AXES.get(cfg["comparison"]["column"], "승인된 비교 기준"),
                             "수집 주기 (UTC)": schedule if re.fullmatch(r"[0-9*, /-]+", schedule) else "Actions에서 확인"}}
    (folder / "index.html").write_text(atlas.render(model), encoding="utf-8")
    return numbers


def notify(repo: str, url: str, numbers: list[int], *, restricted: bool = False) -> None:
    root = f"repos/{repo}"
    verify_demo(repo, restricted=restricted)
    if not re.fullmatch(r"https://[A-Za-z0-9.-]+(?:/[\w.-]+)*/?", url) or (
            api(root + "/pages")["html_url"].rstrip("/") != url.rstrip("/")):
        raise ValueError("배포 결과와 Pages 주소가 다릅니다.")
    site = url.rstrip("/") + "/"
    inbox.sync(site)
    for number in numbers:
        path = f"issues/{number}/comments"
        link = f"{site}#study-{number}" if restricted else f"{site}studies/{number}/"
        if not any(link in (c.get("body") or "") for c in inbox.listing(path)):
            body = f"[연구별 웹 대시보드]({link})"
            if not restricted:
                body += f" · [논문과 분석 근거]({site}#study-{number})"
            inbox.write("POST", path, body=body)


if __name__ == "__main__":
    repo = os.environ["GITHUB_REPOSITORY"]
    if sys.argv[1] == "verify":
        verify_demo(repo, restricted=os.environ.get("RESTRICTED") == "true")
    elif sys.argv[1] == "notify":
        notify(repo, os.environ["PAGE_URL"], json.loads(os.environ["STUDIES"]),
               restricted=os.environ["RESTRICTED"] == "true")
    else:
        numbers = build(repo, Path(sys.argv[1]))
        if numbers is not None:
            with open(os.environ["GITHUB_OUTPUT"], "a", encoding="utf-8") as out:
                print(f"public=true\nstudies={json.dumps(numbers)}", file=out)
