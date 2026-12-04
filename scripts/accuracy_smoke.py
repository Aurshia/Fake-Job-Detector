"""Optional accuracy smoke run using installed local models and an optional public URL."""
import argparse
import json
from pathlib import Path
from time import perf_counter

import httpx

from backend import models, pipeline
from backend.schemas import Evidence, Options

CASES = [
    ("English", "Research Analyst needed in Karachi at Delta Research Labs. Review survey data and prepare reports.",
     {"company": "Delta Research Labs", "title": "Research Analyst", "location": "Karachi"}, "UNVERIFIED"),
    ("Urdu", "خیالی لیبارٹری کو کراچی میں ڈیٹا تجزیہ کار کی ضرورت ہے۔ رپورٹ لکھیں۔ رجسٹریشن فیس ادا کریں۔",
     {"company": "خیالی لیبارٹری", "title": "ڈیٹا تجزیہ کار", "location": "کراچی"}, "SUSPICIOUS"),
    ("Roman Urdu", "Misali Labs ko Lahore mein Data Analyst chahiye. Data ka tajzia karein aur report tayyar karein.",
     {"company": "Misali Labs", "title": "Data Analyst", "location": "Lahore"}, "UNVERIFIED"),
]


def memory_state():
    try:
        response = httpx.get(f"{models.OLLAMA_URL}/api/ps", trust_env=False, timeout=3)
        response.raise_for_status()
        return {item["name"]: {"loaded_bytes": item.get("size"), "vram_bytes": item.get("size_vram")}
                for item in response.json()["models"]}
    except (httpx.HTTPError, KeyError, ValueError):
        return {}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--online-url")
    parser.add_argument("--online-only", action="store_true")
    parser.add_argument("--output", type=Path)
    arguments = parser.parse_args()
    outcome = {"llm": models.OLLAMA_MODEL, "embeddings": models.EMBEDDING_MODEL, "samples": []}
    if not arguments.online_only:
        for language, advert, expected, verdict in CASES:
            report = pipeline.verify(advert, Options(diagnostics=True, language="ur" if language == "Urdu" else "en"))
            values = {key: getattr(report.job, key) for key in expected}
            outcome["samples"].append({
                "language": language, "expected": expected, "extracted": values,
                "exact_fields": sum((values[key] or "").casefold() == value.casefold() for key, value in expected.items()),
                "expected_fields": len(expected), "expected_verdict": verdict, "verdict": report.classification,
                "model_calls": report.diagnostics["model_calls"], "seconds": report.diagnostics["seconds"],
                "explanation_accepted": bool(report.ai_explanation),
            })
            print(f"Completed local {language} sample", flush=True)
        matched = "Analyze data and prepare reports."
        unrelated = "A championship football match drew thousands of spectators."
        samples = [("English", matched), ("Urdu", "ڈیٹا کا تجزیہ کریں اور رپورٹ تیار کریں۔"),
                   ("Roman Urdu", "Data ka tajzia karein aur report tayyar karein.")]
        outcome["similarities"] = {}
        for language, query in samples:
            evidence = [Evidence(id=str(i), url="https://example.com", title=value, excerpt=value, retrieved_at="")
                        for i, value in enumerate([matched, unrelated])]
            start = perf_counter()
            try:
                models.rank("", query, evidence)
            except (AttributeError, ImportError, OSError, RuntimeError, ValueError) as error:
                outcome["similarities"] = {"error": type(error).__name__}
                break
            outcome["similarities"][language] = {
                "related": evidence[0].relevance, "unrelated": evidence[1].relevance,
                "seconds": round(perf_counter() - start, 3),
            }
    if arguments.online_url:
        report = pipeline.verify(arguments.online_url, Options(mode="online", diagnostics=True))
        outcome["public_url"] = {
            "input": arguments.online_url, "verdict": report.classification,
            "website_status": report.website_authenticity, "evidence": report.diagnostics["sources"],
            "employer_candidates": report.diagnostics["employer_candidates"],
            "searches": report.diagnostics["searches"], "model_calls": report.diagnostics["model_calls"],
            "reasoning_evidence": report.diagnostics["evidence_given_to_model"],
            "seconds": report.diagnostics["seconds"], "warnings": report.warnings, "risk": report.fraud_risk_score,
        }
    outcome["ollama_loaded_models"] = memory_state()
    if arguments.output:
        arguments.output.parent.mkdir(parents=True, exist_ok=True)
        arguments.output.write_text(json.dumps(outcome, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(outcome, indent=2))


if __name__ == "__main__":
    main()

