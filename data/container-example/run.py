"""외부 입력 없이 합성 촬영 기록을 만들고 일회용 PostgreSQL에서 점검한다."""
import argparse
import hmac
import json
import os
import secrets
import subprocess
import time
from collections import Counter
from contextlib import closing
from datetime import date
from pathlib import Path

import psycopg
from psycopg import sql

from harness.core.checks import run_checks
from harness.core.profile import profile
from harness.core.sources import PostgresSource
from harness.core.spec import load

HERE = Path(__file__).resolve().parent
FIELDS = ("patient_key", "age", "sex", "view_position", "findings_label")


def synthetic_rows(*, with_images: bool = False) -> list[dict]:
    rows = []
    for i, year in enumerate((1984, 1998, 1970, 1960, 1940, 1935)):
        for visit in (0, 1):
            rows.append({
                "mrn": f"SYN-MRN-{i}", "name": f"가상인물{i}", "phone": f"가상전화{i}",
                "address": f"가상주소{i}", "note": f"가상메모{i}",
                "birth_date": date(year, 6, 1), "study_date": date(2024, 5 + visit, 1),
                "sex": ("F", "M")[i % 2], "view_position": ("AP", "PA")[visit],
                "findings_label": "Nodule" if i == 5 and visit else ("No Finding", "Effusion")[i % 2],
            })
    if with_images:
        from .images import synthetic_png

        for index, row in enumerate(rows):
            row["image_data"] = synthetic_png(index)
    return rows


def clean_rows(rows: list[dict]) -> list[dict]:
    key = secrets.token_bytes(32)
    clean = []
    for row in rows:
        born, study = row["birth_date"], row["study_date"]
        clean.append({
            "patient_key": hmac.digest(key, row["mrn"].encode(), "sha256").hex(),
            "age": study.year - born.year - ((study.month, study.day) < (born.month, born.day)),
            "sex": row["sex"], "view_position": row["view_position"],
            "findings_label": row["findings_label"],
        })
        if "image_data" in row:
            from .images import prepare_png

            clean[-1]["image_data"] = prepare_png(row["image_data"])
    return clean


def checked_profile(source, *, fields: tuple[str, ...] = FIELDS) -> dict:
    # 함수 호출용 열 정의만 재사용한다. GATE 0 설명서나 이미지 digest를 만들지 않는다.
    demo = load(HERE.parent / "demo" / "data-source.json")
    columns = [c for c in demo["columns"] if c["name"] in fields]
    for column in columns:
        if column["name"] == "findings_label":
            column["description"] = "실습용으로 지정한 가상 소견. 판독 결과나 임상 정답이 아님"
        elif column["name"] == "image_data":
            column["description"] = "메타데이터를 제거한 합성 도형 PNG (의료 영상 아님)"
    metadata = {
        "type": demo["type"], "demo": {"view": demo["demo"]["view"]},
        "record_unit": "합성 흉부 X선 촬영 기록 1건",
        "columns": columns,
    }
    problems = run_checks(source, metadata)
    if problems:
        raise ValueError("\n".join(problems))
    result = profile(source, metadata)
    result["source"] = "local-synthetic:llm.hospital"
    return result


def load_and_check(port: int, admin: str, rows: list[dict]) -> dict:
    if not rows:
        raise ValueError("정제한 촬영 기록이 없습니다.")
    with_images = "image_data" in rows[0]
    fields = FIELDS + ("image_data",) if with_images else FIELDS
    if any(set(row) != set(fields) for row in rows):
        raise ValueError("정제된 촬영 기록의 열 구성이 일치하지 않습니다.")
    local = dict(host="127.0.0.1", port=port, dbname="medical")
    reader = secrets.token_hex(24)
    deadline = time.monotonic() + 60
    while True:
        try:
            conn = psycopg.connect(**local, user="postgres", password=admin, connect_timeout=3)
            break
        except psycopg.OperationalError:
            if time.monotonic() >= deadline:
                raise
            time.sleep(1)
    with conn:
        conn.execute(sql.SQL("CREATE ROLE llm_reader LOGIN PASSWORD {}").format(sql.Literal(reader)))
        conn.execute((HERE / "init.sql").read_text(encoding="utf-8"))
        if with_images:
            conn.execute("ALTER TABLE training.images ADD COLUMN image_data bytea NOT NULL")
            conn.execute("""CREATE OR REPLACE VIEW llm.hospital AS
                            SELECT patient_key, age, sex, view_position, findings_label, image_data
                            FROM training.images""")
        with conn.cursor().copy("COPY training.images FROM STDIN") as copy:
            for row in rows:
                copy.write_row([row[name] for name in fields])
    with closing(PostgresSource("llm.hospital", **local, user="llm_reader", password=reader,
                                wait_seconds=0)) as source:
        if with_images:
            expected = Counter(row["image_data"] for row in rows)
            with source.conn.cursor() as cursor:
                cursor.execute("SELECT image_data FROM llm.hospital")
                if Counter(blob for (blob,) in cursor) != expected:
                    raise ValueError("정제한 영상과 DB에서 읽은 영상이 다릅니다.")
        return checked_profile(source, fields=fields)


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--with-images", action="store_true", help="합성 도형 PNG도 정제해 적재합니다.")
    args = parser.parse_args(argv)
    rows = clean_rows(synthetic_rows(with_images=args.with_images))
    admin = secrets.token_hex(24)
    container = subprocess.check_output(
        ["docker", "run", "--rm", "-d", "-p", "127.0.0.1::5432",
         "-e", "POSTGRES_DB=medical", "-e", "POSTGRES_PASSWORD", "postgres:16"],
        env={**os.environ, "POSTGRES_PASSWORD": admin}, text=True,
    ).strip()
    try:
        binding = subprocess.check_output(["docker", "port", container, "5432/tcp"], text=True)
        host, port_text = binding.strip().rsplit(":", 1)
        if host != "127.0.0.1":
            raise RuntimeError("로컬 전용 포트가 아닙니다.")
        port = int(port_text)
        print(json.dumps(load_and_check(port, admin, rows), ensure_ascii=False, indent=2))
    finally:
        subprocess.run(["docker", "stop", container], check=True, stdout=subprocess.DEVNULL)


if __name__ == "__main__":
    main()
