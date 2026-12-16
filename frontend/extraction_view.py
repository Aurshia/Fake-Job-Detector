import json

import streamlit as st

from frontend.design import escape, text_block

FIELDS = {
    "company_name": "Company name",
    "job_title": "Job title",
    "job_id": "Job ID",
    "location": "Location",
    "salary": "Salary",
    "currency": "Currency",
    "employment_type": "Employment type",
    "responsibilities": "Job responsibilities",
    "qualifications": "Qualifications",
    "contact_email": "Contact email",
    "contact_phone": "Contact phone",
    "application_urls": "Application URLs",
    "claimed_employer_domain": "Claimed employer domain",
}


def extraction_rows(result):
    """Return display-safe rows for current and older extraction payloads."""
    job = result.get("job") or {}
    evidence = result.get("evidence") or {}
    for field, label in FIELDS.items():
        missing = field not in job
        value = job.get(field)
        if isinstance(value, list):
            value = "\n".join(value)
        spans = evidence.get(field, []) or []
        bases = ", ".join(dict.fromkeys(span.get("basis", "").capitalize()
                                         for span in spans if span.get("basis")))
        description = "Unavailable in this saved report" if missing else (value or "Not provided in the advertisement")
        yield field, label, description, bases, spans


def show_extraction(result, *, export=True):
    result = {
        "status": "partial", "model": "Local model", "seconds": 0, "chunks": 0,
        "warnings": [], "job": {}, "evidence": {}, **(result or {})
    }
    st.html('<h2 class="js-section-title">Extracted job information</h2>')
    status = result.get("status", "partial")
    st.caption(f'{result["model"]} · {result["seconds"]:.1f} seconds · {result["chunks"]} text sections')
    if status == "failed":
        st.error("Local extraction failed. Review the error details and try again.")
    elif status == "partial":
        st.warning("The local model did not process every section. Text patterns recovered the fields shown below.")
    else:
        st.caption("Extraction complete")
    for warning in result.get("warnings", []):
        st.warning(warning)

    records = []
    for _field, label, description, bases, _spans in extraction_rows(result):
        records.append(f'<div class="js-assessment"><dt>{escape(label)}</dt>'
                       f'<dd>{text_block(description)}{f"<small>{escape(bases)}</small>" if bases else ""}</dd></div>')
    st.html(f'<dl class="js-assessments">{"".join(records)}</dl>')

    if result.get("evidence"):
        with st.expander("Supporting text"):
            for field, spans in result["evidence"].items():
                heading = FIELDS.get(field, field.replace("_", " ").capitalize())
                st.markdown(f"**{heading}**")
                for span in spans:
                    if span.get("quote"):
                        st.html(text_block(span["quote"]))
    if export:
        st.download_button("Download extraction JSON", json.dumps(result, ensure_ascii=False, indent=2),
                           "jobshield-extraction.json", "application/json", on_click="ignore")

