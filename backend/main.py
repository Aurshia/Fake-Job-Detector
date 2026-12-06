import ipaddress
import json
import logging
import os
import secrets
from typing import Annotated

import anyio
from dotenv import load_dotenv
from fastapi import Depends, FastAPI, File, Form, Header, HTTPException, UploadFile
from pydantic import BaseModel, ConfigDict, Field, ValidationError
from starlette.responses import JSONResponse, Response, StreamingResponse
from starlette.concurrency import run_in_threadpool

from backend import inputs, models, pipeline, retrieval, storage
from backend.audio_input import AudioPreview, audio_preview
from backend.content_risk import Assessment, assess_content
from backend.extraction import normalize_url
from backend.investigation import InvestigationReport, InvestigationRequest, investigate
from backend.image_input import ImagePreview, image_preview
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


@app.post("/api/extract", response_model=ExtractionResult, dependencies=auth)
def extract_advertisement(request: ExtractionRequest):
    return extract_job(request.text)


@app.post("/api/assess-content", response_model=Assessment, dependencies=auth)
def assess_advertisement(request: ExtractionRequest):
    return assess_content(request.text)


@app.post("/api/verify-source", response_model=SourceResult, dependencies=auth)
def verify_advertisement_source(request: SourceRequest):
    return verify_source(request.text, request.job_url, discover_sources=request.discover_sources)


@app.post("/api/investigate", response_model=InvestigationReport, dependencies=auth)
def investigate_advertisement(request: InvestigationRequest, stream: bool = False):
    if stream:
        return event_stream(lambda progress: investigate(request, progress=progress))
    return investigate(request)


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
async def read_image(file: UploadFile = File()):
    return await media_preview(file, image_preview)


@app.post("/api/media/audio", response_model=AudioPreview, dependencies=auth)
async def read_audio(file: UploadFile = File(), authorized: bool = Form(False)):
    if not authorized:
        raise HTTPException(422, "Confirm that you are authorized to submit this recording.")
    return await media_preview(file, audio_preview)


@app.get("/api/models/status", dependencies=auth)
def model_status():
    ocr = inputs.ocr_status()
    return {"ollama": models.ollama_ready(), "llm": models.OLLAMA_MODEL,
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

