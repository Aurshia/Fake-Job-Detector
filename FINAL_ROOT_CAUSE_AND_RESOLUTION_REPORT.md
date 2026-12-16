# JobShield — Final Root-Cause and Resolution Report

Date: 13 December 2026  
Scope: independent diagnosis of the current text/online investigation path. No Phase 2+ feature was added.

## Executive result

The repeated generic `Unverified` outcomes did not have one cause. The saved cases mixed an explicitly offline investigation, a transient/unreadable dynamic careers page, an earlier run with unavailable local semantic comparison, and two real implementation gaps. The live replays below separate those causes rather than treating every `Unverified` as a model failure.

Two general defects were fixed:

1. Employer extraction now accepts grounded prose such as `At Dun & Bradstreet` and `Responsibilities: About Monte Carlo`; it never derives an employer from an ATS board slug.
2. Recruiter-purchase detection now recognizes required purchases from `our/the designated supplier`.

The existing online fallback was also regression-tested for an unreachable supplied URL. Explicit online consent is still required; a failed URL is recorded as a limitation while bounded discovery is attempted.

## Checkpoint and modified files

Checkpoint created before this investigation:

`backup/root-cause-before-independent-validation-2026-12-13`

Files changed for this investigation:

- `backend/job_extraction.py` — conservative prose-context employer extraction.
- `backend/structured_ats.py` — source-side employer extraction from the public posting prose for Lever/Ashby responses that omit an employer field.
- `backend/content_risk.py` — designated/approved supplier purchase rule.
- `backend/source_verification.py` — discovery fallback after an unreachable supplied URL (the surrounding ATS/provenance code was already present from the prior ATS work).
- `tests/test_final_acceptance.py` — unreachable-URL regression.
- `scripts/root_cause_independent_eval.py` — frozen, prospectively labelled independent holdout runner.
- `PROJECT_STATUS.md` — this checkpoint and results.

The repository contains earlier phase changes from before this task; they were preserved.

## Actual saved-case diagnosis

The four saved cases were read through the authenticated `/api/cases` endpoints. Full receipts are preserved as `data/evaluation/manual-*.json`.

| Case | Saved result | Actual cause established by replay |
|---|---|---|
| Hi-Tech Lubricants — Management Trainee Officers | `Unverified`, low risk | The saved media submission had `online_confirmed=false`; the source receipt explicitly says retrieval was skipped. Replaying the same OCR text with online consent took 105.873 s and returned `Supported by Public Evidence`, a matching public vacancy, 7 search queries and 4/6 evidence dimensions. This was a user-mode choice, not a Qwen or retrieval failure. |
| Google — AI Sales Specialist III | `Unverified` | The saved direct URL was inaccessible at the time and had no discovery trace. A current replay (114.396 s) reached the Google Careers shell, performed fallback discovery, and found official Google Careers pages, but could not parse one specific active vacancy. The justified result became `Employer Verified - Vacancy Unconfirmed`; it was not promoted to genuine. |
| SpaceX — Software Engineer, Supercomputer Network | `Unverified` | The saved trace had a matching Greenhouse vacancy but `model_status=unavailable`, so the decision correctly abstained. A current replay (217.696 s) retrieved the same structured Greenhouse vacancy, completed semantic comparison and returned `Supported by Public Evidence`. The earlier outcome was an incomplete-model run, not absent public evidence. |
| Virtual Achievers — Online Tutors | `Insufficient information` | Only 230 OCR characters were available and online retrieval was not enabled. The abstention is appropriate without additional user evidence or consent. |

### Google replay evidence

The current live trace contains actual Bing/automatic queries, including:

- `"Google" AI Sales Specialist III Tel Aviv Israel`
- `site:google.com "AI Sales Specialist III"`
- `"Google" official careers`
- `Google LLC ai sales specialist iii jobs`

The trace returned official Google Careers URLs including job results `121609904690471622`, `122808594377646790` and `89381739280900806`, plus a LinkedIn result (HTTP 429). Google Careers pages were readable but returned a generic jobs shell (`retrieved_no_vacancy`) or an unparsed vacancy page. The exact model/search/source payload is in `data/evaluation/root-cause/repro-c6bf224f-22a2-4b5f-8237-78cd51b299b3.json`.

### Qwen evidence

Qwen received the complete advertisement text in every replay. For example, the SpaceX trace contains two extraction JSON responses, two content-risk JSON responses and one source-comparison JSON response. The source-comparison response quoted the exact responsibilities excerpts; validation rejected unsupported duplicate findings. These raw inputs/outputs are in `data/evaluation/root-cause/repro-591e64a8-828b-4043-8a8b-81fdda705788.json`.

## Independent post-fix holdout

The six-case holdout was collected and labelled before inference in `data/evaluation/root-cause/independent-holdout.json`; it was not used to tune expected values. It contains three live public ATS vacancies (Greenhouse, Lever and Ashby), two explicit purchase/fee scams and one prompt-injection control. Complete API receipts are in `independent-holdout-results.json`, with final Ashby and purchase reruns in `ashby-final.json` and `purchase-final.json`.

Final observed outcomes:

| Measure | Result |
|---|---:|
| Live ATS vacancy matches | 3/3 |
| Genuine cases with public-evidence support | 3/3 |
| Explicit fee/purchase indicators detected | 2/2 |
| Prompt-injection control incorrectly trusted | 0/1 |
| Unsupported critical values observed | 0 in this six-case cohort |
| Mean time (six complete runs, using the recorded final timings) | 40.58 s (CPU/Qwen variance is large) |

Before the fixes, the same ATS fixture exposed two concrete failures: Lever and Ashby lost the employer because their public API payloads omitted an employer field, and the purchase wording `from our designated supplier` was missed. After the fixes, Lever returned `Supported by Public Evidence` in 46.988 s and Ashby returned it in 71.189 s. The purchase case returned `High risk` / `High fraud risk` in 17.846 s with an exact supporting excerpt.

This is a small diagnostic holdout, not a claim of universal accuracy. Earlier frozen cohorts remain the larger independent benchmarks; their metrics are preserved in `data/evaluation/final/api-evaluation.json` and the phase reports.

## Backend and frontend validation

- Full automated suite: **214 passed** (`.venv\\Scripts\\python.exe -m pytest -q`, 28.69 s).
- Live backend: `http://127.0.0.1:8000/api/health` returned `{"status":"ok"}`.
- Live frontend: `http://127.0.0.1:8501/_stcore/health` returned `ok`.
- Real Edge/Playwright ATS investigation: `Supported by Public Evidence`, `Matching public vacancy`, 0 general-search queries because the structured Greenhouse endpoint was used, 70.724 s, zero browser errors.
- Screenshot: `data/evaluation/ats-browser/greenhouse-investigation.png`.

## Performance and remaining limits

Measured stage timings show the bottleneck is serial local Qwen inference on the laptop CPU, not ATS HTTP retrieval:

- Google replay: extraction 62.690 s, content 32.748 s, source 18.455 s; total 114.396 s.
- SpaceX replay: extraction 71.689 s, content 70.227 s, source 75.705 s; total 217.696 s.
- Hi-Tech online replay: extraction 52.736 s, content 29.236 s, source 23.613 s; total 105.873 s.

Structured ATS retrieval itself was sub-second to roughly 1.6 s in the prior live smoke, but local model calls still dominate an end-to-end investigation. The application remains sequential and local; no unsafe concurrency or accuracy-sacrificing timeout was introduced.

Remaining limitations are genuine: dynamic/anti-bot careers pages can be readable but unparseable; search providers can time out or rate-limit; the local employer registry is finite; recruiter identity cannot be proven from a genuine vacancy alone; and sparse OCR/input remains insufficient. Missing online evidence is never treated as proof of fraud.

## Final readiness assessment

**PASS WITH DOCUMENTED LIMITATIONS.** The confirmed software defects found in this investigation were fixed and regression-tested. The live application now distinguishes offline mode, unavailable/partial public evidence, matching public vacancies and recruiter-identity uncertainty. It does not claim that every arbitrary vacancy can be authenticated, and the measured Qwen CPU latency remains the main practical limitation.

## 13 December 2026 saved-report schema compatibility incident

### Reproduction

The saved case `6b4c3bfa-6228-4b6e-bbc9-345cce77d0ee` (`JS-6B4C3BFA`, Creative Technologist) was opened through Case Files in the live Edge frontend. Expanding **Extracted job details** reproduced the visible `KeyError: 'contact_information'` at `frontend/extraction_view.py`.

The persisted extraction payload contains `company_name`, `job_title`, `job_id`, `location`, `salary`, `currency`, `employment_type`, `responsibilities`, `qualifications`, `contact_email`, `contact_phone`, `application_urls` and `claimed_employer_domain`. It does not contain `contact_information`.

### Root cause

`contact_information` is a valid field in `SourceResult.comparisons` for vacancy evidence comparison, but it is not a field in the backend `JobInformation` extraction schema. The frontend extraction field list incorrectly mixed those two contracts. The model and API behaved correctly; the exception was caused by frontend schema drift.

### Resolution

- Removed `contact_information` from the extraction view's canonical field list.
- Added `extraction_rows()` as a compatibility boundary. Missing optional keys in older saved reports now render **Unavailable in this saved report**; present-but-empty values render **Not provided in the advertisement**.
- Supporting evidence uses a safe fallback label for unknown historical fields instead of failing.
- Audited source evidence rendering and guarded optional online/page/comparison collections and statuses where older payloads can omit them.
- Added `tests/test_frontend_schema.py`, including an explicit equality check between frontend extraction fields and `backend.job_extraction.JobInformation`, legacy missing-field coverage, and an unknown-evidence-key rendering test.

### Final runtime validation

- Full suite after the fix: **217 passed** in 21.08 seconds.
- JS-6B4C3BFA: all ten report expanders opened in Edge (missing evidence, explanation, extracted details, fraud indicators, official source, search activity, public sources, domain checks, evidence comparison and supporting text).
- Result: no `KeyError`, no Streamlit exception and no API failure.
- Screenshot: `data/evaluation/root-cause/js-6b4c3bfa-final.png`.
- Five saved reports (JS-6B4C3BFA, SpaceX, Google, Hi-Tech Lubricants and Virtual Achievers) were opened through Case Files after the fix; each rendered its report without a `KeyError` or exception. The repeated navigation test observed only Streamlit's non-fatal startup resource 404s, not application/API failures.

## 13 December 2026 documented recruitment-scam image validation

### Reproduction and evidence

The saved image investigation associated with the reported failure was replayed from its persisted reviewed text. The actual text sent to the local pipeline was:

```text
Vacancy in all
cto
Part-time & Full-time available
Select your hours and days of work
Earn �420 - �760 P/W
...
E-mail Erinna for more info:
erinna@deloitteltd.com
```

The archived text contained no explicit employer name. The image therefore supplied a material identity clue (the logo) that English Tesseract did not transcribe. Qwen correctly copied the literal title `cto`, recovered the part-time employment type and mailbox, and left the employer null rather than inventing one. Before this fix, offline Qwen analysis returned **Low observed risk**, zero indicators, and an abstaining assessment; online discovery queried only `cto`/`cto jobs`, retrieved generic CTO pages, and did not reach the documented warning.

The public reference was fetched directly and independently from [WA ScamNet's documented Deloitte impersonation warning](https://scamnet.wa.gov.au/scamnet/Scam_types-Jobs__Investment-Jobs__Employment-Fake_recruitment_advertisements_claim_to_be_Deloitte.htm). The page states that fraudsters impersonated the employer in work-from-home recruitment advertisements and used a stolen identity. It is a scam report, not a vacancy listing, so it cannot authenticate a sender or vacancy.

### Root causes

1. The image/OCR path preserved the unrecognized logo as no text. This was an extraction limitation, not a hallucinated employer.
2. Discovery queries were built only from extracted company, role and location. With no company and the title `cto`, the search space was generic and did not include the non-personal contact-domain clue or fraud-report terms.
3. The content engine is deliberately text-grounded. The advertisement did not explicitly request a fee, credentials, purchase or secrecy, so zero content indicators and low observed content risk were technically correct.
4. The first audit replay was served by an older backend process: its source stage was `0.0 s` and `online.status=not_performed` even though the submitted request contained explicit online consent. After the current launcher restarted the backend, the same image-review request ran bounded discovery. The regression test now protects the explicit-consent/no-URL contract; stale services remain an operational deployment hazard rather than evidence of a model failure.

### General corrections

- Discovery now adds bounded, non-personal contact-domain queries such as `deloitteltd.com "fake recruitment"`, `deloitteltd.com recruitment scam`, and the normalized domain clue `deloitte "fake recruitment"`. It never sends the mailbox local-part.
- Retrieved authoritative pages are checked for explicit scam/fraud language and a concrete employer/domain clue. A generic scam advice page cannot match. A matching report is recorded as `documented_scam_source_id` with a verbatim supporting excerpt.
- The deterministic decision layer records `documented_scam_report` and returns **High fraud risk** only when that external evidence match is present. Content risk remains separate and can remain **Low observed risk**; vacancy authenticity and recruiter identity remain unverified.
- Salary extraction now accepts grounded `Earn ...` ranges, including OCR replacement characters, without guessing the currency. The saved text therefore recovers the salary range while leaving currency null when the image did not identify it reliably.
- Optional online source fields remain backward-compatible with historical test fixtures and saved reports.

### Actual post-fix executions

| Execution | Result |
|---|---|
| Tesseract `/api/media/image` on official ScamNet poster (`ad2.jpg`) | `readable`, 77.8 mean confidence, 0.436 s; 78.1 confidence and 1.078 s on retry; mailbox recovered, stylized logo still missed |
| Offline saved-text replay | Qwen extraction: title `cto`, employment `Part-time`, mailbox recovered, salary range recovered, employer null; content risk low/insufficient depending OCR completeness; no fabricated employer |
| Online saved-text replay with explicit consent (live API audit) | Search receipts included `deloitteltd.com "fake recruitment"`, `deloitte "fake recruitment"`; WA ScamNet was retrieved as `web-5`; decision **High fraud risk**, rule `documented_recruitment_scam_match`; recruiter and vacancy remained unverified |
| Real Streamlit/Edge image workflow | Offline and online image submissions completed in 16.086 s and 23.749 s; screenshots `data/evaluation/root-cause/deloitte/frontend-offline.png` and `frontend-online.png`; zero console errors and zero failed requests |
| Independent controls with actual Qwen | FTC deposit scam: High fraud risk / `advance_fee`; FTC training-equipment scam: High fraud risk / `recruiter_purchase`; genuine accounting vacancy: Low observed risk, no indicators, no false accusation |
| Regression suite | **220 passed** |

Full receipts are preserved under `data/evaluation/root-cause/deloitte/`, including `ad2-ocr-final-false.json`, `ad2-ocr-final-true.json`, `case-after-fix.json`, `independent-controls.json` and `browser-results.json`. Search-provider results are time-varying: one subsequent live run returned the official employer warnings but not the WA page, so the application correctly abstained rather than treating missing documented evidence as proof of fraud.

### Remaining limitations

Stylized logos and low-quality images can remain outside OCR's text channel; no visual model was added or substituted. A contact-domain clue is only a search lead, not proof of employer identity. Documented-scam matching requires a retrievable authoritative report with a concrete clue; when the provider times out or returns no such report, JobShield must remain conservative. These safeguards prevent the new path from accusing genuine advertisements merely because they mention a company or because a generic warning exists.
