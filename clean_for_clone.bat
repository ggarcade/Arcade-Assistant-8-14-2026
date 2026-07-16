@echo off
setlocal
for %%I in ("%~dp0.") do set "SEAL_REPO_ROOT=%%~fI"
for %%I in ("%~dp0..") do set "SEAL_DRIVE_ROOT=%%~fI"
if defined AA_DRIVE_ROOT set "SEAL_DRIVE_ROOT=%AA_DRIVE_ROOT%"
if "%SEAL_DRIVE_ROOT:~-1%"=="\" set "SEAL_DRIVE_ROOT=%SEAL_DRIVE_ROOT:~0,-1%"
set "AA_DRIVE_ROOT=%SEAL_DRIVE_ROOT%"
set "SEAL_REPO_ROOT=%SEAL_REPO_ROOT%"

echo ===============================================
echo   Arcade Assistant - Clean For Clone Utility
echo ===============================================
echo.
echo This script removes cabinet-specific identity and runtime data
echo while preserving the files a golden image needs to boot.
echo.
echo Targets:
echo   - .aa\device_id.txt
echo   - .aa\cabinet_manifest.json
echo   - .aa\logs\*
echo   - .aa\state\*
echo   - state\profile\*
echo   - state\scorekeeper\*
echo   - state\controller\*
echo   - drive-root .aa\state\chuck
echo   - drive-root .aa\backups\controller_chuck
echo   - drive-root config\mappings\controls.json reset from factory-default.json
echo   - drive-root Emulators\MAME\cfg\default.cfg regenerated from factory controls
echo   - drive-root .aa\device_id.txt + cabinet_manifest.json ^(stale identity^)
echo   - drive-root .aa\state\* ^(gunner/voice/profile/scorekeeper residue^)
echo   - drive-root state\console_wizard\controls_signature.json ^(donor sync hash^)
echo   - drive-root Emulators\MAME[ Gamepad]\cfg per-game *.cfg ^(keeps default.cfg^)
echo   - state\marquee_current.json
echo   - state\teknoparrot_*.json
echo   - state\teknoparrot_*.log
echo   - logs\*
echo   - .git and developer caches
echo   - __pycache__, *.pyc, frontend node_modules
echo   - cabinet-specific .env labels ^(DEVICE_NAME / DEVICE_SERIAL^)
echo.
echo Preserved intentionally:
echo   - .aa\manifest.json
echo   - frontend\dist ^(golden image ships prebuilt UI^)
echo   - gateway\node_modules

echo.
set /p CONFIRM="Type Y to proceed, anything else to cancel: "
if /I not "%CONFIRM%"=="Y" (
  echo [CANCELLED] No files were removed.
  exit /b 1
)

echo.
echo [STEP 1] Removing cabinet identity files...
call :DeleteFile ".aa\device_id.txt"
call :DeleteFile ".aa\cabinet_manifest.json"

echo.
echo [STEP 2] Clearing .aa runtime state and logs...
call :CleanFolderContents ".aa\logs"
call :CleanFolderContents ".aa\state"

echo.
echo [STEP 3] Clearing state directories...
call :CleanFolderContents "state\profile"
call :CleanFolderContents "state\scorekeeper"
call :CleanFolderContents "state\controller"
if not exist "state\scorekeeper" mkdir "state\scorekeeper"
if not exist "state\scorekeeper\tournaments" mkdir "state\scorekeeper\tournaments"
if not exist "state\profile" mkdir "state\profile"

echo.
echo [STEP 3.5] Clearing drive-root Chuck residue and resetting arcade controls...
call :CleanDriveRootChuckResidue
if errorlevel 1 exit /b 1

echo.
echo [STEP 3.6] Clearing additional drive-root residue (SEAL-RECONCILE-01)...
call :CleanDriveRootResidue
if errorlevel 1 exit /b 1

echo.
echo [STEP 4] Removing state runtime files...
rem WHY(SEAL-RECONCILE-01 addendum, 2026-07-06): runtime_state.json carries the
rem donor's last in_game session (found live holding a Dec-2025 test fiction).
rem Launch routes rewrite it on first play; a clone must not boot wearing it.
call :DeleteFile "state\runtime_state.json"
call :DeleteFile "state\marquee_current.json"
call :DeleteFile "state\teknoparrot_launch.log"
call :DeleteFile "state\teknoparrot_missing_roms.json"
call :DeleteFile "state\teknoparrot_valid_games.json"

echo.
echo [STEP 5] Resetting cabinet-specific .env labels...
call :SanitizeEnv

echo.
echo [STEP 6] Clearing logs directory...
call :RemoveTree "logs"
mkdir "logs" >nul 2>&1
echo Created fresh logs directory.

echo.
echo [STEP 7] Removing source-control, cache, and dev artifacts...
call :RemoveTree ".git"
call :RemoveTree ".pytest_cache"
call :RemoveTree ".hypothesis"
call :RemoveTree ".mypy_cache"
call :RemoveTree ".ruff_cache"
call :RemoveTree ".uv-cache"
call :RemoveTree ".uvcache"
call :RemoveTree ".venv"
call :RemoveTree "frontend\node_modules"
call :RemoveTree "frontend\coverage"
call :RemoveRecursiveFolders "__pycache__"
call :DeleteRecursiveFiles "*.pyc"
call :DeleteRecursiveFiles "*.pyo"

echo.
echo [STEP 8] Removing temp/debug files...
call :DeleteFile ".tmp_readme_tail.txt"
call :DeleteFile ".tmp_readme_tail500.txt"
call :DeleteRecursiveFiles "npm-debug.log"
call :DeleteRecursiveFiles "yarn-error.log"
call :DeleteRecursiveFiles "pnpm-debug.log"
call :DeleteRecursiveFiles "*.stackdump"
call :DeleteRecursiveFiles "*.tmp"

echo.
if exist "backups" (
  echo Existing backups directory contents:
  dir /b "backups"
) else (
  echo No backups directory detected.
)
if exist "preflight" (
  echo Existing preflight directory contents:
  dir /b "preflight"
) else (
  echo No preflight directory detected.
)
echo.
set /p CLEAN_OLD="Remove backups and preflight snapshots as well? (Y/N): "
if /I "%CLEAN_OLD%"=="Y" (
  call :RemoveTree "backups"
  call :RemoveTree "preflight"
) else (
  echo Skipping backups/preflight cleanup.
)

echo.
echo [OK] Drive cleaned for cloning. frontend\dist and gateway\node_modules were preserved.
exit /b 0

:SanitizeEnv
if not exist ".env" (
  echo .env not found, skipping.
  goto :eof
)
rem --- Device identity: reset to generic values ---
rem --- Drive paths: blank out so start-aa.bat computes them at runtime ---
rem --- Model: ensure latest production model ---
rem --- LAUNCHBOX_ROOT: comment out so code auto-detects from drive root ---
rem --- API keys: scrub to placeholders (proxy handles real keys via Supabase) ---
rem --- WHY(CLONE-KEY-SCRUB-01, 2026-07-06): Backend boot test proved all 40+
rem     routers load with placeholder keys. Proxy architecture handles AI calls
rem     through Supabase Edge Functions. Real keys are dev-only leftovers. ---
powershell -NoProfile -Command ^
  "$path='.env'; $text=Get-Content $path -Raw; " ^
  "$text=$text -replace '(?m)^DEVICE_NAME=.*$', 'DEVICE_NAME=Arcade Cabinet'; " ^
  "$text=$text -replace '(?m)^DEVICE_SERIAL=.*$', 'DEVICE_SERIAL=UNPROVISIONED'; " ^
  "$text=$text -replace '(?m)^AA_DRIVE_ROOT=.*$', 'AA_DRIVE_ROOT='; " ^
  "$text=$text -replace '(?m)^AA_IDENTITY_ROOT=.*$', 'AA_IDENTITY_ROOT='; " ^
  "$text=$text -replace '(?m)^LAUNCHBOX_ROOT=.*$', '# LAUNCHBOX_ROOT auto-detected from drive root'; " ^
  "$text=$text -replace '(?m)^GEMINI_MODEL=.*$', 'GEMINI_MODEL=gemini-3.5-flash'; " ^
  "$text=$text -replace '(?m)^DEWEY_GEMINI_MODEL=.*$', 'DEWEY_GEMINI_MODEL=gemini-3.5-flash'; " ^
  "$text=$text -replace '(?m)^GEMINI_API_KEY=.*$', 'GEMINI_API_KEY=placeholder-boot-only'; " ^
  "$text=$text -replace '(?m)^CLAUDE_API_KEY=.*$', 'CLAUDE_API_KEY=placeholder-boot-only'; " ^
  "$text=$text -replace '(?m)^ANTHROPIC_API_KEY=.*$', 'ANTHROPIC_API_KEY=placeholder-boot-only'; " ^
  "$text=$text -replace '(?m)^ELEVENLABS_API_KEY=.*$', 'ELEVENLABS_API_KEY=placeholder-boot-only'; " ^
  "$text=$text -replace '(?m)^OPENAI_API_KEY=.*$', 'OPENAI_API_KEY=placeholder-boot-only'; " ^
  "$text=$text -replace '(?m)^SUPABASE_SERVICE_ROLE_KEY=.*$', 'SUPABASE_SERVICE_ROLE_KEY=VAULT_MANAGED'; " ^
  "$text=$text -replace '(?m)^SUPABASE_SERVICE_KEY=.*$', 'SUPABASE_SERVICE_KEY=VAULT_MANAGED'; " ^
  "Set-Content $path $text"
echo Sanitized .env: device labels, drive paths, model versions, API keys scrubbed
goto :eof


:DeleteFile
if exist "%~1" (
  del /f /q "%~1"
  echo Deleted "%~1"
) else (
  echo "%~1" not found, skipping.
)
goto :eof

:CleanFolderContents
if exist "%~1" (
  del /f /q "%~1\*" >nul 2>&1
  for /d %%d in ("%~1\*") do rd /s /q "%%~d"
  echo Cleared contents of "%~1"
) else (
  echo "%~1" not found, skipping.
)
goto :eof

:RemoveTree
if exist "%~1" (
  rd /s /q "%~1"
  echo Removed "%~1"
) else (
  echo "%~1" not found, skipping.
)
goto :eof

:RemoveRecursiveFolders
for /d /r %%d in (%~1) do (
  if exist "%%~fd" (
    rd /s /q "%%~fd"
    echo Removed %%~fd
  )
)
goto :eof

:DeleteRecursiveFiles
for /r %%f in (%~1) do (
  if exist "%%~ff" (
    del /f /q "%%~ff"
    echo Deleted %%~ff
  )
)
goto :eof

:CleanDriveRootChuckResidue
if not defined SEAL_DRIVE_ROOT (
  echo [ERROR] Drive root could not be resolved for Chuck cleanup.
  exit /b 1
)
echo Drive root for Chuck cleanup: "%SEAL_DRIVE_ROOT%"
rem SEAL-01 is Chuck-only: never delete or reset CEMU, RetroArch, Dolphin,
rem RPCS3, PPSSPP, Yuzu, console Flycast, or any other Wiz-owned path here.
call :RemoveTree "%SEAL_DRIVE_ROOT%\.aa\state\chuck"
call :RemoveTree "%SEAL_DRIVE_ROOT%\.aa\backups\controller_chuck"
if not exist "%SEAL_DRIVE_ROOT%\config\mappings\factory-default.json" (
  echo [ERROR] Missing factory defaults: "%SEAL_DRIVE_ROOT%\config\mappings\factory-default.json"
  exit /b 1
)
if not exist "%SEAL_DRIVE_ROOT%\config\mappings" mkdir "%SEAL_DRIVE_ROOT%\config\mappings"
copy /Y "%SEAL_DRIVE_ROOT%\config\mappings\factory-default.json" "%SEAL_DRIVE_ROOT%\config\mappings\controls.json" >nul
if errorlevel 1 (
  echo [ERROR] Failed to reset controls.json from factory-default.json.
  exit /b 1
)
echo Reset drive-root config\mappings\controls.json from factory-default.json
call :RegenerateDriveRootMameDefault
if errorlevel 1 exit /b 1
echo [OK] Chuck drive-root residue reset complete. Wiz/CEMU/console paths were not touched.
goto :eof

:RegenerateDriveRootMameDefault
set "PYTHON_EXE=%SEAL_REPO_ROOT%\.venv\Scripts\python.exe"
if not exist "%PYTHON_EXE%" set "PYTHON_EXE=python"
"%PYTHON_EXE%" -c "import json, os, sys; from pathlib import Path; drive=Path(os.environ['SEAL_DRIVE_ROOT']); repo=Path(os.environ['SEAL_REPO_ROOT']); sys.path.insert(0, str(repo)); from backend.services.mame_config_generator import generate_mame_config, validate_mame_config; controls=drive/'config'/'mappings'/'controls.json'; data=json.loads(controls.read_text(encoding='utf-8')); xml=generate_mame_config(data); errors=validate_mame_config(xml); target=drive/'Emulators'/'MAME'/'cfg'/'default.cfg'; target.parent.mkdir(parents=True, exist_ok=True); (not errors) or (_ for _ in ()).throw(RuntimeError('; '.join(errors))); target.write_text(xml, encoding='utf-8'); print(str(target))"
if errorlevel 1 (
  echo [ERROR] Failed to regenerate Chuck-owned MAME default.cfg from factory controls.
  exit /b 1
)
echo Regenerated drive-root Emulators\MAME\cfg\default.cfg
goto :eof

:CleanDriveRootResidue
rem WHY(SEAL-RECONCILE-01, 2026-07-06): docs\CLONE_PROTOCOL.md marks these
rem drive-root paths for removal, but earlier versions of this script cleaned
rem only the repo-relative .aa and the Chuck paths. That left a STALE drive-root
rem device id (identity collision across clones), personal runtime state, the
rem Wizard's donor sync hash, and per-game MAME session bindings riding into
rem every image. This step removes exactly those. It touches NO Wiz/CEMU/console
rem path, and it preserves drive-root .aa\manifest.json (a shipped file).
if not defined SEAL_DRIVE_ROOT (
  echo [ERROR] Drive root not resolved for residue cleanup.
  exit /b 1
)
rem (1) Stale identity. A clone self-provisions a fresh unique id on first boot
rem     when these are absent; the LIVE identity lives under the repo .aa and is
rem     already cleared in STEP 1, so removing the stale drive-root copy is safe.
call :DeleteFile "%SEAL_DRIVE_ROOT%\.aa\device_id.txt"
call :DeleteFile "%SEAL_DRIVE_ROOT%\.aa\cabinet_manifest.json"
rem (2) Personal runtime state under drive-root .aa\state (gunner, voice,
rem     profile, scorekeeper, system-health). Code recreates dirs on demand.
if exist "%SEAL_DRIVE_ROOT%\.aa\state" (
  del /f /q "%SEAL_DRIVE_ROOT%\.aa\state\*" >nul 2>&1
  for /d %%d in ("%SEAL_DRIVE_ROOT%\.aa\state\*") do rd /s /q "%%~d"
  echo Cleared drive-root .aa\state residue.
) else (
  echo drive-root .aa\state not found, skipping.
)
rem (3) Wizard-from-Chuck sync hash is a donor fingerprint. The clone re-mints
rem     it on its first Sync from Chuck; absence reads honestly as not-yet-synced.
call :DeleteFile "%SEAL_DRIVE_ROOT%\state\console_wizard\controls_signature.json"
rem (4) Per-game MAME cfgs carry donor session bindings. Remove every *.cfg
rem     EXCEPT default.cfg, the boot mapping regenerated from factory controls
rem     in STEP 3.5.
call :CleanPerGameMameCfgs "%SEAL_DRIVE_ROOT%\Emulators\MAME\cfg"
call :CleanPerGameMameCfgs "%SEAL_DRIVE_ROOT%\Emulators\MAME Gamepad\cfg"
echo [OK] Drive-root residue reconcile complete. Wiz/CEMU/console paths untouched.
goto :eof

:CleanPerGameMameCfgs
if not exist "%~1" goto :eof
for %%f in ("%~1\*.cfg") do (
  if /I not "%%~nxf"=="default.cfg" (
    del /f /q "%%~ff"
    echo Deleted per-game cfg "%%~ff"
  )
)
goto :eof
