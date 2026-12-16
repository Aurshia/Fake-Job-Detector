"""Run current frontend image and audio workflows against the live backend."""
from __future__ import annotations

import json
from pathlib import Path
from time import perf_counter
from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[1]
BASE = "http://127.0.0.1:8501"
OUT = ROOT / "data/evaluation/fraud-fusion/media_browser.json"


def main():
    errors, failed, rows = [], [], {}
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(channel="msedge", headless=True)
        page = browser.new_page(viewport={"width": 1440, "height": 1200}, accept_downloads=True)
        page.on("pageerror", lambda error: errors.append(str(error)))
        page.on("console", lambda message: errors.append(message.text) if message.type == "error" else None)
        page.on("requestfailed", lambda request: failed.append(request.url))

        page.goto(BASE, wait_until="domcontentloaded")
        page.get_by_role("button", name="New Investigation", exact=True).click()
        page.get_by_text("Image", exact=True).click()
        page.locator('input[type="file"]').set_input_files(str(ROOT / "data/evaluation/root-cause/builders-screenshot-561.png"))
        started = perf_counter()
        page.get_by_role("button", name="Read image", exact=True).click()
        field = page.get_by_role("textbox", name="Review and correct extracted text", exact=True)
        field.wait_for(timeout=120000)
        ocr = field.input_value()
        page.get_by_role("button", name="Investigate Job", exact=True).click()
        page.locator(".js-report-dashboard").wait_for(timeout=300000)
        rows["image"] = {"seconds": perf_counter() - started, "ocr_chars": len(ocr),
                         "assessment": page.locator(".js-trust-panel h3").inner_text()}
        page.screenshot(path=str(ROOT / "data/evaluation/fraud-fusion/image-browser.png"), full_page=True)

        page.goto(BASE, wait_until="domcontentloaded")
        page.get_by_role("button", name="New Investigation", exact=True).click()
        page.get_by_text("Audio", exact=True).click()
        page.locator('input[type="file"]').set_input_files(str(ROOT / "data/evaluation/phase7-audio/fee.wav"))
        page.get_by_role("checkbox").first.check(force=True)
        started = perf_counter()
        page.get_by_role("button", name="Transcribe audio", exact=True).click()
        field = page.get_by_role("textbox", name="Review and correct extracted text", exact=True)
        field.wait_for(timeout=120000)
        transcript = field.input_value()
        page.get_by_role("button", name="Investigate Job", exact=True).click()
        page.locator(".js-report-dashboard").wait_for(timeout=300000)
        rows["audio"] = {"seconds": perf_counter() - started, "transcript_chars": len(transcript),
                         "assessment": page.locator(".js-trust-panel h3").inner_text()}
        page.screenshot(path=str(ROOT / "data/evaluation/fraud-fusion/audio-browser.png"), full_page=True)
        browser.close()
    receipt = {"rows": rows, "console_errors": errors, "failed_requests": failed}
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(receipt, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(receipt, indent=2))


if __name__ == "__main__":
    main()
