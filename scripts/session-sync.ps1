<#
.SYNOPSIS
    Session Sync — Automated AGENTS.md session-end handoff protocol.
    One command to log, commit, and push.

.DESCRIPTION
    Executes the Session-End Discipline from AGENTS.md:
    1. Appends session summary to logs/YYYY-MM-DD.md
    2. Appends net progress to ROLLING_LOG.md
    3. git add . && git commit && git push origin master
    4. If push fails, warns about manual recovery needed

.PARAMETER Summary
    Brief summary of what was accomplished this session.
    Example: "Built autopilot infrastructure scripts"

.PARAMETER NetProgress
    Detailed net progress for ROLLING_LOG.md entry.
    Example: "Created session-bootstrap.ps1, session-sync.ps1, QUICK_REFERENCE.md"

.PARAMETER SkipPush
    If set, commits locally but does not push to remote.

.PARAMETER DryRun
    If set, shows what would happen without making changes.

.EXAMPLE
    .\scripts\session-sync.ps1 -Summary "Built autopilot scripts" -NetProgress "4 P0 scripts created"
    .\scripts\session-sync.ps1 -Summary "Fixed lightgun panel" -NetProgress "Resolved CSS alignment" -SkipPush
    .\scripts\session-sync.ps1 -Summary "Test" -DryRun
#>

param(
    [Parameter(Mandatory=$true)]
    [string]$Summary,

    [Parameter(Mandatory=$false)]
    [string]$NetProgress = "",

    [switch]$SkipPush,
    [switch]$DryRun
)

$ErrorActionPreference = "Stop"
$ProjectRoot = Split-Path -Parent (Split-Path -Parent $MyInvocation.MyCommand.Path)
$timestamp = Get-Date -Format "yyyy-MM-dd HH:mm:ss"
$dateStamp = Get-Date -Format "yyyy-MM-dd"
$logsDir = Join-Path $ProjectRoot "logs"

Write-Host ""
Write-Host "============================================" -ForegroundColor Cyan
Write-Host "  SESSION SYNC — HANDOFF PROTOCOL" -ForegroundColor Cyan
Write-Host "============================================" -ForegroundColor Cyan
Write-Host ""

# ── Ensure logs directory exists ──
if (-not (Test-Path $logsDir)) {
    if ($DryRun) {
        Write-Host "[DRY RUN] Would create $logsDir" -ForegroundColor DarkGray
    } else {
        New-Item -ItemType Directory -Path $logsDir -Force | Out-Null
        Write-Host "  Created logs directory" -ForegroundColor Green
    }
}

# ── Step 1: Append to daily log ──
Write-Host "[1/4] DAILY LOG" -ForegroundColor Yellow
$dailyLog = Join-Path $logsDir "$dateStamp.md"
$dailyEntry = @"

---

## Session: $timestamp

**Summary:** $Summary

**Net Progress:** $NetProgress

"@

if ($DryRun) {
    Write-Host "[DRY RUN] Would append to $dailyLog :" -ForegroundColor DarkGray
    Write-Host $dailyEntry -ForegroundColor DarkGray
} else {
    Add-Content -Path $dailyLog -Value $dailyEntry -Encoding UTF8
    Write-Host "  Appended to $dailyLog" -ForegroundColor Green
}

# ── Step 2: Prepend to ROLLING_LOG.md ──
Write-Host ""
Write-Host "[2/4] ROLLING LOG" -ForegroundColor Yellow
$rollingLog = Join-Path $ProjectRoot "ROLLING_LOG.md"
$rollingEntry = @"

## $dateStamp (Session Sync)

**Session:** $timestamp
**Project:** Arcade Assistant (AI-Hub context, Supabase zlkhsxacfyxsctqpvbsh)

**Net Progress**: $NetProgress

**Summary:** $Summary

---

"@

if ($DryRun) {
    Write-Host "[DRY RUN] Would prepend to ROLLING_LOG.md" -ForegroundColor DarkGray
} else {
    if (Test-Path $rollingLog) {
        $existingContent = Get-Content $rollingLog -Raw
        # Insert after the "# ROLLING LOG" header line
        $headerEnd = $existingContent.IndexOf("`n`n")
        if ($headerEnd -gt 0) {
            $newContent = $existingContent.Substring(0, $headerEnd + 2) + $rollingEntry + $existingContent.Substring($headerEnd + 2)
            Set-Content -Path $rollingLog -Value $newContent -Encoding UTF8 -NoNewline
        } else {
            # Fallback: just prepend
            $newContent = "# ROLLING LOG`n`n" + $rollingEntry + $existingContent
            Set-Content -Path $rollingLog -Value $newContent -Encoding UTF8 -NoNewline
        }
        Write-Host "  Updated ROLLING_LOG.md" -ForegroundColor Green
    } else {
        Set-Content -Path $rollingLog -Value "# ROLLING LOG`n`n$rollingEntry" -Encoding UTF8
        Write-Host "  Created ROLLING_LOG.md" -ForegroundColor Green
    }
}

# ── Step 3: Git Commit ──
Write-Host ""
Write-Host "[3/4] GIT COMMIT" -ForegroundColor Yellow
$commitMsg = "Auto-Sync: $Summary"

if ($DryRun) {
    Write-Host "[DRY RUN] Would run:" -ForegroundColor DarkGray
    Write-Host "  git add ." -ForegroundColor DarkGray
    Write-Host "  git commit -m `"$commitMsg`"" -ForegroundColor DarkGray
} else {
    try {
        Push-Location $ProjectRoot
        git add . 2>&1 | Out-Null
        $commitResult = git commit -m $commitMsg 2>&1
        if ($LASTEXITCODE -eq 0) {
            Write-Host "  Committed: $commitMsg" -ForegroundColor Green
        } else {
            Write-Host "  Nothing to commit (working tree clean)" -ForegroundColor Yellow
        }
    } catch {
        Write-Host "  Commit failed: $_" -ForegroundColor Red
    } finally {
        Pop-Location
    }
}

# ── Step 4: Git Push ──
Write-Host ""
Write-Host "[4/4] GIT PUSH" -ForegroundColor Yellow

if ($SkipPush) {
    Write-Host "  Skipped (--SkipPush flag set)" -ForegroundColor Yellow
} elseif ($DryRun) {
    Write-Host "[DRY RUN] Would run: git push origin master" -ForegroundColor DarkGray
} else {
    try {
        Push-Location $ProjectRoot
        $pushResult = git push origin master 2>&1
        if ($LASTEXITCODE -eq 0) {
            Write-Host "  Pushed to origin/master" -ForegroundColor Green
        } else {
            Write-Host "  PUSH FAILED!" -ForegroundColor Red
            Write-Host "  Error: $pushResult" -ForegroundColor Red
            Write-Host ""
            Write-Host "  RECOVERY: Manual push required:" -ForegroundColor Yellow
            Write-Host "    cd $ProjectRoot" -ForegroundColor Yellow
            Write-Host "    git push origin master" -ForegroundColor Yellow
            Write-Host ""
            Write-Host "  If PAT expired, run: .\scripts\rotate-github-pat.ps1" -ForegroundColor Yellow
        }
    } catch {
        Write-Host "  Push failed: $_" -ForegroundColor Red
    } finally {
        Pop-Location
    }
}

Write-Host ""
Write-Host "============================================" -ForegroundColor Cyan
Write-Host "  SESSION SYNC COMPLETE" -ForegroundColor Cyan
Write-Host "============================================" -ForegroundColor Cyan
Write-Host ""
