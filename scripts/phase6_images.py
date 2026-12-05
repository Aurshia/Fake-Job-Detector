"""Generate synthetic recruitment screenshots and measure local image processing."""

import io
import json
from pathlib import Path
from statistics import mean

import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFont, ImageFilter

from backend.content_risk import assess_content
from backend.image_input import image_preview
from backend.job_extraction import extract_job
from scripts.phase5_evaluate import no_model
from unittest.mock import patch
from backend import models

ROOT = Path("data/evaluation/phase6-images")
URL = "https://example.org/job?ref=A%2FB"
AD = ("Company: Amber Tools\nJob title: Tool Technician\nJob ID: T-812\n"
      "Location: Lahore\nContact email: jobs@example.org\nApply: " + URL)
FEE = ("Company: Fictional Agency\nJob title: Warehouse Associate\n"
       "You must pay a registration fee before the interview.")
CHAT = ("Recruiter: We can schedule your interview tomorrow.\n"
        "Recruiter: Applicants must submit a processing fee.\n"
        "Applicant: Please send the official vacancy link.")
TESTS = [
    ("clear-poster", AD, 30, "plain", False), ("jpeg-poster", AD, 30, "jpeg", False),
    ("smaller-poster", AD, 13, "small", False), ("light-social-ad", AD, 26, "tint", False),
    ("inverted-social-ad", AD, 24, "dark", False), ("blurred-poster", AD, 19, "blur", False),
    ("cropped-contact", "Contact email: jobs@example.org\nApply: " + URL, 22, "plain", False),
    ("offer-letter", "Company: Imaginary Studio\nJob title: Image Editor\nJob ID: D-715\nLocation: Karachi", 31, "plain", False),
    ("ordinary-chat", "Recruiter: Please send your resume.\nApplicant: I will use the official site.", 22, "chat", False),
    ("fee-poster", FEE, 25, "plain", False), ("fee-chat", CHAT, 23, "chat", False),
    ("fee-chat-small", CHAT, 12, "small", False), ("fee-social", FEE, 24, "tint", False),
    ("warn-poster", "Do not pay a registration fee.\nWe never collect payments before interviews.", 24, "plain", False),
    ("qr-poster", AD, 24, "plain", True), ("qr-offer", FEE, 24, "plain", True),
    ("qr-only", "", 26, "plain", True), ("blank", "", 24, "plain", False),
    ("overcompressed", AD, 10, "degraded", False), ("unicode-glyph", "Job title: Clerk\nLocation: Islamabad", 22, "dark", False),
    ("invalid", "", 20, "invalid", False), ("unsupported", "", 20, "bmp", False),
]


def render(text, size, style, qr):
    font = ImageFont.truetype("C:/Windows/Fonts/arial.ttf", size)
    lines = text.splitlines()
    width = max([350, *(round(font.getlength(line)) + 55 for line in lines)])
    height = max(125, len(lines) * (size + 13) + 45)
    if qr:
        height += 245
    background = {"dark": "#1c2432", "chat": "#e6f3ea", "tint": "#f9ecd4"}.get(style, "#ffffff")
    img = Image.new("RGB", (width, height), background)
    draw = ImageDraw.Draw(img)
    for i, line in enumerate(lines):
        draw.text((24, 22 + i * (size + 13)), line, font=font, fill="#f2f3f6" if style == "dark" else "#1d1e20")
    if qr:
        grid = cv2.QRCodeEncoder_create().encode(URL)
        qr_img = Image.fromarray(np.pad(grid, 3, constant_values=255)).resize((225, 225), Image.Resampling.NEAREST)
        img.paste(qr_img, (width - 245, height - 235))
    if style in {"blur", "degraded"}:
        img = img.filter(ImageFilter.GaussianBlur(0.85 if style == "blur" else 1.1))
    stream = io.BytesIO()
    if style == "invalid":
        return b"not an image"
    kind = "BMP" if style == "bmp" else "JPEG" if style in {"jpeg", "degraded"} else "PNG"
    img.save(stream, format=kind, quality=17 if style == "degraded" else 92)
    return stream.getvalue()


def distance(left, right):
    row = list(range(len(right) + 1))
    for i, a in enumerate(left, 1):
        next_row = [i]
        for j, b in enumerate(right, 1):
            next_row.append(min(next_row[-1]+1, row[j]+1, row[j-1]+(a != b)))
        row = next_row
    return row[-1]


def run():
    ROOT.mkdir(parents=True, exist_ok=True)
    rows = []
    for name, original, size, style, qr in TESTS:
        data = render(original, size, style, qr)
        path = ROOT / (name + (".jpg" if style in {"jpeg", "degraded"} else ".png"))
        path.write_bytes(data)
        row = {"id": name, "path": str(path), "expected_text": original, "expected_qr": URL if qr else None}
        try:
            preview = image_preview(data)
        except ValueError as error:
            assert style in {"invalid", "bmp"}
            rows.append(row | {"expected_rejection": True, "error": str(error)})
            continue
        assert style not in {"invalid", "bmp"}
        for word in preview.words:
            assert preview.text[word.start:word.end] == word.text
        with patch.object(models, "chat", side_effect=no_model):
            extracted = extract_job(preview.text).job if preview.text else None
            reference = extract_job(original).job if original else None
        critical = ["company_name", "job_title", "job_id", "location", "contact_email", "application_urls"]
        compared_fields = [key for key in critical if reference and getattr(reference, key)]
        matches = [key for key in compared_fields if extracted and getattr(extracted, key) == getattr(reference, key)]
        observed = [item.category for item in assess_content(preview.text, use_llm=False).indicators
                    if item.certainty == "confirmed_in_text"] if preview.text else []
        expected = ["advance_fee"] if original in (FEE, CHAT) else []
        actual, expected_text = " ".join(preview.text.split()), " ".join(original.split())
        rows.append(row | {"preview": preview.model_dump(mode="json"), "critical_total": len(compared_fields),
                           "critical_correct": matches, "expected_indicators": expected, "actual_indicators": observed,
                           "char_edits": distance(expected_text, actual), "chars": len(expected_text),
                           "word_edits": distance(expected_text.split(), actual.split()), "word_count": len(expected_text.split())})
        print(name, preview.seconds, "text", len(actual), "QR", bool(preview.qr_urls), flush=True)
    valid = [row for row in rows if "preview" in row]
    metrics = {"cases": len(rows), "valid": len(valid),
               "char_edits": sum(row["char_edits"] for row in valid), "chars": sum(row["chars"] for row in valid),
               "word_edits": sum(row["word_edits"] for row in valid), "words": sum(row["word_count"] for row in valid),
               "critical_correct": sum(len(row["critical_correct"]) for row in valid),
               "critical_total": sum(row["critical_total"] for row in valid),
               "qr_correct": sum(row["expected_qr"] in row["preview"]["qr_urls"] for row in valid if row["expected_qr"]),
               "qr_total": sum(bool(row["expected_qr"]) for row in valid),
               "indicator_agreement": sum(row["expected_indicators"] == row["actual_indicators"] for row in valid),
               "mean_seconds": mean(row["preview"]["seconds"] for row in valid)}
    print(metrics)
    (ROOT.parent / "phase6-ocr.json").write_text(json.dumps({"metrics": metrics, "cases": rows}, indent=2),
                                                 encoding="utf-8")


if __name__ == "__main__":
    run()
