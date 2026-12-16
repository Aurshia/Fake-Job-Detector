from types import SimpleNamespace as NS
import pytest
from backend.post_evidence import linkedin_post, linkedin_short, post_match, media_request

URL='https://www.linkedin.com/posts/example-activity-123456789-abcd'
SHORT='https://lnkd.in/p/abc123'
BODY=('Example University announces a Research Assistant opportunity. '
      'Maintain laboratory sample records and prepare weekly analytical reports for the research team. '
      'Coordinate field survey schedules with project supervisors and document participant feedback accurately throughout each scheduled research session.')
COMPANY=NS(name='Example University',aliases=['Example U'])
JOB=NS(company_name='Example University',job_title='Research Assistant',job_id=None)

def page(**changes):
    return NS(**({'source_url':SHORT,'final_url':URL,'redirects':[URL], 'expired':False,'issue':None,'description':BODY,'job_id':None}|changes))

@pytest.mark.parametrize('kind',['image','audio'])
@pytest.mark.parametrize('mode',['local','search','source'])
def test_explicit_modes(kind,mode):
    data=media_request(kind,BODY,{'text':BODY,'seconds':1},mode,SHORT)
    assert data['discover_sources']==(mode=='search')
    assert data['input_review']['public_search_confirmed']==(mode=='search')
    assert data['input_review']['source_confirmed']==(mode=='source')
    assert data['job_url']==(SHORT if mode=='source' else None)

def test_source_needs_url():
    with pytest.raises(ValueError): media_request('image',BODY,{'text':BODY,'seconds':1},'source')

@pytest.mark.parametrize('url',['https://www.linkedin.com/posts/company-activity-123-abc','https://pk.linkedin.com/feed/update/urn:li:activity:12345/'])
def test_public_post(url): assert linkedin_post(url)

@pytest.mark.parametrize('url',['https://linkedin.com.evil.example/posts/foo','https://www.linkedin.com/feed/','https://www.linkedin.com/company/example','https://forms.gle/abc','http://www.linkedin.com/posts/a','https://x@linkedin.com/posts/a','https://www.linkedin.com:444/posts/a'])
def test_invalid_post(url): assert not linkedin_post(url)

@pytest.mark.parametrize('url',['https://lnkd.in/p/abc','https://lnkd.in/abc'])
def test_short(url): assert linkedin_short(url)

@pytest.mark.parametrize('url',['https://lnkd.in.evil.example/p/abc','https://lnkd.in/p/abc/other','http://lnkd.in/p/abc'])
def test_invalid_short(url): assert not linkedin_short(url)

def test_distinct_public_evidence(): assert post_match(JOB,page(),COMPANY,BODY)

@pytest.mark.parametrize('changes',[{'expired':True},{'issue':'blocked'},{'description':'Example University Research Assistant Apply now'},{'description':'Access denied '+BODY},{'source_url':'https://evil.example/post'},{'redirects':['https://evil.example/post',URL]},{'final_url':'https://forms.gle/abc'}])
def test_no_false_support(changes): assert not post_match(JOB,page(**changes),COMPANY,BODY)

def test_unknown_company_can_have_public_corroboration():
    assert post_match(JOB,page(),None,BODY)
    assert not post_match(NS(company_name='Unrelated Employer',job_title=JOB.job_title,job_id=None),page(),None,BODY)
    assert not post_match(JOB,page(description='Example University Research Assistant Apply now'),None,BODY)
def test_wrong_title(): assert not post_match(NS(company_name=JOB.company_name,job_title='Sales Manager',job_id=None),page(),COMPANY,BODY)
def test_unrelated_ad(): assert not post_match(JOB,page(),COMPANY,'Example University Research Assistant. Apply now.')
def test_wrong_employer(): assert not post_match(NS(company_name='Other University',job_title=JOB.job_title,job_id=None),page(),COMPANY,BODY)
