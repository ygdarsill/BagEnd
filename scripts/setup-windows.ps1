# One-time setup for BagEnd on Windows 10/11. Keeps everything it can local to this folder.
# Run from the repo folder in PowerShell:
#     powershell -ExecutionPolicy Bypass -File scripts\setup-windows.ps1            # basic
#     powershell -ExecutionPolicy Bypass -File scripts\setup-windows.ps1 -Ocr       # also install Tesseract (for `bagend.py ocr`)
#     powershell -ExecutionPolicy Bypass -File scripts\setup-windows.ps1 -Git       # also install Git
#
# Installed globally only when missing: Python and Node.js (needed), Git and Tesseract (only if you pass -Git / -Ocr).
# Installed locally: Python test packages in .venv\, website packages in web\node_modules\.
# Running BagEnd itself (crawl, osm, build) needs no packages at all: plain `py bagend.py ...` works.

param([switch]$Ocr, [switch]$Git)
$ErrorActionPreference = "Stop"
$repo = Split-Path -Parent $PSScriptRoot
Set-Location $repo

function Have($cmd) { return [bool](Get-Command $cmd -ErrorAction SilentlyContinue) }

function Install($id, $name) {
    if (-not (Have "winget")) {
        Write-Host "$name is missing and winget is not available. Install $name yourself, then run this again." -ForegroundColor Red
        exit 1
    }
    Write-Host "Installing $name (global) ..." -ForegroundColor Cyan
    winget install --id $id -e --accept-source-agreements --accept-package-agreements --silent
    $env:Path = [System.Environment]::GetEnvironmentVariable("Path", "Machine") + ";" + [System.Environment]::GetEnvironmentVariable("Path", "User")
}

if (-not (Have "py") -and -not (Have "python")) { Install "Python.Python.3.12" "Python" }
if (-not (Have "node")) { Install "OpenJS.NodeJS.LTS" "Node.js LTS" }
if ($Git -and -not (Have "git")) { Install "Git.Git" "Git" }
if ($Ocr -and -not (Have "tesseract") -and -not (Test-Path "C:\Program Files\Tesseract-OCR\tesseract.exe")) {
    Install "UB-Mannheim.TesseractOCR" "Tesseract OCR"
}

$py = if (Have "py") { "py" } else { "python" }
if (-not (Test-Path ".venv\Scripts\python.exe")) {
    Write-Host "Creating local Python environment in .venv ..." -ForegroundColor Cyan
    & $py -m venv .venv
}
$venv = Join-Path $repo ".venv\Scripts\python.exe"
Write-Host "Installing pytest and Pillow into .venv (not global) ..." -ForegroundColor Cyan
& $venv -m pip install --quiet --disable-pip-version-check pytest pillow

Write-Host "Installing website packages into web\node_modules ..." -ForegroundColor Cyan
Push-Location web
npm install --no-fund --no-audit
Pop-Location

Write-Host "Running tests ..." -ForegroundColor Cyan
& $venv -m pytest -q tests
Push-Location web
npx vitest run
Pop-Location

Write-Host ""
Write-Host "All set. Next:" -ForegroundColor Green
Write-Host "  py bagend.py city bangalore      (1-3 hours, safe to stop and resume)"
Write-Host "  cd web; npm run dev              (then open http://localhost:5173)"
if (-not $Ocr) { Write-Host "  Later, for floor plan reading: run this script again with -Ocr" }
