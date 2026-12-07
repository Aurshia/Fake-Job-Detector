"""Bounded source discovery. Search results are leads, not evidence.

All actual page requests are delegated to the existing guarded HTTP transport.
Only registry-authorized URLs may produce an official match. A scoped public ATS
page without independent employer provenance can be retained as an unverified lead.
"""
from dataclasses import dataclass, field
from urllib.parse import urlsplit
from concurrent.futures import ThreadPoolExecutor
import re

from backend.greenhouse_fallback import comparable
from backend.search_recovery import plan_queries
from backend.public_board import is_linkedin_job
from backend.post_evidence import linkedin_post

AUTHORIZED = {"official", "recognized_third_party"}
ATS_HOSTS = {"boards.greenhouse.io", "job-boards.greenhouse.io", "job-boards.eu.greenhouse.io",
             "jobs.lever.co", "jobs.eu.lever.co"}
MAX_QUERIES = 2
MAX_PAGES = 4


@dataclass
class Discovery:
    url: str | None = None
    page: object | None = None
    attempts: list[dict] = field(default_factory=list)
    queries: int = 0
    public_lead: bool = False


def candidate_url(url):
    try:
        u = urlsplit(url)
        return bool(u.scheme == "https" and u.hostname and u.username is None and u.password is None
                    and u.port in (None, 443) and len(url) <= 2048 and not any(c.isspace() or c == "\\" for c in url))
    except (TypeError, ValueError):
        return False


def safe_ats(url):
    u = urlsplit(url)
    if u.hostname not in ATS_HOSTS:
        return False
    if "greenhouse.io" in u.hostname:
        return bool(re.fullmatch(r"/[A-Za-z0-9_-]+/jobs/\d+/?", u.path))
    return bool(re.fullmatch(r"/[A-Za-z0-9_-]+/[A-Fa-f0-9-]{36}/?", u.path))


def query_plan(job, company, sanitize):
    return plan_queries(job, company, sanitize, MAX_QUERIES)

def identity_agrees(job, page):
    if not job.job_title or not page.job_title or comparable(job.job_title) != comparable(page.job_title):
        return False
    if not job.company_name or not page.company_name or comparable(job.company_name) != comparable(page.company_name):
        return False
    if job.job_id and page.job_id and job.job_id.strip().casefold() != page.job_id.strip().casefold():
        return False
    ref = bool(job.job_id and page.job_id and job.job_id.strip().casefold() == page.job_id.strip().casefold())
    location = bool(job.location and any(comparable(job.location) == comparable(v) for v in page.locations))
    return ref or location


def discover(job, company, *, sanitize, search, authorize, fetch, official_match, public_match=None):
    """Return one unambiguous official match, or a weaker ATS lead, never a verdict.

    Search and retrieval are bounded. Distinct matching pages are not silently
    resolved to one job. All attempted candidates have an auditable outcome.
    """
    result = Discovery()
    queries = query_plan(job, company, sanitize)
    result.queries = len(queries)
    if not queries:
        return result
    urls = []
    for query in queries:
        try:
            rows = search(query)
            for url in rows[:6]:
                if candidate_url(url) and url not in urls:
                    urls.append(url)
        except Exception:
            # Provider failures are uncertainty, never a fraud indicator.
            result.attempts.append({"host": None, "outcome": "search_unavailable"})
    candidates = []
    for url in urls:
        host = urlsplit(url).hostname
        trusted = authorize(url, company) in AUTHORIZED
        if trusted or safe_ats(url) or (public_match is not None and (is_linkedin_job(url) or linkedin_post(url))):
            candidates.append((url, trusted))
        else:
            result.attempts.append({"host": host, "outcome": "unrecognized_source_skipped"})
    candidates.sort(key=lambda item: not item[1])
    candidates = candidates[:MAX_PAGES]
    matches, leads, board_matches = {}, {}, {}
    def read(item):
        url, trusted = item
        try:
            page, error = fetch(url)
            if error or not page or page.expired or page.issue or page.format == "no_listing":
                return url, page, "unavailable_or_not_listing"
            trail = [url, *page.redirects, page.final_url]
            if trusted and all(candidate_url(v) and authorize(v, company) in AUTHORIZED for v in trail):
                if official_match(page, url):
                    return url, page, "official_match"
                return url, page, "details_not_matched"
            if public_match is not None and all(candidate_url(v) and (is_linkedin_job(v) or linkedin_post(v)) for v in trail) and public_match(page):
                return url, page, "corroborating_public_listing"
            if all(candidate_url(v) and safe_ats(v) for v in trail) and identity_agrees(job, page):
                return url, page, "unverified_public_lead"
            return url, page, "provenance_or_details_unconfirmed"
        except Exception:
            return url, None, "candidate_unavailable"
    # Parallel page fetches use the existing per-request size/time/redirect caps.
    with ThreadPoolExecutor(max_workers=2) as pool:
        for url, page, outcome in pool.map(read, candidates):
            result.attempts.append({"host": urlsplit(url).hostname, "outcome": outcome})
            if outcome == "official_match":
                matches[page.final_url.split("#", 1)[0]] = (url, page)
            elif outcome == "corroborating_public_listing":
                board_matches[page.final_url.split("#", 1)[0]] = (url, page)
            elif outcome == "unverified_public_lead":
                leads[page.final_url.split("#", 1)[0]] = (url, page)
    if len(matches) == 1:
        result.url, result.page = next(iter(matches.values()))
    elif len(matches) > 1:
        result.attempts.append({"host": None, "outcome": "ambiguous_official_matches"})
    elif board_matches:
        # Multiple matching copies are corroboration, not unique official vacancies.
        result.url, result.page = next(iter(board_matches.values()))
        result.public_lead = True
        if len(board_matches) > 1:
            result.attempts.append({"host": None, "outcome": "multiple_corroborating_public_listings"})
    elif len(leads) == 1:
        result.url, result.page = next(iter(leads.values()))
        result.public_lead = True
    elif len(leads) > 1:
        result.attempts.append({"host": None, "outcome": "ambiguous_public_leads"})
    return result
