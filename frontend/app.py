from hashlib import sha256

import streamlit as st

from frontend import client, dossier
from frontend.design import ASSETS, case_number, escape, image, note, stamp, timestamp

st.set_page_config(page_title="JobShield", page_icon=str(ASSETS / "fingerprint.svg"), layout="wide")

INPUTS = {
    "text": ("Paste advertisement", "Start with copied listing text.", "evidence"),
    "image": ("Scan a poster", "Read text from a photo or screenshot.", "scan"),
    "pdf": ("Inspect a document", "Extract the text from a PDF.", "document"),
    "url": ("Investigate a URL", "Retrieve a publicly accessible listing.", "lens"),
}
STEPS = [
    ("advertisement", "Examine advertisement"),
    ("employer", "Extract listing details"),
    ("search", "Search public records"),
    ("comparison", "Compare vacancy evidence"),
    ("indicators", "Examine suspicious indicators"),
    ("report", "Compile investigation report"),
]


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


def open_desk(kind="text", reassessment=None):
    st.session_state["desk_input"] = kind
    st.session_state["reassessment"] = reassessment
    st.session_state["active_report"] = None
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
                '<p>Look beyond the advertisement. Investigate the evidence.</p></div>')
        st.button("Start an investigation", key="workspace-start", type="primary",
                  icon=":material/arrow_forward:", on_click=open_desk)
    with right:
        st.html(image("hero", "A magnifying glass highlights an advance fee on a job listing.", "js-hero-art"))
    st.space("small")
    section_title("Open a new case")
    with st.container(key="case-options"):
        for column, (kind, (label, description, icon)) in zip(st.columns(4, gap="medium"), INPUTS.items()):
            with column, st.container(key=f"source-{kind}", gap="small"):
                st.html(f'<div class="js-intake">{image(icon)}<h3>{label}</h3><p>{description}</p></div>')
                st.button({"text": "Paste text", "image": "Scan image", "pdf": "Open PDF", "url": "Enter URL"}[kind],
                          key=f"workspace-{kind}", width="stretch", on_click=open_desk, args=(kind,))
    st.space("small")
    st.html('<section class="js-privacy"><h2>Your device. Your data.</h2>'
            '<p>AI and document processing run locally. Online verification sends limited search terms '
            'and retrieves public evidence.</p></section>')
    section_title("Recent investigations")
    if not health()[0]:
        st.caption("Start the JobShield backend to open the local archive.")
        return
    records = api("GET", "/api/history", timeout=5)
    if records == []:
        dossier.empty_archive("Choose Save to Case Files during an investigation to keep it here.")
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
            embeddings = models.get("embeddings_cached")
            cache_label = {True: "Cached locally", False: "Cache incomplete"}.get(embeddings, "Cache status unavailable")
            st.text(f'Multilingual embeddings · {cache_label}')
            st.caption(models["embeddings"])
            languages = models["ocr_languages"]
            message = {
                "missing": "Tesseract executable not found",
                "unavailable": "Tesseract could not list its language data",
                "incomplete": "English or Urdu language data missing",
                "ready": "English and Urdu available",
            }.get(models.get("ocr_status"), "Languages reported by backend")
            st.text(f'OCR · {message}')
            st.caption(f'Detected packs · {", ".join(languages) if languages else "None"}')
            if not {"eng", "urd"}.issubset(languages):
                st.caption("On Windows, install Tesseract, set TESSERACT_CMD in .env if needed, and check "
                           "tesseract --list-langs for eng and urd. See Windows setup in README.md.")
        if st.button("Refresh local status", key="refresh-health"):
            health.clear()
            st.rerun()


def preview_upload(upload, kind):
    payload = upload.getvalue()
    digest = sha256(payload).hexdigest()
    if kind == "image":
        st.image(payload, alt="Uploaded job poster preview", width=420)
    if st.button("Extract advertisement text", icon=":material/document_scanner:", key=f"extract-{kind}"):
        with st.spinner("Reading the document locally"):
            result = api("POST", f"/api/preview/{kind}", files={"file": (upload.name, payload)})
        if result is not None:
            st.session_state["ad_preview"] = (digest, result)
            st.session_state[f"correct-{digest}"] = result["text"]
    cached = st.session_state.get("ad_preview")
    if not cached or cached[0] != digest:
        return None, ""
    preview = cached[1]
    for warning in preview["warnings"]:
        st.warning(warning)
    original = preview["text"]
    edit_key = f"correct-{digest}"
    if edit_key not in st.session_state:
        st.session_state[edit_key] = original
    corrected = st.text_area("Review and edit extracted text", max_chars=24000, height=206, key=edit_key)
    return original, corrected


def advertisement_input(kind, reassessment):
    original = None
    if kind == "text":
        seed = reassessment["analyzed_text"] if reassessment else ""
        original = reassessment["original_text"] if reassessment else None
        version = reassessment["id"] if reassessment else "draft"
        text = st.text_area("Advertisement text", value=seed, key=f"advertisement-{version}",
                            height=240, max_chars=24000, placeholder="Paste the complete job listing here.")
    elif kind == "url":
        return None, st.text_input("Public job listing URL", max_chars=2048,
                                   placeholder="https://example.com/careers/role", key="listing-url")
    else:
        text = ""
        types = ["jpg", "jpeg", "png"] if kind == "image" else ["pdf"]
        upload = st.file_uploader("Upload the advertisement", type=types, key=f"upload-{kind}")
        if upload:
            original, text = preview_upload(upload, kind)
    if text.strip():
        with st.expander("Edit employer and job title"):
            st.caption("Enter corrections only when the listing needs them. A copy of the original is kept in the case.")
            employer = st.text_input("Employer name", max_chars=160, key="correct-company")
            position = st.text_input("Job title", max_chars=160, key="correct-title")
            if employer or position:
                original = text if original is None else original
                urdu = any("\u0600" <= character <= "\u06ff" for character in text)
                labels = ("ادارہ", "عہدہ") if urdu else ("Company", "Job title")
                corrected = [f"{label}: {value.strip()}" for label, value in zip(labels, (employer, position))
                             if value.strip()]
                text = "\n".join([*corrected, text])
        st.html(note("Input language is detected during analysis. English, Urdu and Roman Urdu are supported."))
    return original, text


def timeline(states, *, running):
    active = next((stage for stage, _ in STEPS if stage not in states), None) if running else None
    rows = []
    for index, (stage, label) in enumerate(STEPS, 1):
        state = states.get(stage, "running" if active == stage else "pending")
        wording = {"complete": "Completed", "skipped": "Skipped", "running": "In progress",
                   "pending": "Waiting" if running else "No update"}[state]
        rows.append(f'<li data-state="{state}"><span class="js-step-number">{index:02}</span>'
                    f'<span>{label}</span><b>{wording}</b></li>')
    scanner = '<div class="js-scanner" aria-hidden="true"></div>' if running else ""
    return '<ol class="js-steps">' + "".join(rows) + '</ol>' + scanner


def submit(kind, text, original, settings, notes, supporting):
    states = {}
    with st.status("Investigation in progress", expanded=True) as status:
        if supporting:
            st.caption("Extracting the supporting file locally.")
            file_kind = "pdf" if supporting.name.lower().endswith(".pdf") else "image"
            preview = api("POST", f"/api/preview/{file_kind}",
                          files={"file": (supporting.name, supporting.getvalue())})
            if preview is None:
                status.update(label="Supporting file could not be read", state="error")
                return
            for warning in preview["warnings"]:
                st.warning(warning)
            if preview["text"].strip():
                notes.append(preview["text"])
        panel = st.empty()
        panel.html(timeline(states, running=True))

        def update(stage, state):
            states[stage] = state
            panel.html(timeline(states, running=True))

        data = settings | {"documents": notes}
        data |= {"url": text.strip()} if kind == "url" else {"text": text, "extracted_text": original}
        try:
            result = client.investigate("url" if kind == "url" else "text", data, update)
        except client.ApiError as error:
            panel.html(timeline(states, running=False))
            st.error(str(error))
            status.update(label="Investigation interrupted", state="error")
            return
        status.update(label="Case report compiled", state="complete")
        st.session_state["investigation_steps"] = states
        st.session_state["active_report"] = result
        st.rerun()


def desk():
    report = st.session_state.get("active_report")
    if report:
        with st.container(horizontal=True):
            if st.button("Back to investigation desk", key="back-to-desk", icon=":material/arrow_back:"):
                st.session_state["active_report"] = None
                st.rerun()
            st.button("Reassess with supporting evidence", key="reassess-result", on_click=open_desk,
                      args=("text", report))
        with st.expander("Processing timeline"):
            states = st.session_state.get("investigation_steps", {})
            st.html(timeline(states, running=False))
            if not states:
                st.caption("This backend returned a report without individual stage events.")
        dossier.view(report)
        return

    reassessment = st.session_state.get("reassessment")
    title("Investigation desk", f'Reassessment · {case_number(reassessment["id"])}' if reassessment else "New case",
          "Submit a listing, then choose how JobShield should investigate it.")
    if reassessment and st.button("Clear reassessment", key="clear-reassessment", on_click=open_desk):
        return
    if "desk_input" in st.session_state:
        st.session_state["input-kind"] = st.session_state.pop("desk_input")
    if "input-kind" not in st.session_state:
        st.session_state["input-kind"] = "text"
    kind = st.segmented_control("Advertisement source", list(INPUTS), key="input-kind", wrap=True,
                                format_func=lambda value: INPUTS[value][0], required=True, width="stretch")
    with st.container(key="desk"):
        left, right = st.columns([1.35, 1], gap="large")
        with left:
            section_title("Advertisement")
            original, text = advertisement_input(kind, reassessment)
            with st.expander("Supporting documents"):
                notes = st.text_area("Supporting document text", max_chars=24000, key="supporting-text")
                supporting = st.file_uploader("Supporting image or PDF", type=["jpg", "jpeg", "png", "pdf"],
                                              key="supporting-file")
        with right, st.container(key="settings"):
            section_title("Investigation settings")
            if kind == "url":
                mode = "online"
                st.html(note("A URL investigation requires online access to retrieve the listing."))
            else:
                mode = st.segmented_control("Verification mode", ["offline", "online"], default="offline",
                                            format_func=lambda x: {"offline": "Offline analysis", "online": "Online verification"}[x],
                                            key="desk-mode", required=True)
            urls = []
            if mode == "online":
                st.html(note("Search sends company and vacancy terms to public services. Documents stay local."))
                extra = st.text_area("Supporting public URLs, one per line", max_chars=10000, key="supporting-urls")
                urls = [line.strip() for line in extra.splitlines() if line.strip()]
                if len(urls) > 5:
                    st.warning("Provide at most five supporting URLs.")
            else:
                st.html(note("Analyze local risk indicators. No public evidence is collected."))
            language = st.selectbox("Report language", ["en", "ur"], key="report-language",
                                    format_func=lambda x: "English" if x == "en" else "اردو")
            save = st.checkbox("Save to Case Files", key="save-report")
            with st.expander("Developer options"):
                diagnostics = st.toggle("Include diagnostic trace", key="case-diagnostics",
                                        help="Record redacted search, retrieval and local model details.")
            if st.button("Start investigation", type="primary", icon=":material/arrow_forward:",
                         width="stretch", disabled=not text.strip() or len(urls) > 5, key="submit-case"):
                if kind != "url" and len(text) > 24000:
                    st.error("Edited advertisement text must fit within 24,000 characters.")
                else:
                    settings = {"mode": mode, "language": language, "save": save,
                                "source_urls": urls, "diagnostics": diagnostics}
                    submit(kind, text, original, settings, [notes] if notes.strip() else [], supporting)
    system_health()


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
            st.button("Reassess with supporting evidence", key="reassess-archive", on_click=open_desk,
                      args=("text", report))
            dossier.view(report)
        return
    title("Case Files", "Local archive", "Look up investigations saved on this device.")
    records = api("GET", "/api/history")
    if records is None:
        return
    if not records:
        dossier.empty_archive("Cases you choose to save will appear in this archive.")
        st.button("Start an investigation", key="archive-start", on_click=open_desk, type="primary")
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
    title("Methodology", "How an investigation works",
          "JobShield combines local analysis, public evidence when available, and explicit uncertainty.")
    flow = [("Advertisement", "scan"), ("Local AI", "document"), ("Public evidence", "evidence"),
            ("Comparison", "lens"), ("Investigation report", "completed")]
    st.html('<ol class="js-flow" aria-label="Investigation flow">' + "".join(
        f'<li>{image(icon)}<span class="js-mono">{"START" if index == 0 else "→"}</span>{label}</li>'
        for index, (label, icon) in enumerate(flow)) + '</ol>')
    left, right = st.columns([1.1, 1], gap="large")
    with left:
        section_title("Inside the local pipeline")
        for name, explanation in [
            ("OCR", "Tesseract extracts text from images, with English and Urdu language packs. A text-based PDF can be read directly."),
            ("Pretrained language model", "Qwen 2.5 3B extracts fields and can write the investigator’s conclusion. Ollama serves it through a local API."),
            ("Multilingual embeddings", "MiniLM compares listing text with retrieved sources. Similar wording suggests relevance and still requires independent corroboration."),
            ("Retrieval-augmented generation", "Online mode retrieves public evidence first. Selected excerpts and evidence identifiers give the model context for its conclusion."),
        ]:
            st.markdown(f"**{name}**\n\n{explanation}")
    with right:
        section_title("How findings become a verdict")
        for name, explanation in [
            ("Fraud detection rules", "Weighted indicators record observable risk signals such as an advance fee or a lookalike domain."),
            ("Evidence-based classification", "Company identity, vacancy authenticity and recruiter authenticity are evaluated separately."),
            ("Abstention and uncertainty", "If evidence cannot establish authenticity, the vacancy can remain unverified. Missing evidence does not raise the risk index."),
            ("Human review", "Use the recommended next steps or reassess with documents and public URLs. Submitted material is not automatically authenticated."),
        ]:
            st.markdown(f"**{name}**\n\n{explanation}")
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
