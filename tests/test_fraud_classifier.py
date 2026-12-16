from backend.content_risk import assess_content


def test_learned_signal_is_advisory_and_schema_safe():
    assessment = assess_content(
        "Job title: Analyst\nResponsibilities: analyze reports and support the team.\n"
        "Qualifications: two years of experience. Apply through the company careers page.",
        use_llm=False,
    )
    assert assessment.learned_signal is not None
    assert assessment.learned_signal.status in {"available", "unavailable"}
    assert assessment.vacancy_authenticity == "unverified"


def test_missing_classifier_artifact_does_not_change_risk_contract(monkeypatch):
    import backend.fraud_classifier as classifier
    monkeypatch.setattr(classifier, "_load", lambda: None)
    assessment = assess_content("Job title: Clerk\nApply by email.", use_llm=False)
    assert assessment.learned_signal.label == "unavailable"
    assert assessment.content_risk == "Insufficient information"
