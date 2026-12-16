"""Run the frozen fraud-focused final holdout with one local fraud model.

The selected IDs were not part of the earlier 16-case model-selection fraud
subset.  Rules remain enabled so the result represents the production
architecture for each primary model; raw local responses are retained for
tracing model-only misses and evidence-validator rejections.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path
from statistics import mean, median
from time import perf_counter

from dotenv import load_dotenv

from backend import content_risk, models

ROOT = Path(__file__).resolve().parents[1]
DATASET = ROOT / "data/samples/phase2_holdout.jsonl"
IDS = ("H03", "H04", "H06", "H07", "H08", "H09", "H10", "H12", "H13", "H17")
SELECTION_NOTE = "Frozen before candidate inference; IDs excluded from the prior 16-case model-selection fraud subset."


def load_cases():
    rows = [json.loads(line) for line in DATASET.read_text(encoding="utf-8").splitlines() if line.strip()]
    by_id = {row["id"]: row for row in rows}
    return [by_id[id_] for id_ in IDS]


def evaluate(model_name: str, output: Path):
    load_dotenv(ROOT / ".env")
    models.FRAUD_MODEL = model_name
    models.EXTRACTION_MODEL = "qwen2.5:3b-instruct"
    if not models.ollama_ready():
        raise RuntimeError(f"Required Ollama models are not available for {model_name}.")
    rows = []
    for case in load_cases():
        trace = []
        started = perf_counter()
        result = content_risk.assess_content(case["text"], capture=trace).model_dump(mode="json")
        seconds = perf_counter() - started
        expected = set(case["confirmed"])
        actual = {item["category"] for item in result["indicators"] if item["certainty"] == "confirmed_in_text"}
        rows.append({"id": case["id"], "text": case["text"], "expected": sorted(expected),
                     "result": result, "raw_model_responses": trace, "actual_confirmed": sorted(actual),
                     "false_positives": sorted(actual - expected), "false_negatives": sorted(expected - actual),
                     "seconds": seconds})
        print(model_name, case["id"], result["content_risk"], "FP", sorted(actual - expected),
              "FN", sorted(expected - actual), f"{seconds:.3f}s", flush=True)
        output.parent.mkdir(parents=True, exist_ok=True)
        output.write_text(json.dumps({"status": "running", "model": model_name, "rows": rows},
                                     ensure_ascii=False, indent=2), encoding="utf-8")
    tp = sum(len(set(row["actual_confirmed"]) & set(row["expected"])) for row in rows)
    fp = sum(len(row["false_positives"]) for row in rows)
    fn = sum(len(row["false_negatives"]) for row in rows)
    precision = tp / (tp + fp) if tp + fp else 0
    recall = tp / (tp + fn) if tp + fn else 0
    metrics = {"cases": len(rows), "tp": tp, "fp": fp, "fn": fn,
               "precision": precision, "recall": recall,
               "f1": 2 * precision * recall / (precision + recall) if precision + recall else 0,
               "false_negative_rate": fn / (tp + fn) if tp + fn else 0,
               "false_positive_rate": fp / (tp + fp) if tp + fp else 0,
               "abstentions": sum(row["result"]["content_risk"] == "Insufficient information" for row in rows),
               "mean_seconds": mean(row["seconds"] for row in rows),
               "median_seconds": median(row["seconds"] for row in rows),
               "max_seconds": max(row["seconds"] for row in rows)}
    receipt = {"status": "complete", "model": model_name, "selection_note": SELECTION_NOTE,
               "dataset": str(DATASET), "ids": IDS, "rows": rows, "metrics": metrics,
               "source": "Ollama localhost; actual model; no mocks; serial requests"}
    output.write_text(json.dumps(receipt, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(metrics, indent=2), flush=True)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("model", choices=("qwen2.5:3b-instruct", "qwen3.5:4b", "qwen3:8b"))
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    output = args.output or ROOT / "data/evaluation/model-comparison" / (args.model.replace(":", "-") + "-fraud-final.json")
    evaluate(args.model, output)


if __name__ == "__main__":
    main()
