# JobShield root-cause and resolution report

Date: 12 December 2026

## Scope and reproducibility boundary

The repository contains the earlier Microsoft regression (`200066477`) and its complete 5,379-character input. The new private submission (`200070285`) and the screenshots mentioned in the debugging brief were not present in the repository, Downloads, or the attachment directory. I therefore did not claim to reproduce that private text verbatim. I built a 5,608-character Microsoft-shaped regression from the frozen Microsoft advert, replacing the advertised fields stated in the brief, and marked the distinction in the execution artifacts.

The live services were started on 6 December 2026 while the current source had later edits. I stopped those processes and relaunched the current repository with `scripts/start-jobshield.ps1` before the browser validation.

## Confirmed issues

### 1. Legacy and current paths were not equivalent

The historical Phase 1 receipt shows the legacy extractor sent only 4,400 of 5,379 characters to its model wrapper. Its valid JSON response contained `company: null` and `title: null`, while the old report displayed those nulls as “Employer unknown” and “Untitled vacancy”. This was not an Ollama JSON failure. The legacy path and the current unified `/api/investigate` path are different implementations.

The current unified path received all 5,608 fixture characters. Its two actual Qwen extraction responses were valid JSON. The first returned `Microsoft`, `Senior Technical Program Manager`, and the Redmond location. The second proposed `Purge` and `Technical Support Engineer`, which were rejected as unsupported competing context. The final extraction retained the grounded Microsoft values.

Evidence: `data/evaluation/phase1-microsoft-legacy.json`, `data/evaluation/root-cause/repro-online.json`, and `data/evaluation/root-cause/frontend-2-online.png`.

The final current-code screenshots are [offline](data/evaluation/root-cause/frontend-1-offline.png) and [online](data/evaluation/root-cause/frontend-1-online.png). The online screenshot visibly shows **Matching public vacancy**, **Public evidence**, and **Recruiter authenticity · Unverified**.

### 2. Chunk conflicts could erase a correctly extracted field

The extraction merge previously discarded a field whenever more than one chunk produced a different candidate. This was a real architectural weakness for long, unstructured adverts. A later chunk can mention a team, product, or another role even when an earlier chunk contains the advertised title and employer.

The fix ranks only source-grounded candidates using whole-ad occurrence support and field-context cues. Ties still abstain. No value is invented and no company-specific answer is hardcoded. The new regression `test_chunk_conflicts_keep_the_strongest_grounded_employer_and_title` reproduces the disagreement and verifies that the strongest grounded values survive.

Responsible code: `backend/job_extraction.py`, `candidate_score()` and the final candidate merge.

### 3. The supplied Microsoft URL did not contain a readable vacancy

Actual protected HTTP checks returned status 200 for the supplied Microsoft-shaped URL, but it redirected to `https://apply.careers.microsoft.com/careers`. The response was a JavaScript careers shell and did not establish one vacancy. The older `careers.microsoft.com/us/en/job/...` form returned Microsoft’s 404 page. This is why a positive vacancy match would have been fabricated if the system had trusted the URL alone.

After adding the observed `jobs.careers.microsoft.com` host to the Microsoft registry, the selected URL is correctly classified as an official Microsoft host. The URL itself remains non-vacancy evidence because it redirects to the generic careers shell. The same online run can still use a separate public listing when it is retrieved and validated, without upgrading that listing to an official Microsoft vacancy.

Responsible code: `config/company_registry.json`, `backend/source_verification.py`, and `frontend/investigation_dashboard.py`.

### 4. Empty supplied pages stopped discovery

When an explicitly supplied URL was recognized as official, the previous source logic fetched only that URL. If it was a generic shell or an unparsed page, bounded discovery did not run. The source stage now falls back to the existing bounded discovery mechanism after an empty or unparsed supplied page when online investigation was explicitly enabled. Security validation, provider limits, and evidence grounding are unchanged.

Responsible code: `backend/source_verification.py`. Regression: `test_online_consent_falls_back_to_discovery_after_empty_supplied_page`.

### 5. The UI wording hid retrieved-but-unmatched evidence

The report dashboard previously rendered **No page retrieved** whenever `source.page` was empty, even when online discovery had read official employer pages and recorded source receipts. The corrected wording distinguishes “URL checked; no matching vacancy”, search failure, no relevant result, and unreadable candidate pages.

Responsible code: `frontend/investigation_dashboard.py`.

## Actual execution trace

The current fixture was submitted through the authenticated audit API and through Microsoft Edge.

| Run | Input | Extraction | Source result | Wall time |
| --- | --- | --- | --- | ---: |
| Offline API | 5,608 characters, source retrieval disabled | Microsoft, Senior Technical Program Manager, 200070285, Redmond, Full-Time, salary recovered | Retrieval intentionally skipped | 165.662 s cold |
| Online API | Same input and supplied URL | Same fields recovered | Official host checked, generic careers shell read, LinkedIn public vacancy matched; official vacancy remains unverified | 128.768 s |
| Offline Edge | Same input | Same fields displayed in report export | Unverified, retrieval skipped | 128.551 s |
| Online Edge | Same input | Same fields displayed in report export | Supported by Public Evidence, matching LinkedIn vacancy; recruiter and official vacancy remain unverified | 122.275 s |

The actual online queries included:

1. `"Microsoft" Senior Technical Program Manager Redmond Washington United States`
2. `"Microsoft" official careers`
3. `"Microsoft" "Senior Technical Program Manager" Redmond Washington United States`
4. `Microsoft Corporation senior technical program manager jobs`
5. `"Microsoft" recruitment website`

Bing returned generic Microsoft careers pages, several blocked Built In pages, and a readable LinkedIn listing titled “Senior Technical Program Manager - AI Transformation at Microsoft — Redmond, WA”. The supplied job identifier was not present on the LinkedIn page, so it was accepted only as **Matching public vacancy**, not as the official vacancy. The comparison engine received the page and accepted equivalent title and location relations after the conservative normalization fix. The final assessment was **Supported by Public Evidence**, while recruiter identity, application channel, and official vacancy authenticity remained unverified.

The local model receipts show two extraction calls and two content-risk calls. No source-comparison model call was made because no readable matching vacancy reached the comparison stage. This is evidence that the remaining Microsoft verification failure is retrieval/page availability, not an absent Qwen input.

## Generalization evidence

The existing independent public holdout contains 37 real publisher cards processed through the actual authenticated API and local Qwen pipeline. A 15-ad subset consisting of 10 National Jobs Portal postings and 5 public job-board postings was selected as a separate cross-employer generalization cohort: 55/55 scored fields matched, 50/50 expected-present fields matched, and 15/15 publisher vacancies were matched. The broader 37-ad cohort scored 165/165 fields, 152/152 present fields, and 18/37 vacancy matches.

These figures are preserved prior evaluation receipts, not re-labelled after this fix. The ATS cohort remains the known limitation: only 3/22 primary Greenhouse feed vacancies matched because many pages were readable but lacked a parser-recognizable vacancy layout. The result is abstention, not a fabricated positive.

## Performance profile

For the online API replay, measured stages were 44.443 s extraction, 14.313 s content analysis, 69.637 s source retrieval and comparison, and effectively zero time for deterministic decision and explanation. The first offline run included cold model work and took 165.662 s. The final browser replays took 128.551 s offline and 122.275 s online. The dominant cost is serial CPU Qwen inference, with two extraction chunks and two content chunks. Public retrieval and semantic comparison added approximately 69.6 s in the final online API replay. The changes do not reduce context, bypass validation, or run concurrent heavy inference.

## Tests and modified files

The full suite now passes **207 tests**. Three new regressions cover chunk-conflict preservation, discovery fallback after an empty official page, and conservative title/location normalization.

Modified files for this debugging task:

- `backend/job_extraction.py`
- `backend/source_verification.py`
- `config/company_registry.json`
- `frontend/investigation_dashboard.py`
- `tests/test_phase1_extraction.py`
- `tests/test_final_acceptance.py`
- `scripts/root_cause_repro.py`
- `scripts/root_cause_browser.py`
- `ROOT_CAUSE_AND_RESOLUTION_REPORT.md`
- `PROJECT_STATUS.md`

Artifacts are under `data/evaluation/root-cause/`, including the API traces, redacted model receipts, browser exports, and screenshots.

## Remaining limitations

- The private `200070285` submission text was unavailable, so the exact user paste cannot be byte-for-byte replayed.
- The Microsoft URL currently redirects to a generic JavaScript careers shell. No vacancy match is asserted without readable, job-specific evidence.
- Search providers may return generic or blocked pages. Missing or inaccessible evidence remains Unverified and is never treated as fraud.
- Long CPU investigations remain slow. The local Qwen model is retained because the measured extraction and grounding behavior remains appropriate for this laptop.
- Greenhouse and other JavaScript-heavy ATS layouts still need additional host-scoped parsing.

## Final readiness assessment

The confirmed extraction-loss and source-status problems are corrected and covered by regression tests. The actual supplied Microsoft-shaped workflow now preserves the employer, title, job number, location and salary, reaches online discovery when enabled, records the URL redirect and search activity, and distinguishes a matching public vacancy from an official vacancy. The application is ready for further real-user testing, but not for claiming universal vacancy authentication.
