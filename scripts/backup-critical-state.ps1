<#
.SYNOPSIS
    Backup Critical State - Archives irreplaceable project state files.

.DESCRIPTION
    Creates a timestamped backup of critical files that cannot be
    recreated if lost:
    - Device identity files
    - Environment configuration (redacted)
    - Supabase migrations
    - Prompt/knowledge files
    - Configuration files

.PARAMETER OutputDir
    Directory to save backups. Default: project-root/backups/

.EXAMPLE
    .\scripts\backup-critical-state.ps1
    .\scripts\backup-critical-state.ps1 -OutputDir "D:\Backups\ArcadeAssistant"
#>

param(
    [string]$OutputDir = ""
)

$ProjectRoot = Split-Path -Parent (Split-Path -Parent $MyInvocation.MyCommand.Path)
$timestamp = Get-Date -Format "yyyyMMdd-HHmmss"

if (-not $OutputDir) {
    $OutputDir = Join-Path $ProjectRoot "backups"
}

$backupDir = Join-Path $OutputDir "backup-$timestamp"

Write-Host ""
Write-Host "============================================" -ForegroundColor Cyan
Write-Host "  CRITICAL STATE BACKUP" -ForegroundColor Cyan
Write-Host "============================================" -ForegroundColor Cyan
Write-Host "  Timestamp: $timestamp"
Write-Host "  Output:    $backupDir"
Write-Host ""

# Create backup directory
New-Item -ItemType Directory -Path $backupDir -Force | Out-Null

$copied = 0

# ── Device Identity ──
Write-Host "[IDENTITY FILES]" -ForegroundColor Yellow
$identityFiles = @(
    ".aa\device_id.txt",
    ".aa\cabinet_manifest.json"
)
foreach ($file in $identityFiles) {
    # Check both project root and A: drive
    $srcProject = Join-Path $ProjectRoot $file
    $srcDrive = "A:\$file"
    
    if (Test-Path $srcProject) {
        $dest = Join-Path $backupDir "project\$file"
        $destDir = Split-Path $dest -Parent
        New-Item -ItemType Directory -Path $destDir -Force | Out-Null
        Copy-Item $srcProject $dest -Force
        Write-Host "  [OK] $file (project)" -ForegroundColor Green
        $copied++
    }
    if (Test-Path $srcDrive) {
        $dest = Join-Path $backupDir "a-drive\$file"
        $destDir = Split-Path $dest -Parent
        New-Item -ItemType Directory -Path $destDir -Force | Out-Null
        Copy-Item $srcDrive $dest -Force
        Write-Host "  [OK] $file (A: drive)" -ForegroundColor Green
        $copied++
    }
}

# ── Environment (redacted) ──
Write-Host ""
Write-Host "[ENVIRONMENT]" -ForegroundColor Yellow
$envFile = Join-Path $ProjectRoot ".env"
if (Test-Path $envFile) {
    $envDest = Join-Path $backupDir "env-redacted.txt"
    $envContent = Get-Content $envFile
    # Redact sensitive values but preserve keys
    $redacted = $envContent | ForEach-Object {
        if ($_ -match '^([^=]+)=(.+)$') {
            $key = $Matches[1]
            $value = $Matches[2]
            # Keep non-sensitive values, redact secrets
            $sensitiveKeys = @("KEY", "SECRET", "TOKEN", "PASSWORD", "PASS", "JWT")
            $isSensitive = $false
            foreach ($sk in $sensitiveKeys) {
                if ($key -match $sk) { $isSensitive = $true; break }
            }
            if ($isSensitive) {
                "$key=REDACTED_$($value.Length)_CHARS"
            } else {
                $_
            }
        } else {
            $_
        }
    }
    $redacted | Out-File -FilePath $envDest -Encoding UTF8
    Write-Host "  [OK] .env (redacted)" -ForegroundColor Green
    $copied++
}

# ── Supabase Migrations ──
Write-Host ""
Write-Host "[MIGRATIONS]" -ForegroundColor Yellow
$migrationsDir = Join-Path $ProjectRoot "supabase\migrations"
if (Test-Path $migrationsDir) {
    $migDest = Join-Path $backupDir "supabase-migrations"
    Copy-Item $migrationsDir $migDest -Recurse -Force
    $migCount = (Get-ChildItem $migDest -File | Measure-Object).Count
    Write-Host "  [OK] $migCount migration files" -ForegroundColor Green
    $copied += $migCount
}

# ── Edge Functions ──
Write-Host ""
Write-Host "[EDGE FUNCTIONS]" -ForegroundColor Yellow
$funcDir = Join-Path $ProjectRoot "supabase\functions"
if (Test-Path $funcDir) {
    $funcDest = Join-Path $backupDir "edge-functions"
    Copy-Item $funcDir $funcDest -Recurse -Force
    $funcCount = (Get-ChildItem $funcDest -Directory | Where-Object { $_.Name -ne "_shared" } | Measure-Object).Count
    Write-Host "  [OK] $funcCount edge functions" -ForegroundColor Green
    $copied += $funcCount
}

# ── Prompts & Knowledge ──
Write-Host ""
Write-Host "[PROMPTS & KNOWLEDGE]" -ForegroundColor Yellow
$promptsDir = Join-Path $ProjectRoot "prompts"
if (Test-Path $promptsDir) {
    $promptDest = Join-Path $backupDir "prompts"
    Copy-Item $promptsDir $promptDest -Recurse -Force
    $promptCount = (Get-ChildItem $promptDest -File -Recurse | Measure-Object).Count
    Write-Host "  [OK] $promptCount prompt/knowledge files" -ForegroundColor Green
    $copied += $promptCount
}

# ── Config Files ──
Write-Host ""
Write-Host "[CONFIGURATION]" -ForegroundColor Yellow
$configFiles = @(
    "config\launchers.json",
    "config\gun_models.json",
    "builder.config.json",
    "glossary.json"
)
foreach ($file in $configFiles) {
    $src = Join-Path $ProjectRoot $file
    if (Test-Path $src) {
        $dest = Join-Path $backupDir "config\$(Split-Path $file -Leaf)"
        $destDir = Split-Path $dest -Parent
        New-Item -ItemType Directory -Path $destDir -Force | Out-Null
        Copy-Item $src $dest -Force
        Write-Host "  [OK] $file" -ForegroundColor Green
        $copied++
    }
}

# ── Summary ──
Write-Host ""
Write-Host "============================================" -ForegroundColor Cyan
Write-Host "  BACKUP COMPLETE" -ForegroundColor Cyan
Write-Host "  Files copied: $copied" -ForegroundColor Green
Write-Host "  Location: $backupDir" -ForegroundColor DarkCyan

# Calculate size
$size = (Get-ChildItem $backupDir -Recurse -File | Measure-Object -Property Length -Sum).Sum
$sizeMB = [Math]::Round($size / 1MB, 2)
Write-Host "  Size: $sizeMB MB" -ForegroundColor DarkCyan
Write-Host "============================================" -ForegroundColor Cyan
Write-Host ""

# Add to .gitignore if not already there
$gitignore = Join-Path $ProjectRoot ".gitignore"
if (Test-Path $gitignore) {
    $content = Get-Content $gitignore -Raw
    if ($content -notmatch 'backups/') {
        Add-Content -Path $gitignore -Value "`nbackups/" -Encoding UTF8
        Write-Host "  Added 'backups/' to .gitignore" -ForegroundColor DarkGray
    }
}
