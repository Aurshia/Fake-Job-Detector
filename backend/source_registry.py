"""Match advertised domains against small, explicitly sourced employer records."""

import ipaddress
import json
import re
import unicodedata
from datetime import date
from functools import lru_cache
from pathlib import Path
from typing import Literal
from urllib.parse import urlsplit

import idna
import tldextract
from pydantic import BaseModel, Field

REGISTRY = Path(__file__).resolve().parents[1] / "config" / "company_registry.json"
SUFFIXES = tldextract.TLDExtract(suffix_list_urls=(), include_psl_private_domains=True)
PERSONAL_DOMAINS = {"gmail.com", "outlook.com", "hotmail.com", "yahoo.com", "icloud.com", "proton.me",
                    "protonmail.com", "live.com", "aol.com", "gmx.com", "yahoo.co.uk"}
# Bounded lookalike hints for common Latin-like Cyrillic and Greek letters.
CONFUSABLES = str.maketrans("аеорсухіјѕԁӏαεορχι", "aeopcyxijsdl aeopxi".replace(" ", ""))


class Partner(BaseModel):
    provider: str
    host: str
    path_prefix: str
    scope: str
    source: str
    email_domains: list[str] = Field(default_factory=list)


class Company(BaseModel):
    name: str
    aliases: list[str]
    website_domains: list[str]
    careers_domains: list[str]
    partners: list[Partner]
    contact_email_domains: list[str] = Field(default_factory=list)
    sources: list[str]
    verified_on: date
    notes: str

    @property
    def hosts(self):
        return set(self.website_domains) | set(self.careers_domains)


DomainStatus = Literal["official", "recognized_third_party", "unknown", "conflicting", "invalid", "missing"]
EmailStatus = Literal["matching_official_domain", "recognized_recruitment_partner", "unrelated_domain",
                      "personal_email_provider", "missing_email", "unknown_relationship"]


class DomainCheck(BaseModel):
    value: str | None
    hostname: str | None
    status: DomainStatus
    reason: str


class EmailCheck(BaseModel):
    value: str | None
    hostname: str | None
    status: EmailStatus
    reason: str


@lru_cache(maxsize=1)
def companies():
    return tuple(Company.model_validate(row) for row in json.loads(REGISTRY.read_text(encoding="utf-8")))


def words(value):
    return " ".join(re.findall(r"[^\W_]+", unicodedata.normalize("NFKC", value).casefold()))


def company_for(value):
    if not value:
        return None
    key = words(value)
    return next((record for record in companies()
                 if key in {words(name) for name in [record.name, *record.aliases]}), None)


def hostname(value):
    if not value or "%" in value or any(char.isspace() or unicodedata.category(char).startswith("C") for char in value):
        raise ValueError("Host contains invalid characters.")
    try:
        return str(ipaddress.ip_address(value))
    except ValueError:
        try:
            return idna.encode(value, uts46=True, std3_rules=True).decode("ascii").removesuffix(".")
        except idna.IDNAError as error:
            raise ValueError("Host is not a valid internationalized DNS name.") from error


def target(value):
    from backend.public_corroboration import normalize_web_url
    value = normalize_web_url(value)
    if len(value) > 2048 or any(char in "\\" or char.isspace() or
                                unicodedata.category(char).startswith("C") for char in value):
        raise ValueError("Malformed URL.")
    parsed = urlsplit(value)
    if (parsed.scheme not in {"http", "https"} or parsed.username is not None or parsed.password is not None
            or parsed.port not in {None, 443 if parsed.scheme == "https" else 80}):
        raise ValueError("Use an HTTP or HTTPS URL on its standard port, without credentials.")
    return parsed, hostname(parsed.hostname)


def registered(host):
    return SUFFIXES(host).top_domain_under_public_suffix


def partner_at(company, host, path):
    if not company or "%" in path or any(part in {".", ".."} for part in path.split("/")):
        return None
    return next((partner for partner in company.partners if partner.host == host and
                 (path == partner.path_prefix or path.startswith(partner.path_prefix + "/"))), None)


def one_edit(left, right):
    if abs(len(left) - len(right)) > 1:
        return False
    if len(left) == len(right):
        differences = [i for i, (a, b) in enumerate(zip(left, right)) if a != b]
        return len(differences) == 1 or (len(differences) == 2 and differences[1] == differences[0] + 1
                                        and left[differences[0]:differences[1]+1] == right[differences[0]:differences[1]+1][::-1])
    short, long = sorted((left, right), key=len)
    return any(long[:index] + long[index+1:] == short for index in range(len(long)))


def lookalike(host, company):
    root = registered(host)
    if not root:
        return None
    official = {registered(name) for name in company.hosts} - {""}
    if root in official:
        return None
    if any(host.startswith(domain + ".") or f".{domain}." in host for domain in official):
        return "Employer domain appears inside a different hostname."
    label = SUFFIXES(host).domain
    try:
        skeleton = idna.decode(label).casefold().translate(CONFUSABLES)
    except idna.IDNAError:
        skeleton = label
    for domain in official:
        expected = SUFFIXES(domain).domain
        if (skeleton == expected or (len(expected) >= 6 and one_edit(skeleton, expected)) or
                re.fullmatch(rf"(?:careers|jobs|recruitment)-?{re.escape(expected)}|"
                             rf"{re.escape(expected)}-?(?:careers|jobs|recruitment)", skeleton)):
            return "Registered domain resembles an employer domain. Confirm it independently."
    return None


def check_domain(value, company, *, is_url=True):
    if not value:
        return DomainCheck(value=None, hostname=None, status="missing", reason="No domain was provided.")
    try:
        if is_url:
            from backend.public_corroboration import normalize_web_url
            value = normalize_web_url(value)
            parsed, host = target(value)
            path = parsed.path
        else:
            host, path = hostname(value), ""
    except ValueError:
        return DomainCheck(value=value, hostname=None, status="invalid", reason="Invalid or unsupported hostname or URL.")

    if company and host in company.hosts:
        status, reason = "official", "Hostname is listed for the claimed employer."
    elif partner := partner_at(company, host, path):
        status, reason = "recognized_third_party", f"Employer-linked {partner.provider} tenant and path."
    elif company and (hint := lookalike(host, company)):
        status, reason = "conflicting", hint
    elif company and any(host in other.hosts or partner_at(other, host, path)
                         for other in companies() if other.name != company.name):
        status, reason = "conflicting", "Hostname or recruitment tenant is listed for a different employer."
    else:
        status, reason = "unknown", "No independently established relationship with the claimed employer."
    return DomainCheck(value=value, hostname=host, status=status, reason=reason)


def check_email(value, company):
    host = None
    if value:
        try:
            local, domain = value.rsplit("@", 1)
            if local:
                host = hostname(domain)
        except ValueError:
            pass
    if not value:
        status, reason = "missing_email", "No contact email was extracted."
    elif host in PERSONAL_DOMAINS:
        status, reason = "personal_email_provider", "The domain is a personal email provider."
    elif company and host in company.hosts:
        status, reason = "matching_official_domain", "Domain matches the registry. Sender identity remains unverified."
    elif company and host in company.contact_email_domains:
        status, reason = "recognized_recruitment_partner", "Employer publishes this email domain; individual sender identity is unverified."
    elif company and any(host in partner.email_domains for partner in company.partners):
        status, reason = "recognized_recruitment_partner", "Domain belongs to a documented recruitment partner."
    elif company and host and registered(host) and registered(host) not in {registered(h) for h in company.hosts}:
        status, reason = "unrelated_domain", "Domain differs from confirmed employer and partner domains."
    else:
        status, reason = "unknown_relationship", "There is insufficient information to compare this email domain."
    return EmailCheck(value=value, hostname=host, status=status, reason=reason)
