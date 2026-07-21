@echo off
setlocal EnableExtensions DisableDelayedExpansion

echo ============================================================
echo  Arcade Assistant - Factory Seal
echo ============================================================
echo.
echo [SCOREKEEPER WARNING]
echo This operation removes scores.jsonl, tournaments, profiles, handoffs,
echo controller proofs, hardware fingerprints, logs, and donor licenses.
echo It may only target a verified disposable clone. The live source checkout
echo is rejected by scripts\factory_seal.py.
echo.

if "%~1"=="" goto :usage

set "SOURCE_ROOT=%~1"
set "TARGET_ROOT=%~2"
set "REPORT_DIR=%~3"

if not defined TARGET_ROOT goto :usage
if not defined REPORT_DIR goto :usage

set /p SCOREKEEPER_CONFIRM="Type DELETE SCOREKEEPER to continue: "
if not "%SCOREKEEPER_CONFIRM%"=="DELETE SCOREKEEPER" (
  echo [CANCELLED] ScoreKeeper confirmation did not match. No files were removed.
  exit /b 1
)

for %%I in ("%~dp0.") do set "TOOL_REPO=%%~fI"
set "PYTHON_EXE=%TOOL_REPO%\.venv\Scripts\python.exe"
if not exist "%PYTHON_EXE%" set "PYTHON_EXE=py -3.11"

echo.
echo [INFO] Source: %SOURCE_ROOT%
echo [INFO] Target: %TARGET_ROOT%
echo [INFO] Reports: %REPORT_DIR%
echo.

%PYTHON_EXE% "%TOOL_REPO%\scripts\factory_seal.py" seal ^
  --source-root "%SOURCE_ROOT%" ^
  --target-root "%TARGET_ROOT%" ^
  --report-dir "%REPORT_DIR%" ^
  --scorekeeper-confirm "DELETE SCOREKEEPER"

if errorlevel 1 (
  echo [BLOCKED] Factory seal failed. Review the error above; the target was restored.
  exit /b 1
)

echo [OK] Factory seal completed. Run sealed-stage clone preflight next.
exit /b 0

:usage
echo Usage:
echo   clean_for_clone.bat ^<source-drive-root^> ^<target-drive-root^> ^<external-report-dir^>
echo.
echo Before sealing, mark the verified target from this source checkout:
echo   py -3.11 scripts\factory_seal.py mark-target --source-root W:\ --target-root X:\ --clone-verified
exit /b 2
