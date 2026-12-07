from types import SimpleNamespace as NS
import pytest
from backend.public_board import is_linkedin_job, parse_linkedin, board_match

URL = 'https://pk.linkedin.com/jobs/view/sales-management-trainee-123456789'
ROLE = 'Management Trainee Officers'
EMPLOYER = 'Hi-Tech Lubricants Limited'
BODY = ('Management Trainee Officers support the North Region sales team. '
        'Identify potential retail locations and fuel pockets for network expansion across KPK and Islamabad. '
        'Conduct site surveys collect feasibility data and support onboarding of new dealers. '
        'Coordinate dealer orders and maintain accurate daily operational records.')
COMPANY = NS(name=EMPLOYER, aliases=['ZIC MOTOR OIL - HI-TECH LUBRICANTS LTD'])

def job(**kw):
    return NS(**({'company_name': EMPLOYER, 'job_title': ROLE, 'job_id': None} | kw))

def page(**kw):
    return NS(**({'final_url': URL, 'redirects': [], 'expired': False, 'issue': None,
                  'company_name': COMPANY.aliases[0], 'job_title': 'Sales and Marketing Management Trainee',
                  'job_id': None, 'description': BODY} | kw))

@pytest.mark.parametrize('url', [URL, 'https://www.linkedin.com/jobs/view/123456'])
def test_scoped_linkedin_urls(url):
    assert is_linkedin_job(url)

@pytest.mark.parametrize('url', ['https://linkedin.com.evil.example/jobs/view/123', 'https://www.linkedin.com/feed/',
    'https://www.linkedin.com/jobs/search/', 'http://www.linkedin.com/jobs/view/123',
    'https://x@www.linkedin.com/jobs/view/123', 'https://www.linkedin.com:444/jobs/view/123'])
def test_reject_non_job_or_spoofed_urls(url):
    assert not is_linkedin_job(url)

def test_matching_public_listing():
    assert board_match(job(), page(), COMPANY, BODY)

@pytest.mark.parametrize('changes', [{'company_name': 'Unrelated employer'}, {'expired': True},
    {'issue': 'Access denied'}, {'redirects': ['https://other.example/job/1']}, {'description': 'Apply now'}])
def test_public_match_requires_live_matching_body(changes):
    assert not board_match(job(), page(**changes), COMPANY, BODY)

def test_unknown_employer_and_short_text_abstain():
    assert not board_match(job(), page(), None, BODY)
    assert not board_match(job(), page(), COMPANY, ROLE)

def test_visible_title_fallback():
    title = 'Sales and Marketing Management Trainee at ZIC MOTOR OIL - HI-TECH LUBRICANTS LTD — Peshawar | LinkedIn Jobs'
    excerpt = 'Sales and Marketing Management Trainee\nZIC MOTOR OIL - HI-TECH LUBRICANTS LTD\nPeshawar\n'+ BODY * 2
    assert parse_linkedin(URL, title, excerpt)['company_name'] == COMPANY.aliases[0]
    assert parse_linkedin(URL, title, BODY) is None
    assert parse_linkedin(URL, title, 'No longer accepting applications\n'+excerpt) is None


def test_board_discovery_retains_lead_without_official_claim():
    from backend.public_discovery import discover
    from unittest.mock import Mock
    subject = job()
    subject.location = None
    listing = page(format='visible_text')
    matcher = Mock(side_effect=AssertionError('Public board is not an official employer source'))
    result = discover(subject, COMPANY, sanitize=lambda v: v or '', search=lambda q: [URL],
                      authorize=lambda url, c: 'unknown', fetch=lambda url: (listing, None),
                      official_match=matcher, public_match=lambda p: board_match(subject,p,COMPANY,BODY))
    assert result.url == URL and result.public_lead
    assert result.attempts[-1]['outcome'] == 'corroborating_public_listing'
    matcher.assert_not_called()
