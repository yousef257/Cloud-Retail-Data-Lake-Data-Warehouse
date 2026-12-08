$ErrorActionPreference = "Stop"
$ProjectRoot = Split-Path -Parent $MyInvocation.MyCommand.Path
$VenvPython = Join-Path (Split-Path -Parent $ProjectRoot) ".venv\Scripts\python.exe"

if (Test-Path $VenvPython) {
    $Py = $VenvPython
} else {
    $Py = "python"
}

Write-Host "Starting Cloud Retail Data Platform Dashboard on http://localhost:8501 ..." -ForegroundColor Cyan
& $Py -m streamlit run (Join-Path $ProjectRoot "dashboard\app.py") --server.port 8501 --server.headless true
