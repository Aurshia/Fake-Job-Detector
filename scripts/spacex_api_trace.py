"""Capture the authenticated end-to-end SpaceX investigation report and timings."""
import json
from pathlib import Path
from backend import structured_ats
from frontend.client import streamed_report

url = "https://job-boards.greenhouse.io/spacex/jobs/8945991002"
vacancy = structured_ats.retrieve(url)
text = (f"Company: {vacancy.employer}\nJob title: {vacancy.title}\nLocation: {'; '.join(vacancy.locations)}\n\n"
        f"{vacancy.description}")
events = []
report = streamed_report("/api/investigate", {"text": text, "job_url": url, "online_confirmed": True,
                                              "retrieve_public_source": True, "explain_with_ai": False},
                         lambda stage, state: events.append({"stage": stage, "state": state}))
out = Path("data/evaluation/space-x/spacex-api-trace.json")
out.parent.mkdir(parents=True, exist_ok=True)
out.write_text(json.dumps({"url": url, "input_chars": len(text), "events": events,
                           "report": report}, ensure_ascii=False, indent=2), encoding="utf-8")
print(json.dumps({"events": events, "seconds": report.get("seconds"),
                  "stages": report.get("stages"), "decision": report.get("decision"),
                  "channel": report.get("application_channel"),
                  "verification": report.get("verification")}, ensure_ascii=False, indent=2))
