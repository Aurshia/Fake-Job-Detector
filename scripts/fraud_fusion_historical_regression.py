"""Replay the frozen 60-record EMSCAD cohort with the current production roles."""
from __future__ import annotations

import hashlib
import json
import sys
import os
from pathlib import Path
from statistics import mean, median
from time import perf_counter

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from backend import models  # noqa: E402
from backend.content_risk import assess_content  # noqa: E402

MANIFEST = ROOT / "data/evaluation/fraud-detection/independent-manifest.json"
OUTPUT = ROOT / "data/evaluation/fraud-fusion/historical_production_results.json"


def write_json(path, value):
    payload = json.dumps(value, ensure_ascii=False, indent=2).encode("utf-8")
    temporary = path.with_suffix(path.suffix + ".tmp")
    temporary.write_bytes(payload)
    os.replace(temporary, path)


def metrics(rows):
    def score(predicate):
        tp = sum(predicate(r) and r["ground_truth"] == "fraudulent" for r in rows)
        fp = sum(predicate(r) and r["ground_truth"] == "genuine" for r in rows)
        fn = sum(not predicate(r) and r["ground_truth"] == "fraudulent" for r in rows)
        tn = sum(not predicate(r) and r["ground_truth"] == "genuine" for r in rows)
        p = tp / (tp + fp) if tp + fp else 0
        recall = tp / (tp + fn) if tp + fn else 0
        return {"tp": tp, "fp": fp, "fn": fn, "tn": tn, "precision": p, "recall": recall,
                "f1": 2 * p * recall / (p + recall) if p + recall else 0,
                "false_positive_rate": fp / (fp + tn) if fp + tn else 0,
                "false_negative_rate": fn / (fn + tp) if fn + tp else 0}
    return {
        "historical_label_screen": score(lambda r: r["result"]["content_risk"] in {"High risk", "Moderate risk"}),
        "confirmed_indicator_screen": score(lambda r: any(i["certainty"] == "confirmed_in_text" for i in r["result"]["indicators"])),
        "contextual_or_statistical_signal": score(lambda r: bool(r["result"].get("contextual_concerns")) or
                                                    r["result"].get("learned_signal", {}).get("label") == "pattern_associated"),
        "abstentions": sum(r["result"]["content_risk"] == "Insufficient information" for r in rows),
        "mean_seconds": mean(r["seconds"] for r in rows),
        "median_seconds": median(r["seconds"] for r in rows),
        "max_seconds": max(r["seconds"] for r in rows),
    }


def main():
    manifest = json.loads(MANIFEST.read_text(encoding="utf-8"))
    existing = {}
    if OUTPUT.exists():
        existing = {r["id"]: r for r in json.loads(OUTPUT.read_text(encoding="utf-8")).get("rows", [])}
    models.FRAUD_MODEL = models.FRAUD_MODEL
    if not models.ollama_ready():
        raise RuntimeError(f"Configured models unavailable: {models.required_models()}")
    rows = []
    for case in manifest["cases"]:
        if case["id"] in existing and existing[case["id"]].get("result"):
            rows.append(existing[case["id"]]); continue
        trace = []
        started = perf_counter()
        result = assess_content(case["text"], capture=trace).model_dump(mode="json")
        row = case | {"result": result, "raw_model_responses": trace, "seconds": perf_counter() - started}
        rows.append(row)
        print(case["id"], case["ground_truth"], result["content_risk"], len(result.get("contextual_concerns", [])), f"{row['seconds']:.2f}s", flush=True)
        OUTPUT.parent.mkdir(parents=True, exist_ok=True)
        write_json(OUTPUT, {"status": "running", "model": models.FRAUD_MODEL, "rows": rows})
    report = {"status": "complete", "model": models.FRAUD_MODEL, "manifest_sha256": hashlib.sha256(MANIFEST.read_bytes()).hexdigest(), "rows": rows, "metrics": metrics(rows)}
    write_json(OUTPUT, report)
    print(json.dumps(report["metrics"], indent=2))


if __name__ == "__main__":
    main()
