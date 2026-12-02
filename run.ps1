# Score Viewer Launcher for PowerShell
Write-Host "===================================================" -ForegroundColor Cyan
Write-Host "            Starting Score Viewer App" -ForegroundColor Cyan
Write-Host "===================================================" -ForegroundColor Cyan
Write-Host ""

# Set location to script directory
$ScriptDir = Split-Path -Parent $MyInvocation.MyCommand.Path
if ($ScriptDir) { Set-Location $ScriptDir }

# 1. Check Python
try {
    $null = python --version
} catch {
    Write-Error "Python is not installed or not in your PATH. Please install Python and try again."
    Read-Host "Press Enter to exit"
    exit 1
}

# 2. Setup Virtual Environment
if (-not (Test-Path "venv")) {
    Write-Host "[INFO] Creating Python virtual environment (venv)..." -ForegroundColor Yellow
    python -m venv venv
}

# 3. Install/Update requirements
Write-Host "[INFO] Activating virtual environment and verifying packages..." -ForegroundColor Yellow
& .\venv\Scripts\pip.exe install -r backend\requirements.txt

# 4. Start the backend invisibly (hidden window style)
Write-Host "[INFO] Starting FastAPI server invisibly on http://localhost:8000 ..." -ForegroundColor Yellow
$portProc = Get-NetTCPConnection -LocalPort 8000 -ErrorAction SilentlyContinue
if ($portProc) {
    Stop-Process -Id $portProc.OwningProcess[0] -Force -ErrorAction SilentlyContinue
    Start-Sleep -Seconds 1
}
$env:PYTHONPATH = $ScriptDir
Start-Process "$ScriptDir\venv\Scripts\uvicorn.exe" -ArgumentList "backend.main:app", "--host", "0.0.0.0", "--port", "8000" -WindowStyle Hidden

# 5. Wait a moment for server to boot up
Start-Sleep -Seconds 3

# 6. Launch Chrome using Profile 11
Write-Host "[INFO] Launching Chrome with Profile 11..." -ForegroundColor Yellow
Start-Process "chrome.exe" -ArgumentList '--profile-directory="Profile 11"', 'http://localhost:8000'

Write-Host ""
Write-Host "===================================================" -ForegroundColor Green
Write-Host " Score Viewer has been launched successfully!" -ForegroundColor Green
Write-Host " Keep the backend terminal window open to use the app." -ForegroundColor Green
Write-Host "===================================================" -ForegroundColor Green
Write-Host ""
Start-Sleep -Seconds 3
