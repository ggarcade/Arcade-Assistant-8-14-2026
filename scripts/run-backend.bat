@echo off
cd /d "%~dp0.."

for %%I in ("%~dp0..") do set "AA_REPO_ROOT=%%~fI"
for %%I in ("%AA_REPO_ROOT%\..") do set "AA_DEFAULT_DRIVE_ROOT=%%~fI"

if not defined AA_DRIVE_ROOT (
    set "AA_DRIVE_ROOT=%AA_DEFAULT_DRIVE_ROOT%"
)
if not defined AA_IDENTITY_ROOT (
    set "AA_IDENTITY_ROOT=%AA_REPO_ROOT%"
)

:: Startup sleep reduction (audit fix #2, 2026-06-16)
:: Original defaults: WARMUP=0.25s + DEFERRED=1.0s = 1.25s pure sleep every boot.
:: These were conservative safety margins for Uvicorn socket binding, which
:: completes in <10ms. Reduce to 0.05s total to shave ~1.2s off gate-open.
if not defined AA_STARTUP_WARMUP_DELAY_SECONDS (
    set "AA_STARTUP_WARMUP_DELAY_SECONDS=0.05"
)
if not defined AA_DEFERRED_STARTUP_DELAY_SECONDS (
    set "AA_DEFERRED_STARTUP_DELAY_SECONDS=0"
)

set "AA_BACKEND_LOG_DIR=%AA_IDENTITY_ROOT%\.aa\logs"
set "AA_BACKEND_LOG=%AA_BACKEND_LOG_DIR%\backend.log"

if not exist "%AA_BACKEND_LOG_DIR%" (
    mkdir "%AA_BACKEND_LOG_DIR%" >nul 2>&1
)

:: Bound backend.log before opening it for append. Keep five 10 MB generations.
"%AA_REPO_ROOT%\.venv\Scripts\python.exe" "%AA_REPO_ROOT%\scripts\rotate_log.py" "%AA_BACKEND_LOG%" --max-bytes 10485760 --backups 5 >nul 2>&1

:: Prefer explicit PowerShell path for reliability
set POWERSHELL_EXE=%SystemRoot%\System32\WindowsPowerShell\v1.0\powershell.exe
if not exist "%POWERSHELL_EXE%" set POWERSHELL_EXE=powershell

:: Delegate to the canonical startup script (loads .env, uses venv, guards WSL)
:: WHY: start-aa.bat launches this window minimized, so uncaptured uvicorn
:: tracebacks disappear. backend.log is the operator-visible crash trail.
>>"%AA_BACKEND_LOG%" echo.
>>"%AA_BACKEND_LOG%" echo [%DATE% %TIME%] Starting backend via scripts\run-backend.bat
"%POWERSHELL_EXE%" -NoProfile -ExecutionPolicy Bypass -File "%~dp0..\\start_backend.ps1" >>"%AA_BACKEND_LOG%" 2>&1
set "AA_BACKEND_EXIT=%ERRORLEVEL%"
if not "%AA_BACKEND_EXIT%"=="0" (
    >>"%AA_BACKEND_LOG%" echo [%DATE% %TIME%] Backend exited with code %AA_BACKEND_EXIT%.
)
exit /b %AA_BACKEND_EXIT%
