# JobShield

Paste an English job advertisement into **New Investigation**, optionally enter a specific public vacancy URL, and choose **Investigate Job**. JobShield combines local extraction, content risk, and official-source evidence. The report shows vacancy and recruitment-channel findings separately. The individual analysis actions remain available under **Advanced analysis**. Case Files preserves earlier reports.

See the [Phase 4 investigation report](PHASE_4_TEST_REPORT.md), [extraction workflow](docs/PHASE_1_EXTRACTION.md), [content risk evaluation](PHASE_2_TEST_REPORT.md), and [official source verification report](PHASE_3_TEST_REPORT.md). The diagram and verification sections below document the earlier pipeline.

```mermaid
flowchart LR
  A[Streamlit] -->|Local authenticated HTTP| B[FastAPI]
  B --> C[OCR and text extraction]
  B --> D[Ollama on localhost]
  B --> E[CPU multilingual MiniLM]
  B -->|Online mode| F[DDGS and public webpages]
  B --> G[Evidence checks and fraud rules]
  B -->|Opt-in| H[SQLite]
```

## Windows setup

The reference configuration targets the HP EliteBook 850 G6 with four CPU cores and 16 GB RAM. It uses Python 3.11, four inference threads, CPU PyTorch, a 3B Ollama model and local model caches. The first setup downloads dependencies and models. Subsequent offline analysis uses the files on disk.

From the project directory in PowerShell:

```powershell
powershell -ExecutionPolicy Bypass -File scripts/setup.ps1
ollama pull qwen2.5:3b-instruct
ollama list
.venv/Scripts/python.exe -c "import truststore; truststore.inject_into_ssl(); from backend.models import download_embeddings; download_embeddings()"
```

Install the Windows Tesseract build and select English and Urdu. If the installer omits Urdu, put the official `urd.traineddata` file in the installation's `tessdata` directory. Check both languages with `tesseract --list-langs`, or use the full executable path. Set `TESSERACT_CMD=C:/Program Files/Tesseract-OCR/tesseract.exe` in `.env` if autodetection fails. [Tesseract Windows installation](https://github.com/tesseract-ocr/tessdoc/blob/main/Installation.md) · [Official Urdu data](https://github.com/tesseract-ocr/tessdata_fast/blob/main/urd.traineddata)

For the default installation, verify the language data in PowerShell with:

```powershell
& "C:\Program Files\Tesseract-OCR\tesseract.exe" --list-langs
```

The list should include `eng` and `urd`. An incorrect `TESSDATA_PREFIX` can cause a working executable to miss its language files. Check that it points to the actual `tessdata` directory if you set it. Restart the backend after changing `.env` and use **Refresh local status** in the Investigation Desk or Methodology. Text-based PDFs can still be analyzed without OCR. The MiniLM readiness row indicates whether its local files are cached. A case dossier lists actual evidence and keeps any inference warning with the report.

If PyTorch fails to import with `WinError 126`, confirm the project uses the pinned CPU wheel and check the Windows Visual C++ runtime. Setup creates a secure random `JOBSHIELD_API_KEY` if `.env` does not exist. Fill the key yourself with a new value from `python -c "import secrets; print(secrets.token_urlsafe(32))"` if you started by copying `.env.example`. Keep the key private.

Open two PowerShell terminals:

```powershell
powershell -ExecutionPolicy Bypass -File scripts/start-backend.ps1
```

```powershell
powershell -ExecutionPolicy Bypass -File scripts/start-frontend.ps1
```

Open the interface at [localhost:8501](http://127.0.0.1:8501). JobShield's authenticated API is at [localhost:8000/docs](http://127.0.0.1:8000/docs). Ollama's separate local API serves model inference on port 11434.

## Verification

Choose **Offline Analysis Mode** for local OCR, extraction, rules and AI analysis. A URL requires **Online Verification Mode**. Use this mode to retrieve public pages, compare known official domains, and rank relevant evidence. An unavailable provider leaves an evidence gap and adds no fraud weight. Add public URLs or a supporting document to reassess. Reports stay in memory unless you enable saving. JSON retains the underlying fields and printable HTML uses the selected English or Urdu layout.

Offline mode makes no public application requests. Online search sends limited company and vacancy terms and retrieves public URLs. Uploaded documents stay on this machine. Delete saved results using Case Files. Pages use certificate verification and public address checks for each redirect. Source eligibility is conservative. See [Architecture](docs/ARCHITECTURE.md) for how to configure official employer domains independently of submitted ads.

## Checks and evaluation

```powershell
.venv/Scripts/python.exe -m pytest -q
.venv/Scripts/python.exe -m scripts.evaluate data/evaluation/fake_job_postings.csv --test-limit 20
```

See the [API guide](docs/API_DOCUMENTATION.md), [AI methodology](docs/AI_METHODOLOGY.md), [evaluation guide](docs/EVALUATION.md), [user guide](docs/USER_GUIDE.md), [viva walkthrough](docs/VIVA_PREPARATION.md) and [actual project results](PROJECT_STATUS.md).

The pretrained models are [Qwen2.5 3B Instruct](https://huggingface.co/Qwen/Qwen2.5-3B-Instruct) and [multilingual MiniLM](https://huggingface.co/sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2). Their model cards specify their license terms. Tesseract uses Apache-2.0 recognition software and trained data. PyMuPDF has AGPL and commercial licensing terms. Review licenses before redistributing a packaged application.

