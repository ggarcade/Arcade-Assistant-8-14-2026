<#
.SYNOPSIS
    Deploy Edge Function - Wrapper for Supabase edge function deployment.

.DESCRIPTION
    Deploys a single edge function to the Arcade Assistant Supabase project.
    Validates the function exists locally before deploying.

.PARAMETER FunctionName
    Name of the function to deploy (e.g., gemini-proxy, anthropic-proxy).

.PARAMETER DryRun
    If set, shows what would happen without deploying.

.EXAMPLE
    .\scripts\deploy-edge-function.ps1 -FunctionName gemini-proxy
    .\scripts\deploy-edge-function.ps1 -FunctionName anthropic-proxy -DryRun
#>

param(
    [Parameter(Mandatory=$true)]
    [string]$FunctionName,
    [switch]$DryRun
)

$ProjectRoot = Split-Path -Parent (Split-Path -Parent $MyInvocation.MyCommand.Path)
$ProjectRef = "zlkhsxacfyxsctqpvbsh"
$funcDir = Join-Path $ProjectRoot "supabase\functions\$FunctionName"

Write-Host ""
Write-Host "  DEPLOY EDGE FUNCTION: $FunctionName" -ForegroundColor Cyan
Write-Host "  Project: $ProjectRef" -ForegroundColor DarkCyan
Write-Host ""

# Validate function exists
if (-not (Test-Path $funcDir)) {
    Write-Host "  [FAIL] Function directory not found: $funcDir" -ForegroundColor Red
    Write-Host "  Available functions:" -ForegroundColor Yellow
    $available = Get-ChildItem (Join-Path $ProjectRoot "supabase\functions") -Directory | Where-Object { $_.Name -ne "_shared" }
    foreach ($f in $available) {
        Write-Host "    - $($f.Name)" -ForegroundColor DarkCyan
    }
    exit 1
}

$indexFile = Join-Path $funcDir "index.ts"
if (-not (Test-Path $indexFile)) {
    Write-Host "  [FAIL] index.ts not found in $funcDir" -ForegroundColor Red
    exit 1
}

Write-Host "  [OK] Function validated locally" -ForegroundColor Green

if ($DryRun) {
    Write-Host ""
    Write-Host "  [DRY RUN] Would execute:" -ForegroundColor DarkGray
    Write-Host "  supabase functions deploy $FunctionName --project-ref $ProjectRef" -ForegroundColor DarkGray
    Write-Host ""
} else {
    Write-Host "  Deploying..." -ForegroundColor Yellow
    try {
        Push-Location $ProjectRoot
        $result = supabase functions deploy $FunctionName --project-ref $ProjectRef 2>&1
        if ($LASTEXITCODE -eq 0) {
            Write-Host "  [OK] Deployed successfully" -ForegroundColor Green
            Write-Host ""
            
            # Log the deployment
            $logEntry = "$(Get-Date -Format 'yyyy-MM-dd HH:mm:ss') - Deployed edge function: $FunctionName"
            $logFile = Join-Path $ProjectRoot "logs\deployments.log"
            Add-Content -Path $logFile -Value $logEntry -Encoding UTF8
            Write-Host "  Logged to logs/deployments.log" -ForegroundColor DarkGray
        } else {
            Write-Host "  [FAIL] Deployment failed:" -ForegroundColor Red
            Write-Host "  $result" -ForegroundColor Red
        }
    } catch {
        Write-Host "  [FAIL] Error: $($_.Exception.Message)" -ForegroundColor Red
    } finally {
        Pop-Location
    }
}
