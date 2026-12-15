"""데이터 원천 설명서 규격 (contracts/data-source.schema.json + core/spec.py 의미 검사)."""
import jsonschema
import pytest

from harness.core.spec import SpecError, validate
from harness.tests.conftest import read_json


def test_schema_is_valid():
    jsonschema.Draft202012Validator.check_schema(read_json("harness/contracts/data-source.schema.json"))


@pytest.mark.parametrize("path", [
    "data/demo/data-source.json",
    "data/data-source.example.json",
    "data/data-source.self-hosted.example.json",
    "harness/tests/fixtures/tiny-source.json",
])
def test_shipped_specs_pass(path):
    validate(read_json(path))


def test_rejects_credential_value_in_location_and_never_echoes_it():
    spec = read_json("data/data-source.example.json")
    spec["location"]["account_var"] = "Pa$$w0rd-secret"
    with pytest.raises(SpecError) as error:
        validate(spec)
    assert "Pa$$w0rd-secret" not in str(error.value)


def test_rejects_extra_fields_like_password():
    spec = read_json("data/data-source.example.json")
    spec["password"] = "hunter2-secret"
    with pytest.raises(SpecError) as error:
        validate(spec)
    assert "hunter2-secret" not in str(error.value)


def test_rejects_unknown_role():
    spec = read_json("data/demo/data-source.json")
    spec["columns"][1]["role"] = "diagnosis"
    with pytest.raises(SpecError):
        validate(spec)


@pytest.mark.parametrize("count", [0, 2])
def test_requires_exactly_one_subject_key(count):
    spec = read_json("harness/tests/fixtures/tiny-source.json")
    spec["columns"][0]["role"] = "identifier" if count == 0 else "subject_key"
    if count == 2:
        spec["columns"][1]["role"] = "subject_key"
    with pytest.raises(SpecError):
        validate(spec)


def test_requires_record_unit():
    spec = read_json("harness/tests/fixtures/tiny-source.json")
    del spec["record_unit"]
    with pytest.raises(SpecError):
        validate(spec)


def test_rejects_duplicate_column_names():
    """리뷰에서 재현된 문제: 같은 열 이름이 두 번 있어도 통과했다."""
    spec = read_json("harness/tests/fixtures/tiny-source.json")
    spec["columns"].append(dict(spec["columns"][1]))
    with pytest.raises(SpecError) as error:
        validate(spec)
    assert "같은 열 이름" in str(error.value)


@pytest.mark.parametrize("bins", [
    [None, 1, None, 0],   # 리뷰에서 재현된 문제
    [0, None, 80],        # null 이 가운데
    [0, 40, 40],          # 중복 경계
    [80, 40, 0],          # 내림차순
])
def test_rejects_bad_bins(bins):
    spec = read_json("harness/tests/fixtures/tiny-source.json")
    next(c for c in spec["columns"] if c["name"] == "age")["bins"] = bins
    with pytest.raises(SpecError):
        validate(spec)


def test_rejects_bins_on_text_column():
    spec = read_json("harness/tests/fixtures/tiny-source.json")
    next(c for c in spec["columns"] if c["name"] == "sex")["bins"] = [0, 1]
    with pytest.raises(SpecError) as error:
        validate(spec)
    assert "숫자 열에만" in str(error.value)


def test_demo_must_be_marked_demo():
    spec = read_json("data/demo/data-source.json")
    spec["approval"] = "#3"
    with pytest.raises(SpecError):
        validate(spec)


def test_own_data_needs_issue_hash_and_extract_date():
    spec = read_json("data/data-source.example.json")
    spec["approval"] = "demo"
    with pytest.raises(SpecError):
        validate(spec)


def test_self_hosted_source_is_csv_and_uses_fixed_runner_path_variable():
    spec = read_json("data/data-source.self-hosted.example.json")
    assert validate(spec)["type"] == "self-hosted-file"
    spec["location"]["path_var"] = "CUSTOM_PATH"
    with pytest.raises(SpecError):
        validate(spec)
    spec = read_json("data/data-source.self-hosted.example.json")
    spec["format"] = "parquet"
    with pytest.raises(SpecError):
        validate(spec)


def test_azure_source_uses_expected_variable_names():
    spec = read_json("data/data-source.example.json")
    spec["location"]["container_var"] = "DATA_CONTAINER"
    with pytest.raises(SpecError):
        validate(spec)
    spec = read_json("data/data-source.example.json")
    spec.pop("sha256", None)
    assert validate(spec)
    spec["integrity"] = "block"
    with pytest.raises(SpecError):
        validate(spec)


def test_min_cell_size_is_optional_and_only_kept_for_old_files():
    """D-031: min_cell_size 는 쓰지 않는다. 없어도 되고, 예전 설명서의 값도 받는다."""
    spec = read_json("harness/tests/fixtures/tiny-source.json")
    assert "min_cell_size" not in spec
    assert validate(spec)
    spec["min_cell_size"] = 5
    assert validate(spec)
    spec["min_cell_size"] = 0
    with pytest.raises(SpecError):
        validate(spec)


def test_demo_spec_lists_every_demo_view_column():
    """데모 뷰(원본 db/init.sql 의 llm.hospital)는 33열이다. 하나라도 빠지면 연결 시 멈춘다."""
    names = [c["name"] for c in read_json("data/demo/data-source.json")["columns"]]
    assert len(names) == len(set(names)) == 33
