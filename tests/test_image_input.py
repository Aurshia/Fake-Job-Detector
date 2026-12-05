from unittest.mock import Mock

import pytest
from fastapi.testclient import TestClient

from backend import main, models, retrieval
from backend.image_input import image_preview, load_image
from scripts.phase6_images import AD, URL, render
from scripts.phase5_evaluate import no_model


def test_bad_image_is_rejected_before_ocr():
    with pytest.raises(ValueError, match="PNG or JPEG"):
        load_image(b"not an image")
    with pytest.raises(ValueError, match="PNG or JPEG"):
        load_image(render("", 20, "bmp", False))


def test_missing_english_engine(monkeypatch):
    monkeypatch.setattr("backend.image_input.ocr_status", lambda required: {"state": "missing"})
    with pytest.raises(RuntimeError, match="English OCR is unavailable"):
        image_preview(render(AD, 20, "plain", False))


def test_media_api_guards_and_preserves_reviewed_text(monkeypatch):
    monkeypatch.setenv("JOBSHIELD_API_KEY", "test-media")
    monkeypatch.setattr(models, "chat", no_model)
    fetch = Mock(side_effect=AssertionError("Unconfirmed media must never fetch."))
    monkeypatch.setattr(retrieval, "fetch_job_page", fetch)
    with TestClient(main.app) as client:
        headers = {"X-API-Key": "test-media"}
        assert client.post("/api/media/image", files={"file": ("x.png", b"bad")}).status_code == 401
        assert client.post("/api/media/image", headers=headers,
                           files={"file": ("x.png", b"bad")}).status_code == 422
        body = {"text": AD, "input_review": {"kind": "image", "original_text": "uncorrected", "seconds": 1}}
        denied = client.post("/api/investigate", headers=headers, json=body | {"job_url": URL})
        assert denied.status_code == 422
        report = client.post("/api/investigate", headers=headers, json=body).json()
        assert report["extraction"]["job"]["application_urls"] == [URL]
        assert report["input_review"]["original_text"] == "uncorrected"
        assert report["corrected_text"] == AD and report["source"]["page"] is None
    fetch.assert_not_called()


def test_confirmed_target_uses_normal_source_retrieval(monkeypatch):
    monkeypatch.setenv("JOBSHIELD_API_KEY", "test-media")
    monkeypatch.setattr(models, "chat", no_model)
    fetch = Mock(side_effect=ValueError("URL resolves to a non-public address."))
    monkeypatch.setattr(retrieval, "fetch_job_page", fetch)
    body = {"text": AD, "input_review": {"kind": "image", "original_text": AD, "seconds": 1,
                                        "source_confirmed": True}, "job_url": URL}
    with TestClient(main.app) as client:
        response = client.post("/api/investigate", headers={"X-API-Key": "test-media"}, json=body)
        assert response.status_code == 200
        assert response.json()["source"]["vacancy_status"] == "Verification unavailable"
    fetch.assert_called_once_with(URL)
