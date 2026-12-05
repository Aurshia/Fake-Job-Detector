"""Run frozen core cases with real Qwen and a deterministic component baseline."""

import argparse
from collections import Counter
import json
from pathlib import Path
from threading import Event, Thread
from time import perf_counter
from unittest.mock import patch

import psutil

from backend import models
from scripts.phase3_evaluate import load_cases, sha256
from scripts.phase4_evaluate import ENGINE_FILES, evaluate, summarize


class Resources:
    """Sample the benchmark process and local Ollama processes at one-second intervals."""

    def __init__(self):
        self.stop = Event()
        self.samples = []
        self.thread = Thread(target=self.collect, daemon=True)

    def collect(self):
        current = psutil.Process().pid
        processes = {}
        psutil.cpu_percent()
        started = perf_counter()
        while not self.stop.is_set():
            totals = {"python_rss": 0, "ollama_rss": 0, "python_cpu": 0.0, "ollama_cpu": 0.0}
            for found in psutil.process_iter(["name"]):
                name = found.info["name"] or ""
                if found.pid != current and not name.casefold().startswith(("ollama", "llama-server")):
                    continue
                process = processes.setdefault(found.pid, found)
                group = "python" if process.pid == current else "ollama"
                try:
                    totals[f"{group}_rss"] += process.memory_info().rss
                    totals[f"{group}_cpu"] += process.cpu_percent()
                except (psutil.NoSuchProcess, psutil.AccessDenied):
                    processes.pop(found.pid, None)
            self.samples.append(totals | {"seconds": round(perf_counter() - started, 3),
                                         "system_cpu": psutil.cpu_percent(),
                                         "system_used": psutil.virtual_memory().used})
            self.stop.wait(1)

    def __enter__(self):
        self.thread.start()
        return self

    def __exit__(self, *args):
        self.stop.set()
        self.thread.join()


def score_components(rows):
    counts = Counter()
    for row in rows:
        case, report = row["fixture"], row["report"]
        for key, value in case["job_expected"].items():
            correct = report["extraction"]["job"][key] == value
            counts["field_total"] += 1
            counts["field_correct"] += correct
            if value not in (None, [], ""):
                counts["present_total"] += 1
                counts["present_correct"] += correct
        actual = {item["category"] for item in report["content"]["indicators"] if item["certainty"] == "confirmed_in_text"}
        expected = set(case["confirmed"])
        counts["tp"] += len(actual & expected)
        counts["fp"] += len(actual - expected)
        counts["fn"] += len(expected - actual)
        actual_uncertain = {item["category"] for item in report["content"]["indicators"] if item["certainty"] == "uncertain"}
        counts["uncertain_indicators_correct"] += actual_uncertain == set(case["uncertain"])
        counts["source_correct"] += report["source"]["vacancy_status"] == case["expected"]["vacancy"]
    tp, fp, fn = (counts[metric] for metric in ("tp", "fp", "fn"))
    return dict(counts) | {
        "precision": tp / (tp + fp) if tp + fp else None,
        "recall": tp / (tp + fn) if tp + fn else None,
        "f1": 2 * tp / (2 * tp + fp + fn) if tp + fp + fn else None,
    }


def no_model(schema, *args, **kwargs):
    """Provide empty extraction and content proposals and disable semantic comparison."""
    if schema.__name__ == "SemanticFields":
        return schema()
    if schema.__name__ == "ModelAssessment":
        return schema(indicators=[])
    if schema.__name__ == "ModelComparison":
        return schema(findings=[])
    return None


def run(dataset, digest, output):
    assert sha256(dataset) == digest.lower() and models.ollama_ready()
    cases = load_cases(dataset)
    assert len(cases) >= 50 and len({case["id"] for case in cases}) == len(cases)
    sources = {name: sha256(name) for name in ENGINE_FILES}
    receipt = {"dataset": str(dataset), "dataset_sha256": digest.lower(), "source": sources,
               "model": models.OLLAMA_MODEL, "transport": "controlled webpage, real local model for hybrid",
               "baseline": "empty model proposals, no inference; compare component results",
               "hybrid": [], "deterministic": []}
    output.parent.mkdir(exist_ok=True, parents=True)
    with Resources() as resources:
        for case in cases:
            with patch.object(models, "chat", side_effect=no_model):
                receipt["deterministic"].append(evaluate(case))
            row = evaluate(case)
            receipt["hybrid"].append(row)
            print(case["id"], row["report"]["seconds"], row["report"]["decision"]["assessment"],
                  sorted(row["mismatches"]), flush=True)
            output.write_text(json.dumps(receipt, ensure_ascii=False, indent=2), encoding="utf-8")
    assert sha256(dataset) == digest.lower() and all(sha256(name) == value for name, value in sources.items())
    receipt["metrics"] = {mode: score_components(receipt[mode]) | {"decision": summarize(receipt[mode])}
                          for mode in ("hybrid", "deterministic")}
    receipt["resource_samples"] = resources.samples
    output.write_text(json.dumps(receipt, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"Completed {len(cases)} hybrid and {len(cases)} deterministic runs.", flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("dataset", type=Path)
    parser.add_argument("--sha256", required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    run(args.dataset, args.sha256, args.output)
