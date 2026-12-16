"""Live authenticated smoke test for the configured 3B-extraction/4B-fraud path."""
from __future__ import annotations

import json
import os
from pathlib import Path
from time import perf_counter

import httpx
from dotenv import load_dotenv
from scripts.model_comparison import Monitor

ROOT = Path(__file__).resolve().parents[1]


def main():
    load_dotenv(ROOT / ".env")
    cases = [
        ("fee", "Company: Example Logistics\nPosition: Warehouse Assistant\nApplicants must pay a refundable registration fee before interview.", False),
        ("builders", json.loads((ROOT / "data/evaluation/root-cause/builders-running-api-latest.json").read_text(encoding="utf-8"))["text"], True),
    ]
    headers = {"X-API-Key": os.environ["JOBSHIELD_API_KEY"]}
    rows = []
    with httpx.Client(base_url="http://127.0.0.1:8000", headers=headers, timeout=300, trust_env=False) as client:
        for case_id, text, online in cases:
            started = perf_counter()
            with Monitor("ollama") as monitor:
                response = client.post("/api/investigate/audit", json={"text": text, "online_confirmed": online,
                                                                         "retrieve_public_source": online})
            response.raise_for_status()
            payload = response.json()
            report = payload["report"]
            rows.append({"id": case_id, "seconds": round(perf_counter() - started, 3),
                         "decision": report["decision"], "extraction_model": report["extraction"]["model"],
                         "fraud_model": report["content"]["model"], "content": report["content"],
                         "model_calls": report["model_calls"], "trace": payload["trace"],
                         "memory": monitor.metrics()})
            print(case_id, rows[-1]["seconds"], report["decision"]["assessment"],
                  rows[-1]["extraction_model"], rows[-1]["fraud_model"], flush=True)
    output = ROOT / "data/evaluation/model-comparison/hybrid-runtime-smoke.json"
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps({"architecture": "qwen2.5:3b-instruct extraction + qwen3.5:4b fraud/context",
                                  "serial": True, "cases": rows}, ensure_ascii=False, indent=2), encoding="utf-8")


if __name__ == "__main__":
    main()
