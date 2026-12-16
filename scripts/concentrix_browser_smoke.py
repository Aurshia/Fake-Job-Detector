"""Live Edge smoke test for the retained Concentrix image."""
import json
from pathlib import Path
from time import perf_counter
from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[1]
IMAGE = ROOT / "data/evaluation/frontend-regression/concentrix-original.png"
OUT = ROOT / "data/evaluation/frontend-regression/concentrix-repair.png"
errors, failed = [], []
with sync_playwright() as pw:
    browser = pw.chromium.launch(channel="msedge", headless=True)
    page = browser.new_page(viewport={"width": 1440, "height": 1200})
    page.on("pageerror", lambda error: errors.append(str(error)))
    page.on("console", lambda message: errors.append(message.text) if message.type == "error" else None)
    page.on("requestfailed", lambda request: failed.append(request.url))
    started = perf_counter()
    page.goto("http://127.0.0.1:8501", wait_until="domcontentloaded")
    page.get_by_role("button", name="New Investigation", exact=True).click()
    page.get_by_text("Image", exact=True).click()
    page.locator('input[type="file"]').set_input_files(str(IMAGE))
    page.get_by_role("button", name="Read image", exact=True).click()
    review = page.get_by_role("textbox", name="Review and correct extracted text", exact=True)
    review.wait_for(timeout=120_000)
    ocr = review.input_value()
    page.get_by_role("checkbox", name="Online investigation", exact=True).check(force=True)
    page.get_by_role("button", name="Investigate Job", exact=True).click()
    page.locator(".js-report-dashboard").wait_for(timeout=300_000)
    page.get_by_text("Fraud indicator evidence", exact=True).click()
    body = page.locator("body").inner_text()
    page.screenshot(path=str(OUT), full_page=True, animations="disabled")
    result = {"assessment": page.locator(".js-trust-panel h3").inner_text(),
              "title_visible": "Data Entry" in body,
              "concentrix_visible": "Concentrix" in body,
              "contextual_visible": "Contextual concerns requiring verification" in body,
              "save_case_visible": page.get_by_role("button", name="Save Case", exact=True).count() > 0,
              "listen_visible": page.get_by_role("button", name="Listen to Report", exact=True).count() > 0,
              "ocr_chars": len(ocr), "seconds": round(perf_counter() - started, 3),
              "screenshot": str(OUT), "console_errors": errors, "failed_requests": failed}
    browser.close()
Path(ROOT / "data/evaluation/frontend-regression/concentrix_browser.json").write_text(json.dumps(result, indent=2), encoding="utf-8")
print(json.dumps(result, indent=2))
