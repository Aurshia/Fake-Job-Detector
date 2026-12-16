"""Public job-board corroboration, never official employer authentication."""
import re
from urllib.parse import urlsplit
from backend.greenhouse_fallback import comparable


def is_linkedin_job(url):
    try:
        u = urlsplit(url)
        return (u.scheme == 'https' and bool(u.hostname) and
                bool(re.fullmatch(r'(?:www\.|[a-z]{2}\.)?linkedin\.com', u.hostname)) and
                u.username is None and u.password is None and u.port in (None, 443) and
                bool(re.fullmatch(r'/jobs/view/(?:[A-Za-z0-9-]+-)?[0-9]+/?', u.path)))
    except (TypeError, ValueError):
        return False


def parse_linkedin(url, title, excerpt):
    if not is_linkedin_job(url) or not title or not excerpt:
        return None
    # Scoped to an individual job and a visible heading, not a search result.
    if re.search(r'\b(?:access denied|verify you are human|this job is no longer available|no longer accepting applications)\b', excerpt[:1600], re.I):
        return None
    lines = [line.strip() for line in excerpt.splitlines() if line.strip()]
    if len(comparable(excerpt)) < 55:
        return None
    title = re.sub(r'\s*\|\s*LinkedIn(?: Jobs)?\s*$', '', title, flags=re.I)
    # LinkedIn's document title often uses "employer hiring role in location".
    candidates = []
    if m := re.fullmatch(r'(.+?)\s+hiring\s+(.+?)\s+in\s+(.+)', title, re.I):
        employer, role, loc = m.groups()
        candidates.append((role, employer, loc))
    if m := re.fullmatch(r'(.+?)\s+at\s+(.+?)(?:\s+[—–]\s+(.+))?', title, re.I):
        role, employer, loc = m.groups()
        candidates.append((role, employer, loc))
    visible = {comparable(line) for line in lines[:80]}
    candidates = [(r,e,l) for r,e,l in candidates if comparable(r) in visible and comparable(e) in visible and len(r) <= 240 and len(e) <= 240]
    if len(candidates) != 1:
        return None
    role, employer, location = candidates[0]
    result = {'job_title': role, 'company_name': employer}
    if location and comparable(location) in visible:
        result['location'] = location
    return result


def board_match(job, page, company, ad):
    """Match a known employer + role + distinctive shared text. No sender proof.

    Evidence is the fetched page, not the search result snippet. Two nonoverlapping
    eight-token passages prevent a short generic title or boilerplate from qualifying.
    """
    if not page or not is_linkedin_job(page.final_url) or page.expired or page.issue:
        return False
    if not all(is_linkedin_job(v) for v in page.redirects):
        return False
    if not job.company_name or not job.job_title or not page.company_name or not page.job_title or not page.description:
        return False
    aliases = ({comparable(v) for v in [company.name, *company.aliases]} if company else {comparable(job.company_name)})
    if comparable(job.company_name) not in aliases or comparable(page.company_name) not in aliases:
        return False
    if job.job_id and page.job_id and comparable(job.job_id) != comparable(page.job_id):
        # LinkedIn may use its platform ID; conservatively abstain on disagreement.
        return False
    title = comparable(job.job_title)
    source = comparable(page.description)
    role = comparable(page.job_title)
    # A paraphrased job-board headline is allowed if the claimed role is visible
    # in the retrieved description, or titles have the same substantive terms.
    def contains(seq, part):
        return bool(part) and any(seq[i:i+len(part)] == part for i in range(len(seq)-len(part)+1))
    common = set(title) & set(role)
    stop = {'the','and','of','a','in','for','at','to','job','jobs','role','position','hiring','needed'}
    if not contains(source, title) and len(common - stop) < 2 and title != role:
        return False
    words = comparable(ad)[:5000]
    source_grams = {source[i:i+8] for i in range(max(0,len(source)-7))}
    first = None
    for i in range(max(0,len(words)-7)):
        gram = words[i:i+8]
        if gram not in source_grams or len(set(gram)-stop) < 5:
            continue
        # Ignore contact strings and low-information duplicated words.
        if first is None:
            first = i
        elif i >= first+8:
            return True
    return False
