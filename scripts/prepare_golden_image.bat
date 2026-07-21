@echo off
setlocal

cd /d "%~dp0.."

echo ============================================================
echo  Arcade Assistant - Prepare Golden Image
echo ============================================================
echo.

echo [STEP 1] Removing existing frontend dist for a clean build...
if exist "frontend\dist" rd /s /q "frontend\dist"

echo [STEP 2] Building frontend...
call npm run build:frontend
if errorlevel 1 (
  echo [ERROR] Frontend build failed.
  exit /b 1
)

echo [STEP 3] Verifying hashed assets in frontend\dist\index.html...
if not exist "frontend\dist\index.html" (
  echo [ERROR] frontend\dist\index.html missing after build.
  exit /b 1
)

for /f "usebackq delims=" %%i in (`powershell -NoProfile -Command "[regex]::Match((Get-Content 'frontend/dist/index.html' -Raw), 'assets/index-([a-f0-9]{8})\.js', 'IgnoreCase').Groups[1].Value"`) do set "SPA_BUILD=%%i"

if "%SPA_BUILD%"=="" (
  echo [ERROR] Could not extract hashed JS bundle from frontend\dist\index.html.
  exit /b 1
)

echo [OK] Golden-image frontend build verified.
echo [INFO] SPA build hash: %SPA_BUILD%
echo.
echo [STEP 4] Building and proving offline Python runtime...
set "PYTHON_EXE=%CD%\.venv\Scripts\python.exe"
if not exist "%PYTHON_EXE%" set "PYTHON_EXE=py -3.11"
%PYTHON_EXE% scripts\factory_seal.py prepare-runtime --repo-root "%CD%"
if errorlevel 1 (
  echo [ERROR] Offline Python wheelhouse preparation failed.
  exit /b 1
)

echo [STEP 5] Verifying shipped Node and Electron runtime...
node -e "const major=Number(process.versions.node.split('.')[0]); if(major^<18) process.exit(1)"
if errorlevel 1 (
  echo [ERROR] Node 18 or newer is required on the factory OS.
  exit /b 1
)
if not exist "node_modules" (
  echo [ERROR] Repo-root node_modules is missing; gateway cannot boot offline.
  exit /b 1
)
if not exist "frontend\node_modules\electron\dist\electron.exe" (
  echo [ERROR] Shipped Electron runtime is missing.
  exit /b 1
)

echo [OK] Offline backend, gateway, Electron, and frontend assets are prepared.
echo.
echo Next steps:
echo   1. Run start-aa.bat for a serve-only smoke test.
echo   2. Clone through Drive Manager and mark the verified target.
echo   3. Run clean_for_clone.bat from this source against the target.
exit /b 0
