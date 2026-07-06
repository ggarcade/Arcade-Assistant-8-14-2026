@echo off
setlocal EnableExtensions EnableDelayedExpansion

rem ============================================================================
rem  Dewey Electron Overlay Launcher
rem  Resolves the shipped sidecar entrypoint and writes its console proof to disk.
rem ============================================================================

for %%I in ("%~dp0..") do set "AA_REPO_ROOT=%%~fI"
for %%I in ("%AA_REPO_ROOT%\..") do set "AA_DEFAULT_DRIVE_ROOT=%%~fI"

if not defined AA_DRIVE_ROOT (
    set "AA_DRIVE_ROOT=%AA_DEFAULT_DRIVE_ROOT%"
)
if not defined AA_IDENTITY_ROOT (
    set "AA_IDENTITY_ROOT=%AA_REPO_ROOT%"
)

set "FRONTEND_ROOT=%AA_REPO_ROOT%\frontend"
set "OVERLAY_ENTRY=%FRONTEND_ROOT%\electron\main.cjs"
set "LOCAL_ELECTRON=%FRONTEND_ROOT%\node_modules\.bin\electron.cmd"
set "LOGDIR=%AA_IDENTITY_ROOT%\.aa\logs"
set "LOGFILE=%LOGDIR%\dewey-overlay.log"
set "RUN_LOGFILE=%LOGDIR%\dewey-overlay-run-%RANDOM%-%RANDOM%.log"
set "RUN_LOG_POINTER=%LOGDIR%\dewey-overlay-run-latest.txt"
set "ELECTRON_CMD="

if not exist "%OVERLAY_ENTRY%" (
    echo [ERROR] Dewey overlay entrypoint missing: %OVERLAY_ENTRY%
    exit /b 1
)

if exist "%LOCAL_ELECTRON%" (
    set "ELECTRON_CMD=%LOCAL_ELECTRON%"
) else (
    for /f "delims=" %%E in ('where electron 2^>nul') do (
        if not defined ELECTRON_CMD set "ELECTRON_CMD=%%~fE"
    )
)

if not defined ELECTRON_CMD (
    echo [ERROR] Electron runtime missing. Run npm install in frontend or install electron on PATH.
    exit /b 1
)

if /I "%~1"=="--check" (
    echo [OK] Dewey overlay dependency check passed.
    echo       Electron: %ELECTRON_CMD%
    echo       Entry:    %OVERLAY_ENTRY%
    exit /b 0
)

if not exist "%LOGDIR%" (
    mkdir "%LOGDIR%"
    if errorlevel 1 (
        echo [ERROR] Could not create Dewey overlay log folder: %LOGDIR%
        exit /b 1
    )
)

rem WHY(LORA-ELECTRON-RELAUNCH): do not hold the shared dewey-overlay.log open
rem for the whole Electron lifetime. Windows locks that append handle and makes
rem duplicate launches fail before Electron can focus the existing app window.
>> "%LOGFILE%" echo ============================================================
>> "%LOGFILE%" echo [INFO] Dewey overlay wrapper starting at %DATE% %TIME%
>> "%LOGFILE%" echo [INFO] Repo: %AA_REPO_ROOT%
>> "%LOGFILE%" echo [INFO] Drive root: %AA_DRIVE_ROOT%
>> "%LOGFILE%" echo [INFO] Identity root: %AA_IDENTITY_ROOT%
>> "%LOGFILE%" echo [INFO] Electron: %ELECTRON_CMD%
>> "%LOGFILE%" echo [INFO] Entry: %OVERLAY_ENTRY%
>> "%LOGFILE%" echo [INFO] Run log: %RUN_LOGFILE%
rem WHY(STARTUP-READY-1): start-aa.bat needs the exact randomized run log
rem when Electron fails before the shell marker appears.
> "%RUN_LOG_POINTER%" echo %RUN_LOGFILE%

>> "%RUN_LOGFILE%" 2>&1 (
    echo ============================================================
    echo [INFO] Dewey overlay console starting at %DATE% %TIME%
    echo [INFO] Repo: %AA_REPO_ROOT%
    echo [INFO] Drive root: %AA_DRIVE_ROOT%
    echo [INFO] Identity root: %AA_IDENTITY_ROOT%
    echo [INFO] Electron: %ELECTRON_CMD%
    echo [INFO] Entry: %OVERLAY_ENTRY%
    rem The Electron app owns duplicate protection; start-aa still checks first
    rem so the operator sees "reused" instead of a short-lived duplicate exit.
    call "%ELECTRON_CMD%" "%OVERLAY_ENTRY%"
    set "OVERLAY_EXIT=!ERRORLEVEL!"
    echo [INFO] Dewey overlay process exited with code !OVERLAY_EXIT! at %DATE% %TIME%
)

>> "%LOGFILE%" echo [INFO] Dewey overlay process exited with code !OVERLAY_EXIT! at %DATE% %TIME%

exit /b !OVERLAY_EXIT!
