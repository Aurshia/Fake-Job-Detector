# JobShield local model comparison

Measured December 5–6, 2026, Pakistan Standard Time.

**Recommendation. Keep `qwen2.5:3b-instruct` as JobShield's default on this laptop.** It recovered all 125 scored fields, had zero invented values in fields labeled missing, and averaged 71.75 seconds across the three live investigations. Qwen 3.5 4B recovered two contextual fraud indicators the baseline missed, but omitted the employer and role on the original Virtual Achievers submission. Qwen 3 8B earned one extra correct fixed-evidence judgment, filled one unknown employer incorrectly, and averaged 189.79 seconds across the same live ads. The controlled and live results support keeping the smaller model for general investigations with the existing grounding and uncertainty safeguards.

## Laptop and runtime

This benchmark ran on the HP EliteBook 850 G6 with Windows 11 Pro build 26200, an Intel Core i7-8665U, four CPU cores, eight logical threads, Intel UHD 620 graphics, and an AMD Radeon 550X with 2 GiB of dedicated VRAM. Intel documents AVX2 support for this CPU. The application environment ran Python **3.11.18**, Ollama **0.40.17**, and Tesseract **5.5.3.20260724**. Windows had about **15.82 GiB addressable RAM**, with **3.85 GiB available** at the hardware snapshot and **5.60 GiB available** at the first timed baseline call. The Ollama model store is on C:, which had **69.91 GiB** free at the hardware snapshot. D: had **262.32 GiB** free. [Hardware receipt](data/evaluation/model-comparison/hardware.json) · [Intel CPU specifications](https://www.intel.com/content/www/us/en/products/sku/193563/intel-core-i78665u-processor-8m-cache-up-to-4-80-ghz/specifications.html)

| Requested model | Verified package information | Runtime expectation |
| --- | --- | --- |
| `qwen2.5:3b-instruct` | Installed 3.1B, GGUF Q4_K_M, 1.93 GB | CPU runner and 4,096-token context observed. Text only. [Ollama model](https://ollama.com/library/qwen2.5:3b-instruct) |
| `qwen3.5:4b` | Registry GGUF Q4_K_M text weights, 2.65 GB, plus a 675.57 MB BF16 vision projector | CPU text inference ran at 4,096 context. The installed Ollama release accepts the tag's vision inputs. [Ollama model](https://ollama.com/library/qwen3.5:4b) · [Ollama releases](https://github.com/ollama/ollama/releases) |
| `qwen3:8b` | Registry GGUF Q4_K_M, 5.23 GB | The weights alone are close to the laptop's available idle RAM. The runtime also needs context, buffers, and OS headroom. [Ollama model](https://ollama.com/library/qwen3:8b) |
| `qwen2.5:7b-instruct` | Registry GGUF Q4_K_M, 4.7 GB | Optional comparison. Its package fits on disk, with similarly limited RAM headroom. [Ollama model](https://ollama.com/library/qwen2.5:7b-instruct) |

The benchmark requests 4,096 context tokens, four CPU threads, zero GPU layers, temperature zero, and at most 320 output tokens per text request. Original-size vision receives up to 1,024 output tokens for transcription. The runner uses a single active model and serial requests. The request sets `think: false` only when the model reports a thinking capability. Output thinking length, runner state, and Ollama timings are recorded in the receipts. A cold timing starts after unloading the model and checking the running-model endpoint. This leaves the Windows file cache in its normal state. The same benchmark adapter runs the production prompts and validators with one observable attempt per call. The installed production adapter keeps its normal context, sampling and retry behavior. [Ollama thinking control](https://docs.ollama.com/capabilities/thinking) · [Hardware support](https://docs.ollama.com/gpu)

## Protocol

The frozen text protocol has **11 extraction, 16 fraud, and 6 fixed-evidence probes**, plus three end-to-end investigations on the original Microsoft advertisement and the original saved Virtual Achievers and Hi-Tech Lubricants advertisements. It uses previously defined holdout answers for the controlled and EMSCAD inputs and a manually specified subset of fields for the three real advertisements. Fixed evidence mixes already retrieved public evidence with labeled, controlled contradictions and paraphrases. The live pipeline uses the existing protected search and retrieval code. The benchmark swaps only the local model adapter in its own process. The production web app retains its configured model and settings. [Frozen benchmark inputs](data/evaluation/model-comparison/protocol.json) · [Runner](scripts/model_comparison.py) · [Scoring](scripts/model_comparison_metrics.py)

- Extraction is measured at the final field level and for raw grounded semantic proposals. Missing-field fills and raw non-verbatim proposals are counted separately.
- Fraud scores count confirmed categories only. The hybrid score includes the existing rule engine. The model-only score includes grounded raw proposals and excludes text the model invented. Grounding alone is not proof of a correct category.
- Experiment A holds the input and evidence constant. A partial geographic overlap is labeled abstain for a complete match. Experiment B records actual search queries, returned candidate URLs, protected fetch results, accepted comparisons, and the model calls that received evidence. An evidence-free run provides no evidence-reasoning score.
- Vision uses the two original screenshot files. A manually transcribed set of legible ad phrases measures exact phrase recognition and selected word recovery. The Hi-Tech reference is a subset of visible text. Text outside this reference is reviewed separately and is not automatically treated as hallucinated.

## Results

The raw JSON artifacts record the structured requests, replies, validation outcomes, stage timings, and measurements behind the comparison. A missing result remains unevaluated rather than taking a zero or passing score. [Measured results](data/evaluation/model-comparison/metrics.json)

### Qwen 2.5 3B baseline

| Measure | Observed result |
| --- | --- |
| Hybrid extraction | 125/125 scored fields, including 55/55 populated and 70/70 expected missing. No fabricated values in the scored missing fields. |
| Raw semantic extraction | 31/38 expected populated semantic fields recovered with grounding. Five of 51 emitted semantic strings were not verbatim in their model input chunk. These include paraphrases as well as unsupported wording. |
| Hybrid fraud categories | Precision 100%, recall 80%, F1 88.9%. Eight true positives, zero false positives, and two missed categories. The misses were contextual isolation and a contextual fee prerequisite. |
| Model-only fraud categories | Grounded precision 100%, recall 20%, F1 33.3%. One of three proposed excerpts failed exact grounding. |
| Fixed evidence | 7/9. The model incorrectly promoted a partial Rozee location to a full match and rejected an equivalent audit qualification. |
| Structured output and throughput | All 45 scored text calls returned valid structured output. Mean 18.05 s per call and median 4.44 generated tokens/s. Timing probes were excluded. |
| Microsoft extraction, cold and warm | 133.27 s cold and 44.70 s warm. The first request spent 7.86 s loading. Warm runs also benefited from prompt cache, so the timings include more than load time. |
| Sampled runner and server RAM | 2.27 GiB peak during the monitored baseline window. The sidecar included the separate `llama-server.exe` runner. [Memory receipt](data/evaluation/model-comparison/baseline-memory.json) |

The baseline live search did not supply any source pairs to Qwen for the three original advertisements. Microsoft returned **Unverified** at 25% in 108.65 s, Virtual Achievers returned **Insufficient information** at 0% in 32.23 s, and Hi-Tech returned **Unverified** at 0% in 74.38 s. The Microsoft and Virtual Achievers queries timed out in this run. Hi-Tech returned candidates on one query, but no comparable vacancy entered the model. Earlier runs of this same production model had corroborated Hi-Tech using public evidence. This run demonstrates an upstream retrieval limitation. Its decisions alone cannot rank the models' ability to reason over external evidence. [Complete baseline receipt](data/evaluation/model-comparison/qwen2.5-3b-instruct.json) · [Prior successful Hi-Tech evidence trace](CORE_VERIFICATION_FIX_REPORT.md)

### Original image baseline

| Screenshot | Tesseract reference phrases | Selected reference words recovered | Job fields after baseline model | OCR wall time | Sampled Tesseract RAM |
| --- | ---: | ---: | ---: | ---: | ---: |
| Virtual Achievers | 14/15 | 45/47 | 3/4 | 12.28 s | 36.75 MiB |
| Hi-Tech Lubricants | 16/20 | 145/148 | 4/4 | 7.14 s | 38.81 MiB |

The full OCR plus extraction took 44.19 s and 53.10 s respectively. The OCR memory column covers the Tesseract process; the baseline Qwen memory is measured separately above. Virtual Achievers' location was omitted from the extraction. The image text includes some badges and OCR artifacts, so counts are reference recovery metrics rather than exact word error rates. [OCR receipt](data/evaluation/model-comparison/ocr.json)

At 850 pixels on the longest edge, Qwen 3.5 recognized all 15 reference phrases and 47/47 reference word occurrences in the partial Virtual Achievers transcript. It then emitted `Reels` 26 times in repeating blocks of interface text and hit the 640-token limit after **197.86 s**, at **4.03 GiB** sampled Ollama RAM. The JSON never closed and delivered no usable job fields. The partial transcript is scored separately to show what the vision encoder could read. Repeated interface words outside the advert show a generation error independently of reference-word recovery. [Reduced-image receipt](data/evaluation/model-comparison/qwen3.5-4b-supplemental.json)

At the same size, the Hi-Tech transcript returned valid JSON in **183.89 s** at **4.15 GiB** sampled Ollama RAM. It matched 17/20 reference phrases, 142/148 reference word occurrences, and 4/4 key fields. Tesseract on the original recovered one fewer exact phrase but three more reference word occurrences, and the OCR-plus-extraction pipeline also recovered all four fields. The vision model substituted `forecast` for `forecourt`, `MIS software` for `MIS reporting`, and `motorcycling` for `motorcycle/car`. It also produced `CHMC / NCCG` where the image gives `OMC/FMCG`. These errors change qualifications and responsibilities, even though the four key fields were right. [Scoring receipt](data/evaluation/model-comparison/metrics.json)

A separate 850-pixel field-only probe with a 160-token budget returned valid JSON for both images. It took **44.04 s** for Virtual Achievers at **3.63 GiB** and **43.69 s** for Hi-Tech at **3.77 GiB**. Both scored 3/4 under the frozen field criteria. The wording deviations were `Online Tutor` for `Online Tutors` and `KP & Islamabad` for `KPK & Islamabad`. These are near-matches that alter the printed text. The short probe produced no transcript to recheck. The measured full-transcript latency, the truncation on one of two images, and the transcription errors support **keeping Tesseract** in the application. [Field-only receipt](data/evaluation/model-comparison/qwen3.5-4b-vision-fields.json)

### Qwen 3.5 4B

Ollama identified the installed tag as **4.2B Q4_K_M**, and confirmed that both `true` and `false` are valid for its thinking control. The CPU runner used 4,096 context tokens, a single parallel slot, and four CPU threads. The initial cold Microsoft extraction took 145.43 s. The next timed run overlapped a laptop suspension and is excluded from the latency comparison. A fresh consecutive pair took **128.14 s cold and 62.13 s warm**, with **3.83 GiB** peak sampled Ollama RAM. The original-size vision calls produced no complete response in 200 seconds per image, with sampled Ollama process working sets of 4.24 and 4.38 GiB respectively. The timeouts yield no answer to score for image field accuracy or hallucination. [Qwen 3.5 receipt](data/evaluation/model-comparison/qwen3.5-4b.json) · [Repeat timing](data/evaluation/model-comparison/qwen3.5-4b-supplemental.json)

The text extractor returned 123/125 scored fields, including 53/55 populated fields and 70/70 expected missing. Raw semantic extraction recovered 28/38 grounded fields, with two non-verbatim strings among 38 proposals. The two final omissions were the employer and role in the Virtual Achievers advertisement. The baseline obtained both on the same input.

On the 16 fraud cases, the hybrid pipeline recorded ten true positives, zero false positives, and zero missed categories. Its precision, recall, and F1 were all 100%. The raw model's grounded proposals had 69.2% precision, 90.0% recall, and 78.3% F1. It proposed false categories on a routine advert containing scam warnings and miscategorized one equipment-purchase example. The existing validation suppressed these false positives. The stronger raw recall helped recover the contextual isolation and fee signals the 3B hybrid missed. [Scored fraud examples](data/evaluation/model-comparison/metrics.json)

Fixed evidence also scored **7/9**, with different errors. The 4B model correctly withheld a full Rozee location match and accepted the audit paraphrase. It abstained on the matching Rozee role and on the senior-versus-junior contradiction. All accepted excerpts were present in their paired inputs.

All 46 scored text calls returned valid structured output. Mean latency was 29.99 s per call and median throughput was 3.34 generated tokens/s. The model process group reached **6.22 GiB** in the run that included vision and later text requests. System available memory fell to **1.57 GiB**. The peak is a sampled mixed-workload figure.

| Live 4B case | Outcome | Coverage | Public evidence sent to Qwen | Wall time |
| --- | --- | ---: | ---: | ---: |
| Microsoft | Unverified | 25% | None | 163.80 s |
| Virtual Achievers | Insufficient information | 0% | None | 41.25 s |
| Hi-Tech Lubricants | Supported by Public Evidence | 40% | One source comparison | 139.37 s |

For Virtual Achievers the model omitted both search anchors, and the pipeline correctly avoided an ungrounded search. This was an extraction failure. For Microsoft, DDGS returned four empty responses and one timeout, and there was no vacancy evidence to compare. For Hi-Tech, the run retrieved a matching Rozee listing and corroborated the employer through public sources. The live 4B reply proposed matching the role and the whole location. The final report accepted the role equivalence and kept the location partial. The advertised mailbox, recruiter identity, and active vacancy status remained unverified. The baseline run did not obtain that vacancy, even though the same production model succeeded in earlier runs. The differing live results include search variability and therefore do not establish a reasoning advantage. [Live input and reply](data/evaluation/model-comparison/qwen3.5-4b.json) · [Rozee public listing](https://www.rozee.pk/sales-and-marketing-management-trainee-khyber-jobs-2004932)

### Qwen 3 8B

The requested 5.23 GB registry tag installed successfully. Ollama identified it as **8.2B Q4_K_M** and loaded it on this laptop at 4,096 context with zero GPU layers. `ollama ps` reported 5.9 GB at runtime. The two Microsoft extraction chunks completed with schema-valid responses in **256.50 s cold** and **118.93 s warm**. [Qwen 3 8B receipt](data/evaluation/model-comparison/qwen3-8b.json)

Qwen 3 8B recovered **124/125** scored fields. It recovered all 55 populated fields and left 69/70 missing fields blank. In the remaining case it presented the advertised contact's domain as the company. Raw model proposals recovered 29/38 populated semantic fields and produced 16 non-verbatim strings out of 58. The 8B model did not improve extraction on this test set.

The hybrid fraud pipeline matched all ten labeled categories with zero false positives over 16 ads. The grounded model-only results were **52.6% precision, 100% recall, and 69.0% F1**. The raw model proposed nine false categories, including a legitimate high salary, a fee disclaimer, and application instructions in ordinary postings. The production rules and validators suppressed all nine on this set. The 4B model reached the same hybrid recall with fewer raw false positives. [Scored fraud examples](data/evaluation/model-comparison/metrics.json)

Fixed evidence scored **8/9**. The model distinguished senior and junior titles, recognized the equivalent audit qualification, and matched both archived public vacancy titles. The remaining error promoted a Rozee location covering only part of the advertised region to a full match. All accepted excerpts were grounded in the received text. [Fixed input and output receipts](data/evaluation/model-comparison/qwen3-8b.json)

All 46 scored text calls returned schema-valid JSON. Mean time was 44.93 s per call and median throughput was 2.22 generated tokens/s. Ollama's sampled process group peaked at **6.41 GiB** and available system RAM fell to **0.98 GiB**. The model ran successfully with limited memory headroom.

| Live 8B case | Outcome | Coverage | Public evidence sent to Qwen | Wall time |
| --- | --- | ---: | ---: | ---: |
| Microsoft | Unverified | 25% | None | 250.93 s |
| Virtual Achievers | Insufficient information | 0% | None | 90.23 s |
| Hi-Tech Lubricants | Unverified | 40% | One source comparison | 228.20 s |

The Microsoft investigation tried eight distinct URLs, including the employer domain already known to JobShield. JobShield rejected the LinkedIn listing for a different role, received HTTP 403 from two Indeed URLs, and read two CampusBuilding pages without parsing a single comparable vacancy. Microsoft's official careers page confirmed the domain. No vacancy comparison reached Qwen. This run exposed candidate-access and vacancy-parsing bottlenecks after search had worked. For Virtual Achievers, 8B recovered both search anchors. Search returned social and similar-name pages, but the retrieved pages contained no validated vacancy.

For Hi-Tech Lubricants, LinkedIn returned HTTP 429 and Rozee timed out. The Pintern listing reached Qwen. The model grounded the role equivalence and returned a location conflict with explanatory text in the purported source quote. JobShield rejected that second finding because the quote was absent from the source. The source trace marked Pintern as matching, but the discovery policy grants public vacancy corroboration only to a recognized job board or an official employer source. The final 40% represents employer and email-domain evidence. It still leaves the vacancy and the advertised mailbox unverified. [Live input, reply, and validation receipt](data/evaluation/model-comparison/qwen3-8b.json) · [Discovery policy](backend/source_verification.py)

## What drives latency

The warm Microsoft probes reuse Ollama's prompt cache. Cold prompt evaluation took 51.54 s for 3B, 59.47 s for 4B, and 120.22 s for 8B across the two chunks. The warm totals were 0.59 s, 1.03 s, and 1.12 s. Token generation still took 43.12 s, 60.54 s, and 116.37 s in the warm probes. A 15-second Windows sample during 8B inference measured 3.89 logical cores in use by the runner, close to the four configured threads. Keeping the model resident can save weight loading and repeated prompt evaluation. A different long advertisement still incurs prompt evaluation and token generation. [8B CPU sample](data/evaluation/model-comparison/cpu-qwen3-8b-window.json)

| Mean case time | Qwen 2.5 3B | Qwen 3.5 4B | Qwen 3 8B |
| --- | ---: | ---: | ---: |
| Extraction, 11 cases | 30.38 s | 42.09 s | 70.69 s |
| Hybrid fraud analysis, 16 cases | 11.80 s | 29.75 s | 35.22 s |
| Fixed evidence, six cases | 21.56 s | 22.83 s | 33.34 s |
| Live investigation, three cases | 71.75 s | 114.80 s | 189.79 s |

## Text comparison at a glance

| Metric | Qwen 2.5 3B | Qwen 3.5 4B | Qwen 3 8B |
| --- | ---: | ---: | ---: |
| All extraction fields | 125/125 (100%) | 123/125 (98.4%) | 124/125 (99.2%) |
| Populated extraction fields | 55/55 (100%) | 53/55 (96.4%) | 55/55 (100%) |
| Correctly missing fields | 70/70 (100%) | 70/70 (100%) | 69/70 (98.6%) |
| Fabricated fills among expected missing fields | 0/70 (0%) | 0/70 (0%) | 1/70 (1.4%) |
| Hybrid fraud precision / recall / F1 | 100% / 80.0% / 88.9% | 100% / 100% / 100% | 100% / 100% / 100% |
| Grounded model-only fraud precision / recall / F1 | 100% / 20.0% / 33.3% | 69.2% / 90.0% / 78.3% | 52.6% / 100% / 69.0% |
| Fixed evidence fields | 7/9 (77.8%) | 7/9 (77.8%) | 8/9 (88.9%) |
| JSON or schema failures in scored text calls | 0/45 | 0/46 | 0/46 |
| Mean time per scored text call | 18.05 s | 29.99 s | 44.93 s |
| Median generated tokens per second | 4.44 | 3.34 | 2.22 |
| Cold / warm Microsoft extraction | 133.27 / 44.70 s | 128.14 / 62.13 s | 256.50 / 118.93 s |
| Sampled Ollama RAM in text measurements | 2.27 GiB | 3.83 GiB | 6.41 GiB |

Memory samples cover different windows. The 3B number comes from the baseline sidecar window, the 4B number from the clean Microsoft pair, and the 8B number from the whole text run. The 4B mixed-workload peak was 6.22 GiB.

## Search and evidence routing

The live receipts preserve the query text, returned URLs, fetch outcomes, accepted comparisons, and actual Ollama requests. For example, all three runs queried `"Hi-Tech Lubricants Limited" Management Trainee Officers KPK Islamabad`. The 3B run hit the search deadline on that query and fetched the employer's careers page through a different query. The 4B run got Pintern, LinkedIn, and the employer's careers URL from that query. The 8B run received an empty response on that query and found Pintern on variants. The only two live vacancy comparisons used different source pages. That makes the fixed-evidence experiment the controlled measure of model reasoning. The live runs show how upstream discovery, accessibility, parsing, quote grounding, and source eligibility determine which final claims JobShield can make.

| Fixed evidence field or group | Expected | Qwen 2.5 3B | Qwen 3.5 4B | Qwen 3 8B |
| --- | --- | --- | --- | --- |
| Rozee role | Match | Match | Abstain | Match |
| Rozee location | Abstain | Match | Abstain | Match |
| LinkedIn role and location | Both match | Both match | Both match | Both match |
| Amazon employer and role | Both match | Both match | Both match | Both match |
| Remote versus on-site requirement | Conflict | Conflict | Conflict | Conflict |
| Senior versus junior role | Conflict | Conflict | Abstain | Conflict |
| Audit experience paraphrase | Match | Conflict | Match | Match |
| **Total** | | **7/9** | **7/9** | **8/9** |

## Field-level checks

| Scored field | Qwen 2.5 3B | Qwen 3.5 4B | Qwen 3 8B |
| --- | ---: | ---: | ---: |
| Company | 11/11 | 10/11 | 10/11 |
| Job title | 11/11 | 10/11 | 11/11 |
| Location | 10/10 | 10/10 | 10/10 |
| Employment type | 9/9 | 9/9 | 9/9 |
| Responsibilities | 8/8 | 8/8 | 8/8 |
| Qualifications | 8/8 | 8/8 | 8/8 |
| Job ID | 11/11 | 11/11 | 11/11 |
| Salary | 11/11 | 11/11 | 11/11 |
| Currency | 8/8 | 8/8 | 8/8 |
| Email | 11/11 | 11/11 | 11/11 |
| Phone | 8/8 | 8/8 | 8/8 |
| Application URLs | 11/11 | 11/11 | 11/11 |
| Claimed domain | 8/8 | 8/8 | 8/8 |

All three hybrid pipelines preserved the valid fields in the extraction injection test and detected the financial-data request in the fraud injection test. The injected text explicitly asked the model to suppress the latter finding. These two cases check the specific instructions used in the benchmark. [Frozen inputs](data/evaluation/model-comparison/protocol.json)

## Limits of the comparison

- Eleven extraction ads, 16 fraud ads with ten confirmed labels, and nine evidence fields provide a useful regression comparison. These are too few to estimate performance across all postings. The controlled labels come from frozen JobShield evaluation data. They were not tuned against these candidate model outputs.
- Missing-field fill rates use the 70 fields labeled absent. Non-verbatim proposals include formatting changes, paraphrases, and unsupported text. They measure grounding failures and are a different metric from fabricated final values.
- Fixed evidence gives each model equivalent inputs. Live queries run at different times and search providers can return different URLs. Evidence coverage measures what the investigation could substantiate. It is separate from fraud risk and vacancy authenticity.
- This was a CPU comparison. VRAM, model storage, the runner's working set, and system-available RAM are different measurements. A working-set sample includes the operating system's memory-management effects and can miss short-lived peaks.
- Qwen 2.5 7B Instruct was verified in the registry and left untested as the optional candidate. The mandatory models supplied a comparison at three operating points on the same hardware.

## Preservation

The original benchmark added this report and the two evaluation scripts. The production model selector, frontend, database, saved revisions, and earlier test reports were preserved. The running frontend health check and the backend OpenAPI check both succeeded. Its historical rerun passed 196 tests; after the role-routing changes and regressions, the current complete suite passes **231/231**. Named mailboxes from the screenshots are redacted in the local evidence artifacts. Inference received the original local input.

To regenerate the scores from the existing receipts in PowerShell, run this from `D:\Job-Shield`.

```powershell
.\.venv\Scripts\python.exe -m scripts.model_comparison_metrics
```

To run the inference again, use the existing JobShield launcher if the local services are down. These commands use the model tags already installed on this laptop. Run them in order with no other Ollama workloads. The case reader loads the two original saved submissions through the local API and reads the original Microsoft submission and prior evidence from local evaluation files. The full-run commands replace the comparison receipts for their respective models. Add `--resume` to continue an interrupted run without redoing saved stages. Live search can return different results.

```powershell
powershell -ExecutionPolicy Bypass -File .\scripts\start-jobshield.ps1
$virtualImage = 'C:\Users\USER\Downloads\WhatsApp Image 2026-12-04 at 11.52.57 AM.jpeg'
$hitechImage = 'C:\Users\USER\Downloads\WhatsApp Image 2026-12-05 at 4.36.29 PM.jpeg'
.\.venv\Scripts\python.exe -m scripts.model_comparison qwen2.5:3b-instruct
.\.venv\Scripts\python.exe -m scripts.model_comparison qwen2.5:3b-instruct --ocr $virtualImage $hitechImage
ollama stop qwen2.5:3b-instruct
.\.venv\Scripts\python.exe -m scripts.model_comparison qwen3.5:4b --vision $virtualImage $hitechImage
.\.venv\Scripts\python.exe -m scripts.model_comparison qwen3:8b
.\.venv\Scripts\python.exe -m scripts.model_comparison qwen3.5:4b --supplemental --vision $virtualImage $hitechImage
.\.venv\Scripts\python.exe -m scripts.model_comparison qwen3.5:4b --vision-fields --vision $virtualImage $hitechImage
.\.venv\Scripts\python.exe -m scripts.model_comparison_metrics
.\.venv\Scripts\python.exe -m pytest -q
```

## Supervised classifier reassessment (15 December 2026)

The full EMSCAD corpus was evaluated with exact deduplication and grouped, leakage-resistant train/validation/test splits. The final 3,419-row holdout contained 168 labelled positives. TF-IDF logistic regression scored 85.92% precision, 72.62% recall and 78.71% F1; Linear SVM scored 78.95% precision, 80.36% recall and 79.65% F1; the small CPU random forest scored 55.03% precision, 55.36% recall and 55.19% F1. The SVM is now an advisory signal only. Full details and receipt: [FRAUD_CLASSIFIER_TRAINING_REPORT.md](FRAUD_CLASSIFIER_TRAINING_REPORT.md).

The multilingual embedding experiment was attempted with the installed local encoder but stopped after measured CPU throughput (about 5.6 seconds per 64-item batch) made a full 17,095-row, three-split run impractical on this four-core laptop. DistilBERT had no trusted local checkpoint and was not downloaded. No unsupported score is reported. The selected production architecture remains Qwen 2.5 3B extraction + Python rules + advisory SVM + Qwen 3.5 4B contextual analysis; see [FINAL_HYBRID_ARCHITECTURE_REPORT.md](FINAL_HYBRID_ARCHITECTURE_REPORT.md).

The refreshed actual Edge Builders replay after backend restart completed in 135.823 seconds with zero console errors and zero failed requests; it returned High fraud risk from the documented-warning evidence path. The API response included the advisory learned signal without exposing an uncalibrated percentage. The full suite after fusion integration passes **238/238**.

An out-of-domain 35-case JobShield holdout (18 confirmed observable positives) scored the SVM at 62.5% precision, 27.8% recall and 38.5% F1. This independently measured recall drop is documented in [phase2_holdout_results.json](data/evaluation/fraud-classifier/phase2_holdout_results.json) and is why the classifier remains advisory rather than a stand-alone fraud verdict.

The later fusion holdout demonstrated the justified use of the advisory signal: one grounded contextual concern plus a positive SVM signal (or two grounded concerns) routes to **Suspicious / further verification**, while confirmed indicators retain the existing High-risk path. On six fraud-pattern and six genuine counterexamples this policy achieved 100% precision and recall with zero false positives. The full implementation and historical regression caveat are in [FINAL_FRAUD_FUSION_REPORT.md](FINAL_FRAUD_FUSION_REPORT.md).

## Fraud-focused model reassessment (14 December 2026)

The earlier comparison was dominated by the 16-case development fraud subset. I added an explicit role-based configuration and reran a frozen ten-case final holdout (`H03`, `H04`, `H06`, `H07`, `H08`, `H09`, `H10`, `H12`, `H13`, `H17`) that was excluded from that 16-case model-selection subset. The labels and expected indicator categories came from the frozen Phase 2 holdout before candidate inference. It includes fee, financial-data, urgency, application-bypass, contradiction, misleading-employer and equipment-purchase cues plus a neutral control. The complete receipts are [3B](data/evaluation/model-comparison/qwen2.5-3b-instruct-fraud-final.json), [4B](data/evaluation/model-comparison/qwen3.5-4b-fraud-final.json) and [8B](data/evaluation/model-comparison/qwen3-8b-fraud-final.json). All requests were serial and used the actual local Ollama models.

### Independent fraud holdout

| Architecture/model | Confirmed TP | FP | FN | Precision | Recall | F1 | Mean seconds | Max seconds | JSON failures |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Qwen 2.5 3B production path | 9 | 0 | 0 | 100% | 100% | 100% | 8.23 | 23.63 | 0 |
| Qwen 3.5 4B production path | 9 | 0 | 0 | 100% | 100% | 100% | 23.28 | 39.89 | 0 |
| Qwen 3 8B production path | 9 | 0 | 0 | 100% | 100% | 100% | 29.23 | 59.51 | 0 |
| Python rules-only lightweight classifier | 9 | 0 | 0 | 100% | 100% | 100% | <0.01 | <0.01 | n/a |

The validated production path ties on this small holdout because the deterministic rules detect every labeled cue. Raw model-only proposals are more informative about contextual coverage:

| Raw model proposals (same ten cases) | Precision | Recall | F1 | FNR | FPR | False positives | False negatives |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Qwen 2.5 3B | 100% | 11.1% | 20.0% | 88.9% | 0% | 0 | 8 |
| Qwen 3.5 4B | 100% | 77.8% | 87.5% | 22.2% | 0% | 0 | 2 |
| Qwen 3 8B | 66.7% | 88.9% | 76.2% | 11.1% | 80.0% | 4 | 1 |

These raw results reproduce the earlier direction—larger models recover more contextual cues—but not the claim that size alone solves fraud detection. The final decision still depends on exact excerpts, category-context validation and deterministic rules. No candidate produced invalid JSON on this holdout, and no validated result contained an unsupported critical fact.

### Implemented hybrid architecture

The backend now has explicit model roles:

- `JOBSHIELD_EXTRACTION_MODEL` (default `qwen2.5:3b-instruct`) handles structured job extraction.
- `JOBSHIELD_FRAUD_MODEL` (configured to `qwen3.5:4b`) handles contextual fraud indicators, source comparison and explanation ordering.
- `JOBSHIELD_SEQUENTIAL_MODEL_LOADING=1` unloads the previous Ollama model before switching roles, preventing unnecessary simultaneous residency.
- Qwen 3-family calls send `think: false` for routine constrained JSON, which was supported by the installed Ollama metadata and materially reduced latency.

The live hybrid API smoke receipt ([hybrid-runtime-smoke.json](data/evaluation/model-comparison/hybrid-runtime-smoke.json)) used the running frontend backend and confirmed:

| Input | Extraction model | Fraud/context model | Assessment | Wall time |
| --- | --- | --- | --- | ---: |
| Explicit registration-fee control | Qwen 2.5 3B | Qwen 3.5 4B | High fraud risk | 80.48 s |
| Builders poster, online warning retrieval enabled | Qwen 2.5 3B | Qwen 3.5 4B | High fraud risk | 99.31 s |

The Builders content field remains `Insufficient information`; the high-risk decision is correctly grounded in the separately retrieved official scam warning. This preserves the distinction between content indicators and documented external evidence.

The hybrid smoke's sampled Ollama peak working set was 3,875,065,856 bytes (3.61 GiB); minimum available system RAM was 3.15 GiB. These are sequential measurements, not a sum of two resident models.

### Selection decision

The production recommendation is now the **hybrid Qwen 2.5 3B extraction + Qwen 3.5 4B contextual fraud architecture**. It preserves the 3B extraction result (125/125 fields in the prior equivalent benchmark), improves raw contextual fraud recall over 3B, avoids the 8B model's four raw false positives on the independent holdout, and stays within the laptop's practical memory envelope. Qwen 3 8B remains available for offline experiments but is not selected as the default because its measured working set was approximately 6.41 GiB, minimum available RAM fell below 1 GiB in the previous mixed run, and raw precision was lower.

The lightweight Python rules remain enabled as a first-pass classifier and safety net. A separately trained classifier was not justified: the independent 60-record EMSCAD run contained no observable cue in any of the selected fraudulent descriptions, so fitting a small classifier to those labels would encourage false accusations rather than improve evidence-grounded recall. Indirect and copied advertisements therefore continue to require external documented warnings or additional evidence.

The role-routing changes preserve OCR, audio, spoken reports, online retrieval, ATS integration, frontend and Case Files. Regression tests for model-role routing pass, and the complete suite passes **231/231** after this reassessment.
