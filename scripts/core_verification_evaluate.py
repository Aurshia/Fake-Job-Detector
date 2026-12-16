"""Run the public-source acceptance set against the running JobShield API."""

import argparse
import json
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path
from time import perf_counter
from urllib.parse import urlsplit

from frontend import client


def url_key(url):
    parsed = urlsplit(url or "")
    return (parsed.hostname or "").removeprefix("www."), parsed.path.rstrip("/")


def evaluate(case):
    start = perf_counter()
    body = {"text": case["text"], "online_confirmed": True, "retrieve_public_source": True}
    if case.get("supply_url"):
        body["job_url"] = case["source"]
    report = client.request("POST", "/api/investigate", json=body)
    report.pop("narration_token", None)
    online = report["source"].get("online") or {}
    queries, sources = online.get("queries", []), online.get("sources", [])
    decision = report["decision"]["assessment"]
    return {
        "id": case["id"], "case": case["case"], "reference": case["source"],
        "seconds": round(perf_counter() - start, 3),
        "search_attempted": bool(queries),
        "search_returned": any(query["status"] == "results" for query in queries),
        "source_retrieved": any(source["status"] != "inaccessible" for source in sources),
        "reference_found": any(url_key(url) == url_key(case["source"])
                               for attempt in queries for url in attempt["results"]),
        "matched": bool(online.get("public_vacancy_source_id")),
        "official_match": bool(online.get("official_vacancy_source_id")),
        "false_reassurance": bool(case.get("must_not_reassure") and decision == "Verified vacancy — low observed risk"),
        "incorrect_fraud_accusation": bool(case.get("expect_no_fraud") and decision in {"High fraud risk", "Suspicious"}),
        "expected_risk_met": decision == case["expected_risk"] if case.get("expected_risk") else None,
        "report": report,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dataset", type=Path, default=Path("data/samples/core_verification_live.json"))
    parser.add_argument("--output", type=Path, default=Path("data/evaluation/core-fix/live-evaluation.json"))
    parser.add_argument("--workers", type=int, choices=(1, 2), default=1)
    parser.add_argument("--resume", action="store_true")
    args = parser.parse_args()
    args.output.parent.mkdir(parents=True, exist_ok=True)
    cases = json.loads(args.dataset.read_text(encoding="utf8"))
    existing = json.loads(args.output.read_text(encoding="utf8")) if args.resume and args.output.is_file() else []
    rows = {item["id"]: item for item in existing if "error" not in item}

    def run(case):
        try:
            return evaluate(case)
        except client.ApiError as error:
            return {"id": case["id"], "error": str(error)}

    with ThreadPoolExecutor(max_workers=args.workers) as pool:
        futures = [pool.submit(run, case) for case in cases if case["id"] not in rows]
        for future in as_completed(futures):
            row = future.result()
            report = row.get("report")
            if report:
                print(row["id"], report["decision"]["assessment"], report["verification"]["percent"],
                      row["seconds"], flush=True)
            else:
                print(row["id"], row["error"], flush=True)
            rows[row["id"]] = row
            ordered = [rows[case["id"]] for case in cases if case["id"] in rows]
            pending = args.output.with_suffix(".tmp")
            pending.write_text(json.dumps(ordered, ensure_ascii=False, indent=2), encoding="utf8")
            pending.replace(args.output)


if __name__ == "__main__":
    main()
