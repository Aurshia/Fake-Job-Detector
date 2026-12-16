"""Open every report expander in a saved real investigation through Edge."""
from __future__ import annotations

import json
from pathlib import Path
from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "data/evaluation/frontend-regression/expanders.png"


def run():
    errors, failed = [], []
    labels = [
        "What evidence is missing?", "Input text and corrections",
        "Investigator explanation and decision evidence", "Extracted job details",
        "Fraud indicator evidence", "Official source evidence",
    ]
    with sync_playwright() as pw:
        browser = pw.chromium.launch(channel="msedge", headless=True)
        page = browser.new_page(viewport={"width": 1440, "height": 1200})
        page.on("pageerror", lambda error: errors.append(str(error)))
        page.on("console", lambda message: errors.append(message.text) if message.type == "error" else None)
        page.on("requestfailed", lambda request: failed.append(request.url))
        page.goto("http://127.0.0.1:8501", wait_until="domcontentloaded")
        page.get_by_role("button", name="Case Files", exact=True).click()
        search = page.get_by_role("textbox", name="Search case number, employer or job title")
        search.fill("JS-B1ED439E")
        search.press("Enter")
        page.get_by_text("1 of", exact=False).wait_for(timeout=30_000)
        page.get_by_role("button", name="View case", exact=True).click()
        page.locator(".js-report-dashboard").wait_for(timeout=30_000)
        page.wait_for_timeout(3_000)
        opened = []
        for label in labels:
            loc = page.get_by_text(label, exact=True)
            if loc.count():
                loc.first.click()
                opened.append(label)
        page.screenshot(path=str(OUT), full_page=True, animations="disabled")
        body = page.locator("body").inner_text()
        optional = ["Employer discovery evidence"]
        result = {"opened": opened, "expected": labels, "optional_sections": optional,
                  "all_present": set(opened) == set(labels),
                  "dashboard": page.locator(".js-report-dashboard").count() == 1,
                  "key_error_visible": "KeyError" in body or "Traceback" in body,
                  "console_errors": errors, "failed_requests": failed, "screenshot": str(OUT)}
        browser.close()
    (OUT.parent / "expanders.json").write_text(json.dumps(result, indent=2), encoding="utf8")
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    run()
