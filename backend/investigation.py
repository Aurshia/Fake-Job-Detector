"""Combine the existing analysis stages with auditable decision rules."""

from collections.abc import Callable
from time import perf_counter
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

from backend import models
from backend.audio_input import AudioSegment
from backend.content_risk import Assessment, assess_content
from backend.diagnostics import MODEL_EVENTS
from backend.job_extraction import ExtractionResult, extract_job
from backend.source_registry import check_domain, lookalike, target, words
from backend.source_verification import AUTHORIZED, SourceRequest, SourceResult, verify_source
from backend.spoken_report import sign_narration

Overall = Literal["Verified vacancy — low observed risk", "High fraud risk", "Suspicious", "Unverified",
                  "Insufficient information", "Supported by public evidence"]
Channel = Literal["recognized_employer_domain", "recognized_recruitment_partner", "conflicting", "unverified",
                  "missing"]
StageState = Literal["complete", "partial"]


class InputReview(BaseModel):
    model_config = ConfigDict(extra="forbid")
    kind: Literal["image", "audio"]
    original_text: str = Field(max_length=24000)
    seconds: float = Field(ge=0, allow_inf_nan=False)
    source_confirmed: bool = False
    public_search_confirmed: bool = False
    segments: list[AudioSegment] = Field(default_factory=list, max_length=160)

    @model_validator(mode="after")
    def ground_segments(self):
        if self.segments and self.kind != "audio":
            raise ValueError("Only audio reviews can include transcript timestamps.")
        for span in self.segments:
            if (span.end <= span.start or span.end_time < span.start_time
                    or self.original_text[span.start:span.end] != span.text):
                raise ValueError("Transcript timestamps must reference the original extracted text.")
        return self


class InvestigationRequest(SourceRequest):
    explain_with_ai: bool = False
    input_review: InputReview | None = None

    @model_validator(mode="after")
    def require_media_confirmation(self):
        if self.input_review and self.job_url and not self.input_review.source_confirmed:
            raise ValueError("Confirm the selected media source before retrieving it.")
        if self.input_review and self.discover_sources and not self.input_review.public_search_confirmed:
            raise ValueError("Confirm public search for the reviewed media before searching.")
        return self


class Finding(BaseModel):
    id: str
    summary: str
    references: list[str]


class Decision(BaseModel):
    assessment: Overall
    rule: str
    findings: list[Finding]


class ExplanationSelection(BaseModel):
    model_config = ConfigDict(extra="forbid")
    ordered_ids: list[str] = Field(min_length=1, max_length=8)


class Explanation(BaseModel):
    text: str
    method: Literal["deterministic", "local_model"]
    status: Literal["disabled", "complete", "fallback"]
    ordered_ids: list[str]
    next_steps: list[str]


class Stage(BaseModel):
    state: StageState
    seconds: float


class InvestigationReport(BaseModel):
    decision: Decision
    extraction: ExtractionResult
    content: Assessment
    source: SourceResult
    application_channel: Channel
    recruiter_authenticity: Literal["unverified"] = "unverified"
    explanation: Explanation
    stages: dict[str, Stage]
    partial: bool
    limitations: list[str]
    model_calls: dict[str, int]
    seconds: float
    input_review: InputReview | None = None
    corrected_text: str | None = None
    narration: str | None = None
    narration_token: str | None = None


FEE_STEP = "Pause the application. Do not send recruitment fees, banking credentials or verification codes."
CHANNEL_STEP = "Open the employer’s careers site independently and use its published application instructions."
RECRUITER_STEP = "Confirm the recruiter through a contact published by the employer before sharing personal information."
OFFLINE_STEP = "Ask the employer or issuing institution for the vacancy reference through an independently listed contact."
RECRUITER_LIMIT = "Recruiter identity and email sender authenticity remain unverified."
STAGE_LABELS = {
    "extraction": "Extracting job details",
    "content": "Checking the advertisement for risk indicators",
    "source": "Checking vacancy source and contact domains",
    "decision": "Applying evidence-based decision rules",
    "explanation": "Preparing the investigation explanation",
}


def https_url(value):
    try:
        return bool(value and target(value)[0].scheme == "https")
    except ValueError:
        return False


def application_channel(source):
    links = source.application_urls
    if not links:
        return "missing"
    if any(link.status == "conflicting" for link in links):
        return "conflicting"
    if any(link.status not in AUTHORIZED or not https_url(link.value) for link in links):
        return "unverified"
    # Check redirects when the retrieved URL is one of the advertised links.
    page = source.page
    selected = source.selected_url
    if selected and any(link.value == selected.value for link in links):
        if not page or any(not https_url(url) or check_domain(url, source.registry_record).status not in AUTHORIZED
                           for url in [*page.redirects, page.final_url]):
            return "unverified"
    return ("recognized_recruitment_partner" if any(link.status == "recognized_third_party" for link in links)
            else "recognized_employer_domain")


def decide(extraction, content, source, channel):
    findings = []

    def record(identifier, summary, *references):
        findings.append(Finding(id=identifier, summary=summary, references=list(references)))

    serious = moderate = uncertain = impersonation = False
    for index, indicator in enumerate(content.indicators):
        reference = f"/content/indicators/{index}"
        if indicator.certainty == "confirmed_in_text":
            record(f"content_{index}", indicator.explanation, reference)
            serious |= indicator.severity == "high"
            moderate |= indicator.severity in {"moderate", "low"}
        else:
            record(f"content_{index}", indicator.explanation, reference)
            uncertain = True

    for index, domain in enumerate(source.application_urls):
        if domain.status == "conflicting":
            reference = f"/source/application_urls/{index}"
            if source.registry_record and domain.hostname and lookalike(domain.hostname, source.registry_record):
                record(f"impersonation_{index}", "An advertised application hostname resembles the claimed employer’s "
                       "domain but belongs to a different registered domain.", reference, "/source/registry_record")
                impersonation = True
            else:
                record(f"channel_conflict_{index}", "The advertised application domain conflicts with the claimed employer.",
                       reference)

    vacancy = source.vacancy_status
    if vacancy == "Official vacancy matched":
        references = [f"/source/comparisons/{index}" for index, item in enumerate(source.comparisons)
                      if item.relation == "match" and item.field in {"company_name", "job_title", "job_id", "location"}]
        record("official_match", "A matching vacancy was found on an independently recognized source.",
               "/source/page/final_url", *references)
    elif vacancy == "Matching public listing found":
        record("public_listing_match", "A readable public listing or announcement corroborates the advertised vacancy text and employer. The publisher is not authenticated.",
               "/source/page/final_url", "/source/vacancy_status")
    elif vacancy == "Conflicting vacancy information":
        references = [f"/source/comparisons/{index}" for index, item in enumerate(source.comparisons)
                      if item.relation == "conflict"]
        record("vacancy_conflict", "The official vacancy source contains information that conflicts with the advertisement.",
               "/source/page/final_url", *references)
    else:
        record("vacancy_unconfirmed", "An active official vacancy match could not be established.",
               "/source/vacancy_status", "/source/limitations")

    if channel in {"unverified", "missing"}:
        record("channel_unconfirmed", "The advertisement’s application channel could not be confirmed.",
               "/application_channel", "/source/application_urls")
    if source.employer_domain.status in {"conflicting", "unknown", "invalid"}:
        record("employer_domain", source.employer_domain.reason, "/source/employer_domain")
    email = source.contact_email.status
    email_uncertain = email in {"unrelated_domain", "personal_email_provider", "unknown_relationship"}
    if email_uncertain:
        record("contact_domain", source.contact_email.reason, "/source/contact_email")
    incomplete_model = (extraction.status != "complete" or content.analysis_status != "complete"
                        or source.model_status == "unavailable")
    if incomplete_model:
        record("partial_analysis", "Some local analysis did not complete.", "/extraction/status",
               "/content/analysis_status", "/source/model_status")
    elif content.content_risk == "Insufficient information":
        record("limited_content", content.reasoning, "/content/content_risk", "/content/reasoning")
    if any(item.basis == "inferred" for item in extraction.evidence.get("company_name", [])):
        record("inferred_employer", "The claimed employer was inferred from the advertisement.",
               "/extraction/evidence/company_name")
    unresolved = [f"/source/comparisons/{index}" for index, item in enumerate(source.comparisons)
                  if item.field in {"qualifications", "application_instructions"}
                  and item.relation == "different_or_partial"
                  and words(item.source_evidence) not in {words(line) for line in item.ad_evidence.splitlines()}]
    if unresolved:
        record("inconclusive_comparison", "Some advertised requirements or application instructions could not be reconciled.",
               *unresolved)
    advertised_source = bool(source.selected_url and any(link.value == source.selected_url.value
                                                        for link in source.application_urls))
    if vacancy == "Official vacancy matched" and not advertised_source and channel not in {"unverified", "missing"}:
        record("different_source", "The checked vacancy used a separate URL from the advertised application links.",
               "/source/selected_url", "/source/application_urls")

    if serious:
        assessment, rule = "High fraud risk", "confirmed_serious_content"
    elif impersonation:
        assessment, rule = "High fraud risk", "advertised_impersonation_domain"
    elif moderate or channel == "conflicting" or vacancy == "Conflicting vacancy information" or (
        source.employer_domain.status == "conflicting"
    ):
        assessment, rule = "Suspicious", "confirmed_warning_or_conflict"
    elif (incomplete_model and content.content_risk != "Low observed risk") or (
        content.content_risk == "Insufficient information" and not uncertain
    ):
        assessment, rule = "Insufficient information", "insufficient_analysis_or_text"
    elif (vacancy == "Official vacancy matched" and content.content_risk == "Low observed risk"
          and channel in {"recognized_employer_domain", "recognized_recruitment_partner"}
          and source.employer_domain.status == "official" and not email_uncertain and not incomplete_model
          and not uncertain and not unresolved and advertised_source):
        record("low_observed_content", "The completed content assessment found no concrete risk indicators.",
               "/content/content_risk", "/content/analysis_status")
        record("recognized_channel", "The advertisement uses a recognized application domain.",
               "/application_channel", "/source/application_urls")
        assessment, rule = "Verified vacancy — low observed risk", "matched_vacancy_and_completed_low_risk_checks"
    elif (source.discovery_enabled and vacancy == "Official vacancy matched"
          and content.content_risk == "Low observed risk" and channel == "missing"
          and source.employer_domain.status == "official" and not email_uncertain and not incomplete_model
          and not uncertain and not unresolved):
        record("public_support", "An official vacancy matches, but no advertised application link was provided. Recruiter and advertisement authenticity remain unverified.",
               "/source/vacancy_status", "/application_channel", "/source/page/final_url")
        assessment, rule = "Supported by public evidence", "official_vacancy_without_advertised_channel"
    elif (vacancy == "Matching public listing found" and content.content_risk == "Low observed risk"
          and not incomplete_model and not uncertain and not unresolved and not email_uncertain
          and channel in {"missing", "unverified", "recognized_employer_domain", "recognized_recruitment_partner"}):
        assessment, rule = "Supported by public evidence", "corroborating_public_listing_not_authentication"
    else:
        assessment, rule = "Unverified", "insufficient_corroboration_for_verification"
    return Decision(assessment=assessment, rule=rule, findings=findings)


def explain(decision, use_ai, capture):
    by_id = {finding.id: finding for finding in decision.findings}
    ordered = list(by_id)
    method, state = "deterministic", "disabled"
    if use_ai:
        # The model selects the order of prevalidated statements. It never supplies report prose or facts.
        answer = models.chat(
            ExplanationSelection,
            "Order the most helpful finding IDs for an applicant. Put material risks and source findings first. "
            "Use only supplied IDs, with no duplicates. You cannot alter the assessment.",
            {"assessment": decision.assessment, "findings": {key: item.summary for key, item in by_id.items()}},
            response_log=capture,
        )
        if (answer and set(answer.ordered_ids) <= set(by_id)
                and len(set(answer.ordered_ids)) == len(answer.ordered_ids)):
            ordered = answer.ordered_ids + [key for key in ordered if key not in answer.ordered_ids]
            method, state = "local_model", "complete"
        else:
            state = "fallback"
    messages = [by_id[key].summary for key in ordered]
    messages = list(dict.fromkeys(messages))
    next_steps = [CHANNEL_STEP, RECRUITER_STEP]
    if decision.assessment in {"High fraud risk", "Suspicious"}:
        next_steps.insert(0, FEE_STEP)
    if "vacancy_unconfirmed" in by_id:
        next_steps.append(OFFLINE_STEP)
    return Explanation(text=" ".join([*messages, RECRUITER_LIMIT]), method=method, status=state,
                       ordered_ids=ordered, next_steps=next_steps)


def narration_for(decision, content, source, channel, explanation, partial):
    labels = {
        "recognized_employer_domain": "The advertised application domain is recognized.",
        "recognized_recruitment_partner": "The advertised recruitment platform is recognized for this employer.",
        "conflicting": "The advertised application domain conflicts with the employer.",
        "unverified": "The advertised application channel remains unverified.",
        "missing": "No advertised application link was identified.",
    }
    warnings = [item.explanation for item in content.indicators if item.certainty == "confirmed_in_text"]
    if not warnings:
        warnings = [finding.summary for finding in decision.findings
                    if finding.id.startswith(("impersonation_", "channel_conflict_", "vacancy_conflict"))]
    statements = [f"Overall assessment. {decision.assessment}.",
                  f"Content assessment. {content.content_risk}.",
                  f"Vacancy status. {source.vacancy_status}.", labels[channel]]
    statements.extend(list(dict.fromkeys(warnings))[:3])
    if partial:
        statements.append("Some investigation checks could not finish.")
    statements.append(RECRUITER_LIMIT)
    statements.extend(explanation.next_steps)
    return " ".join(statements)


def investigate(request: InvestigationRequest, *, progress: Callable | None = None, capture=None):
    """Run the stages sequentially and share the Phase 1 extraction by identity."""
    from backend.adaptive_review import review_content, REVIEW_BUDGET
    started = perf_counter()
    stages = {}
    calls = []
    model_calls = {}
    capture = capture if capture is not None else {}

    def run(name, work, state):
        stage_start = perf_counter()
        count = len(calls)
        if progress:
            progress(name, "running")
        result = work()
        finished = state(result)
        stages[name] = Stage(state=finished, seconds=round(perf_counter() - stage_start, 3))
        model_calls[name] = len(calls) - count
        if progress:
            progress(name, finished)
        return result

    review_token = REVIEW_BUDGET.set(1)
    token = MODEL_EVENTS.set(calls)
    try:
        extraction = run("extraction", lambda: extract_job(request.text, capture=capture.get("extraction")),
                         lambda result: "complete" if result.status == "complete" else "partial")
        model_calls["extraction"] = extraction.model_attempts
        content = run("content", lambda: review_content(assess_content, request.text, capture=capture.get("content")),
                      lambda result: "complete" if result.analysis_status == "complete" else "partial")
        model_calls["content"] = content.model_attempts
        source = run("source", lambda: verify_source(request.text, request.job_url, extraction=extraction,
                                                     capture=capture.get("source"),
                                                     discover_sources=request.discover_sources,
                                                     allow_embedded=not bool(request.input_review),
                                                     retrieve=not request.input_review or (
                                                         request.input_review.source_confirmed and bool(request.job_url)) or (
                                                         request.discover_sources and request.input_review.public_search_confirmed)),
                     lambda result: "partial" if (result.vacancy_status == "Verification unavailable" or
                                                   result.model_status == "unavailable") else "complete")
        channel = application_channel(source)
        decision = run("decision", lambda: decide(extraction, content, source, channel), lambda _: "complete")
        explanation = run("explanation", lambda: explain(decision, request.explain_with_ai, capture.get("explanation")),
                          lambda result: "partial" if result.status == "fallback" else "complete")
    finally:
        MODEL_EVENTS.reset(token)
        REVIEW_BUDGET.reset(review_token)
    limitations = list(dict.fromkeys([*extraction.warnings, *content.warnings, *source.limitations]))
    if explanation.status == "fallback":
        limitations.append("The optional model explanation was unavailable. The report uses a deterministic explanation.")
    partial = any(stage.state == "partial" for stage in stages.values())
    narration = narration_for(decision, content, source, channel, explanation, partial)
    return InvestigationReport(decision=decision, extraction=extraction, content=content, source=source,
                               application_channel=channel, explanation=explanation, stages=stages,
                               partial=partial,
                               model_calls=model_calls, limitations=limitations,
                               seconds=round(perf_counter() - started, 3), input_review=request.input_review,
                               corrected_text=request.text if request.input_review else None,
                               narration=narration, narration_token=sign_narration(narration))
