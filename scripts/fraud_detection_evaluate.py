"""Freeze and evaluate a balanced, independently labelled EMSCAD fraud cohort.

The labels are copied from the local public EMSCAD distribution before any
model call.  The advertisement text is assembled from the record fields and
does not include the dataset's fraud label.  Inference is always performed by
the installed local JobShield engine; no model responses are mocked.
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
import random
from datetime import UTC, datetime
from pathlib import Path
from statistics import mean, median
from time import perf_counter

from backend.content_risk import assess_content
from backend import models


ROOT = Path(__file__).resolve().parents[1]
CSV_PATH = ROOT / "data/evaluation/fake_job_postings.csv"
MANIFEST = ROOT / "data/evaluation/fraud-detection/independent-manifest.json"
RESULTS = ROOT / "data/evaluation/fraud-detection/independent-results.json"
SEED = 20261213


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def text_for(row: dict[str, str]) -> str:
    sections = []
    for label, key in (
        ("Title", "title"), ("Location", "location"), ("Department", "department"),
        ("Company profile", "company_profile"), ("Description", "description"),
        ("Requirements", "requirements"), ("Benefits", "benefits"),
        ("Employment type", "employment_type"), ("Industry", "industry"),
    ):
        value = (row.get(key) or "").strip()
        if value:
            sections.append(f"{label}: {value}")
    return "\n".join(sections)[:24000]


def build_manifest(path: Path = MANIFEST) -> dict:
    if path.exists():
        return json.loads(path.read_text(encoding="utf-8"))
    with CSV_PATH.open(newline="", encoding="utf-8-sig") as handle:
        rows = list(csv.DictReader(handle))
    rng = random.Random(SEED)
    positives = [row for row in rows if row.get("fraudulent") == "1"]
    negatives = [row for row in rows if row.get("fraudulent") == "0"]
    selected = rng.sample(positives, 30) + rng.sample(negatives, 30)
    rng.shuffle(selected)
    cases = []
    for row in selected:
        cases.append({
            "id": f"emscad-{int(row['job_id']):05d}",
            "source": "EMSCAD public fake_job_postings.csv; dataset label frozen before inference",
            "dataset_row": int(row["job_id"]),
            "ground_truth": "fraudulent" if row["fraudulent"] == "1" else "genuine",
            "text": text_for(row),
        })
    manifest = {
        "created_at": datetime.now(UTC).isoformat(),
        "source_file": str(CSV_PATH),
        "source_sha256": sha256(CSV_PATH),
        "selection_seed": SEED,
        "ground_truth_locked_before_inference": True,
        "provenance_note": "EMSCAD labels are historical dataset annotations, not a claim that every short excerpt contains an observable scam cue.",
        "cases": cases,
    }
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
    return manifest


def metrics(rows: list[dict]) -> dict:
    def score(predicted):
        tp = sum(predicted(row) and row["ground_truth"] == "fraudulent" for row in rows)
        fp = sum(predicted(row) and row["ground_truth"] == "genuine" for row in rows)
        fn = sum((not predicted(row)) and row["ground_truth"] == "fraudulent" for row in rows)
        precision = tp / (tp + fp) if tp + fp else 0.0
        recall = tp / (tp + fn) if tp + fn else 0.0
        f1 = 2 * precision * recall / (precision + recall) if precision + recall else 0.0
        return {"tp": tp, "fp": fp, "fn": fn, "precision": precision, "recall": recall, "f1": f1}

    high_or_moderate = lambda row: row["result"]["content_risk"] in {"High risk", "Moderate risk"}
    confirmed_indicator = lambda row: any(item["certainty"] == "confirmed_in_text" for item in row["result"]["indicators"])
    abstentions = sum(row["result"]["content_risk"] == "Insufficient information" for row in rows)
    low_observed = sum(row["result"]["content_risk"] == "Low observed risk" for row in rows)
    return {
        "cases": len(rows),
        "fraudulent": sum(row["ground_truth"] == "fraudulent" for row in rows),
        "genuine": sum(row["ground_truth"] == "genuine" for row in rows),
        "risk_positive_high_or_moderate": score(high_or_moderate),
        "confirmed_indicator_positive": score(confirmed_indicator),
        "appropriate_abstentions_insufficient_information": abstentions,
        "low_observed_risk_no_indicator": low_observed,
        "false_reassurance_high_or_moderate_on_genuine": sum(
            high_or_moderate(row) and row["ground_truth"] == "genuine" for row in rows
        ),
        "mean_seconds": mean(row["seconds"] for row in rows),
        "median_seconds": median(row["seconds"] for row in rows),
        "max_seconds": max(row["seconds"] for row in rows),
    }


def evaluate(manifest: dict, output: Path = RESULTS) -> dict:
    # This artifact is the historical Qwen 2.5 baseline.  The production
    # hybrid role is configured separately and must not silently rewrite the
    # frozen baseline when the environment enables Qwen 3.5 for fraud work.
    models.FRAUD_MODEL = models.OLLAMA_MODEL
    if not models.ollama_ready():
        raise RuntimeError(f"Ollama model unavailable: {models.OLLAMA_MODEL}")
    rows = []
    for case in manifest["cases"]:
        started = perf_counter()
        trace = []
        result = assess_content(case["text"], capture=trace).model_dump(mode="json")
        elapsed = perf_counter() - started
        rows.append(case | {"result": result, "raw_model_responses": trace, "seconds": elapsed})
        print(f"{case['id']} {case['ground_truth']} {result['content_risk']} {elapsed:.3f}s", flush=True)
        output.parent.mkdir(parents=True, exist_ok=True)
        output.write_text(json.dumps({"status": "running", "cases": rows}, ensure_ascii=False, indent=2), encoding="utf-8")
    receipt = {
        "status": "complete",
        "model": models.OLLAMA_MODEL,
        "source": "Ollama localhost; actual local model; no mocks",
        "manifest_sha256": hashlib.sha256(json.dumps(manifest, sort_keys=True).encode()).hexdigest(),
        "cases": rows,
    }
    receipt["metrics"] = metrics(rows)
    output.write_text(json.dumps(receipt, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(receipt["metrics"], indent=2), flush=True)
    return receipt


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--manifest", type=Path, default=MANIFEST)
    parser.add_argument("--output", type=Path, default=RESULTS)
    parser.add_argument("--build-only", action="store_true")
    args = parser.parse_args()
    manifest = build_manifest(args.manifest)
    print(f"Manifest: {args.manifest} ({len(manifest['cases'])} frozen cases)")
    if not args.build_only:
        evaluate(manifest, args.output)


if __name__ == "__main__":
    main()
