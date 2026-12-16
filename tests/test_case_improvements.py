from concurrent.futures import ThreadPoolExecutor
from unittest.mock import patch

import pytest
from fastapi.testclient import TestClient

from backend import case_files, models, retrieval
from backend.employer_discovery import DiscoveryRequest, discover
from backend.investigation import InvestigationRequest, investigate
from backend.main import app
from scripts.phase5_evaluate import no_model
from scripts.phase6_images import render

TEXT = ("Company: Local Test Studio\nJob title: Screen Assistant\n"
        "Applicants must pay a registration fee before the interview.")


@pytest.fixture
def locally(tmp_path, monkeypatch):
    monkeypatch.setenv("JOBSHIELD_DB", str(tmp_path / "cases.sqlite3"))
    monkeypatch.setenv("JOBSHIELD_API_KEY", "local-case-test")
    monkeypatch.setattr(models, "chat", no_model)
    return {"X-API-Key": "local-case-test"}


def mk_report(kind=None):
    return investigate(InvestigationRequest(text=TEXT, input_review=(
        {"kind": kind, "original_text": TEXT + " before correction", "seconds": 1} if kind else None)))


@pytest.mark.parametrize("kind", [None, "image", "audio"])
def test_case_types_and_duplicate_guard(locally, kind):
    report = mk_report(kind)
    payload = {"report": ("report.json", report.model_dump_json())}
    with TestClient(app) as client:
        assert client.post("/api/cases", files=payload).status_code == 401
        first = client.post("/api/cases", files=payload, headers=locally)
        again = client.post("/api/cases", files=payload, headers=locally)
        assert first.json()["created"] and not again.json()["created"]
        assert first.json()["case"] == again.json()["case"]
        record = client.get("/api/cases", headers=locally).json()
        assert len(record) == 1 and record[0]["input_type"] == (kind or "text").capitalize()
        detail = client.get(f'/api/cases/{record[0]["id"]}', headers=locally).json()
        restored = detail["report"]
        assert restored["submitted"] == report.submitted.model_dump(mode="json")
        assert restored["extraction"]["job"]["company_name"] == "Local Test Studio"
        assert restored["verification"]["confirmed"] == 0
        assert restored["narration_token"] and not record[0]["has_media"]


def test_sqlite_unique_guard_across_threads(locally):
    report = mk_report()
    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(pool.map(lambda _: case_files.save_case(report), range(2)))
    assert sum(created for _, created in results) == 1
    assert results[0][0].id == results[1][0].id


def test_revision_history_and_consented_original_media(locally):
    report = mk_report("image")
    payload = {"report": ("report.json", report.model_dump_json()),
               "media": ("poster.png", render(TEXT, 20, "plain", False))}
    with TestClient(app) as client:
        assert client.post("/api/cases", files=payload, headers=locally).status_code == 422
        first = client.post("/api/cases", files=payload, headers=locally, data={"retain_media":"true"}).json()["case"]
        route = f'/api/cases/{first["id"]}'
        previous = client.get(route, headers=locally).json()["report"]
        media = client.get(f"{route}/media", headers=locally, params={"revision":1})
        assert media.content == payload["media"][1]
        rerun = client.post(f"{route}/reinvestigate", headers=locally, params={"revision":1}).json()
        assert rerun["revision"] == 2 and not rerun["has_media"]
        assert client.get(route, headers=locally, params={"revision": 1}).json()["report"] == previous
        assert len(client.get(route, headers=locally).json()["revisions"]) == 2
        assert client.delete(route, headers=locally).status_code == 204
        assert client.get(route, headers=locally).status_code == 404


def test_storage_error_keeps_investigation_available(locally, tmp_path, monkeypatch):
    monkeypatch.setenv("JOBSHIELD_DB", str(tmp_path / "absent-parent" / "private.sqlite3"))
    with TestClient(app) as client:
        response = client.post("/api/investigate", headers=locally, json={"text": TEXT})
        assert response.status_code == 200
        save = client.post("/api/cases", headers=locally, files={"report": ("report.json", response.content)})
        assert save.status_code == 503 and "Case storage is unavailable" in save.json()["detail"]
        assert "private.sqlite3" not in save.text


def test_case_does_not_sign_client_supplied_narration(locally):
    report = mk_report()
    report.narration = "Arbitrary client summary."
    with TestClient(app) as client:
        assert client.post("/api/cases", headers=locally,
                           files={"report": ("report.json", report.model_dump_json())}).status_code == 422


def test_discovery_consent_and_readable_evidence():
    with patch.object(retrieval.DDGSSearch, "search", return_value=["https://example.org/careers"]) as search:
        with pytest.raises(ValueError, match="Confirm"):
            discover(DiscoveryRequest(employer="Local Test Studio"))
        search.assert_not_called()
        with patch.object(retrieval, "fetch_job_page", return_value=(
            "https://example.org/careers", "2026-12-05T12:00:00Z", ("Local Test Studio", None, "Careers", [])
        )):
            discovered = discover(DiscoveryRequest(employer="Local Test Studio", confirmed=True))
        assert discovered.sources[0].excerpt == "Local Test Studio"
        assert "does not confirm the vacancy" in discovered.limitation


def test_limited_ocr_and_coverage_keep_missing_evidence_separate(locally):
    report = investigate(InvestigationRequest(text="Unclear.", input_review={
        "kind":"image", "original_text":"Unclear.", "seconds":1, "quality_limited":True}))
    assert report.decision.assessment == "Insufficient information"
    assert report.verification["percent"] == 0 and report.verification["applicable"] == 4
    assert "Image recognition was limited" in report.narration
