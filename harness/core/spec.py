"""데이터 원천 설명서(data/data-source.json)를 읽고 검사한다.

1. JSON Schema(contracts/data-source.schema.json) 검사
2. Schema 로 표현하기 어려운 의미 검사: 열 이름 중복, 구간(bins) 순서

오류 메시지에는 입력 값을 넣지 않는다. 사용자가 실수로 접속 정보를 넣었을 때
그 값이 Actions 로그에 남지 않게 하기 위해서다.
"""
import csv
import hashlib
import json
import re
from datetime import date
from pathlib import Path

import jsonschema

from harness.core.checks import NAME_HINT, VALUE_PATTERNS

ROOT = Path(__file__).resolve().parents[2]
SCHEMA_PATH = ROOT / "harness" / "contracts" / "data-source.schema.json"

DATE_VALUE = re.compile(r"^\d{4}[-/]\d{1,2}[-/]\d{1,2}([ T]\d{2}:\d{2}(:\d{2})?)?$")
BOOL_VALUES = {"true", "false", "yes", "no", "y", "n"}
SUBJECT_HINT = re.compile(r"(^|_)(subject|patient|pseudo)(_|$)|대상자|가명", re.IGNORECASE)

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


def _read_tabular_rows(path: Path) -> tuple[list[str], list[dict], str]:
    suffix = path.suffix.lower()
    if suffix in (".csv", ".tsv"):
        delim = "\t" if suffix == ".tsv" else ","
        with path.open(encoding="utf-8", newline="") as f:
            reader = csv.DictReader(f, delimiter=delim)
            cols = list(reader.fieldnames or [])
            return cols, list(reader), "csv"
    if suffix == ".json":
        raw = json.loads(path.read_text(encoding="utf-8"))
        if not isinstance(raw, list) or not all(isinstance(r, dict) for r in raw):
            raise SpecError("JSON 파일은 객체 배열([...]) 형식이어야 합니다.")
        cols = list(dict.fromkeys(k for r in raw for k in r.keys()))
        return cols, raw, "csv"
    if suffix == ".jsonl":
        rows = [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]
        if not all(isinstance(r, dict) for r in rows):
            raise SpecError("JSONL 파일의 각 줄은 JSON 객체여야 합니다.")
        cols = list(dict.fromkeys(k for r in rows for k in r.keys()))
        return cols, rows, "csv"
    raise SpecError(f"자동 추론을 지원하지 않는 파일 형식입니다: {suffix} (지원: .csv, .tsv, .json, .jsonl)")


def _infer_type(values: list) -> str:
    if not values:
        return "string"
    if all(isinstance(v, bool) for v in values):
        return "boolean"
    strs = [str(v).strip() for v in values]
    if all(s.lower() in BOOL_VALUES for s in strs):
        return "boolean"
    try:
        for v in values:
            if isinstance(v, bool):
                raise ValueError
            int(str(v).strip())
        return "integer"
    except ValueError:
        pass
    try:
        for v in values:
            if isinstance(v, bool):
                raise ValueError
            float(str(v).strip())
        return "number"
    except ValueError:
        pass
    if all(DATE_VALUE.match(s) for s in strs):
        return "date"
    return "string"


def _suggest_role(name: str, col_type: str, values: list) -> str:
    if col_type == "date":
        return "date"
    if NAME_HINT.search(name):
        return "identifier"
    strs = [str(v).strip() for v in values]
    if col_type == "string" and strs:
        if any(re.search(pat, s) for pat in VALUE_PATTERNS.values() for s in strs):
            return "identifier"
        avg_len = sum(len(s) for s in strs) / len(strs)
        if avg_len >= 50:
            return "free_text"
    return "other"


def draft_spec(
    file_path: str | Path,
    *,
    record_unit: str = "기록 1건 (확인 후 수정)",
    approval: str = "#1",
    min_cell_size: int = 5,
    extracted_at: str | None = None,
) -> dict:
    """CSV/TSV/JSON/JSONL 에서 열 이름·타입·안전 기본 역할을 추론해 설명서 초안을 만든다.

    원본 데이터 값은 결과에 포함하지 않는다.
    """
    p = Path(file_path)
    if not p.is_file():
        raise SpecError(f"파일을 찾을 수 없습니다: {file_path}")
    cols, rows, fmt = _read_tabular_rows(p)
    if not cols:
        raise SpecError("열 이름을 찾을 수 없는 빈 파일입니다.")

    columns = []
    subject_picked = False
    for name in cols:
        present = [r.get(name) for r in rows if r.get(name) not in (None, "")]
        col_type = _infer_type(present)
        role = _suggest_role(name, col_type, present)
        if not subject_picked and role == "other" and SUBJECT_HINT.search(name):
            role = "subject_key"
            subject_picked = True
        columns.append({"name": name, "type": col_type, "role": role, "description": "의미 확인 필요"})

    if not subject_picked:
        columns[0]["role"] = "subject_key"

    return {
        "type": "azure-blob",
        "format": fmt,
        "record_unit": record_unit,
        "location": {
            "account_var": "DATA_STORAGE_ACCOUNT",
            "container_var": "DATA_STORAGE_CONTAINER",
            "path_var": "DATA_STORAGE_PATH",
        },
        "columns": columns,
        "min_cell_size": min_cell_size,
        "extracted_at": extracted_at or date.today().isoformat(),
        "sha256": hashlib.sha256(p.read_bytes()).hexdigest(),
        "approval": approval,
    }
