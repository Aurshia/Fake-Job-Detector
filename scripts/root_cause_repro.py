"""Reproduce the long Microsoft-shaped submission through the live API.

This uses the previously frozen Microsoft regression as a public, local fixture and
changes only the advertised fields supplied in the current debugging brief. The
private user submission itself is not present in the repository.
"""
from __future__ import annotations

import json
import os
import sys
from pathlib import Path
from time import perf_counter

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import httpx
from dotenv import load_dotenv


ROOT = Path(__file__).resolve().parents[1]
TEXT = (ROOT / "data/evaluation/phase1-microsoft-input.txt").read_text(encoding="utf-8")
TEXT = ("Microsoft Careers\nSenior Technical Program Manager\nJob number\n200070285\n"
        "Date posted\nDecember 11, 2026\nLocation\nRedmond, Washington, United States\n"
        "Employment type\nFull-Time\nSalary\nUSD $119,800 - $261,000 per year\n"
        "Company: Microsoft\n\n" + TEXT)
TEXT = (TEXT.replace("200066477", "200070285")
        .replace("Dec 04, 2026", "December 11, 2026")
        .replace("Security Customer Experience Engineer", "Senior Technical Program Manager")
        .replace("Customer Experience Engineering", "Technical Program Management"))
URL = "https://jobs.careers.microsoft.com/global/en/job/200070285/Senior-Technical-Program-Manager"


def run(online: bool):
    load_dotenv(ROOT / ".env")
    body = {"text": TEXT, "job_url": URL, "online_confirmed": online,
            "retrieve_public_source": online, "explain_with_ai": False}
    output = ROOT / "data/evaluation/root-cause"
    output.mkdir(parents=True, exist_ok=True)
    start = perf_counter()
    with httpx.Client(base_url="http://127.0.0.1:8000", trust_env=False,
                      timeout=httpx.Timeout(360, connect=5),
                      headers={"X-API-Key": os.environ["JOBSHIELD_API_KEY"]}) as client:
        response = client.post("/api/investigate/audit", json=body)
        response.raise_for_status()
    payload = response.json()
    payload["fixture"] = {"private_submission_available": False, "text_chars": len(TEXT),
                           "url": URL, "online": online, "wall_seconds": round(perf_counter() - start, 3)}
    (output / ("repro-online.json" if online else "repro-offline.json")).write_text(
        json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    report = payload["report"]
    print(json.dumps({"online": online, "chars": len(TEXT), "seconds": payload["fixture"]["wall_seconds"],
                      "job": report["extraction"]["job"], "source": report["source"],
                      "stages": report["stages"], "trace": payload["trace"]}, ensure_ascii=False))


if __name__ == "__main__":
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    if "--extract-only" in sys.argv:
        from backend.job_extraction import extract_job
        result = extract_job(TEXT)
        print(json.dumps({"chars": len(TEXT), "job": result.job.model_dump(mode="json"),
                          "warnings": result.warnings, "stages": {"extraction": result.seconds},
                          "model_attempts": result.model_attempts}, ensure_ascii=False))
    elif "--online-only" in sys.argv:
        run(True)
    else:
        run(False)
        run(True)
