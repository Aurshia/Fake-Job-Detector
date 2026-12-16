"""Capture one real API trace for the contextual-fusion acceptance case."""
from __future__ import annotations

import json
import os
from pathlib import Path
import httpx
from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "data/evaluation/fraud-fusion/runtime_api_trace.json"
TEXT = ("Position: Parcel Processing Assistant\n"
        "Work from home receiving packages and forwarding them to addresses supplied by the coordinator. "
        "You will be paid $900 per week for ten hours. The coordinator will send a company cheque for equipment "
        "and asks you to transfer the remaining amount to a shipping partner. Contact only the recruiter on Telegram; "
        "the employer website is not provided.")


def main():
    load_dotenv(ROOT / ".env")
    headers = {"X-API-Key": os.environ["JOBSHIELD_API_KEY"]}
    with httpx.Client(base_url="http://127.0.0.1:8000", headers=headers, timeout=240, trust_env=False) as client:
        response = client.post("/api/investigate/audit", json={"text": TEXT, "online_confirmed": False,
                                                               "retrieve_public_source": False})
    response.raise_for_status()
    payload = response.json()
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps({"status_code": response.status_code, "input": TEXT, "payload": payload},
                              ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps({"status_code": response.status_code,
                      "assessment": payload["report"]["decision"]["assessment"],
                      "contextual_proposals": payload["report"]["content"].get("contextual_proposals"),
                      "contextual_accepted": payload["report"]["content"].get("contextual_accepted"),
                      "contextual_rejected": payload["report"]["content"].get("contextual_rejected")}, indent=2))


if __name__ == "__main__":
    main()
