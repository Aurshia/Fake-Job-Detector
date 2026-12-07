"""Run inside the complete installed repository; no actual public requests."""
from types import SimpleNamespace as NS
from unittest.mock import Mock
import pytest
sv=pytest.importorskip('backend.source_verification')
from backend import models, retrieval, job_extraction
from backend.job_extraction import JobInformation


def test_missing_title_still_searches_but_cannot_authenticate(monkeypatch):
    lookup=Mock(return_value=[])
    monkeypatch.setattr(retrieval.DDGSSearch,'search',lookup)
    job=JobInformation(company_name='Microsoft',employment_type='Internship')
    result=sv.verify_source('Microsoft internship opportunity',extraction=NS(job=job,status='complete',evidence={}),use_llm=False,discover_sources=True,allow_embedded=False)
    assert result.discovery_queries==2 and lookup.call_count==2
    assert result.vacancy_status=='Unverified' and result.selected_url is None
    assert any('job title was not extracted' in s.lower() for s in result.limitations)


def test_overlap_keeps_grounded_title(monkeypatch):
    monkeypatch.setattr(models,'chat',lambda schema,*a,**kw:schema(job_title='Research Internship'))
    result=job_extraction.extract_job('Company: Example Research Institute\nResearch Internship\nHelp analyze data.')
    assert result.job.job_title=='Research Internship'
    quote=result.evidence['job_title'][0]
    assert quote.quote=='Research Internship'


def test_missing_title_fallback_exact_text(monkeypatch):
    monkeypatch.setattr(models,'chat',lambda schema,*a,**kw:schema())
    text='Company: Example Institute\nSummer Internship\nHelp maintain records.'
    result=job_extraction.extract_job(text)
    assert result.job.job_title=='Summer Internship'
    e=result.evidence['job_title'][0]
    assert text[e.start:e.end]==e.quote==e.value
