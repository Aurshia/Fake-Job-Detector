"""Optional live integration checks using installed models and actual public sources."""

import argparse
import io
import json
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

from backend import inputs, models, pipeline, retrieval
from backend.schemas import Evidence, Options


def ocr_checks():
    languages = inputs.ocr_languages()
    results = {"languages": languages}
    if not {"eng", "urd"}.issubset(languages):
        return results
    font = ImageFont.truetype("arial.ttf", 64)
    for code, text, word in (
        ("en", "Job title: Data Analyst\nCompany: Fictional Research Lab", "Analyst"),
        ("ur", "عہدہ: تجزیہ کار\nکمپنی: خیالی ادارہ", "ادارہ"),
    ):
        image = Image.new("RGB", (1600, 300), "white")
        ImageDraw.Draw(image).multiline_text((40, 40), text, font=font, fill="black", spacing=25)
        content = io.BytesIO()
        image.save(content, "PNG")
        extracted, warnings = inputs.preview(content.getvalue(), "image")
        results[code] = {"target_found": word in extracted, "extracted": extracted, "warnings": warnings}
    return results


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--online", action="store_true")
    parser.add_argument("--output", type=Path)
    parser.add_argument("--components-only", action="store_true")
    options = parser.parse_args()
    result = {"timestamp": retrieval.now(), "ocr": ocr_checks(), "ollama_ready": models.ollama_ready()}
    evidence = Evidence(id="E1", url="https://example.com/", title="Data Analyst",
                        excerpt="Analyze data and prepare reports.", retrieved_at=retrieval.now())
    try:
        similarities = {}
        for language, title, description in [
            ("English", "Data Analyst", "Analyze data and prepare reports."),
            ("Urdu", "ڈیٹا تجزیہ کار", "ڈیٹا کا تجزیہ کریں اور رپورٹ تیار کریں۔"),
            ("Roman Urdu", "Data ka tajzia kar", "Data ka tajzia karein aur report tayyar karein."),
        ]:
            models.rank(title, description, [evidence])
            similarities[language] = {"title": evidence.title_similarity, "description": evidence.relevance}
        result["embeddings"] = similarities
    except (ImportError, OSError, RuntimeError, ValueError, AttributeError) as error:
        result["embedding_error"] = type(error).__name__
    if not options.components_only:
        ads = {
            "English": "Company: Fictional Research Lab\nJob title: Analyst\nA registration fee is required.",
            "Urdu": "کمپنی: خیالی ادارہ\nعہدہ: تجزیہ کار\nرجسٹریشن فیس ادا کریں۔",
            "Roman Urdu": "Idara: Misali Labs\nOhda: Analyst\nNaukri ke liye paise jama karein.",
        }
        result["offline_reports"] = {}
        for language, text in ads.items():
            report = pipeline.verify(text, Options(language="ur" if language == "Urdu" else "en"))
            result["offline_reports"][language] = {
                "detected": report.detected_language, "company": report.job.company,
                "title": report.job.title, "risk": report.fraud_risk_score,
                "llm": report.models.get("llm"), "explanation": bool(report.ai_explanation),
                "warnings": report.warnings,
            }
    if options.online:
        # This only checks employer evidence from a real source. No specific vacancy is claimed.
        report = pipeline.verify("Company: Federal Public Service Commission\nLocation: Islamabad",
            Options(mode="online", source_urls=["https://www.fpsc.gov.pk/"]))
        result["online_employer_only"] = {
            "classification": report.classification, "company": report.company_legitimacy,
            "vacancy": report.vacancy_authenticity, "risk": report.fraud_risk_score,
            "models": report.models, "warnings": report.warnings,
            "sources": [{"url": source.url, "final_url": source.final_url, "success": source.success,
                         "category": source.category, "retrieved_at": source.retrieved_at}
                        for source in report.evidence],
        }
    output = json.dumps(result, indent=2, ensure_ascii=False)
    if options.output:
        options.output.parent.mkdir(parents=True, exist_ok=True)
        options.output.write_text(output, encoding="utf-8")
    print(json.dumps(result, indent=2, ensure_ascii=True))


if __name__ == "__main__":
    from dotenv import load_dotenv
    load_dotenv()
    main()

