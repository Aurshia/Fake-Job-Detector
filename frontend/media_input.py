import hashlib

import streamlit as st

from frontend import client
from frontend.design import text_block


def media_review(kind, upload, action):
    data = upload.getvalue() if upload is not None else None
    signature = (kind, hashlib.sha256(data).hexdigest()) if data else None
    if st.session_state.get("media_signature") != signature:
        st.session_state["media_signature"] = signature
        for key in ("media_preview", "media_corrected", "media_source", "media_qr", "investigation_result"):
            st.session_state.pop(key, None)
    if st.button(action, disabled=not data, key=f"preview-{kind}"):
        for key in ("media_preview", "media_corrected", "media_source", "media_qr", "investigation_result"):
            st.session_state.pop(key, None)
        with st.spinner(f"{action} locally", show_time=True):
            try:
                result = client.request("POST", f"/api/media/{kind}",
                                        files={"file": (upload.name, data, upload.type)})
            except client.ApiError as error:
                st.error(str(error))
            else:
                st.session_state["media_preview"] = result
                st.session_state["media_corrected"] = result["text"]
    return st.session_state.get("media_preview")


def image_review():
    source = st.radio("Image source", ["Upload", "Camera snapshot"], horizontal=True, key="image_source")
    upload = (st.file_uploader("Job advertisement image", type=["png", "jpg", "jpeg"], key="job_image")
              if source == "Upload" else st.camera_input("Take a snapshot of the advertisement", key="camera_image"))
    return media_review("image", upload, "Read image")


def show_media_preview(kind, preview):
    st.caption(f'{"OCR" if kind == "image" else "Transcription"} completed in {preview["seconds"]:.2f} seconds')
    for warning in preview["warnings"]:
        st.warning(warning)
    with st.expander("Original extracted text"):
        st.html(text_block(preview["text"] or "No text was extracted."))
        if kind == "image":
            st.caption(f'{len(preview["words"])} word boxes in the preview response')
    for payload in preview.get("qr_payloads", []):
        st.caption("Decoded QR content")
        st.html(text_block(payload))
