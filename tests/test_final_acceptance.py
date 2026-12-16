from fastapi.testclient import TestClient
import pytest
from types import SimpleNamespace

from backend import investigation, online_evidence, source_verification, vacancy_page
from backend.content_risk import Category, assess_content
from backend.job_extraction import JobInformation
from backend.main import app
from frontend import client as frontend_client


def _decision_fixture(*, vacancy="Unverified", online_status="retrieved", public_id=None, employer_status="missing"):
    extraction = SimpleNamespace(status="complete", evidence={"company_name": []})
    content = SimpleNamespace(indicators=[], content_risk="Low observed risk", analysis_status="complete")
    online = SimpleNamespace(status=online_status, public_vacancy_source_id=public_id,
                             employer_domain=None, employer_exists_source_id=None)
    source = SimpleNamespace(vacancy_status=vacancy, application_urls=[], selected_url=None,
                             employer_domain=SimpleNamespace(status=employer_status, reason="No domain was provided."),
                             contact_email=SimpleNamespace(status="missing_email", reason="No email"),
                             model_status="not_needed", comparisons=[], online=online, page=None)
    return extraction, content, source


def test_public_match_gets_explicit_public_support_assessment():
    extraction, content, source = _decision_fixture(vacancy="Matching public vacancy", public_id="web-1")
    result = investigation.decide(extraction, content, source, "missing")
    assert result.assessment == "Supported by Public Evidence"


def test_online_low_risk_without_vacancy_is_not_called_authenticated():
    extraction, content, source = _decision_fixture(employer_status="official")
    result = investigation.decide(extraction, content, source, "missing")
    assert result.assessment == "Employer Verified - Vacancy Unconfirmed"
    extraction, content, source = _decision_fixture()
    result = investigation.decide(extraction, content, source, "missing")
    assert result.assessment == "No Obvious Warning Signs - Verification Incomplete"


def test_visible_public_portal_record_requires_matching_host():
    body = ("Back to Jobs\nBridge Inspector\nRegional Works Agency\nGovernment of Pakistan\nJob Description\n"
            "Inspect bridges.\nQualifications\nCivil engineering.\nApplication Deadline\n18 Dec 2026")
    title = "Bridge Inspector - National Jobs Portal"
    url = "https://www.njp.gov.pk/jobs/50001"
    page = vacancy_page.parse_page(url, (url, "2026-12-06T10:00:00Z", (title, None, body, [])))
    assert page.company_name == "Regional Works Agency" and page.job_id == "50001" and not page.expired
    other = "https://example.org/jobs/50001"
    assert vacancy_page.parse_page(other, (other, "2026-12-06", (title, None, body, []))).format == "no_listing"


def test_consented_supplied_portal_page_applies_dynamic_official_provenance(monkeypatch):
    url = "https://www.njp.gov.pk/jobs/50001"
    page = vacancy_page.VacancyPage(source_url=url, final_url=url, retrieved_at="2026-12-06", redirects=[],
                                    format="visible_text", job_title="Bridge Inspector", company_name="Regional Works Agency",
                                    job_id="50001")
    source = online_evidence.PublicSource(id="web-1", url=url, final_url=url, status="parsed")
    item = online_evidence.Retrieved(source, page, "Job Description\nInspect bridges")
    monkeypatch.setattr(online_evidence, "discover", lambda *args: (online_evidence.OnlineEvidence(sources=[source]), [item]))
    ad = f"Company: Regional Works Agency\nJob title: Bridge Inspector\nJob ID: 50001\nApply at {url}"
    result = source_verification.verify_source(ad, url, use_llm=False, search_online=True)
    assert result.vacancy_status == "Official vacancy matched"
    assert result.online.employer_exists_source_id == "web-1" and not result.online.employer_domain
    assert investigation.application_channel(result) == "recognized_recruitment_partner"


def test_api_requires_online_consent_and_signs_decision(monkeypatch, tmp_path):
    monkeypatch.setenv("JOBSHIELD_API_KEY", "only-for-test")
    monkeypatch.setenv("JOBSHIELD_DB", str(tmp_path / "test.sqlite3"))
    monkeypatch.setattr("backend.models.chat", lambda *args, **kwargs: None)
    def unexpected(*args):
        raise AssertionError("No public fetch without consent")
    monkeypatch.setattr(source_verification, "reach_page", unexpected)
    headers = {"X-API-Key": "only-for-test"}
    with TestClient(app) as client:
        body = {"text": "Job title: Bridge Inspector\nApply at https://example.org/jobs/50001"}
        response = client.post("/api/investigate", headers=headers, json=body)
        assert response.status_code == 200 and response.json()["source"]["page"] is None
        tampered = investigation.InvestigationReport.model_validate(response.json())
        tampered.decision.assessment = "Verified vacancy — low observed risk"
        forged = client.post("/api/cases", headers=headers, files={"report": ("report.json", tampered.model_dump_json())})
        assert forged.status_code == 422


def test_indirect_fee_isolation_and_warning():
    text = ("The intake charge controls admission to the interview shortlist. "
            "Use Signal exclusively and keep the offer between us. "
            "Fake recruiters may ask for a banking password. We never require a registration fee.")
    answer = assess_content(text, use_llm=False)
    assert {item.category for item in answer.indicators} == {Category.FEE, Category.CHANNEL}


def test_discovery_limits_fallback_and_distinguishes_failed_retrieval(monkeypatch):
    attempts = []
    url = "https://jobs.example.org/application/12345"

    def search(query, *, provider="bing"):
        attempts.append((query, provider))
        return online_evidence.SearchAttempt(query=query, status="results" if provider == "auto" else "empty",
                                              results=[url] if provider == "auto" else [], provider=provider)

    monkeypatch.setattr(online_evidence, "bounded_calls", lambda items, operation, *_: [operation(item) for item in items])
    monkeypatch.setattr(online_evidence, "search", search)
    monkeypatch.setattr(online_evidence, "download", lambda url: online_evidence.Retrieved(
        online_evidence.PublicSource(id="", url=url, status="inaccessible", error="HTTP 403")))
    job = JobInformation(company_name="Northwood Science", job_title="Market Research Analyst")
    trace, pages = online_evidence.discover(job, None, "Market research experience")
    assert len([query for query, provider in attempts if provider == "auto"]) == 2
    assert trace.status == "retrieval_failed" and len(pages) == 1


def test_streamlit_api_key_transport_is_loopback_only(monkeypatch):
    monkeypatch.setattr(frontend_client, "API", "https://jobs.example.org")
    with pytest.raises(frontend_client.ApiError, match="on this computer"):
        frontend_client.local_api_url("/api/cases")


def test_greenhouse_visible_job_is_host_and_post_scoped():
    public_url = "https://job-boards.greenhouse.io/exampleworkshop/jobs/51234"
    title = "Job Application for Radio Engineer at Example Workshop"
    body = "Back to jobs\nRadio Engineer\nBoston, MA • New York, NY\nApply\n" + (
        "Work with the laboratory team to document radio equipment and test procedures. " * 5
    )
    page = vacancy_page.parse_page(public_url, (public_url, "2026-12-06", (title, None, body, [])))
    assert page.job_id == "51234" and page.company_name == "Example Workshop"
    assert page.locations == ["Boston, MA", "New York, NY"] and not page.expired
    for url in ("https://example.org/exampleworkshop/jobs/51234", "https://job-boards.greenhouse.io/exampleworkshop"):
        assert vacancy_page.parse_page(url, (url, "2026-12-06", (title, None, body, []))).format == "no_listing"


def test_online_consent_falls_back_to_discovery_after_empty_supplied_page(monkeypatch):
    url = "https://jobs.careers.microsoft.com/global/en/job/200070285/Senior-Technical-Program-Manager"
    page = vacancy_page.VacancyPage(source_url=url, final_url=url, retrieved_at="2026-12-12",
                                    redirects=[], format="no_listing", parse_status="no_vacancy",
                                    issue="The retrieved page did not establish a specific vacancy.")
    job = JobInformation(company_name="Microsoft", job_title="Senior Technical Program Manager",
                         job_id="200070285", location="Redmond")
    monkeypatch.setattr(source_verification, "extract_job", lambda text: type("E", (), {
        "job": job, "status": "complete", "warnings": []
    })())
    monkeypatch.setattr(source_verification, "reach_page", lambda selected: (page, None))
    calls = []

    def discover(*args, **kwargs):
        calls.append(args[-1] if len(args) > 3 else None)
        return online_evidence.OnlineEvidence(), []

    monkeypatch.setattr(online_evidence, "discover", discover)
    result = source_verification.verify_source("Company: Microsoft", url, use_llm=False, search_online=True)
    assert calls == [url]
    assert result.online is not None and result.vacancy_status == "Unverified"


def test_online_consent_falls_back_to_discovery_after_unreachable_supplied_page(monkeypatch):
    url = "https://jobs.careers.microsoft.com/global/en/job/404/market-research-analyst"
    job = JobInformation(company_name="Microsoft", job_title="Market Research Analyst")
    monkeypatch.setattr(source_verification, "extract_job", lambda text: type("E", (), {
        "job": job, "status": "complete", "warnings": []
    })())
    monkeypatch.setattr(source_verification, "reach_page",
                        lambda selected: (None, "The public page could not be reached by ordinary HTTP or HTTPS."))
    calls = []

    def discover(*args, **kwargs):
        calls.append(args[-1] if len(args) > 3 else kwargs.get("selected"))
        return online_evidence.OnlineEvidence(), []

    monkeypatch.setattr(online_evidence, "discover", discover)
    result = source_verification.verify_source("Company: Microsoft", url,
                                              use_llm=False, search_online=True)
    assert calls == [url]
    assert result.online is not None and result.vacancy_status == "Unverified"
    assert any("could not be reached" in item for item in result.limitations)


def test_visible_public_role_suffix_and_state_abbreviation_match():
    url = "https://www.linkedin.com/jobs/view/12345"
    ad = ("Company: Microsoft\nJob title: Senior Technical Program Manager\n"
          "Location: Redmond, Washington, United States\nJob ID: 200070285")
    page = vacancy_page.VacancyPage(source_url=url, final_url=url, retrieved_at="2026-12-12",
                                    redirects=[], format="visible_text",
                                    job_title="Senior Technical Program Manager - AI Transformation",
                                    company_name="Microsoft", locations=["Redmond, WA"], job_id=None)
    job = JobInformation(company_name="Microsoft", job_title="Senior Technical Program Manager",
                         job_id="200070285", location="Redmond, Washington, United States")
    comparisons = list(source_verification.deterministic(job, ad, page, extended=True))
    fields = {item.field: item.relation for item in comparisons}
    assert fields["job_title"] == "equivalent" and fields["location"] == "equivalent"


def test_provider_ad_redirect_is_not_a_candidate(monkeypatch):
    monkeypatch.setattr(online_evidence.retrieval.DDGSSearch, "search", lambda *args, **kwargs: [
        "https://www.bing.com/aclick?id=31415", "https://employer.example.org/jobs/51234"
    ])
    assert online_evidence.search("Radio Engineer").results == ["https://employer.example.org/jobs/51234"]
