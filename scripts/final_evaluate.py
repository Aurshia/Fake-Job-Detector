"""Freeze the evaluation cohorts and submit them to the running local JobShield API."""

import argparse
import hashlib
import json
from collections import Counter
from pathlib import Path
from statistics import mean, median
from threading import Event, Thread
from time import perf_counter, sleep

import httpx
import psutil

from backend.source_registry import words
from backend import retrieval
from frontend.client import options, request
from scripts.final_collect import ROOT


def read(path):
    return json.loads(path.read_text(encoding="utf8"))


def write(path, data):
    draft = path.with_suffix(".tmp")
    draft.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf8")
    for attempt in range(10):
        try:
            draft.replace(path)
            return
        except PermissionError:
            if attempt == 9:
                raise
            sleep(.25)


def freeze():
    public = read(ROOT / "public-holdout.json")
    rows = list(public)
    samples = Path("data/samples")
    for line in (samples / "phase2_holdout.jsonl").read_text(encoding="utf8").splitlines():
        case = json.loads(line)
        if case["id"] not in {"H02", "H14", "H15", "H16", "H19", "H23", "H24", "H27", "H28", "H35"}:
            continue
        rows.append({"id": case["id"], "group": "controlled_regression", "label": "synthetic",
                     "source_url": None, "evidence": {"basis": "Frozen Phase 2 indicator annotations"},
                     "body": {"text": case["text"]}, "expected": {"indicators": case["confirmed"],
                                                                   "no_reassurance": True}})
    for case in read(samples / "phase1_final_holdout.json"):
        if case["id"] not in {"emscad-103", "emscad-114", "emscad-216"}:
            continue
        rows.append({"id": case["id"], "group": "historical_emscad",
                     "label": "dataset_fraudulent" if case["id"] == "emscad-216" else "dataset_legitimate",
                     "source_url": "https://www.kaggle.com/datasets/shivamb/real-or-fake-fake-jobposting-prediction",
                     "evidence": {"basis": case["source"]}, "body": {"text": case["text"]},
                     "expected": {"fields": case["expected"], "indicators": None, "no_reassurance": True}})

    # Reproductions of documented methods are evaluated apart from collected live adverts.
    documented = [
        ("ftc-task", "https://consumer.ftc.gov/consumer-alerts/2025/08/how-spot-avoid-task-scams",
         "Position: Product rating assistant\nTo continue the application, applicants must pay a refundable deposit before starting work.",
         ["advance_fee"], "The FTC describes task scams that require victims to deposit their own funds."),
        ("ftc-training", "https://www.ftc.gov/enforcement/refunds/arise-settlement",
         "Job title: Remote customer service agent\nApplicants must purchase training and equipment from our designated seller before work can begin.",
         ["recruiter_purchase"], "The FTC settlement notice describes mandatory equipment and training expenses."),
    ]
    for identifier, url, text, indicators, basis in documented:
        rows.append({"id": identifier, "group": "documented_scenario_reconstruction", "label": "synthetic",
                     "source_url": url, "evidence": {"basis": basis}, "body": {"text": text},
                     "expected": {"indicators": indicators, "no_reassurance": True}})
    saved = request("GET", "/api/cases")
    microsoft = Path("data/evaluation/phase1-microsoft-input.txt").read_text(encoding="utf8")
    regressions = [
        ("microsoft", {"text": microsoft}, {"company_name": "Microsoft", "job_title": "Security Customer Experience Engineer",
                                              "job_id": "200066477"}),
    ]
    for prefix, name, fields in (
        ("2d9b3152", "hi-tech", {"company_name": "Hi-Tech Lubricants Limited", "job_title": "Management Trainee Officers (MTOs)"}),
        ("8e9ad6be", "virtual-achievers", {"company_name": {"contains": "Virtual Achievers"}, "job_title": {"contains": "Online Tutor"}}),
    ):
        case_id = next(row["id"] for row in saved if row["id"].startswith(prefix))
        original = request("GET", f"/api/cases/{case_id}", params={"revision": 1})["report"]["submitted"]
        regressions.append((name, original, fields))
    for name, body, fields in regressions:
        rows.insert(0, {"id": name, "group": "original_regression", "label": "uncertain",
                        "source_url": None, "evidence": {"basis": "Frozen original regression input and prior model comparison"},
                        "body": body | {"online_confirmed": True, "retrieve_public_source": True},
                        "expected": {"fields": fields, "recruiter_verified": False}})
    write(ROOT / "evaluation-inputs.json", rows)
    print("Frozen cohorts", Counter(item["group"] for item in rows), flush=True)


def freeze_supplemental():
    """Capture two public email-first notices for a separate, prospectively labeled run."""
    rows = []
    sources = (
        ("email-lums", "https://lce.lums.edu.pk/learning-development-associate/", "LUMS Centre for Entrepreneurship",
         "Learning & Development Associate", "Lahore, Pakistan", "lce.contact@lums.edu.pk", "13 November, 2026", True),
        ("email-aiou", "https://www.aiou.edu.pk/sites/default/files/2026-12/Research%20Assistant%20Project%20Post_03122026.pdf",
         "Allama Iqbal Open University", "Research Assistant", "Islamabad Campus", "sadil.ali@aiou.edu.pk",
         "December 31, 2026", False),
    )
    for identifier, url, employer, title, location, email, deadline, expired in sources:
        final, stamp, (heading, _, body, _) = retrieval.fetch(url)
        if email.casefold() not in body.casefold() or deadline.casefold() not in body.casefold():
            raise ValueError(f"Public source did not confirm {identifier}")
        text = (f"Company: {employer}\nJob title: {title}\nLocation: {location}\nContact email: {email}\n"
                f"Apply by email with your CV. Application deadline: {deadline}.")
        rows.append({"id": identifier, "group": "public_email_notices", "label": "genuine", "source_url": final,
                     "collected_at": stamp, "evidence": {"title": heading, "deadline": deadline,
                     "basis": "The published institution notice states the email and deadline."},
                     "body": {"text": text, "online_confirmed": True},
                     "expected": {"fields": {"company_name": employer, "job_title": title, "location": location,
                                              "contact_email": email, "application_urls": []},
                                  "no_reassurance": expired, "recruiter_verified": False, "indicators": None}})
    write(ROOT / "supplemental-inputs.json", rows)


class Profile:
    def __init__(self):
        self.done = Event()
        self.peak_rss = 0
        self.peak_cpu = 0
        self.min_available = psutil.virtual_memory().available
        self.worker = Thread(target=self.sample, daemon=True)

    def sample(self):
        previous = {}
        while not self.done.is_set():
            stamp = perf_counter()
            processes = psutil.process_iter(("pid", "name", "memory_info", "cpu_times"), ad_value=None)
            group = [p.info for p in processes if (p.info["name"] or "").casefold().startswith(("ollama", "llama-server"))
                     and p.info["memory_info"] and p.info["cpu_times"]]
            self.peak_rss = max(self.peak_rss, sum(p["memory_info"].rss for p in group))
            current = {p["pid"]: (stamp, p["cpu_times"].user + p["cpu_times"].system) for p in group}
            used = sum((t[1] - previous[pid][1]) / (stamp - previous[pid][0])
                       for pid, t in current.items() if pid in previous)
            self.peak_cpu = max(self.peak_cpu, used)
            self.min_available = min(self.min_available, psutil.virtual_memory().available)
            previous = current
            self.done.wait(1)

    def __enter__(self):
        self.worker.start()
        return self

    def __exit__(self, *_):
        self.done.set()
        self.worker.join()


def matches(expected, actual):
    if isinstance(expected, dict):
        return isinstance(actual, str) and expected["contains"].casefold() in actual.casefold()
    return words(expected) == words(actual) if isinstance(expected, str) and isinstance(actual, str) else expected == actual


def summarize(rows):
    totals, instances = Counter(), []
    for row in rows:
        totals["submitted"] += 1
        if "report" not in row:
            totals["errors"] += 1
            continue
        report, expected = row["report"], row["expected"]
        actual = report["extraction"]["job"]
        instances.append(row["elapsed_seconds"])
        for key, value in expected.get("fields", {}).items():
            right = matches(value, actual.get(key))
            totals["fields"] += 1
            totals["fields_correct"] += right
            if value:
                totals["positive_fields"] += 1
                totals["positive_correct"] += right
            elif actual.get(key):
                totals["unexpected_values"] += 1
        decision = report["decision"]["assessment"]
        if expected.get("no_reassurance"):
            totals["uncertainty_cases"] += 1
            totals["false_reassurance"] += decision.startswith("Verified") or decision == "Supported by Public Evidence"
        if row["label"] == "genuine" or expected.get("indicators") == []:
            totals["incorrect_accusation_cases"] += 1
            totals["incorrect_accusation"] += decision == "High fraud risk"
        if expected.get("indicators") is not None:
            target = set(expected["indicators"])
            detected = {i["category"] for i in report["content"]["indicators"] if i["certainty"] == "confirmed_in_text"}
            totals.update(tp=len(detected & target), fp=len(detected - target), fn=len(target - detected))
        online = report["source"].get("online") or {}
        totals["searches"] += bool(online.get("queries"))
        totals["searches_with_results"] += any(a["results"] for a in online.get("queries", []))
        sources = online.get("sources", [])
        totals["source_candidates"] += len(sources)
        totals["sources_read"] += sum(s["status"] != "inaccessible" for s in sources)
        if expected.get("matching_listed_vacancy"):
            totals["vacancy_expected"] += 1
            totals["vacancy_matches"] += report["source"]["vacancy_status"] in {"Matching public vacancy", "Official vacancy matched"}
        totals["qwen_evidence_calls"] += sum(1 for call in row.get("trace", {}).get("source", []) if call.get("evidence_input"))
        totals["rejected_comparisons"] += report["source"]["model_rejections"]
        totals[decision] += 1
    tp, fp, fn = (totals[key] for key in ("tp", "fp", "fn"))
    return dict(totals) | {"precision": tp/(tp+fp) if tp+fp else None,
                           "recall": tp/(tp+fn) if tp+fn else None,
                           "f1": 2*tp/(2*tp+fp+fn) if 2*tp+fp+fn else None,
                           "mean_seconds": mean(instances) if instances else None,
                           "median_seconds": median(instances) if instances else None,
                           "peak_model_rss": max((r.get("peak_model_rss", 0) for r in rows), default=0),
                           "peak_logical_cores": max((r.get("peak_logical_cores", 0) for r in rows), default=0)}


def run(api, cohort="primary"):
    spec = ROOT / ("evaluation-inputs.json" if cohort == "primary" else f"{cohort}-inputs.json")
    digest = hashlib.sha256(spec.read_bytes()).hexdigest()
    output = ROOT / ("api-evaluation.json" if cohort == "primary" else f"{cohort}-api.json")
    files = sorted(Path("backend").glob("*.py")) + sorted(Path("config").glob("*.json"))
    runtime = {str(path): hashlib.sha256(path.read_bytes()).hexdigest() for path in files}
    receipt = read(output) if output.exists() else {"input_sha256": digest, "runtime_sha256": runtime, "rows": []}
    if receipt["input_sha256"] != digest or receipt["runtime_sha256"] != runtime:
        raise SystemExit("Frozen evaluation inputs or runtime bytes changed.")
    existing = {row["id"] for row in receipt["rows"]}
    with httpx.Client(base_url=api, **options()) as client:
        for case in read(spec):
            if case["id"] in existing:
                continue
            before = perf_counter()
            with Profile() as profile:
                try:
                    result = client.post("/api/investigate/audit", json=case["body"])
                    result.raise_for_status()
                    actual = result.json()
                except (httpx.HTTPError, ValueError) as error:
                    actual = {"error": f"{type(error).__name__}: {error}"}
            row = {key: value for key, value in case.items() if key != "body"}
            receipt["rows"].append(row | actual | {"elapsed_seconds": round(perf_counter()-before, 3),
                                                  "peak_model_rss": profile.peak_rss,
                                                  "peak_logical_cores": profile.peak_cpu,
                                                  "minimum_available_ram": profile.min_available})
            groups = sorted({r["group"] for r in receipt["rows"]})
            receipt["metrics"] = {group: summarize([r for r in receipt["rows"] if r["group"] == group]) for group in groups}
            write(output, receipt)
            print(case["id"], receipt["rows"][-1]["elapsed_seconds"],
                  actual.get("report", {}).get("decision", {}).get("assessment", actual.get("error")), flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--freeze", action="store_true")
    cohorts = parser.add_mutually_exclusive_group()
    cohorts.add_argument("--supplemental", action="store_const", const="supplemental", dest="cohort")
    cohorts.add_argument("--ats-followup", action="store_const", const="ats-followup", dest="cohort")
    parser.set_defaults(cohort="primary")
    parser.add_argument("--api", default="http://127.0.0.1:8766")
    args = parser.parse_args()
    if args.freeze:
        if args.cohort == "ats-followup":
            parser.error("Use the recorded follow-up input file for the ATS follow-up.")
        supplemental = args.cohort == "supplemental"
        if (ROOT / ("supplemental-inputs.json" if supplemental else "evaluation-inputs.json")).exists():
            raise SystemExit("Evaluation inputs already frozen.")
        (freeze_supplemental if supplemental else freeze)()
    else:
        run(args.api, args.cohort)
