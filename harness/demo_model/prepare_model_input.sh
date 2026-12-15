#!/usr/bin/env bash
set -euo pipefail

# Build-time 에 고정한 입력 데이터와 데모 기준선(ZeroR, Actions CPU)을 연결하는 기준 스크립트.
# 원본 환자 데이터나 접속 비밀번호를 이 파일에 적지 않는다.
SPEC_PATH="${1:-data/data-source.json}"
OUT_PATH="${2:-research/analysis/demo/execution-result.json}"
LABEL_COL="${LABEL_COL:-findings_label}"
POSITIVE_LABEL="${POSITIVE_LABEL:-No Finding}"
GROUP_COL="${GROUP_COL:-view_position}"
GROUP_VALUES="${GROUP_VALUES:-AP,PA}"
group_args=(--group-col "${GROUP_COL}")
if [[ "${GROUP_AGE_BANDS:-0}" == "1" ]]; then
  group_args+=(--group-age-bands)
else
  group_args+=(--group-values "${GROUP_VALUES}")
fi
# fetch-data가 준비한 CSV 경로(내부 러너 또는 Azure 임시 파일). demo-postgres에서는 비어 있다.
file_args=()
if [[ -n "${DATA_FILE:-}" ]]; then
  file_args+=(--file "${DATA_FILE}")
fi
python3 -m harness.demo_model.baseline \
  --spec "${SPEC_PATH}" \
  ${file_args[@]+"${file_args[@]}"} \
  --label-col "${LABEL_COL}" \
  --positive-label "${POSITIVE_LABEL}" \
  "${group_args[@]}" \
  --out "${OUT_PATH}"
