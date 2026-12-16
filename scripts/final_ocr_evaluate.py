"""Frozen, independent OCR holdout for the production image path.

The manifest is written before any OCR call.  It contains the reference
transcription and critical fields so a later run cannot tune expected values
to the recognizer output.
"""
from __future__ import annotations

import io
import json
import os
import re
from pathlib import Path
from statistics import mean
from time import perf_counter

import psutil
from PIL import Image, ImageDraw, ImageFont, ImageFilter

from backend.image_input import image_preview
from scripts.phase6_images import distance

OUT = Path("data/evaluation/ocr-final")
CSV = Path("data/evaluation/fake_job_postings.csv")
IDS = [151, 152, 153, 154, 155, 156, 157, 158, 159, 160, 161, 162, 163, 164, 165, 166, 167, 168, 169, 170]
STYLES = ("plain", "photo", "dark", "small", "tilted")


def render(lines: list[str], idx: int) -> bytes:
    family = "arial.ttf" if idx % 3 else "calibri.ttf"
    size = 15 if idx % 5 == 3 else 23
    font = ImageFont.truetype(f"C:/Windows/Fonts/{family}", size)
    width = max(620, max(font.getlength(line) for line in lines) + 64)
    height = 54 + (size + 16) * len(lines)
    img = Image.new("RGB", (int(width), int(height)), (245, 244, 236))
    draw = ImageDraw.Draw(img)
    # Controlled background and layout variation, including a photograph-like
    # gradient and a dark social-card layout, without changing the reference.
    if idx % 5 == 1:
        for y in range(img.height):
            shade = 30 + int(80 * y / max(1, img.height))
            draw.line((0, y, img.width, y), fill=(shade, shade + 22, shade + 45))
    elif idx % 5 == 2:
        draw.rectangle((0, 0, img.width, img.height), fill=(25, 45, 64))
    draw.text((24, 22), "RECRUITMENT POSTING", font=font, fill=(255, 196, 80) if idx % 5 == 2 else (35, 63, 56))
    ink = (245, 245, 245) if idx % 5 == 2 else (30, 35, 38)
    for row, line in enumerate(lines):
        draw.text((24, 54 + row * (size + 16)), line, font=font, fill=ink)
    if idx % 5 == 4:
        img = img.rotate(2.4, expand=True, fillcolor=(240, 239, 232))
    if idx % 5 == 3:
        img = img.resize((max(1, img.width // 2), max(1, img.height // 2)), Image.Resampling.LANCZOS)
    if idx % 7 == 0:
        img = img.filter(ImageFilter.GaussianBlur(0.45))
    stream = io.BytesIO()
    img.save(stream, format="JPEG", quality=48 if idx % 6 == 0 else 90)
    return stream.getvalue()


def tokens(value: str) -> list[str]:
    return re.findall(r"[a-z0-9@._:/-]+", value.casefold())


def evaluate(data: bytes, reference: str, fields: dict[str, str], baseline: bool) -> dict:
    process = psutil.Process(os.getpid())
    before = process.memory_info().rss
    started = perf_counter()
    preview = image_preview(data, baseline=baseline)
    elapsed = perf_counter() - started
    after = process.memory_info().rss
    actual = preview.text
    ref_words, out_words = tokens(reference), tokens(actual)
    ref_chars, out_chars = " ".join(ref_words), " ".join(out_words)
    lowered = actual.casefold()
    recovered = {name: bool(value and value.casefold() in lowered) for name, value in fields.items()}
    return {"preview": preview.model_dump(mode="json"), "cer": distance(ref_chars, out_chars) / max(1, len(ref_chars)),
            "wer": distance(ref_words, out_words) / max(1, len(ref_words)), "critical": recovered,
            "critical_correct": sum(recovered.values()), "critical_total": len(recovered),
            "seconds": round(elapsed, 3), "rss_delta": max(0, after - before)}


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    rows = {}
    with CSV.open(encoding="utf-8", newline="") as handle:
        import csv
        rows = {int(row["job_id"]): row for row in csv.DictReader(handle)}
    cases = []
    for idx, ident in enumerate(IDS):
        row = rows[ident]
        title = " ".join(row["title"].split())
        company = f"Independent Holdout Employer {ident}"
        text = "\n".join([f"Company: {company}", f"Job title: {title}", "Location: Remote",
                            f"Job ID: H-{ident}", "Salary: USD 72,000 per year", "Contact: hiring@example.org",
                            "Apply: https://jobs.example.org/apply/H-" + str(ident),
                            "Responsibilities: coordinate delivery and report outcomes.",
                            "Qualifications: relevant degree and clear communication."])
        fields = {"company_name": company, "job_title": title, "job_id": f"H-{ident}",
                  "location": "Remote", "contact_email": "hiring@example.org",
                  "application_url": f"https://jobs.example.org/apply/H-{ident}"}
        cases.append({"id": str(ident), "reference": text, "fields": fields,
                      "style": STYLES[idx % len(STYLES)], "image": render(text.splitlines(), idx)})
    # Freeze references and images before invoking either recognizer.
    (OUT / "manifest.json").write_text(json.dumps([
        {k: v for k, v in case.items() if k != "image"} for case in cases], ensure_ascii=False, indent=2), encoding="utf-8")
    for case in cases:
        (OUT / f"{case['id']}.jpg").write_bytes(case["image"])
    results, peaks = [], []
    for case in cases:
        row = {"id": case["id"], "style": case["style"]}
        for name, baseline in (("baseline", True), ("improved", False)):
            result = evaluate(case["image"], case["reference"], case["fields"], baseline)
            row[name] = result
            peaks.append(result["rss_delta"])
        results.append(row)
        print(case["id"], row["baseline"]["critical_correct"], row["improved"]["critical_correct"], flush=True)
    summary = {}
    for mode in ("baseline", "improved"):
        vals = [row[mode] for row in results]
        summary[mode] = {"cases": len(vals), "cer": sum(v["cer"] * len(tokens(cases[i]["reference"])) for i, v in enumerate(vals)) /
                         max(1, sum(len(tokens(cases[i]["reference"])) for i in range(len(vals)))),
                         "wer": mean(v["wer"] for v in vals),
                         "critical_correct": sum(v["critical_correct"] for v in vals),
                         "critical_total": sum(v["critical_total"] for v in vals),
                         "mean_seconds": mean(v["seconds"] for v in vals),
                         "quality_counts": {q: sum(v["preview"]["quality"] == q for v in vals) for q in ("readable", "limited", "unreadable")}}
    (OUT / "results.json").write_text(json.dumps({"summary": summary, "cases": results}, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(summary, indent=2), flush=True)


if __name__ == "__main__":
    main()
