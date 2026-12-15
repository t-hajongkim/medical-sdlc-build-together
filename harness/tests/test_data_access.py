import hashlib
import json
import subprocess

import pytest

from harness.data_access import DataAccessError, acquire_data_file, cleanup_data_file
from harness.tests.conftest import ROOT


def _write_spec(tmp_path, source_type, *, sha256=None):
    spec = json.loads((ROOT / "harness/tests/fixtures/tiny-source.json").read_text(encoding="utf-8"))
    spec["type"] = source_type
    spec["sha256"] = sha256 or "0" * 64
    if source_type == "self-hosted-file":
        spec["location"] = {"path_var": "DATA_LOCAL_PATH"}
    path = tmp_path / "source.json"
    path.write_text(json.dumps(spec), encoding="utf-8")
    return path


def test_self_hosted_csv_is_used_in_place_outside_workspace(tmp_path):
    source = tmp_path / "approved" / "synthetic.csv"
    source.parent.mkdir()
    source.write_text("subject_id,sex\nSYN-1,F\n", encoding="utf-8")
    spec = _write_spec(tmp_path, "self-hosted-file", sha256=hashlib.sha256(source.read_bytes()).hexdigest())
    workspace = tmp_path / "workspace"
    workspace.mkdir()

    result = acquire_data_file(spec, env={"DATA_LOCAL_PATH": str(source), "GITHUB_WORKSPACE": str(workspace)})
    assert result == str(source.resolve())
    assert source.read_text(encoding="utf-8") == "subject_id,sex\nSYN-1,F\n"
    cleanup_data_file(spec, env={"DATA_LOCAL_PATH": str(source)})
    assert source.is_file()


def test_self_hosted_csv_rejects_file_inside_checkout_and_missing_file(tmp_path):
    spec = _write_spec(tmp_path, "self-hosted-file")
    workspace = tmp_path / "workspace"
    workspace.mkdir()
    in_repo = workspace / "data.csv"
    in_repo.write_text("subject_id\nSYN-1\n", encoding="utf-8")
    with pytest.raises(DataAccessError, match="작업 폴더 밖"):
        acquire_data_file(spec, env={"DATA_LOCAL_PATH": str(in_repo), "GITHUB_WORKSPACE": str(workspace)})
    with pytest.raises(DataAccessError, match="찾지 못했습니다"):
        acquire_data_file(spec, env={"DATA_LOCAL_PATH": str(tmp_path / "missing.csv")})
    with pytest.raises(DataAccessError, match="경로가 올바르지 않습니다"):
        acquire_data_file(spec, env={"DATA_LOCAL_PATH": str(in_repo) + "\nGITHUB_OUTPUT=bad"})


def test_azure_blob_download_uses_oidc_cli_auth_and_cleanup(tmp_path):
    temp = tmp_path / "runner-temp"
    temp.mkdir()
    spec = _write_spec(tmp_path, "azure-blob")
    env = {
        "DATA_STORAGE_ACCOUNT": "syntheticaccount",
        "DATA_STORAGE_CONTAINER": "synthetic-container",
        "DATA_STORAGE_PATH": "fixtures/synthetic.csv",
        "RUNNER_TEMP": str(temp),
        "GITHUB_RUN_ID": "123",
        "GITHUB_RUN_ATTEMPT": "2",
    }

    def fake_download(command, **kwargs):
        assert command[0:4] == ["az", "storage", "blob", "download"]
        assert command[command.index("--auth-mode") + 1] == "login"
        assert kwargs["stdout"] == subprocess.DEVNULL
        assert kwargs["stderr"] == subprocess.DEVNULL
        output = command[command.index("--file") + 1]
        with open(output, "w", encoding="utf-8") as handle:
            handle.write("subject_id,sex\nSYN-1,F\n")
        return subprocess.CompletedProcess(command, 0)

    path = acquire_data_file(spec, env=env, command_runner=fake_download)
    assert path == str(temp / "medical-data-123-2.csv")
    assert (temp / "medical-data-123-2.csv").is_file()
    cleanup_data_file(spec, env=env)
    assert not (temp / "medical-data-123-2.csv").exists()


def test_azure_blob_failed_download_removes_partial_file(tmp_path):
    temp = tmp_path / "runner-temp"
    temp.mkdir()
    spec = _write_spec(tmp_path, "azure-blob")
    env = {
        "DATA_STORAGE_ACCOUNT": "syntheticaccount",
        "DATA_STORAGE_CONTAINER": "synthetic-container",
        "DATA_STORAGE_PATH": "fixtures/synthetic.csv",
        "RUNNER_TEMP": str(temp),
        "GITHUB_RUN_ID": "123",
        "GITHUB_RUN_ATTEMPT": "1",
    }

    def failed_download(command, **kwargs):
        output = command[command.index("--file") + 1]
        with open(output, "w", encoding="utf-8") as handle:
            handle.write("partial")
        return subprocess.CompletedProcess(command, 1)

    with pytest.raises(DataAccessError, match="가져오지 못했습니다"):
        acquire_data_file(spec, env=env, command_runner=failed_download)
    assert not (temp / "medical-data-123-1.csv").exists()


def test_demo_source_does_not_create_file(tmp_path):
    spec = ROOT / "data" / "demo" / "data-source.json"
    assert acquire_data_file(spec, env={}) == ""
    cleanup_data_file(spec, env={})
