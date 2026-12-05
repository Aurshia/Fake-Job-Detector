# JobShield Phase 8 spoken reports and final integration

**Passed.** The final browser runs verified text intake and local speech playback. The full regression suite passed 178/178 tests.

## Implementation

The unified Investigation Desk now offers Text, Image and Audio with the existing visual layout. **Listen to Report** creates a local WAV from the report’s fixed assessment fields, grounded warning summaries and recommended next steps. Its player supports play and pause, and **Stop playback** removes it. A visible transcript uses the same text passed to the synthesizer. The WAV generation makes no Qwen call.

The authenticated speech endpoint accepts only a backend-signed narration token. Each token contains the curated summary and is signed by the current process. The API rejects altered tokens and old tokens from an earlier backend process. The downloaded JSON includes the narration text. Windows System.Speech produces audio in an in-memory stream, with no report audio file retained by the backend. The report remains readable if synthesis is unavailable. [Windows speech synthesis](https://learn.microsoft.com/en-us/dotnet/api/system.speech.synthesis.speechsynthesizer)

The registry expanded from 13 to 16 entries without changing the evidence required for a match. NADRA’s homepage links to its careers host. FPSC’s page links to the federal recruitment system. The SBP vacancy page identifies its own application portal. During source checks NADRA’s careers host returned HTTP 403. The known host and a readable vacancy remain distinct. [NADRA](https://www.nadra.gov.pk/) · [FPSC](https://www.fpsc.gov.pk/) · [SBP vacancy source](https://www.sbp.org.pk/careers/data-analyst-media-monitoring)

The optional per-request Ollama residency override accepts 0–600 seconds. An unset or invalid override preserves the server’s normal policy. Two warm probes with a 30-second setting completed in 2.868 and 1.778 seconds and left the runner loaded. A final warm probe with a zero setting completed in 1.729 seconds and unloaded the runner. These short calls verify residency behavior. The long Microsoft timing remains documented separately. The app uses a single worker by default. Qwen and Whisper share the local inference lock, and Whisper releases its worker memory after each recording. The Windows startup script checks English OCR, Whisper files and dependencies, local speech runtime availability and the authenticated Ollama connection. [Residency probe](data/evaluation/phase8-ollama-residency.json)

## Actual synthesis and browser playback

An independent 6.68-second spoken control synthesized 22,050 Hz WAV in 0.715 seconds. Playwright then submitted a synthetic recruiter message and corrected the transcription before investigation. The resulting spoken report was 51.795 seconds long. Retrieving audio and checking play, pause and stop took 2.069 seconds. The browser canceled a remaining media transfer when playback was stopped. No unexpected console, API or browser errors occurred. The report retained High fraud risk, the unverified vacancy status, the grounded fee warning and practical next steps. [Browser screenshot](data/evaluation/phase8-spoken-report.png) · [Generated WAV](data/evaluation/phase8-spoken-report.wav) · [Playback receipt](data/evaluation/phase8-spoken-browser.json)

## Final regression

The 178-test suite includes 12 Phase 8 assertions covering speech authentication, signed content, unsupported synthesis, residency settings and registry scope. Streamlit's agent API opened Workspace, Investigation Desk, Case Files and Methodology. The one-command launcher started both local services at 8771 and 8772 and completed its checks.

The final text audit and prior live media receipts use the running application with local models. Missing dependencies, protected uploads and the no-confirmation QR path were separately exercised. The copy scenario uses a synthetic altered application URL and a distinct real public source supplied for verification.

| Live text browser case | Observed assessment | Wall time |
| --- | --- | ---: |
| Official-source Amazon control | Verified vacancy — low observed risk | 20.117 s |
| Mandatory payment request | High fraud risk | 11.795 s |
| Professionally written ad with insufficient evidence | Unverified | 18.292 s |
| Copied listing with conflicting application URL | High fraud risk | 19.716 s |

The copied scenario retained an official vacancy match while reporting a conflicting application channel. The browser waited for the new assessment on each submission before downloading JSON. Old results did not leak into the subsequent report. [Live text receipt](data/evaluation/phase8-text-browser.json) · [Conflicting link screenshot](data/evaluation/phase8-text-screenshots/copied-altered.png)

Earlier end-to-end scenario coverage includes the [image and QR browser audit](data/evaluation/phase6-browser.json), [missing OCR](data/evaluation/phase6-dependencies.json), [missing audio model](data/evaluation/phase7-dependency.json), [inaccessible official source](data/evaluation/phase4-live-integration.json), and [Ollama outage](data/evaluation/phase4-ollama-outage.json).

## Limits

- Local spoken reports are English and depend on a Windows speech voice. They summarize verified report fields without speaking arbitrary input.
- Audio transcription and OCR can lose material words, especially in degraded input. Review the original media and corrections. Neither modality establishes who created the file or sent it.
- The employer registry has limited scope, and one selected URL cannot resolve all recruitment claims. Unavailable sources, indirect fraud cues and subtle semantic differences can leave an inconclusive outcome.
