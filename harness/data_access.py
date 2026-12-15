"""승인된 CSV를 내부 러너에서 읽거나 Azure Blob에서 임시로 받는다."""
import argparse
import os
import re
import subprocess
from pathlib import Path
from typing import Callable

from harness.core.spec import SpecError, load

RUN_ID_PATTERN = re.compile(r"^[0-9]+$")


class DataAccessError(Exception):
    """승인된 데이터 파일을 안전하게 준비하거나 정리하지 못함."""


def _run_identity(env: dict[str, str]) -> tuple[str, str]:
    run_id = env.get("GITHUB_RUN_ID", "")
    attempt = env.get("GITHUB_RUN_ATTEMPT", "")
    if not RUN_ID_PATTERN.fullmatch(run_id) or not RUN_ID_PATTERN.fullmatch(attempt):
        raise DataAccessError("실행 식별자가 없어 임시 데이터 파일을 안전하게 정할 수 없습니다.")
    return run_id, attempt


def _azure_destination(env: dict[str, str]) -> Path:
    run_id, attempt = _run_identity(env)
    temp = Path(env.get("RUNNER_TEMP", ""))
    if not temp.is_absolute() or not temp.is_dir():
        raise DataAccessError("러너 임시 폴더를 사용할 수 없습니다.")
    return temp.resolve() / f"medical-data-{run_id}-{attempt}.csv"


def acquire_data_file(
    spec_path: str | Path,
    *,
    env: dict[str, str] | None = None,
    command_runner: Callable = subprocess.run,
) -> str:
    """설명서가 지정한 CSV를 준비한다. 실제 열 값은 로그나 반환값에 포함하지 않는다."""
    variables = dict(os.environ if env is None else env)
    spec = load(spec_path)

    if spec["type"] == "demo-postgres":
        return ""

    if spec["format"] != "csv":
        raise DataAccessError("현재 안전 연결은 CSV 파일만 지원합니다.")

    if spec["type"] == "self-hosted-file":
        raw_path = variables.get(spec["location"]["path_var"], "")
        if "\n" in raw_path or "\r" in raw_path:
            raise DataAccessError("내부 러너 데이터 경로가 올바르지 않습니다.")
        source = Path(raw_path)
        if not source.is_absolute() or not source.is_file() or source.suffix.lower() != ".csv":
            raise DataAccessError("내부 러너의 DATA_LOCAL_PATH에서 승인된 CSV 파일을 찾지 못했습니다.")
        workspace_value = variables.get("GITHUB_WORKSPACE")
        if workspace_value:
            workspace = Path(workspace_value).resolve()
            resolved = source.resolve()
            if resolved == workspace or workspace in resolved.parents:
                raise DataAccessError("원본 CSV는 Git 저장소 작업 폴더 밖에 있어야 합니다.")
        return str(source.resolve())

    if spec["type"] == "azure-blob":
        required = ("DATA_STORAGE_ACCOUNT", "DATA_STORAGE_CONTAINER", "DATA_STORAGE_PATH")
        missing = [key for key in required if not variables.get(key, "").strip()]
        if missing:
            raise DataAccessError("Azure Blob 위치 설정이 빠졌습니다: " + ", ".join(missing))
        target = _azure_destination(variables)
        if target.is_symlink() or target.is_file():
            target.unlink()
        command = [
            "az", "storage", "blob", "download",
            "--account-name", variables["DATA_STORAGE_ACCOUNT"],
            "--container-name", variables["DATA_STORAGE_CONTAINER"],
            "--name", variables["DATA_STORAGE_PATH"],
            "--file", str(target),
            "--auth-mode", "login",
            "--only-show-errors",
        ]
        try:
            completed = command_runner(
                command,
                check=False,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
            )
        except OSError:
            target.unlink(missing_ok=True)
            raise DataAccessError("Azure CLI를 실행할 수 없습니다. Azure 로그인 단계를 확인하세요.") from None
        if completed.returncode != 0 or not target.is_file() or target.stat().st_size == 0:
            target.unlink(missing_ok=True)
            raise DataAccessError("Azure Blob CSV를 임시 폴더로 가져오지 못했습니다.")
        return str(target)

    raise DataAccessError("지원하지 않는 데이터 원천입니다.")


def cleanup_data_file(
    spec_path: str | Path,
    *,
    env: dict[str, str] | None = None,
) -> None:
    """이번 실행이 Azure에서 받은 파일만 삭제한다. 내부 원본 파일은 삭제하지 않는다."""
    variables = dict(os.environ if env is None else env)
    spec = load(spec_path)
    if spec["type"] != "azure-blob":
        return
    target = _azure_destination(variables)
    temp = Path(variables["RUNNER_TEMP"]).resolve()
    if target.parent != temp or not target.name.startswith("medical-data-"):
        raise DataAccessError("임시 파일 경로가 예상 범위와 다릅니다.")
    if target.is_symlink() or target.is_file():
        target.unlink()


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description="승인된 데이터 파일을 안전하게 준비하거나 정리합니다.")
    sub = parser.add_subparsers(dest="action", required=True)
    acquire = sub.add_parser("acquire")
    acquire.add_argument("--spec", default="data/data-source.json")
    cleanup = sub.add_parser("cleanup")
    cleanup.add_argument("--spec", default="data/data-source.json")
    args = parser.parse_args(argv)
    try:
        if args.action == "acquire":
            path = acquire_data_file(args.spec)
            output = os.environ.get("GITHUB_OUTPUT")
            if not output:
                raise DataAccessError("Actions 출력 경로가 없습니다.")
            with open(output, "a", encoding="utf-8") as handle:
                handle.write(f"file={path}\n")
        else:
            cleanup_data_file(args.spec)
    except (DataAccessError, SpecError, OSError, ValueError) as error:
        parser.exit(1, f"데이터 연결 실패: {error}\n")


if __name__ == "__main__":
    main()
