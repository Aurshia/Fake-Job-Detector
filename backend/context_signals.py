"""Conservative English recruitment-risk checks. No company-specific rules.

All matches must occur in an allowed, original text clause. A risk indicator
is not a conclusion about the identity or criminal intent of the sender.
"""
import re


def rx(pattern):
    return re.compile(pattern, re.I)

# Local rather than whole-document context: avoid connecting unrelated statements.
NEG = rx(r"\b(?:never|do not|don't|must not|should not|will not|won't|not required|optional|no need|no charge|no fees?|free of charge|without paying|we cover|company pays|beware|avoid|scammers?|fraudsters?|report suspicious)\b")
WEAK = rx(r"\b(?:may|might|could|if applicable|potentially|not yet confirmed)\b")
PAYMENT = rx(r"\b(?:fee|charge|deposit|payment|levy|contribution)\b")
RECRUIT = rx(r"\b(?:shortlist(?:ing|ed)?|interview(?:s|ing)?|application|applicant|candidate|recruitment|onboarding|selection|offer|placement|hiring|start work)\b")
CONDITION = rx(r"\b(?:depends? on|conditional on|contingent (?:on|upon)|subject to|prerequisite|only (?:after|once|if|when)|requires?|must|before|to (?:qualify|proceed|secure))\b")
SETTLEMENT = rx(r"\b(?:clearance|clear(?:ed|ing)?|settle(?:ment|d)?|pay(?:ment|ing|s|able)?|remit(?:tance)?|transfer|deposit|cover(?:ed|ing)?|submit(?:ted)?)\b")
FEE_CONTEXT = rx(r"\b(?:intake|registration|application|processing|recruitment|screening|placement|onboarding|administrative|verification|reservation|security|refundable|upfront|advance|candidate|enrol(?:l)?ment)\b")
CHECK = rx(r"\b(?:check|cheque)\b")
CHECK_RECEIVE = rx(r"\b(?:deposit|cash|receive|send you|issue you|bank)\b")
CHECK_RETURN = rx(r"\b(?:send|return|wire|transfer|refund|remit)\b.{0,65}\b(?:excess|remainder|difference|surplus|leftover|remaining (?:funds|money|balance))\b|\b(?:excess|remainder|difference|surplus|leftover)\b.{0,35}\b(?:send|return|wire|transfer|refund|remit)\b")
PARCEL = rx(r"\b(?:packages?|parcels?|shipments?|goods)\b")
HOME = rx(r"\b(?:your (?:own |personal )?(?:home|residential|private) address|your home|at home|to your residence|personal address)\b")
RECEIVE = rx(r"\b(?:receive|accept|collect|take delivery of)\b")
FORWARD = rx(r"\b(?:forward|reship|re-ship|repackage|send onward|send them on|ship them)\b")
IDENTITY = rx(r"\b(?:passport|national identity card|identity document|social security number|SSN|CNIC|national ID|government ID)\b")
REQUEST = rx(r"\b(?:send|submit|upload|provide|share|hand over|give|require[sd]?|must|need your)\b")
EARLY = rx(r"\b(?:before (?:the |your |an? )?(?:interview|offer|selection|shortlisting|contract)|to (?:be shortlisted|secure (?:the |your )?interview)|prior to (?:an? |the )?(?:interview|offer|contract)|as a condition of (?:the )?interview)\b")
REMOTE = rx(r"\b(?:remote access|remote control|remote desktop|screen sharing|screen-sharing)\b")
DEVICE = rx(r"\b(?:your (?:own |personal )?(?:computer|laptop|device|phone|desktop)|personal device)\b")
CONTROL = rx(r"\b(?:grant|allow|give|enable|install|share|provide)\b")
SENSITIVE = rx(r"\b(?:banking|bank account|online banking|payment account|password|verification code|personal files)\b")


def context_categories(clause):
    if NEG.search(clause) or WEAK.search(clause):
        return set()
    hits = set()
    if all(p.search(clause) for p in (PAYMENT, RECRUIT, CONDITION, SETTLEMENT, FEE_CONTEXT)):
        hits.add('advance_fee')
    if all(p.search(clause) for p in (CHECK, CHECK_RECEIVE, CHECK_RETURN)):
        hits.add('check_repayment')
    if all(p.search(clause) for p in (PARCEL, HOME, RECEIVE, FORWARD)):
        hits.add('parcel_forwarding')
    if all(p.search(clause) for p in (IDENTITY, REQUEST, EARLY)):
        hits.add('early_identity_request')
    if all(p.search(clause) for p in (REMOTE, DEVICE, CONTROL, SENSITIVE)):
        hits.add('device_access')
    return hits
