# JobShield Phase 2 test report

**Phase 2 status — complete.** The live API and browser checks and all automated tests passed. The frozen holdout detected 17 of 19 expected indicators with zero false positives. The two misses are documented below.

## Scope and environment

The Phase 1 gate passed before Phase 2 development. The 30-case independent extraction result was 385/390 overall, 156/160 for present fields, and 229/230 for absent fields. There were zero unexpected populated critical fields. Three browser cases passed. The Microsoft request took 130.613 seconds cold and 32.986 and 33.033 seconds warm. I checked the saved outputs and source hashes against the pre-Phase 2 code and reran all 91 regression tests. The Phase 1 extractor and the Ollama client retained their hashes through Phase 2. [Phase 1 results and timings](PHASE_1_TEST_REPORT.md)

The test environment was Windows on an Intel Core i7-8665U with 15.82 GiB of usable physical memory. The existing environment ran Python 3.11.18, Ollama 0.40.17, Qwen2.5 3B Instruct (`qwen2.5:3b-instruct`, model ID `357c53fb659c`), FastAPI 0.165.1, Pydantic 2.14.4 and Streamlit 1.68.0. Ollama runs on loopback using four CPU threads. Live UI tests used Microsoft Edge 158.0.4370.33 through Playwright.

## Implementation

- The Investigation Desk offers two independent actions for the same pasted advertisement. **Extract job information** calls the existing `POST /api/extract`. **Check content risk** calls the authenticated `POST /api/assess-content` with `{"text": "..."}`. Changing the submitted text clears both previous results. Each action has its own JSON export.
- The assessment accepts the full text up to 24,000 characters. Python rules consider clauses and comparisons within the text. The local model receives the entire advertisement across overlapping sections and returns schema-constrained categories, candidate excerpts and certainty. Evidence is checked against the submitted text and against category-specific context. Each displayed quote has character offsets into the original input.
- The response includes category, severity, explanation, source method, certainty and evidence. It gives a qualitative risk level and always reports vacancy authenticity as `unverified`. It surfaces incomplete model analysis. The endpoint performs no public searches, document retrieval or case storage.
- High risk requires a serious confirmed indicator. Other confirmed indicators produce Moderate risk. Uncertain indications, thin text or incomplete analysis can result in Insufficient information. Low observed risk means no concrete indicator was identified in the assessed text. Vacancy authenticity appears separately in all cases.

## Evaluation protocol

I authored expected indicator categories, evidence certainty and content risk before inference. I used 10 synthetic development cases and 35 holdout cases. The holdout includes 32 synthetic entries and three EMSCAD excerpts. The EMSCAD inputs have two legitimate dataset labels and one fraudulent dataset label. I assigned expected indicators by reading the words in each excerpt. Dataset labels identify the sampled material and are not the detection targets. Excerpts have whitespace, HTML entity and punctuation cleanup. The first genuine-style synthetic case and its intentionally identical copy test that content alone cannot distinguish the two scenarios.

The development and final files have no shared case IDs or matching input text. The holdout hash was recorded before its first model request. The evaluator checks both the dataset hash and the engine hash at the end of each run. It checks every returned evidence excerpt against the original text. Each case runs the same engine with Python rules alone and with the installed model. Live model requests run serially.

I score confirmed indicators as case-category pairs. Precision is TP / (TP + FP), recall is TP / (TP + FN), and F1 is the harmonic mean. Uncertain indicators and the qualitative risk label are scored separately. These metrics measure observable recruitment cues in this sample.

- [Frozen development inputs and expected outputs](data/samples/phase2_development.jsonl)
- [Frozen holdout inputs and expected outputs](data/samples/phase2_holdout.jsonl)
- [Live development results including raw outputs](data/evaluation/phase2-development-final.json)
- [Live holdout results including raw outputs, quotes, per-case timing and errors](data/evaluation/phase2-final-holdout.json)

The development dataset SHA-256 is `6ef6b736f832d09ea63a7525183b7122f474e3d998d2b2311965b1e3fd75395d`. The final holdout SHA-256 is `4d0e1c04cf3077fe5af5d3a31a82c30564f060ae143aad6b6719bedbd9852163`.

## Measured results

| Run | True positives | False positives | False negatives | Precision | Recall | F1 | Exact confirmed sets | Mean time per ad |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Development, rules only | 4 | 0 | 1 | 100% | 80.00% | 88.89% | 9/10 | 0.0014 s |
| Development, hybrid | 5 | 0 | 0 | 100% | 100% | 100% | 10/10 | 4.557 s |
| Holdout, rules only | 17 | 0 | 2 | 100% | 89.47% | 94.44% | 33/35 | 0.0014 s |
| Holdout, hybrid | 17 | 0 | 2 | 100% | 89.47% | 94.44% | 33/35 | 6.826 s |

The hybrid holdout matched all uncertain indicator labels and 33/35 content risk labels. All 35 results reported vacancy authenticity as unverified, including the copied text and the fraudulent-labeled EMSCAD excerpt with no observable cue. All 20 returned evidence excerpts matched the submitted text exactly.

| Holdout indicator | Expected | Detected | False positives | Recall |
| --- | ---: | ---: | ---: | ---: |
| Advance fee | 4 | 3 | 0 | 75.00% |
| Sensitive financial information | 4 | 4 | 0 | 100% |
| Guaranteed hiring | 1 | 1 | 0 | 100% |
| Unrealistic compensation | 1 | 1 | 0 | 100% |
| Urgency and pressure | 1 | 1 | 0 | 100% |
| Suspicious application procedure | 1 | 1 | 0 | 100% |
| Contradictory information | 1 | 1 | 0 | 100% |
| Misleading employer claim | 1 | 1 | 0 | 100% |
| Restricted communication | 2 | 1 | 0 | 50.00% |
| Required recruiter purchase | 3 | 3 | 0 | 100% |

The live model returned 36 schema-valid JSON responses in 36 attempts. All 35 assessments completed. Of the five model proposals, the evidence gate accepted three corroborations and rejected two unsupported excerpts. H15 combined separate scam-warning sentences and changed part of the wording. H31 proposed a misleading employer claim using an excerpt that included text absent from the input. Both advertisements retained their expected Low observed risk result.

The model added one indicator on development and three corroborations on the holdout. The hybrid and rules-only systems matched on holdout recall. A development prompt variant gave direct examples of fees and private channels. It corroborated two existing rule hits and missed D05. I restored the prompt that recovered D05 before running the frozen holdout. [Development prompt variant receipt](data/evaluation/phase2-development.json)

Model time averaged 6.825 seconds per holdout ad, including local HTTP and model processing. End-to-end engine time averaged 6.826 seconds and took 238.915 seconds total. The median was 4.368 seconds. The slowest case was the two-section H30 at 34.364 seconds. Longer generated outputs also raised latency in the two rejected-proposal cases (27.170 and 25.050 seconds).

### Failed holdout cases

| Case | Expected | Actual | Observed cause |
| --- | --- | --- | --- |
| H24 | Restricted communication, Moderate risk | No indicators, Low observed risk | The rule did not match the indirect instruction to keep an offer private on Signal. The model returned an empty list. |
| H28 | Advance fee, High risk | No indicators, Low observed risk | The rule did not match the statement that an intake charge controls shortlist admission. The model returned an empty list. |

The engine and expected labels were frozen during the run. All other 33 cases matched their confirmed indicators, uncertainty and risk labels.

### Actual local model outputs

Development case D05 produced an accepted model-only indicator. The original submitted text contains the excerpt at offsets 140–213. [Full development receipt](data/evaluation/phase2-development-final.json)

```json
{
  "indicators": [
    {
      "category": "advance_fee",
      "excerpt": "Only applicants who clear the intake charge are considered for interview.",
      "certainty": "confirmed_in_text"
    }
  ]
}
```

For holdout H27, Qwen corroborated the fee. The final assessment also included the separate financial-information request found by Python. For H24 and H28, both raw model responses were `{"indicators": []}`. [All final raw outputs and adjudicated indicators](data/evaluation/phase2-final-holdout.json)

```json
{
  "indicators": [
    {
      "category": "advance_fee",
      "excerpt": "To finalize your application, remit the processing fee.",
      "certainty": "confirmed_in_text"
    }
  ]
}
```

## Remaining limitations

- The holdout has 19 confirmed cues and several categories have one positive example. It cannot establish production precision or generalization across occupations, job markets or writing styles.
- The engine missed two indirect claims. Long passages, unusual paraphrases, complex negation and cues spread across distant paragraphs can limit coverage. Some correct payments or communication procedures can look concerning without additional context.
- Content alone cannot authenticate employer claims, detect a copied advertisement without observable clues, benchmark salaries against a labour market, or determine whether a contact channel belongs to an employer. Even the Low observed risk result leaves vacancy authenticity unverified.
- Model latency dominates the assessment. The service reports incomplete sections and retains grounded rule findings when contextual analysis fails.

## Integration and regression

The live FastAPI route returned 401 for missing and invalid API keys. Blank text, the wrong input type, a 24,001-character input and an unknown mode returned 422. All three valid requests returned schema-valid HTTP 200 responses and exact evidence offsets. A separate Playwright session submitted the same three cases and compared the displayed risk, authenticity, severity, certainty, method and quotes against the backend payload exported by the UI. The first Playwright run used a Streamlit container selector absent in version 1.68. I checked the rendered DOM and corrected the test selector.

| Case | Expected and observed content risk | HTTP wall time | Browser submit time | Screenshot |
| --- | --- | ---: | ---: | --- |
| D02, mandatory fee | High risk | 8.400 s | 4.855 s | [Fee indicator](data/evaluation/phase2-screenshots/d02.png) |
| D03, scam warning | Low observed risk | 4.230 s | 6.132 s | [Warning-only listing](data/evaluation/phase2-screenshots/d03.png) |
| D07, uncertain fee | Insufficient information | 3.342 s | 4.773 s | [Uncertain indicator](data/evaluation/phase2-screenshots/d07.png) |

The browser showed a validation error for blank input. It kept extraction and risk results visible for the same submitted advertisement, then cleared stale risk results when a different advertisement was submitted. The Microsoft replay displayed all 13 extraction fields exactly as returned by the backend, including Microsoft, Security Customer Experience Engineer and job ID 200066477. Its extraction took 107.004 seconds on this run. The browser recorded zero console errors, JavaScript exceptions, failed requests or HTTP errors and passed the horizontal overflow check at 390 px. [Microsoft regression screenshot](data/evaluation/phase2-screenshots/microsoft-regression.png) · [Live API and browser receipts](data/evaluation/phase2-integration.json)

Pytest passed **118/118** tests. This count includes 91 existing tests and 27 new cases across deterministic rules, model-output grounding, outage behavior and the API contract. Tests that replace the model transport use mocks. The benchmark and browser/HTTP checks above used the installed model.

## Files changed

| File | Change |
| --- | --- |
| `backend/content_risk.py` | Local rule and model assessment, evidence checks and qualitative output |
| `backend/main.py` | Authenticated assessment endpoint |
| `frontend/app.py`, `frontend/content_risk_view.py` | Existing Investigation Desk actions, results and evidence |
| `data/samples/phase2_*.jsonl` | Independently labeled development and holdout inputs |
| `scripts/phase2_evaluate.py`, `scripts/phase2_integration.py` | Live evaluation and integration checks |
| `tests/test_phase2_content_risk.py` | Rules, mocked model behavior, validation and API regression tests |
| `README.md`, `PROJECT_STATUS.md`, `PHASE_1_TEST_REPORT.md`, `PHASE_2_TEST_REPORT.md` | Workflow and observed results |

## Reproduction

Run the test suite and local holdout from the repository in PowerShell. The evaluation command checks the recorded dataset hash and does not use a mock model.

```powershell
.venv/Scripts/python.exe -m pytest -q
.venv/Scripts/python.exe -m scripts.phase2_evaluate data/samples/phase2_holdout.jsonl --sha256 4D0E1C04CF3077FE5AF5D3A31A82C30564F060AE143AAD6B6719BEDBD9852163 --output data/evaluation/phase2-final-holdout.json
```

For the integration check, run the two local services in PowerShell terminals. The browser script uses the saved Phase 1 Microsoft paste at `data/evaluation/phase1-microsoft-input.txt` and the existing local API key from `.env`.

```powershell
.venv/Scripts/python.exe -m uvicorn backend.main:app --host 127.0.0.1 --port 8766
```

```powershell
$env:JOBSHIELD_API_URL = 'http://127.0.0.1:8766'
.venv/Scripts/python.exe -m streamlit run frontend/app.py --server.address=127.0.0.1 --server.port=8765 --server.headless=true
```

```powershell
$env:PYTHONPATH = Join-Path $env:TEMP 'jobshield-browser-tools'
.venv/Scripts/python.exe -m scripts.phase2_integration
```

The last command uses the Playwright installation in the audit environment's temporary directory. If Playwright is already installed in the active Python environment, the `PYTHONPATH` line can be omitted. Timing varies with model residency and CPU load.
