"""Summarize frozen API receipts and identify failed checks without relabeling cases."""

import json
from collections import Counter
from statistics import mean, median

from scripts.final_evaluate import ROOT, matches, read, summarize, write


def timings(rows):
    completed = [row["elapsed_seconds"] for row in rows if "report" in row]
    return {"n": len(completed), "mean": mean(completed) if completed else None,
            "median": median(completed) if completed else None}


def review(row):
    if "report" not in row:
        return {"id": row["id"], "error": row["error"]}
    report = row["report"]
    expected = row["expected"]
    source = report["source"]
    online = source.get("online") or {}
    job = report["extraction"]["job"]
    observed_indicators = sorted({item["category"] for item in report["content"]["indicators"]
                                  if item["certainty"] == "confirmed_in_text"})
    outcome = source["vacancy_status"]
    candidates = online.get("sources", [])
    statuses = {candidate["status"] for candidate in candidates}
    blocker = None
    if expected.get("matching_listed_vacancy") and outcome not in {"Matching public vacancy", "Official vacancy matched"}:
        target = next((item for item in candidates if row["source_url"] in (item["url"], item["final_url"])), None)
        if target:
            blocker = {"retrieved_no_vacancy": "reference page yielded no parsed vacancy",
                       "retrieved_unparsed": "reference page had unparsed vacancy content",
                       "inaccessible": "reference page could not be read",
                       "unrelated_vacancy": "recovered source identity fields did not agree",
                       "parsed": "parsed fields or provenance did not establish a match",
                       "expired": "reference page signaled expiration"}.get(target["status"], "source claim lacked qualifying corroboration")
        elif statuses and statuses <= {"inaccessible"}:
            blocker = "all retrieved candidates were inaccessible"
        else:
            blocker = "the reference vacancy URL was not reached in bounded discovery"
    return {
        "id": row["id"], "group": row["group"], "source_url": row["source_url"],
        "extraction_mismatches": {key: {"expected": value, "actual": job.get(key)} for key, value in
                                  expected.get("fields", {}).items() if not matches(value, job.get(key))},
        "expected_indicators": expected.get("indicators"), "observed_indicators": observed_indicators,
        "vacancy_expected": expected.get("matching_listed_vacancy"), "vacancy": outcome, "observed_blocker": blocker,
        "comparison_relations": {item["field"]: item["relation"] for item in source["comparisons"]},
        "discarded_model_comparisons": source["model_rejections"],
        "provider_responses": dict(Counter(a["status"] for a in online.get("queries", []))),
        "source_responses": dict(Counter(s["status"] for s in online.get("sources", []))),
        "unreadable_sources": [{"url": s["url"], "error": s["error"]} for s in online.get("sources", [])
                               if s["status"] in {"inaccessible", "retrieved_unparsed"}],
        "decision": report["decision"]["assessment"], "rule": report["decision"]["rule"],
        "recruiter_verified": report["recruiter_authenticity"] != "unverified", "coverage": report["verification"]["percent"],
        "limiting_findings": [f["id"] for f in report["decision"]["findings"]],
    }


def main():
    receipt = read(ROOT / "api-evaluation.json")
    rows = receipt["rows"]
    extras = [name for name in ("supplemental", "ats-followup") if (ROOT / f"{name}-api.json").exists()]
    for name in extras:
        rows = rows + read(ROOT / f"{name}-api.json")["rows"]
    per_group = {group: summarize([row for row in rows if row["group"] == group])
                 for group in sorted({row["group"] for row in rows})}
    public_groups = {"pakistan_government", "employer_ats_feed", "public_board"}
    public = [row for row in rows if row["group"] in public_groups]
    # Two listings in the same employer and job family were retained in the frozen run.
    # Also publish a sensitivity result with only the first of these source IDs.
    public_distinct = [row for row in public if row["id"] != "public-37"]
    reports = [row["report"] for row in rows if "report" in row]
    interrupted = read(ROOT / "interrupted-timings.json") if (ROOT / "interrupted-timings.json").exists() else {}
    active = [row for row in rows if row["id"] not in interrupted]
    active_reports = [row["report"] for row in active if "report" in row]
    stages = {name: [r["stages"][name]["seconds"] for r in active_reports] for name in active_reports[0]["stages"]} if active_reports else {}
    output = {"completed": len(rows), "total": len(read(ROOT / "evaluation-inputs.json")) +
              sum(len(read(ROOT / f"{name}-inputs.json")) for name in extras),
              "input_sha256": receipt["input_sha256"], "cohorts": per_group, "public_all": summarize(public),
              "public_distinct": summarize(public_distinct), "recruiter_verified": sum(r["recruiter_authenticity"] != "unverified" for r in reports),
              "interrupted_timings": interrupted, "timing_all_active": timings(active),
              "timing_public_active": timings([row for row in active if row["group"] in public_groups]),
              "timing_by_group_active": {group: timings([row for row in active if row["group"] == group]) for group in per_group},
              "stage_seconds": {name: {"mean": mean(t), "median": median(t)} for name, t in stages.items()},
              "case_review": [review(row) for row in rows]}
    write(ROOT / "review.json", output)
    print(json.dumps({key: value for key, value in output.items() if key != "case_review"}, indent=2))


if __name__ == "__main__":
    main()
