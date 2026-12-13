#!/usr/bin/env bash
set -euo pipefail

# Build-time 에 고정한 입력 데이터와 기본 데모 모델(Actions CPU)을 연결하는 기준 스크립트.
# 원본 환자 데이터나 접속 비밀번호를 이 파일에 적지 않는다.
SPEC_PATH="${1:-data/data-source.json}"
OUT_PATH="${2:-research/analysis/demo/execution-result.json}"
LABEL_COL="${LABEL_COL:-findings_label}"
POSITIVE_LABEL="${POSITIVE_LABEL:-No Finding}"
GROUP_COL="${GROUP_COL:-view_position}"
GROUP_VALUES="${GROUP_VALUES:-AP,PA}"

python3 -m harness.demo_model.baseline \
  --spec "${SPEC_PATH}" \
  --label-col "${LABEL_COL}" \
  --positive-label "${POSITIVE_LABEL}" \
  --group-col "${GROUP_COL}" \
  --group-values "${GROUP_VALUES}" \
  --out "${OUT_PATH}"
