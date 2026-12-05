"""Run bounded local speech recognition in an isolated, serialized worker."""

import importlib.util
import json
import os
from pathlib import Path
import subprocess
import sys
from time import perf_counter

from pydantic import BaseModel, Field, ValidationError

from backend.inputs import MAX_BYTES, MAX_TEXT
from backend.models import LLM_LOCK

ROOT = Path(__file__).resolve().parents[1]
MAX_DURATION = 90
SAMPLE_RATE = 16000


class AudioSegment(BaseModel):
    start_time: float = Field(ge=0, le=MAX_DURATION)
    end_time: float = Field(ge=0, le=MAX_DURATION)
    start: int = Field(ge=0, le=MAX_TEXT)
    end: int = Field(ge=0, le=MAX_TEXT)
    text: str = Field(min_length=1, max_length=MAX_TEXT)


class AudioPreview(BaseModel):
    text: str
    segments: list[AudioSegment]
    duration: float
    seconds: float
    model: str
    warnings: list[str]


def model_path():
    configured = os.getenv("JOBSHIELD_WHISPER_DIR", "")
    default = ROOT / "models" / "whisper-tiny-en"
    return (ROOT / configured).resolve() if configured else default


def model_ready():
    if any(importlib.util.find_spec(package) is None for package in ("av", "faster_whisper", "ctranslate2")):
        return False
    folder = model_path()
    return all((folder / name).is_file() for name in ("model.bin", "config.json", "tokenizer.json"))


def audio_format(content):
    if content[:4] == b"RIFF" and content[8:12] == b"WAVE":
        return "wav"
    if content.startswith(b"ID3") or (len(content) >= 2 and content[0] == 255 and content[1] & 224 == 224):
        return "mp3"
    if content.startswith(b"OggS"):
        return "ogg"
    if content.startswith(b"fLaC"):
        return "flac"
    if content[4:8] == b"ftyp":
        return "mov"
    raise ValueError("Upload a readable WAV, MP3, Ogg/Opus, FLAC or M4A audio file.")


def audio_preview(content):
    started = perf_counter()
    if not content or len(content) > MAX_BYTES:
        raise ValueError("Use an audio file between 1 byte and 8 MiB.")
    audio_format(content)
    if not model_ready():
        raise RuntimeError("Local speech recognition is unavailable. Install the speech dependencies and Whisper Tiny English.")
    with LLM_LOCK:
        try:
            result = subprocess.run(
                [sys.executable, "-m", "backend.audio_worker", str(model_path())],
                input=content, capture_output=True, cwd=ROOT, timeout=95,
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
            )
        except (OSError, subprocess.TimeoutExpired) as error:
            raise RuntimeError("Local speech recognition failed or exceeded its time limit.") from error
    if result.returncode == 2:
        detail = result.stdout.decode("utf-8", errors="replace").strip()
        raise ValueError(detail or "The audio could not be decoded.")
    if result.returncode:
        raise RuntimeError("The local speech recognition worker could not complete.")
    try:
        data = json.loads(result.stdout)
        return AudioPreview.model_validate(data | {"seconds": round(perf_counter() - started, 3)})
    except (ValueError, TypeError, ValidationError) as error:
        raise RuntimeError("The local speech worker returned an unreadable result.") from error
