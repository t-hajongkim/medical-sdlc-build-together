"""데이터 원천 연결.

원천마다 구현이 달라서 여기서만 클래스를 쓴다. 모든 원천은 같은 질문
(건수, 결측 수, 고유값 수, 형식 일치 수, 범주별 건수, 구간별 건수)에만 답하고,
값을 그대로 돌려주는 메서드는 두지 않는다.
"""
import csv
import hashlib
import os
import re
import time
from pathlib import Path


class NotVerified(Exception):
    """아직 구현·검증되지 않은 원천 유형."""


def _bin(values: list[float], edges: list) -> tuple[list[int], int]:
    counts = [0] * (len(edges) - 1)
    outside = 0
    for x in values:
        for i in range(len(edges) - 1):
            lo, hi = edges[i], edges[i + 1]
            if x >= lo and (hi is None or x < hi):
                counts[i] += 1
                break
        else:
            outside += 1
    return counts, outside


class CsvSource:
    """정제 파일(CSV). 기본 버전에서 저장소에서 받은 파일을 연다."""

    def __init__(self, path: str | Path):
        self.path = Path(path)
        with self.path.open(encoding="utf-8", newline="") as f:
            reader = csv.DictReader(f)
            self._cols = list(reader.fieldnames or [])
            self._rows = list(reader)

    def columns(self) -> list[str]:
        return list(self._cols)

    def count(self) -> int:
        return len(self._rows)

    def _present(self, col: str) -> list[str]:
        return [r[col] for r in self._rows if r.get(col) not in (None, "")]

    def missing(self, col: str) -> int:
        return self.count() - len(self._present(col))

    def count_distinct(self, col: str) -> int:
        return len(set(self._present(col)))

    def count_matching(self, col: str, pattern: str) -> int:
        rx = re.compile(pattern)
        return sum(1 for v in self._present(col) if rx.search(v))

    def category_counts(self, col: str, sep: str | None = None) -> dict[str, int]:
        out: dict[str, int] = {}
        for v in self._present(col):
            for part in (v.split(sep) if sep else [v]):
                out[part] = out.get(part, 0) + 1
        return out

    def bin_counts(self, col: str, edges: list) -> tuple[list[int], int]:
        return _bin([float(v) for v in self._present(col)], edges)

    def sha256(self) -> str | None:
        return hashlib.sha256(self.path.read_bytes()).hexdigest()

    def close(self) -> None:
        pass


class PostgresSource:
    """데모 컨테이너. 읽기 전용 계정(llm_reader)으로 마스킹 뷰 하나만 조회한다."""

    def __init__(self, view: str, *, host: str, port: int, dbname: str, user: str,
                 password: str, wait_seconds: int = 90):
        import psycopg
        from psycopg import sql

        self._sql = sql
        schema, _, table = view.partition(".")
        self._schema, self._name = schema, table
        self._table = sql.Identifier(schema, table)
        deadline = time.monotonic() + wait_seconds
        while True:
            try:
                self.conn = psycopg.connect(
                    host=host, port=port, dbname=dbname, user=user, password=password,
                    connect_timeout=5, autocommit=True,
                    options="-c default_transaction_read_only=on -c statement_timeout=30000",
                )
                break
            except psycopg.OperationalError:
                # 컨테이너가 초기화 스크립트를 실행하는 동안에는 접속이 거부될 수 있다.
                if time.monotonic() > deadline:
                    raise ConnectionError(
                        f"데모 DB({host}:{port})에 {wait_seconds}초 동안 접속하지 못했습니다. "
                        "컨테이너가 떠 있는지 확인하세요."
                    ) from None
                time.sleep(3)

    def _one(self, query, params=()):
        with self.conn.cursor() as cur:
            cur.execute(query, params)
            return cur.fetchone()[0]

    def _col(self, col: str):
        return self._sql.Identifier(col)

    def columns(self) -> list[str]:
        with self.conn.cursor() as cur:
            cur.execute(
                "SELECT column_name FROM information_schema.columns "
                "WHERE table_schema = %s AND table_name = %s ORDER BY ordinal_position",
                (self._schema, self._name),
            )
            return [r[0] for r in cur.fetchall()]

    def count(self) -> int:
        return self._one(self._sql.SQL("SELECT count(*) FROM {}").format(self._table))

    def missing(self, col: str) -> int:
        q = self._sql.SQL("SELECT count(*) - count({c}) FROM {t}")
        return self._one(q.format(c=self._col(col), t=self._table))

    def count_distinct(self, col: str) -> int:
        q = self._sql.SQL("SELECT count(DISTINCT {c}) FROM {t}")
        return self._one(q.format(c=self._col(col), t=self._table))

    def count_matching(self, col: str, pattern: str) -> int:
        q = self._sql.SQL("SELECT count(*) FROM {t} WHERE {c}::text ~ %s")
        return self._one(q.format(c=self._col(col), t=self._table), (pattern,))

    def category_counts(self, col: str, sep: str | None = None) -> dict[str, int]:
        c, t = self._col(col), self._table
        if sep:
            q = self._sql.SQL(
                "SELECT v, count(*) FROM (SELECT unnest(string_to_array({c}::text, %s)) AS v "
                "FROM {t} WHERE {c} IS NOT NULL) s GROUP BY v"
            ).format(c=c, t=t)
            params = (sep,)
        else:
            q = self._sql.SQL("SELECT {c}::text, count(*) FROM {t} WHERE {c} IS NOT NULL GROUP BY 1").format(c=c, t=t)
            params = ()
        with self.conn.cursor() as cur:
            cur.execute(q, params)
            return {r[0]: r[1] for r in cur.fetchall()}

    def bin_counts(self, col: str, edges: list) -> tuple[list[int], int]:
        c = self._col(col)
        parts, params = [], []
        for i in range(len(edges) - 1):
            lo, hi = edges[i], edges[i + 1]
            if hi is None:
                parts.append(self._sql.SQL("count(*) FILTER (WHERE {c} >= %s)").format(c=c))
                params.append(lo)
            else:
                parts.append(self._sql.SQL("count(*) FILTER (WHERE {c} >= %s AND {c} < %s)").format(c=c))
                params += [lo, hi]
        parts.append(self._sql.SQL("count({c})").format(c=c))
        q = self._sql.SQL("SELECT {} FROM {}").format(self._sql.SQL(", ").join(parts), self._table)
        with self.conn.cursor() as cur:
            cur.execute(q, params)
            row = cur.fetchone()
        counts, present = list(row[:-1]), row[-1]
        return counts, present - sum(counts)

    def sha256(self) -> str | None:
        return None  # 데모는 이미지 digest 로 고정되어 있다

    def close(self) -> None:
        self.conn.close()


def open_source(spec: dict, *, file_path: str | None = None):
    """설명서의 type 에 맞는 원천을 연다. 어떤 원천을 열지는 설명서가 정한다."""
    if spec["type"] == "demo-postgres":
        return PostgresSource(
            spec["demo"]["view"],
            host=os.environ.get("DEMO_DB_HOST", "127.0.0.1"),
            port=int(os.environ.get("DEMO_DB_PORT", "5432")),
            dbname="medical",
            user="llm_reader",
            # 공용 데모 이미지의 공개 기본값. 실데이터 접속 정보는 이렇게 두지 않는다 (OIDC).
            password=os.environ.get("DEMO_DB_PASSWORD", "llm-readonly-local"),
        )
    if spec["type"] == "azure-blob":
        if file_path and spec["format"] == "csv":
            return CsvSource(file_path)
        raise NotVerified(
            "azure-blob 원천은 아직 규격과 코드 자리만 있습니다 (Azure 연결 전, 미검증). "
            "지금은 데모 데이터로 진행해 주세요."
        )
    raise NotVerified(f"지원하지 않는 원천 유형입니다: {spec['type']}")
