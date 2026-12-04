from base64 import b64encode
from datetime import datetime
from functools import lru_cache
from html import escape
from pathlib import Path
from urllib.parse import urlsplit

ASSETS = Path(__file__).resolve().parent / "assets"
STAMPS = {
    "VERIFIED": "verified",
    "LIKELY LEGITIMATE": "likely",
    "UNVERIFIED": "unverified",
    "SUSPICIOUS": "suspicious",
    "LIKELY FRAUDULENT": "fraudulent",
}


@lru_cache
def artwork(name):
    payload = b64encode((ASSETS / f"{name}.svg").read_bytes()).decode("ascii")
    return f"data:image/svg+xml;base64,{payload}"


def image(name, alt="", css=""):
    return f'<img class="{css}" src="{artwork(name)}" alt="{escape(alt, quote=True)}">'


def case_number(identifier):
    return f"JS-{identifier[:8].upper()}"


def note(value):
    return f'<p class="js-note">{escape(value)}</p>'


def timestamp(value):
    if not value:
        return "Time unavailable"
    try:
        return datetime.fromisoformat(value).astimezone().strftime("%d %b %Y · %H:%M %Z")
    except ValueError:
        return value


def stamp(classification, label=None):
    style = STAMPS.get(classification, "unverified")
    return f'<span class="js-stamp js-{style}">{escape(label or classification)}</span>'


def safe_url(value):
    try:
        parts = urlsplit(value)
        if parts.scheme in {"http", "https"} and parts.hostname and parts.username is None:
            return value
    except (ValueError, TypeError):
        pass
    return ""


def text_block(value, *, rtl=False):
    direction = "rtl" if rtl else "auto"
    lang = ' lang="ur"' if rtl else ""
    return f'<p class="js-copy" dir="{direction}"{lang}>{escape(str(value))}</p>'
