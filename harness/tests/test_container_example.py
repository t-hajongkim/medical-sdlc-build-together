import csv
import json
import os
from importlib import import_module

import jsonschema
import pytest

from harness.core.sources import CsvSource
from harness.tests.conftest import read_json

example = import_module("data.container-example.run")


def test_only_clean_columns_survive():
    raw = example.synthetic_rows()
    clean = example.clean_rows(raw)
    assert len(clean) == 12
    assert len({r["patient_key"] for r in clean}) == 6
    assert clean[0]["patient_key"] == clean[1]["patient_key"]
    assert clean[0]["patient_key"] != example.clean_rows(raw)[0]["patient_key"]
    assert clean[0]["age"] == 39 and clean[1]["age"] == 40
    for before, after in zip(raw, clean):
        assert set(after) == {"patient_key", "age", "sex", "view_position", "findings_label"}
        for field in ("mrn", "name", "phone", "address", "birth_date", "study_date", "note"):
            assert str(before[field]) not in str(after)


def test_local_profile_and_checks(tmp_path):
    rows = example.clean_rows(example.synthetic_rows())
    path = tmp_path / "clean.csv"
    with path.open("w", newline="", encoding="utf-8") as stream:
        writer = csv.DictWriter(stream, fieldnames=rows[0])
        writer.writeheader()
        writer.writerows(rows)
    result = example.checked_profile(CsvSource(path))
    jsonschema.validate(result, read_json("harness/contracts/data-profile.schema.json"))
    assert (result["n_records"], result["n_subjects"]) == (12, 6)
    assert rows[0]["patient_key"] not in json.dumps(result)
    columns = {c["name"]: c for c in result["columns"]}
    assert columns["view_position"]["distribution"] == {"AP": 6, "PA": 6}
    assert columns["patient_key"]["withheld"] == "identifier"
    assert columns["findings_label"]["distribution"] == {"No Finding": 6, "Effusion": 5, "Nodule": 1}
    path.write_text("patient_key,mrn\nx,y\n", encoding="utf-8")
    with pytest.raises(ValueError, match="mrn"):
        example.checked_profile(CsvSource(path))


@pytest.mark.parametrize("args", [[], ["--with-images"]])
@pytest.mark.skipif(os.getenv("SYNTHETIC_DOCKER") != "1", reason="로컬 Docker 전용")
def test_disposable_postgres(capsys, args):
    example.main(args)
    result = json.loads(capsys.readouterr().out)
    jsonschema.validate(result, read_json("harness/contracts/data-profile.schema.json"))
    assert result["source"] == "local-synthetic:llm.hospital"
    assert (result["n_records"], result["n_subjects"]) == (12, 6)
    columns = {c["name"]: c for c in result["columns"]}
    assert columns["findings_label"]["distribution"]["Nodule"] == 1
    assert columns["patient_key"]["withheld"] == "identifier"
    if args:
        image = columns["image_data"]
        assert image["withheld"] == "image" and image["missing_rate"] == 0
        assert "distribution" not in image
    else:
        assert "image_data" not in columns
