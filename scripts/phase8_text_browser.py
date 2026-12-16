"""Recheck four representative text scenarios through the final Desk."""

import json
from pathlib import Path
from time import perf_counter

from playwright.sync_api import sync_playwright

from scripts.phase2_integration import downloaded
from scripts.phase4_integration import AMAZON_TEXT, AMAZON_URL

CASES = [
    ("official", AMAZON_TEXT, AMAZON_URL, "Verified vacancy — low observed risk"),
    ("payment", "Company: Fictional Agency\nJob title: Store Assistant\n"
     "Applicants must pay a registration fee before the interview.", "", "High fraud risk"),
    ("polished-unknown", "Company: Alder Valley Technical Services\nJob title: Quality Assistant\n"
     "Location: Lahore\nResponsibilities: Reconcile incoming test records and document issues in the weekly register.\n"
     "Qualifications: Familiarity with audits and technical records is preferred. The team will review applicants.",
     "", "Unverified"),
    ("copied-altered", AMAZON_TEXT.replace(AMAZON_URL, "https://www.amazno.jobs/en/jobs/10601162"),
     AMAZON_URL, "High fraud risk"),
]
ROOT = Path("data/evaluation")


def run():
    shots = ROOT / "phase8-text-screenshots"
    shots.mkdir(exist_ok=True)
    records = []
    with sync_playwright() as driver:
        browser = driver.chromium.launch(
            executable_path="C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe", headless=True)
        page = browser.new_page(accept_downloads=True, viewport={"width": 1440, "height": 1220})
        errors = []
        page.on("pageerror", lambda error: errors.append(str(error)))
        page.on("console", lambda error: errors.append(error.text) if error.type == "error" else None)
        page.on("requestfailed", lambda request: errors.append(request.url))
        page.on("response", lambda response: errors.append(response.status) if response.status >= 400 else None)
        page.goto("http://127.0.0.1:8765")
        page.get_by_role("button", name="New Investigation", exact=True).click()
        for name, text, source, expected in CASES:
            page.get_by_role("textbox", name="Advertisement text").fill(text)
            page.get_by_role("textbox", name="Public job URL (optional)").fill(source)
            online = page.get_by_role("checkbox", name="Online investigation", exact=True)
            if online.is_checked() != bool(source):
                online.press("Space")
            start = perf_counter()
            page.get_by_role("button", name="Investigate Job", exact=True).click()
            page.locator(".js-trust-panel").get_by_role("heading", name=expected, exact=True).wait_for(timeout=180000)
            report = downloaded(page, "Export Report")
            assert report["extraction"]["input_chars"] == len(text)
            assert report["decision"]["assessment"] == expected, (name, report["decision"])
            if name.startswith("copied"):
                assert report["source"]["vacancy_status"] == "Official vacancy matched"
                assert report["application_channel"] == "conflicting"
                assert report["decision"]["rule"] == "advertised_impersonation_domain"
            screenshot = shots / f"{name}.png"
            page.locator(".js-report-dashboard").evaluate("(el) => el.scrollIntoView({block:'start'})")
            page.screenshot(path=screenshot, full_page=True, animations="disabled")
            records.append({"name": name, "seconds": round(perf_counter() - start, 3), "report": report,
                            "screenshot": str(screenshot)})
            (ROOT / "phase8-text-browser.json").write_text(json.dumps({"cases": records, "errors": errors},
                                                             ensure_ascii=False, indent=2), encoding="utf8")
            print(name, expected, records[-1]["seconds"], flush=True)
        assert not errors, errors
    print("Four final text browser scenarios passed.", flush=True)


if __name__ == "__main__":
    run()
