"""Exercise the real Streamlit image workflow with the documented poster."""
from __future__ import annotations

import json
from pathlib import Path
from time import perf_counter

from playwright.sync_api import sync_playwright


ROOT = Path(__file__).resolve().parents[1]
BASE = "http://127.0.0.1:8501"
IMAGE = ROOT / "data/evaluation/root-cause/deloitte/ad2.jpg"
OUT = ROOT / "data/evaluation/root-cause/deloitte/browser-results.json"


def run():
    results, errors, failed = [], [], []
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(channel="msedge", headless=True)
        for online in (False, True):
            page = browser.new_page(viewport={"width": 1440, "height": 1220})
            page.on("pageerror", lambda error: errors.append(str(error)))
            page.on("console", lambda message: errors.append(message.text) if message.type == "error" else None)
            page.on("requestfailed", lambda request: failed.append(request.url))
            page.goto(BASE)
            page.get_by_role("button", name="New Investigation", exact=True).click()
            page.get_by_text("Image", exact=True).click()
            page.locator('input[type="file"]').set_input_files(str(IMAGE))
            page.get_by_role("button", name="Read image", exact=True).click()
            field = page.get_by_role("textbox", name="Review and correct extracted text", exact=True)
            field.wait_for(timeout=30000)
            online_box = page.get_by_role("checkbox", name="Online investigation", exact=True)
            if online_box.is_checked() != online:
                online_box.press("Space")
            started = perf_counter()
            page.get_by_role("button", name="Investigate Job", exact=True).click()
            dashboard = page.locator(".js-report-dashboard")
            dashboard.wait_for(timeout=180000)
            page.screenshot(path=ROOT / f"data/evaluation/root-cause/deloitte/frontend-{'online' if online else 'offline'}.png",
                            full_page=True, animations="disabled")
            results.append({"online": online, "seconds": round(perf_counter() - started, 3),
                            "text": field.input_value(), "assessment": dashboard.inner_text()[:2000]})
            page.close()
        browser.close()
    OUT.write_text(json.dumps({"results": results, "console_errors": errors, "failed_requests": failed},
                              ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps({"results": results, "console_errors": errors, "failed_requests": failed}, ensure_ascii=False))


if __name__ == "__main__":
    run()
