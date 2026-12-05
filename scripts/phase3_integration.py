"""Check the authenticated source endpoint and Investigation Desk with public employer URLs."""

import argparse
import json
from pathlib import Path
from time import perf_counter
from urllib.parse import urlsplit

import httpx
from dotenv import dotenv_values

from backend.source_verification import SourceResult

LIVE = (
    {
        "id": "amazon-vacancy",
        "url": "https://www.amazon.jobs/en/jobs/10601162/software-development-engineer",
        "text": "Company: Amazon.com Services LLC\nJob title: Software Development Engineer\nJob ID: 10601162",
        "expected": "Official vacancy matched",
        "format": "visible_text",
    },
    {
        "id": "unilever-vacancy",
        "url": "https://careers.unilever.com/en/job/colombo/tax-and-treasury-manager-foods-sri-lanka/34155/103820727648",
        "text": "Company: Unilever\nJob title: Tax & Treasury Manager, Foods Sri Lanka\nJob ID: R-1190986\nLocation: Colombo, Sri Lanka",
        "expected": "Official vacancy matched",
        "format": "job_posting",
    },
    {
        "id": "apple-removed",
        "url": "https://jobs.apple.com/en-us/details/200669112/software-development-engineer?team=APPST",
        "text": "Company: Apple\nJob title: Software Development Engineer\nJob ID: 200669112",
        "expected": "Verification unavailable",
    },
    {
        "id": "meezan-careers",
        "url": "https://www.meezanbank.com/careers",
        "text": "Company: Meezan Bank\nJob title: Branch Operations Trainee",
        "expected": "Verification unavailable",
    },
)


def live_api(base):
    headers = {"X-API-Key": dotenv_values(".env")["JOBSHIELD_API_KEY"]}
    route = "/api/verify-source"
    records = []
    with httpx.Client(base_url=base, trust_env=False, timeout=250) as client:
        readiness = client.get("/api/models/status", headers=headers).json()
        assert readiness["ollama"] and readiness["llm"] == "qwen2.5:3b-instruct"
        schema = client.get("/openapi.json").json()
        assert route in schema["paths"] and "/api/extract" in schema["paths"] and "/api/assess-content" in schema["paths"]
        probes = (
            ("no_key", {}, {"text": "Job advertisement"}, 401),
            ("invalid_key", {"X-API-Key": "invalid-audit"}, {"text": "Job advertisement"}, 401),
            ("blank_ad", headers, {"text": " "}, 422),
            ("oversized_url", headers, {"text": "Job", "job_url": "x" * 2049}, 422),
            ("unsupported_option", headers, {"text": "Job", "search": True}, 422),
        )
        statuses = {}
        for name, access, data, expected in probes:
            statuses[name] = client.post(route, headers=access, json=data).status_code
            assert statuses[name] == expected
        for case in LIVE:
            start = perf_counter()
            response = client.post(route, headers=headers, json={"text": case["text"], "job_url": case["url"]})
            wall = perf_counter() - start
            response.raise_for_status()
            result = SourceResult.model_validate(response.json())
            assert result.selected_url.value == case["url"]
            matched = result.vacancy_status == case["expected"]
            if "format" in case:
                matched = matched and bool(result.page and result.page.format == case["format"])
            records.append(case | {"http": response.status_code, "wall_seconds": round(wall, 3),
                                   "matched_expectation": matched, "result": response.json()})
            print(f'{case["id"]} {result.vacancy_status} ({wall:.3f}s, expected={matched})', flush=True)
    return {"status_codes": statuses, "cases": records}


def browser(base, screenshots, control):
    from playwright.sync_api import sync_playwright

    from scripts.phase2_integration import downloaded

    screenshots.mkdir(parents=True, exist_ok=True)
    with sync_playwright() as p:
        edge = p.chromium.launch(executable_path="C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe",
                                  headless=True)
        page = edge.new_page(viewport={"width": 1440, "height": 1230}, accept_downloads=True)
        errors = {"console": [], "page": [], "network": [], "http": []}
        page.on("console", lambda message: errors["console"].append(message.text) if message.type == "error" else None)
        page.on("pageerror", lambda error: errors["page"].append(str(error)))
        page.on("requestfailed", lambda request: errors["network"].append([request.url, request.failure]))
        page.on("response", lambda response: errors["http"].append([response.url, response.status])
                if response.status >= 400 else None)
        page.goto(base)
        page.get_by_role("button", name="New Investigation", exact=True).click()
        actions = ("Extract job information", "Check content risk", "Check official source")
        for name in actions:
            page.get_by_role("button", name=name, exact=True).wait_for(state="visible")
        verify = page.get_by_role("button", name=actions[2], exact=True)
        verify.click()
        page.get_by_text("Paste the text of a job advertisement.", exact=True).wait_for()
        page.get_by_role("textbox", name="Advertisement text").fill(control["text"])
        page.get_by_role("textbox", name="Public job URL (optional)").fill(control["url"])
        start = perf_counter()
        verify.click()
        page.get_by_role("heading", name="Official source verification", exact=True).wait_for(timeout=190_000)
        browser_seconds = round(perf_counter() - start, 3)
        data = downloaded(page, "Download source verification JSON")
        result = SourceResult.model_validate(data)
        assert result.selected_url.value == control["url"]
        assert result.vacancy_status == control["result"]["vacancy_status"]
        summary = page.locator("dl.js-sources")
        assert summary.get_by_text(result.claimed_employer, exact=True).is_visible()
        assert summary.get_by_text(result.vacancy_status, exact=True).is_visible()
        assert all(summary.get_by_text(label, exact=True).is_visible() for label in (
            "Claimed employer", "Employer domain status", "Selected URL status", "Contact email domain status", "Vacancy status"
        ))
        page.get_by_text("Retrieved evidence", exact=True).click()
        assert page.locator("details[open]").get_by_text(result.page.job_id, exact=True).is_visible()
        screenshot = screenshots / "official-vacancy.png"
        page.screenshot(path=screenshot, full_page=True, animations="disabled")
        page.get_by_role("button", name=actions[0], exact=True).click()
        page.get_by_role("heading", name="Extracted job information").wait_for(timeout=190_000)
        assert page.get_by_role("heading", name="Official source verification", exact=True).is_visible()
        page.get_by_role("textbox", name="Advertisement text").fill("Position: Archive Attendant\nLocation: Lahore")
        page.get_by_role("textbox", name="Public job URL (optional)").fill("")
        page.get_by_role("button", name=actions[1], exact=True).click()
        page.get_by_role("heading", name="Content risk assessment").wait_for(timeout=190_000)
        assert page.get_by_role("heading", name="Official source verification", exact=True).count() == 0
        page.set_viewport_size({"width": 390, "height": 844})
        assert page.locator('[data-testid="stMain"]').evaluate("(element) => element.scrollWidth === element.clientWidth")
        return {"seconds": browser_seconds, "result": data, "screenshot": str(screenshot), "errors": errors,
                "extraction_preserved": True, "content_risk_preserved": True, "stale_result_cleared": True,
                "width_checked": 390}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--api", default="http://127.0.0.1:8766")
    parser.add_argument("--frontend", default="http://127.0.0.1:8765")
    parser.add_argument("--output", type=Path, default=Path("data/evaluation/phase3-live-integration.json"))
    parser.add_argument("--screenshots", type=Path, default=Path("data/evaluation/phase3-screenshots"))
    parser.add_argument("--browser-only", action="store_true", help="Reuse the live API receipt to retry browser checks.")
    args = parser.parse_args()
    if any(urlsplit(value).hostname not in {"localhost", "127.0.0.1", "::1"} for value in (args.api, args.frontend)):
        parser.error("Use local FastAPI and Streamlit addresses.")
    args.output.parent.mkdir(parents=True, exist_ok=True)
    if args.browser_only:
        receipt = json.loads(args.output.read_text(encoding="utf-8"))
    else:
        receipt = {"api": live_api(args.api)}
        args.output.write_text(json.dumps(receipt, indent=2, ensure_ascii=False), encoding="utf-8")
    matching = [case for case in receipt["api"]["cases"] if case["result"]["vacancy_status"] == "Official vacancy matched"]
    assert matching, "A live matched vacancy is required for the browser evidence check."
    receipt["frontend"] = browser(args.frontend, args.screenshots, matching[0])
    receipt["status"] = "failed" if any(receipt["frontend"]["errors"].values()) else "passed"
    args.output.write_text(json.dumps(receipt, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f'Integration {receipt["status"]}. Receipt: {args.output}')
    if receipt["status"] != "passed":
        raise SystemExit(1)


if __name__ == "__main__":
    main()
