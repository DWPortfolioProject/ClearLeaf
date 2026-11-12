param([string]$Python, [switch]$SkipModel)
$ErrorActionPreference = 'Stop'
Set-Location (Split-Path $PSScriptRoot -Parent)

function Find-Python([string]$Provided, [string]$Version) {
    if ($Provided) { return $Provided }
    if (-not (Get-Command py -ErrorAction SilentlyContinue)) {
        throw "Install Python $Version x64 with its Python launcher. See INSTALL.md."
    }
    $found = & py "-$Version" -c 'import sys; print(sys.executable)'
    if ($LASTEXITCODE -ne 0) { throw "Install Python $Version x64. See INSTALL.md." }
    return $found.Trim()
}

$Python = Find-Python $Python '3.13'
& $Python -c 'import sys; assert sys.version_info[:2] == (3,13) and sys.maxsize > 2**32'
if ($LASTEXITCODE -ne 0) { throw 'The application requires Python 3.13 x64.' }
& $Python -B scripts\verify_source.py
if ($LASTEXITCODE -ne 0) { throw 'Source verification failed. Use an unmodified source download for initial setup.' }
if (-not (Test-Path '.venv\Scripts\python.exe')) {
    & $Python -m venv .venv
    if ($LASTEXITCODE -ne 0) { throw 'Could not create the application environment.' }
}
& '.venv\Scripts\python.exe' -m pip install -r requirements-lock.txt
if ($LASTEXITCODE -ne 0) { throw 'Application dependency installation failed.' }
& '.venv\Scripts\python.exe' -m pip check
if ($LASTEXITCODE -ne 0) { throw 'Application dependency check failed.' }
& '.venv\Scripts\python.exe' -B scripts\check_installation.py
if ($LASTEXITCODE -ne 0) { throw 'Application/OCR check failed. See INSTALL.md.' }

if ($SkipModel) {
    Write-Host 'Application installed only. Download the tuned model before launching.'
    exit 0
}
& '.venv\Scripts\python.exe' -B scripts\download_model.py
if ($LASTEXITCODE -ne 0) { throw 'Tuned-model download or verification failed. Read the message above and retry when the upload is available.' }
Write-Host 'Installed. Double-click Launch Clear Leaf.cmd.'
