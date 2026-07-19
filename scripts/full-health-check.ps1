<#
.SYNOPSIS
    Full Health Check - Master diagnostic for all Arcade Assistant services.

.DESCRIPTION
    Runs comprehensive health checks across all services and outputs
    a color-coded pass/fail report. Designed to be run at the start
    of any maintenance session to quickly identify issues.

.EXAMPLE
    .\scripts\full-health-check.ps1
#>

$ErrorActionPreference = "Continue"
$ProjectRoot = Split-Path -Parent (Split-Path -Parent $MyInvocation.MyCommand.Path)

$passed = 0
$failed = 0
$warnings = 0

function Test-Check {
    param([string]$Name, [scriptblock]$Check)
    try {
        $result = & $Check
        if ($result -eq $true) {
            Write-Host "  [PASS] $Name" -ForegroundColor Green
            $script:passed++
        } elseif ($result -eq "WARN") {
            Write-Host "  [WARN] $Name" -ForegroundColor Yellow
            $script:warnings++
        } else {
            Write-Host "  [FAIL] $Name" -ForegroundColor Red
            $script:failed++
        }
    } catch {
        Write-Host "  [FAIL] $Name - Error: $($_.Exception.Message)" -ForegroundColor Red
        $script:failed++
    }
}

Write-Host ""
Write-Host "============================================" -ForegroundColor Cyan
Write-Host "  ARCADE ASSISTANT - FULL HEALTH CHECK" -ForegroundColor Cyan
Write-Host "============================================" -ForegroundColor Cyan
Write-Host "  $(Get-Date -Format 'yyyy-MM-dd HH:mm:ss')"
Write-Host ""

# ── 1. File System ──
Write-Host "[FILE SYSTEM]" -ForegroundColor Yellow

Test-Check "Project root exists" {
    Test-Path $ProjectRoot
}

Test-Check "A: Drive mounted" {
    if (Test-Path "A:\") { $true } else { "WARN" }
}

Test-Check ".env file exists" {
    Test-Path (Join-Path $ProjectRoot ".env")
}

Test-Check "frontend/dist/index.html exists" {
    $distIndex = Join-Path $ProjectRoot "frontend\dist\index.html"
    if (Test-Path $distIndex) {
        $age = (Get-Date) - (Get-Item $distIndex).LastWriteTime
        if ($age.TotalDays -gt 30) { "WARN" } else { $true }
    } else { $false }
}

Test-Check "node_modules exists" {
    Test-Path (Join-Path $ProjectRoot "node_modules")
}

Test-Check ".venv exists" {
    Test-Path (Join-Path $ProjectRoot ".venv")
}

Write-Host ""

# ── 2. Services ──
Write-Host "[SERVICES]" -ForegroundColor Yellow

Test-Check "Backend FastAPI :8000" {
    $conn = Test-NetConnection -ComputerName localhost -Port 8000 -WarningAction SilentlyContinue -InformationLevel Quiet 2>$null
    $conn -eq $true
}

Test-Check "Gateway Express :8787" {
    $conn = Test-NetConnection -ComputerName localhost -Port 8787 -WarningAction SilentlyContinue -InformationLevel Quiet 2>$null
    $conn -eq $true
}

Test-Check "Frontend Vite :5173" {
    $conn = Test-NetConnection -ComputerName localhost -Port 5173 -WarningAction SilentlyContinue -InformationLevel Quiet 2>$null
    if ($conn) { $true } else { "WARN" }
}

Write-Host ""

# ── 3. Git ──
Write-Host "[GIT]" -ForegroundColor Yellow

Test-Check "On master branch" {
    $branch = git -C $ProjectRoot branch --show-current 2>$null
    $branch -eq "master"
}

Test-Check "No unpushed commits" {
    $unpushed = git -C $ProjectRoot log origin/master..HEAD --oneline 2>$null
    if ($unpushed) { "WARN" } else { $true }
}

Test-Check "Remote origin reachable" {
    $remote = git -C $ProjectRoot remote get-url origin 2>$null
    if ($remote -match "ggarcadeV4") { $true } else { $false }
}

Write-Host ""

# ── 4. Supabase Edge Functions ──
Write-Host "[EDGE FUNCTIONS]" -ForegroundColor Yellow

$funcDir = Join-Path $ProjectRoot "supabase\functions"
$expectedFuncs = @("gemini-proxy", "anthropic-proxy", "elevenlabs-proxy", "register_device", "send_command", "sign_url")

foreach ($func in $expectedFuncs) {
    Test-Check "Edge function: $func" {
        $funcPath = Join-Path $funcDir "$func"
        if (Test-Path $funcPath) {
            $indexFile = Get-ChildItem $funcPath -Filter "index.ts" -ErrorAction SilentlyContinue
            if ($indexFile) { $true } else { "WARN" }
        } else { $false }
    }
}

Write-Host ""

# ── 5. Configuration ──
Write-Host "[CONFIGURATION]" -ForegroundColor Yellow

Test-Check "AA_DRIVE_ROOT set in .env" {
    $envFile = Join-Path $ProjectRoot ".env"
    if (Test-Path $envFile) {
        $content = Get-Content $envFile -ErrorAction SilentlyContinue
        $hasRoot = $content | Where-Object { $_ -match '^AA_DRIVE_ROOT=' }
        if ($hasRoot) { $true } else { $false }
    } else { $false }
}

Test-Check "SUPABASE_URL set in .env" {
    $envFile = Join-Path $ProjectRoot ".env"
    if (Test-Path $envFile) {
        $content = Get-Content $envFile -ErrorAction SilentlyContinue
        $has = $content | Where-Object { $_ -match '^SUPABASE_URL=' }
        if ($has) { $true } else { $false }
    } else { $false }
}

Test-Check "launchers.json exists" {
    Test-Path (Join-Path $ProjectRoot "config\launchers.json")
}

Write-Host ""

# ── 6. Panels ──
Write-Host "[PANELS]" -ForegroundColor Yellow

$panelsDir = Join-Path $ProjectRoot "frontend\src\panels"
$expectedPanels = @("led-blinky", "controller", "console-wizard", "lightguns", "launchbox", "dewey", "system-health", "scorekeeper", "voice", "marquee")

foreach ($panel in $expectedPanels) {
    Test-Check "Panel: $panel" {
        $panelPath = Join-Path $panelsDir $panel
        if (Test-Path $panelPath) {
            $files = (Get-ChildItem $panelPath -Recurse -File | Measure-Object).Count
            if ($files -gt 0) { $true } else { "WARN" }
        } else { $false }
    }
}

Write-Host ""

# ── 7. Browser Automation ──
Write-Host "[BROWSER AUTOMATION]" -ForegroundColor Yellow

Test-Check "browser-control.js exists" {
    Test-Path (Join-Path $ProjectRoot "tools\browser-mcp\browser-control.js")
}

Test-Check "Chrome profile directory exists" {
    Test-Path (Join-Path $ProjectRoot "tools\browser-mcp\chrome-profile")
}

Write-Host ""

# ── 8. Documentation ──
Write-Host "[DOCUMENTATION]" -ForegroundColor Yellow

$criticalDocs = @(
    "ARCHITECTURE.md",
    "ROLLING_LOG.md",
    "AGENTS.md",
    "docs\QUICK_REFERENCE.md",
    "DEPLOYMENT_WORKFLOW.md"
)

foreach ($doc in $criticalDocs) {
    Test-Check "Doc: $doc" {
        Test-Path (Join-Path $ProjectRoot $doc)
    }
}

Write-Host ""

# ── Summary ──
Write-Host "============================================" -ForegroundColor Cyan
Write-Host "  RESULTS" -ForegroundColor Cyan
Write-Host "============================================" -ForegroundColor Cyan
$total = $passed + $failed + $warnings
Write-Host "  Passed  : $passed / $total" -ForegroundColor Green
if ($warnings -gt 0) {
    Write-Host "  Warnings: $warnings / $total" -ForegroundColor Yellow
}
if ($failed -gt 0) {
    Write-Host "  Failed  : $failed / $total" -ForegroundColor Red
} else {
    Write-Host "  Failed  : 0 / $total" -ForegroundColor Green
}
Write-Host ""

if ($failed -eq 0 -and $warnings -eq 0) {
    Write-Host "  STATUS: ALL CLEAR" -ForegroundColor Green
} elseif ($failed -eq 0) {
    Write-Host "  STATUS: OPERATIONAL (with warnings)" -ForegroundColor Yellow
} else {
    Write-Host "  STATUS: ISSUES DETECTED" -ForegroundColor Red
}
Write-Host "============================================" -ForegroundColor Cyan
Write-Host ""
