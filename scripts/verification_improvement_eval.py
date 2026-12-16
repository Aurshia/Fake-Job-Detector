"""Run a small, prospectively selected live comparison after retrieval fixes."""

import argparse
import json
import sys
from pathlib import Path
from time import perf_counter

import httpx

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from frontend.client import options


ROOT = Path("data/evaluation/final")


def inputs():
    rows = []
    for path in (ROOT / "evaluation-inputs.json", ROOT / "supplemental-inputs.json",
                 ROOT / "ats-followup-inputs.json"):
        if path.exists():
            rows.extend(json.loads(path.read_text(encoding="utf-8")))
    return {row["id"]: row for row in rows}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--api", default="http://127.0.0.1:8000")
    parser.add_argument("--ids", nargs="+", required=True)
    parser.add_argument("--output", default="data/evaluation/verification-improvement-after.json")
    args = parser.parse_args()
    available = inputs()
    selected = [available[item] for item in args.ids]
    output = {"api": args.api, "cases": []}
    with httpx.Client(base_url=args.api, **options()) as client:
        for case in selected:
            started = perf_counter()
            try:
                response = client.post("/api/investigate/audit", json=case["body"])
                response.raise_for_status()
                payload = response.json()
                row = {"id": case["id"], "group": case["group"], "expected": case.get("expected"),
                       "elapsed_seconds": round(perf_counter() - started, 3), "report": payload}
            except Exception as error:  # keep the failure as an auditable result
                row = {"id": case["id"], "group": case["group"], "expected": case.get("expected"),
                       "elapsed_seconds": round(perf_counter() - started, 3),
                       "error": f"{type(error).__name__}: {error}"}
            output["cases"].append(row)
            report = (row.get("report") or {}).get("report", row.get("report") or {})
            print(case["id"], row["elapsed_seconds"],
                  (report.get("decision") or {}).get("assessment", row.get("error")), flush=True)
    Path(args.output).write_text(json.dumps(output, ensure_ascii=False, indent=2), encoding="utf-8")


if __name__ == "__main__":
    main()
