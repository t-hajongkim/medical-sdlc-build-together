"""STEP 04a 승인 쿼리 실행기(core/query.py) 테스트."""
import pytest

from harness.core.query import QueryError, check_readonly, execute_query, load_query, run_approved_query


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


def test_execute_query_reports_small_counts_as_numbers(tiny_source):
    """D-031: 작은 숫자 숨김을 쓰지 않으므로 1건도 정수로 나온다."""
    rows = execute_query(
        tiny_source, "SELECT surgery_type, count(*) AS n FROM data GROUP BY surgery_type ORDER BY n DESC, surgery_type"
    )
    assert rows == [
        {"surgery_type": "lobectomy", "n": 5},
        {"surgery_type": "segmentectomy", "n": 2},
        {"surgery_type": "pneumonectomy", "n": 1},
    ]


def test_run_approved_query_on_csv_with_params(tmp_path, tiny_source, tiny_spec):
    (tmp_path / "by_sex.sql").write_text(
        "SELECT sex, count(*) AS n FROM data WHERE age >= :min_age GROUP BY sex ORDER BY sex",
        encoding="utf-8",
    )
    res = run_approved_query(
        tiny_source, tiny_spec, "by_sex", {"min_age": 30}, queries_dir=tmp_path
    )
    assert res["query_name"] == "by_sex"
    assert res["params"] == {"min_age": 30}
    assert len(res["rows"]) >= 1
    assert all(isinstance(row["n"], int) for row in res["rows"])
