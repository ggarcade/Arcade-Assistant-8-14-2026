@echo off
setlocal

rem Explicit one-time upgrade for a cabinet whose scoped token uses the legacy
rem AA_SERVICE_TOKEN vault label. This never weakens normal strict startup.
set "REPO=%~dp0"
for %%I in ("%REPO%..") do set "AA_DRIVE_ROOT=%%~fI"
set "PYTHON_EXE=%REPO%.venv\Scripts\python.exe"

if not exist "%PYTHON_EXE%" (
    echo [FAIL] Cabinet Python runtime is missing: %PYTHON_EXE%
    pause
    exit /b 1
)

echo Migrating the machine-bound cabinet credential vault...
"%PYTHON_EXE%" "%REPO%scripts\migrate_legacy_vault.py" --repo-root "%REPO%" --drive-root "%AA_DRIVE_ROOT%"
if errorlevel 1 (
    echo.
    echo [FAIL] The vault was not migrated. Read the refusal above; do not bypass strict startup.
    pause
    exit /b 1
)

echo.
echo [PASS] Vault verification completed. Run start-aa.bat normally.
pause
exit /b 0
