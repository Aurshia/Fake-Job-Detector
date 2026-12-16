"""Verify the contextual fusion assessment is visible in the real Streamlit desk."""
from __future__ import annotations

import json
from pathlib import Path
from time import perf_counter
from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[1]
TEXT = ("Position: Parcel Processing Assistant\nWork from home receiving packages and forwarding them to addresses supplied by the coordinator. "
        "The coordinator will send a company cheque for equipment and asks you to transfer the remaining amount to a shipping partner. "
        "Contact only the recruiter on Telegram; the employer website is not provided.")


def main():
    errors, failed = [], []
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(channel="msedge", headless=True)
        page = browser.new_page(viewport={"width": 1440, "height": 1200})
        page.on("pageerror", lambda error: errors.append(str(error)))
        page.on("console", lambda message: errors.append(message.text) if message.type == "error" else None)
        page.on("requestfailed", lambda request: failed.append(request.url))
        started = perf_counter()
        page.goto("http://127.0.0.1:8501", wait_until="domcontentloaded")
        page.get_by_role("button", name="New Investigation", exact=True).click()
        page.get_by_role("textbox", name="Advertisement text", exact=True).fill(TEXT)
        page.get_by_role("button", name="Investigate Job", exact=True).click()
        page.locator(".js-report-dashboard").wait_for(timeout=300000)
        assessment = page.locator(".js-trust-panel h3").inner_text()
        page.get_by_text("Fraud indicator evidence", exact=True).click()
        page.get_by_text("Detected fraud indicators", exact=True).wait_for()
        page.wait_for_timeout(2000)
        concern_heading = page.get_by_text("Contextual concerns requiring verification", exact=True)
        contextual_visible = concern_heading.count() > 0
        if contextual_visible:
            concern_heading.last.scroll_into_view_if_needed()
            contextual_visible = concern_heading.last.is_visible()
        screenshot = ROOT / "data/evaluation/fraud-fusion/text-browser.png"
        page.screenshot(path=str(screenshot), full_page=True)
        browser.close()
    result = {"assessment": assessment, "contextual_visible": contextual_visible, "seconds": perf_counter() - started,
              "console_errors": errors, "failed_requests": failed, "screenshot": str(screenshot)}
    (ROOT / "data/evaluation/fraud-fusion/text_browser.json").write_text(json.dumps(result, indent=2), encoding="utf-8")
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
