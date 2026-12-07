import pytest
try:
    from backend.layout_signals import layout_for_split, clause_for_matching
    from backend.fraud_signals import supplemental_categories
except ModuleNotFoundError:
    from layout_signals import layout_for_split, clause_for_matching
    from fraud_signals import supplemental_categories

@pytest.mark.parametrize('raw,expected',[
    ('Please provide the one-time\npassword for verification.','Please provide the one-time password for verification.'),
    ('Send the code\r\n  issued by your bank.','Send the code    issued by your bank.'),
    ('Sentence ended.\nnext sentence','Sentence ended.\nnext sentence'),
    ('Scam warning:\nnever send credentials','Scam warning:\nnever send credentials'),
    ('Fraud alert\nsend the code','Fraud alert\nsend the code'),
    ('Requirements\nexperience with Python','Requirements\nexperience with Python'),
    ('One paragraph\n\nother paragraph','One paragraph\n\nother paragraph'),
    ('End of section\nQualifications:','End of section\nQualifications:'),
    ('Job description\n- apply through HR','Job description\n- apply through HR'),
])
def test_layout(raw,expected):
    out=layout_for_split(raw); assert len(out)==len(raw); assert out==expected

@pytest.mark.parametrize('text,category',[
    ('Before your first paid shift, new staff must load a wallet balance.','advance_fee'),
    ('Each applicant must deposit funds before the next paid assignment.','advance_fee'),
    ('You must recharge the account to activate tasks.','advance_fee'),
    ('Collect customer payments via your personal bank account and forward them to the employer.','money_transfer'),
    ('Staff must receive client funds using their own bank accounts and pass the proceeds to the business.','money_transfer'),
    ('Applicants must accept client money in their private accounts and remit the funds to the recruiter.','money_transfer'),
])
def test_risk(text,category): assert category in supplemental_categories(text)

@pytest.mark.parametrize('text',[
    'The employer funds your account before the first paid assignment.',
    'Before your first paid shift, employees must fund an account balance at no cost using company-provided funds. The company pays.',
    'Staff may deposit funds before the next paid shift.',
    'Never fund an account before your first paid assignment.',
    'The company provides a funded training account.',
    'Before starting work, employees must review account balances.',
    'Collect client payments using the corporate bank account and forward funds to the company.',
    'Please provide your bank account details after your signed contract for payroll.',
    'Do not collect client payments through your personal accounts and forward them.',
    'Report any recruiter who asks you to receive client payments in your own bank account and remit them.',
    'Account balance reconciliation is a daily responsibility.',
    'You may collect payments through your personal account and forward funds to the company.',
])
def test_neutral(text): assert not supplemental_categories(text)

def test_whitespace(): assert clause_for_matching('one-time\r\n password')=='one-time password'
