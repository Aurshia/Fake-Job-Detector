import io
import json
import httpx
import pytest
from fastapi.testclient import TestClient
from PIL import Image

from backend import analysis, inputs, models, pipeline, retrieval
from backend.main import app
from backend.schemas import Explanation, Options

LISTING = "https://jobs.example.org/roles/123"
OFFICIAL = "https://acme.example.com/careers"
BOARD = "https://www.linkedin.com/jobs/view/123"
ATS = "https://job-boards.greenhouse.io/acme/jobs/123"
IMPOSTOR = "https://acme.example.com.fake-example.net/jobs/123"
COMPANY = "Acme Research Labs"
POSTING = {
    "@type": ["Thing", "JobPosting"],
    "title": "Research Analyst",
    "description": "<p>Prepare market forecasts and customer research. Advanced Python preferred.</p>",
    "hiringOrganization": {"name": COMPANY, "sameAs": "https://acme.example.com"},
    "jobLocation": {"address": {"addressLocality": "Karachi"}},
    "identifier": {"value": "JOB-123"},
    "datePosted": "2026-12-01",
    "validThrough": "2099-12-14",
}


def page(url, records=(), body="", title=""):
    return (url, "2026-12-04T00:00:00+00:00", (title, None, body, list(records)))


@pytest.fixture
def environment(monkeypatch, tmp_path):
    monkeypatch.setenv("JOBSHIELD_API_KEY", "TEST-KEY-SECRET")
    monkeypatch.setenv("JOBSHIELD_DB", str(tmp_path / "history.sqlite3"))
    monkeypatch.setattr(analysis, "chat", lambda *args, **kwargs: None)
    monkeypatch.setattr(analysis, "mx_available", lambda email: None)
    configuration = [{"name": COMPANY, "domain": "acme.example.com",
                      "category": "company website", "url": OFFICIAL}]
    monkeypatch.setattr(retrieval, "official_sources", lambda: configuration)
    monkeypatch.setattr(analysis, "official_sources", lambda: configuration)
    events, responses, pages = [], {}, {}

    def fetch(url):
        events.append(("fetch", url))
        value = pages.get(url)
        if isinstance(value, Exception):
            raise value
        if value is None:
            raise httpx.ConnectError("fixture page unavailable")
        return value

    def search(_, query):
        events.append(("search", query))
        return responses.get(query, [])

    def rank(title, description, evidence):
        events.append(("rank", tuple(item.excerpt for item in evidence)))
        for item in evidence:
            item.relevance = .8 if "forecasts" in item.excerpt else .2

    monkeypatch.setattr(retrieval, "fetch", fetch)
    monkeypatch.setattr(retrieval.DDGSSearch, "search", search)
    monkeypatch.setattr(models, "rank", rank)
    monkeypatch.setattr(models, "chat", lambda schema, *args: Explanation(summary="Employer remains unconfirmed.",
                                                                           evidence_ids=[]))
    return events, responses, pages


@pytest.mark.parametrize("prefix", ["", f"Company: {COMPANY}\n"])
def test_visits_inline_url_before_search_even_without_employer(environment, prefix):
    events, _, pages = environment
    pages[LISTING] = page(LISTING, [POSTING], title="Research Analyst")
    result = pipeline.verify(prefix + f"Research analyst. Prepare market forecasts. Apply at {LISTING}.",
                             Options(mode="online", diagnostics=True))
    assert events[0] == ("fetch", LISTING)
    assert result.job.application_url == LISTING
    assert result.employer_candidates[0].name == COMPANY
    assert result.employer_candidates[0].reference == "JOB-123"
    assert result.employer_candidates[0].location == "Karachi"
    assert any(kind == "search" and COMPANY in value for kind, value in events)
    assert any(kind == "rank" for kind, _ in events)
    assert result.classification == "UNVERIFIED"
    assert result.fraud_risk_score == 0


def test_url_endpoint_reuses_pipeline_and_reports_redirect(environment):
    events, _, pages = environment
    destination = "https://jobs.example.org/roles/analyst"
    pages[LISTING] = page(destination, [POSTING, {"redirect_chain": [destination]}])
    client = TestClient(app, headers={"X-API-Key": "TEST-KEY-SECRET"})
    response = client.post("/api/verify/url", json={"url": LISTING, "mode": "online", "diagnostics": True})
    assert response.status_code == 200
    report = response.json()
    assert report["original_text"] == LISTING
    assert report["evidence"][0]["final_url"] == destination
    assert report["evidence"][0]["redirects"] == [destination]
    assert events.count(("fetch", LISTING)) == 1
    assert report["diagnostics"]["extraction"] == "skipped for URL-only input"
    assert report["employer_identity"] == "UNVERIFIED"


def test_ocr_preview_urls_enter_same_investigation_pipeline(environment, monkeypatch):
    events, _, pages = environment
    pages[LISTING] = page(LISTING, [POSTING], title="Research Analyst")
    monkeypatch.setattr(inputs, "ocr_languages", lambda: ["eng", "urd"])
    monkeypatch.setattr(inputs, "image_ocr", lambda image, languages: (f"Apply at {LISTING}", 92))
    photo = io.BytesIO()
    Image.new("RGB", (100, 100)).save(photo, format="PNG")
    client = TestClient(app, headers={"X-API-Key": "TEST-KEY-SECRET"})
    response = client.post("/api/verify/image", data={"mode": "online"},
                           files={"file": ("poster.png", photo.getvalue())})
    assert response.status_code == 200
    assert response.json()["job"]["application_url"] == LISTING
    assert events[0] == ("fetch", LISTING)


def test_description_only_search_uses_role_phrase_and_ignores_contacts(environment):
    events, _, _ = environment
    text = ("Prepare market forecasts and explain findings to staff.\n"
            "Contact Joan Example at joan@example.com or call +92 300 1234567.")
    report = pipeline.verify(text, Options(mode="online"))
    queries = [value for kind, value in events if kind == "search"]
    assert queries == ['"prepare market forecasts" vacancy']
    assert report.classification == "UNVERIFIED" and report.fraud_risk_score == 0


@pytest.mark.parametrize("url, category", [(BOARD, "third-party recruitment platform"),
                                           (ATS, "applicant tracking system")])
def test_external_listing_needs_independent_authorization(environment, url, category):
    _, _, pages = environment
    pages[url] = page(url, [POSTING], title="Research Analyst")
    pages[OFFICIAL] = page(OFFICIAL, body=COMPANY, title=COMPANY)
    result = pipeline.verify(url, Options(mode="online"))
    assert result.employer_existence == "VERIFIED"
    assert result.employer_identity == "UNVERIFIED"
    assert result.website_authenticity == "THIRD PARTY — UNVERIFIED"
    assert result.vacancy_authenticity == "UNVERIFIED"
    assert result.evidence[0].category == category


def test_ats_seed_is_recognized_when_the_official_careers_page_links_it(environment):
    _, _, pages = environment
    pages[ATS] = page(ATS, [POSTING], title="Research Analyst")
    pages[OFFICIAL] = page(OFFICIAL, [{"linked_pages": [(ATS, "Research Analyst")]}], body=COMPANY, title=COMPANY)
    result = pipeline.verify(ATS, Options(mode="online"))
    assert result.classification == "VERIFIED"
    assert result.employer_identity == "VERIFIED"
    assert result.website_authenticity == "OFFICIAL SOURCE"
    assert result.evidence[0].linked_from == "E2"


def test_ats_page_title_provides_a_search_lead_without_json_ld(environment):
    events, _, pages = environment
    pages[ATS] = page(ATS, title=f"Job Application for Research Analyst at {COMPANY}",
                      body="Research Analyst. Prepare market forecasts.")
    report = pipeline.verify(ATS, Options(mode="online"))
    assert report.employer_candidates[0].basis == "ATS page title"
    assert any(kind == "search" and COMPANY in query and "Research Analyst" in query for kind, query in events)
    assert ("fetch", OFFICIAL) in events
    assert report.classification == "UNVERIFIED"


def test_lookalike_is_flagged_only_against_known_employer_domain(environment):
    _, _, pages = environment
    pages[IMPOSTOR] = page(IMPOSTOR, [POSTING], title="Research Analyst")
    pages[OFFICIAL] = page(OFFICIAL, body=COMPANY, title=COMPANY)
    report = pipeline.verify(IMPOSTOR, Options(mode="online"))
    assert report.employer_existence == "VERIFIED"
    assert report.employer_identity == "UNVERIFIED"
    assert report.website_authenticity == "POTENTIAL IMPERSONATION"
    assert report.classification == "SUSPICIOUS"
    assert "lookalike" in [indicator.id for indicator in report.indicators]


@pytest.mark.parametrize("failure, label", [
    (httpx.ConnectError("fixture unavailable"), "network or DNS failure"),
    (httpx.ReadTimeout("fixture timeout"), "request timed out"),
    (httpx.HTTPStatusError("fixture missing", request=httpx.Request("GET", LISTING),
                           response=httpx.Response(404)), "HTTP 404"),
])
def test_broken_urls_abstain_with_explicit_retrieval_status(environment, failure, label):
    _, _, pages = environment
    pages[LISTING] = failure
    report = pipeline.verify(LISTING, Options(mode="online"))
    assert report.evidence[0].retrieval_status == label
    assert not report.online_completed
    assert report.classification == "UNVERIFIED" and report.fraud_risk_score == 0


def test_irrelevant_search_pages_not_given_to_local_model(environment, monkeypatch):
    events, responses, pages = environment
    other = "https://news.example.org/football"
    responses['"Research Analyst" Karachi vacancy'] = [other]
    pages[LISTING] = page(LISTING, [POSTING], title="Research Analyst")
    pages[other] = page(other, body="Football fans celebrate after the championship", title="Football news")
    monkeypatch.setattr(analysis, "chat", lambda *args: analysis.SemanticJob(
        title="Research Analyst", location="Karachi"))
    calls = []

    def explain(schema, instruction, data):
        calls.append(data)
        return Explanation(summary="Vacancy remains unconfirmed.", evidence_ids=["E1"])

    monkeypatch.setattr(models, "chat", explain)
    report = pipeline.verify(f"Job title: Research Analyst\nLocation: Karachi\nPrepare market forecasts.\n{LISTING}",
                             Options(mode="online", diagnostics=True))
    assert set(calls[0]["retrieved_sources"]) == {"E1"}
    assert report.ai_explanation.evidence_ids == ["E1"]
    assert any(item.url == other and item.reasoning_relevance is None for item in report.evidence)
    assert any(kind == "rank" for kind, _ in events)


def test_extraction_and_redaction_when_local_model_fails(environment):
    raw = ("Now hiring Data Analyst\nApply at jobs.example.org/careers/role?secret=MYSECRET#section\n"
           "Phone: +92 300 1234567\nEmail: person@example.com\nSalary: PKR 80,000\n"
           "Job reference: JR-180\nDeadline: 2027-03-31\nProcessing fee required.\nAPI key: TEST-KEY-SECRET")
    result = pipeline.verify(raw, Options(diagnostics=True))
    assert result.job.title == "Data Analyst"
    assert result.job.reference == "JR-180"
    assert result.job.salary == "PKR 80,000"
    assert result.job.currency == "PKR"
    assert result.job.dates == ["2027-03-31"]
    assert result.job.domains == ["example.org"]
    assert result.job.phones == ["+92 300 1234567"]
    assert result.job.emails == ["person@example.com"]
    assert result.job.payment_requirements == ["Processing fee"]
    assert result.diagnostics["extraction"] == "deterministic fallback"
    rendered = json.dumps(result.diagnostics)
    assert all(private not in rendered for private in ("MYSECRET", "TEST-KEY-SECRET", "1234567", "person@example.com"))
    assert not environment[0]


@pytest.mark.parametrize(("advert", "company", "title", "city"), [
    ("Lab Technician wanted in New York by Example Diagnostics.", "Example Diagnostics", "Lab Technician", "New York"),
    ("Misali Studio ko Multan mein Graphic Designer chahye.", "Misali Studio", "Graphic Designer", "Multan"),
    ("مثالی ادارے کو ملتان میں اکاؤنٹنٹ کی ضرورت ہے۔", "مثالی ادارے", "اکاؤنٹنٹ", "ملتان"),
])
def test_common_prose_formats_recover_fields_without_model(environment, advert, company, title, city):
    job, model_ok = analysis.extract(advert)
    assert not model_ok
    assert (job.company, job.title, job.location) == (company, title, city)


def test_structured_model_records_and_retries_invalid_json(monkeypatch):
    original_client = httpx.Client
    outputs = iter(["not JSON", '{"summary":"Unconfirmed","evidence_ids":[]}'])

    def handle(request):
        payload = json.loads(request.content)
        assert payload["format"]["properties"]["summary"]
        return httpx.Response(200, json={"message": {"content": next(outputs)}, "eval_count": 9})

    monkeypatch.setattr(models.httpx, "Client", lambda **kwargs:
                        original_client(transport=httpx.MockTransport(handle), **kwargs))
    from backend.diagnostics import MODEL_EVENTS
    events = []
    token = MODEL_EVENTS.set(events)
    try:
        assert models.chat(Explanation, "Write a verdict.", {}).summary == "Unconfirmed"
    finally:
        MODEL_EVENTS.reset(token)
    assert [event["status"] for event in events] == ["failed", "valid"]

