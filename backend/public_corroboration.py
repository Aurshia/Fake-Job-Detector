"""Bounded supplementary evidence. Search hits never authenticate an employer.
Only actual guarded retrieval, lexical evidence and source URLs are retained.
"""
import re
from concurrent.futures import ThreadPoolExecutor
from difflib import SequenceMatcher
from urllib.parse import urlsplit

STOP = set('a an the of in on to for and or by with from at as is are be will must can job jobs career careers vacancy vacancies recruitment apply application programme program'.split())


def words(s):
    return re.findall(r'[a-z0-9]+', (s or '').casefold())


def normalize_web_url(value):
    if isinstance(value, str) and re.fullmatch(r'www\.[^\s\\@<>]+', value, re.I):
        return 'https://' + value
    return value


def plan_queries(job, sanitize):
    raw_name = getattr(job, 'company_name', None)
    raw_role = getattr(job, 'job_title', None)
    name = sanitize(raw_name)
    role = sanitize(raw_role)
    if not name or (raw_role and not role):
        return []
    if not role:
        role = sanitize(getattr(job, 'employment_type', None))
    if not role:
        return []
    acronyms = re.findall(r'\(([A-Z][A-Z0-9]{2,9})\)', raw_name or '')
    # Use only already extracted, sanitized public employer and role fields.
    base = re.sub(r'\s*\([A-Z][A-Z0-9]{2,9}\)', '', raw_name or '').strip()
    base = sanitize(base) or name
    shorter = ' '.join(words(role)[:7])
    queries = [f'{acr} {shorter}' for acr in acronyms[:1] if sanitize(acr) == acr]
    queries.append(f'{base} {shorter}')
    if not acronyms:
        # Different ordering and no careers/jobs suffix, avoiding exact-match lock-in.
        queries.append(f'{shorter} {base}')
    return list(dict.fromkeys(queries))[:2]


def acceptable_url(url):
    try:
        u = urlsplit(url)
        return bool(isinstance(url, str) and len(url) <= 2048 and u.scheme == 'https' and u.hostname
                    and u.username is None and u.password is None and u.port in (None, 443)
                    and not any(c.isspace() or c == '\\' for c in url))
    except (ValueError, TypeError, AttributeError):
        return False


def employer_match(name, hay):
    raw = re.sub(r'\s*\([A-Z][A-Z0-9]{2,9}\)', '', name or '')
    needle = words(raw)
    if not needle:
        return False
    if len(needle) < 3:
        return any(hay[i:i+len(needle)] == needle for i in range(len(hay)))
    # A small spelling variation is a lead only. Require most name tokens in order.
    for i in range(len(hay)-len(needle)+1):
        segment = hay[i:i+len(needle)]
        same = sum(a == b for a,b in zip(needle,segment))
        if same >= len(needle)-1 and SequenceMatcher(None,' '.join(needle),' '.join(segment),autojunk=False).ratio() >= .88:
            return True
    return False


def shingles(tokens, n=5):
    return {tuple(tokens[i:i+n]) for i in range(len(tokens)-n+1)
            if len(set(tokens[i:i+n])-STOP) >= 3}


def compare(job, ad, heading, body):
    name = getattr(job,'company_name',None)
    role = getattr(job,'job_title',None) or getattr(job,'employment_type',None)
    if not name or not role or not isinstance(body,str) or len(body)<100:
        return None
    ad_tokens = words(ad[:24000]); target = shingles(ad_tokens)
    role_tokens = set(words(role))-STOP
    if not role_tokens or not target:
        return None
    # Do not use the search snippet or heading alone. Restrict matches to a nearby body window.
    body_tokens = words(body[:30000]); heading_tokens = words((heading or '')[:240])
    for start in range(0, len(body_tokens), 350):
        window = body_tokens[start:start+700]
        if not employer_match(name, heading_tokens + window) or not role_tokens.issubset(set(heading_tokens+window)):
            continue
        found=[]; end=-1
        for i in range(len(window)-4):
            if i >= end and tuple(window[i:i+5]) in target:
                phrase=' '.join(window[i:i+5])
                if phrase not in found:
                    found.append(phrase); end=i+5
            if len(found)>=3:
                # Matched tokens are normalized, not advertised as verbatim quotations.
                return found
    return None


def search_bing_first(query, fallback):
    """One alternate provider attempt; no new paid service or credentials."""
    try:
        from ddgs import DDGS
        urls = [row['href'] for row in DDGS(timeout=4).text(query, max_results=3, backend='bing') if row.get('href')]
        if urls:
            return urls
    except Exception:
        pass
    return fallback(query)


def collect(job, ad, *, sanitize, search, fetch, registered):
    queries=plan_queries(job,sanitize); urls=[]; attempts=[]
    for q in queries:
        try:
            for url in list(search(q))[:3]:
                if acceptable_url(url) and url not in urls:
                    urls.append(url)
        except Exception:
            attempts.append({'outcome':'supplementary_search_unavailable'})
    def read(url):
        try:
            final, stamp, data = fetch(url)
            heading, _, body, meta = data
            redirects=next((x.get('redirect_chain',[]) for x in meta if isinstance(x,dict) and 'redirect_chain' in x),[])
            if not all(acceptable_url(v) for v in [url,*redirects,final]):
                return None
            domain=registered(urlsplit(final).hostname)
            if not domain:
                return None
            if re.search(r'\b(?:enable javascript|access denied|verify you are human)\b',body[:600],re.I):
                return None
            matches=compare(job,ad,heading,body)
            if not matches:
                return None
            return dict(url=final, domain=domain, retrieved_at=stamp, title=(heading or '')[:240], matched_terms=matches)
        except Exception:
            return None
    with ThreadPoolExecutor(max_workers=2) as pool:
        rows=list(pool.map(read,urls[:4]))
    unique={}
    for url,row in zip(urls[:4],rows):
        attempts.append({'host':urlsplit(url).hostname,'outcome':'supplementary_text_match' if row else 'supplementary_no_match_or_unavailable'})
        if row:
            unique.setdefault(row['domain'],row)
    return dict(queries=queries, attempts=attempts, sources=list(unique.values()))
