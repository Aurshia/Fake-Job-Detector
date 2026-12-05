"""Compare evidence matching with controlled pages and the actual local model."""

import argparse
import hashlib
from html import escape
import json
from pathlib import Path
from statistics import mean
from unittest.mock import patch

import httpx

from backend import models, retrieval
from backend.job_extraction import ExtractionResult, JobInformation
from backend.source_verification import verify_source

SEEN = "2026-12-04T12:00:00+00:00"
FILES = ("backend/source_verification.py", "backend/source_registry.py", "backend/vacancy_page.py",
         "backend/retrieval.py", "config/company_registry.json")


def sha256(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def load_cases(path):
    return [json.loads(line) for line in Path(path).read_text(encoding="utf-8").splitlines() if line.strip()]


def materialize(case):
    keys = {
        "company_name": "Company", "job_title": "Job title", "job_id": "Job ID", "location": "Location",
        "contact_email": "Contact email", "claimed_employer_domain": "Company website",
        "responsibilities": "Responsibilities", "qualifications": "Qualifications",
        "application_instructions": "Application instructions",
    }
    advertised = dict(case["job"])
    text = "\n".join(f"{keys[field]}: {value}" for field, value in advertised.items())
    app_url = case.get("ad_url", case.get("url"))
    if app_url:
        text += f"\nApplication URL: {app_url}"
    if "extra" in case:
        text += f'\n{case["extra"]}'
    advertised.pop("application_instructions", None)
    extraction = ExtractionResult(
        job=JobInformation(**advertised, application_urls=[app_url] if app_url else []),
        evidence={}, status="complete", warnings=[], model=models.OLLAMA_MODEL, input_chars=len(text),
        chunks=1, model_attempts=0, json_failures=0, schema_failures=0, seconds=0,
    )
    return text, extraction


def fixture_fetch(case, url):
    assert url == case["url"], "Unexpected network target in the controlled test."
    if code := case.get("respond"):
        response = httpx.Response(code, request=httpx.Request("GET", url))
        response.raise_for_status()
    final = case.get("final_url", url)
    if "html" in case:
        html = case["html"]
    else:
        page = case["page"]
        record = {"@context": "https://schema.org", "@type": "JobPosting", "title": page["job_title"],
                  "hiringOrganization": {"@type": "Organization", "name": page["company_name"]}}
        if page.get("job_id"):
            record["identifier"] = {"@type": "PropertyValue", "value": page["job_id"]}
        if page.get("location"):
            record["jobLocation"] = {"address": {"addressLocality": page["location"]}}
        for field, key in (("responsibilities", "responsibilities"), ("qualifications", "qualifications"),
                           ("application_instructions", "applicationInstructions"), ("valid_through", "validThrough")):
            if field in page:
                record[key] = page[field]
        html = (f'<title>{escape(page["job_title"])}</title><script type="application/ld+json">'
                + json.dumps(record, ensure_ascii=False).replace("<", "\\u003c")
                + f'</script><main>{escape(page.get("extra", ""))}</main>')
    title, published, excerpt, metadata = retrieval.page_data(html.encode("utf-8"), "utf-8")
    return final, SEEN, (title, published, excerpt, [*metadata, {"redirect_chain": [final] if final != url else []}])


def checks(case, result):
    actual = {
        "vacancy_status": result.vacancy_status,
        "selected": result.selected_url.status if result.selected_url else None,
        "app": result.application_urls[0].status if result.application_urls else None,
        "email": result.contact_email.status,
        "employer": result.employer_domain.status,
    }
    actual.update((item.field, item.relation) for item in result.comparisons)
    expected = case["expected"]
    expected = {key: value for key, value in expected.items() if key != "fields"} | expected.get("fields", {})
    return {key: {"expected": want, "actual": actual.get(key), "match": actual.get(key) == want}
            for key, want in expected.items()}


def evaluate(case, use_llm):
    text, extracted = materialize(case)
    trace = []
    with patch.object(retrieval, "fetch_job_page", side_effect=lambda url: fixture_fetch(case, url)) as transport:
        result = verify_source(text, case.get("url"), use_llm=use_llm, capture=trace, extraction=extracted)
    assert transport.call_count == (1 if case.get("url") else 0)
    assert [item.value for item in result.application_urls] == extracted.job.application_urls
    assert (result.selected_url.value if result.selected_url else None) == case.get("url")
    return {"result": result.model_dump(mode="json"), "checks": checks(case, result), "raw_model": trace}


def summary(rows, mode):
    scores = {}
    checks_by_case = [row[mode]["checks"] for row in rows]
    field_names = {"company_name", "job_title", "job_id", "location", "responsibilities",
                   "qualifications", "application_instructions"}
    for group, keys in (("all", None), ("evidence_fields", field_names),
                        ("semantic_fields", {"responsibilities", "qualifications", "application_instructions", "location"}),
                        ("vacancy_status", {"vacancy_status"})):
        values = [value["match"] for checks in checks_by_case for name, value in checks.items()
                  if keys is None or name in keys]
        scores[group] = {"correct": sum(values), "total": len(values)}
    scores["exact_cases"] = sum(all(check["match"] for check in checks.values()) for checks in checks_by_case)
    scores["mean_seconds"] = mean(row[mode]["result"]["seconds"] for row in rows)
    scores["model_invocations"] = sum(len(row[mode]["raw_model"]) for row in rows)
    return scores


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("dataset", type=Path)
    parser.add_argument("--sha256", required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    dataset_hash = sha256(args.dataset)
    if dataset_hash != args.sha256.lower() or not models.ollama_ready():
        raise SystemExit("Expected a matching frozen dataset and the installed local model.")
    source = {file: sha256(file) for file in FILES}
    rows = []
    for case in load_cases(args.dataset):
        row = {"id": case["id"], "text": materialize(case)[0], "fixture": case,
               "deterministic": evaluate(case, False), "hybrid": evaluate(case, True)}
        rows.append(row)
        failures = [name for name, check in row["hybrid"]["checks"].items() if not check["match"]]
        print(f'{case["id"]} {row["hybrid"]["result"]["seconds"]:.3f}s mismatches={failures}', flush=True)
    if sha256(args.dataset) != dataset_hash or any(sha256(file) != digest for file, digest in source.items()):
        raise SystemExit("Frozen data or implementation changed during evaluation.")
    receipt = {"dataset": str(args.dataset), "sha256": dataset_hash, "source": source,
               "model": models.OLLAMA_MODEL, "page_transport": "controlled fixture; no live HTTP",
               "extraction": "manually specified Phase 1 fields",
               "metrics": {mode: summary(rows, mode) for mode in ("deterministic", "hybrid")}, "cases": rows}
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(receipt, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"Completed {len(rows)} controlled cases. Receipt: {args.output}")


if __name__ == "__main__":
    main()
