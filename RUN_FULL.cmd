@echo off
setlocal
cd /d "%~dp0"
docker compose up -d --wait
if errorlevel 1 (
  echo Start Docker Desktop and try again, or use RUN_DEMO.cmd for the local preview.
  pause
  exit /b 1
)
set POSTGRES_DSN=postgresql://repair:repair_demo_local@127.0.0.1:5433/repairconnect
set MONGODB_URI=mongodb://127.0.0.1:27018
where ollama >nul 2>nul
if not errorlevel 1 (
  ollama list | findstr /i "qwen2.5:3b" >nul
  if not errorlevel 1 set OLLAMA_MODEL=qwen2.5:3b
)
call RUN_DEMO.cmd
