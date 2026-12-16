# Fraud classifier training report

## Scope and reproducibility

This is a measured CPU experiment on the complete local `data/evaluation/fake_job_postings.csv` corpus, not a claim that historical labels are a perfect description of modern recruitment fraud. The receipt is [training_receipt.json](data/evaluation/fraud-classifier/training_receipt.json) and the dataset SHA-256 is `59253295129d8b6a27607f9904f7d4ddf4dbb0ee35e079c7eb51b58b5e62bf60`.

The run used 17,880 rows (17,014 labelled genuine and 866 labelled fraudulent). After removing 785 exact normalized-text duplicates, 17,095 rows remained. A fixed `StratifiedGroupKFold` split kept title/company/opening-description near-duplicate groups together: train 10,257 (506 positive), validation 3,419 (168 positive), and final test 3,419 (168 positive). The fraud label was never included as a feature. Fields were title, location, department, company profile, description, requirements and benefits; URL/email placeholders were removed.

## Final holdout results

Thresholds were selected on validation only. Metrics below are from the untouched test fold.

| Model | Precision | Recall | F1 | PR-AUC | ROC-AUC | FPR | FNR | Confusion matrix (TN, FP, FN, TP) |
|---|---:|---:|---:|---:|---:|---:|---:|---|
| TF-IDF logistic regression | 85.92% | 72.62% | 78.71% | 0.878 | 0.988 | 0.62% | 27.38% | 3231, 20, 46, 122 |
| TF-IDF linear SVM | **78.95%** | **80.36%** | **79.65%** | **0.904** | 0.988 | 1.11% | **19.64%** | 3215, 36, 33, 135 |
| TF-IDF random forest (small CPU baseline) | 55.03% | 55.36% | 55.19% | 0.612 | 0.955 | 2.34% | 44.64% | 3175, 76, 75, 93 |

The SVM was selected as the advisory classifier because it had the highest holdout F1/recall and lower false-negative rate than logistic regression. It is not a calibrated probability model, so the application does not display its decision value as a percentage.

## Models that could not be fairly scored

The requested multilingual `paraphrase-multilingual-MiniLM-L12-v2` encoder is installed locally. A full 17,095-row encoding was attempted with actual local inference. On this four-core CPU it sustained about 5.6 seconds per 64-item batch; after 4/161 training batches the run was stopped to avoid a multi-hour, multi-split experiment and memory contention with the live application. No embedding metric or artifact is used. DistilBERT was not run because no trusted local checkpoint was installed and no arbitrary network download was permitted. These are recorded as unavailable, not fabricated scores.

TF-IDF feature fitting took 230.53 seconds. Test inference was 0.144 seconds (logistic), 0.083 seconds (SVM) and 0.024 seconds (forest); peak process RSS was approximately 1.58–1.70 GiB. The forest was intentionally reduced to ten trees and 1,500 word features for the hardware-compatible baseline.

## Production use and safety

`backend/fraud_classifier.py` loads the frozen SVM and vectorizer lazily. `content_risk.Assessment.learned_signal` reports only `pattern_associated`, `no_pattern_detected` or `unavailable`, plus a clear advisory note. It never changes vacancy authenticity, never overrides quote-grounded Python rules or Qwen evidence validation, and never turns a positive corpus pattern into a fraud accusation. Missing artifacts degrade to `unavailable` with no exception suppression.

The statistical corpus is historically imbalanced and contains labels that do not always expose an observable scam cue. Therefore the signal is a triage feature for the hybrid architecture, not a stand-alone detector. Modern documented scam reports, copied legitimate ads, recruiter identity and public-vacancy evidence remain separate checks.

As an independent domain check, the frozen 35-case JobShield holdout (18 cases with confirmed observable indicators) was scored without retraining. The SVM produced TN=14, FP=3, FN=13, TP=5: precision 62.5%, recall 27.8%, F1 38.5%, FPR 17.6% and FNR 72.2%. This measured domain drop is why the signal remains advisory and why the production decision still requires grounded rules/Qwen evidence. Receipt: [phase2_holdout_results.json](data/evaluation/fraud-classifier/phase2_holdout_results.json).

## Commands

```powershell
.\.venv\Scripts\python.exe scripts\train_fraud_classifiers.py
.\.venv\Scripts\python.exe -m pytest tests/test_fraud_classifier.py -q
```

