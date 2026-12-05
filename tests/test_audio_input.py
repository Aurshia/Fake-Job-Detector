from io import BytesIO
from unittest.mock import Mock
import wave

from fastapi.testclient import TestClient
import pytest

from backend import audio_input, main
from backend.investigation import InputReview


def samples():
    file = BytesIO()
    with wave.open(file, "wb") as wav:
        wav.setparams((1, 2, 16000, 0, "NONE", "not compressed"))
        wav.writeframes(bytes(32000))
    return file.getvalue()


def test_audio_route_rejection_and_missing_dependency(monkeypatch):
    monkeypatch.setenv("JOBSHIELD_API_KEY", "test-audio")
    monkeypatch.setattr(audio_input, "model_ready", lambda: False)
    headers = {"X-API-Key": "test-audio"}
    with TestClient(main.app) as client:
        assert client.post("/api/media/audio", files={"file": ("not.wav", b"test")}).status_code == 401
        assert client.post("/api/media/audio", headers=headers,
                           files={"file": ("not.wav", b"test")}).status_code == 422
        assert client.post("/api/media/audio", headers=headers,
                           files={"file": ("voice.wav", samples())}).status_code == 422
        assert client.post("/api/media/audio", headers=headers, data={"authorized": "true"},
                           files={"file": ("voice.wav", samples())}).status_code == 503


def test_worker_crash_returns_service_error(monkeypatch):
    monkeypatch.setattr(audio_input, "model_ready", lambda: True)
    monkeypatch.setattr(audio_input.subprocess, "run", Mock(return_value=Mock(returncode=1)))
    with pytest.raises(RuntimeError, match="worker could not complete"):
        audio_input.audio_preview(samples())


def test_audio_segments_reference_original_transcript():
    valid = {"kind": "audio", "original_text": "Some words", "seconds": 2,
             "segments": [{"text": "Some", "start_time": 1, "end_time": 2, "start": 0, "end": 4}]}
    assert InputReview.model_validate(valid).segments[0].text == "Some"
    valid["segments"][0]["start"] = 1
    with pytest.raises(ValueError, match="original extracted text"):
        InputReview.model_validate(valid)
