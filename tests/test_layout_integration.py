import pytest
risk=pytest.importorskip('backend.content_risk')

@pytest.mark.parametrize('text,category',[
    ('To complete recruitment, send the one-time\npassword issued by your bank.', 'financial_data_request'),
    ('Before the first paid shift, each employee must\nfund an account balance.', 'advance_fee'),
    ('Receive client funds through your own bank accounts and\npass the proceeds to the business.', 'money_transfer'),
])
def test_grounding(text,category):
    result=risk.assess_content(text,use_llm=False)
    matches=[i for i in result.indicators if i.category==category]
    assert matches
    assert all(text[q.start:q.end]==q.excerpt for i in matches for q in i.evidence)

@pytest.mark.parametrize('text',[
    'Never send the one-time\npassword issued by your bank.',
    'Fraud alert:\nSend the one-time\npassword issued by your bank.',
    'Before the first paid shift, the employer will fund your account balance.',
    'Collect customer funds using the company bank account and forward the proceeds to the business.',
])
def test_no_false_alarm(text): assert not risk.assess_content(text,use_llm=False).indicators
