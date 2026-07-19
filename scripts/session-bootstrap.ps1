<#
.SYNOPSIS
    Session Bootstrap - One-command session brief for AI agents.
    Prints everything the agent needs to know in ~30 lines.

.DESCRIPTION
    Run this at the start of every Antigravity/Claude/Grok session.
    It produces a compact "Session Brief" covering:
    - Git branch and working directory
    - Unpushed commits
    - Latest State of Union from ROLLING_LOG.md
    - Active TODO items
    - Service health quick-check
    - Credit status (if tracked)

.PARAMETER DryRun
    If set, runs in read-only mode (no side effects).

.EXAMPLE
    .\scripts\session-bootstrap.ps1
    .\scripts\session-bootstrap.ps1 -DryRun
#>

param(
    [switch]$DryRun
)

$ErrorActionPreference = "Continue"
$ProjectRoot = Split-Path -Parent (Split-Path -Parent $MyInvocation.MyCommand.Path)

Write-Host ""
Write-Host "============================================" -ForegroundColor Cyan
Write-Host "  ARCADE ASSISTANT - SESSION BOOTSTRAP" -ForegroundColor Cyan
Write-Host "============================================" -ForegroundColor Cyan
Write-Host ""

# ── 1. Environment Handshake (AGENTS.md mandatory) ──
Write-Host "[1/7] ENVIRONMENT HANDSHAKE" -ForegroundColor Yellow
Write-Host "  Working Dir : $ProjectRoot"
try {
    $branch = git -C $ProjectRoot branch --show-current 2>$null
    Write-Host "  Branch      : $branch" -ForegroundColor Green
} catch {
    Write-Host "  Branch      : UNKNOWN (git error)" -ForegroundColor Red
}
Write-Host "  Supabase Ref: zlkhsxacfyxsctqpvbsh - Arcade Assistant Backend"
Write-Host "  Context     : AI-Hub / Arcade Assistant - STRICTLY FORBIDDEN from Website resources"
Write-Host ""

# ── 2. Unpushed Commits ──
Write-Host "[2/7] GIT STATUS" -ForegroundColor Yellow
try {
    $unpushed = git -C $ProjectRoot log origin/master..HEAD --oneline 2>$null
    if ($unpushed) {
        $count = ($unpushed | Measure-Object).Count
        Write-Host "  WARNING: $count unpushed commit(s):" -ForegroundColor Red
        $unpushed | ForEach-Object { Write-Host "    $_" -ForegroundColor DarkYellow }
    } else {
        Write-Host "  All commits pushed to origin/master" -ForegroundColor Green
    }
    $dirty = git -C $ProjectRoot status --porcelain 2>$null
    if ($dirty) {
        $dirtyCount = ($dirty | Measure-Object).Count
        Write-Host "  Uncommitted changes: $dirtyCount file(s)" -ForegroundColor Yellow
    } else {
        Write-Host "  Working tree clean" -ForegroundColor Green
    }
} catch {
    Write-Host "  Git status check failed" -ForegroundColor Red
}
Write-Host ""

# ── 3. Latest State of Union (from ROLLING_LOG.md) ──
Write-Host "[3/7] LATEST STATE OF UNION" -ForegroundColor Yellow
$rollingLog = Join-Path $ProjectRoot "ROLLING_LOG.md"
if (Test-Path $rollingLog) {
    $content = Get-Content $rollingLog -Raw
    # Find the first "State of Union" or "What's Next" section
    $pattern = '(?s)(State of Union.*?(?=\n---|\n## |\Z))'
    $match = [regex]::Match($content, $pattern)
    if ($match.Success) {
        $stateBlock = $match.Value.Trim()
        # Truncate to first 15 lines
        $lines = $stateBlock -split "`n"
        $maxLines = [Math]::Min($lines.Count, 15)
        for ($i = 0; $i -lt $maxLines; $i++) {
            Write-Host "  $($lines[$i].TrimEnd())" -ForegroundColor DarkCyan
        }
        if ($lines.Count -gt 15) {
            Write-Host "  ... ($($lines.Count - 15) more lines)" -ForegroundColor DarkGray
        }
    } else {
        Write-Host "  Could not extract State of Union from ROLLING_LOG.md" -ForegroundColor DarkGray
    }
    # Get the latest session header
    $headerPattern = '## \d{4}-\d{2}-\d{2}.*'
    $headerMatch = [regex]::Match($content, $headerPattern)
    if ($headerMatch.Success) {
        Write-Host ""
        Write-Host "  Latest Entry: $($headerMatch.Value)" -ForegroundColor Cyan
    }
} else {
    Write-Host "  ROLLING_LOG.md not found at $rollingLog" -ForegroundColor Red
}
Write-Host ""

# ── 4. Critical Notes for Next Agent ──
Write-Host "[4/7] CRITICAL NOTES (from latest ROLLING_LOG entry)" -ForegroundColor Yellow
if (Test-Path $rollingLog) {
    $content = Get-Content $rollingLog -Raw
    $critPattern = '(?s)(CRITICAL NOTES.*?(?=\n\*\*State|\n---|\n## |\Z))'
    $critMatch = [regex]::Match($content, $critPattern)
    if ($critMatch.Success) {
        $critBlock = $critMatch.Value.Trim()
        $critLines = $critBlock -split "`n"
        $maxCrit = [Math]::Min($critLines.Count, 10)
        for ($i = 0; $i -lt $maxCrit; $i++) {
            Write-Host "  $($critLines[$i].TrimEnd())" -ForegroundColor DarkYellow
        }
    } else {
        Write-Host "  No critical notes found in latest entry" -ForegroundColor DarkGray
    }
} 
Write-Host ""

# ── 5. Service Quick-Check ──
Write-Host "[5/7] SERVICE QUICK-CHECK" -ForegroundColor Yellow
# Check if backend is running (port 8000)
try {
    $backend = Test-NetConnection -ComputerName localhost -Port 8000 -WarningAction SilentlyContinue -InformationLevel Quiet 2>$null
    if ($backend) {
        Write-Host "  Backend  (FastAPI :8000) : UP" -ForegroundColor Green
    } else {
        Write-Host "  Backend  (FastAPI :8000) : DOWN" -ForegroundColor Red
    }
} catch {
    Write-Host "  Backend  (FastAPI :8000) : CHECK FAILED" -ForegroundColor DarkGray
}

# Check if gateway is running (port 8787)
try {
    $gateway = Test-NetConnection -ComputerName localhost -Port 8787 -WarningAction SilentlyContinue -InformationLevel Quiet 2>$null
    if ($gateway) {
        Write-Host "  Gateway  (Express :8787) : UP" -ForegroundColor Green
    } else {
        Write-Host "  Gateway  (Express :8787) : DOWN" -ForegroundColor Red
    }
} catch {
    Write-Host "  Gateway  (Express :8787) : CHECK FAILED" -ForegroundColor DarkGray
}

# Check if frontend dev server is running (port 5173)
try {
    $frontend = Test-NetConnection -ComputerName localhost -Port 5173 -WarningAction SilentlyContinue -InformationLevel Quiet 2>$null
    if ($frontend) {
        Write-Host "  Frontend (Vite   :5173) : UP" -ForegroundColor Green
    } else {
        Write-Host "  Frontend (Vite   :5173) : DOWN (normal if production)" -ForegroundColor Yellow
    }
} catch {
    Write-Host "  Frontend (Vite   :5173) : CHECK FAILED" -ForegroundColor DarkGray
}

# Check A: drive
if (Test-Path "A:\") {
    Write-Host "  A: Drive                : MOUNTED" -ForegroundColor Green
} else {
    Write-Host "  A: Drive                : NOT MOUNTED" -ForegroundColor Red
}
Write-Host ""

# ── 6. Panel Completion Status ──
Write-Host "[6/7] PANEL STATUS" -ForegroundColor Yellow
$panelsDir = Join-Path $ProjectRoot "frontend\src\panels"
if (Test-Path $panelsDir) {
    $panels = Get-ChildItem $panelsDir -Directory | Where-Object { $_.Name -ne "_kit" }
    foreach ($panel in $panels) {
        $fileCount = (Get-ChildItem $panel.FullName -Recurse -File | Measure-Object).Count
        Write-Host "  $($panel.Name.PadRight(20)) : $fileCount files" -ForegroundColor DarkCyan
    }
}
Write-Host ""

# ── 7. Credit Status ──
Write-Host "[7/7] API CREDIT STATUS" -ForegroundColor Yellow
$creditFile = Join-Path $ProjectRoot "logs\credit-status.json"
if (Test-Path $creditFile) {
    try {
        $credits = Get-Content $creditFile -Raw | ConvertFrom-Json
        Write-Host "  Balance   : `$$($credits.balance)" -ForegroundColor Green
        Write-Host "  Burn Rate : `$$($credits.monthly_burn)/month" -ForegroundColor DarkCyan
        Write-Host "  Runway    : $($credits.runway_months) months" -ForegroundColor DarkCyan
        Write-Host "  Updated   : $($credits.last_updated)" -ForegroundColor DarkGray
    } catch {
        Write-Host "  Credit file exists but could not be parsed" -ForegroundColor DarkYellow
    }
} else {
    Write-Host "  No credit tracker found. Run api-credit-tracker.ps1 to initialize." -ForegroundColor DarkGray
}
Write-Host ""

# ── Summary Line ──
Write-Host "============================================" -ForegroundColor Cyan
Write-Host "  READY. I am in AI-Hub. Linking to Supabase" -ForegroundColor Cyan
Write-Host "  Project zlkhsxacfyxsctqpvbsh. Syncing to" -ForegroundColor Cyan
Write-Host "  branch master." -ForegroundColor Cyan
Write-Host "============================================" -ForegroundColor Cyan
Write-Host ""
