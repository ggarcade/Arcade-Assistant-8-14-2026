@echo off
setlocal

rem ============================================================================
rem  Arcade Assistant - Legacy Desktop Launcher
rem ============================================================================
rem  Older cabinet shortcuts and install-cabinet.bat point at this file.
rem  The maintained golden-drive launcher is start-aa.bat, which starts the
rem  backend on 127.0.0.1:8000 and the gateway on 127.0.0.1:8787.
rem
rem  Keep this compatibility wrapper small so there is only one real startup
rem  path to audit and maintain.
rem ============================================================================

cd /d "%~dp0"

if not exist "%~dp0start-aa.bat" (
    echo [ERROR] Missing maintained launcher: %~dp0start-aa.bat
    echo.
    echo Arcade Assistant cannot start until start-aa.bat is restored.
    echo.
    pause
    exit /b 1
)

call "%~dp0start-aa.bat"
set "STARTUP_RESULT=%ERRORLEVEL%"

if not "%STARTUP_RESULT%"=="0" (
    echo.
    echo [ERROR] Arcade Assistant startup failed with exit code %STARTUP_RESULT%.
    echo Review the message above and logs under .aa\logs.
    echo.
    pause
)

exit /b %STARTUP_RESULT%
