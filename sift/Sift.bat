@echo off
title Sift
cd /d "%~dp0"
curl -s -o nul http://127.0.0.1:8620/api/health && (start "" http://127.0.0.1:8620/ & exit /b)
".venv\Scripts\python.exe" run.py --open
pause
