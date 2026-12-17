"""AI 글에서 표시용 문단만 추출한다. 실행 조건과 출처는 읽지 않는다."""
from dataclasses import dataclass
import hashlib
import json
from pathlib import Path
import re
import unicodedata

from harness.core.bundle import scan_for_identifiers
from harness.recommend.dive import has_mention
from harness.recommend.pr_report import _plain


TOPICS = {
    "plan": {"연관성": "연관|관련|적합|범위 |대응|차이", "수행 가능성": "가능|추가 준비|판단 불가|수행",
             "한계": "한계|제한|주의", "예상 시각화": "시각화|그래프|도표|차트|표로"},
    "paper": {"목적": "목적|목표|문제|배경|질문", "방법": "방법|절차|과정|설계|흐름",
              "결과": "결과|발견|관찰|성과", "한계": "한계|제한|주의|위험|실패"},
    "review": {"수치": "수치|건수|분모|지표|표본", "출처": "출처|초록|논문|조회",
               "해석 근거": "해석|인과|원인", "한계": "한계|제한|주의|위험"},
}
HEADING = re.compile(r"^#{1,6}\s+(.+)$")
UNSAFE = re.compile(
    r"(?i)https?\s*:|www\.|\bredacted\b|<\s*[/!a-z]|!\[|\]\s*[\[(]|"
    r"(?:javascript|data|mailto):|(?:pubmed|arxiv|openalex|pmid|doi)\s*:|10\.\d{4,9}/|"
    r"(?<!\w)(?:[a-z0-9-]+\.)+(?:org|com|net|edu|gov|io|kr)(?!\w)|"
    r"\b(?:approve[d]?|merge[d]?)\b|(?:승인|병합|검증|재계산|재검산)\s*(?:완료|했|하였|합니|됨|통과)|통과했"
)
EMPTY = re.compile(r"(?:미완료|미확인|없음|판단 불가|준비 중|확인 불가|자료 없음|근거 없음|N/A)[ .]*", re.I)


@dataclass
class Article:
    text: str
    sections: list[tuple[str, list[str]]]
    missing: list[str]

    def display(self) -> list[tuple[str, list[str]]]:
        if not self.missing:
            return self.sections
        return [*self.sections, ("미완료", ["내용을 확인하지 못한 항목: " + ", ".join(self.missing)])]

    def markdown(self) -> str:
        # 원문을 Markdown으로 재실행하지 않고 제목과 목록만 복원한다.
        return "\n\n".join(f"#### {_plain(title)}\n\n" + "\n".join(f"- {_plain(line)}" for line in lines)
                           for title, lines in self.display())


def parse(text: str, kind: str) -> Article:
    if not isinstance(text, str) or len(text) > 16000:
        raise ValueError("AI 설명이 없거나 표시할 수 있는 길이를 넘었습니다.")
    text = text.replace("\r\n", "\n").replace("\t", " ").strip()
    normalized = unicodedata.normalize("NFKC", text)
    if (not normalized or normalized.startswith(("{", "```json", '"{'))
            or any(c != "\n" and unicodedata.category(c) in {"Cc", "Cf", "Cs"} for c in normalized)
            or scan_for_identifiers(normalized) or has_mention(normalized) or UNSAFE.search(normalized)):
        raise ValueError("AI 설명에 표시할 수 없는 정보 또는 출처가 있습니다.")
    if kind == "review":
        # 검토 글은 의견만 전달한다. 수치의 유일한 표시 근거는 승인 집계와 평가 파일이다.
        prose = re.sub(r"(?m)^\s*\d+[.)]\s+|\bG[1-9]\d*|DenseNet121", "", normalized, flags=re.I)
        prose = re.sub(r"승인(?:된)? (?:계획|집계|조회|모델|조건|범위)", "", prose)
        if re.search(r"\d|승인|병합|통과|검증했|재계산했|재검산했|merge|approv", re.sub(r"\s+", "", prose), re.I):
            raise ValueError("검토 의견에는 수치나 승인 선언 대신 근거 위치와 해석만 적어 주세요.")
    sections = []
    title = "AI 의견" if kind != "paper" else "논문 해설"
    lines = []
    for line in text.splitlines():
        line = line.strip()
        match = HEADING.fullmatch(line)
        if match:
            if lines:
                sections.append((title, lines))
            title, lines = match[1], []
        elif line and not re.fullmatch(r"[-:| `*_=]+", line):
            line = re.sub(r"^[-*+]\s+", "", line)
            if not EMPTY.fullmatch(line.strip("*_` ")):
                lines.append(line)
    if lines:
        sections.append((title, lines))
    present = []
    for title, lines in sections:
        prose = " ".join(lines)
        if re.search("[가-힣]", prose):
            present.append(title + " " + prose)
    if not present:
        raise ValueError("AI 설명 본문이 없습니다.")
    missing = [label for label, pattern in TOPICS[kind].items() if not re.search(pattern, "\n".join(present))]
    return Article(text, sections, missing)


def receive(path: Path, source: Path, tool: str) -> str:
    from harness.recommend.result_review import unique_fields

    payload = json.loads(path.read_bytes(), object_pairs_hook=unique_fields)
    if (not isinstance(payload, dict) or set(payload) != {"tool", "message", "input_sha256"}
            or payload["tool"] != tool or not isinstance(payload["message"], str)
            or payload["input_sha256"] != hashlib.sha256(source.read_bytes()).hexdigest()):
        raise ValueError("AI 의견과 이번 실행의 입력이 일치하지 않습니다.")
    return payload["message"]
