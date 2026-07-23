@echo off
setlocal EnableDelayedExpansion

rem ============================================================================
rem  Arcade Assistant - Production Launcher (Golden Drive)
rem  Serve-only boot: provision identity, verify dist, then start services
rem ============================================================================

cd /d "%~dp0"

set "DRIVE=%~d0"
set "LOGDIR=%DRIVE%\.aa\logs"
set "REPOROOT=%~dp0"
set "DIST_INDEX=%REPOROOT%frontend\dist\index.html"
for %%I in ("%~dp0..") do set "AA_DRIVE_ROOT=%%~fI"

set PYTHON_EXE=python
if exist "%~dp0.venv\Scripts\python.exe" (
    set "PYTHON_EXE=%~dp0.venv\Scripts\python.exe"
)
set PYTHONW_EXE=pythonw
if exist "%~dp0.venv\Scripts\pythonw.exe" (
    set "PYTHONW_EXE=%~dp0.venv\Scripts\pythonw.exe"
)
rem [TEMPORARILY DISABLED 2026-03-16] Marquee auto-launch causes black-screen
rem on secondary monitor during dev. RE-ENABLE before drive duplication for
rem live cabinet hardware. See README "Marquee System" section.
rem Original: if not defined AA_MARQUEE_ENABLED ( set "AA_MARQUEE_ENABLED=1" )
set "AA_MARQUEE_ENABLED=0"
set AA_UPDATES_ENABLED=0
set "AA_BACKEND_AGENT_AUTOSTART=0"
rem WHY(FIRST-BOOT-MINT): 0 lets a sealed clone mint its own offline identity
rem via ensure_local_identity instead of hard-failing. Bench/fleet flows that
rem demand a pre-provisioned cabinet set AA_REQUIRE_PROVISIONED_IDENTITY=1 in
rem their own environment; the strict code paths are unchanged.
set "AA_REQUIRE_PROVISIONED_IDENTITY=0"

echo ============================================================
echo  Arcade Assistant - Starting...
echo ============================================================
echo.
echo ------------------------------------------------------------
echo  ENVIRONMENT
echo ------------------------------------------------------------
for /f "delims=" %%i in ('where node 2^>nul') do @echo   Node Path: %%i
for /f "delims=" %%i in ('node --version 2^>nul') do @echo   Node Version: %%i
for /f "delims=" %%i in ('where !PYTHON_EXE! 2^>nul') do @echo   Python Path: %%i
for /f "delims=" %%i in ('"!PYTHON_EXE!" --version 2^>nul') do @echo   Python Version: %%i
echo ------------------------------------------------------------
echo.
echo  Drive: %DRIVE%
echo  Repo:  %REPOROOT%
echo  AA_DRIVE_ROOT: %AA_DRIVE_ROOT%
echo ============================================================
echo.

if not exist "%LOGDIR%" (
    echo [INFO] Creating log folder: %LOGDIR%
    mkdir "%LOGDIR%"
)

echo [INFO] Checking for existing processes on ports 8000 and 8787...
set "KILLED_PIDS="

for /f "tokens=5" %%a in ('netstat -ano 2^>nul ^| findstr ":8000.*LISTENING"') do (
    set "PID=%%a"
    echo "!KILLED_PIDS!" | findstr /C:":!PID!:" >nul 2>&1
    if errorlevel 1 (
        for /f "tokens=1" %%b in ('tasklist /fi "PID eq !PID!" /nh 2^>nul ^| findstr /i "python.exe node.exe cmd.exe"') do (
            echo [INFO] Killing existing process on port 8000 ^(PID: !PID!^)
            taskkill /F /T /PID !PID! >nul 2>&1
            set "KILLED_PIDS=!KILLED_PIDS!:!PID!:"
        )
    )
)

for /f "tokens=5" %%a in ('netstat -ano 2^>nul ^| findstr ":8787.*LISTENING"') do (
    set "PID=%%a"
    echo "!KILLED_PIDS!" | findstr /C:":!PID!:" >nul 2>&1
    if errorlevel 1 (
        for /f "tokens=1" %%b in ('tasklist /fi "PID eq !PID!" /nh 2^>nul ^| findstr /i "python.exe node.exe cmd.exe"') do (
            echo [INFO] Killing existing process on port 8787 ^(PID: !PID!^)
            taskkill /F /T /PID !PID! >nul 2>&1
            set "KILLED_PIDS=!KILLED_PIDS!:!PID!:"
        )
    )
)

timeout /t 1 >nul

echo [INFO] Ensuring cabinet identity - mints offline on first boot...
"!PYTHON_EXE!" "%REPOROOT%scripts\bootstrap_local_cabinet.py" --drive-root "%DRIVE%\\"
if errorlevel 1 (
    echo [ERROR] Cabinet identity bootstrap failed. Check that %DRIVE%\.aa is writable. Aborting launch.
    exit /b 1
)

if exist "%DRIVE%\.aa\device_id.txt" (
    set /p RESOLVED_DEVICE_ID=<"%DRIVE%\.aa\device_id.txt"
    set "AA_DEVICE_ID=!RESOLVED_DEVICE_ID!"
    echo [OK] Runtime device id: !AA_DEVICE_ID!
) else (
    echo [ERROR] Missing %DRIVE%\.aa\device_id.txt after bootstrap.
    exit /b 1
)


echo [INFO] Verifying shipped frontend dist...
if not exist "%DIST_INDEX%" (
    echo [ERROR] frontend\dist\index.html is missing.
    echo         This build is serve-only. Run scripts\prepare_golden_image.bat before cloning or booting.
    exit /b 1
)
echo [OK] Found frontend dist at %DIST_INDEX%
echo.

rem --- Controller Asset Provisioning ---
rem Sync controller images from public/ into dist/ so the serve-only
rem gateway can serve them at /assets/controllers/*
set "CTRL_SRC=%REPOROOT%frontend\public\assets\controllers"
set "CTRL_DST=%REPOROOT%frontend\dist\assets\controllers"
if exist "%CTRL_SRC%\*.png" (
    if not exist "%CTRL_DST%" mkdir "%CTRL_DST%"
    echo [INFO] Provisioning controller assets into dist...
    xcopy "%CTRL_SRC%\*.png" "%CTRL_DST%\" /Y /Q >nul 2>&1
    echo [OK] Controller images synced to dist.
) else (
    echo [WARN] No controller PNGs found in %CTRL_SRC% - Console Wizard will use text-only fallback.
)
echo.

echo [INFO] Starting FastAPI backend on 127.0.0.1:8000...
set "BACKEND_EXIT_MARKER=%LOGDIR%\backend.exit"
if exist "%BACKEND_EXIT_MARKER%" del /Q "%BACKEND_EXIT_MARKER%" >nul 2>&1
start "AA-Backend" /min %ComSpec% /c call "%REPOROOT%scripts\run-backend.bat"

echo [INFO] Waiting 8 seconds for backend initialization...
timeout /t 8 >nul

echo [INFO] Waiting for backend to be ready (port 8000)...
set BACKEND_READY=0
set BACKEND_FAILED=0
set BACKEND_EXIT_CODE=
for /L %%i in (1,1,90) do (
    if !BACKEND_READY! EQU 0 if !BACKEND_FAILED! EQU 0 (
        if exist "%BACKEND_EXIT_MARKER%" (
            set /p BACKEND_EXIT_CODE=<"%BACKEND_EXIT_MARKER%"
            set BACKEND_FAILED=1
        ) else (
            powershell -NoProfile -Command "$c = New-Object Net.Sockets.TcpClient; try { $a = $c.BeginConnect('127.0.0.1', 8000, $null, $null); if ($a.AsyncWaitHandle.WaitOne(500) -and $c.Connected) { $c.EndConnect($a); exit 0 }; exit 1 } catch { exit 1 } finally { $c.Dispose() }" >nul 2>&1
            if !ERRORLEVEL! EQU 0 (
                set BACKEND_READY=1
                echo.
                echo [OK] Internal backend is listening on port 8000
            ) else (
                <nul set /p "=."
                timeout /t 1 >nul
            )
        )
    )
)
if !BACKEND_READY! EQU 0 (
    echo.
    if !BACKEND_FAILED! EQU 1 (
        echo [ERROR] Internal backend exited before becoming ready ^(exit code !BACKEND_EXIT_CODE!^).
    ) else (
        echo [ERROR] Internal backend failed to start within the readiness window!
    )
    echo         Check log: %LOGDIR%\backend.log
    echo.
    echo --- Last 20 lines of backend.log ---
    powershell -Command "Get-Content '%LOGDIR%\backend.log' -Tail 20 -ErrorAction SilentlyContinue"
    echo.
    echo --- Probable cause ^(last error lines in backend.log^) ---
    powershell -Command "Get-Content '%LOGDIR%\backend.log' -Tail 200 -ErrorAction SilentlyContinue | Select-String -Pattern 'RuntimeError|Traceback|rejected|refused|FATAL|ERROR' | Select-Object -Last 4 | ForEach-Object { $_.Line }"
    exit /b 1
)
echo [INFO] Internal backend ready. Continuing to the user-facing gateway.

echo [INFO] Starting Gateway server on 127.0.0.1:8787...
rem WHY(STARTUP-READY-2): gateway stdout previously went nowhere, so a failed
rem cold start left only a stale gateway.log. Launch via start /min (same
rem mechanism as the backend above) with output redirected so every run leaves
rem current evidence. The AA-Gateway window title is what stop-aa.bat already
rem targets in its taskkill fallback.
set "GATEWAY_EXIT_MARKER=%LOGDIR%\gateway.exit"
if exist "%GATEWAY_EXIT_MARKER%" del /Q "%GATEWAY_EXIT_MARKER%" >nul 2>&1
start "AA-Gateway" /min %ComSpec% /c call "%REPOROOT%scripts\run-gateway.bat" ^> "%LOGDIR%\gateway.log" 2^>^&1

rem WHY(STARTUP-READY-2): a fixed 6-second wait launched Electron long before
rem the gateway bound port 8787 (203s measured on a cold start: LaunchBox
rem index + Dewey catalogs build before server.listen). Electron then burned
rem its 10 retries on ERR_CONNECTION_REFUSED and exited with the startup
rem failure dialog. Gate the shell on the exact URL it loads: /assistants
rem returning HTTP 200.
echo [INFO] Waiting for gateway to serve /assistants (up to ~5 minutes on a cold start)...
set GATEWAY_READY=0
set GATEWAY_FAILED=0
set GATEWAY_EXIT_CODE=
for /L %%i in (1,1,300) do (
    if !GATEWAY_READY! EQU 0 if !GATEWAY_FAILED! EQU 0 (
        if exist "%GATEWAY_EXIT_MARKER%" (
            set /p GATEWAY_EXIT_CODE=<"%GATEWAY_EXIT_MARKER%"
            set GATEWAY_FAILED=1
        ) else (
            powershell -NoProfile -Command "try { $r = Invoke-WebRequest -Uri 'http://127.0.0.1:8787/assistants' -UseBasicParsing -TimeoutSec 2; if ($r.StatusCode -eq 200) { exit 0 } } catch {}; exit 1" >nul 2>&1
            if !ERRORLEVEL! EQU 0 (
                set GATEWAY_READY=1
                echo.
                echo [OK] User-facing gateway is serving /assistants on port 8787
            ) else (
                <nul set /p "=."
                timeout /t 1 >nul
            )
        )
    )
)
if !GATEWAY_READY! EQU 0 (
    echo.
    if !GATEWAY_FAILED! EQU 1 (
        echo [ERROR] User-facing gateway exited before becoming ready ^(exit code !GATEWAY_EXIT_CODE!^).
    ) else (
        echo [ERROR] Gateway did not serve http://127.0.0.1:8787/assistants within the readiness window!
    )
    echo         The Electron shell was NOT launched.
    echo         Check log: %LOGDIR%\gateway.log
    echo.
    echo --- Last 20 lines of gateway.log ---
    powershell -Command "Get-Content '%LOGDIR%\gateway.log' -Tail 20 -ErrorAction SilentlyContinue"
    echo.
    echo --- Probable cause ^(last error lines in gateway.log^) ---
    powershell -Command "Get-Content '%LOGDIR%\gateway.log' -Tail 200 -ErrorAction SilentlyContinue | Select-String -Pattern 'RuntimeError|Traceback|rejected|refused|FATAL|ERROR' | Select-Object -Last 4 | ForEach-Object { $_.Line }"
    exit /b 1
)
echo [INFO] Gateway ready. Opening UI.

echo [FLEET] Starting Fleet Command Agent...
set "AA_DEVICE_ID_PATH=%DRIVE%\.aa\device_id.txt"
set "FLEET_LOG_FILE=%LOGDIR%\fleet_agent.log"
set "AA_DRIVE_ROOT=%DRIVE%\"
start "AA-Fleet-Agent" /min "%PYTHON_EXE%" "%REPOROOT%fleet\agent.py"

if /I "%AA_MARQUEE_ENABLED%"=="0" (
    echo [INFO] AA_MARQUEE_ENABLED=0 - skipping marquee display launch.
) else (
    echo [INFO] Checking marquee display process...
    powershell -Command "$running = Get-CimInstance Win32_Process -ErrorAction SilentlyContinue | Where-Object { $_.Name -match 'pythonw?\.exe' -and $_.CommandLine -match 'scripts\\marquee_display\.py' }; if ($running) { exit 0 } else { exit 1 }" >nul 2>&1
    if !ERRORLEVEL! EQU 0 (
        echo [INFO] Marquee display already running - skipping second launch.
    ) else (
        echo [INFO] Waiting 2 seconds before launching marquee display...
        timeout /t 2 >nul
        echo [INFO] Launching marquee display...
        start "Marquee Display" "%PYTHONW_EXE%" "%REPOROOT%scripts\marquee_display.py"
    )
)

echo [INFO] Launching Arcade Assistant Electron shell...
call "%REPOROOT%scripts\run-dewey-overlay.bat" --check
if errorlevel 1 (
    echo [WARN] Electron shell dependencies missing - opening browser UI instead.
    start "" "http://127.0.0.1:8787/assistants"
) else (
    start "AA-Electron-Shell" /min %ComSpec% /c call "%REPOROOT%scripts\run-dewey-overlay.bat"
)

echo.
echo ============================================================
echo  Arcade Assistant is running!
echo ============================================================
echo.
echo   Backend:  http://127.0.0.1:8000/
echo   Gateway:  http://127.0.0.1:8787/
echo   Overlay:  Dewey Electron overlay is launched separately
echo.
echo   Logs:
echo     - %LOGDIR%\backend.log
echo     - %LOGDIR%\gateway.log
echo     - %LOGDIR%\fleet_agent.log
echo.
echo   To stop: run stop-aa.bat
echo ============================================================
exit /b 0
