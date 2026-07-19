<#
.SYNOPSIS
    Rotate GitHub PAT - Guided script for Personal Access Token rotation.

.DESCRIPTION
    Checks current PAT status, guides through rotation, and verifies
    the new token works. Logs the rotation for audit trail.

.EXAMPLE
    .\scripts\rotate-github-pat.ps1
#>

$ErrorActionPreference = "Continue"
$ProjectRoot = Split-Path -Parent (Split-Path -Parent $MyInvocation.MyCommand.Path)

Write-Host ""
Write-Host "============================================" -ForegroundColor Cyan
Write-Host "  GITHUB PAT ROTATION" -ForegroundColor Cyan
Write-Host "============================================" -ForegroundColor Cyan
Write-Host ""

# ── Step 1: Check current remote ──
Write-Host "[1/5] CURRENT REMOTE" -ForegroundColor Yellow
try {
    $remote = git -C $ProjectRoot remote get-url origin 2>$null
    Write-Host "  Remote: $remote" -ForegroundColor DarkCyan
} catch {
    Write-Host "  Could not read remote URL" -ForegroundColor Red
}

# ── Step 2: Test current credentials ──
Write-Host ""
Write-Host "[2/5] TESTING CURRENT CREDENTIALS" -ForegroundColor Yellow
try {
    $pushTest = git -C $ProjectRoot push --dry-run origin master 2>&1
    if ($LASTEXITCODE -eq 0) {
        Write-Host "  Current PAT is VALID" -ForegroundColor Green
        Write-Host ""
        Write-Host "  Your current credentials work. Rotation is optional." -ForegroundColor DarkGray
        Write-Host "  Continue anyway? (Press Enter to continue, Ctrl+C to cancel)" -ForegroundColor Yellow
        Read-Host
    } else {
        Write-Host "  Current PAT is EXPIRED or INVALID" -ForegroundColor Red
        Write-Host "  Rotation is REQUIRED to push code." -ForegroundColor Red
    }
} catch {
    Write-Host "  Could not test credentials: $_" -ForegroundColor Red
}

# ── Step 3: Guide to create new PAT ──
Write-Host ""
Write-Host "[3/5] CREATE NEW PAT" -ForegroundColor Yellow
Write-Host ""
Write-Host "  1. Open: https://github.com/settings/tokens?type=beta" -ForegroundColor Cyan
Write-Host "     (Fine-grained tokens are recommended)" -ForegroundColor DarkGray
Write-Host ""
Write-Host "  2. Click 'Generate new token'" -ForegroundColor Cyan
Write-Host ""
Write-Host "  3. Settings:" -ForegroundColor Cyan
Write-Host "     - Name: 'Antigravity Push v3' (or similar)" -ForegroundColor DarkCyan
Write-Host "     - Expiration: 90 days (recommended)" -ForegroundColor DarkCyan
Write-Host "     - Repository: 'Arcade-Assistant-Basement-Build'" -ForegroundColor DarkCyan
Write-Host "     - Permissions: Contents (Read and Write)" -ForegroundColor DarkCyan
Write-Host ""
Write-Host "  4. Copy the token (starts with 'github_pat_' or 'ghp_')" -ForegroundColor Cyan
Write-Host ""

# ── Step 4: Apply new token ──
Write-Host "[4/5] APPLY NEW TOKEN" -ForegroundColor Yellow
Write-Host ""
$newToken = Read-Host "  Paste your new PAT here (input is visible)"

if (-not $newToken -or $newToken.Length -lt 10) {
    Write-Host "  Invalid token. Aborting." -ForegroundColor Red
    exit 1
}

# Update the remote URL with the token
$orgRepo = "ggarcadeV4/Arcade-Assistant-Basement-Build.git"
$newRemote = "https://$newToken@github.com/$orgRepo"

try {
    git -C $ProjectRoot remote set-url origin $newRemote 2>$null
    Write-Host "  Remote URL updated" -ForegroundColor Green
} catch {
    Write-Host "  Failed to update remote: $_" -ForegroundColor Red
    exit 1
}

# Also try to update credential manager
try {
    # Store in git credential manager
    $credInput = "protocol=https`nhost=github.com`nusername=ggarcadeV4`npassword=$newToken`n"
    $credInput | git credential approve 2>$null
    Write-Host "  Credential manager updated" -ForegroundColor Green
} catch {
    Write-Host "  Credential manager update skipped (manual method used)" -ForegroundColor DarkGray
}

# ── Step 5: Verify ──
Write-Host ""
Write-Host "[5/5] VERIFYING NEW TOKEN" -ForegroundColor Yellow
try {
    $verifyResult = git -C $ProjectRoot push --dry-run origin master 2>&1
    if ($LASTEXITCODE -eq 0) {
        Write-Host "  NEW TOKEN VERIFIED - Push test successful!" -ForegroundColor Green
        
        # Log the rotation
        $logEntry = "$(Get-Date -Format 'yyyy-MM-dd HH:mm:ss') - PAT rotated successfully (token starts with: $($newToken.Substring(0, [Math]::Min(8, $newToken.Length)))...)"
        $logFile = Join-Path $ProjectRoot "logs\pat-rotations.log"
        Add-Content -Path $logFile -Value $logEntry -Encoding UTF8
        Write-Host "  Rotation logged to logs/pat-rotations.log" -ForegroundColor DarkGray
    } else {
        Write-Host "  VERIFICATION FAILED: $verifyResult" -ForegroundColor Red
        Write-Host "  The token may not have correct permissions." -ForegroundColor Red
        Write-Host "  Check: Contents permission (Read and Write) for the correct repo" -ForegroundColor Yellow
    }
} catch {
    Write-Host "  Verification error: $_" -ForegroundColor Red
}

Write-Host ""
Write-Host "============================================" -ForegroundColor Cyan
Write-Host "  PAT ROTATION COMPLETE" -ForegroundColor Cyan
Write-Host "============================================" -ForegroundColor Cyan
Write-Host ""

# Security reminder
Write-Host "  SECURITY REMINDERS:" -ForegroundColor Yellow
Write-Host "  - Delete old token from GitHub settings" -ForegroundColor DarkGray
Write-Host "  - Token is embedded in remote URL (do NOT push .git/config)" -ForegroundColor DarkGray
Write-Host "  - Set a calendar reminder for next rotation" -ForegroundColor DarkGray
Write-Host ""
