# JobShield final improvements

## Root causes and fixes

| Area | Root cause | Change |
| --- | --- | --- |
| Case Files | The unified report had no archive action. The archive only read legacy reports. | Added authenticated saving and immutable revisions in the same SQLite database. The archive still opens legacy cases. |
| Instagram OCR | A single sparse-text pass mixed interface controls with poster text and split decorative lines. | Added portrait screenshot detection, a center crop candidate, local contrast and scaling variants, alternate segmentation, confidence-based selection, and manual crop and retry. |
| OCR review | Mean word confidence could make sparse or noisy text look satisfactory. | Added quality checks and a review confirmation for limited results. The original image appears beside the editable OCR text. |
| Employer lookup | The report had no discovery option for organizations outside the registry. | Added opt-in lookup with a bounded query and up to three public source excerpts. |
| Report interpretation | The report presented status fields before giving the applicant a clear action. | Added a prominent recommendation and documented evidence coverage. The local spoken report uses the same recommendation. |

## Exact Instagram screenshot regression

The supplied Virtual Achievers Tutor Academy image was opened from the user’s Downloads folder. Its 47-word reference covers the advertisement and application context without mobile and Instagram navigation. The improved result recovered the complete hiring line, role, grade range, teaching platforms, region wording, account handle, and WhatsApp label. A manual crop recovered **Apply Now**, while excluding the platform contact text below the poster.

| Exact image measurement | Before | After automatic selection |
| --- | ---: | ---: |
| Word errors | 24/47 · 51.06% | 5/47 · 10.64% |
| Character errors | 72/304 · 23.68% | 16/304 · 5.26% |
| OCR time | 0.737 s | 2.473 s |

The live browser submitted the original image through local Qwen. It extracted **Online Tutors** and shortened the company name to **Virtual Achievers**. It proposed **Virtual** as a location, which is imprecise given the screenshot. The result stayed **Insufficient information**, with no official vacancy or recruiter verification. [Before-and-after OCR and benchmark](data/evaluation/improvements-ocr-holdout.json) · [Manual crop output](data/evaluation/improvements-instagram.json) · [Image review screenshot](data/evaluation/improvements-screenshots/image-preview.png)

## Additional OCR holdout

Twenty distinct local EMSCAD records were anonymized and rendered as job-title and employment-field extracts. The layouts include cards, chat, colored backgrounds, decorative serif letters and JPEG compression. The exact Instagram image is separate because it guided development. OCR used real Tesseract, and downstream holdout checks used the deterministic pipeline with empty model proposals. The live browser used real Qwen.

| Measure | Before | After |
| --- | ---: | ---: |
| Normalized word errors | 21/276 · 7.61% | 21/276 · 7.61% |
| Normalized character errors | 136/1,991 · 6.83% | 136/1,991 · 6.83% |
| Exact critical fields | 59/60 | 59/60 |
| Downstream assessment agreement | 20/20 | 20/20 |
| False reassurances | 0/20 | 0/20 |
| Incorrect High fraud risk outcomes | 0/20 | 0/20 |
| Mean OCR and deterministic processing time | 0.426 s | 0.432 s |

The sampled Python and Tesseract working set peaked at 186.3 MiB. All 20 sparse extracts required abstention. These holdout figures describe abstention and OCR on re-rendered dataset fields. The large gain on the original screenshot supported retaining Tesseract. A second OCR model was not evaluated. [Holdout receipt](data/evaluation/improvements-ocr-holdout.json) · [Tesseract quality guide](https://tesseract-ocr.github.io/tessdoc/ImproveQuality.html)

## Evidence coverage and discovery

Coverage is the number of affirmative checks divided by applicable checks. The denominator always includes employer domain, active vacancy, application channel and recruiter identity. The advertised email domain is included when present. Missing, conflicting and unavailable evidence do not count as confirmed. Recruiter identity stays unconfirmed. Coverage never determines fraud severity.

The live discovery API rejected a request without consent. The recorded academy lookup retrieved a Facebook page that mentioned the academy. The page remained a secondary lead, with vacancy and application route verification both unresolved. [Live discovery receipt](data/evaluation/improvements-discovery.json)

## Storage and privacy

New cases save the full investigation report, original and corrected text, optional timestamps, model metadata, and verification coverage. The database stores an investigation ID for each execution and a stable case ID across revisions. A SQLite uniqueness constraint and transaction prevent concurrent or repeated saves from creating accidental duplicates. Reinvestigation creates a revision with new findings while preserving historical evidence.

Retaining the original upload is optional and unchecked by default. Original media can be downloaded only through the authenticated route. The archive stores no API key or active speech token. When a report is reopened, its saved narration receives a fresh local speech token.

## Live Case Files validation

Microsoft Edge with Playwright drove the running Streamlit frontend and FastAPI backend on Windows 11. The runs used isolated SQLite databases, local Qwen 2.5 3B, Tesseract, and the installed local transcription model.

| Browser check | Result | Evidence |
| --- | --- | --- |
| Save a text investigation | PASS. The report saved and a second save was prevented. | [Text](data/evaluation/improvements-screenshots/save-text.png) |
| Save an image investigation | PASS. The original Instagram screenshot was processed and the report saved. | [Image](data/evaluation/improvements-screenshots/save-image.png) |
| Save an audio investigation | PASS. The fixture was transcribed and its report saved. | [Audio](data/evaluation/improvements-screenshots/save-audio.png) |
| Reopen saved report | PASS. The archive displayed the stored job and exported its report JSON. | [Case Files](data/evaluation/improvements-screenshots/case-files.png) |
| Search and filter | PASS. A title search selected the text case. Combining Audio with High fraud risk selected the audio case. | [Filters](data/evaluation/improvements-screenshots/search-filter.png) |
| Restart persistence | PASS. All three saved cases remained accessible after stopping and restarting both services. | [Persistence](data/evaluation/improvements-screenshots/restart-persistence.png) |
| Reinvestigate | PASS. The case gained a second revision. The original exported findings matched the pre-restart export. | [Revision history](data/evaluation/improvements-screenshots/revision-history.png) |
| Delete with confirmation | PASS. The confirmation was required and the audio case disappeared from the archive. | [Deletion](data/evaluation/improvements-screenshots/case-deleted.png) |
| Storage failure | PASS. An unavailable test database returned HTTP 503. The frontend reported the failure and kept the investigation visible. | [Storage error](data/evaluation/improvements-screenshots/storage-failure.png) |

The full automated suite passed **187/187** in 13.65 seconds, including the previous 178 tests. The new automated coverage includes concurrent saving, media opt-in and authenticated download, preservation of revisions and narration integrity. The browser audit completed without page exceptions. In the final run, time from clicking Investigate Job through saving and capturing the result was 23.95 seconds for text, 28.89 seconds for the screenshot and 21.57 seconds for audio. Upload, OCR and transcription had already finished when that timer began. The live cases used real local models. API unit tests that isolate storage and discovery use controlled inputs. [Browser receipt](data/evaluation/improvements-browser.json)

The final browser database passed SQLite’s integrity check. After deletion it contained two cases with three revisions, zero original media blobs and zero stored narration tokens. The 12 artifacts covered by the existing preservation manifest matched their stored hashes.

## Main files changed

- [Archive storage](backend/case_files.py), [authenticated routes](backend/main.py), [Case Files](frontend/app.py), [frontend API client](frontend/client.py), [usage instructions](README.md)
- [Image OCR](backend/image_input.py), [media review](frontend/media_input.py), [protected source verification](backend/source_verification.py)
- [Employer discovery](backend/employer_discovery.py), [coverage](backend/report_summary.py), [investigation](backend/investigation.py), [summary and save controls](frontend/investigation_view.py)
- [Regression tests](tests/test_case_improvements.py), [live browser audit](scripts/improvements_browser.py), [OCR comparison](scripts/improvements_ocr.py)

## Remaining limits

- The holdout uses rendered dataset fields. Broader validation needs more original real-world screenshots.
- OCR and Qwen can omit or misinterpret critical words. Review the original and the extracted fields before acting.
- Public search may return secondary leads or confirm no reliable evidence. A lead never verifies the recruiter.
- Reinvestigation uses the saved text and evidence context. To rerun OCR or transcription, upload the original again.
- Case Files keeps legacy reports accessible through their original view. Revision tracking applies to unified investigations.
