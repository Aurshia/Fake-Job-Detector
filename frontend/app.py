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
                "media_qr", "spoken_audio"):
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
    records = api("GET", "/api/history", timeout=5)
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


def desk():
    title("Investigation desk", "Advertisement analysis",
          "Extract job details, check for risk indicators, or compare the advertisement with an official source.")
    mode = st.segmented_control("Input mode", ["Text", "Image", "Audio"], default="Text", required=True, key="desk_mode")
    if st.session_state.get("active_desk_mode") != mode:
        for key in (*DESK_RESULTS, "media_signature", "media_preview", "media_corrected", "media_source",
                    "media_confirmed"):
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
                                    help="Source verification retrieves this URL or the single application URL in the text.")
            discover_sources = st.checkbox("Search public sources (including when a supplied link fails)", value=True,
                                           help="Sends only extracted employer and job title to a public search provider. Local AI remains on this computer. No search for media without confirmation.")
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
            body.update(job_url=job_url or None, explain_with_ai=explanation_ai, discover_sources=discover_sources)
        elif verify:
            key, route = "source_result", "/api/verify-source"
            body["job_url"] = job_url or None
            body["discover_sources"] = discover_sources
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
    from backend.post_evidence import media_request
    if preview is None:
        return
    show_media_preview(kind, preview)
    st.caption("Crop screenshots to the advertisement before uploading. Review OCR, especially links, email addresses and job details. Unknown values are not guessed.")
    corrected = st.text_area("Review and correct extracted text", key="media_corrected", height=220, max_chars=24000)
    qr_urls = preview.get("qr_urls", [])
    selected = st.selectbox("Decoded QR URL (optional)", [None, *qr_urls], key="media_qr",
                            format_func=lambda value: value or "No QR URL selected") if qr_urls else None
    typed = st.text_input("Public vacancy or announcement URL (optional)", key="media_source", max_chars=2048,
                          help="Paste a public job or social announcement permalink, not an application form. Only the source button opens this URL.")
    url = typed.strip() or selected
    signature = (kind, corrected, url)
    if st.session_state.get("media_submission") != signature:
        st.session_state.pop("investigation_result", None)
    st.caption("Online search sends only sanitized employer and role terms to a public search provider. Your image/audio and contact details remain local. It never automatically opens embedded links.")
    st.caption("No URL? Click Investigate online below. A specific source URL is optional; it is only opened by the source-check button. The QR code is not proof of a vacancy.")
    online = st.button("Investigate online — search public sources", key="investigate_media", type="primary", disabled=not corrected.strip())
    direct = st.button("Check this public source URL", key="investigate_media_source", disabled=not corrected.strip() or not url)
    offline = st.button("Analyze locally only (no internet)", key="investigate_media_local", disabled=not corrected.strip())
    if online or direct or offline:
        mode = "search" if online else "source" if direct else "local"
        st.session_state.pop("investigation_result", None)
        st.session_state["media_submission"] = signature
        result = run_investigation(media_request(kind, corrected, preview, mode, url))
        if result:
            st.session_state["investigation_result"] = result
    if result := st.session_state.get("investigation_result"):
        show_investigation(result)

@st.dialog("Delete saved case")
def delete_case(row):
    st.write(f'Remove {case_number(row["id"])} from the local archive?')
    if st.button("Delete case", type="primary", key="confirm-delete"):
        if api("DELETE", f'/api/history/{row["id"]}'):
            if st.session_state.get("opened_case") == row["id"]:
                st.session_state.pop("opened_case", None)
            st.rerun()


def case_row(row, prefix, allow_delete):
    identifier = row["id"]
    with st.container(horizontal=True, horizontal_alignment="distribute", vertical_alignment="center", gap="small"):
        st.html(f'<div class="js-case-name"><p class="js-meta">{case_number(identifier)} · '
                f'{escape(timestamp(row["created_at"]))}</p><strong dir="auto">{escape(row["title"] or "Untitled vacancy")}</strong>'
                f'<span dir="auto">{escape(row["company"] or "Employer unknown")}</span></div>')
        st.html(f'{stamp(row["classification"])} <span class="js-mono"> · Risk {row["risk"]}/100</span>')
        with st.container(horizontal=True, gap=None, width="content"):
            if st.button("View case", key=f"{prefix}-view-{identifier}", icon=":material/arrow_outward:"):
                st.session_state["opened_case"] = identifier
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
        report = api("GET", f"/api/reports/{opened}")
        if report:
            st.button("Extract details from this advertisement", key="reassess-archive", on_click=open_desk,
                      args=(report,))
            dossier.view(report)
        return
    title("Case Files", "Local archive", "Look up investigations saved on this device.")
    records = api("GET", "/api/history")
    if records is None:
        return
    if not records:
        dossier.empty_archive("Previously saved reports appear here.")
        st.button("Extract job information", key="archive-start", on_click=open_desk, type="primary")
        return
    left, right = st.columns([1.4, 1])
    with left:
        search = st.text_input("Search case number, employer or job title", key="case-search").strip().casefold()
    with right:
        classes = ["All classifications", *sorted({row["classification"] for row in records})]
        classification = st.selectbox("Classification", classes, key="case-filter")
    visible = [row for row in records if (classification == classes[0] or row["classification"] == classification)
               and search in " ".join([case_number(row["id"]), row["id"], row["title"] or "", row["company"] or ""]).casefold()]
    st.caption(f"{len(visible)} of {len(records)} saved cases")
    if not visible:
        st.info("No cases match the current search and classification.")
    for row in visible:
        case_row(row, "archive", allow_delete=True)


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
