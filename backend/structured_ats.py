"""Safe, public ATS vacancy retrieval.

This module deliberately implements only endpoints that are documented as
public and do not require an API key.  A recognized ATS URL is useful even
when its vendor does not expose an unauthenticated API: in that case callers
fall back to the ordinary public page and keep provenance unconfirmed.
"""

from __future__ import annotations

import json
import re
import ssl
from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import Literal
from urllib.parse import urlsplit

import httpx
import truststore
from bs4 import BeautifulSoup

from backend import retrieval
from backend.vacancy_page import VacancyPage, clean_untrusted, sections_for

Platform = Literal["greenhouse", "lever", "ashby", "smartrecruiters", "workday"]

_GREENHOUSE = {"boards.greenhouse.io", "job-boards.greenhouse.io"}
_LEVER = {"jobs.lever.co"}
_ASHBY = {"jobs.ashbyhq.com"}
_SMART = {"jobs.smartrecruiters.com"}
_WORKDAY_SUFFIX = ".myworkdayjobs.com"
_LIMIT = 2 * 1024 * 1024
_EMPLOYER_CONTEXT = re.compile(
    r"(?im)(?:^|:\s*)(?:at|about)\s+([A-Z][^,\n.;:]{2,100}?)(?=\s*[,.;:]|\s*$)"
)


@dataclass(frozen=True)
class ATSReference:
    platform: Platform
    source_url: str
    board_id: str
    vacancy_id: str | None
    api_url: str | None
    endpoint_kind: str


@dataclass
class StructuredVacancy:
    reference: ATSReference
    status: Literal["retrieved", "unavailable", "not_supported"]
    title: str | None = None
    employer: str | None = None
    locations: list[str] = field(default_factory=list)
    description: str | None = None
    employment_type: str | None = None
    salary: str | None = None
    currency: str | None = None
    application_url: str | None = None
    contact_email: str | None = None
    error: str | None = None
    raw_fields: dict = field(default_factory=dict)

    @property
    def ok(self) -> bool:
        return self.status == "retrieved" and bool(self.title and self.description)

    @property
    def retrieved_at(self) -> str:
        return datetime.now(UTC).isoformat()

    def page(self) -> VacancyPage | None:
        if not self.ok:
            return None
        description = clean_untrusted(self.description or "")
        excerpt = "\n".join(filter(None, [self.title, self.employer, *self.locations, description]))
        return VacancyPage(
            source_url=self.reference.source_url,
            final_url=self.reference.source_url,
            retrieved_at=self.retrieved_at,
            redirects=[],
            format="job_posting",
            parse_status="parsed",
            job_title=self.title,
            company_name=self.employer,
            job_id=self.reference.vacancy_id,
            locations=self.locations[:10],
            description=description[:10_000],
            sections=sections_for(excerpt),
            employment_type=self.employment_type,
            salary=self.salary,
            currency=self.currency,
            contact_email=self.contact_email,
        )


def recognize(url: str | None) -> ATSReference | None:
    """Recognize a public ATS URL and extract only conservative path IDs."""
    safe = retrieval.audit_url(url or "")
    if not safe:
        return None
    parsed = urlsplit(safe)
    host = (parsed.hostname or "").casefold()
    parts = [part for part in parsed.path.split("/") if part]
    if host in _GREENHOUSE and len(parts) >= 3 and parts[1].casefold() == "jobs" and re.fullmatch(r"[0-9]+", parts[2]):
        board = parts[0]
        return ATSReference("greenhouse", safe, board, parts[2],
                            f"https://boards-api.greenhouse.io/v1/boards/{board}/jobs/{parts[2]}", "public_json")
    if host in _LEVER and len(parts) >= 2:
        return ATSReference("lever", safe, parts[0], parts[1],
                            f"https://api.lever.co/v0/postings/{parts[0]}/{parts[1]}", "public_json")
    if host in _ASHBY and len(parts) >= 2:
        board, vacancy = parts[0], parts[1]
        return ATSReference("ashby", safe, board, vacancy,
                            f"https://api.ashbyhq.com/posting-api/job-board/{board}?includeCompensation=true", "public_json_list")
    if host in _SMART and len(parts) >= 2 and parts[0].casefold() != "oneclick-ui":
        # SmartRecruiters documents its posting API, but it requires a customer
        # token for private feeds. The public posting endpoint is tested below
        # without credentials; if a tenant rejects it we fall back to the page.
        posting = re.match(r"([0-9]+)(?:-|$)", parts[1])
        if not posting:
            return None
        vacancy = posting[1]
        return ATSReference("smartrecruiters", safe, parts[0], vacancy,
                            f"https://api.smartrecruiters.com/v1/companies/{parts[0]}/postings/{vacancy}", "public_json")
    if host.endswith(_WORKDAY_SUFFIX):
        # Workday tenant APIs require an authenticated tenant connection.  The
        # public myworkdayjobs page remains eligible for ordinary HTTP parsing.
        board = parts[1] if len(parts) > 1 and parts[0].casefold() in {"en-us", "en-gb", "de-de", "fr-fr"} else (parts[0] if parts else host.split(".")[0])
        vacancy = parts[-1] if parts and parts[-1].casefold() != "job" else None
        return ATSReference("workday", safe, board, vacancy, None, "public_page")
    return None


def _json_get(url: str) -> dict | list:
    safe = retrieval.audit_url(url)
    if not safe:
        raise ValueError("Structured endpoint rejected by public URL policy.")
    parsed = retrieval.url_parts(safe)
    host = parsed.hostname
    address = retrieval.public_ip(host, parsed.port or 443)
    pinned = httpx.URL(safe).copy_with(host=address)
    context = truststore.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
    with httpx.Client(trust_env=False, timeout=8, verify=context, limits=httpx.Limits(max_keepalive_connections=0)) as client:
        response = client.get(pinned, headers={"Host": parsed.netloc, "Accept": "application/json"},
                              extensions={"sni_hostname": host})
        response.raise_for_status()
        if len(response.content) > _LIMIT:
            raise ValueError("Structured response exceeded the public size limit.")
        value = response.json()
        if not isinstance(value, (dict, list)):
            raise ValueError("Structured endpoint returned a non-object response.")
        return value


def _text(value, limit=12_000):
    if not isinstance(value, str):
        return None
    # Greenhouse and some partner feeds HTML-escape the posting twice. Decode
    # repeatedly so the normalized vacancy contains text rather than literal
    # markup, while retaining a strict size bound.
    result = value
    for _ in range(2):
        result = BeautifulSoup(result, "html.parser").get_text("\n", strip=True)
    return result[:limit] or None


def _description_employer(description: str | None) -> str | None:
    """Extract an employer only when the public posting names it in prose."""
    if not description:
        return None
    match = _EMPLOYER_CONTEXT.search(description)
    if not match:
        return None
    value = match.group(1).strip()
    return None if re.fullmatch(r"(?:the|our|this)\s+\w+", value, re.I) else value


def _greenhouse(reference: ATSReference, data: dict) -> StructuredVacancy:
    location = data.get("location")
    locations = [location.get("name")] if isinstance(location, dict) and location.get("name") else []
    ranges = data.get("pay_input_ranges") or []
    salary = None
    currency = None
    if isinstance(ranges, list) and ranges:
        first = ranges[0] if isinstance(ranges[0], dict) else {}
        currency = first.get("currency_type")
        low, high = first.get("min_cents"), first.get("max_cents")
        if low is not None or high is not None:
            salary = f"{currency + ' ' if currency else ''}{low / 100 if low is not None else ''}-{high / 100 if high is not None else ''}".strip("-")
    description = _text(data.get("content"))
    return StructuredVacancy(reference, "retrieved" if data.get("title") and description else "unavailable",
                             title=str(data.get("title")) if data.get("title") else None,
                             employer=_text(data.get("company_name"), 240), locations=locations,
                             description=description, salary=salary, currency=currency,
                             application_url=data.get("absolute_url"), raw_fields=data)


def _lever(reference: ATSReference, data: dict) -> StructuredVacancy:
    categories = data.get("categories") if isinstance(data.get("categories"), dict) else {}
    locations = []
    if isinstance(categories.get("location"), str):
        locations = [categories["location"]]
    elif isinstance(categories.get("allLocations"), list):
        locations = [str(x) for x in categories["allLocations"] if x]
    salary_range = data.get("salaryRange") if isinstance(data.get("salaryRange"), dict) else {}
    currency = salary_range.get("currency")
    salary = None
    if salary_range:
        salary = " - ".join(str(salary_range[key]) for key in ("min", "max") if salary_range.get(key) is not None)
        salary = f"{currency} {salary}".strip() if salary else None
    description = _text(data.get("description") or data.get("lists", ""))
    return StructuredVacancy(reference, "retrieved" if data.get("text") and description else "unavailable",
                             title=str(data.get("text")) if data.get("text") else None,
                             employer=_description_employer(description),
                             locations=locations, description=description,
                             employment_type=categories.get("commitment"), salary=salary, currency=currency,
                             application_url=data.get("hostedUrl") or data.get("applyUrl"), raw_fields=data)


def _ashby(reference: ATSReference, data: dict | list) -> StructuredVacancy:
    jobs = data.get("jobs", []) if isinstance(data, dict) else data
    if not isinstance(jobs, list):
        jobs = []
    wanted = next((job for job in jobs if isinstance(job, dict) and
                   str(job.get("id") or job.get("jobId") or "") == reference.vacancy_id or
                   str(job.get("jobUrl") or "").rstrip("/").endswith("/" + str(reference.vacancy_id))), None)
    if not wanted:
        return StructuredVacancy(reference, "unavailable", error="Vacancy identifier was not present in the public board feed.")
    description = _text(wanted.get("descriptionHtml") or wanted.get("description"))
    locations = [wanted.get("location")] if wanted.get("location") else []
    locations.extend(str(item.get("location")) for item in wanted.get("secondaryLocations", [])
                     if isinstance(item, dict) and item.get("location"))
    return StructuredVacancy(reference, "retrieved" if wanted.get("title") and description else "unavailable",
                             title=wanted.get("title"), employer=_description_employer(description),
                             locations=list(dict.fromkeys(locations)), description=description,
                             employment_type=wanted.get("employmentType"), salary=_text(str(wanted.get("compensation"))) if wanted.get("compensation") else None,
                             application_url=wanted.get("applyUrl") or wanted.get("jobUrl"), raw_fields=wanted)


def _smartrecruiters(reference: ATSReference, data: dict) -> StructuredVacancy:
    location = data.get("location") if isinstance(data.get("location"), dict) else {}
    locations = [location.get("fullLocation")] if location.get("fullLocation") else []
    sections = data.get("jobAd", {}).get("sections", {}) if isinstance(data.get("jobAd"), dict) else {}
    description_parts = []
    for key in ("companyDescription", "jobDescription", "qualifications", "additionalInformation"):
        section = sections.get(key) if isinstance(sections, dict) else None
        if isinstance(section, dict) and section.get("text"):
            description_parts.append(str(section["text"]))
    description = _text("\n".join(description_parts))
    employment = data.get("typeOfEmployment")
    employment = employment.get("label") if isinstance(employment, dict) else employment
    company = data.get("company") if isinstance(data.get("company"), dict) else {}
    return StructuredVacancy(reference, "retrieved" if data.get("name") and description else "unavailable",
                             title=data.get("name"), employer=company.get("name"), locations=locations,
                             description=description, employment_type=employment,
                             application_url=data.get("applyUrl") or data.get("postingUrl"), raw_fields=data)


def retrieve(url: str | None) -> StructuredVacancy | None:
    reference = recognize(url)
    if not reference or not reference.api_url:
        return None
    try:
        data = _json_get(reference.api_url)
        if reference.platform == "greenhouse" and isinstance(data, dict):
            return _greenhouse(reference, data)
        if reference.platform == "lever" and isinstance(data, dict):
            return _lever(reference, data)
        if reference.platform == "ashby":
            return _ashby(reference, data)
        if reference.platform == "smartrecruiters" and isinstance(data, dict):
            return _smartrecruiters(reference, data)
        return StructuredVacancy(reference, "unavailable", error="Unsupported structured response.")
    except (httpx.HTTPError, OSError, ValueError, KeyError, json.JSONDecodeError) as error:
        return StructuredVacancy(reference, "unavailable", error=type(error).__name__)


def capability(url: str | None) -> dict | None:
    reference = recognize(url)
    if not reference:
        return None
    return {"platform": reference.platform, "board_id": reference.board_id, "vacancy_id": reference.vacancy_id,
            "endpoint_kind": reference.endpoint_kind, "structured_endpoint": reference.api_url}
