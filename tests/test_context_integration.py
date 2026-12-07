import pytest
risk=pytest.importorskip('backend.content_risk')

@pytest.mark.parametrize('text,category,expected',[
 ('Shortlisting depends on clearance of the intake charge.', 'advance_fee','High risk'),
 ('Deposit the check and return the excess funds.', 'check_repayment','High risk'),
 ('Receive packages at your home and forward them.', 'parcel_forwarding','Moderate risk'),
 ('Submit your passport before the interview.', 'early_identity_request','Moderate risk'),
 ('Grant remote access to your personal laptop and online banking.', 'device_access','High risk'),
])
def test_new_rules_grounded(text,category,expected):
    result=risk.assess_content(text,use_llm=False)
    assert result.content_risk==expected
    item=next(i for i in result.indicators if i.category.value==category)
    assert item.certainty=='confirmed_in_text'
    assert all(text[q.start:q.end]==q.excerpt for q in item.evidence)

@pytest.mark.parametrize('text', ['Never pay a processing charge before the interview.', 'Receive and forward parcels at the warehouse.', 'Share your screen for the coding interview.'])
def test_no_false_positive(text):
    assert not risk.assess_content(text,use_llm=False).indicators
