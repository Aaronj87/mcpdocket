# MCP Docket: one-command start (Windows PowerShell mirror of run.sh).
$ErrorActionPreference = "Stop"
Set-Location $PSScriptRoot
if (-not (Test-Path ".venv")) {
    python -m venv .venv
    .venv\Scripts\pip install -q -r requirements.txt
}
Write-Host "MCP Docket running at http://127.0.0.1:5000"
.venv\Scripts\python app.py
