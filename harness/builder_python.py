"""Builder 검사에 사용할 Python 경로만 표준 출력으로 전달한다."""
import os
import subprocess
import sys
import tempfile
from pathlib import Path

REQUIREMENTS = Path(__file__).resolve().parents[1] / "requirements-dev.txt"
PROBE = ["-c", "import jsonschema, psycopg, psycopg_binary, pytest, yaml; from PIL import Image"]


def prepare() -> str:
    if subprocess.run([sys.executable, *PROBE], stderr=subprocess.PIPE).returncode == 0:
        return sys.executable

    root = Path(tempfile.mkdtemp(prefix="medical-builder-"))
    python = str(root / ("Scripts/python.exe" if os.name == "nt" else "bin/python"))
    subprocess.run([sys.executable, "-m", "venv", str(root)], check=True)
    subprocess.run([python, "-m", "pip", "install", "-r", str(REQUIREMENTS)],
                   check=True, stdout=sys.stderr)
    subprocess.run([python, *PROBE], check=True)
    return python


if __name__ == "__main__":
    print(prepare())
