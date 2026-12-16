import pytest
from frontend.risk_summary import summarize

@pytest.mark.parametrize('assessment,risk,expected',[
 ('High fraud risk','High risk',100),('Suspicious','Low observed risk',50),('Unverified','Moderate risk',50),
 ('Unverified','Low observed risk',0),('Insufficient information','Insufficient information',None),
 ('Supported by public evidence','Low observed risk',0),('Verified vacancy — low observed risk','Low observed risk',0)])
def test_index(assessment,risk,expected):
    assert summarize({'decision':{'assessment':assessment}, 'content':{'content_risk':risk,'analysis_status':'complete'}}).score==expected

def test_incomplete_never_green():
    assert summarize({'partial':True,'content':{'analysis_status':'complete','content_risk':'Low observed risk'}}).score is None

def test_low_is_not_genuine():
    result=summarize({'decision':{'assessment':'Unverified'},'content':{'analysis_status':'complete','content_risk':'Low observed risk'}})
    assert result.score==0 and 'not proof' in result.note and result.color!='#16734A'

def test_known_high_risk_survives_partial():
    assert summarize({'partial':True,'decision':{'assessment':'High fraud risk'}}).score==100

def test_uncertain_indicator_blocks_low_index():
    assert summarize({'content':{'analysis_status':'complete','content_risk':'Low observed risk','indicators':[{'certainty':'uncertain'}]}}).score is None
