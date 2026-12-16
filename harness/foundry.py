"""Azure Foundry GPU 배포의 선언 정보만 대조한다. 네트워크 호출은 하지 않는다."""
import argparse
import json
import os
import re
import sys

from harness.core.spec import SpecError, load

TARGET = "azure-ai-foundry"
FIELDS = {"deployment", "model", "version", "gpu", "invoke_allowed", "transfer_approved", "inputs", "output"}


def require_executable(fixed: dict) -> None:
    if fixed.get("target") == TARGET:
        raise ValueError("Azure Foundry GPU는 준비 점검만 지원합니다. 호출 기능이 없어 조립과 분석을 "
                         "보류합니다. Builder에서 지원 방식을 다시 선택하고 변경 계획을 승인하세요.")


def preflight(fixed: dict, settings: dict, spec: dict) -> dict:
    if (not isinstance(fixed, dict) or fixed.get("target") != TARGET
            or not isinstance(settings, dict) or set(settings) != FIELDS):
        raise ValueError("Foundry 실행 환경과 배포 확인 항목을 확인하세요.")
    for key, label in (("gpu", "GPU 배포"), ("invoke_allowed", "호출 권한"),
                       ("transfer_approved", "기관의 외부 처리 승인")):
        if settings[key] is not True:
            raise ValueError(f"{label} 확인이 필요합니다. 준비되지 않았다면 다른 방식을 선택하세요.")
    if (not all(isinstance(settings[k], str) and re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._-]{0,127}", settings[k])
                for k in ("deployment", "model", "version"))
            or (fixed.get("name"), fixed.get("version")) != (settings["model"], settings["version"])):
        raise ValueError("배포 이름과 선택한 모델명, 고정 버전을 대조하세요.")
    columns = {c["name"]: c["type"] for c in spec["columns"]
               if c["role"] in ("subgroup", "other") and c["type"] in ("integer", "number", "boolean")}
    inputs = settings["inputs"]
    if (not isinstance(inputs, dict) or not inputs
            or any(k not in columns or columns[k] != v for k, v in inputs.items())
            or settings["output"] not in ("binary", "binary_with_score")):
        raise ValueError("승인된 수치 또는 참거짓 입력 열과 이진 예측 출력 형식을 확인하세요.")
    if not re.fullmatch(r"https://[a-z0-9-]+\.[a-z0-9-]+\.inference\.ml\.azure\.com/score/?",
                        os.environ.get("AZURE_FOUNDRY_ENDPOINT", "")):
        raise ValueError("관리자에게 Azure 관리형 온라인 배포의 HTTPS 호출 주소 설정을 확인하세요.")
    return {"configuration": "checked", "executable": False}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.parse_args()
    try:
        request = json.load(sys.stdin)
        if not isinstance(request, dict) or set(request) != {"fixed_model", "foundry"}:
            parser.error("fixed_model과 foundry 선언만 입력하세요.")
        print(json.dumps(preflight(request["fixed_model"], request["foundry"], load("data/data-source.json"))))
    except (ValueError, OSError, SpecError) as error:
        parser.error(str(error))
