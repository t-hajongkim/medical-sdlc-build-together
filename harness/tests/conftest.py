import copy
import json
import os
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
FIXTURES = ROOT / "harness" / "tests" / "fixtures"


def read_json(relative: str) -> dict:
    p = ROOT / relative
    if os.name == "nt" and len(str(p)) >= 250:
        p = Path("\\\\?\\" + str(p))
    return json.loads(p.read_text(encoding="utf-8"))


@pytest.fixture
def tiny_spec() -> dict:
    """테스트 전용 합성 CSV(tests/fixtures/tiny.csv)의 설명서. sha256 은 실제 파일 값으로 채운다."""
    from harness.core.sources import CsvSource

    spec = read_json("harness/tests/fixtures/tiny-source.json")
    spec["sha256"] = CsvSource(FIXTURES / "tiny.csv").sha256()
    return spec


@pytest.fixture
def tiny_source():
    from harness.core.sources import CsvSource

    return CsvSource(FIXTURES / "tiny.csv")


@pytest.fixture
def clone():
    return copy.deepcopy


def pytest_collection_modifyitems(config, items):
    if os.environ.get("DEMO_DB") == "1":
        return
    skip = pytest.mark.skip(reason="데모 컨테이너가 필요합니다 (DEMO_DB=1 일 때만 실행)")
    for item in items:
        if "integration" in item.keywords:
            item.add_marker(skip)
