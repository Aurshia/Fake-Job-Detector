# JobShield Phase 5 test report

**Phase 5 passed the core safety and regression checks.** The hybrid matched 53 of 55 exact decision labels. Both differences were safe abstentions. A separate source-label defect is described below.

## Baseline and protocol

The repository audit reviewed the existing Phase 1–4 extraction, content analysis, source verification and investigation reports. The complete baseline suite passed 159 tests. Git checkpoint `e9ddce8` and branch `backup/phase-4-validated` preserve that state. The prior frozen datasets and reports remain available at the checkpoint.

The new holdout contains 55 scenarios and 53 distinct input texts. It includes a deliberate identical-description pair and a repeated incomplete example. The examples cover published-looking vacancies, professional scam simulations, matched vacancies with payment requests, altered application URLs, an approved Workday tenant, mismatched vacancy IDs or terms, missing sources and prompt injection. The expected fields, categories, vacancy statuses and decisions were recorded before inference. All employers' synthetic vacancy paths were intercepted by the fixture transport. The model ran locally through Ollama 0.40.17 using Qwen2.5 3B Instruct. [Frozen scenarios](data/samples/phase5_holdout.jsonl)

The hybrid benchmark uses the unified pipeline and a controlled webpage response. The deterministic baseline runs the same component code with empty model proposals and no model inference. That baseline is an evaluation comparison, separate from the application’s outage handling. The active application treats an unavailable model as a partial analysis.

Extraction accuracy measures exact matches on explicitly labeled expectations. Fraud metrics count confirmed indicator category by scenario. The grounding check validates text positions, report references and supported semantic excerpts. False reassurance means assigning the verified-low label when the oracle expects another outcome. Incorrect high-risk accusation means assigning High fraud risk when it was not expected. These measurements describe a controlled holdout.

The deterministic baseline exposed a label defect in H5-52. The fixture expects an official vacancy match for Harbor Oak Fabrication, which is outside the registry. The text still supports the expected High fraud risk result because it contains a mandatory fee. The original source expectation is retained in the score. The repeated-copy pair H5-42 and H5-43 expects Unverified separately, while Insufficient information is also an acceptable abstention for the uncertainty metric.

## Hardware and profiling

The target laptop reports 16,985,698,304 bytes of physical RAM and an AMD Radeon 550X with 2 GiB of dedicated memory. Ollama reports that this request path runs Qwen on CPU. The evaluator samples working set and CPU consumption of its Python process and the Ollama process tree by process name, as well as overall system utilization. Working sets may include shared pages. CPU percentage across processes can exceed 100% because 100% represents one logical core in the process measurements.

Phase 4 already instrumented the original Microsoft paste with two extraction and two content model attempts and no extra semantic or explanation inference. Its authenticated API wall times were 178.255 seconds cold and 45.705 seconds warm. The cold/warm gap includes model load and inference variability. Ollama reports roughly 2.3 GB resident while the runner is loaded. Its default residency is five minutes. A longer keep-alive has a memory cost and cannot make every long answer as fast as a warm cached prompt. [Phase 4 raw timings](data/evaluation/phase4-microsoft-timing.json) · [Ollama local FAQ](https://docs.ollama.com/faq)

| Metric | Hybrid | Deterministic |
| --- | ---: | ---: |
| Exact extraction fields | 425/425 | 425/425 |
| Present extraction fields | 347/347 | 347/347 |
| Confirmed indicators | 11 TP, 0 FP, 0 FN | 11 TP, 0 FP, 0 FN |
| Indicator precision, recall and F1 | 100% each | 100% each |
| Vacancy status agreement | 54/55 | 52/55 |
| Exact overall assessment | 53/55 | 51/55 |
| False reassurance | 0/43 | 0/43 |
| Incorrect High fraud risk | 0/47 | 0/47 |
| Appropriate uncertainty | 25/25 | 25/25 |
| Evidence checks | 705/705 | 709/709 |
| Mean end-to-end time | 20.734 s | 0.011 s |
| Median end-to-end time | 18.379 s | 0.006 s |
| Slowest case | 51.365 s | 0.223 s |

The two semantic calls recovered the qualification and application-instruction conflicts (H5-41 and H5-50). The deterministic run left them unverified. The copied pair and the out-of-registry label defect were retained in the reported totals. No decision safeguard or frozen label was changed. Exact extraction and indicator scores reflect a small set with explicit labels and mostly overt risk cues. The independent Phase 2 benchmark still documents missed indirect indicators. Registry coverage and recruiter identity remain limited.

A companion profiler tracked 949 one-second samples after the first few cases and included Windows' separately named `llama-server.exe`. Ollama and runner aggregate working set peaked at **2,279.0 MiB**. Mean aggregate process CPU was **389.57%**, or about 3.90 logical cores. Mean system CPU was **64.13%** and minimum available memory was **3,965.1 MiB**. The benchmark Python process peaked at **105.0 MiB**. The embedded sampler originally missed the runner name, so the Ollama figures here use the corrected companion profile. [Full holdout and raw model outputs](data/evaluation/phase5-holdout.json) · [Process samples](data/evaluation/phase5-process-profile.json)

Regression suite after evaluation: **159/159 passed**. This phase's new evaluation used controlled sources. The previous authenticated live text audit remains documented separately. [Phase 4 report](PHASE_4_TEST_REPORT.md)

## Reproduction

```powershell
.venv/Scripts/python.exe -m pytest -q
.venv/Scripts/python.exe -m scripts.phase5_evaluate data/samples/phase5_holdout.jsonl --sha256 3362331C8C693E2C826E7F6280DD8DFEC9383CF39B88370DD84587002A4759E1 --output data/evaluation/phase5-holdout.json
```
