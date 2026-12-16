"""Decision wording and an explicit tally of affirmative verification checks."""

RECOMMENDATIONS = {
    "Verified vacancy — low observed risk": ("Apply through the verified official channel.", "verified"),
    "High fraud risk": ("Avoid the suspicious application channel.", "fraudulent"),
    "Suspicious": ("Proceed with caution. Verify before applying.", "suspicious"),
    "Unverified": ("Verify before applying.", "unverified"),
    "Insufficient information": ("Insufficient evidence to recommend trusting this job.", "unverified"),
    "Supported by Public Evidence": ("Confirm the application channel through the employer before applying.", "unverified"),
    "Employer Verified - Vacancy Unconfirmed": ("The employer has public support, but verify this specific vacancy through its official channel.", "unverified"),
    "No Obvious Warning Signs - Verification Incomplete": ("No concrete warning signs were found. Verification remains incomplete.", "unverified"),
    "Online Verification Unavailable": ("Online evidence could not be retrieved. Verify through an independently listed employer contact.", "unverified"),
}
CHANNEL_LABELS = {
    "user_supplied_verification_url": "Supplied URL checked. No advertised application link extracted.",
    "email_unverified": "Email listed. Mailbox unverified.",
    "email_domain_associated": "Email domain associated. Mailbox unverified.",
    "published_vacancy_email": "Mailbox published on the official vacancy. Sender unverified.",
}


def verification_summary(report):
    source = report["source"]
    checks = []

    def add(name, confirmed, details):
        checks.append({"name": name, "confirmed": confirmed, "details": details})

    employer = source["employer_domain"]["status"]
    online = source.get("online") or {}
    attributed = bool(online.get("employer_source_id") and online.get("employer_domain") and employer != "conflicting")
    employer_known = (employer == "official" and bool(source["registry_record"])) or attributed
    add("Employer domain", employer_known, f'Independent public source attributes {online["employer_domain"]}.'
        if attributed else source["employer_domain"]["reason"])
    vacancy = source["vacancy_status"]
    add("Vacancy evidence", vacancy in {"Official vacancy matched", "Matching public vacancy"}, vacancy)
    if online and source["claimed_employer"]:
        exists = bool(online.get("employer_exists_source_id"))
        add("Employer existence", exists, "An independent public record names this employer." if exists else
            "An independent public record did not establish the claimed employer.")
    channel = report["application_channel"]
    add("Application channel", channel in {"recognized_employer_domain", "recognized_recruitment_partner",
                                          "published_vacancy_email"},
        CHANNEL_LABELS.get(channel, channel.replace("_", " ").capitalize()))
    if report["extraction"]["job"].get("contact_email"):
        email = source["contact_email"]
        association = bool(online.get("email_association_source_id"))
        add("Advertised email domain", association or email["status"] in {"matching_official_domain", "recognized_recruitment_partner"},
            "A published employer contact uses this email domain. The advertised mailbox remains unverified."
            if association else email["reason"])
    add("Recruiter identity", False, "Who sent the advertisement could not be verified.")
    passed = sum(check["confirmed"] for check in checks)
    recommendation, level = RECOMMENDATIONS[report["decision"]["assessment"]]
    return {"recommendation": recommendation, "level": level, "employer": (
        "Known official domain" if employer_known else "Conflicting domain" if employer == "conflicting" else "Unverified"),
        "confirmed": passed, "applicable": len(checks), "percent": round(100 * passed / len(checks)), "checks": checks}
