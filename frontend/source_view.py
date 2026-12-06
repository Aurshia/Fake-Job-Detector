import json

import streamlit as st

from frontend.design import escape, text_block
from frontend.extraction_view import FIELDS

RELATIONS = {"match": "Match", "conflict": "Conflict", "different_or_partial": "Different or incomplete",
             "missing": "Missing comparison evidence"}


def label(value):
    return value.replace("_", " ").capitalize()


def row(title, value):
    return f'<div class="js-assessment"><dt>{escape(title)}</dt><dd>{text_block(value)}</dd></div>'


def domain_details(title, check):
    if check["value"]:
        st.html(f'<h4>{escape(title)}</h4>{text_block(check["value"])}')
        if check["hostname"] and check["hostname"] != check["value"]:
            st.html(text_block(check["hostname"]))
        st.caption(f'{label(check["status"])}. {check["reason"]}')


def show_sources(result, *, export=True):
    st.html('<h2 class="js-section-title">Official source verification</h2>')
    selected = result["selected_url"]
    summary = [
        ("Claimed employer", result["claimed_employer"] or "Unavailable"),
        ("Employer domain status", label(result["employer_domain"]["status"])),
        ("Selected URL status", label(selected["status"]) if selected else "Missing"),
        ("Contact email domain status", label(result["contact_email"]["status"])),
        ("Vacancy status", result["vacancy_status"]),
    ]
    st.html('<dl class="js-assessments js-sources">'
            + "".join(row(title, value) for title, value in summary) + "</dl>")
    if result.get("discovery_enabled"):
        with st.expander("Public source discovery"):
            st.caption(f'Search queries: {result.get("discovery_queries", 0)}')
            for attempt in result.get("discovery_attempts", []):
                st.text(f'{attempt.get("host") or "Search"} · {label(attempt["outcome"])}')
    for limitation in result["limitations"]:
        st.caption(limitation)
    with st.expander("Domain checks"):
        domain_details("Employer domain", result["employer_domain"])
        domain_details("Contact email", result["contact_email"])
        if selected:
            domain_details("Selected job URL", selected)
        for check in result["application_urls"]:
            domain_details("Advertised application URL", check)
        if record := result["registry_record"]:
            st.caption(f'{record["name"]} · registry checked {record["verified_on"]}')
            for source in record["sources"]:
                st.html(text_block(source))
    if page := result["page"]:
        with st.expander("Retrieved evidence"):
            st.html(text_block(page["final_url"]))
            if result["vacancy_status"] in {"Official vacancy matched", "Conflicting vacancy information"}:
                st.link_button("Open official vacancy source", page["final_url"])
            st.caption(f'{label(page["format"])} · {page["retrieved_at"]}')
            if page["redirects"]:
                st.caption("Redirects")
                for redirect in page["redirects"]:
                    st.html(text_block(redirect))
            st.html('<dl class="js-assessments">' + "".join(
                row(FIELDS.get(name, "Location"), ", ".join(page[name]) if name == "locations" else page[name])
                for name in ("job_title", "company_name", "job_id", "locations") if page[name]
            ) + "</dl>")
            if page["description"]:
                st.html(text_block(page["description"]))
    with st.expander("Evidence comparison", expanded=any(c["relation"] == "conflict" for c in result["comparisons"])):
        if not result["comparisons"]:
            st.caption("No comparable vacancy evidence was retrieved.")
        for item in result["comparisons"]:
            if item["relation"] == "missing":
                continue
            title = FIELDS.get(item["field"], "Application instructions")
            st.html(f'<h4>{escape(title)}</h4>')
            st.caption(f'{RELATIONS[item["relation"]]} · {label(item["method"])}')
            st.caption("Advertisement")
            st.html(text_block(item["ad_evidence"]))
            st.caption("Source")
            st.html(text_block(item["source_evidence"]))
    if export:
        st.download_button("Download source verification JSON", json.dumps(result, ensure_ascii=False, indent=2),
                           "jobshield-source-verification.json", "application/json", on_click="ignore")
