from types import SimpleNamespace as NS
from unittest.mock import Mock
import pytest
from backend.public_discovery import discover, candidate_url, safe_ats, query_plan, identity_agrees

ROLE = 'Data Engineer'
EMPLOYER = 'Example Company'
GOOD = 'https://careers.example.org/jobs/123'
OTHER = 'https://careers.example.org/jobs/124'
ATS = 'https://job-boards.greenhouse.io/example/jobs/123'
FAKE = 'https://careers.example.org.evil.example/jobs/123'
COMPANY = NS(careers_domains=['careers.example.org'])


def job(**kw):
    return NS(**({'job_title': ROLE, 'company_name': EMPLOYER, 'job_id': '123', 'location': 'Lahore'} | kw))


def page(url=GOOD, **kw):
    return NS(**({'final_url': url, 'redirects': [], 'expired': False, 'issue': None,
                  'format': 'visible_text', 'job_title': ROLE, 'company_name': EMPLOYER,
                  'job_id': '123', 'locations': ['Lahore']} | kw))


def sanitize(value):
    return value if value and '@' not in value and '://' not in value else ''


def auth(url, company):
    return 'official' if company and url in (GOOD, OTHER) else 'unknown'


def invoke(urls, *, subject=None, company=COMPANY, fetch=None, matcher=None, search=None):
    lookup = search or Mock(return_value=urls)
    read = fetch or Mock(side_effect=lambda url: (page(url), None))
    decision = matcher or Mock(return_value=True)
    result = discover(subject or job(), company, sanitize=sanitize, search=lookup,
                      authorize=auth, fetch=read, official_match=decision)
    return result, lookup, read, decision


@pytest.mark.parametrize('url', [FAKE, 'http://careers.example.org/jobs/123',
    'https://user:pass@careers.example.org/jobs/123', 'https://careers.example.org:444/jobs/123',
    'https://127.0.0.1/jobs/123', 'https://job-boards.greenhouse.io.evil.example/example/jobs/123'])
def test_untrusted_source_skipped(url):
    result, _, read, _ = invoke([url])
    assert result.url is None
    read.assert_not_called()


def test_no_url_search_matches_official_page():
    result, search, fetch, _ = invoke([GOOD])
    assert result.url == GOOD and not result.public_lead
    assert search.call_count == 2 and fetch.call_count == 1
    assert result.attempts[-1]['outcome'] == 'official_match'


def test_duplicate_search_results_deduplicated():
    result, _, fetch, _ = invoke([GOOD, GOOD, GOOD])
    assert result.url == GOOD and fetch.call_count == 1


def test_multiple_distinct_matches_abstain():
    result, _, _, _ = invoke([GOOD, OTHER])
    assert result.url is None
    assert result.attempts[-1]['outcome'] == 'ambiguous_official_matches'


def test_search_timeout_abstains():
    result, _, read, _ = invoke([], search=Mock(side_effect=TimeoutError))
    assert result.url is None and len(result.attempts) == 2
    read.assert_not_called()


def test_public_ats_lead_does_not_become_official():
    result, _, _, matcher = invoke([ATS], company=None)
    assert result.url == ATS and result.public_lead
    matcher.assert_not_called()


def test_ats_without_employer_match_abstains():
    result, _, _, _ = invoke([ATS], company=None, fetch=Mock(return_value=(page(ATS, company_name='Different Company'), None)))
    assert result.url is None


def test_ats_without_reference_or_location_abstains():
    result, _, _, _ = invoke([ATS], company=None, subject=job(job_id=None, location=None))
    assert result.url is None


def test_conflicting_reference_abstains_even_when_location_matches():
    assert not identity_agrees(job(), page(job_id='124'))


def test_ats_redirect_to_unrecognized_host_abstains():
    result, _, _, _ = invoke([ATS], company=None, fetch=Mock(return_value=(page(FAKE, redirects=[FAKE]), None)))
    assert result.url is None


def test_official_redirect_to_unrecognized_host_abstains():
    result, _, _, matcher = invoke([GOOD], fetch=Mock(return_value=(page(FAKE, redirects=[FAKE]), None)))
    assert result.url is None
    matcher.assert_not_called()


@pytest.mark.parametrize('change', [{'expired': True}, {'issue': 'blocked'}, {'format': 'no_listing'}])
def test_unusable_page_not_selected(change):
    result, _, _, matcher = invoke([GOOD], fetch=Mock(return_value=(page(**change), None)))
    assert result.url is None
    matcher.assert_not_called()


def test_official_page_with_wrong_details_not_selected():
    result, _, _, _ = invoke([GOOD], matcher=Mock(return_value=False))
    assert result.url is None


def test_missing_employer_no_external_search():
    result, search, fetch, _ = invoke([], subject=job(company_name=None), company=None)
    assert result.queries == 0
    search.assert_not_called(); fetch.assert_not_called()


def test_contact_fields_never_sent_to_search():
    private = job(contact_email='private@example.org', contact_phone='123456789',
                  job_id='sensitive-reference', description='secret full description')
    qs = query_plan(private, COMPANY, sanitize)
    assert len(qs) == 2
    assert all('private' not in q and '123456789' not in q and 'secret' not in q and 'sensitive-reference' not in q for q in qs)


def test_privacy_filter_rejects_email_in_role():
    assert query_plan(job(job_title='private@example.org'), COMPANY, sanitize) == []


def test_official_match_preferred_to_public_lead():
    result, _, _, _ = invoke([ATS, GOOD])
    assert result.url == GOOD and not result.public_lead


def test_fetch_cap():
    urls = [f'https://job-boards.greenhouse.io/example/jobs/{i}' for i in range(6)]
    _, _, fetch, _ = invoke(urls, company=None)
    assert fetch.call_count == 4


def test_known_ats_requires_individual_job_path():
    assert safe_ats(ATS)
    assert not safe_ats('https://job-boards.greenhouse.io/example')
    assert not safe_ats('https://job-boards.greenhouse.io.evil.example/example/jobs/1')


def test_invalid_url_port_is_rejected():
    assert not candidate_url('https://example.org:bad/jobs')
