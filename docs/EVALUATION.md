# Evaluation

EMSCAD is the Employment Scam Aegean Dataset published by Vidros and colleagues. The Kaggle distribution identified itself as CC0 in its dataset metadata when checked on 4 December 2026. Extract `fake_job_postings.csv` locally and keep it out of source control. [Original paper](https://www.icsd.aegean.gr/publication_files/290421648.pdf) · [Kaggle CSV distribution](https://www.kaggle.com/datasets/shivamb/real-or-fake-fake-jobposting-prediction)

Run the evaluator with a CSV path. Use `--without-llm` to run majority and rule baselines, or omit it for all four methods. Use `--test-limit 20` for a small pilot and omit the limit for the full held-out split. The script separates a stratified development split for choosing the rule threshold from the held-out evaluation. It removes exact duplicate representations before splitting. Similar posts with minor changes can still span partitions. Precision, recall and F1 measure performance on the minority fraud class, while the confusion matrix includes false positives and false negatives. Abstentions are reported alongside conditional metrics and count as incorrect in all-case accuracy.

The binary combined evaluation uses a developed rule threshold and the LLM fraud decision. The deployed application has independent evidence and risk statuses, so the binary offline metrics do not measure vacancy authenticity. Online assessment requires actual source checks and review dates. See [Project status](../PROJECT_STATUS.md) for results recorded on this machine.

## Manually reviewed online cases

Reviewed on 4 December 2026 in Pakistan. These cases exercise source handling and abstention. They do not measure online verification accuracy.

| Case | Manually reviewed evidence | Python result |
| --- | --- | --- |
| FPSC identity with no vacancy claim | The official public homepage displays the commission's recruitment notices. [FPSC homepage](https://www.fpsc.gov.pk/) | DDGS found the domain and Python retrieved the page. No specific vacancy was authenticated. |
| Case F.4-223/2026-R | The PDF matches Deputy Chief Investigator (Center) and records a closing date of 14 December 2026. [FPSC consolidated advertisement 4-A/2026](https://www.fpsc.gov.pk/uploads/content/1796037081936_Consolidated_Advertisement_No._4A-2026.pdf) | The public Python retriever captured the PDF at 11:00:05 PKT. The evidence checker returned verified entity, official notice match and unverified recruiter. |

