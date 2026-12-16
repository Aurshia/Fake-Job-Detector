"""Public announcement corroboration. No employer or account authentication."""
import re
from urllib.parse import urlsplit
from backend.greenhouse_fallback import comparable


def linkedin_post(url):
    try:
        u = urlsplit(url)
        return bool(u.scheme == 'https' and u.hostname and
                    re.fullmatch(r'(?:www\.|[a-z]{2}\.)?linkedin\.com', u.hostname) and
                    u.username is None and u.password is None and u.port in (None, 443) and
                    re.fullmatch(r'/(?:posts/[A-Za-z0-9_-]+|feed/update/urn:li:activity:[0-9]+)/?', u.path))
    except (TypeError, ValueError):
        return False


def linkedin_short(url):
    try:
        u = urlsplit(url)
        return bool(u.scheme == 'https' and u.hostname == 'lnkd.in' and u.username is None
                    and u.password is None and u.port in (None, 443) and
                    re.fullmatch(r'/(?:p/)?[A-Za-z0-9_-]+/?', u.path))
    except (TypeError, ValueError):
        return False


def contains(seq, phrase):
    return bool(phrase) and any(seq[i:i+len(phrase)] == phrase for i in range(len(seq)-len(phrase)+1))


def readable_post(url, heading, body):
    if not linkedin_post(url) or not body or len(comparable(body)) < 35:
        return False
    return not re.search(r'\b(?:access denied|verify (?:that )?you are (?:a )?human|sign in to (?:continue|view)|this post is no longer available|this job is no longer available|no longer accepting applications|enable javascript)\b', heading+'\n'+body[:1800], re.I)


def post_match(job, page, company, ad):
    """Require a specific readable post, employer, role, and distinct shared passages."""
    if not page or page.expired or page.issue or not page.description:
        return False
    if not readable_post(page.final_url, '', page.description):
        return False
    if not all(linkedin_post(v) or linkedin_short(v) for v in [page.source_url, *page.redirects]):
        return False
    if not job.company_name or not job.job_title:
        return False
    aliases = ({comparable(v) for v in [company.name, *company.aliases]} if company else {comparable(job.company_name)})
    body = comparable(page.description)[:5000]
    if comparable(job.company_name) not in aliases or not any(contains(body, a) for a in aliases):
        return False
    if not contains(body, comparable(job.job_title)):
        return False
    if job.job_id and page.job_id and comparable(job.job_id) != comparable(page.job_id):
        return False
    # Two distinct, nonoverlapping passages. No search snippets or title-only matches.
    stop = {'a','an','the','and','or','to','of','for','in','on','at','with','is','are','be','apply','job','jobs','hiring'}
    grams = {body[i:i+8] for i in range(len(body)-7)}
    words = comparable(ad)[:5000]
    first = None
    for i in range(len(words)-7):
        gram = words[i:i+8]
        if gram not in grams or len(set(gram)-stop) < 5:
            continue
        if first is None:
            first = (i, gram)
        elif i >= first[0]+8 and gram != first[1]:
            return True
    return False


def media_request(kind, corrected, preview, mode, url=None):
    """Build mutually explicit offline/search/specific-source requests."""
    if mode not in {'local', 'search', 'source'}:
        raise ValueError('Unknown investigation mode')
    if mode == 'source' and not url:
        raise ValueError('Select a source first')
    return {'text': corrected, 'job_url': url if mode == 'source' else None,
            'discover_sources': mode == 'search',
            'input_review': {'kind': kind, 'original_text': preview['text'], 'seconds': preview['seconds'],
                             'source_confirmed': mode == 'source', 'public_search_confirmed': mode == 'search',
                             'segments': preview.get('segments', [])}}
