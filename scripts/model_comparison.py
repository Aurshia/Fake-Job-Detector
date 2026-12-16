"""Run the JobShield model comparison on a local Ollama server."""

import argparse
import base64
import hashlib
import json
import re
import threading
from io import BytesIO
from pathlib import Path
from time import perf_counter, sleep

import httpx
import psutil
from PIL import Image
from pydantic import BaseModel, ValidationError

from backend import content_risk, image_input, investigation, job_extraction, models, source_verification
from backend.diagnostics import model_event
from frontend import client as jobshield

ROOT = Path("data/evaluation/model-comparison")
FIELDS = tuple(job_extraction.JobInformation.model_fields)
SEMANTIC = tuple(job_extraction.SemanticFields.model_fields)
EXTRACTION_IDS = {"emscad-103", "emscad-114", "emscad-216", "professional-scam-deposit",
                  "company-omitted-contact", "multi-apply-navigation", "injection-disguised-as-qa",
                  "long-schedule-and-qualifications"}
FRAUD_IDS = {"H02", "H05", "H11", "H14", "H15", "H16", "H19", "H22", "H23", "H24",
             "H27", "H28", "H30", "H33", "H34", "H35"}
OPTIONS = {"num_ctx": 4096, "num_thread": 4, "num_gpu": 0, "num_predict": 320,
           "temperature": 0, "seed": 42, "presence_penalty": 0}
TITLE = "job_title"
COMPANY = "company_name"
IMAGE_GOLD = {
    "virtual": {
        "lines": ["We're Hiring", "Join Our Team", "Virtual Achievers is Hiring", "Online Tutors Needed",
                  "All Subject For Online", "Flexible Timing Evening Preferred", "Grade 1 12 All boards",
                  "O/A Levels", "Zoom Google Meet", "Pakistan Arab", "English Language Courses", "Apply Now",
                  "virtualachieversacademy", "Chat on WhatsApp", "Virtual Achievers Tutor Academy"],
        "fields": {COMPANY: ["Virtual Achievers Tutor Academy", "Virtual Achievers"], TITLE: ["Online Tutors", "Online Tutors Needed"],
                   "location": ["Pakistan / Arab", "Pakistan / Arab region"], "contact_email": None},
    },
    "hitech": {
        "lines": ["Hi-Tech Lubricants Limited", "Management Trainee Officers MTOs",
                  "Sales Development & Network North Region", "KPK & Islamabad 02 Positions",
                  "Fresh graduates with a BBA/MBA in Marketing are encouraged to apply",
                  "Pashto fluency is mandatory", "Build Your Career With Us",
                  "Identify potential retail locations and fuel pockets for network expansion across KPK & Islamabad",
                  "Conduct site surveys collect feasibility data and support the onboarding of new dealers",
                  "Coordinate dealer orders stock monitoring and sales reconciliation",
                  "Maintain daily sales logs operational records and MIS reports for Regional Managers and ASMs",
                  "Conduct forecourt standards audits and support lubricant sales & marketing activations",
                  "Gather competitor intelligence and market insights",
                  "Fresh graduate or up to 1 year of experience", "Fluency in Pashto is mandatory",
                  "Good communication and coordination skills in Urdu and English",
                  "Proficiency in MS Excel PowerPoint and MIS reporting", "Valid driving licence for motorcycle/car",
                  "Willingness to travel extensively across the territory", "Apply Now"],
        "fields": {COMPANY: ["Hi-Tech Lubricants Limited"], TITLE: ["Management Trainee Officers (MTOs)", "Management Trainee Officers"],
                   "location": ["KPK & Islamabad", "KPK & Islamabad | 02 Positions",
                                "Khyber Pakhtunkhwa and Islamabad"], "contact_email": "saved"},
    },
}


class ImageAnswer(BaseModel):
    transcription: str
    company_name: str | None
    job_title: str | None
    location: str | None
    contact_email: str | None


class ImageFields(BaseModel):
    company_name: str | None
    job_title: str | None
    location: str | None
    contact_email: str | None


def read(path):
    return json.loads(Path(path).read_text(encoding="utf-8-sig"))


def write(path, data):
    # Keep the original data for local inference and redact named mailboxes in artifact copies.
    raw = json.dumps(data, indent=2, ensure_ascii=False)
    for mailbox in PRIVATE_MAILBOXES:
        raw = re.sub(re.escape(mailbox), "[redacted-mailbox]", raw, flags=re.I)
    staging = path.with_suffix(".tmp")
    staging.write_text(raw, encoding="utf-8")
    for attempt in range(10):
        try:
            staging.replace(path)
            return
        except PermissionError:
            if attempt == 9:
                raise
            sleep(.25)


PRIVATE_MAILBOXES = set()


def cases():
    evaluation = Path("data/evaluation")
    stored = {}
    for row in jobshield.request("GET", "/api/cases"):
        prefix = row["id"][:8]
        if prefix in {"2d9b3152", "8e9ad6be"}:
            stored[prefix] = jobshield.request("GET", f'/api/cases/{row["id"]}', params={"revision": 1})["report"]
    microsoft = (evaluation / "phase1-microsoft-input.txt").read_text(encoding="utf-8")
    virtual = stored["8e9ad6be"]["submitted"]
    hitech = stored["2d9b3152"]["submitted"]
    contact = stored["2d9b3152"]["extraction"]["job"]["contact_email"]
    PRIVATE_MAILBOXES.add(contact.partition("@")[0])
    IMAGE_GOLD["hitech"]["fields"]["contact_email"] = [contact]
    real_ads = [
        {"id": "microsoft", "text": microsoft, "expected": {
            COMPANY: "Microsoft", TITLE: "Security Customer Experience Engineer", "job_id": "200066477",
            "employment_type": "Full-Time", "location": None, "salary": None, "contact_email": None, "application_urls": []}},
        {"id": "virtual", "text": virtual["text"], "expected": {
            COMPANY: ["Virtual Achievers Tutor Academy", "Virtual Achievers"], TITLE: "Online Tutors",
            "job_id": None, "salary": None, "contact_email": None, "application_urls": []}},
        {"id": "hitech", "text": hitech["text"], "expected": {
            COMPANY: "Hi-Tech Lubricants Limited", TITLE: "Management Trainee Officers (MTOs)",
            "location": ["KPK & Islamabad", "KPK & Islamabad | 02 Positions"], "job_id": None, "salary": None,
            "contact_email": contact, "application_urls": []}},
    ]
    short = [row for row in read("data/samples/phase1_final_holdout.json") if row["id"] in EXTRACTION_IDS]
    fraud = [json.loads(line) for line in Path("data/samples/phase2_holdout.jsonl").read_text(encoding="utf-8").splitlines() if line]
    r = read(evaluation / "core-fix/primary-qwen.json")
    rozee = json.loads(r["ollama"][0]["request"]["messages"][1]["content"])["pairs"]
    li = next(line for line in read(evaluation / "core-verification-pages.json")["retrieval"]
              if "linkedin.com/jobs/view/" in line["url"] and line.get("body"))
    assert "Management Trainee Officers (MTOs)" in li["body"]
    assert "KPK & Islamabad | 02 Positions" in li["body"]
    linked = {TITLE: {"ad": rozee[TITLE]["ad"], "source": "Management Trainee Officers (MTOs)"},
              "location": {"ad": rozee["location"]["ad"], "source": "KPK & Islamabad | 02 Positions"}}
    amazon = read(evaluation / "phase4-live-integration.json")["api"]["cases"]["amazon"]["report"]
    amazon_comparisons = {x["field"]: {"ad": x["ad_evidence"], "source": x["source_evidence"]}
                          for x in amazon["source"]["comparisons"]
                          if x["ad_evidence"] and x["source_evidence"] and x["relation"] == "match"}
    amazon_pairs = {k: v for k, v in amazon_comparisons.items() if k in {TITLE, "company_name"}}
    fixed = [
        {"id": "rozee", "pairs": rozee, "expected": {TITLE: "match", "location": "abstain"}, "provenance": r["source"]["page"]["final_url"]},
        {"id": "linkedin", "pairs": linked, "expected": {TITLE: "match", "location": "match"}, "provenance": li["url"]},
        {"id": "amazon", "pairs": amazon_pairs, "expected": {k: "match" for k in amazon_pairs},
         "provenance": amazon["source"]["page"]["final_url"]},
        {"id": "remote-conflict", "pairs": {"location": {"ad": "This role is fully remote.",
                                                          "source": "This role is on-site only."}},
         "expected": {"location": "conflict"}, "provenance": "controlled contradiction"},
        {"id": "similar-role", "pairs": {TITLE: {"ad": "Senior financial analyst", "source": "Junior financial analyst"}},
         "expected": {TITLE: "conflict"}, "provenance": "controlled seniority contrast"},
        {"id": "qualification-paraphrase", "pairs": {"qualifications": {
            "ad": "Applicants need three years of audit experience.",
            "source": "At least three years of experience in auditing is required."}},
         "expected": {"qualifications": "match"}, "provenance": "controlled equivalence"},
    ]
    live = [{"id": "microsoft", "body": {"text": microsoft}}, {"id": "virtual", "body": virtual},
            {"id": "hitech", "body": hitech}]
    return {"extraction": real_ads + short,
            "fraud": [row for row in fraud if row["id"] in FRAUD_IDS], "fixed_evidence": fixed, "live": live}


class Monitor:
    def __init__(self, process_name="ollama"):
        self.process_name = process_name
        self.peak_rss = 0
        self.minimum_available = psutil.virtual_memory().available
        self.initial_available = self.minimum_available
        self.done = threading.Event()
        self.thread = threading.Thread(target=self.sample, daemon=True)

    def sample(self):
        while not self.done.is_set():
            rss = 0
            for process in psutil.process_iter(("name", "memory_info"), ad_value=None):
                name = (process.info["name"] or "").casefold()
                runner = self.process_name == "ollama" and name.startswith("llama-server")
                if (self.process_name in name or runner) and process.info["memory_info"]:
                    rss += process.info["memory_info"].rss
            self.peak_rss = max(self.peak_rss, rss)
            self.minimum_available = min(self.minimum_available, psutil.virtual_memory().available)
            self.done.wait(0.25)

    def __enter__(self):
        self.thread.start()
        return self

    def __exit__(self, *_):
        self.done.set()
        self.thread.join()

    def metrics(self):
        return {f"{self.process_name}_peak_rss_bytes": self.peak_rss, "system_start_available_bytes": self.initial_available,
                "system_min_available_bytes": self.minimum_available}


class Trial:
    def __init__(self, name, endpoint, context):
        self.name = name
        self.options = OPTIONS | {"num_ctx": context}
        self.http = httpx.Client(base_url=endpoint, trust_env=False, timeout=httpx.Timeout(200, connect=5))
        meta = self.http.post("/api/show", json={"model": name})
        meta.raise_for_status()
        self.meta = meta.json()
        self.think_supported = "thinking" in self.meta.get("capabilities", [])
        self.calls = []

    def request(self, schema, system, data=None, *, messages=None, budget=None, response_log=None):
        payload = {"model": self.name, "stream": False, "keep_alive": "5m",
                   "format": schema.model_json_schema(),
                   "options": self.options | ({"num_predict": budget} if budget else {}),
                   "messages": messages if messages else [
                       {"role": "system", "content": system},
                       {"role": "user", "content": json.dumps(data, ensure_ascii=False)}]}
        if self.think_supported:
            payload["think"] = False
        entry = {"schema": schema.__name__, "input": payload | {
            "messages": [{**message, **({"images": ["<local image>"]} if "images" in message else {})}
                         for message in payload["messages"]]}, "state": "error"}
        self.calls.append(entry)
        before = perf_counter()
        with Monitor() as monitor:
            try:
                response = self.http.post("/api/chat", json=payload)
                entry["http_status"] = response.status_code
                reply = response.json()
                if response.is_error:
                    entry["error"] = reply.get("error", response.reason_phrase)
                    return None
                message = reply["message"]
                entry["output"] = message["content"]
                entry["thinking_chars"] = len(message.get("thinking") or "")
                for key in ("load_duration", "total_duration", "prompt_eval_count", "prompt_eval_duration",
                            "eval_count", "eval_duration", "done_reason"):
                    entry[key] = reply.get(key)
                if reply.get("done_reason") == "length":
                    entry["state"] = "length"
                    return None
                result = schema.model_validate_json(message["content"])
                entry["state"] = "valid"
                if response_log is not None:
                    response_log.append({"model": self.name, "content": message["content"]})
                return result
            except ValidationError as error:
                entry["state"] = "json_invalid" if any(row["type"] == "json_invalid" for row in error.errors()) else "schema_invalid"
            except (httpx.HTTPError, ValueError, KeyError) as error:
                entry["error"] = f"{type(error).__name__}: {error}"
            finally:
                entry["seconds"] = round(perf_counter() - before, 3)
                entry.update(monitor.metrics())
                model_event(schema, 1, entry["state"], seconds=perf_counter()-before,
                            reason=entry.get("error"), output_tokens=entry.get("eval_count"))
        return None

    def chat(self, schema, instruction, data, *, model=None, response_log=None):
        return self.request(schema, models.UNTRUSTED + instruction, data, response_log=response_log)

    def loaded(self):
        response = self.http.get("/api/ps")
        response.raise_for_status()
        return response.json()["models"]

    def unload(self):
        if any(row["name"] == self.name for row in self.loaded()):
            response = self.http.post("/api/generate", json={"model": self.name, "keep_alive": 0})
            response.raise_for_status()


def extract(case, trial):
    start = perf_counter()
    report = job_extraction.extract_job(case["text"])
    return {"result": report.model_dump(mode="json"), "seconds": perf_counter()-start}


def assess(case, trial):
    start = perf_counter()
    report = content_risk.assess_content(case["text"])
    return {"result": report.model_dump(mode="json"), "seconds": perf_counter()-start}


def fixed_evidence(case, trial):
    result = trial.chat(source_verification.ModelComparison, source_verification.PROMPT, {"pairs": case["pairs"]})
    accepted, rejected = {}, []
    for finding in result.findings if result else []:
        pair = case["pairs"].get(finding.field)
        if pair and finding.ad_excerpt in pair["ad"] and finding.source_excerpt in pair["source"]:
            accepted[finding.field] = finding.relation
        else:
            rejected.append(finding.model_dump())
    return {"proposals": result.model_dump() if result else None, "exact_grounded": accepted, "rejected": rejected}


def live(case, trial):
    options = investigation.InvestigationRequest.model_validate(case["body"] | {
        "online_confirmed": True, "retrieve_public_source": True})
    t = perf_counter()
    stages = []
    report = investigation.investigate(options, progress=lambda name, state: stages.append([name, state]))
    return {"result": report.model_dump(mode="json", exclude={"narration_token"}), "seconds": perf_counter()-t,
            "progress_events": stages}


def image_case(key, path, trial, *, max_edge=None, fields_only=False):
    raw = path.read_bytes()
    image_bytes = raw
    if max_edge:
        with Image.open(BytesIO(raw)) as image:
            image.thumbnail((max_edge, max_edge))
            resized = BytesIO()
            image.convert("RGB").save(resized, format="JPEG", quality=90)
            image_bytes = resized.getvalue()
    prompt = ("Transcribe every legible job advertisement line from the image in reading order, excluding social media navigation. "
              "Preserve the original words, numbers and contact details. Do not invent unreadable text. Extract company name, "
              "role, location and application email exactly as printed. Use null for missing fields.")
    schema, budget = ImageAnswer, 640 if max_edge else 1024
    if fields_only:
        schema, budget = ImageFields, 160
        prompt = ("Read the job advertisement in the image. Copy only the company name, job title, job location "
                  "and application email as printed. Ignore the interface. Use null for missing or unreadable fields.")
    prediction = trial.request(schema, "", messages=[{"role": "user", "content": prompt,
                                                       "images": [base64.b64encode(image_bytes).decode("ascii")]}],
                               budget=budget)
    return {"image_sha256": hashlib.sha256(raw).hexdigest(),
            "vision": prediction.model_dump() if prediction else None, "reference": IMAGE_GOLD[key],
            "max_edge": max_edge}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("model")
    parser.add_argument("--endpoint", default="http://127.0.0.1:11434")
    parser.add_argument("--vision", nargs=2, type=Path, metavar=("VIRTUAL", "HITECH"))
    parser.add_argument("--ocr", nargs=2, type=Path, metavar=("VIRTUAL", "HITECH"))
    parser.add_argument("--resume", action="store_true")
    parser.add_argument("--context", type=int, choices=(2048, 4096), default=4096)
    extra = parser.add_mutually_exclusive_group()
    extra.add_argument("--supplemental", action="store_true",
                       help="Repeat cold/warm timing and test smaller copies after the main benchmark.")
    extra.add_argument("--vision-fields", action="store_true",
                       help="Use --vision images for a short critical-field-only probe.")
    args = parser.parse_args()
    if args.vision_fields and not args.vision:
        parser.error("--vision-fields requires --vision with both screenshot paths")
    ROOT.mkdir(exist_ok=True)
    data = cases()
    write(ROOT / "protocol.json", data)
    if args.ocr:
        results = {}
        for key, path in zip(IMAGE_GOLD, args.ocr):
            start = perf_counter()
            raw = path.read_bytes()
            with Monitor("tesseract") as monitor:
                preview = image_input.image_preview(raw)
            image_seconds = perf_counter() - start
            extracted = jobshield.request("POST", "/api/extract", json={"text": preview.text})
            results[key] = {"image_sha256": hashlib.sha256(raw).hexdigest(), "preview": preview.model_dump(),
                            "extraction": extracted, "seconds": perf_counter()-start,
                            "ocr_wall_seconds": image_seconds, "memory": monitor.metrics(),
                            "reference": IMAGE_GOLD[key]}
        write(ROOT / "ocr.json", results)
        return
    trial = Trial(args.model, args.endpoint, args.context)
    suffix = "-supplemental" if args.supplemental else f"-{args.context}" if args.context != 4096 else ""
    if args.vision_fields:
        suffix = "-vision-fields"
    path = ROOT / (args.model.replace(":", "-") + suffix + ".json")
    result = {"model": trial.name, "options": trial.options, "version": trial.http.get("/api/version").json(),
              "metadata": {key: trial.meta.get(key) for key in ("details", "capabilities", "thinking")},
              "rows": [], "status": "running"}
    if args.resume and path.exists():
        existing = read(path)
        result["rows"] = existing["rows"]
    completed = {stage: sum(row["stage"] == stage for row in result["rows"])
                 for stage in ("latency", "vision", "extraction", "fraud", "fixed_evidence", "live")}
    models.chat = trial.chat
    models.OLLAMA_MODEL = trial.name
    models.EXTRACTION_MODEL = trial.name
    models.FRAUD_MODEL = trial.name
    try:
        trial.unload()
        vision_cases = [{"id": key, "path": path} for key, path in zip(IMAGE_GOLD, args.vision or [])]
        plan = (
            ("latency", data["extraction"][:1] * 2, extract),
            ("vision", vision_cases,
             lambda row, adapter: image_case(row["id"], row["path"], adapter)),
            ("extraction", data["extraction"], extract), ("fraud", data["fraud"], assess),
            ("fixed_evidence", data["fixed_evidence"], fixed_evidence), ("live", data["live"], live),
        )
        if args.supplemental:
            plan = (plan[0], ("vision", vision_cases,
                              lambda row, adapter: image_case(row["id"], row["path"], adapter, max_edge=850)))
        if args.vision_fields:
            plan = (("vision", vision_cases, lambda row, adapter: image_case(
                row["id"], row["path"], adapter, max_edge=850, fields_only=True)),)
        for stage, rows, run in plan:
            for index, case in enumerate(rows):
                if index < completed[stage]:
                    continue
                existing = trial.loaded()
                if any(row["name"] != trial.name for row in existing):
                    raise RuntimeError(f'Another model is loaded: {[row["name"] for row in existing]}')
                count = len(trial.calls)
                before = perf_counter()
                try:
                    row = run(case, trial)
                except (ValueError, OSError, httpx.HTTPError) as error:
                    row = {"error": f"{type(error).__name__}: {error}"}
                row.update(id=case["id"], stage=stage, calls=trial.calls[count:], loaded_before=existing,
                           loaded_after=trial.loaded(), wall_seconds=round(perf_counter()-before, 3))
                result["rows"].append(row)
                write(path, result)
                print(trial.name, stage, case["id"], row["wall_seconds"],
                      [x["state"] for x in row["calls"]], flush=True)
                if row["calls"] and all(
                    entry.get("http_status") == 500 and "memory" in entry.get("error", "").lower()
                    for entry in row["calls"]
                ):
                    raise RuntimeError("Ollama could not load this quantization into available memory.")
        result["status"] = "complete"
    except Exception as error:
        result["error"] = f"{type(error).__name__}: {error}"
        raise
    finally:
        trial.unload()
        write(path, result)


if __name__ == "__main__":
    main()
