from base64 import b64decode
import re

import pytest

from frontend import investigation_dashboard
from frontend.investigation_dashboard import coverage_card


@pytest.mark.parametrize(
    ("percent", "confirmed", "applicable", "arc", "dash"),
    [(0, 0, 4, False, None), (75, 3, 4, True, "75 100"), (100, 4, 4, True, None)],
)
def test_coverage_ring_uses_backend_values(percent, confirmed, applicable, arc, dash):
    card = coverage_card({"percent": percent, "confirmed": confirmed, "applicable": applicable})
    assert f'aria-label="{percent}% evidence verification coverage"' in card
    assert f"{confirmed} of {applicable} checks confirmed" in card
    assert ('class="js-coverage-arc"' in card) is arc
    if arc:
        source = re.search(r'js-coverage-arc" src="data:image/svg\+xml;base64,([^"]+)', card)
        svg = b64decode(source[1]).decode("ascii")
        assert f'stroke-dasharray="{dash}"' in svg if dash else "stroke-dasharray" not in svg


def _dashboard_report(assessment):
    return {
        "verification": {
            "level": "unverified", "recommendation": "Verify before applying.",
            "confirmed": 0, "applicable": 4, "percent": 0,
            "employer": "Unverified", "checks": [],
        },
        "extraction": {"job": {
            "company_name": "Example employer", "job_title": "Research analyst",
            "location": "Lahore", "job_id": None, "contact_email": None,
        }},
        "content": {
            "content_risk": "Insufficient information", "indicators": [],
            "contextual_concerns": [],
        },
        "source": {
            "employer_domain": {"status": "missing"},
            "vacancy_status": "Verification unavailable", "page": None,
            "selected_url": None, "contact_email": {"status": "missing"},
            "online": {},
        },
        "application_channel": "missing", "recruiter_authenticity": "unverified",
        "decision": {"assessment": assessment}, "seconds": 1.2,
    }


@pytest.mark.parametrize("assessment", [
    "Verified vacancy — low observed risk", "High fraud risk", "Suspicious", "Unverified",
    "Insufficient information", "Supported by Public Evidence",
    "Employer Verified - Vacancy Unconfirmed", "No Obvious Warning Signs - Verification Incomplete",
    "Online Verification Unavailable",
])
def test_dashboard_renders_every_assessment_status_without_icon_schema_errors(monkeypatch, assessment):
    rendered = []
    monkeypatch.setattr(investigation_dashboard.st, "html", rendered.append)
    investigation_dashboard.show_dashboard(_dashboard_report(assessment))
    assert rendered
    assert assessment in rendered[0]
    assert 'Contextual concerns' in rendered[0]


def test_dashboard_contains_all_literal_metric_and_verification_icons():
    assert {"shield", "employer", "vacancy", "channel", "recruiter", "email", "source",
            "alert", "check", "clock", "search"} <= set(investigation_dashboard.ICONS)


def test_unknown_icon_uses_visible_fallback_and_logs_warning(caplog):
    with caplog.at_level("WARNING", logger="frontend.investigation_dashboard"):
        rendered = investigation_dashboard.icon("schema_added_icon")
    assert "data:image/svg+xml;base64," in rendered
    assert "Unknown investigation dashboard icon" in caplog.text
