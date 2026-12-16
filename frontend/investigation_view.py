import hashlib
import json

import streamlit as st

from backend.investigation import STAGE_LABELS
from frontend import client
from frontend.content_risk_view import show_content_risk
from frontend.design import escape, text_block
from frontend.extraction_view import show_extraction
from frontend.media_input import show_audio_segments
from frontend.source_view import label, row, show_sources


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


def listen(report):
    token = report.get("narration_token")
    if not token:
        return
    signature = hashlib.sha256(token.encode("ascii")).hexdigest()
    if st.session_state.get("spoken_signature") != signature:
        st.session_state.pop("spoken_audio", None)
        st.session_state["spoken_signature"] = signature
    if st.button("Listen to Report", icon=":material/volume_up:"):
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


def show_investigation(report):
    from frontend.simple_result import show_summary
    show_summary(report)
    if st.toggle("Show full investigation and evidence", value=False):
        _show_full_investigation(report)


def _show_full_investigation(report):
    decision, explanation = report["decision"], report["explanation"]
    st.html('<h2 class="js-section-title">Investigation result</h2>')
    summary = [
        ("Overall assessment", decision["assessment"]),
        ("Content risk", report["content"]["content_risk"]),
        ("Vacancy status", report["source"]["vacancy_status"]),
        ("Application channel", label(report["application_channel"])),
        ("Recruiter authenticity", label(report["recruiter_authenticity"])),
    ]
    st.html('<dl class="js-assessments js-investigation">' + "".join(row(*item) for item in summary) + "</dl>")
    st.caption(f'Investigation completed in {report["seconds"]:.1f} seconds')
    if review := report.get("input_review"):
        source = report["source"]
        if not review.get("source_confirmed") and not review.get("public_search_confirmed"):
            st.info("LOCAL ONLY: No public source search or URL retrieval was authorized. Choose Investigate online to search public sources.")
        elif review.get("public_search_confirmed"):
            st.caption(f'Public search: {source.get("discovery_queries", 0)} queries. Selected source: {"yes" if source.get("selected_url") else "none"}.')
            if not source.get("discovery_queries"):
                st.warning("No search queries were executed. Review the employer name and check the job title for OCR errors or private contact details. A URL is optional.")
            elif not report["extraction"]["job"].get("job_title"):
                st.warning("Search ran using available employer/category terms, but no specific role title was extracted. Review the advertisement title; a URL is optional.")
        else:
            st.caption("Specific public URL check; independent search was not requested.")
    listen(report)
    if report["partial"]:
        st.warning("Some checks could not finish. Review the available evidence and limitations below.")
    if review := report.get("input_review"):
        mode = "Image OCR" if review["kind"] == "image" else "Audio transcription"
        edited = "reviewed text edited" if review["original_text"] != report["corrected_text"] else "original text used"
        st.caption(f'{mode} · {review["seconds"]:.2f} seconds · {edited}')
        with st.expander("Input text and corrections"):
            st.caption("Original extracted text")
            st.html(text_block(review["original_text"]))
            st.caption("Text investigated")
            st.html(text_block(report["corrected_text"]))
            if review.get("segments"):
                st.caption("Timestamps for the original transcript")
                show_audio_segments(review["segments"])
    st.html('<h3 class="js-section-title">Investigator explanation</h3>' + text_block(explanation["text"]))
    st.html('<h3 class="js-section-title">Recommended next steps</h3>')
    for step in explanation["next_steps"]:
        st.markdown(f"- {step}")
    with st.expander("Decision evidence and processing"):
        st.caption(f'Applied rule · {label(decision["rule"])}')
        for finding in decision["findings"]:
            st.html(text_block(finding["summary"]))
        for stage, details in report["stages"].items():
            st.text(f'{label(stage)} · {label(details["state"])} · {details["seconds"]:.1f} seconds')
        for limitation in report["limitations"]:
            st.caption(limitation)
    with st.expander("Extracted job details"):
        show_extraction(report["extraction"], export=False)
    show_content_risk(report["content"], standalone=False)
    show_sources(report["source"], export=False)
    exported = {key: value for key, value in report.items() if key != "narration_token"}
    st.download_button("Download investigation JSON", json.dumps(exported, ensure_ascii=False, indent=2),
                       "jobshield-investigation.json", "application/json", on_click="ignore")
