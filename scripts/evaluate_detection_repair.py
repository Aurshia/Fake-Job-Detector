"""Independent production-policy evaluation for the fraud-detection repair.

The content model is run locally and the exact production ``investigation.decide``
function is used for every row.  No internet retrieval or mocked model response is
used in this evaluation; the manifest is frozen before inference.
"""
from __future__ import annotations

import hashlib
import json
import sys
from pathlib import Path
from statistics import mean
from time import perf_counter
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from backend import models  # noqa: E402
from backend.content_risk import assess_content  # noqa: E402
from backend.investigation import decide  # noqa: E402

SOURCE = ROOT / "data/evaluation/fraud-detection/independent-manifest.json"
HOLDOUT = ROOT / "data/evaluation/fraud-fusion/independent_holdout.json"
WORK = ROOT / "data/evaluation/fraud-repair"
MANIFEST = WORK / "independent_40_manifest.json"
OUTPUT = WORK / "independent_40_results.json"


def production_decision(content):
    """Run the same decision policy as the API, with online evidence absent."""
    source = SimpleNamespace(
        application_urls=[], vacancy_status="Unverified", comparisons=[],
        employer_domain=SimpleNamespace(status="missing", reason="No domain was supplied."),
        contact_email=SimpleNamespace(status="missing_email", reason="No email was supplied.", value=None),
        online=None, selected_url=None, registry_record=None, page=None,
        model_status="complete",
    )
    extraction = SimpleNamespace(status="complete", evidence={})
    return decide(extraction, content, source, "missing")


def metrics(rows, positive):
    fraud = [row for row in rows if row["ground_truth"] == "fraudulent"]
    genuine = [row for row in rows if row["ground_truth"] == "genuine"]
    tp = sum(positive(row) for row in fraud)
    fn = len(fraud) - tp
    fp = sum(positive(row) for row in genuine)
    tn = len(genuine) - fp
    precision = tp / (tp + fp) if tp + fp else 0.0
    recall = tp / len(fraud) if fraud else 0.0
    return {
        "tp": tp, "fp": fp, "fn": fn, "tn": tn,
        "precision": precision, "recall": recall,
        "f1": 2 * precision * recall / (precision + recall) if precision + recall else 0.0,
        "false_positive_rate": fp / len(genuine) if genuine else 0.0,
        "false_negative_rate": fn / len(fraud) if fraud else 0.0,
    }


def select_cases():
    source = json.loads(SOURCE.read_text(encoding="utf-8"))
    frozen = {item["id"] for item in json.loads(HOLDOUT.read_text(encoding="utf-8"))}
    cases = [item for item in source["cases"] if item["id"] not in frozen][:40]
    WORK.mkdir(parents=True, exist_ok=True)
    if MANIFEST.exists():
        locked = json.loads(MANIFEST.read_text(encoding="utf-8"))
        if [item["id"] for item in locked["cases"]] != [item["id"] for item in cases]:
            raise RuntimeError("The independent evaluation manifest changed after it was locked.")
        return locked["cases"]
    locked = {
        "created_at": "2026-12-16",
        "source": str(SOURCE.relative_to(ROOT)),
        "source_sha256": hashlib.sha256(SOURCE.read_bytes()).hexdigest(),
        "excluded_frozen_holdout_ids": sorted(frozen),
        "ground_truth_locked_before_inference": True,
        "provenance_note": "Independent EMSCAD-derived manifest labels were frozen before model calls; no row was edited after inference.",
        "cases": cases,
    }
    MANIFEST.write_text(json.dumps(locked, ensure_ascii=False, indent=2), encoding="utf-8")
    return cases


def run():
    cases = select_cases()
    if len(cases) < 40:
        raise RuntimeError(f"Only {len(cases)} eligible independent cases were available.")
    if not models.ollama_ready():
        raise RuntimeError(f"Configured Ollama models unavailable: {models.required_models()}")
    rows = []
    started = perf_counter()
    for case in cases:
        trace = []
        t0 = perf_counter()
        content = assess_content(case["text"], capture=trace)
        decision = production_decision(content)
        seconds = perf_counter() - t0
        row = {
            "id": case["id"], "ground_truth": case["ground_truth"],
            "result": content.model_dump(mode="json"),
            "decision": decision.model_dump(mode="json"),
            "raw_model_responses": trace, "seconds": seconds,
            "statistical_signal": content.learned_signal.label == "pattern_associated",
            "contextual_positive": bool(content.contextual_concerns),
            "confirmed_positive": content.content_risk in {"High risk", "Moderate risk"},
            "production_positive": decision.assessment in {"High fraud risk", "Suspicious"},
            "abstained": decision.assessment in {"Unverified", "Insufficient information", "Online Verification Unavailable"},
        }
        rows.append(row)
        OUTPUT.write_text(json.dumps({"status": "running", "rows": rows}, ensure_ascii=False, indent=2), encoding="utf-8")
        print(case["id"], case["ground_truth"], decision.assessment, decision.rule,
              f"{seconds:.2f}s", flush=True)
    report = {
        "status": "complete", "model": models.FRAUD_MODEL,
        "extraction_model": models.EXTRACTION_MODEL,
        "architecture": "Python rules + Qwen contextual analysis + advisory TF-IDF SVM + production decide()",
        "manifest_sha256": hashlib.sha256(MANIFEST.read_bytes()).hexdigest(),
        "rows": rows,
        "metrics": {
            "production_decision": metrics(rows, lambda r: r["production_positive"]),
            "confirmed_content_only": metrics(rows, lambda r: r["confirmed_positive"]),
            "contextual_only": metrics(rows, lambda r: r["contextual_positive"]),
            "statistical_only": metrics(rows, lambda r: r["statistical_signal"]),
            "abstention_rate": sum(r["abstained"] for r in rows) / len(rows),
            "mean_seconds": mean(r["seconds"] for r in rows),
            "total_seconds": perf_counter() - started,
            "genuine_cases": sum(r["ground_truth"] == "genuine" for r in rows),
            "fraudulent_cases": sum(r["ground_truth"] == "fraudulent" for r in rows),
        },
    }
    OUTPUT.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(report["metrics"], indent=2), flush=True)


if __name__ == "__main__":
    run()
