@echo off
title KumbhRakshak AI - Command Center (local)
cd /d "%~dp0"

if not exist "venv\Scripts\python.exe" (
    echo [setup] Creating Python virtual environment...
    python -m venv venv || goto :error
    "venv\Scripts\python.exe" -m pip install -q -r requirements.txt || goto :error
)

if not exist "frontend\dist\index.html" (
    echo [setup] Building dashboard...
    pushd frontend
    call npm ci --no-audit --no-fund || goto :error
    call npm run build || goto :error
    popd
)

echo.
echo   Dashboard : http://localhost:8000
echo   API docs  : http://localhost:8000/docs
echo   Sign in with the admin account (see README, "First sign-in").
echo.
start "" "http://localhost:8000"
"venv\Scripts\python.exe" -m uvicorn backend.main:app --host 127.0.0.1 --port 8000
goto :eof

:error
echo Setup failed. See the messages above.
pause
