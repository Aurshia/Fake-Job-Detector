"""Extract vacancy evidence from a single retrieved public document."""

import re
from datetime import date, datetime
from typing import Literal
from urllib.parse import urlsplit

from bs4 import BeautifulSoup
from pydantic import BaseModel, Field

from backend.job_extraction import blocked_ranges
from backend.source_registry import hostname
from backend.public_board import parse_linkedin
from backend.post_evidence import readable_post
from backend.greenhouse_fallback import parse_greenhouse, visible_location

FIELDS = ("job_title", "company_name", "job_id", "location", "responsibilities",
          "qualifications", "application_instructions")
SECTION_FIELDS = FIELDS[4:]
LABELS = {
    "job_title": r"job title|position|role",
    "company_name": r"employer|hiring company|company|hiring organization",
    "job_id": r"job id|job number|requisition (?:id|number)|role number|reference number",
    "location": r"job location|location",
}
HEADINGS = {
    "responsibilities": r"(?:key |job |primary |your )?responsibilities|duties|what you(?:'ll| will) do",
    "qualifications": r"(?:(?:basic|minimum|preferred|required) )?qualifications|requirements|what you(?:'ll| will) need",
    "application_instructions": r"(?:application instructions|to apply|how to apply|apply)",
}
SECTION_END = re.compile(r"^(?:salary|benefits|about(?: the (?:company|employer|team))?|location|employer|"
                         r"company|company website|job id|position|application url|contact email|contact phone)"
                         r"\s*(?::|$)", re.I)
JOB_ID = re.compile(r"(?:job (?:id|number)|role number|requisition (?:id|number))\s*[:#]?\s*([A-Z0-9][A-Z0-9_/-]{0,43})\b", re.I)
ID_AND_EMPLOYER = re.compile(r"^\s*(?:job (?:id|number)|role number)\s*:\s*[A-Z0-9][A-Z0-9_/-]*"
                             r"\s*\|\s*([^\r\n]{1,160})$", re.I | re.M)
ACCESS = re.compile(r"\b(?:enable javascript|verify (?:that )?you are (?:a )?human|access denied|"
                    r"sign in to (?:continue|view)|this site requires javascript|forbidden)\b", re.I)
CLOSED = re.compile(r"\b(?:this (?:job|position|vacancy|listing) (?:has expired|is no longer available|"
                    r"is closed|has been filled)|applications (?:are now closed|have closed))\b", re.I)


class VacancyPage(BaseModel):
    source_url: str
    final_url: str
    retrieved_at: str
    redirects: list[str]
    format: Literal["job_posting", "visible_text", "no_listing"]
    job_title: str | None = None
    company_name: str | None = None
    job_id: str | None = None
    locations: list[str] = Field(default_factory=list)
    description: str | None = None
    sections: dict[str, str] = Field(default_factory=dict)
    valid_through: str | None = None
    expired: bool = False
    issue: str | None = None


def plain(value, limit=10_000):
    if not isinstance(value, (str, int)) or isinstance(value, bool):
        return None
    value = str(value)
    if "<" in value:
        soup = BeautifulSoup(value, "html.parser")
        for tag in soup(["script", "style"]):
            tag.decompose()
        value = soup.get_text("\n", strip=True)
    return value.strip()[:limit] or None


def parse_date(value):
    if not value:
        return None
    try:
        return date.fromisoformat(value[:10])
    except ValueError:
        return None


def job_posting(record):
    types = record.get("@type", [])
    types = types if isinstance(types, list) else [types]
    return any(isinstance(value, str) and re.split("[/#]", value)[-1] == "JobPosting" for value in types)


def url_key(url):
    try:
        value = urlsplit(url)
        return hostname(value.hostname), value.path.rstrip("/"), value.query
    except (TypeError, ValueError):
        return None


def single_record(records, final):
    records = [record for record in records if job_posting(record)]
    if len(records) <= 1:
        return next(iter(records), None), False
    exact = url_key(final)
    direct = [record for record in records if url_key(record.get("url", "")) == exact]
    return (direct[0], False) if len(direct) == 1 else (None, True)


def structured_locations(record):
    locations = record.get("jobLocation")
    items = locations if isinstance(locations, list) else [locations]
    result = []
    for item in items:
        address = item.get("address") if isinstance(item, dict) else None
        if isinstance(address, dict):
            country = address.get("addressCountry")
            if isinstance(country, dict):
                country = country.get("name")
            values = [plain(address.get("addressLocality"), 140), plain(address.get("addressRegion"), 140), plain(country, 140)]
            name = ", ".join(dict.fromkeys(value for value in values if value))
        else:
            name = plain(address, 240)
        if name and name not in result:
            result.append(name)
    if not result and record.get("jobLocationType") == "TELECOMMUTE":
        result.append("Remote")
    return result[:10]


def clean_untrusted(text):
    for start, end in reversed(blocked_ranges(text)):
        text = text[:start] + "\n" + text[end:]
    return text.strip()


def sections_for(text):
    sections = {}
    current = None
    for raw in clean_untrusted(text).splitlines():
        line = raw.strip()
        if not line:
            continue
        for field, pattern in HEADINGS.items():
            match = re.fullmatch(rf"\s*(?:{pattern})\s*(?::\s*(.*))?", line, re.I)
            if match:
                current = field
                sections.setdefault(field, [])
                if match[1]:
                    sections[field].append(match[1])
                break
        else:
            if SECTION_END.match(line):
                current = None
            if current:
                sections[current].append(line)
    return {field: "\n".join(lines)[:1200] for field, lines in sections.items() if lines}


def labeled_fields(text):
    fields = {}
    for field, pattern in LABELS.items():
        match = re.search(rf"^[ \t]*(?:{pattern})[ \t]*:[ \t]*([^\r\n]{{1,240}})$", text, re.I | re.M)
        if match:
            value = match[1].strip()
            fields[field] = value.split("|", 1)[0].strip() if field == "job_id" else value
    return fields


def from_metadata(record, excerpt, retrieved_at):
    organization = record.get("hiringOrganization")
    identifier = record.get("identifier")
    description = plain(record.get("description")) or None
    valid_through = plain(record.get("validThrough"), 80)
    expiry = parse_date(valid_through)
    seen = parse_date(retrieved_at) or datetime.now().date()
    sections = sections_for(description or "")
    for field, key in (("responsibilities", "responsibilities"), ("qualifications", "qualifications"),
                       ("application_instructions", "applicationInstructions")):
        if value := plain(record.get(key), 1200):
            sections[field] = clean_untrusted(value)
    for field, value in sections_for(excerpt).items():
        sections.setdefault(field, value)
    return dict(
        format="job_posting", job_title=plain(record.get("title"), 240),
        company_name=plain(organization.get("name") if isinstance(organization, dict) else organization, 240),
        job_id=plain(identifier.get("value") if isinstance(identifier, dict) else identifier, 100),
        locations=structured_locations(record), description=description, sections=sections, valid_through=valid_through,
        expired=bool(expiry and expiry < seen) or bool(CLOSED.search(excerpt[:1200])),
    )


def parse_page(source, payload):
    final, retrieved_at, (title, _, excerpt, metadata) = payload
    redirects = next((item["redirect_chain"] for item in metadata if "redirect_chain" in item), [])
    page = dict(source_url=source, final_url=final, retrieved_at=retrieved_at, redirects=redirects)
    if ACCESS.search(title) or (len(excerpt) < 220 and ACCESS.search(excerpt)):
        return VacancyPage(**page, format="no_listing", issue="The page requires access or rendering unavailable to ordinary HTTP.")
    record, ambiguous = single_record(metadata, final)
    if record is not None:
        return VacancyPage(**page, **from_metadata(record, excerpt, retrieved_at))
    if ambiguous:
        return VacancyPage(**page, format="no_listing", issue="The page contains several postings and no unique vacancy could be selected.")
    original = clean_untrusted(excerpt)
    if readable_post(final, title, original):
        # A social announcement need not have JobPosting metadata. Preserve actual text;
        # do not infer the publisher, job ID or employer from the URL.
        return VacancyPage(**page, format="visible_text", description=original[:10000],
                           sections=sections_for(original), expired=bool(CLOSED.search(original[:1200])))
    fields = labeled_fields(original)
    if fallback := (parse_greenhouse(final, title, original) or parse_linkedin(final, title, original)):
        for field, value in fallback.items():
            fields.setdefault(field, value)
        hints = next((item["ats_visible"] for item in metadata if "ats_visible" in item), {})
        if location := visible_location(hints, original, fields.get("job_title")):
            fields.setdefault("location", location)
    if employer := ID_AND_EMPLOYER.search(original[:1800]):
        fields.setdefault("company_name", employer[1].strip())
    if match := JOB_ID.search(title):
        before = title[:match.start()].strip(" -|–")
        if before:
            fields.setdefault("job_title", before)
        fields.setdefault("job_id", match[1])
    if fields.get("job_title") and (fields.get("job_id") or sections_for(original) or fallback):
        location = fields.pop("location", None)
        details = re.search(r"(?im)^job details\s*\n((?:[^\n]+,[^\n]+\n){1,10})", original)
        locations = [location] if location else details[1].strip().splitlines() if details else []
        return VacancyPage(**page, **fields, format="visible_text", locations=locations,
                           description=original[:10_000], sections=sections_for(original),
                           expired=bool(CLOSED.search(original[:1200])))
    return VacancyPage(**page, format="no_listing", expired=bool(CLOSED.search(original[:1200])),
                       issue="No single vacancy was readable in the HTTP response. The listing may require JavaScript or may have been removed.")
