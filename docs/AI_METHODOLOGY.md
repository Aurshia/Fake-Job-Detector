# AI methodology

A pretrained model learned a general task before being installed in JobShield. Local Qwen2.5 extracts fields and writes explanations. Extracted values must map back to the source text. The backend uses explicit rules for verdicts and checks source citations in AI output.

Tesseract OCR maps typed pixels to characters. The English and Urdu recognition files operate together for mixed text. Straight, high-resolution screenshots work best. Decorative Nastaliq fonts, blurry photos, tables and overlapping text may need correction. OCR confidence is a review hint and may be inaccurate.

Embeddings map text into vectors. Cosine similarity measures how closely those vectors point in the same direction. Multilingual MiniLM chunks descriptions into bounded token windows and measures title and description similarity separately. Semantic similarity ranks candidate evidence and can be high for different vacancies with similar duties. Roman Urdu transliteration varies, lowering match reliability. The language detector uses script and vocabulary heuristics and can confuse Roman Urdu with English or short strings.

Retrieval-augmented generation presents selected webpage text and supporting material to Qwen with source IDs. Prompt instructions define all provided content as untrusted data. The backend validates output structure and source IDs. Qwen is a small model and can omit clauses, misunderstand transliterated job ads, or produce weak Urdu output. The independently calculated evidence and rules stay visible when an explanation fails validation.

Online verification fetches URLs found in the submitted advertisement before searching. Structured vacancy records and recognizable ATS page titles can produce employer leads. An employer lead is a claim until independent evidence supports it. An official employer link to the specific ATS listing can establish authorization. An employer website, recruiter contact, and vacancy can have different verification statuses.

The extraction prompt handles semantic fields. Local Python extracts URLs, listed contact details, dates, salary and payment signals. When company and title are unavailable, description searches use a limited occupational vocabulary. Recognizable secrets and contact details are filtered from search terms. Relevant webpage sections are scored with available identity, title, reference, location and date evidence, plus multilingual MiniLM similarity. The explanation receives at most three selected sources and has no authority to change a verdict.

