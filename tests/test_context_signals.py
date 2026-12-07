import pytest
try:
    from backend.context_signals import context_categories
except ModuleNotFoundError:
    from context_signals import context_categories

@pytest.mark.parametrize('text,expected',[
 ('Shortlisting depends on clearance of the intake charge.', 'advance_fee'),
 ('Selection is contingent upon settlement of the administrative fee.', 'advance_fee'),
 ('Candidates must pay the verification levy before interview.', 'advance_fee'),
 ('Onboarding is conditional on payment of the reservation deposit.', 'advance_fee'),
 ('Deposit the check and return the excess funds.', 'check_repayment'),
 ('Cash the cheque and transfer the remaining balance.', 'check_repayment'),
 ('Receive packages at your home and forward them.', 'parcel_forwarding'),
 ('Accept parcels at your residential address and reship them.', 'parcel_forwarding'),
 ('Submit your passport before the interview.', 'early_identity_request'),
 ('Upload your national ID prior to an offer.', 'early_identity_request'),
 ('Grant remote access to your personal laptop and online banking.', 'device_access'),
 ('Allow screen sharing on your computer while viewing your bank account.', 'device_access'),
])
def test_concrete_requests(text,expected):
    assert expected in context_categories(text)

@pytest.mark.parametrize('text',[
 'Shortlisting depends on experience and computer skills.',
 'The company pays the administrative fee before onboarding.',
 'Never pay a processing charge before the interview.',
 'Applicants may be asked about the intake fee.',
 'No fee is required before interview.',
 'Process checks and reconcile the accounts at the office.',
 'Receive and forward parcels at the warehouse.',
 'Home address is required for payroll after signing the contract.',
 'Provide your passport after accepting the offer.',
 'Do not submit your national ID before the interview.',
 'Remote desktop experience is required for the IT support role.',
 'Share your screen for the coding interview.',
 'Never grant remote access to your laptop and bank account.',
 'Scammers may ask you to cash a check and return the excess.',
 'Avoid requests to receive packages at your home and forward them.',
 'The job involves handling bank accounts and customer payments.',
 'The candidate can request reimbursement of the application fee.',
 'We accept applications via WhatsApp and email.',
])
def test_benign_or_ambiguous(text):
    assert not context_categories(text)
