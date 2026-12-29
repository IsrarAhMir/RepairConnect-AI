@echo off
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" (
  echo Run RUN_DEMO.cmd once to install dependencies.
  pause
  exit /b 1
)
".venv\Scripts\python.exe" trace_demo.py
pause
