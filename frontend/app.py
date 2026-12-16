import streamlit as st

from frontend import client, dossier
from frontend.content_risk_view import show_content_risk
from frontend.extraction_view import show_extraction
from frontend.investigation_view import run_investigation, show_investigation
from frontend.media_input import audio_review, image_review, show_media_preview
from frontend.source_view import show_sources
from frontend.design import ASSETS, case_number, escape, image, note, stamp, timestamp

st.set_page_config(page_title="JobShield", page_icon=str(ASSETS / "fingerprint.svg"), layout="wide")

INPUTS = {
    "text": ("Paste advertisement", "Start with copied listing text.", "evidence"),
    "image": ("Scan a poster", "Read text from a photo or screenshot.", "scan"),
    "audio": ("Review a voice message", "Transcribe a short recruiter recording.", "document"),
}
DESK_RESULTS = ("phase1_result", "content_risk_result", "source_result", "investigation_result")


@st.cache_data(ttl=15, show_spinner=False)
def health():
    return client.readiness()


def api(method, route, **kwargs):
    try:
        return client.request(method, route, **kwargs)
    except client.ApiError as error:
        st.error(str(error))
        return None


def section_title(title):
    st.html(f'<h2 class="js-section-title">{escape(title)}</h2>')


def title(heading, label, description=""):
    details = f'<p>{escape(description)}</p>' if description else ""
    st.html(f'<div class="js-page-title"><p class="js-kicker">{escape(label)}</p>'
            f'<h1>{escape(heading)}</h1>{details}</div>')


def open_desk(reassessment=None, mode="Text"):
    st.session_state["phase1_text"] = reassessment["analyzed_text"] if reassessment else ""
    st.session_state["source_job_url"] = ""
    st.session_state["desk_mode"] = mode
    for key in (*DESK_RESULTS, "media_signature", "media_preview", "media_corrected", "media_source",
                "media_qr", "spoken_audio", "media_original"):
        st.session_state.pop(key, None)
    st.switch_page(DESK)


def masthead(page):
    with st.container(horizontal=True, horizontal_alignment="distribute", vertical_alignment="center",
                      key="masthead", gap="small"):
        with st.container(width="content", key="nav-brand"):
            st.html(f'<div class="js-brand">{image("fingerprint")}<span>jobshield.</span></div>')
        with st.container(horizontal=True, vertical_alignment="center", gap=None, key="navbar", width="content"):
            for entry in PAGES:
                st.button(entry.title, key=f"nav-{entry.title}",
                          type="secondary" if entry.title == page.title else "tertiary",
                          on_click=st.switch_page, args=(entry,))
        backend, models = health()
        ready = bool(models and models["ollama"])
        label = ("Local AI ready" if ready else "Local AI unavailable" if models is not None
                 else "Model status unavailable" if backend else "Backend offline")
        with st.container(width="content", key="nav-status"):
            st.html(f'<p class="js-connection{" ready" if ready else ""}">{label}</p>')
    st.html('<hr class="js-rule">')


def workspace():
    left, right = st.columns([1, 1.13], gap="medium", vertical_alignment="center")
    with left:
        st.html('<div class="js-hero"><p class="js-kicker js-tagline">Look beyond the listing.</p>'
                '<h1>Not every<br>opportunity is<br><em>what it seems.</em></h1>'
                '<p>Extract job details and check for concerning language with local AI.</p></div>')
        st.button("Investigate Job", key="workspace-start", type="primary",
                  icon=":material/arrow_forward:", on_click=open_desk)
    with right:
        st.html(image("hero", "A magnifying glass highlights an advance fee on a job listing.", "js-hero-art"))
    st.space("small")
    section_title("Open a new case")
    with st.container(key="case-options"):
        for column, (kind, (label, description, icon)) in zip(st.columns(3, gap="medium"), INPUTS.items()):
            with column, st.container(key=f"source-{kind}", gap="small"):
                st.html(f'<div class="js-intake">{image(icon)}<h3>{label}</h3><p>{description}</p></div>')
                st.button({"text": "Paste text", "image": "Scan image", "audio": "Transcribe audio"}[kind],
                          key=f"workspace-{kind}", width="stretch", on_click=open_desk,
                          args=(None, kind.capitalize()))
    st.space("small")
    st.html('<section class="js-privacy"><h2>Your device. Your data.</h2>'
            '<p>The local model reads pasted text on this machine.</p></section>')
    section_title("Recent investigations")
    if not health()[0]:
        st.caption("Start the JobShield backend to open the local archive.")
        return
    records = case_records()
    if records == []:
        dossier.empty_archive("Previously saved reports appear here.")
    elif records:
        for row in records[:3]:
            case_row(row, "recent", allow_delete=False)


def system_health():
    backend, models = health()
    with st.expander("Local system status"):
        st.text(f'API · {"Connected" if backend else "Unavailable"}')
        if models is None:
            st.caption("Model status could not be read. Check the backend and the local API key.")
        else:
            st.text(f'Ollama · {models["llm"]} · {"Available" if models["ollama"] else "Unavailable"}')
        if st.button("Refresh local status", key="refresh-health"):
            health.clear()
            st.rerun()


def online_option(key):
    return st.checkbox("Online investigation", key=key, value=False,
                       help="Allow searching public employer, role, location and vacancy details. "
                            "Image and audio files, email addresses and phone numbers stay local.")


def desk():
    title("Investigation desk", "Advertisement analysis",
          "Extract job details, check for risk indicators, or compare the advertisement with an official source.")
    mode = st.segmented_control("Input mode", ["Text", "Image", "Audio"], default="Text", required=True, key="desk_mode")
    if st.session_state.get("active_desk_mode") != mode:
        for key in (*DESK_RESULTS, "media_signature", "media_preview", "media_corrected", "media_source",
                    "media_confirmed", "media_original"):
            st.session_state.pop(key, None)
        st.session_state["active_desk_mode"] = mode
    if mode == "Image":
        media_desk("image", image_review())
        system_health()
        return
    if mode == "Audio":
        media_desk("audio", audio_review())
        system_health()
        return
    with st.container(key="desk"), st.form("phase1-form", border=False):
        left, right = st.columns([1.35, 1], gap="large")
        with left:
            section_title("Advertisement")
            text = st.text_area("Advertisement text", key="phase1_text", height=280, max_chars=24000,
                                placeholder="Paste the complete job listing here.")
        with right, st.container(key="settings"):
            section_title("Analyze advertisement")
            st.html(note("Check job details, warning signs, and available official evidence."))
            job_url = st.text_input("Public job URL (optional)", key="source_job_url", max_chars=2048,
                                    help="Online investigation can find evidence without a URL.")
            online = online_option("online-text")
            unified = st.form_submit_button("Investigate Job", type="primary",
                                            icon=":material/arrow_forward:", width="stretch")
            with st.expander("Advanced analysis"):
                explanation_ai = st.checkbox("Use local model to prioritize the explanation", value=False,
                                             help="Adds a model call to order the validated findings.")
                submitted = st.form_submit_button("Extract job information", width="stretch")
                assess = st.form_submit_button("Check content risk", width="stretch")
                verify = st.form_submit_button("Check official source", width="stretch")
    if unified or submitted or assess or verify:
        if st.session_state.get("analyzed_ad") != text:
            for key in DESK_RESULTS:
                st.session_state.pop(key, None)
            st.session_state["analyzed_ad"] = text
        if st.session_state.get("analyzed_source_url") != job_url.strip():
            st.session_state.pop("source_result", None)
            st.session_state.pop("investigation_result", None)
            st.session_state["analyzed_source_url"] = job_url.strip()
        body = {"text": text}
        if unified:
            key, route = "investigation_result", None
            body.update(job_url=job_url or None, explain_with_ai=explanation_ai,
                        online_confirmed=online, retrieve_public_source=online)
        elif verify:
            key, route = "source_result", "/api/verify-source"
            body["job_url"] = job_url or None
        elif submitted:
            key, route = "phase1_result", "/api/extract"
        else:
            key, route = "content_risk_result", "/api/assess-content"
        st.session_state.pop(key, None)
        if not text.strip():
            st.error("Paste the text of a job advertisement.")
        elif unified:
            if result := run_investigation(body):
                st.session_state[key] = result
        else:
            with st.spinner("Checking the public source" if verify else "Reading the advertisement locally", show_time=True):
                result = api("POST", route, json=body)
            if result is not None:
                st.session_state[key] = result
    if result := st.session_state.get("investigation_result"):
        show_investigation(result)
    if result := st.session_state.get("phase1_result"):
        show_extraction(result)
    if result := st.session_state.get("content_risk_result"):
        show_content_risk(result)
    if result := st.session_state.get("source_result"):
        show_sources(result)
    system_health()


def media_desk(kind, preview):
    if preview is None:
        return
    limited = kind == "image" and preview.get("quality") != "readable"
    if kind == "image" and st.session_state.get("media_original"):
        original, review = st.columns([1, 1.5])
        with original:
            st.image(st.session_state["media_original"], width=280, alt="Original advertisement image")
        with review:
            show_media_preview(kind, preview)
            st.caption(f'OCR quality · {preview["quality"]} · {preview["mean_confidence"]:.0f} mean word confidence')
            corrected = st.text_area("Review and correct extracted text", key="media_corrected", height=235, max_chars=24000)
    else:
        show_media_preview(kind, preview)
        corrected = st.text_area("Review and correct extracted text", key="media_corrected", height=220, max_chars=24000)
    review_confirmed = (st.checkbox("I reviewed the text against the original image",
                         key=f'ocr-reviewed-{st.session_state.get("media_signature")}-{preview["seconds"]}') if limited else True)
    qr_urls = preview.get("qr_urls", [])
    selected = st.selectbox("Decoded QR URL to verify", [None, *qr_urls], key="media_qr",
                            format_func=lambda value: value or "No QR URL selected") if qr_urls else None
    typed = st.text_input("Public job URL (optional)", key="media_source", max_chars=2048,
                          help="Online investigation can find evidence without a URL.")
    url = typed.strip() or selected
    # A changed upload or target needs a fresh confirmation.
    confirmation_key = f'media_confirmed:{st.session_state.get("media_signature")}:{url}'
    confirmed = st.checkbox("Confirm retrieval of this public URL", key=confirmation_key) if url else False
    online = online_option(f'online-{kind}-{st.session_state.get("media_signature")}')
    signature = (kind, corrected, url, confirmed, online)
    if st.session_state.get("media_submission") != signature:
        st.session_state.pop("investigation_result", None)
    if st.button("Investigate Job", key="investigate_media", type="primary", disabled=not corrected.strip() or not review_confirmed):
        st.session_state.pop("investigation_result", None)
        st.session_state["media_submission"] = signature
        result = run_investigation({
            "text": corrected, "job_url": url if confirmed else None,
            "online_confirmed": online, "retrieve_public_source": online or confirmed,
            "input_review": {"kind": kind, "original_text": preview["text"], "seconds": preview["seconds"],
                             "source_confirmed": confirmed, "segments": preview.get("segments", []),
                             "quality_limited": limited},
        })
        if result:
            st.session_state["investigation_result"] = result
    if result := st.session_state.get("investigation_result"):
        show_investigation(result, media=st.session_state.get("media_original"))


def case_records():
    unified = api("GET", "/api/cases", timeout=5)
    if unified is None:
        return None
    legacy = api("GET", "/api/history", timeout=5) or []
    return sorted([*unified, *legacy], key=lambda row: row["created_at"], reverse=True)


@st.dialog("Delete saved case")
def delete_case(row):
    st.write(f'Remove {case_number(row["id"])} and all of its saved revisions from this device?')
    if st.button("Delete case", type="primary", key="confirm-delete"):
        base = "/api/cases" if "revision" in row else "/api/history"
        if api("DELETE", f'{base}/{row["id"]}'):
            if st.session_state.get("opened_case") == row["id"]:
                st.session_state.pop("opened_case", None)
            st.rerun()


def case_row(row, prefix, allow_delete):
    identifier = row["id"]
    with st.container(horizontal=True, horizontal_alignment="distribute", vertical_alignment="center", gap="small"):
        st.html(f'<div class="js-case-name"><p class="js-meta">{case_number(identifier)} · '
                f'{escape(timestamp(row["created_at"]))}</p><strong dir="auto">{escape(row["title"] or "Untitled vacancy")}</strong>'
                f'<span dir="auto">{escape(row["company"] or "Employer unknown")}</span></div>')
        if "revision" in row:
            st.html(f'<span class="js-mono">{escape(row["input_type"])} · {escape(row["risk"])}</span>')
        else:
            st.html(f'{stamp(row["classification"])} <span class="js-mono"> · Risk {row["risk"]}/100</span>')
        with st.container(horizontal=True, gap=None, width="content"):
            if st.button("View case", key=f"{prefix}-view-{identifier}", icon=":material/arrow_outward:"):
                st.session_state["opened_case"] = (identifier, "revision" in row)
                st.session_state.pop("archive_revision", None)
                st.switch_page(ARCHIVE)
            if allow_delete and st.button("Delete", key=f"{prefix}-delete-{identifier}", type="tertiary"):
                delete_case(row)
    st.html('<hr class="js-rule">')


def archive():
    opened = st.session_state.get("opened_case")
    if opened:
        if st.button("Back to Case Files", icon=":material/arrow_back:", key="close-case"):
            st.session_state.pop("opened_case", None)
            st.rerun()
        identifier, unified = opened if isinstance(opened, tuple) else (opened, False)
        if unified:
            unified_archive(identifier)
            return
        report = api("GET", f"/api/reports/{identifier}")
        if report:
            st.button("Extract details from this advertisement", key="reassess-archive", on_click=open_desk,
                      args=(report,))
            dossier.view(report)
        return
    title("Case Files", "Local archive", "Look up investigations saved on this device.")
    records = case_records()
    if records is None:
        return
    if not records:
        dossier.empty_archive("Previously saved reports appear here.")
        st.button("Extract job information", key="archive-start", on_click=open_desk, type="primary")
        return
    left, right, media, dates = st.columns([1.5, 1, 0.75, 0.85])
    with left:
        search = st.text_input("Search case number, employer or job title", key="case-search").strip().casefold()
    with right:
        risks = ["All risk levels", *sorted({row["risk"] if "revision" in row else row["classification"] for row in records})]
        risk = st.selectbox("Risk level", risks, key="case-risk")
    with media:
        kind = st.selectbox("Input type", ["All inputs", "Text", "Image", "Audio", "Legacy"])
    with dates:
        newest = st.selectbox("Investigation date", ["Newest first", "Oldest first"]) == "Newest first"
    visible = [row for row in records if (risk == risks[0] or risk == (row["risk"] if "revision" in row else row["classification"]))
               and (kind == "All inputs" or row.get("input_type", "Legacy") == kind)
               and search in " ".join([case_number(row["id"]), row["id"], row["title"] or "", row["company"] or ""]).casefold()]
    st.caption(f"{len(visible)} of {len(records)} saved cases")
    if not visible:
        st.info("No saved cases match these filters.")
    for row in sorted(visible, key=lambda item: item["created_at"], reverse=newest):
        case_row(row, "archive", allow_delete=True)


def unified_archive(identifier):
    route = f"/api/cases/{identifier}"
    snapshot = api("GET", route, params={"revision": st.session_state["archive_revision"]}
                   if st.session_state.get("archive_revision") else {})
    if not snapshot:
        return
    saved = snapshot["summary"]
    revisions = {item["revision"]: item for item in snapshot["revisions"]}
    selected = st.radio("Saved revision", list(revisions), index=list(revisions).index(saved["revision"]),
                        key=f'case-revisions-{identifier}-{max(revisions)}', horizontal=True,
                        format_func=lambda value: f"Revision {value}")
    if selected != saved["revision"]:
        st.session_state["archive_revision"] = selected
        snapshot = api("GET", route, params={"revision": selected})
        if not snapshot:
            return
        saved = snapshot["summary"]
    report = snapshot["report"]
    st.caption(f'Revision {saved["revision"]} · {saved["input_type"]} · {timestamp(saved["created_at"])} · {case_number(identifier)}')
    def reinvestigate(retrieve):
        with st.spinner("Running a new investigation revision", show_time=True):
            revision = api("POST", f"{route}/reinvestigate", json={},
                           params={"revision": selected, "retrieve_source": retrieve})
        if revision:
            st.session_state["archive_revision"] = revision["revision"]
            st.session_state["revision_notice"] = f'Investigation saved as revision {revision["revision"]}.'
            st.rerun()
    if notice := st.session_state.pop("revision_notice", None):
        st.success(notice)
    show_investigation(report, archived=True, saved_case=saved, on_reinvestigate=reinvestigate)
    if saved["has_media"]:
        if st.button("Prepare original media download"):
            try:
                data, kind = client.binary_request("GET", f"{route}/media", params={"revision": selected})
            except client.ApiError as error:
                st.error(str(error))
            else:
                ext = {"audio/mpeg": "mp3", "audio/mp4": "m4a"}.get(kind, kind.split("/")[-1])
                st.download_button("Download retained original", data, f"{case_number(identifier)}.{ext}",
                                   mime=kind, on_click="ignore")


def methodology():
    title("Methodology", "Local text analysis",
          "JobShield extracts job details and checks the advertisement for concerning language.")
    flow = [("Pasted advertisement", "document"), ("Local patterns", "scan"), ("Ollama extraction", "lens"),
            ("Source text check", "evidence"), ("Structured result", "completed")]
    st.html('<ol class="js-flow" aria-label="Extraction flow">' + "".join(
        f'<li>{image(icon)}<span class="js-mono">{"START" if index == 0 else "→"}</span>{label}</li>'
        for index, (label, icon) in enumerate(flow)) + '</ol>')
    left, right = st.columns([1.1, 1], gap="large")
    with left:
        section_title("Local extraction")
        st.write("Patterns capture contacts, job IDs, and application URLs. Qwen reads the wording around "
                 "the employer, title, location, responsibilities, and qualifications.")
    with right:
        section_title("Supporting text")
        st.write("Every returned value points to a quote. JobShield labels inferred values and leaves missing "
                 "information empty. Extraction does not establish if a listing is authentic.")
    section_title("Content risk")
    st.write("Python rules and the local model look for recruitment risk indicators. Each visible indicator "
             "includes wording from the advertisement. Vacancy authenticity remains unverified.")
    system_health()


WORKSPACE = st.Page(workspace, title="Workspace", default=True)
DESK = st.Page(desk, title="New Investigation", url_path="investigate")
ARCHIVE = st.Page(archive, title="Case Files", url_path="case-files")
METHOD = st.Page(methodology, title="Methodology", url_path="methodology")
PAGES = [WORKSPACE, DESK, ARCHIVE, METHOD]

page = st.navigation(PAGES, position="hidden")
st.html(ASSETS / "design.css")
with st.container(key="jobshield"):
    masthead(page)
    page.run()
