import os
import re
from contextvars import ContextVar

from backend.extraction import EMAIL, PHONE, URL, public_link

MODEL_EVENTS = ContextVar("jobshield_model_events", default=None)
SECRET = re.compile(
    r"\b(?:api[ _-]?key|secret|token|password|passwd|otp|authorization|bearer|cnic|iban|"
    r"identity[ _-]?number|account[ _-]?number)\b(?:\s*[:=]\s*|\s+)[^\r\n,;]+"
    r"|(?:پاس ورڈ|شناختی کارڈ|او ٹی پی|بینک اکاؤنٹ)\s*[:：]?\s*[^\r\n،؛]+",
    re.I,
)
DIGITS = re.compile(r"(?<!\w)(?:\d[\s-]*){5,}(?!\w)")
LONG_TOKEN = re.compile(r"\b[A-Za-z0-9_\-=]{24,}\b")
PERSON = re.compile(r"(?im)^(?:recruiter(?: name)?|contact person|name|address|phone|email|"
                    r"نام|پتہ|فون|ای میل)\s*[:：].*$")


def redact(value):
    secret = os.getenv("JOBSHIELD_API_KEY")
    if secret:
        value = value.replace(secret, "[redacted key]")
    value = SECRET.sub("[redacted credential]", value)
    value = PERSON.sub("[redacted contact]", value)
    value = EMAIL.sub("[redacted email]", value)
    value = PHONE.sub("[redacted phone]", value)
    value = URL.sub(lambda match: public_link(match.group()) if "://" in match.group()
                    else public_link(f"https://{match.group()}").removeprefix("https://"), value)
    value = DIGITS.sub("[redacted number]", value)
    return LONG_TOKEN.sub("[redacted token]", value)


def model_event(schema, attempt, status, *, seconds, reason=None, output_tokens=None):
    events = MODEL_EVENTS.get()
    if events is not None:
        events.append({"schema": schema.__name__, "attempt": attempt, "status": status,
                       "seconds": round(seconds, 3), "reason": reason, "output_tokens": output_tokens})

