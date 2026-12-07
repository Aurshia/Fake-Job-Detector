import json

import streamlit as st

from frontend.design import escape, text_block

CATEGORIES = {
    "advance_fee": "Advance payment or recruitment fee",
    "financial_data_request": "Sensitive financial information request",
    "guaranteed_hiring": "Guaranteed hiring without selection",
    "unrealistic_compensation": "Unrealistic compensation promise",
    "urgency_pressure": "Pressure to act",
    "suspicious_application": "Suspicious application procedure",
    "contradictory_information": "Conflicting job information",
    "misleading_employer_claim": "Potentially misleading employer claim",
    "suspicious_communication": "Restricted communication",
    "recruiter_purchase": "Required purchase from the recruiter",
    "money_transfer": "Personal account used to move money for others",
    "check_repayment": "Excess check repayment request",
    "parcel_forwarding": "Personal-address parcel forwarding",
    "early_identity_request": "Premature identity document request",
    "device_access": "Sensitive personal-device access",
}
METHODS = {"python_rule": "Python rule", "llm": "Local model", "both": "Python rule and local model"}
CERTAINTY = {"confirmed_in_text": "Confirmed in the text", "uncertain": "Uncertain"}


def show_content_risk(result, *, standalone=True):
    st.html('<h2 class="js-section-title">Content risk assessment</h2>')
    vacancy = ('<div class="js-assessment"><dt>Vacancy authenticity</dt>'
               f'<dd>{escape(result["vacancy_authenticity"].capitalize())}</dd></div>') if standalone else ""
    st.html('<dl class="js-assessments js-content-risk">'
            f'<div class="js-assessment"><dt>Content risk</dt><dd>{escape(result["content_risk"])}</dd></div>'
            f'{vacancy}</dl>')
    if screening := result.get("fraud_screening"):
        st.subheader("Fraud screening")
        st.write(screening)
    if signal := result.get("fraud_classifier"):
        if signal.get("status") in {"complete", "partial"}:
            if signal.get("review_recommended"):
                st.warning("Experimental local classifier suggests further review. It does not establish fraud.")
            st.caption(f'Experimental wording score: {signal["score"]:.3f} · review threshold {signal["threshold"]:.2f} · {signal["windows"]} text windows · {signal["seconds"]:.2f}s. This is not a probability of fraud.')
            if signal["status"] == "partial":
                st.caption("Classifier coverage was partial; some text was not assessed by this component.")
        else:
            st.caption("Experimental classifier: " + signal["status"].replace("_", " ") + ". Existing fraud checks remain active.")
    st.caption(result["reasoning"])
    if result["analysis_status"] != "complete":
        st.warning("Some contextual checks could not run. The findings reflect the analysis that completed.")
    for warning in result["warnings"]:
        st.caption(warning)
    for item in result["indicators"]:
        heading = CATEGORIES[item["category"]]
        metadata = " · ".join((item["severity"].capitalize(), CERTAINTY[item["certainty"]], METHODS[item["method"]]))
        with st.container(border=True):
            st.html(f'<h3 class="js-section-title">{escape(heading)}</h3>')
            st.caption(metadata)
            st.write(item["explanation"])
            st.caption("Supporting text")
            for evidence in item["evidence"]:
                st.html(text_block(evidence["excerpt"]))
    if standalone:
        st.download_button("Download content risk JSON", json.dumps(result, ensure_ascii=False, indent=2),
                           "jobshield-content-risk.json", "application/json", on_click="ignore")
