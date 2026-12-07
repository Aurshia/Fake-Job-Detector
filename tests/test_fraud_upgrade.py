from unittest.mock import Mock
import pytest
try:
    from backend.fraud_signals import supplemental_categories
    from backend.fraud_classifier import classify, FraudSignal, supported_text, THRESHOLD
except ModuleNotFoundError:
    from fraud_signals import supplemental_categories
    from fraud_classifier import classify, FraudSignal, supported_text, THRESHOLD

TEXT='The company is hiring for an office role. Applicants will work with the team and apply through our recruitment website.'

@pytest.mark.parametrize('text,expected',[
 ('You must deposit funds into the wallet to unlock tasks.', {'advance_fee'}),
 ('Before you can begin work, you must top up your account balance to unlock assignments.', {'advance_fee'}),
 ('To activate tasks you are required to recharge your wallet with funds.', {'advance_fee'}),
 ('Receive client payments into your personal bank account and forward the money to the company.', {'money_transfer'}),
 ('Collect customer funds using your own bank account and send the proceeds to the employer.', {'money_transfer'}),
 ('No need to deposit funds to unlock tasks.', set()),
 ('Do not receive client payments into your personal bank account and forward the money.', set()),
 ('The employer will deposit your salary into your bank account.', set()),
 ('Collect customer payments and send the funds to the company account using its approved accounting system.', set()),
 ('The role involves reconciling client payments and reviewing bank statements.', set()),
 ('Deposit company funds into its own account and continue preparing monthly reports.', set()),
 ('Scammers may ask you to deposit funds to unlock tasks.', set()),
 ('Training is optional. We do not charge any fees.', set()),
 ('The job is remote and you can work from home.', set()),
 ('Apply via WhatsApp for an interview with the team.', set()),
])
def test_grounded_supplemental_rules(text,expected):
    assert supplemental_categories(text)==expected

@pytest.mark.parametrize('scores,partial,status,review', [
 ([.1,.2],False,'complete',False), ([.84],False,'complete',False),
 ([.85],False,'complete',True), ([.15,.9],False,'complete',True),
 ([.91],True,'partial',True), ([.2],True,'partial',False),
 ([],False,'unavailable',False), ([float('nan')],False,'unavailable',False),
 ([float('inf')],False,'unavailable',False), ([1.2],False,'unavailable',False),
 ([-.1],False,'unavailable',False),
])
def test_signal_with_mocked_inference(scores,partial,status,review):
    result=classify(TEXT,force=True,scorer=lambda _: (scores,partial))
    assert result.status==status and result.review_recommended==review
    assert result.threshold==THRESHOLD
    assert 'probability' in result.note or status=='unavailable'

@pytest.mark.parametrize('text,status',[
 ('Job now','insufficient_text'),('', 'insufficient_text'),
 ('یہ ایک ملازمت کا اشتہار ہے اور امیدوار درخواست دے سکتے ہیں۔','unsupported_language'),
 ('Naukri ke liye darkhwast jama karwain aur apna tajurba tafseel se bataein.','unsupported_language'),
])
def test_unsupported_or_short_text_does_not_infer(text,status):
    scorer=Mock(side_effect=AssertionError('Unexpected inference'))
    assert classify(text,force=True,scorer=scorer).status==status
    scorer.assert_not_called()

def test_disabled_by_default(monkeypatch):
    monkeypatch.delenv('JOBSHIELD_FRAUD_CLASSIFIER',raising=False)
    scorer=Mock(side_effect=AssertionError('Unexpected inference'))
    assert classify(TEXT,scorer=scorer).status=='disabled';scorer.assert_not_called()

def test_missing_model_is_not_a_negative_prediction():
    scorer=Mock(side_effect=FileNotFoundError('missing'))
    result=classify(TEXT,force=True,scorer=scorer)
    assert result.status=='unavailable' and result.score is None and not result.review_recommended

def test_enabled_flag(monkeypatch):
    monkeypatch.setenv('JOBSHIELD_FRAUD_CLASSIFIER','true')
    assert classify(TEXT,scorer=lambda _:([.9],False)).review_recommended
