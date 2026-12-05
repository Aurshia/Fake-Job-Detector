# Project status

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

