"""Run the retained Concentrix poster text through the authenticated API."""
import json
from pathlib import Path
import httpx
from dotenv import dotenv_values

text = ("Data Entry\nPosition Available now\nPay: $20/Hr\nMonday-Friday : Flexible hrs\n"
        "GREAT FOR RETIREES AND YOUNG ADULTS\nCompany name : Concentrix\n"
        "Job also available for single parent and disables\nNo Experience Needed!!! We Train!!! Bonuses!!! Paid\nWeekly!!!")
key = dotenv_values(".env")["JOBSHIELD_API_KEY"]
response = httpx.post("http://127.0.0.1:8000/api/investigate/audit",
                      headers={"X-API-Key": key},
                      json={"text": text, "online_confirmed": True, "retrieve_public_source": True},
                      timeout=300)
data = response.json()
out = Path("data/evaluation/fraud-repair/concentrix-text-full-trace.json")
out.parent.mkdir(parents=True, exist_ok=True)
out.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
print(response.status_code)
print(json.dumps({"decision": data["report"]["decision"],
                  "job": data["report"]["extraction"]["job"],
                  "content": data["report"]["content"],
                  "online": data["report"]["source"].get("online")},
                 ensure_ascii=False, indent=2))
