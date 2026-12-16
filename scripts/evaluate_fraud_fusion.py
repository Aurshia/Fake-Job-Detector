"""Run the actual local hybrid fraud fusion on the frozen independent holdout."""
from __future__ import annotations

import hashlib
import json
import sys
from pathlib import Path
from statistics import mean
from time import perf_counter

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from backend import models  # noqa: E402
from backend.content_risk import assess_content  # noqa: E402
from scripts.evaluate_detection_repair import production_decision  # noqa: E402
INPUT = ROOT / "data/evaluation/fraud-fusion/independent_holdout.json"
OUTPUT = ROOT / "data/evaluation/fraud-fusion/independent_results.json"


def binary_metrics(rows, predicate):
    tp = sum(predicate(row) and row["label"] != "genuine_counterexample" for row in rows)
    fp = sum(predicate(row) and row["label"] == "genuine_counterexample" for row in rows)
    fn = sum((not predicate(row)) and row["label"] != "genuine_counterexample" for row in rows)
    tn = sum((not predicate(row)) and row["label"] == "genuine_counterexample" for row in rows)
    precision = tp / (tp + fp) if tp + fp else 0
    recall = tp / (tp + fn) if tp + fn else 0
    f1 = 2 * precision * recall / (precision + recall) if precision + recall else 0
    return {"tp": tp, "fp": fp, "fn": fn, "tn": tn, "precision": precision,
            "recall": recall, "f1": f1, "false_positive_rate": fp / (fp + tn) if fp + tn else 0,
            "false_negative_rate": fn / (fn + tp) if fn + tp else 0}


def run():
    rows = json.loads(INPUT.read_text(encoding="utf-8"))
    if not models.ollama_ready():
        raise RuntimeError(f"Configured Ollama models unavailable: {models.required_models()}")
    started = perf_counter()
    evaluated = []
    for case in rows:
        trace = []
        case_started = perf_counter()
        assessment = assess_content(case["text"], capture=trace)
        result = assessment.model_dump(mode="json")
        decision = production_decision(assessment).model_dump(mode="json")
        elapsed = perf_counter() - case_started
        categories = {item["category"] for item in result["indicators"]}
        concern_categories = {item["category"] for item in result.get("contextual_concerns", [])}
        expected_confirmed = set(case["expected_confirmed"])
        expected_concerns = set(case["expected_concerns"])
        evaluated.append(case | {
            "result": result,
            "raw_model_responses": trace,
            "seconds": elapsed,
            "production_decision": decision,
            "old_architecture_positive": bool(categories),
            "contextual_screening_positive": bool(concern_categories),
            "new_fusion_positive": decision["assessment"] in {"High fraud risk", "Suspicious"},
            "statistical_screening": decision["rule"] == "statistical_pattern_requires_verification",
            "expected_confirmed_recovered": sorted(expected_confirmed & categories),
            "expected_concerns_recovered": sorted(expected_concerns & concern_categories),
            "missed_expected_confirmed": sorted(expected_confirmed - categories),
            "missed_expected_concerns": sorted(expected_concerns - concern_categories),
        })
        print(case["id"], result["content_risk"], len(result.get("contextual_concerns", [])),
              result["learned_signal"]["label"], f"{elapsed:.2f}s", flush=True)
        OUTPUT.parent.mkdir(parents=True, exist_ok=True)
        OUTPUT.write_text(json.dumps({"status": "running", "rows": evaluated}, ensure_ascii=False, indent=2), encoding="utf-8")
    positives = [row for row in evaluated if row["label"] != "genuine_counterexample"]
    concern_tp = sum(bool(set(row["expected_concerns"]) & {item["category"] for item in row["result"].get("contextual_concerns", [])}) for row in positives)
    concern_fp = sum(bool(row["result"].get("contextual_concerns")) for row in evaluated if row["label"] == "genuine_counterexample")
    report = {
        "status": "complete", "dataset_sha256": hashlib.sha256(INPUT.read_bytes()).hexdigest(),
        "model": models.FRAUD_MODEL, "architecture": "rules + Qwen contextual concerns + advisory TF-IDF SVM",
        "fusion_policy": "The production investigation.decide() policy: confirmed serious/content conflicts or documented scam evidence can escalate; grounded contextual concerns require corroboration; a positive SVM without contextual evidence is an explicit Unverified screening lead, never a fraud verdict.",
        "rows": evaluated, "metrics": {
            "old_confirmed_indicator_screen": binary_metrics(evaluated, lambda r: r["old_architecture_positive"]),
            "contextual_screening": binary_metrics(evaluated, lambda r: r["contextual_screening_positive"]),
            "new_fusion_screen": binary_metrics(evaluated, lambda r: r["new_fusion_positive"]),
            "concern_case_recall": concern_tp / len(positives) if positives else 0,
            "concern_false_positive_cases": concern_fp,
            "genuine_cases": sum(row["label"] == "genuine_counterexample" for row in evaluated),
            "fraud_pattern_cases": len(positives),
            "mean_seconds": mean(row["seconds"] for row in evaluated),
            "total_seconds": perf_counter() - started,
        },
    }
    OUTPUT.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(report["metrics"], indent=2), flush=True)


if __name__ == "__main__":
    run()
