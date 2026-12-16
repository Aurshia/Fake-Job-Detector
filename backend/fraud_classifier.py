"""Optional local statistical signal for recruitment-fraud pattern triage.

This classifier is trained only on the frozen EMSCAD corpus.  It is deliberately
advisory: its output is not a probability, does not authenticate a vacancy, and
never overrides quote-grounded rules or the contextual local LLM.
"""
from __future__ import annotations

from functools import lru_cache
from pathlib import Path
import json

ROOT = Path(__file__).resolve().parents[1]
ART = ROOT / "data/evaluation/fraud-classifier/artifacts"


@lru_cache(maxsize=1)
def _load():
    try:
        import joblib
        vectorizer = joblib.load(ART / "tfidf_features.joblib")
        classifier = joblib.load(ART / "tfidf_linear_svm.joblib")
        receipt = json.loads((ART.parent / "training_receipt.json").read_text(encoding="utf-8"))
        row = next(item for item in receipt["models"] if item.get("name") == "tfidf_linear_svm")
        return vectorizer, classifier, "tfidf_linear_svm", float(row["threshold"])
    except Exception:
        return None


def classify(text: str) -> dict:
    """Return a conservative, non-probabilistic learned pattern signal."""
    loaded = _load()
    if loaded is None:
        return {"status": "unavailable", "label": "unavailable", "model": "tfidf_linear_svm"}
    vectorizer, classifier, name, threshold = loaded
    try:
        value = float(classifier.decision_function(vectorizer.transform([text]))[0])
        return {
            "status": "available",
            "label": "pattern_associated" if value >= threshold else "no_pattern_detected",
            "model": name,
            "decision_value": value,
            "threshold": threshold,
            "note": "Advisory corpus-pattern signal; decision value is not a calibrated probability and is not an authenticity verdict.",
        }
    except Exception:
        return {"status": "unavailable", "label": "unavailable", "model": name}
