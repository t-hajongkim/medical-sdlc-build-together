"""연구자 지참 모델을 승인된 데이터에 실행하고 execution-result 계약 JSON을 만든다.

- 모델 파일 위치는 research/model/model.json에 레포 변수 이름으로만 적는다.
- 어댑터(predict.py)에는 라벨을 뺀 입력 열과 row_id만 넘기고, 예측은 하네스가 받아 지표를 계산한다.
- 로딩 때 코드가 실행되는 형식(pickle, joblib)은 받지 않고, 어댑터에는 Azure 자격 증명을 넘기지 않는다.
- 원본 행, 식별자, 모델 파일 내용은 로그와 결과에 남기지 않는다.
"""
import argparse
import csv
import hashlib
import json
import os
import shutil
import subprocess
import sys
import tempfile
from datetime import datetime, timezone
from pathlib import Path
from typing import Callable

import jsonschema

from harness.core.sources import CsvSource, open_source
from harness.core.spec import SpecError, load
from harness.demo_model.baseline import _compute_metrics, _is_positive

ROOT = Path(__file__).resolve().parents[1]
SCHEMA_PATH = ROOT / "harness" / "contracts" / "model.schema.json"
BLOCKED_INPUT_ROLES = {"subject_key", "identifier", "free_text"}
BLOCKED_SUFFIXES = {".pkl", ".pickle", ".joblib", ".pt", ".pth", ".ckpt", ".npy", ".npz"}
FORMAT_SUFFIXES = {"json": {".json"}, "onnx": {".onnx"}, "safetensors": {".safetensors"}, "text": {".txt", ".csv"}}
DEFAULT_TIMEOUT = 600
# 어댑터 프로세스에 넘길 최소 환경. Azure 로그인 정보나 GitHub 토큰은 넘기지 않는다.
SAFE_ENV_KEYS = ("PATH", "LANG", "LC_ALL", "SYSTEMROOT", "PYTHONIOENCODING")


class ModelRunError(Exception):
    """연구자 모델을 안전하게 실행하지 못함."""


def load_model_config(path: str | Path, spec: dict) -> dict:
    """model.json을 계약과 데이터 설명서 기준으로 검사한다."""
    try:
        config = json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as error:
        raise ModelRunError(f"모델 설명서를 읽지 못했습니다: {error}") from None
    schema = json.loads(SCHEMA_PATH.read_text(encoding="utf-8"))
    errors = sorted(jsonschema.Draft202012Validator(schema).iter_errors(config), key=lambda e: list(e.path))
    if errors:
        where = "/".join(str(p) for p in errors[0].path) or "(최상위)"
        raise ModelRunError(f"모델 설명서 형식 오류 [{where}]: {errors[0].message}")

    cols = {c["name"]: c for c in spec["columns"]}
    for key in ("label_col", "group_col"):
        if config.get(key) and config[key] not in cols:
            raise ModelRunError(f"데이터 설명서에 없는 열입니다: {config[key]}")
    for name in config["input_columns"]:
        if name not in cols:
            raise ModelRunError(f"데이터 설명서에 없는 입력 열입니다: {name}")
        if name == config["label_col"]:
            raise ModelRunError("라벨 열은 모델 입력에 넣을 수 없습니다.")
        if cols[name]["role"] in BLOCKED_INPUT_ROLES:
            raise ModelRunError(f"대상자 번호, 식별 정보, 자유 텍스트 열은 모델 입력에 넣을 수 없습니다: {name}")
    if config.get("group_values") and not config.get("group_col"):
        raise ModelRunError("group_values는 group_col과 함께 적어야 합니다.")
    return config


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _check_format(path: Path, fmt: str) -> None:
    suffix = path.suffix.lower()
    if suffix in BLOCKED_SUFFIXES:
        raise ModelRunError("로딩할 때 코드가 실행될 수 있는 모델 형식(pickle, joblib, torch)은 사용할 수 없습니다.")
    if suffix not in FORMAT_SUFFIXES[fmt]:
        raise ModelRunError(f"모델 파일 확장자가 format({fmt})과 맞지 않습니다.")


def acquire_artifact(
    config: dict,
    work_dir: Path,
    *,
    repo_root: Path,
    env: dict[str, str],
    command_runner: Callable = subprocess.run,
) -> Path:
    """모델 파일을 준비한다. Azure에서 받은 파일은 work_dir 안에만 둔다."""
    art = config["artifact"]
    if art["source"] == "repo":
        path = (repo_root / art["path"]).resolve()
        model_dir = (repo_root / "research" / "model").resolve()
        if model_dir not in path.parents or not path.is_file():
            raise ModelRunError("research/model/ 아래에서 모델 파일을 찾지 못했습니다.")
    elif art["source"] == "self-hosted-file":
        raw = env.get("MODEL_LOCAL_PATH", "")
        path = Path(raw)
        if "\n" in raw or not path.is_absolute() or not path.is_file():
            raise ModelRunError("내부 러너의 MODEL_LOCAL_PATH에서 모델 파일을 찾지 못했습니다.")
        workspace = env.get("GITHUB_WORKSPACE")
        if workspace and Path(workspace).resolve() in path.resolve().parents:
            raise ModelRunError("내부 모델 파일은 Git 저장소 작업 폴더 밖에 있어야 합니다.")
        path = path.resolve()
    else:
        required = ("DATA_STORAGE_ACCOUNT", "DATA_STORAGE_CONTAINER", "MODEL_STORAGE_PATH")
        missing = [key for key in required if not env.get(key, "").strip()]
        if missing:
            raise ModelRunError("Azure Blob 모델 위치 설정이 빠졌습니다: " + ", ".join(missing))
        blob_name = env["MODEL_STORAGE_PATH"]
        _check_format(Path(blob_name), art["format"])
        path = work_dir / ("model" + Path(blob_name).suffix.lower())
        command = [
            "az", "storage", "blob", "download",
            "--account-name", env["DATA_STORAGE_ACCOUNT"],
            "--container-name", env["DATA_STORAGE_CONTAINER"],
            "--name", blob_name,
            "--file", str(path),
            "--auth-mode", "login",
            "--only-show-errors",
        ]
        try:
            done = command_runner(command, check=False, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        except OSError:
            raise ModelRunError("Azure CLI를 실행할 수 없습니다. Azure 로그인 단계를 확인하세요.") from None
        if done.returncode != 0 or not path.is_file() or path.stat().st_size == 0:
            raise ModelRunError("Azure Blob 모델 파일을 임시 폴더로 가져오지 못했습니다.")

    _check_format(path, art["format"])
    actual = _sha256(path)
    if art.get("integrity") == "block" and actual != art["sha256"]:
        raise ModelRunError("모델 파일 해시가 승인값과 달라 실행을 멈췄습니다.")
    return path


def _read_rows(spec: dict, file_path: str | None) -> list[dict]:
    source = open_source(spec, file_path=file_path)
    try:
        if not isinstance(source, CsvSource):
            raise ModelRunError("연구자 모델 실행은 현재 CSV 데이터만 지원합니다.")
        return [dict(r) for r in source._rows]
    finally:
        source.close()


def _write_input(rows: list[dict], columns: list[str], path: Path) -> None:
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.writer(handle)
        writer.writerow(["row_id", *columns])
        for i, row in enumerate(rows):
            writer.writerow([i, *(row.get(c, "") for c in columns)])


def _read_predictions(path: Path, n_rows: int) -> tuple[list[bool], list[float] | None]:
    """예측(0/1)과 선택 열 score(양성 확률 0~1)를 읽는다. score가 없으면 None."""
    try:
        with path.open(encoding="utf-8", newline="") as handle:
            reader = csv.DictReader(handle)
            fields = set(reader.fieldnames or [])
            if fields not in ({"row_id", "prediction"}, {"row_id", "prediction", "score"}):
                raise ModelRunError("예측 파일은 row_id, prediction 열(선택: score 열)만 가져야 합니다.")
            has_score = "score" in fields
            preds: dict[int, bool] = {}
            scores: dict[int, float] = {}
            for rec in reader:
                rid = int(rec["row_id"])
                value = rec["prediction"].strip()
                if value not in ("0", "1") or rid in preds or not 0 <= rid < n_rows:
                    raise ModelRunError("예측 파일의 row_id 또는 prediction(0/1) 값이 올바르지 않습니다.")
                preds[rid] = value == "1"
                if has_score:
                    score = float(rec["score"])
                    if not 0.0 <= score <= 1.0:
                        raise ModelRunError("예측 파일의 score는 0~1 사이 확률이어야 합니다.")
                    scores[rid] = score
    except ModelRunError:
        raise
    except (OSError, ValueError, KeyError, TypeError):
        raise ModelRunError("예측 파일을 읽지 못했습니다.") from None
    if len(preds) != n_rows:
        raise ModelRunError("예측 개수가 입력 행 수와 다릅니다.")
    return [preds[i] for i in range(n_rows)], ([scores[i] for i in range(n_rows)] if has_score else None)


def _auc(labels: list[bool], scores: list[float]) -> float:
    """순위 기반 AUC(동점은 평균 순위). 양성과 음성이 모두 있어야 한다."""
    order = sorted(range(len(scores)), key=lambda i: scores[i])
    ranks = [0.0] * len(scores)
    i = 0
    while i < len(order):
        j = i
        while j + 1 < len(order) and scores[order[j + 1]] == scores[order[i]]:
            j += 1
        for k in range(i, j + 1):
            ranks[order[k]] = (i + j) / 2 + 1
        i = j + 1
    pos = sum(labels)
    neg = len(labels) - pos
    rank_sum = sum(r for r, y in zip(ranks, labels) if y)
    return (rank_sum - pos * (pos + 1) / 2) / (pos * neg)


def _run_adapter(adapter: Path, model_path: Path, input_csv: Path, output_csv: Path, timeout: int, work_dir: Path) -> None:
    env = {k: os.environ[k] for k in SAFE_ENV_KEYS if k in os.environ}
    env["PYTHONDONTWRITEBYTECODE"] = "1"
    command = [sys.executable, str(adapter), "--model", str(model_path), "--input", str(input_csv), "--output", str(output_csv)]
    try:
        done = subprocess.run(command, cwd=work_dir, env=env, timeout=timeout, check=False,
                              stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)
    except subprocess.TimeoutExpired:
        raise ModelRunError(f"모델 어댑터가 제한 시간({timeout}초)을 넘었습니다.") from None
    if done.returncode != 0:
        # 어댑터 오류 메시지에는 입력 값이 섞일 수 있어 마지막 줄의 예외 종류만 남긴다.
        last = (done.stderr or b"").decode("utf-8", "replace").strip().splitlines()[-1:] or [""]
        kind = last[0].split(":", 1)[0][:80]
        raise ModelRunError(f"모델 어댑터가 실패했습니다 (종료 코드 {done.returncode}, {kind or '오류 정보 없음'}).")


def _conditions(rows, config, labels, preds, min_cell, scores=None) -> tuple[list[dict], bool]:
    conditions, any_withheld = [], False

    def add(name, idx):
        nonlocal any_withheld
        idx = list(idx)
        y = [labels[i] for i in idx]
        p = [preds[i] for i in idx]
        m, w = _compute_metrics(y, p, min_cell)
        any_withheld = any_withheld or w
        if scores is not None:
            # 양성과 음성이 모두 최소 숨김 건수 이상일 때만 AUC를 공개한다.
            pos = sum(y)
            ok = not w and pos >= min_cell and len(y) - pos >= min_cell
            m["auc"] = round(_auc(y, [scores[i] for i in idx]), 4) if ok else None
        conditions.append({"name": name, "n_records": f"<{min_cell}" if len(y) < min_cell else len(y), "metrics": m})

    add("전체", range(len(rows)))
    group_col = config.get("group_col")
    if group_col:
        groups = [str(r.get(group_col)) for r in rows]
        targets = config.get("group_values") or sorted({g for g, r in zip(groups, rows) if r.get(group_col) not in (None, "")})
        for val in targets:
            add(f"{group_col}={val}", [i for i, g in enumerate(groups) if g == str(val)])
    return conditions, any_withheld


def run_model(
    spec_path: str | Path,
    model_config_path: str | Path,
    *,
    file_path: str | None = None,
    repo_root: Path | None = None,
    env: dict[str, str] | None = None,
    command_runner: Callable = subprocess.run,
    issue_number: int | None = None,
    study_id: str | None = None,
    executed_at: str | None = None,
) -> dict:
    """연구자 모델을 실행하고 execution-result 계약 JSON을 반환한다."""
    variables = dict(os.environ if env is None else env)
    repo_root = Path(repo_root or ROOT)
    spec = load(spec_path)
    config = load_model_config(model_config_path, spec)
    adapter = (repo_root / config["adapter"]).resolve()
    if not adapter.is_file():
        raise ModelRunError("모델 어댑터 파일을 찾지 못했습니다.")
    min_cell = int(spec["min_cell_size"])
    sep = next(c for c in spec["columns"] if c["name"] == config["label_col"]).get("multi_value_sep")

    rows = _read_rows(spec, file_path)
    labels = [_is_positive(r.get(config["label_col"]), config["positive_label"], sep) for r in rows]

    base = Path(variables.get("RUNNER_TEMP") or tempfile.gettempdir())
    work_dir = Path(tempfile.mkdtemp(prefix="medical-model-", dir=base))
    try:
        model_path = acquire_artifact(config, work_dir, repo_root=repo_root, env=variables, command_runner=command_runner)
        model_hash = _sha256(model_path)
        input_csv, output_csv = work_dir / "input.csv", work_dir / "predictions.csv"
        _write_input(rows, config["input_columns"], input_csv)
        _run_adapter(adapter, model_path, input_csv, output_csv,
                     int(config.get("timeout_seconds", DEFAULT_TIMEOUT)), work_dir)
        preds, scores = _read_predictions(output_csv, len(rows))
    finally:
        shutil.rmtree(work_dir, ignore_errors=True)

    conditions, withheld = _conditions(rows, config, labels, preds, min_cell, scores)
    art = config["artifact"]
    where = art.get("path") or art["path_var"]
    result = {
        "executed_at": executed_at or datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "status": "completed",
        "disclosure_status": "withheld" if withheld else "publishable",
        "runtime": "github-actions-cpu",
        "model": {
            "name": config["name"],
            "version": config["version"],
            "is_substitute": False,
            "weights_source": f"{art['source']}:{where} sha256={model_hash}",
        },
        "suppressed_below": min_cell,
        "delivery": "artifact",
        "conditions": conditions,
        "limitations": [
            "연구자가 제공한 모델을 승인된 데이터에 그대로 적용한 결과이며, 모델의 학습 과정과 외부 타당성은 이 실행에서 검증하지 않습니다.",
            "관측된 그룹 간 차이를 인과 효과로 단정할 수 없으며 실제 진료 판단에 사용할 수 없습니다.",
        ],
    }
    if issue_number is not None:
        result["issue_number"] = issue_number
    if study_id:
        result["study_id"] = study_id
    return result


def main(argv: list[str] | None = None) -> None:
    p = argparse.ArgumentParser(description="연구자 지참 모델 실행기")
    sub = p.add_subparsers(dest="action", required=True)
    check = sub.add_parser("check", help="model.json과 데이터 설명서만 검사")
    run = sub.add_parser("run", help="모델을 실행하고 execution-result를 기록")
    for sp in (check, run):
        sp.add_argument("--spec", default="data/data-source.json")
        sp.add_argument("--model", default="research/model/model.json")
    run.add_argument("--file", default=None)
    run.add_argument("--issue-number", type=int, default=None)
    run.add_argument("--study-id", default=None)
    run.add_argument("--out", required=True)
    args = p.parse_args(argv)
    try:
        if args.action == "check":
            load_model_config(args.model, load(args.spec))
            print(f"OK {args.model}")
            return
        result = run_model(args.spec, args.model, file_path=args.file or None,
                           issue_number=args.issue_number, study_id=args.study_id)
    except (ModelRunError, SpecError, OSError, ValueError) as error:
        p.exit(1, f"모델 실행 실패: {error}\n")
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"OK {out} (status={result['status']}, disclosure={result['disclosure_status']})")


if __name__ == "__main__":
    main()
