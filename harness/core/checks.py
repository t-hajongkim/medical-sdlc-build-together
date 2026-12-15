"""받은 데이터가 설명서대로인지, 숨은 식별 정보가 없는지 검사한다.

문제를 찾으면 이유만 돌려주고, 어떤 값이었는지는 메시지에 넣지 않는다.
이 검사는 보조 장치다. 놓칠 수 있으므로 요약표에서도 작은 범주의 이름을 숨긴다 (profile.py).
"""
import re
from collections import Counter

# 값을 숨기는 역할은 검사하지 않는다 (요약표에 값이 나가지 않으므로).
EXEMPT_ROLES = {"identifier", "subject_key", "free_text", "image", "date"}

NAME_HINT = re.compile(
    r"(^|_)(name|mrn|ssn|rrn|birth|dob|phone|tel|mobile|email|addr|address)(_|$)|이름|주민|전화|주소|생년",
    re.IGNORECASE,
)

# Python re 와 PostgreSQL ~ 연산자에서 똑같이 동작하는 형식만 쓴다.
VALUE_PATTERNS = {
    "주민등록번호 형식": r"[0-9]{6}-?[1-4][0-9]{6}",
    "휴대전화 형식": r"01[016789]-?[0-9]{3,4}-?[0-9]{4}",
    "이메일 형식": r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}",
}

UNIQUE_RATIO = 0.9    # 값의 90% 이상이 서로 다르고
UNIQUE_MIN_ROWS = 20  # 값이 20개 이상이면 식별 정보일 수 있다

FIX_HINT = "역할(role)을 identifier 로 정하거나, 식별 정보가 아니라면 not_identifier_reason 에 이유를 적으세요."


def run_checks(source, spec: dict) -> list[str]:
    """문제 목록을 돌려준다. 빈 목록이면 통과."""
    problems = []
    declared = [c["name"] for c in spec["columns"]]
    actual = source.columns()

    extra = [c for c in actual if c not in declared]
    missing = [c for c in declared if c not in actual]
    if extra:
        problems.append(f"설명서에 없는 열이 있습니다: {', '.join(extra)}. 역할을 정해 설명서에 추가하세요.")
    if missing:
        problems.append(f"설명서에는 있지만 데이터에 없는 열이 있습니다: {', '.join(missing)}.")

    expected_hash, actual_hash = spec.get("sha256"), source.sha256()
    if (spec.get("integrity") == "block" and expected_hash and actual_hash is not None
            and expected_hash != actual_hash):
        problems.append("받은 파일이 설명서의 추출본과 다릅니다 (sha256 불일치). 다시 내보냈다면 설명서의 sha256 을 갱신하세요.")

    for col in spec["columns"]:
        name = col["name"]
        if col["role"] in EXEMPT_ROLES or name not in actual or col.get("not_identifier_reason"):
            continue
        if NAME_HINT.search(name):
            problems.append(f"열 '{name}' 의 이름이 식별 정보처럼 보입니다. {FIX_HINT}")
            continue
        if col["type"] != "string":
            continue
        found = next((label for label, pattern in VALUE_PATTERNS.items()
                      if source.count_matching(name, pattern) > 0), None)
        if found:
            problems.append(f"열 '{name}' 에서 {found} 값이 발견되었습니다 (값은 표시하지 않습니다). {FIX_HINT}")
            continue
        present = source.count() - source.missing(name)
        if present >= UNIQUE_MIN_ROWS and source.count_distinct(name) / present >= UNIQUE_RATIO:
            problems.append(f"열 '{name}' 은 값이 거의 모두 다릅니다. 식별 정보일 수 있습니다. {FIX_HINT}")
    return problems


def role_counts(spec: dict) -> dict[str, int]:
    return dict(Counter(c["role"] for c in spec["columns"]))
