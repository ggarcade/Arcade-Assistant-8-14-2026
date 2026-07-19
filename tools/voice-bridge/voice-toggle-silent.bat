@echo off
REM ================================================
REM Antigravity Voice Bridge - Silent Toggle
REM No popup dialog - just a brief toast notification
REM Best for during filming (non-intrusive)
REM ================================================

set FLAG_FILE=%~dp0.voice-active

if exist "%FLAG_FILE%" (
    del "%FLAG_FILE%" >nul 2>&1
    powershell -WindowStyle Hidden -Command "[console]::beep(300,150); [console]::beep(200,150)"
) else (
    echo %date% %time% > "%FLAG_FILE%"
    powershell -WindowStyle Hidden -Command "[console]::beep(200,150); [console]::beep(300,150)"
)
