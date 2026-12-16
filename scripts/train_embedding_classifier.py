"""Train the cached multilingual embedding baseline on the frozen EMSCAD split."""
from __future__ import annotations

import json
import sys
import time
from pathlib import Path

import joblib
import numpy as np
from sklearn.linear_model import LogisticRegression

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
OUT = ROOT / "data/evaluation/fraud-classifier"
ART = OUT / "artifacts"

from scripts.train_fraud_classifiers import load_data, split, threshold, score, rss, SEED  # noqa: E402


def main():
    frame, cleaning = load_data()
    train, val, test = split(frame)
    from backend import models

    print("[embedding] loading local encoder", flush=True)
    encoder = models.encoder()
    start = time.perf_counter()
    # Larger batches materially reduce Python overhead on the target CPU while
    # staying within the laptop's memory budget for this 384-dimensional model.
    ex = encoder.encode(train.text.tolist(), batch_size=256, normalize_embeddings=True, show_progress_bar=True)
    ev = encoder.encode(val.text.tolist(), batch_size=256, normalize_embeddings=True, show_progress_bar=True)
    et = encoder.encode(test.text.tolist(), batch_size=256, normalize_embeddings=True, show_progress_bar=True)
    encode_seconds = time.perf_counter() - start
    head = LogisticRegression(max_iter=300, class_weight="balanced", C=2.0, solver="liblinear", random_state=SEED)
    fit_start = time.perf_counter(); head.fit(ex, train.fraudulent); fit_seconds = time.perf_counter() - fit_start
    cut, val_metric = threshold(head.predict_proba(ev)[:, 1], val.fraudulent)
    infer_start = time.perf_counter(); values = head.predict_proba(et)[:, 1]; infer_seconds = time.perf_counter() - infer_start
    result = score("multilingual_embedding_logistic", test.fraudulent, values, cut, infer_seconds, rss())
    result.update({"encode_seconds": encode_seconds, "fit_seconds": fit_seconds, "validation_metric": val_metric})
    ART.mkdir(parents=True, exist_ok=True)
    joblib.dump(head, ART / "multilingual_embedding_logistic.joblib", compress=3)
    receipt_path = OUT / "training_receipt.json"
    receipt = json.loads(receipt_path.read_text(encoding="utf-8")) if receipt_path.exists() else {}
    receipt["models"] = [m for m in receipt.get("models", []) if m.get("name") != "multilingual_embedding_logistic"]
    receipt["models"].append(result)
    receipt["embedding_model"] = models.EMBEDDING_MODEL
    receipt["embedding_status"] = "complete"
    receipt["embedding_split"] = {"train": len(train), "validation": len(val), "test": len(test)}
    receipt_path.write_text(json.dumps(receipt, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
