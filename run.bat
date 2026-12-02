@echo off
title Score Viewer Launcher
echo ===================================================
echo             Starting Score Viewer App
echo ===================================================
echo.

cd /d "%~dp0"

:: 1. Check if Python is installed
python --version >nul 2>&1
if errorlevel 1 goto nopython

:: 2. Setup Virtual Environment
if not exist venv python -m venv venv

:: 3. Install/Update requirements
echo [INFO] Activating virtual environment and verifying packages...
call venv\Scripts\activate.bat
pip install -r backend\requirements.txt

:: 4. Start the backend invisibly (hidden window style)
echo [INFO] Starting FastAPI server invisibly on http://localhost:8000 ...
for /f "tokens=5" %%a in ('netstat -aon ^| findstr :8000') do (
    taskkill /F /PID %%a >nul 2>&1
)
powershell -Command "$env:PYTHONPATH = '%cd%'; Start-Process '%cd%\venv\Scripts\uvicorn.exe' -ArgumentList 'backend.main:app', '--host', '0.0.0.0', '--port', '8000' -WindowStyle Hidden"

:: 5. Wait a moment for server to boot up
timeout /t 3 /nobreak >nul

:: 6. Launch Chrome using Profile 11
echo [INFO] Launching Chrome with Profile 11...
start chrome --profile-directory="Profile 11" "http://localhost:8000"

echo.
echo ===================================================
echo  Score Viewer has been launched successfully!
echo  Keep the backend terminal window open to use the app.
echo ===================================================
echo.
timeout /t 5 >nul
exit /b 0

:nopython
echo [ERROR] Python is not installed or not in your PATH.
echo Please install Python and try again.
pause
exit /b 1
