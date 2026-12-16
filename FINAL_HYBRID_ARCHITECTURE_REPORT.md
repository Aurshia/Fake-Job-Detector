# Final hybrid fraud-detection architecture

## Implemented architecture

The production pipeline now executes sequentially on the local laptop:

1. Qwen 2.5 3B Instruct performs structured extraction.
2. Deterministic Python rules inspect the complete original advertisement and produce quote-bounded indicators.
3. The TF-IDF Linear SVM trained on the full EMSCAD corpus adds an advisory corpus-pattern signal.
4. Qwen 3.5 4B performs contextual fraud analysis, source comparison and explanation ordering.
5. Quote validation, category context checks, documented-scam evidence and vacancy provenance remain authoritative. The learned signal cannot authenticate a vacancy or override abstention safeguards.

The roles are configured by `JOBSHIELD_EXTRACTION_MODEL` and `JOBSHIELD_FRAUD_MODEL`. Ollama unloads the previous role before loading the next, so the 4B model is not resident alongside the 3B model unnecessarily.

## Why the SVM is advisory only

On a leakage-resistant 3,419-row EMSCAD holdout, TF-IDF SVM achieved 78.95% precision, 80.36% recall and 79.65% F1 (36 false positives, 33 false negatives). That is useful triage performance, but not sufficient to accuse an advertisement without grounded evidence. Logistic regression scored 78.71% F1; the small random forest scored 55.19% F1. Multilingual embedding full-corpus scoring was attempted and stopped after measured CPU throughput made a complete run impractical; DistilBERT had no trusted local checkpoint. Details and receipts are in [FRAUD_CLASSIFIER_TRAINING_REPORT.md](FRAUD_CLASSIFIER_TRAINING_REPORT.md).

## Existing Qwen comparison and live validation

The separate ten-case fraud holdout reported raw model-only recall of 11.1% (Qwen 2.5 3B), 77.8% (Qwen 3.5 4B) and 88.9% (Qwen 3 8B). Qwen 3 had four raw false positives; the 4B model had none. With existing deterministic rules and quote validation, all three recovered the nine observable positive categories in that small holdout. The selected 3B-extraction/4B-context arrangement therefore improves contextual coverage without selecting the slower, higher-memory 8B path.

Actual API smoke tests using this arrangement returned High fraud risk for an explicit registration-fee control in 80.48 seconds and for the Builders documented-warning workflow in 99.31 seconds. Sampled Ollama RSS peaked at 3,875,065,856 bytes (3.61 GiB), with minimum available system RAM of 3.15 GiB. The real Edge Builders workflow completed in 105.959 seconds with zero console errors and zero failed requests; screenshot: `data/evaluation/root-cause/builders-browser-investigation.png`.

## Regression and compatibility

`Assessment.learned_signal` is optional and backward-compatible with saved reports. Text, image, audio, OCR, ATS, online retrieval, spoken reports, Case Files and frontend schemas remain unchanged. The new tests cover available/unavailable classifier artifacts and preservation of the unverified-authenticity contract. The complete suite should be rerun with:

```powershell
.\.venv\Scripts\python.exe -m pytest -q
```

## Remaining limitations

- EMSCAD is a historical benchmark and does not represent every modern scam pattern; its labels sometimes lack observable evidence.
- The SVM is not calibrated and the application intentionally exposes no percentage.
- Corpus-pattern matches can be wrong for copied legitimate advertisements and novel legitimate roles.
- Full multilingual embedding and DistilBERT comparisons were not completed on this laptop; no unsupported cloud or checkpoint download was used.
- Public evidence, recruiter identity and vacancy authenticity remain separate and may correctly abstain.

On the independent 35-case JobShield holdout (18 confirmed observable positives), the SVM alone scored 62.5% precision, 27.8% recall and 38.5% F1 (3 false positives, 13 false negatives). This out-of-domain result confirms the advisory-only design and the need for grounded contextual analysis.

## Post-integration browser check

After restarting the backend from the current checkout, the actual Edge Builders image workflow completed in 135.823 seconds. OCR recovered the same poster text, the report showed **High fraud risk** from the documented-warning path, and the screenshot was refreshed at `data/evaluation/root-cause/builders-browser-investigation.png`. Browser console errors and failed network requests were both zero. The learned signal is present in the API response but intentionally does not replace the visible evidence-grounded indicator sections.

## Evidence-aware fusion update

The classifier is now part of a conservative policy rather than metadata: a positive SVM signal alone records a statistical pattern finding, while one grounded contextual concern plus that signal (or two grounded concerns) routes to **Suspicious / further verification**. Confirmed indicators and documented external scam evidence retain precedence for High fraud risk. The new 12-case independent holdout achieved 100% precision/recall with zero genuine false positives; the full 60-case historical replay remains explicitly in-sample for the SVM and is reported separately. See [FINAL_FRAUD_FUSION_REPORT.md](FINAL_FRAUD_FUSION_REPORT.md).

