# Phase 1 job information extraction

## Audit of the saved Microsoft case

The local archive contains four versions of the same advertisement. In the 5,379-character version, the stored original and analyzed text match. The stored reports have no employer, title, site, location, or job reference field. Their fallback labels come from those null values. The dossier reads the values it receives.

I replayed the stored advertisement against the pre-Phase-1 extraction function and the installed Qwen model. The old function submitted 4,400 characters because it sliced the input before inference. Ollama returned valid structured JSON with null employer and title on this replay. Those phrases occur in the visible opening, so truncation alone does not explain their absence. The job number appears on the line below its label, a format the old job reference parser did not recognize. The original paste contains no website or application URL. Its office attendance schedule does not identify a geographic location.

The legacy model wrapper also converted exhausted HTTP and validation failures to a null result. Detailed attempt information required a diagnostic trace. The Microsoft replay returned valid JSON, so transport or JSON parsing was not the cause of this particular case.

The workspace initially had no Git history. The source snapshot is commit `5ed4776` on `backup/pre-phase-1-extraction`. The snapshot excludes `.env`, SQLite, cached packages and evaluation data.

## Operational boundary

Phase 1 uses the existing local Ollama model and the contents of the submitted text. The extractor sends overlapping sections covering the full accepted text. JobShield validates structured model output, matches model quotes against the supplied text, and combines those quotes with local parsing. Every returned value includes a supporting excerpt and zero-based character offsets, including whether the value was stated or inferred. An employer domain inferred from an application URL is only a claim derived from the listing. Empty values stay null or empty.

The standalone script does not depend on FastAPI, Streamlit, public retrieval, case history, or a database connection. During the audit I exported the stored Microsoft text once into the ignored evaluation directory for standalone replay.

## Reproduce the standalone runs

From the JobShield directory in PowerShell:

```powershell
ollama list
.venv/Scripts/python.exe -m scripts.phase1_extract --cases data/samples/phase1_cases.json --output data/evaluation/phase1-benchmark-final.json
.venv/Scripts/python.exe -m scripts.phase1_extract --text-file data/evaluation/phase1-microsoft-input.txt --output data/evaluation/phase1-microsoft-final.json
.venv/Scripts/python.exe -m pytest -q
```

The benchmark has manually set expectations. It uses three legitimate-labeled job metadata excerpts from the locally available EMSCAD dataset and synthetic ads covering missing fields, suspicious offers, repeated query parameters, long text, and injected instructions. For responsibilities and qualifications, correctness means the required phrase appears in the extracted excerpt. Scalar comparisons ignore whitespace and case. URLs and expected nulls or empty lists are compared exactly. Raw Ollama replies, times, failures, model attempts and supporting excerpts are included in the output JSON files.

The written results report exact field agreement and positive-only field agreement. The latter excludes expected missing values. A small curated set measures regression behavior and gives a first indication of local performance. It does not establish accuracy for all job advertisements.

## Actual results

The final run used `qwen2.5:3b-instruct` through Ollama for all 22 cases. It matched 286/286 expected fields, including all 64 expected present values. There were 23 model requests with zero JSON parsing failures and zero schema failures. Median time per case was 7.136 seconds and mean time was 8.400 seconds. The range was 1.486–34.393 seconds.

| Field | Overall | Expected present |
| --- | ---: | ---: |
| Company name | 22/22 | 8/8 |
| Job title | 22/22 | 20/20 |
| Job ID | 22/22 | 3/3 |
| Location | 22/22 | 11/11 |
| Salary | 22/22 | 2/2 |
| Currency | 22/22 | 1/1 |
| Employment type | 22/22 | 5/5 |
| Responsibilities | 22/22 | 2/2 |
| Qualifications | 22/22 | 2/2 |
| Contact email | 22/22 | 2/2 |
| Contact phone | 22/22 | 1/1 |
| Application URLs | 22/22 | 4/4 |
| Claimed employer domain | 22/22 | 3/3 |

The initial run's only mismatch was the long-tail case. Qwen quoted general team background as a responsibility. A context check rejects that kind of proposal when it lacks a cue tying it to the advertised role. The final run had no failed cases. The fixture set is small and deliberately covers the formats exercised during development.

The exact standalone Microsoft replay recovered the inferred employer Microsoft, title Security Customer Experience Engineer, ID 200066477, employment type Full-Time, and supported duties and qualifications. The two text sections sent 3,441 and 2,178 characters with a shared 240-character overlap. The report discarded five unsupported or miscategorized model candidates, including a work schedule as a geographic location. The website claim stayed null and the application URL list stayed empty. Total time was 95.688 seconds while other local inference was running. Raw responses and the final record are in `data/evaluation/phase1-microsoft-final.json`.

The implementation extracts representative passages for longer responsibilities and qualifications sections. Ambiguous labels, conflicting employers and missing information may need human review. An extracted employer name or domain remains a claim from the submitted advertisement.

## Reproduce the API and frontend check

Run each startup command in a separate PowerShell window from the project directory.

```powershell
powershell -ExecutionPolicy Bypass -File scripts/start-backend.ps1
powershell -ExecutionPolicy Bypass -File scripts/start-frontend.ps1
```

Open [JobShield](http://127.0.0.1:8501/investigate) or call the same authenticated extraction endpoint directly. The client reads the key from the local environment and sends it in the request header.

```powershell
.venv/Scripts/python.exe -c "from frontend.client import request; r=request('POST','/api/extract',json={'text':'Company: Rowan Tools\nJob title: Support Technician\nJob number\nRT-85'}); print(r['job'])"
```

The extraction response includes method, support, timing and status. A partial result alerts the user to model failure and displays any details recovered by local patterns. The endpoint reads the paste only. It does not save the result or contact public sites.

