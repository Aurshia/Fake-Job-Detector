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


def test_browser_shell_is_not_reported_as_reliable_advertisement_text():
    data = open("data/evaluation/improvements-screenshots/image-preview.png", "rb").read()
    preview = image_preview(data)
    assert preview.quality == "limited"
    assert any("interface text" in reason for reason in preview.quality_reasons)
    assert preview.warnings


def test_quality_gate_exposes_corrupted_crop():
    from io import BytesIO
    from PIL import Image
    source = Image.open("data/evaluation/improvements-screenshots/image-preview.png")
    cropped = BytesIO()
    source.crop((118, 606, 402, 1005)).save(cropped, format="PNG")
    preview = image_preview(cropped.getvalue())
    assert preview.quality in {"limited", "unreadable"}
    assert preview.quality_reasons


def test_limited_ocr_cannot_receive_reassuring_decision(monkeypatch):
    monkeypatch.setattr(models, "chat", no_model)
    from backend.investigation import InvestigationRequest, investigate
    text = "We're Hiring\nOnline Tutors Needed\nVirtual Achievers is Hiring"
    request = InvestigationRequest(text=text,
        input_review={"kind": "image", "original_text": text, "seconds": 1,
                      "quality_limited": True})
    report = investigate(request)
    assert report.decision.assessment not in {"Low observed risk", "Verified vacancy"}


def test_colour_line_ocr_recovers_builders_critical_fields():
    from pathlib import Path
    data = Path("data/evaluation/root-cause/builders-screenshot-561.png").read_bytes()
    preview = image_preview(data)
    text = preview.text.casefold()
    assert preview.strategy.startswith("colour line segmentation")
    assert preview.quality == "readable"
    assert "store assistants" in text
    assert "ability to cope in busy work environment" in text
    assert "20 december 2020" in text
    assert "builderswarehousejobs@gmail.com" in text
