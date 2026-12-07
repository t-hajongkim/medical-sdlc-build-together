"""STEP 04a 승인 쿼리 실행기(core/query.py) 테스트."""
import pytest

from harness.core.query import QueryError, check_readonly, load_query, run_approved_query, suppress_rows


def test_check_readonly_allows_select_and_with():
    assert check_readonly("SELECT count(*) AS n FROM data;").startswith("SELECT")
    assert check_readonly("-- comment\nWITH s AS (SELECT 1) SELECT * FROM s").startswith("WITH")


@pytest.mark.parametrize(
    "bad_sql",
    [
        "",
        "DELETE FROM data",
        "DROP TABLE data",
        "SELECT 1; DROP TABLE data",
        "SELECT * FROM data WHERE x = 1; SELECT 2",
        "PRAGMA table_info(data)",
        "WITH x AS (SELECT 1) UPDATE data SET a = 1",
    ],
)
def test_check_readonly_rejects_unsafe_sql(bad_sql):
    with pytest.raises(QueryError):
        check_readonly(bad_sql)


def test_load_query_blocks_traversal_and_raw_sql(tmp_path):
    (tmp_path / "ok.sql").write_text("SELECT count(*) AS n FROM data", encoding="utf-8")
    assert "SELECT" in load_query("ok", queries_dir=tmp_path)

    for bad in ("../secret", "SELECT * FROM data", "missing_query", "/etc/passwd"):
        with pytest.raises(QueryError):
            load_query(bad, queries_dir=tmp_path)


def test_suppress_rows_hides_small_counts():
    rows = [{"group": "AP", "n": 10}, {"group": "RARE", "n": 2}, {"group": "ZERO", "n": 0}]
    out = suppress_rows(rows, min_cell_size=5)
    assert out == [
        {"group": "AP", "n": 10},
        {"group": "RARE", "n": "<5"},
        {"group": "ZERO", "n": 0},
    ]


def test_run_approved_query_on_csv_with_params_and_suppression(tmp_path, tiny_source, tiny_spec):
    (tmp_path / "by_sex.sql").write_text(
        "SELECT sex, count(*) AS n FROM data WHERE age >= :min_age GROUP BY sex ORDER BY sex",
        encoding="utf-8",
    )
    tiny_spec["min_cell_size"] = 3
    res = run_approved_query(
        tiny_source, tiny_spec, "by_sex", {"min_age": 30}, queries_dir=tmp_path
    )
    assert res["query_name"] == "by_sex"
    assert res["params"] == {"min_age": 30}
    assert len(res["rows"]) >= 1
    # 3 미만 건수는 숫자가 아니라 '<3' 으로 가려져야 한다
    for row in res["rows"]:
        if isinstance(row["n"], int):
            assert row["n"] == 0 or row["n"] >= 3
        else:
            assert row["n"] == "<3"
