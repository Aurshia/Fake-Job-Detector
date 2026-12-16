"""Conservative title and public-search recovery; never establishes authenticity."""
import re

# An internship/apprenticeship can be both an employment type and part of a title.
# Do not allow overlaps with unrelated employment types, schedules or employer fields.
_ROLE_NOUN = re.compile(r'\b(?:internships?|apprenticeships?)\b', re.I)
_BAD_HEADING = re.compile(r'\b(?:apply|applications?|deadline|eligibility|benefits|requirements|responsibilities|program details|how to|about|available|click|contact|looking|seeking|offer|offers|for|with|at|our|your|this|the|is|are|was|were|has|have|will|must|should|not|no|now|schedule)\b', re.I)
_TITLE = re.compile(r'(?im)^[ \t]*(?P<title>(?:[\w][\w&/.-]*[ \t]+){1,5}(?:internships?|apprenticeships?))[ \t]*[!:]?[ \t]*$')
_TYPE = re.compile(r'^(?:internships?|apprenticeships?|part[- ]time|full[- ]time|contract|temporary|permanent|freelance|seasonal|volunteer|trainee)$', re.I)


def type_title_overlap(value, employment_type):
    """Permit an actual role noun to overlap its own category, not arbitrary fields."""
    if not isinstance(value, str) or not isinstance(employment_type, str):
        return False
    v = value.strip()
    t = employment_type.strip()
    return bool(t and _ROLE_NOUN.fullmatch(t) and _ROLE_NOUN.search(v)
                and v.casefold() != t.casefold() and not _BAD_HEADING.search(v)
                and re.fullmatch(r'[\w][\w&/., -]{2,95}', v))


def unique_role_heading(text):
    """Return exact source offsets only for one short, unambiguous role heading."""
    candidates = {}
    for m in _TITLE.finditer(text[:7000]):
        title = m['title']
        if not _BAD_HEADING.search(title) and len(title) <= 95:
            candidates.setdefault(' '.join(title.casefold().split()), m.span('title'))
    return next(iter(candidates.values())) if len(candidates) == 1 else None


def plan_queries(job, company, sanitize, max_queries=2):
    """No URL needed. Never search raw OCR, contacts, reference IDs or private URLs."""
    raw_role = getattr(job, 'job_title', None)
    role = sanitize(raw_role)
    if raw_role and not role:
        # Retain the existing privacy rejection for a malformed or sensitive title.
        return []
    employer = sanitize(getattr(job, 'company_name', None))
    if not employer and company:
        employer = sanitize(getattr(company, 'name', None))
    if not employer:
        return []
    category = getattr(job, 'employment_type', None)
    if not role and isinstance(category, str) and _TYPE.fullmatch(category.strip()):
        role = sanitize(category.strip())
    hosts = getattr(company, 'careers_domains', []) if company else []
    safe_hosts = [h for h in hosts if isinstance(h, str) and re.fullmatch(r'[a-zA-Z0-9.-]+', h)]
    # An employer-only search is exploratory: matching still requires the original
    # vacancy evidence. We do not set job_title to a guessed role or promote a lead.
    focus = role or 'recruitment vacancies'
    queries = []
    if safe_hosts:
        queries.append(f'site:{safe_hosts[0]} {focus} {employer}')
    queries.append(f'{employer} {focus} careers jobs')
    if not safe_hosts and role:
        queries.append(f'{employer} {role}')
    return list(dict.fromkeys(queries))[:max_queries]
