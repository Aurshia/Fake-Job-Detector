import re
from datetime import UTC, datetime

from bs4 import BeautifulSoup

TOKEN = re.compile(r"[^\W_]+", re.UNICODE)
STOP = {"and", "the", "for", "with", "from", "this", "that", "are", "all", "you", "your",
        "job", "jobs", "apply", "position", "work", "company", "required", "ہے", "اور", "میں", "کے", "کی"}


def terms(text):
    return {word for word in TOKEN.findall((text or "").casefold()) if len(word) > 1 and word not in STOP}


def evidence_text(job, advert, sources, metadata):
    signals = terms(job.title) | terms(job.reference) | terms(job.company)
    context = terms(job.description or advert[:1800]) - signals
    results = {}
    for source in sources:
        if not source.success:
            continue
        body = source.excerpt
        postings = [entry for entry in metadata.get(source.id, []) if isinstance(entry, dict)
                    and (entry.get("@type") == "JobPosting" or
                         isinstance(entry.get("@type"), list) and "JobPosting" in entry["@type"])]
        sections = []
        for claim in postings:
            description = claim.get("description")
            if isinstance(description, str):
                description = BeautifulSoup(description[:4500], "html.parser").get_text(" ", strip=True)
                sections.append(f"{claim.get('title') or ''}\n{description}"[:1800])
        lines = [part.strip() for part in body.splitlines() if part.strip()]
        for index in range(len(lines)):
            sections.append(" ".join(lines[max(0, index-1):index+2])[:1500])
            if index >= 220:
                break
        if not sections:
            continue

        def score(section):
            words = terms(section)
            return 4 * len(words & signals) + len(words & context)

        selected = sorted(dict.fromkeys(sections), key=score, reverse=True)
        results[source.id] = "\n".join(selected[:2])[:1800]
    return results


def rank_for_reasoning(job, advert, sources, sections, indicators):
    needles = [terms(field) for field in (job.company, job.title, job.reference, job.location)]
    indicator_words = set().union(*(terms(item.evidence) for item in indicators))
    context = terms(job.description or advert[:1800])
    scores = {}
    for source in sources:
        if not source.success or source.id not in sections:
            continue
        words = terms(sections[source.id]) | terms(source.title)
        hits = [bool(needle and needle <= words) for needle in needles]
        overlap = len(context & words)
        similarity = max(source.relevance or 0, source.title_similarity or 0)
        if not (source.direction != "inconclusive" or any(hits) or overlap >= 2 or similarity >= .65):
            continue
        published = source.publication_date
        freshness = 0
        if published:
            try:
                age = (datetime.now(UTC).date() - datetime.fromisoformat(published).date()).days
                freshness = int(0 <= age <= 180)
            except ValueError:
                pass
        score = (10 * (source.direction != "inconclusive") + {"high": 5, "medium": 2, "low": 0}[source.trust]
                 + sum(weight * hit for weight, hit in zip((3, 4, 6, 1), hits))
                 + min(4, overlap) + 4 * max(0, similarity) + bool(words & indicator_words) + freshness)
        scores[source.id] = round(score, 3)
    return scores

