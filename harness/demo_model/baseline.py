"""실습 해피 패스용 기본 데모 모델 (GitHub Actions CPU, 표준 라이브러리 전용).

- 원 논문 재현 모델이 아니라, 데모 데이터(demo-postgres 또는 가명 CSV)에서
  런타임 분기 없이 1분 이내에 재현 가능한 기준선(baseline) 지표를 산출한다.
- 원본 환자 행이나 식별자는 로그 및 출력에 절대 기록하지 않는다.
- 최소 숨김 기준(min_cell_size)을 위반하는 조건은 수치를 숨기고
  disclosure_status 를 withheld 로 기록한다.
"""
import argparse
import json
from datetime import datetime, timezone
from pathlib import Path

from harness.core.sources import CsvSource, PostgresSource, open_source
from harness.core.spec import load

MODEL_NAME = "demo-cpu-majority-baseline"
AGE_EDGES = (0, 40, 80, None)
AGE_BANDS = tuple(zip(("0-39", "40-79", "80+"), AGE_EDGES, AGE_EDGES[1:]))


def _age_band(value: object) -> str | None:
    try:
        age = int(str(value))
    except ValueError:
        return None
    return next((label for label, lo, hi in AGE_BANDS if age >= lo and (hi is None or age < hi)), None)


def _read_columns(source, label_col: str, group_col: str | None) -> list[dict]:
    """설명서에서 검증된 라벨·그룹 열만 안전하게 읽는다."""
    if isinstance(source, CsvSource):
        return [
            {
                label_col: r.get(label_col),
                **({group_col: r.get(group_col)} if group_col else {}),
            }
            for r in source._rows
        ]
    if isinstance(source, PostgresSource):
        cols = [label_col] + ([group_col] if group_col else [])
        query = source._sql.SQL("SELECT {} FROM {}").format(
            source._sql.SQL(", ").join(map(source._sql.Identifier, cols)),
            source._table,
        )
        with source.conn.cursor() as cur:
            cur.execute(query)
            return [dict(zip(cols, row)) for row in cur.fetchall()]
    raise ValueError("지원하지 않는 데이터 원천입니다.")


def _is_positive(value: object, positive_label: str, sep: str | None = None) -> bool:
    if value is None:
        return False
    text = str(value).strip()
    if not text:
        return False
    if sep:
        tokens = [t.strip() for t in text.split(sep) if t.strip()]
        return positive_label in tokens
    return text == positive_label


def _compute_metrics(labels: list[bool], preds: list[bool], min_cell_size: int) -> tuple[dict, bool]:
    """이진 분류 기준선 지표를 계산하고, 최소 건수 기준 미달 여부를 함께 반환한다."""
    n = len(labels)
    if n < min_cell_size:
        return {
            "accuracy": f"<{min_cell_size}",
            "positive_rate": f"<{min_cell_size}",
            "sensitivity": None,
            "specificity": None,
        }, True

    tp = sum(1 for y, p in zip(labels, preds) if y and p)
    tn = sum(1 for y, p in zip(labels, preds) if not y and not p)
    fp = sum(1 for y, p in zip(labels, preds) if not y and p)
    fn = sum(1 for y, p in zip(labels, preds) if y and not p)

    pos_n = tp + fn
    neg_n = tn + fp
    acc = round((tp + tn) / n, 4)
    pos_rate = round(pos_n / n, 4)
    sens = round(tp / pos_n, 4) if pos_n >= min_cell_size else None
    spec = round(tn / neg_n, 4) if neg_n >= min_cell_size else None

    return {
        "accuracy": acc,
        "positive_rate": pos_rate,
        "sensitivity": sens,
        "specificity": spec,
    }, False


def run_demo_baseline(
    spec_path: str | Path,
    *,
    label_col: str,
    positive_label: str,
    group_col: str | None = None,
    group_values: list[str] | None = None,
    group_age_bands: bool = False,
    file_path: str | None = None,
    issue_number: int | None = None,
    study_id: str | None = None,
    executed_at: str | None = None,
) -> dict:
    """고정 데모 기준선 모델을 실행하고 execution-result 계약 JSON을 반환한다."""
    spec = load(spec_path)
    min_cell = int(spec["min_cell_size"])
    col_map = {c["name"]: c for c in spec["columns"]}
    if label_col not in col_map:
        raise ValueError(f"설명서에 없는 라벨 열입니다: {label_col}")
    if group_col and group_col not in col_map:
        raise ValueError(f"설명서에 없는 비교 그룹 열입니다: {group_col}")
    if group_age_bands and (
        group_col != "age" or group_values or col_map["age"]["type"] != "integer"
        or col_map["age"].get("bins") != list(AGE_EDGES)
    ):
        raise ValueError("연령 프리셋은 정수 age 열의 승인 구간(0-39, 40-79, 80+)을 사용합니다.")

    sep = col_map[label_col].get("multi_value_sep")
    source = open_source(spec, file_path=file_path)
    try:
        rows = _read_columns(source, label_col, group_col)
    finally:
        source.close()

    all_y = [_is_positive(r.get(label_col), positive_label, sep) for r in rows]
    majority_pred = sum(all_y) * 2 >= len(all_y) if all_y else False

    conditions = []
    any_withheld = False

    overall_metrics, overall_withheld = _compute_metrics(
        all_y, [majority_pred] * len(all_y), min_cell
    )
    any_withheld = any_withheld or overall_withheld
    conditions.append({
        "name": "전체",
        "n_records": f"<{min_cell}" if len(all_y) < min_cell else len(all_y),
        "metrics": overall_metrics,
    })

    if group_col:
        if group_age_bands:
            targets = [label for label, _, _ in AGE_BANDS]
            groups = [_age_band(r.get(group_col)) for r in rows]
        else:
            targets = group_values or sorted({str(r.get(group_col)) for r in rows if r.get(group_col) not in (None, "")})
            groups = [str(r.get(group_col)) for r in rows]
        for val in targets:
            sub_y = [y for y, group in zip(all_y, groups) if group == str(val)]
            m, w = _compute_metrics(sub_y, [majority_pred] * len(sub_y), min_cell)
            any_withheld = any_withheld or w
            conditions.append({
                "name": f"{group_col}={val}",
                "n_records": f"<{min_cell}" if len(sub_y) < min_cell else len(sub_y),
                "metrics": m,
            })

    result = {
        "executed_at": executed_at or datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "status": "completed",
        "disclosure_status": "withheld" if any_withheld else "publishable",
        "runtime": "github-actions-cpu",
        "model": {
            "name": MODEL_NAME,
            "version": "1.0.0",
            "is_substitute": True,
            "weights_source": "builtin-deterministic-baseline (harness/demo_model/baseline.py)",
        },
        "suppressed_below": min_cell,
        "delivery": "artifact",
        "conditions": conditions,
        "limitations": [
            "영상 픽셀이나 환자 특성을 학습하지 않는 다수 클래스 분류기(ZeroR)이며 원 논문 모델을 재현하지 않습니다.",
            "관측된 그룹 간 차이를 인과 효과로 단정할 수 없으며 실제 진료 판단에 사용할 수 없습니다.",
            "자동 추출된 소견 라벨은 임상에서 확정된 정답 라벨과 다를 수 있습니다.",
        ],
    }
    if issue_number is not None:
        result["issue_number"] = issue_number
    if study_id:
        result["study_id"] = study_id
    elif issue_number is None:
        result["study_id"] = "demo-baseline"
    return result


def main(argv: list[str] | None = None) -> None:
    p = argparse.ArgumentParser(description="실습 해피 패스용 기본 CPU 데모 모델 실행기")
    p.add_argument("--spec", default="data/data-source.json")
    p.add_argument("--file", default=None)
    p.add_argument("--label-col", required=True)
    p.add_argument("--positive-label", required=True)
    p.add_argument("--group-col", default=None)
    p.add_argument("--group-values", default="")
    p.add_argument("--group-age-bands", action="store_true")
    p.add_argument("--issue-number", type=int, default=None)
    p.add_argument("--study-id", default=None)
    p.add_argument("--out", required=True)
    args = p.parse_args(argv)

    group_vals = [x.strip() for x in args.group_values.split(",") if x.strip()] or None
    result = run_demo_baseline(
        args.spec,
        label_col=args.label_col,
        positive_label=args.positive_label,
        group_col=args.group_col,
        group_values=group_vals,
        group_age_bands=args.group_age_bands,
        file_path=args.file,
        issue_number=args.issue_number,
        study_id=args.study_id,
    )
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"OK {out} (status={result['status']}, disclosure={result['disclosure_status']})")


if __name__ == "__main__":
    main()
