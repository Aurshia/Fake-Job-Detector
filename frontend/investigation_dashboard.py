"""Shared visual summary for current and saved investigation reports."""

from base64 import b64encode
from functools import lru_cache
import logging

import streamlit as st

from backend.report_summary import CHANNEL_LABELS, verification_summary
from frontend.content_risk_view import CATEGORIES
from frontend.design import escape
from frontend.source_view import label


ICONS = {
    "shield": '<path d="M12 22s7-3.5 7-10V5l-7-3-7 3v7c0 6.5 7 10 7 10Z"/>',
    "employer": '<path d="M3 21h18M6 21V4h12v17M9 8h1m4 0h1m-6 4h1m4 0h1m-6 4h1m4 0h1"/>',
    "vacancy": '<rect x="3" y="7" width="18" height="13" rx="2"/><path d="M8 7V4h8v3M3 12h18m-11 0v2h4v-2"/>',
    "channel": '<path d="M13 5h6v6m0-6-8 8m-1-8H5v14h14v-5"/>',
    "recruiter": '<circle cx="12" cy="8" r="3"/><path d="M5 21v-2a7 7 0 0 1 14 0v2"/>',
    "email": '<rect x="3" y="5" width="18" height="14" rx="2"/><path d="m3 7 9 6 9-6"/>',
    "source": '<circle cx="12" cy="12" r="9"/><ellipse cx="12" cy="12" rx="4" ry="9"/><path d="M3 12h18"/>',
    "alert": '<path d="M10.5 4.5a1.7 1.7 0 0 1 3 0l7.3 13a1.7 1.7 0 0 1-1.5 2.5H4.7a1.7 1.7 0 0 1-1.5-2.5Z"/>'
             '<path d="M12 9v4m0 3v.1"/>',
    "check": '<path d="m5 12 4 4 10-10"/>',
    "clock": '<circle cx="12" cy="12" r="9"/><path d="M12 7v5l3 2"/>',
    "search": '<circle cx="10.8" cy="10.8" r="6.3"/><path d="m16 16 4.4 4.4"/>',
}

_LOGGER = logging.getLogger(__name__)
# A missing icon must never turn a completed investigation into a rendering error.
# This fallback is deliberately a neutral alert glyph; callers still get a warning
# in the application log so an unexpected schema/UI mapping is not silently lost.
_FALLBACK_ICON = ICONS["alert"]

TONES = {"verified": "green", "fraudulent": "red", "suspicious": "orange", "unverified": "amber"}
RISK_TONES = {"High risk": "red", "Moderate risk": "orange",
              "Low observed risk": "grey", "Insufficient information": "amber"}
SEVERITY_TONES = {"high": "red", "moderate": "orange", "low": "amber"}
SHIELD_INK = {"green": "#1B543B", "amber": "#6F4808", "orange": "#8C3A18", "red": "#872D31"}


@lru_cache(maxsize=32)
def svg_image(view_box, contents, css=""):
    # Streamlit sanitizes inline SVG. Image URLs use the same format as the existing brand assets.
    svg = f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="{view_box}">{contents}</svg>'
    source = b64encode(svg.encode("ascii")).decode("ascii")
    return f'<img class="{css}" src="data:image/svg+xml;base64,{source}" alt="">'


def icon(name, stroke="#173D32"):
    contents = ICONS.get(name)
    if contents is None:
        _LOGGER.warning("Unknown investigation dashboard icon %r; using alert fallback", name)
        contents = _FALLBACK_ICON
    return svg_image("0 0 24 24", f'<g fill="none" stroke="{stroke}" stroke-width="1.65" '
                     f'stroke-linecap="round" stroke-linejoin="round">{contents}</g>')


def coverage_card(trust):
    percent = trust["percent"]
    dash = f' stroke-dasharray="{percent} 100"' if percent < 100 else ""
    circle = '<circle cx="70" cy="70" r="58" fill="none" stroke-width="11"'
    track = svg_image("0 0 140 140", f'{circle} stroke="#DADDD4"/>', "js-coverage-track")
    arc = svg_image("0 0 140 140", f'{circle} stroke="#AE572D" pathLength="100"{dash} '
                    'transform="rotate(-90 70 70)"/>', "js-coverage-arc") if percent else ""
    return (
        '<section class="js-report-card js-coverage" aria-label="Evidence verification coverage">'
        '<h3>Evidence verification</h3>'
        f'<div class="js-coverage-ring" role="img" aria-label="{percent}% evidence verification coverage" '
        f'data-coverage="{percent}">'
        f'{track}{arc}<span aria-hidden="true">{percent}<small>%</small></span></div>'
        f'<strong>{trust["confirmed"]} of {trust["applicable"]} checks confirmed</strong>'
        '<p>Counts confirmed evidence checks. It does not estimate fraud probability.</p></section>'
    )


def status_line(name, glyph, status, tone):
    return (f'<div class="js-verification-row"><dt><span class="js-report-icon">{icon(glyph)}</span>'
            f'{escape(name)}</dt><dd><span class="js-report-status js-tone-{tone}">'
            f'{escape(status)}</span></dd></div>')


def verification_rows(report, trust):
    source = report["source"]
    employer = source["employer_domain"]["status"]
    vacancy = source["vacancy_status"]
    channel = report["application_channel"]
    yield ("Employer identity", "employer", trust["employer"],
           "green" if trust["employer"] == "Known official domain" else
           {"conflicting": "orange", "missing": "grey", "invalid": "grey"}.get(employer, "amber"))
    yield ("Vacancy authenticity", "vacancy", vacancy,
           {"Official vacancy matched": "green", "Conflicting vacancy information": "orange",
            "Verification unavailable": "grey"}.get(vacancy, "amber"))
    yield ("Application channel", "channel", CHANNEL_LABELS.get(channel, label(channel)),
           {"recognized_employer_domain": "green", "recognized_recruitment_partner": "green",
            "published_vacancy_email": "green", "conflicting": "orange", "missing": "grey",
            "user_supplied_verification_url": "amber"}.get(channel, "amber"))
    yield ("Recruiter authenticity", "recruiter", label(report["recruiter_authenticity"]), "amber")
    online = source.get("online") or {}
    if online.get("employer_exists_source_id"):
        yield ("Employer existence", "employer", "Named in an independent public record", "green")
    if online.get("public_vacancy_source_id"):
        yield ("Public evidence", "source", "Matching vacancy found", "amber")
    elif source["page"]:
        yield ("Public source", "source", "Public page retrieved", "grey")
    elif source["selected_url"]:
        status = online.get("status") if online else None
        label_text = {
            "retrieved": "URL checked; no matching vacancy",
            "search_failed": "Search unavailable",
            "no_relevant_results": "No relevant public result",
            "retrieval_failed": "No candidate webpage could be read",
            "validated": "Public evidence validated",
        }.get(status, "No page retrieved")
        yield ("Official source", "source", label_text, "grey")
    if report["extraction"]["job"].get("contact_email"):
        email = source["contact_email"]["status"]
        associated = online.get("email_association_source_id")
        yield ("Advertised email domain", "email", "Association found" if associated else label(email),
               {"matching_official_domain": "green", "recognized_recruitment_partner": "green",
                "unrelated_domain": "orange", "personal_email_provider": "amber"}.get(email, "grey"))


def show_dashboard(report):
    trust = report.get("verification") or verification_summary(report)
    job = report["extraction"]["job"]
    content = report["content"]
    indicators = content["indicators"]
    tone = TONES[trust["level"]]
    metadata = [job["company_name"] or "Employer not identified"]
    metadata.extend(job[key] for key in ("location", "job_id") if job.get(key))
    metrics = (
        ("shield", "Content risk", content["content_risk"], RISK_TONES.get(content["content_risk"], "grey")),
        ("alert", "Fraud indicators", str(len(indicators)), "grey"),
        ("search", "Contextual concerns", str(len(content.get("contextual_concerns", []))), "orange"),
        ("clock", "Processing time", f'{report["seconds"]:.1f} s', "grey"),
    )
    metric_cards = "".join(
        f'<div class="js-report-card js-report-metric js-tone-{color}">'
        f'<dt><span class="js-report-icon">{icon(glyph)}</span>{name}</dt>'
        f'<dd>{escape(value)}</dd></div>' for glyph, name, value, color in metrics
    )
    st.html(
        '<section class="js-report-dashboard" aria-label="Investigation report">'
        '<header class="js-report-heading"><p>Investigation report</p>'
        f'<h2 dir="auto">{escape(job["job_title"] or "Job title not provided")}</h2>'
        '<div class="js-report-meta">' + "".join(f'<span dir="auto">{escape(item)}</span>' for item in metadata) +
        '</div></header>'
        '<div class="js-report-hero">'
        f'<section class="js-report-card js-trust-panel js-tone-{tone}" data-assessment-tone="{tone}">'
        f'<div class="js-trust-icon">{icon("shield", SHIELD_INK[tone])}'
        f'<span>{icon("check" if tone == "green" else "alert", SHIELD_INK[tone])}</span></div>'
        '<p class="js-report-label">Overall assessment</p>'
        f'<h3>{escape(report["decision"]["assessment"])}</h3>'
        f'<p class="js-trust-action">{escape(trust["recommendation"])}</p></section>'
        f'{coverage_card(trust)}</div>'
        f'<dl class="js-report-metrics" aria-label="Key investigation metrics">{metric_cards}</dl>'
        '<section class="js-report-card js-verification-card" aria-label="Verification breakdown">'
        '<h3>Verification breakdown</h3><dl>'
        + "".join(status_line(*item) for item in verification_rows(report, trust)) + '</dl></section></section>'
    )


def show_findings(report):
    items = report["content"]["indicators"]
    concerns = report["content"].get("contextual_concerns", [])
    if items:
        findings = '<ul class="js-report-findings">' + "".join(
            f'<li><span>{escape(CATEGORIES[item["category"]])}</span>'
            f'<span class="js-report-status js-tone-{SEVERITY_TONES[item["severity"]]}">'
            f'{escape(item["severity"].capitalize())}</span></li>'
            for item in items
        ) + '</ul>'
    else:
        findings = '<p>No fraud indicators detected in the advertisement text.</p>'
    if report.get("decision", {}).get("rule") == "statistical_pattern_requires_verification":
        findings += (
            '<div class="js-report-note js-tone-orange"><strong>Statistical screening detected a pattern.</strong> '
            'The local classifier found a historical fraud-associated pattern, but no specific contextual warning '
            'was confirmed. This is a verification lead, not proof of fraud.</div>'
        )
    if concerns:
        findings += '<h4>Contextual concerns requiring verification</h4><ul class="js-report-findings">' + "".join(
            f'<li><span>{escape(CATEGORIES.get(item["category"], item["category"]))}</span>'
            '<span class="js-report-status js-tone-orange">Uncertain</span></li>'
            for item in concerns
        ) + '</ul>'
    steps = "".join(f'<li>{escape(step)}</li>' for step in report["explanation"]["next_steps"])
    st.html(
        '<div class="js-report-followup">'
        '<section class="js-report-card"><h3>Detected fraud indicators</h3>'
        f'{findings}</section><section class="js-report-card"><h3>Recommended next steps</h3>'
        f'<ol class="js-report-steps">{steps}</ol></section></div>'
    )
