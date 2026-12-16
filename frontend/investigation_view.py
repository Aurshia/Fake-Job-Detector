import hashlib
import json

import streamlit as st

from backend.investigation import STAGE_LABELS
from backend.report_summary import verification_summary
from frontend import client
from frontend.content_risk_view import show_content_risk
from frontend.design import escape, text_block
from frontend.extraction_view import show_extraction
from frontend.investigation_dashboard import show_dashboard, show_findings
from frontend.media_input import show_audio_segments
from frontend.source_view import label, show_sources


def run_investigation(body):
    status = st.status("Investigating job", expanded=True)
    lines = {stage: status.empty() for stage in STAGE_LABELS}

    def progress(stage, state):
        if stage in lines:
            lines[stage].text(f"{STAGE_LABELS[stage]} · {state.capitalize()}")

    try:
        report = client.streamed_report("/api/investigate", body, progress)
    except client.ApiError as error:
        status.update(label="Investigation interrupted", state="error")
        st.error(str(error))
        return None
    status.update(label="Investigation finished with partial results" if report["partial"] else "Investigation finished",
                  state="complete", expanded=False)
    return report


def listen(report, requested):
    token = report.get("narration_token")
    if not token:
        return
    signature = hashlib.sha256(token.encode("ascii")).hexdigest()
    if st.session_state.get("spoken_signature") != signature:
        st.session_state.pop("spoken_audio", None)
        st.session_state["spoken_signature"] = signature
    if requested:
        with st.spinner("Preparing local speech", show_time=True):
            try:
                st.session_state["spoken_audio"] = client.spoken_report(token)
            except client.ApiError as error:
                st.error(str(error))
    if audio := st.session_state.get("spoken_audio"):
        if st.button("Stop playback"):
            st.session_state.pop("spoken_audio", None)
        else:
            st.audio(audio, format="audio/wav", alt="Spoken investigation report")
            with st.expander("Spoken report transcript"):
                st.html(text_block(report["narration"]))


def save_controls(report, media, identifier, requested):
    retain = st.checkbox("Keep the original media with this case", key=f"retain-{identifier}",
                         help="Optional. By default, only the extracted and corrected text is saved.") if media else False
    if requested:
        files = {"report": ("investigation.json", json.dumps(report, ensure_ascii=False).encode("utf8"), "application/json")}
        if retain:
            files["media"] = ("original", media, "application/octet-stream")
        try:
            stored = client.request("POST", "/api/cases", files=files, data={"retain_media": str(retain).lower()})
        except client.ApiError as error:
            st.error(str(error))
        else:
            st.session_state["saved_investigation"] = {"id": identifier, **stored}
    saved = st.session_state.get("saved_investigation", {})
    if saved.get("id") == identifier:
        case = saved["case"]
        prefix = "Saved to Case Files" if saved["created"] else "Already saved in Case Files"
        st.success(f'{prefix} · JS-{case["id"][:8].upper()} · Revision {case["revision"]}')


def report_actions(report, *, archived, media, saved_case, on_reinvestigate):
    identifier = report.get("investigation_id")
    marker = identifier or "report"
    can_save = bool(identifier and not archived)
    exported = {key: value for key, value in report.items() if key not in {"narration_token", "archive_signature"}}
    if saved_case:
        exported["saved_case"] = saved_case
    with st.container(horizontal=True, vertical_alignment="center", gap="small", key="report-toolbar"):
        play = bool(report.get("narration_token")) and st.button(
            "Listen to Report", icon=":material/volume_up:", key=f"listen-{marker}")
        save = can_save and st.button("Save Case", type="primary", key=f"save-{marker}", icon=":material/save:")
        st.download_button("Export Report", json.dumps(exported, ensure_ascii=False, indent=2),
                           "jobshield-investigation.json", "application/json", icon=":material/download:",
                           help="Download investigation JSON.", on_click="ignore", key=f"json-{marker}")
        rerun = on_reinvestigate is not None and st.button(
            "Reinvestigate", icon=":material/refresh:", key=f"reinvestigate-{marker}",
            help="Run a new investigation and add it to the saved case as a revision.")
    if can_save:
        save_controls(report, media, identifier, save)
    listen(report, play)
    if on_reinvestigate is not None:
        with st.expander("Reinvestigation options"):
            retrieve = st.checkbox("Online investigation", value=False, key=f"retrieve-revision-{marker}",
                                   help="Allow searching public job details or checking a previously selected public URL.")
            st.caption("Reinvestigation uses the saved text and adds a new revision.")
        if rerun:
            on_reinvestigate(retrieve)


def show_investigation(report, *, archived=False, media=None, saved_case=None, on_reinvestigate=None):
    show_dashboard(report)
    if report["partial"]:
        st.warning("Some checks could not finish. Review the available evidence and limitations below.")
    show_findings(report)
    report_actions(report, archived=archived, media=media, saved_case=saved_case, on_reinvestigate=on_reinvestigate)
    decision, explanation = report["decision"], report["explanation"]
    trust = report.get("verification") or verification_summary(report)
    with st.expander("What evidence is missing?", icon=":material/fact_check:"):
        for check in trust["checks"]:
            state = "Confirmed" if check["confirmed"] else "Not confirmed"
            st.html(text_block(f'{check["name"]} · {state}. {check["details"]}'))
    if review := report.get("input_review"):
        mode = "Image OCR" if review["kind"] == "image" else "Audio transcription"
        edited = "reviewed text edited" if review["original_text"] != report["corrected_text"] else "original text used"
        with st.expander("Input text and corrections", icon=":material/text_snippet:"):
            st.caption(f'{mode} · {review["seconds"]:.2f} seconds · {edited}')
            st.caption("Original extracted text")
            st.html(text_block(review["original_text"]))
            st.caption("Text investigated")
            st.html(text_block(report["corrected_text"]))
            if review.get("segments"):
                st.caption("Timestamps for the original transcript")
                show_audio_segments(review["segments"])
    with st.expander("Investigator explanation and decision evidence", icon=":material/description:"):
        st.html(text_block(explanation["text"]))
        st.caption(f'Applied rule · {label(decision["rule"])}')
        for finding in decision["findings"]:
            st.html(text_block(finding["summary"]))
        for stage, details in report["stages"].items():
            st.text(f'{label(stage)} · {label(details["state"])} · {details["seconds"]:.1f} seconds')
        for limitation in report["limitations"]:
            st.caption(limitation)
    with st.expander("Extracted job details", icon=":material/work:"):
        show_extraction(report["extraction"], export=False)
    with st.expander("Fraud indicator evidence", icon=":material/report:"):
        show_content_risk(report["content"], standalone=False)
    with st.expander("Official source evidence", icon=":material/travel_explore:"):
        show_sources(report["source"], export=False)
    if discovery := report.get("discovery"):
        with st.expander("Employer discovery evidence", expanded=True, icon=":material/language:"):
            st.caption(discovery["limitation"])
            for source in discovery["sources"]:
                st.link_button(source["title"] or source["url"], source["url"], help=source["kind"])
                st.html(text_block(source["excerpt"]))
