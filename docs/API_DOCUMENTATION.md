# API guide

The REST API listens at `http://127.0.0.1:8000`. Use Swagger at `/docs`. Send `X-API-Key` for every route except health.

| Method and path | Input or output |
|---|---|
| GET /api/health | API liveness |
| GET /api/models/status | Local model tag and OCR language readiness |
| POST /api/verify/text | JSON text, mode, language, save, optional extracted_text, documents and source_urls |
| POST /api/preview/image | Multipart file, returning editable text and OCR warnings |
| POST /api/preview/pdf | Multipart file, returning editable text and OCR warnings |
| POST /api/verify/image | Multipart file, optional mode, language, save and corrected_text |
| POST /api/verify/pdf | Multipart file, optional mode, language, save and corrected_text |
| POST /api/verify/url | JSON public URL with mode online, optional sources, documents and report options |
| GET /api/reports/{report_id} | Saved report |
| GET /api/history | Recent report summaries |
| DELETE /api/history/{report_id} | Delete a saved report |

Example PowerShell request using the locally generated key:

```powershell
$jobshieldKey = ((Get-Content .env | Where-Object { $_ -like 'JOBSHIELD_API_KEY=*' }) -split '=', 2)[1]
$jobshieldRequest = @{text="Company: Example Studio"; mode="offline"; language="en"; save=$false} | ConvertTo-Json
Invoke-RestMethod http://127.0.0.1:8000/api/verify/text -Method Post -ContentType application/json -Headers @{'X-API-Key'=$jobshieldKey} -Body $jobshieldRequest
```

Responses use 401 for a rejected key, 404 for absent reports, 413 for excessive uploaded data, 422 for invalid inputs and 503 when required OCR or API key configuration is unavailable. An inaccessible public listing normally produces a report with the actual retrieval failure and an unverified vacancy status. Malformed links and direct private addresses supplied to the URL endpoint still return a validation error.

Set diagnostics to true to include a redacted execution trace in a text, URL, image or PDF verification. The trace includes search terms, returned sources, comparison scores, model schema validation, rule IDs and stage timings. A diagnostics trace is retained with a report only when the user also enables saving. The ordinary report still carries the submitted advertisement and source links, so review it before sharing.

The text and URL POST endpoints accept `?stream=true` to return newline-delimited JSON. Each stage record includes `stage` and `state`, where the state is `complete` or `skipped`. The final `report` stage includes the report object. Failures after streaming starts return an `error` record. Request validation before the stream uses the usual HTTP status codes. Calls without the query parameter continue to return a single JSON report.

