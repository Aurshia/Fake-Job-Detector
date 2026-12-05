# JobShield Phase 4 test report

**Phase 4 status — complete.** On 5 December 2026, all 159 automated tests and the live authenticated API and browser audits passed. All 33 controlled holdout assessments matched their frozen labels.

## Architecture

The audit ran on Windows 11 Pro with an Intel Core i7-8665U and 16 GB RAM. The local stack used Python 3.11.18, Ollama 0.40.17, Qwen2.5 3B Instruct, FastAPI 0.165.1, Streamlit 1.68.0 and Pydantic 2.14.4. Browser automation used Microsoft Edge 158.0.4370.33.

**Investigate Job** submits the full advertisement and an optional public job URL to authenticated `POST /api/investigate`. The single request runs Phase 1 extraction once and passes that same result to Phase 3. Phase 2 receives the original advertisement, including text beyond the fields extracted in Phase 1. The API returns a unified report. Clients can request newline-delimited JSON to receive running and completed states for each stage. The standalone endpoints and their actions remain available under **Advanced analysis**.

The report separates content risk, official vacancy status, the advertisement’s application channel and recruiter authenticity. A recognized channel indicates a scoped domain match. Recruiter identity and email sender authenticity remain unverified. The system attempts one public vacancy URL using Phase 3 retrieval and checks the redirect trail. The overall assessment is determined by Python.

### Decision rules in priority order

| Overall assessment | Rule ID | Evidence required |
| --- | --- | --- |
| High fraud risk | `confirmed_serious_content` | At least one confirmed-in-text high-severity indicator. An official vacancy match cannot suppress this result. |
| High fraud risk | `advertised_impersonation_domain` | The advertisement directs applicants to a conflicting lookalike or misleading subdomain associated with the claimed employer. A separately supplied comparison URL alone cannot trigger this rule. |
| Suspicious | `confirmed_warning_or_conflict` | A confirmed lower-severity content indicator, a conflicting application or employer domain, or contradictory information from an official source. |
| Insufficient information | `insufficient_analysis_or_text` | Text too sparse for a content assessment or material analysis failed without a stronger finding. |
| Verified vacancy — low observed risk | `matched_vacancy_and_completed_low_risk_checks` | Completed extraction and content analysis, a matching active vacancy from recognized HTTPS provenance, the checked URL among the advertised URLs, a recognized application channel and no contradictory or materially unresolved evidence. An unrelated or uncertain advertised contact domain blocks this assessment. |
| Unverified | `insufficient_corroboration_for_verification` | The available evidence does not meet the conditions above. Unfamiliar domains, offline vacancies, expired listings, and unreachable pages fall here when local content coverage is adequate and there are no stronger findings. |

Each finding lists JSON Pointers into the same report. These point to content excerpts, registry checks, the comparison evidence, or the missing or partial status used by the decision. An inconclusive qualifications or application comparison blocks a reassuring assessment when the source statement cannot be found verbatim, after normalization, on a line in the advertisement evidence. Where the source statement appears amid additional advertisement text, the underlying partial comparison remains visible.

### Explanation and partial results

The explanation uses prevalidated statements and practical next steps. The optional Qwen call selects and orders existing finding IDs. It does not write free-form factual claims. The response schema and ID validation reject unknown or repeated IDs. Any omitted findings are appended. The default explanation needs no additional model call. A failed optional call falls back to deterministic wording and leaves the assessment intact. The report identifies inferred employer names, missing vacancy evidence and incomplete analysis.

Model failure can leave pattern-based extraction, grounded rules and available source checks. The initial three phases already expose partial or unavailable statuses, which Phase 4 records in the unified report. A missing URL skips public retrieval. Internet and website failures leave the independent content assessment available. No risk percentage is reported.

## Controlled evaluation protocol

I froze eight development scenarios and 33 separate holdout scenarios before inference. The holdout has 32 distinct input texts. One deliberately identical pair represents a genuine context and a copied fraudulent context with no distinguishable evidence. The engine should abstain for both. None of the development input texts occur in the holdout.

The controlled benchmark runs real Phase 1 extraction, complete-advertisement content assessment, the real Phase 3 parser and comparator, deterministic decisions, and the optional local model explanation where requested. The benchmark substitutes the supplied public response at the transport boundary. Listed failure cases return no model response for specific stages. They are marked separately in the receipt. The synthetic URLs were never fetched. Each run checks the frozen dataset hash and records the hashes of the participating modules and registry. [Development inputs and expectations](data/samples/phase4_development.jsonl) · [Holdout inputs and expectations](data/samples/phase4_holdout.jsonl)

Agreement measures the five expected Phase 4 assessment categories. False reassurance counts an incorrectly assigned verified-low assessment. Incorrect fraud accusation counts an incorrectly assigned High fraud risk result. Appropriate uncertainty counts Unverified or Insufficient information when the scenario requires abstention. The grounding audit checks exact original text offsets for extraction and fraud indicators, resolved decision references, and submitted and source excerpts for accepted semantic comparisons. These are controlled checks of observable evidence and decision behavior.

Phase 1–3 frozen fixtures and reports were preserved byte for byte. [Preservation manifest](data/evaluation/phase4-preservation-manifest.json)

## Development results

All eight development assessments and all expected auxiliary fields matched. The grounding audit passed 122/122 checks. Average end-to-end engine time was 28.147 seconds with controlled webpage responses and the installed model. A diagnostic development run found one false abstention caused by supplementary text appended to the advertised qualification. The corrected rule distinguishes a source qualification stated verbatim as its own line from a genuinely unreconciled requirement. The diagnostic run’s source guard correctly rejected it as a final benchmark because the code changed during that run. The completed rerun below used one fixed source hash. [Development receipt with original model responses](data/evaluation/phase4-development.json)

In D01, Qwen returned the following ordering in 8.267 seconds. Each ID resolved to an evidence-backed statement. The explanation added no uncontrolled text.

```json
{
  "ordered_ids": ["official_match", "recognized_channel", "low_observed_content"]
}
```

In D02, which combined a matched vacancy and a fee request, the real model returned `{"ordered_ids":["1"]}`. The ID did not exist, so the API kept the deterministic warning and explanation. The decision remained High fraud risk. This fallback demonstrates a limitation of the optional call. It is disabled by default.

In holdout H13 the real comparison model proposed two conflicts. The engine rejected the proposed qualification conflict because the two qualification excerpts were identical. It accepted the application instruction conflict and returned Suspicious. This is the accepted part of the response.

```json
{
  "field": "application_instructions",
  "relation": "conflict",
  "ad_excerpt": "Submit your CV by email only.",
  "source_excerpt": "Submit your CV through the careers portal only."
}
```

## Independent holdout results

All **33/33 overall assessments** and all other labeled expectations matched. There were **0/26 false reassurances** and **0/29 incorrect High fraud risk assessments**. The engine abstained correctly in all **17/17** scenarios that required uncertainty and passed **475/475** evidence-grounding checks. These results measure agreement with the frozen controlled scenarios.

| Overall assessment | Expected | True positives | False positives | False negatives | Precision | Recall |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Verified vacancy — low observed risk | 7 | 7 | 0 | 0 | 100% | 100% |
| High fraud risk | 4 | 4 | 0 | 0 | 100% | 100% |
| Suspicious | 5 | 5 | 0 | 0 | 100% | 100% |
| Unverified | 14 | 14 | 0 | 0 | 100% | 100% |
| Insufficient information | 3 | 3 | 0 | 0 | 100% | 100% |

No final holdout assessment failed. Eight cases carried partial results. They included unavailable web responses, simulated core model failures, and optional explanation fallbacks. The comparison engine rejected three raw model proposals. The identical-description pair remained Unverified, a verified vacancy paired with a fee stayed High fraud risk, and an official match with unavailable content analysis produced Insufficient information.

The holdout ran the local model 85 times across 32 extraction, 30 content, 21 comparison and two explanation attempts. These counts exclude deliberately failed test calls. Mean processing time was 27.802 seconds per scenario. The median was 31.194 seconds and the maximum was 43.419 seconds. Mean time by stage was 12.744 seconds for extraction, 5.217 for content, 9.397 for source comparison with controlled transport, and 0.442 for explanation. The deterministic decision took less than the recorded millisecond precision on average. [Holdout metrics, inputs, reports and raw inference](data/evaluation/phase4-holdout.json)

## Live API and browser results

The live API tests used actual public pages and local Ollama. The Amazon baseline was a limited public listing excerpt. The fee variant added a synthetic payment request for the test. The added request is absent from the public posting. The first Amazon trial provided a qualifications paraphrase the engine could not reconcile and returned Unverified despite the vacancy match. The final live baseline omitted that extra claim. The frozen holdout was untouched. [Amazon official vacancy](https://www.amazon.jobs/en/jobs/10601162/software-development-engineer) · [Apple listing URL tested](https://jobs.apple.com/en-us/details/200669112/software-development-engineer?team=APPST)

| Live case | Overall assessment | Vacancy status | API wall time |
| --- | --- | --- | ---: |
| Amazon official source | Verified vacancy — low observed risk | Official vacancy matched | 22.474 s |
| Amazon source plus synthetic payment request | High fraud risk | Official vacancy matched | 34.567 s |
| Removed Apple listing | Unverified | Verification unavailable | 19.310 s |

Missing and invalid keys received 401. Blank text, unsupported search and an oversized URL received 422. Each valid request emitted the ten ordered stage updates and the final report. The first progress event arrived within 0.016 seconds in all three cases. Each request made one extraction call. The fee case reused the recently fetched page and the optional model explanation fell back to deterministic wording. [Live integration receipt](data/evaluation/phase4-live-integration.json)

Playwright submitted the fee variant and showed High fraud risk beside the independently matched vacancy. It checked the quoted fee request, recruiter status and official source link against the exported JSON. The next submission used an incomplete advertisement. Its Insufficient information result replaced the earlier report. Browser rounds took 35.988 and 11.138 seconds, with no console errors, uncaught exceptions, failed requests or HTTP errors. The three advanced actions were visible, and the completed page passed the horizontal overflow check at 390 px. The Streamlit agent API also loaded all four pages. [Fee and matched vacancy screenshot](data/evaluation/phase4-screenshots/fee-with-vacancy.png) · [Incomplete advertisement screenshot](data/evaluation/phase4-screenshots/incomplete.png)

The automated suite passed **159/159**, including all 147 earlier tests and 12 new tests. The new unit and contract tests use controlled model responses. The holdout and live audits used real local inference except the explicitly simulated failures.

## Microsoft performance

The original 5,379-character Microsoft paste ran through the real API twice, in sequence. Ollama reported an unloaded runner before the first call and a loaded runner before the second. Both calls recovered the same 13 job fields, including Microsoft, Security Customer Experience Engineer, and job ID 200066477. Both results were Unverified because the paste provides no source URL.

| Runner state | Total API time | Extraction | Content | Source | Model calls by stage |
| --- | ---: | ---: | ---: | ---: | --- |
| Cold | 178.255 s | 127.863 s | 50.258 s | 0.038 s | 2 extraction, 2 content |
| Warm | 45.705 s | 41.278 s | 4.418 s | 0.000 s | 2 extraction, 2 content |

Phase 1 and Phase 2 each need two overlapping sections for this input. No source or explanation inference ran. The measured time was dominated by local inference, and earlier Phase 1 instrumentation recorded time spent both evaluating the prompt and generating longer semantic fields. The timing difference includes run-to-run CPU inference variation as well as model residency. These two trials do not isolate those effects. The unified stages ran sequentially through the existing Ollama client lock, and no prompt, context, thread setting, or model was changed to reduce latency. The timing trials preceded the final decision-explanation refinements and used the same Phase 1 and 2 modules. [Cold and warm timing receipt](data/evaluation/phase4-microsoft-timing.json) · [Phase 1 native counters](data/evaluation/phase1-final-microsoft-timing.json)

## Model outage

I ran a separate local FastAPI instance pointed at an unused loopback Ollama port. The main Ollama instance was left intact. The neutral offline advertisement returned Insufficient information in 6.251 seconds. The advertisement with a confirmed registration payment requirement returned High fraud risk in 6.227 seconds. Both retained the employer extracted by Python and used the deterministic explanation after the optional model call failed. A third request to a reserved `.invalid` vacancy hostname exercised a real lookup failure while Ollama was unavailable. It returned Insufficient information with Verification unavailable in 4.273 seconds. All three authenticated requests returned HTTP 200 with partial results. [Outage receipt](data/evaluation/phase4-ollama-outage.json)

Playwright also submitted a neutral ad through the outage instance. The extraction stage appeared during processing, and the interface displayed the partial-analysis message and Insufficient information. The browser check and export completed in 6.780 seconds with no console or request errors. [Outage screenshot](data/evaluation/phase4-screenshots/ollama-unavailable.png) · [Browser outage receipt](data/evaluation/phase4-browser-outage.json)

## Remaining limitations

- The registry covers 13 employers and a small number of scoped domains and partners. An unlisted employer cannot qualify for the verified-low assessment even if an advertisement is legitimate.
- The service evaluates the ad and one public page. A copied posting without distinguishing cues can remain unverified. An official vacancy and a matching email domain do not establish the identity of the person making contact.
- The source and content models can miss indirect wording or leave paraphrased requirements unresolved. Explicit conflicts require grounded evidence. The optional explanation model can return an invalid finding ID, in which case the deterministic explanation is used.
- Long advertisements can take minutes on CPU. No physical network disconnect was induced. Network failure behavior was tested through unreachable DNS, overridden public responses and actual unavailable official evidence.

## Modified files

| File | Work |
| --- | --- |
| `backend/investigation.py`, `backend/main.py` | Shared extraction, evidence references, decision rules, validated explanation and authenticated API |
| `frontend/app.py`, `frontend/investigation_view.py`, `frontend/client.py` | Primary action, stage progress, report, export and advanced phase actions |
| `frontend/extraction_view.py`, `frontend/content_risk_view.py`, `frontend/source_view.py` | Reusable result sections and official evidence link |
| `data/samples/phase4_*.jsonl`, `tests/test_phase4_investigation.py` | Frozen expectations and automated coverage |
| `scripts/phase4_evaluate.py`, `scripts/phase4_timing.py`, `scripts/phase4_integration.py` | Controlled benchmark, serial timing and live integration |
| `README.md`, `PROJECT_STATUS.md`, `PHASE_4_TEST_REPORT.md` | Workflow and measured results |

## Reproduction

From the repository in PowerShell, with the existing Ollama model and API key configured.

```powershell
.venv/Scripts/python.exe -m pytest -q
.venv/Scripts/python.exe -m scripts.phase4_evaluate data/samples/phase4_development.jsonl --sha256 9E0114095203490B9B8D8A5FE51D99B8F923583F7541C520307ECF04E6845B0C --output data/evaluation/phase4-development.json
.venv/Scripts/python.exe -m scripts.phase4_evaluate data/samples/phase4_holdout.jsonl --sha256 1DBEA05E68E7E51A70F6AA414BC98C0CD5265243F5D53D7F31D016A08E279139 --output data/evaluation/phase4-holdout.json
```

Start the services in separate PowerShell terminals.

```powershell
.venv/Scripts/python.exe -m uvicorn backend.main:app --host 127.0.0.1 --port 8766
```

```powershell
$env:JOBSHIELD_API_URL = 'http://127.0.0.1:8766'
.venv/Scripts/python.exe -m streamlit run frontend/app.py --server.address=127.0.0.1 --server.port=8765 --server.headless=true
```

Run the serial timing benchmark after the model is unloaded. The script reads the original Microsoft paste from `data/evaluation/phase1-microsoft-input.txt`. Run the integration audit separately so the two scripts do not contend for Ollama.

```powershell
ollama stop qwen2.5:3b-instruct
.venv/Scripts/python.exe -m scripts.phase4_timing
$env:PYTHONPATH = Join-Path $env:TEMP 'jobshield-browser-tools'
.venv/Scripts/python.exe -m scripts.phase4_integration
```

The `PYTHONPATH` line selects the local Playwright installation used in the prior audits. Public listings and their availability may change.
