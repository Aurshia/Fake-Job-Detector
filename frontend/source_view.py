import json

import streamlit as st

from frontend.design import escape, safe_url, text_block
from frontend.extraction_view import FIELDS

SOURCE_FIELD_LABELS = {**FIELDS, "contact_information": "Contact information"}

RELATIONS = {"match": "Match", "equivalent": "Equivalent wording", "partial": "Partial match",
             "conflict": "Conflict", "different_or_partial": "Inconclusive",
             "missing": "Missing comparison evidence"}

SEARCH_STATUS = {
    "not_performed": "Search not performed", "search_failed": "An online search was attempted but unavailable",
    "no_relevant_results": "Search returned no relevant results", "retrieval_failed": "No candidate webpage could be read",
    "retrieved": "Public pages were read. No corroborating evidence was established.",
    "validated": "Public evidence was found and validated",
}


def label(value):
    return value.replace("_", " ").capitalize()


def row(title, value):
    return f'<div class="js-assessment"><dt>{escape(title)}</dt><dd>{text_block(value)}</dd></div>'


def domain_details(title, check):
    check = check or {}
    value = check.get("value")
    if value:
        st.html(f'<h4>{escape(title)}</h4>{text_block(value)}')
        if check.get("hostname") and check["hostname"] != value:
            st.html(text_block(check["hostname"]))
        st.caption(f'{label(check.get("status", "unavailable"))}. '
                   f'{check.get("reason", "No value was provided.")}')


def show_sources(result, *, export=True):
    st.html('<h2 class="js-section-title">Source verification</h2>')
    selected = result.get("selected_url")
    online = result.get("online")
    if online:
        online = {"employer_source_id": None, "employer_domain": None,
                  "email_association_source_id": None, "queries": [], "sources": [],
                  "status": "not_performed", **online}
    verified_domain = online and online.get("employer_source_id") and online.get("employer_domain")
    associated_email = online and online.get("email_association_source_id")
    structured = next((item for item in (online.get("sources", []) if online else [])
                       if item.get("platform")), None)
    employer_domain = result.get("employer_domain") or {}
    contact_email = result.get("contact_email") or {}
    summary = [
        ("Claimed employer", result.get("claimed_employer") or "Unavailable"),
        ("Employer existence", "Named in an independent public record" if online and
         online.get("employer_exists_source_id") else "Not independently established"),
        ("Employer domain status", f"Independently attributed · {verified_domain}" if verified_domain else
         label(employer_domain.get("status", "unavailable"))),
        ("Selected URL status", label(selected.get("status", "unavailable")) if selected else "Missing"),
        ("Contact email domain status", "Public domain association · Mailbox unverified" if associated_email else
         label(contact_email.get("status", "unavailable"))),
        ("Vacancy status", result.get("vacancy_status", "Unavailable")),
    ]
    if structured:
        summary.extend([
            ("Recruitment platform", f'{label(structured["platform"])} · board {structured.get("board_id") or "unavailable"}'),
            ("Board provenance", label(structured.get("provenance") or "unconfirmed_recruitment_board")),
        ])
    st.html('<dl class="js-assessments js-sources">'
            + "".join(row(title, value) for title, value in summary) + "</dl>")
    for limitation in result.get("limitations", []):
        st.caption(limitation)
    if online:
        st.write(SEARCH_STATUS.get(online.get("status"), "Online evidence status unavailable"))
        with st.expander("Search activity"):
            if not online.get("queries", []):
                st.caption("Search not performed. This investigation used the selected URL." if selected else
                           "No suitable public search terms were available.")
            for attempt in online.get("queries", []):
                attempt = {"query": "", "status": "unavailable", "error": None,
                           "provider": None, "results": [], **attempt}
                st.html(text_block(attempt["query"]))
                st.caption(" · ".join(filter(None, (attempt.get("provider"), label(attempt["status"]), attempt["error"]))))
                for url in attempt.get("results", []):
                    st.html(text_block(url))
        with st.expander("Public evidence sources"):
            scope = "standalone" if export else "report"
            for item in online.get("sources", []):
                item = {"id": "source", "title": "", "url": "", "final_url": None,
                        "status": "unavailable", "error": None, "findings": {}, "excerpt": "", **item}
                if item.get("platform"):
                    st.caption(" / ".join(filter(None, (label(item["platform"]),
                                                       f'board {item["board_id"]}' if item.get("board_id") else None,
                                                       f'vacancy {item["vacancy_id"]}' if item.get("vacancy_id") else None,
                                                       label(item.get("provenance") or "unconfirmed_recruitment_board")))))
                st.html(text_block(item.get("title") or item.get("url", "Public source")))
                st.caption(" · ".join(filter(None, (item["id"], label(item["status"]), item["error"],
                                                   item.get("retrieved_at")))))
                if url := safe_url(item.get("final_url") or item.get("url")):
                    st.link_button("Open public source", url, key=f'public-source-{scope}-{item.get("id", "source")}')
                for finding, excerpt in (item.get("findings") or {}).items():
                    st.html(text_block(f"{finding} · {excerpt}"))
                if item.get("excerpt"):
                    st.html(text_block(item["excerpt"]))
    elif not selected:
        st.caption("Search not performed")
    with st.expander("Domain checks"):
        domain_details("Employer domain", result.get("employer_domain"))
        domain_details("Contact email", result.get("contact_email"))
        if selected:
            domain_details("Selected job URL", selected)
        for check in result.get("application_urls", []):
            domain_details("Advertised application URL", check)
        if record := result.get("registry_record"):
            record = {"name": "Employer", "verified_on": "unknown date", "sources": [], **record}
            st.caption(f'{record["name"]} · registry checked {record["verified_on"]}')
            for source in record.get("sources", []):
                st.html(text_block(source))
    if page := result.get("page"):
        page = {"final_url": "", "format": "unavailable", "retrieved_at": "unknown time",
                "redirects": [], "description": "", **page}
        with st.expander("Retrieved evidence"):
            st.html(text_block(page.get("final_url", "Unavailable source URL")))
            if result.get("vacancy_status") in {"Official vacancy matched", "Conflicting vacancy information"}:
                st.link_button("Open official vacancy source", page.get("final_url", ""))
            st.caption(f'{label(page["format"])} · {page["retrieved_at"]}')
            if page.get("redirects"):
                st.caption("Redirects")
                for redirect in page.get("redirects", []):
                    st.html(text_block(redirect))
            st.html('<dl class="js-assessments">' + "".join(
                row(SOURCE_FIELD_LABELS.get(name, "Location"), ", ".join(page[name]) if name == "locations" else page[name])
                for name in ("job_title", "company_name", "job_id", "locations") if page.get(name)
            ) + "</dl>")
            if page.get("description"):
                st.html(text_block(page.get("description", "")))
    comparisons = result.get("comparisons", [])
    with st.expander("Evidence comparison", expanded=any(c.get("relation") == "conflict" for c in comparisons)):
        if not comparisons:
            st.caption("No comparable vacancy evidence was retrieved.")
        for item in comparisons:
            item = {"relation": "missing", "field": "", "method": "unknown",
                    "ad_evidence": "Unavailable", "source_evidence": "Unavailable", **item}
            if item.get("relation") == "missing":
                continue
            title = SOURCE_FIELD_LABELS.get(item.get("field"), "Application instructions")
            st.html(f'<h4>{escape(title)}</h4>')
            st.caption(f'{RELATIONS[item["relation"]]} · {label(item["method"])}')
            st.caption("Advertisement")
            st.html(text_block(item.get("ad_evidence", "Unavailable")))
            st.caption("Source")
            st.html(text_block(item.get("source_evidence", "Unavailable")))
    if export:
        st.download_button("Download source verification JSON", json.dumps(result, ensure_ascii=False, indent=2),
                           "jobshield-source-verification.json", "application/json", on_click="ignore")
