# JobShield — A Local Multimodal AI Recruitment Fraud Investigation Assistant

## Abstract

JobShield combines a local pretrained language model, deterministic fraud checks, and source verification to help a job seeker investigate a recruitment advertisement. It accepts pasted text, images, and authorized recordings. The system ties extracted fields and warnings to submitted text, ties verification claims to retrieved evidence, and exposes uncertainty in a local visual and spoken report. This project evaluates extraction, fraud indicators, evidence matching, multimodal processing, and workflow acceptance separately. [Final real-world evaluation](FINAL_REAL_WORLD_EVALUATION.md) · [Final acceptance tests](FINAL_ACCEPTANCE_TEST_REPORT.md)

## Problem and objectives

Recruitment fraud can reuse a real vacancy, professional-looking graphics, or a credible-sounding voice message. Generative models lower the effort needed to produce polished text and variants. A copied advertisement can preserve authentic duties and qualifications while replacing the application channel. Conversely, a legitimate vacancy may be available only through internal channels or on a page unindexed by the provider. The project objectives are to extract job details with quotes, detect observable warning signs, compare claims with public recruitment evidence where the user permits it, and give users concrete next steps without inferring sender identity from a matching vacancy. [FTC job scam guidance](https://consumer.ftc.gov/articles/job-scams)

## System architecture

```mermaid
flowchart TD
    T[Pasted advertisement] --> Review[Reviewed advertisement text]
    I[Image] --> O[Tesseract OCR and OpenCV QR preview] --> Review
    A[Authorized audio] --> W[Whisper Tiny English] --> Review
    Review --> F[Authenticated local FastAPI investigation]
    F --> E[Job extraction and grounded content checks]
    Q[Local Ollama Qwen 2.5 3B] <--> E
    E --> S[Consent-gated public source discovery and retrieval]
    S --> C[Strict comparison and source provenance checks]
    C <--> Q
    C --> D[Deterministic decision and evidence coverage]
    D --> UI[Streamlit report and export]
    D --> V[Windows System.Speech]
    UI -->|Save Case| DB[(Local SQLite revisions)]
    DB --> UI
```

| Component | Role |
| --- | --- |
| Streamlit | Text, image and audio intake, editable previews, progress, report and local audio playback |
| Authenticated FastAPI | Validates requests, runs the unified pipeline, serves guarded previews and speech |
| Tesseract English and OpenCV | OCR on bounded raster input, word boxes and offline QR decoding |
| Whisper Tiny English | Local speech recognition through CTranslate2 CPU INT8 with timestamps |
| Qwen2.5 3B Instruct via Ollama | Grounded extraction, contextual risk and limited source comparison |
| Deterministic Python logic | Contact and URL checks, fraud rules, evidence validation and final assessment |
| Windows System.Speech | On-device WAV synthesis of a signed investigation summary |

All three input modes feed the same investigation after text review. Image preprocessing validates the underlying format and dimensions, corrects orientation, normalizes contrast and scales small text. Audio decoding validates a single stream, caps duration and resamples to 16 kHz mono. Corrections are exported alongside the original text and, for audio, its timestamps. Local Qwen extraction runs once per investigation and is shared by the source-verification stage.

## NLP and retrieval methodology

Pydantic validates schema-constrained local output. Deterministic field extraction handles explicit labels, URLs, emails, IDs and other suitable patterns. Long inputs are processed in overlapping chunks. The content engine tests payment obligations, credential requests, misleading claims, coercion, and other categories. It requires exact excerpts, checks each proposal against surrounding text, and filters negated requests and scam warnings. The final changes cover conditional processing charges and instructions that combine a private channel with isolation.

The confirmed online path builds complementary queries from the employer, role, geography, public job ID, and a bounded occupational vocabulary. DDGS returns candidate URLs. Protected retrieval validates addresses and redirects, uses TLS verification, and parses structured `JobPosting` metadata and several visible recruitment layouts. A public company record can support employer existence or domain attribution even without a vacancy. Qwen compares selected field pairs once per investigated source candidate set. Exact quotations, identity constraints and normalized fields constrain the accepted results. A partial location or ungrounded quote cannot become a verified full match. [Integration diagnosis](CORE_VERIFICATION_DIAGNOSTIC.md) · [Previous evidence fix](CORE_VERIFICATION_FIX_REPORT.md)

## Assessment and case history

Decisions can be verified with low observed risk, supported by public evidence, unverified, suspicious, high risk, or insufficient information. Serious supported indicators and confirmed channel conflicts are evaluated ahead of positive verification. The coverage ring shows confirmed checks divided by applicable checks. An observed public vacancy and an active official vacancy have separate status labels. Recruiter identity stays unverified. An advertised email domain or published mailbox by itself gives no assurance about a specific sender. The report answers what the user should do, which facts are supported, which cues appeared, and what needs independent confirmation.

FastAPI streams stage progress and returns structured reports. A local audit endpoint uses the same investigation engine and explicitly returns the local model receipts needed for evaluation. SQLite stores opt-in saves and immutable historical revisions under a stable case number. Case Files provides search, filters, date sorting, export, delete confirmation and reinvestigation. The original media is stored only with explicit retention consent. The backend signs new report contents before accepting them into the archive.

## Pretrained model selection

Qwen 2.5 3B Instruct Q4_K_M recovered all 125 benchmark fields and averaged 71.75 s over three live investigations. Qwen 3.5 4B recovered two additional contextual fraud indicators, missed two extraction fields, and averaged 114.80 s. Qwen 3 8B improved fixed evidence from 7/9 to 8/9, incorrectly populated one missing employer, and averaged 189.79 s. The 3B model fit the workstation best for interactive investigation. Tesseract processed both original screenshots in 7–12 s. The 4B vision calls against those originals timed out, and a reduced transcript still took 184 s on one image. Whisper Tiny English remains the separate local audio model, and Windows System.Speech reads the grounded summary without another Qwen call. [Full model benchmark](MODEL_COMPARISON_REPORT.md)

The application uses pretrained weights without task-specific fine-tuning. Qwen 2.5 is supplied through the existing Ollama installation. Tesseract processes English text from normalized images, and OpenCV decodes QR payloads. Whisper Tiny English is installed as a local faster-whisper/CTranslate2 model. Timestamped segments let the user audit and correct a transcription before the same text investigation runs. The operating system renders the final summary as a WAV stream. [Qwen 2.5 technical report](https://arxiv.org/abs/2412.15115) · [Tesseract](https://github.com/tesseract-ocr/tesseract) · [Whisper paper](https://arxiv.org/abs/2212.04356)

## Measured results

The final evaluation froze public source receipts and independently specified expected findings before executing actual API requests. It reports collected publisher ads, board postings, historical EMSCAD, original regressions, and controlled text separately. Source availability and false-reassurance rates use cohort-specific denominators. [Current evaluation and exact results](FINAL_REAL_WORLD_EVALUATION.md)

| Phase | Actual result |
| --- | --- |
| 1 · Extraction | 385/390 expected fields and 156/160 present fields on 30 unseen inputs |
| 2 · Content indicators | 17/19 expected cues, 0 false positives, 89.47% recall and 94.44% F1 on 35 cases |
| 3 · Official source | 12/12 vacancy statuses and 17/18 evidence fields with hybrid comparison |
| 4 · Unified investigation | 33/33 controlled decisions, 475/475 grounding checks, 0/26 false reassurances |
| 5 · Independent core audit | 53/55 exact hybrid decisions, 25/25 appropriate abstentions, 705/705 grounding checks |
| 6 · OCR and QR | 22 examples, 6.18% character error rate, 9.19% word error rate, 55/62 critical fields, 3/3 QR |
| 7 · Speech recognition | 17 examples, 10.48% word error rate, 19/21 critical phrases, 13/15 indicator agreement on accepted audio |
| 8 · Spoken report | Valid 22,050 Hz WAV and tested play, pause and stop in Edge |

Phase 5 used 55 frozen controlled scenarios with 53 distinct inputs. The hybrid and deterministic modes tied at 425/425 for labeled extraction and 11/11 for confirmed fraud indicators. Hybrid comparison recovered two source conflicts, moving vacancy agreement from 52/55 to 54/55 and overall agreement from 51/55 to 53/55. The remaining decision differences were safe abstentions. The tests measure evidence and rule agreement, and do not estimate real-world detection accuracy.

## Hardware and performance

Testing used Windows 11 Pro, Intel Core i7-8665U, 16 GB RAM and AMD Radeon 550X with 2 GiB of VRAM. Both pretrained models ran on CPU. Phase 5 averaged 20.734 seconds per investigation. The original long Microsoft paste took 178.255 seconds cold and 45.705 seconds warm in the Phase 4 live API audit. Ollama working set peaked at 2,279 MiB. The speech worker peaked at about 477 MiB and exits after each request. The OCR benchmark averaged 1.070 seconds. The speech benchmark averaged 12.619 seconds including the isolated worker startup.

## Security and privacy

Local API-key authentication applies to investigations, audit, archives and media. Uploads have byte, format and decoded size or duration limits. QR payloads display without automatic navigation. Retrieval pins public DNS addresses, verifies TLS, and checks redirects. The interface can connect to the local API only, reducing the risk of sending the key to an unintended server. Uploaded images and audio remain off the archive unless the user consents to retention. [Security and privacy test results](FINAL_SECURITY_REPORT.md)

## Browser evidence and limitations

[Text risk with official vacancy](data/evaluation/phase4-screenshots/fee-with-vacancy.png) · [Image poster](data/evaluation/phase6-screenshots/clear-poster.png) · [Image QR review](data/evaluation/phase6-screenshots/qr-poster.png) · [Audio evidence](data/evaluation/phase7-audio-browser.png) · [Spoken report](data/evaluation/phase8-spoken-report.png)

Genuine-looking layouts and voices offer no proof of identity. Low-quality media can omit a material clue. The registry covers 16 records and cannot verify an arbitrary employer. Exact copied text can leave no observable fraud cue. Live sources can expire or block retrieval. Cold CPU inference can take minutes for long text. Future work can add independently maintained registry entries, real consented audio with more accents, and targeted evaluation of indirect cues and more ambiguous sources.

## Conclusion

JobShield provides a local, inspectable workflow for investigating recruitment claims. Its strongest outputs are grounded extraction, transparent evidence checks, and conservative treatment of absent or contradictory evidence. Its ability to corroborate an individual vacancy depends on whether suitable public evidence can be found and fetched. The project’s empirical claims are tied to the measured cohorts, replayable receipts, and browser results documented here.

[Windows installation and startup](README.md) · [Phase 1](PHASE_1_TEST_REPORT.md) · [Phase 2](PHASE_2_TEST_REPORT.md) · [Phase 3](PHASE_3_TEST_REPORT.md) · [Phase 4](PHASE_4_TEST_REPORT.md) · [Phase 5](PHASE_5_TEST_REPORT.md) · [Phase 6](PHASE_6_TEST_REPORT.md) · [Phase 7](PHASE_7_TEST_REPORT.md) · [Phase 8](PHASE_8_TEST_REPORT.md)
## 15 December 2026 supervised fraud-classifier integration

The complete local EMSCAD corpus was evaluated with exact deduplication and grouped train/validation/test splits. On the untouched 3,419-row test fold, the best lightweight classifier (TF-IDF Linear SVM) achieved 78.95% precision, 80.36% recall and 79.65% F1, with 1.11% false-positive rate and 19.64% false-negative rate. It is integrated as an advisory `learned_signal` only; it never supplies a fraud probability, vacancy-authenticity claim or evidence excerpt. Qwen 2.5 3B remains the extraction role and Qwen 3.5 4B the contextual fraud role, with deterministic quote validation still authoritative. The multilingual embedding full-corpus benchmark was attempted but stopped after measured CPU throughput made it impractical; DistilBERT was not downloaded without a trusted local checkpoint. See [classifier training](FRAUD_CLASSIFIER_TRAINING_REPORT.md) and [hybrid architecture](FINAL_HYBRID_ARCHITECTURE_REPORT.md).
The separate 35-case JobShield holdout scored the SVM at 62.5% precision, 27.8% recall and 38.5% F1, confirming that corpus labels do not generalize sufficiently for an autonomous verdict.

## 15 December 2026 evidence-aware fraud fusion

The final fraud path now separates statistical pattern signals, grounded contextual concerns, confirmed indicators, documented external scam evidence and vacancy verification. Qwen 3.5 4B can report cautious, exactly quoted concerns beyond the original ten strict categories; the frontend labels these separately as uncertain. The SVM contributes only when paired with grounded concerns and routes to Suspicious/further verification, never confirmed fraud. A fresh 12-case holdout achieved 100% precision and recall with zero genuine false positives; the 60-record EMSCAD replay is reported separately as an in-sample historical regression. See [FINAL_FRAUD_FUSION_REPORT.md](FINAL_FRAUD_FUSION_REPORT.md).
