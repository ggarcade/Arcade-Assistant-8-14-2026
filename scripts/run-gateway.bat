@echo off
cd /d "%~dp0..\gateway"

for %%I in ("%~dp0..") do set "AA_REPO_ROOT=%%~fI"
for %%I in ("%AA_REPO_ROOT%\..") do set "AA_DEFAULT_DRIVE_ROOT=%%~fI"

if not defined AA_DRIVE_ROOT (
    set "AA_DRIVE_ROOT=%AA_DEFAULT_DRIVE_ROOT%"
)
if not defined AA_IDENTITY_ROOT (
    set "AA_IDENTITY_ROOT=%AA_REPO_ROOT%"
)
if not defined FASTAPI_URL (
    set "FASTAPI_URL=http://127.0.0.1:8000"
)

:: Gateway asset caching (audit fix #3, 2026-06-16)
:: Without NODE_ENV=production, server.js line 341 serves hashed assets with
:: no-store headers, forcing the browser to re-download ~1.3MB of panel JS
:: chunks on every boot. With production mode, hashed assets get immutable
:: cache-control headers and are served from disk cache after first load.
if not defined NODE_ENV (
    set "NODE_ENV=production"
)

"%AA_REPO_ROOT%\.venv\Scripts\python.exe" "%AA_REPO_ROOT%\scripts\run_gateway_with_vault.py"
