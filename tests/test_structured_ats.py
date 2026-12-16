from backend import structured_ats


def test_recognizes_supported_ats_urls_and_preserves_query_parameters():
    greenhouse = structured_ats.recognize("https://job-boards.greenhouse.io/acme/jobs/123?gh_src=A%2FB#apply")
    assert greenhouse.platform == "greenhouse"
    assert greenhouse.board_id == "acme"
    assert greenhouse.vacancy_id == "123"
    assert greenhouse.source_url.endswith("?gh_src=A%2FB")
    assert greenhouse.api_url.endswith("/acme/jobs/123")

    lever = structured_ats.recognize("https://jobs.lever.co/acme/abc-123?source=site")
    assert (lever.platform, lever.board_id, lever.vacancy_id) == ("lever", "acme", "abc-123")

    ashby = structured_ats.recognize("https://jobs.ashbyhq.com/acme/11111111-1111-4111-8111-111111111111")
    assert ashby.platform == "ashby"
    assert ashby.endpoint_kind == "public_json_list"

    smart = structured_ats.recognize("https://jobs.smartrecruiters.com/Acme/744000012345678")
    assert (smart.platform, smart.board_id, smart.vacancy_id) == ("smartrecruiters", "Acme", "744000012345678")
    assert smart.api_url.endswith("/companies/Acme/postings/744000012345678")
    assert structured_ats.recognize("https://jobs.smartrecruiters.com/oneclick-ui/company/Acme/publication/uuid") is None

    workday = structured_ats.recognize("https://acme.wd5.myworkdayjobs.com/en-US/careers/job/a/REQ-7")
    assert (workday.platform, workday.board_id, workday.vacancy_id) == ("workday", "careers", "REQ-7")
    assert workday.api_url is None


def test_greenhouse_adapter_normalizes_public_json(monkeypatch):
    payload = {
        "id": 123,
        "title": "Data Engineer",
        "company_name": "Acme",
        "location": {"name": "Remote"},
        "content": "&lt;p&gt;Build reliable pipelines.&lt;/p&gt;",
        "pay_input_ranges": [{"min_cents": 10000000, "max_cents": 12000000, "currency_type": "USD"}],
        "absolute_url": "https://job-boards.greenhouse.io/acme/jobs/123",
    }
    monkeypatch.setattr(structured_ats, "_json_get", lambda _url: payload)
    result = structured_ats.retrieve(payload["absolute_url"])
    assert result.ok
    assert result.title == "Data Engineer"
    assert result.description == "Build reliable pipelines."
    assert result.locations == ["Remote"]
    assert result.salary == "USD 100000.0-120000.0"
    assert result.page().job_id == "123"


def test_ashby_adapter_selects_only_requested_public_posting(monkeypatch):
    url = "https://jobs.ashbyhq.com/acme/job-2"
    monkeypatch.setattr(structured_ats, "_json_get", lambda _url: {"jobs": [
        {"id": "job-1", "title": "Other", "descriptionHtml": "<p>Other</p>"},
        {"id": "job-2", "title": "Researcher", "location": "Lahore", "descriptionHtml": "<p>Study fraud.</p>",
         "employmentType": "FullTime"},
    ]})
    result = structured_ats.retrieve(url)
    assert result.ok
    assert result.title == "Researcher"
    assert result.locations == ["Lahore"]
    assert result.employment_type == "FullTime"
