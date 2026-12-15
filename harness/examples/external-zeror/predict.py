"""예시 어댑터: 모델 파일의 positive 값을 모든 행에 예측한다 (외부 ZeroR).

하네스 규약
- 입력: --input CSV (row_id + model.json의 input_columns, 라벨 없음)
- 모델: --model 파일 경로 (json/onnx/safetensors/text)
- 출력: --output CSV, 열은 row_id,prediction (prediction은 0 또는 1)
  선택 열 score(양성 확률 0~1)를 추가하면 하네스가 AUC를 계산한다. 없으면 AUC는 비워 둔다.
- 네트워크 접속, 다른 파일 쓰기, 입력 값 출력(print)은 하지 않는다.
"""
import argparse
import csv
import json


def main() -> None:
    p = argparse.ArgumentParser()
    p.add_argument("--model", required=True)
    p.add_argument("--input", required=True)
    p.add_argument("--output", required=True)
    args = p.parse_args()

    with open(args.model, encoding="utf-8") as handle:
        positive = bool(json.load(handle)["positive"])
    with open(args.input, encoding="utf-8", newline="") as src, \
            open(args.output, "w", encoding="utf-8", newline="") as dst:
        writer = csv.writer(dst)
        writer.writerow(["row_id", "prediction"])
        for row in csv.DictReader(src):
            writer.writerow([row["row_id"], 1 if positive else 0])


if __name__ == "__main__":
    main()
