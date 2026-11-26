# Create .venv and install this repo with dev extras (pytest, pyusb, capstone).
$ErrorActionPreference = "Stop"
$Root = Split-Path -Parent $PSScriptRoot
Set-Location $Root

$Py = Get-Command python -ErrorAction SilentlyContinue
if (-not $Py) {
    Write-Error "python not found on PATH"
}

if (-not (Test-Path "$Root\.venv\Scripts\python.exe")) {
    Write-Host "Creating .venv ..."
    python -m venv .venv
}

$VenvPy = Join-Path $Root ".venv\Scripts\python.exe"
& $VenvPy -m pip install -U pip setuptools wheel
& $VenvPy -m pip install -e ".[dev]"

Write-Host ""
Write-Host "OK. Activate with:"
Write-Host "  .\.venv\Scripts\Activate.ps1"
Write-Host "Then run:"
Write-Host "  pytest"
Write-Host "  duml-dial hello"
