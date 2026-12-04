import streamlit as st

from frontend.design import case_number, escape, image, note, safe_url, stamp, text_block, timestamp
from frontend.reporting import URDU, URDU_RULES, json_export, printable


def mode_description(report):
    if report["mode"] == "offline":
        return "Offline analysis · Public verification was skipped."
    if not report["online_completed"]:
        return "Online investigation · No usable public evidence was retrieved."
    return "Online investigation · Public evidence was retrieved."


def summary(report, rtl):
    strings = URDU if rtl else {}
    facts = (
        ("ادارے کی شناخت" if rtl else "Employer identity",
         "employer_identity" if report.get("decision_reasons") else "company_legitimacy"),
        ("آسامی کی حیثیت" if rtl else "Vacancy authenticity", "vacancy_authenticity"),
        ("بھرتی کرنے والے کی حیثیت" if rtl else "Recruiter authenticity", "recruiter_authenticity"),
    )
    if report.get("decision_reasons"):
        facts += (
            ("ادارے کا وجود" if rtl else "Employer existence", "employer_existence"),
            ("ویب سائٹ کی حیثیت" if rtl else "Website authenticity", "website_authenticity"),
        )
    coverage = report["evidence_quality"]
    risk_label = "دھوکے کا خطرہ" if rtl else "Fraud risk index"
    evidence_label = "شواہد کا معیار" if rtl else "Evidence coverage"
    classification = report["classification"]
    rows = "".join(f'<div class="js-assessment"><dt>{label}</dt>'
                   f'<dd>{escape(strings.get(report[key], report[key]))}</dd></div>' for label, key in facts)
    direction = ' dir="rtl" lang="ur"' if rtl else ""
    st.html(f'<div class="js-hero-facts"{direction}>{stamp(classification, strings.get(classification))}'
            f'<div class="js-fact-grid"><div><small>{risk_label}</small><strong>{report["fraud_risk_score"]}/100</strong></div>'
            f'<div><small>{evidence_label}</small><strong>{escape(strings.get(coverage, coverage.title()))}</strong></div></div></div>'
            f'<dl class="js-assessments"{direction}>{rows}</dl>')
    st.html(note("The risk index reflects weighted indicators. Vacancy authenticity comes from evidence."))


def trail(sources):
    if not sources:
        st.html(note("There are no public sources in this case."))
        return
    messages = {
        "supports": "This source supports at least one part of the investigation.",
        "contradicts": "This source conflicts with information in the advertisement.",
        "inconclusive": "This source did not establish or contradict the claim.",
    }
    with st.container(key="evidence-trail", gap="small"):
        for source in sources:
            link = safe_url(source["final_url"] or source["url"])
            title = source["title"] or source["domain"] or "Public source"
            finding = source["direction"].capitalize() if source["success"] else "Retrieval unsuccessful"
            explanation = messages[source["direction"]] if source["success"] else "No usable content could be retrieved."
            url_line = f'<p><a href="{escape(link)}" rel="noopener noreferrer" target="_blank">{escape(link)}</a></p>' if link else ""
            st.html(f'<article class="js-evidence"><p class="js-meta">{escape(source["id"])} · {finding} · '
                    f'{escape(timestamp(source["retrieved_at"]))}</p><h3 dir="auto">{escape(title)}</h3>'
                    f'<p>{explanation}</p>{url_line}</article>')
            with st.expander(f'Technical evidence · {source["id"]}'):
                st.text(f'{source["category"]} · {source["trust"].title()} source trust · {source["provenance"]}')
                if source.get("retrieval_status"):
                    st.text(source["retrieval_status"])
                if source.get("publication_date"):
                    st.text(f'Published {source["publication_date"]}')
                if source.get("linked_from"):
                    st.text(f'Linked from {source["linked_from"]}')
                for key, label in (("relevance", "Description similarity"), ("title_similarity", "Title similarity")):
                    if source[key] is not None:
                        st.text(f'{label} {source[key]:.3f}')
                if source["excerpt"]:
                    st.html(text_block(source["excerpt"]))


def view(report):
    rtl = report["language"] == "ur"
    job = report["job"]
    number = case_number(report["id"])
    title = job["title"] or ("آسامی کا عنوان دستیاب نہیں" if rtl else "Untitled vacancy")
    company = job["company"] or ("ادارہ نامعلوم" if rtl else "Employer unknown")
    language = ' lang="ur"' if rtl else ""
    left, right = st.columns([1.4, 1], gap="large")
    with left:
        st.html(f'<div class="js-page-title"><p class="js-kicker">{escape(number)} · {escape(timestamp(report["created_at"]))}</p>'
                f'<h1 dir="auto"{language}>{escape(title)}</h1><p dir="auto"{language}>{escape(company)}</p></div>')
        st.html(note(mode_description(report)))
        for warning in report["warnings"]:
            st.warning(warning)
    with right:
        summary(report, rtl)
    findings, evidence, advertisement = st.tabs(["Findings", "Evidence trail", "Advertisement"])
    with findings:
        for reason in report.get("decision_reasons", []):
            st.html(text_block(reason, rtl=rtl))
        if report["indicators"]:
            st.subheader("Suspicious indicators")
            for item in report["indicators"]:
                name = URDU_RULES.get(item["id"], item["name"]) if rtl else item["name"]
                st.html(f'<div class="js-finding" dir="auto"><strong>{escape(name)}</strong> '
                        f'<span class="js-mono">+{item["weight"]}</span><p dir="auto">{escape(item["evidence"])}</p></div>')
        else:
            st.caption("No configured fraud indicators were triggered.")
        st.subheader("Investigator’s conclusion")
        explanation = report["ai_explanation"]
        if explanation:
            st.html(text_block(explanation["summary"], rtl=rtl))
            if explanation["evidence_ids"]:
                st.caption(f'Evidence cited · {", ".join(explanation["evidence_ids"])}')
        else:
            st.caption("A local AI conclusion was unavailable for this case.")
        if report["missing_evidence"]:
            st.subheader("Still unknown")
            for item in report["missing_evidence"]:
                st.html(text_block(item, rtl=rtl))
        st.subheader("Recommended next steps")
        for item in report["manual_steps"]:
            st.html(text_block(item, rtl=rtl))
    with evidence:
        trail(report["evidence"])
        if report.get("employer_candidates"):
            with st.expander("Employer leads reported by webpages"):
                for item in report["employer_candidates"]:
                    st.text(f'{item["name"]} · {item["basis"]} · {item["source_id"]}')
    with advertisement:
        st.caption(f'Detected input language · {report["detected_language"]}')
        st.subheader("Original advertisement")
        st.html(text_block(report["original_text"]))
        if report["analyzed_text"] != report["original_text"]:
            st.subheader("Edited advertisement used for analysis")
            st.html(text_block(report["analyzed_text"]))
        fields = {key: value for key, value in job.items() if value}
        if fields:
            with st.expander("Extracted job details"):
                st.json(fields, expanded=False)
    if report.get("diagnostics"):
        with st.expander("Developer diagnostics"):
            st.json(report["diagnostics"], expanded=False)
    with st.container(horizontal=True, gap="small"):
        st.download_button("Download case dossier", printable(report), f"{number}.html", "text/html",
                           icon=":material/download:", on_click="ignore")
        st.download_button("Download JSON", json_export(report), f"{number}.json", "application/json",
                           on_click="ignore")


def empty_archive(description):
    st.html(f'<div class="js-empty">{image("archive")}<div><strong>No saved cases yet</strong>'
            f'<p>{escape(description)}</p></div></div>')
