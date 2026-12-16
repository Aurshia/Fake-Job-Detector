# Project status

## Final university project acceptance

The final title is **JobShield — A Local Multimodal AI Recruitment Fraud Investigation Assistant**. Checkpoint `7cf89a2` preserves the working tree before this assignment. The application uses the selected Qwen 2.5 3B Instruct, Tesseract, Whisper Tiny English, and Windows System.Speech. This assignment added bounded provider fallback, public-portal parsing and scoped provenance, separate evidence statuses, explicit API consent, indirect fraud rules, and complete-report validation before saving. Existing models and earlier reports were preserved.

Final evidence and measured limitations are recorded in the following documents. Earlier phase notes below remain historical snapshots.

- [Project report and architecture](FINAL_PROJECT_REPORT.md)
- [Real-world evaluation](FINAL_REAL_WORLD_EVALUATION.md)
- [Final acceptance](FINAL_ACCEPTANCE_TEST_REPORT.md)
- [Performance](FINAL_PERFORMANCE_REPORT.md)
- [Security and privacy](FINAL_SECURITY_REPORT.md)
- [Startup and demonstration](README.md)

## Phase 1 — Repository and environment

The working directory was empty and had no Git metadata. There was no existing functionality to migrate. The original attachment and latest requirements were consolidated in PROJECT_SPEC.md.

Executed `Get-ChildItem -Force`, `git status --short`, `py -0p` and `ollama list`. The installed Python was 3.14.3, Ollama listed the requested Qwen2.5 3B model, and Tesseract was absent from PATH and the usual Program Files location. No application tests existed.

`uv python install 3.11` installed Python 3.11.18, and `uv venv --python 3.11 .venv` created the local environment. The first CPU PyTorch selection failed to import with Windows DLL error 126. Pinning CPU PyTorch 2.7.1 resolved it on this machine. Dependencies were installed without CUDA.

## Phase 2 — Local API and Ollama

Uvicorn started on 127.0.0.1:8000. Pytest validated API-key rejection and model readiness reporting. The real Ollama model returned structured extraction for a fictional English advertisement. A direct schema-constrained explanation also succeeded. The first full verification explanation was discarded when it did not pass the pipeline checks.

## Phase 3 — Inputs

The automated suite passed invalid-input, upload-limit, OCR adapter, PDF extraction and private URL cases. OCR adapter coverage uses test fixtures. Windows reported cancellation when launching the verified UB Mannheim installer, and automatic command policy blocked a separate portable extraction attempt. Tesseract eng/urd execution remains pending. Direct public HTTPS retrieval succeeded against the FPSC. The initial Certifi-only TLS attempt failed on this machine. Using the OS trust store retained certificate and hostname verification and resolved the issue.

## Phase 4 — Information extraction

The automated language cases passed English, Urdu, Roman Urdu and mixed English/Urdu independently. The tests exercised conservative parsing, preservation of source text and rejection of ungrounded model fields.

The live smoke run detected English, Urdu and Roman Urdu separately, extracted employer and title fields with local Qwen, and returned a risk score of 35 on each fictional fee case. The English explanation passed validation. The Urdu and Roman Urdu explanations were unavailable, and the reports retained original text, rule matches and statuses. The UTF-8 artifact was written correctly. The original console print failed under Windows CP1252 and was corrected to emit JSON with escaped non-ASCII characters. See `data/evaluation/live-smoke.json`.

## Phase 5 — Public search and retrieval

The first restricted DDGS engine selection returned no results for the FPSC query. After changing to automatic backend selection, Python DDGS returned `https://www.fpsc.gov.pk/`, `https://apply.fpsc.gov.pk/` and a third-party jobs page. Python fetched the official homepage over HTTPS. Search and browser content remain live and may change.

Python also retrieved the 4-A/2026 consolidated public recruitment PDF from the FPSC on 4 December 2026 at 11:00:05 PKT. The initial 2 MiB shared limit rejected it. A separate 8 MiB public PDF cap allowed the same source to be retrieved without changing the HTML cap. The evidence checker matched case F.4-223/2026-R and Deputy Chief Investigator (Center), returning `OFFICIAL NOTICE MATCH` for the vacancy and `UNVERIFIED` for the recruiter.

The live employer-only report retrieved the FPSC homepage and public sources, ran CPU embedding ranking and local Qwen, and returned company `VERIFIED`, vacancy `UNVERIFIED` and risk 0. Two of six automated search queries failed. The failed calls did not add risk.

## Phase 6 — Company, vacancy and recruiter checks

The mocked regression cases passed for paper advertisements, expired/removed listings, unindexed listings, newly published listings, private referrals and employer impersonation. Company verification remained separate from vacancy status, and missing online vacancy evidence added zero risk. Private employer verification requires independently configured domains. Registry coverage depends on accessible structured legal records. There is no RDAP integration or automated salary benchmark.

## Phase 7 — Multilingual embeddings

The actual Hugging Face model was downloaded and cached. `python -m scripts.live_smoke --components-only` generated real CPU similarities against an English example.

| Input language | Title cosine | Description cosine |
| --- | ---: | ---: |
| English (identical comparison) | 1.0000 | 1.0000 |
| Urdu | 0.9400 | 0.9282 |
| Roman Urdu | 0.3529 | 0.2484 |

These are three demonstration comparisons and do not characterize general language performance.

## Phase 8 — Risk, grounded analysis and reporting

Pytest passed fee and impersonation scoring, permanent abstention under missing evidence, evidence-ID rejection and safe Urdu HTML output. Reports include original text and independently calculated statuses. The score is heuristic. The baseline evaluation below indicates low fraud recall on this dataset.

## Phase 9 — History

Pytest passed opt-in save, authenticated lookup, listing, delete and missing-report responses in isolated SQLite databases.

## Phase 10 — Streamlit

Streamlit started at 127.0.0.1:8501. Streamlit AppTest reported zero exceptions and showed the FastAPI connection, local Ollama tag and saved report count.

## Phase 11 — Regression

`python -m pytest -q` passed 26 deterministic cases at the first core checkpoint and 29 after adding official notice, expiration and ATS coverage. The initial ATS test found a false-positive lookalike signal on an official application link. The condition was corrected and regression checks passed. The suite also exercised validation, private-address rejection, mixed DNS responses, internet failure, language detection, OCR/PDF handling, official matches, no-result abstention, impersonation, model unavailability and persistence.

## Phase 12 — Evaluation and documentation

The public EMSCAD archive downloaded from Kaggle and the CSV was imported locally. `python -m scripts.evaluate data/evaluation/fake_job_postings.csv --without-llm --output data/evaluation/baselines` ran on 12,939 development and 4,314 held-out examples, including 211 held-out fraud cases. Exact repeated text representations were removed. The development-selected baseline threshold was 25.

| Method | Held-out accuracy | Fraud precision | Fraud recall | Fraud F1 |
| --- | ---: | ---: | ---: | ---: |
| Majority | 95.109% | 0% | 0% | 0% |
| Rules | 95.063% | 25% | 0.474% | 0.930% |

The rule baseline produced 4,100 true negatives, 3 false positives, 210 false negatives and 1 true positive. Full results and the offline accuracy chart are in `data/evaluation/baselines/`. These results cover text-only academic data and cannot establish live verification accuracy.

`python -m scripts.evaluate data/evaluation/fake_job_postings.csv --test-limit 6 --output data/evaluation/pilot` completed all four methods on six held-out examples, one of which was fraudulent. Majority and rules each correctly classified 5/6 overall and missed the fraud case. Qwen and combined each classified five examples, got two correct, made three false positives and abstained on the sole positive case. Each had 83.3% coverage and 33.3% accuracy when abstentions counted as incorrect. Qwen averaged 36.26 seconds per example during a run that overlapped another local smoke test. This very small pilot checks the pipeline only and does not estimate population performance.

## Digital Detective redesign

- Rebuilt Workspace, New Investigation, Case Files and Methodology in Streamlit. Implemented the local fingerprint identity and seven additional original SVGs, editorial grid, accessible native navigation, responsive investigator desk, case stamps and evidence trail, and shared print styling for English and Urdu dossiers.
- Added optional NDJSON streaming to the existing text and URL endpoints. The same verification pipeline reports completed stages. Offline search is skipped, and comparison is skipped when no public evidence was retrieved. The standard JSON responses remain available.
- Expanded real model status to distinguish a missing Tesseract executable, an unsuccessful language probe, and incomplete language packs. The live check found Qwen available and multilingual MiniLM cached. Tesseract was missing, so the image preview worked but OCR correctly surfaced its dependency error. Windows setup and verification commands are in README.md.
- Ran `python -m pytest -q` with 32 passing tests. The added cases cover offline streaming events, a URL error without a completed report event, and OCR readiness distinctions.
- Drove navigation through the Streamlit agent API and reviewed Microsoft Edge screenshots at 1440 px and 390 px. All four main pages were reachable at 390 px with no horizontal overflow. Keyboard focus reached a native control. Measured text and background contrast for the main branded combinations and the verdict stamps.
- In an isolated review database, submitted a fictional Urdu advertisement through the live backend, saw four completed and two skipped offline stages, downloaded the RTL dossier, and confirmed case search, open and delete actions. The fee rule yielded a suspicious result with a risk index of 35. The backend did not return a grounded AI conclusion for that case, and the dossier surfaced the warning. No saved case from the review was written to the user's production archive.

## Verification accuracy and URL-first investigation

### Audit and reproduction

The pre-change suite passed all 32 tests. A controlled online case submitted `Research analyst. Prepare market forecasts. Apply at https://jobs.example.org/roles/123` with no company name and no model response. The pipeline received the text, returned a null application URL, called search zero times, fetched zero sources and returned `UNVERIFIED`. The failure was missing investigation activity. The abstention itself was appropriate.

The old parser only examined the application link when Qwen or a labeled field populated it. The retrieval service scheduled only explicitly submitted URLs and gated all search queries on a company name. The direct URL API fetched before the pipeline and lost the distinction between the pasted input and fetched page text. HTTP and validation exceptions produced silent unsuccessful evidence records. Reasoning could receive low-quality pages because it took the highest few available scores without a relevance gate.

### Implementation

- `backend/extraction.py` and `backend/analysis.py` combine deterministic extraction with grounded semantic fields. They preserve unknowns, normalize embedded links and handle common English, Urdu and Roman Urdu prose formats.
- `backend/retrieval.py` fetches embedded and submitted links first through the existing public-address and redirect checks. It records final URLs, observed successful redirect chains, structured vacancy and organization leads, and retrieval outcomes. Bounded searches adapt to candidate names, titles, references, domains and safe occupational phrases. The service distinguishes ATS listings, job boards, agencies, authoritative sources and unverified pages.
- `backend/relevance.py` and `backend/pipeline.py` select passages for CPU multilingual embeddings and combine them with lexical and credibility signals. Irrelevant results remain visible in retrieval records. Up to three applicable sources go to the local verdict explanation. Webpage claims and semantic similarity alone cannot authenticate a job.
- `backend/main.py`, `backend/schemas.py` and the dossier retain the public URL as the submitted input, preserve offline and streaming behavior, and report employer existence, employer identity, website, recruiter and vacancy independently. Public retrieval failures remain visible without adding risk solely for unavailable evidence.
- `backend/diagnostics.py`, `backend/models.py` and the optional dossier panel expose search queries, timings, source and comparison diagnostics, schema retries, fallbacks, and decision reasons. The trace filters recognized contacts, credentials, secrets and URL parameters. The normal dossier still retains submitted text and source references. The Streamlit agent API verified that the diagnostic toggle reached the live backend and displayed the trace.

### Live retrieval and model observations

On 4 December 2026, a public Greenhouse page returned a readable vacancy title but no JobPosting JSON-LD. The first live pass fetched the page but did not identify the employer. After adding an ATS title fallback, the same page produced a Built Technologies lead and four real searches. Two searches returned no results. Only the original listing was selected for Qwen. The listing's MiniLM title similarity was 0.8410 and description similarity was 0.5726. No independent authorization was established, so the verdict stayed unverified with a risk score of zero. The run took 34.442 seconds, including 12.742 seconds for comparison in a process with a cold embedding load. [Public ATS listing](https://job-boards.greenhouse.io/getbuilt/jobs/4749545005)

The initial multilingual local smoke run returned schema-valid Qwen output but the pipeline retrieved only 3 of 9 expected company, title and location fields. No explanation passed the grounding checks in that run. All three controlled verdicts were as expected. MiniLM scores against a related English description versus an unrelated example were 1.0000 vs 0.0095 in English, 0.9282 vs 0.0493 in Urdu, and 0.2484 vs approximately 0 in Roman Urdu. These are demonstration comparisons rather than a representative language benchmark. Ollama reported 2,340,883,004 model bytes loaded and zero VRAM bytes.

After adding conservative prose extraction and making the empty citation requirement explicit, a repeat run on the same three samples matched 9 of 9 expected fields and accepted all three explanations. All three verdicts remained as expected. The extraction and explanation model calls each returned valid JSON on the first attempt. The complete English, Urdu and Roman Urdu reports took 23.470, 44.462 and 27.795 seconds respectively. The matched inputs were reused for this smoke comparison, so it does not estimate general extraction accuracy or isolate Qwen's contribution. See `data/evaluation/accuracy-local-final.json`.

`scripts/accuracy_smoke.py` reproduces the local and optional public smoke runs. Raw experiment outputs are under `data/evaluation/`. No larger local model was installed or evaluated. Remaining gaps include restricted employer-domain corroboration, weak Roman Urdu similarity, selective coverage of unstructured fields, and JavaScript-only portals without accessible HTML or metadata.

### Regression and held-out classification

`.venv/Scripts/python.exe -m pytest -q` passed 51 tests after implementation. New end-to-end fixtures cover URL-first order, URL-only input, ATS authorization, a third-party platform, an impersonating domain, failed and timed-out requests, irrelevant results, privacy-safe diagnostics, structured response retries, common unstructured language patterns and the image adapter. The backend and frontend responded on their usual local ports after restarting the backend.

The rules-only EMSCAD evaluation reproduced the original held-out confusion matrix of 4,100 true negatives, 3 false positives, 210 false negatives and 1 true positive on 4,314 cases. Recall was 0.474% and fraud F1 was 0.930%. The online verification changes therefore should not be presented as stronger fraud recall on this offline dataset. The run is in `data/evaluation/accuracy-baselines/metrics.json`.

## Phase 1 reset and reliable job extraction

- Initialized Git and created `backup/pre-phase-1-extraction` at commit `5ed4776` before implementation. The snapshot excludes the environment file, SQLite, model caches and evaluation data.
- The latest stored Microsoft case contained all 5,379 submitted characters in both original and analyzed text. The legacy extractor's replay sent 4,400 characters and received schema-valid JSON with null employer and job title. Missing fields were already null in the API report. The dossier displayed those nulls through its fallback labels. The job number was separated from its label by a line break. The saved paste contained neither an employer URL nor an application URL.
- The new standalone extractor uses the installed `qwen2.5:3b-instruct` and deterministic matching. The exact Microsoft replay recovered company Microsoft as inferred, title Security Customer Experience Engineer, ID 200066477, full-time status and supporting excerpts from the duties and qualifications sections. It returned an unknown location and domain and an empty application URL list. Two model requests covered the full text with a 240-character overlap. Both responses were valid JSON. Five unsupported or miscategorized candidates were discarded, including an office schedule proposed as a location. Total time was 95.688 seconds while other local tests were also running.
- The first 22-case live benchmark had 285/286 field matches, 64/64 expected present fields recovered, 23 model attempts and no JSON or schema failures. The long-tail case recovered metadata past the old cutoff but incorrectly included background about the team under responsibilities. A field-context check was added and tested.
- The complete live rerun on the final code matched 286/286 fields across 22 cases, including 64/64 expected present values. It completed 23 model requests with zero JSON errors, zero schema errors and no failed cases. Median case time was 7.136 seconds. The per-field results and raw model output are in `data/evaluation/phase1-benchmark-final.json`.
- Added the authenticated `POST /api/extract` route and an extraction view in the current Investigation Desk. A live API check with the installed model returned 401 without a key and 200 with a key. It preserved the role, company, job ID, and the complete URL with repeated query keys and fragment. The successful request took 7.148 seconds. Automated coverage confirms the extraction endpoint does not invoke legacy verification, public retrieval or storage.
- The Streamlit agent API opened the new form. Microsoft Edge submitted a live case and rendered the expected employer, role, job ID, exact application URL and supporting quotes. The page had no horizontal overflow at 390 px.
- `.venv/Scripts/python.exe -m pytest -q` passed 80 tests, including legacy compatibility and the new extraction tests. `git diff --check` passed.

See [Phase 1 extraction](docs/PHASE_1_EXTRACTION.md) for commands and output artifacts. The original verification implementation remains in the repository. The current text workflow runs Phase 1 only.

## Independent Phase 1 audit

The audit passed the Phase 1 gate on 4 December 2026. After fixing six development failures, the frozen 24-ad holdout matched 312/312 fields and 76/76 expected present fields. No unsupported final fields, unexpected populated critical fields, JSON errors or schema errors were observed. Average local model call time was 12.799 seconds across 25 attempts. All 91 automated tests passed.

Live HTTP tests verified authentication, response validation, exact URL preservation, the oversized metadata regression, and visible partial or failed results during an isolated Ollama outage. Edge passed the Workspace workflow with zero console errors or failed requests. Opening the Investigation Desk directly still produces two non-blocking Streamlit startup 404s before the successful connection. The environment also reports an extra leaf package dependency conflict outside the exercised extraction path.

[Complete Phase 1 audit, inputs, expected and actual results](PHASE_1_TEST_REPORT.md)

## Phase 2 content risk assessment

The final independent Phase 1 gate passed on 4 December 2026. The 30-case extraction holdout scored 385/390 overall and 156/160 for present fields, with zero unexpected populated critical fields. The saved live browser and serial timing checks passed. Source hashes matched before Phase 2 work.

The Investigation Desk now calls the local content-risk endpoint for ten indicator categories. It displays severity, certainty, detection method and exact supporting text. It keeps vacancy authenticity unverified and preserves the separate extraction action.

On the frozen 35-case live holdout, the hybrid detected 17 of 19 confirmed indicators with zero false positives. Precision was 100%, recall 89.47% and F1 94.44%. The rules-only comparison had the same scores. Qwen supplied an additional fee indicator on the separate development set. It did not recover the two indirect holdout indicators. Median hybrid assessment time was 4.368 seconds.

Playwright passed the three live risk cases and the original Microsoft extraction regression. The live FastAPI checks and all 118 automated tests passed. [Phase 2 report and evidence](PHASE_2_TEST_REPORT.md)

## Phase 3 limited official source verification

Added the authenticated `POST /api/verify-source` route and the **Check official source** action. The registry covers 13 sourced employers. The action retrieves one public URL and compares available vacancy evidence. Employer, application URL, contact email domain and vacancy findings remain separate.

The initial 23-case controlled holdout scored 78/79 hybrid and 69/79 deterministic. A section-boundary fix recovered the contaminated responsibilities case. The 12-case independent follow-up scored 45/46 hybrid and 40/46 deterministic. All 12 follow-up vacancy statuses were correct. The hybrid’s mean comparison time was 5.166 seconds per follow-up case.

Live retrieval matched Amazon and Unilever vacancies. Apple’s removed posting and the Meezan Bank careers homepage yielded verification unavailable. Playwright confirmed the source information rendered alongside the existing actions, and all 147 automated tests passed. [Phase 3 report and evidence](PHASE_3_TEST_REPORT.md)

## Phase 4 unified investigation

The Investigation Desk now offers **Investigate Job** with stage progress, decision evidence, practical next steps and a unified JSON report. The authenticated API shares one Phase 1 extraction with source verification. The existing actions are available under **Advanced analysis**.

On 5 December 2026, all 33 controlled holdout assessments matched their expected labels, with zero false reassurances and zero incorrect High fraud risk assessments. The real Microsoft investigation took 178.255 seconds cold and 45.705 seconds warm. Live API, Playwright and Ollama outage checks passed, along with all 159 automated tests. Earlier frozen fixtures and reports were preserved. [Phase 4 report and evidence](PHASE_4_TEST_REPORT.md)

## Phase 5 text-system evaluation

The 55-scenario controlled benchmark matched 53 exact hybrid decision labels and passed all 705 hybrid evidence checks. Zero false reassurances and incorrect high-risk outcomes were observed. Both decision differences were abstentions. The hybrid recovered two source conflicts missed by deterministic comparison. Mean hybrid time was 20.734 seconds and sampled Ollama working set peaked at 2,279 MiB. The 159-test regression suite passed. [Phase 5 report](PHASE_5_TEST_REPORT.md)

## Phase 6 image investigation

English Tesseract OCR and OpenCV QR decoding now feed reviewed image text into the unified investigation. The 22-image benchmark recovered all three QR URLs. Playwright passed the poster, payment screenshot and unconfirmed QR workflows. All 163 automated tests passed. [Phase 6 report](PHASE_6_TEST_REPORT.md)

## Phase 7 audio investigation

Whisper Tiny English runs locally with CTranslate2 CPU INT8. In 17 synthetic audio cases, the worker accepted 15 recordings and rejected both unsupported inputs. Word error rate was 10.48%, critical phrase recognition was 19/21 and confirmed indicator agreement was 13/15. The live API and browser verified the authorized upload, transcript correction, timestamps and grounded fee finding. All 166 automated tests passed. [Phase 7 report](PHASE_7_TEST_REPORT.md)

## Phase 8 spoken reports and final integration

Windows speech synthesis rendered the validated report in a browser-tested WAV player. The unified desk offers Text, Image and Audio, and the registry now includes 16 records. The Windows launcher passed its service and dependency checks. Four final live text browser cases and the spoken recruiter-message workflow passed. The complete suite passed 178/178 tests. [Phase 8 report](PHASE_8_TEST_REPORT.md) · [Final project report](FINAL_PROJECT_REPORT.md)

## Final integrated validation

The final serial API evaluation completed 55 primary cases plus supplemental and ATS follow-up cohorts using actual local Qwen inference and public retrieval. The public holdout recovered 165/165 scored fields and 152/152 expected present fields, matched 18/37 publisher vacancies, produced zero fabricated missing fields, and recorded zero false high-risk accusations on the applicable public set. The current expanded regression suite passes **204 tests**. Microsoft Edge passed desktop and 390 px mobile checks, four text investigations, the original Virtual Achievers screenshot, image preview and QR confirmation, authorized audio with correction and spoken playback, and Case Files save, search, filter, export, reinvestigation, restart persistence, and deletion. The final status is **PASS WITH DOCUMENTED LIMITATIONS**. See [final acceptance](FINAL_ACCEPTANCE_TEST_REPORT.md), [real-world evaluation](FINAL_REAL_WORLD_EVALUATION.md), [performance](FINAL_PERFORMANCE_REPORT.md), and [security](FINAL_SECURITY_REPORT.md).

## 12 December 2026 verification-pipeline improvement

The frozen evaluation was reviewed across all 60 saved case traces rather than by tuning one employer. Of 28 generic `Unverified` assessments, an automated trace classifier found 12 retrieval failures (HTTP/access or unreadable pages), 6 decision-logic cases where a validated public vacancy was not surfaced as an assessment, 1 readable-page parser miss and 9 cases with genuinely insufficient public information. Overlapping symptoms were recorded separately: 23 cases retrieved a page without a parsed vacancy, 14 included inaccessible sources, 21 included provider timeouts and 6 had rejected semantic proposals.

The general fixes add domain-scoped and job-reference search variants, prioritize known careers hosts as retrieval seeds, treat readable employer identity as separate existence evidence without authorizing a vacancy, parse recruitment pages that have headings but no JobPosting metadata, and expose conservative assessments for employer support, incomplete public verification and unavailable online retrieval. Serious content indicators still take precedence. The default Qwen model, local-only retrieval, evidence coverage calculation and registry safeguards are unchanged.

A stratified live post-change run through the authenticated API used seven real frozen advertisements. Four matching public vacancies returned **Supported by Public Evidence**, the Microsoft employer-only case returned **Employer Verified - Vacancy Unconfirmed**, and two cases with no concrete warning signs returned **No Obvious Warning Signs - Verification Incomplete**. The two safeguard checks remained **Unverified** for a no-evidence case and **High fraud risk** for an explicit registration-fee request. The full regression suite passes **210 tests** after adding the readable-page and decision-state regressions. Live frontend execution produced `data/evaluation/root-cause/frontend-1-online.png`; API timings and search receipts are in `data/evaluation/verification-improvement-after.json`. [Verification improvement report](VERIFICATION_IMPROVEMENT_REPORT.md)

## 12 December 2026 root-cause investigation

The new private Microsoft `200070285` paste was not present in the repository or attachment files, so it was not represented as an exact replay. A 5,608-character regression built from the frozen Microsoft advert and the supplied fields was submitted through the current authenticated API and the real Edge frontend. The current path preserved Microsoft, Senior Technical Program Manager, job number 200070285, Redmond, Full-Time and salary. The supplied Microsoft URL returned a generic careers shell after redirect. Bounded discovery then retrieved a readable LinkedIn listing with equivalent title and location, producing **Supported by Public Evidence** while keeping official vacancy and recruiter identity unverified.

The investigation confirmed a real long-ad chunk-merge weakness that could discard fields when later chunks proposed a different grounded value. Candidate scoring now preserves the strongest whole-ad-supported value while retaining abstention on ties. Official Microsoft host recognition, discovery fallback after an empty supplied page, misleading “No page retrieved” dashboard wording, and conservative title/location normalization were also corrected. The full suite passes **207 tests**, including three new regression tests. [Root-cause and resolution report](ROOT_CAUSE_AND_RESOLUTION_REPORT.md)

## 13 December 2026 structured ATS retrieval

Added safe, public structured retrieval for Greenhouse, Lever, Ashby and SmartRecruiters, plus conservative Workday recognition with ordinary-page fallback. Direct usable ATS URLs bypass general search; each source records the platform, board/tenant ID, vacancy ID, endpoint and employer-provenance state. Vendor hosts are never treated as employer authorization without a registry scope or official careers-link chain. The unified decision now reports **Supported by Public Evidence** when a matching structured vacancy is found but the submitted advertisement is too short for a complete content-risk assessment, while preserving the limitation and recruiter-identity abstention.

Live receipts: `data/evaluation/ats-live-smoke.json`. Browser receipt and screenshot: `data/evaluation/ats-browser/result.json` and `data/evaluation/ats-browser/greenhouse-investigation.png`. The complete regression suite passes **213 tests**.

## 13 December 2026 independent root-cause validation and resolution

Created checkpoint `backup/root-cause-before-independent-validation-2026-12-13` before this investigation. Replayed the four saved investigations through the live authenticated API and preserved complete traces under `data/evaluation/root-cause/`. The Hi-Tech case was confirmed to have been saved in explicit offline mode; the same OCR text with online consent returned a matching public vacancy and `Supported by Public Evidence`. The Google replay found official Careers pages but could not parse one active vacancy, so it correctly returned `Employer Verified - Vacancy Unconfirmed`. The SpaceX replay retrieved the Greenhouse vacancy and returned `Supported by Public Evidence` after semantic comparison completed; its older saved `Unverified` trace had unavailable local comparison.

The independent post-fix holdout froze three live ATS vacancies and three controlled fraud/injection cases before inference. A general employer-context extractor now grounds names in prose (`At ...`, `About ...`, including section-label prefixes) for unlabelled Lever/Ashby postings, and the purchase rule recognizes designated/approved suppliers. The unreachable supplied-URL discovery path has a regression test. Final observed ATS matching was 3/3; explicit fee/purchase indicators were 2/2; the injection control was not trusted. Exact receipts are in `data/evaluation/root-cause/independent-holdout.json`, `ashby-final.json` and `purchase-final.json`.

The full suite passes **214 tests**. The current launcher serves the backend on `http://127.0.0.1:8000` and Streamlit frontend on `http://127.0.0.1:8501`; live health checks and the real Edge ATS smoke passed with zero browser errors. The final diagnosis, traces, measured latency and remaining external limitations are documented in [FINAL_ROOT_CAUSE_AND_RESOLUTION_REPORT.md](FINAL_ROOT_CAUSE_AND_RESOLUTION_REPORT.md).

## 13 December 2026 saved-report schema compatibility fix

Manual acceptance reproduced `KeyError: 'contact_information'` while expanding Extracted job details for saved case `JS-6B4C3BFA` (Creative Technologist). The backend extraction schema correctly omits that key: `contact_information` belongs only to source-vacancy comparisons, but the frontend extraction field list had mixed the two contracts. The extraction view now derives display rows from the canonical `JobInformation` fields, reports missing legacy optional keys as **Unavailable in this saved report**, and safely labels unknown historical evidence. Source-view optional collections and statuses were also audited and guarded.

Added `tests/test_frontend_schema.py` with backend/frontend field-contract, legacy missing-field and unknown-evidence regressions. The complete suite passes **217 tests**. Edge opened all ten report expanders for JS-6B4C3BFA with no KeyError, exception or API failure; the final screenshot is `data/evaluation/root-cause/js-6b4c3bfa-final.png`. Five saved cases were opened through Case Files successfully. Details are in [FINAL_ROOT_CAUSE_AND_RESOLUTION_REPORT.md](FINAL_ROOT_CAUSE_AND_RESOLUTION_REPORT.md).

## 13 December 2026 documented recruitment-scam image validation

Replayed the saved image text that produced `cto`, Low observed risk, zero indicators and 0% evidence coverage. The employer was absent from the OCR text, so Qwen correctly left it null; Tesseract recovered the mailbox and job wording but not the stylized logo. The original online path queried only the generic role and returned no useful warning evidence.

Added bounded non-personal contact-domain scam-report queries, authoritative-source matching with concrete employer/domain clues and verbatim report excerpts, and a separate `documented_scam_report` decision finding. A successful live audit retrieved the WA ScamNet report, returned **High fraud risk** under `documented_recruitment_scam_match`, and kept vacancy authenticity and recruiter identity unverified. The content-risk field remains text-grounded and separate. Added OCR salary-range recovery for grounded `Earn ...` text without guessing a missing currency.

Actual Tesseract image API timings were 0.436 s baseline and 1.078 s retry. Real Edge image workflows completed in 16.086 s offline and 23.749 s online with zero console errors or failed requests; screenshots are `data/evaluation/root-cause/deloitte/frontend-offline.png` and `frontend-online.png`. Independent actual-Qwen controls detected the FTC deposit and equipment/training scams and did not accuse the genuine accounting vacancy. The complete regression suite passes **220 tests**. Receipts and search traces are under `data/evaluation/root-cause/deloitte/`; the detailed diagnosis is in [FINAL_ROOT_CAUSE_AND_RESOLUTION_REPORT.md](FINAL_ROOT_CAUSE_AND_RESOLUTION_REPORT.md).
## 13 December 2026 OCR reliability improvement

Replayed the recorded Virtual Achievers browser image and its poster-only crop through the authenticated image endpoint. The full capture contained dashboard/social-media chrome and the crop still contained low-confidence symbol corruption; after the quality-gate fix both are reported as **limited**, with warnings requiring text review. The exact new poster supplied in the latest request was not present in the workspace, Downloads or attachment cache, so it could not be replayed verbatim.

The OCR path now evaluates bounded raw, CLAHE, adaptive-threshold and background-removal variants, chooses a readable candidate before comparing token scores, detects browser/social chrome, exposes quality reasons/score, and preserves the existing QR path. Limited image input remains unable to receive a reassuring investigation assessment. On a frozen 20-image independent holdout, enhanced Tesseract improved CER from 14.92% to 8.66%, WER from 28.12% to 20.43%, and critical-field recovery from 88/120 to 94/120; mean OCR time was 5.90 seconds. EasyOCR measured 20.42% CER, 37.58% WER, 69/120 fields and about 590 MiB RSS. PaddleOCR could not initialize on this Windows environment (`WinError 127` while loading the Torch DLL chain). Tesseract therefore remains the production engine with stronger preprocessing and conservative quality assessment. The full suite passes **223 tests**. See [FINAL_OCR_IMPROVEMENT_REPORT.md](FINAL_OCR_IMPROVEMENT_REPORT.md).
## 13 December 2026 Builders OCR revalidation

The exact `Screenshot (561).png` Builders poster was found in the user profile. The live backend was initially stale and returned the old corrupted full-frame output; it was restarted from the current checkout and the running API then used `colour line segmentation`. A colour-aware row OCR pass now separates large text over photographic backgrounds before recognition. Against an independent transcription, previous Tesseract recovered 0/4 critical fields (86.72% CER); the current hybrid recovered the title, qualifications, closing date and email (4/4, 4.69% CER, 8.11% WER). EasyOCR recovered 2/4 and had 63.89% WER on the same image.

The actual Streamlit/Edge workflow recovered the same fields with no console errors or failed requests. The 20-image holdout remains 94/120 critical fields with enhanced Tesseract, now averaging 2.69 seconds because line segmentation runs only when full-frame output is incomplete. The complete regression suite passes **224 tests**; detailed receipts and screenshots are in `data/evaluation/root-cause/builders-*`. See [FINAL_OCR_IMPROVEMENT_REPORT.md](FINAL_OCR_IMPROVEMENT_REPORT.md).

## 13 December 2026 documented recruitment warning retrieval and fraud evaluation

Replayed the Builders poster after OCR improvement. The previous online path had no employer clue, searched only generic role/Gmail terms, and rejected the official Builders blog because documented-warning matching accepted government hosts only. The general correction derives bounded employer clues from an employer-like mailbox without sending the full address, follows public warning-index links, validates official employer provenance, requires an ad-specific warning clue, and selects the relevant recruitment-fraud excerpt. The live no-URL API and Edge workflow now return **High fraud risk** under `documented_recruitment_scam_match` while keeping vacancy and recruiter identity unverified. Browser errors and failed requests were zero; screenshot: `data/evaluation/root-cause/builders-browser-investigation.png`.

The independent manifest freezes 60 EMSCAD records (30 dataset-labelled fraudulent and 30 genuine) before actual sequential Qwen inference. All 60 content-only outputs were **Low observed risk** with no confirmed indicator: this is 0/30 recall against the historical dataset label, but also 0 false positives and demonstrates that dataset fraud labels often lack observable text evidence. It is reported as a limitation, not relabelled as success. The 35-case observable-cue holdout remains the separate 17/19, 0-FP, 89.47% recall result. Focused fraud tests passed 15/15 and the complete suite passes **231/231**. Details and receipts are in [FINAL_FRAUD_DETECTION_EVALUATION.md](FINAL_FRAUD_DETECTION_EVALUATION.md) and `data/evaluation/fraud-detection/`.

## 14 December 2026 fraud-model architecture reassessment

The installed Qwen 2.5 3B, Qwen 3.5 4B and Qwen 3 8B models were compared on a separate ten-case fraud holdout excluded from the earlier 16-case model-selection subset. Raw model-only recall was 11.1%, 77.8% and 88.9% respectively; Qwen 3 had four raw false positives, while Qwen 3.5 had none. Exact evidence validation plus the existing rules recovered all nine labeled positive categories for each model on this small holdout, so model-only recall and validated production recall are reported separately.

The production path now supports explicit model roles: Qwen 2.5 3B for extraction and Qwen 3.5 4B for contextual fraud analysis/source comparison, with sequential Ollama model unloading and thinking disabled for routine Qwen 3 JSON. A live hybrid smoke used the actual API and returned High fraud risk for both an explicit-fee control and the Builders documented-warning case; receipts are in `data/evaluation/model-comparison/hybrid-runtime-smoke.json`. Qwen 3 8B remains installed but is not the default because of higher RAM and false-positive costs. Role tests passed; the later classifier integration brings the complete suite to **233/233**. See [MODEL_COMPARISON_REPORT.md](MODEL_COMPARISON_REPORT.md) and [FINAL_FRAUD_DETECTION_EVALUATION.md](FINAL_FRAUD_DETECTION_EVALUATION.md).

## 15 December 2026 full EMSCAD classifier evaluation

Completed a leakage-resistant full-corpus benchmark on 17,095 deduplicated advertisements. The final grouped 3,419-row holdout measured TF-IDF logistic regression at 78.71% F1, Linear SVM at 79.65% F1 (80.36% recall, 1.11% FPR), and a CPU-sized random forest at 55.19% F1. The SVM is integrated as a non-calibrated advisory `learned_signal`; it cannot override deterministic quote validation, Qwen contextual analysis, vacancy authenticity or abstention safeguards. Full details: [FRAUD_CLASSIFIER_TRAINING_REPORT.md](FRAUD_CLASSIFIER_TRAINING_REPORT.md) and [FINAL_HYBRID_ARCHITECTURE_REPORT.md](FINAL_HYBRID_ARCHITECTURE_REPORT.md).

The installed multilingual embedding model was attempted on the full corpus but stopped after measured local CPU throughput made a complete three-split run impractical; DistilBERT was unavailable as a trusted local checkpoint. No unsupported metrics or cloud inference were used. Targeted classifier regressions pass (4/4), and the complete suite passes **233/233**.

## 15 December 2026 evidence-aware fraud fusion

Confirmed and corrected two restrictions: the SVM was previously metadata-only, and contextual Qwen proposals outside strict deterministic categories were rejected. Added grounded contextual concerns for reshipping, fake data entry/remote work, task schemes, fake checks, impersonation, unsolicited recruitment, compensation/workload mismatch and suspicious transfers. Exact quotes, negation, warning exclusions and prompt-injection blocking remain enforced. The SVM now contributes only to conservative Suspicious/further-verification routing alongside grounded concerns; it cannot create a confirmed fraud accusation.

The independent 12-case holdout achieved 100% precision/recall for contextual screening and final fusion with zero genuine false positives. The historical 60-record EMSCAD replay produced 29/30 SVM signals on labelled fraud and 7 genuine signals, but is explicitly in-sample because the classifier trained on the same CSV. The complete suite passes **238/238**; detailed traces and limitations are in [FINAL_FRAUD_FUSION_REPORT.md](FINAL_FRAUD_FUSION_REPORT.md).

## 16 December 2026 dashboard icon regression correction

Manual acceptance reproduced a frontend-only `KeyError: 'search'` after a
completed investigation. The contextual-concerns metric referenced a glyph
missing from `frontend/investigation_dashboard.py`'s icon registry. Added the
search glyph, audited all dashboard icon call sites, and added a logged neutral
fallback for unknown icon names without catching report/model errors. Added
regressions for all nine assessment statuses, icon coverage and unknown-icon
handling.

Live Edge validation after restarting the launcher rendered text, the original
Concentrix image, and audio reports. Text and image Save Case (including
duplicate-save prevention), audio Save Case, and Listen to Report were
exercised. Screenshots and the raw Concentrix response are under
`data/evaluation/frontend-regression/`. The Concentrix response remained a
conservative no-obvious-warning/verification-incomplete result with no
grounded fraud indicator; this UI fix did not change fraud decisions. The
complete suite passes **249/249** tests. One transient Streamlit media-resource
request was logged while replacing the spoken audio element; the final player
rendered and this limitation remains documented.

## 16 December 2026 targeted production fraud-detection repair

Independent replay of the retained Concentrix poster confirmed four separate
causes of the missed result: SVM-positive/Qwen-zero disagreement had no explicit
screening route, sparse OCR text could reach a reassuring low-risk branch, the
standalone poster heading was not extracted, and no employer/role scam-warning
queries were issued without a contact or URL. The raw Qwen response was `{}`.

The repair adds grounded multi-excerpt contextual validation, semantic concern
deduplication, a bounded disagreement retry, meaningful sufficiency gating,
general standalone-heading extraction, and bounded employer/role scam-warning
discovery. It preserves abstention and never treats the classifier as proof of
fraud. The corrected authenticated API retrieved the official Concentrix scam
warning, accepted one grounded `fake_data_entry` concern, and returned **High
fraud risk** under `documented_recruitment_scam_match` while keeping vacancy and
recruiter identity unverified. The live Edge run using the original Concentrix
image rendered the dashboard, contextual concerns, Save Case and Listen to
Report with zero console errors or failed requests; receipt and screenshot are
under `data/evaluation/frontend-regression/concentrix_browser.json` and
`concentrix-repair.png`.

The complete regression suite passes **258 tests**. A separate 40-case
ground-truth-locked EMSCAD-derived evaluation is executed sequentially through
the production `investigation.decide()` function by
`scripts/evaluate_detection_repair.py`; its final metrics and limitations are
recorded in [FINAL_DETECTION_REPAIR_REPORT.md](FINAL_DETECTION_REPAIR_REPORT.md).
The completed run measured production precision **1.000**, recall **0.450**,
F1 **0.621**, zero genuine false positives, 0.775 abstention and 73.282 s mean
inference time. The advisory statistical signal alone reached 0.950 recall with
zero false positives but is never presented as a fraud verdict. JSON validation
failures were zero; 17 grounded concerns were accepted and 13 proposals were
rejected by evidence validation.

## 16 December 2026 SpaceX ATS provenance and supplied-URL repair

Replayed the real Greenhouse listing for **Aerodynamics Engineer (Starship)**
through the authenticated API and the running Edge/Streamlit frontend. The
previous 233.4-second result had an unverified employer and reported a missing
application channel because the separately supplied URL was not distinguished
from an advertised link. Structured ATS retrieval also returned early, so no
independent corporate careers provenance was attempted.

The repair continues after Greenhouse/Lever/Ashby retrieval with bounded,
employer-derived corporate-careers searches. A candidate must be HTTPS,
non-ATS, careers-oriented and independently name the claimed employer; a tenant
slug alone cannot confirm provenance. A supplied URL with no extracted
application link is now reported as `user_supplied_verification_url` and stays
unconfirmed. The live SpaceX trace found `https://www.spacex.com/careers`,
confirmed `spacex.com` provenance, and returned **Supported by Public Evidence**,
**Official vacancy matched**, and **67% (4/6)** evidence checks. Recruiter
identity and mailbox authenticity remain unverified. The corrected API trace
took **182.855 s** (extraction 63.323 s, content 73.547 s, source 45.979 s);
the latest browser receipt took 230.517 s with zero console errors and zero failed
requests. Receipts and screenshot are in `data/evaluation/space-x/`, and the
full details are in [SPACEX_VERIFICATION_REPAIR_REPORT.md](SPACEX_VERIFICATION_REPAIR_REPORT.md).

Regression coverage includes unknown employers across Greenhouse, Lever and
Ashby, tenant-only rejection, supplied-URL channel semantics, and the
structured-seed continuation path. The complete suite passes **264/264** tests.
