import ipaddress
import json
import logging
import os
import secrets
import sqlite3
from typing import Annotated

import anyio
from dotenv import load_dotenv
from fastapi import Depends, FastAPI, File, Form, Header, HTTPException, UploadFile
from pydantic import BaseModel, ConfigDict, Field, ValidationError
from starlette.responses import JSONResponse, Response, StreamingResponse
from starlette.concurrency import run_in_threadpool

from backend import case_files, inputs, models, pipeline, retrieval, storage
from backend.audio_input import AudioPreview, audio_format, audio_preview
from backend.content_risk import Assessment, assess_content
from backend.employer_discovery import DiscoveryRequest, DiscoveryResult, discover
from backend.extraction import normalize_url
from backend.investigation import InvestigationReport, InvestigationRequest, investigate, sign_archive
from backend.image_input import ImagePreview, image_preview, load_image
from backend.job_extraction import ExtractionRequest, ExtractionResult, extract_job
from backend.schemas import Options, Report, TextRequest, URLRequest
from backend.source_verification import SourceRequest, SourceResult, verify_source
from backend.spoken_report import speak, verify_narration

load_dotenv()
app = FastAPI(title="JobShield", version="0.1.0")
logger = logging.getLogger(__name__)


@app.middleware("http")
async def bound_requests(request, call_next):
    if request.method == "POST":
        limit = inputs.MAX_BYTES + 256 * 1024
        if request.url.path == "/api/cases":
            limit += case_files.MAX_REPORT_BYTES
        declared = request.headers.get("content-length")
        if declared is None:
            return JSONResponse({"detail": "Content-Length is required."}, 411)
        if not declared.isascii() or not declared.isdecimal() or len(declared) > 10:
            return JSONResponse({"detail": "Invalid Content-Length."}, 400)
        if int(declared) > limit:
            return JSONResponse({"detail": "Request exceeds the upload limit."}, 413)
    return await call_next(request)


def authenticate(x_api_key: Annotated[str | None, Header()] = None):
    expected = os.getenv("JOBSHIELD_API_KEY")
    if not expected:
        raise HTTPException(503, "JobShield API key is not configured.")
    if not x_api_key or not secrets.compare_digest(x_api_key.encode(), expected.encode()):
        raise HTTPException(401, "Invalid JobShield API key.")


auth = [Depends(authenticate)]


@app.post("/api/discover-employer", response_model=DiscoveryResult, dependencies=auth)
def discover_employer(request: DiscoveryRequest):
    try:
        return discover(request)
    except ValueError as error:
        raise HTTPException(422, str(error)) from error


@app.exception_handler(sqlite3.Error)
async def storage_error(_request, _error):
    return JSONResponse({"detail": "Case storage is unavailable. Check that the local database is writable and try again."},
                        status_code=503)


@app.get("/api/cases", dependencies=auth, response_model=list[case_files.CaseSummary])
def list_cases():
    return case_files.list_cases()


@app.post("/api/cases", dependencies=auth)
def save_case(report: UploadFile = File(), media: UploadFile | None = File(None),
              retain_media: bool = Form(False)):
    try:
        payload = report.file.read(case_files.MAX_REPORT_BYTES + 1)
        if len(payload) > case_files.MAX_REPORT_BYTES:
            raise HTTPException(413, "The investigation report exceeds 2 MiB.")
        investigation = InvestigationReport.model_validate_json(payload)
        if (not investigation.archive_signature or not investigation.archive_signature.isascii()
                or not secrets.compare_digest(sign_archive(investigation), investigation.archive_signature)):
            raise ValueError("The report could not be validated. Run the investigation again before saving.")
        content, media_type = None, None
        if media is not None:
            review = investigation.input_review
            if not retain_media or not review:
                raise ValueError("Explicit consent is required to retain original media.")
            content = media.file.read(inputs.MAX_BYTES + 1)
            if not content or len(content) > inputs.MAX_BYTES:
                raise HTTPException(413, "Original media must be between 1 byte and 8 MiB.")
            if review.kind == "image":
                load_image(content)
                media_type = "image/png" if content.startswith(b"\x89PNG\r\n\x1a\n") else "image/jpeg"
            else:
                media_type = {"wav": "audio/wav", "mp3": "audio/mpeg", "ogg": "audio/ogg",
                              "flac": "audio/flac", "mov": "audio/mp4"}[audio_format(content)]
        summary, created = case_files.save_case(investigation, media=content, media_type=media_type)
        return {"case": summary, "created": created}
    except ValidationError as error:
        raise HTTPException(422, "The investigation report is incomplete or invalid.") from error
    except ValueError as error:
        raise HTTPException(422, str(error)) from error


@app.get("/api/cases/{case_id}", dependencies=auth, response_model=case_files.SavedCase)
def read_case(case_id: str, revision: int | None = None):
    try:
        return case_files.read_case(case_id, revision)
    except LookupError as error:
        raise HTTPException(404, str(error)) from error


@app.get("/api/cases/{case_id}/media", dependencies=auth, response_class=Response)
def original_media(case_id: str, revision: int):
    try:
        data, kind = case_files.read_media(case_id, revision)
    except LookupError as error:
        raise HTTPException(404, str(error)) from error
    return Response(data, media_type=kind, headers={"Content-Disposition": "attachment", "Cache-Control": "no-store"})


@app.post("/api/cases/{case_id}/reinvestigate", dependencies=auth, response_model=case_files.CaseSummary)
def reinvestigate_case(case_id: str, revision: int, retrieve_source: bool = False):
    previous = read_case(case_id, revision).report
    request = previous.submitted
    if request is None:
        raise HTTPException(409, "This revision has no original investigation input.")
    request = request.model_copy(update={"retrieve_public_source": retrieve_source, "online_confirmed": retrieve_source})
    result = investigate(request)
    try:
        summary, _ = case_files.save_case(result, case_id=case_id)
    except LookupError as error:
        raise HTTPException(404, str(error)) from error
    return summary


@app.delete("/api/cases/{case_id}", dependencies=auth, status_code=204)
def delete_saved_case(case_id: str):
    try:
        case_files.delete_case(case_id)
    except LookupError as error:
        raise HTTPException(404, str(error)) from error


@app.post("/api/extract", response_model=ExtractionResult, dependencies=auth)
def extract_advertisement(request: ExtractionRequest):
    return extract_job(request.text)


@app.post("/api/assess-content", response_model=Assessment, dependencies=auth)
def assess_advertisement(request: ExtractionRequest):
    return assess_content(request.text)


@app.post("/api/verify-source", response_model=SourceResult, dependencies=auth)
def verify_advertisement_source(request: SourceRequest):
    return verify_source(request.text, request.job_url)


@app.post("/api/investigate", response_model=InvestigationReport, dependencies=auth)
def investigate_advertisement(request: InvestigationRequest, stream: bool = False):
    request = with_online_consent(request)
    if stream:
        return event_stream(lambda progress: investigate(request, progress=progress))
    return investigate(request)


def with_online_consent(request):
    confirmed = request.online_confirmed or bool(request.job_url and request.input_review and
                                                 request.input_review.source_confirmed)
    return request if confirmed or not request.retrieve_public_source else request.model_copy(
        update={"retrieve_public_source": False})


@app.post("/api/investigate/audit", dependencies=auth)
def audit_investigation(request: InvestigationRequest):
    """Return the same investigation with explicitly requested local evaluation receipts."""
    trace = {stage: [] for stage in ("extraction", "content", "source", "explanation")}
    report = investigate(with_online_consent(request), capture=trace)
    return {"report": report.model_dump(mode="json", exclude={"narration_token", "archive_signature"}), "trace": trace}


class SpeechRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    token: str = Field(min_length=1, max_length=12500)


@app.post("/api/report/audio", dependencies=auth, response_class=Response,
          responses={200: {"content": {"audio/wav": {}}}})
def report_audio(request: SpeechRequest):
    try:
        text = verify_narration(request.token)
        audio = speak(text)
    except ValueError as error:
        raise HTTPException(422, str(error)) from error
    except RuntimeError as error:
        raise HTTPException(503, str(error)) from error
    return Response(audio, media_type="audio/wav", headers={"Cache-Control": "no-store"})


@app.get("/api/health")
def health():
    return {"status": "ok"}


async def media_preview(file, process):
    try:
        content = await file.read(inputs.MAX_BYTES + 1)
    finally:
        await file.close()
    if len(content) > inputs.MAX_BYTES:
        raise HTTPException(413, "Media file exceeds 8 MiB.")
    try:
        return await run_in_threadpool(process, content)
    except ValueError as error:
        raise HTTPException(422, str(error)) from error
    except RuntimeError as error:
        raise HTTPException(503, str(error)) from error


@app.post("/api/media/image", response_model=ImagePreview, dependencies=auth)
async def read_image(file: UploadFile = File(), crop: str | None = Form(None), retry: bool = Form(False)):
    try:
        boundaries = [int(value) for value in crop.split(",")] if crop else None
    except ValueError as error:
        raise HTTPException(422, "Invalid image crop.") from error
    return await media_preview(file, lambda content: image_preview(content, crop=boundaries, retry=retry))


@app.post("/api/media/audio", response_model=AudioPreview, dependencies=auth)
async def read_audio(file: UploadFile = File(), authorized: bool = Form(False)):
    if not authorized:
        raise HTTPException(422, "Confirm that you are authorized to submit this recording.")
    return await media_preview(file, audio_preview)


@app.get("/api/models/status", dependencies=auth)
def model_status():
    ocr = inputs.ocr_status()
    return {"ollama": models.ollama_ready(), "llm": models.OLLAMA_MODEL,
            "extraction_llm": models.EXTRACTION_MODEL, "fraud_llm": models.FRAUD_MODEL,
            "ocr_languages": ocr["languages"], "ocr_status": ocr["state"], "embeddings": models.EMBEDDING_MODEL,
            "embeddings_cached": models.embeddings_ready()}


def complete(text, options, *, original=None, documents=(), warnings=(), progress=None):
    if not text.strip():
        raise HTTPException(422, "Enter advertisement text or correct the extracted text.")
    if any(len(document) > inputs.MAX_TEXT for document in documents):
        raise HTTPException(422, "Supporting document text exceeds 24,000 characters.")
    for source_url in options.source_urls:
        try:
            retrieval.url_parts(source_url)
        except ValueError as error:
            raise HTTPException(422, str(error)) from error
    report = pipeline.verify(text, options, original, documents, warnings, progress=progress)
    if options.save:
        storage.save(report)
    return report


@app.post("/api/verify/text", response_model=Report, dependencies=auth)
def verify_text(request: TextRequest, stream: bool = False):
    def run(progress=None):
        return complete(request.text, request, original=request.extracted_text,
                        documents=request.documents, progress=progress)

    return event_stream(run) if stream else run()


async def extract_file(file, kind):
    content = await file.read(inputs.MAX_BYTES + 1)
    if len(content) > inputs.MAX_BYTES:
        raise HTTPException(413, "File exceeds 8 MiB.")
    try:
        return await run_in_threadpool(inputs.preview, content, kind)
    except ValueError as error:
        raise HTTPException(422, str(error)) from error
    except RuntimeError as error:
        raise HTTPException(503, str(error)) from error


@app.post("/api/preview/{kind}", dependencies=auth)
async def preview_file(kind: str, file: UploadFile = File()):
    if kind not in {"image", "pdf"}:
        raise HTTPException(404, "Preview format not supported.")
    text, warnings = await extract_file(file, kind)
    return {"text": text, "warnings": warnings}


async def verify_file(file, kind, mode, language, save, corrected_text, diagnostics):
    try:
        options = Options(mode=mode, language=language, save=save, diagnostics=diagnostics)
    except ValidationError as error:
        raise HTTPException(422, "Invalid mode or report language.") from error
    if corrected_text is not None and len(corrected_text) > inputs.MAX_TEXT:
        raise HTTPException(422, "Corrected text exceeds 24,000 characters.")
    text, warnings = await extract_file(file, kind)
    return await run_in_threadpool(complete, text if corrected_text is None else corrected_text,
                                   options, original=text, warnings=warnings)


@app.post("/api/verify/image", response_model=Report, dependencies=auth)
async def verify_image(file: UploadFile = File(), mode: str = Form("offline"),
                       language: str = Form("en"), save: bool = Form(False),
                       corrected_text: str | None = Form(None), diagnostics: bool = Form(False)):
    return await verify_file(file, "image", mode, language, save, corrected_text, diagnostics)


@app.post("/api/verify/pdf", response_model=Report, dependencies=auth)
async def verify_pdf(file: UploadFile = File(), mode: str = Form("offline"),
                     language: str = Form("en"), save: bool = Form(False),
                     corrected_text: str | None = Form(None), diagnostics: bool = Form(False)):
    return await verify_file(file, "pdf", mode, language, save, corrected_text, diagnostics)


@app.post("/api/verify/url", response_model=Report, dependencies=auth)
def verify_url(request: URLRequest, stream: bool = False):
    if request.mode != "online":
        raise HTTPException(422, "URL input requires online mode. Paste the text for offline analysis.")
    return event_stream(lambda progress: verify_public_url(request, progress)) if stream else verify_public_url(request)


def verify_public_url(request, progress=None):
    try:
        url = normalize_url(request.url)
        hostname = retrieval.url_parts(url).hostname
        try:
            address = ipaddress.ip_address(hostname)
        except ValueError:
            pass
        else:
            address = getattr(address, "ipv4_mapped", None) or address
            if not address.is_global or address.is_multicast or address.is_reserved:
                raise ValueError("URL resolves to a non-public address.")
    except ValueError as error:
        raise HTTPException(422, str(error)) from error
    options = Options(mode=request.mode, language=request.language, save=request.save,
                      source_urls=request.source_urls, diagnostics=request.diagnostics)
    return complete(url, options, original=request.url, documents=request.documents, progress=progress)


def event_stream(run):
    async def events():
        send, receive = anyio.create_memory_object_stream(8)

        def publish(stage, state):
            anyio.from_thread.run(send.send, {"stage": stage, "state": state})

        async def produce():
            async with send:
                try:
                    report = await run_in_threadpool(run, publish)
                except HTTPException as error:
                    await send.send({"error": error.detail})
                except Exception as error:
                    logger.error("Verification failed (%s).", type(error).__name__)
                    await send.send({"error": "The backend could not finish the investigation."})
                else:
                    await send.send({"stage": "report", "state": "complete", "report": report.model_dump(mode="json")})

        async with anyio.create_task_group() as group, receive:
            group.start_soon(produce)
            async for event in receive:
                yield json.dumps(event, ensure_ascii=False) + "\n"

    return StreamingResponse(events(), media_type="application/x-ndjson",
                             headers={"Cache-Control": "no-store"})


@app.get("/api/history", dependencies=auth)
def history():
    return [{"id": report.id, "created_at": report.created_at, "company": report.job.company,
             "title": report.job.title, "classification": report.classification,
             "risk": report.fraud_risk_score, "mode": report.mode} for report in storage.history()]


@app.get("/api/reports/{report_id}", response_model=Report, dependencies=auth)
def report(report_id: str):
    found = storage.get(report_id)
    if not found:
        raise HTTPException(404, "Saved report not found.")
    return found


@app.delete("/api/history/{report_id}", dependencies=auth, status_code=204)
def remove(report_id: str):
    if not storage.delete(report_id):
        raise HTTPException(404, "Saved report not found.")

