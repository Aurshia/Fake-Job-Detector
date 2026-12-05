import argparse
from pathlib import Path
import json
import re
from time import perf_counter

import httpx
from dotenv import dotenv_values
from playwright.sync_api import sync_playwright

from scripts.phase2_integration import downloaded
from scripts.phase6_images import ROOT, URL

OUTPUT = Path("data/evaluation/phase6-browser.json")


def run(qr_only=False):
    headers = {"X-API-Key": dotenv_values(".env")["JOBSHIELD_API_KEY"]}
    with httpx.Client(base_url="http://127.0.0.1:8766", headers=headers, timeout=30, trust_env=False) as client:
        probes = {
            "invalid": client.post("/api/media/image", files={"file": ("invalid.png", b"invalid")}).status_code,
            "oversize": client.post("/api/media/image", files={"file": ("large.png", b"x" * (8*2**20+1))}).status_code,
            "unsupported": client.post("/api/media/image", files={"file": ("x.png", (ROOT/"unsupported.png").read_bytes())}).status_code,
        }
        assert probes == {"invalid": 422, "oversize": 413, "unsupported": 422}
    record = json.loads(OUTPUT.read_text(encoding="utf8")) if qr_only else {"api_probes": probes, "cases": []}
    images = Path("data/evaluation/phase6-screenshots")
    images.mkdir(exist_ok=True)
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(
            executable_path="C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe", headless=True)
        errors, http_errors = [], []
        cases = [("clear-poster", "Unverified"), ("fee-chat", "High fraud risk"), ("qr-poster", "Unverified")]
        for name, assessment in (cases[-1:] if qr_only else cases):
            page = browser.new_page(accept_downloads=True, viewport={"width": 1440, "height": 1220})
            page.on("pageerror", lambda error: errors.append(str(error)))
            page.on("console", lambda error: errors.append(error.text) if error.type == "error" else None)
            page.on("requestfailed", lambda request: errors.append(request.url))
            page.on("response", lambda res: http_errors.append(res.status) if res.status >= 400 else None)
            page.goto("http://127.0.0.1:8765")
            page.get_by_role("button", name="New Investigation", exact=True).click()
            page.get_by_text("Image", exact=True).click()
            page.locator('input[type="file"]').set_input_files(str(ROOT / f"{name}.png"))
            page.get_by_role("button", name="Read image", exact=True).click()
            field = page.get_by_role("textbox", name="Review and correct extracted text", exact=True)
            field.wait_for(timeout=30000)
            original = field.input_value()
            corrected = original + "\nEmployment type: Full-time" if name == "clear-poster" else original
            if corrected != original:
                field.fill(corrected)
                field.press("Tab")
            if name == "qr-poster":
                page.get_by_text(URL, exact=True).first.wait_for()
                page.get_by_role("combobox", name="Decoded QR URL to verify").click()
                page.get_by_role("option", name=URL, exact=True).click()
                assert not page.get_by_role("checkbox", name="Confirm retrieval of this public URL").is_checked()
            start = perf_counter()
            page.get_by_role("button", name="Investigate Job", exact=True).click()
            summary = page.locator(".js-investigation")
            summary.get_by_text(assessment, exact=True).first.wait_for(timeout=180000)
            report = downloaded(page, "Download investigation JSON")
            assert report["source"]["page"] is None and not report["input_review"]["source_confirmed"]
            assert report["input_review"]["original_text"] == original and report["corrected_text"] == corrected
            path = images / f"{name}.png"
            summary.evaluate("(node) => node.scrollIntoView({block:'start'})")
            page.screenshot(path=path, full_page=True, animations="disabled")
            record["cases"].append({"id": name, "seconds": round(perf_counter()-start, 3),
                                    "screenshot": str(path), "report": report})
            OUTPUT.write_text(json.dumps(record, ensure_ascii=False, indent=2), encoding="utf8")
            print(name, assessment, record["cases"][-1]["seconds"], flush=True)
            page.close()
        assert not errors and not http_errors, (errors, http_errors)
    record["status"] = "passed"
    OUTPUT.write_text(json.dumps(record, ensure_ascii=False, indent=2), encoding="utf8")
    print("Three image workflows passed with actual OCR and local Qwen.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--qr-only", action="store_true")
    run(parser.parse_args().qr_only)
