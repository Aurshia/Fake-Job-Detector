"""Combine the existing analysis stages with auditable decision rules."""

import hmac
import json
import re
from collections.abc import Callable
from datetime import UTC, datetime
from time import perf_counter
from typing import Literal
from uuid import uuid4

from pydantic import BaseModel, ConfigDict, Field, model_validator

from backend import models
from backend.audio_input import AudioSegment
from backend.content_risk import Assessment, assess_content
from backend.diagnostics import MODEL_EVENTS
from backend.employer_discovery import DiscoveryResult
from backend.job_extraction import ExtractionResult, extract_job
from backend.report_summary import verification_summary
from backend.source_registry import check_domain, lookalike, target, words
from backend.source_verification import AUTHORIZED, SourceRequest, SourceResult, verify_source
from backend.spoken_report import SIGNING_KEY, sign_narration
from backend.vacancy_page import NJP_HOSTS

Overall = Literal["Verified vacancy — low observed risk", "High fraud risk", "Suspicious", "Unverified",
                  "Insufficient information", "Supported by Public Evidence",
                  "Employer Verified - Vacancy Unconfirmed", "No Obvious Warning Signs - Verification Incomplete",
                  "Online Verification Unavailable"]
Channel = Literal["recognized_employer_domain", "recognized_recruitment_partner", "conflicting", "unverified",
                  "missing", "user_supplied_verification_url", "email_unverified", "email_domain_associated",
                  "published_vacancy_email"]
StageState = Literal["complete", "partial"]


class InputReview(BaseModel):
    model_config = ConfigDict(extra="forbid")
    kind: Literal["image", "audio"]
    original_text: str = Field(max_length=24000)
    seconds: float = Field(ge=0, allow_inf_nan=False)
    source_confirmed: bool = False
    quality_limited: bool = False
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
    retrieve_public_source: bool = True
    online_confirmed: bool = False

    @model_validator(mode="after")
    def require_media_confirmation(self):
        if self.input_review and self.job_url and not self.input_review.source_confirmed:
            raise ValueError("Confirm the selected media source before retrieving it.")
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
    archive_signature: str | None = Field(default=None, max_length=64)
    investigation_id: str | None = None
    investigated_at: datetime | None = None
    submitted: InvestigationRequest | None = None
    verification: dict | None = None
    discovery: DiscoveryResult | None = None


def sign_archive(report):
    canonical = json.dumps(report.model_dump(mode="json", exclude={"narration_token", "archive_signature"}),
                           sort_keys=True, ensure_ascii=False).encode("utf-8")
    return hmac.digest(SIGNING_KEY, b"jobshield-archive\0" + canonical, "sha256").hex()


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
        if source.contact_email.value:
            if source.online and source.online.mailbox_source_id:
                return "published_vacancy_email"
            if ((source.online and source.online.email_association_source_id) or
                    source.contact_email.status in {"matching_official_domain", "recognized_recruitment_partner"}):
                return "email_domain_associated"
            return "email_unverified"
        if source.selected_url:
            # A separately supplied URL is verification evidence, not an
            # application channel advertised by the employer.
            return "user_supplied_verification_url"
        return "missing"
    if any(link.status == "conflicting" for link in links):
        return "conflicting"
    page, online = source.page, source.online
    if page and online and online.official_vacancy_source_id and len(links) == 1 and links[0].value == page.source_url:
        if all(https_url(url) and target(url)[1] in NJP_HOSTS for url in [page.source_url, *page.redirects, page.final_url]):
            return "recognized_recruitment_partner"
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


def decide(extraction, content, source, channel, *, unreadable_image=False):
    findings = []

    def record(identifier, summary, *references):
        findings.append(Finding(id=identifier, summary=summary, references=list(references)))

    serious = moderate = uncertain = impersonation = False

    def unique_contextual(concerns):
        """Deduplicate concerns before they can corroborate one another."""
        unique = []
        for concern in concerns:
            incoming = {word for quote in getattr(concern, "evidence", [])
                        for word in re.findall(r"[a-z0-9]+", quote.excerpt.casefold())}
            if not incoming:
                incoming = set(re.findall(r"[a-z0-9]+", str(getattr(concern, "explanation", "")).casefold()))
            duplicate = False
            for previous in unique:
                previous_words = {word for quote in getattr(previous, "evidence", [])
                                  for word in re.findall(r"[a-z0-9]+", quote.excerpt.casefold())}
                if not previous_words:
                    previous_words = set(re.findall(r"[a-z0-9]+", str(getattr(previous, "explanation", "")).casefold()))
                overlap = any(left.start < right.end and right.start < left.end
                              for left in getattr(previous, "evidence", [])
                              for right in getattr(concern, "evidence", []))
                union = incoming | previous_words
                similar = len(incoming & previous_words) / len(union) if union else 0
                if overlap or similar >= 0.72:
                    duplicate = True
                    break
            if not duplicate:
                unique.append(concern)
        return unique

    contextual_concerns = unique_contextual(list(getattr(content, "contextual_concerns", [])))
    contextual_count = len(contextual_concerns)
    for index, indicator in enumerate(content.indicators):
        reference = f"/content/indicators/{index}"
        if indicator.certainty == "confirmed_in_text":
            record(f"content_{index}", indicator.explanation, reference)
            serious |= indicator.severity == "high"
            moderate |= indicator.severity in {"moderate", "low"}
        else:
            record(f"content_{index}", indicator.explanation, reference)
            uncertain = True

    for index, concern in enumerate(contextual_concerns):
        record(
            f"contextual_concern_{index}",
            concern.explanation,
            f"/content/contextual_concerns/{index}",
        )
        uncertain = True

    learned = getattr(content, "learned_signal", None)
    statistical_signal = bool(learned and learned.status == "available" and
                              learned.label == "pattern_associated")
    if statistical_signal:
        record(
            "statistical_pattern_signal",
            "A local supervised model found patterns associated with historically fraudulent postings. "
            "This is a triage signal only and is not proof of fraud.",
            "/content/learned_signal",
        )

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
    elif vacancy == "Conflicting vacancy information":
        references = [f"/source/comparisons/{index}" for index, item in enumerate(source.comparisons)
                      if item.relation == "conflict"]
        record("vacancy_conflict", "The official vacancy source contains information that conflicts with the advertisement.",
               "/source/page/final_url", *references)
    else:
        record("vacancy_unconfirmed", "An active official vacancy match could not be established.",
               "/source/vacancy_status", "/source/limitations")

    if channel == "user_supplied_verification_url":
        record("supplied_url_not_advertised", "The supplied URL was checked as verification evidence; no application link was extracted from the advertisement.",
               "/application_channel", "/source/selected_url", "/source/application_urls")
    if channel in {"unverified", "missing", "user_supplied_verification_url", "email_unverified", "email_domain_associated"}:
        record("channel_unconfirmed", "The advertisement’s application channel could not be confirmed.",
               "/application_channel", "/source/application_urls")
    if source.employer_domain.status in {"conflicting", "unknown", "invalid"}:
        record("employer_domain", source.employer_domain.reason, "/source/employer_domain")
    email = source.contact_email.status
    email_uncertain = email in {"unrelated_domain", "personal_email_provider", "unknown_relationship"}
    if email_uncertain and not (source.online and source.online.email_association_source_id):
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
    documented_scam = bool(source.online and getattr(source.online, "documented_scam_source_id", None))
    if documented_scam:
        record("documented_scam_report",
               "An authoritative public report describes recruitment fraud matching a concrete clue in this advertisement. "
               "This is external evidence about the offer pattern, not proof of the sender's identity.",
               f"/source/online/sources/{getattr(source.online, 'documented_scam_source_id', '')}",
               "/source/online/documented_scam_source_id")
    unresolved = [f"/source/comparisons/{index}" for index, item in enumerate(source.comparisons)
                  if item.field in {"qualifications", "application_instructions"}
                  and item.relation == "different_or_partial"
                  and words(item.source_evidence) not in {words(line) for line in item.ad_evidence.splitlines()}]
    if unresolved:
        record("inconclusive_comparison", "Some advertised requirements or application instructions could not be reconciled.",
               *unresolved)
    advertised_source = bool(source.selected_url and any(link.value == source.selected_url.value
                                                        for link in source.application_urls))
    if vacancy == "Official vacancy matched" and source.selected_url and not advertised_source and channel in {
        "recognized_employer_domain", "recognized_recruitment_partner"
    }:
        record("different_source", "The checked vacancy used a separate URL from the advertised application links.",
               "/source/selected_url", "/source/application_urls")

    if documented_scam:
        assessment, rule = "High fraud risk", "documented_recruitment_scam_match"
    elif serious:
        assessment, rule = "High fraud risk", "confirmed_serious_content"
    elif impersonation:
        assessment, rule = "High fraud risk", "advertised_impersonation_domain"
    elif moderate or channel == "conflicting" or vacancy == "Conflicting vacancy information" or (
        source.employer_domain.status == "conflicting"
    ):
        assessment, rule = "Suspicious", "confirmed_warning_or_conflict"
    elif (contextual_count >= 2 or (contextual_count >= 1 and statistical_signal)) and not serious and not impersonation:
        record(
            "contextual_screening",
            "Grounded contextual concerns, supported by either a second concern or an independent statistical pattern signal, require further verification; neither establishes fraud alone.",
            "/content/contextual_concerns", "/content/learned_signal",
        )
        assessment, rule = "Suspicious", "contextual_patterns_require_verification"
    elif statistical_signal and not contextual_count and not serious and not impersonation:
        record(
            "statistical_screening",
            "A local supervised model detected a pattern associated with historically fraudulent postings, "
            "but contextual analysis confirmed no specific warning. Further verification is required; this is "
            "not proof of fraud.",
            "/content/learned_signal", "/content/contextual_concerns",
        )
        assessment, rule = "Unverified", "statistical_pattern_requires_verification"
    elif (source.online and source.online.public_vacancy_source_id
          and content.content_risk == "Insufficient information" and not serious
          and not impersonation and vacancy in {"Matching public vacancy", "Official vacancy matched"}):
        # A structured vacancy match is useful evidence even when the supplied
        # advertisement is too short for a complete content-risk assessment.
        # Keep the content limitation visible rather than upgrading to a
        # low-risk or authentic conclusion.
        record("public_support", "A matching public vacancy was retrieved, but the advertisement text was insufficient for a complete content-risk assessment.",
               "/source/online/public_vacancy_source_id", "/content/content_risk")
        assessment, rule = "Supported by Public Evidence", "corroborated_public_vacancy_content_incomplete"
    elif unreadable_image or (incomplete_model and content.content_risk != "Low observed risk") or (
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
    elif (source.online and source.online.public_vacancy_source_id
          and not uncertain and not incomplete_model and not unreadable_image):
        record("public_support", "The employer and a matching public vacancy have corroborating evidence. Verify the advertised application channel independently.",
               "/source/online/employer_domain" if source.online.employer_domain else "/source/online/employer_exists_source_id",
               "/source/online/public_vacancy_source_id")
        assessment, rule = "Supported by Public Evidence", "corroborated_public_vacancy"
    elif (source.online and (source.online.employer_domain or source.online.employer_exists_source_id
                             or source.employer_domain.status == "official")
          and content.content_risk == "Low observed risk" and not uncertain
          and not incomplete_model and not unreadable_image):
        record("employer_support", "A public source or recognized employer domain supports the claimed employer, but a specific matching vacancy was not confirmed.",
               "/source/employer_domain", "/source/online/employer_exists_source_id")
        assessment, rule = "Employer Verified - Vacancy Unconfirmed", "employer_supported_vacancy_unconfirmed"
    elif (source.online and source.online.status in {"search_failed", "retrieval_failed"}
          and content.content_risk == "Low observed risk" and not uncertain
          and not incomplete_model and not unreadable_image):
        record("online_unavailable", "Online retrieval could not complete, so the advertisement was not authenticated.",
               "/source/online/status", "/source/limitations")
        assessment, rule = "Online Verification Unavailable", "online_retrieval_unavailable"
    elif (source.online and content.content_risk == "Low observed risk" and not uncertain
          and not incomplete_model and not unreadable_image):
        record("verification_incomplete", "No concrete content warning was found, but the available public evidence did not establish a matching vacancy.",
               "/content/content_risk", "/source/online/status", "/source/vacancy_status")
        assessment, rule = "No Obvious Warning Signs - Verification Incomplete", "no_warning_but_public_verification_incomplete"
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
            model=models.FRAUD_MODEL,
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
        "user_supplied_verification_url": "A supplied URL was checked for the vacancy; no advertised application link was identified.",
        "email_unverified": "The advertisement uses email. The mailbox remains unverified.",
        "email_domain_associated": "The employer publishes a contact on the same email domain. The advertised mailbox remains unverified.",
        "published_vacancy_email": "The official vacancy publishes the advertised mailbox. Sender identity remains unverified.",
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
    started = perf_counter()
    investigated_at = datetime.now(UTC)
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

    token = MODEL_EVENTS.set(calls)
    try:
        extraction = run("extraction", lambda: extract_job(request.text, capture=capture.get("extraction")),
                         lambda result: "complete" if result.status == "complete" else "partial")
        model_calls["extraction"] = extraction.model_attempts
        content = run("content", lambda: assess_content(request.text, capture=capture.get("content"),
                                                         job=extraction.job),
                      lambda result: "complete" if result.analysis_status == "complete" else "partial")
        model_calls["content"] = content.model_attempts
        source = run("source", lambda: verify_source(request.text, request.job_url, extraction=extraction,
                                                     capture=capture.get("source"),
                                                     retrieve=request.retrieve_public_source and (
                                                         request.online_confirmed or not request.input_review
                                                         or (request.input_review.source_confirmed and bool(request.job_url))),
                                                     search_online=request.online_confirmed and request.retrieve_public_source,
                                                     fraud_screen=(getattr(content, "learned_signal", None) is not None and
                                                                   content.learned_signal.label == "pattern_associated") or
                                                                  bool(getattr(content, "contextual_concerns", []))),
                     lambda result: "partial" if (result.vacancy_status == "Verification unavailable" or
                                                   result.model_status == "unavailable" or (result.online and
                                                   result.online.status in {"retrieval_failed", "search_failed"})) else "complete")
        channel = application_channel(source)
        unreadable = bool(request.input_review and request.input_review.quality_limited
                          and request.input_review.original_text == request.text)
        decision = run("decision", lambda: decide(extraction, content, source, channel, unreadable_image=unreadable),
                       lambda _: "complete")
        explanation = run("explanation", lambda: explain(decision, request.explain_with_ai, capture.get("explanation")),
                          lambda result: "partial" if result.status == "fallback" else "complete")
    finally:
        MODEL_EVENTS.reset(token)
    limitations = list(dict.fromkeys([*extraction.warnings, *content.warnings, *source.limitations]))
    if explanation.status == "fallback":
        limitations.append("The optional model explanation was unavailable. The report uses a deterministic explanation.")
    if request.input_review and request.input_review.quality_limited:
        limitations.append("Image recognition was limited. Compare the reviewed text with the original image.")
    partial = any(stage.state == "partial" for stage in stages.values())
    narration = narration_for(decision, content, source, channel, explanation, partial)
    report = InvestigationReport(decision=decision, extraction=extraction, content=content, source=source,
                               application_channel=channel, explanation=explanation, stages=stages,
                               partial=partial,
                               model_calls=model_calls, limitations=limitations,
                               seconds=round(perf_counter() - started, 3), input_review=request.input_review,
                               corrected_text=request.text if request.input_review else None,
                               investigation_id=str(uuid4()), investigated_at=investigated_at, submitted=request)
    report.verification = verification_summary(report.model_dump())
    report.narration = f'{report.verification["recommendation"]} {narration}'
    if request.input_review and request.input_review.quality_limited:
        report.narration += " Image recognition was limited. Compare the reviewed text with the original image."
    report.narration_token = sign_narration(report.narration)
    report.archive_signature = sign_archive(report)
    return report
