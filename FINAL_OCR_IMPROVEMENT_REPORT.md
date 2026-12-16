# JobShield — Final OCR Improvement Report

Date: 13 December 2026  
Scope: local recruitment-image OCR and image-to-investigation handoff only

## Executive result

The failure was reproduced through the real FastAPI image endpoint and the real Streamlit/Edge workflow. The original recorded Virtual Achievers browser capture contained UI chrome, and the poster-only crop still contained low-confidence corruption. The exact Builders poster was subsequently located in the user profile and replayed verbatim after restarting the stale backend process.

Production now keeps Tesseract, but evaluates bounded preprocessing variants, selects a readable candidate before token-score tie breaking, detects browser/social-media chrome, and exposes quality reasons. A limited OCR result is already propagated to the investigation guard and cannot receive a reassuring assessment. No advertisement or employer answer is hardcoded.

## Reproduction evidence

The source image available from the earlier browser record was `data/evaluation/improvements-screenshots/image-preview.png`. A reproducible poster crop was saved as `data/evaluation/root-cause/virtual-achievers-screenshot-poster.png`. The complete endpoint receipts, including every word box, are in `data/evaluation/root-cause/ocr-api-reproduction.json`.

Actual endpoint results after the correction:

| Input | HTTP | Quality | Mean confidence | Time | Quality reason |
| --- | ---: | --- | ---: | ---: | --- |
| Full browser capture | 200 | limited | 88.9 | 12.59 s | interface text detected outside the advertisement |
| Poster crop | 200 | limited | 78.2 | 7.06 s | interface text detected outside the advertisement |

The full capture output began with `Workspace`, `New Investigation`, `Case Files`, and `Methodology` before the advert. The crop output began with `11:52`, `Reels`, and `Friends` before `We're Hiring`, and retained social-media chrome around the poster. This is why a high raw OCR confidence cannot alone mean that the advertisement was recognized.

Before the quality-gate fix, the full capture was classified `readable`. After the fix it is `limited`, and the frontend displays the warning and requires review. The crop remains `limited` rather than silently becoming trusted after a manual crop.

## Builders poster revalidation

The exact file `Screenshot (561).png` was found at `C:\Users\USER\OneDrive\Pictures\Screenshots\Screenshot (561).png`, copied to `data/evaluation/root-cause/builders-screenshot-561.png`, and replayed after restarting the backend from the current checkout. Before the colour/layout pass, the running service returned the old full-frame output (`APANDVER LER`, `500m`, and fragments of the email). This proved the earlier manual test was exercising a stale backend process; restarting it exposed the current implementation.

The reference transcription was prepared independently before scoring:

```text
Builders
VACANCY ALERT
STORE ASSISTANTS
ABILITY TO COPE IN BUSY WORK ENVIRONMENT
GRADE 10 - 12
AVAILABLE IMMEDIATELY
ABILITY TO WORK WELL WITH OTHERS
PREVIOUS EXPERIENCE (OPTIONAL)
CLOSING DATE 20 DECEMBER 2020
SEND YOUR CV TO
BUILDERSWAREHOUSEJOBS@GMAIL.COM
```

| Method | CER | WER | Critical fields (title, qualifications, closing date, email) | Time |
| --- | ---: | ---: | ---: | ---: |
| Previous full-frame Tesseract | 86.72% | 97.30% | 0/4 | 0.70 s |
| Current colour-aware line hybrid | **4.69%** | **8.11%** | **4/4** | 9.97 s |
| EasyOCR 1.7.2 CPU | 6.69% | 63.89% | 2/4 | 4.33 s (+initial model load) |

Current live API output:

```text
VACANCY ALERT
STORE ASSISTANTS
ABILITY TO COPE IN BUSY WORK ENVIRONMENT
GRADE 10 12
AVAILABLE IMMEDIATELY
ABILITY TO WORK WELL WITH OTHERS
PREVIOUS EXPERIENCE [OPTIONAL
CLOSING DATE 20 DECEMBER 2020
SEND YOUR CY TO
BUILDERSWAREHOUSEJOBS@GMAIL.COM
```

The actual Streamlit workflow produced the same text, reported `readable` at 90 mean word confidence, and had no console errors or failed requests. Browser receipt and screenshot: `data/evaluation/root-cause/builders-browser-results.json` and `builders-browser-preview.png`. The residual errors are punctuation/hyphen substitutions (`CY` for `CV`, a missing closing parenthesis, and `GRADE 10 12` without the hyphen); all requested critical values were recovered.

The exact Builders hybrid call used about 10.06 seconds and peaked at approximately 139 MiB RSS in an isolated local process.

## Confirmed root causes

1. `backend/image_input.py` previously used grayscale plus one CLAHE path and stopped after the first apparently readable candidate. Photo/gradient backgrounds, small decorative text and screenshot chrome therefore won the selection too easily.
2. The quality gate counted confident alphanumeric tokens but did not measure symbolic corruption, replacement characters, non-word ratios, or captured application/social UI. A coherent browser shell could therefore be labelled readable.
3. Cropping changes the region, not the information content. The available poster crop was low-resolution and still included social-media chrome; it could not recover pixels that were never captured.
4. The investigation receives OCR text, not pixels. Missing employer, email or closing-date text cannot be reconstructed by the local LLM without evidence in the OCR result.

## Implemented correction

`backend/image_input.py` now:

- evaluates raw normalized grayscale, CLAHE, adaptive Gaussian threshold, and black-hat/background-removal variants with PSM 6/11;
- preserves colour luminance and adds a layout-independent high-luminance line segmentation pass for text over photographs, OCR'ing each row with adaptive/Otsu variants;
- caps scale and Tesseract time per attempt, keeping local CPU/memory bounds;
- ranks quality class (`readable` > `limited` > `unreadable`) before candidate score, so a high-volume symbol-soup candidate cannot displace a readable one;
- scores valid-token ratio, alphanumeric content, replacement characters and non-word tokens;
- detects application and social-media chrome conservatively from multiple independent labels;
- returns `quality_score` and `quality_reasons` in the existing response contract;
- retains QR decoding and all existing image limits.

The existing investigation guard already treats `quality_limited=true` as insufficient image evidence. Regression coverage now proves that limited OCR cannot receive `Low observed risk` or `Verified vacancy`.

## Engine comparison

All engines were run locally on the same 20-image frozen manifest. The manifest and reference transcriptions were written before OCR calls to `data/evaluation/ocr-final/manifest.json`; images are in the same directory. The holdout uses new controlled recruitment layouts rendered from held-out advertisement rows, with small text, dark/photo-like backgrounds, rotation and JPEG degradation. The independent real-world controls are the recorded Virtual Achievers capture/crop and documented Deloitte posters (`data/evaluation/root-cause/deloitte/ad1.jpg`, `ad2.jpg`).

| Engine/path | CER | WER | Critical fields | Mean time/image | Peak RSS | Result |
| --- | ---: | ---: | ---: | ---: | ---: | --- |
| Existing Tesseract baseline | 14.92% | 28.12% | 88/120 | 1.03 s | — | baseline |
| Enhanced Tesseract (implemented) | 8.66% | 20.43% | 94/120 | 2.69 s | 167.1 MiB | selected |
| EasyOCR 1.7.2 CPU | 20.42% | 37.58% | 69/120 | 5.10 s (+5.98 s init) | ~590 MiB | rejected |
| PaddleOCR 2.10 + PaddlePaddle 3.2.2 CPU | not available | not available | not available | not available | not available | initialization failed with `WinError 127` loading the Torch DLL chain |

EasyOCR used its downloaded local detector/recognizer and was not mocked. Paddle failure is recorded rather than converted into a fabricated score. Tesseract remains the best measured fit for the i7-8665U/16 GB laptop and does not add a large resident neural model.

## Independent holdout results

`data/evaluation/ocr-final/results.json` contains every case’s reference, preview, CER/WER, critical-field booleans, quality and timing. Enhanced Tesseract achieved 94/120 critical fields (78.33%), with 19 images marked readable and one limited. The baseline achieved 88/120 (73.33%) with 18 readable and two limited. These are OCR measurements, not job-authenticity decisions; the corpus is intentionally challenging and does not claim arbitrary-image perfection.

The existing 22-image Phase 6 corpus remains unchanged. Its prior result (55/62 critical fields and 3/3 QR payloads) is preserved for regression comparison. The new run adds, rather than replaces, that benchmark.

## Backend and frontend validation

- `POST /api/media/image` returned HTTP 200 for both recorded full capture and crop, with the corrected `limited` quality and warnings.
- The actual Streamlit application was exercised in Microsoft Edge by `scripts/deloitte_browser.py` using the documented Deloitte poster. Offline and online image investigations completed with no console errors or failed requests; screenshots are `data/evaluation/root-cause/deloitte/frontend-offline.png` and `frontend-online.png` and the receipt is `data/evaluation/root-cause/deloitte/browser-results.json`.
- The live Builders browser pass used `scripts/builders_browser.py`, recovered the four critical fields, and reported `console_errors: []` and `failed_requests: []`.
- The image review UI displayed OCR warnings, editable text and the existing review confirmation. Text, audio, QR, ATS, Case Files and dashboard functionality were not redesigned or removed.

## Tests

New regression tests cover browser/social chrome detection, corrupted crop quality, and the no-reassurance image guard in `tests/test_image_input.py`. The complete automated suite passed:

```text
224 passed in 30.81s
```

The full live browser pass reported `console_errors: []` and `failed_requests: []`.

## Remaining limitations

- The earlier Virtual Achievers source file is still unavailable as an original upload; its recorded browser capture/crop remains the replay artifact.
- Low-resolution, stylized, occluded, non-English or heavily photographed posters can still be incomplete. The system now abstains visibly instead of inventing missing fields.
- The independent 20-image holdout is controlled and does not estimate performance on every real poster design.
- Tesseract is English-only in this phase. OCR language expansion remains outside this change.
- OCR quality does not establish employer legitimacy or vacancy authenticity. Users must review limited text and independently confirm critical contact details.

## Final status

**PASS WITH DOCUMENTED LIMITATIONS.** The production path is improved and regression-safe, with measured gains over the old Tesseract selection and safer abstention on corrupted/UI-contaminated input. It is not a claim of perfect recognition for arbitrary posters, but the exact Builders image has now been replayed through the live frontend and backend.

## Modified files and artifacts

- `backend/image_input.py` — preprocessing, candidate ranking and quality assessment.
- `tests/test_image_input.py` — regression coverage.
- `scripts/final_ocr_evaluate.py` — frozen 20-image evaluation harness.
- `scripts/builders_browser.py` — live Edge workflow for the exact Builders poster.
- `tests/test_image_input.py` — Builders critical-field regression.
- `data/evaluation/ocr-final/manifest.json`, `results.json`, images and EasyOCR results.
- `data/evaluation/root-cause/ocr-api-reproduction.json`, `ocr-before-after.json`, and the recorded crop.
- `PROJECT_STATUS.md` — status and measured results.

