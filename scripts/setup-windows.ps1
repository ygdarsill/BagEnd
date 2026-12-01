# One-time setup for BagEnd on Windows 10/11.
# Run from the repo folder in PowerShell:
#     powershell -ExecutionPolicy Bypass -File scripts\setup-windows.ps1
# Installs (only if missing): Python 3.12, Node.js LTS, Git, Tesseract OCR. Then the Python and web packages.

$ErrorActionPreference = "Stop"
$repo = Split-Path -Parent $PSScriptRoot
Set-Location $repo

function Have($cmd) { return [bool](Get-Command $cmd -ErrorAction SilentlyContinue) }

function Install($id, $name) {
    Write-Host "Installing $name ..." -ForegroundColor Cyan
    winget install --id $id -e --accept-source-agreements --accept-package-agreements --silent
}

if (-not (Have "winget")) {
    Write-Host "winget is missing. Install 'App Installer' from the Microsoft Store, then run this again." -ForegroundColor Red
    exit 1
}

if (-not (Have "py") -and -not (Have "python")) { Install "Python.Python.3.12" "Python 3.12" }
if (-not (Have "node")) { Install "OpenJS.NodeJS.LTS" "Node.js LTS" }
if (-not (Have "git")) { Install "Git.Git" "Git" }
$tess = "C:\Program Files\Tesseract-OCR\tesseract.exe"
if (-not (Have "tesseract") -and -not (Test-Path $tess)) { Install "UB-Mannheim.TesseractOCR" "Tesseract OCR (for reading floor plans)" }

# pick up PATH changes from the installs above without reopening the window
$env:Path = [System.Environment]::GetEnvironmentVariable("Path", "Machine") + ";" + [System.Environment]::GetEnvironmentVariable("Path", "User")

$py = if (Have "py") { "py" } else { "python" }
Write-Host "Python packages (Pillow for OCR, pytest for tests) ..." -ForegroundColor Cyan
& $py -m pip install --upgrade --quiet pillow pytest

Write-Host "Website packages ..." -ForegroundColor Cyan
Push-Location web
npm install --no-fund --no-audit
Pop-Location

Write-Host "Running tests ..." -ForegroundColor Cyan
& $py -m pytest -q tests
Push-Location web
npx vitest run
Pop-Location

Write-Host ""
Write-Host "All set. Next:" -ForegroundColor Green
Write-Host "  $py bagend.py city bangalore      (about 1-2 hours, safe to stop and resume)"
Write-Host "  cd web; npm run dev               (then open http://localhost:5173)"
