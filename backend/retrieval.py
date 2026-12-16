import ipaddress
import json
import os
import re
import socket
import ssl
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime
from functools import lru_cache
from pathlib import Path
from string import ascii_letters, digits
from time import monotonic
from typing import Protocol
from urllib.parse import parse_qsl, urljoin, urlsplit

import httpx
import pymupdf
import tldextract
import truststore
from bs4 import BeautifulSoup

from backend.diagnostics import redact
from backend.extraction import EMAIL, PHONE
from backend.schemas import EmployerCandidate, Evidence

MAX_RESPONSE = 2 * 1024 * 1024
MAX_PUBLIC_PDF = 8 * 1024 * 1024
DOMAINS = tldextract.TLDExtract(suffix_list_urls=(), include_psl_private_domains=True)
REDIRECTS = {301, 302, 303, 307, 308}
ATS = {"greenhouse.io", "lever.co", "myworkdayjobs.com", "ashbyhq.com", "workable.com", "smartrecruiters.com"}
JOB_BOARDS = {"indeed.com", "linkedin.com", "glassdoor.com", "rozee.pk", "mustakbil.com", "ziprecruiter.com"}
AGENCIES = {"randstad.com", "adecco.com", "manpower.com", "roberthalf.com"}
ROLE_TERMS = set((
    "data analyst analysis engineer engineering software developer python django java javascript "
    "teacher teaching nurse nursing accountant accounting mechanic technician sales marketing designer "
    "manager assistant administrator research laboratory scientific forecasts market prepare forecasting "
    "customer support financial finance driver warehouse recruitment graphic content writer reporting "
    "سرکاری آسامی ڈیٹا تجزیہ کار اکاؤنٹنٹ استاد انجینئر سافٹ ویئر تجربہ معاون نرسنگ"
).split())


def registered(host: str) -> str:
    return DOMAINS(host).top_domain_under_public_suffix


def now():
    return datetime.now(UTC).isoformat()


def url_parts(url: str):
    if len(url) > 2048 or any(ord(char) <= 32 or char == "\\" for char in url):
        raise ValueError("Malformed URL.")
    parsed = urlsplit(url)
    if (parsed.scheme not in {"http", "https"} or not parsed.hostname
            or parsed.username is not None or parsed.password is not None
            or parsed.port not in {None, 443 if parsed.scheme == "https" else 80}):
        raise ValueError("Use a public HTTP or HTTPS URL on its standard port.")
    return parsed


def audit_url(value):
    """Keep public candidate URLs free of embedded credentials and private literal targets."""
    try:
        parsed = url_parts(value)
        hostname = parsed.hostname
        if "." not in hostname or hostname.endswith((".localhost", ".local", ".internal")):
            return None
        try:
            address = ipaddress.ip_address(hostname)
        except ValueError:
            address = None
        if address and (not address.is_global or address.is_multicast or address.is_reserved):
            return None
        if any(key.lower().replace("-", "_") in {"password", "passwd", "secret", "api_key", "apikey",
                                                  "access_token", "auth_token", "token", "otp"}
               for key, _ in parse_qsl(parsed.query, max_num_fields=64)):
            return None
        return parsed._replace(fragment="").geturl()
    except (ValueError, TypeError, AttributeError):
        return None


def public_ip(host, port):
    answers = socket.getaddrinfo(host, port, type=socket.SOCK_STREAM)
    addresses = [ipaddress.ip_address(row[4][0]) for row in answers]
    checked = [getattr(ip, "ipv4_mapped", None) or ip for ip in addresses]
    if not checked or any(not ip.is_global or ip.is_multicast or ip.is_reserved for ip in checked):
        raise ValueError("URL resolves to a non-public address.")
    return next((str(ip) for ip in addresses if ip.version == 4), str(addresses[0]))


def page_data(content: bytes, encoding: str | None, *, issuer_directory=False):
    soup = BeautifulSoup(content, "html.parser", from_encoding=encoding)
    title = soup.title.get_text(" ", strip=True)[:240] if soup.title else ""
    published = soup.find("meta", property="article:published_time")
    description = soup.find("meta", attrs={"name": "description"}) or soup.find("meta", property="og:description")
    schema = []
    for tag in soup.find_all("script", type="application/ld+json", limit=16):
        try:
            obj = json.loads(tag.get_text())
            queue = obj if isinstance(obj, list) else [obj]
            for node in queue[:32]:
                if isinstance(node, dict):
                    graph = node.get("@graph", [])
                    for record in [node, *(graph[:32] if isinstance(graph, list) else [])]:
                        if isinstance(record, dict):
                            schema.append({key: value for key, value in record.items()
                                           if key not in {"linked_pages", "redirect_chain", "page_description"}})
        except (ValueError, RecursionError):
            continue
    footer = soup.find("footer")
    contact = footer.get_text(" ", strip=True)[:700] if footer else ""
    for tag in soup(["script", "style", "noscript", "header", "footer", "nav", "template"]):
        tag.decompose()
    body = soup.find("main") or soup.find("article") or soup.body or soup
    if description and isinstance(description.get("content"), str):
        schema.append({"page_description": description["content"][:500]})
    schema.append({"linked_pages": [(anchor.get("href"), anchor.get_text(" ", strip=True)[:180])
                                   for anchor in body.find_all("a", href=True, limit=150)]})
    if issuer_directory:
        schema.append({"issuer_directory": [
            (anchor["data-title"][:160], anchor["href"])
            for anchor in body.select('a[data-title][href^="/company/"]', limit=900)
            if all(char in ascii_letters + digits + "-_" for char in anchor["href"].removeprefix("/company/"))
        ]})
    excerpt = (body.get_text("\n", strip=True)[:23300] + "\n" + contact).strip()
    publication = published.get("content") if published else None
    return title, publication[:80] if isinstance(publication, str) else None, excerpt, schema


def public_pdf_data(content):
    try:
        with pymupdf.open(stream=content, filetype="pdf") as document:
            if document.needs_pass:
                raise ValueError("The public PDF is encrypted.")
            title = (document.metadata.get("title") or "Public PDF notice")[:240]
            excerpt = "\n".join(page.get_text()[:4000] for page in document.pages(0, min(len(document), 8)))
            return title, None, excerpt[:24000].strip(), []
    except pymupdf.FileDataError as error:
        raise ValueError("The public PDF could not be read.") from error


@lru_cache(maxsize=64)
def cached_page(url: str, time_bucket: int, *, html_only=False):
    deadline = monotonic() + 12
    current = url
    redirects = []
    with httpx.Client(trust_env=False, timeout=5, headers={"Accept-Encoding": "identity"},
                      verify=truststore.SSLContext(ssl.PROTOCOL_TLS_CLIENT),
                      limits=httpx.Limits(max_keepalive_connections=0)) as client:
        for _ in range(5):
            if monotonic() > deadline:
                raise ValueError("Webpage exceeded retrieval limits.")
            if html_only:
                from backend.source_registry import target
                parsed, host = target(current)
                client.cookies.clear()
            else:
                parsed = url_parts(current)
                host = parsed.hostname.encode("idna").decode("ascii")
            if any(key.casefold().replace("-", "_") in {
                "password", "passwd", "secret", "api_key", "apikey", "access_token", "auth_token", "token", "otp"
            } for key, _ in parse_qsl(parsed.query, max_num_fields=64)):
                raise ValueError("Use a public listing URL without access credentials.")
            # Connect to the vetted address and retain the original TLS identity and Host.
            address = public_ip(host, parsed.port or (443 if parsed.scheme == "https" else 80))
            original = httpx.URL(current)
            if html_only:
                original = original.copy_with(host=host)
            pinned = original.copy_with(host=address)
            with client.stream("GET", pinned, headers={
                "Host": original.netloc.decode("ascii"),
                "Accept": "text/html, text/plain, application/xhtml+xml, application/pdf",
            }, extensions={"sni_hostname": host}) as response:
                if response.status_code in REDIRECTS and "location" in response.headers:
                    next_url = urljoin(current, response.headers["location"])
                    if parsed.scheme == "https" and url_parts(next_url).scheme != "https":
                        raise ValueError("An HTTPS source redirected to HTTP.")
                    redirects.append(next_url)
                    current = next_url
                    continue
                response.raise_for_status()
                kind = response.headers.get("content-type", "").split(";")[0].lower()
                supported = {"text/html", "text/plain", "application/xhtml+xml"}
                if not html_only:
                    supported.add("application/pdf")
                if kind not in supported:
                    raise ValueError("This URL does not contain a supported webpage or PDF.")
                content = bytearray()
                limit = MAX_PUBLIC_PDF if kind == "application/pdf" else MAX_RESPONSE
                if response.headers.get("content-encoding", "identity").lower() != "identity":
                    raise ValueError("Source did not honor uncompressed retrieval.")
                for chunk in response.iter_raw(chunk_size=16384):
                    content.extend(chunk)
                    if len(content) > limit or monotonic() > deadline:
                        raise ValueError("Webpage exceeded retrieval limits.")
                if kind == "application/pdf":
                    page = public_pdf_data(bytes(content))
                else:
                    page = page_data(bytes(content), response.charset_encoding,
                                     issuer_directory=(host == "dps.psx.com.pk" and parsed.path == "/screener"))
                title, published, excerpt, schema = page
                return current, now(), (title, published, excerpt, [*schema, {"redirect_chain": redirects}])
    raise ValueError("Too many redirects.")


def fetch(url):
    return cached_page(url, int(monotonic() // 300))


def fetch_job_page(url):
    return cached_page(url, int(monotonic() // 300), html_only=True)


class SearchProvider(Protocol):
    def search(self, query: str) -> list[str]: ...


@lru_cache(maxsize=128)
def ddgs_search(query, bucket, backend="auto"):
    from ddgs import DDGS
    from ddgs.exceptions import DDGSException
    try:
        return tuple(row["href"] for row in DDGS(timeout=4).text(
            query, max_results=3, backend=backend) if row.get("href"))
    except DDGSException as error:
        if str(error).strip().lower() == "no results found.":
            return ()
        raise


class DDGSSearch:
    def search(self, query, *, backend="auto"):
        return list(ddgs_search(query, int(monotonic() // 300), backend))


def safe_terms(value):
    if (not isinstance(value, str) or not value or "@" in value or "://" in value
            or PHONE.search(value) or redact(value) != value):
        return ""
    return " ".join(re.findall(r"[\w.&/-]+", value, flags=re.UNICODE))[:110].strip()


def official_sources():
    default = Path(__file__).resolve().parent.parent / "config" / "official_sources.json"
    return json.loads(Path(os.getenv("JOBSHIELD_OFFICIAL_SOURCES") or default).read_text(encoding="utf-8"))


def schema_type(record, expected):
    types = record.get("@type")
    return types == expected or (isinstance(types, list) and expected in types)


def record_source(source, future, metadata):
    try:
        final, stamp, (heading, published, body, structured) = future.result()
        source.title, source.final_url, source.retrieved_at = heading, final, stamp
        source.domain = url_parts(final).hostname
        posting_dates = [item.get("datePosted") for item in structured
                         if isinstance(item, dict) and schema_type(item, "JobPosting")]
        source.publication_date = published or next(
            (value[:80] for value in posting_dates if isinstance(value, str)), None)
        source.excerpt = body
        source.redirects = next((item["redirect_chain"] for item in structured if "redirect_chain" in item), [])
        # Structured vacancy metadata can be useful even on a mostly JavaScript page.
        posting = next((item for item in structured if schema_type(item, "JobPosting")
                        and isinstance(item.get("title"), str)), None)
        if not body and posting:
            description = posting.get("description")
            source.excerpt = posting["title"][:240]
            if isinstance(description, str):
                source.excerpt += "\n" + BeautifulSoup(description[:3000], "html.parser").get_text(" ", strip=True)
        source.success = bool(source.excerpt)
        if not posting and len(source.excerpt) < 260 and re.search(
            r"(?:enable|requires?)\s+(?:java\s*script|javascript)", source.excerpt, re.I
        ):
            source.success = False
        source.retrieval_status = "retrieved" if source.success else "no readable HTML or vacancy metadata"
        domain = registered(source.domain)
        if domain in ATS:
            source.category = "applicant tracking system"
        elif domain in JOB_BOARDS:
            source.category = "third-party recruitment platform"
        elif domain in AGENCIES or any(schema_type(item, "EmploymentAgency") for item in structured):
            source.category = "recruitment agency"
        elif posting:
            source.category = "unverified vacancy page"
        metadata[source.id] = structured
    except httpx.HTTPStatusError as error:
        source.retrieval_status = f"HTTP {error.response.status_code}"
    except httpx.TimeoutException:
        source.retrieval_status = "request timed out"
    except (OSError, httpx.HTTPError):
        source.retrieval_status = "network or DNS failure"
    except (ValueError, httpx.InvalidURL):
        source.retrieval_status = "URL rejected or content could not be read"


def direct_links(company, title, evidence, metadata, configuration, visited):
    title = title.casefold()
    if not company or not title:
        return {}
    domains = {entry["domain"] for entry in configuration
               if entry["name"].casefold() == company.casefold()
               and entry["category"] in {"company website", "Pakistan recruitment portal"}}
    links = {}
    for source in evidence:
        if not source.success or not source.final_url.startswith("https://"):
            continue
        if not any(source.domain == domain or source.domain.endswith("." + domain) for domain in domains):
            continue
        for item in metadata.get(source.id, []):
            if not isinstance(item, dict):
                continue
            for href, anchor_text in item.get("linked_pages", []):
                if title not in anchor_text.casefold():
                    continue
                target = urljoin(source.final_url, href)
                try:
                    parsed = url_parts(target)
                except ValueError:
                    continue
                if parsed.scheme == "https" and target != source.final_url and target not in visited:
                    links.setdefault(target, source.id)
                if len(links) == 3:
                    return links
    return links


def employer_candidates(evidence, metadata):
    candidates = []
    for source in evidence:
        if not source.success or source.provenance not in {"advertisement URL", "submitted URL"}:
            continue
        records = metadata.get(source.id, [])
        first_candidate = len(candidates)
        organizations = {entry["@id"]: entry for entry in records
                         if isinstance(entry.get("@id"), str) and schema_type(entry, "Organization")}
        for entry in records:
            posting = schema_type(entry, "JobPosting")
            if not posting and not any(schema_type(entry, kind) for kind in ("Organization", "Corporation")):
                continue
            organization = entry.get("hiringOrganization") if posting else entry
            if not isinstance(organization, dict):
                continue
            pointer = organization.get("@id")
            if isinstance(pointer, str) and pointer in organizations:
                organization = organizations[pointer] | organization
            name = organization.get("name") or organization.get("legalName")
            if not safe_terms(name):
                continue
            claimed = organization.get("url") or organization.get("sameAs")
            claimed = claimed[0] if isinstance(claimed, list) and claimed else claimed
            domain = None
            if isinstance(claimed, str):
                try:
                    domain = registered(url_parts(claimed).hostname)
                except ValueError:
                    pass
            reference = entry.get("identifier")
            if isinstance(reference, dict):
                reference = reference.get("value")
            location = entry.get("jobLocation")
            address = location.get("address") if isinstance(location, dict) else None
            locality = address.get("addressLocality") if isinstance(address, dict) else None
            candidates.append(EmployerCandidate(
                name=name[:160], source_id=source.id, claimed_domain=domain or None,
                basis="JobPosting hiringOrganization" if posting else "Organization metadata",
                title=entry["title"][:160] if posting and isinstance(entry.get("title"), str) else None,
                reference=str(reference)[:80] if posting and isinstance(reference, (int, str)) else None,
                location=locality[:120] if isinstance(locality, str) else None,
            ))
        if len(candidates) == first_candidate and source.category == "applicant tracking system":
            headline = re.fullmatch(r"(?:Job Application for|Careers?:)\s+(.{3,130})\s+at\s+(.{2,100})",
                                    source.title, re.I)
            if headline and safe_terms(headline[2]):
                candidates.append(EmployerCandidate(name=headline[2], title=headline[1], source_id=source.id,
                                                     basis="ATS page title"))
    unique = {}
    for item in sorted(candidates, key=lambda item: item.basis.startswith("JobPosting"), reverse=True):
        unique.setdefault((item.name.casefold(), item.source_id, item.title), item)
    return list(unique.values())[:8]


def description_phrase(text):
    # Suppress entire lines with possible contact information. Use a limited
    # occupational vocabulary for the remaining unstructured text.
    snippets = []
    for line in text.splitlines()[:35]:
        if EMAIL.search(line) or PHONE.search(line) or redact(line) != line:
            continue
        run = []
        for word in re.findall(r"[^\W_]+", line.casefold()):
            if word in ROLE_TERMS:
                run.append(word)
            elif run:
                snippets.append(run[:6])
                run = []
        if run:
            snippets.append(run[:6])
    return " ".join(max(snippets, key=len, default=[]))


def search_queries(job, candidates, description, domains):
    company, title, location = (safe_terms(field) for field in (job.company, job.title, job.location))
    reference = safe_terms(job.reference)
    names = list(dict.fromkeys(filter(None, [company, *(safe_terms(item.name) for item in candidates)])))[:3]
    queries = []
    for name in names:
        role = title or next((safe_terms(item.title) for item in candidates if safe_terms(item.name) == name), "")
        queries.append(f'"{name}" "{role}" careers' if role else f'"{name}" official website')
    if company and reference:
        queries.append(f'"{company}" "{reference}"')
    elif reference:
        queries.append(f'"{reference}" recruitment')
    if title and not company:
        queries.append(f'"{title}" {location} vacancy'.replace("  ", " "))
    if not company and not title and (phrase := description_phrase(description)):
        queries.append(f'"{phrase}" vacancy')
    for name in names:
        queries.extend([f'"{name}" official careers', f'"{name}" recruitment scam warning'])
    for item in candidates[:2]:
        if item.claimed_domain:
            queries.append(f'"{safe_terms(item.name)}" "{item.claimed_domain}" official')
    if names and location and any(part in location.casefold() for part in ("pakistan", "islamabad", "karachi",
                                                                            "اسلام آباد", "پاکستان", "کراچی")):
        queries.append(f'"{names[0]}" site:njp.gov.pk OR site:fpsc.gov.pk')
    if names and any("\u0600" <= char <= "\u06ff" for char in names[0] + title):
        queries.append(f'{names[0]} {title} نوکری آسامی'.replace("  ", " "))
    for domain in domains[:2]:
        queries.append(f'"{domain}" recruitment employer')
    return list(dict.fromkeys(queries))[:10]


def collect(job, manual, provider=None, *, advertisement="", trace=None):
    provider = provider or DDGSSearch()
    configuration = official_sources()
    seeds = {url: ("advertisement URL", None) for url in job.urls[:5]}
    seeds.update({url: seeds.get(url, ("submitted URL", None)) for url in manual[:5]})
    retrieved, metadata = [], {}

    def fetch_rows(pool, rows):
        futures = {url: pool.submit(fetch, url) for url in rows}
        for url, (provenance, parent) in rows.items():
            source = Evidence(id=f"E{len(retrieved) + 1}", url=url, retrieved_at=now(),
                              provenance=provenance, linked_from=parent)
            record_source(source, futures[url], metadata)
            retrieved.append(source)

    with ThreadPoolExecutor(max_workers=4) as pool:
        fetch_rows(pool, seeds)
        candidates = employer_candidates(retrieved, metadata)
        domains = list(dict.fromkeys(job.domains + [registered(source.domain) for source in retrieved if source.domain]))
        queries = search_queries(job, candidates, advertisement, list(filter(None, domains)))
        names = {name.casefold() for name in [job.company, *(candidate.name for candidate in candidates)] if name}
        rows = {}
        for entry in configuration:
            if entry.get("url") and any(name.casefold() in names for name in [entry["name"], *entry.get("aliases", [])]):
                rows.setdefault(entry["url"], ("configured source", None))
        failures = 0
        futures = [pool.submit(provider.search, query) for query in queries]
        for query, future in zip(queries, futures):
            results = []
            outcome = "empty"
            try:
                results = [url for url in future.result()[:3] if isinstance(url, str)]
                if results:
                    outcome = "returned results"
                for url in results:
                    rows.setdefault(url, ("search", None))
            except Exception as error:
                failures += 1
                outcome = type(error).__name__
            if trace is not None:
                trace.append({"query": redact(query), "outcome": outcome, "results": [redact(url) for url in results]})
        fetch_rows(pool, dict([(url, row) for url, row in rows.items() if url not in seeds][:max(0, 14-len(seeds))]))
        linked = {}
        observed = {source.url: source for source in retrieved}
        targets = [(job.company, job.title)] + [(item.name, job.title or item.title) for item in candidates[:4]]
        for company, title in targets:
            if not company or not title:
                continue
            for url, parent in direct_links(company, title, retrieved, metadata, configuration, set()).items():
                if url in observed:
                    observed[url].linked_from = parent
                else:
                    linked.setdefault(url, ("official link", parent))
        fetch_rows(pool, dict(list(linked.items())[:3]))
    return retrieved, metadata, failures, len(queries)

