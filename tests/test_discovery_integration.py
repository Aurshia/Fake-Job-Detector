"""Integration tests for the actual patched Phase 8 project, not the standalone kit."""
from types import SimpleNamespace as NS
from unittest.mock import Mock
import pytest

# This file runs against the complete installed project. In the standalone
# archive only the two helper modules are present, so skip it there.
sv = pytest.importorskip('backend.source_verification')
from backend import retrieval, investigation
from backend.job_extraction import JobInformation

URL = 'https://careers.microsoft.com/jobs/200066477'
ATS = 'https://job-boards.greenhouse.io/example/jobs/12345'
AD = 'Job title: Data Engineer\nCompany: Microsoft\nJob ID: 200066477\nLocation: Lahore, Pakistan\nResponsibilities: Build reliable data pipelines.'


def extracted(**changes):
    return NS(job=JobInformation(**({'company_name': 'Microsoft', 'job_title': 'Data Engineer',
                  'job_id': '200066477', 'location': 'Lahore, Pakistan'} | changes)),
              status='complete', evidence={})


def payload(url=URL, **changes):
    record = {'@type': 'JobPosting', 'title': 'Data Engineer', 'identifier': {'value': '200066477'},
              'hiringOrganization': {'name': 'Microsoft'},
              'jobLocation': {'address': {'addressLocality': 'Lahore', 'addressCountry': 'Pakistan'}},
              'description': '<p>Responsibilities</p><p>Build reliable data pipelines.</p>'} | changes
    return url, '2026-12-06T00:00:00Z', ('Data Engineer', None, 'Data Engineer', [record])


def test_discovered_official_vacancy_and_missing_channel_are_separate(monkeypatch):
    monkeypatch.setattr(retrieval.DDGSSearch, 'search', lambda self, q: [URL])
    monkeypatch.setattr(retrieval, 'fetch_job_page', lambda u: payload(u))
    result = sv.verify_source(AD, use_llm=False, extraction=extracted(), discover_sources=True)
    assert result.vacancy_status == 'Official vacancy matched'
    assert result.discovery_queries == 2
    assert result.selected_url.value == URL and not result.application_urls
    channel = investigation.application_channel(result)
    assert channel == 'missing'
    content = NS(indicators=[], analysis_status='complete', content_risk='Low observed risk', reasoning='')
    verdict = investigation.decide(extracted(), content, result, channel)
    assert verdict.assessment == 'Supported by public evidence'


def test_default_no_url_does_not_search(monkeypatch):
    search = Mock(side_effect=AssertionError('Network search not opted in'))
    monkeypatch.setattr(retrieval.DDGSSearch, 'search', search)
    result = sv.verify_source(AD, use_llm=False, extraction=extracted())
    assert result.vacancy_status == 'Unverified'
    search.assert_not_called()


def test_explicit_url_is_preserved(monkeypatch):
    search = Mock(side_effect=AssertionError('Explicit URL must not be replaced'))
    monkeypatch.setattr(retrieval.DDGSSearch, 'search', search)
    monkeypatch.setattr(retrieval, 'fetch_job_page', lambda u: payload(u))
    result = sv.verify_source(AD, URL, use_llm=False, extraction=extracted(), discover_sources=True)
    assert result.selected_url.value == URL and result.vacancy_status == 'Official vacancy matched'
    search.assert_not_called()


def test_unknown_employer_ats_remains_unverified(monkeypatch):
    monkeypatch.setattr(retrieval.DDGSSearch, 'search', lambda self, q: [ATS])
    monkeypatch.setattr(retrieval, 'fetch_job_page', lambda u: payload(u, hiringOrganization={'name': 'Example Company'}))
    result = sv.verify_source(AD.replace('Microsoft', 'Example Company'), use_llm=False,
                              extraction=extracted(company_name='Example Company'), discover_sources=True)
    assert result.selected_url.value == ATS and result.vacancy_status == 'Unverified'
    assert any(a['outcome'] == 'unverified_public_lead' for a in result.discovery_attempts)


def test_media_retrieval_disabled_even_with_discovery_flag(monkeypatch):
    search = Mock(side_effect=AssertionError('Media not authorized for public search'))
    monkeypatch.setattr(retrieval.DDGSSearch, 'search', search)
    result = sv.verify_source(AD, use_llm=False, extraction=extracted(), retrieve=False, discover_sources=True)
    assert result.vacancy_status == 'Unverified' and not result.discovery_enabled
    search.assert_not_called()


def test_greenhouse_dom_location_and_scope():
    from backend.vacancy_page import parse_page
    html = b'''<html><head><title>Job Application for Data Engineer at Example Company</title></head><body>
    <main><h1>Data Engineer</h1><div class="location">Lahore, Pakistan</div><p>Apply</p>
    <h2>Responsibilities</h2><p>Build and maintain reliable data pipelines, coordinate with developers and analysts,
    document the transformation logic and improve the quality of production datasets.</p><h2>Qualifications</h2>
    <p>Experience working with Python and SQL.</p></main></body></html>'''
    page = parse_page(ATS, (ATS, '2026-12-06T00:00:00Z', retrieval.page_data(html, 'utf-8')))
    assert page.format == 'visible_text' and page.locations == ['Lahore, Pakistan']
    assert page.job_id is None
