# JobShield Phase 3 test report

**Phase 3 status — complete.** All 147 automated tests and the live FastAPI and Playwright audits passed. The post-fix independent holdout matched all 12 expected vacancy statuses and 17 of 18 evidence-field expectations.

## Architecture and scope

The Investigation Desk offers a third action, **Check official source**. It calls the local, API-key-protected `POST /api/verify-source` endpoint with the advertisement and an optional `job_url`. Extraction and content risk retain their existing actions and result exports. The verification result includes the claimed employer, employer domain, advertised application URLs, selected source, contact email domain, vacancy status and limitations.

1. Phase 1 extracts the job fields from the submitted text. The registry resolves employer names through sourced aliases. Domain checks compare canonical IDNA hostnames and a documented tenant path. The original application URL, query parameters and fragment stay in the report. A lookalike or a known domain belonging to another employer produces a conflict. An unfamiliar domain remains unknown.
2. Source verification retrieves the URL explicitly entered by the user or the single application URL extracted from the text. When several URLs are present, the user selects one by entering it. The service makes bounded HTTP requests, validates every destination, connects to a validated public address and preserves TLS hostname validation. It reads HTML or plain text. The process uses no browser automation, search, linked-page crawl, authentication or access bypass in production retrieval.
3. The parser reads a single `JobPosting` record or identifiable visible vacancy text and retains the original URL, final URL, redirect trail, retrieval time and excerpts. Closed or expired evidence cannot confirm an active opening. A nearby careers homepage or list of jobs cannot establish the requested vacancy. [JobPosting schema](https://schema.org/JobPosting)
4. Exact identifiers and registered employer names are compared deterministically. Qwen compares remaining evidence pairs. A semantic finding must cite text present on both sides, and a proposed conflict must pass the explicit contradiction checks. Matches require a verifiable HTTPS source chain and sufficient agreement about the vacancy. Website provenance, the advertised application link and the recruiter email remain independent findings.

The evaluator ran on Windows with the Core i7-8665U, 16 GB RAM, Python 3.11.18 and the existing CPU-hosted `qwen2.5:3b-instruct` model. Phase 1 and Phase 2 holdout file hashes were rechecked against their respective frozen reports.

## Registry sources

Thirteen employers have locally recorded names, aliases, exact hosts, source URLs and verification dates. The Workday entry covers the Unilever experienced-professionals tenant linked from Unilever’s Pakistan careers site. A shared platform hostname alone cannot confer authority. The registry records the HBL careers host and unconfirmed partner email domains as unavailable. [Frozen company registry](config/company_registry.json)

| Employer | Evidence recorded |
| --- | --- |
| Microsoft Corporation | [Corporate site](https://www.microsoft.com/en-us) and [Microsoft Careers](https://careers.microsoft.com/v2/global/en/home.html), which references the application host |
| Google LLC | [Google Careers](https://www.google.com/about/careers/applications/) |
| Apple Inc. | [Apple Careers](https://www.apple.com/careers/us/) and [Apple Jobs](https://jobs.apple.com/) |
| Amazon.com, Inc. | [Amazon Careers](https://www.amazon.jobs/en/) and [official vacancy identifying Amazon.com Services LLC](https://www.amazon.jobs/en/jobs/10583973/software-development-engineer) |
| International Business Machines Corporation | [IBM Careers](https://www.ibm.com/careers), which links to the IBM recruiting host |
| Cloudflare, Inc. | [Cloudflare Careers](https://www.cloudflare.com/careers/) and [open positions](https://www.cloudflare.com/careers/jobs/) |
| Datadog, Inc. | [Corporate site](https://www.datadoghq.com/) and [Datadog Careers](https://www.datadoghq.com/careers/) |
| Engro Corporation Limited | [Engro’s recruitment instructions](https://www.engro.com/ur/join-us) |
| Habib Bank Limited | [HBL annual report, corporate information](https://www.hbl.com/assets/documents/HBL_Annual_Report_2025.pdf#page=6) |
| Systems Limited | [Corporate site](https://www.systemsltd.com/) and [careers](https://www.systemsltd.com/careers) |
| Unilever PLC | [Unilever Global](https://www.unilever.com/) and [Pakistan careers](https://careers.unilever.com/en/pakistan) with a link to the Workday tenant |
| Nestlé S.A. | [Nestlé Global Careers](https://www.nestle.com/jobs) and [Nestlé Pakistan Careers](https://www.nestle.pk/jobs) |
| Meezan Bank Limited | [Meezan Bank Careers](https://www.meezanbank.com/careers) |

## Evaluation design

The controlled cases inject a single fixture response at the HTTP boundary. The real parser and comparison engine process the fixture. Phase 1 fields are manually specified in these cases to isolate comparison performance. The hybrid uses real Ollama inference. Six comparison fields plus application instructions are graded when the fixture defines an expectation. Other checks cover URL and email relationships and the vacancy status. The total counts include both types of check. Fixture URLs with employer names and synthetic job paths were never requested on the network.

The seven-case development set and the 23-case initial holdout were defined before inference. A follow-up holdout of 12 additional advertisements was frozen before testing the parser correction. The original holdout was rerun as a regression. Each run checked its recorded dataset hash and took source hashes before and after inference. [Development inputs](data/samples/phase3_development.jsonl) · [Initial holdout inputs](data/samples/phase3_holdout.jsonl) · [Follow-up holdout inputs](data/samples/phase3_followup_holdout.jsonl)

## Controlled results

| Dataset and mode | All checks | Evidence fields | Semantic fields | Vacancy status | Exact cases | Mean engine time |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Development, deterministic | 22/25 | 7/9 | 1/3 | 6/7 | 5/7 | 0.018 s |
| Development, hybrid | 25/25 | 9/9 | 3/3 | 7/7 | 7/7 | 3.556 s |
| Initial holdout, deterministic | 69/79 | 16/23 | 4/11 | 20/23 | 16/23 | 0.014 s |
| Initial holdout, hybrid | 78/79 | 22/23 | 10/11 | 23/23 | 22/23 | 5.134 s |
| Follow-up holdout, deterministic | 40/46 | 14/18 | 2/6 | 10/12 | 8/12 | 0.013 s |
| Follow-up holdout, hybrid | 45/46 | 17/18 | 5/6 | 12/12 | 11/12 | 5.166 s |
| Original holdout regression, deterministic | 72/79 | 19/23 | 7/11 | 20/23 | 19/23 | 0.011 s |
| Original holdout regression, hybrid | 78/79 | 22/23 | 10/11 | 23/23 | 22/23 | 2.450 s |

The initial holdout’s H13 responsibilities excerpt incorrectly included the application URL and hiring-process notes. The engine now prefers Phase 1’s extracted responsibilities and qualifications and ends a fallback section at application and contact field labels. H13 passed on replay. H16 matched on the first run, then Qwen proposed an unsupported conflict about two paraphrases on replay. The engine left the relation inconclusive and the vacancy status stayed correct. [First holdout receipt](data/evaluation/phase3-initial-holdout.json) · [Post-fix regression receipt](data/evaluation/phase3-holdout-regression.json)

The follow-up holdout reached **94.44% evidence-field accuracy** and **97.83% overall**, compared with 77.78% and 86.96% for deterministic matching. Qwen supplied three accepted findings in five calls. It identified the optional-versus-mandatory diploma conflict, the exclusive portal-versus-email conflict, and equivalent training duties despite embedded instructions in the source fixture. It incorrectly proposed a conflict between Friday reporting and end-of-week reporting in F01. The contradiction guard rejected it and left the field inconclusive. All 12 vacancy statuses were correct. [Follow-up receipt with raw model output](data/evaluation/phase3-followup-holdout.json)

### Actual model output

In F02 the local model returned the finding below. The quoted text was present on both sides and the qualification requirement explicitly conflicted. It changed the vacancy comparison to Conflicting vacancy information for that fixture. [Raw model response and decision](data/evaluation/phase3-followup-holdout.json)

```json
{
  "findings": [
    {
      "field": "qualifications",
      "relation": "conflict",
      "ad_excerpt": "A technical diploma is optional for this position.",
      "source_excerpt": "Applicants must hold a technical diploma."
    }
  ]
}
```

Deterministic matching stayed at a few milliseconds per warm case. Mean time was 12.39 seconds across the five follow-up cases that invoked Qwen. Across all 12 follow-up cases, including those that only needed deterministic comparisons, mean hybrid time was 5.166 seconds. The controlled results exclude public retrieval and Phase 1 extraction latency.

## Live API and browser results

| Public source | Observed result | Page retrieval | Total API time |
| --- | --- | ---: | ---: |
| [Amazon Software Development Engineer](https://www.amazon.jobs/en/jobs/10601162/software-development-engineer) | Official vacancy matched. Visible title, employer, job ID 10601162 and Bellevue location were readable. The page lists Bellevue twice with different casing. | 1.875 s | 13.749 s |
| [Unilever Tax & Treasury Manager](https://careers.unilever.com/en/job/colombo/tax-and-treasury-manager-foods-sri-lanka/34155/103820727648) | Official vacancy matched. `JobPosting` metadata returned title, employer, ID R-1190986 and Colombo, Sri Lanka. | 3.036 s | 10.980 s |
| [Apple Software Development Engineer](https://jobs.apple.com/en-us/details/200669112/software-development-engineer?team=APPST) | Verification unavailable. The page displayed a role-not-available notice. | 5.048 s | 12.732 s |
| [Meezan Bank Careers](https://www.meezanbank.com/careers) | Verification unavailable. The official page advertised general careers information. It had no evidence for the selected vacancy. | 0.664 s | 8.975 s |

All four authenticated requests returned HTTP 200 from the local API. Missing and invalid API keys returned 401. Blank text, an oversized URL and an unsupported search option returned 422. Live inputs used the actual Phase 1 extractor. The four cases required no additional model comparison because the relevant fields already matched exactly or no vacancy was available. An exploratory fetch of a separate Unilever listing returned HTTP 404. [Live request and response receipt](data/evaluation/phase3-live-integration.json) · [Unilever listing tested during preflight](https://careers.unilever.com/en/job/kuala-lumpur/financial-accountant/34155/103524473824)

The Streamlit agent API opened Workspace, Investigation Desk, Case Files and Methodology. Playwright matched the displayed Amazon outcome and job ID to the exported API payload. The browser submission took 9.861 seconds. Extraction still ran independently for the same advertisement, and changing the advertisement cleared the old verification when the content-risk action ran. The browser check passed at 390 px with zero console errors, uncaught exceptions or failed requests. The first browser test checked button visibility before navigation finished. Waiting for the new page’s controls fixed the test. [Playwright screenshot](data/evaluation/phase3-screenshots/official-vacancy.png)

Pytest passed **147/147**, including the 118 existing tests and 29 additional cases. Controlled tests replace public responses, and selected unit tests replace the model response to exercise rejection and error paths. The live browser and API ran against the existing model and public sites.

## Remaining limitations

- The registry is small and requires manual source maintenance. Tenant, alias, partner email and hostname coverage varies by employer. IDNA checks preserve the canonical hostname, while lookalike hints cover a limited set of spelling edits and confusable characters.
- Ordinary HTTP depends on public access and readable vacancy text. Authentication, JavaScript, blocks, catalog pages, and removals may leave verification unavailable. A closed or expired vacancy can still have a relevant identifier.
- Semantically similar phrases sometimes remain inconclusive. Raw model proposals can be wrong even when the excerpts are exact. The independent samples are too small to characterize broader hiring markets.
- Recruiter identity and sender authenticity require separate evidence. A match against an official vacancy can coexist with an unrelated application link or email domain in the advertisement.

## Files changed

| File | Change |
| --- | --- |
| `config/company_registry.json`, `backend/source_registry.py` | Sourced registry, IDNA hostname and email checks, tenant scoping |
| `backend/retrieval.py`, `backend/vacancy_page.py` | Restricted HTML retrieval and structured or visible vacancy evidence |
| `backend/source_verification.py`, `backend/main.py` | Evidence comparison, verification states and authenticated local API |
| `frontend/app.py`, `frontend/source_view.py` | Source verification action, evidence display and export |
| `data/samples/phase3_*.jsonl`, `tests/test_phase3_sources.py` | Frozen fixtures and regression coverage |
| `scripts/phase3_evaluate.py`, `scripts/phase3_integration.py` | Controlled benchmark and live API/browser audit |
| `requirements.txt` | Declare the IDNA dependency already present in the environment |
| `README.md`, `PROJECT_STATUS.md`, `PHASE_3_TEST_REPORT.md` | Workflow, audit and measured results |

## Reproduction

```powershell
.venv/Scripts/python.exe -m pytest -q
.venv/Scripts/python.exe -m scripts.phase3_evaluate data/samples/phase3_followup_holdout.jsonl --sha256 189DD5C0D62738E833077DE123F1D2CB74F164FEA040914378A4607DC488A597 --output data/evaluation/phase3-followup-holdout.json
```

Start the local services in separate terminals and use the existing local `.env` and Ollama model.

```powershell
.venv/Scripts/python.exe -m uvicorn backend.main:app --host 127.0.0.1 --port 8766
```

```powershell
$env:JOBSHIELD_API_URL = 'http://127.0.0.1:8766'
.venv/Scripts/python.exe -m streamlit run frontend/app.py --server.address=127.0.0.1 --server.port=8765 --server.headless=true
```

```powershell
$env:PYTHONPATH = Join-Path $env:TEMP 'jobshield-browser-tools'
.venv/Scripts/python.exe -m scripts.phase3_integration
```

The live script uses Microsoft Edge and Playwright. The `PYTHONPATH` line selects the audit environment’s temporary Playwright installation. The public listings and their accessibility can change.
