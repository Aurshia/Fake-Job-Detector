"""Opt-in, request-scoped secondary fraud review. No global model switch."""
from contextvars import ContextVar
import os

SECONDARY = 'qwen3.5:4b'
REVIEW_MODEL = ContextVar('jobshield_review_model', default=None)
REVIEW_BUDGET = ContextVar('jobshield_review_budget', default=None)


def enabled(name):
    return os.getenv(name, '').strip().lower() in {'1', 'true', 'yes'}


def selected_model(model, schema):
    return (REVIEW_MODEL.get() or model) if schema.__name__ in {'ModelAssessment', 'ModelComparison'} else model


def claim_review():
    remaining = REVIEW_BUDGET.get()
    if remaining is not None:
        if remaining <= 0:
            return False
        REVIEW_BUDGET.set(remaining - 1)
    return True


def needs_review(primary, text):
    # Avoid repeated CPU inference on long documents or already serious evidence.
    if not enabled('JOBSHIELD_ADAPTIVE_REVIEW') or len(text) > 3500:
        return False
    if primary.content_risk == 'High risk' or primary.analysis_status == 'rules_only':
        return False
    if primary.analysis_status != 'complete' or primary.content_risk == 'Insufficient information':
        return True
    if any(i.certainty != 'confirmed_in_text' for i in primary.indicators):
        return True
    return any('model proposals' in w.lower() and ('excluded' in w.lower() or 'reject' in w.lower()) for w in primary.warnings)


def strength(indicator):
    return (indicator.certainty == 'confirmed_in_text', {'high': 3, 'moderate': 2, 'low': 1}.get(indicator.severity, 0))


def merge(primary, second):
    # Both reports must already have passed the existing quote/context validation.
    # Keep all initial warnings/confirmed evidence; never turn a partial analysis into reassurance.
    combined = {i.category: i for i in primary.indicators}
    for i in second.indicators:
        if i.category not in combined or strength(i) > strength(combined[i.category]):
            combined[i.category] = i
    items = list(combined.values())
    confirmed = [i for i in items if i.certainty == 'confirmed_in_text']
    if any(i.severity == 'high' for i in confirmed):
        risk, reason = 'High risk', 'A serious recruitment warning is supported by the submitted text.'
    elif confirmed:
        risk, reason = 'Moderate risk', 'One or more recruitment warnings are supported by the submitted text.'
    elif items or primary.content_risk == 'Insufficient information' or second.content_risk == 'Insufficient information':
        risk, reason = 'Insufficient information', 'Contextual review leaves material uncertainty about content risk.'
    else:
        risk, reason = primary.content_risk, primary.reasoning
    return primary.model_copy(update=dict(indicators=items, content_risk=risk, reasoning=reason,
        warnings=list(dict.fromkeys([*primary.warnings, *second.warnings, 'Adaptive review: qwen3.5:4b; existing evidence validators applied.'])),
        model=primary.model + ' + ' + SECONDARY,
        analysis_status='complete' if primary.analysis_status == second.analysis_status == 'complete' else 'partial',
        model_attempts=primary.model_attempts + second.model_attempts,
        model_seconds=round(primary.model_seconds + second.model_seconds, 3),
        seconds=round(primary.seconds + second.seconds, 3)))


def secondary_ready():
    import httpx
    try:
        response = httpx.get('http://127.0.0.1:11434/api/tags', trust_env=False, timeout=2)
        response.raise_for_status()
        return any(row.get('name') == SECONDARY for row in response.json().get('models', []))
    except (httpx.HTTPError, ValueError, TypeError, AttributeError):
        return False


def review_content(assess, text, *, capture=None, ready=secondary_ready):
    primary = assess(text, capture=capture)
    if not needs_review(primary, text):
        return primary
    if REVIEW_BUDGET.get() == 0:
        return primary
    if not ready():
        return primary.model_copy(update={'warnings': [*primary.warnings, 'Adaptive review skipped: local qwen3.5:4b is unavailable.']})
    if not claim_review():
        return primary
    token = REVIEW_MODEL.set(SECONDARY)
    try:
        second = assess(text, capture=capture)
    finally:
        REVIEW_MODEL.reset(token)
    return merge(primary, second)



def review_comparisons(contextual, comparisons, text, capture, *, ready=secondary_ready):
    """Retry only unresolved comparison fields; preserve accepted match/conflict evidence."""
    primary, status, rejected = contextual(comparisons, text, capture)
    unresolved = [i for i in primary if i.relation == 'different_or_partial' and i.field != 'company_name']
    if (not enabled('JOBSHIELD_ADAPTIVE_REVIEW') or REVIEW_BUDGET.get() == 0
            or status == 'not_needed' or not unresolved or len(text) > 3500
            or not (rejected or status == 'unavailable' or any(i.field in {'job_title', 'location', 'application_instructions', 'qualifications'} for i in unresolved))):
        return primary, status, rejected, None
    if not ready():
        return primary, status, rejected, 'Adaptive source review skipped: local qwen3.5:4b is unavailable.'
    if not claim_review():
        return primary, status, rejected, None
    token = REVIEW_MODEL.set(SECONDARY)
    try:
        secondary, second_status, second_rejected = contextual(unresolved, text, capture)
    finally:
        REVIEW_MODEL.reset(token)
    # Never replace any already accepted comparison. Keep all unmodified fields.
    resolved = {i.field:i for i in secondary if i.relation in {'match','conflict'}}
    combined = [resolved.get(i.field,i) if i.relation == 'different_or_partial' else i for i in primary]
    final_status = 'complete' if second_status == 'complete' else status
    return combined, final_status, rejected + second_rejected, f'Adaptive source review: {SECONDARY}; status {second_status}; {len(resolved)} additional accepted comparisons.'
