"""Exercise one structured ATS investigation through the real Streamlit desk."""

import json
from pathlib import Path
from time import perf_counter

from playwright.sync_api import sync_playwright

from scripts.phase2_integration import downloaded

BASE = "http://127.0.0.1:8501"
TEXT = """Company: Reddit
Job title: Software Engineer, Ads
Location: Remote - United States
Job ID: 6469397
Responsibilities: Build backend services and collaborate with product and data teams.
Qualifications: Three years of software development experience in Python, Go or Scala.
Application URL: https://job-boards.greenhouse.io/reddit/jobs/6469397"""
URL = "https://job-boards.greenhouse.io/reddit/jobs/6469397"


def run():
    destination = Path("data/evaluation/ats-browser")
    destination.mkdir(parents=True, exist_ok=True)
    errors = []
    with sync_playwright() as runner:
        browser = runner.chromium.launch(channel="msedge", headless=True)
        page = browser.new_page(accept_downloads=True, viewport={"width": 1440, "height": 1100})
        page.on("pageerror", lambda error: errors.append(str(error)))
        page.on("console", lambda message: errors.append(message.text) if message.type == "error" else None)
        page.on("response", lambda response: errors.append({"status": response.status, "url": response.url})
                 if response.status >= 400 and "/api/" in response.url else None)
        start = perf_counter()
        page.goto(BASE)
        page.get_by_role("button", name="New Investigation", exact=True).click()
        page.get_by_role("textbox", name="Advertisement text").fill(TEXT)
        page.get_by_role("textbox", name="Public job URL (optional)").fill(URL)
        online = page.get_by_role("checkbox", name="Online investigation", exact=True)
        if not online.is_checked():
            online.press("Space")
        page.get_by_role("button", name="Investigate Job", exact=True).click()
        page.locator(".js-trust-panel").wait_for(timeout=180000)
        report = downloaded(page, "Export Report")
        screenshot = destination / "greenhouse-investigation.png"
        page.locator(".js-report-dashboard").evaluate("(el) => el.scrollIntoView({block:'start'})")
        page.screenshot(path=screenshot, full_page=True, animations="disabled")
        result = {"seconds": round(perf_counter() - start, 3),
                  "assessment": report["decision"]["assessment"],
                  "vacancy_status": report["source"]["vacancy_status"],
                  "source_platform": report["source"]["online"]["sources"][0].get("platform"),
                  "queries": len(report["source"]["online"]["queries"]),
                  "screenshot": str(screenshot), "browser_errors": errors}
        (destination / "result.json").write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
        print(json.dumps(result, ensure_ascii=False))
        browser.close()


if __name__ == "__main__":
    run()
