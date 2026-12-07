import pytest
content = pytest.importorskip('backend.content_risk')

@pytest.mark.parametrize('text', [
    'Before the first made assignment, each worker must fund an account balance, where access is withheld until the required payment clears.',
    'Candidates must load funds into a wallet, access remains locked until their deposit is confirmed.',
])
def test_exact_source_evidence(text):
    result = content.assess_content(text, use_llm=False)
    assert result.content_risk == 'High risk'
    assert any(i.category == 'advance_fee' for i in result.indicators)
    for i in result.indicators:
        for q in i.evidence:
            assert text[q.start:q.end] == q.excerpt
