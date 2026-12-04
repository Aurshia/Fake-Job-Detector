Set-Location (Join-Path $PSScriptRoot '..')
& .venv/Scripts/python.exe -m streamlit run frontend/app.py --server.address 127.0.0.1 --browser.gatherUsageStats false --server.maxUploadSize 8

