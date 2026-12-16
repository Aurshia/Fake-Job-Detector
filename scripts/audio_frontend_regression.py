"""Exercise the live Audio -> investigation -> report controls once."""
from __future__ import annotations

import json
from pathlib import Path
from time import perf_counter

from playwright.sync_api import expect, sync_playwright

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "data/evaluation/frontend-regression/audio-controls.png"
BASE = "http://127.0.0.1:8501"


def run():
    errors, failed = [], []
    with sync_playwright() as pw:
        browser = pw.chromium.launch(channel="msedge", headless=True)
        page = browser.new_page(viewport={"width": 1440, "height": 1200})
        page.on("pageerror", lambda error: errors.append(str(error)))
        page.on("console", lambda message: errors.append(message.text) if message.type == "error" else None)
        page.on("requestfailed", lambda request: failed.append(request.url))
        started = perf_counter()
        page.goto(BASE, wait_until="domcontentloaded")
        page.get_by_role("button", name="New Investigation", exact=True).click()
        page.get_by_text("Audio", exact=True).click()
        page.locator('input[type="file"]').set_input_files(str(ROOT / "data/evaluation/phase7-audio/fee.wav"))
        page.get_by_role("checkbox").first.check(force=True)
        transcribe = page.get_by_role("button", name="Transcribe audio", exact=True)
        expect(transcribe).to_be_enabled(timeout=30_000)
        transcribe.click()
        field = page.get_by_role("textbox", name="Review and correct extracted text", exact=True)
        field.wait_for(timeout=120_000)
        page.get_by_role("button", name="Investigate Job", exact=True).click()
        dashboard = page.locator(".js-report-dashboard")
        dashboard.wait_for(timeout=300_000)
        assessment = page.locator(".js-trust-panel h3").inner_text()
        page.get_by_role("button", name="Save Case", exact=True).click()
        page.get_by_text("Saved to Case Files", exact=False).wait_for(timeout=30_000)
        page.get_by_role("button", name="Listen to Report", exact=True).click()
        page.locator("audio").wait_for(timeout=90_000)
        page.screenshot(path=str(OUT), full_page=True, animations="disabled")
        result = {"assessment": assessment, "transcript_chars": len(field.input_value()),
                  "saved": "Saved to Case Files" in page.locator("body").inner_text(),
                  "spoken_audio": page.locator("audio").count() > 0,
                  "seconds": round(perf_counter() - started, 3), "screenshot": str(OUT),
                  "console_errors": errors, "failed_requests": failed}
        browser.close()
    (OUT.parent / "audio_controls.json").write_text(json.dumps(result, indent=2), encoding="utf-8")
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    run()
