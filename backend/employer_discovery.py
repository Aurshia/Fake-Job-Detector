"""Opt-in, bounded company-name discovery without changing verification."""

from concurrent.futures import ThreadPoolExecutor

from ddgs.exceptions import DDGSException
from pydantic import BaseModel, ConfigDict, Field

from backend import retrieval
from backend.source_registry import company_for, registered, target, words


class DiscoveryRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    employer: str = Field(min_length=2, max_length=120)
    confirmed: bool = False


class DiscoverySource(BaseModel):
    url: str
    title: str
    excerpt: str
    retrieved_at: str
    kind: str


class DiscoveryResult(BaseModel):
    status: str
    sources: list[DiscoverySource]
    limitation: str


def evidence_at(url, employer):
    try:
        target(url)
        final, when, (title, _, body, _) = retrieval.fetch_job_page(url)
    except (ValueError, OSError, retrieval.httpx.HTTPError):
        return None
    title = title.strip()
    host = target(final)[1]
    directory = registered(host) in {"facebook.com", "instagram.com", "linkedin.com", "indeed.com",
                                     "glassdoor.com", "tiktok.com", "youtube.com"}
    kind = ("Directory or social lead" if directory else "Recruitment lead"
            if any(term in (final + title).lower() for term in ("career", "hiring", "jobs")) else "Organization lead")
    for line in [title, *body.splitlines()]:
        if f" {employer} " in f" {words(line)} ":
            return DiscoverySource(url=final, title=title[:200], excerpt=line.strip()[:460], retrieved_at=when,
                                   kind=kind)
    return None


def discover(request):
    if not request.confirmed:
        raise ValueError("Confirm online employer discovery first.")
    if company_for(request.employer):
        raise ValueError("This employer is already in the local registry.")
    employer = retrieval.safe_terms(request.employer)
    canonical = words(employer)
    if len(canonical) < 3:
        raise ValueError("Enter the employer’s public organization name only.")
    try:
        urls = retrieval.DDGSSearch().search(f'"{employer}" official website careers company')
    except (ImportError, RuntimeError, OSError, retrieval.httpx.HTTPError, DDGSException):
        urls = []
    with ThreadPoolExecutor(max_workers=3) as pool:
        sources = [source for source in pool.map(lambda url: evidence_at(url, canonical), dict.fromkeys(urls[:3]))
                   if source is not None]
    unique = list({source.url: source for source in sources}.values())
    return DiscoveryResult(status="leads_found" if unique else "unavailable", sources=unique, limitation=(
        "These pages mention the employer. Their ownership and independence remain unverified. "
        "Discovery does not confirm the vacancy, application channel or recruiter."
        if unique else "No readable public evidence mentioning this employer was found in the limited search."))
