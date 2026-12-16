from contextlib import nullcontext

from backend.job_extraction import JobInformation
from frontend import extraction_view
from frontend import source_view


def test_extraction_fields_match_backend_job_schema():
    """The extraction view must not render source-comparison-only fields."""
    assert set(extraction_view.FIELDS) == set(JobInformation.model_fields)
    assert "contact_information" not in extraction_view.FIELDS
    assert source_view.SOURCE_FIELD_LABELS["contact_information"] == "Contact information"


def test_extraction_rows_keep_missing_legacy_fields_visible():
    rows = {field: row for field, *row in extraction_view.extraction_rows({
        "job": {"company_name": "Example Corp"}, "evidence": {}
    })}
    assert rows["company_name"][1] == "Example Corp"
    assert rows["contact_email"][1] == "Unavailable in this saved report"
    assert rows["application_urls"][1] == "Unavailable in this saved report"


def test_extraction_view_accepts_legacy_and_unknown_evidence_keys(monkeypatch):
    st = extraction_view.st
    monkeypatch.setattr(st, "html", lambda *_args, **_kwargs: None)
    monkeypatch.setattr(st, "caption", lambda *_args, **_kwargs: None)
    monkeypatch.setattr(st, "warning", lambda *_args, **_kwargs: None)
    monkeypatch.setattr(st, "error", lambda *_args, **_kwargs: None)
    monkeypatch.setattr(st, "markdown", lambda *_args, **_kwargs: None)
    monkeypatch.setattr(st, "expander", lambda *_args, **_kwargs: nullcontext())
    extraction_view.show_extraction({
        "job": {"company_name": "Example Corp"},
        "evidence": {"contact_information": [{"quote": "contact@example.org"}]},
    }, export=False)


def test_contextual_concern_categories_have_frontend_labels():
    from frontend.content_risk_view import CATEGORIES
    from backend.content_risk import ConcernCategory

    assert all(category.value in CATEGORIES for category in ConcernCategory)
