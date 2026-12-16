# JobShield — Fraud Detection and Documented Scam Evidence Evaluation

**Evaluation date:** 13 December 2026 (Asia/Karachi)  
**Model:** `qwen2.5:3b-instruct` through the local Ollama service  
**Status:** **INCOMPLETE for general fraud-detection recall; PASS for the reproduced Builders root-cause correction**

This evaluation investigated the Builders poster after OCR recovered readable text but the application still showed zero indicators and no evidence. All conclusions below are based on actual local model, FastAPI, search and browser executions. No model response or search result was mocked.

## 1. Reproduction and root cause

The reproduced OCR text was:

```text
VACANCY ALERT
STORE ASSISTANTS
ABILITY TO COPE IN BUSY WORK ENVIRONMENT
GRADE 10 12
AVAILABLE IMMEDIATELY
ABILITY TO WORK WELL WITH OTHERS
PREVIOUS EXPERIENCE [OPTIONAL
CLOSING DATE 20 DECEMBER 2020
SEND YOUR CY TO
BUILDERSWAREHOUSEJOBS@GMAIL.COM
```

The pre-correction live receipt (`data/evaluation/root-cause/builders-live-investigation.json`) returned:

| Field | Actual pre-correction result |
| --- | --- |
| Assessment | `Insufficient information` |
| Decision rule | `insufficient_analysis_or_text` |
| Fraud indicators | 0 |
| Evidence coverage | 0% |
| Employer | null |
| Search warning match | none |

The failure was not caused by Qwen hallucinating a safe result. The full text reached extraction and content-risk analysis, but it contained no explicit fee, credential request, coercion, purchase or restricted-channel clause. The OCR did preserve the application mailbox, but the old discovery code only searched the role (`STORE ASSISTANTS`) and generic Gmail advice. It neither derived an employer clue from `builderswarehousejobs@gmail.com` nor searched an employer warning index. Even if a Builders blog page was supplied directly, `documented_scam_match` previously accepted only government-host warnings; the official employer blog was rejected. Consequently the decision stage had no external scam finding to elevate the report.

The running backend was also stale during the first OCR acceptance check. After restarting it, the live media endpoint returned the current colour line-segmentation OCR implementation. This deployment issue was recorded separately from the fraud-detection root cause.

## 2. Independent official evidence

The official Builders page was fetched locally at:

<https://blog.builders.co.za/beware-of-these-fake-adverts/>

The retrieved page states that a **job scam** falsely claims Builders is recruiting 120 general workers, uses Builders store/staff images, says the advertisement is false, warns people not to share it, explains that legitimate applications are free, and directs applicants to CareerJunction and the Massmart LinkedIn page. The HTTP retrieval and parsed body are preserved in `data/evaluation/root-cause/builders-final-current.json`.

## 3. Implemented general corrections

`backend/online_evidence.py` now:

1. derives conservative, non-sensitive identity clues from an employer-like mailbox local part (for example, stripping `warehousejobs` to retain `builders`); the complete email address is never sent as a search query;
2. creates bounded, fraud-specific employer warning queries and generic employer blog search candidates across common public suffixes;
3. follows warning-index links whose labels or URLs indicate fake adverts, scams, fraud or warnings;
4. allows a warning published on a domain that independently matches an employer clue, while still requiring explicit scam language and a second advertisement-specific clue (role overlap or an employer warning about corporate contact details when the ad uses a personal mailbox);
5. keeps government/public authority matching and employer-warning matching separate from vacancy authenticity and recruiter identity;
6. selects the recruitment-fraud paragraph for the supporting excerpt instead of an unrelated earlier warning on a multi-topic employer blog.

`backend/investigation.py` already had the required conservative decision branch. When a validated documented warning is found, it records `documented_scam_report` and returns `High fraud risk` while leaving vacancy authenticity and recruiter authenticity unverified. No employer or URL is hardcoded.

Regression tests in `tests/test_core_verification.py` cover mailbox-clue query generation, bounded warning discovery, official-employer warning matching, unrelated generic warnings, established-domain non-accusation, unrelated official warnings, and evidence excerpt selection. The focused suite passed **15/15**.

## 4. Actual Builders results after the correction

The no-URL live FastAPI audit (`data/evaluation/root-cause/builders-final-current.json`) returned:

```json
{
  "assessment": "High fraud risk",
  "rule": "documented_recruitment_scam_match",
  "documented_scam_source_id": "web-9",
  "content_risk": "Insufficient information",
  "fraud_indicators": 0,
  "vacancy_authenticity": "Unverified",
  "recruiter_authenticity": "unverified"
}
```

The high-risk result is therefore based on the independently retrieved official warning, not on a fabricated content indicator. The source list contains the official Builders page and records failed/blocked generic search candidates separately. Search provider failures remain visible in the receipt.

### Browser acceptance

The actual Streamlit frontend was exercised with `Screenshot (561).png` through Edge and the running FastAPI backend. The test uploaded the image, ran OCR, enabled **Online investigation**, clicked **Investigate Job**, and waited for the rendered report. Observed dashboard values were:

- Overall assessment: **High fraud risk**
- Employer: Employer not identified
- Content risk: Insufficient information
- Fraud indicators: 0
- Vacancy and recruiter: Unverified
- Browser console errors: 0
- Failed network requests: 0
- End-to-end browser wall time: 105.959 s (OCR and sequential local/search work)

Artifacts:

- [Browser result JSON](data/evaluation/root-cause/builders-browser-investigation.json)
- [Browser screenshot](data/evaluation/root-cause/builders-browser-investigation.png)
- [Live API receipt](data/evaluation/root-cause/builders-final-current.json)

The earlier OCR-only browser receipt is also preserved in [builders-browser-results.json](data/evaluation/root-cause/builders-browser-results.json).

## 5. Independent text evaluation (ground truth frozen before inference)

The new manifest contains **60** locally available EMSCAD records selected with a fixed seed and source hash before any model request: **30 historical dataset-labelled fraudulent** and **30 dataset-labelled genuine** records. The full advertisement text was assembled from title, location, company profile, description, requirements, benefits and employment fields; the fraud label was never included in the text sent to Qwen. The dataset is a documented public research corpus, but its label does not guarantee that the short advertisement contains an observable scam cue. That distinction is essential for interpreting false negatives.

- [Frozen manifest](data/evaluation/fraud-detection/independent-manifest.json)
- [Actual model outputs and timings](data/evaluation/fraud-detection/independent-results.json)
- Runner: `scripts/fraud_detection_evaluate.py`

All 60 requests used the installed local model serially. Results:

| Cohort | Cases | High/Moderate risk | Low observed risk | Insufficient information |
| --- | ---: | ---: | ---: | ---: |
| Dataset-labelled fraudulent | 30 | 0 | 30 | 0 |
| Dataset-labelled genuine | 30 | 0 | 30 | 0 |

| Metric (dataset label treated as the target) | Result |
| --- | ---: |
| True positives | 0 |
| False positives | 0 |
| False negatives | 30 |
| Precision | 0.00% |
| Recall | 0.00% |
| F1 | 0.00% |
| Mean local analysis time | 24.784 s |
| Median | 20.684 s |
| Maximum | 70.386 s |

These are not hidden successes: every returned assessment was `Low observed risk` with no confirmed indicator. The result demonstrates that dataset-level fraud labels cannot be used as a proxy for observable text fraud evidence. It also identifies a real remaining limitation: a polished or copied fraud advertisement with no explicit warning cue will correctly avoid a content accusation, but content-only detection will miss it. `Low observed risk` is not a legitimacy verdict and must not be reported as authentication.

For comparison, the previously frozen 35-case observable-cue holdout remains in `data/evaluation/phase2-final-holdout.json`; its actual hybrid result was 17/19 confirmed cues, 0 false positives, 89.47% recall and 94.44% F1. The new EMSCAD run is deliberately reported separately because its labels and target definition differ.

## 6. Image and documented-scam controls

The Builders image is an image-based documented scam control. OCR recovered all four critical fields in the independent comparison (title, qualifications, closing date and contact email); enhanced Tesseract character error rate was 4.69% versus 86.72% for the previous full-frame path. The online correction then linked the personal mailbox clue to the official warning and produced High fraud risk.

The saved Deloitte-shaped image controls provide an independent documented-impersonation example. The pre-fix path queried only `cto`, returned zero coverage and abstained. The post-fix live audit retrieved the WA ScamNet report and returned `High fraud risk` with rule `documented_recruitment_scam_match`; vacancy and recruiter identity remained unverified. Receipts and browser screenshots are under `data/evaluation/root-cause/deloitte/`.

Existing genuine/neutral image controls remain unchanged: the phase-6 clear poster returned `Unverified`, the payment screenshot returned `High fraud risk` from its explicit payment cue, and the QR poster required explicit URL confirmation before retrieval. These controls are recorded in `PHASE_6_TEST_REPORT.md` and `data/evaluation/phase6-browser.json`.

## 7. Remaining limitations and interpretation

- The EMSCAD experiment exposes zero observable-cue recall on this selected cohort. It is evidence that external scam reports and explicit advertisement indicators are complementary, not evidence that the local model can authenticate arbitrary advertisements.
- Thirty individually documented government/employer web reports were not available as a reproducible, non-duplicated corpus in the repository. The 30/30 fraud/genuine cohort is a documented public dataset, while Builders and Deloitte are separately documented public-warning replays. This is reported explicitly rather than presenting synthetic cases as external documentation.
- Search-provider availability is time-varying. A blocked or timed-out query cannot be treated as evidence that no warning exists.
- Employer-warning matching is intentionally conservative. It requires provenance and a concrete ad-specific clue; it does not turn every Gmail address, expired vacancy or absent public listing into fraud.
- Recruiter identity, sender identity and vacancy authenticity remain separate and unverified unless their own evidence is established.
- Indirect, professional-looking and copied advertisements can remain Low observed risk or Unverified when no observable cue or authoritative report is available.

## 8. Reproduction commands

```powershell
.venv\Scripts\python.exe -m pytest tests/test_core_verification.py -q
.venv\Scripts\python.exe -m scripts.fraud_detection_evaluate
.venv\Scripts\python.exe -m scripts.builders_browser_investigation
```

The browser command requires the existing local Streamlit service at `http://127.0.0.1:8501` and FastAPI service at `http://127.0.0.1:8000`. The complete automated regression suite passed **231/231** after the final code changes.

## 9. Fraud-focused model architecture reassessment (14 December 2026)

The earlier model comparison showed a large gap in raw model-only fraud recall. I reran a separate ten-case holdout excluded from the earlier 16-case model-selection subset. It contains fee, financial-data, urgency, application-bypass, contradiction, misleading-employer and equipment-purchase examples plus a neutral control. All three installed models were called through Ollama with the same prompts, context and serial execution.

| Raw model-only output | Precision | Recall | F1 | FNR | FPR | False positives | False negatives |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Qwen 2.5 3B | 100% | 11.1% | 20.0% | 88.9% | 0% | 0 | 8 |
| Qwen 3.5 4B | 100% | 77.8% | 87.5% | 22.2% | 0% | 0 | 2 |
| Qwen 3 8B | 66.7% | 88.9% | 76.2% | 11.1% | 80.0% | 4 | 1 |

After exact quote/context validation and the existing Python rules, all three production paths scored 9/9 labeled positive categories with zero false positives on this small holdout. This shows why the earlier 3B misses were not solely a final-decision bug: the 3B model often proposed no contextual category, while the deterministic rules recovered these explicit cues. Qwen 3.5 recovered more raw contextual cues without the 8B model's false-positive proposals.

The configured production architecture is now:

```text
Qwen 2.5 3B  -> structured extraction
Qwen 3.5 4B  -> contextual fraud indicators, evidence comparison and explanation ordering
Python rules -> deterministic safety net and exact evidence validation
```

The live hybrid receipt (`data/evaluation/model-comparison/hybrid-runtime-smoke.json`) confirmed the actual running API used the intended models. The explicit-fee control returned High fraud risk in 80.48 seconds. The Builders poster with online retrieval returned High fraud risk in 99.31 seconds; its content risk remained Insufficient information and the high-risk finding came from the official documented warning, preserving evidence separation. The sequential smoke measured a 3.61 GiB peak Ollama working set and 3.15 GiB minimum available system RAM.

The 8B model was not selected as primary despite higher raw recall because its previous measured working set reached approximately 6.41 GiB, available RAM fell below 1 GiB, and raw precision was lower. A full-corpus supervised comparison was then completed. On a grouped 3,419-row EMSCAD holdout, TF-IDF logistic regression scored 78.71% F1, Linear SVM 79.65% F1 (80.36% recall, 1.11% FPR), and a small random forest 55.19% F1. The SVM is integrated only as a non-calibrated advisory corpus-pattern signal; it cannot raise risk or authenticate a vacancy without quote-grounded rules, Qwen analysis or external evidence. Full training details are in [FRAUD_CLASSIFIER_TRAINING_REPORT.md](FRAUD_CLASSIFIER_TRAINING_REPORT.md).

The requested multilingual embedding full-corpus run was attempted with the installed local encoder but stopped after measured CPU throughput made a complete three-split run impractical; DistilBERT had no trusted local checkpoint. No fabricated metrics are used. The final architecture and safety rationale are in [FINAL_HYBRID_ARCHITECTURE_REPORT.md](FINAL_HYBRID_ARCHITECTURE_REPORT.md).

Model-role configuration and receipts:

- [Fraud-focused 3B holdout](data/evaluation/model-comparison/qwen2.5-3b-instruct-fraud-final.json)
- [Fraud-focused 4B holdout](data/evaluation/model-comparison/qwen3.5-4b-fraud-final.json)
- [Fraud-focused 8B holdout](data/evaluation/model-comparison/qwen3-8b-fraud-final.json)
- [Hybrid runtime smoke](data/evaluation/model-comparison/hybrid-runtime-smoke.json)
- [Updated model comparison](MODEL_COMPARISON_REPORT.md)

The role-routing regressions and all previous tests pass **231/231**. The application remains conservative for copied, indirect or externally undocumented advertisements: model selection cannot authenticate a vacancy without grounded evidence.

The post-classifier backend restart and real Edge Builders replay completed in 135.823 seconds. OCR text was recovered, the report returned High fraud risk from the documented-warning evidence path, and the browser recorded zero console errors and zero failed requests. The refreshed screenshot is `data/evaluation/root-cause/builders-browser-investigation.png`. The complete regression suite after fusion integration passes **238/238**.

## 15 December 2026 evidence-aware fusion correction

The supervised signal previously had no effect on screening decisions, and strict contextual validation rejected concerns outside ten categories. The corrected architecture now records statistical patterns, grounded contextual concerns, confirmed indicators and external evidence separately. A new 12-case holdout produced 100% contextual-screen precision/recall and 100% final fusion precision/recall, with zero false accusations; the result is a controlled holdout, not a population estimate. The fusion output for weak patterns is **Suspicious / further verification**, not confirmed fraud.

The frozen 60-record EMSCAD historical replay with Qwen 3.5 returned 29/30 SVM signals on fraudulent rows and 7 false positives, while contextual concerns alone achieved 58.82% precision and 33.33% recall. Since the SVM was trained on the same EMSCAD file, these are regression observations rather than independent performance claims. The independent holdout remains the acceptance measure. Full traces and metrics are in [FINAL_FRAUD_FUSION_REPORT.md](FINAL_FRAUD_FUSION_REPORT.md).
