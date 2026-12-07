import pytest
try:
    from backend.fraud_signals import supplemental_categories
except ModuleNotFoundError:
    from fraud_signals import supplemental_categories

@pytest.mark.parametrize('text', [
    'Before the first made assignment, each worker must fund an account balance, where access is withheld until the required payment clears.',
    'Candidates must load funds into a wallet; access remains locked until their deposit is confirmed.',
    'New employees need to add money to an account, and access is blocked pending the payment being received.',
    'Each applicant shall fund a wallet balance, eligibility is conditional upon the fee being paid.',
    'Workers must recharge their account balance; participation is restricted until the deposit is credited.',
    'Applicants must top up their account balance; entry is denied unless payment is completed.',
    'Before your first paid shift, staff must load a wallet balance.',
    'You must deposit funds to unlock tasks.',
])
def test_payment_gate(text):
    assert 'advance_fee' in supplemental_categories(text)

@pytest.mark.parametrize('text', [
    'Employees reconcile account balances; customer access is withheld until payment clears.',
    'The employer funds an account balance; access is withheld until payment clears.',
    'Workers must fund an account balance using company-provided funds at no cost; access is withheld until payment clears.',
    'Applicants never need to fund an account balance; access is withheld until payment clears.',
    'Applicants may deposit funds; access is withheld until payment clears.',
    'Workers must review the account balance; access is withheld until payment clears.',
    'Staff must fund an account balance; access is available immediately.',
    'Workers must deposit documents into the filing system; access is withheld until payment clears.',
    'Customers must fund an account balance; access is withheld until payment clears.',
    'Applicants must fund an account balance; training access is granted after orientation.',
    'Applicants must fund an account balance; access is withheld until identity is verified.',
    'Applicants must not fund a wallet balance; access is withheld until the payment clears.',
])
def test_no_new_payment_warning(text):
    assert 'advance_fee' not in supplemental_categories(text)
