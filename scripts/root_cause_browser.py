"""Run the Microsoft-shaped regression through the real Streamlit desk."""
from __future__ import annotations

import json
import sys
from pathlib import Path
from time import perf_counter

from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[1]
BASE = "http://127.0.0.1:8501"
URL = "https://jobs.careers.microsoft.com/global/en/job/200070285/Senior-Technical-Program-Manager"


def browser_run():
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    base = (ROOT / "data/evaluation/phase1-microsoft-input.txt").read_text(encoding="utf-8")
    text = ("Microsoft Careers\nSenior Technical Program Manager\nJob number\n200070285\n"
            "Date posted\nDecember 11, 2026\nLocation\nRedmond, Washington, United States\n"
            "Employment type\nFull-Time\nSalary\nUSD $119,800 - $261,000 per year\nCompany: Microsoft\n\n" + base)
    text = (text.replace("200066477", "200070285").replace("Dec 04, 2026", "December 11, 2026")
            .replace("Security Customer Experience Engineer", "Senior Technical Program Manager")
            .replace("Customer Experience Engineering", "Technical Program Management"))
    output = ROOT / "data/evaluation/root-cause"
    output.mkdir(parents=True, exist_ok=True)
    results = []
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(channel="msedge", headless=True)
        page = browser.new_page(viewport={"width": 1440, "height": 1100})
        if "--online-only" in sys.argv:
            modes = (True,)
        elif "--offline-only" in sys.argv:
            modes = (False,)
        else:
            modes = (False, True)
        for index, online in enumerate(modes, start=1):
            start = perf_counter()
            page.goto(BASE)
            page.get_by_role("button", name="New Investigation", exact=True).click()
            field = page.get_by_role("textbox", name="Advertisement text")
            field.wait_for(timeout=30000)
            field.fill(text)
            page.get_by_role("textbox", name="Public job URL (optional)").fill(URL)
            checkbox = page.get_by_role("checkbox", name="Online investigation", exact=True)
            if checkbox.is_checked() != online:
                checkbox.press("Space")
            page.get_by_role("button", name="Investigate Job", exact=True).click()
            page.get_by_role("button", name="Save Case", exact=True).wait_for(timeout=360000)
            export = page.get_by_role("button", name="Export Report", exact=True)
            with page.expect_download(timeout=30000) as download_info:
                export.click()
            report = json.loads(Path(download_info.value.path()).read_text(encoding="utf-8"))
            shot = output / f"frontend-{index}-{'online' if online else 'offline'}.png"
            page.screenshot(path=shot, full_page=True)
            results.append({"online": online, "seconds": round(perf_counter() - start, 3),
                            "job": report["extraction"]["job"], "source": report["source"],
                            "assessment": report["decision"]["assessment"], "screenshot": str(shot)})
        browser.close()
    (output / "browser.json").write_text(json.dumps(results, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(results, ensure_ascii=False))


if __name__ == "__main__":
    browser_run()
