"""Live frontend regression checks for text, image and audio report rendering.

This deliberately uses the real Streamlit page and local backend.  It does not
stub model or HTTP responses.  The image fixture is the user's retained
Concentrix Data Entry screenshot in OneDrive; it is copied only to the evidence
directory by this test run.
"""
from __future__ import annotations

import json
import shutil
from pathlib import Path
from time import perf_counter

from playwright.sync_api import expect, sync_playwright

ROOT = Path(__file__).resolve().parents[1]
BASE = "http://127.0.0.1:8501"
CONCENTRIX = Path(r"C:\Users\USER\OneDrive\Pictures\Screenshots\Screenshot (563).png")
OUT_DIR = ROOT / "data/evaluation/frontend-regression"

TEXT = (
    "Position: Parcel Processing Assistant\n"
    "Work from home receiving packages and forwarding them to addresses supplied by the coordinator.\n"
    "The coordinator will send a company cheque for equipment and asks you to transfer the remaining amount.\n"
    "Contact only the recruiter on Telegram; no employer website is provided."
)


def _common(page, errors, failed):
    page.on("pageerror", lambda error: errors.append(str(error)))
    page.on("console", lambda message: errors.append(message.text) if message.type == "error" else None)
    page.on("requestfailed", lambda request: failed.append(request.url))


def _new_text(page):
    page.goto(BASE, wait_until="domcontentloaded")
    page.get_by_role("button", name="New Investigation", exact=True).click()
    page.get_by_role("textbox", name="Advertisement text", exact=True).fill(TEXT)


def _wait_report(page):
    dashboard = page.locator(".js-report-dashboard")
    dashboard.wait_for(timeout=300_000)
    return dashboard


def _actions(page, name, out_dir):
    dashboard = page.locator(".js-report-dashboard")
    assessment = page.locator(".js-trust-panel h3").inner_text()
    page.get_by_text("Fraud indicator evidence", exact=True).click()
    page.get_by_text("Detected fraud indicators", exact=True).wait_for()
    indicators_text = page.locator("body").inner_text()
    save_button = page.get_by_role("button", name="Save Case", exact=True)
    saved = False
    duplicate = False
    if save_button.count():
        save_button.click()
        page.get_by_text("Saved to Case Files", exact=False).wait_for(timeout=30_000)
        saved = True
        # A rerun must not create a second revision for the same investigation.
        if page.get_by_role("button", name="Save Case", exact=True).count():
            page.get_by_role("button", name="Save Case", exact=True).click()
            page.get_by_text("Already saved in Case Files", exact=False).wait_for(timeout=30_000)
            duplicate = True
    listened = False
    listen = page.get_by_role("button", name="Listen to Report", exact=True)
    if listen.count():
        listen.click()
        page.locator("audio").wait_for(timeout=90_000)
        listened = True
    screenshot = out_dir / f"{name}.png"
    page.screenshot(path=str(screenshot), full_page=True, animations="disabled")
    return {
        "assessment": assessment,
        "fraud_indicators_visible": "Detected fraud indicators" in indicators_text,
        "contextual_concerns_visible": "Contextual concerns requiring verification" in indicators_text,
        "save_case": saved,
        "duplicate_save_prevented": duplicate,
        "listen_to_report": listened,
        "screenshot": str(screenshot),
    }


def run():
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    if not CONCENTRIX.exists():
        raise FileNotFoundError(f"The original Concentrix screenshot was not found: {CONCENTRIX}")
    copied = OUT_DIR / "concentrix-original.png"
    shutil.copy2(CONCENTRIX, copied)
    errors, failed, rows = [], [], {}
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(channel="msedge", headless=True)
        page = browser.new_page(viewport={"width": 1440, "height": 1200}, accept_downloads=True)
        _common(page, errors, failed)

        started = perf_counter()
        _new_text(page)
        page.get_by_role("button", name="Investigate Job", exact=True).click()
        _wait_report(page)
        rows["text"] = {**_actions(page, "text", OUT_DIR), "seconds": round(perf_counter() - started, 3)}

        started = perf_counter()
        page.goto(BASE, wait_until="domcontentloaded")
        page.get_by_role("button", name="New Investigation", exact=True).click()
        page.get_by_text("Image", exact=True).click()
        page.locator('input[type="file"]').set_input_files(str(copied))
        page.get_by_role("button", name="Read image", exact=True).click()
        field = page.get_by_role("textbox", name="Review and correct extracted text", exact=True)
        field.wait_for(timeout=120_000)
        ocr_text = field.input_value()
        page.get_by_role("checkbox", name="Online investigation", exact=True).check(force=True)
        page.get_by_role("button", name="Investigate Job", exact=True).click()
        _wait_report(page)
        rows["image_concentrix"] = {**_actions(page, "image-concentrix", OUT_DIR),
                                    "ocr_text": ocr_text,
                                    "ocr_chars": len(ocr_text),
                                    "seconds": round(perf_counter() - started, 3)}

        started = perf_counter()
        page.goto(BASE, wait_until="domcontentloaded")
        page.get_by_role("button", name="New Investigation", exact=True).click()
        page.get_by_text("Audio", exact=True).click()
        audio = ROOT / "data/evaluation/phase7-audio/fee.wav"
        page.locator('input[type="file"]').set_input_files(str(audio))
        transcribe = page.get_by_role("button", name="Transcribe audio", exact=True)
        transcribe.wait_for(timeout=30_000)
        # The uploader triggers a Streamlit rerun; wait for the post-upload
        # state rather than racing the disabled button on the first render.
        expect(transcribe).to_be_enabled(timeout=30_000)
        transcribe.click()
        field = page.get_by_role("textbox", name="Review and correct extracted text", exact=True)
        field.wait_for(timeout=120_000)
        page.get_by_role("button", name="Investigate Job", exact=True).click()
        _wait_report(page)
        rows["audio"] = {**_actions(page, "audio", OUT_DIR), "seconds": round(perf_counter() - started, 3)}
        browser.close()
    result = {"rows": rows, "console_errors": errors, "failed_requests": failed,
              "original_image": str(CONCENTRIX), "copied_fixture": str(copied)}
    (OUT_DIR / "frontend_regression.json").write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    run()
