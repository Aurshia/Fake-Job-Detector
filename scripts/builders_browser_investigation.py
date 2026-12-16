"""Exercise the complete Builders image -> OCR -> online investigation UI."""
from __future__ import annotations

import json
from pathlib import Path
from time import perf_counter

from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[1]
BASE = "http://127.0.0.1:8501"
IMAGE = ROOT / "data/evaluation/root-cause/builders-screenshot-561.png"
OUT = ROOT / "data/evaluation/root-cause/builders-browser-investigation.json"
SHOT = ROOT / "data/evaluation/root-cause/builders-browser-investigation.png"


def run():
    errors, failed = [], []
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(channel="msedge", headless=True)
        page = browser.new_page(viewport={"width": 1440, "height": 1200})
        page.on("pageerror", lambda error: errors.append(str(error)))
        page.on("console", lambda message: errors.append(message.text) if message.type == "error" else None)
        page.on("requestfailed", lambda request: failed.append(request.url))
        started = perf_counter()
        page.goto(BASE, wait_until="domcontentloaded")
        page.get_by_role("button", name="New Investigation", exact=True).click()
        page.get_by_text("Image", exact=True).click()
        page.locator('input[type="file"]').set_input_files(str(IMAGE))
        page.get_by_role("button", name="Read image", exact=True).click()
        field = page.get_by_role("textbox", name="Review and correct extracted text", exact=True)
        field.wait_for(timeout=120_000)
        ocr_text = field.input_value()
        # Streamlit's custom checkbox label can intercept the hidden input;
        # force the accessible control click while still exercising the UI.
        page.get_by_role("checkbox", name="Online investigation", exact=True).check(force=True)
        page.get_by_role("button", name="Investigate Job", exact=True).click()
        report = page.locator(".js-report-dashboard")
        report.wait_for(timeout=300_000)
        page.screenshot(path=str(SHOT), full_page=True, animations="disabled")
        body = page.locator("body").inner_text()
        result = {
            "seconds": round(perf_counter() - started, 3),
            "ocr_text": ocr_text,
            "report_text": report.inner_text(),
            "body_excerpt": body[-6000:],
            "screenshot": str(SHOT),
            "console_errors": errors,
            "failed_requests": failed,
        }
        browser.close()
    OUT.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(result, ensure_ascii=False))


if __name__ == "__main__":
    run()
