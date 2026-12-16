"""Train and evaluate CPU-compatible recruitment-fraud classifiers.

The final fold is never used for vectorizer fitting, threshold selection or
model choice.  Exact duplicates are removed before splitting; a conservative
near-duplicate group key keeps repeated title/company/opening-text variants in
the same group.  All transformations are fitted on the training partition.
"""
from __future__ import annotations

import argparse
import hashlib
import html
import json
import re
import sys
import time
from pathlib import Path

import joblib
import numpy as np
import pandas as pd
import psutil
from sklearn.ensemble import RandomForestClassifier
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import (average_precision_score, confusion_matrix, precision_recall_curve,
                             precision_recall_fscore_support, roc_auc_score)
from sklearn.model_selection import StratifiedGroupKFold
from sklearn.pipeline import FeatureUnion
from sklearn.svm import LinearSVC

ROOT = Path(__file__).resolve().parents[1]
CSV = ROOT / "data/evaluation/fake_job_postings.csv"
OUT = ROOT / "data/evaluation/fraud-classifier"
SEED = 20261215


def clean(value) -> str:
    value = html.unescape(str(value or ""))
    value = re.sub(r"#(?:URL|EMAIL)_[a-f0-9]+#", " ", value, flags=re.I)
    return " ".join(value.casefold().split())


def load_data():
    frame = pd.read_csv(CSV)
    fields = ["title", "location", "department", "company_profile", "description", "requirements", "benefits"]
    frame = frame[frame["fraudulent"].isin([0, 1])].copy()
    frame["text"] = frame[fields].fillna("").astype(str).apply(
        lambda row: "\n".join(f"{field}: {value}" for field, value in row.items() if value.strip()), axis=1)
    frame["norm"] = frame["text"].map(clean)
    frame = frame[frame["norm"].str.len() > 0]
    before = len(frame)
    frame = frame.drop_duplicates("norm", keep=False).reset_index(drop=True)
    # Conservative near-duplicate grouping: repeated title + employer profile
    # + opening description are kept in one split group even when formatting
    # differs. This is not used as a feature.
    frame["group"] = frame.apply(
        lambda row: hashlib.sha1((clean(row.get("title")) + "|" + clean(row.get("company_profile")) + "|" +
                                  clean(row.get("description"))[:240]).encode()).hexdigest(), axis=1)
    return frame, {"rows_before_exact_dedup": before, "rows_after_exact_dedup": len(frame),
                   "exact_duplicates_removed": before - len(frame), "groups": int(frame["group"].nunique())}


def split(frame):
    splitter = StratifiedGroupKFold(n_splits=5, shuffle=True, random_state=SEED)
    folds = list(splitter.split(frame["text"], frame["fraudulent"], frame["group"]))
    test_idx = folds[0][1]
    val_idx = folds[1][1]
    train_idx = np.array(sorted(set(range(len(frame))) - set(test_idx) - set(val_idx)))
    return frame.iloc[train_idx].copy(), frame.iloc[val_idx].copy(), frame.iloc[test_idx].copy()


def threshold(scores, labels):
    scores = np.asarray(scores, dtype=float)
    candidates = np.unique(np.r_[scores, np.quantile(scores, np.linspace(0, 1, 101))])
    best = None
    for cut in candidates:
        predicted = scores >= cut
        p, r, f, _ = precision_recall_fscore_support(labels, predicted, average="binary", zero_division=0)
        key = (f, r, p, -abs(float(cut)))
        if best is None or key > best[0]:
            best = (key, float(cut), {"precision": float(p), "recall": float(r), "f1": float(f)})
    return best[1], best[2]


def score(name, labels, values, cut, seconds, peak_rss):
    labels = np.asarray(labels, dtype=int)
    values = np.asarray(values, dtype=float)
    predicted = (values >= cut).astype(int)
    tn, fp, fn, tp = confusion_matrix(labels, predicted, labels=[0, 1]).ravel().tolist()
    precision, recall, f1, _ = precision_recall_fscore_support(labels, predicted, average="binary", zero_division=0)
    return {"name": name, "threshold": float(cut), "precision": float(precision), "recall": float(recall),
            "f1": float(f1), "pr_auc": float(average_precision_score(labels, values)),
            "roc_auc": float(roc_auc_score(labels, values)), "confusion_matrix": [[tn, fp], [fn, tp]],
            "false_positive_rate": fp / (tn + fp) if tn + fp else 0,
            "false_negative_rate": fn / (fn + tp) if fn + tp else 0,
            "abstention_rate": 0.0, "seconds_total": seconds, "seconds_per_case": seconds / len(labels),
            "peak_rss_bytes": peak_rss}


def rss():
    return psutil.Process().memory_info().rss


def run(output: Path):
    frame, cleaning = load_data()
    train, val, test = split(frame)
    rows = {"train": len(train), "validation": len(val), "test": len(test),
            "train_positive": int(train.fraudulent.sum()), "validation_positive": int(val.fraudulent.sum()),
            "test_positive": int(test.fraudulent.sum())}
    results = []
    artifacts = output / "artifacts"
    artifacts.mkdir(parents=True, exist_ok=True)

    word = TfidfVectorizer(lowercase=True, strip_accents="unicode", ngram_range=(1, 2), min_df=2,
                           max_df=0.995, sublinear_tf=True, max_features=120_000)
    char = TfidfVectorizer(analyzer="char", lowercase=True, ngram_range=(3, 5), min_df=2,
                           max_features=160_000, sublinear_tf=True)
    features = FeatureUnion([("word", word), ("char", char)])
    print("[classifier] fitting TF-IDF features", flush=True)
    start = time.perf_counter(); x_train = features.fit_transform(train.text); x_val = features.transform(val.text); x_test = features.transform(test.text)
    vectorizer_seconds = time.perf_counter() - start
    joblib.dump(features, artifacts / "tfidf_features.joblib", compress=3)

    for name, estimator in (
        ("tfidf_logistic_regression", LogisticRegression(max_iter=400, class_weight="balanced", C=2.0, solver="liblinear", random_state=SEED)),
        ("tfidf_linear_svm", LinearSVC(class_weight="balanced", C=1.0, random_state=SEED)),
    ):
        print(f"[classifier] fitting {name}", flush=True)
        start = time.perf_counter(); estimator.fit(x_train, train.fraudulent); fit_seconds = time.perf_counter() - start
        val_scores = estimator.predict_proba(x_val)[:, 1] if hasattr(estimator, "predict_proba") else estimator.decision_function(x_val)
        cut, val_metric = threshold(val_scores, val.fraudulent)
        start = time.perf_counter(); test_scores = estimator.predict_proba(x_test)[:, 1] if hasattr(estimator, "predict_proba") else estimator.decision_function(x_test); infer_seconds = time.perf_counter() - start
        results.append(score(name, test.fraudulent, test_scores, cut, infer_seconds,
                             max(rss(), rss())))
        results[-1]["fit_seconds"] = fit_seconds; results[-1]["validation_metric"] = val_metric
        joblib.dump(estimator, artifacts / f"{name}.joblib", compress=3)

    # Lightweight tree comparison on the word representation only.
    tree_vec = TfidfVectorizer(lowercase=True, strip_accents="unicode", ngram_range=(1, 2), min_df=2,
                               max_features=1_500, sublinear_tf=True)
    tx = tree_vec.fit_transform(train.text).toarray().astype("float32")
    vx = tree_vec.transform(val.text).toarray().astype("float32")
    qx = tree_vec.transform(test.text).toarray().astype("float32")
    # A small forest is intentional: dense conversion is the limiting operation
    # on the target 16-GB CPU laptop.  It remains a measured baseline, not the
    # production decision-maker.
    forest = RandomForestClassifier(n_estimators=10, max_depth=12, max_features=0.10,
                                    class_weight="balanced_subsample",
                                    n_jobs=4, random_state=SEED)
    print("[classifier] fitting tfidf_random_forest (CPU baseline)", flush=True)
    start = time.perf_counter(); forest.fit(tx, train.fraudulent); fit_seconds = time.perf_counter() - start
    cut, val_metric = threshold(forest.predict_proba(vx)[:, 1], val.fraudulent)
    start = time.perf_counter(); values = forest.predict_proba(qx)[:, 1]; infer_seconds = time.perf_counter() - start
    results.append(score("tfidf_random_forest", test.fraudulent, values, cut, infer_seconds, rss()))
    results[-1]["fit_seconds"] = fit_seconds; results[-1]["validation_metric"] = val_metric
    joblib.dump({"vectorizer": tree_vec, "classifier": forest}, artifacts / "tfidf_random_forest.joblib", compress=3)

    # Cached local multilingual sentence embeddings, followed by a linear head.
    embedding_result = {"status": "not_run"}
    try:
        if str(ROOT) not in sys.path:
            sys.path.insert(0, str(ROOT))
        print("[classifier] encoding multilingual embeddings", flush=True)
        from backend import models
        encoder = models.encoder()
        start = time.perf_counter()
        ex = encoder.encode(train.text.tolist(), batch_size=32, normalize_embeddings=True, show_progress_bar=False)
        ev = encoder.encode(val.text.tolist(), batch_size=32, normalize_embeddings=True, show_progress_bar=False)
        et = encoder.encode(test.text.tolist(), batch_size=32, normalize_embeddings=True, show_progress_bar=False)
        encode_seconds = time.perf_counter() - start
        head = LogisticRegression(max_iter=300, class_weight="balanced", C=2.0, solver="liblinear", random_state=SEED)
        start = time.perf_counter(); head.fit(ex, train.fraudulent); fit_seconds = time.perf_counter() - start
        cut, val_metric = threshold(head.predict_proba(ev)[:, 1], val.fraudulent)
        start = time.perf_counter(); values = head.predict_proba(et)[:, 1]; infer_seconds = time.perf_counter() - start
        embedding_result = score("multilingual_embedding_logistic", test.fraudulent, values, cut, infer_seconds,
                                 rss())
        embedding_result.update({"encode_seconds": encode_seconds, "fit_seconds": fit_seconds,
                                 "validation_metric": val_metric})
        joblib.dump(head, artifacts / "multilingual_embedding_logistic.joblib", compress=3)
    except Exception as error:
        embedding_result = {"status": "unavailable", "error": f"{type(error).__name__}: {error}"}
    results.append(embedding_result)

    output.mkdir(parents=True, exist_ok=True)
    receipt = {"status": "complete", "dataset": str(CSV), "dataset_sha256": hashlib.sha256(CSV.read_bytes()).hexdigest(),
               "seed": SEED, "cleaning": cleaning, "split": rows,
               "duplicate_policy": "drop exact duplicate normalized texts; group title/company/opening-description near duplicates",
               "fields_used": ["title", "location", "department", "company_profile", "description", "requirements", "benefits"],
               "vectorizer_fit_seconds": vectorizer_seconds, "models": results,
               "distilbert": {"status": "not_run", "reason": "No trusted local DistilBERT checkpoint is installed; no arbitrary download was performed."},
               "artifacts": str(artifacts)}
    (output / "training_receipt.json").write_text(json.dumps(receipt, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(receipt, ensure_ascii=False, indent=2))


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", type=Path, default=OUT)
    args = parser.parse_args()
    run(args.output)


if __name__ == "__main__":
    main()
