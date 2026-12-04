import re
from time import perf_counter
from uuid import uuid4

from backend import analysis, models, relevance, retrieval
from backend.diagnostics import MODEL_EVENTS, redact
from backend.extraction import public_link
from backend.schemas import Explanation, Options, Report

MANUAL = {
    "en": [
        "Find the employer's contact details independently and ask whether the exact vacancy and recruiter are authorized.",
        "Ask for the original dated recruitment notice and reference number. Check the application deadline.",
        "Confirm any fees on the official recruitment notice. Do not share OTPs, passwords or banking credentials.",
    ],
    "ur": [
        "ادارے کا رابطہ خود تلاش کریں اور متعلقہ آسامی اور بھرتی کرنے والے فرد کی تصدیق کروائیں۔",
        "تاریخ اور حوالہ نمبر والا اصل اشتہار مانگیں اور درخواست کی آخری تاریخ چیک کریں۔",
        "کسی بھی فیس کو اصل اعلان سے جانچیں۔ او ٹی پی، پاس ورڈ یا بینک کی خفیہ معلومات شیئر نہ کریں۔",
    ],
}
MISSING = {
    "en": {"company": "Independent company evidence", "vacancy": "Authenticated vacancy and application path",
           "recruiter": "Published official recruiter contact", "register": "Relevant official registration record"},
    "ur": {"company": "ادارے کا آزاد ثبوت", "vacancy": "تصدیق شدہ آسامی اور درخواست کا راستہ",
           "recruiter": "بھرتی کرنے والے کا شائع شدہ سرکاری رابطہ", "register": "ادارے کی رجسٹریشن کا متعلقہ ریکارڈ"},
}


def verify(text: str, options: Options, original=None, documents=(), warnings=(), *, progress=None):
    diagnostics = {"searches": [], "model_calls": [], "seconds": {}} if options.diagnostics else None
    token = MODEL_EVENTS.set(diagnostics["model_calls"] if diagnostics is not None else None)
    try:
        return _verify(text, options, original, documents, warnings, progress, diagnostics)
    finally:
        MODEL_EVENTS.reset(token)


def candidate_subject(job, candidates, text):
    if job.company or not candidates:
        return job
    postings = [item for item in candidates if item.basis == "JobPosting hiringOrganization"]
    identities = postings or candidates
    if len({analysis.normalized(item.name) for item in identities}) != 1:
        return job
    lead = identities[0]
    updates = {"company": lead.name}
    titles = {item.title for item in identities if item.title}
    if len(titles) == 1 and len(text.split()) == 1:
        updates.update(title=job.title or lead.title, reference=job.reference or lead.reference,
                       location=job.location or lead.location)
    return job.model_copy(update=updates)


def website_status(job, sources, signals):
    if not job.urls and not job.application_url:
        return "NOT PROVIDED"
    if "website_lookalike" in signals:
        return "POTENTIAL IMPERSONATION"
    relates = [item for item in sources if item.success and item.url in job.urls
               and (not job.application_url or item.url == job.application_url)]
    if any(item.trust == "high" and item.direction == "supports"
           and retrieval.registered(analysis.web_host(item.url)) == retrieval.registered(item.domain)
           for item in relates):
        return "OFFICIAL SOURCE"
    if relates and all(item.category in {"third-party recruitment platform", "applicant tracking system",
                                         "recruitment agency"} for item in relates):
        return "THIRD PARTY — UNVERIFIED"
    return "UNVERIFIED"


def decision_reasons(classification, findings, language):
    if findings and classification in {"LIKELY FRAUDULENT", "SUSPICIOUS"}:
        ids = ", ".join(rule.id for rule in findings)
        return [f"درج شدہ خطرے کی نشانیاں: {ids}" if language == "ur"
                else f"The classification follows the weighted indicators: {ids}."]
    reasons = {
        "en": {
            "VERIFIED": "An independently trusted recruitment source matches the vacancy and application link.",
            "LIKELY LEGITIMATE": "An independent official listing or notice supports the vacancy.",
            "UNVERIFIED": "Available evidence did not establish the vacancy's authenticity.",
        },
        "ur": {
            "VERIFIED": "ایک معتبر اور آزاد ذریعہ آسامی اور درخواست کے لنک کی تصدیق کرتا ہے۔",
            "LIKELY LEGITIMATE": "ایک آزاد سرکاری اعلان آسامی کی حمایت کرتا ہے۔",
            "UNVERIFIED": "دستیاب شواہد سے آسامی کی تصدیق نہیں ہو سکی۔",
        },
    }
    return [reasons[language][classification]]


def _verify(text, options, original, documents, warnings, progress, diagnostics):
    start = last = perf_counter()

    def update(stage, state="complete"):
        nonlocal last
        current = perf_counter()
        if diagnostics is not None:
            diagnostics["seconds"][stage] = round(current-last, 3)
        last = current
        if progress is not None:
            progress(stage, state)

    warnings = list(warnings)
    detected_language = analysis.detect(text)
    update("advertisement")
    job, model_ok = analysis.extract(text)
    only_url = bool(job.urls and len(text.split()) == 1)
    update("employer")
    if not model_ok and not only_url:
        warnings.append("Ollama extraction was unavailable. Used conservative text parsing.")
    sources, metadata = [], {}
    if options.mode == "online":
        manual = list(options.source_urls)
        sources, metadata, failures, queries = retrieval.collect(
            job, manual, advertisement=text, trace=diagnostics["searches"] if diagnostics is not None else None,
        )
        if failures:
            warnings.append(f"Public search failed for {failures} of {queries} queries.")
        if not any(source.success for source in sources):
            warnings.append("No usable online evidence was retrieved. Vacancy status remains unverified.")
        if not queries and not any(source.success for source in sources):
            warnings.append("No privacy-safe search terms were available.")
        update("search")
    else:
        update("search", "skipped")
    fetched = [source for source in sources if source.success]
    candidates = retrieval.employer_candidates(sources, metadata)
    subject = candidate_subject(job, candidates, text)
    sections = relevance.evidence_text(subject, text, fetched, metadata)
    embedding_used = False
    comparisons = [source.model_copy(update={"excerpt": sections[source.id]})
                   for source in fetched if source.id in sections]
    if comparisons and (not only_url or subject.title):
        try:
            models.rank(subject.title or "", job.description or (subject.title if only_url else text)[:3500], comparisons)
            by_id = {item.id: item for item in comparisons}
            for source in fetched:
                if source.id in by_id:
                    source.relevance = by_id[source.id].relevance
                    source.title_similarity = by_id[source.id].title_similarity
            embedding_used = True
        except (AttributeError, ImportError, OSError, RuntimeError, ValueError):
            warnings.append("Local multilingual embeddings are unavailable.")
    company, vacancy, recruiter, signals, registry_match = analysis.verify_sources(subject, sources, metadata)
    website = website_status(job, sources, signals)
    identity = "VERIFIED" if company == "VERIFIED" and (job.company or website == "OFFICIAL SOURCE") else "UNVERIFIED"
    if subject is not job and identity == "VERIFIED":
        job = subject
    if options.mode == "online" and job.recruiter_email:
        mx = analysis.mx_available(job.recruiter_email)
        if mx is not None:
            warnings.append("Recruiter email domain publishes an MX record." if mx else
                            "No MX record was found for the recruiter email domain.")
    if documents:
        warnings.append("Additional document text was supplied for reassessment. Its authenticity is unverified.")
    update("comparison", "complete" if fetched else "skipped")
    risk_text = text
    if only_url and job.application_url:
        requested = next((source for source in fetched if source.url == job.application_url), None)
        if requested:
            postings = [item for item in metadata.get(requested.id, []) if retrieval.schema_type(item, "JobPosting")]
            if len(postings) == 1 and isinstance(postings[0].get("description"), str):
                risk_text = sections.get(requested.id, text)
    findings = analysis.indicators(risk_text, signals)
    risk = min(100, sum(item.weight for item in findings))
    if risk >= 60:
        classification = "LIKELY FRAUDULENT"
    elif risk >= 30:
        classification = "SUSPICIOUS"
    elif vacancy == "VERIFIED" and risk == 0:
        classification = "VERIFIED"
    elif (vacancy == "VERIFIED" or (vacancy in {"OFFICIAL LISTING FOUND", "OFFICIAL NOTICE MATCH"}
                                  and not job.application_url)) and risk < 15:
        classification = "LIKELY LEGITIMATE"
    else:
        classification = "UNVERIFIED"
    update("indicators")
    explanation = None
    scores = relevance.rank_for_reasoning(subject, text, fetched, sections, findings)
    for source in fetched:
        source.reasoning_relevance = scores.get(source.id)
    ranked = sorted((source for source in fetched if source.id in scores),
                    key=lambda item: scores[item.id], reverse=True)[:3]
    supplied = {source.id: {"excerpt": sections[source.id][:400], "relationship": source.direction,
                            "category": source.category} for source in ranked}
    explanation_failure = None
    if model_ok or (only_url and supplied):
        citation_instruction = ("Cite only supplied evidence IDs." if supplied else
                                "There are no source IDs. Set evidence_ids to [] and omit citations.")
        language = "Urdu script" if options.language == "ur" else "English"
        explanation = models.chat(
            Explanation,
            "Explain the given verdict in one or two short sentences. "
            "For UNVERIFIED, state what remains unconfirmed. Omit URLs. "
            f"{citation_instruction} Use {language}.",
            {"status": classification, "company": company, "vacancy": vacancy, "recruiter": recruiter,
             "mode": options.mode, "risk": risk, "signals": [item.id for item in findings],
             "advertisement": text[:500], "retrieved_sources": supplied,
             "unverified_user_documents": [document[:250] for document in documents[:2]]},
        )
        if explanation:
            cited = set(explanation.evidence_ids) | set(re.findall(r"\bE\d+\b", explanation.summary))
            if cited - supplied.keys():
                explanation_failure = "model cited an unknown evidence ID"
            elif re.search(r"https?://|\bwww\.", explanation.summary, re.I):
                explanation_failure = "model output included a URL"
            if explanation_failure:
                explanation = None
        else:
            explanation_failure = "model returned no valid structured explanation"
        if not explanation:
            warnings.append("A grounded local AI explanation was unavailable.")
    missing = MISSING[options.language]
    missing_evidence = []
    for key, status, expected in (
        ("company", company, "VERIFIED"), ("vacancy", vacancy, "VERIFIED"),
        ("recruiter", recruiter, "OFFICIAL CONTACT MATCH"),
    ):
        if status != expected:
            missing_evidence.append(missing[key])
    if not registry_match:
        missing_evidence.append(missing["register"])
    reasons = decision_reasons(classification, findings, options.language)
    if diagnostics is not None:
        diagnostics.update(
            original_input=redact((original if original is not None else text)[:5000]),
            extracted_urls=[public_link(link) for link in job.urls],
            extracted_job={key: redact(value) for key, value in job.model_dump().items()
                           if key in {"company", "title", "reference", "location", "salary"} and value},
            employer_candidates=[{"source": item.source_id, "name": redact(item.name), "basis": item.basis}
                                 for item in candidates],
            sources=[{"id": source.id, "url": public_link(source.url),
                      "final_url": public_link(source.final_url) if source.final_url else None,
                      "redirects": [public_link(link) for link in source.redirects],
                      "status": source.retrieval_status, "similarity": source.relevance,
                      "title_similarity": source.title_similarity, "reasoning_relevance": scores.get(source.id),
                      "excerpt": redact(sections.get(source.id, "")[:320])} for source in sources],
            fraud_rules=[item.id for item in findings],
            extraction="skipped for URL-only input" if only_url else "valid" if model_ok else "deterministic fallback",
            evidence_given_to_model=list(supplied) if model_ok or (only_url and supplied) else [],
            explanation="accepted" if explanation else "unavailable or rejected",
            explanation_failure=explanation_failure,
            decision={"verdict": classification, "risk": risk, "reasons": reasons},
            warnings=warnings,
        )
        diagnostics["seconds"].update(report=round(perf_counter()-last, 3), total=round(perf_counter()-start, 3))
    for source in sources:
        source.excerpt = sections.get(source.id, source.excerpt)[:2600]
    model_names = {}
    if model_ok or explanation:
        model_names["llm"] = models.OLLAMA_MODEL
    if embedding_used:
        model_names["embeddings"] = models.EMBEDDING_MODEL
    return Report(
        id=uuid4().hex, created_at=retrieval.now(), mode=options.mode, online_completed=bool(fetched),
        language=options.language, detected_language=detected_language, original_text=original if original is not None else text,
        analyzed_text=text, job=job, classification=classification, company_legitimacy=company,
        vacancy_authenticity=vacancy, recruiter_authenticity=recruiter, fraud_risk_score=risk,
        evidence_quality="high" if vacancy == "VERIFIED" else
                         "medium" if company == "VERIFIED" or signals.get("official_conflict") else "low",
        missing_evidence=missing_evidence, manual_steps=MANUAL[options.language], evidence=sources, indicators=findings,
        ai_explanation=explanation, warnings=warnings, models=model_names, supporting_documents=len(documents),
        employer_existence=company, employer_identity=identity, website_authenticity=website,
        employer_candidates=candidates, decision_reasons=reasons, diagnostics=diagnostics,
    )

