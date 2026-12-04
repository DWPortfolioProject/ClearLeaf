$ErrorActionPreference = 'Stop'
Set-Location (Split-Path $PSScriptRoot -Parent)
if (-not (Test-Path '.venv\Scripts\python.exe')) { throw 'Run Setup Clear Leaf.cmd first.' }
& '.venv\Scripts\python.exe' -B scripts\check_model.py
if ($LASTEXITCODE -ne 0) { throw 'The exact tuned model is missing or changed. Run setup first.' }
$ollamaCommand = Get-Command ollama -ErrorAction SilentlyContinue
$ollamaExecutable = if ($ollamaCommand) { $ollamaCommand.Source } else { Join-Path $env:LOCALAPPDATA 'Programs\Ollama\ollama.exe' }
if (-not (Test-Path -LiteralPath $ollamaExecutable)) { throw 'Install Ollama for Windows first. See INSTALL.md.' }
$env:OLLAMA_NO_CLOUD = '1'
$env:OLLAMA_HOST = '127.0.0.1:11435'
$env:REFERRAL_OLLAMA_URL = 'http://127.0.0.1:11435'
$env:REFERRAL_MODEL = (Get-Content model-lock.json -Raw | ConvertFrom-Json).model_tag
$env:OLLAMA_MODELS = (Resolve-Path 'vendor\models').Path
$env:OLLAMA_MAX_LOADED_MODELS = '1'
$env:OLLAMA_NUM_PARALLEL = '1'
$env:REFERRAL_DATA_DIR = Join-Path (Get-Location) 'data'
$env:REFERRAL_POLICY_PATH = Join-Path (Get-Location) 'clinic_policy.json'
$env:REFERRAL_OCR_ENGINE = 'auto'
$env:REFERRAL_INTAKE_GUIDANCE = 'intake-v2'
$referralService = $null
$referralBrowser = $null
try {
    if (Test-NetConnection -ComputerName 127.0.0.1 -Port 8501 -InformationLevel Quiet -WarningAction SilentlyContinue) {
        throw 'Port 8501 is already in use. Close the other app before launching.'
    }
    try { $inventory = Invoke-RestMethod -Uri "$env:REFERRAL_OLLAMA_URL/api/tags" -TimeoutSec 2 }
    catch {
        $referralService = Start-Process -FilePath $ollamaExecutable -ArgumentList 'serve' -WindowStyle Hidden -PassThru
        $inventory = $null
        for ($attempt = 0; $attempt -lt 60; $attempt++) {
            Start-Sleep -Milliseconds 500
            if ($referralService.HasExited) { throw 'The local Ollama service exited before becoming ready.' }
            try { $inventory = Invoke-RestMethod -Uri "$env:REFERRAL_OLLAMA_URL/api/tags" -TimeoutSec 1; break } catch { }
        }
        if (-not $inventory) { throw 'The local model service could not start.' }
    }
    $expected = Get-Content model-lock.json -Raw | ConvertFrom-Json
    $model = $inventory.models | Where-Object { $_.name -eq $env:REFERRAL_MODEL }
    if (-not $model -or $model.digest -ne $expected.manifest_sha256) {
        throw 'Port 11435 has a different model. Close that service and retry. The base model will not be substituted.'
    }
    $referralBrowser = Start-Job -ScriptBlock {
        for ($attempt = 0; $attempt -lt 60; $attempt++) {
            Start-Sleep -Milliseconds 500
            try { $null = Invoke-WebRequest 'http://127.0.0.1:8501/_stcore/health' -UseBasicParsing -TimeoutSec 1; Start-Process 'http://127.0.0.1:8501'; break } catch { }
        }
    }
    & '.venv\Scripts\python.exe' -m streamlit run app.py --server.address 127.0.0.1 --server.port 8501 --server.headless true --server.fileWatcherType none --browser.gatherUsageStats false
    if ($LASTEXITCODE -ne 0) { throw 'The app stopped with an error.' }
} finally {
    if ($referralBrowser) { Stop-Job $referralBrowser -ErrorAction SilentlyContinue; Remove-Job $referralBrowser -Force -ErrorAction SilentlyContinue }
    if ($referralService -and -not $referralService.HasExited) { Stop-Process -Id $referralService.Id -ErrorAction SilentlyContinue }
}
