"""Live smoke checks for the documented public ATS vacancy interfaces."""

import json
from pathlib import Path
from time import perf_counter

from backend import structured_ats

CASES = {
    "greenhouse": "https://job-boards.greenhouse.io/reddit/jobs/6469397",
    "lever": "https://jobs.lever.co/dnb/ce04ce55-c974-4735-bec5-24730866049a",
    "ashby": "https://jobs.ashbyhq.com/montecarlodata/bee6315c-3bc5-49b8-a6c0-1c36b3b59de6",
    "smartrecruiters": "https://jobs.smartrecruiters.com/BoschGroup/744000155779601-3rd-shift-material-handler",
    "workday": "https://sample.wd5.myworkdayjobs.com/en-US/Example/job/halifax/FO-208?source=email",
}


def run():
    rows = []
    for label, url in CASES.items():
        started = perf_counter()
        reference = structured_ats.recognize(url)
        result = structured_ats.retrieve(url)
        rows.append({
            "case": label, "url": url,
            "reference": structured_ats.capability(url),
            "status": result.status if result else "public_page_fallback",
            "error": result.error if result else None,
            "title": result.title if result else None,
            "employer": result.employer if result else None,
            "location": result.locations if result else [],
            "description_chars": len(result.description or "") if result else 0,
            "elapsed_seconds": round(perf_counter() - started, 3),
            "actual_endpoint": reference.api_url if reference else None,
        })
    output = Path("data/evaluation/ats-live-smoke.json")
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(rows, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(rows, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    run()
