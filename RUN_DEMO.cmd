@echo off
setlocal
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" (
  python -m venv .venv || goto failed
)
if not exist ".venv\installed.ok" (
  ".venv\Scripts\python.exe" -m pip install -r requirements.txt || goto failed
  echo installed>".venv\installed.ok"
)
echo Open http://127.0.0.1:8765 in your browser.
".venv\Scripts\python.exe" app.py
goto done
:failed
echo Setup could not finish. Check the error shown above.
pause
:done
