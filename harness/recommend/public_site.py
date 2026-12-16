"""사람이 반영한 제공 데모의 그룹별 집계만 정적 웹 페이지로 만든다."""
import os
import re
import subprocess
import sys
from pathlib import Path

from harness.demo_model.prepare_build import PRESETS
from harness.recommend import atlas, probing
from harness.recommend.run_followup import DEMO_BLOB, api, pages, public_pages


def verify_demo(repo: str) -> None:
    root = f"repos/{repo}"
    if not public_pages(root, api(root), api):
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
                   if p["merge_commit_sha"] == sha and p["base"]["ref"] == "main"]
        if len(matches) != 1:
            raise ValueError("데이터 선택과 요약표의 반영 기록이 필요합니다.")
        pr = api(f"{root}/pulls/{matches[0]['number']}")
        if not (pr["merged"] and pr["merge_commit_sha"] == sha and pr["base"]["ref"] == "main"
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
<main>제공 데모 연구 #{number}<h1>{axis}별 영상 분포</h1>
<p>승인 조회에 포함된 영상 {total:,}장 기준입니다. 환자 수나 모델 성능이 아니며 차이의 원인은 알 수 없습니다.</p>
<table><thead><tr><th>{axis}</th><th>영상 수</th><th>비율</th></tr></thead>
<tbody>{''.join(rows)}</tbody></table><p>출처: 연구 #{number}의 analysis.json 승인 집계</p></main></html>"""


def build(repo: str, pr_number: int, folder: Path) -> int:
    verify_demo(repo)
    root = f"repos/{repo}"
    current = api(f"{root}/pulls/{pr_number}")
    match = re.fullmatch(r"research/result-([1-9][0-9]*)-[0-9]+", current["head"]["ref"])
    if not match or current["number"] != pr_number or not atlas.approved(current, repo, int(match[1])):
        raise ValueError("사람이 반영한 결과 PR이 필요합니다.")
    target = int(match[1])
    studies = {}
    for group in pages(f"{root}/pulls?state=closed&base=main&sort=updated&direction=desc&per_page=100"):
        for entry in group:
            match = re.fullmatch(r"research/result-([1-9][0-9]*)-[0-9]+", entry["head"]["ref"])
            if (not match or not entry["merged_at"] or entry["user"]["login"] != atlas.BOT
                    or (entry["head"].get("repo") or {}).get("full_name") != repo):
                continue
            number = int(match[1])
            pr = current if entry["number"] == pr_number else api(f"{root}/pulls/{entry['number']}")
            if atlas.approved(pr, repo, number) and (
                    number not in studies or pr["merged_at"] > studies[number]["merged_at"]):
                studies[number] = pr
    if target not in studies or studies[target]["number"] != pr_number:
        raise ValueError("최신 결과 PR과 게시 요청이 다릅니다.")
    folder.mkdir(exist_ok=False)
    for number, pr in studies.items():
        if atlas.git("rev-parse", f"{pr['merge_commit_sha']}:data/data-source.json") != DEMO_BLOB:
            raise ValueError("결과 반영 시점의 제공 데모를 확인하세요.")
        probing.verify_merge(Path("research/analysis") / str(number), number)
        data = atlas.result(number, pr, [])
        path = folder / "studies" / str(number)
        path.mkdir(parents=True)
        (path / "index.html").write_text(render(number, data), encoding="utf-8")
    return target


if __name__ == "__main__":
    repo = os.environ["GITHUB_REPOSITORY"]
    if sys.argv[1] == "verify":
        verify_demo(repo)
    else:
        number = build(repo, int(os.environ["PR_NUM"]), Path(sys.argv[1]))
        with open(os.environ["GITHUB_OUTPUT"], "a", encoding="utf-8") as out:
            print(f"number={number}", file=out)
