import json
from pathlib import Path
from unittest.mock import Mock

import pytest
from types import SimpleNamespace
from fastapi.testclient import TestClient

from backend import investigation, main, models, retrieval
from scripts.phase3_evaluate import fixture_fetch, load_cases
from scripts.phase4_evaluate import evaluate

DEVELOPMENT = load_cases(Path("data/samples/phase4_development.jsonl"))


def empty_model(schema, instruction, data, **kwargs):
    if schema is investigation.ExplanationSelection:
        return schema(ordered_ids=[next(iter(data["findings"]))])
    return schema()


def patterned_model(schema, instruction, data, **kwargs):
    if schema.__name__ in {"ModelAssessment", "ModelComparison"}:
        return schema.model_validate({"indicators": []} if schema.__name__ == "ModelAssessment" else {"findings": []})
    return empty_model(schema, instruction, data, **kwargs)


@pytest.mark.parametrize("case", DEVELOPMENT, ids=lambda case: case["id"])
def test_controlled_decisions(case, monkeypatch):
    monkeypatch.setattr(models, "chat", patterned_model)
    result = evaluate(case)
    assert not result["mismatches"]
    assert result["grounding"]["correct"] == result["grounding"]["total"]
    assert result["report"]["recruiter_authenticity"] == "unverified"
    assert result["report"]["source"]["extraction_seconds"] < 0.01


def test_extraction_once_and_complete_input_passed_to_content(monkeypatch):
    case = DEVELOPMENT[0]
    monkeypatch.setattr(models, "chat", patterned_model)
    monkeypatch.setattr(retrieval, "fetch_job_page", lambda url: fixture_fetch(case, url))
    extraction = Mock(wraps=investigation.extract_job)
    source = Mock(wraps=investigation.verify_source)
    content = Mock(wraps=investigation.assess_content)
    monkeypatch.setattr(investigation, "extract_job", extraction)
    monkeypatch.setattr(investigation, "verify_source", source)
    monkeypatch.setattr(investigation, "assess_content", content)
    request = investigation.InvestigationRequest(text=case["text"], job_url=case["url"])
    result = investigation.investigate(request)
    assert extraction.call_count == 1 and content.call_args.args == (case["text"],)
    assert source.call_args.kwargs["extraction"] is result.extraction
    assert result.explanation.status == "disabled"


def test_selected_conflicting_source_is_not_an_advertised_impersonation(monkeypatch):
    case = DEVELOPMENT[7] | {"text": DEVELOPMENT[7]["text"].split("\nApplication URL:")[0],
                              "url": "https://microsoft.com.example.org/jobs/fixture"}
    monkeypatch.setattr(models, "chat", patterned_model)
    monkeypatch.setattr(retrieval, "fetch_job_page", lambda url: fixture_fetch(case, url))
    result = investigation.investigate(investigation.InvestigationRequest(text=case["text"], job_url=case["url"]))
    assert result.application_channel == "user_supplied_verification_url" and result.decision.assessment == "Unverified"


def test_explanation_rejects_fabricated_ids_and_preserves_decision(monkeypatch):
    case = DEVELOPMENT[1]
    monkeypatch.setattr(retrieval, "fetch_job_page", lambda url: fixture_fetch(case, url))

    def model(schema, instruction, data, **kwargs):
        if schema is investigation.ExplanationSelection:
            return schema(ordered_ids=["invented_fact"])
        return patterned_model(schema, instruction, data, **kwargs)

    monkeypatch.setattr(models, "chat", model)
    result = investigation.investigate(investigation.InvestigationRequest(
        text=case["text"], job_url=case["url"], explain_with_ai=True))
    assert result.decision.assessment == "High fraud risk"
    assert result.explanation.status == "fallback" and result.partial
    assert "invented_fact" not in result.explanation.text
    assert {item.id for item in result.decision.findings} == set(result.explanation.ordered_ids)


def test_contextual_and_statistical_signals_require_verification_not_fraud():
    content = SimpleNamespace(
        indicators=[],
        contextual_concerns=[SimpleNamespace(explanation="The duties describe forwarding parcels to an unknown address.") for _ in range(2)],
        learned_signal=SimpleNamespace(status="available", label="pattern_associated"),
        content_risk="Insufficient information", reasoning="Insufficient text", analysis_status="complete",
    )
    extraction = SimpleNamespace(status="complete", evidence={})
    source = SimpleNamespace(
        application_urls=[], vacancy_status="No matching public vacancy", comparisons=[],
        employer_domain=SimpleNamespace(status="unknown", reason="Unknown"),
        contact_email=SimpleNamespace(status="unknown", reason="Unknown"), online=None,
        selected_url=None, registry_record=None, page=None, model_status="complete",
    )
    result = investigation.decide(extraction, content, source, "missing")
    assert result.assessment == "Suspicious"
    assert result.rule == "contextual_patterns_require_verification"
    assert any(item.id == "statistical_pattern_signal" for item in result.findings)


def test_statistical_positive_without_qwen_concern_is_explicit_screening_lead():
    content = SimpleNamespace(
        indicators=[], contextual_concerns=[],
        learned_signal=SimpleNamespace(status="available", label="pattern_associated"),
        content_risk="Low observed risk", reasoning="No concrete warning", analysis_status="complete",
    )
    extraction = SimpleNamespace(status="complete", evidence={})
    source = SimpleNamespace(
        application_urls=[], vacancy_status="No matching public vacancy", comparisons=[],
        employer_domain=SimpleNamespace(status="unknown", reason="Unknown"),
        contact_email=SimpleNamespace(status="unknown", reason="Unknown"), online=None,
        selected_url=None, registry_record=None, page=None, model_status="complete",
    )
    result = investigation.decide(extraction, content, source, "missing")
    assert result.assessment == "Unverified"
    assert result.rule == "statistical_pattern_requires_verification"
    assert any(item.id == "statistical_screening" for item in result.findings)


def test_duplicate_contextual_concerns_do_not_trigger_two_concern_policy():
    quote = SimpleNamespace(excerpt="receiving parcels at home and forwarding them to the coordinator.", start=0, end=62)
    concerns = [SimpleNamespace(category="reshipping_or_parcel_handling", evidence=[quote],
                                explanation="same clue", kind="observation", certainty="supported_text"),
                SimpleNamespace(category="unknown_employer_transfer_request", evidence=[quote],
                                explanation="same clue phrased differently", kind="inference", certainty="uncertain")]
    content = SimpleNamespace(indicators=[], contextual_concerns=concerns,
                              learned_signal=SimpleNamespace(status="available", label="no_pattern_detected"),
                              content_risk="Insufficient information", reasoning="Sparse", analysis_status="complete")
    extraction = SimpleNamespace(status="complete", evidence={})
    source = SimpleNamespace(application_urls=[], vacancy_status="No matching public vacancy", comparisons=[],
                             employer_domain=SimpleNamespace(status="unknown", reason="Unknown"),
                             contact_email=SimpleNamespace(status="unknown", reason="Unknown"), online=None,
                             selected_url=None, registry_record=None, page=None, model_status="complete")
    result = investigation.decide(extraction, content, source, "missing")
    assert result.rule != "contextual_patterns_require_verification"


def test_api_contract_and_stream(monkeypatch):
    monkeypatch.setenv("JOBSHIELD_API_KEY", "phase4-test-key")
    monkeypatch.setattr(models, "chat", patterned_model)
    client = TestClient(main.app)
    headers = {"X-API-Key": "phase4-test-key"}
    text = DEVELOPMENT[3]["text"]
    assert client.post("/api/investigate", json={"text": text}).status_code == 401
    assert client.post("/api/investigate", headers=headers, json={"text": " "}).status_code == 422
    assert client.post("/api/investigate", headers=headers, json={"text": text, "search": True}).status_code == 422
    response = client.post("/api/investigate?stream=true", headers=headers, json={"text": text})
    assert response.status_code == 200 and "application/x-ndjson" in response.headers["content-type"]
    events = [json.loads(line) for line in response.text.splitlines()]
    assert [event["stage"] for event in events if event["state"] == "running"] == list(investigation.STAGE_LABELS)
    report = investigation.InvestigationReport.model_validate(events[-1]["report"])
    assert report.decision.assessment == "Unverified"
    assert len(events) == 11
    assert {"/api/extract", "/api/assess-content", "/api/verify-source", "/api/investigate"} <= set(
        client.get("/openapi.json").json()["paths"])
