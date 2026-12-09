@echo off
title Wrangle Lab - Python server
cd /d "%~dp0webapp"
echo Starting Wrangle Lab on http://127.0.0.1:8470  (close this window to stop)
python server.py %*
if errorlevel 1 (
  echo.
  echo The server stopped with an error. If FastAPI is missing, run:
  echo     python -m pip install fastapi uvicorn pandas lxml
)
pause
