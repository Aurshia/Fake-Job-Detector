"""Measure the configured Ollama residency behavior with serial local calls."""

import json
import os
from pathlib import Path
from time import perf_counter

import httpx
from pydantic import BaseModel

from backend import models


class Probe(BaseModel):
    value: str


def runner():
    response = httpx.get(f"{models.OLLAMA_URL}/api/ps", timeout=5, trust_env=False)
    response.raise_for_status()
    return next((item for item in response.json()["models"] if item["name"] == models.OLLAMA_MODEL), None)


def run():
    rows = []
    for keep_alive in (30, 30, 0):
        os.environ["JOBSHIELD_OLLAMA_KEEP_ALIVE_SECONDS"] = str(keep_alive)
        loaded = bool(runner())
        start = perf_counter()
        trace = []
        result = models.chat(Probe, "Copy the value from the input.",
                             {"value": "Local JobShield readiness"}, response_log=trace)
        assert result and result.value == "Local JobShield readiness"
        state = runner()
        rows.append({"keep_alive_seconds": keep_alive, "loaded_before": loaded, "seconds": round(perf_counter()-start, 3),
                     "runner_after": state, "model_receipt": trace})
    assert rows[0]["runner_after"] and rows[1]["runner_after"]
    assert rows[2]["runner_after"] is None
    output = Path("data/evaluation/phase8-ollama-residency.json")
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps({"model": models.OLLAMA_MODEL, "serial": True, "runs": rows}, indent=2),
                      encoding="utf-8")
    print([(row["keep_alive_seconds"], row["loaded_before"], row["seconds"]) for row in rows])


if __name__ == "__main__":
    run()
