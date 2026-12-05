# JobShield — Local multimodal recruitment fraud investigation

## Problem and objectives

Recruitment fraud can reuse a real vacancy, professional-looking graphics or a credible-sounding voice message. JobShield helps users review observable warning signs and compare vacancy details with a specific public source. It cites evidence, records uncertainty and keeps the recruiter’s identity separate from a vacancy match.

## System architecture

| Component | Role |
| --- | --- |
| Streamlit | Text, image and audio intake, editable previews, progress, report and local audio playback |
| Authenticated FastAPI | Validates requests, runs the unified pipeline, serves guarded previews and speech |
| Tesseract English and OpenCV | OCR on bounded raster input, word boxes and offline QR decoding |
| Whisper Tiny English | Local speech recognition through CTranslate2 CPU INT8 with timestamps |
| Qwen2.5 3B Instruct via Ollama | Grounded extraction, contextual risk and limited source comparison |
| Deterministic Python logic | Contact and URL checks, fraud rules, evidence validation and final assessment |
| Windows System.Speech | On-device WAV synthesis of a signed investigation summary |

All three input modes feed the same investigation after text review. Image preprocessing validates the underlying format and dimensions, corrects orientation, normalizes contrast and scales small text. Audio decoding validates a single stream, caps duration and resamples to 16 kHz mono. Corrections are exported alongside the original text and, for audio, its timestamps. Local Qwen extraction runs once per investigation and is shared by the source-verification stage.

The content engine checks deterministic patterns and validates model proposals against supporting text. Source verification retrieves at most the selected public source and checks redirected destinations. It compares available title, employer, reference, location, duties, qualifications and application instructions. High-severity evidence can take precedence over an official vacancy match. An unknown employer, missing source or failed retrieval alone never establishes fraud.

## Measured results

| Phase | Actual result |
| --- | --- |
| 1 · Extraction | 385/390 expected fields and 156/160 present fields on 30 unseen inputs |
| 2 · Content indicators | 17/19 expected cues, 0 false positives, 89.47% recall and 94.44% F1 on 35 cases |
| 3 · Official source | 12/12 vacancy statuses and 17/18 evidence fields with hybrid comparison |
| 4 · Unified investigation | 33/33 controlled decisions, 475/475 grounding checks, 0/26 false reassurances |
| 5 · Independent core audit | 53/55 exact hybrid decisions, 25/25 appropriate abstentions, 705/705 grounding checks |
| 6 · OCR and QR | 22 examples, 6.18% character error rate, 9.19% word error rate, 55/62 critical fields, 3/3 QR |
| 7 · Speech recognition | 17 examples, 10.48% word error rate, 19/21 critical phrases, 13/15 indicator agreement on accepted audio |
| 8 · Spoken report | Valid 22,050 Hz WAV and tested play, pause and stop in Edge |

Phase 5 used 55 frozen controlled scenarios with 53 distinct inputs. The hybrid and deterministic modes tied at 425/425 for labeled extraction and 11/11 for confirmed fraud indicators. Hybrid comparison recovered two source conflicts, moving vacancy agreement from 52/55 to 54/55 and overall agreement from 51/55 to 53/55. The remaining decision differences were safe abstentions. The tests measure evidence and rule agreement, and do not estimate real-world detection accuracy.

## Hardware and performance

Testing used Windows 11 Pro, Intel Core i7-8665U, 16 GB RAM and AMD Radeon 550X with 2 GiB of VRAM. Both pretrained models ran on CPU. Phase 5 averaged 20.734 seconds per investigation. The original long Microsoft paste took 178.255 seconds cold and 45.705 seconds warm in the Phase 4 live API audit. Ollama working set peaked at 2,279 MiB. The speech worker peaked at about 477 MiB and exits after each request. The OCR benchmark averaged 1.070 seconds. The speech benchmark averaged 12.619 seconds including the isolated worker startup.

## Security and privacy

Local API-key authentication applies to analysis and media routes. Uploads have byte, format and decoded size or duration limits. Models treat submitted and retrieved text as untrusted data. QR payloads display without automatic navigation. Source requests validate DNS, public destinations and redirects. Speech uses fixed report facts and an authenticated process-local signature. Raw uploads are not archived. The reports and local evidence files produced during QA use controlled or permitted public samples.

## Browser evidence and limitations

[Text risk with official vacancy](data/evaluation/phase4-screenshots/fee-with-vacancy.png) · [Image poster](data/evaluation/phase6-screenshots/clear-poster.png) · [Image QR review](data/evaluation/phase6-screenshots/qr-poster.png) · [Audio evidence](data/evaluation/phase7-audio-browser.png) · [Spoken report](data/evaluation/phase8-spoken-report.png)

Genuine-looking layouts and voices offer no proof of identity. Low-quality media can omit a material clue. The registry covers 16 records and cannot verify an arbitrary employer. Exact copied text can leave no observable fraud cue. Live sources can expire or block retrieval. Cold CPU inference can take minutes for long text. Future work can add independently maintained registry entries, real consented audio with more accents, and targeted evaluation of indirect cues and more ambiguous sources.

[Windows installation and startup](README.md) · [Phase 1](PHASE_1_TEST_REPORT.md) · [Phase 2](PHASE_2_TEST_REPORT.md) · [Phase 3](PHASE_3_TEST_REPORT.md) · [Phase 4](PHASE_4_TEST_REPORT.md) · [Phase 5](PHASE_5_TEST_REPORT.md) · [Phase 6](PHASE_6_TEST_REPORT.md) · [Phase 7](PHASE_7_TEST_REPORT.md) · [Phase 8](PHASE_8_TEST_REPORT.md)
