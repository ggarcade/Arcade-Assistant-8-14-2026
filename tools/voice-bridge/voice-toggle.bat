@echo off
REM ================================================
REM Antigravity Voice Bridge - Toggle Voice Mode
REM Assign this to a Stream Deck button
REM ================================================

set FLAG_FILE=%~dp0.voice-active

if exist "%FLAG_FILE%" (
    del "%FLAG_FILE%" >nul 2>&1
    powershell -WindowStyle Hidden -Command "Add-Type -AssemblyName System.Windows.Forms; [System.Windows.Forms.MessageBox]::Show('Voice Mode: OFF - Text only, no credits used.', 'Antigravity Voice Bridge', 'OK', 'Information')" >nul 2>&1
) else (
    echo %date% %time% > "%FLAG_FILE%"
    powershell -WindowStyle Hidden -Command "Add-Type -AssemblyName System.Windows.Forms; [System.Windows.Forms.MessageBox]::Show('Voice Mode: ON - Brian is live! Credits will be used.', 'Antigravity Voice Bridge', 'OK', 'Information')" >nul 2>&1
)
