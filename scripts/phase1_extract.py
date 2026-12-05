"""Run only local structured extraction. No frontend, database or public requests."""

import argparse
import json
from pathlib import Path
from statistics import mean, median

from backend import models
from backend.job_extraction import JobInformation, extract_job

CRITICAL = set(JobInformation.model_fields) - {"responsibilities", "qualifications"}


def scores(expected, actual):
    checked = {}
    for field in JobInformation.model_fields:
        wanted = expected.get(field, [] if field == "application_urls" else None)
        value = actual[field]
        if isinstance(wanted, dict):
            passed = bool(value and wanted["contains"].casefold() in value.casefold())
        elif isinstance(wanted, str) and isinstance(value, str):
            passed = " ".join(wanted.casefold().split()) == " ".join(value.casefold().split())
        else:
            passed = wanted == value
        checked[field] = {"expected": wanted, "actual": value, "match": passed}
    return checked


def assess_grounding(text, result, checked, trace):
    normalized = " ".join(text.casefold().split())
    raw_proposals = raw_ungrounded = 0
    raw_ungrounded_fields = []
    for attempt in trace:
        try:
            response = json.loads(attempt["content"])
        except (TypeError, ValueError):
            continue
        if not isinstance(response, dict):
            continue
        for field, value in response.items():
            if not isinstance(value, str) or not value.strip():
                continue
            raw_proposals += 1
            if " ".join(value.casefold().split()) not in normalized:
                raw_ungrounded += 1
                raw_ungrounded_fields.append(field)

    populated = 0
    unsupported = []
    unexpected_critical = []
    for field, item in checked.items():
        actual = item["actual"]
        if actual in (None, "", []):
            continue
        populated += 1
        values = actual if isinstance(actual, list) else [actual]
        spans = result["evidence"].get(field, [])
        covered = {span["value"] for span in spans
                   if 0 <= span["start"] < span["end"] <= len(text)
                   and text[span["start"]:span["end"]] == span["quote"]}
        if any(value not in covered for value in values):
            unsupported.append(field)
        if field in CRITICAL:
            extra = set(values) - set(item["expected"]) if isinstance(item["expected"], list) else not item["match"]
            if extra:
                unexpected_critical.append(field)
    return {"raw_proposals": raw_proposals, "raw_ungrounded": raw_ungrounded,
            "raw_ungrounded_fields": raw_ungrounded_fields, "populated": populated,
            "unsupported": unsupported, "unexpected_critical": unexpected_critical}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--text-file", type=Path)
    mode.add_argument("--cases", type=Path)
    parser.add_argument("--only", nargs="+", help="Optional case IDs to rerun.")
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    if not models.ollama_ready():
        parser.exit(2, f"Start Ollama and make {models.OLLAMA_MODEL} available before running this benchmark.\n")
    model_name = models.OLLAMA_MODEL
    if args.text_file:
        trace = []
        result = extract_job(args.text_file.read_bytes().decode("utf-8-sig"), capture=trace)
        output = {"model": model_name, "result": result.model_dump(), "model_outputs": trace}
    else:
        cases = json.loads(args.cases.read_text(encoding="utf-8"))
        if args.only:
            valid_ids = {item["id"] for item in cases}
            if set(args.only) - valid_ids:
                parser.error("An --only case ID was not found.")
            cases = [item for item in cases if item["id"] in args.only]
        output = {"model": model_name, "cases": []}
        for case in cases:
            trace = []
            result = extract_job(case["text"], capture=trace)
            actual = result.model_dump()
            checked = scores(case["expected"], actual["job"])
            output["cases"].append({"id": case["id"], "source": case["source"], "text": case["text"],
                                    "result": actual, "fields": checked, "model_outputs": trace,
                                    "grounding": assess_grounding(case["text"], actual, checked, trace)})
            count = sum(field["match"] for field in checked.values())
            print(f'{case["id"]}: {count}/{len(checked)} fields, {result.status}, {result.seconds:.2f}s', flush=True)
            if args.output:
                write_result(args.output, output)
        records = output["cases"]
        totals = {}
        for key in JobInformation.model_fields:
            values = [case["fields"][key] for case in records]
            positives = [value for value in values if value["expected"] is not None and value["expected"] != []]
            totals[key] = {"correct": sum(value["match"] for value in values), "total": len(values),
                           "positive_correct": sum(value["match"] for value in positives),
                           "positive_total": len(positives)}
        output["summary"] = {
            "case_count": len(records), "fields": totals,
            "matches": sum(field["correct"] for field in totals.values()),
            "compared": sum(field["total"] for field in totals.values()),
            "positive_matches": sum(field["positive_correct"] for field in totals.values()),
            "positive_compared": sum(field["positive_total"] for field in totals.values()),
            "failed_cases": [case["id"] for case in records if not all(v["match"] for v in case["fields"].values())],
            **{key: sum(case["result"][key] for case in records) for key in (
                "model_attempts", "json_failures", "schema_failures", "seconds",
            )},
        }
        outputs = output["summary"]
        grounding = [case["grounding"] for case in records]
        outputs.update(
            populated_fields=sum(item["populated"] for item in grounding),
            unsupported_fields=sum(len(item["unsupported"]) for item in grounding),
            unexpected_critical_fields=sum(len(item["unexpected_critical"]) for item in grounding),
            raw_populated_proposals=sum(item["raw_proposals"] for item in grounding),
            raw_ungrounded_proposals=sum(item["raw_ungrounded"] for item in grounding),
            average_case_seconds=round(mean(case["result"]["seconds"] for case in records), 3),
            median_case_seconds=round(median(case["result"]["seconds"] for case in records), 3),
            average_ollama_seconds=round(mean(
                event["seconds"] for case in records for event in case["model_outputs"]
            ), 3) if any(case["model_outputs"] for case in records) else None,
        )
    if args.output:
        write_result(args.output, output)
    print(json.dumps(output.get("summary", output), indent=2, ensure_ascii=True))


def write_result(path, output):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(output, indent=2, ensure_ascii=False), encoding="utf-8")


if __name__ == "__main__":
    main()

