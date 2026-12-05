# JobShield Phase 6 image investigation

**Passed.** All 163 automated tests passed. The live FastAPI upload checks returned 422 for invalid and unsupported files and 413 for an oversized file.

The Investigation Desk accepts JPEG and PNG uploads and offers a camera snapshot when the browser has a camera. Tesseract 5 uses English recognition data. Pillow validates and decodes the image, applies EXIF orientation, and composites transparent input. OpenCV normalizes contrast, scales moderately small text and decodes QR codes. Word coordinates are relative to the oriented image. The preview shows text before running the existing investigation, preserves the original alongside any correction, and carries processing time into the report.

The preview route is authenticated and accepts up to 8 MiB or 12 megapixels. It processes decoded pixel data. A QR payload is plain text until the user chooses it and checks the confirmation box. The authenticated investigation endpoint also blocks retrieval from reviewed media without a confirmed explicit URL. The existing public-address and redirect checks apply after confirmation. Raster appearance provides no evidence of the recruiter’s identity.

## Measured OCR results

| Measure | Result |
| --- | ---: |
| Synthetic examples | 22 |
| Valid images processed | 20 |
| Invalid or unsupported examples rejected | 2/2 |
| Character error rate | 135/2,184 · 6.18% |
| Word error rate | 25/272 · 9.19% |
| Critical field agreement | 55/62 · 88.71% |
| QR URL recovery | 3/3 |
| Grounded deterministic indicator agreement | 20/20 |
| Mean local image processing time | 1.070 s |

The fixtures include clearly written posters, screenshots, in-app recruitment messages, a simulated offer letter, blank images, low-quality images and QR codes. OCR errors concentrated in an intentionally severely blurred and compressed sample. OCR inserted a space in a low-resolution URL, and QR marks created stray glyphs in two images. The corrected QR detector retries overlapping horizontal bands when the entire image yields no code. The indicators test uses the existing rules on actual OCR output. Full unified decisions are exercised separately in the browser. [OCR inputs and actual results](data/evaluation/phase6-ocr.json)

The endpoint returned 503 when the configured executable could not be run. A real Tesseract run with a temporary data directory containing only `eng.traineddata` returned HTTP 200 and recovered all six labeled values from the clear poster. [Dependency test receipt](data/evaluation/phase6-dependencies.json)

Playwright submitted three real images through the running frontend and local Qwen. The corrected poster returned Unverified in 10.057 seconds, the payment screenshot returned High fraud risk in 8.141 seconds, and the QR poster returned Unverified in 13.858 seconds. The browser selected the decoded QR URL while leaving confirmation unchecked. The downloaded report had no retrieved page. A separate automated test verified that a confirmed link reaches the existing protected retrieval path. No physical camera capture was tested. [Browser receipt](data/evaluation/phase6-browser.json) · [Poster screenshot](data/evaluation/phase6-screenshots/clear-poster.png) · [Payment screenshot](data/evaluation/phase6-screenshots/fee-chat.png) · [QR screenshot](data/evaluation/phase6-screenshots/qr-poster.png)

The primary limitations are small or blurred text, complex page layouts, and text/QR confusion. Users can inspect and correct the OCR before submission. Logo recognition and vision-language inference were outside this implementation. [Tesseract installation guide](https://tesseract-ocr.github.io/tessdoc/Installation.html)

## Reproduction

```powershell
.venv/Scripts/python.exe -m scripts.phase6_images
.venv/Scripts/python.exe -m pytest -q
$env:PYTHONPATH = Join-Path $env:TEMP 'jobshield-browser-tools'
.venv/Scripts/python.exe -m scripts.phase6_browser
```

The browser audit expects local FastAPI on 8766 and Streamlit on 8765. Start Streamlit with `JOBSHIELD_API_URL=http://127.0.0.1:8766`.
