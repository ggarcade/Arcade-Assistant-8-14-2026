@echo off
setlocal EnableDelayedExpansion

rem ============================================================================
rem  Arcade Assistant - Production Launcher (Golden Drive)
rem  Serve boot: provision identity, verify dist, then start services + Dewey
rem ============================================================================

cd /d "%~dp0"

set "DRIVE=%~d0"
set "REPOROOT=%~dp0"
set "AA_IDENTITY_ROOT=%REPOROOT:~0,-1%"
set "LOGDIR=%AA_IDENTITY_ROOT%\.aa\logs"
set "DIST_INDEX=%REPOROOT%frontend\dist\index.html"
set "DEWEY_OVERLAY_ENTRY=%REPOROOT%frontend\electron\main.cjs"
set "DEWEY_OVERLAY_LOG=%LOGDIR%\dewey-overlay.log"
set "DEWEY_OVERLAY_RUN_POINTER=%LOGDIR%\dewey-overlay-run-latest.txt"
set "AA_SHELL_READY_MARKER=%AA_IDENTITY_ROOT%\.aa\electron-shell-ready.json"
set "AA_SHELL_FAILED_MARKER=%AA_IDENTITY_ROOT%\.aa\electron-shell-failed.json"
set "AA_SHELL_LAUNCH_MARKER=%AA_IDENTITY_ROOT%\.aa\electron-shell-launch-start.marker"
set "DEWEY_OVERLAY_STATUS="
for %%I in ("%~dp0..") do set "AA_DRIVE_ROOT=%%~fI"
rem FIX: When repo lives directly under a drive root (e.g. D:\Arcade Assistant Local),
rem AA_DRIVE_ROOT resolves to "D:\". The trailing backslash escapes the closing quote
rem in batch arguments, corrupting the value to D:" when passed to Python.
rem Append a trailing dot so "D:\." is passed instead, then Python's Path normalizes it.
if "!AA_DRIVE_ROOT:~-1!"=="\" set "AA_DRIVE_ROOT=!AA_DRIVE_ROOT!."

set PYTHON_EXE=python
if exist "%~dp0.venv\Scripts\python.exe" (
    set "PYTHON_EXE=%~dp0.venv\Scripts\python.exe"
)
set PYTHONW_EXE=pythonw
if exist "%~dp0.venv\Scripts\pythonw.exe" (
    set "PYTHONW_EXE=%~dp0.venv\Scripts\pythonw.exe"
)
set AA_POWERSHELL_EXE=%SystemRoot%\System32\WindowsPowerShell\v1.0\powershell.exe
if not exist "%AA_POWERSHELL_EXE%" (
    set "AA_POWERSHELL_EXE=powershell"
)
rem [V1 DEFERRED 2026-04-25] Arcade Assistant internal marquee auto-launch
rem remains disabled for golden-drive duplication. V1 external marquee support
rem is Pixelcade through LaunchBox/BigBox; LoRa-to-Pixelcade direct integration
rem is deferred and is not a duplication blocker. See README "Marquee System".
rem Previous default behavior enabled the internal marquee when the env var was unset.
set "AA_MARQUEE_ENABLED=0"
set AA_UPDATES_ENABLED=0
set "AA_BACKEND_AGENT_AUTOSTART=0"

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
echo  AA_IDENTITY_ROOT: %AA_IDENTITY_ROOT%
echo ============================================================
echo.

if not exist "%LOGDIR%" (
    echo [INFO] Creating log folder: %LOGDIR%
    mkdir "%LOGDIR%"
)

rem --- Reuse-or-restart: check if backend and gateway are already healthy ---
set "AA_BACKEND_RUNNING="
set "AA_GATEWAY_RUNNING="
set "KILLED_PIDS="

echo [INFO] Checking if backend (port 8000) is already running and healthy...
"%AA_POWERSHELL_EXE%" -NoProfile -ExecutionPolicy Bypass -Command ^
    "try { $r = Invoke-RestMethod -Uri 'http://127.0.0.1:8000/health' -TimeoutSec 3; if ($r.ready -eq $true) { exit 0 } else { exit 1 } } catch { exit 1 }"
if not errorlevel 1 (
    set "AA_BACKEND_RUNNING=1"
    echo [OK] Backend already running and healthy - reusing existing process.
) else (
    echo [INFO] Backend not healthy. Cleaning up port 8000...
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

echo [INFO] Checking if gateway (port 8787) is already running and healthy...
"%AA_POWERSHELL_EXE%" -NoProfile -ExecutionPolicy Bypass -Command ^
    "try { $r = Invoke-RestMethod -Uri 'http://127.0.0.1:8787/healthz' -TimeoutSec 3; exit 0 } catch { exit 1 }"
if not errorlevel 1 (
    set "AA_GATEWAY_RUNNING=1"
    echo [OK] Gateway already running and healthy - reusing existing process.
) else (
    echo [INFO] Gateway not healthy. Cleaning up port 8787...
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

echo [INFO] Bootstrapping cabinet identity and local config...
"!PYTHON_EXE!" "%REPOROOT%scripts\bootstrap_local_cabinet.py" --drive-root "%AA_DRIVE_ROOT%"
if errorlevel 1 (
    echo [ERROR] Cabinet bootstrap failed. Aborting launch.
    exit /b 1
)

if exist "%AA_IDENTITY_ROOT%\.aa\device_id.txt" (
    set /p RESOLVED_DEVICE_ID=<"%AA_IDENTITY_ROOT%\.aa\device_id.txt"
    set "AA_DEVICE_ID=!RESOLVED_DEVICE_ID!"
    echo [OK] Runtime device id: !AA_DEVICE_ID!
) else (
    echo [ERROR] Missing %AA_IDENTITY_ROOT%\.aa\device_id.txt after bootstrap.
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

echo [INFO] Checking Dewey Electron overlay launcher...
call "%REPOROOT%scripts\run-dewey-overlay.bat" --check
if errorlevel 1 (
    echo [ERROR] Dewey Electron overlay launcher check failed. Aborting launch.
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
    echo [INFO] Launcher Agent already running on port 9123.
) else (
    start "AA-LauncherAgent" /min %ComSpec% /c call "%REPOROOT%scripts\start_launcher_agent.bat"
)
call :wait_for_launcher_agent 20
if errorlevel 1 exit /b 1

rem --- Local AI (Ollama) Startup ---
rem Starts the local Ollama server for offline AI fallback.
rem Uses portable binary and models from the game drive.
set "LOCAL_AI_DIR=%AA_DRIVE_ROOT%\local-ai"
if exist "%LOCAL_AI_DIR%\ollama\ollama.exe" (
    echo [INFO] Starting Local AI ^(Ollama^)...
    set "OLLAMA_MODELS=%LOCAL_AI_DIR%\ollama\models"
    set "OLLAMA_HOST=127.0.0.1:11434"
    set "OLLAMA_NOPRUNE=1"

    rem Check if already running
    "%AA_POWERSHELL_EXE%" -NoProfile -ExecutionPolicy Bypass -Command ^
        "try { $r = Invoke-RestMethod -Uri 'http://127.0.0.1:11434/api/tags' -TimeoutSec 3; exit 0 } catch { exit 1 }"
    if not errorlevel 1 (
        echo [OK] Local AI already running.
    ) else (
        start "AA-LocalAI" /min "%LOCAL_AI_DIR%\ollama\ollama.exe" serve
        echo [INFO] Waiting for Local AI to be ready...
        set "OLLAMA_RETRIES=0"
        :wait_ollama
        set /a OLLAMA_RETRIES+=1
        if !OLLAMA_RETRIES! GTR 30 (
            echo [WARN] Local AI did not start in 30 seconds. Continuing without it.
            goto :ollama_done
        )
        "%AA_POWERSHELL_EXE%" -NoProfile -ExecutionPolicy Bypass -Command ^
            "try { $r = Invoke-RestMethod -Uri 'http://127.0.0.1:11434/api/tags' -TimeoutSec 2; exit 0 } catch { exit 1 }"
        if errorlevel 1 (
            timeout /t 1 >nul
            goto wait_ollama
        )
        echo [OK] Local AI ready ^(!OLLAMA_RETRIES! seconds^).
    )
) else (
    echo [INFO] No local AI found at %LOCAL_AI_DIR% - skipping.
)
:ollama_done
echo.

if defined AA_BACKEND_RUNNING (
    echo [INFO] Skipping backend start - already running.
) else (
    echo [INFO] Starting FastAPI backend on 127.0.0.1:8000...
    start "AA-Backend" /min %ComSpec% /c call "%REPOROOT%scripts\run-backend.bat"
)

if defined AA_GATEWAY_RUNNING (
    echo [INFO] Skipping gateway start - already running.
) else (
    echo [INFO] Starting Gateway server on 127.0.0.1:8787...
    powershell -WindowStyle Hidden -Command "Start-Process -FilePath '%ComSpec%' -ArgumentList '/c call ""%REPOROOT%scripts\run-gateway.bat""' -WindowStyle Hidden"
)

rem Backend and gateway now start in parallel. The gateway can serve the UI
rem shell while FastAPI finishes warming up behind its proxy routes.
if not defined AA_GATEWAY_RUNNING (
    call :wait_for_http "http://127.0.0.1:8787/healthz" "Gateway listener" 20
    if errorlevel 1 (
        echo [WARN] Gateway listener did not answer in time. Checking UI shell before aborting...
        call :wait_for_http "http://127.0.0.1:8787/assistants" "Arcade Assistant UI shell" 15
        if errorlevel 1 exit /b 1
    )
)

call :ensure_dewey_overlay
if errorlevel 1 exit /b 1

echo [INFO] Arcade Assistant window hosted by Electron sidecar (no browser tab).

if not defined AA_BACKEND_RUNNING (
    call :wait_for_backend_ready 900
    if errorlevel 1 (
        echo [WARN] FastAPI backend is still warming up. LoRa features may be delayed.
    )

    call :wait_for_http "http://127.0.0.1:8787/api/launchbox/platforms?exclude_lora_specialized=1" "LaunchBox gateway route" 20
    if errorlevel 1 (
        echo [WARN] LaunchBox gateway route is still warming up. Continuing UI startup.
    )
) else (
    echo [OK] Backend and gateway already warm - skipping health waits.
)

call :warm_dewey_resolver 120
if errorlevel 1 (
    echo [WARN] Dewey artwork resolver did not complete its startup proof.
    echo        Text chat remains available, but artwork requests may still be warming up.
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
        timeout /t 2 >nul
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
echo     - %DEWEY_OVERLAY_LOG%
echo.
echo   To stop: run stop-aa.bat
echo ============================================================
exit /b 0

:ensure_dewey_overlay
echo [INFO] Ensuring Arcade Assistant Electron shell...
call :is_arcade_shell_ready
if not errorlevel 1 (
    set "DEWEY_OVERLAY_STATUS=reused existing process"
    echo [OK] Arcade Assistant Electron shell already loaded and ready.
    exit /b 0
)

echo [INFO] Starting Arcade Assistant Electron shell...
rem WHY(STARTUP-READY-1): a marker file gives PowerShell a reliable start
rem timestamp without fragile cmd.exe quoting around date-format commands.
> "%AA_SHELL_LAUNCH_MARKER%" echo %DATE% %TIME%
start "AA-DeweyOverlay" /min %ComSpec% /c call "%REPOROOT%scripts\run-dewey-overlay.bat"
call :wait_for_arcade_shell_ready 45
if errorlevel 2 (
    echo [ERROR] Arcade Assistant Electron shell reported a startup failure.
    call :print_dewey_overlay_log_tail
    exit /b 1
)
if errorlevel 1 (
    echo [ERROR] Arcade Assistant Electron shell did not report readiness within 45 seconds.
    echo         See %DEWEY_OVERLAY_LOG%
    call :print_dewey_overlay_log_tail
    exit /b 1
)

set "DEWEY_OVERLAY_STATUS=started (log: %DEWEY_OVERLAY_LOG%)"
echo [OK] Arcade Assistant Electron shell loaded and reported readiness.
exit /b 0

:is_arcade_shell_ready
"%AA_POWERSHELL_EXE%" -NoProfile -ExecutionPolicy Bypass -Command ^
    "$entry = '%DEWEY_OVERLAY_ENTRY%';" ^
    "$entryForward = $entry -replace '\\','/';" ^
    "$ready = '%AA_SHELL_READY_MARKER%';" ^
    "$failed = '%AA_SHELL_FAILED_MARKER%';" ^
    "if (-not (Test-Path -LiteralPath $ready)) { exit 1 }" ^
    "if ((Test-Path -LiteralPath $failed) -and ((Get-Item -LiteralPath $failed).LastWriteTimeUtc -gt (Get-Item -LiteralPath $ready).LastWriteTimeUtc)) { exit 1 }" ^
    "try { $marker = Get-Content -LiteralPath $ready -Raw | ConvertFrom-Json } catch { exit 1 }" ^
    "$markerPid = 0; if (-not [int]::TryParse([string]$marker.pid, [ref]$markerPid)) { exit 1 }" ^
    "$proc = Get-CimInstance Win32_Process -ErrorAction SilentlyContinue | Where-Object { $_.ProcessId -eq $markerPid -and $_.CommandLine -and ($_.CommandLine.IndexOf($entry, [StringComparison]::OrdinalIgnoreCase) -ge 0 -or $_.CommandLine.IndexOf($entryForward, [StringComparison]::OrdinalIgnoreCase) -ge 0) } | Select-Object -First 1;" ^
    "if ($proc) { exit 0 } else { exit 1 }"
exit /b %ERRORLEVEL%

:wait_for_arcade_shell_ready
set "DEWEY_TIMEOUT=%~1"
if not defined DEWEY_TIMEOUT set "DEWEY_TIMEOUT=15"

echo [INFO] Waiting for Arcade Assistant shell readiness marker...
"%AA_POWERSHELL_EXE%" -NoProfile -ExecutionPolicy Bypass -Command ^
    "$ErrorActionPreference = 'Stop';" ^
    "$entry = '%DEWEY_OVERLAY_ENTRY%';" ^
    "$entryForward = $entry -replace '\\','/';" ^
    "$ready = '%AA_SHELL_READY_MARKER%';" ^
    "$failed = '%AA_SHELL_FAILED_MARKER%';" ^
    "$launchMarker = '%AA_SHELL_LAUNCH_MARKER%';" ^
    "if (-not (Test-Path -LiteralPath $launchMarker)) { Write-Host ('[ERROR] Missing shell launch marker: ' + $launchMarker); exit 1 }" ^
    "$started = (Get-Item -LiteralPath $launchMarker).LastWriteTimeUtc;" ^
    "$deadline = (Get-Date).AddSeconds(!DEWEY_TIMEOUT!);" ^
    "$current = $PID;" ^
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
    "if (Test-Path -LiteralPath $log) {" ^
    "  Write-Host ('----- ' + $log + ' -----');" ^
    "  Get-Content -LiteralPath $log -Tail 40;" ^
    "} else {" ^
    "  Write-Host ('No Electron shell log found. Checked pointer: ' + $pointer + ' and fallback: ' + $fallback);" ^
    "}"
echo.
exit /b 0

:wait_for_http
set "WAIT_URL=%~1"
set "WAIT_LABEL=%~2"
set "WAIT_TIMEOUT=%~3"
set "WAIT_REQUEST_TIMEOUT=%~4"
if not defined WAIT_REQUEST_TIMEOUT set "WAIT_REQUEST_TIMEOUT=2"

echo [INFO] Waiting for !WAIT_LABEL!...
"%AA_POWERSHELL_EXE%" -NoProfile -ExecutionPolicy Bypass -Command ^
    "$deadline = (Get-Date).AddSeconds(!WAIT_TIMEOUT!);" ^
    "while ((Get-Date) -lt $deadline) {" ^
    "  try {" ^
    "    $resp = Invoke-WebRequest -UseBasicParsing '!WAIT_URL!' -TimeoutSec !WAIT_REQUEST_TIMEOUT!;" ^
    "    if ($resp.StatusCode -ge 200 -and $resp.StatusCode -lt 300) { exit 0 }" ^
    "  } catch {}" ^
    "  Start-Sleep -Seconds 1" ^
    "}" ^
    "exit 1"

if errorlevel 1 (
    echo [ERROR] !WAIT_LABEL! did not become ready within !WAIT_TIMEOUT! seconds.
    exit /b 1
)

echo [OK] !WAIT_LABEL! is ready.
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
exit /b 0
