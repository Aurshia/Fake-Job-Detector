import json
from html import escape

from frontend.design import ASSETS, case_number, image, safe_url, stamp, timestamp


LABELS = {
    "en": ["JobShield verification report", "Verification mode", "Classification", "Company legitimacy",
           "Vacancy authenticity", "Recruiter authenticity", "Fraud risk score", "Evidence quality", "Missing evidence",
           "Manual verification", "Retrieved evidence", "Local AI analysis", "Warning", "Original advertisement",
           "Fraud indicators"],
    "ur": ["جاب شیلڈ تصدیقی رپورٹ", "تصدیق کا طریقہ", "نتیجہ", "ادارے کی حیثیت",
           "آسامی کی حیثیت", "بھرتی کرنے والے کی حیثیت", "دھوکے کے خطرے کا اسکور", "شواہد کا معیار",
           "غیر دستیاب شواہد", "دستی تصدیق", "حاصل شدہ شواہد", "مقامی مصنوعی ذہانت کا تجزیہ",
           "تنبیہ", "اصل اشتہار", "دھوکے کی نشانیاں"],
}
URDU = {
    "online": "آن لائن تصدیق", "offline": "آف لائن تجزیہ", "VERIFIED": "تصدیق شدہ",
    "LIKELY LEGITIMATE": "بظاہر جائز", "UNVERIFIED": "غیر تصدیق شدہ", "SUSPICIOUS": "مشکوک",
    "LIKELY FRAUDULENT": "ممکنہ دھوکا", "OFFICIAL LISTING FOUND": "سرکاری اشتہار دستیاب",
    "DOMAIN MATCH": "ویب ڈومین مطابقت رکھتا ہے", "OFFICIAL CONTACT MATCH": "سرکاری رابطہ مطابقت رکھتا ہے",
    "EXPIRED OFFICIAL LISTING": "سرکاری اشتہار کی مدت ختم ہو چکی ہے",
    "OFFICIAL NOTICE MATCH": "سرکاری اعلان میں مماثلت ملی",
    "OFFICIAL SOURCE": "سرکاری یا تصدیق شدہ ذریعہ",
    "NOT PROVIDED": "فراہم نہیں کیا گیا",
    "THIRD PARTY — UNVERIFIED": "غیر تصدیق شدہ تیسرے فریق کا ذریعہ",
    "POTENTIAL IMPERSONATION": "ادارے کی ممکنہ نقالی",
    "low": "کم", "medium": "درمیانہ", "high": "زیادہ",
}

URDU_RULES = {
    "payment": "بھرتی کی فیس", "personal_payment": "ذاتی اکاؤنٹ میں ادائیگی",
    "credentials": "خفیہ معلومات کا مطالبہ", "guaranteed": "نوکری کی ضمانت",
    "pressure": "جلد فیصلہ کرنے کا دباؤ", "interview": "انٹرویو کے بغیر بھرتی",
    "free_email": "ذاتی ای میل", "domain": "ای میل ڈومین میں فرق", "lookalike": "مشابہ ویب ڈومین",
    "unsafe_link": "مشکوک درخواست لنک", "official_conflict": "سرکاری آسامی کی تفصیل میں اختلاف",
}


def printable(report):
    language = report["language"]
    labels = LABELS[language]
    localize = URDU if language == "ur" else {}
    header = "".join(f'<div class="js-assessment"><dt>{labels[index]}</dt>'
                     f'<dd>{escape(str(localize.get(report[key], report[key])))}</dd></div>'
                     for index, key in enumerate((
                         "mode", "classification", "company_legitimacy", "vacancy_authenticity",
                         "recruiter_authenticity", "fraud_risk_score", "evidence_quality",
                     ), 1))
    blocks = []
    if report.get("decision_reasons"):
        labels_extra = ("ادارے کا وجود", "ادارے کی شناخت", "ویب سائٹ کی حیثیت") if language == "ur" else (
            "Employer existence", "Employer identity", "Website authenticity")
        for label, key in zip(labels_extra, ("employer_existence", "employer_identity", "website_authenticity")):
            value = report[key]
            header += f'<div class="js-assessment"><dt>{label}</dt><dd>{escape(localize.get(value, value))}</dd></div>'
        blocks.extend(f'<p dir="auto">{escape(reason)}</p>' for reason in report["decision_reasons"])
    for index, key in ((8, "missing_evidence"), (9, "manual_steps"), (12, "warnings")):
        if report[key]:
            blocks.append(f"<h2>{labels[index]}</h2><ul>" +
                          "".join(f"<li>{escape(item)}</li>" for item in report[key]) + "</ul>")
    ai = report.get("ai_explanation")
    if ai:
        blocks.append(f"<h2>{labels[11]}</h2><p>{escape(ai['summary'])}</p>")
        blocks.append(f"<p>{escape(', '.join(ai['evidence_ids']))}</p>")
    blocks.append(f"<h2>{labels[14]}</h2>")
    for item in report["indicators"]:
        name = URDU_RULES.get(item["id"], item["name"]) if language == "ur" else item["name"]
        blocks.append(f'<div class="js-finding"><strong>{escape(name)}</strong> '
                      f'<span class="js-mono">+{item["weight"]}</span><p dir="auto">{escape(item["evidence"])}</p></div>')
    blocks.append(f"<h2>{labels[10]}</h2>")
    for source in report["evidence"]:
        url = source["final_url"] or source["url"]
        link = escape(safe_url(url), quote=True)
        title = escape(source["title"] or url)
        if link:
            title = f'<a href="{link}" rel="noreferrer">{title}</a>'
        retrieval = (("حاصل شدہ" if source["success"] else "دستیاب نہیں") if language == "ur"
                     else ("Retrieved" if source["success"] else "Retrieval unsuccessful"))
        blocks.append(f'<section class="js-evidence"><h3 dir="auto">{escape(source["id"])} · {title}</h3>'
                      f'<p class="js-meta">{escape(timestamp(source["retrieved_at"]))} · {retrieval} · '
                      f'{escape(source["direction"])} · {escape(source["trust"])}</p>'
                      f'<blockquote dir="auto">{escape(source["excerpt"])}</blockquote></section>')
    blocks.append(f"<h2>{labels[13]}</h2><pre dir=auto>{escape(report['original_text'])}</pre>")
    direction = "rtl" if language == "ur" else "ltr"
    offline = ("آسامی کی آن لائن تصدیق نہیں ہوئی۔" if language == "ur" else
               "Online vacancy verification was not completed.")
    mode_notice = f"<p>{offline}</p>" if not report["online_completed"] else ""
    title = escape(" · ".join(filter(None, [report["job"]["title"], report["job"]["company"]])) or labels[0])
    classification = report["classification"]
    styles = (ASSETS / "design.css").read_text(encoding="utf-8")
    return (
        f'<!doctype html><html lang="{language}" dir="{direction}"><head><meta charset="utf-8">'
        f'<meta name="viewport" content="width=device-width, initial-scale=1"><title>{labels[0]}</title>'
        f'<style>{styles}</style></head><body class="js-export" dir="{direction}">'
        f'<div class="js-brand" dir="ltr">{image("fingerprint")}<span>jobshield.</span></div>'
        f'<p class="js-meta" dir="ltr">{escape(case_number(report["id"]))} · {escape(timestamp(report["created_at"]))}</p>'
        f'<p class="js-kicker">{labels[0]}</p><h1 dir="auto">{title}</h1>'
        f'<div class="js-hero-facts">{stamp(classification, localize.get(classification))}</div>'
        f'{mode_notice}<dl>{header}</dl>{"".join(blocks)}</body></html>'
    )


def json_export(report):
    return json.dumps(report, ensure_ascii=False, indent=2)

