param(
    [double]$MinPrice,
    [double]$MinPctUp,
    [long]$MinVolume
)

$ErrorActionPreference = "Stop"
Set-Location -LiteralPath $PSScriptRoot
$Host.UI.RawUI.WindowTitle = "US Stock & ETF Scanner"

function Read-Default([string]$Prompt, [string]$Default) {
    $value = Read-Host "$Prompt [$Default]"
    if ([string]::IsNullOrWhiteSpace($value)) { return $Default }
    return $value.Trim()
}

try {
    Clear-Host
    Write-Host "============================================================" -ForegroundColor Cyan
    Write-Host "              US STOCK & ETF SCANNER" -ForegroundColor Cyan
    Write-Host "  NASDAQ | NYSE | NYSE American | NYSE Arca" -ForegroundColor Cyan
    Write-Host "  Common stocks and filtered non-leveraged ETFs" -ForegroundColor DarkGray
    Write-Host "============================================================`n" -ForegroundColor Cyan

    $python = Join-Path $PSScriptRoot ".venv\Scripts\python.exe"
    if (-not (Test-Path -LiteralPath $python)) {
        Write-Host "First-time setup: creating the local Python environment..." -ForegroundColor Yellow
        & py -3 -m venv (Join-Path $PSScriptRoot ".venv")
        if ($LASTEXITCODE -ne 0) { throw "Python 3 was not found. Install it from https://www.python.org/downloads/" }
        & $python -m pip install --disable-pip-version-check -r (Join-Path $PSScriptRoot "requirements.txt")
        if ($LASTEXITCODE -ne 0) { throw "Dependency installation failed." }
    }

    if (-not $PSBoundParameters.ContainsKey("MinPrice")) {
        $MinPrice = [double](Read-Default "Minimum Stock Price ($)" "5.00")
    }
    if (-not $PSBoundParameters.ContainsKey("MinPctUp")) {
        $MinPctUp = [double](Read-Default "Minimum % Up Today" "5.0")
    }
    if (-not $PSBoundParameters.ContainsKey("MinVolume")) {
        $MinVolume = [long](Read-Default "Minimum Cumulative Daily Volume" "500000")
    }
    if ($MinPrice -lt 0 -or $MinPctUp -lt 0 -or $MinVolume -lt 0) {
        throw "All three thresholds must be zero or greater."
    }

    Write-Host "`nScanning the full filtered market. Press Ctrl+C to cancel.`n" -ForegroundColor Yellow
    & $python (Join-Path $PSScriptRoot "scanner.py") --min_price $MinPrice --min_pct_up $MinPctUp --min_volume $MinVolume
    $scanExitCode = $LASTEXITCODE
    if ($scanExitCode -ne 0) { throw "Scanner exited with code $scanExitCode." }
    Write-Host "`nResults: $(Join-Path $PSScriptRoot 'last_scan_results.csv')" -ForegroundColor Green
}
catch {
    Write-Host "`nERROR: $($_.Exception.Message)" -ForegroundColor Red
}
finally {
    Write-Host ""
    Read-Host "Press Enter to close"
}
