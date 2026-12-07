"""Run on the complete JobShield repository; network/model calls mocked."""
from types import SimpleNamespace as NS
import pytest
from backend import retrieval, source_verification as sv
from backend.job_extraction import JobInformation
from backend.post_evidence import media_request
from backend.source_registry import company_for

SHORT='https://lnkd.in/p/example123'
URL='https://www.linkedin.com/posts/example-activity-123456789-abcd'
BODY=('Microsoft announces a Research Assistant opportunity. '
      'Maintain laboratory sample records and prepare weekly analytical reports for the research team. '
      'Coordinate field survey schedules with project supervisors and document participant feedback accurately throughout each scheduled research session.')

def test_explicit_social_post_is_support_not_authentication(monkeypatch):
    job=JobInformation(company_name='Microsoft',job_title='Research Assistant')
    extraction=NS(job=job,status='complete',evidence={})
    monkeypatch.setattr(retrieval,'fetch_job_page',lambda u:(URL,'2026-12-06T00:00:00Z',('Public announcement',None,BODY,[{'redirect_chain':[URL]}])))
    report=sv.verify_source(BODY,SHORT,extraction=extraction,use_llm=False,allow_embedded=False)
    assert report.vacancy_status=='Matching public listing found'
    assert report.selected_url.status=='unknown'
    assert report.application_urls==[]

def test_unreadable_social_post_abstains(monkeypatch):
    job=JobInformation(company_name='Microsoft',job_title='Research Assistant')
    extraction=NS(job=job,status='complete',evidence={})
    monkeypatch.setattr(retrieval,'fetch_job_page',lambda u:(URL,'2026-12-06T00:00:00Z',('Access denied',None,'Access denied',[])))
    report=sv.verify_source(BODY,SHORT,extraction=extraction,use_llm=False,allow_embedded=False)
    assert report.vacancy_status=='Verification unavailable'
