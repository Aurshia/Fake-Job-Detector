# JobShield — A Local Multimodal AI Recruitment Fraud Investigation Assistant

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
5. Choose **Save Case** to keep the report locally. Use **Case Files** to reopen, search, export, delete, or create a new revision. Enable **Keep the original media with this case** only if you want the uploaded image or audio stored with that revision.

Enable **Online investigation** to search for public evidence without supplying a URL. Searches use public job details such as employer, role, location and reference. The report distinguishes search failure, empty results, blocked retrieval, and confirmed evidence. Inference, OCR, speech recognition and synthesis run locally. Network and dependency failures can preserve grounded partial findings. The archive stores uploaded media only when retention is selected.

## University demonstration

1. In Text mode, paste a current vacancy from an official careers page, supply its public URL, and enable **Online investigation**. Open the evidence breakdown and show which checks contributed to the ring.
2. Paste a fictional advertisement that requires a registration payment before an interview. Show the supporting excerpt, risk decision and recommendation. Then submit a polished advertisement with no independent evidence and point out the remaining uncertainty.
3. Upload a recruitment poster or screenshot, review the OCR, and correct a field before investigating. A QR result requires a separate source selection and confirmation.
4. Upload the synthetic recruiter message in `data/evaluation/phase7-audio/fee.wav` if present. Confirm upload consent, review the transcript, and run the investigation. Choose **Listen to Report**, then play, pause or stop.
5. Save the report, reopen it in **Case Files**, export it, and reinvestigate a case to show how revisions are retained. Live sources can change between collection and the demonstration.

## Testing and results

Fraud detection uses a sequential hybrid: Qwen 2.5 3B extracts job fields, Python rules and quote validation ground concrete indicators, a locally trained TF-IDF Linear SVM supplies an advisory corpus-pattern signal, and Qwen 3.5 4B handles contextual analysis. The SVM is not a probability or authenticity verdict. Its grouped EMSCAD holdout result was 78.95% precision, 80.36% recall and 79.65% F1; see [classifier training](FRAUD_CLASSIFIER_TRAINING_REPORT.md) and [hybrid architecture](FINAL_HYBRID_ARCHITECTURE_REPORT.md). The full multilingual embedding run was attempted but not completed because measured CPU throughput was impractical on the four-core laptop, and no untrusted DistilBERT checkpoint was downloaded.

Contextual concerns such as parcel reshipping, fake-check arrangements, task schemes and employer impersonation are shown separately from confirmed indicators. A grounded concern paired with another concern or the statistical signal produces **Suspicious — further verification**, not a claim that fraud is proven. [Fusion evaluation](FINAL_FRAUD_FUSION_REPORT.md)

```powershell
.venv/Scripts/python.exe -m pytest -q
```

[Final project report](FINAL_PROJECT_REPORT.md) · [Phase 5 core evaluation](PHASE_5_TEST_REPORT.md) · [Phase 6 OCR and QR](PHASE_6_TEST_REPORT.md) · [Phase 7 speech recognition](PHASE_7_TEST_REPORT.md) · [Phase 8 spoken reports](PHASE_8_TEST_REPORT.md)

[OCR, trust recommendations, and Case Files testing](FINAL_IMPROVEMENTS_REPORT.md)

[Final real-world evaluation](FINAL_REAL_WORLD_EVALUATION.md) · [Final acceptance](FINAL_ACCEPTANCE_TEST_REPORT.md) · [Final performance](FINAL_PERFORMANCE_REPORT.md) · [Final security review](FINAL_SECURITY_REPORT.md) · [Model comparison](MODEL_COMPARISON_REPORT.md)
