"""승인 범위와 고정 질문 분류만 전달하고 원 Issue에 검증한 답변을 게시한다."""
import os
import re
import sys
from pathlib import Path

from harness.core.bundle import scan_for_identifiers
from harness.recommend import probing, run_followup


VARIABLE = re.compile(r"(?<![A-Za-z0-9_])[A-Za-z][A-Za-z0-9]*(?:_[A-Za-z0-9]+)+(?![A-Za-z0-9_])")
TOPICS = (*probing.GROUPS.values(),
          ("보류 사유", r"보류|중단|왜|이유|안 되"),
          ("가능한 분석", r"가능|대안|대신|어떤 분석"),
          ("비교 기준", r"비교 기준|승인 범위"),
          ("모델", r"모델|ZeroR|DenseNet"),
          ("정확도", r"정확도|성능"), ("민감도", "민감도"), ("특이도", "특이도"),
          ("해석 한계", r"한계|편향|인과|원인"),
          ("시각화", r"차트|그래프|시각화"),
          ("집계", r"건수|비율|분포|소견|집계"),
          ("자료 요건", r"필요|자료|데이터|부족"),
          ("논문과의 차이", r"논문|재현|차이"),
          ("다음 단계", r"다음|재개|절차|어떻게"))


def request(issue, body, history=()):
    source, _, meta = probing.prepare(issue)
    doc = {key: source[key] for key in ("papers", "comparison_column", "fixed_model", "unit",
                                        "approved_metrics", "interest_topics") if key in source}
    doc["topics"] = [label for label, pattern in TOPICS if re.search(pattern, body, re.I)] or ["가능한 분석"]
    doc["intent"] = run_followup.intent(body)
    doc["plan_merged"] = Path(f"research/analysis/{issue['number']}/plan.json").is_file()
    hold = f"<!-- study-hold:{meta['inputs']['research/config.json']}:{meta['issue_hash']} -->"
    for text in reversed(history):
        if "<!-- study-resume:" in text or "<!-- research-plan-result:" in text:
            match = re.search(re.escape(hold) + r"\r?\n\*\*(비교 기준 선택 필요|추가 준비|판단 불가)\*\*", text)
            if match and not doc["plan_merged"]:
                doc["hold"] = match[1]
            break
    return doc


def render(doc, result):
    if (not isinstance(result, dict) or set(result) != {"column", "answer", "limit"}
            or result["column"] != doc["comparison_column"]):
        raise ValueError("상담 응답과 승인 기준이 일치하지 않습니다.")
    for text in (result["answer"], result["limit"]):
        if (not isinstance(text, str) or not re.fullmatch(r"[가-힣A-Za-z0-9_ ,().%~?!-]{1,600}", text)
                or "_" in VARIABLE.sub("", text)
                or not re.search("[가-힣]", text) or scan_for_identifiers(text)
                or re.search(r"[a-z0-9-]+\.[a-z]|[0-9]{5}|승인\s*완료|실행했습니다|시작했습니다", text, re.I)):
            raise ValueError("상담 응답에 허용하지 않는 문구가 있습니다.")
    return (f"**승인 범위 상담**\n\n{result['answer']}\n\n**한계**: {result['limit']}\n\n"
            "새 비교나 모델은 별도 승인이 필요합니다. 이 답변으로 조건을 바꾸거나 분석을 실행하지 않았습니다.")


def main():
    phase, = sys.argv[1:]
    event = probing.read(Path(os.environ["GITHUB_EVENT_PATH"]))
    if run_followup.route(event)[1] != "consult":
        raise ValueError("상담 질문이 아닙니다.")
    checked = run_followup.checked_comment(event, notify=phase == "prepare")
    if not checked:
        return
    issue, _ = checked
    comment = event["comment"]
    endpoint = f"repos/{os.environ['GITHUB_REPOSITORY']}/issues/{issue['number']}/comments"
    marker = f"<!-- research-consult:{comment['id']} -->"
    history = [item["body"] for page in run_followup.pages(endpoint + "?per_page=100") for item in page
               if item["user"]["login"] == "github-actions[bot]"]
    if any(text.startswith(marker) for text in history):
        return
    temp = Path(os.environ["RUNNER_TEMP"])
    if phase == "prepare":
        if issue["body"] != event["issue"]["body"]:
            raise ValueError("질문 후 연구 요청이 변경되었습니다.")
        probing.save(temp / "consult-input.json", request(issue, comment["body"], history))
        with open(os.environ["GITHUB_OUTPUT"], "a", encoding="utf-8") as out:
            print("ready=true", file=out)
        return
    if phase == "publish":
        if issue["body"] != event["issue"]["body"]:
            raise ValueError("상담 중 연구 요청이 변경되었습니다.")
        reply = render(probing.read(temp / "consult-input.json"), probing.read(temp / "response/consult.json"))
        if os.environ.get("CHILD_RETRIES"):
            reply += f"\n\n상담 실행 상태를 {os.environ['CHILD_RETRIES']}회 재조회했습니다. 질문을 다시 보내지 않았습니다."
    elif phase == "failed":
        reason = os.environ.get("CHILD_ERROR", "상담 요청, 답변 수신 또는 검증 실패")
        retries = os.environ.get("CHILD_RETRIES", "0")
        reply = (f"상담 중단: {reason}. 실행 상태 재조회 {retries}회. Research plan 실행 기록을 확인하고 "
                 "진행 중인 작업이 없다면 원인을 해결한 뒤 새 댓글로 질문하세요. 분석이나 변경은 실행하지 않았습니다.")
    else:
        raise ValueError("알 수 없는 상담 단계입니다.")
    run_followup.api(endpoint, payload={"body": marker + "\n" + reply})


if __name__ == "__main__":
    main()
