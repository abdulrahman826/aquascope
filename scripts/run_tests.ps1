# One-command test run: backend tests with per-module coverage; fails if the Phase-2 (ops) modules fall below 60 %.
# Usage:  powershell -File scripts\run_tests.ps1
$ErrorActionPreference = "Stop"
Set-Location "$PSScriptRoot\..\backend"
$py = if (Test-Path ".venv\Scripts\python.exe") { ".venv\Scripts\python.exe" } else { "python" }
& $py -m pytest tests -q --cov=aquascope --cov-report=term --cov-report=json:coverage.json
if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
& $py ..\scripts\check_coverage.py coverage.json 60
exit $LASTEXITCODE
