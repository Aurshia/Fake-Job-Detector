# JobShield — fraud screening upgrade (candidate)

Install on `jobshield-repair`. This does not require the separate no-URL update, modify retrieval files, train a model, or use paid APIs. It preserves the current decision logic, exact evidence checks and local API. The user must still complete the no-URL search repair separately if desired.

## Install (PowerShell)

From `D:\JobShield-repair`, after extracting this ZIP to Downloads:

```powershell
$python = 'D:\Job-Shield\.venv\Scripts\python.exe'
$fix = "$HOME\Downloads\jobshield-fraud-upgrade\apply_fraud_upgrade.py"
& $python $fix .
& $python $fix . --apply
& $python -m pytest -q
```

The dry run validates all exact edit anchors and syntax and never edits files. The apply step backs up the two edited files under `data/evaluation/fraud-upgrade-backup`. Keep your prior work; do not reset the branch. Check `git diff` and `git status` before committing. Never commit `.env`, model weights, private reports, or datasets.

## Pretrained model installation (once)

The experimental model is `MoritzLaurer/deberta-v3-xsmall-zeroshot-v1.1-all-33`, MIT license, English zero-shot classifier, 142 MB safetensors weights. Pinned revision `262ae02f29173eec1c250f90804dc7edc677dcff`; SHA-256 of model weights checked by installer. It uses the existing Transformers and CPU PyTorch dependencies. Only the public model download needs internet. No submitted ad is sent to Hugging Face. Runtime uses local files and no remote code.

```powershell
& $python -m scripts.install_fraud_model
```

If a missing dependency is reported, install only that dependency using the same Python environment; do not upgrade all dependencies. The existing requirements already specify transformers and sentence-transformers. If the download is unavailable, rules and Qwen still work. This candidate has not been run with actual model weights in the assistant environment.

## Run

In backend terminal, after stopping old backend:

```powershell
cd D:\JobShield-repair
$env:JOBSHIELD_FRAUD_CLASSIFIER = '1'
& 'D:\Job-Shield\.venv\Scripts\python.exe' -m uvicorn backend.main:app --host 127.0.0.1 --port 8771
```

Restart frontend in the other terminal:

```powershell
cd D:\JobShield-repair
$env:JOBSHIELD_API_URL = 'http://127.0.0.1:8771'
& 'D:\Job-Shield\.venv\Scripts\python.exe' -m streamlit run frontend/app.py --server.port 8772
```

Use any current investigation mode. Fraud content screening is independent of URL retrieval; offline mode suffices to detect concrete warnings. The original overall assessment still uses the existing evidence rules. The added fraud screening result explains whether concrete warnings were found, or whether the experimental classifier recommends review. Its score is the maximum relative entailment support across bounded token windows for two fixed hypotheses; it is not a calibrated fraud probability. Partial/unsupported/unavailable results are reported explicitly. Roman Urdu detection is only a heuristic; model is English and has not been validated on Urdu or Roman Urdu. A low score never certifies a job. No classification threshold was fitted to the user's images.

## Evaluation (actual model, on your machine)

Your earlier project reported `data/evaluation/fake_job_postings.csv`. If it is in the original worktree, point to it directly without copying into Git. First run a fast rules-only benchmark, then a 200-example classifier benchmark on the same fixed holdout sample:

```powershell
$csv = 'D:\Job-Shield\data\evaluation\fake_job_postings.csv'
Test-Path $csv
& $python -m scripts.evaluate_fraud_upgrade $csv --rules-only --per-class 100 --output data/evaluation/fraud-rules
& $python -m scripts.evaluate_fraud_upgrade $csv --per-class 100 --output data/evaluation/fraud-upgrade
```

Optional (longer): add `--with-llm` to evaluate actual Qwen + rules on the same sample. Use `--per-class 0` for the complete grouped holdout (substantially slower), which gives metrics under its observed class distribution. The 100-per-class sample is fraud-enriched; its precision cannot be generalized to ordinary recruitment traffic. Output includes dataset SHA-256, split seed, per-case identifiers (no ad text), confusion matrix, precision, recall including missed/abstained fraud, F1, false positive rate, coverage, and elapsed time. The experimental hybrid counts confirmed rule warnings or high classifier scores as **review flags**, not confirmed fraud. Majority baseline predicts no fraud. The prior historical EMSCAD results are not directly comparable to this new grouped split. Exact normalized duplicate and conflicting labels are removed; common exact descriptions and company profiles are grouped before the split. This does not guarantee near-duplicate or pretraining-data exclusion. No model selection or threshold tuning on this holdout.

For independently labeled modern ads, create a CSV with `description` and `fraudulent` (0 or 1), optional title/company profile/location etc., and use `--independent --per-class 0`. Keep this set untouched until development is finished. Include genuine offline jobs, real scams with reliable evidence, copied listings with altered channels (clearly labeled synthetic), various employers, and language/media conditions. Do not label uncertain cases as genuine/fraud; test abstention separately. Do not treat synthetic adversarial regression results as real-world accuracy. For media, benchmark OCR/transcription separately and then the complete pipeline using reviewed and unreviewed inputs. For final end-to-end evaluation record verification and fraud risk separately, including incorrect reassurances.

Dataset source: https://www.kaggle.com/datasets/shivamb/real-or-fake-fake-jobposting-prediction (EMSCAD, historical dataset). Model source: https://huggingface.co/MoritzLaurer/deberta-v3-xsmall-zeroshot-v1.1-all-33 .

## Validation status

33 standalone tests passed in the assistant's Python environment; they use mocked inference for score behavior and real supplemental rules for text checks. Six integration cases are provided but were not executed against the full repo. Python source compiles. The exact 9 edit anchors were checked against the published GitHub branch. Direct GitHub clone and Hugging Face download were unavailable in the execution environment; the full regression suite, real weights inference, dataset evaluation and browser validation remain outstanding. No claim of improved population-level recall/precision is made. The classifier stays experimental pending independent measurements.
