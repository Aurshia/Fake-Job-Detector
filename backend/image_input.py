"""English OCR and QR extraction from bounded, locally decoded images."""

from io import BytesIO
import re
from time import perf_counter

import cv2
import numpy as np
import pytesseract
from PIL import Image, ImageOps, UnidentifiedImageError
from pydantic import BaseModel, Field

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
    quality: str = "readable"
    mean_confidence: float = 0
    strategy: str = "baseline"
    attempts: int = 1
    quality_score: float = 0
    quality_reasons: list[str] = Field(default_factory=list)


def _open_image(content):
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
            return rotated
    except (UnidentifiedImageError, Image.DecompressionBombError, OSError, SyntaxError) as error:
        raise ValueError("The upload is not a readable PNG or JPEG image.") from error


def load_image(content):
    return _open_image(content).convert("L")


def load_color_image(content):
    """Decode once in colour for layout/foreground analysis."""
    return _open_image(content).convert("RGB")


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


def image_preview(content, *, crop=None, retry=False, baseline=False):
    started = perf_counter()
    image = load_color_image(content)
    if ocr_status(("eng",))["state"] != "ready":
        raise RuntimeError("English OCR is unavailable. Install Tesseract with eng.traineddata or set TESSERACT_CMD.")
    color = np.asarray(image)
    gray = cv2.cvtColor(color, cv2.COLOR_RGB2GRAY)
    height, width = gray.shape
    left, top, right, bottom = 0, 0, width, height
    if crop is not None:
        if len(crop) != 4 or not (0 <= crop[0] < crop[2] <= 100 and 0 <= crop[1] < crop[3] <= 100):
            raise ValueError("Select a crop inside the original image.")
        left, top, right, bottom = (round(width*crop[0]/100), round(height*crop[1]/100),
                                    round(width*crop[2]/100), round(height*crop[3]/100))
        if right - left < 48 or bottom - top < 48:
            raise ValueError("Select a larger crop of the advertisement.")
    region = gray[top:bottom, left:right]
    # Keep the unmodified grayscale pass as a reference.  Recruitment posters
    # often use a photograph or a coloured/halftone background, so a single
    # CLAHE pass is not a reliable preprocessing strategy.
    samples = [(region, left, top, "original contrast", 11, "raw")]
    screenshot = (height > 1.45 * width and np.median(gray[:height//9]) < 65 and
                  np.median(gray[-height//10:]) < 70 and np.median(gray[height//3:height*3//5]) > 145)
    if not baseline:
        if crop is None and screenshot:
            # Common portrait screenshots contain interface bands above and below the content.
            edge = round(height * 0.11)
            samples.append((gray[edge:height-edge], 0, edge, "center crop", 11, "clahe"))
        samples.extend([(region, left, top, "local contrast", 6, "clahe"),
                        (region, left, top, "local contrast", 11, "clahe"),
                        (region, left, top, "adaptive threshold", 6, "adaptive"),
                        (region, left, top, "adaptive threshold", 11, "adaptive"),
                        (region, left, top, "background removal", 11, "blackhat")])

    best = None
    attempts = 0
    failures = []
    for subject, x, y, name, psm, variant in samples:
        attempts += 1
        try:
            words, text, truncated = recognize(subject, x, y, psm, variant)
        except (pytesseract.TesseractError, OSError, RuntimeError) as error:
            failures.append(error)
            continue
        if not baseline:
            words, text = clean_recognition(words, text, height if screenshot and crop is None else None)
        quality, confidence, score, reasons = assess_words(words)
        candidate = (words, text, truncated, quality, confidence, score, f"{name} · PSM {psm}", reasons)
        # A high-scoring candidate with symbol soup must not displace a
        # genuinely readable candidate.  Quality class is the primary key;
        # score only breaks ties within the same class.
        rank = {"unreadable": 0, "limited": 1, "readable": 2}[quality]
        best_rank = -1 if best is None else {"unreadable": 0, "limited": 1, "readable": 2}[best[3]]
        if best is None or (rank, score) > (best_rank, best[5] + 0.001):
            best = candidate
    date_needs_line = bool(re.search(r"\b(?:date|closing)\b", best[1], re.I) and
                           not re.search(r"\b\d{4}\b", best[1])) if best else True
    needs_line_pass = (best is None or best[3] != "readable" or
                       not re.search(r"[\w.+-]+@[\w.-]+", best[1]) or date_needs_line)
    line_candidate = None if baseline or not needs_line_pass else recognize_line_segments(color, width, height)
    if line_candidate is not None:
        line_words, line_text, line_quality, line_confidence, line_score, line_reasons = line_candidate
        rank = {"unreadable": 0, "limited": 1, "readable": 2}[line_quality]
        best_rank = -1 if best is None else {"unreadable": 0, "limited": 1, "readable": 2}[best[3]]
        candidate = (line_words, line_text, False, line_quality, line_confidence, line_score,
                     "colour line segmentation · PSM 7", line_reasons)
        if best is None or (rank, line_score) > (best_rank, best[5] + 0.001):
            best = candidate
    if best is None:
        raise RuntimeError("Tesseract could not process the image within the local OCR limits.") from (
            failures[-1] if failures else None)
    words, text, truncated, quality, confidence, score, strategy, reasons = best
    # A dashboard/social screenshot can have excellent OCR confidence while
    # the extracted text is mostly browser chrome rather than the advert.  Do
    # not call that input reliable: it must be reviewed or cropped by the user.
    if interface_text_detected(text, width, height):
        quality = "limited"
        reasons = [*reasons, "interface text detected outside the advertisement"]
    warnings = ["OCR output reached the advertisement length limit."] if truncated else []
    if quality != "readable":
        warnings.append("The advertisement could not be read reliably. Crop or retry the image, and review or correct the text.")
    warnings.extend(f"OCR quality: {reason}." for reason in reasons)
    payloads = decode_qr(gray)
    return ImagePreview(text=text, words=words, qr_payloads=payloads,
                        qr_urls=[value for value in payloads if qr_url(value)], width=width, height=height,
                        warnings=warnings, seconds=round(perf_counter()-started, 3), quality=quality,
                        mean_confidence=round(confidence, 1), strategy=strategy, attempts=attempts,
                        quality_score=round(max(0.0, min(100.0,
                            confidence * sum(1 for word in words if word.confidence >= 55 and
                                             re.search(r"[A-Za-z0-9]{2}", word.text)) / max(1, len(words)))), 1),
                        quality_reasons=list(dict.fromkeys(reasons)))


def recognize(gray, x, y, psm, variant):
    """Run one bounded Tesseract pass over a named, deterministic variant."""
    # Slices used by line segmentation are non-contiguous NumPy views;
    # OpenCV normalization can otherwise alter the view in place and corrupt
    # the subsequent threshold variant.
    gray = np.ascontiguousarray(gray)
    longest = max(gray.shape)
    scale = (min(2, 1800 / longest) if variant in {"line", "line_otsu"} else
             min(3, 1900 / longest) if variant in {"clahe", "adaptive", "blackhat"} else
             min(2, 1400 / longest) if longest < 1100 else min(1, 2300 / longest))
    already_scaled = False
    normalized = cv2.normalize(gray, None, 0, 255, cv2.NORM_MINMAX)
    if variant == "raw":
        prepared = normalized
    elif variant == "clahe":
        prepared = cv2.createCLAHE(clipLimit=2.1, tileGridSize=(8, 8)).apply(gray)
    elif variant == "adaptive":
        local = cv2.createCLAHE(clipLimit=2.1, tileGridSize=(8, 8)).apply(gray)
        prepared = cv2.adaptiveThreshold(local, 255, cv2.ADAPTIVE_THRESH_GAUSSIAN_C,
                                         cv2.THRESH_BINARY, 31, 11)
    elif variant == "blackhat":
        local = cv2.createCLAHE(clipLimit=2.0, tileGridSize=(8, 8)).apply(gray)
        kernel = cv2.getStructuringElement(cv2.MORPH_RECT, (31, 31))
        foreground = cv2.morphologyEx(local, cv2.MORPH_BLACKHAT, kernel)
        prepared = cv2.threshold(foreground, 0, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU)[1]
    elif variant == "line":
        line_gray = cv2.resize(gray, None, fx=scale, fy=scale, interpolation=cv2.INTER_CUBIC) if scale != 1 else gray
        prepared = cv2.adaptiveThreshold(line_gray, 255, cv2.ADAPTIVE_THRESH_GAUSSIAN_C,
                                         cv2.THRESH_BINARY, 15, 11)
        already_scaled = True
    elif variant == "line_otsu":
        line_gray = cv2.resize(gray, None, fx=scale, fy=scale, interpolation=cv2.INTER_CUBIC) if scale != 1 else gray
        prepared = cv2.threshold(line_gray, 0, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU)[1]
        already_scaled = True
    else:
        prepared = normalized
    # Tesseract needs enough pixels for small poster fonts.  Upscaling is
    # capped to avoid unbounded memory use on large uploads.
    if float(np.median(prepared)) < 105 and variant in {"raw", "clahe"}:
        prepared = cv2.bitwise_not(prepared)
    if scale != 1 and not already_scaled:
        prepared = cv2.resize(prepared, None, fx=scale, fy=scale, interpolation=(
            cv2.INTER_CUBIC if scale > 1 else cv2.INTER_AREA))
    data = pytesseract.image_to_data(Image.fromarray(prepared), lang="eng", config=f"--psm {psm}",
                                    output_type=pytesseract.Output.DICT, timeout=10)

    parts, words, truncated = [], [], False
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
            truncated = True
            break
        cursor = start + len(value)
        a, b, w, h = (round(data[key][i] / scale) for key in ("left", "top", "width", "height"))
        box = (x+a, y+b, w, h)
        words.append(ImageWord(text=value, start=start, end=cursor, box=box, confidence=float(data["conf"][i])))
        parts.extend((separator, value))
        previous = line
    return words, "".join(parts), truncated


def recognize_line_segments(color, width, height):
    """Recognize separated poster lines using colour luminance.

    Full-frame OCR is easily distracted by faces, logos and blurred scenery.
    A high-luminance projection finds likely text rows without knowing the
    employer or the advertised wording. Each row is OCR'd independently with
    adaptive and Otsu variants, then concatenated in reading order.
    """
    hsv = cv2.cvtColor(color, cv2.COLOR_RGB2HSV)
    luminance = hsv[:, :, 2]
    scale = min(2.0, 1800 / max(luminance.shape))
    enlarged = cv2.resize(luminance, None, fx=scale, fy=scale, interpolation=cv2.INTER_CUBIC)
    # White recruitment copy over photographs is usually high-luminance even
    # when the overall poster histogram is dark. A fixed foreground cutoff is
    # more stable than a global percentile dominated by the photograph.
    threshold = 190
    binary = cv2.threshold(enlarged, threshold, 255, cv2.THRESH_BINARY)[1]
    projection = (binary > 0).sum(axis=1)
    active = projection > max(8, int(enlarged.shape[1] * 0.015))
    runs, start, gap = [], None, 0
    for index, value in enumerate(active):
        if value:
            if start is None:
                start = index
            gap = 0
        elif start is not None:
            gap += 1
            if gap > 8:
                end = index - gap
                if end - start >= 8:
                    runs.append((max(0, start - 8), min(len(active), end + 8)))
                start, gap = None, 0
    if start is not None and len(active) - start >= 8:
        runs.append((max(0, start - 8), len(active)))
    if not runs:
        return None
    selected = []
    for y1, y2 in runs:
        # Very large edge bands are usually a photo or a screenshot border,
        # not one text line. Keep large title rows but discard full-frame bands.
        if y2 - y1 > 220:
            continue
        top = max(0, round(y1 / scale) - 8)
        bottom = min(height, round(y2 / scale) + 8)
        if bottom - top < 8:
            continue
        row = luminance[top:bottom]
        candidates = []
        for variant in ("line", "line_otsu", "raw"):
            try:
                words, text, truncated = recognize(row, 0, top, 7, variant)
            except (pytesseract.TesseractError, OSError, RuntimeError):
                continue
            quality, confidence, score, reasons = assess_words(words)
            if text.strip():
                candidates.append((quality, confidence, score, words, text.strip(), reasons))
        if not candidates:
            continue
        chosen = max(candidates, key=lambda item: ({"unreadable": 0, "limited": 1, "readable": 2}[item[0]], item[2]))
        # Drop isolated punctuation/background blobs while retaining
        # low-confidence but alphanumeric contact tokens (emails and dates
        # are often lighter than the rest of a poster).
        valid_words = [word for word in chosen[3]
                       if re.search(r"[A-Za-z0-9]{2}|@", word.text)]
        if not valid_words:
            continue
        if chosen[0] == "unreadable" and len(valid_words) < 2 and not any(
                "@" in word.text or re.search(r"\d", word.text) for word in valid_words):
            continue
        selected.append((chosen[0], chosen[1], chosen[2], valid_words,
                         " ".join(word.text for word in valid_words), chosen[5]))
    if len(selected) < 2:
        return None
    words, lines, offset = [], [], 0
    for _, _, _, row_words, line, _ in selected:
        if lines:
            offset += 1
        lines.append(line)
        for word in row_words:
            words.append(word.model_copy(update={"start": offset + word.start,
                                                 "end": offset + word.end}))
        offset += len(line)
    text = "\n".join(lines)
    quality, confidence, score, reasons = assess_words(words)
    return words, text, quality, confidence, score, reasons


def assess_words(words):
    confidence = sum(word.confidence for word in words) / max(1, len(words))
    readable = [word for word in words if word.confidence >= 55 and re.search(r"[a-zA-Z0-9]{2}", word.text)]
    useful = sum(min(len(word.text), 28) * word.confidence / 100 for word in readable)
    count = len(readable)
    total_chars = sum(len(word.text) for word in words)
    alpha_chars = sum(ch.isalnum() for word in words for ch in word.text)
    replacement = sum(word.text.count("�") for word in words)
    junk = sum(1 for word in words if not re.search(r"[A-Za-z0-9]{2}", word.text))
    valid_ratio = count / max(1, len(words))
    alpha_ratio = alpha_chars / max(1, total_chars)
    junk_ratio = (junk + replacement) / max(1, len(words))
    # Score rewards usable, confident words but explicitly penalises the
    # common failure mode where Tesseract emits symbol soup with high scores.
    score = useful + 12 * valid_ratio + 8 * alpha_ratio - 18 * junk_ratio - 2 * replacement
    reasons = []
    if confidence < 65:
        reasons.append("low mean word confidence")
    if valid_ratio < 0.58:
        reasons.append("many non-word OCR tokens")
    if alpha_ratio < 0.55:
        reasons.append("low alphanumeric content")
    if junk_ratio > 0.22:
        reasons.append("corrupted or symbolic text")
    quality = "readable" if count >= 6 and confidence >= 65 and valid_ratio >= 0.58 and alpha_ratio >= 0.55 and junk_ratio <= 0.22 else (
        "limited" if count >= 2 and confidence >= 35 else "unreadable")
    return quality, confidence, score, reasons


def interface_text_detected(text, width, height):
    """Identify a captured app/browser shell without assuming an employer.

    These labels are application chrome, not advertisement content.  The
    check is intentionally conservative (three or more labels and a sizeable
    canvas) so a normal poster mentioning one generic word is unaffected.
    """
    normalized = re.sub(r"[^a-z ]", " ", text.casefold())
    app_labels = ("workspace", "new investigation", "case files", "methodology",
                  "input mode", "image source", "read image", "local ai ready")
    social_labels = ("reels", "friends", "follow", "share", "reply", "chat on whatsapp")
    if width >= 900 and height >= 700:
        return sum(label in normalized for label in app_labels) >= 3
    # Social-media chrome is commonly captured above/below a poster.  Require
    # a portrait-like canvas and two independent labels to avoid rejecting an
    # advert that simply contains one of these words.
    return height > width * 1.1 and sum(label in normalized for label in social_labels) >= 2


def clean_recognition(words, text, screenshot_height):
    lines, start = [], 0
    index = 0
    for line in text.splitlines():
        end = start + len(line)
        first = index
        while index < len(words) and words[index].start < end:
            index += 1
        current = words[first:index]
        start = end + 1
        if not current or not re.search(r"[A-Za-z0-9]{2}", line):
            continue
        if screenshot_height and (
            current[0].box[1] < 0.12 * screenshot_height or current[0].box[1] > 0.9 * screenshot_height
        ):
            continue
        lines.append(current)
    result, pieces, offset = [], [], 0
    for current in lines:
        pieces.append(" ".join(word.text for word in current))
        for word in current:
            end = offset + len(word.text)
            result.append(word.model_copy(update={"start": offset, "end": end}))
            offset = end + 1
    return result, "\n".join(pieces)
