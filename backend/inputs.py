import io
import os
import re
import shutil
import subprocess
from pathlib import Path

import cv2
import pymupdf as fitz
import numpy as np
import pytesseract
from PIL import Image, ImageOps, UnidentifiedImageError

MAX_BYTES = 8 * 1024 * 1024
MAX_TEXT = 24000
MAX_PAGES = 8
MAX_PIXELS = 12_000_000


def ocr_status(required=("eng", "urd")) -> dict:
    executable = os.getenv("TESSERACT_CMD") or shutil.which("tesseract")
    if not executable:
        for directory in (Path(__file__).resolve().parents[1] / ".venv",
                          os.getenv("ProgramW6432"), os.getenv("PROGRAMFILES"),
                          os.getenv("ProgramFiles(x86)"),
                          Path(os.getenv("LOCALAPPDATA", "")) / "Programs"):
            candidate = Path(directory) / "Tesseract-OCR" / "tesseract.exe" if directory else None
            if candidate and candidate.is_file():
                executable = str(candidate)
                break
    if not executable:
        return {"state": "missing", "languages": []}
    try:
        result = subprocess.run([executable, "--list-langs"], capture_output=True, check=True,
                                encoding="utf-8", errors="replace", timeout=4,
                                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    except (OSError, subprocess.SubprocessError):
        return {"state": "unavailable", "languages": []}
    languages = [line for line in map(str.strip, result.stdout.splitlines())
                 if re.fullmatch(r"[A-Za-z0-9_/]+", line)]
    pytesseract.pytesseract.tesseract_cmd = executable
    return {"state": "ready" if set(required).issubset(languages) else "incomplete",
            "languages": languages}


def ocr_languages() -> list[str]:
    return ocr_status()["languages"]


def image_ocr(image: Image.Image, languages: list[str]) -> tuple[str, float]:
    if image.width * image.height > MAX_PIXELS:
        raise ValueError("Image exceeds the 12 megapixel limit.")
    selected = [language for language in ("eng", "urd") if language in languages]
    if not selected:
        raise RuntimeError("Tesseract with eng and urd recognition files is required for OCR.")
    gray = np.array(ImageOps.exif_transpose(image).convert("L"))
    processed = cv2.normalize(gray, None, 0, 255, cv2.NORM_MINMAX)
    try:
        result = pytesseract.image_to_data(
            Image.fromarray(processed), lang="+".join(selected),
            config="--psm 3", output_type=pytesseract.Output.DICT, timeout=18,
        )
    except (OSError, RuntimeError, pytesseract.TesseractError) as error:
        raise ValueError("OCR failed or exceeded its time limit.") from error
    lines = {}
    confidence = []
    for index, word in enumerate(result["text"]):
        if word.strip():
            key = tuple(result[field][index] for field in ("block_num", "par_num", "line_num"))
            lines.setdefault(key, []).append(word)
            confidence.append(max(0, float(result["conf"][index])))
    return "\n".join(" ".join(words) for words in lines.values()), (
        sum(confidence) / len(confidence) if confidence else 0
    )


def preview(content: bytes, kind: str) -> tuple[str, list[str]]:
    if not content or len(content) > MAX_BYTES:
        raise ValueError("The file must be between 1 byte and 8 MiB.")
    warnings = []
    languages = ocr_languages()
    scores = []
    try:
        if kind == "image":
            with Image.open(io.BytesIO(content), formats=["JPEG", "PNG"]) as image:
                text, score = image_ocr(image, languages)
                scores.append(score)
        else:
            if not content.startswith(b"%PDF-"):
                raise ValueError("Expected a PDF file.")
            pages = []
            with fitz.open(stream=content, filetype="pdf") as document:
                if document.needs_pass or not 1 <= len(document) <= MAX_PAGES:
                    raise ValueError("Use an unencrypted PDF with one to eight pages.")
                for page in document:
                    page_text = page.get_text()
                    if not page_text.strip():
                        scale = min(2, (MAX_PIXELS / max(1, page.rect.width * page.rect.height)) ** 0.5)
                        pixmap = page.get_pixmap(matrix=fitz.Matrix(scale, scale), colorspace=fitz.csRGB)
                        page_text, score = image_ocr(
                            Image.frombytes("RGB", (pixmap.width, pixmap.height), pixmap.samples),
                            languages,
                        )
                        scores.append(score)
                    pages.append(page_text)
            text = "\n".join(pages)
    except (UnidentifiedImageError, Image.DecompressionBombError, OSError, fitz.FileDataError) as error:
        raise ValueError("The file could not be read as the selected format.") from error
    if scores and min(scores) < 65:
        warnings.append("OCR confidence is low. Review and correct the extracted text.")
    if scores and not {"eng", "urd"}.issubset(languages):
        warnings.append("One OCR language is missing. Install both eng and urd recognition files.")
    if len(text) > MAX_TEXT:
        warnings.append("Extracted text was truncated to 24,000 characters.")
    return text[:MAX_TEXT], warnings

