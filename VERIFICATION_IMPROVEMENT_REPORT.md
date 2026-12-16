# Verification improvement report

Date: 12 December 2026  
Scope: online evidence discovery, retrieval, parsing, comparison and decision wording only. No new model, cloud API, OCR, speech or frontend redesign was added.

## Executive result

The previous `Unverified` label was not one failure mode. Analysis of the saved 60-case evaluation traces found 28 `Unverified` decisions. The largest internal issue was a decision gate that did not surface a validated public vacancy when no official employer-domain record was available. Retrieval and readable-page limitations were also common. The fixes below reduce that ambiguity without turning missing evidence into a positive authenticity claim.

The complete automated suite passes **210 tests**. A live, stratified post-change run through the real authenticated FastAPI service used seven frozen advertisements with the installed `qwen2.5:3b-instruct` model and live bounded search. Four matching public vacancies were reported as **Supported by Public Evidence**, the Microsoft employer-only case as **Employer Verified - Vacancy Unconfirmed**, and two no-match/low-risk cases as **No Obvious Warning Signs - Verification Incomplete**. A no-evidence control stayed **Unverified** and an explicit registration-fee control stayed **High fraud risk**.

This is a targeted improvement validation, not a claim that every online vacancy can be authenticated. A complete 60-case post-change online rerun was not completed because the real external retrieval suite takes many minutes and includes provider timeouts. The frozen pre-change results and every live post-change receipt are preserved below.

## Trace-based root-cause analysis

The classifier in `scripts/analyze_unverified.py` read the frozen API receipts and expected fields without changing the labels or expected answers.

| Primary category | Cases | Share of 28 | Evidence in traces |
| --- | ---: | ---: | --- |
| Website/access retrieval failure | 12 | 42.9% | Inaccessible HTTP pages and/or readable pages that yielded no vacancy record |
| Incorrect decision logic | 6 | 21.4% | `vacancy_status` was `Matching public vacancy`, but assessment remained `Unverified` |
| Incorrect webpage parsing | 1 | 3.6% | Readable LUMS recruitment page was marked `retrieved_unparsed` |
| Genuinely insufficient public information | 9 | 32.1% | No source or no qualifying vacancy evidence remained after bounded retrieval |

Overlapping observed symptoms were also counted, rather than guessed: 23 cases retrieved a page without a parsed vacancy, 14 included inaccessible sources, 21 included provider timeouts and 6 contained semantic proposals rejected by evidence-grounding validation. The retrieval symptom counts are not added to the mutually exclusive table because one case can exhibit several symptoms.

The frozen public cohort had 165/165 scored extraction fields correct, 18/37 matching public vacancies, 17 generic `Unverified` assessments and zero false high-risk accusations. The active public timing mean was 43.79 seconds. The ATS cohort had 3/22 matching vacancies and 15 generic `Unverified` assessments. These are the pre-change reference values from `data/evaluation/final/review.json`.

## Implemented changes

### Discovery and retrieval

- Added bounded domain-scoped queries for known careers hosts and advertised application hosts while retaining broad employer/title/location and job-reference queries.
- Prioritized careers hosts as seeds, followed by the employer homepage and search results. The existing public-address, HTTPS, redirect, credential and request-size safeguards remain active.
- Kept the existing Bing/`ddgs` search path and its bounded `auto` fallback. No new provider or cloud service was introduced.
- Preserved a separate discovery path after an explicitly supplied URL returns a generic shell, removed page or unparsed vacancy.

### Employer and vacancy evidence

- A readable public page naming the claimed employer now records employer-existence evidence even when that employer is not in the local registry. This does not make the host official, does not authorize an application mailbox and does not authenticate the vacancy.
- A public vacancy remains distinct from an official vacancy. Corporate homepages and careers landing pages are not treated as a specific vacancy.

### Webpage understanding

- Added a conservative readable-recruitment parser for pages with title-derived employer identity and responsibilities/qualification sections but no `JobPosting` JSON-LD.
- Existing structured metadata, visible HTML, ATS, National Jobs Portal, PDF and expired-posting handling remains unchanged.

### Decision wording

The decision engine still evaluates confirmed high-severity indicators and conflicts first. It now supports these evidence-based states in addition to the existing labels:

- `Employer Verified - Vacancy Unconfirmed`
- `No Obvious Warning Signs - Verification Incomplete`
- `Online Verification Unavailable`

These labels are not “genuine” or “safe” classifications. Evidence coverage is still computed only from validated checks and remains separate from content risk and recruiter identity.

## Actual live post-change run

Command used:

```powershell
.venv\Scripts\python.exe scripts/verification_improvement_eval.py --ids microsoft public-11 public-12 public-20 public-23 email-lums ats-followup-1 --output data/evaluation/verification-improvement-after.json
```

| Case | Actual assessment | Vacancy status | Coverage | Wall time |
| --- | --- | --- | ---: | ---: |
| microsoft | Employer Verified - Vacancy Unconfirmed | Unverified | 20% | 206.938 s |
| public-11 | Supported by Public Evidence | Matching public vacancy | 40% | 68.588 s |
| public-12 | Supported by Public Evidence | Matching public vacancy | 40% | 57.997 s |
| public-20 | No Obvious Warning Signs - Verification Incomplete | Unverified | 0% | 37.546 s |
| public-23 | Supported by Public Evidence | Matching public vacancy | 40% | 69.944 s |
| email-lums | No Obvious Warning Signs - Verification Incomplete | Unverified | 0% | 35.318 s |
| ats-followup-1 | Supported by Public Evidence | Matching public vacancy | 40% | 60.381 s |

The Microsoft live receipt recorded actual queries including:

- `"Microsoft" Security Customer Experience Engineer`
- `site:microsoft.com "Security Customer Experience Engineer"`
- `"Microsoft" official careers`
- `"Microsoft" "Security Customer Experience Engineer"`
- `Microsoft Corporation security customer experience engineer jobs`
- `"Microsoft" recruitment website`

The provider returned Microsoft careers landing pages, a Microsoft Research careers page, LinkedIn/Indeed result pages and recruiter-style pages. The careers pages were readable employer evidence but did not establish a specific vacancy. The report therefore did not claim a vacancy match. Public-board and Greenhouse receipts contain the retrieved URL, page title, parsed employer/title/location/job ID, comparison relations, and Qwen trace in `data/evaluation/verification-improvement-after.json`.

The live reports left unavailable fields null, retained the complete submitted advertisement, and preserved source excerpts. No fabricated critical field was observed in this run.

After the backend restart, the authenticated `/api/verify-source` endpoint also returned the extended comparison schema for the Greenhouse follow-up: `employment_type`, `salary` and `contact_information` were present as `missing` when the public page did not provide those fields. They were not promoted to matches by the model. This preserves the distinction between unavailable evidence and a verified comparison.

## Safeguard checks

The same real API path was run for two controls:

- `H14`: no public evidence and no concrete content warning -> `Unverified`.
- `H02`: explicit “pay a registration fee before your application can proceed” -> `High fraud risk`, confirmed `advance_fee` indicator with an exact excerpt.

This confirms that fewer generic labels did not remove the abstention or serious-content priority.

## Frontend and service validation

The backend was restarted with `scripts/start-jobshield.ps1` and health checks returned HTTP 200 at `http://127.0.0.1:8000/api/health` and `ok` at `http://127.0.0.1:8501/_stcore/health`. The real Microsoft online workflow was submitted through Playwright/Edge and downloaded the same report assessment. Screenshot:

- [frontend-1-online.png](data/evaluation/root-cause/frontend-1-online.png)

The screenshot was captured from the real Streamlit report page; the JSON downloaded by the browser is recorded in `data/evaluation/root-cause/browser.json`.

## Regression and modified files

Modified implementation files:

- `backend/online_evidence.py`
- `backend/source_verification.py`
- `backend/vacancy_page.py`
- `backend/investigation.py`
- `backend/report_summary.py`
- `frontend/extraction_view.py`
- `tests/test_core_verification.py`
- `scripts/analyze_unverified.py`
- `scripts/verification_improvement_eval.py`
- `PROJECT_STATUS.md`

Validation command and result:

```powershell
.venv\Scripts\python.exe -m pytest -q
# 210 passed
```

## Remaining limitations

- Bing/DDGS and public sites can time out, return HTTP 403/429, or expose only JavaScript shells. JobShield records these outcomes and does not bypass restrictions.
- No headless browser renderer was added to the backend. Rendering a page that requires JavaScript, authentication or CAPTCHA would add a heavyweight and unsafe retrieval path on this laptop; such pages remain explicitly incomplete.
- The local employer registry is still a source of official-domain provenance, but public employer-existence evidence no longer requires registry membership. Recruiter identity and sender authenticity remain unverified.
- Semantic comparison remains bounded and rejects unsupported model quotations. A missing or contradictory field cannot be upgraded by similarity alone.
- The post-change live sample is stratified, not a full rerun of all 60 online cases. The frozen full-cohort baseline remains the appropriate before measurement until a longer serial online run is scheduled.

## Final readiness assessment

**READY FOR INCREMENTAL USE WITH DOCUMENTED LIMITATIONS.** The pipeline now makes a general bounded effort across direct URLs, employer sources and public vacancy listings, and it communicates the difference between employer support, public corroboration, unavailable retrieval and true abstention. It does not guarantee vacancy authenticity and does not remove uncertainty safeguards.

## 13 December 2026 structured ATS retrieval improvement

The retrieval path now recognizes public Greenhouse, Lever, Ashby, SmartRecruiters and Workday URLs before general web discovery. Recognition is conservative: it only accepts the vendor host, a bounded board/tenant identifier and a bounded vacancy identifier. Query parameters remain on the submitted URL, while fragments and credential-bearing URLs continue to be rejected by the existing public-URL policy.

### Documented public interfaces and live availability

| Platform | Documented/public mechanism | Live result | Provenance implication |
| --- | --- | --- | --- |
| Greenhouse | `GET https://boards-api.greenhouse.io/v1/boards/{board_token}/jobs/{job_id}`; the official documentation states that Job Board API reads are public and may be rate-limited. | Reddit posting returned title, employer, location and 5,811 description characters in 0.948 s. | ATS host alone is not employer authorization; a registry partner or corporate careers link is required for confirmed association. |
| Lever | Public hosted-posting feed `https://api.lever.co/v0/postings/{site}/{posting}` documented by Lever’s career-site guidance. | Dun & Bradstreet posting returned title, location and 1,109 description characters in 1.552 s. The public response did not include an employer name, so the adapter leaves it null. | Board/site name is not treated as the employer. |
| Ashby | Public Job Postings API `GET https://api.ashbyhq.com/posting-api/job-board/{JOB_BOARD_NAME}?includeCompensation=true`. | Monte Carlo posting was found in the public board feed and returned title, location and 6,919 description characters in 0.597 s. | Public board match remains unconfirmed unless the employer’s official site links to that board or the registry scopes it. |
| SmartRecruiters | Public posting detail `GET https://api.smartrecruiters.com/v1/companies/{companyIdentifier}/postings/{postingId}`; token-protected private feeds are not attempted. | Bosch Group posting returned title, employer, location and 3,003 description characters in 0.771 s without credentials. | The adapter does not infer employer legitimacy from the vendor host. |
| Workday | Workday’s official REST APIs require a connected/authenticated tenant; no stable unauthenticated public vacancy API was found. | A `*.myworkdayjobs.com` URL is recognized and safely routed to ordinary public-page parsing (`public_page_fallback`). | Workday tenant/path association is confirmed only by an official careers link or an explicitly scoped registry partner. |

The exact live receipts are stored in [ats-live-smoke.json](data/evaluation/ats-live-smoke.json). The implementation is [structured_ats.py](backend/structured_ats.py), with recognition and normalization regressions in [test_structured_ats.py](tests/test_structured_ats.py). Official interface references used for this evaluation are [Greenhouse Job Board API](https://developers.greenhouse.io/job-board.html), [Lever career-site/Postings API guidance](https://help.lever.co/s/article/Lever-Career-Site-Options), [Ashby public Job Postings API](https://developers.ashbyhq.com/docs/public-job-posting-api), and [SmartRecruiters Posting API endpoints](https://developers.smartrecruiters.com/docs/endpoints). Workday’s developer documentation confirms tenant-connected API exploration and authenticated access requirements ([Workday REST API Explorer](https://developer.workday.com/rest-api-explorer/)).

### Provenance and decision changes

Every structured source now carries `platform`, `board_id`, `vacancy_id`, `structured_endpoint` and one of `confirmed_employer_associated`, `matching_third_party_vacancy`, `unconfirmed_recruitment_board` or `conflicting_or_impersonating`. A vendor URL by itself never becomes official. A direct link from an independently retrieved official careers page can establish the confirmed-association state; a scoped registry partner does the same. A matching vacancy without that chain remains a matching third-party vacancy. Conflicting employer names or a registry conflict are retained as an impersonation/conflict state.

When a structured vacancy match exists but the advertisement is too short for a complete content-risk assessment, the unified decision is now **Supported by Public Evidence** with a `corroborated_public_vacancy_content_incomplete` rule and an explicit content limitation. It is not converted to “genuine” or low observed risk. The existing abstention, high-risk precedence and recruiter-identity safeguards remain intact.

### Performance and integration validation

Direct Greenhouse, Lever, Ashby and SmartRecruiters URLs bypass broad search when their public structured response is usable. The live Reddit Greenhouse investigation produced zero search queries, 1.047 s structured discovery, a **27.296 s** total API wall time, a matching public vacancy, and `matching_third_party_vacancy` provenance. The backend retained a 0-query trace and the full structured source receipt. Repeated deterministic identity matches no longer trigger a redundant Qwen comparison call; the local model is reserved for partial or ambiguous fields.

The real Streamlit/Edge smoke test submitted the Reddit Greenhouse advertisement through the existing frontend, displayed **Supported by Public Evidence** and **Matching public vacancy**, produced no browser console/API errors, and captured [greenhouse-investigation.png](data/evaluation/ats-browser/greenhouse-investigation.png). The latest warm browser run took 69.777 s end to end; its machine-readable result is [result.json](data/evaluation/ats-browser/result.json). A separate authenticated backend run against the live Bosch SmartRecruiters posting returned the same partial-verification assessment, zero search queries, a 1.532 s structured discovery stage and the documented SmartRecruiters endpoint.

The five-platform live smoke cohort had 4/4 successful structured retrievals for Greenhouse, Lever, Ashby and SmartRecruiters; Workday intentionally recorded a public-page fallback because no unauthenticated tenant API was available. The two full backend investigations (Greenhouse and SmartRecruiters) both matched the public vacancy with zero avoidable `Unverified` outcomes, zero false reassurances and zero incorrect high-risk accusations. Their ATS tenants were correctly left as `matching_third_party_vacancy` because no independently retrieved corporate careers link or registry scope was supplied. This is a live smoke cohort, not a claim about every employer or tenant.

Regression and live checks:

```powershell
.venv\Scripts\python.exe -m pytest -q
# 213 passed
.venv\Scripts\python.exe -m scripts.ats_live_smoke
.venv\Scripts\python.exe -m scripts.ats_browser_smoke
```

The application remains local-only and does not submit applications, use API keys for public vacancy retrieval, bypass access controls or run simultaneous model requests. General search remains the fallback when no usable structured endpoint is available. The main remaining limitations are employer provenance for unregistered tenants, provider rate limits, JavaScript-only Workday pages, and the fact that a genuine public vacancy still cannot prove recruiter identity.
