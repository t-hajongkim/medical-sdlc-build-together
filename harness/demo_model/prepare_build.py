import argparse
import json
from pathlib import Path

from harness.recommend.scaffold import scaffold_workflows
from harness.core.spec import SpecError, load
from harness.demo_model.baseline import AGE_BANDS, AGE_EDGES, MODEL_NAME
from harness.demo_model import densenet

CONFIG = Path("research") / "config.json"
SCRIPT = Path("research") / "scripts" / "prepare_model_input.sh"
PRESETS = {
    "age": ("연령대", "age", tuple(label for label, _, _ in AGE_BANDS)),
    "sex": ("성별", "sex", ("F", "M")),
    "view": ("촬영 방향", "view_position", ("AP", "PA")),
}


def _query(preset: str) -> str:
    _, column, values = PRESETS[preset]
    if preset == "age":
        cases = []
        for label, lo, hi in AGE_BANDS:
            condition = f"age >= {lo}" + (f" AND age < {hi}" if hi is not None else "")
            cases.append(f"            WHEN {condition} THEN '{label}'")
        group_expr = "CASE\n" + "\n".join(cases) + "\n        END"
    else:
        allowed = ", ".join(f"'{val}'" for val in values)
        group_expr = f"CASE WHEN {column} IN ({allowed}) THEN {column} END"
    return f"""WITH cohort AS (
    SELECT {group_expr} AS comparison_group
    FROM llm.hospital
)
SELECT comparison_group, COUNT(*) AS n_records
FROM cohort
WHERE comparison_group IS NOT NULL
GROUP BY comparison_group
ORDER BY comparison_group
"""


def _model_script(preset: str, model: str = MODEL_NAME) -> str:
    if model == densenet.NAME:
        return ("#!/usr/bin/env bash\nset -euo pipefail\n"
                f'exec python -m harness.demo_model.densenet run --preset {preset} --out "$2"\n')
    _, column, values = PRESETS[preset]
    groups = "GROUP_AGE_BANDS=1" if preset == "age" else f"GROUP_AGE_BANDS=0 GROUP_VALUES={','.join(values)}"
    return (
        "#!/usr/bin/env bash\nset -euo pipefail\n"
        f'LABEL_COL=findings_label POSITIVE_LABEL="No Finding" GROUP_COL={column} {groups} '
        'exec bash harness/demo_model/prepare_model_input.sh "$@"\n'
    )


def prepare_build(root: Path) -> list[str]:
    config_path = root / CONFIG
    cfg = json.loads(config_path.read_text(encoding="utf-8"))
    if not isinstance(cfg, dict):
        raise ValueError("research/config.json은 객체여야 합니다.")
    preset = cfg.get("comparison_preset")
    if not isinstance(preset, str) or preset not in PRESETS:
        raise ValueError("comparison_preset은 age, sex, view 중 하나여야 합니다.")
    fixed = cfg.get("fixed_model")
    if not isinstance(fixed, dict) or (fixed.get("target"), fixed.get("name")) not in (
        ("github-actions-cpu", MODEL_NAME), ("github-actions-cpu", densenet.NAME), ("none", "none")
    ):
        raise ValueError("데모는 고정 densenet121-res224-all, 내장 기준선 또는 모델 미적용만 지원합니다.")

    if fixed["name"] == densenet.NAME:
        densenet.check_inputs(root)

    spec = load(root / "data" / "data-source.json")
    demo = load(root / "data" / "demo" / "data-source.json")
    if spec["type"] != "demo-postgres" or spec["demo"] != demo["demo"] or spec["demo"]["view"] != "llm.hospital":
        raise ValueError("GATE 0에서 승인한 템플릿 내장 데모 데이터에서만 사용할 수 있습니다.")
    name, column, values = PRESETS[preset]
    columns = {c["name"]: c for c in spec["columns"]}
    label = columns.get("findings_label", {})
    group = columns.get(column, {})
    if label.get("role") != "label" or label.get("multi_value_sep") != "|" or group.get("role") != "subgroup":
        raise ValueError("내장 소견 라벨과 비교 열 계약이 맞지 않습니다.")
    if (preset == "age" and (group.get("type") != "integer" or group.get("bins") != list(AGE_EDGES))) or (
        preset != "age" and group.get("type") != "string"
    ):
        raise ValueError("비교 열 유형 또는 연령 구간이 프리셋과 다릅니다.")

    query_name = f"demo_cohort_by_{preset}"
    query_path = Path("research") / "queries" / f"{query_name}.sql"
    files = {query_path: _query(preset)}
    if fixed["target"] == "github-actions-cpu":
        files[SCRIPT] = _model_script(preset, fixed["name"])
    for path, content in files.items():
        target = root / path
        known = {_model_script(key, m) for key in PRESETS for m in (MODEL_NAME, densenet.NAME)} if path == SCRIPT else {content}
        if target.exists() and target.read_text(encoding="utf-8") not in known:
            raise ValueError(f"직접 수정한 {path.as_posix()} 파일이 있어 덮어쓰지 않습니다.")

    cfg.pop("min_cell_size", None)
    cfg.update(
        comparison={"name": name, "column": column, "values": list(values)},
        query_name=query_name,
        record_unit=spec["record_unit"],
    )
    for path, content in files.items():
        target = root / path
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(content, encoding="utf-8", newline="\n")
    config_path.write_text(json.dumps(cfg, ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n")
    return [CONFIG.as_posix(), *(p.as_posix() for p in files), *scaffold_workflows(config_path, root=root)]


def main() -> None:
    parser = argparse.ArgumentParser(description="선택한 내장 비교 프리셋으로 데모 Build 파일을 조립합니다.")
    parser.parse_args()
    try:
        for path in prepare_build(Path.cwd()):
            print(path)
    except (OSError, SpecError, ValueError) as error:
        parser.exit(1, f"데모 Build 실패: {error}\n")


if __name__ == "__main__":
    main()
