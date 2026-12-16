import hashlib

import streamlit as st

from frontend import client
from frontend.design import text_block


def media_review(kind, upload, action, *, authorized=True, crop=None):
    data = upload.getvalue() if upload is not None else None
    signature = (kind, hashlib.sha256(data).hexdigest()) if data else None
    if st.session_state.get("media_signature") != signature:
        st.session_state["media_signature"] = signature
        for key in ("media_preview", "media_corrected", "media_source", "media_qr", "investigation_result", "media_original"):
            st.session_state.pop(key, None)
    retry = kind == "image" and st.session_state.get("media_preview") is not None
    label = "Retry image recognition" if retry else action
    if st.button(label, disabled=not data or not authorized, key=f"preview-{kind}"):
        for key in ("media_preview", "media_corrected", "media_source", "media_qr", "investigation_result", "media_original"):
            st.session_state.pop(key, None)
        with st.spinner(f"{action} locally", show_time=True):
            try:
                form = {"authorized": "true"} if kind == "audio" else {"retry": str(retry).lower()}
                if crop:
                    form["crop"] = ",".join(map(str, crop))
                result = client.request("POST", f"/api/media/{kind}",
                                        files={"file": (upload.name, data, upload.type)}, data=form)
            except client.ApiError as error:
                st.error(str(error))
            else:
                st.session_state["media_preview"] = result
                st.session_state["media_corrected"] = result["text"]
                st.session_state["media_original"] = data
    return st.session_state.get("media_preview")


def image_review():
    source = st.radio("Image source", ["Upload", "Camera snapshot"], horizontal=True, key="image_source")
    upload = (st.file_uploader("Job advertisement image", type=["png", "jpg", "jpeg"], key="job_image")
              if source == "Upload" else st.camera_input("Take a snapshot of the advertisement", key="camera_image"))
    crop = None
    if upload is not None:
        with st.expander("Crop the advertisement"):
            st.caption("Select the area as a percentage of the original image.")
            if st.checkbox("Use a manual crop"):
                left, right = st.slider("Horizontal image range", 0, 100, (0, 100))
                top, bottom = st.slider("Vertical image range", 0, 100, (0, 100))
                crop = (left, top, right, bottom)
    return media_review("image", upload, "Read image", crop=crop)


def audio_review():
    st.caption("JobShield analyzes spoken words. It does not verify the speaker or the voice.")
    source = st.radio("Audio source", ["Upload", "Microphone"], horizontal=True, key="audio_source")
    upload = (st.file_uploader("Recruiter audio message", type=["wav", "mp3", "ogg", "opus", "flac", "m4a"],
                               key="job_audio")
              if source == "Upload" else st.audio_input("Record a short recruiter message", key="record_audio"))
    authorized = st.checkbox("I’m authorized to submit this recording.", key="audio_permission")
    return media_review("audio", upload, "Transcribe audio", authorized=authorized)


def show_audio_segments(segments):
    for item in segments:
        st.caption(f'{item["start_time"]:.1f}–{item["end_time"]:.1f} seconds')
        st.html(text_block(item["text"]))


def show_media_preview(kind, preview):
    st.caption(f'{"OCR" if kind == "image" else "Transcription"} completed in {preview["seconds"]:.2f} seconds')
    for warning in preview["warnings"]:
        st.warning(warning)
    with st.expander("Original extracted text"):
        st.html(text_block(preview["text"] or "No text was extracted."))
        if kind == "image":
            st.caption(f'{len(preview["words"])} word boxes in the preview response')
        elif preview["segments"]:
            show_audio_segments(preview["segments"])
    for payload in preview.get("qr_payloads", []):
        st.caption("Decoded QR content")
        st.html(text_block(payload))
