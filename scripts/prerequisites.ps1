param([string]$Python, [switch]$CheckOnly)
$ErrorActionPreference = 'Stop'

function Update-PrerequisitePath {
    $env:PATH = [Environment]::GetEnvironmentVariable('Path', 'Machine') + ';' +
        [Environment]::GetEnvironmentVariable('Path', 'User') + ';' + $env:PATH
}

function Find-AppPython([string]$Provided) {
    $ErrorActionPreference = 'Continue'
    $candidates = @()
    if ($Provided) { $candidates = @($Provided) }
    else {
        if (Get-Command py -ErrorAction SilentlyContinue) {
            $found = & py -3.13 -c 'import sys; print(sys.executable)' 2>$null
            if ($LASTEXITCODE -eq 0) { $candidates += $found }
        }
        $candidates += @("$env:LOCALAPPDATA\Programs\Python\Python313\python.exe",
            "$env:ProgramFiles\Python313\python.exe")
    }
    foreach ($candidate in $candidates) {
        if (Test-Path -LiteralPath $candidate) {
            & $candidate -c "import sys, sysconfig; assert sys.version_info[:2] == (3,13) and sys.maxsize > 2**32 and not sysconfig.get_config_var('Py_GIL_DISABLED')" 2>$null
            if ($LASTEXITCODE -eq 0) { return $candidate }
        }
    }
}

function Find-PrerequisiteTool([string]$Name, [string[]]$Locations) {
    $ErrorActionPreference = 'Continue'
    $command = if ($Name) { Get-Command $Name -CommandType Application -ErrorAction SilentlyContinue | Select-Object -First 1 }
    $candidates = @($Locations)
    if ($command) { $candidates = @($command.Source) + $candidates }
    foreach ($candidate in $candidates) {
        if ($candidate -and (Test-Path -LiteralPath $candidate)) {
            & $candidate --version 2>&1 | Out-Null
            if ($LASTEXITCODE -eq 0) { return $candidate }
        }
    }
}

function Install-Prerequisite([string]$Id, [string[]]$ExtraArguments, [switch]$CheckOnly) {
    if ($CheckOnly) { throw "Missing prerequisite: $Id. Run Setup Clear Leaf.cmd to install it." }
    if (-not (Get-Command winget -ErrorAction SilentlyContinue)) {
        throw 'Windows Package Manager (winget) is missing. Install/update Microsoft App Installer from Microsoft Store, or use the manual links in INSTALL.md.'
    }
    Write-Host "Installing $Id through Windows Package Manager. Complete any installer or Windows permission prompts."
    & winget install --id $Id --exact --source winget @ExtraArguments | Out-Host
    if ($LASTEXITCODE -ne 0) { throw "Installation of $Id failed (exit $LASTEXITCODE). See INSTALL.md for manual installation, then rerun setup." }
    Update-PrerequisitePath
}

function Invoke-ClearLeafPrerequisites([string]$Python, [switch]$CheckOnly) {
    if (-not [Environment]::Is64BitOperatingSystem -or $env:PROCESSOR_ARCHITEW6432 -eq 'ARM64' -or $env:PROCESSOR_ARCHITECTURE -eq 'ARM64') {
        throw 'Clear Leaf setup supports Windows x64 (Intel/AMD).'
    }
    $resolvedPython = Find-AppPython $Python
    if (-not $resolvedPython) {
        if ($Python) { throw 'The supplied Python must be a standard Python 3.13 x64 build.' }
        Install-Prerequisite 'Python.Python.3.13' @('--architecture', 'x64', '--scope', 'user', '--custom', 'Include_launcher=1 InstallLauncherAllUsers=0 Include_freethreaded=0') -CheckOnly:$CheckOnly
        $resolvedPython = Find-AppPython
        if (-not $resolvedPython) { throw 'Python 3.13 x64 was not detected. Restart setup or follow INSTALL.md.' }
    }
    Write-Host "PASS: standard Python 3.13 x64 ($resolvedPython)"

    $ollamaLocations = @("$env:LOCALAPPDATA\Programs\Ollama\ollama.exe")
    $ollama = Find-PrerequisiteTool 'ollama' $ollamaLocations
    if (-not $ollama) {
        Install-Prerequisite 'Ollama.Ollama' @('--architecture', 'x64', '--scope', 'user') -CheckOnly:$CheckOnly
        $ollama = Find-PrerequisiteTool 'ollama' $ollamaLocations
        if (-not $ollama) { throw 'Ollama was not detected after installation. Restart setup or follow INSTALL.md.' }
    }
    Write-Host 'PASS: Ollama runtime'

    if ($env:TESSERACT_CMD -and -not (Test-Path -LiteralPath $env:TESSERACT_CMD)) {
        throw 'TESSERACT_CMD points to a missing file. Correct it before continuing.'
    }
    $ocrLocations = @($env:TESSERACT_CMD, "$env:ProgramFiles\Tesseract-OCR\tesseract.exe", "${env:ProgramFiles(x86)}\Tesseract-OCR\tesseract.exe")
    $ocr = if ($env:TESSERACT_CMD) { Find-PrerequisiteTool '' @($env:TESSERACT_CMD) } else { Find-PrerequisiteTool 'tesseract' $ocrLocations }
    if (-not $ocr) {
        # The WinGet manifest labels the Windows 64-bit Tesseract installer x86; do not filter architecture.
        Install-Prerequisite 'UB-Mannheim.TesseractOCR' @('--interactive') -CheckOnly:$CheckOnly
        $ocr = Find-PrerequisiteTool 'tesseract' $ocrLocations
        if (-not $ocr) { throw 'Tesseract was not detected. Set TESSERACT_CMD or follow INSTALL.md.' }
    }
    $languages = & $ocr --list-langs 2>&1
    if ($LASTEXITCODE -ne 0 -or 'eng' -notin ($languages | ForEach-Object { "$($_)".Trim() })) {
        throw 'Tesseract English (eng) data is missing. Modify the Tesseract installation to include English, then rerun setup. See INSTALL.md.'
    }
    Write-Host 'PASS: Tesseract with English data'
    if ('osd' -notin ($languages | ForEach-Object { "$($_)".Trim() })) {
        Write-Host 'Optional osd data is absent; right-angle OCR fallback is available.'
    }
    return $resolvedPython
}

if ($MyInvocation.InvocationName -ne '.') {
    Invoke-ClearLeafPrerequisites -Python $Python -CheckOnly:$CheckOnly | Out-Host
}
