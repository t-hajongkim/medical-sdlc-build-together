"""STEP 04a 승인 쿼리 실행기 (고정 부품).

AI는 자유 SQL이나 접속 정보를 다루지 않고, 사람이 PR로 승인해 queries/ 에 둔
쿼리 이름과 매개변수만 지정한다.
- queries/ 밖의 파일 접근과 다중 쿼리(;) 및 쓰기 명령을 차단한다.
- 결과의 소규모 건수(0 < n < min_cell_size)는 '<k' 로 자동 숨긴다.
"""
import re
import sqlite3
from pathlib import Path

from harness.core.sources import CsvSource, PostgresSource
from harness.core.spec import ROOT

QUERY_NAME = re.compile(r"^[a-z0-9_/-]+$")
FORBIDDEN_SQL = re.compile(
    r"\b(insert|update|delete|drop|alter|create|attach|detach|pragma|copy|grant|revoke|truncate|replace)\b",
    re.IGNORECASE,
)
NAMED_PARAM = re.compile(r"(?<!:):([a-zA-Z_][a-zA-Z0-9_]*)")


class QueryError(Exception):
    """승인되지 않은 쿼리이거나 읽기 전용 규칙을 위반함."""


def _strip_comments(sql: str) -> str:
    text = re.sub(r"/\*.*?\*/", " ", sql, flags=re.S)
    text = re.sub(r"--[^\n]*", " ", text)
    return text.strip()


def check_readonly(sql: str) -> str:
    """읽기 전용 단일 SELECT/WITH 문인지 검사하고 정제된 SQL을 돌려준다."""
    cleaned = _strip_comments(sql)
    if cleaned.endswith(";"):
        cleaned = cleaned[:-1].strip()
    if not cleaned:
        raise QueryError("빈 쿼리는 실행할 수 없습니다.")
    if ";" in cleaned:
        raise QueryError("다중 쿼리(;)는 허용되지 않습니다.")
    head = cleaned.split(None, 1)[0].upper()
    if head not in ("SELECT", "WITH"):
        raise QueryError("SELECT 또는 WITH 로 시작하는 읽기 전용 쿼리만 허용됩니다.")
    if FORBIDDEN_SQL.search(cleaned):
        raise QueryError("데이터나 설정을 변경할 수 있는 SQL 키워드가 포함되어 있습니다.")
    return cleaned


def load_query(name: str, queries_dir: str | Path = ROOT / "research" / "queries") -> str:
    """queries/ 아래 승인된 .sql 파일만 읽는다."""
    if not QUERY_NAME.match(name) or ".." in name or name.startswith("/"):
        raise QueryError(f"허용되지 않는 쿼리 이름입니다: {name}")
    base = Path(queries_dir).resolve()
    target = (base / f"{name}.sql").resolve()
    if base not in target.parents or not target.is_file():
        raise QueryError(f"승인된 쿼리 파일을 찾을 수 없습니다: queries/{name}.sql")
    return check_readonly(target.read_text(encoding="utf-8"))


def _coerce_value(val: str | None):
    if val in (None, ""):
        return None
    try:
        return int(val)
    except ValueError:
        pass
    try:
        return float(val)
    except ValueError:
        return val


def _run_csv_sqlite(source: CsvSource, sql: str, params: dict) -> list[dict]:
    cols = source.columns()
    conn = sqlite3.connect(":memory:")
    try:
        col_defs = ", ".join(f'"{c.replace(chr(34), chr(34) * 2)}"' for c in cols)
        conn.execute(f"CREATE TABLE data ({col_defs})")
        placeholders = ", ".join("?" for _ in cols)
        rows = [[_coerce_value(r.get(c)) for c in cols] for r in source._rows]
        conn.executemany(f"INSERT INTO data VALUES ({placeholders})", rows)
        conn.execute("PRAGMA query_only = ON")
        cur = conn.execute(sql, params)
        headers = [d[0] for d in (cur.description or [])]
        return [dict(zip(headers, row)) for row in cur.fetchall()]
    except sqlite3.Error as error:
        raise QueryError(f"쿼리 실행 실패: {error}") from None
    finally:
        conn.close()


def _run_postgres(source: PostgresSource, sql: str, params: dict) -> list[dict]:
    pg_sql = NAMED_PARAM.sub(r"%(\1)s", sql)
    try:
        with source.conn.cursor() as cur:
            cur.execute(pg_sql, params)
            headers = [d[0] for d in (cur.description or [])]
            return [dict(zip(headers, row)) for row in cur.fetchall()]
    except Exception as error:
        raise QueryError(f"DB 쿼리 실행 실패: {error}") from None


def suppress_rows(rows: list[dict], min_cell_size: int) -> list[dict]:
    """결과의 소규모 정수 건수(0 < n < min_cell_size)를 '<k' 로 숨긴다."""
    out = []
    for row in rows:
        masked = {}
        for k, v in row.items():
            if isinstance(v, int) and not isinstance(v, bool) and 0 < v < min_cell_size:
                masked[k] = f"<{min_cell_size}"
            else:
                masked[k] = v
        out.append(masked)
    return out


def execute_query(source, sql: str, params: dict | None = None, *, min_cell_size: int = 5) -> list[dict]:
    """읽기 전용 검사 후 원천에서 쿼리를 실행하고 소규모 칸을 숨긴다."""
    cleaned = check_readonly(sql)
    bound = dict(params or {})
    if isinstance(source, CsvSource):
        rows = _run_csv_sqlite(source, cleaned, bound)
    elif isinstance(source, PostgresSource):
        rows = _run_postgres(source, cleaned, bound)
    else:
        raise QueryError("지원하지 않는 데이터 원천입니다.")
    return suppress_rows(rows, min_cell_size)


def check_publishability(rows: list[dict], min_cell_size: int) -> dict:
    """조회 결과가 최소 건수 기준을 충족해 공개 가능한지 판정하고 안전한 행만 분리한다."""
    if not rows:
        return {
            "disclosure_status": "not_run",
            "safe_rows": [],
            "withheld_count": 0,
            "reason": "집계된 행이 없어 아직 공개할 결과가 없습니다.",
        }

    suppressed_marker = f"<{min_cell_size}"
    safe_rows = []
    withheld_count = 0
    for row in rows:
        has_suppressed = any(
            v == suppressed_marker
            or (isinstance(v, int) and not isinstance(v, bool) and 0 < v < min_cell_size)
            for v in row.values()
        )
        if has_suppressed:
            withheld_count += 1
        else:
            safe_rows.append(row)

    if withheld_count > 0:
        return {
            "disclosure_status": "withheld",
            "safe_rows": safe_rows,
            "withheld_count": withheld_count,
            "reason": (
                f"전체 {len(rows)}행 중 {withheld_count}행이 최소 숨김 기준(k={min_cell_size})에 "
                "미달해 해당 행의 표 공개를 보류했습니다. 임계값은 낮추지 않습니다."
            ),
        }
    return {
        "disclosure_status": "publishable",
        "safe_rows": safe_rows,
        "withheld_count": 0,
        "reason": f"모든 {len(rows)}행이 최소 숨김 기준(k={min_cell_size})을 충족합니다.",
    }


def run_approved_query(
    source,
    spec: dict,
    query_name: str,
    params: dict | None = None,
    *,
    queries_dir: str | Path = ROOT / "research" / "queries",
) -> dict:
    """승인된 쿼리를 실행해 analysis.schema.json 의 query_results 항목 형식으로 돌려준다."""
    sql = load_query(query_name, queries_dir=queries_dir)
    rows = execute_query(source, sql, params, min_cell_size=spec["min_cell_size"])
    return {
        "query_name": query_name,
        "params": dict(params or {}),
        "summary": f"{len(rows)}행",
        "rows": rows,
    }
