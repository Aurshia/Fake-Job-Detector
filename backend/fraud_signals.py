"""Grounded, bounded English risk signals; no company-specific exceptions."""
import re

def rx(pattern):
    return re.compile(pattern, re.I)

# Require a personal financial account, a collection instruction and an onward
# transfer on behalf of someone else. Normal corporate treasury and payroll
# duties alone are not a match.
PERSONAL_ACCOUNT = rx(r"\b(?:(?:your|their|one's) (?:own )?(?:personal |private )?(?:bank accounts?|wallets?)|(?:personal|private) (?:bank )?accounts?|(?:your|their) (?:own |personal )(?:accounts?|wallets?))\b")
MONEY_MOVEMENT = rx(r"\b(?:receive|collect|accept|process)\b.{0,75}\b(?:payments?|funds|money|transfers?)\b")
FORWARD = rx(r"\b(?:forward|remit|transfer|send|pass|relay)\b.{0,65}\b(?:funds|money|payments?|balance|remainder|proceeds|them|it)\b")
THIRD_PARTY = rx(r"\b(?:clients?|customers?|company|employer|recruiter|business|third part(?:y|ies))\b")
DEPOSIT = rx(r"\b(?:deposit|top[ -]?up|recharge|fund|prepay|load|add)\b.{0,65}\b(?:money|funds|balance|wallet|account|PKR|USD|\d+)\b")
CONDITION = rx(r"\b(?:must|required|requires?|mandatory|only after|before you can|to unlock|to activate|in order to)\b")
WORK_ACCESS = rx(r"\b(?:unlock|activate|access|start|begin|continue|withdraw)\b.{0,35}\b(?:tasks?|work|assignments?|earnings?|commission|salary)\b")
# Explicit worker-funded balance as a prerequisite for paid work, including
# the reverse order (condition before funding). Do not infer a fee merely from
# a balance mentioned in normal job duties.
WORK_PREREQUISITE = rx(r"\b(?:before|prior to|as a condition of|in order to|to qualify for)\b.{0,65}\b(?:paid (?:tasks?|work|assignments?|shifts?)|(?:first|next) (?:paid )?(?:tasks?|assignments?|shifts?)|starting (?:the )?(?:job|work)|beginning (?:the )?(?:job|work))\b")
WORKER_OBLIGATION = rx(r"\b(?:(?:each |every |all |new |the )?(?:workers?|applicants?|candidates?|employees?|staff|you)\b.{0,40}\b(?:must|shall|need to|are required to|is required to|have to)|(?:requires?|requirement for)\b.{0,35}\b(?:workers?|applicants?|candidates?|employees?|staff|you))\b")
EMPLOYER_PAYS = rx(r"\b(?:company|employer|business|we)\s+(?:will\s+)?(?:funds?|pays?|provides?|covers?|reimburses?)\b|\b(?:employer|company)[ -]funded\b|\b(?:at no cost|fully reimbursed|reimbursement|no personal funds)\b")
NEGATED = rx(r"\b(?:never|do not|don't|must not|should not|not required|optional|no need|without paying|we cover|company pays|avoid|beware|report|scammers?|fraudsters?)\b")
# Require explicit applicant-funded money and explicit access gated by payment.
# This also works when a transcript has dropped a modifier such as "paid".
RECRUITMENT_CONTEXT = rx(r"\b(?:workers?|applicants?|candidates?|employees?|staff|recruitment|assignments?|tasks?|shifts?|job|employment|interview)\b")
ACCESS_GATE = rx(r"\b(?:access|entry|eligibility|participation|activation)\b.{0,35}\b(?:withheld|blocked|locked|restricted|denied|unavailable|not granted|not available|only granted|only available|conditional|contingent)\b.{0,45}\b(?:until|unless|pending|upon|after|on|if)\b.{0,65}\b(?:payment|deposit|fee|charge|funds?|balance)\b.{0,40}\b(?:clear(?:s|ed|ance)?|settle(?:s|d|ment)?|received|paid|confirmed|credited|completed|verified)\b")
WEAK = rx(r"\b(?:may|might|could|if applicable|potentially)\b")


def supplemental_categories(clause):
    clause = ' '.join(clause.split())
    if NEGATED.search(clause) or WEAK.search(clause):
        return set()
    hits = set()
    if all(p.search(clause) for p in (PERSONAL_ACCOUNT, MONEY_MOVEMENT, FORWARD, THIRD_PARTY)):
        hits.add('money_transfer')
    if not EMPLOYER_PAYS.search(clause) and DEPOSIT.search(clause):
        if ((CONDITION.search(clause) and WORK_ACCESS.search(clause)) or
                (WORK_PREREQUISITE.search(clause) and WORKER_OBLIGATION.search(clause)) or
                (WORKER_OBLIGATION.search(clause) and RECRUITMENT_CONTEXT.search(clause) and ACCESS_GATE.search(clause))):
            hits.add('advance_fee')
    return hits
