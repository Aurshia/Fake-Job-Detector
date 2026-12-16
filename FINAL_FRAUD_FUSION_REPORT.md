# Final fraud-fusion evaluation

## Scope

This checkpoint addresses two confirmed restrictions in the previous architecture: the trained SVM was attached as metadata but never entered screening decisions, and Qwen proposals outside the ten deterministic categories were discarded. The implementation keeps confirmed fraud, contextual concerns, statistical patterns, external evidence and vacancy verification separate.

Checkpoint: `backup/fusion-before-2026-12-15`.

## Implemented changes

- `backend/content_risk.py` now has a separate `ContextualConcern` schema with category, exact supporting excerpts, explanation, observation/inference kind and supported/uncertain certainty.
- Qwen 3.5 4B may propose grounded concerns for reshipping, fake data entry, misleading remote work, task/commission schemes, fake checks, employer impersonation, unsolicited recruitment, compensation/workload mismatch, suspicious financial arrangements and transfer requests.
- Every concern is validated against the original text, blocked prompt-injection ranges, scam-warning exclusions and expanded negation handling. Contextual concerns do not become confirmed indicators.
- `backend/fraud_classifier.py` now exposes the SVM's raw decision value and learned threshold as non-probabilistic diagnostic data. It remains advisory.
- `backend/investigation.py` fuses evidence conservatively: a confirmed serious indicator or documented external scam report still controls High fraud risk. A grounded contextual concern plus either another concern or a positive SVM signal produces `Suspicious`/further verification, never a fraud accusation.
- The frontend displays contextual concerns separately from confirmed fraud indicators and labels them uncertain.
- The deterministic negation rule was corrected after a real false positive: “no purchase or deposit is required” no longer triggers an advance-fee indicator.

## Actual Qwen trace

On a new parcel/fake-check controlled advertisement, Qwen 3.5 4B returned three contextual concerns. All three were accepted after exact quote validation; the API returned the raw SVM decision value (`-0.4008`), threshold (`-0.4315`), label `pattern_associated`, extraction model `qwen2.5:3b-instruct`, and fraud model `qwen3.5:4b`. The final API assessment was **Suspicious**, with no confirmed fraud indicator and no vacancy-authenticity claim. The endpoint was HTTP 200. The complete API payload and input are preserved in `data/evaluation/fraud-fusion/runtime_api_trace.json`.

## Independent holdout

The frozen holdout contains six genuine counterexamples and six fraud-pattern examples. Expected values were written before inference. It includes reshipping, fake-check, task/commission, fake data-entry, impersonation, unsolicited recruitment, remote-work and ordinary legitimate counterexamples. One case includes the documented Western Australian Deloitte impersonation warning as provenance; no employer-specific logic was added.

### Post-fix results

| Screen | Precision | Recall | F1 | FP | FN | FPR | FNR |
|---|---:|---:|---:|---:|---:|---:|---:|
| Previous confirmed-indicator-only screen | 100% | 50.0% | 66.7% | 0 | 3 | 0% | 50.0% |
| Contextual concern screening | 100% | 100% | 100% | 0 | 0 | 0% | 0% |
| New evidence-aware fusion | 100% | 100% | 100% | 0 | 0 | 0% | 0% |

The contextual screen recovered a concern in all six fraud-pattern cases and none of the six genuine cases. One expected concern category was missed in a fraud case even though another grounded concern correctly triggered screening. The final fusion policy selected **Suspicious** for weak/uncertain patterns and retained **High fraud risk** only for confirmed indicators or documented external evidence.

Mean inference time was approximately 34.1 seconds per case on the four-core CPU. Raw model output contained 11 contextual proposals; 10 were accepted and one was rejected because its excerpt was not a contiguous grounded span. The rejection was visible in the returned counters rather than silently discarded.

## Historical EMSCAD regression

The prior 60-record EMSCAD cohort was replayed with the current production fraud role (`qwen3.5:4b`). Its labels remain historical dataset labels, not proof that every advertisement contains an observable scam cue. Because the SVM was trained on the complete EMSCAD file, this is a historical regression, not an independent generalization estimate.

| Historical screen | Precision | Recall | F1 | FP | FN |
|---|---:|---:|---:|---:|---:|
| Confirmed indicators / final content risk | 0% | 0% | 0% | 0 | 30 |
| Qwen contextual concerns only | 58.82% | 33.33% | 42.55% | 7 | 20 |
| SVM signal only | 100% | 96.67% | 98.31% | 0 | 1 |
| Contextual-or-SVM screening | 80.56% | 96.67% | 87.88% | 7 | 1 |

The original historical run also reported 0/30 content recall. The current run exposes more screening signals, but the SVM row is in-sample and must not be used as a real-world accuracy claim. The independent holdout above is the valid selection evidence. Receipt: `data/evaluation/fraud-fusion/historical_production_results.json`.

The actual replay measured 48.80 seconds mean, 42.73 seconds median and 114.62 seconds maximum per advertisement, with 17/60 `Insufficient information` abstentions. The final UTF-8 receipt preserves each input, Qwen response, accepted contextual concerns, learned signal and timing.

## External evidence and media integration

External vacancy/scam evidence remains a separate source-verification stage. Documented scam reports can still produce High fraud risk when a concrete clue matches, but a missing public result cannot establish fraud. OCR-reviewed text and corrected audio transcripts enter the same fusion function; original media retention, authentication, Case Files and security controls are unchanged.

The live Streamlit/Edge media run completed with zero console errors and zero failed requests. The Builders image workflow took 93.51 seconds and returned `Insufficient information` for the OCR text without unsupported fraud claims; the audio workflow took 79.04 seconds and returned `High fraud risk` for the recorded registration-fee message. Receipts and screenshots: `data/evaluation/fraud-fusion/media_browser.json`, `image-browser.png` and `audio-browser.png`. The live text workflow returned `Suspicious` in 122.23 seconds with no console or network errors; screenshot: `data/evaluation/fraud-fusion/text-browser.png`.

## Remaining limitations

- The supervised model generalizes poorly outside EMSCAD (previous independent holdout: 62.5% precision, 27.8% recall), so it cannot independently accuse.
- Qwen contextual concerns are conservative, text-grounded and model-dependent; copied legitimate adverts and novel scams can remain inconclusive.
- The independent holdout is a controlled 12-case validation set, not a population estimate. Modern documented source coverage remains limited by publicly retrievable evidence.
- Full multilingual embedding and DistilBERT comparisons remain unavailable on this laptop; no unsupported download or score was used.

The complete automated regression suite after these changes passed **238/238** tests. `git diff --check` reported no whitespace errors.

An additional browser repeat started immediately after restarting Streamlit timed out before the report rendered; the previously completed live text run remains the successful receipt, and backend/frontend health checks returned HTTP 200 afterward. This transient repeat failure is retained as a limitation rather than omitted.

## Final status

**PASS WITH DOCUMENTED LIMITATIONS.** The production path now demonstrably screens grounded contextual patterns that the previous architecture discarded, while preserving abstention and evidence safeguards. The independent holdout improvement is real but controlled; the historical EMSCAD replay remains an in-sample regression and does not justify autonomous fraud classification.

## 16 December 2026 frontend icon/schema regression validation

The reported crash was reproduced before editing with a direct call to
`frontend.investigation_dashboard.icon("search")`: `KeyError: 'search'`. The
dashboard had gained a **Contextual concerns** metric using that glyph, but the
`ICONS` registry had not been updated. This was a frontend-only failure after
the backend investigation had completed; it was not an Ollama, extraction or
fraud-response failure. A static audit found no other literal dashboard glyph
outside the registry.

The targeted correction adds a search SVG and makes only the icon lookup
fallback to a neutral alert glyph while logging the unknown name. It does not
catch or hide report/schema/model exceptions. The contextual fraud response
contract is compatible with the dashboard: `indicators` remains the confirmed
finding list and `contextual_concerns` is rendered separately as uncertain
observations. Missing optional extraction fields continue to use the existing
Unavailable/Not provided wording.

### Actual browser validation

After restarting the current backend/frontend, Microsoft Edge automation used
the real Streamlit page and local models. Text, the original Concentrix Data
Entry screenshot (`C:\Users\USER\OneDrive\Pictures\Screenshots\Screenshot (563).png`),
and the existing fee audio were submitted through their actual UI controls.
The dashboard, evidence coverage, fraud findings, Save Case and spoken-report
player rendered without a Streamlit `KeyError`.

| Input | Result | Time | Browser errors | Screenshot |
|---|---|---:|---:|---|
| Text parcel/fake-check control | Suspicious; two contextual concerns visible | 88.7 s backend report | 0 console / 0 failed requests | `data/evaluation/frontend-regression/text.png` |
| Concentrix image | No Obvious Warning Signs - Verification Incomplete; 0% coverage | 87.3 s backend report | 0 console / 0 failed requests | `data/evaluation/frontend-regression/image-concentrix.png` |
| Fee audio | High fraud risk; advance-fee indicator visible | 51.4 s | 0 console / one Streamlit media-resource request reported failed during rerun | `data/evaluation/frontend-regression/audio-controls.png` |

Save Case and duplicate-save prevention were exercised on the text and image
reports; both showed the local confirmation (`Already saved in Case Files` on
the repeated text save). Audio Save Case and Listen to Report were also
exercised and the audio player/transcript rendered. The one media-resource
request was independently traced as Chromium `net::ERR_ABORTED` while
Streamlit replaced the audio element during its rerun; the final player was
present and showed its duration. It is retained as a known rerun cancellation,
not suppressed as an application exception.

The raw saved Concentrix response is preserved in
`data/evaluation/frontend-regression/concentrix_raw_response.json`. It contains
company `Concentrix`, no extracted title, `Low observed risk`, zero confirmed
indicators, zero contextual concerns, a non-calibrated SVM
`pattern_associated` advisory signal, and 0% evidence coverage. Thus the
hybrid fraud architecture did not identify a text-grounded suspicious
indicator for this particular OCR text; the frontend fix does not alter that
assessment.

New regression tests cover all nine assessment statuses, the search glyph,
unknown-icon logging/fallback, and the complete metric/icon registry. The full
automated suite passes **249/249** tests. Streamlit files and browser scripts
were type/compile checked, and the launcher was restarted successfully with
Ollama, FastAPI and Streamlit health checks ready.

The saved Concentrix report was then reopened from Case Files and all six
applicable expandable report sections were opened in Edge (the optional
Employer discovery section was correctly absent because no discovery payload
was returned). No dashboard exception, console error or failed request was
observed; screenshot and receipt: `data/evaluation/frontend-regression/expanders.png`
and `expanders.json`.

