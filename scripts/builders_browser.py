"""Live browser regression for the Builders poster OCR path."""
from __future__ import annotations

import json
from pathlib import Path
from time import perf_counter

from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[1]
BASE = "http://127.0.0.1:8501"
IMAGE = ROOT / "data/evaluation/root-cause/builders-screenshot-561.png"
OUT = ROOT / "data/evaluation/root-cause/builders-browser-results.json"


def run():
    errors, failed = [], []
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(channel="msedge", headless=True)
        page = browser.new_page(viewport={"width": 1440, "height": 1100})
        page.on("pageerror", lambda error: errors.append(str(error)))
        page.on("console", lambda message: errors.append(message.text) if message.type == "error" else None)
        page.on("requestfailed", lambda request: failed.append(request.url))
        page.goto(BASE)
        page.get_by_role("button", name="New Investigation", exact=True).click()
        page.get_by_text("Image", exact=True).click()
        page.locator('input[type="file"]').set_input_files(str(IMAGE))
        page.get_by_role("button", name="Read image", exact=True).click()
        field = page.get_by_role("textbox", name="Review and correct extracted text", exact=True)
        field.wait_for(timeout=60000)
        started = perf_counter()
        page.screenshot(path=ROOT / "data/evaluation/root-cause/builders-browser-preview.png",
                        full_page=True, animations="disabled")
        result = {"seconds": round(perf_counter() - started, 3), "text": field.input_value(),
                  "quality_text": page.locator("text=OCR quality").all_inner_texts(),
                  "console_errors": errors, "failed_requests": failed}
        browser.close()
    OUT.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf8")
    print(json.dumps(result, ensure_ascii=False))


if __name__ == "__main__":
    run()
