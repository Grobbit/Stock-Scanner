$ErrorActionPreference = "Stop"
Set-Location -LiteralPath $PSScriptRoot
$python = Join-Path $PSScriptRoot ".venv\Scripts\python.exe"

if (-not (Test-Path -LiteralPath $python)) {
    & py -3 -m venv (Join-Path $PSScriptRoot ".venv")
    if ($LASTEXITCODE -ne 0) { throw "Python 3 is required: https://www.python.org/downloads/" }
}
& $python -m pip install --disable-pip-version-check -r (Join-Path $PSScriptRoot "requirements.txt")
if ($LASTEXITCODE -ne 0) { throw "Dependency installation failed." }
& $python (Join-Path $PSScriptRoot "universe.py") --force
if ($LASTEXITCODE -ne 0) { throw "Universe download failed." }
Write-Host "`nSetup complete. Run .\run_scanner.ps1 to start a scan." -ForegroundColor Green
Read-Host "Press Enter to close"
