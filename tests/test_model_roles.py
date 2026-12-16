from backend import content_risk, job_extraction, models


def test_extraction_and_fraud_routes_use_separate_configured_models(monkeypatch):
    calls = []
    monkeypatch.setattr(models, "EXTRACTION_MODEL", "qwen2.5:3b-instruct")
    monkeypatch.setattr(models, "FRAUD_MODEL", "qwen3.5:4b")

    def fake_chat(schema, instruction, data, **kwargs):
        calls.append((schema.__name__, kwargs.get("model")))
        return schema(indicators=[]) if schema is content_risk.ModelAssessment else schema()

    monkeypatch.setattr(models, "chat", fake_chat)
    job_extraction.extract_job("Position: Records Assistant\nApply with a CV.")
    content_risk.assess_content("Position: Records Assistant\nApply with a CV.")
    assert any(schema == "SemanticFields" and model == "qwen2.5:3b-instruct" for schema, model in calls)
    assert any(schema == "ModelAssessment" and model == "qwen3.5:4b" for schema, model in calls)


def test_required_models_are_deduplicated(monkeypatch):
    monkeypatch.setattr(models, "EXTRACTION_MODEL", "qwen2.5:3b-instruct")
    monkeypatch.setattr(models, "FRAUD_MODEL", "qwen3.5:4b")
    assert models.required_models() == ("qwen2.5:3b-instruct", "qwen3.5:4b")
