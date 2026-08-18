$ErrorActionPreference = "Stop"

$Root = Split-Path -Parent $MyInvocation.MyCommand.Path
$Venv = Join-Path $Root ".venv"
$Python = Join-Path $Venv "Scripts\python.exe"

if (-not (Get-Command py -ErrorAction SilentlyContinue) -and -not (Get-Command python -ErrorAction SilentlyContinue)) {
    throw "Python 3.12 or newer is required. Install it from python.org, then run this installer again."
}

$BootstrapArgs = if (Get-Command py -ErrorAction SilentlyContinue) { @("-3") } else { @() }
if (-not (Test-Path $Python)) {
    & (if (Get-Command py -ErrorAction SilentlyContinue) { "py" } else { "python" }) @BootstrapArgs -m venv $Venv
}

& $Python -m pip install --upgrade pip
& $Python -m pip install --editable $Root

Write-Host "ChaosNet is installed in $Venv" -ForegroundColor Green
Write-Host "Launch it with: $Root\run.py" -ForegroundColor Cyan
Write-Host "For a desktop shortcut, create a shortcut to: $Venv\Scripts\chaosnet.exe" -ForegroundColor Cyan
Write-Host "Npcap is intentionally not installed automatically; use the in-app prerequisite check." -ForegroundColor Yellow
