# JobShield final security and privacy review

## Scope

The review covered the local application, its public-source boundary, model grounding, file handling and case storage. Tests used the loopback API or controlled transport fixtures. The evaluation did not connect to unpermitted destinations. The selected language and speech models ran locally. [Live API probes](data/evaluation/final/security-probes.json) · [Regression tests](tests/test_final_acceptance.py)

| Control | Evidence |
| --- | --- |
| Loopback and key authentication | Anonymous investigation, audit, Case Files, and narration calls each returned HTTP 401. The launcher binds the API and dashboard to `127.0.0.1`. The frontend rejects API base URLs outside loopback before transmitting its key. The sample environment file contains no credentials. |
| Public URL retrieval | The downloader checks the scheme, host, credentials and port. It resolves the hostname, rejects any private or non-global DNS answer, pins the socket address, and keeps the original host and TLS name. It validates each redirect again and refuses HTTPS downgrade. Existing transport tests cover pinning, redirected targets and mixed DNS answers. |
| TLS and access restrictions | Public requests use verified HTTPS with Windows trust-store integration. Protected retrieval succeeded on the National Jobs Portal. The evaluation records HTTP failures, timeouts, unparsed pages and lookup errors. It does not authenticate to restricted sites or bypass their controls. |
| Model input and grounding | The Ollama system message treats text and web evidence as data. The validator requires exact source and advertisement excerpts and restricts what can count as a match or conflict. An injection fixture tries to suppress a real risk indicator. Rejected semantic comparisons remain visible in the local audit. |
| Search privacy and consent | Online discovery is opt-in. Query limits and allowlisted job requirement words reduce unexpected disclosure. Phone numbers, email addresses and detected secrets are excluded from query terms. Job identifiers and other selected public job fields may still leave the laptop through the search provider. |
| Images | Invalid image returned HTTP 422 and an oversized upload returned 413. The preview validates format and bounds decoded image size at 12 megapixels. QR decoding is local and a displayed QR destination needs selection and confirmation before retrieval. |
| Voice | Invalid audio returned HTTP 422. Speech recognition uses a local worker with input size, duration, format and execution limits. Raw audio is passed by pipe to the subprocess. The invalid narration token returned HTTP 422. Narration text is limited and passed as encoded stdin to a fixed PowerShell program. |
| Case integrity and privacy | The API verifies a signature over the complete new report before saving. The test altered the assessment while retaining the signature and received 422. Save and media retention are separate actions. SQLite uses parameterized queries. Normal exports omit the report signature and audio token. |

The evaluation files are ignored by Git. They may contain original saved text and public recruitment details, so they should be kept within the local evaluation workspace. SQLite and JSON exports are readable by anyone who can access those files through the operating system. The development server is designed for one local user. It has no per-user authorization or at-rest database encryption. Prompt injection resistance is limited to the constrained schemas, grounding rules, and tests exercised here. Portal availability, recruiter identity, and private communications remain outside the guarantees of local verification.

The archive signature is process-local. A browser report generated before an API restart needs a fresh investigation before saving. Saved revisions are read from the archive and receive a fresh speech token when opened.
