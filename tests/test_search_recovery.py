from types import SimpleNamespace as NS
import re
import pytest
try:
    from backend.search_recovery import plan_queries, type_title_overlap, unique_role_heading
except ModuleNotFoundError:
    from search_recovery import plan_queries, type_title_overlap, unique_role_heading


def sanitize(v):
    if not isinstance(v,str) or not v or '@' in v or '://' in v or re.search(r'\d{7,}',v): return ''
    return ' '.join(re.findall(r'[\w.&/-]+',v))[:110].strip()


def job(**kw):
    return NS(**({'job_title':None,'company_name':'Example Research Institute','employment_type':None}|kw))


@pytest.mark.parametrize('title,category',[('Data Science Internship','Internship'),('Paid Internship','Internship'),('Electrical Apprenticeship','Apprenticeship'),('Summer Internships','Internships')])
def test_overlap(title,category): assert type_title_overlap(title,category)


@pytest.mark.parametrize('title,category',[('Internship','Internship'),('Full time schedule','Full time'),('Internship requirements','Internship'),('Apply for internship','Internship'),('No internship','Internship'),('Internship is available','Internship'),('Data Engineer','Internship')])
def test_invalid_overlap(title,category): assert not type_title_overlap(title,category)


@pytest.mark.parametrize('title',['Summer Internship','Electrical Apprenticeship','Paid Internship','Research Data Science Internship'])
def test_exact_heading(title):
    ad='News\n'+title+'!\nResponsibilities: Assist the team.'
    span=unique_role_heading(ad); assert ad[slice(*span)]==title


@pytest.mark.parametrize('text',['Apply for internship\nDetails','Internship requirements\nExperience','Summer Internship\nResearch Internship','No internship','About our internship','Internship'])
def test_ambiguous_heading(text): assert unique_role_heading(text) is None


def test_duplicate_heading():
    t='Summer Internship\nSome text\nSUMMER INTERNSHIP'; assert t[slice(*unique_role_heading(t))]=='Summer Internship'


def test_known_employer_without_role():
    c=NS(name='Example Research Institute',careers_domains=['example.org']); q=plan_queries(job(),c,sanitize)
    assert len(q)==2 and q[0].startswith('site:example.org') and all('recruitment vacancies' in x for x in q)


def test_unknown_employer_with_name_and_no_role():
    assert plan_queries(job(),None,sanitize)==['Example Research Institute recruitment vacancies careers jobs']


def test_category_fallback():
    assert 'Internship' in plan_queries(job(employment_type='Internship'),None,sanitize)[0]


def test_role_preferred_over_category():
    q=plan_queries(job(job_title='Software Engineer',employment_type='Contract'),None,sanitize)
    assert 'Software Engineer' in q[0] and 'Contract' not in q[0]


def test_registry_name_fallback():
    c=NS(name='Example Institute',careers_domains=['example.org'])
    assert 'Example Institute' in plan_queries(job(company_name=None),c,sanitize)[0]


def test_neither_employer_nor_registry(): assert plan_queries(job(company_name=None,job_title='Data Engineer'),None,sanitize)==[]


def test_privacy_and_bounds():
    c=NS(name='Example Institute',careers_domains=['example.org','https://bad.example'])
    q=plan_queries(job(company_name='secret@example.org',job_title=None,employment_type='private@example.org',contact_phone='123456789',job_id='SECRET'),c,sanitize)
    assert len(q)==2 and not any('private' in x or 'secret' in x or 'SECRET' in x or '123456789' in x or 'https://' in x for x in q)


def test_invalid_employer_no_search(): assert plan_queries(job(company_name='someone@example.org'),None,sanitize)==[]


def test_unsafe_title_not_sent():
    assert plan_queries(job(job_title="private@example.org"),None,sanitize)==[]
