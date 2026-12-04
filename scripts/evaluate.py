import argparse
import json
from pathlib import Path
from time import perf_counter

import pandas as pd
import plotly.express as px
from pydantic import BaseModel
from sklearn.metrics import accuracy_score, confusion_matrix, precision_recall_fscore_support
from sklearn.model_selection import train_test_split

from backend import analysis, models


class Prediction(BaseModel):
    fraudulent: bool | None


def metrics(labels, predictions, seconds):
    retained = [(label, prediction) for label, prediction in zip(labels, predictions) if prediction is not None]
    result = {"cases": len(labels), "classified": len(retained), "coverage": len(retained) / len(labels),
              "abstention_rate": 1 - len(retained) / len(labels),
              "average_inference_seconds": seconds / len(labels),
              "accuracy_all_cases_abstentions_count_as_incorrect": sum(a == b for a, b in retained) / len(labels)}
    if retained:
        actual, predicted = zip(*retained)
        tn, fp, fn, tp = confusion_matrix(actual, predicted, labels=[0, 1]).ravel().tolist()
        precision, recall, f1, _ = precision_recall_fscore_support(actual, predicted, average="binary",
                                                                 zero_division=0)
        result.update(accuracy_classified=accuracy_score(actual, predicted), precision=precision,
                      recall=recall, f1=f1, confusion_matrix=[[tn, fp], [fn, tp]],
                      false_positive_rate=fp / (tn + fp) if tn + fp else None,
                      false_negative_rate=fn / (fn + tp) if fn + tp else None)
    return result


def main():
    parser = argparse.ArgumentParser(description="Evaluate JobShield offline with an EMSCAD-format CSV.")
    parser.add_argument("csv", type=Path)
    parser.add_argument("--output", type=Path, default=Path("data/evaluation/results"))
    parser.add_argument("--test-limit", type=int, help="Stratified subset of the held-out partition.")
    parser.add_argument("--without-llm", action="store_true")
    arguments = parser.parse_args()
    df = pd.read_csv(arguments.csv)
    fields = ["title", "location", "department", "salary_range", "company_profile", "description",
              "requirements", "benefits"]
    if not {"description", "fraudulent"}.issubset(df.columns):
        parser.error("The CSV must contain description and fraudulent columns.")
    fields = [field for field in fields if field in df.columns]
    df = df[df["fraudulent"].isin([0, 1])].copy()
    df["text"] = df[fields].fillna("").astype(str).apply(
        lambda row: "\n".join(f"{key}: {value}" for key, value in row.items() if value), axis=1
    )
    df = df[df["text"].astype(bool)].drop_duplicates(subset=["text"], keep=False)
    develop, holdout = train_test_split(df, test_size=0.25, stratify=df["fraudulent"], random_state=42)
    thresholds = [25, 30, 35, 45, 60]
    scores = [sum(rule.weight for rule in analysis.indicators(text, {})) for text in develop["text"]]
    chosen = max(thresholds, key=lambda threshold: metrics(
        develop["fraudulent"], [score >= threshold for score in scores], 0)["f1"])
    if arguments.test_limit and arguments.test_limit < len(holdout):
        if arguments.test_limit < 2:
            parser.error("--test-limit must be at least two.")
        # Weighted sampling retains a positive case in small pilot runs.
        positive = max(1, round(arguments.test_limit * holdout["fraudulent"].mean()))
        holdout = pd.concat([
            holdout[holdout["fraudulent"] == 1].sample(n=positive, random_state=42),
            holdout[holdout["fraudulent"] == 0].sample(n=arguments.test_limit - positive, random_state=42),
        ]).sample(frac=1, random_state=42)
    labels = holdout["fraudulent"].tolist()
    start = perf_counter()
    baseline = [int(develop["fraudulent"].mode().iat[0])] * len(labels)
    outputs = {"majority": metrics(labels, baseline, perf_counter() - start)}
    start = perf_counter()
    scores = [sum(rule.weight for rule in analysis.indicators(text, {})) for text in holdout["text"]]
    outputs["rules"] = metrics(labels, [score >= chosen for score in scores], perf_counter() - start)
    if not arguments.without_llm:
        predictions = []
        start = perf_counter()
        if not models.ollama_ready():
            parser.error("Start Ollama with qwen2.5:3b-instruct, or use --without-llm.")
        for text in holdout["text"]:
            prediction = models.chat(Prediction,
                "Classify fraud from the text alone. Use null when there is insufficient information. "
                "No public verification has been performed.", {"advertisement": text[:2600]})
            predictions.append(prediction.fraudulent if prediction else None)
            print(f"Completed local inference {len(predictions)}/{len(labels)}", flush=True)
        seconds = perf_counter() - start
        outputs["llm"] = metrics(labels, predictions, seconds)
        outputs["combined"] = metrics(labels, [
            True if score >= chosen else prediction for score, prediction in zip(scores, predictions)
        ], seconds + outputs["rules"]["average_inference_seconds"] * len(labels))
    arguments.output.mkdir(parents=True, exist_ok=True)
    payload = {"mode": "offline", "rule_threshold_development_only": chosen, "development_size": len(develop),
               "held_out_cases": len(labels), "held_out_positive": sum(labels), "methods": outputs}
    output = arguments.output / "metrics.json"
    output.write_text(json.dumps(payload, indent=2), encoding="utf-8")
    figure = px.bar(pd.DataFrame(outputs).T.reset_index(names="method"), x="method", y="accuracy_all_cases_abstentions_count_as_incorrect")
    figure.write_html(arguments.output / "accuracy.html", include_plotlyjs=True)
    print(json.dumps(payload, indent=2))


if __name__ == "__main__":
    main()

