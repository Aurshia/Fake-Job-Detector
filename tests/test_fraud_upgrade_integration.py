"""Run in the full JobShield checkout; these are not pretrained model benchmarks."""
import pytest
risk=pytest.importorskip('backend.content_risk')
from backend.fraud_classifier import FraudSignal
from backend import models

@pytest.mark.parametrize('text,category',[
 ('Applicants must deposit funds into a wallet to unlock tasks.', 'advance_fee'),
 ('Receive client payments into your personal bank account and forward the money to the company.', 'money_transfer'),
])
def test_real_content_engine_retains_exact_warning(text,category):
    report=risk.assess_content(text,use_llm=False)
    assert report.content_risk=='High risk'
    assert any(i.category.value==category for i in report.indicators)
    assert all(text[q.start:q.end]==q.excerpt for i in report.indicators for q in i.evidence)
    assert report.fraud_screening.startswith('High fraud risk')

@pytest.mark.parametrize('text',[
 'Do not deposit funds to unlock tasks.',
 'Payroll will deposit your salary into your bank account after hiring.',
 'Collect customer payments and send them to the company account using approved procedures.',
])
def test_real_content_engine_neutral_controls(text):
    result=risk.assess_content(text,use_llm=False)
    assert not any(i.category.value in {'money_transfer','advance_fee'} for i in result.indicators)


def test_classifier_alone_does_not_create_evidence_or_high_risk(monkeypatch):
    monkeypatch.setattr(models,'chat',lambda schema,*a,**kw:schema(indicators=[]))
    monkeypatch.setattr(risk,'classify',lambda _:FraudSignal(status='complete',score=.99,review_recommended=True))
    text='Job role: Office Assistant. Responsibilities include managing office records and responding to enquiries. Requirements include knowledge of spreadsheets and writing skills. Apply through the recruitment portal after reviewing the job details.'
    result=risk.assess_content(text)
    assert not result.indicators and result.content_risk!='High risk'
    assert result.fraud_screening.startswith('Review recommended')
    assert result.fraud_classifier.score==.99
