"""Independent OCR evaluation on styled renders of anonymized dataset fields."""

import argparse
import csv
import io
import json
from pathlib import Path
import re
from statistics import mean
from threading import Event, Thread
from time import perf_counter
from unittest.mock import patch

from PIL import Image, ImageDraw, ImageFont
import psutil

from backend import models
from backend.image_input import image_preview
from backend.investigation import InvestigationRequest, investigate
from scripts.phase5_evaluate import no_model
from scripts.phase6_images import distance

OUT = Path("data/evaluation")
HOLDOUT = [120, 121, 122, 125, 126, 127, 128, 129, 130, 131, 132, 133, 135, 137, 138, 139,
           140, 143, 144, 146]
STYLES = ("card", "chat", "colored", "serif")
INSTAGRAM_EXPECTED = """We're Hiring
Join Our Team
Virtual Achievers is Hiring
Online Tutors Needed
All Subject For Online
Flexible Timing Evening Preferred
Grade 1 12 All boards
O A Levels
Zoom Google Meet
Pakistan Arab
English Language Courses
Apply Now
virtualachieversacademy
Chat on WhatsApp
Virtual Achievers Tutor Academy"""


def words(text):
    return re.findall(r"[a-z0-9]+", text.casefold())


def render(lines, idx, style):
    bg, ink, family = {
        "card": ("#f6f1e6", "#201f20", "arial"), "chat": ("#d9f7dc", "#132922", "arial"),
        "colored": ("#223b5c", "#fff2c4", "calibri"), "serif": ("#edf5cf", "#47321a", "georgia")
    }[style]
    size = 21 if idx % 4 == 2 else 27
    font = ImageFont.truetype(f"C:/Windows/Fonts/{family}.ttf", size)
    banner = 126 if style in {"card", "chat"} else 0
    width = max(580, round(max(font.getlength(line) for line in lines)) + 72)
    height = 180 + (size + 18) * len(lines) + 2 * banner
    img = Image.new("RGB", (width, height), "#15191d" if banner else bg)
    draw = ImageDraw.Draw(img)
    if banner:
        draw.rectangle((0, banner, width, height - banner), fill=bg)
        draw.text((30, 30), "Messages" if style == "chat" else "Posts", font=font, fill="white")
        draw.text((30, height - 82), "Reply" if style == "chat" else "Share", font=font, fill="white")
    for i, line in enumerate(lines):
        draw.text((25, banner + 44 + i*(size+18)), line, fill=ink, font=font)
    stream = io.BytesIO()
    img.save(stream, format="JPEG", quality=47 if idx % 5 == 0 else 90)
    return stream.getvalue()


def measurements(data, reference, expected, decision):
    record = {}
    for name, baseline in (("baseline", True), ("improved", False)):
        start = perf_counter()
        preview = image_preview(data, baseline=baseline)
        job, assessment = {}, "Insufficient information"
        if preview.text:
            report = investigate(InvestigationRequest(text=preview.text, retrieve_public_source=False))
            job = report.extraction.job.model_dump()
            assessment = report.decision.assessment
        original, actual = words(reference), words(preview.text)
        record[name] = {"preview": preview.model_dump(mode="json"), "word_errors": distance(original, actual),
                        "words": len(original), "char_errors": distance(" ".join(original), " ".join(actual)),
                        "chars": len(" ".join(original)), "matches": sum(job.get(k) == v for k,v in expected.items()),
                        "fields": len(expected), "decision": assessment, "expected_decision": decision,
                        "seconds": round(perf_counter()-start, 3), "fields_actual": {k:job.get(k) for k in expected}}
    return record


def run(image):
    with (OUT / "fake_job_postings.csv").open(encoding="utf8", newline="") as source:
        rows = {int(row["job_id"]): row for row in csv.DictReader(source) if int(row["job_id"]) in HOLDOUT}
    cases = []
    for idx, identifier in enumerate(HOLDOUT):
        row = rows[identifier]
        title = " ".join(row["title"].strip().split())
        position = f"Job title: {title}"
        kind = row["employment_type"].strip() or "Full-time"
        # Preserve public occupational labels; remove the original organization and all contact details.
        alias = f"Anonymized Employer {identifier}"
        details = [f"Company: {alias}", position, f"Employment type: {kind}"]
        text = "\n".join(details)
        cases.append((str(identifier), render(details, idx, STYLES[idx % len(STYLES)]), text,
                      {"company_name": alias, "job_title": title, "employment_type": kind},
                      "Insufficient information"))
    stop = Event()
    peaks = []

    def sample():
        process = psutil.Process()
        while not stop.wait(0.1):
            total = process.memory_info().rss
            for child in process.children(recursive=True):
                try:
                    total += child.memory_info().rss
                except psutil.NoSuchProcess:
                    pass
            peaks.append(total)

    sampler = Thread(target=sample, daemon=True)
    sampler.start()
    results = []
    try:
        with patch.object(models, "chat", side_effect=no_model):
            for key, data, text, expected, decision in cases:
                metrics = measurements(data, text, expected, decision)
                results.append({"id": key, "style": STYLES[(len(results)) % len(STYLES)], **metrics})
                print(key, metrics["baseline"]["word_errors"], metrics["improved"]["word_errors"], flush=True)
        original_result = {}
        for name, baseline in (("baseline", True), ("improved", False)):
            preview = image_preview(image.read_bytes(), baseline=baseline)
            left, right = words(INSTAGRAM_EXPECTED), words(preview.text)
            original_result[name] = {"text": preview.text, "strategy": preview.strategy, "seconds": preview.seconds,
                                     "word_errors": distance(left, right), "words": len(left),
                                     "char_errors": distance(" ".join(left), " ".join(right)), "chars": len(" ".join(left))}
    finally:
        stop.set()
        sampler.join()
    summary = {}
    for mode in ("baseline", "improved"):
        entries = [row[mode] for row in results]
        summary[mode] = {name: sum(entry[name] for entry in entries)
                         for name in ("word_errors", "words", "char_errors", "chars", "matches", "fields")}
        summary[mode].update(agreement=sum(entry["decision"] == entry["expected_decision"] for entry in entries),
                             false_reassurance=sum(entry["decision"].startswith("Verified vacancy") for entry in entries),
                             false_accusation=sum(entry["decision"] == "High fraud risk" for entry in entries),
                             mean_seconds=mean(entry["seconds"] for entry in entries))
    (OUT / "improvements-ocr-holdout.json").write_text(json.dumps({"summary": summary, "cases": results,
        "original_instagram": original_result, "peak_working_set": max(peaks, default=0)}, ensure_ascii=False, indent=2),
        encoding="utf8")
    print(summary, flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("screenshot", type=Path)
    run(parser.parse_args().screenshot)
