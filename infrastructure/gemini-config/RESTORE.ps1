<#
.SYNOPSIS
    Restore Antigravity environment from GitHub infrastructure backup.
    
.DESCRIPTION
    Copies the portable config files from the infrastructure/gemini-config/
    directory into the user's .gemini/config/ directory. Does NOT restore
    secrets (API keys) — those must be re-entered manually.

.NOTES
    Run this from the AI-Hub repo root.
    After running, restart Antigravity and Antigravity IDE.
#>

$ErrorActionPreference = 'Stop'
$repoRoot = Split-Path $PSScriptRoot -Parent | Split-Path -Parent
$infraDir = "$repoRoot\infrastructure\gemini-config"
$geminiConfig = "$env:USERPROFILE\.gemini\config"

Write-Host "`n=== Antigravity Environment Restore (from GitHub) ===" -ForegroundColor White
Write-Host "Source: $infraDir" -ForegroundColor Cyan
Write-Host "Target: $geminiConfig" -ForegroundColor Cyan

if (!(Test-Path $infraDir)) {
    Write-Host "ERROR: infrastructure/gemini-config/ not found. Are you in the AI-Hub repo?" -ForegroundColor Red
    exit 1
}

# Confirm
Write-Host "`n⚠️  This will overwrite your .gemini/config/ directory." -ForegroundColor Yellow
$confirm = Read-Host "Type 'RESTORE' to confirm"
if ($confirm -ne 'RESTORE') {
    Write-Host "Aborted." -ForegroundColor Yellow
    exit 0
}

# Create .gemini/config if it doesn't exist
if (!(Test-Path $geminiConfig)) {
    New-Item -Path $geminiConfig -ItemType Directory -Force | Out-Null
}

# Restore plugins
Write-Host "`n[1/3] Restoring plugins..." -ForegroundColor White
robocopy "$infraDir\plugins" "$geminiConfig\plugins" /MIR /R:2 /W:1 /NP /NFL /NDL

# Restore skills
Write-Host "[2/3] Restoring skills..." -ForegroundColor White
robocopy "$infraDir\skills" "$geminiConfig\skills" /MIR /R:2 /W:1 /NP /NFL /NDL

# Restore config.json
Write-Host "[3/3] Restoring config.json..." -ForegroundColor White
Copy-Item "$infraDir\config.json" "$geminiConfig\config.json" -Force

Write-Host "`n✅ RESTORE COMPLETE" -ForegroundColor Green
Write-Host ""
Write-Host "⚠️  NEXT STEPS:" -ForegroundColor Yellow
Write-Host "  1. Update MCP configs with your API keys (see mcp_config_*.json for templates)"
Write-Host "  2. Restart Antigravity and Antigravity IDE"
Write-Host "  3. Re-authorize Supabase MCP if needed"
Write-Host ""
