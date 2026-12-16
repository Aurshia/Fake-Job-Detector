"""Replay the real SpaceX Greenhouse vacancy through Streamlit/Edge."""
from __future__ import annotations

import json
from pathlib import Path
from time import perf_counter
from playwright.sync_api import sync_playwright

from backend.structured_ats import retrieve

ROOT = Path(__file__).resolve().parents[1]
URL = "https://job-boards.greenhouse.io/spacex/jobs/8945991002"
OUT = ROOT / "data/evaluation/space-x"
OUT.mkdir(parents=True, exist_ok=True)
vacancy = retrieve(URL)
if not vacancy or not vacancy.ok:
    raise RuntimeError("The public Greenhouse vacancy could not be retrieved.")
advertisement = (f"Company: {vacancy.employer}\nJob title: {vacancy.title}\nLocation: "
                f"{'; '.join(vacancy.locations)}\n\n{vacancy.description}")
errors, failed, api_report = [], [], []
with sync_playwright() as pw:
    browser = pw.chromium.launch(channel="msedge", headless=True)
    page = browser.new_page(viewport={"width": 1440, "height": 1200})
    page.on("pageerror", lambda error: errors.append(str(error)))
    page.on("console", lambda message: errors.append(message.text) if message.type == "error" else None)
    page.on("requestfailed", lambda request: failed.append(request.url))
    def response_received(response):
        if response.url.endswith("/api/investigate/audit"):
            try:
                api_report.append(response.json())
            except Exception:
                pass
    page.on("response", response_received)
    started = perf_counter()
    page.goto("http://127.0.0.1:8501", wait_until="domcontentloaded")
    page.get_by_role("button", name="New Investigation", exact=True).click()
    page.get_by_role("textbox", name="Advertisement text", exact=True).fill(advertisement)
    page.get_by_role("textbox", name="Public job URL (optional)", exact=True).fill(URL)
    page.get_by_role("checkbox", name="Online investigation", exact=True).check(force=True)
    page.get_by_role("button", name="Investigate Job", exact=True).click()
    page.locator(".js-report-dashboard").wait_for(timeout=360_000)
    page.get_by_text("Official source evidence", exact=True).click()
    body = page.locator("body").inner_text()
    page.screenshot(path=str(OUT / "spacex-browser.png"), full_page=True, animations="disabled")
    result = {
        "url": URL, "advertisement_chars": len(advertisement),
        "assessment": page.locator(".js-trust-panel h3").inner_text(),
        "title_visible": "Aerodynamics Engineer (Starship)" in body,
        "company_visible": "SpaceX" in body,
        "official_vacancy_visible": "Official vacancy matched" in body,
        "user_supplied_url_distinction_visible": "no advertised application link" in body.casefold(),
        "save_case_visible": page.get_by_role("button", name="Save Case", exact=True).count() > 0,
        "listen_visible": page.get_by_role("button", name="Listen to Report", exact=True).count() > 0,
        "seconds": round(perf_counter() - started, 3),
        "screenshot": str(OUT / "spacex-browser.png"),
        "console_errors": errors, "failed_requests": failed,
        "api_report": api_report[-1] if api_report else None,
    }
    browser.close()
(OUT / "spacex-browser.json").write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
print(json.dumps(result, ensure_ascii=False, indent=2))
