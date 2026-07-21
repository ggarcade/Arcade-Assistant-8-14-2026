@echo off
cd /d "%~dp0..\gateway"

for %%I in ("%~dp0..") do set "AA_REPO_ROOT=%%~fI"
for %%I in ("%AA_REPO_ROOT%\..") do set "AA_DEFAULT_DRIVE_ROOT=%%~fI"

if not defined AA_DRIVE_ROOT (
    set "AA_DRIVE_ROOT=%AA_DEFAULT_DRIVE_ROOT%"
)
if not defined AA_IDENTITY_ROOT (
    set "AA_IDENTITY_ROOT=%AA_REPO_ROOT%"
)
if not defined FASTAPI_URL (
    set "FASTAPI_URL=http://127.0.0.1:8000"
)

if not defined NODE_ENV (
    set "NODE_ENV=production"
)

set "AA_GATEWAY_EXIT_MARKER=%AA_DRIVE_ROOT%.aa\logs\gateway.exit"
if not exist "%AA_DRIVE_ROOT%.aa\logs" mkdir "%AA_DRIVE_ROOT%.aa\logs" >nul 2>&1
if exist "%AA_GATEWAY_EXIT_MARKER%" del /Q "%AA_GATEWAY_EXIT_MARKER%" >nul 2>&1

"%AA_REPO_ROOT%\.venv\Scripts\python.exe" "%AA_REPO_ROOT%\scripts\run_gateway_with_vault.py"
set "AA_GATEWAY_EXIT_CODE=%ERRORLEVEL%"
> "%AA_GATEWAY_EXIT_MARKER%.tmp" echo %AA_GATEWAY_EXIT_CODE%
move /Y "%AA_GATEWAY_EXIT_MARKER%.tmp" "%AA_GATEWAY_EXIT_MARKER%" >nul 2>&1
exit /b %AA_GATEWAY_EXIT_CODE%
