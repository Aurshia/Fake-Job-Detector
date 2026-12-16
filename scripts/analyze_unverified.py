"""Classify Unverified outcomes in the frozen evaluation without changing labels."""

import json
import sys
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from scripts.final_evaluate import matches


ROOT = Path(__file__).resolve().parents[1] / "data" / "evaluation" / "final"


def load_rows():
    rows = json.loads((ROOT / "api-evaluation.json").read_text(encoding="utf-8"))["rows"]
    for name in ("supplemental", "ats-followup"):
        path = ROOT / f"{name}-api.json"
        if path.exists():
            rows.extend(json.loads(path.read_text(encoding="utf-8"))["rows"])
    return rows


def classify(row):
    report = row.get("report") or {}
    if report.get("decision", {}).get("assessment") != "Unverified":
        return None
    source = report.get("source") or {}
    online = source.get("online") or {}
    attempts = online.get("queries") or []
    sources = online.get("sources") or []
    statuses = {item.get("status") for item in sources}
    provider_statuses = {item.get("status") for item in attempts}
    mismatches = row.get("expected", {}).get("fields", {})
    actual = (report.get("extraction") or {}).get("job") or {}
    extraction_failure = any(not matches(value, actual.get(key)) for key, value in mismatches.items())
    if extraction_failure:
        category = "information_extraction_failure"
    elif (source.get("selected_url") or {}).get("status") in {"invalid", "conflicting"}:
        category = "url_validation_failure"
    elif source.get("vacancy_status") in {"Matching public vacancy", "Official vacancy matched"}:
        category = "incorrect_decision_logic"
    elif source.get("model_rejections", 0) and any(item.get("status") == "parsed" for item in sources):
        category = "evidence_validation_or_comparison_failure"
    elif "retrieved_unparsed" in statuses:
        category = "incorrect_webpage_parsing"
    elif "inaccessible" in statuses or online.get("status") == "retrieval_failed":
        category = "website_retrieval_failure"
    elif any("javascript" in (item.get("error") or "").casefold() for item in sources):
        category = "javascript_dependent_content"
    elif attempts and all(status in {"failed", "timed_out"} for status in provider_statuses):
        category = "search_provider_failure"
    elif attempts and all(status == "empty" for status in provider_statuses):
        category = "empty_search_results"
    elif not attempts and not sources:
        category = "genuinely_insufficient_public_information"
    elif statuses <= {"retrieved_no_vacancy", "unrelated_vacancy", "expired"}:
        category = "genuinely_insufficient_public_information"
    else:
        category = "genuinely_insufficient_public_information"
    secondary = []
    if "retrieved_no_vacancy" in statuses:
        secondary.append("retrieved_page_without_parsed_vacancy")
    if "inaccessible" in statuses:
        secondary.append("external_access_or_http_failure")
    if "timed_out" in provider_statuses:
        secondary.append("provider_timeout")
    if report.get("source", {}).get("model_rejections", 0):
        secondary.append("semantic_model_output_rejected")
    return {
        "id": row.get("id"),
        "group": row.get("group"),
        "category": category,
        "secondary": secondary,
        "vacancy_status": source.get("vacancy_status"),
        "online_status": online.get("status"),
        "source_statuses": sorted(statuses),
        "provider_statuses": sorted(provider_statuses),
        "model_rejections": source.get("model_rejections", 0),
    }


def main():
    rows = [item for row in load_rows() if (item := classify(row))]
    output = {"total_unverified": len(rows), "counts": Counter(item["category"] for item in rows), "cases": rows}
    print(json.dumps(output, indent=2, ensure_ascii=False, default=dict))


if __name__ == "__main__":
    main()
