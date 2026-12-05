"""Measure two sequential Microsoft investigations on the running local API."""

import argparse
import json
from pathlib import Path
from time import perf_counter

import httpx
from dotenv import dotenv_values

from backend import models
from backend.investigation import InvestigationReport


def loaded():
    response = httpx.get(f"{models.OLLAMA_URL}/api/ps", timeout=5, trust_env=False)
    response.raise_for_status()
    return [item["name"] for item in response.json()["models"]]


def timing(base):
    text = Path("data/evaluation/phase1-microsoft-input.txt").read_text(encoding="utf-8")
    headers = {"X-API-Key": dotenv_values(".env")["JOBSHIELD_API_KEY"]}
    runs = []
    with httpx.Client(base_url=base, trust_env=False, timeout=480) as client:
        for expected in ("cold", "warm"):
            before = loaded()
            state = "warm" if models.OLLAMA_MODEL in before else "cold"
            assert state == expected, f"Expected a {expected} runner; Ollama reports {before}."
            start = perf_counter()
            response = client.post("/api/investigate", headers=headers, json={"text": text})
            wall = perf_counter() - start
            response.raise_for_status()
            result = InvestigationReport.model_validate(response.json())
            runs.append({"expected": expected, "loaded_before": before, "loaded_after": loaded(),
                         "wall_seconds": round(wall, 3), "result": response.json()})
            print(f'{state} {wall:.3f}s {result.decision.assessment} {result.model_calls}', flush=True)
    return {"model": models.OLLAMA_MODEL, "serial": True, "input_chars": len(text), "runs": runs}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", type=int, default=8766)
    parser.add_argument("--output", type=Path, default=Path("data/evaluation/phase4-microsoft-timing.json"))
    args = parser.parse_args()
    receipt = timing(f"http://127.0.0.1:{args.port}")
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(receipt, ensure_ascii=False, indent=2), encoding="utf-8")
