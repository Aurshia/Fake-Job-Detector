"""Bounded public discovery and independent employer attribution for investigations."""

import re
from concurrent.futures import ThreadPoolExecutor, wait
from dataclasses import dataclass
from functools import partial
from time import monotonic
from typing import Literal
from urllib.parse import urljoin, urlsplit

import httpx
from ddgs.exceptions import DDGSException
from pydantic import BaseModel, Field

from backend import retrieval, structured_ats
from backend.job_identity import POSITION_COUNT, company_names, place_names, role_words, same_company
from backend.source_registry import PERSONAL_DOMAINS, words
from backend.vacancy_page import VacancyPage, clean_untrusted, parse_page

PSX_HOST = "dps.psx.com.pk"
PSX_DIRECTORY = f"https://{PSX_HOST}/screener"
PAKISTAN_MARKERS = {"pakistan", "khyber pakhtunkhwa", "islamabad", "karachi", "lahore", "sindh",
                    "peshawar", "punjab", "quetta", "balochistan", "rawalpindi", "multan"}
NAVIGATION = re.compile(r"\b(?:careers?|recruit(?:ment)?|jobs|vacanc(?:y|ies))\b", re.I)
REQUIREMENTS = {"pashto", "urdu", "bilingual", "apprenticeship", "licence", "forklift", "accounting", "bba",
                "mba", "registered nurse", "retail network", "sales development", "security clearance"}
CONTACT_SUFFIXES = ("recruitment", "careers", "career", "hiring", "vacancies", "vacancy", "jobs", "job",
                    "warehouse", "company", "limited", "ltd", "incorporated", "inc")
CONTACT_GENERIC = {"private", "contact", "info", "hello", "admin", "office", "recruiter", "recruitment",
                   "careers", "career", "hiring", "jobs", "job", "hr", "humanresources"}
POOL = ThreadPoolExecutor(max_workers=10, thread_name_prefix="jobshield-public")
TIME_LIMIT = 34
FETCH_LIMIT = 15


class SearchAttempt(BaseModel):
    query: str
    status: Literal["results", "empty", "failed", "timed_out"]
    results: list[str] = Field(default_factory=list)
    error: str | None = None
    provider: str | None = None


class PublicSource(BaseModel):
    id: str
    url: str
    final_url: str | None = None
    title: str = ""
    status: Literal["inaccessible", "retrieved_no_vacancy", "retrieved_unparsed", "parsed",
                    "unrelated_vacancy", "corroboration_lead", "matching_public_vacancy",
                    "matching_official_vacancy", "expired"]
    excerpt: str = ""
    findings: dict[str, str] = Field(default_factory=dict)
    error: str | None = None
    retrieved_at: str | None = None
    platform: Literal["greenhouse", "lever", "ashby", "smartrecruiters", "workday"] | None = None
    board_id: str | None = None
    vacancy_id: str | None = None
    structured_endpoint: str | None = None
    provenance: Literal["confirmed_employer_associated", "matching_third_party_vacancy",
                        "unconfirmed_recruitment_board", "conflicting_or_impersonating"] | None = None


class OnlineEvidence(BaseModel):
    status: Literal["not_performed", "search_failed", "no_relevant_results", "retrieval_failed",
                    "retrieved", "validated"] = "not_performed"
    queries: list[SearchAttempt] = Field(default_factory=list)
    sources: list[PublicSource] = Field(default_factory=list)
    employer_domain: str | None = None
    employer_source_id: str | None = None
    employer_exists_source_id: str | None = None
    public_vacancy_source_id: str | None = None
    official_vacancy_source_id: str | None = None
    email_association_source_id: str | None = None
    mailbox_source_id: str | None = None
    documented_scam_source_id: str | None = None
    discovery_seconds: float = 0


@dataclass
class Retrieved:
    source: PublicSource
    page: VacancyPage | None = None
    body: str = ""
    metadata: list | None = None


def queries_for(job, company, text, *, fraud_screen=False):
    known_names = [term for raw in ([company.name, *company.aliases] if company else [])
                   if (term := retrieval.safe_terms(raw))]
    name = retrieval.safe_terms(job.company_name) or next(iter(known_names), "")
    role = retrieval.safe_terms(job.job_title)
    location = retrieval.safe_terms(POSITION_COUNT.sub("", job.location or "").replace("|", " ").replace("&", " "))
    normalized = " ".join(role_words(role))
    concise_raw = re.sub(r"\s*\([^()]+\)\s*$", "", job.job_title or "")
    concise = retrieval.safe_terms(concise_raw)
    careers_domain = next((retrieval.registered(domain) for domain in (company.careers_domains if company else [])
                           if domain), "")
    advertised_hosts = []
    for value in job.application_urls or []:
        try:
            if (host_name := urlsplit(value).hostname):
                advertised_hosts.append(retrieval.registered(host_name))
        except (TypeError, ValueError):
            continue
    contact_host = ""
    if job.contact_email and "@" in job.contact_email:
        candidate = job.contact_email.rsplit("@", 1)[1].strip().casefold().rstrip(".")
        try:
            # Search only a registered host; never send the mailbox local-part.
            registered_host = retrieval.registered(candidate)
            if registered_host and registered_host not in {"", "example.com", "example.net", "example.org"}:
                contact_host = registered_host
        except (TypeError, ValueError):
            contact_host = ""
    if not name and not role:
        return [], False
    quoted = f'"{name}"' if name else ""
    pakistan = bool(place_names(job.location) & PAKISTAN_MARKERS)
    first = [" ".join(filter(None, (quoted, concise or role, location))).strip()]
    if name and (role or location):
        first.append(f'{quoted} official careers')
    if name and concise:
        first.append(" ".join(filter(None, (quoted, f'"{concise}"', location))))
    reference = job.job_id or ""
    if reference and (safe_reference := retrieval.safe_terms(reference) or
                      (reference if re.fullmatch(r"[0-9]{5,8}", reference) else "")):
        first.insert(1, " ".join(filter(None, (quoted, safe_reference, "job"))))
    requirement = next((item for item in sorted(REQUIREMENTS, key=lambda term: (-len(term), term))
                        if re.search(rf"\b{re.escape(item)}\b", clean_untrusted(text).lower())), "")
    alias = next((name_variant for name_variant in known_names if words(name_variant) != words(name)), "")
    variations = [" ".join(filter(None, (alias or quoted, normalized or role, requirement or "jobs")))]
    if name:
        variations.append(f"{quoted} site:{PSX_HOST}/company" if pakistan else f"{quoted} recruitment website")
    # Use one domain-scoped query when an employer's careers host is known. This
    # prevents generic board pages from crowding out the official recruitment
    # path while retaining the broad fallbacks for employers outside the registry.
    if careers_domain and (concise or role):
        first.insert(1, f'site:{careers_domain} "{concise or role}"')
    for host_name in advertised_hosts[:1]:
        if host_name and host_name not in {careers_domain, ""} and (concise or role):
            first.insert(1, f'site:{host_name} "{concise or role}"')
    # A contact domain is not proof of an employer, but it is a useful,
    # non-personal search lead for public impersonation and scam advisories.
    # Keep these queries bounded and clearly scoped to recruitment-fraud terms;
    # they must never be used as vacancy-authentication evidence by themselves.
    warning_queries = []
    contact_clues = sorted(_contact_identity_clues(job), key=lambda value: (len(value), value))
    if contact_host:
        warning_queries.append(f'{contact_host} "fake recruitment"')
        warning_queries.append(f'{contact_host} recruitment scam')
        contact_label = re.sub(r"(?:limited|ltd|incorporated|inc)$", "", contact_host.split(".", 1)[0])
        if len(contact_label) >= 4:
            warning_queries.append(f'{contact_label} "fake recruitment"')
    # A personal mailbox is not evidence of fraud, but an employer-like
    # local-part can be a safe discovery clue for public impersonation
    # warnings. Never send the full mailbox address.
    if contact_clues:
        clue = contact_clues[0]
        warning_queries.extend((f'"{clue}" "fake advert"', f'"{clue}" job scam'))
    if fraud_screen and name and (concise or role):
        # A bounded employer-and-role warning search is useful even when the
        # ad has no contact details. Results remain leads until documented_scam_match
        # establishes authoritative provenance and an ad-specific clue.
        role_phrase = f'"{concise or role}"'
        warning_queries.extend((f'"{name}" {role_phrase} "fake recruitment"',
                                f'"{name}" {role_phrase} job scam'))
    queries = list(dict.fromkeys(query for query in warning_queries + first[:6] + variations if query))
    return queries[:6], pakistan


def employer_provenance_queries(job, structured):
    """Return only bounded corporate-careers leads for a supplied ATS vacancy.

    A structured ATS response is already the vacancy seed.  The remaining
    question is whether the claimed employer is independently associated with
    that board.  These queries contain no contact details and deliberately do
    not search for another generic copy of the vacancy.
    """
    fallback_name = (getattr(structured, "employer", None) or
                     getattr(structured, "company_name", None) if structured else None)
    name = retrieval.safe_terms(job.company_name or fallback_name)
    if not name:
        return []
    return list(dict.fromkeys((f'"{name}" official careers', f'"{name}" corporate careers')))


SCAM_REPORT = re.compile(r"\b(?:scam|scammer|fraud|fraudster|impersonat(?:e|ed|ion)|fake recruitment|recruitment fraud|job scam)\b",
                         re.I)
SCAM_SPECIFIC = re.compile(r"\b(?:job scam|fake recruitment|recruitment fraud|advertisement\s+is\s+false|"
                           r"avoid sharing|impersonat(?:e|ed|ion))\b", re.I)
GOVERNMENT_HOST = re.compile(r"(?:^|\.)gov(?:\.[a-z]{2,3})?$|(?:^|\.)gov\.[a-z]{2,3}$", re.I)


def _contact_identity_clues(job):
    """Return non-sensitive employer clues from a mailbox local-part.

    These values are used only for bounded public discovery and matching. A
    mailbox clue never establishes employer or recruiter authenticity.
    """
    if not job.contact_email or "@" not in job.contact_email:
        return set()
    local = job.contact_email.rsplit("@", 1)[0].casefold()
    tokens = {part for part in re.split(r"[^a-z0-9]+", local) if len(part) >= 4}
    compact = re.sub(r"[^a-z0-9]", "", local)
    changed = True
    while changed:
        changed = False
        for suffix in sorted(CONTACT_SUFFIXES, key=len, reverse=True):
            if compact.endswith(suffix) and len(compact) - len(suffix) >= 4:
                compact = compact[:-len(suffix)]
                changed = True
                break
    if len(compact) >= 4:
        tokens.add(compact)
    return {token for token in tokens if token not in CONTACT_GENERIC}


def _domain_clues(job):
    """Return conservative employer-like tokens from a contact domain.

    These are search/matching clues only.  They do not establish that the
    advertised sender represents the organization named by the token.
    """
    if not job.contact_email or "@" not in job.contact_email:
        return set()
    host_name = job.contact_email.rsplit("@", 1)[1].casefold().rstrip(".")
    try:
        label = retrieval.DOMAINS(host_name).domain
    except (AttributeError, TypeError, ValueError):
        label = host_name.split(".", 1)[0]
    label = re.sub(r"(?:limited|ltd|incorporated|inc)$", "", label)
    parts = [part for part in re.split(r"[^a-z0-9]+", label) if len(part) >= 4]
    return {part for part in parts if part not in {"limited", "ltd", "incorporated", "company", "careers", "jobs", "recruitment"}}


def documented_scam_match(item, job, *, established_domains=()):
    """Check an already retrieved public page for a matching authoritative warning.

    A page is eligible when it is an authoritative government report or a
    warning published on a domain independently matching an employer identity
    clue, explicitly describes recruitment fraud, and shares a concrete clue
    with the advertisement. Generic scam advice therefore cannot create a
    high-risk finding without an identity or phrase match.
    """
    source = item.source
    final = source.final_url or source.url or ""
    parsed = urlsplit(final)
    host_name = (parsed.hostname or "").casefold()
    body = " ".join((source.title or "", item.body or ""))
    if not SCAM_REPORT.search(body):
        return False
    registered_host = retrieval.registered(host_name) if host_name else ""
    if job.contact_email and "@" in job.contact_email:
        advertised_root = retrieval.registered(job.contact_email.rsplit("@", 1)[1].casefold().rstrip("."))
        if advertised_root and advertised_root in set(established_domains):
            # A warning about impersonation does not match an advertisement
            # whose contact domain is independently established as the same
            # employer domain.
            return False
    clues = _domain_clues(job) | _contact_identity_clues(job)
    if job.company_name:
        clues.update(part for part in re.findall(r"[a-z0-9]{4,}", words(job.company_name))
                     if part not in {"limited", "company", "corporation", "group"})
    host_labels = set(re.findall(r"[a-z0-9]+", registered_host.casefold()))
    official_employer_host = bool(host_labels & clues)
    authoritative = bool(GOVERNMENT_HOST.search(host_name) or host_name.endswith((".gov.au", ".gov.uk", ".gov.pk"))
                        or official_employer_host)
    if not authoritative or not clues or not any(re.search(rf"\b{re.escape(clue)}\b", body, re.I) for clue in clues):
        return False
    if official_employer_host and not SCAM_SPECIFIC.search(body):
        return False
    if official_employer_host:
        # An employer blog can contain unrelated safety notices.  Require a
        # second, advertisement-specific clue before treating its warning as
        # evidence about this offer: either the notice discusses a role-like
        # term that appears in the ad, or it explicitly warns about corporate
        # contact details while the ad uses a personal mailbox.  This prevents
        # every legitimate vacancy at the same employer from inheriting a
        # high-risk decision merely because a generic warning exists.
        role_terms = {term for term in re.findall(r"[a-z0-9]{4,}", words(job.job_title or ""))
                      if term not in {"jobs", "job", "work", "role", "position"}}
        role_match = bool(role_terms and any(re.search(rf"\b{re.escape(term)}\b", body, re.I)
                                             for term in role_terms))
        mail_host = job.contact_email.rsplit("@", 1)[1].casefold().rstrip(".") \
            if job.contact_email and "@" in job.contact_email else ""
        contact_warning = bool(mail_host in PERSONAL_DOMAINS and
                               re.search(r"corporate\s+emails?|contact\s+details|legitimate\s+jobs", body, re.I))
        if not (role_match or contact_warning):
            return False
    if official_employer_host:
        source.findings["Official employer warning source"] = (
            "The warning was published on a domain whose registered name matches an employer identity clue in the advertisement."
        )
    cleaned = clean_untrusted(item.body or source.title)
    # Prefer the specific recruitment-fraud sentence over an unrelated scam
    # section earlier on a multi-topic employer blog (for example, a loan
    # warning followed by a job-scam warning).
    marker = SCAM_SPECIFIC.search(cleaned) or SCAM_REPORT.search(cleaned)
    start = max(0, (marker.start() - 180) if marker else 0)
    excerpt = cleaned[start:start + 650]
    source.findings["Documented recruitment scam report"] = (
        "An authoritative public report describes recruitment fraud involving a matching employer or domain clue."
    )
    source.findings["Documented report excerpt"] = excerpt
    source.excerpt = excerpt
    return True


def bounded_calls(inputs, worker, deadline, allowance):
    futures = [POOL.submit(worker, item) for item in inputs]
    done, _ = wait(futures, timeout=max(0, min(allowance, deadline - monotonic())))
    for future in futures:
        if future not in done:
            future.cancel()
    return [future.result() if future in done else None for future in futures]


def search(query, *, provider="bing"):
    try:
        results = []
        for url in retrieval.DDGSSearch().search(query, backend=provider)[:3]:
            safe = retrieval.audit_url(url)
            if not safe:
                continue
            parsed = urlsplit(safe)
            if retrieval.registered(parsed.hostname) == "bing.com" and parsed.path == "/aclick":
                continue
            results.append(safe)
        return SearchAttempt(query=query, status="results" if results else "empty",
                             results=results, provider=provider)
    except (DDGSException, ImportError, OSError, httpx.HTTPError, RuntimeError) as error:
        return SearchAttempt(query=query, status="timed_out" if "timeout" in type(error).__name__.lower() else "failed",
                             error=type(error).__name__, provider=provider)


def download(url):
    structured = structured_ats.retrieve(url)
    if structured and structured.ok:
        page = structured.page()
        reference = structured.reference
        source = PublicSource(
            id="", url=reference.source_url, final_url=reference.source_url,
            title=page.job_title if page else "", status="parsed", excerpt=clean_untrusted(page.description or "")[:650] if page else "",
            retrieved_at=page.retrieved_at if page else None, platform=reference.platform,
            board_id=reference.board_id, vacancy_id=reference.vacancy_id,
            structured_endpoint=reference.api_url,
        )
        source.findings["Structured ATS retrieval"] = f"{reference.platform} public endpoint"
        return Retrieved(source, page, clean_untrusted(page.description or "") if page else "", [])
    try:
        final, stamp, (title, _, body, metadata) = result = retrieval.fetch_job_page(url)
        page = parse_page(url, result)
        status = {"parsed": "parsed", "unparsed_vacancy": "retrieved_unparsed",
                   "inaccessible": "inaccessible" }.get(page.parse_status, "retrieved_no_vacancy")
        source = PublicSource(id="", url=url, final_url=retrieval.audit_url(final), title=title,
                              status=status, error=page.issue, retrieved_at=stamp)
        return Retrieved(source, page, clean_untrusted(body), metadata)
    except httpx.HTTPStatusError as error:
        detail = f"HTTP {error.response.status_code}"
    except (httpx.HTTPError, OSError, ValueError) as error:
        detail = type(error).__name__
    return Retrieved(PublicSource(id="", url=url, status="inaccessible", error=detail))


def links(item):
    return next((entry["linked_pages"] for entry in (item.metadata or []) if "linked_pages" in entry), [])


def host(url):
    return urlsplit(url or "").hostname


def psx_profile(item, name):
    final = item.source.final_url or ""
    parsed = urlsplit(final)
    match = re.fullmatch(r"[A-Z0-9-]+\s+-\s+Stock quote for\s+(.+?)\s+-\s+Pakistan Stock Exchange.*", item.source.title)
    if (parsed.scheme != "https" or parsed.hostname != PSX_HOST
            or not re.fullmatch(r"/company/[A-Z0-9_-]+/?", parsed.path) or not match):
        return None
    if company_names(match[1]) != company_names(name):
        return None
    item.source.findings["Employer existence evidence"] = match[1]
    label = re.search(r"(?im)^WEBSITE\s*\n\s*([A-Za-z0-9.-]+\.[A-Za-z]{2,})\s*$", item.body)
    if not label:
        return None
    href = next((url for url, text in links(item) if text.casefold() == label[1].casefold() and
                 retrieval.audit_url(url) and host(url) == label[1].casefold()), None)
    if href:
        item.source.findings["Official domain attribution"] = label[1]
        return f"https://{label[1].lower()}/"
    return None


def follow_links(items, name, domain):
    targets = []
    for item in items:
        final = item.source.final_url or ""
        if final == PSX_DIRECTORY:
            for candidate, href in next((row["issuer_directory"] for row in item.metadata or []
                                         if "issuer_directory" in row), []):
                if company_names(candidate) == company_names(name):
                    targets.append(urljoin(final, href))
                    break
        if origin := psx_profile(item, name):
            targets.append(origin)
        for href, label in links(item):
            if not href:
                continue
            candidate = retrieval.audit_url(urljoin(final, href))
            if not candidate:
                continue
            if domain and host(final) == domain and host(candidate) == domain and NAVIGATION.search(label):
                targets.append(candidate)
                break
            if item.page and same_company(item.page.company_name, name) and retrieval.registered(host(candidate)) in retrieval.JOB_BOARDS:
                if re.search(r"(?:/jobs/view/|[-/]jobs-\d{4,})", urlsplit(candidate).path) and same_company(
                        item.page.company_name, name) and re.search(r"\b(?:apply|official|listing)\b", label, re.I):
                    targets.append(candidate)
                    break
    return targets


def warning_index_urls(job):
    """Generate bounded, non-employer-specific blog search candidates.

    Search providers can miss an official warning. These candidates use only
    an employer-like mailbox clue and common public domain suffixes; every URL
    is still fetched through the normal public-address/TLS guards and is
    treated as a lead until its page content establishes provenance.
    """
    clues = sorted(_contact_identity_clues(job), key=lambda value: (len(value), value))
    if not clues:
        return []
    clue = clues[0]
    suffixes = ("co.za", "com", "co.uk", "com.au", "pk")
    return [f"https://blog.{clue}.{suffix}/?s=fake+adverts" for suffix in suffixes]


def warning_links(items):
    targets = []
    for item in items:
        if "?s=" not in (item.source.final_url or item.source.url or ""):
            continue
        for href, label in links(item):
            if href and re.search(r"(?:fake|scam|fraud|advert|warning)", f"{label} {href}", re.I):
                targets.append(href)
    return targets


def discover(job, company, text, selected=None, *, fraud_screen=False):
    trace = OnlineEvidence()
    started = monotonic()
    deadline = started + TIME_LIMIT
    # A supplied public ATS vacancy is the strongest retrieval hint.  Fetch its
    # documented JSON representation first and avoid broad search entirely when
    # the structured response is usable.
    structured_seed = None
    visited = set()
    items = []
    if selected:
        structured = structured_ats.retrieve(selected)
        if structured and structured.ok:
            page = structured.page()
            reference = structured.reference
            source = PublicSource(
                id="web-1", url=reference.source_url, final_url=reference.source_url,
                title=page.job_title if page else "", status="parsed",
                excerpt=clean_untrusted(page.description or "")[:650] if page else "",
                retrieved_at=page.retrieved_at if page else None, platform=reference.platform,
                board_id=reference.board_id, vacancy_id=reference.vacancy_id,
                structured_endpoint=reference.api_url,
            )
            source.findings["Structured ATS retrieval"] = f"{reference.platform} public endpoint"
            trace.status = "retrieved"
            structured_seed = Retrieved(source, page, clean_untrusted(page.description or ""), [])
            items.append(structured_seed)
            visited.add(selected.rstrip("/"))
    if structured_seed:
        queries = employer_provenance_queries(job, structured_seed.page)
        pakistan = False
    else:
        queries, pakistan = queries_for(job, company, text, fraud_screen=fraud_screen)
    if queries:
        observed = bounded_calls(queries, search, deadline, 8)
        trace.queries.extend(result or SearchAttempt(query=query, status="timed_out", error="Search deadline",
                                                    provider="bing")
                             for query, result in zip(queries, observed))
        retry = [attempt.query for attempt in sorted(
            (attempt for attempt in trace.queries if not attempt.results),
            key=lambda attempt: (not bool(re.search(r"fake recruitment|recruitment scam|fraud", attempt.query, re.I)),
                                 attempt.query)
        )][:2]
        if retry:
            observed = bounded_calls(retry, partial(search, provider="auto"), deadline, 5)
            trace.queries.extend(result or SearchAttempt(query=query, status="timed_out", error="Search deadline",
                                                        provider="auto") for query, result in zip(retry, observed))
    candidates = list(dict.fromkeys(url for attempt in trace.queries for url in attempt.results))
    seeds = []
    if selected and selected.rstrip("/") not in visited:
        seeds.append(selected)
    if pakistan and job.company_name:
        seeds.append(PSX_DIRECTORY)
    if company:
        # Careers hosts are more useful than a corporate homepage for vacancy
        # discovery, but the homepage remains a useful employer-identity source.
        seeds.extend(f"https://{domain}/" for domain in company.careers_domains[:2])
        seeds.extend(f"https://{domain}/" for domain in company.website_domains[:1])
    # A structured ATS seed plus a bounded corporate-careers search is already
    # sufficient for provenance. Do not add unrelated mailbox-derived warning
    # index URLs to that path; general fraud discovery remains enabled for
    # URL-less investigations.
    candidates = seeds + ([] if structured_seed else warning_index_urls(job)) + candidates
    def retrieve(urls, limit):
        urls = list(dict.fromkeys(url for href in urls if (url := retrieval.audit_url(href))
                                  and url not in visited))[:min(limit, FETCH_LIMIT - len(visited))]
        if not urls or monotonic() >= deadline:
            return
        visited.update(urls)
        observed = bounded_calls(urls, download, deadline, 11)
        for url, item in zip(urls, observed):
            item = item or Retrieved(PublicSource(id="", url=url, status="inaccessible", error="Retrieval deadline"))
            item.source.id = f"web-{len(items) + 1}"
            items.append(item)

    retrieve(candidates, 6 if structured_seed else 10)
    retrieve(warning_links(items), 5)
    for _ in range(3):
        domain = next((host(origin) for item in items if (origin := psx_profile(item, job.company_name))), None)
        retrieve(follow_links(items, job.company_name, domain), 3)
    if any(item.body for item in items):
        trace.status = "retrieved"
    elif trace.queries and all(attempt.status in {"failed", "timed_out"} for attempt in trace.queries):
        trace.status = "search_failed"
    elif items:
        trace.status = "retrieval_failed"
    elif queries:
        trace.status = "no_relevant_results"
    trace.sources = [item.source for item in items]
    established_domains = {
        retrieval.registered(urlsplit(item.source.final_url or item.source.url or "").hostname or "")
        for item in items
        if item.source.final_url and not (urlsplit(item.source.final_url).hostname or "").endswith((".gov.au", ".gov.uk", ".gov.pk"))
        and any(re.search(rf"\b{re.escape(clue)}\b", " ".join((item.source.title or "", item.body or "")), re.I)
                for clue in _domain_clues(job))
    }
    for item in items:
        if documented_scam_match(item, job, established_domains=established_domains):
            # Prefer a page with explicit job-scam wording over a search-index
            # snippet that merely says “fake adverts”.
            if trace.documented_scam_source_id is None or SCAM_SPECIFIC.search(item.body or item.source.excerpt):
                trace.documented_scam_source_id = item.source.id
    trace.discovery_seconds = round(monotonic() - started, 3)
    return trace, items
