# JobShield project specification

JobShield is a university AI project for evaluating Pakistani and international recruitment advertisements on a CPU-only Windows 11 laptop with an i7-8665U and 16 GB RAM. It uses Python 3.11, local pretrained models, and keyless public retrieval. No paid API, CUDA, mandatory Docker, model training, or fine-tuning is required.

## Input and language

Accept text, JPG/JPEG/PNG screenshots, PDFs, and public URLs. Validate types and sizes, cap PDF pages, prefer embedded PDF text, and OCR scanned pages. Use Pillow/OpenCV preprocessing and Tesseract eng and urd with a configurable executable. Preserve both source text and user corrections, show OCR quality warnings, and identify English, Urdu, Roman Urdu, mixed, or unknown where practical. Reports support English and Urdu. Test the three languages independently and document OCR, embedding and Qwen limitations.

Extract company, title, description, employment type, location, work arrangement, salary and currency, experience, education, skills, recruiter name, email and phone, company website and application URL, reference, dates, registration and training fees, other payments, sensitive information requests and communication platform. Missing fields stay unknown.

## Local inference and public evidence

Use Ollama qwen2.5:3b-instruct through the localhost chat API, low temperature, validated JSON schemas and bounded retries. Extract grounded fields, suggest search queries, flag suspicious claims and explain selected evidence in structured output. Use CPU-cached sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2 with token-aware chunking and cosine similarity for title and description retrieval. Similarity supports comparison. The backend owns scores and verdicts.

Online Verification Mode retrieves current public evidence using a replaceable Python SearchProvider with DDGS by default, HTTPX and BeautifulSoup. Search company, careers, vacancy title, reference, warnings and recruitment notices. Prioritize independently established company careers pages and linked ATS listings, Pakistani official sources (NJP, FPSC, KPPSC, provincial commissions and SECP where accessible), registries and public warnings over boards and social media. Retrieve and retain actual source ID, title, original and final URL, domain, category, retrieval time, publication date where available, excerpt, retrieval outcome, relevance, trust and direction. Bound time, retry, results, concurrency and caching. Handle rate limits and unavailable sources and accept manual URLs. Never represent a registry as checked without retrieving a relevant record.

Offline Analysis Mode performs local analysis and clearly labels its inability to authenticate vacancies. Online failures preserve access to local analysis. Pass ranked retrieved excerpts to Ollama, validate referenced evidence IDs and treat every submitted or retrieved text as untrusted. Reports separate retrieved facts from AI analysis.

## Independent checks and abstention

Report company legitimacy, vacancy authenticity, recruiter authenticity, fraud risk (0–100 heuristic), evidence quality/coverage, missing evidence and manual steps separately. Compare independently established company domains, company records, public contacts, recruiter email, job title, description, requirements, location, deadline, reference and official application path. Use registrable domains, email syntax, misleading subdomain and lookalike checks, DNS/MX and optional RDAP where available. Public DNS registration alone cannot authenticate a recruiter. Human-in-the-loop reassessment accepts additional supporting documents or URLs with provenance. User-supplied paperwork cannot by itself authenticate claims.

An offline, expired, newly posted, unindexed or private-channel vacancy can be legitimate. If the vacancy is missing, continue company, registry, contact, AI and rule checks. Missing online evidence contributes zero risk. Abstain with UNVERIFIED when positive and negative evidence is insufficient. Other classifications are VERIFIED, LIKELY LEGITIMATE, SUSPICIOUS and LIKELY FRAUDULENT. Strong authenticated matching evidence and no material conflicts are required for VERIFIED.

Configure distinct risk rules with IDs, weights, severity, description, matched evidence and explanation. Cover advance/processing/training fees, personal payment accounts, credential requests, guarantees, pressure, skipped interviews, unofficial email, unsafe application URLs, impersonation and official contradictions. Compare salary only when a reliable benchmark exists. Deduplicate indicators.

## Local application and privacy

FastAPI and Uvicorn on 127.0.0.1:8000 expose Swagger, health/model status, four verification routes, report lookup, history and deletion with a random local X-API-Key in .env. Streamlit calls the API over HTTP and provides dashboard, input and editable preview, visible modes and processing, detailed results and evidence, JSON and printable HTML downloads, history filters/deletion and an About page. Use Pydantic, dotenv and optional parameterized SQLite history. Keep raw binaries transient.

Enforce file, input, page, network response and time limits. Protect against SSRF at resolution and redirect, malicious filenames, prompt injection and accidental secret logging. Bind locally and avoid cross-origin access by default. Send minimal company and vacancy queries to external providers. Keep identity details, credentials and complete submitted documents local. Never contact a recruiter or bypass restricted pages.

## Evaluation and delivery

Use EMSCAD when accessible under appropriate terms, with import instructions if necessary. Evaluate majority, rules, pretrained LLM and combined methods offline. Separate development and held-out testing, account for imbalance, record accuracy, precision, recall, F1, confusion matrices, false-positive/negative rates, coverage, abstention and timings. Keep separately reviewed live cases with dates and evidence. Save charts and actual results only.

Use pytest for deterministic format, multilingual, OCR/PDF, AI contract, safety, scoring, domain, API, storage and unavailable evidence regression tests. Include fictional demos for ordinary, fee, impersonation, misleading domain, insufficient, OCR, company-only and offline cases. Keep optional real integration checks distinct. Deliver Windows setup/launch scripts, README, architecture, AI, API, evaluation, user and viva guides, and report actual results and blockers.

