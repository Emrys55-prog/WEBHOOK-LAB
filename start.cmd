@echo off
setlocal
cd /d "%~dp0"
where uv >nul 2>&1
if errorlevel 1 (
  echo uv is missing. Install it using the instructions in README.md.
  pause
  exit /b 1
)
if not exist .env (
  copy .env.example .env >nul
  if errorlevel 1 goto failed
)
uv sync --locked --extra dev
if errorlevel 1 goto failed
echo Open http://127.0.0.1:8080 in your browser. Press Ctrl+C to stop.
uv run --no-sync uvicorn webhook_lab.main:app --app-dir src --host 127.0.0.1 --port 8080 --no-access-log
if errorlevel 1 goto failed
exit /b 0
:failed
echo Startup failed. Check the message above and see README.md.
pause
exit /b 1
