@echo off
rem PDF Press — starts the local server and opens the workbench.
cd /d "%~dp0"
title PDF Press  ^|  http://127.0.0.1:8590
if not exist ".venv\Scripts\python.exe" (
  echo The virtual environment is missing. Create it with:
  echo   python -m venv --system-site-packages .venv
  echo   .venv\Scripts\python.exe -m pip install -r requirements.txt
  pause
  exit /b 1
)
start "" /b cmd /c "timeout /t 3 /nobreak >nul & start http://127.0.0.1:8590"
".venv\Scripts\python.exe" -m app.server --port 8590
pause
