"""D-041: 고정한 TorchXRayVision 가중치와 내장 데모 전용 CPU 실행기."""
import argparse
import hashlib
import io
import json
import os
import pickletools
import struct
import sys
import urllib.request
from datetime import datetime, timezone
from importlib import import_module
from pathlib import Path

from harness.core.sources import open_source
from harness.core.spec import load
from harness.demo_model.baseline import _age_band

NAME = "densenet121-res224-all"
REVISION = "588eadcc6a744da71f8dce768bc974ec629443f5"
SHA256 = "56524913dd16a906422e8d8b66a7a5c46be1d82eb7ac012d8103776f1aa68899"
URL = f"https://huggingface.co/torchxrayvision/{NAME}/resolve/{REVISION}/model.pt"
MODEL = {"name": NAME, "version": REVISION, "weights_source": f"{URL} sha256:{SHA256}", "is_substitute": True}
PROFILE = Path("research/analysis/_profile/data-profile.json")
DEMO = "ghcr.io/hy2219/medical-sdlc-db@sha256:62c601ebdbdba9e30d50f30f92eab9b70242f9a16e4808e7cdba8f496dbbb010"
FINDINGS = ("Atelectasis", "Consolidation", "Infiltration", "Pneumothorax", "Edema", "Emphysema",
            "Fibrosis", "Effusion", "Pneumonia", "Pleural_Thickening", "Cardiomegaly", "Nodule",
            "Mass", "Hernia", "Lung Lesion", "Fracture", "Lung Opacity", "Enlarged Cardiomediastinum")
THRESHOLDS = (0.07422872, 0.038290843, 0.09814756, 0.0098118475, 0.023601074, 0.0022490358,
              0.010060724, 0.103246614, 0.056810737, 0.026791653, 0.050318155, 0.023985857,
              0.01939503, 0.042889766, 0.053369623, 0.035975814, 0.20204692, 0.05015312)
KEYS = tuple("mean_score_" + name.replace(" ", "_") for name in FINDINGS)
LIMITS = [
    "18개 소견별 영상 평균 점수(0~1)입니다. 질환 확률, 유병률, 진단, 정확도나 논문 재현 결과가 아닙니다.",
    "NIH 등 학습 자료와 중복 가능성이 있고 반복 촬영이 포함됩니다. 독립 검증이나 임상 판단에 쓰지 마세요.",
    "데모 라벨과 18개 출력이 일치하지 않아 정답과 비교하지 않습니다. 2장 미만의 그룹은 점수를 표시하지 않습니다.",
]
RESELECT = "준비 조건을 확인하거나 Builder에서 다른 방식을 직접 선택하세요. 자동 대체하지 않습니다."


def check_inputs(root: Path) -> int:
    spec = load(root / "data/data-source.json")
    columns = {c["name"]: c for c in spec["columns"]}
    if (spec.get("demo") != {"image": DEMO, "view": "llm.hospital"}
            or spec != load(root / "data/demo/data-source.json")
            or columns.get("image_data", {}).get("type") != "binary"
            or columns["image_data"]["role"] != "image"):
        raise ValueError("제공 DB의 흉부 X선 영상만 지원합니다. " + RESELECT)
    if not (root / PROFILE).is_file():
        raise ValueError("영상이 있는 승인 요약표가 필요합니다. " + RESELECT)
    profile = json.loads((root / PROFILE).read_text(encoding="utf-8"))
    fields = {c["name"]: c for c in profile["columns"]}
    image, views = fields.get("image_data", {}), fields.get("view_position", {})
    counts = views.get("distribution", {})
    if (profile["source"] != "demo-postgres:llm.hospital" or profile["record_unit"] != spec["record_unit"]
            or image.get("role") != "image" or image.get("withheld") != "image" or image.get("missing_rate") != 0
            or views.get("role") != "subgroup" or views.get("missing_rate") != 0 or not set(counts) <= {"AP", "PA"}
            or any(type(n) is not int or n < 0 for n in counts.values())
            or profile["n_records"] < 2 or sum(counts.values()) != profile["n_records"]):
        raise ValueError("승인 요약표에서 누락 없는 정면 흉부 X선 영상을 확인하지 못했습니다. " + RESELECT)
    return profile["n_records"]


def _storage_ids(stream: io.BytesIO) -> list[str]:
    return [value for op, value, _ in pickletools.genops(stream) if op.name == "BINUNICODE" and value.isdecimal()]


def load_network(blob: bytes):
    if hashlib.sha256(blob).hexdigest() != SHA256 or sys.byteorder != "little":
        raise ValueError("가중치 SHA-256 또는 CPU 형식이 다릅니다. " + RESELECT)
    import torch
    from torchvision.models import densenet121

    torch.set_num_threads(min(4, os.cpu_count() or 1))
    net = densenet121(weights=None, num_classes=len(FINDINGS))
    net.features.conv0 = torch.nn.Conv2d(1, 64, 7, stride=2, padding=3, bias=False)
    # 이 해시의 구형 파일은 모듈 전체를 담는다. 객체를 역직렬화하지 않고
    # 등록 순서의 저장소 번호와 디스크 순서만 읽어 연속 텐서를 직접 복사한다.
    stream = io.BytesIO(blob)
    for _ in range(3):
        _storage_ids(stream)
    ordered, on_disk = _storage_ids(stream), _storage_ids(stream)
    state = net.state_dict()
    if len(set(ordered)) != len(state) or set(ordered) != set(on_disk) or len(on_disk) != len(state):
        raise ValueError("가중치 저장소 구성이 다릅니다.")
    tensors = dict(zip(ordered, state.values(), strict=True))
    for key in on_disk:
        tensor = tensors[key]
        size, = struct.unpack("<Q", stream.read(8))
        if size != tensor.numel():
            raise ValueError("가중치 크기가 다릅니다.")
        data = bytearray(stream.read(size * tensor.element_size()))
        tensor.copy_(torch.frombuffer(data, dtype=tensor.dtype).view_as(tensor))
    if stream.read(1):
        raise ValueError("가중치 파일 형식이 다릅니다.")
    return net.eval()


def pixels(blob: bytes):
    import torch
    from PIL import Image

    prepare_png = import_module("data.container-example.images").prepare_png
    with Image.open(io.BytesIO(prepare_png(blob))) as image:
        if image.size != (1024, 1024):
            raise ValueError("제공 DB의 1024×1024 흉부 영상 형식이 아닙니다.")
        low, high = image.getextrema()
        if low == high:
            raise ValueError("제공 DB의 1024×1024 흉부 영상 형식이 아니거나 빈 영상입니다.")
        raw = torch.frombuffer(bytearray(image.tobytes()), dtype=torch.uint8).reshape(1, 1, 1024, 1024)
    return torch.nn.functional.interpolate(raw.float().div(255).mul(2048).sub(1024),
                                           size=(224, 224), mode="bilinear", align_corners=False, antialias=True)


def score(net, blob: bytes) -> list[float]:
    import torch

    with torch.inference_mode():
        logits = net(pixels(blob))
        if logits.shape != (1, len(KEYS)) or not torch.isfinite(logits).all():
            raise ValueError("소견별 모델 출력이 올바르지 않습니다.")
        x = logits[0].sigmoid()
        t = torch.tensor(THRESHOLDS)
        return torch.where(x < t, x / (2 * t), 1 - (1 - x) / (2 * (1 - t))).tolist()


def aggregate(rows, predict, column: str, groups: tuple[str, ...], expected: int) -> list[dict]:
    totals = {key: [0.0] * len(KEYS) for key in (None, *groups)}
    counts = dict.fromkeys(totals, 0)
    for blob, view, value in rows:
        if not blob or view not in ("AP", "PA"):
            raise ValueError("정면 영상이 누락됐거나 촬영 방향이 맞지 않습니다.")
        scores = predict(blob)
        group = _age_band(value) if column == "age" else value
        for key in ([None, group] if group in groups else [None]):
            counts[key] += 1
            for i, val in enumerate(scores):
                totals[key][i] += val
    if counts[None] != expected:
        raise ValueError("승인 요약표와 영상 수가 다릅니다.")
    return [{"name": "전체" if key is None else f"{column}={key}", "n_records": n,
             "metrics": {k: round(v / n, 6) if n >= 2 else None for k, v in zip(KEYS, totals[key], strict=True)}}
            for key, n in counts.items()]


def verify_dense(plan: dict, analysis: dict, execution: dict) -> None:
    comp, = plan["comparisons"]
    query, = analysis["query_results"]
    counts = {row["comparison_group"]: row["n_records"] for row in query["rows"]}
    items = execution["conditions"]
    expected = ["전체", *(f"{comp['column']}={g}" for g in comp["values"])]
    if (execution["model"] != MODEL or execution["runtime"] != "github-actions-cpu"
            or execution["status"] != "completed" or execution["disclosure_status"] != "publishable"
            or execution["issue_number"] != plan["issue_number"]
            or plan["planned_model"] != {"name": NAME, "runtime": "github-actions-cpu", "is_substitute": True}
            or execution["limitations"] != LIMITS or execution["delivery"] != "artifact"
            or [c["name"] for c in items] != expected or not counts or len(counts) != len(query["rows"])
            or any(type(c["n_records"]) is not int or c["n_records"] < 0 for c in items)
            or not counts.keys() <= set(comp["values"]) or items[0]["n_records"] < max(2, sum(counts.values()))
            or (comp["column"] == "view_position" and items[0]["n_records"] != sum(counts.values()))
            or [c["n_records"] for c in items[1:]] != [counts.get(g, 0) for g in comp["values"]]):
        raise ValueError("승인 모델, 소견별 결과 또는 그룹별 영상 수가 다릅니다.")
    for item in items:
        if set(item["metrics"]) != set(KEYS) or any(
                (v is not None if item["n_records"] < 2 else type(v) not in (float, int) or not 0 <= v <= 1)
                for v in item["metrics"].values()):
            raise ValueError("허용한 소견별 평균 점수만 표시할 수 있습니다.")
    if sum(counts.values()) == items[0]["n_records"] and 1 not in counts.values():
        for key, mean in items[0]["metrics"].items():
            total = sum((c["metrics"][key] or 0) * c["n_records"] for c in items[1:])
            if abs(total / items[0]["n_records"] - mean) > 1.01e-6:
                raise ValueError("그룹별 평균 점수와 전체 평균 점수가 일치하지 않습니다.")


def run(preset: str, output: Path, weights: Path) -> None:
    from harness.demo_model.prepare_build import PRESETS

    _, column, groups = PRESETS[preset]
    expected = check_inputs(Path.cwd())
    if not weights.is_file() or weights.stat().st_size != 28382008:
        raise ValueError("가중치 파일이 없거나 크기가 다릅니다.")
    net = load_network(weights.read_bytes())
    source = open_source(load("data/data-source.json"))
    try:
        with source.conn.transaction(), source.conn.cursor("cxr_batches") as cur:
            cur.itersize = 4
            cur.execute(source._sql.SQL("SELECT image_data, view_position, {} FROM llm.hospital")
                        .format(source._sql.Identifier(column)))
            conditions = aggregate(cur, lambda blob: score(net, blob), column, groups, expected)
    finally:
        source.close()
    result = {"issue_number": int(os.environ["ISSUE_NUM"]), "executed_at": datetime.now(timezone.utc).isoformat(),
              "status": "completed", "disclosure_status": "publishable", "delivery": "artifact",
              "runtime": "github-actions-cpu", "model": MODEL, "conditions": conditions, "limitations": LIMITS}
    output.write_text(json.dumps(result, ensure_ascii=False, indent=2, allow_nan=False) + "\n", encoding="utf-8")


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("mode", choices=("download", "run"))
    parser.add_argument("--preset", choices=("age", "sex", "view"))
    parser.add_argument("--out", type=Path)
    args = parser.parse_args()
    path = Path(os.environ["RUNNER_TEMP"]) / "xrv.pt"
    try:
        if args.mode == "download":
            with urllib.request.urlopen(URL, timeout=60) as response:
                data = response.read(28382009)
            if hashlib.sha256(data).hexdigest() != SHA256:
                raise ValueError("가중치 무결성 확인 실패")
            path.write_bytes(data)
        else:
            run(args.preset, args.out, path)
    except ValueError as exc:
        parser.exit(1, f"DenseNet121 중단: {str(exc).removesuffix(RESELECT).strip()} {RESELECT}\n")
    except Exception:
        parser.exit(1, f"DenseNet121 {args.mode} 실패: 가중치 접근, CPU 패키지와 영상 연결을 확인하세요. {RESELECT}\n")


if __name__ == "__main__":
    main()
