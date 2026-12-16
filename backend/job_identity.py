"""Normalization for comparing public vacancy fields without changing their evidence excerpts."""

import re

from backend.source_registry import words

ROLE_ALIASES = {
    "mtos": "management trainee officer", "mto": "management trainee officer",
    "swe": "software engineer", "sde": "software development engineer",
    "sre": "site reliability engineer", "sr": "senior", "jr": "junior", "mgr": "manager",
    "eng": "engineer", "dev": "developer", "officers": "officer", "trainees": "trainee",
    "engineers": "engineer", "managers": "manager", "assistants": "assistant",
}
GEO_ALIASES = {
    "kpk": "khyber pakhtunkhwa", "kp": "khyber pakhtunkhwa", "pakhtunkhwa": "khyber pakhtunkhwa",
    "pk": "pakistan", "islamabad capital territory": "islamabad", "ict": "islamabad",
    "us": "united states", "usa": "united states", "united states of america": "united states",
    "uk": "united kingdom", "gb": "united kingdom", "uae": "united arab emirates", "ae": "united arab emirates",
    "wa": "washington", "ca": "california", "ny": "new york", "tx": "texas", "ma": "massachusetts",
    "va": "virginia", "fl": "florida", "il": "illinois", "nj": "new jersey", "ga": "georgia",
    "md": "maryland", "co": "colorado", "az": "arizona", "or": "oregon", "pa": "pennsylvania",
    "mn": "minnesota", "ut": "utah", "oh": "ohio", "mi": "michigan", "nc": "north carolina",
}
COMPANY_SUFFIX = {"limited", "ltd", "inc", "incorporated", "llc", "llp", "plc", "corp", "corporation", "pvt"}
POSITION_COUNT = re.compile(r"\b\d+\s+(?:open\s+)?(?:positions?|vacanc(?:y|ies)|openings?)\b", re.I)
COUNTRIES = {"pakistan", "united states", "united kingdom", "united arab emirates", "canada",
             "australia", "sri lanka", "india", "germany", "france", "singapore"}


def company_names(value):
    return {
        normalized
        for fragment in re.split(r"\s+[-–—|]\s+", value or "")
        if (normalized := " ".join(token for token in words(fragment).split()
                                    if token not in COMPANY_SUFFIX).removeprefix("the "))
    }


def same_company(left, right):
    return bool(company_names(left) & company_names(right))


def role_words(value):
    value = re.sub(r"\(([^()]+)\)", lambda match: "" if words(match[1]) in ROLE_ALIASES else match[0], value or "")
    expanded = (token for word in words(value).split() for token in ROLE_ALIASES.get(word, word).split())
    return tuple(dict.fromkeys(expanded))


def equivalent_role(left, right):
    """Accept a descriptive suffix or prefix around the same core role."""
    a, b = set(role_words(left)), set(role_words(right))
    if not a or not b:
        return False
    seniority = {"senior", "junior", "lead", "principal", "intern", "director", "manager"}
    if (a & seniority) != (b & seniority):
        return False
    overlap = a & b
    return len(overlap) >= 2 and (a <= b or b <= a)


def place_names(value):
    value = POSITION_COUNT.sub("", value or "")
    return {GEO_ALIASES.get(part, part) for fragment in re.split(r"\s*(?:[,;/|&]|\band\b)\s*", value, flags=re.I)
            if (part := words(fragment).removeprefix("location "))}


def location_relation(left, right):
    a, b = place_names(left), place_names(right)
    countries_a, countries_b = a & COUNTRIES, b & COUNTRIES
    if countries_a and countries_b and countries_a != countries_b:
        return "different_or_partial"
    local_a, local_b = a - COUNTRIES, b - COUNTRIES
    comparable_a, comparable_b = (local_a, local_b) if local_a and local_b else (a, b)
    if comparable_a and comparable_a == comparable_b:
        return "match" if words(left) == words(right) else "equivalent"
    return "partial" if comparable_a & comparable_b else "different_or_partial"
