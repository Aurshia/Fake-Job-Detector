"""Audit the live local Phase 4 API and rendered Investigation Desk."""

import argparse
import json
from pathlib import Path
from time import perf_counter

import httpx
from dotenv import dotenv_values

from backend.investigation import InvestigationReport, STAGE_LABELS
from scripts.phase2_integration import downloaded
from scripts.phase3_integration import LIVE

AMAZON_URL = LIVE[0]["url"]
APPLE_URL = LIVE[2]["url"]
AMAZON_TEXT = (
    LIVE[0]["text"] + "\n"
    "The role is in software development. The team works on cloud services. "
    "The job involves building software and working with other engineers on the development and operation of services.\n"
    f"Apply: {AMAZON_URL}"
)
PAYMENT_TEXT = AMAZON_TEXT + "\nApplicants must pay a registration fee before the interview."
INCOMPLETE = "Part-time assistant. Further details on the notice board."


def streamed(client, headers, body):
    started = perf_counter()
    events, arrivals = [], []
    with client.stream("POST", "/api/investigate", params={"stream": "true"}, headers=headers, json=body) as response:
        response.raise_for_status()
        assert "application/x-ndjson" in response.headers["content-type"]
        for line in response.iter_lines():
            if line:
                events.append(json.loads(line))
                arrivals.append(round(perf_counter() - started, 3))
    report = InvestigationReport.model_validate(events[-1]["report"])
    assert [event["stage"] for event in events if event["state"] == "running"] == list(STAGE_LABELS)
    assert [event["stage"] for event in events if event["state"] in {"complete", "partial"}][:-1] == list(STAGE_LABELS)
    assert len(events) == 11 and arrivals == sorted(arrivals)
    return {"events": [event for event in events if "report" not in event], "event_arrival_seconds": arrivals,
            "wall_seconds": round(perf_counter() - started, 3), "report": report.model_dump(mode="json")}


def api_checks(base):
    headers = {"X-API-Key": dotenv_values(".env")["JOBSHIELD_API_KEY"]}
    rows = {}
    with httpx.Client(base_url=base, trust_env=False, timeout=420) as client:
        endpoints = client.get("/openapi.json").json()["paths"]
        assert {"/api/extract", "/api/assess-content", "/api/verify-source", "/api/investigate"} <= set(endpoints)
        status = client.get("/api/models/status", headers=headers).json()
        assert status["ollama"] and status["llm"] == "qwen2.5:3b-instruct"
        probes = [("missing_key", {}, {"text": "Test"}, 401),
                  ("invalid_key", {"X-API-Key": "invalid-audit"}, {"text": "Test"}, 401),
                  ("blank", headers, {"text": " "}, 422),
                  ("unsupported_search", headers, {"text": "Test", "search": True}, 422),
                  ("oversized_url", headers, {"text": "Test", "job_url": "x" * 2049}, 422)]
        codes = {}
        for name, access, payload, expectation in probes:
            codes[name] = client.post("/api/investigate", headers=access, json=payload).status_code
            assert codes[name] == expectation
        live = [
            ("amazon", AMAZON_TEXT, AMAZON_URL, "Verified vacancy — low observed risk", "Official vacancy matched", False),
            ("synthetic_fee_on_amazon", PAYMENT_TEXT, AMAZON_URL, "High fraud risk", "Official vacancy matched", True),
            ("removed_apple", LIVE[2]["text"] + "\nResponsibilities include building applications and reviewing "
             "software defects. The selection team reviews relevant experience and offers an interview to shortlisted "
             "applicants.\nApply: " + APPLE_URL, APPLE_URL, "Unverified", "Verification unavailable", False),
        ]
        for name, text, url, decision, vacancy, ai in live:
            row = streamed(client, headers, {"text": text, "job_url": url, "explain_with_ai": ai})
            report = row["report"]
            assert report["decision"]["assessment"] == decision, report["decision"]
            assert report["source"]["vacancy_status"] == vacancy and report["recruiter_authenticity"] == "unverified"
            assert report["extraction"]["input_chars"] == report["content"]["input_chars"] == len(text)
            assert report["model_calls"]["extraction"] == 1 and report["source"]["extraction_seconds"] < 0.01
            if ai:
                assert report["explanation"]["status"] in {"complete", "fallback"}
                assert sorted(report["explanation"]["ordered_ids"]) == sorted(
                    finding["id"] for finding in report["decision"]["findings"])
            rows[name] = row | {"text": text, "url": url}
            print(f'{name} — {decision} — {row["wall_seconds"]:.3f}s', flush=True)
    return {"probes": codes, "cases": rows}


def browser(base, screenshots):
    from playwright.sync_api import sync_playwright

    screenshots.mkdir(parents=True, exist_ok=True)
    with sync_playwright() as runner:
        browser = runner.chromium.launch(headless=True,
                                         executable_path="C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe")
        page = browser.new_page(viewport={"width": 1440, "height": 1320}, accept_downloads=True)
        errors = {"console": [], "page": [], "network": [], "http": []}
        page.on("console", lambda message: errors["console"].append(message.text) if message.type == "error" else None)
        page.on("pageerror", lambda error: errors["page"].append(str(error)))
        page.on("requestfailed", lambda request: errors["network"].append([request.url, request.failure]))
        page.on("response", lambda response: errors["http"].append([response.url, response.status])
                if response.status >= 400 else None)
        page.goto(base)
        page.get_by_role("button", name="New Investigation", exact=True).click()
        page.get_by_role("heading", name="Investigation desk", exact=False).wait_for()
        action = page.get_by_role("button", name="Investigate Job", exact=True)
        action.click()
        page.get_by_text("Paste the text of a job advertisement.", exact=True).wait_for()
        page.get_by_text("Advanced analysis", exact=True).click()
        for name in ("Extract job information", "Check content risk", "Check official source"):
            assert page.get_by_role("button", name=name, exact=True).is_visible()
        page.get_by_text("Advanced analysis", exact=True).click()
        text = page.get_by_role("textbox", name="Advertisement text")
        url = page.get_by_role("textbox", name="Public job URL (optional)")
        summary = page.locator(".js-report-dashboard")

        def summary_value(label):
            return summary.locator(".js-verification-row").filter(has=page.get_by_text(label, exact=True)).locator("dd")

        results = {}
        for name, ad, source, expected in (
            ("fee-with-vacancy", PAYMENT_TEXT, AMAZON_URL, "High fraud risk"),
            ("incomplete", INCOMPLETE, "", "Insufficient information"),
        ):
            text.fill(ad)
            url.fill(source)
            online = page.get_by_role("checkbox", name="Online investigation", exact=True)
            if online.is_checked() != bool(source):
                online.press("Space")
            start = perf_counter()
            action.click()
            page.get_by_text("Investigating job", exact=True).wait_for(timeout=20_000)
            if name == "fee-with-vacancy":
                page.get_by_text("Extracting job details · Running", exact=True).wait_for(timeout=20_000)
            assessment = summary.locator(".js-trust-panel h3")
            summary.get_by_role("heading", name=expected, exact=True).wait_for(timeout=240_000)
            rendered = round(perf_counter() - start, 3)
            result = InvestigationReport.model_validate(downloaded(page, "Export Report"))
            assert result.decision.assessment == expected
            assert result.extraction.input_chars == len(ad) and result.recruiter_authenticity == "unverified"
            assert summary_value("Vacancy authenticity").inner_text() == result.source.vacancy_status
            assert summary_value("Recruiter authenticity").inner_text() == "Unverified"
            assert summary.get_by_text("Recruiter authenticity", exact=True).is_visible()
            assert page.get_by_role("heading", name="Recommended next steps").is_visible()
            if name == "fee-with-vacancy":
                quote = result.content.indicators[0].evidence[0].excerpt
                page.get_by_text("Fraud indicator evidence", exact=True).click()
                assert page.get_by_text(quote, exact=True).is_visible()
                assert result.source.page.job_id == "10601162"
                page.get_by_text("Official source evidence", exact=True).click()
                page.get_by_text("Retrieved evidence", exact=True).click()
                assert page.get_by_role("link", name="Open official vacancy source").get_attribute("href") == AMAZON_URL
            else:
                assert not result.source.page and assessment.inner_text() == expected
            screenshot = screenshots / f"{name}.png"
            summary.evaluate("(node) => node.scrollIntoView({block: 'start'})")
            page.screenshot(path=screenshot, full_page=True, animations="disabled")
            results[name] = {"seconds": rendered, "report": result.model_dump(mode="json"), "screenshot": str(screenshot)}
        page.set_viewport_size({"width": 390, "height": 844})
        assert page.locator('[data-testid="stMain"]').evaluate("(el) => el.scrollWidth === el.clientWidth")
        return {"cases": results, "errors": errors, "stage_progress_visible": True, "stale_result_removed": True,
                "advanced_actions_visible": True, "mobile_width_checked": 390}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--api-port", type=int, default=8766)
    parser.add_argument("--frontend-port", type=int, default=8765)
    parser.add_argument("--output", type=Path, default=Path("data/evaluation/phase4-live-integration.json"))
    parser.add_argument("--screenshots", type=Path, default=Path("data/evaluation/phase4-screenshots"))
    parser.add_argument("--browser-only", action="store_true")
    args = parser.parse_args()
    args.output.parent.mkdir(parents=True, exist_ok=True)
    if args.browser_only:
        receipt = json.loads(args.output.read_text(encoding="utf-8"))
    else:
        receipt = {"api": api_checks(f"http://127.0.0.1:{args.api_port}")}
        args.output.write_text(json.dumps(receipt, indent=2, ensure_ascii=False), encoding="utf-8")
    receipt["browser"] = browser(f"http://127.0.0.1:{args.frontend_port}", args.screenshots)
    receipt["status"] = "failed" if any(receipt["browser"]["errors"].values()) else "passed"
    args.output.write_text(json.dumps(receipt, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f'Integration {receipt["status"]}. Receipt: {args.output}')
    if receipt["status"] != "passed":
        raise SystemExit(1)


if __name__ == "__main__":
    main()
