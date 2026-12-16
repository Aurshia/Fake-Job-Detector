"""Score the saved model comparison receipts against the frozen protocol."""

import re
from collections import Counter
from json import JSONDecodeError, JSONDecoder, loads
from statistics import mean, median

from backend.source_registry import words
from scripts.model_comparison import FIELDS, ROOT, SEMANTIC, read, write


def equivalent(actual, expected):
    if isinstance(expected, dict):
        return isinstance(actual, str) and expected["contains"].casefold() in actual.casefold()
    if isinstance(expected, list):
        if isinstance(actual, list):
            return actual == expected
        return any(equivalent(actual, item) for item in expected)
    return words(actual) == words(expected) if isinstance(actual, str) and isinstance(expected, str) else actual == expected


def exact_span(excerpt, text):
    return " ".join(excerpt.split()).casefold() in " ".join(text.split()).casefold()


def breakdown(cases, rows):
    total, positive, missing, hallucinated, grounding = (Counter() for _ in range(5))
    field_scores = {field: Counter() for field in FIELDS}
    errors = []
    for row in rows:
        case = cases[row["id"]]
        actual = row.get("result", {}).get("job", {})
        # Phase 1 defined omitted fields as null (URLs empty). The three long real ads have a curated subset.
        expected = ({field: case["expected"].get(field, [] if field == "application_urls" else None) for field in FIELDS}
                    if case.get("source") else case["expected"])
        for field, gold in expected.items():
            prediction = actual.get(field)
            correct = equivalent(prediction, gold) if actual else False
            total["n"] += 1
            total["correct"] += correct
            field_scores[field]["n"] += 1
            field_scores[field]["correct"] += correct
            bucket = positive if gold else missing
            bucket["n"] += 1
            bucket["correct"] += correct
            if not gold and prediction:
                hallucinated[field] += 1
            if not correct:
                errors.append({"id": row["id"], "field": field, "expected": gold, "actual": prediction})
        for call in row["calls"]:
            if call["schema"] != "SemanticFields" or call["state"] != "valid":
                continue
            proposed = read_json_call(call)
            data = read_json_input(call)
            for key in SEMANTIC:
                if proposal := proposed.get(key):
                    grounding["proposed"] += 1
                    grounding["nonverbatim"] += not exact_span(proposal, data["advertisement"])
    return {"total": dict(total), "positive": dict(positive), "missing": dict(missing),
            "missing_field_fills": dict(hallucinated), "raw_semantic_grounding": dict(grounding),
            "fields": {key: dict(value) for key, value in field_scores.items()}, "errors": errors}


def raw_semantic_fields(cases, rows):
    """Score whether a grounded model proposal recovered each known populated semantic field."""
    tally = Counter()
    for row in rows:
        expected = cases[row["id"]]["expected"]
        proposals = [(read_json_call(call), read_json_input(call)["advertisement"])
                     for call in row["calls"] if call["schema"] == "SemanticFields" and call["state"] == "valid"]
        for field in SEMANTIC:
            if not expected.get(field):
                continue
            tally["expected_positive"] += 1
            tally["recovered"] += any(proposal.get(field) and exact_span(proposal[field], text)
                                      and equivalent(proposal[field], expected[field]) for proposal, text in proposals)
    return dict(tally)


def read_json_call(call):
    return loads(call["output"])


def read_json_input(call):
    return loads(call["input"]["messages"][-1]["content"])


def classification(cases, rows, *, raw=False):
    counts = Counter()
    failures = []
    for row in rows:
        case = cases[row["id"]]
        gold = set(case["confirmed"])
        if raw:
            proposals = [item for call in row["calls"] if call["state"] == "valid"
                         for item in read_json_call(call)["indicators"]]
            counts["proposals"] += len(proposals)
            counts["ungrounded_proposals"] += sum(not exact_span(item["excerpt"], case["text"]) for item in proposals)
            predicted = {item["category"] for item in proposals if item["certainty"] == "confirmed_in_text"
                         and exact_span(item["excerpt"], case["text"])}
        else:
            predicted = {item["category"] for item in row.get("result", {}).get("indicators", [])
                         if item["certainty"] == "confirmed_in_text"}
        counts.update(tp=len(gold & predicted), fp=len(predicted - gold), fn=len(gold - predicted))
        if predicted != gold:
            failures.append({"id": row["id"], "expected": sorted(gold), "actual": sorted(predicted)})
    tp, fp, fn = (counts[name] for name in ("tp", "fp", "fn"))
    return dict(counts) | {"precision": tp/(tp+fp) if tp+fp else 0, "recall": tp/(tp+fn) if tp+fn else 0,
                           "f1": 2*tp/(2*tp+fp+fn) if 2*tp+fp+fn else 0, "failures": failures}


def evidence(cases, rows):
    outcomes = []
    correct = total = 0
    for row in rows:
        expected = cases[row["id"]]["expected"]
        actual = {field: row.get("exact_grounded", {}).get(field, "abstain") for field in expected}
        valid = any(call["state"] == "valid" for call in row["calls"])
        correct += sum(actual[field] == gold and valid for field, gold in expected.items())
        total += len(expected)
        outcomes.append({"id": row["id"], "expected": expected, "actual": actual, "valid_response": valid,
                         "ungrounded": len(row.get("rejected", []))})
    return {"correct": correct, "total": total, "cases": outcomes}


def image_coverage(lines, transcript):
    """Count exact reference phrase coverage, insensitive to line breaks and surrounding UI text."""
    body = " " + words(transcript) + " "
    expected = [words(line) for line in lines]
    missing = [line for line in expected if f" {line} " not in body]
    vocabulary = Counter(words(transcript).split())
    reference = Counter(" ".join(expected).split())
    return {"recognized_lines": len(expected) - len(missing), "reference_lines": len(expected), "missing": missing,
            "reference_words": reference.total(), "matched_word_occurrences": (vocabulary & reference).total()}


def image_fields(expected, result):
    return {field: equivalent(result.get(field), value) for field, value in expected.items()}


def incomplete_transcript(call):
    if call.get("state") != "length":
        return None
    prefix = re.match(r'\s*\{\s*"transcription"\s*:\s*(")', call.get("output") or "")
    if not prefix:
        return None
    raw_string = call["output"][prefix.start(1):]
    for candidate in (raw_string, raw_string + '"'):
        try:
            return JSONDecoder().raw_decode(candidate)[0]
        except JSONDecodeError:
            pass
    return None


def aggregate(model, protocol):
    rows = model["rows"]
    groups = {stage: [row for row in rows if row["stage"] == stage] for stage in
              ("latency", "extraction", "fraud", "fixed_evidence", "live", "vision")}
    indexed = {key: {case["id"]: case for case in values} for key, values in protocol.items()}
    states = Counter(call["state"] for row in rows if row["stage"] != "latency" for call in row["calls"])
    calls = [call for row in rows for call in row["calls"]]
    text_calls = [call for row in rows if row["stage"] not in {"latency", "vision"} for call in row["calls"]]
    latencies = [call["seconds"] for call in text_calls]
    speeds = [call["eval_count"] * 1e9 / call["eval_duration"] for call in text_calls if call.get("eval_duration")]
    timings = [{"seconds": row["wall_seconds"], "cold": not row["loaded_before"],
                "load_seconds": (row["calls"][0].get("load_duration") or 0) / 1e9}
               for row in groups["latency"] if row["calls"]]
    live = []
    for row in groups["live"]:
        report = row.get("result")
        if not report:
            live.append({"id": row["id"], "error": row.get("error")})
            continue
        source = report["source"]
        online = source.get("online") or {}
        live.append({"id": row["id"], "decision": report["decision"]["assessment"],
                     "coverage": report["verification"]["percent"], "source_status": source["vacancy_status"],
                     "search_status": online.get("status"),
                     "queries": len(online.get("queries", [])), "sources": len(online.get("sources", [])),
                     "sources_in_llm": sum(call["schema"] == "ModelComparison" for call in row["calls"]),
                     "seconds": row["wall_seconds"]})
    vision = {}
    for row in groups["vision"]:
        prediction = row.get("vision") or {}
        call = row["calls"][0] if row["calls"] else {}
        transcript = prediction.get("transcription")
        partial = incomplete_transcript(call)
        vision[row["id"]] = {"status": call.get("state", "error"), "error": call.get("error", row.get("error")),
                             "phrases": image_coverage(row["reference"]["lines"], transcript) if transcript is not None else None,
                             "incomplete_phrases": image_coverage(row["reference"]["lines"], partial) if partial is not None else None,
                             "fields": image_fields(row["reference"]["fields"], prediction) if prediction else {},
                             "seconds": row["wall_seconds"], "peak_ollama_rss_bytes":
                                 max((call["ollama_peak_rss_bytes"] for call in row["calls"]), default=0)}
    text_states = Counter(call["state"] for call in text_calls)
    return {"status": model["status"], "completed_counts": {key: len(values) for key, values in groups.items()},
            "metadata": model["metadata"],
            "extraction": breakdown(indexed["extraction"], groups["extraction"]),
            "raw_semantic_extraction": raw_semantic_fields(indexed["extraction"], groups["extraction"]),
            "hybrid_fraud": classification(indexed["fraud"], groups["fraud"]),
            "raw_grounded_fraud": classification(indexed["fraud"], groups["fraud"], raw=True),
            "fixed_evidence": evidence(indexed["fixed_evidence"], groups["fixed_evidence"]), "states": dict(states),
            "text_states": dict(text_states),
            "mean_text_seconds": mean(latencies) if latencies else None, "median_output_tokens_per_second": median(speeds) if speeds else None,
            "peak_ollama_rss_bytes": max((call["ollama_peak_rss_bytes"] for call in calls), default=0),
            "min_system_available_bytes": min((call["system_min_available_bytes"] for call in calls), default=0),
            "latency_probes": timings, "live": live, "vision": vision}


def main():
    protocol = read(ROOT / "protocol.json")
    results = {}
    for file in sorted(ROOT.glob("qwen*.json")):
        model = read(file)
        context = model["options"]["num_ctx"]
        suffix = " supplemental" if file.stem.endswith("-supplemental") else f" {context} ctx" if context != 4096 else ""
        if file.stem.endswith("-vision-fields"):
            suffix = " vision fields"
        key = model["model"] + suffix
        results[key] = aggregate(model, protocol)
    if (ROOT / "ocr.json").exists():
        results["tesseract"] = {key: {"phrases": image_coverage(row["reference"]["lines"], row["preview"]["text"]),
                                     "fields": image_fields(row["reference"]["fields"], row["extraction"]["job"]),
                                     "seconds": row["seconds"], "ocr_wall_seconds": row["ocr_wall_seconds"], "memory": row["memory"]}
                                for key, row in read(ROOT / "ocr.json").items()}
    write(ROOT / "metrics.json", results)


if __name__ == "__main__":
    main()
