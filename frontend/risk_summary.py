"""Presentation-only, ordinal evidence severity. Not a probability or calibrated score."""
from dataclasses import dataclass

@dataclass(frozen=True)
class Summary:
    score: int | None
    headline: str
    color: str
    evidence: str
    note: str


def summarize(report):
    decision = report.get('decision', {})
    content = report.get('content', {})
    source = report.get('source', {})
    assessment = decision.get('assessment', '')
    risk = content.get('content_risk', '')
    channel = report.get('application_channel')
    if source.get('vacancy_status') == 'Official vacancy matched':
        evidence = 'Official vacancy matched'
    elif source.get('vacancy_status') == 'Matching public listing found':
        evidence = 'Matching public listing found; publisher identity not established'
    elif source.get('vacancy_status') == 'Conflicting vacancy information':
        evidence = 'Vacancy information conflicts with the advertisement'
    else:
        matches = source.get('supplementary_evidence', {}).get('sources', [])
        evidence = (f'{len(matches)} public domain(s) repeat matching details; not authenticated' if matches
                    else 'No conclusive vacancy match obtained')
    if assessment == 'High fraud risk' or risk == 'High risk':
        return Summary(100, 'High fraud risk', '#B42318', evidence, 'Serious warning found. Do not send money or sensitive details.')
    if assessment == 'Suspicious' or risk == 'Moderate risk' or channel == 'conflicting':
        return Summary(50, 'Suspicious job', '#A15C08', evidence, 'A warning or contradiction needs independent checking.')
    if (report.get('partial') or content.get('analysis_status') != 'complete' or risk != 'Low observed risk'
        or assessment == 'Insufficient information' or any(i.get('certainty') != 'confirmed_in_text' for i in content.get('indicators', []))):
        return Summary(None, 'More evidence needed', '#64748B', evidence, 'There is not enough reliable information to assign a risk level.')
    if assessment.startswith('Verified vacancy'):
        return Summary(0, 'Official vacancy matched', '#16734A', evidence, 'No concrete warning found. Recruiter identity is not guaranteed.')
    if assessment == 'Supported by public evidence':
        return Summary(0, 'Public evidence supports the listing', '#64748B', evidence, 'No concrete warning found; verify the application channel independently.')
    return Summary(0, 'No concrete fraud warning found', '#64748B', evidence, 'Low observed risk is not proof the job or recruiter is genuine.')
