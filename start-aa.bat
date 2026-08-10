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
if defined AA_IDENTITY_ROOT (
    set "AA_SHELL_STATE_ROOT=%AA_IDENTITY_ROOT%"
) else (
    set "AA_SHELL_STATE_ROOT=%REPOROOT:~0,-1%"
)
set "DEWEY_OVERLAY_ENTRY=%REPOROOT%frontend\electron\main.cjs"
set "DEWEY_OVERLAY_LOG=%AA_SHELL_STATE_ROOT%\.aa\logs\dewey-overlay.log"
set "DEWEY_OVERLAY_RUN_POINTER=%AA_SHELL_STATE_ROOT%\.aa\logs\dewey-overlay-run-latest.txt"
set "AA_SHELL_READY_MARKER=%AA_SHELL_STATE_ROOT%\.aa\electron-shell-ready.json"
set "AA_SHELL_FAILED_MARKER=%AA_SHELL_STATE_ROOT%\.aa\electron-shell-failed.json"
set "AA_SHELL_LAUNCH_MARKER=%AA_SHELL_STATE_ROOT%\.aa\electron-shell-launch-start.marker"
set "DEWEY_OVERLAY_STATUS="
for %%I in ("%~dp0..") do set "AA_DRIVE_ROOT=%%~fI"

set PYTHON_EXE=python
if exist "%~dp0.venv\Scripts\python.exe" (
    set "PYTHON_EXE=%~dp0.venv\Scripts\python.exe"
)
set PYTHONW_EXE=pythonw
if exist "%~dp0.venv\Scripts\pythonw.exe" (
    set "PYTHONW_EXE=%~dp0.venv\Scripts\pythonw.exe"
)
set "AA_POWERSHELL_EXE=%SystemRoot%\System32\WindowsPowerShell\v1.0\powershell.exe"
if not exist "%AA_POWERSHELL_EXE%" (
    set "AA_POWERSHELL_EXE=powershell.exe"
)
rem [TEMPORARILY DISABLED 2026-03-16] Marquee auto-launch causes black-screen
rem on secondary monitor during dev. RE-ENABLE before drive duplication for
rem live cabinet hardware. See README "Marquee System" section.
rem Original: if not defined AA_MARQUEE_ENABLED ( set "AA_MARQUEE_ENABLED=1" )
set "AA_MARQUEE_ENABLED=0"
set AA_UPDATES_ENABLED=0
rem WHY(STAGE-ONLY 2026-08-10): staging is a separate, narrower capability than a
rem full update. AA_UPDATE_STAGING_ENABLED=1 lets the Fleet agent DOWNLOAD and
rem verify an update bundle into %DRIVE%\.aa\updates\staging WITHOUT ever applying
rem it. APPLY/ROLLBACK stay gated on AA_UPDATES_ENABLED (kept 0) and are deferred
rem no-ops in fleet\handlers.py, so no fleet command can trigger a live swap.
set "AA_UPDATE_STAGING_ENABLED=1"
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

echo [INFO] Checking existing backend and gateway processes...
set "AA_BACKEND_RUNNING="
set "AA_GATEWAY_RUNNING="
set "KILLED_PIDS="

"%AA_POWERSHELL_EXE%" -NoProfile -ExecutionPolicy Bypass -Command ^
    "$repo = [IO.Path]::GetFullPath('%REPOROOT%');" ^
    "$listener = Get-NetTCPConnection -State Listen -LocalPort 8000 -ErrorAction SilentlyContinue | Select-Object -First 1;" ^
    "if (-not $listener) { exit 1 }" ^
    "$owner = Get-CimInstance Win32_Process -Filter ('ProcessId=' + $listener.OwningProcess) -ErrorAction SilentlyContinue;" ^
    "$ancestors = @(); $cursor = $owner; for ($depth = 0; $depth -lt 8 -and $cursor; $depth++) { $ancestors += $cursor; if (-not $cursor.ParentProcessId) { break }; $cursor = Get-CimInstance Win32_Process -Filter ('ProcessId=' + $cursor.ParentProcessId) -ErrorAction SilentlyContinue };" ^
    "$quote = [char]34; $listenerSuffix = ' -m uvicorn backend.app:app --host 0.0.0.0 --port 8000';" ^
    "$backendPs1Path = [IO.Path]::GetFullPath((Join-Path $repo 'start_backend.ps1'));" ^
    "$backendBat = [IO.Path]::GetFullPath((Join-Path $repo 'scripts\run-backend.bat')); $expectedBackendBatch = [IO.Path]::GetFullPath($env:ComSpec) + ' /c call ' + $quote + $backendBat + $quote;" ^
    "$hasListener = $owner -and $owner.Name -ieq 'python.exe' -and $owner.CommandLine -ceq ($quote + $owner.ExecutablePath + $quote + $listenerSuffix);" ^
    "$hasBackendPs1 = $ancestors | Where-Object { if ($_.Name -ine 'powershell.exe') { return $false }; $fileIndex = $_.CommandLine.LastIndexOf(' -File ', [StringComparison]::OrdinalIgnoreCase); if ($fileIndex -lt 0) { return $false }; $scriptArg = $_.CommandLine.Substring($fileIndex + 7).Trim().Trim($quote); try { [IO.Path]::GetFullPath($scriptArg) -ieq $backendPs1Path } catch { $false } };" ^
    "$hasBackendBat = $ancestors | Where-Object { $_.Name -ieq 'cmd.exe' -and [Regex]::Replace($_.CommandLine, '\s+', ' ').Trim() -ieq $expectedBackendBatch };" ^
    "if ($hasListener -and $hasBackendPs1 -and $hasBackendBat) { exit 0 } else { exit 1 }" >nul 2>&1
if not errorlevel 1 (
    set "AA_BACKEND_RUNNING=1"
    echo [OK] Backend already reachable - preserving the running process.
) else (
    echo [INFO] Backend is not reachable. Cleaning up port 8000...
    for /f "tokens=5" %%a in ('netstat -ano 2^>nul ^| findstr ":8000.*LISTENING"') do (
        set "PID=%%a"
        echo "!KILLED_PIDS!" | findstr /C:":!PID!:" >nul 2>&1
        if errorlevel 1 (
            for /f "tokens=1" %%b in ('tasklist /fi "PID eq !PID!" /nh 2^>nul ^| findstr /i "python.exe node.exe cmd.exe"') do (
                echo [INFO] Killing stale process on port 8000 ^(PID: !PID!^)
                taskkill /F /T /PID !PID! >nul 2>&1
                set "KILLED_PIDS=!KILLED_PIDS!:!PID!:"
            )
        )
    )
)

"%AA_POWERSHELL_EXE%" -NoProfile -ExecutionPolicy Bypass -Command ^
    "$repo = [IO.Path]::GetFullPath('%REPOROOT%');" ^
    "$listener = Get-NetTCPConnection -State Listen -LocalPort 8787 -ErrorAction SilentlyContinue | Select-Object -First 1;" ^
    "if (-not $listener) { exit 1 }" ^
    "$owner = Get-CimInstance Win32_Process -Filter ('ProcessId=' + $listener.OwningProcess) -ErrorAction SilentlyContinue;" ^
    "$ancestors = @(); $cursor = $owner; for ($depth = 0; $depth -lt 8 -and $cursor; $depth++) { $ancestors += $cursor; if (-not $cursor.ParentProcessId) { break }; $cursor = Get-CimInstance Win32_Process -Filter ('ProcessId=' + $cursor.ParentProcessId) -ErrorAction SilentlyContinue };" ^
    "$quote = [char]34; $gatewayPy = [IO.Path]::GetFullPath((Join-Path $repo 'scripts\run_gateway_with_vault.py')); $gatewayBat = [IO.Path]::GetFullPath((Join-Path $repo 'scripts\run-gateway.bat'));" ^
    "$expectedGatewayBatch = [IO.Path]::GetFullPath($env:ComSpec) + ' /c call ' + $quote + $gatewayBat + $quote + ' > ' + $quote + '%LOGDIR%\gateway.log' + $quote + ' 2>&1';" ^
    "$hasListener = $owner -and $owner.Name -ieq 'node.exe' -and $owner.CommandLine -ceq 'node server.js';" ^
    "$hasGatewayPy = $ancestors | Where-Object { $_.Name -ieq 'python.exe' -and $_.CommandLine -ceq ($quote + $_.ExecutablePath + $quote + ' ' + $quote + $gatewayPy + $quote) };" ^
    "$hasGatewayBat = $ancestors | Where-Object { $_.Name -ieq 'cmd.exe' -and [Regex]::Replace($_.CommandLine, '\s+', ' ').Trim() -ieq $expectedGatewayBatch };" ^
    "if (-not ($hasListener -and $hasGatewayPy -and $hasGatewayBat)) { exit 1 }" ^
    "$index = Get-Content -LiteralPath (Join-Path $repo 'frontend\dist\index.html') -Raw -ErrorAction Stop; $match = [Regex]::Match($index, '/assets/index-([a-f0-9]+)\.js', [Text.RegularExpressions.RegexOptions]::IgnoreCase); if (-not $match.Success) { exit 1 }; $expectedBuild = $match.Groups[1].Value;" ^
    "try { $shell = Invoke-WebRequest -UseBasicParsing -Uri 'http://127.0.0.1:8787/assistants' -TimeoutSec 3; $build = [string]$shell.Headers['X-AA-SPA-Build']; if ($shell.StatusCode -eq 200 -and $build -ceq $expectedBuild) { exit 0 } } catch {};" ^
    "exit 1" >nul 2>&1
if not errorlevel 1 (
    set "AA_GATEWAY_RUNNING=1"
    echo [OK] Gateway already reachable - preserving the running process.
) else (
    echo [INFO] Gateway is not reachable. Cleaning up port 8787...
    for /f "tokens=5" %%a in ('netstat -ano 2^>nul ^| findstr ":8787.*LISTENING"') do (
        set "PID=%%a"
        echo "!KILLED_PIDS!" | findstr /C:":!PID!:" >nul 2>&1
        if errorlevel 1 (
            for /f "tokens=1" %%b in ('tasklist /fi "PID eq !PID!" /nh 2^>nul ^| findstr /i "python.exe node.exe cmd.exe"') do (
                echo [INFO] Killing stale process on port 8787 ^(PID: !PID!^)
                taskkill /F /T /PID !PID! >nul 2>&1
                set "KILLED_PIDS=!KILLED_PIDS!:!PID!:"
            )
        )
    )
)

"%AA_POWERSHELL_EXE%" -NoProfile -Command "Start-Sleep -Seconds 1"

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

echo [INFO] Checking Arcade Assistant Electron shell dependencies...
call "%REPOROOT%scripts\run-dewey-overlay.bat" --check
if errorlevel 1 (
    echo [ERROR] Electron shell dependency check failed. Aborting launch.
    exit /b 1
)
echo.

echo [INFO] Ensuring Launcher Agent on 127.0.0.1:9123...
set "AA_AGENT_RUNNING="
for /f "tokens=5" %%a in ('netstat -ano 2^>nul ^| findstr ":9123.*LISTENING"') do (
    for /f "tokens=1" %%b in ('tasklist /fi "PID eq %%a" /nh 2^>nul ^| findstr /i "python.exe pythonw.exe"') do (
        set "AA_AGENT_RUNNING=1"
    )
)
if defined AA_AGENT_RUNNING (
    echo [INFO] Launcher Agent already owns port 9123; verifying its protocol.
) else (
    start "AA-LauncherAgent" /min %ComSpec% /c call "%REPOROOT%scripts\start_launcher_agent.bat"
)
call :wait_for_launcher_agent 20
if errorlevel 1 exit /b 1
echo.

set "BACKEND_EXIT_MARKER=%LOGDIR%\backend.exit"
if exist "%BACKEND_EXIT_MARKER%" del /Q "%BACKEND_EXIT_MARKER%" >nul 2>&1
if defined AA_BACKEND_RUNNING (
    echo [INFO] Reusing FastAPI backend on 127.0.0.1:8000.
) else (
    echo [INFO] Starting FastAPI backend on 127.0.0.1:8000...
    start "AA-Backend" /min %ComSpec% /c call "%REPOROOT%scripts\run-backend.bat"
)

if not defined AA_BACKEND_RUNNING (
    echo [INFO] Waiting 8 seconds for backend initialization...
    "%AA_POWERSHELL_EXE%" -NoProfile -Command "Start-Sleep -Seconds 8"
)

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
                "%AA_POWERSHELL_EXE%" -NoProfile -Command "Start-Sleep -Seconds 1"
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

rem WHY(STARTUP-READY-2): gateway stdout previously went nowhere, so a failed
rem cold start left only a stale gateway.log. Launch via start /min (same
rem mechanism as the backend above) with output redirected so every run leaves
rem current evidence. The AA-Gateway window title is what stop-aa.bat already
rem targets in its taskkill fallback.
set "GATEWAY_EXIT_MARKER=%LOGDIR%\gateway.exit"
if exist "%GATEWAY_EXIT_MARKER%" del /Q "%GATEWAY_EXIT_MARKER%" >nul 2>&1
if defined AA_GATEWAY_RUNNING (
    echo [INFO] Reusing Gateway server on 127.0.0.1:8787.
) else (
    echo [INFO] Starting Gateway server on 127.0.0.1:8787...
    start "AA-Gateway" /min %ComSpec% /c call "%REPOROOT%scripts\run-gateway.bat" ^> "%LOGDIR%\gateway.log" 2^>^&1
)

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
                "%AA_POWERSHELL_EXE%" -NoProfile -Command "Start-Sleep -Seconds 1"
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
echo [INFO] Gateway ready. Starting the user-facing shell.

call :ensure_dewey_overlay
if errorlevel 1 exit /b 1

echo [INFO] Arcade Assistant window hosted by Electron sidecar (no browser tab).

call :wait_for_backend_ready 900
if errorlevel 1 exit /b 1

call :warm_dewey_resolver 120
if errorlevel 1 (
    echo [WARN] Dewey artwork resolver did not complete its optional startup proof.
    echo        The persona home remains available; artwork may still be warming up.
)

echo [FLEET] Ensuring Fleet Command Agent...
set "AA_DEVICE_ID_PATH=%DRIVE%\.aa\device_id.txt"
set "FLEET_LOG_FILE=%LOGDIR%\fleet_agent.log"
"%AA_POWERSHELL_EXE%" -NoProfile -ExecutionPolicy Bypass -Command ^
    "$root = [Regex]::Escape('%REPOROOT%fleet\agent.py'); $running = Get-CimInstance Win32_Process -ErrorAction SilentlyContinue | Where-Object { $_.Name -match 'pythonw?\.exe' -and $_.CommandLine -match $root }; if ($running) { exit 0 } else { exit 1 }" >nul 2>&1
if not errorlevel 1 (
    echo [INFO] Fleet Command Agent already running - skipping duplicate launch.
) else (
    start "AA-Fleet-Agent" /min "%PYTHON_EXE%" "%REPOROOT%fleet\agent.py"
)

if /I "%AA_MARQUEE_ENABLED%"=="0" (
    echo [INFO] AA_MARQUEE_ENABLED=0 - skipping marquee display launch.
) else (
    echo [INFO] Checking marquee display process...
    powershell -Command "$running = Get-CimInstance Win32_Process -ErrorAction SilentlyContinue | Where-Object { $_.Name -match 'pythonw?\.exe' -and $_.CommandLine -match 'scripts\\marquee_display\.py' }; if ($running) { exit 0 } else { exit 1 }" >nul 2>&1
    if !ERRORLEVEL! EQU 0 (
        echo [INFO] Marquee display already running - skipping second launch.
    ) else (
        echo [INFO] Waiting 2 seconds before launching marquee display...
        "%AA_POWERSHELL_EXE%" -NoProfile -Command "Start-Sleep -Seconds 2"
        echo [INFO] Launching marquee display...
        start "Marquee Display" "%PYTHONW_EXE%" "%REPOROOT%scripts\marquee_display.py"
    )
)

echo.
echo ============================================================
echo  Arcade Assistant is running!
echo ============================================================
echo.
echo   Backend:  http://127.0.0.1:8000/
echo   Gateway:  http://127.0.0.1:8787/
echo   Overlay:  Dewey Electron overlay !DEWEY_OVERLAY_STATUS!
echo.
echo   Logs:
echo     - %LOGDIR%\backend.log
echo     - %LOGDIR%\gateway.log
echo     - %LOGDIR%\fleet_agent.log
echo     - %DEWEY_OVERLAY_LOG%
echo.
echo   To stop: run stop-aa.bat
echo ============================================================
exit /b 0

:ensure_dewey_overlay
echo [INFO] Ensuring Arcade Assistant Electron shell...
> "%AA_SHELL_LAUNCH_MARKER%" echo %DATE% %TIME%
start "AA-DeweyOverlay" /min %ComSpec% /c call "%REPOROOT%scripts\run-dewey-overlay.bat"
call :wait_for_arcade_shell_ready 60
if errorlevel 2 (
    echo [ERROR] Arcade Assistant Electron shell reported a startup failure.
    call :print_dewey_overlay_log_tail
    exit /b 1
)
if errorlevel 1 (
    echo [ERROR] Arcade Assistant Electron shell did not report readiness within 60 seconds.
    call :print_dewey_overlay_log_tail
    exit /b 1
)

set "DEWEY_OVERLAY_STATUS=loaded and ready"
echo [OK] Arcade Assistant Electron shell loaded the persona chooser.
exit /b 0

:wait_for_arcade_shell_ready
set "DEWEY_TIMEOUT=%~1"
if not defined DEWEY_TIMEOUT set "DEWEY_TIMEOUT=60"

echo [INFO] Waiting for Arcade Assistant shell readiness marker...
"%AA_POWERSHELL_EXE%" -NoProfile -ExecutionPolicy Bypass -Command ^
    "$ErrorActionPreference = 'Stop';" ^
    "$entry = '%DEWEY_OVERLAY_ENTRY%';" ^
    "$entryForward = $entry -replace '\\','/';" ^
    "$ready = '%AA_SHELL_READY_MARKER%';" ^
    "$failed = '%AA_SHELL_FAILED_MARKER%';" ^
    "$launchMarker = '%AA_SHELL_LAUNCH_MARKER%';" ^
    "if (-not (Test-Path -LiteralPath $launchMarker)) { exit 1 }" ^
    "$started = (Get-Item -LiteralPath $launchMarker).LastWriteTimeUtc;" ^
    "$deadline = (Get-Date).AddSeconds(!DEWEY_TIMEOUT!);" ^
    "while ((Get-Date) -lt $deadline) {" ^
    "  if ((Test-Path -LiteralPath $failed) -and ((Get-Item -LiteralPath $failed).LastWriteTimeUtc -ge $started)) { exit 2 }" ^
    "  if (Test-Path -LiteralPath $ready) {" ^
    "    $readyItem = Get-Item -LiteralPath $ready;" ^
    "    if ($readyItem.LastWriteTimeUtc -ge $started) {" ^
    "      try { $marker = Get-Content -LiteralPath $ready -Raw | ConvertFrom-Json } catch { $marker = $null }" ^
    "      $markerPid = 0;" ^
    "      if ($marker -and [int]::TryParse([string]$marker.pid, [ref]$markerPid)) {" ^
    "        $proc = Get-CimInstance Win32_Process -ErrorAction SilentlyContinue | Where-Object { $_.ProcessId -eq $markerPid -and $_.CommandLine -and ($_.CommandLine.IndexOf($entry, [StringComparison]::OrdinalIgnoreCase) -ge 0 -or $_.CommandLine.IndexOf($entryForward, [StringComparison]::OrdinalIgnoreCase) -ge 0) } | Select-Object -First 1;" ^
    "        if ($proc) { exit 0 }" ^
    "      }" ^
    "    }" ^
    "  }" ^
    "  Start-Sleep -Seconds 1" ^
    "}" ^
    "exit 1"
exit /b %ERRORLEVEL%

:print_dewey_overlay_log_tail
echo.
echo [INFO] Arcade Assistant Electron shell log tail:
"%AA_POWERSHELL_EXE%" -NoProfile -ExecutionPolicy Bypass -Command ^
    "$pointer = '%DEWEY_OVERLAY_RUN_POINTER%';" ^
    "$fallback = '%DEWEY_OVERLAY_LOG%';" ^
    "$log = $null;" ^
    "if (Test-Path -LiteralPath $pointer) { $log = (Get-Content -LiteralPath $pointer -Raw -ErrorAction SilentlyContinue).Trim() }" ^
    "if (-not $log -or -not (Test-Path -LiteralPath $log)) { $log = $fallback }" ^
    "if (Test-Path -LiteralPath $log) { Get-Content -LiteralPath $log -Tail 40 } else { Write-Host ('No Electron shell log found: ' + $fallback) }"
echo.
exit /b 0

:wait_for_backend_ready
set "BACKEND_READY_TIMEOUT=%~1"
if not defined BACKEND_READY_TIMEOUT set "BACKEND_READY_TIMEOUT=900"

echo [INFO] Waiting for FastAPI backend library readiness...
"%AA_POWERSHELL_EXE%" -NoProfile -ExecutionPolicy Bypass -Command ^
    "$deadline = (Get-Date).AddSeconds(!BACKEND_READY_TIMEOUT!);" ^
    "while ((Get-Date) -lt $deadline) {" ^
    "  try {" ^
    "    $health = Invoke-RestMethod -Uri 'http://127.0.0.1:8000/health' -TimeoutSec 15;" ^
    "    if ($health.ready -eq $true) { exit 0 }" ^
    "  } catch {}" ^
    "  Start-Sleep -Seconds 2" ^
    "}" ^
    "exit 1"
if errorlevel 1 (
    echo [ERROR] FastAPI backend library did not become ready within !BACKEND_READY_TIMEOUT! seconds.
    exit /b 1
)
echo [OK] FastAPI backend library is ready.
exit /b 0

:warm_dewey_resolver
set "DEWEY_RESOLVER_TIMEOUT=%~1"
if not defined DEWEY_RESOLVER_TIMEOUT set "DEWEY_RESOLVER_TIMEOUT=120"

echo [INFO] Warming Dewey LaunchBox artwork resolver...
"%AA_POWERSHELL_EXE%" -NoProfile -ExecutionPolicy Bypass -Command ^
    "$headers = @{ 'x-device-id' = '!AA_DEVICE_ID!'; 'x-scope' = 'state'; 'x-panel' = 'dewey'; 'Content-Type' = 'application/json' };" ^
    "$body = @{ message = 'Show me a Pac-Man arcade cabinet.' } | ConvertTo-Json -Compress;" ^
    "try {" ^
    "  $result = Invoke-RestMethod -Uri 'http://127.0.0.1:8787/api/dewey/resolve' -Method Post -Headers $headers -Body $body -TimeoutSec !DEWEY_RESOLVER_TIMEOUT!;" ^
    "  if ($result.found -eq $true -and @($result.images).Count -gt 0) { exit 0 }" ^
    "} catch {}" ^
    "exit 1"
if errorlevel 1 (
    echo [ERROR] Dewey artwork resolver startup proof failed.
    exit /b 1
)
echo [OK] Dewey artwork resolver is ready.
exit /b 0

:wait_for_launcher_agent
set "AGENT_TIMEOUT=%~1"
if not defined AGENT_TIMEOUT set "AGENT_TIMEOUT=20"

echo [INFO] Waiting for Launcher Agent protocol...
"%AA_POWERSHELL_EXE%" -NoProfile -ExecutionPolicy Bypass -Command ^
    "$deadline = (Get-Date).AddSeconds(!AGENT_TIMEOUT!);" ^
    "while ((Get-Date) -lt $deadline) {" ^
    "  & '!PYTHON_EXE!' '!REPOROOT!scripts\check_launcher_agent.py' '--timeout' '2' | Out-Null;" ^
    "  if ($LASTEXITCODE -eq 0) { exit 0 }" ^
    "  Start-Sleep -Seconds 1" ^
    "}" ^
    "exit 1"
if errorlevel 1 (
    echo [ERROR] Launcher Agent did not expose the expected TCP protocol within !AGENT_TIMEOUT! seconds.
    exit /b 1
)
"!PYTHON_EXE!" "%REPOROOT%scripts\check_launcher_agent.py" --timeout 2
exit /b %ERRORLEVEL%
