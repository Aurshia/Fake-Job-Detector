import pytest
from backend.greenhouse_fallback import parse_greenhouse

URL = "https://job-boards.greenhouse.io/example/jobs/12345"
BODY = """Example Careers
Senior Engineer,AI
at Example
Apply
Responsibilities
Build reliable systems and maintain services with the engineering team. Collaborate with colleagues to improve software quality and document production changes.
Qualifications
Experience with Python and software testing.
Apply for this job
"""
TITLE = "Job Application for Senior Engineer, AI at Example"


def test_punctuation_spacing():
    assert parse_greenhouse(URL, TITLE, BODY) == {"job_title": "Senior Engineer, AI", "company_name": "Example"}


@pytest.mark.parametrize("url", [
    "https://job-boards.greenhouse.io.evil.example/example/jobs/12345",
    "https://job-boards.greenhouse.io/example",
    "https://job-boards.greenhouse.io/example/jobs/12345/extra",
    "https://job-boards.greenhouse.io:8443/example/jobs/12345",
    "https://user@job-boards.greenhouse.io/example/jobs/12345",
    "http://job-boards.greenhouse.io/example/jobs/12345",
])
def test_reject_invalid_scope(url):
    assert parse_greenhouse(url, TITLE, BODY) is None


@pytest.mark.parametrize("body", [
    BODY.replace("Senior Engineer,AI", "Junior Engineer,AI"),
    BODY.replace("Senior Engineer,AI", "Senior Engineer,AI and Marketing"),
    "Senior Engineer,AI\nApply\nResponsibilities",
    BODY.replace("Responsibilities", "About us").replace("Qualifications", "Team"),
    "This job is no longer available.\n" + BODY,
    "Access denied\n" + BODY,
])
def test_reject_incomplete_or_conflicting_page(body):
    assert parse_greenhouse(URL, TITLE, body) is None


def test_title_containing_at():
    body = BODY.replace("Senior Engineer,AI", "Research at Scale Engineer")
    assert parse_greenhouse(URL, "Job Application for Research at Scale Engineer at Example", body) == {
        "job_title": "Research at Scale Engineer", "company_name": "Example"}


def test_does_not_invent_reference():
    assert "job_id" not in parse_greenhouse(URL, TITLE, BODY)


from backend.greenhouse_fallback import visible_location


def test_visible_location_grounded_in_heading_and_text():
    body = BODY.replace('at Example\n', 'at Example\nLahore, Pakistan\n')
    hints = {'headings': ['Senior Engineer,AI'], 'locations': ['Lahore, Pakistan']}
    assert visible_location(hints, body, 'Senior Engineer, AI') == 'Lahore, Pakistan'


def test_visible_location_rejects_unseen_value():
    assert visible_location({'headings': ['Senior Engineer, AI'], 'locations': ['Paris']}, BODY, 'Senior Engineer, AI') is None


def test_visible_location_rejects_wrong_heading():
    assert visible_location({'headings': ['Other job'], 'locations': ['Lahore']}, BODY + '\nLahore', 'Senior Engineer, AI') is None


def test_visible_location_rejects_ambiguous_values():
    assert visible_location({'headings': ['Senior Engineer, AI'], 'locations': ['Lahore', 'Karachi']}, BODY + '\nLahore\nKarachi', 'Senior Engineer, AI') is None
