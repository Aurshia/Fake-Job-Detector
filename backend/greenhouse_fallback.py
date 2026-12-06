"""Conservative fallback for a single Greenhouse vacancy lacking JobPosting JSON-LD.

This module extracts facts, not trust. The caller must still validate the
source URL, redirect chain, employer provenance and comparable ad evidence.
"""
import re
import unicodedata
from urllib.parse import urlsplit

_HOSTS = {"boards.greenhouse.io", "job-boards.greenhouse.io", "job-boards.eu.greenhouse.io"}
_PATH = re.compile(r"/[A-Za-z0-9_-]+/jobs/[0-9]+/?\Z")
_TITLE = re.compile(r"^Job Application for\s+(.+?)\s+at\s+(.+)$", re.I)
_CLOSED = re.compile(r"\b(?:this (?:job|position|vacancy|listing) (?:has expired|is no longer available|is closed|has been filled)|applications (?:are now closed|have closed))\b", re.I)
_ACCESS = re.compile(r"\b(?:access denied|verify (?:that )?you are (?:a )?human|enable javascript|sign in to (?:continue|view))\b", re.I)
_APPLY = re.compile(r"^(?:apply(?: for this job| now)?|submit application|application form)\s*[.:]?\s*$", re.I)
_SECTION = re.compile(r"^(?:key |job |primary |your |basic |minimum |preferred |required )?(?:responsibilities|qualifications|requirements|duties|what you(?:'ll| will) do|what you(?:'ll| will) need|about (?:the role|the job|this role))\s*:?\s*(.*)$", re.I)


def comparable(value):
    """Normalize punctuation/spacing, without fuzzy or substring matching."""
    return tuple(re.findall(r"[^\W_]+", unicodedata.normalize("NFKC", value).casefold()))


def parse_greenhouse(final_url, title, excerpt):
    """Return grounded title/employer for an individual, readable posting or None."""
    try:
        u = urlsplit(final_url)
        if (u.scheme != "https" or u.hostname not in _HOSTS or u.username is not None
                or u.password is not None or u.port not in (None, 443)
                or not _PATH.fullmatch(u.path)):
            return None
    except (TypeError, ValueError):
        return None
    if not isinstance(title, str) or not isinstance(excerpt, str):
        return None
    if _CLOSED.search(excerpt[:1200]) or _ACCESS.search(title) or _ACCESS.search(excerpt[:300]):
        return None
    match = _TITLE.fullmatch(title.strip())
    if not match:
        return None
    # A job title can itself contain 'at'; require an exact visible headline
    # and try all title/employer splits rather than trusting the first split.
    prefix = re.sub(r"^Job Application for\s+", "", title.strip(), flags=re.I)
    lines = [line.strip() for line in excerpt.splitlines() if line.strip()]
    normalized_lines = [comparable(line) for line in lines[:50]]
    candidates = []
    for delimiter in re.finditer(r"\s+at\s+", prefix, re.I):
        role, employer = prefix[:delimiter.start()].strip(), prefix[delimiter.end():].strip()
        if not role or not employer or len(role) > 240 or len(employer) > 240:
            continue
        if comparable(role) and comparable(role) in normalized_lines:
            candidates.append((role, employer))
    if len(candidates) != 1:
        return None
    role, employer = candidates[0]
    # Require evidence of a real vacancy body, not just a title or an Apply link.
    body = lines[:350]
    has_application = any(_APPLY.fullmatch(line) for line in body)
    has_section = any(_SECTION.fullmatch(line) for line in body)
    if not (has_application and has_section and len(comparable(" ".join(body))) >= 30):
        return None
    # Platform posting ID is not necessarily the employer's requisition ID.
    return {"job_title": role, "company_name": employer}


def visible_location(hints, excerpt, role):
    """Accept only a unique DOM-derived location rendered in the vacancy text.

    Hints are created by the HTML parser, not JobPosting JSON-LD or the ad.
    They are still page assertions and never establish source authorization.
    """
    if not isinstance(hints, dict) or not role or not isinstance(excerpt, str):
        return None
    headings = hints.get("headings", [])
    locations = hints.get("locations", [])
    if not isinstance(headings, list) or not isinstance(locations, list):
        return None
    if not any(isinstance(value, str) and comparable(value) == comparable(role) for value in headings):
        return None
    visible = [comparable(line) for line in excerpt.splitlines() if line.strip()]
    eligible = {}
    for value in locations:
        if (not isinstance(value, str) or not value.strip() or len(value) > 160
                or "@" in value or "://" in value or not comparable(value)):
            continue
        if comparable(value) in visible:
            eligible.setdefault(comparable(value), value.strip())
    return next(iter(eligible.values())) if len(eligible) == 1 else None
