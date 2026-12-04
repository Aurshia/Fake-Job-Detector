import ipaddress
import json
import re
from datetime import datetime
from difflib import SequenceMatcher
from pathlib import Path
from urllib.parse import urlsplit

import dns.exception
import dns.resolver
from pydantic import BaseModel, Field

from backend.models import chat
from backend.extraction import DATE, EMAIL, MONEY, PAYMENT, PHONE, REFERENCE, URL, prose_fields, urls
from backend.retrieval import official_sources, registered, schema_type, url_parts
from backend.schemas import Indicator, Job

URDU = re.compile(r"[\u0600-\u06ff]")
ROMAN = re.compile(r"\b(?:naukri|chahiye|darkhwast|darkhast|jama|karein|karain|bhejein|liye|zaroorat|taleem|tankhwa|tajurba|paise|fauran|bina)\b", re.I)


class SemanticJob(BaseModel):
    company: str | None = None
    title: str | None = None
    description: str | None = None
    location: str | None = None
    responsibilities: str | None = None
    qualifications: str | None = None
    experience: str | None = None
    employment_type: str | None = None
    work_arrangement: str | None = None
    education: str | None = None
    recruiter_name: str | None = None
    communication_platform: str | None = None
    skills: list[str] = Field(default_factory=list, max_length=12)
    recruitment_claims: list[str] = Field(default_factory=list, max_length=5)
    suspicious_language: list[str] = Field(default_factory=list, max_length=5)


def detect(text):
    text = URL.sub("", EMAIL.sub("", text))
    if URDU.search(text):
        return "Mixed English/Urdu" if re.search(r"\b[A-Za-z]{3,}\b", text) else "Urdu"
    if ROMAN.search(text):
        return "Roman Urdu"
    return "English" if re.search(r"\b[A-Za-z]{2,}\b", text) else "Unknown"


def normalized(text):
    return " ".join(re.findall(r"[^\W_]+", str(text or "").casefold()))


def included(needle, haystack):
    needle = normalized(needle)
    return bool(needle and f" {needle} " in f" {normalized(haystack)} ")


def labels(text, names):
    match = re.search(rf"^\s*(?:{names})\s*[:：]\s*([^\r\n]+)", text, re.I | re.M)
    return match.group(1).strip() if match else None


def extract(text):
    sample = text[:4400]
    only_link = bool(urls(text) and text.strip().rstrip(".,") == text.strip().split()[0].rstrip(".,"))
    prediction = None if only_link else chat(
        SemanticJob, "Copy the exact employer, vacancy title and city or country when named, even in a sentence. "
        "Extract other job details as short quotes. Unknown fields: null or empty list. "
        "Keep the original script. Do not infer an employer from a URL. Lists have at most five items.",
        {"advertisement": sample},
    )
    grounded = {}
    for name, value in (prediction or SemanticJob()).model_dump().items():
        if isinstance(value, list):
            grounded[name] = [item for item in value if item and item.casefold() in sample.casefold()]
        elif value and value.casefold() in sample.casefold():
            grounded[name] = value
    for name, alternatives in {
        "company": "company(?: name)?|employer|idara|کمپنی|ادارہ",
        "title": "job title|title|role|position|ohda|عہدہ|آسامی",
        "location": "location|city|shehar|مقام|شہر", "reference": "ref(?:erence)?|job id|حوالہ",
        "deadline": "deadline|apply by|آخری تاریخ", "application_url": "apply|application url|درخواست",
        "salary": "salary|tankhwa|تنخواہ", "experience": "experience|tajurba|تجربہ",
        "registration_fee": "registration fee|processing fee|رجسٹریشن فیس",
        "training_fee": "training fee|تربیتی فیس", "other_payment": "advance payment|payment|ادائیگی",
        "website": "website|company website|ویب سائٹ",
        "posting_date": "posted|date posted|posting date|اشاعت",
    }.items():
        value = labels(text, alternatives)
        if value is not None:
            grounded[name] = value
    for field, value in prose_fields(text).items():
        grounded.setdefault(field, value)
    links = urls(text)
    emails = list(dict.fromkeys(EMAIL.findall(text)))[:8]
    phones = list(dict.fromkeys(PHONE.findall(text)))[:8]
    dates = list(dict.fromkeys(DATE.findall(text)))[:12]
    grounded.update(urls=links, domains=list(dict.fromkeys(filter(None, (registered(web_host(link))
                           for link in links)))), emails=emails, phones=phones, dates=dates,
                    recruiter_email=emails[0] if emails else None, phone=phones[0] if phones else None)
    grounded["application_url"] = next(iter(urls(grounded.get("application_url") or "")), None)
    grounded["website"] = next(iter(urls(grounded.get("website") or "")), None)
    if not grounded["application_url"]:
        for line in text.splitlines():
            if re.search(r"\bapply\b|درخواست|darkh(?:w)?ast", line, re.I) and urls(line):
                grounded["application_url"] = urls(line)[0]
                break
        else:
            if len(links) == 1 and links[0] != grounded["website"]:
                grounded["application_url"] = links[0]
    if not grounded.get("reference") and (reference := REFERENCE.search(text)):
        grounded["reference"] = reference.group(1).rstrip(".,")
    if not grounded.get("title"):
        for line in text.splitlines()[:5]:
            match = re.match(r"^\s*(?:hiring(?: for)?|vacancy for|now hiring|مطلوب)\s+([^.!،;\n]{3,85})", line, re.I)
            if match and not urls(match.group(1)):
                grounded["title"] = match.group(1).strip()
                break
    if not grounded.get("salary"):
        for line in text.splitlines():
            if re.search(r"\bsalary\b|tankhwa|تنخواہ|per month|monthly", line, re.I) and (amount := MONEY.search(line)):
                grounded["salary"] = amount.group()
                break
    if grounded.get("salary"):
        currency = re.search(r"PKR|USD|EUR|GBP|AED|SAR|Rs\.?|روپے|[$€£]", grounded["salary"], re.I)
        grounded["currency"] = currency.group() if currency else None
    grounded["payment_requirements"] = list(dict.fromkeys(match.group() for match in PAYMENT.finditer(text)))[:8]
    return Job(**grounded), prediction is not None


def web_host(url):
    try:
        return url_parts(url or "").hostname
    except ValueError:
        return ""


def board_record(source, record, job):
    if not schema_type(record, "JobPosting"):
        return False
    organization = record.get("hiringOrganization")
    if not isinstance(organization, dict):
        return False
    return normalized(organization.get("name")) == normalized(job.company) and bool(job.company)


def verify_sources(job, evidence, metadata):
    company = vacancy = recruiter = "UNVERIFIED"
    company_domains = set()
    contacts = set()
    phones = set()
    candidates = []
    signals = {}
    registry_match = False
    matching_notice = False
    configured = official_sources()
    official_parent_ids = set()
    for source in evidence:
        if not source.success or not source.final_url or urlsplit(source.final_url).scheme != "https":
            continue
        domain = registered(source.domain)
        matches = [entry for entry in configured if source.domain == entry["domain"]
                   or source.domain.endswith("." + entry["domain"])]
        for entry in matches:
            category = entry["category"]
            source.category, source.trust = category, "high"
            own_company = (
                category in {"company website", "Pakistan recruitment portal"}
                and normalized(entry["name"]) == normalized(job.company)
                and domain and (source.final_url == entry.get("url") or any(
                    included(name, source.title + " " + source.excerpt)
                    for name in [entry["name"], *entry.get("aliases", [])]
                ))
            )
            if own_company:
                company = "VERIFIED"
                official_parent_ids.add(source.id)
                company_domains.add(domain)
                contacts.update(email.casefold() for email in EMAIL.findall(source.excerpt))
                phones.update(re.sub(r"\D", "", number) for number in re.findall(
                    r"(?<!\d)(?:\+?\d[ .()-]*){9,15}(?!\d)", source.excerpt))
                source.direction = "supports"
                if category == "Pakistan recruitment portal" and job.reference and job.title:
                    plain = normalized(source.excerpt)
                    code = normalized(job.reference)
                    title = normalized(job.title)
                    if len(code) >= 6 and title and re.search(
                        rf"\b{re.escape(code)}\b.{{0,180}}\b{re.escape(title)}\b", plain
                    ):
                        matching_notice = True
                        source.category = "official recruitment notice"
            for record in metadata.get(source.id, []):
                if (category == "company registry" and isinstance(record, dict)
                        and any(schema_type(record, kind) for kind in ("Organization", "Corporation"))
                        and job.company and normalized(record.get("legalName") or record.get("name"))
                        == normalized(job.company)
                        and any(record.get(key) for key in ("taxID", "leiCode", "duns", "identifier"))):
                    registry_match = True
                    company = "VERIFIED"
                    source.direction = "supports"
                    official_site = record.get("url")
                    if isinstance(official_site, str) and official_site.startswith("https://"):
                        registry_domain = registered(web_host(official_site))
                        if registry_domain:
                            company_domains.add(registry_domain)
                    continue
                if not isinstance(record, dict) or not board_record(source, record, job):
                    continue
                if own_company or category == "Pakistan recruitment portal":
                    candidates.append((source, record))
    for source in evidence:
        if (source.success and source.linked_from in official_parent_ids
                and source.final_url == source.url):
            for record in metadata.get(source.id, []):
                if isinstance(record, dict) and board_record(source, record, job):
                    source.trust, source.category = "high", "officially linked vacancy"
                    candidates.append((source, record))
    email = job.recruiter_email or ""
    email_host = email.rpartition("@")[2].casefold()
    email_domain = registered(email_host) if email_host else ""
    app_host = web_host(job.application_url)
    if email_domain in {"gmail.com", "yahoo.com", "hotmail.com", "outlook.com", "proton.me"}:
        signals["free_email"] = email_domain
    if company_domains and email_domain and email_domain not in company_domains:
        signals["domain"] = email_host
        signals.pop("free_email", None)
    if email and email.casefold() in contacts and email_domain in company_domains:
        recruiter = "OFFICIAL CONTACT MATCH"
    elif job.phone and re.sub(r"\D", "", job.phone) in phones:
        recruiter = "OFFICIAL CONTACT MATCH"
    elif email_domain in company_domains:
        recruiter = "DOMAIN MATCH"
    application_is_official = any(
        job.application_url == source.final_url for source, _ in candidates
    )
    for channel, host in (("email", email_host), ("website", "" if application_is_official else app_host)):
        if not host:
            continue
        host_root = registered(host)
        for official in company_domains:
            if host_root == official:
                continue
            similar = SequenceMatcher(None, host_root.split(".")[0], official.split(".")[0]).ratio()
            if official in host or similar >= 0.83:
                signals["lookalike"] = host
                signals.pop("domain", None)
                if channel == "website":
                    signals["website_lookalike"] = host
    if job.application_url:
        try:
            parsed = url_parts(job.application_url)
            try:
                ipaddress.ip_address(parsed.hostname)
            except ValueError:
                pass
            else:
                signals["unsafe_link"] = parsed.hostname
        except ValueError:
            signals["unsafe_link"] = "Malformed or misleading application URL"
    conflicting = []
    expired = False
    for source, record in candidates:
        identifier = record.get("identifier")
        if isinstance(identifier, dict):
            identifier = identifier.get("value")
        reference_match = bool(job.reference and normalized(job.reference) == normalized(identifier))
        title_match = bool(job.title and normalized(job.title) == normalized(record.get("title")))
        verified_application = (
            job.application_url == source.final_url
            or (job.application_url == source.url and bool(source.redirects)
                and source.trust == "high" and registered(web_host(source.url)) == registered(source.domain)
                and all(registered(web_host(link)) == registered(source.domain) for link in source.redirects))
        )
        if not (title_match or reference_match):
            continue
        company = "VERIFIED"
        locations = record.get("jobLocation")
        locations = locations if isinstance(locations, list) else [locations]
        cities = [item["address"].get("addressLocality") for item in locations
                  if isinstance(item, dict) and isinstance(item.get("address"), dict)]
        cities = [city for city in cities if isinstance(city, str) and city]
        differences = []
        same_listing = reference_match or verified_application
        if reference_match and job.title and record.get("title") and not title_match:
            differences.append("job title")
        if verified_application and job.reference and identifier and not reference_match:
            differences.append("reference number")
        if same_listing and job.location and cities and not any(
            included(city, job.location) or included(job.location, city) for city in cities
        ):
            differences.append("location")
        deadline = record.get("validThrough")
        if isinstance(deadline, str) and re.fullmatch(r"\d{4}-\d{2}-\d{2}", job.deadline or ""):
            if deadline[:10] != job.deadline and same_listing:
                differences.append("deadline")
        if differences:
            conflicting.append((source, differences))
            continue
        if isinstance(deadline, str):
            try:
                if datetime.fromisoformat(deadline).date() < datetime.now().date():
                    expired = True
                    continue
            except ValueError:
                pass
        source.direction = "supports"
        if title_match and verified_application and not ({"domain", "lookalike", "unsafe_link"} & signals.keys()):
            vacancy = "VERIFIED"
        elif vacancy != "VERIFIED":
            vacancy = "OFFICIAL LISTING FOUND"
    if vacancy != "VERIFIED" and conflicting:
        for source, differences in conflicting:
            source.direction = "contradicts"
            signals["official_conflict"] = f"{source.id} ({', '.join(differences)})"
    if vacancy == "UNVERIFIED" and expired:
        vacancy = "EXPIRED OFFICIAL LISTING"
    if vacancy == "UNVERIFIED" and matching_notice:
        vacancy = "OFFICIAL NOTICE MATCH"
    return company, vacancy, recruiter, signals, registry_match


def mx_available(email):
    domain = email.rpartition("@")[2]
    if not registered(domain):
        return None
    try:
        answers = dns.resolver.resolve(domain, "MX", lifetime=2)
        return any(str(record.exchange) != "." for record in answers)
    except (dns.resolver.NXDOMAIN, dns.resolver.NoAnswer):
        return False
    except dns.exception.DNSException:
        return None


def indicators(text, signals):
    path = Path(__file__).resolve().parent.parent / "config" / "fraud_rules.json"
    results = []
    counted_spans = []
    for rule in json.loads(path.read_text(encoding="utf-8")):
        match = None
        if rule["pattern"]:
            for candidate in re.finditer(rule["pattern"], text, re.I):
                before = text[max(0, candidate.start()-32):candidate.start()]
                if rule["id"] == "payment" and re.search(
                    r"(?:no|without|never charge)\s+(?:any\s+)?$", before, re.I
                ):
                    continue
                if any(candidate.start() < end and start < candidate.end() for start, end in counted_spans):
                    continue
                match = candidate
                break
        if match:
            counted_spans.append(match.span())
        evidence = match.group() if match else signals.get(rule["id"])
        if evidence:
            results.append(Indicator(id=rule["id"], name=rule["name"], description=rule["description"],
                                     severity=rule["severity"], weight=rule["weight"], evidence=evidence,
                                     explanation=rule["description"]))
    return results

