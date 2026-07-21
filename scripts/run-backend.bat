@echo off
cd /d "%~dp0.."

if not defined AA_DRIVE_ROOT (
    set "AA_DRIVE_ROOT=%~d0\"
)

set "AA_BACKEND_EXIT_MARKER=%AA_DRIVE_ROOT%.aa\logs\backend.exit"
if not exist "%AA_DRIVE_ROOT%.aa\logs" mkdir "%AA_DRIVE_ROOT%.aa\logs" >nul 2>&1
if exist "%AA_BACKEND_EXIT_MARKER%" del /Q "%AA_BACKEND_EXIT_MARKER%" >nul 2>&1

:: Prefer explicit PowerShell path for reliability
set POWERSHELL_EXE=%SystemRoot%\System32\WindowsPowerShell\v1.0\powershell.exe
if not exist "%POWERSHELL_EXE%" set POWERSHELL_EXE=powershell

:: Delegate to the canonical startup script (loads .env, uses venv, guards WSL)
"%POWERSHELL_EXE%" -NoProfile -ExecutionPolicy Bypass -File "%~dp0..\\start_backend.ps1"
set "AA_BACKEND_EXIT_CODE=%ERRORLEVEL%"
> "%AA_BACKEND_EXIT_MARKER%.tmp" echo %AA_BACKEND_EXIT_CODE%
move /Y "%AA_BACKEND_EXIT_MARKER%.tmp" "%AA_BACKEND_EXIT_MARKER%" >nul 2>&1
exit /b %AA_BACKEND_EXIT_CODE%
