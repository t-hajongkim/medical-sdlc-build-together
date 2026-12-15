#!/usr/bin/env bash
set -euo pipefail

# 연구자 지참 모델 연결 스크립트 예시. Build PR에서 research/scripts/prepare_model_input.sh로 복사한다.
# 모델 위치와 해시는 research/model/model.json과 레포 변수(MODEL_LOCAL_PATH, MODEL_STORAGE_PATH)에만 둔다.
SPEC_PATH="${1:-data/data-source.json}"
OUT_PATH="${2:-research/analysis/demo/execution-result.json}"
file_args=()
if [[ -n "${DATA_FILE:-}" ]]; then
  file_args+=(--file "${DATA_FILE}")
fi
issue_args=()
if [[ -n "${ISSUE_NUM:-}" ]]; then
  issue_args+=(--issue-number "${ISSUE_NUM}")
fi
python3 -m harness.model_runner run \
  --spec "${SPEC_PATH}" \
  --model research/model/model.json \
  ${file_args[@]+"${file_args[@]}"} \
  ${issue_args[@]+"${issue_args[@]}"} \
  --out "${OUT_PATH}"
