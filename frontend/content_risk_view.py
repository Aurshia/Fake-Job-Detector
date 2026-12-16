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
    "reshipping_or_parcel_handling": "Reshipping or parcel-handling pattern",
    "fake_data_entry": "Potentially misleading data-entry opportunity",
    "fake_remote_work": "Potentially misleading remote-work pattern",
    "task_or_commission_scheme": "Task or commission pattern",
    "fake_check_or_overpayment": "Fake-check or overpayment pattern",
    "employer_impersonation": "Possible employer impersonation pattern",
    "unsolicited_recruitment": "Unsolicited recruitment pattern",
    "compensation_workload_mismatch": "Compensation and workload mismatch",
    "suspicious_financial_arrangement": "Suspicious financial arrangement",
    "unknown_employer_transfer_request": "Transfer request involving an unverified employer",
    "other_contextual_concern": "Other contextual concern",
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
    concerns = result.get("contextual_concerns", [])
    if concerns:
        st.subheader("Contextual concerns requiring verification")
        st.caption("These are grounded observations or cautious inferences, not confirmed fraud findings.")
        for item in concerns:
            heading = CATEGORIES.get(item["category"], item["category"])
            metadata = " Â· ".join((item["kind"].capitalize(), CERTAINTY.get(item["certainty"], item["certainty"])))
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
