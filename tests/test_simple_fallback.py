"""Run against the installed application; no live HTTP calls."""
from types import SimpleNamespace as NS
from unittest.mock import Mock
from backend import source_verification as sv
from backend.job_extraction import JobInformation

URL = 'https://www.linkedin.com/jobs/view/123456789/'
AD = 'Job title: Laboratory Coordinator\nCompany: Northbank Research Group\nResponsibilities: Maintain accurate sample records.'


def extract():
    return NS(job=JobInformation(company_name='Northbank Research Group',job_title='Laboratory Coordinator'),status='complete',evidence={})


def test_failed_explicit_source_can_search(monkeypatch):
    monkeypatch.setattr(sv,'reach_page',lambda url:(None,'Could not retrieve source.'))
    discover=Mock(return_value=NS(url=None,page=None,queries=2,attempts=[],public_lead=False))
    monkeypatch.setattr(sv,'discover',discover)
    result=sv.verify_source(AD,URL,use_llm=False,extraction=extract(),discover_sources=True)
    discover.assert_called_once()
    assert result.discovery_queries==2
    assert result.selected_url.value==URL
    assert result.vacancy_status=='Verification unavailable'


def test_no_implicit_search(monkeypatch):
    monkeypatch.setattr(sv,'reach_page',lambda url:(None,'Could not retrieve source.'))
    discover=Mock(side_effect=AssertionError('No search permission'))
    monkeypatch.setattr(sv,'discover',discover)
    result=sv.verify_source(AD,URL,use_llm=False,extraction=extract(),discover_sources=False)
    discover.assert_not_called()
    assert result.discovery_queries==0
