Set-Location (Join-Path $PSScriptRoot '..')
& .venv/Scripts/python.exe -m pytest @args

