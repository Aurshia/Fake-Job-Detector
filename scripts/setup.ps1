$ErrorActionPreference = 'Stop'
Set-Location (Join-Path $PSScriptRoot '..')
python -m pip install --user uv
if ($LASTEXITCODE) { exit $LASTEXITCODE }
$uvPath = python -c "import sysconfig; print(sysconfig.get_path('scripts', scheme='nt_user'))"
$uv = Join-Path $uvPath 'uv.exe'
& $uv python install 3.11
if ($LASTEXITCODE) { exit $LASTEXITCODE }
if (-not (Test-Path '.venv/Scripts/python.exe')) {
    & $uv venv --python 3.11 .venv
    if ($LASTEXITCODE) { exit $LASTEXITCODE }
}
& $uv pip install --index https://download.pytorch.org/whl/cpu 'torch==2.7.1'
if ($LASTEXITCODE) { exit $LASTEXITCODE }
& $uv pip install -r requirements.txt
if ($LASTEXITCODE) { exit $LASTEXITCODE }
& .venv/Scripts/python.exe -m scripts.init_env

