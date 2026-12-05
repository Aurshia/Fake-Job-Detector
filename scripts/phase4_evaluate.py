"""Evaluate the unified pipeline with controlled webpages and the installed local model."""

import argparse
import json
from collections import Counter
from pathlib import Path
from statistics import mean, median
from unittest.mock import patch

from backend import models, retrieval
from backend.investigation import InvestigationRequest, investigate
from scripts.phase3_evaluate import FILES, fixture_fetch, load_cases, sha256

ENGINE_FILES = (*FILES, "backend/investigation.py", "backend/job_extraction.py",
                "backend/content_risk.py", "backend/models.py")
SCHEMAS = {"SemanticFields": "extraction", "ModelAssessment": "content",
           "ModelComparison": "source", "ExplanationSelection": "explanation"}
VERIFIED = "Verified vacancy — low observed risk"
UNCERTAIN = {"Unverified", "Insufficient information"}


def evidence_checks(case, report):
    def resolve(pointer):
        value = report
        for part in pointer.removeprefix("/").split("/"):
            value = value[int(part)] if isinstance(value, list) else value[part]
        return value is not None

    text = case["text"]
    results = [
        text[item["start"]:item["end"]] == item["quote"]
        for items in report["extraction"]["evidence"].values() for item in items
    ]
    results.extend(text[quote["start"]:quote["end"]] == quote["excerpt"]
                   for item in report["content"]["indicators"] for quote in item["evidence"])
    results.extend(resolve(pointer) for finding in report["decision"]["findings"] for pointer in finding["references"])
    for item in report["source"]["comparisons"]:
        if item["method"] == "local_model":
            value = item["source_evidence"]
            page = report["source"]["page"]
            allowed = [page["job_title"], *page["locations"], *page["sections"].values()]
            results.append(any(candidate and value in candidate for candidate in allowed))
            results.append(" ".join(item["ad_evidence"].split()) in " ".join(text.split()))
    return {"correct": sum(results), "total": len(results)}


def evaluate(case):
    capture = {stage: [] for stage in SCHEMAS.values()}
    stages, skipped_calls = [], []
    real_chat = models.chat

    def controlled_chat(schema, *args, **kwargs):
        stage = SCHEMAS[schema.__name__]
        if stage in case.get("fail", []):
            skipped_calls.append(stage)
            return None
        return real_chat(schema, *args, **kwargs)

    def fetch(url):
        if not case.get("url"):
            raise AssertionError("Unexpected retrieval for a fixture with no URL.")
        return fixture_fetch(case, url)

    request = InvestigationRequest(text=case["text"], job_url=case.get("url"),
                                   explain_with_ai=case.get("explain_with_ai", False))
    with (patch.object(models, "chat", side_effect=controlled_chat),
          patch.object(retrieval, "fetch_job_page", side_effect=fetch) as transport):
        report = investigate(request, progress=lambda stage, state: stages.append([stage, state]), capture=capture)
    assert transport.call_count == bool(case.get("url"))
    result = report.model_dump(mode="json")
    observed = {"assessment": report.decision.assessment, "vacancy": report.source.vacancy_status,
                "channel": report.application_channel, "partial": report.partial}
    mismatches = {key: {"expected": value, "actual": observed[key]} for key, value in case["expected"].items()
                  if key != "paired" and observed[key] != value}
    return {"fixture": case, "report": result, "mismatches": mismatches, "progress": stages, "raw_model": capture,
            "simulated_failures": skipped_calls, "grounding": evidence_checks(case, result)}


def summarize(rows):
    pairs = [(row["fixture"]["expected"]["assessment"], row["report"]["decision"]["assessment"]) for row in rows]
    by_class = {}
    for value in sorted({expected for expected, _ in pairs}):
        tp = sum(expected == actual == value for expected, actual in pairs)
        fp = sum(actual == value and expected != value for expected, actual in pairs)
        fn = sum(expected == value and actual != value for expected, actual in pairs)
        by_class[value] = {"tp": tp, "fp": fp, "fn": fn, "precision": tp / (tp + fp) if tp + fp else None,
                           "recall": tp / (tp + fn) if tp + fn else None}
    seconds = [row["report"]["seconds"] for row in rows]
    stage_time = {name: mean(row["report"]["stages"][name]["seconds"] for row in rows)
                  for name in rows[0]["report"]["stages"]}
    return {
        "assessments_correct": sum(expected == actual for expected, actual in pairs),
        "exact_cases": sum(not row["mismatches"] for row in rows), "cases": len(rows), "per_category": by_class,
        "false_reassurance": {"count": sum(actual == VERIFIED and expected != VERIFIED for expected, actual in pairs),
                             "opportunities": sum(expected != VERIFIED for expected, _ in pairs)},
        "incorrect_high_fraud_risk": {
            "count": sum(actual == "High fraud risk" and expected != actual for expected, actual in pairs),
            "opportunities": sum(expected != "High fraud risk" for expected, _ in pairs),
        },
        "appropriate_uncertainty": {
            "count": sum(expected in UNCERTAIN and actual in UNCERTAIN for expected, actual in pairs),
            "opportunities": sum(expected in UNCERTAIN for expected, _ in pairs),
        },
        "evidence_checks": {key: sum(row["grounding"][key] for row in rows) for key in ("correct", "total")},
        "timing": {"mean": mean(seconds), "median": median(seconds), "max": max(seconds), "by_stage": stage_time},
        "observed_model_attempts": dict(sum((Counter(row["report"]["model_calls"]) for row in rows), Counter())),
    }


def run(dataset, expected_hash, output):
    dataset_hash = sha256(dataset)
    if dataset_hash != expected_hash.lower() or not models.ollama_ready():
        raise SystemExit("Expected a matching frozen dataset and the installed local model.")
    engines = {name: sha256(name) for name in ENGINE_FILES}
    cases = load_cases(dataset)
    assert cases and len({case["id"] for case in cases}) == len(cases)
    result = {"dataset": str(dataset), "dataset_sha256": dataset_hash, "source": engines,
              "model": models.OLLAMA_MODEL, "transport": "controlled webpage fixture; actual local model unless specified",
              "cases": []}
    output.parent.mkdir(parents=True, exist_ok=True)
    for case in cases:
        row = evaluate(case)
        result["cases"].append(row)
        print(f'{case["id"]} {row["report"]["seconds"]:.3f}s {row["report"]["decision"]["assessment"]} '
              f'mismatches={list(row["mismatches"])}', flush=True)
        output.write_text(json.dumps(result, indent=2, ensure_ascii=False), encoding="utf-8")
    assert sha256(dataset) == dataset_hash and all(sha256(path) == value for path, value in engines.items())
    result["metrics"] = summarize(result["cases"])
    output.write_text(json.dumps(result, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"Completed {len(cases)} cases. Receipt: {output}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("dataset", type=Path)
    parser.add_argument("--sha256", required=True)
    parser.add_argument("--output", required=True, type=Path)
    args = parser.parse_args()
    run(args.dataset, args.sha256, args.output)
