from types import SimpleNamespace as NS
from backend.public_board import board_match
from backend.post_evidence import post_match
from backend.search_recovery import plan_queries

BODY = ('Northbank Research Group seeks a Laboratory Coordinator. '
        'Maintain laboratory sample records and prepare weekly analytical reports for the research team. '
        'Coordinate field survey schedules with project supervisors and document participant feedback accurately throughout every scheduled research session.')
JOB = NS(company_name='Northbank Research Group', job_title='Laboratory Coordinator', job_id=None, employment_type=None)
URL = 'https://www.linkedin.com/jobs/view/123456789/'
POST = 'https://www.linkedin.com/posts/northbank-activity-123456789-abcd'

def page(url=URL, **changes):
    return NS(**({'source_url':url,'final_url':url,'redirects':[],'expired':False,'issue':None,
       'description':BODY,'company_name':JOB.company_name,'job_title':JOB.job_title,'job_id':None} | changes))

def test_unknown_company_readable_board():
    assert board_match(JOB,page(),None,BODY)
    assert not board_match(JOB,page(company_name='Another employer'),None,BODY)
    assert not board_match(JOB,page(description='Laboratory Coordinator Apply now'),None,BODY)
    assert not board_match(JOB,page(expired=True),None,BODY)
    assert not board_match(JOB,page(redirects=['https://other.example/job']),None,BODY)

def test_unknown_company_readable_post():
    assert post_match(JOB,page(POST),None,BODY)
    assert not post_match(JOB,page(POST,issue='blocked'),None,BODY)
    assert not post_match(JOB,page(POST,description='Northbank Research Group Laboratory Coordinator'),None,BODY)

def test_unknown_employer_alternate_query():
    assert len(plan_queries(JOB,None,lambda v:v or '',2)) == 2
    assert not plan_queries(NS(company_name=None,job_title='Laboratory Coordinator',employment_type=None),None,lambda v:v or '',2)
