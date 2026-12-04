import re
from urllib.parse import unquote, urlsplit

import httpx

EMAIL = re.compile(r"(?<![\w.+-])[\w.+-]+@[a-zA-Z0-9-]+(?:\.[a-zA-Z0-9-]+)+")
URL = re.compile(
    r"""(?<![\w@./-])(?:https?://[^\s<>"“”'‘’\[\]،؛]+|"""
    r"""(?:[a-z0-9](?:[a-z0-9-]*[a-z0-9])?\.)+(?:com|org|net|edu|gov|pk|uk|io|co|jobs|careers|ae|de|au|in|ca|dev|info)"""
    r"""(?=/|\b)(?:/[^\s<>"“”'‘’\[\]،؛]*)?)""",
    re.I,
)
PHONE = re.compile(r"(?<!\w)(?:\+\d{1,3}[\s.-]?\(?\d{2,4}\)?(?:[\s.-]?\d){6,10}|"
                   r"0[1-9]\d{1,3}[\s.-]?\d{6,8})(?![\w/-])")
DATE = re.compile(r"\b(?:20\d{2}-\d{2}-\d{2}|\d{1,2}[/-]\d{1,2}[/-]20\d{2}|"
                  r"\d{1,2}\s+(?:Jan(?:uary)?|Feb(?:ruary)?|Mar(?:ch)?|Apr(?:il)?|May|"
                  r"Jun(?:e)?|Jul(?:y)?|Aug(?:ust)?|Sep(?:tember)?|Oct(?:ober)?|Nov(?:ember)?|"
                  r"Dec(?:ember)?)\s+20\d{2})\b", re.I)
MONEY = re.compile(r"(?:\b(?:PKR|USD|EUR|GBP|AED|SAR|Rs\.?)\s*|[$€£]\s*)\d[\d,]*(?:\.\d+)?"
                   r"|\b\d[\d,]*(?:\.\d+)?\s*(?:PKR|USD|EUR|GBP|AED|SAR|روپے)\b", re.I)
REFERENCE = re.compile(r"(?:\bcase\s*(?:no\.?)?|\bjob\s*(?:id|ref(?:erence)?)|\bvacancy\s*(?:id|ref))"
                       r"\s*[:#]?\s*([A-Z\d][A-Z\d./-]*\d[A-Z\d./-]*)", re.I)
PAYMENT = re.compile(r"registration fee|processing fee|training fee|advance payment|"
                     r"رجسٹریشن فیس|تربیتی فیس|فیس جمع|paise jama|fees? jama", re.I)
PROSE_LISTINGS = (
    re.compile(r"(?m)^\s*(?P<title>[A-Z][\w /&-]{2,65}?) (?:needed|required|wanted) in "
               r"(?P<location>[A-Z][a-z]+(?: [A-Z][a-z]+){0,2}) (?:at|by|for) "
               r"(?P<company>[A-Z][\w &-]{1,85})(?=[.!;\n]|$)"),
    re.compile(r"(?mi)^\s*(?P<company>[\w &-]{2,75}?)\s+ko\s+"
               r"(?P<location>[\w -]{2,45}?)\s+(?:mein|main|men)\s+"
               r"(?P<title>[\w /&-]{3,65}?)\s+(?:chahiye|chahye|darkar)\b"),
    re.compile(r"(?m)^\s*(?P<company>[\u0600-\u06ff ]{2,75}?)\s+کو\s+"
               r"(?P<location>[\u0600-\u06ff ]{2,40}?)\s+میں\s+"
               r"(?P<title>[\u0600-\u06ffA-Za-z -]{3,65}?)\s+کی\s+ضرورت\b"),
)


def prose_fields(text):
    for pattern in PROSE_LISTINGS:
        match = pattern.search(text[:6000])
        if match:
            return {name: value.strip() for name, value in match.groupdict().items()}
    return {}


def normalize_url(value):
    raw = value.strip().rstrip(".,;:!?۔،؛")
    while raw.endswith(")") and raw.count(")") > raw.count("("):
        raw = raw[:-1]
    if "://" in raw and not re.match(r"https?://", raw, re.I):
        return raw
    if not re.match(r"https?://", raw, re.I):
        raw = "https://" + raw
    try:
        parsed = httpx.URL(raw)
        if parsed.host:
            return str(parsed.copy_with(fragment=None))
    except (ValueError, httpx.InvalidURL):
        pass
    return raw


def urls(text):
    return list(dict.fromkeys(normalize_url(match.group()) for match in URL.finditer(text)))[:8]


def public_link(url):
    """Display a reference without credentials, fragments or URL parameters."""
    try:
        parsed = urlsplit(url)
        if parsed.scheme not in {"https", "http"} or not parsed.hostname:
            return "[redacted URL]"
        return f"{parsed.scheme}://{parsed.hostname}{redact_path(unquote(parsed.path))}"
    except ValueError:
        return "[redacted URL]"


def redact_path(path):
    # URL path components may themselves hold application tokens or contact details.
    return "".join("/" + part if part.lower() in {"jobs", "job", "career", "careers", "vacancy", "vacancies",
                                                   "apply", "employment", "recruitment", "positions"}
                   else "/[redacted]" for part in path.split("/") if part)

