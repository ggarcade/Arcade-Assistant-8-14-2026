<#
.SYNOPSIS
    Context Snapshot — Generates a compact, machine-readable context file
    for fast agent cold-starts.

.DESCRIPTION
    Creates/updates logs/context-snapshot.md with:
    - Current branch, last commit, unpushed count
    - Panel status (file counts per panel directory)
    - Known bugs/issues from latest ROLLING_LOG entry
    - Credit burn rate (if tracked)
    - Active edge functions
    - Key environment checks

    The output is designed to be < 100 lines so the agent can
    consume it in one read without hitting token limits.

.EXAMPLE
    .\scripts\context-snapshot.ps1
#>

$ErrorActionPreference = "Continue"
$ProjectRoot = Split-Path -Parent (Split-Path -Parent $MyInvocation.MyCommand.Path)
$outputFile = Join-Path $ProjectRoot "logs\context-snapshot.md"
$timestamp = Get-Date -Format "yyyy-MM-dd HH:mm:ss"

$output = @()
$output += "# Context Snapshot"
$output += "Generated: $timestamp"
$output += ""

# ── Git State ──
$output += "## Git"
try {
    $branch = git -C $ProjectRoot branch --show-current 2>$null
    $lastCommit = git -C $ProjectRoot log -1 --format="%h %s" 2>$null
    $unpushed = git -C $ProjectRoot log origin/master..HEAD --oneline 2>$null
    $unpushedCount = if ($unpushed) { ($unpushed | Measure-Object).Count } else { 0 }
    $dirty = git -C $ProjectRoot status --porcelain 2>$null
    $dirtyCount = if ($dirty) { ($dirty | Measure-Object).Count } else { 0 }
    
    $output += "- Branch: ``$branch``"
    $output += "- Last commit: ``$lastCommit``"
    $output += "- Unpushed: $unpushedCount"
    $output += "- Uncommitted files: $dirtyCount"
} catch {
    $output += "- Git state: ERROR"
}
$output += ""

# ── Environment ──
$output += "## Environment"
$output += "- Supabase: ``zlkhsxacfyxsctqpvbsh``"
$output += "- A: Drive: $(if (Test-Path 'A:\') { 'MOUNTED' } else { 'NOT MOUNTED' })"

$envFile = Join-Path $ProjectRoot ".env"
if (Test-Path $envFile) {
    $envContent = Get-Content $envFile -ErrorAction SilentlyContinue
    $driveRoot = ($envContent | Where-Object { $_ -match '^AA_DRIVE_ROOT=' }) -replace 'AA_DRIVE_ROOT=', ''
    if ($driveRoot) {
        $output += "- AA_DRIVE_ROOT: ``$driveRoot``"
    }
}
$output += ""

# ── Services ──
$output += "## Services"
$services = @(
    @{ Name = "Backend (FastAPI)"; Port = 8000 },
    @{ Name = "Gateway (Express)"; Port = 8787 },
    @{ Name = "Frontend (Vite)"; Port = 5173 }
)
foreach ($svc in $services) {
    try {
        $conn = Test-NetConnection -ComputerName localhost -Port $svc.Port -WarningAction SilentlyContinue -InformationLevel Quiet 2>$null
        $status = if ($conn) { "UP" } else { "DOWN" }
    } catch {
        $status = "UNKNOWN"
    }
    $output += "- $($svc.Name) (:$($svc.Port)): $status"
}
$output += ""

# ── Panels ──
$output += "## Panels"
$panelsDir = Join-Path $ProjectRoot "frontend\src\panels"
if (Test-Path $panelsDir) {
    $panels = Get-ChildItem $panelsDir -Directory | Where-Object { $_.Name -ne "_kit" }
    foreach ($panel in $panels) {
        $fileCount = (Get-ChildItem $panel.FullName -Recurse -File | Measure-Object).Count
        $output += "- $($panel.Name): $fileCount files"
    }
}
$output += ""

# ── Edge Functions ──
$output += "## Edge Functions"
$funcDir = Join-Path $ProjectRoot "supabase\functions"
if (Test-Path $funcDir) {
    $funcs = Get-ChildItem $funcDir -Directory | Where-Object { $_.Name -ne "_shared" }
    $funcList = ($funcs | ForEach-Object { $_.Name }) -join ", "
    $output += "- Deployed: $funcList"
}
$output += ""

# ── Latest ROLLING_LOG Entry ──
$output += "## Latest Session"
$rollingLog = Join-Path $ProjectRoot "ROLLING_LOG.md"
if (Test-Path $rollingLog) {
    $content = Get-Content $rollingLog -Raw
    # Extract the first ## header
    $headerPattern = '## \d{4}-\d{2}-\d{2}.*'
    $headerMatch = [regex]::Match($content, $headerPattern)
    if ($headerMatch.Success) {
        $output += "- Entry: $($headerMatch.Value)"
    }
    # Extract State of Union items
    $statePattern = '(?s)State of Union.*?(?=\n---|\n## |\Z)'
    $stateMatch = [regex]::Match($content, $statePattern)
    if ($stateMatch.Success) {
        $stateLines = $stateMatch.Value -split "`n" | Where-Object { $_ -match '^\d+\.' -or $_ -match '^-' }
        foreach ($line in $stateLines | Select-Object -First 8) {
            $output += "  $($line.Trim())"
        }
    }
}
$output += ""

# ── Credit Status ──
$output += "## Credits"
$creditFile = Join-Path $ProjectRoot "logs\credit-status.json"
if (Test-Path $creditFile) {
    try {
        $credits = Get-Content $creditFile -Raw | ConvertFrom-Json
        $output += "- Balance: `$$($credits.balance)"
        $output += "- Runway: $($credits.runway_months) months"
    } catch {
        $output += "- Credit file unreadable"
    }
} else {
    $output += "- Not tracked (run api-credit-tracker.ps1)"
}
$output += ""

# ── Key Dates ──
$output += "## Key Dates"
$output += "- Ultra sunset: July 7, 2026"
$output += "- Developer sub retention: September 23, 2026"
$output += "- Credit expiry: Check billing dashboard"
$output += ""

# ── Write Output ──
$logsDir = Join-Path $ProjectRoot "logs"
if (-not (Test-Path $logsDir)) {
    New-Item -ItemType Directory -Path $logsDir -Force | Out-Null
}

$output | Out-File -FilePath $outputFile -Encoding UTF8 -Force

Write-Host "Context snapshot written to: $outputFile" -ForegroundColor Green
Write-Host "Lines: $($output.Count)" -ForegroundColor DarkCyan
