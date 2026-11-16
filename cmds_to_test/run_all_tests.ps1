# PowerShell Script to Execute Automated Tests for Invoice Locator
$ErrorActionPreference = "Stop"

Write-Host "==========================================================" -ForegroundColor Cyan
Write-Host " INVOICE LOCATOR: AUTOMATED TEST RUNNER" -ForegroundColor Cyan
Write-Host "==========================================================" -ForegroundColor Cyan

# Step 1: Run full pytest suite
Write-Host "`n[1/3] Running Pytest Unit & Regression Suite..." -ForegroundColor Yellow
python -m pytest -v
if ($LASTEXITCODE -ne 0) {
    Write-Host "Pytest failed!" -ForegroundColor Red
    exit $LASTEXITCODE
}

# Step 2: Run End-to-End Verification
Write-Host "`n[2/3] Running Hands-Free End-to-End Verification..." -ForegroundColor Yellow
python scripts/verify_e2e.py
if ($LASTEXITCODE -ne 0) {
    Write-Host "E2E verification failed!" -ForegroundColor Red
    exit $LASTEXITCODE
}

# Step 3: Run Clean-Machine Packaging Verification
Write-Host "`n[3/3] Running Clean-Machine Packaging Verification..." -ForegroundColor Yellow
python scripts/verify_clean_packaging.py
if ($LASTEXITCODE -ne 0) {
    Write-Host "Clean-machine verification failed!" -ForegroundColor Red
    exit $LASTEXITCODE
}

Write-Host "`n==========================================================" -ForegroundColor Green
Write-Host " ALL TEST SUITES PASSED SUCCESSFULLY!" -ForegroundColor Green
Write-Host "==========================================================" -ForegroundColor Green
