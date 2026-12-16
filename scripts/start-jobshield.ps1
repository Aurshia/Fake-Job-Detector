param(
    [ValidateRange(1024,65535)][int]$ApiPort = 8000,
    [ValidateRange(1024,65535)][int]$FrontendPort = 8501
)

$ErrorActionPreference = 'Stop'
Set-Location (Join-Path $PSScriptRoot '..')
if (!(Test-Path '.venv/Scripts/python.exe')) { throw 'Run scripts/setup.ps1 to create the Python environment.' }
$jsPython = (Resolve-Path '.venv/Scripts/python.exe').Path
$jsLog = Join-Path (Get-Location).Path 'data/evaluation/startup'
New-Item -Path $jsLog -ItemType Directory -Force | Out-Null

function Get-LocalResponse([string]$Url) {
    try { Invoke-RestMethod -Uri $Url -TimeoutSec 3 } catch { $null }
}

function Start-LocalService([string]$Executable, [string[]]$Arguments, [string]$Name, [string]$HealthUrl) {
    $jsOptions = @{
        FilePath = $Executable
        ArgumentList = $Arguments
        WindowStyle = 'Hidden'
        PassThru = $true
        RedirectStandardOutput = Join-Path $jsLog "$Name.log"
        RedirectStandardError = Join-Path $jsLog "$Name.error.log"
    }
    $jsProcess = Start-Process @jsOptions
    $jsDeadline = (Get-Date).AddSeconds(35)
    do {
        $jsResponse = Get-LocalResponse $HealthUrl
        if ($null -ne $jsResponse) { return $jsResponse }
        if ($jsProcess.HasExited) { break }
        Start-Sleep -Milliseconds 400
    } while ((Get-Date) -lt $jsDeadline)
    throw "The service at $HealthUrl did not become ready. See data/evaluation/startup."
}

$jsTagsUrl = 'http://127.0.0.1:11434/api/tags'
$jsTags = Get-LocalResponse $jsTagsUrl
if ($null -eq $jsTags) {
    $jsOllama = Get-Command ollama -ErrorAction SilentlyContinue
    if ($jsOllama) {
        $env:OLLAMA_NUM_PARALLEL = '1'
        $jsTags = Start-LocalService $jsOllama.Source @('serve') 'ollama' $jsTagsUrl
    } else {
        Write-Warning 'Ollama is unavailable. JobShield will show partial text analysis.'
    }
}
if ($jsTags) {
    $jsRequiredModels = @('qwen2.5:3b-instruct', 'qwen3.5:4b')
    foreach ($jsModel in $jsRequiredModels) {
        if ($jsModel -notin $jsTags.models.name) {
            Write-Warning "Install the local model with ollama pull $jsModel."
        }
    }
}

& $jsPython -m scripts.init_env
if ($LASTEXITCODE) { exit $LASTEXITCODE }
& $jsPython -c "from dotenv import load_dotenv; load_dotenv(); import os; from backend.inputs import ocr_status; from backend.audio_input import model_ready; from backend.spoken_report import windows_voice; assert os.getenv('JOBSHIELD_API_KEY'), 'Set JOBSHIELD_API_KEY in .env'; print('English OCR:', ocr_status(('eng',))['state']); print('Whisper files and packages:', 'ready' if model_ready() else 'unavailable'); print('Windows speech runtime:', 'ready' if windows_voice() else 'unavailable')"
if ($LASTEXITCODE) { exit $LASTEXITCODE }

$env:JOBSHIELD_API_URL = "http://127.0.0.1:$ApiPort"
$jsDocsUrl = "$env:JOBSHIELD_API_URL/openapi.json"
$jsDocs = Get-LocalResponse $jsDocsUrl
if ($null -eq $jsDocs) {
    $jsArgs = @('-m','uvicorn','backend.main:app','--host','127.0.0.1','--port',"$ApiPort",'--no-access-log')
    $jsDocs = Start-LocalService $jsPython $jsArgs "backend-$ApiPort" $jsDocsUrl
}
if ($jsDocs.info.title -ne 'JobShield' -or '/api/investigate/audit' -notin $jsDocs.paths.PSObject.Properties.Name) {
    throw "Port $ApiPort does not serve the current JobShield backend. Stop the old process or choose a different port."
}
& $jsPython -c "from frontend.client import request; r=request('GET','/api/models/status',timeout=6); print('Ollama connection:', 'ready' if r['ollama'] else 'unavailable')"
if ($LASTEXITCODE) { exit $LASTEXITCODE }

$jsFrontend = "http://127.0.0.1:$FrontendPort"
if ($null -eq (Get-LocalResponse "$jsFrontend/_stcore/health")) {
    $jsArgs = @('-m','streamlit','run','frontend/app.py','--server.address=127.0.0.1',"--server.port=$FrontendPort",
                '--server.headless=true','--browser.gatherUsageStats=false')
    Start-LocalService $jsPython $jsArgs "frontend-$FrontendPort" "$jsFrontend/_stcore/health" | Out-Null
}
Write-Output "JobShield Investigation Desk: $jsFrontend"
