import json
import shutil
import subprocess
from pathlib import Path

import pytest

from harness import model_runner
from harness.demo_model.baseline import run_demo_baseline
from harness.model_runner import ModelRunError, load_model_config, run_model

ROOT = Path(__file__).resolve().parents[2]
FIXTURES = Path(__file__).parent / "fixtures"
SPEC = FIXTURES / "tiny-source.json"
DATA = FIXTURES / "tiny.csv"
EXAMPLE = ROOT / "harness" / "examples" / "external-zeror"


def _repo(tmp_path: Path, *, positive: bool = True, edit=None, adapter: str | None = None) -> tuple[Path, Path]:
    """예시 모델을 research/model/로 복사한 가짜 저장소를 만든다."""
    repo = tmp_path / "repo"
    model_dir = repo / "research" / "model"
    model_dir.mkdir(parents=True)
    shutil.copy(EXAMPLE / "predict.py", model_dir / "predict.py")
    if adapter is not None:
        (model_dir / "predict.py").write_text(adapter, encoding="utf-8")
    (model_dir / "zeror-model.json").write_text(json.dumps({"positive": positive}), encoding="utf-8")
    config = json.loads((EXAMPLE / "model.json").read_text(encoding="utf-8"))
    if edit:
        edit(config)
    (model_dir / "model.json").write_text(json.dumps(config, ensure_ascii=False), encoding="utf-8")
    return repo, model_dir / "model.json"


def _env(tmp_path: Path) -> dict[str, str]:
    temp = tmp_path / "runner-temp"
    temp.mkdir(exist_ok=True)
    return {"RUNNER_TEMP": str(temp)}


def test_external_zeror_matches_builtin_baseline(tmp_path):
    builtin = run_demo_baseline(SPEC, label_col="complication", positive_label="none",
                                group_col="sex", file_path=str(DATA), executed_at="t")
    labels = [r.split(",")[4] == "none" for r in DATA.read_text(encoding="utf-8").splitlines()[1:]]
    majority = sum(labels) * 2 >= len(labels)
    repo, config = _repo(tmp_path, positive=majority)
    env = _env(tmp_path)

    result = run_model(SPEC, config, file_path=str(DATA), repo_root=repo, env=env, executed_at="t")

    assert result["conditions"] == builtin["conditions"]
    assert result["disclosure_status"] == builtin["disclosure_status"]
    assert result["model"]["is_substitute"] is False
    assert "sha256=" in result["model"]["weights_source"]
    assert list(Path(env["RUNNER_TEMP"]).iterdir()) == []


def test_result_matches_execution_result_schema(tmp_path):
    import jsonschema
    schema = json.loads((ROOT / "harness" / "contracts" / "execution-result.schema.json").read_text(encoding="utf-8"))
    repo, config = _repo(tmp_path)
    result = run_model(SPEC, config, file_path=str(DATA), repo_root=repo, env=_env(tmp_path), issue_number=7)
    jsonschema.Draft202012Validator(schema).validate(result)


def test_adapter_never_receives_label_or_identifiers(tmp_path):
    spy = (
        "import argparse, csv, json\n"
        "p = argparse.ArgumentParser(); [p.add_argument(a) for a in ('--model', '--input', '--output')]\n"
        "a = p.parse_args()\n"
        "rows = list(csv.DictReader(open(a.input, encoding='utf-8')))\n"
        "assert set(rows[0]) == {'row_id', 'sex', 'age', 'surgery_type'}, rows[0].keys()\n"
        "w = csv.writer(open(a.output, 'w', encoding='utf-8', newline='')); w.writerow(['row_id', 'prediction'])\n"
        "[w.writerow([r['row_id'], 0]) for r in rows]\n"
    )
    repo, config = _repo(tmp_path, adapter=spy)
    result = run_model(SPEC, config, file_path=str(DATA), repo_root=repo, env=_env(tmp_path))
    assert result["status"] == "completed"


@pytest.mark.parametrize("column", ["complication", "subject_id", "op_note"])
def test_label_identifier_and_free_text_cannot_be_inputs(tmp_path, column):
    repo, config = _repo(tmp_path, edit=lambda c: c["input_columns"].append(column))
    with pytest.raises(ModelRunError):
        load_model_config(config, json.loads(SPEC.read_text(encoding="utf-8")))


def test_pickle_artifact_is_rejected(tmp_path):
    def edit(c):
        c["artifact"]["path"] = "research/model/model.pkl"
    repo, config = _repo(tmp_path, edit=edit)
    (repo / "research" / "model" / "model.pkl").write_bytes(b"x")
    with pytest.raises(ModelRunError, match="pickle"):
        run_model(SPEC, config, file_path=str(DATA), repo_root=repo, env=_env(tmp_path))


def test_block_integrity_mismatch_stops(tmp_path):
    def edit(c):
        c["artifact"].update(integrity="block", sha256="0" * 64)
    repo, config = _repo(tmp_path, edit=edit)
    env = _env(tmp_path)
    with pytest.raises(ModelRunError, match="해시"):
        run_model(SPEC, config, file_path=str(DATA), repo_root=repo, env=env)
    assert list(Path(env["RUNNER_TEMP"]).iterdir()) == []


def test_block_integrity_without_hash_fails_schema(tmp_path):
    repo, config = _repo(tmp_path, edit=lambda c: c["artifact"].update(integrity="block"))
    with pytest.raises(ModelRunError, match="형식 오류"):
        load_model_config(config, json.loads(SPEC.read_text(encoding="utf-8")))


@pytest.mark.parametrize("body", [
    "row_id,prediction\n0,1\n",
    "row_id,prediction\n" + "".join(f"{i},2\n" for i in range(8)),
    "row_id,prediction,label\n" + "".join(f"{i},1,x\n" for i in range(8)),
])
def test_bad_predictions_are_rejected(tmp_path, body):
    adapter = (
        "import argparse\n"
        "p = argparse.ArgumentParser(); [p.add_argument(a) for a in ('--model', '--input', '--output')]\n"
        f"open(p.parse_args().output, 'w').write({body!r})\n"
    )
    repo, config = _repo(tmp_path, adapter=adapter)
    with pytest.raises(ModelRunError):
        run_model(SPEC, config, file_path=str(DATA), repo_root=repo, env=_env(tmp_path))


def test_adapter_failure_does_not_leak_message(tmp_path):
    adapter = "raise ValueError('S01 secret value')\n"
    repo, config = _repo(tmp_path, adapter=adapter)
    with pytest.raises(ModelRunError) as info:
        run_model(SPEC, config, file_path=str(DATA), repo_root=repo, env=_env(tmp_path))
    assert "S01" not in str(info.value)


def test_azure_model_download_is_used_and_cleaned(tmp_path):
    def edit(c):
        c["artifact"] = {"source": "azure-blob", "path_var": "MODEL_STORAGE_PATH", "format": "json"}
    repo, config = _repo(tmp_path, edit=edit)
    env = _env(tmp_path) | {
        "DATA_STORAGE_ACCOUNT": "acct", "DATA_STORAGE_CONTAINER": "box", "MODEL_STORAGE_PATH": "models/zeror.json",
    }
    calls = []

    def fake_az(command, **kwargs):
        calls.append(command)
        target = Path(command[command.index("--file") + 1])
        target.write_text(json.dumps({"positive": True}), encoding="utf-8")
        return subprocess.CompletedProcess(command, 0)

    result = run_model(SPEC, config, file_path=str(DATA), repo_root=repo, env=env, command_runner=fake_az)

    assert calls and calls[0][:4] == ["az", "storage", "blob", "download"]
    assert "--auth-mode" in calls[0] and "models/zeror.json" in calls[0]
    assert result["model"]["weights_source"].startswith("azure-blob:MODEL_STORAGE_PATH sha256=")
    assert list(Path(env["RUNNER_TEMP"]).iterdir()) == []


def test_azure_model_missing_variables(tmp_path):
    def edit(c):
        c["artifact"] = {"source": "azure-blob", "path_var": "MODEL_STORAGE_PATH", "format": "json"}
    repo, config = _repo(tmp_path, edit=edit)
    with pytest.raises(ModelRunError, match="MODEL_STORAGE_PATH"):
        run_model(SPEC, config, file_path=str(DATA), repo_root=repo, env=_env(tmp_path))


def test_self_hosted_model_must_be_outside_workspace(tmp_path):
    def edit(c):
        c["artifact"] = {"source": "self-hosted-file", "path_var": "MODEL_LOCAL_PATH", "format": "json"}
    repo, config = _repo(tmp_path, edit=edit)
    inside = repo / "research" / "model" / "zeror-model.json"
    env = _env(tmp_path) | {"MODEL_LOCAL_PATH": str(inside), "GITHUB_WORKSPACE": str(repo)}
    with pytest.raises(ModelRunError, match="작업 폴더 밖"):
        run_model(SPEC, config, file_path=str(DATA), repo_root=repo, env=env)

    outside = tmp_path / "secure" / "zeror.json"
    outside.parent.mkdir()
    outside.write_text(json.dumps({"positive": False}), encoding="utf-8")
    env["MODEL_LOCAL_PATH"] = str(outside)
    result = run_model(SPEC, config, file_path=str(DATA), repo_root=repo, env=env)
    assert result["model"]["weights_source"].startswith("self-hosted-file:MODEL_LOCAL_PATH")


def _score_adapter(score_expr: str) -> str:
    pred = "1 if s >= 0.5 else 0" if score_expr.startswith("[") else "1"
    return (
        "import argparse, csv\n"
        "p = argparse.ArgumentParser(); [p.add_argument(a) for a in ('--model', '--input', '--output')]\n"
        "a = p.parse_args()\n"
        "rows = list(csv.DictReader(open(a.input, encoding='utf-8')))\n"
        "w = csv.writer(open(a.output, 'w', encoding='utf-8', newline='')); w.writerow(['row_id', 'prediction', 'score'])\n"
        "for r in rows:\n"
        f"    i = int(r['row_id']); s = {score_expr}\n"
        f"    w.writerow([i, {pred}, s])\n"
    )


def _brute_auc(labels, scores):
    pairs = [(p, n) for p, yp in zip(scores, labels) if yp for n, yn in zip(scores, labels) if not yn]
    return sum(1.0 if p > n else 0.5 if p == n else 0.0 for p, n in pairs) / len(pairs)


def test_score_column_adds_auc_unless_one_class_is_missing(tmp_path):
    repo, config = _repo(tmp_path, adapter=_score_adapter("[0.9, 0.2, 0.9, 0.4, 0.1, 0.7, 0.3, 0.6][i]"))
    result = run_model(SPEC, config, file_path=str(DATA), repo_root=repo, env=_env(tmp_path))

    rows = [r.split(",") for r in DATA.read_text(encoding="utf-8").splitlines()[1:]]
    scores = [0.9, 0.2, 0.9, 0.4, 0.1, 0.7, 0.3, 0.6]
    labels = [r[4] == "none" for r in rows]
    overall = result["conditions"][0]["metrics"]
    assert overall["auc"] == round(_brute_auc(labels, scores), 4)
    for cond in result["conditions"][1:]:
        sex = cond["name"].split("=")[1]
        y = [lab for lab, r in zip(labels, rows) if r[1] == sex]
        if min(sum(y), len(y) - sum(y)) == 0:
            assert cond["metrics"]["auc"] is None
        else:
            s = [sc for sc, r in zip(scores, rows) if r[1] == sex]
            assert cond["metrics"]["auc"] == round(_brute_auc(y, s), 4)


def test_without_score_auc_is_left_out(tmp_path):
    repo, config = _repo(tmp_path)
    result = run_model(SPEC, config, file_path=str(DATA), repo_root=repo, env=_env(tmp_path))
    assert all("auc" not in c["metrics"] for c in result["conditions"])


@pytest.mark.parametrize("expr", ["1.5", "'abc'", "''"])
def test_bad_score_is_rejected(tmp_path, expr):
    repo, config = _repo(tmp_path, adapter=_score_adapter(expr))
    with pytest.raises(ModelRunError):
        run_model(SPEC, config, file_path=str(DATA), repo_root=repo, env=_env(tmp_path))


def test_cli_check_and_run(tmp_path, monkeypatch, capsys):
    repo, config = _repo(tmp_path)
    monkeypatch.setattr(model_runner, "ROOT", repo)
    monkeypatch.setenv("RUNNER_TEMP", _env(tmp_path)["RUNNER_TEMP"])
    model_runner.main(["check", "--spec", str(SPEC), "--model", str(config)])
    out = tmp_path / "out" / "execution-result.json"
    model_runner.main(["run", "--spec", str(SPEC), "--model", str(config), "--file", str(DATA),
                       "--issue-number", "3", "--out", str(out)])
    assert json.loads(out.read_text(encoding="utf-8"))["issue_number"] == 3
    assert capsys.readouterr().out.count("OK") == 2
