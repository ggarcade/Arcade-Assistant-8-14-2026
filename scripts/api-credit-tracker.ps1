<#
.SYNOPSIS
    API Credit Tracker - Tracks credit balance and projects runway.

.DESCRIPTION
    Maintains a local credit-status.json file that tracks:
    - Current credit balance
    - Monthly burn rate estimate
    - Projected runway in months
    - Key dates (sunset, vesting, expiry)

.PARAMETER Balance
    Set the current credit balance (dollars).

.PARAMETER MonthlyBurn
    Set the estimated monthly burn rate (dollars).

.PARAMETER Note
    Optional note about what changed.

.EXAMPLE
    # Initialize with known balance
    .\scripts\api-credit-tracker.ps1 -Balance 1545 -MonthlyBurn 9

    # Update balance after checking dashboard
    .\scripts\api-credit-tracker.ps1 -Balance 1500 -MonthlyBurn 12 -Note "Checked billing dashboard"

    # Just view current status
    .\scripts\api-credit-tracker.ps1
#>

param(
    [double]$Balance = -1,
    [double]$MonthlyBurn = -1,
    [string]$Note = ""
)

$ProjectRoot = Split-Path -Parent (Split-Path -Parent $MyInvocation.MyCommand.Path)
$creditFile = Join-Path $ProjectRoot "logs\credit-status.json"
$logsDir = Join-Path $ProjectRoot "logs"

# Ensure logs directory exists
if (-not (Test-Path $logsDir)) {
    New-Item -ItemType Directory -Path $logsDir -Force | Out-Null
}

# Load existing data or create new
if (Test-Path $creditFile) {
    $data = Get-Content $creditFile -Raw | ConvertFrom-Json
} else {
    $data = [PSCustomObject]@{
        balance = 0
        monthly_burn = 0
        runway_months = 0
        last_updated = ""
        history = @()
        key_dates = [PSCustomObject]@{
            ultra_sunset = "2026-07-07"
            developer_sub_retention = "2026-09-23"
            credit_check_url = "https://console.cloud.google.com/billing"
        }
        notes = ""
    }
}

# Update if parameters provided
$updated = $false

if ($Balance -ge 0) {
    $data.balance = $Balance
    $updated = $true
}

if ($MonthlyBurn -ge 0) {
    $data.monthly_burn = $MonthlyBurn
    $updated = $true
}

if ($updated) {
    $data.last_updated = Get-Date -Format "yyyy-MM-dd HH:mm:ss"
    
    # Calculate runway
    if ($data.monthly_burn -gt 0) {
        $data.runway_months = [Math]::Round($data.balance / $data.monthly_burn, 1)
    } else {
        $data.runway_months = 999
    }
    
    # Add to history
    $historyEntry = [PSCustomObject]@{
        date = Get-Date -Format "yyyy-MM-dd"
        balance = $data.balance
        monthly_burn = $data.monthly_burn
        note = $Note
    }
    
    # Convert history to array if needed and append
    $historyList = @()
    if ($data.history) {
        $historyList = @($data.history)
    }
    $historyList += $historyEntry
    # Keep last 24 entries (2 years of monthly checks)
    if ($historyList.Count -gt 24) {
        $historyList = $historyList | Select-Object -Last 24
    }
    $data.history = $historyList
    
    if ($Note) {
        $data.notes = $Note
    }
    
    # Save
    $data | ConvertTo-Json -Depth 4 | Out-File -FilePath $creditFile -Encoding UTF8 -Force
    Write-Host "Credit status updated." -ForegroundColor Green
}

# Display current status
Write-Host ""
Write-Host "============================================" -ForegroundColor Cyan
Write-Host "  API CREDIT STATUS" -ForegroundColor Cyan
Write-Host "============================================" -ForegroundColor Cyan
Write-Host ""
Write-Host "  Balance     : `$$($data.balance)" -ForegroundColor $(if ($data.balance -gt 500) { "Green" } elseif ($data.balance -gt 100) { "Yellow" } else { "Red" })
Write-Host "  Burn Rate   : `$$($data.monthly_burn)/month" -ForegroundColor DarkCyan
Write-Host "  Runway      : $($data.runway_months) months" -ForegroundColor $(if ($data.runway_months -gt 6) { "Green" } elseif ($data.runway_months -gt 2) { "Yellow" } else { "Red" })
Write-Host "  Last Updated: $($data.last_updated)" -ForegroundColor DarkGray
Write-Host ""
Write-Host "  KEY DATES:" -ForegroundColor Yellow
Write-Host "  Ultra Sunset    : $($data.key_dates.ultra_sunset)" -ForegroundColor DarkCyan
Write-Host "  Dev Sub Retain  : $($data.key_dates.developer_sub_retention)" -ForegroundColor DarkCyan
Write-Host "  Check Dashboard : $($data.key_dates.credit_check_url)" -ForegroundColor DarkGray
Write-Host ""

if ($data.notes) {
    Write-Host "  Notes: $($data.notes)" -ForegroundColor DarkGray
}

Write-Host "============================================" -ForegroundColor Cyan
Write-Host ""
