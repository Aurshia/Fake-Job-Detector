# JobShield

JobShield is a local recruitment-fraud investigation assistant for Windows 11. Enter an English job advertisement, upload a screenshot or poster, or transcribe an authorized recruiter voice message. Review extracted text, then run **Investigate Job**. The same evidence-based pipeline handles all three inputs.

The report shows content indicators and grounded excerpts, vacancy verification, application and email domains, recruiter limitations, recommended next steps and timings. **Listen to Report** synthesizes a spoken summary in Windows. The individual extraction, content and source checks are available under **Advanced analysis** in Text mode.

## Windows installation

The tested system has an Intel Core i7-8665U, 16 GB RAM, and a 2 GiB Radeon 550X. Qwen and Whisper run on CPU. Install Python and the local Ollama application, then run these commands from the repository in PowerShell.

```powershell
powershell -ExecutionPolicy Bypass -File scripts/setup.ps1
ollama pull qwen2.5:3b-instruct
.venv/Scripts/python.exe -m scripts.install_speech_model
```

The Whisper installation is needed for audio transcription. For image input, install Tesseract for Windows with `eng.traineddata`. JobShield checks PATH and standard Windows installation locations. Set `TESSERACT_CMD` in `.env` if the executable is installed elsewhere. Spoken reports use an installed English Windows speech voice. [Ollama installation](https://ollama.com/download/windows) · [Tesseract installation](https://tesseract-ocr.github.io/tessdoc/Installation.html)

Setup creates `.env` with a local API key if the file does not exist. Keep that key private. `JOBSHIELD_WHISPER_DIR` can point to installed local weights. Leave `JOBSHIELD_OLLAMA_KEEP_ALIVE_SECONDS` unset to use Ollama’s normal policy. The optional override accepts an integer from 0 to 600 seconds. Setting it to 0 unloads the model after a request and increases subsequent loading time.

## Start and use

```powershell
powershell -ExecutionPolicy Bypass -File scripts/start-jobshield.ps1
```

The launcher reuses a running Ollama service, checks the model and local dependencies, and starts the authenticated backend and frontend on loopback. If you have an older backend already running on the selected port, stop that instance or use `-ApiPort 8771 -FrontendPort 8772`. Open [Investigation Desk](http://127.0.0.1:8501). API documentation is served at [local FastAPI docs](http://127.0.0.1:8000/docs).

1. Select **Text**, **Image**, or **Audio**. Images accept PNG and JPEG. Audio accepts WAV, MP3, Ogg/Opus, FLAC and M4A, up to 8 MiB and 90 seconds.
2. For media, run the preview and check the original text before correcting it. Decoded QR content is displayed as text. To request a public source from media, select or enter the URL and explicitly confirm retrieval.
3. Run **Investigate Job**. The report keeps content risk, vacancy match, application channel and recruiter identity separate.
4. Choose **Listen to Report**, play or pause in the player, or select **Stop playback**. Download JSON for the report and evidence.

The app retrieves only the selected public verification source, subject to address and redirect protections. Inference, OCR, speech recognition and synthesis run locally. Network failures or missing models can preserve partial findings. Report audio is generated from the validated summary, and uploads are not added to the application archive.

## Testing and results

```powershell
.venv/Scripts/python.exe -m pytest -q
```

[Final project report](FINAL_PROJECT_REPORT.md) · [Phase 5 core evaluation](PHASE_5_TEST_REPORT.md) · [Phase 6 OCR and QR](PHASE_6_TEST_REPORT.md) · [Phase 7 speech recognition](PHASE_7_TEST_REPORT.md) · [Phase 8 spoken reports](PHASE_8_TEST_REPORT.md)
