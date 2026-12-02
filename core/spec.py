"""데이터 원천 설명서(data/data-source.json)를 읽고 검사한다.

1. JSON Schema(contracts/data-source.schema.json) 검사
2. Schema 로 표현하기 어려운 의미 검사: 열 이름 중복, 구간(bins) 순서

오류 메시지에는 입력 값을 넣지 않는다. 사용자가 실수로 접속 정보를 넣었을 때
그 값이 Actions 로그에 남지 않게 하기 위해서다.
"""
import json
from pathlib import Path

import jsonschema

ROOT = Path(__file__).resolve().parents[1]
SCHEMA_PATH = ROOT / "contracts" / "data-source.schema.json"

NOT_CHOSEN = (
    "데이터 선택이 기록되지 않았습니다 ({path} 없음). "
    "GATE 0 '데이터 연결' 이슈에서 데모 또는 내 데이터를 먼저 선택하세요. "
    "데모 데이터로 자동 대체하지 않습니다."
)


class SpecError(Exception):
    """설명서가 없거나 규격·의미 검사를 통과하지 못함."""


def _describe(error: jsonschema.ValidationError) -> str:
    where = "/".join(str(p) for p in error.absolute_path) or "(전체)"
    if error.validator == "enum":
        return f"{where}: 허용된 값이 아닙니다. 가능한 값: {', '.join(map(str, error.validator_value))}"
    if error.validator == "const":
        return f"{where}: 이 유형에서는 '{error.validator_value}' 이어야 합니다."
    if error.validator == "required":
        return f"{where}: 필수 항목이 빠졌습니다 ({error.message.split(' ')[0]})."
    if error.validator == "additionalProperties":
        return f"{where}: 규격에 없는 항목이 있습니다. 접속 정보나 데이터 값을 넣지 마세요."
    if error.validator == "pattern":
        return f"{where}: 형식이 맞지 않습니다 (값은 표시하지 않습니다)."
    if error.validator in ("contains", "minContains", "maxContains"):
        return f"{where}: subject_key 역할의 열이 정확히 하나 있어야 합니다."
    return f"{where}: 규칙 '{error.validator}' 위반."


def _semantic_problems(spec: dict) -> list[str]:
    problems = []
    names = [c["name"] for c in spec["columns"]]
    duplicated = sorted({n for n in names if names.count(n) > 1})
    if duplicated:
        problems.append(f"columns: 같은 열 이름이 두 번 이상 있습니다: {', '.join(duplicated)}")
    for col in spec["columns"]:
        bins = col.get("bins")
        if bins is None:
            continue
        where = f"columns/{col['name']}/bins"
        if col["type"] not in ("integer", "number"):
            problems.append(f"{where}: 숫자 열에만 구간을 정할 수 있습니다.")
        elif any(b is None for b in bins[:-1]):
            problems.append(f"{where}: null(열린 끝)은 마지막 경계에만 쓸 수 있습니다.")
        else:
            edges = [b for b in bins if b is not None]
            if any(lo >= hi for lo, hi in zip(edges, edges[1:])):
                problems.append(f"{where}: 구간 경계는 겹치지 않는 오름차순이어야 합니다.")
    return problems


def validate(spec: dict) -> dict:
    validator = jsonschema.Draft202012Validator(json.loads(SCHEMA_PATH.read_text(encoding="utf-8")))
    lines = sorted({_describe(e) for e in validator.iter_errors(spec)})
    if not lines:
        lines = _semantic_problems(spec)
    if lines:
        raise SpecError("설명서가 규격에 맞지 않습니다.\n" + "\n".join(f"- {line}" for line in lines))
    return spec


def load(path: str | Path) -> dict:
    p = Path(path)
    if not p.is_file():
        raise SpecError(NOT_CHOSEN.format(path=path))
    try:
        spec = json.loads(p.read_text(encoding="utf-8"))
    except json.JSONDecodeError as error:
        raise SpecError(f"설명서 {path} 가 올바른 JSON 이 아닙니다 ({error.lineno}행).") from None
    return validate(spec)


def subject_key(spec: dict) -> str:
    return next(c["name"] for c in spec["columns"] if c["role"] == "subject_key")


def describe_source(spec: dict) -> str:
    if spec["type"] == "demo-postgres":
        return f"demo-postgres:{spec['demo']['view']}"
    return f"{spec['type']}:{spec['location']['path_var']}"
