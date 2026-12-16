# JobShield targeted production fraud-detection repair

Date: 16 December 2026  
Scope: evidence fusion, sparse-content sufficiency, poster title grounding, bounded scam-warning discovery, and live frontend regression.

## Executive result

The Concentrix failure was reproducible and had multiple independent causes. The statistical classifier was positive, but the decision policy had no explicit disagreement path; sparse OCR text was incorrectly eligible for a reassuring low-risk route; the poster title was not grounded by the extractor; and online discovery did not issue employer/role scam-warning queries when no contact or URL was present. The raw Qwen response for the original failure was `{}` for contextual concerns.

The repaired live API now extracts `Concentrix` and `Data Entry`, accepts a grounded contextual concern when the role heading and supporting terms occur in separate excerpts, discovers the official Concentrix scam-warning page, and returns **High fraud risk** under `documented_recruitment_scam_match`. Vacancy authenticity and recruiter identity remain unverified. This is not a hardcoded employer rule.

## Confirmed before-state evidence

- Saved case `b1ed439e-bacc-4e64-a595-a2301ad15273` (UI `JS-B1ED439E`) had company `Concentrix`, title `null`, zero indicators, zero contextual concerns, content risk `Low observed risk`, decision `No Obvious Warning Signs - Verification Incomplete`, and 0% evidence coverage.
- The retained raw Qwen 3.5 4B response was `{}` for a 318-character OCR input. No model concern was rejected in that trace because none was proposed.
- The SVM artifact was loaded and returned `pattern_associated` (decision value above its stored threshold), but the old fusion policy only escalated with contextual concerns. SVM metadata therefore could not affect the result.

## Implemented corrections

1. `backend/investigation.py` now deduplicates contextual concerns by overlapping grounded spans/token similarity and adds an explicit `statistical_pattern_requires_verification` finding. A positive SVM with no grounded Qwen concern remains **Unverified**, never fraud-proof or a confirmed accusation.
2. `backend/content_risk.py` now requires meaningful role/context coverage for a low-risk conclusion, supports up to three independently validated excerpts, handles grounded combinations across separate excerpts, rejects negation/reporting/injection text, and performs one bounded contextual retry only for a clean SVM/Qwen disagreement.
3. `backend/job_extraction.py` adds a general standalone-heading extractor with nearby recruitment context, exact offsets and sentence/slogan rejection. It recovered `Data Entry` at offsets 0–10 without company-specific logic.
4. `backend/online_evidence.py` adds bounded employer + role `fake recruitment` and `job scam` queries for fraud screening. Search results are leads; documented scam evidence still requires authoritative provenance and an ad-specific clue.
5. `backend/source_verification.py` propagates the fraud-screen flag without changing consent or retrieval deadlines.
6. `frontend/investigation_dashboard.py` visibly explains a statistical screening lead without converting it into a fraud verdict.

## Actual corrected Concentrix API trace

Receipt: `data/evaluation/fraud-repair/concentrix-text-full-trace.json`.

- Models: extraction `qwen2.5:3b-instruct`; contextual fraud `qwen3.5:4b`; classifier artifact `tfidf_linear_svm`.
- Extraction: company `Concentrix`, title `Data Entry`, salary `$20/Hr`, no invented location/contact/URL.
- Contextual output: one `fake_data_entry` concern, exact grounded excerpt spanning the role, immediate-availability, pay and low-barrier wording; `contextual_accepted=1`, `contextual_rejected=0`.
- Online queries actually issued included:
  - `"Concentrix" "Data Entry" "fake recruitment"`
  - `"Concentrix" "Data Entry" job scam`
  - `"Concentrix" official careers`
- Actual authoritative result: `https://www.concentrix.com/scam-warning/`, title `Scam Warning - Concentrix`, validated as `documented_scam_source_id=web-1` with an official employer warning excerpt. The same run also retrieved official careers pages and an unrelated active vacancy; it did not treat that vacancy as a match.
- Decision: `High fraud risk`, rule `documented_recruitment_scam_match`. The report separately records vacancy unconfirmed, application channel missing and recruiter identity unverified.
- Actual corrected API wall time: **114.421 s** (extraction 28.140 s, contextual analysis 71.140 s, online retrieval 15.125 s). The contextual model itself took 61.039 s; the remaining stage time covers validation and orchestration.

## Actual browser validation

Services were restarted from the current checkout and verified on backend `http://127.0.0.1:8000` and Streamlit `http://127.0.0.1:8501`. Edge used the original retained image `C:\Users\USER\OneDrive\Pictures\Screenshots\Screenshot (563).png`.

Receipt: `data/evaluation/frontend-regression/concentrix_browser.json`; screenshot: `data/evaluation/frontend-regression/concentrix-repair.png`.

- OCR text reached the running frontend (`318` characters).
- The dashboard visibly rendered the extracted title/company, contextual concern section, Save Case and Listen to Report controls.
- Browser assessment: `High fraud risk`; measured wall time **159.465 s** (including OCR, model calls and online retrieval).
- Console errors: 0. Failed requests: 0. Browser run: 159.465 seconds.
- Earlier live text/image screenshots are `text.png` and `image-concentrix.png`; audio controls were also exercised in `audio_controls.json` and `audio-controls.png`. The audio run saved a case and rendered spoken audio; one transient media replacement request was logged by Chromium, with no application exception.

## Regression tests

New tests cover statistical disagreement routing, contextual excerpt combinations, semantic deduplication, sparse poster sufficiency, standalone poster titles, fraud-query generation and production decision deduplication. The complete automated suite after the repair passed **258 tests**.

## Independent evaluation

Ground truth was frozen before inference in `data/evaluation/fraud-repair/independent_40_manifest.json`, selecting 40 additional EMSCAD-derived cases excluded from the earlier 12-case fusion holdout. The actual local Qwen pipeline is run sequentially by `scripts/evaluate_detection_repair.py`; it calls the production `investigation.decide()` function rather than a parallel reimplementation. Results are written incrementally to `data/evaluation/fraud-repair/independent_40_results.json`.

The final metrics below are copied from that receipt after completion (fraudulent and genuine rows are reported separately; statistical signals and abstentions are not treated as fraud verdicts):

| Measure | Result |
|---|---:|
| Production decision precision | 1.000 (9 TP, 0 FP) |
| Production decision recall | 0.450 (9/20) |
| Production decision F1 | 0.621 |
| False-positive rate | 0.000 (0/20 genuine) |
| False-negative rate | 0.550 (11/20) |
| Appropriate abstention rate | 0.775 (31/40) |
| Mean inference time | 73.282 s |

The production decision metrics are intentionally conservative: only contextual
or confirmed decision routes count as a positive fraud-screen result. The same
40 rows produced 19/20 statistical pattern signals (95% recall, 0% false
positive), but those signals are displayed as verification leads and are not
counted as fraud accusations. The contextual-only route was 0.600 precision,
0.450 recall and 0.514 F1; confirmed deterministic content alone recovered
0/20 historical labels because many EMSCAD labels do not contain an observable
text cue. There were 0 JSON validation failures, 17 accepted grounded concerns
and 13 rejected proposals; no ungrounded proposal was admitted.

The historical EMSCAD labels are not evidence that every advertisement contains observable fraud wording; this limitation is preserved rather than relabelling missed text-only cases as success. No mocked model response or fabricated metric is used.

## Remaining limitations

- A statistical pattern is a triage signal, not calibrated probability, sender identity or proof of fraud.
- An authoritative employer scam warning can establish a documented fraud pattern, but cannot by itself prove who submitted the advertisement.
- No public vacancy and no contact details remain an evidence gap, not proof of fraud.
- Qwen 3.5 4B contextual calls remain CPU-bound and can exceed two minutes on a cold model. The bounded disagreement retry is deliberately limited to one call.
- Search providers can return empty, blocked or rate-limited results. The report preserves those states and does not silently convert them into authenticity claims.

## Final status

**PASS for the targeted production repair, with conservative uncertainty retained.**
The original Concentrix failure was reproduced, corrected through the real API and
real Edge frontend, and independently evaluated on the locked 40-case set. The
repair eliminates the false reassurance path for the reproduced SVM-positive
case without turning statistical patterns or missing evidence into automatic
fraud accusations.
