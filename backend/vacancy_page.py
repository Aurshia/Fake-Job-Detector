"""Extract vacancy evidence from a single retrieved public document."""

import re
from datetime import date, datetime
from typing import Literal
from urllib.parse import urlsplit

from bs4 import BeautifulSoup
from pydantic import BaseModel, Field

from backend.job_extraction import blocked_ranges
from backend.job_identity import role_words
from backend.source_registry import hostname

FIELDS = ("job_title", "company_name", "job_id", "location", "responsibilities",
          "qualifications", "application_instructions", "employment_type", "salary",
          "contact_information")
NJP_HOSTS = {"njp.gov.pk", "www.njp.gov.pk"}
GREENHOUSE_HOSTS = {"boards.greenhouse.io", "job-boards.greenhouse.io"}
SECTION_FIELDS = FIELDS[4:7]
LABELS = {
    "job_title": r"job title|position|role",
    "company_name": r"employer|hiring company|company|hiring organization",
    "job_id": r"job id|job number|requisition (?:id|number)|role number|reference number",
    "location": r"job location|location",
    "employment_type": r"employment type|job type|employment",
    "salary": r"salary|compensation|pay range|pay",
}
HEADINGS = {
    "responsibilities": r"(?:key |job |primary |your )?responsibilities|duties|what you(?:'ll| will) do",
    "qualifications": r"(?:(?:basic|minimum|preferred|required) )?qualifications|requirements|candidate profile|what you(?:'ll| will) need",
    "application_instructions": r"(?:application instructions|to apply|how to apply|apply)",
}
SECTION_END = re.compile(r"^(?:salary|benefits|about(?: the (?:company|employer|team))?|location|employer|"
                         r"company|company website|job id|position|application url|contact email|contact phone|"
                         r"what we offer|show more|similar jobs|seniority level|employment type|industries)"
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
    employment_type: str | None = None
    salary: str | None = None
    currency: str | None = None
    contact_email: str | None = None
    valid_through: str | None = None
    expired: bool = False
    issue: str | None = None
    parse_status: Literal["parsed", "no_vacancy", "unparsed_vacancy", "inaccessible"] | None = None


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
    employment_type = plain(record.get("employmentType"), 120)
    base_salary = record.get("baseSalary")
    salary = plain(base_salary, 240)
    currency = None
    if isinstance(base_salary, dict):
        currency = plain(base_salary.get("currency"), 12)
        value = base_salary.get("value")
        if isinstance(value, dict):
            value = " - ".join(str(value.get(key)) for key in ("minValue", "maxValue") if value.get(key) is not None)
        if value is not None:
            salary = f"{currency + ' ' if currency else ''}{value}".strip()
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
        format="job_posting", parse_status="parsed", job_title=plain(record.get("title"), 240),
        company_name=plain(organization.get("name") if isinstance(organization, dict) else organization, 240),
        job_id=plain(identifier.get("value") if isinstance(identifier, dict) else identifier, 100),
        locations=structured_locations(record), description=description, sections=sections, valid_through=valid_through,
        employment_type=employment_type, salary=salary, currency=currency,
        contact_email=next(iter(re.findall(r"[A-Z0-9._%+-]+@[A-Z0-9.-]+\.[A-Z]{2,}", excerpt, re.I)), None),
        expired=bool(expiry and expiry < seen) or bool(CLOSED.search(excerpt[:1200])),
    )


def visible_job(title, excerpt):
    lines = [line.strip() for line in excerpt.splitlines() if line.strip()]
    early = lines[:24]
    sections = sections_for(excerpt)
    # Public job pages commonly repeat the post headline and its publisher above the description.
    headline = next((line for line in early[:6] if len(line) <= 160 and
                     line.casefold() in title.casefold() and early.count(line) >= 2), None)
    if not headline or not sections.get("responsibilities") or not sections.get("qualifications"):
        return None
    index = early.index(headline)
    employer = early[index + 1] if len(early) > index + 1 else None
    if not employer or len(employer) > 160 or employer.casefold() not in title.casefold():
        return None
    places = [line.lstrip("📍 ").strip() for line in early if line.startswith("📍")]
    if not places and len(early) > index + 2 and "," in early[index + 2]:
        places = [early[index + 2]]
    alternate = next((line for line in early[index + 3:] if len(line) <= 120 and
                      re.fullmatch(r"[\w &/-]+\([A-Z][A-Za-z0-9]{1,10}\)", line)
                      and len(set(role_words(line)) & set(role_words(headline))) >= 2), None)
    return {"job_title": alternate or headline, "company_name": employer, "locations": places[:3],
            "sections": sections}


def generic_recruitment_job(title, excerpt):
    """Parse readable recruitment pages that lack JobPosting metadata.

    This deliberately requires recruitment sections and a title-derived
    employer identity. A corporate homepage without a vacancy-shaped section
    therefore remains employer evidence, not vacancy evidence.
    """
    sections = sections_for(excerpt)
    if not sections or not (sections.get("responsibilities") or sections.get("qualifications")):
        return None
    lines = [line.strip() for line in clean_untrusted(excerpt).splitlines() if line.strip()]
    if len(" ".join(lines)) < 240:
        return None
    heading = re.sub(r"\s+", " ", title or "").strip(" -|�")
    match = re.match(r"(?:job application for|careers?:)\s+(.+?)\s+at\s+(.+)$", heading, re.I)
    if match:
        role, employer = match.groups()
    elif re.search(r"\s+at\s+", heading, re.I):
        role, employer = re.split(r"\s+at\s+", heading, maxsplit=1, flags=re.I)
    elif " - " in heading:
        role, employer = heading.split(" - ", 1)
    else:
        role, employer = heading, None
    role = role.strip(" -|�")
    employer = (employer or "").strip(" -|�") or None
    generic = {"careers", "jobs", "open positions", "job openings", "apply now"}
    if not employer or employer.casefold() in generic or not role_words(role):
        # A short title followed by an organization line is common on notices.
        for index, line in enumerate(lines[:10]):
            if line.casefold() == role.casefold() and index + 1 < len(lines):
                candidate = lines[index + 1]
                if len(candidate) <= 160 and candidate.casefold() not in generic:
                    employer = candidate
                    break
    if not employer or not role_words(role):
        return None
    locations = []
    for line in lines[:20]:
        if re.search(r"\b(?:remote|pakistan|united states|canada|uk|london|karachi|lahore|islamabad|new york|san francisco)\b",
                     line, re.I) and len(line) <= 160:
            locations.append(line.lstrip("� ").strip())
    job_id = None
    if match := JOB_ID.search("\n".join(lines[:30])):
        job_id = match[1]
    fields = labeled_fields("\n".join(lines[:40]))
    return {"job_title": role, "company_name": employer, "job_id": job_id,
            "locations": list(dict.fromkeys(locations))[:3], "sections": sections,
            "description": "\n".join(lines)[:10_000],
            "employment_type": fields.get("employment_type"), "salary": fields.get("salary"),
            "contact_email": next(iter(re.findall(r"[A-Z0-9._%+-]+@[A-Z0-9.-]+\.[A-Z]{2,}", excerpt, re.I)), None)}


def public_portal_job(final, title, text, retrieved_at):
    parsed = urlsplit(final)
    if parsed.scheme != "https" or parsed.hostname not in NJP_HOSTS:
        return None
    reference = re.fullmatch(r"/(?:index\.php/)?jobs/(\d+)/?", parsed.path)
    role, separator, _ = title.rpartition(" - National Jobs Portal")
    if not reference or not separator or not role:
        return None
    employer = re.search(rf"(?m)^{re.escape(role)}\n([^\n]{{2,160}})\nGovernment of Pakistan$", text)
    if not employer or "\nJob Description\n" not in text:
        return None
    deadline = re.search(r"(?im)^Application Deadline\n(\d{1,2} [A-Za-z]{3} \d{4})$", text)
    try:
        expiry = datetime.strptime(deadline[1], "%d %b %Y").date() if deadline else None
    except ValueError:
        expiry = None
    seen = parse_date(retrieved_at) or date.today()
    return {"job_title": role, "company_name": employer[1], "job_id": reference[1],
            "valid_through": expiry.isoformat() if expiry else None,
            "expired": bool(expiry and expiry < seen) or bool(CLOSED.search(text[:1800])),
            "sections": sections_for(text), "description": text.split("\nApplication Deadline", 1)[0][:10000]}


def visible_publisher_job(final, title, text, metadata):
    source = urlsplit(final)
    single = re.fullmatch(r"(/company/[^/]+/jobs)/[^/]+/\d+/?", source.path)
    if not single or "\nJob Details\n" not in "\n" + text:
        return None
    links = next((row["linked_pages"] for row in metadata if "linked_pages" in row), [])
    for href, label in links:
        named = re.fullmatch(r"jobs at (.{2,100})", label, re.I)
        if not named or not isinstance(href, str) or href.rstrip("/") != single[1]:
            continue
        if title.casefold().startswith(named[1].casefold() + " "):
            role = title[len(named[1]):].strip()
            sections = sections_for(text)
            if role and sections.get("responsibilities") and sections.get("qualifications"):
                location = re.search(r"(?im)^Location:\s*\n([^\n]{2,120})$", text[:1800])
                return {"job_title": role, "company_name": named[1], "sections": sections,
                        "locations": [location[1]] if location else [], "description": text[:10000]}
    return None


def greenhouse_job(final, title, text):
    page = urlsplit(final)
    if page.scheme != "https" or page.hostname not in GREENHOUSE_HOSTS:
        return None
    path = re.fullmatch(r"/[A-Za-z0-9_-]+/jobs/(\d+)/?", page.path)
    headline = re.fullmatch(r"Job Application for (.{3,180}) at (.{2,100})", title, re.I)
    lines = text.splitlines()
    if (not path or not headline or len(text) < 300 or
            not (any(line.casefold() == "apply" for line in lines[:14]) or CLOSED.search(text[:1000]))):
        return None
    role, employer = headline.groups()
    index = next((i for i, line in enumerate(lines[:8]) if line.casefold() == role.casefold()), None)
    if index is None:
        return None
    candidate = lines[index + 1:index + 3]
    location = candidate[0] if len(candidate) == 2 and candidate[1].casefold() == "apply" else None
    return {"job_title": role, "company_name": employer, "job_id": path[1],
            "locations": re.split(r"\s*•\s*", location) if location else [],
            "sections": sections_for(text), "description": text[:10000]}


def parse_page(source, payload):
    final, retrieved_at, (title, _, excerpt, metadata) = payload
    redirects = next((item["redirect_chain"] for item in metadata if "redirect_chain" in item), [])
    page = dict(source_url=source, final_url=final, retrieved_at=retrieved_at, redirects=redirects)
    if ACCESS.search(title) or (len(excerpt) < 220 and ACCESS.search(excerpt)):
        return VacancyPage(**page, format="no_listing", parse_status="inaccessible",
                           issue="The page requires access or rendering unavailable to ordinary HTTP.")
    record, ambiguous = single_record(metadata, final)
    if record is not None:
        return VacancyPage(**page, **from_metadata(record, excerpt, retrieved_at))
    if ambiguous:
        return VacancyPage(**page, format="no_listing", parse_status="unparsed_vacancy",
                           issue="The page contains several postings and no unique vacancy could be selected.")
    original = clean_untrusted(excerpt)
    if greenhouse := greenhouse_job(final, title, original):
        return VacancyPage(**page, **greenhouse, format="visible_text", parse_status="parsed",
                           expired=bool(CLOSED.search(original[:1600])))
    if portal := public_portal_job(final, title, original, retrieved_at):
        return VacancyPage(**page, **portal, format="visible_text", parse_status="parsed")
    fields = labeled_fields(original)
    if employer := ID_AND_EMPLOYER.search(original[:1800]):
        fields.setdefault("company_name", employer[1].strip())
    if match := JOB_ID.search(title):
        before = title[:match.start()].strip(" -|–")
        if before:
            fields.setdefault("job_title", before)
        fields.setdefault("job_id", match[1])
    if fields.get("job_title") and (fields.get("job_id") or sections_for(original)):
        location = fields.pop("location", None)
        details = re.search(r"(?im)^job details\s*\n((?:[^\n]+,[^\n]+\n){1,10})", original)
        locations = [location] if location else details[1].strip().splitlines() if details else []
        return VacancyPage(**page, **fields, format="visible_text", parse_status="parsed", locations=locations,
                           description=original[:10_000], sections=sections_for(original),
                           expired=bool(CLOSED.search(original[:1200])))
    if visible := visible_job(title, original):
        return VacancyPage(**page, **visible, format="visible_text", parse_status="parsed",
                           description=original[:10_000], expired=bool(CLOSED.search(original[:1600])))
    if generic := generic_recruitment_job(title, original):
        return VacancyPage(**page, **generic, format="visible_text", parse_status="parsed",
                           expired=bool(CLOSED.search(original[:1600])))
    if visible := visible_publisher_job(final, title, original, metadata):
        return VacancyPage(**page, **visible, format="visible_text", parse_status="parsed",
                           expired=bool(CLOSED.search(original[:1600])))
    sections = sections_for(original)
    unparsed = bool((sections.get("responsibilities") and sections.get("qualifications")) or fields.get("job_title"))
    return VacancyPage(**page, format="no_listing", expired=bool(CLOSED.search(original[:1200])),
                       parse_status="unparsed_vacancy" if unparsed else "no_vacancy",
                       issue=("Readable recruitment text was retrieved, but a single vacancy could not be parsed."
                              if unparsed else "The retrieved page did not establish a specific vacancy."))
