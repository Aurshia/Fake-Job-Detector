"""English OCR and QR extraction from bounded, locally decoded images."""

from io import BytesIO
from time import perf_counter

import cv2
import numpy as np
import pytesseract
from PIL import Image, ImageOps, UnidentifiedImageError
from pydantic import BaseModel

from backend.inputs import MAX_BYTES, MAX_PIXELS, MAX_TEXT, ocr_status
from backend.source_registry import target


class ImageWord(BaseModel):
    text: str
    start: int
    end: int
    box: tuple[int, int, int, int]
    confidence: float


class ImagePreview(BaseModel):
    text: str
    words: list[ImageWord]
    qr_payloads: list[str]
    qr_urls: list[str]
    width: int
    height: int
    warnings: list[str]
    seconds: float


def load_image(content):
    if not content or len(content) > MAX_BYTES:
        raise ValueError("Use an image between 1 byte and 8 MiB.")
    try:
        with Image.open(BytesIO(content), formats=["PNG", "JPEG"]) as image:
            if image.width * image.height > MAX_PIXELS:
                raise ValueError("Image exceeds the 12 megapixel limit.")
            if getattr(image, "n_frames", 1) > 1:
                raise ValueError("Use a single-frame PNG or JPEG image.")
            rotated = ImageOps.exif_transpose(image)
            if "A" in rotated.getbands() or rotated.info.get("transparency") is not None:
                rgba = rotated.convert("RGBA")
                background = Image.new("RGBA", rgba.size, "white")
                background.alpha_composite(rgba)
                rotated = background
            return rotated.convert("L")
    except (UnidentifiedImageError, Image.DecompressionBombError, OSError, SyntaxError) as error:
        raise ValueError("The upload is not a readable PNG or JPEG image.") from error


def decode_qr(gray):
    detector = cv2.QRCodeDetector()
    scale = min(1, 1500 / max(gray.shape))
    if scale < 1:
        gray = cv2.resize(gray, None, fx=scale, fy=scale, interpolation=cv2.INTER_AREA)
    try:
        found, values, _, _ = detector.detectAndDecodeMulti(gray)
        if not found:
            value, _, _ = detector.detectAndDecode(gray)
            values = (value,)
        if not any(values):
            # Text and graphics can obscure finder patterns on a full poster.
            # Inspect two overlapping bands when the full image yields no code.
            height = gray.shape[0]
            bands = (gray[:height * 2 // 3], gray[height // 3:])
            values = tuple(detector.detectAndDecode(band)[0] for band in bands if min(band.shape) >= 48)
    except (cv2.error, UnicodeError):
        values = ()
    return list(dict.fromkeys(value for value in values if value and len(value) <= 2048))[:12]


def qr_url(value):
    try:
        target(value)
        return True
    except ValueError:
        return False


def image_preview(content):
    started = perf_counter()
    image = load_image(content)
    if ocr_status(("eng",))["state"] != "ready":
        raise RuntimeError("English OCR is unavailable. Install Tesseract with eng.traineddata or set TESSERACT_CMD.")
    gray = np.asarray(image)
    prepared = cv2.normalize(gray, None, 0, 255, cv2.NORM_MINMAX)
    if float(np.median(prepared)) < 105:
        prepared = cv2.bitwise_not(prepared)
    scale = min(2, 1400 / max(image.size)) if max(image.size) < 1100 else min(1, 2300 / max(image.size))
    if scale != 1:
        prepared = cv2.resize(prepared, None, fx=scale, fy=scale, interpolation=(
            cv2.INTER_CUBIC if scale > 1 else cv2.INTER_AREA))
    try:
        data = pytesseract.image_to_data(Image.fromarray(prepared), lang="eng", config="--psm 11",
                                          output_type=pytesseract.Output.DICT, timeout=18)
    except (pytesseract.TesseractError, OSError, RuntimeError) as error:
        raise RuntimeError("Tesseract could not process the image within the local OCR limits.") from error

    parts, words, warnings = [], [], []
    previous = None
    cursor = 0
    for i, token in enumerate(data["text"]):
        value = token.strip()
        if not value:
            continue
        line = tuple(data[key][i] for key in ("block_num", "par_num", "line_num"))
        separator = "" if previous is None else " " if line == previous else "\n"
        start = cursor + len(separator)
        if start + len(value) > MAX_TEXT:
            warnings.append("OCR output reached the advertisement length limit.")
            break
        cursor = start + len(value)
        box = tuple(round(data[key][i] / scale) for key in ("left", "top", "width", "height"))
        words.append(ImageWord(text=value, start=start, end=cursor, box=box, confidence=float(data["conf"][i])))
        parts.extend((separator, value))
        previous = line
    if not words:
        warnings.append("No readable English text was found.")
    elif sum(word.confidence for word in words) / len(words) < 75:
        warnings.append("Some text may be inaccurate. Review fields and contact details before investigating.")
    payloads = decode_qr(gray)
    return ImagePreview(text="".join(parts), words=words, qr_payloads=payloads,
                        qr_urls=[value for value in payloads if qr_url(value)], width=image.width,
                        height=image.height, warnings=warnings, seconds=round(perf_counter()-started, 3))
