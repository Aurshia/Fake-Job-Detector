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


def show_extraction(result, *, export=True):
    st.html('<h2 class="js-section-title">Extracted job information</h2>')
    status = result["status"]
    st.caption(f'{result["model"]} · {result["seconds"]:.1f} seconds · {result["chunks"]} text sections')
    if status == "failed":
        st.error("Local extraction failed. Review the error details and try again.")
    elif status == "partial":
        st.warning("The local model did not process every section. Text patterns recovered the fields shown below.")
    else:
        st.caption("Extraction complete")
    for warning in result["warnings"]:
        st.warning(warning)

    records = []
    for field, label in FIELDS.items():
        value = result["job"][field]
        if isinstance(value, list):
            value = "\n".join(value)
        spans = result["evidence"].get(field, [])
        bases = ", ".join(dict.fromkeys(span["basis"].capitalize() for span in spans))
        description = value or "Not found in the advertisement"
        records.append(f'<div class="js-assessment"><dt>{escape(label)}</dt>'
                       f'<dd>{text_block(description)}{f"<small>{escape(bases)}</small>" if bases else ""}</dd></div>')
    st.html(f'<dl class="js-assessments">{"".join(records)}</dl>')

    if result["evidence"]:
        with st.expander("Supporting text"):
            for field, spans in result["evidence"].items():
                st.markdown(f"**{FIELDS[field]}**")
                for span in spans:
                    st.html(text_block(span["quote"]))
    if export:
        st.download_button("Download extraction JSON", json.dumps(result, ensure_ascii=False, indent=2),
                           "jobshield-extraction.json", "application/json", on_click="ignore")

