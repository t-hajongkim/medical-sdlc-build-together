"""레포 전체 안전 규칙. 데이터·비밀값·식별 정보가 레포에 들어오지 않게."""
import re

import pytest
import yaml

from harness.tests.conftest import ROOT

SKIP_DIRS = {".git", ".venv", "venv", "__pycache__", ".pytest_cache", "node_modules"}
DATA_EXTENSIONS = {".csv", ".tsv", ".parquet", ".xlsx", ".xls", ".png", ".jpg", ".jpeg", ".dcm", ".nii", ".sav", ".dta"}
ALLOWED_DATA_DIR = ROOT / "harness" / "tests" / "fixtures"
ALLOWED_DOC_IMAGE_DIR = ROOT / "site" / "img"
DOC_IMAGE_EXTENSIONS = {".png", ".jpg", ".jpeg"}

SECRET_PATTERNS = {
    "GitHub 토큰": re.compile(r"gh[pousr]_[A-Za-z0-9]{30,}|github_pat_[A-Za-z0-9_]{40,}"),
    "Azure 저장소 키": re.compile(r"AccountKey=[A-Za-z0-9+/=]{20,}"),
    "SAS 서명": re.compile(r"[?&]sig=[A-Za-z0-9%+/=]{20,}"),
    "개인 키": re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----"),
    # 따옴표로 감싼 문자열 값: password = "..." / "password": "..."
    "비밀번호 대입": re.compile(r"(?i)(password|passwd|pwd)\w*[\"']?\s*[:=]\s*[\"']([^\"'\s]{6,})[\"']"),
    # YAML·환경 변수 설정 값: DB_PASSWORD: 값  (${{ secrets.* }} 참조는 허용)
    "비밀번호 설정": re.compile(r"(?im)^\s*[A-Z_]*(PASSWORD|PASSWD|PWD)[A-Z_]*\s*:\s*([^\s$\"'{][^\s]{5,})\s*$"),
}
# 공용 데모 이미지의 공개 기본값만 허용한다.
ALLOWED_PASSWORD_VALUES = {"llm-readonly-local", "medical"}

IDENTIFIER_PATTERNS = {
    "주민등록번호 형식": re.compile(r"\b[0-9]{6}-[1-4][0-9]{6}\b"),
    "휴대전화 형식": re.compile(r"\b01[016789]-[0-9]{3,4}-[0-9]{4}\b"),
    "이메일 형식": re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}"),
}


def _files(base=ROOT):
    for path in base.rglob("*"):
        if path.is_file() and not (SKIP_DIRS & set(path.relative_to(ROOT).parts)):
            yield path


def _text(path):
    try:
        return path.read_text(encoding="utf-8")
    except (UnicodeDecodeError, OSError):
        return ""


def test_no_data_files_committed():
    found = [
        str(p.relative_to(ROOT))
        for p in _files()
        if p.suffix.lower() in DATA_EXTENSIONS
        and ALLOWED_DATA_DIR not in p.parents
        and not (p.suffix.lower() in DOC_IMAGE_EXTENSIONS and ALLOWED_DOC_IMAGE_DIR in p.parents)
    ]
    assert found == [], f"데이터 파일은 레포에 두지 않습니다: {found}"


def test_no_secret_patterns():
    hits = []
    for path in _files():
        if path == ROOT / "harness" / "tests" / "test_repo_safety.py":
            continue
        for label, rx in SECRET_PATTERNS.items():
            for m in rx.finditer(_text(path)):
                if label.startswith("비밀번호") and m.group(2) in ALLOWED_PASSWORD_VALUES:
                    continue
                hits.append(f"{path.relative_to(ROOT)}: {label}")
    assert hits == [], f"비밀값으로 보이는 내용이 있습니다 (값은 표시하지 않음): {hits}"


def test_analysis_outputs_have_no_identifier_text():
    hits = []
    outputs = ROOT / "research" / "analysis"
    for path in (_files(outputs) if outputs.exists() else []):
        text = _text(path)
        hits += [f"{path.relative_to(ROOT)}: {label}" for label, rx in IDENTIFIER_PATTERNS.items() if rx.search(text)]
    assert hits == [], f"연구 산출물에 식별 정보 형식이 있습니다: {hits}"


@pytest.mark.parametrize("path", sorted(
    [p for p in (ROOT / ".github").rglob("*.yml")], key=str), ids=lambda p: str(p.relative_to(ROOT)))
def test_yaml_parses(path):
    yaml.safe_load(path.read_text(encoding="utf-8"))


def test_user_text_never_interpolated_into_scripts():
    """이슈·댓글 본문을 run 스크립트에 ${{ }} 로 직접 넣으면 명령 주입이 된다. 환경 변수로만 넘긴다."""
    risky = re.compile(r"\$\{\{\s*github\.event\.(issue|comment|pull_request|review)\.(body|title)")
    bad = []
    for path in (ROOT / ".github").rglob("*.yml"):
        for no, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
            if risky.search(line) and not re.match(r"^\s*[A-Z_]+:\s*\$\{\{", line):
                bad.append(f"{path.relative_to(ROOT)}:{no}")
    assert bad == [], f"사용자 글을 스크립트에 직접 넣는 곳: {bad}"
