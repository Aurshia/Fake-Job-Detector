# JobShield final acceptance test report

## Environment and checkpoint

Checkpoint `7cf89a2` preserves the worktree before implementation. The original 196 automated tests passed before changes. The acceptance environment uses the original models, the one-command Windows launcher, and an isolated database for browser mutations. Live saved-case regressions read the original revisions without writing to the production archive. [Project state](PROJECT_STATUS.md)

## Automated and live validation

The complete suite passed **204 tests**, including the initial 196 and eight new cases. These cover a host-scoped visible vacancy, official government-source attribution, explicit online consent and saved-report integrity, indirect fee and secrecy wording, bounded search fallback, loopback API routing, visible Greenhouse jobs, and dropping search advertisements. The suite substitutes controlled model and HTTP results in tests that require a specific transport outcome. The API evaluation uses actual Qwen inference and public retrieval. [Final regression tests](tests/test_final_acceptance.py) · [Live evaluation](FINAL_REAL_WORLD_EVALUATION.md)

Authenticated startup checked Ollama, English OCR, Whisper model files and the Windows speech runtime. The unauthenticated API, invalid media, oversized file and narration checks returned their expected HTTP statuses. [Live probes](data/evaluation/final/security-probes.json)

An isolated FastAPI run with an unreachable local Ollama address, missing Tesseract executable, and missing Whisper directory returned explicit degradation. The neutral offline advert returned HTTP 200 with Insufficient information, and the mandatory-fee advert returned HTTP 200 with High fraud risk from its grounded rule. Both were marked partial. Each media preview returned HTTP 503 with instructions naming the missing local dependency. [Actual outage responses](data/evaluation/final/outage.json)

## Browser acceptance

Microsoft Edge loaded the desktop Investigation Desk and its 390 px viewport. After adding an explicit wait for Streamlit navigation, keyboard focus and horizontal overflow checks passed. The first preflight screenshot captured the transition before the desk had loaded. No console errors or failed requests were captured in the successful preflight. [Desktop screenshot](data/evaluation/final/screenshots/desktop-desk.png) · [Mobile screenshot](data/evaluation/final/screenshots/mobile-desk.png) · [Browser receipt](data/evaluation/final/browser.json)

| Text browser scenario | Actual assessment | Vacancy status | Checks confirmed | Browser time |
| --- | --- | --- | ---: | ---: |
| Official employer listing | Verified vacancy, low observed risk | Official vacancy matched | 3/5 | 35.99 s |
| Mandatory recruitment fee | High fraud risk | Unverified | 0/4 | 18.90 s |
| Polished advert, missing source evidence | Unverified | Unverified | 0/4 | 25.88 s |
| Copied listing with the application URL modified | High fraud risk | Official vacancy matched | 2/5 | 27.57 s |

Edge checked the assessment, coverage percentage, and confirmed-check count against the exported API report. A new submission replaced the previous report. The polished-advert report fit the 390 px viewport. The fee report saved locally and the second Save Case click was prevented from adding a duplicate. The official vacancy remained matched for the copied advert, while the source domain conflict produced the high-risk decision. [Official report](data/evaluation/final/screenshots/official.png) · [Mobile report](data/evaluation/final/screenshots/polished-unknown.png) · [Copied advert](data/evaluation/final/screenshots/copied-altered.png)

The browser audit uses real report generation, visible status and coverage assertions, media previews, audio playback, and Case Files actions. Its data and screenshots are separate from the API holdout. [Playwright runner](scripts/final_browser.py)

### Media and Case Files browser results

The original Virtual Achievers screenshot completed through the actual Edge workflow. Tesseract produced the reviewed text, the report title was **Online Tutors**, the assessment was **Insufficient information**, and the browser flow completed in 39.719 s. The independent image preview set also passed for a clear poster, an offer letter, and a QR poster. The QR destination was displayed for confirmation and was not automatically opened. [Original image](data/evaluation/final/screenshots/original-image.png) · [Image preview receipt](data/evaluation/final/browser.json)

The authorized audio workflow transcribed a local WAV, preserved a user correction, ran the unified investigation, and exercised Windows spoken-report play, pause, and stop. It completed in 66.169 s. [Audio and spoken report](data/evaluation/final/screenshots/audio-and-spoken-report.png)

Case Files was tested through the browser with text, image, and audio revisions. Search, risk and input-type filters, reopening, export, duplicate-save prevention, reinvestigation, historical revision preservation, deletion confirmation, and persistence after a service restart all passed. The isolated archive contained three cases after restart, and the deletion screenshot confirmed removal. [Case Files](data/evaluation/final/screenshots/case-files.png) · [After restart](data/evaluation/final/screenshots/archive-after-restart.png) · [Historical revision](data/evaluation/final/screenshots/historical-revision.png) · [Deletion](data/evaluation/final/screenshots/case-deleted.png)

### Final status

**PASS WITH DOCUMENTED LIMITATIONS.** The application is ready for a local university demonstration of the tested workflows. This is not a claim of universal vacancy authentication. Public-source availability, recruiter identity, parser coverage, and long cold CPU inference remain explicit limitations.

## Reproduction

From `D:\Job-Shield`, use an isolated SQLite file for the save, revision, and delete checks.

```powershell
New-Item -ItemType Directory -Path .\data\evaluation\final -Force | Out-Null
$env:JOBSHIELD_DB = 'data/evaluation/final/acceptance-replay.sqlite3'
powershell -ExecutionPolicy Bypass -File .\scripts\start-jobshield.ps1 -ApiPort 8766 -FrontendPort 8765
.\.venv\Scripts\python.exe -m pytest -q
.\.venv\Scripts\python.exe -m scripts.final_browser 'C:\Users\USER\Downloads\WhatsApp Image 2026-12-04 at 11.52.57 AM.jpeg'
```

Restart the isolated services on their same ports and retain the isolated SQLite path. Then run the same browser command with `--after-restart`. The Playwright script uses installed Microsoft Edge. Its audio and image fixtures come from the earlier local evaluation receipts and can also be generated with the Phase 6 and 7 commands.
