from backend import investigation, online_evidence, source_verification, vacancy_page
from backend.job_extraction import JobInformation
from backend.job_identity import location_relation, role_words


def test_no_url_user_consent_controls_search(monkeypatch):
    requests = []
    monkeypatch.setattr("backend.models.chat", lambda *args, **kwargs: None)
    monkeypatch.setattr(online_evidence, "discover", lambda *args, **kwargs: (
        requests.append(args) or online_evidence.OnlineEvidence(status="no_relevant_results"), []))
    for confirmed in (False, True):
        ad = "Company: Example Manufacturing\nJob title: Process Engineer\nLocation: Lahore, Pakistan"
        result = investigation.investigate(investigation.InvestigationRequest(
            text=ad, online_confirmed=confirmed,
            input_review=investigation.InputReview(kind="image", original_text=ad, seconds=0)))
        assert bool(requests) is confirmed
        assert bool(result.source.online) is confirmed
    assert requests[0][0].company_name == "Example Manufacturing"


def test_query_variations_use_known_job_fields_without_contact_data():
    job = JobInformation(company_name="Apex Research", job_title="Management Trainee Officers (MTOs)",
                         location="KPK & Islamabad | 02 Positions", contact_email="private@example.net",
                         contact_phone="+923001234567", job_id="604235")
    queries, pakistan = online_evidence.queries_for(job, None, "Pashto fluency is mandatory.")
    assert pakistan and 3 <= len(queries) <= 6
    assert any("604235" in query for query in queries)
    assert any("pashto" in query for query in queries)
    assert all("1234567" not in query and "@" not in query and "02 Positions" not in query for query in queries)
    assert role_words("MTOs") == role_words(job.job_title)
    assert location_relation(job.location, "Khyber Pakhtunkhwa; Islamabad, PK") == "equivalent"
    assert location_relation(job.location, "Khyber Pakhtunkhwa, PK") == "partial"
    assert location_relation("London, UK", "London, Canada") == "different_or_partial"


def test_targeted_fraud_queries_use_employer_and_role_without_contact_details():
    job = JobInformation(company_name="Concentrix", job_title="Data Entry")
    queries, _ = online_evidence.queries_for(job, None, "Position available now.", fraud_screen=True)
    assert any("Concentrix" in query and "Data Entry" in query and "scam" in query for query in queries)
    assert all("@" not in query for query in queries)


def test_media_online_consent_runs_discovery_without_a_selected_url(monkeypatch):
    calls = []
    monkeypatch.setattr("backend.models.chat", lambda *args, **kwargs: None)
    monkeypatch.setattr(online_evidence, "discover", lambda *args, **kwargs: (
        calls.append(args) or online_evidence.OnlineEvidence(status="no_relevant_results"), []))
    text = "cto\nPart-time work\nContact recruiter@example.org"
    request = investigation.InvestigationRequest(
        text=text,
        input_review=investigation.InputReview(kind="image", original_text=text, seconds=1),
        online_confirmed=True,
        retrieve_public_source=True,
    )
    result = investigation.investigate(request)
    assert calls and result.source.online is not None


def test_documented_scam_report_requires_authoritative_clue_match():
    job = JobInformation(job_title="cto", contact_email="contact@deloitteltd.com")
    source = online_evidence.PublicSource(
        id="web-1",
        url="https://scamnet.example.gov.au/report",
        final_url="https://scamnet.example.gov.au/report",
        title="Fake recruitment advertisement warning",
        status="retrieved_no_vacancy",
    )
    item = online_evidence.Retrieved(source, body="The report describes fraudsters impersonating Deloitte in fake recruitment advertisements.")
    assert online_evidence.documented_scam_match(item, job)
    unrelated = online_evidence.Retrieved(
        online_evidence.PublicSource(id="web-2", url="https://agency.example.gov.au/jobs", final_url="https://agency.example.gov.au/jobs",
                                     title="Recruitment scam warning", status="retrieved_no_vacancy"),
        body="General advice about recruitment scams with no employer or domain match.")
    assert not online_evidence.documented_scam_match(unrelated, job)


def test_documented_warning_does_not_accuse_established_contact_domain():
    job = JobInformation(job_title="Software Engineer", contact_email="jobs@deloitte.com")
    warning = online_evidence.Retrieved(
        online_evidence.PublicSource(id="web-1", url="https://scamnet.example.gov.au/report",
                                     final_url="https://scamnet.example.gov.au/report",
                                     title="Fake recruitment advertisement warning", status="retrieved_no_vacancy"),
        body="Fraudsters impersonating Deloitte in fake recruitment advertisements.")
    assert not online_evidence.documented_scam_match(warning, job, established_domains={"deloitte.com"})


def test_mailbox_identity_clue_generates_warning_queries_without_exposing_address():
    job = JobInformation(job_title="Store Assistant", contact_email="acmewarehousejobs@gmail.com")
    queries, _ = online_evidence.queries_for(job, None, "")
    assert any('"acme" "fake advert"' in query for query in queries)
    assert all("@" not in query and "acmewarehousejobs@gmail.com" not in query for query in queries)


def test_warning_index_candidates_are_bounded_and_generic():
    job = JobInformation(contact_email="acmewarehousejobs@gmail.com")
    urls = online_evidence.warning_index_urls(job)
    assert len(urls) == 5
    assert urls[0] == "https://blog.acme.co.za/?s=fake+adverts"
    assert all("acmewarehousejobs" not in url for url in urls)


def test_official_employer_domain_warning_can_match_without_government_host():
    job = JobInformation(job_title="Store Assistant", contact_email="acmewarehousejobs@gmail.com")
    source = online_evidence.PublicSource(
        id="web-1", url="https://blog.acme.co.za/fake-adverts", final_url="https://blog.acme.co.za/fake-adverts",
        title="Beware of these fake adverts", status="retrieved_no_vacancy")
    item = online_evidence.Retrieved(source, body=(
        "Job scam warning: Acme is not recruiting through this advertisement. "
        "Legitimate jobs use corporate emails and published contact details."))
    assert online_evidence.documented_scam_match(item, job)
    assert "Official employer warning source" in source.findings
    assert "job scam" in source.findings["Documented report excerpt"].lower()


def test_third_party_generic_warning_still_does_not_match_mailbox_clue():
    job = JobInformation(job_title="Store Assistant", contact_email="acmewarehousejobs@gmail.com")
    source = online_evidence.PublicSource(
        id="web-2", url="https://advice.example.org/job-scams", final_url="https://advice.example.org/job-scams",
        title="Job scam warning", status="retrieved_no_vacancy")
    item = online_evidence.Retrieved(source, body="General advice about recruitment scams with no employer named.")
    assert not online_evidence.documented_scam_match(item, job)


def test_official_warning_without_ad_specific_clue_does_not_match_every_vacancy():
    job = JobInformation(job_title="Software Engineer", contact_email="jobs@acme.com")
    source = online_evidence.PublicSource(
        id="web-3", url="https://blog.acme.co.za/fake-adverts", final_url="https://blog.acme.co.za/fake-adverts",
        title="Fake adverts warning", status="retrieved_no_vacancy")
    item = online_evidence.Retrieved(
        source, body="Job scam warning: Acme has seen a fake retail-loan advert. Avoid sharing it.")
    assert not online_evidence.documented_scam_match(item, job)


def test_visible_job_is_parsed_without_structured_metadata():
    url = "https://www.example.com/jobs/view/123"
    body = ("Sales and Marketing Management Trainee\nApex Ltd\nKarachi, Pakistan\n"
            "Sales and Marketing Management Trainee\nApex Ltd\nKarachi, Pakistan\n"
            "Management Trainee Officers (MTOs)\n📍 Karachi | 02 Positions\n"
            "Key Responsibilities\nContact new customers\nCandidate Profile\nSales experience\n")
    result = vacancy_page.parse_page(url, (url, "2026-12-05", ("Sales and Marketing Management Trainee at Apex Ltd", None, body, [])))
    assert result.parse_status == "parsed" and result.company_name == "Apex Ltd"
    assert result.job_title == "Management Trainee Officers (MTOs)"
    assert result.locations == ["Karachi | 02 Positions"]


def test_generic_recruitment_page_is_parsed_from_title_and_sections():
    url = "https://careers.example.org/learning-development-associate"
    title = "Learning & Development Associate - LUMS Centre for Entrepreneurship"
    body = ("Learning & Development Associate\nLUMS Centre for Entrepreneurship\nLahore, Pakistan\n"
            "Responsibilities\nDesign founder learning journeys and track project milestones.\n"
            "Qualifications\nBachelor's degree and strong analytical skills.\n"
            "To apply\nSend a CV to the published employer address.\n")
    result = vacancy_page.parse_page(url, (url, "2026-12-12", (title, None, body, [])))
    assert result.parse_status == "parsed"
    assert result.job_title == "Learning & Development Associate"
    assert result.company_name == "LUMS Centre for Entrepreneurship"


def test_discovered_model_proposal_cannot_upgrade_partial_place_or_invent_quote(monkeypatch):
    comparisons = [source_verification.Comparison(field="location", relation="partial",
                    ad_evidence="KPK & Islamabad | 02 Positions", source_evidence="Khyber Pakhtunkhwa, PK",
                    method="deterministic")]
    proposals = source_verification.ModelComparison(findings=[source_verification.ModelFinding(
        field="location", relation="match", ad_excerpt=comparisons[0].ad_evidence,
        source_excerpt=comparisons[0].source_evidence)])
    monkeypatch.setattr("backend.models.chat", lambda *args, **kwargs: proposals)
    result, status, rejected = source_verification.contextual(
        comparisons, comparisons[0].ad_evidence, None, source_id="web-1")
    assert result == comparisons and status == "complete" and rejected == 1


def test_exchange_attribution_requires_exact_issuer_and_link():
    site = "https://dps.psx.com.pk/company/APEX"
    source = online_evidence.PublicSource(id="web-1", url=site, final_url=site,
                                         title="APEX - Stock quote for Apex Limited - Pakistan Stock Exchange (PSX)",
                                         status="retrieved_no_vacancy")
    item = online_evidence.Retrieved(source, body="Company Profile\nWEBSITE\nwww.apex.example",
                                     metadata=[{"linked_pages": [("https://www.apex.example", "www.apex.example")]}])
    item.source.final_url = site.replace("https:", "http:")
    assert online_evidence.psx_profile(item, "Apex Limited") is None
    item.source.final_url = site
    assert online_evidence.psx_profile(item, "Other Company") is None and not source.findings
    assert online_evidence.psx_profile(item, "The Apex Ltd") == "https://www.apex.example/"
    assert source.findings["Official domain attribution"] == "www.apex.example"


def test_public_corroboration_does_not_authorize_an_advertised_mailbox(monkeypatch):
    monkeypatch.setattr("backend.models.chat", lambda *args, **kwargs: None)
    employer = "Apex Research"
    title = "Research Assistant"
    domain = "apex.example"
    corporation = f"https://{domain}/careers"
    board = "https://www.rozee.pk/research-assistant-jobs-1234"
    ad = (f"Company: {employer}\nJob title: {title}\nLocation: Islamabad, Pakistan\n"
          f"Contact email: private@{domain}\nResearch staff will assist with data collection and prepare reports.")
    registry = online_evidence.PublicSource(
        id="web-1", url="https://dps.psx.com.pk/company/APEX",
        status="retrieved_no_vacancy", findings={"Employer existence evidence": employer,
                                                 "Official domain attribution": domain})
    public_contact = online_evidence.PublicSource(id="web-2", url=corporation, final_url=corporation,
                                                status="retrieved_no_vacancy")
    vacancy = online_evidence.PublicSource(id="web-3", url=board, final_url=board, status="parsed")
    items = [
        online_evidence.Retrieved(registry),
        online_evidence.Retrieved(public_contact, vacancy_page.VacancyPage(
            source_url=corporation, final_url=corporation, retrieved_at="2026-12-05",
            redirects=[], format="no_listing"), f"Corporate Office\ninfo@{domain}"),
        online_evidence.Retrieved(vacancy, vacancy_page.VacancyPage(
            source_url=board, final_url=board, retrieved_at="2026-12-05", redirects=[],
            format="job_posting", job_title=title, company_name=employer, locations=["Islamabad, PK"])),
    ]
    monkeypatch.setattr(online_evidence, "discover", lambda *args: (
        online_evidence.OnlineEvidence(status="retrieved", sources=[item.source for item in items]), items))
    result = source_verification.verify_source(ad, use_llm=False, search_online=True)
    assert result.vacancy_status == "Matching public vacancy"
    assert result.online.public_vacancy_source_id == "web-3"
    assert result.online.email_association_source_id == "web-2"
    assert not result.online.official_vacancy_source_id and not result.online.mailbox_source_id
    assert investigation.application_channel(result) == "email_domain_associated"
