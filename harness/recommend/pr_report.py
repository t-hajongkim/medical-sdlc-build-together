"""신규 후보만 안내하고 GATE 1 이슈 양식을 채운다."""
import html
import re
from urllib.parse import quote, urlencode

from harness.recommend.review import FIELDS, UNRELATED


def _plain(value: str) -> str:
    text = html.escape(" ".join(value.split())).replace("@", "@\u200b")
    return re.sub(r"([\\`*_\[\]#|])", r"\\\1", text)


def render(doc: dict, repo: str, *, candidate_pr: bool = False) -> str:
    lines = [f"## 논문 후보 {len(doc['candidates'])}편 · {_plain(doc.get('specialty', ''))}",
             "공개 메타데이터와 초록 기준입니다. 원문 검증이나 선택 후 딥리서치를 대신하지 않습니다.",
             "임상 질문은 비워 두셔도 됩니다. 자유롭게 적어 주신 질문은 사전 조사에서 참고합니다. "
             "실제 분석 계획은 승인된 범위로 제안합니다. 선택이 필요한 경우 해당 단계를 보류하고 요청 Issue에서 안내합니다.",
             *doc["warnings"]]
    if candidate_pr:
        lines.append(f"반영 후 [논문 추천함]({repo}/issues?q=is%3Aissue+in%3Atitle+논문+추천함)에서 "
                     "Research Atlas를 열거나 추천함의 요청 링크를 사용하세요. 이 PR은 연구 승인이 아닙니다.")
    elif any((item.get("abstract") or "").strip() for item in doc["candidates"]):
        lines.append("‘이 논문을 우리 데이터로 분석해줘’라면 공개 초록이 있는 논문의 요청 링크에서 Issue를 제출하세요. "
                     "계획 PR을 직접 반영해야 본 분석이 시작됩니다.")
    if request := doc.get("review_request"):
        batch = request.split("/")[-2]
        issue = urlencode({
            "title": f"[후보 사전 검토] Cloud agent {batch}",
            "body": (f"대상: `{request}`\n\n"
                     "이 Issue를 Copilot에 배정하세요. 이미 검토 PR이 있으면 중복 위임하지 마세요.\n\n"
                     "Copilot cloud agent: `harness/recommend/cloud-review.md`의 단일 요청 절차를 따르세요. "
                     "위 요청 JSON만 근거로 사용하고 다른 연구 자료는 열지 마세요. 연구 시작 요청이 아닙니다.\n"
                     f"저장소: {repo}"),
        })
        lines.extend(["", "후보가 main에 반영된 뒤, 기존 검토 PR이 없으면 "
                      f"[Cloud agent 사전 검토 Issue 열기]({repo}/issues/new?{issue}) → "
                      "등록 후 **Assignees → Copilot**을 선택하세요. 연구 시작과는 별개입니다.",
                      f"[검토 PR 찾기]({repo}/pulls?q=is%3Apr+in%3Atitle+{batch})"])
    for item in doc["candidates"]:
        review = item.get("review", {})
        cid = item["id"]
        question = doc.get("approved_question")
        url = quote(item["url"], safe=":/")
        missing = not (item.get("abstract") or "").strip()
        notice = "공개 초록 없음 — 분석 요청 불가"
        lines.extend(["", f"### {_plain(item['title'][:240])}",
                      f"[{cid}]({url}) · {_plain(item['venue'][:120])} · {item.get('year') or '연도 미확인'}",
                      "", f"**{item.get('review_status', '미검토')}** · 출처: 수집 ID와 링크 기준"
                      + (f" · {notice}" if missing else "")])
        if review:
            lines.extend(f"- {label}: {_plain(review[k])}" for k, label in FIELDS.items() if k != "question")
        else:
            lines.append(_plain((item.get("abstract") or "초록 없음")[:300]))
        if missing or candidate_pr:
            continue
        params = {"template": "paper-analysis.yml", "title": f"[논문 분석 요청] {cid}",
                  "candidate_id": cid, "target_paper": item["url"]}
        if not question:
            lines.append("- 우리 데이터 비교: 승인 범위 미확인. 기본 질문 없이 사전 조사를 요청할 수 있습니다.")
        elif review.get("question") == UNRELATED:
            lines.append("- 우리 데이터 비교: 승인한 비교 기준과의 관련성 확인 불가로 기본 질문 제외. 사전 조사는 요청할 수 있습니다.")
        elif review.get("question") != question:
            lines.append(f"- 현재 승인 질문: {_plain(question)} (이 논문과의 관련성 미확인으로 자동 입력하지 않습니다.)")
        else:
            lines.append(f"- 우리 데이터 비교의 기본 질문(구축 시 승인): {_plain(question)}")
            params["focus_question"] = question
        lines.extend(["", f"[이 논문으로 분석 요청]({repo}/issues/new?{urlencode(params)})"])
    return "\n".join(lines) + "\n"
