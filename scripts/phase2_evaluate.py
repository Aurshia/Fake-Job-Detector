"""Evaluate the local content-risk engine against frozen, manually labelled text."""

import argparse
import hashlib
import json
from pathlib import Path
from statistics import mean, median

from backend import models
from backend.content_risk import Category, assess_content


def load_cases(path):
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]


def sha256(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def label_set(result, certainty):
    return {item["category"] for item in result["indicators"] if item["certainty"] == certainty}


def scores(tp, fp, fn):
    return {
        "tp": tp, "fp": fp, "fn": fn,
        "precision": tp / (tp + fp) if tp + fp else None,
        "recall": tp / (tp + fn) if tp + fn else None,
        "f1": 2 * tp / (2 * tp + fp + fn) if tp + fp + fn else None,
    }


def summarize(rows, method):
    per_category = {}
    for category in Category:
        expected = {row["id"] for row in rows if category in row["confirmed"]}
        actual = {row["id"] for row in rows if category in label_set(row[method], "confirmed_in_text")}
        per_category[category] = scores(len(expected & actual), len(actual - expected), len(expected - actual))
    metrics = scores(*(sum(item[key] for item in per_category.values()) for key in ("tp", "fp", "fn")))
    metrics["per_category"] = per_category
    metrics["exact_confirmed_cases"] = sum(label_set(row[method], "confirmed_in_text") == set(row["confirmed"]) for row in rows)
    metrics["exact_uncertain_cases"] = sum(label_set(row[method], "uncertain") == set(row["uncertain"]) for row in rows)
    metrics["risk_matches"] = sum(row[method]["content_risk"] == row["risk"] for row in rows)
    metrics["unverified_cases"] = sum(row[method]["vacancy_authenticity"] == "unverified" for row in rows)
    metrics["seconds"] = {
        "mean": mean(row[method]["seconds"] for row in rows),
        "median": median(row[method]["seconds"] for row in rows),
        "max": max(row[method]["seconds"] for row in rows),
        "model_mean": mean(row[method]["model_seconds"] for row in rows),
    }
    return metrics


def run(dataset, output, expected_hash):
    # Preserve the Phase 2 frozen Qwen 2.5 baseline even when the application
    # is configured with a newer fraud-context model.
    models.FRAUD_MODEL = models.OLLAMA_MODEL
    fingerprint = sha256(dataset)
    if fingerprint != expected_hash.lower():
        raise SystemExit(f"Dataset SHA-256 mismatch. Expected {expected_hash}, got {fingerprint}.")
    if not models.ollama_ready():
        raise SystemExit(f"Local Ollama model unavailable: {models.OLLAMA_MODEL}")
    cases = load_cases(dataset)
    if not cases or len({case["id"] for case in cases}) != len(cases):
        raise SystemExit("Expected a nonempty dataset with distinct case IDs.")
    for case in cases:
        for category in case["confirmed"] + case["uncertain"]:
            Category(category)
    code = Path("backend/content_risk.py")
    code_hash = sha256(code)
    receipt = {
        "dataset": str(dataset), "dataset_sha256": fingerprint, "engine_sha256": code_hash,
        "expected_cases": len(cases), "model": models.OLLAMA_MODEL,
        "source": "Ollama localhost, no mocks", "sequential": True, "cases": [],
    }
    output.parent.mkdir(parents=True, exist_ok=True)
    for case in cases:
        trace = []
        rules = assess_content(case["text"], use_llm=False).model_dump(mode="json")
        hybrid = assess_content(case["text"], capture=trace).model_dump(mode="json")
        for indicator in hybrid["indicators"] + rules["indicators"]:
            for quote in indicator["evidence"]:
                assert case["text"][quote["start"]:quote["end"]] == quote["excerpt"]
        observed = label_set(hybrid, "confirmed_in_text")
        row = case | {
            "rules": rules, "hybrid": hybrid, "raw_model_responses": trace,
            "false_positives": sorted(observed - set(case["confirmed"])),
            "false_negatives": sorted(set(case["confirmed"]) - observed),
        }
        receipt["cases"].append(row)
        print(f"{case['id']} {hybrid['analysis_status']} {hybrid['seconds']:.3f}s "
              f"FP={row['false_positives']} FN={row['false_negatives']}", flush=True)
        output.write_text(json.dumps(receipt, ensure_ascii=False, indent=2), encoding="utf-8")
    assert sha256(dataset) == fingerprint and sha256(code) == code_hash, "Inputs changed during evaluation."
    receipt["metrics"] = {method: summarize(receipt["cases"], method) for method in ("rules", "hybrid")}
    output.write_text(json.dumps(receipt, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"Completed {len(cases)} cases. Receipt: {output}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("dataset", type=Path)
    parser.add_argument("--sha256", required=True)
    parser.add_argument("--output", required=True, type=Path)
    args = parser.parse_args()
    run(args.dataset, args.output, args.sha256)


if __name__ == "__main__":
    main()
