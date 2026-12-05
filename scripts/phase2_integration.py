"""Exercise the live local Phase 2 FastAPI and Streamlit entry points."""

import argparse
import json
from pathlib import Path
from time import perf_counter
from urllib.parse import urlsplit

import httpx
from dotenv import dotenv_values

from backend.content_risk import Assessment
from backend.job_extraction import ExtractionResult
from frontend.content_risk_view import CATEGORIES, CERTAINTY, METHODS
from frontend.extraction_view import FIELDS
from scripts.phase2_evaluate import load_cases


def assert_assessment(case, result):
    parsed = Assessment.model_validate(result)
    assert parsed.analysis_status == "complete" and parsed.model_attempts > 0
    assert parsed.input_chars == len(case["text"]) and parsed.vacancy_authenticity == "unverified"
    assert parsed.content_risk == case["risk"]
    for certainty, expected in (("confirmed_in_text", "confirmed"), ("uncertain", "uncertain")):
        assert {item.category for item in parsed.indicators if item.certainty == certainty} == set(case[expected])
    for item in parsed.indicators:
        for quote in item.evidence:
            assert case["text"][quote.start:quote.end] == quote.excerpt


def exercise_api(base, cases):
    headers = {"X-API-Key": dotenv_values(".env")["JOBSHIELD_API_KEY"]}
    with httpx.Client(base_url=base, timeout=300, trust_env=False) as client:
        assert client.get("/api/health").json() == {"status": "ok"}
        readiness = client.get("/api/models/status", headers=headers).json()
        assert readiness["ollama"] and readiness["llm"] == "qwen2.5:3b-instruct"
        schema = client.get("/openapi.json").json()
        route = "/api/assess-content"
        assert schema["components"]["schemas"]["Assessment"]["properties"]["vacancy_authenticity"]["const"] == "unverified"
        assert route in schema["paths"] and "/api/extract" in schema["paths"]
        probes = [
            ("no_key", {}, {"text": cases[0]["text"]}, 401),
            ("invalid_key", {"X-API-Key": "qa-invalid-key"}, {"text": cases[0]["text"]}, 401),
            ("blank", headers, {"text": " "}, 422),
            ("wrong_type", headers, {"text": []}, 422),
            ("over_limit", headers, {"text": "x" * 24_001}, 422),
            ("unsupported_mode", headers, {"text": "Job ad", "mode": "online"}, 422),
        ]
        statuses = {}
        for name, key, body, expected in probes:
            statuses[name] = client.post(route, headers=key, json=body).status_code
            assert statuses[name] == expected
        responses = {}
        for case in cases:
            start = perf_counter()
            response = client.post(route, headers=headers, json={"text": case["text"]})
            seconds = perf_counter() - start
            response.raise_for_status()
            assert_assessment(case, response.json())
            responses[case["id"]] = {"status": response.status_code, "seconds": round(seconds, 3),
                                     "result": response.json()}
            print(f"HTTP {case['id']} {response.status_code}, {seconds:.3f}s", flush=True)
    return {"readiness": readiness, "status_codes": statuses, "cases": responses}


def downloaded(page, button):
    with page.expect_download() as file:
        page.get_by_role("button", name=button, exact=True).click()
    return json.loads(file.value.path().read_text(encoding="utf-8"))


def exercise_browser(base, cases, screenshots):
    from playwright.sync_api import sync_playwright

    screenshots.mkdir(parents=True, exist_ok=True)
    with sync_playwright() as playwright:
        edge = playwright.chromium.launch(headless=True, executable_path=(
            "C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe"
        ))
        page = edge.new_page(viewport={"width": 1440, "height": 1280}, accept_downloads=True)
        errors = {"console": [], "javascript": [], "failed_requests": [], "http": []}
        page.on("console", lambda msg: errors["console"].append(msg.text) if msg.type == "error" else None)
        page.on("pageerror", lambda err: errors["javascript"].append(str(err)))
        page.on("requestfailed", lambda req: errors["failed_requests"].append([req.url, req.failure]))
        page.on("response", lambda res: errors["http"].append([res.url, res.status]) if res.status >= 400 else None)
        page.goto(base)
        page.get_by_role("button", name="New Investigation", exact=True).click()
        field = page.get_by_role("textbox", name="Advertisement text")
        assess = page.get_by_role("button", name="Check content risk")
        extract = page.get_by_role("button", name="Extract job information", exact=True)
        assess.click()
        page.get_by_text("Paste the text of a job advertisement.", exact=True).wait_for()

        responses = {}
        for case in cases:
            field.fill(case["text"])
            start = perf_counter()
            assess.click()
            page.locator("dl.js-content-risk").get_by_text(case["risk"], exact=True).wait_for(timeout=240_000)
            page.get_by_role("button", name="Download content risk JSON").wait_for(timeout=240_000)
            seconds = perf_counter() - start
            result = downloaded(page, "Download content risk JSON")
            assert_assessment(case, result)
            panel = page.locator("dl.js-content-risk")
            assert panel.locator("dd").all_inner_texts() == [result["content_risk"], "Unverified"]
            for item in result["indicators"]:
                heading = page.get_by_role("heading", name=CATEGORIES[item["category"]], exact=True)
                indicator = heading.locator("xpath=ancestor::*[@data-testid='stVerticalBlock'][1]")
                metadata = " · ".join((item["severity"].capitalize(), CERTAINTY[item["certainty"]], METHODS[item["method"]]))
                assert indicator.get_by_text(metadata, exact=True).last.is_visible()
                assert indicator.get_by_text(item["explanation"], exact=True).last.is_visible()
                for quote in item["evidence"]:
                    assert indicator.get_by_text(quote["excerpt"], exact=True).last.is_visible()
            screenshot = screenshots / f'{case["id"].lower()}.png'
            page.screenshot(path=screenshot, full_page=True, animations="disabled")
            responses[case["id"]] = {"seconds": round(seconds, 3), "result": result, "screenshot": str(screenshot)}
            print(f"Browser {case['id']} matched API payload in {seconds:.3f}s", flush=True)

        # Analyze the same text with both actions, then check that a new submission replaces stale results.
        extract.click()
        page.get_by_role("button", name="Download extraction JSON").wait_for(timeout=240_000)
        assert page.get_by_role("heading", name="Content risk assessment").is_visible()
        same_ad = ExtractionResult.model_validate(downloaded(page, "Download extraction JSON"))
        assert same_ad.input_chars == len(cases[-1]["text"])
        microsoft = Path("data/evaluation/phase1-microsoft-input.txt").read_text(encoding="utf-8")
        field.fill(microsoft)
        extract.click()
        page.get_by_role("heading", name="Extracted job information").wait_for(timeout=240_000)
        panel = page.locator("dl.js-assessments").filter(has=page.get_by_text("Company name", exact=True))
        panel.get_by_text("Microsoft", exact=True).wait_for(timeout=240_000)
        assert page.get_by_role("heading", name="Content risk assessment").count() == 0
        extraction = downloaded(page, "Download extraction JSON")
        assert ExtractionResult.model_validate(extraction).status == "complete"
        assert extraction["job"]["company_name"] == "Microsoft"
        for field_name, label in FIELDS.items():
            value = extraction["job"][field_name]
            if isinstance(value, list):
                value = "\n".join(value)
            row = panel.locator("div.js-assessment").filter(has=page.get_by_text(label, exact=True))
            assert row.locator(".js-copy").inner_text() == (value or "Not found in the advertisement")
        microsoft_screenshot = screenshots / "microsoft-regression.png"
        page.screenshot(path=microsoft_screenshot, full_page=True, animations="disabled")
        page.set_viewport_size({"width": 390, "height": 844})
        assert page.locator('[data-testid="stMain"]').evaluate("(el) => el.scrollWidth === el.clientWidth")
        return {"cases": responses, "microsoft_extraction": extraction, "microsoft_screenshot": str(microsoft_screenshot),
                "same_ad_both_actions": True, "stale_result_removed": True, "blank_input": "visible validation",
                "mobile_viewport_width": 390, "browser_errors": errors}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--api", default="http://127.0.0.1:8766")
    parser.add_argument("--frontend", default="http://127.0.0.1:8765")
    parser.add_argument("--output", type=Path, default=Path("data/evaluation/phase2-integration.json"))
    parser.add_argument("--screenshots", type=Path, default=Path("data/evaluation/phase2-screenshots"))
    args = parser.parse_args()
    if any(urlsplit(url).hostname not in {"127.0.0.1", "localhost", "::1"} for url in (args.frontend, args.api)):
        parser.error("Use only local service addresses.")
    cases = [case for case in load_cases(Path("data/samples/phase2_development.jsonl"))
             if case["id"] in {"D02", "D03", "D07"}]
    report = {"api": exercise_api(args.api, cases)}
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")
    report["frontend"] = exercise_browser(args.frontend, cases, args.screenshots)
    report["status"] = "failed" if any(report["frontend"]["browser_errors"].values()) else "passed"
    args.output.write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"Integration {report['status']}. Receipt: {args.output}")
    if report["status"] != "passed":
        raise SystemExit(1)


if __name__ == "__main__":
    main()
