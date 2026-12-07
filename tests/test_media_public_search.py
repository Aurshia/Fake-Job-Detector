"""Run these on the complete JobShield installation after applying the patch."""
from types import SimpleNamespace as NS
from unittest.mock import Mock

import pytest
from fastapi.testclient import TestClient
from backend import main, models, retrieval, source_verification as sv
from backend.job_extraction import JobInformation
from backend.source_registry import company_for, check_email
from scripts.phase5_evaluate import no_model

URL = 'https://careers.microsoft.com/jobs/200066477'
AD = 'Job title: Data Engineer\nCompany: Microsoft\nJob ID: 200066477\nLocation: Lahore, Pakistan\nResponsibilities: Build reliable data pipelines.\nApplication URL: https://example.org/not-confirmed'

@pytest.mark.parametrize('kind', ['image', 'audio'])
def test_media_search_requires_consent(monkeypatch, kind):
    monkeypatch.setenv('JOBSHIELD_API_KEY', 'media-search-test')
    search = Mock(side_effect=AssertionError('Unconsented search'))
    monkeypatch.setattr(retrieval.DDGSSearch, 'search', search)
    body = {'text': AD, 'discover_sources': True,
            'input_review': {'kind': kind, 'original_text': AD, 'seconds': 1}}
    with TestClient(main.app) as client:
        response = client.post('/api/investigate', json=body, headers={'X-API-Key': 'media-search-test'})
    assert response.status_code == 422
    search.assert_not_called()

@pytest.mark.parametrize('kind', ['image', 'audio'])
def test_reviewed_media_search_never_opens_unconfirmed_embedded_url(monkeypatch, kind):
    monkeypatch.setenv('JOBSHIELD_API_KEY', 'media-search-test')
    monkeypatch.setattr(models, 'chat', no_model)
    search = Mock(return_value=[URL])
    monkeypatch.setattr(retrieval.DDGSSearch, 'search', search)
    record = {'@type': 'JobPosting', 'title': 'Data Engineer', 'identifier': {'value': '200066477'},
              'hiringOrganization': {'name': 'Microsoft'},
              'jobLocation': {'address': {'addressLocality': 'Lahore', 'addressCountry': 'Pakistan'}}}
    fetch = Mock(return_value=(URL, '2026-12-06T00:00:00Z', ('Data Engineer', None, 'Data Engineer', [record])))
    monkeypatch.setattr(retrieval, 'fetch_job_page', fetch)
    body = {'text': AD, 'discover_sources': True,
            'input_review': {'kind': kind, 'original_text': AD, 'seconds': 1, 'public_search_confirmed': True}}
    with TestClient(main.app) as client:
        response = client.post('/api/investigate', json=body, headers={'X-API-Key': 'media-search-test'})
    assert response.status_code == 200, response.text
    result = response.json()
    assert result['source']['discovery_enabled']
    assert result['source']['discovery_queries'] > 0
    assert result['source']['vacancy_status'] == 'Official vacancy matched'
    assert result['application_channel'] == 'unverified'
    assert result['recruiter_authenticity'] == 'unverified'
    search.assert_called()
    fetch.assert_called_once_with(URL)


def test_direct_source_search_with_embedded_disabled(monkeypatch):
    job = JobInformation(company_name='Microsoft', job_title='Data Engineer', application_urls=['https://example.org/not-confirmed'])
    extraction = NS(job=job, status='complete', evidence={})
    search = Mock(return_value=[])
    fetch = Mock(side_effect=AssertionError('Unconfirmed embedded link opened'))
    monkeypatch.setattr(retrieval.DDGSSearch, 'search', search)
    monkeypatch.setattr(retrieval, 'fetch_job_page', fetch)
    result = sv.verify_source(AD, extraction=extraction, use_llm=False, discover_sources=True, allow_embedded=False)
    assert result.discovery_queries > 0 and result.selected_url is None
    assert result.application_urls[0].value == 'https://example.org/not-confirmed'
    fetch.assert_not_called()


def test_registry_does_not_authorize_shared_application_forms():
    from backend.source_registry import check_domain
    school = company_for('IMSciences')
    assert school is not None
    assert check_email('cdc@imsciences.edu.pk', school).status == 'matching_official_domain'
    assert check_domain('https://forms.gle/example', school).status == 'unknown'
    company = company_for('Hi-Tech Lubricants Limited')
    assert company is not None
    assert check_domain('https://masgroup.org/example', company).status == 'unknown'
    assert check_domain('https://zicoil.pk/careers/', company).status == 'official'
