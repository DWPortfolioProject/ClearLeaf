# Run with Windows PowerShell. All installation actions below are mocked.
$ErrorActionPreference = 'Stop'
. "$PSScriptRoot\..\scripts\prerequisites.ps1"

function Assert([bool]$Condition, [string]$Message) {
    if (-not $Condition) { throw $Message }
}
function Assert-Throws([scriptblock]$Action, [string]$Expected) {
    try { & $Action } catch {
        Assert ($_.Exception.Message -like "*$Expected*") "Unexpected error: $_"
        return
    }
    throw "Expected error containing: $Expected"
}

# Check-only must stop before invoking the package manager.
Assert-Throws { Install-Prerequisite 'Python.Python.3.13' @() -CheckOnly } 'Missing prerequisite'
function winget { $global:LASTEXITCODE = 42 }
Assert-Throws { Install-Prerequisite 'Python.Python.3.13' @() } 'exit 42'

$script:ready = $true
$script:installed = @()
function Find-AppPython { if ($script:ready -or 'Python.Python.3.13' -in $script:installed) { 'python-test.exe' } }
$script:fakeOcr = Join-Path $env:TEMP ('clearleaf-ocr-test-' + [guid]::NewGuid() + '.cmd')
@('@echo off', 'echo eng', 'echo osd', 'exit /b 0') | Set-Content -LiteralPath $script:fakeOcr -Encoding ASCII
function Find-PrerequisiteTool([string]$Name) {
    $id = if ($Name -eq 'ollama') { 'Ollama.Ollama' } else { 'UB-Mannheim.TesseractOCR' }
    if ($script:ready -or $id -in $script:installed) { $script:fakeOcr }
}
function Install-Prerequisite([string]$Id, [string[]]$ExtraArguments, [switch]$CheckOnly) {
    Assert (-not $CheckOnly) 'A ready check-only run attempted installation'
    $script:installed += $Id
}
try {
    $result = Invoke-ClearLeafPrerequisites -CheckOnly
    Assert ($result -eq 'python-test.exe' -and $script:installed.Count -eq 0) 'Ready tools should be reused'
    $script:ready = $false
    $result = Invoke-ClearLeafPrerequisites
    Assert ($result -eq 'python-test.exe') 'Setup should return the detected Python'
    Assert (($script:installed -join ',') -eq 'Python.Python.3.13,Ollama.Ollama,UB-Mannheim.TesseractOCR') 'Missing tools should install in order'
    @('@echo off', 'echo osd', 'exit /b 0') | Set-Content -LiteralPath $script:fakeOcr -Encoding ASCII
    Assert-Throws { Invoke-ClearLeafPrerequisites } 'English (eng) data is missing'
} finally {
    Remove-Item -LiteralPath $script:fakeOcr -ErrorAction SilentlyContinue
}
Write-Host 'PASS: ready tools, missing tools, check-only, installer failure and missing English data.'
