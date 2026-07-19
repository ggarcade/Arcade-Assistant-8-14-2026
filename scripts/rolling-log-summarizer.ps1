<#
.SYNOPSIS
    Rolling Log Summarizer - Extracts the latest State of Union
    from ROLLING_LOG.md without reading the entire file.

.DESCRIPTION
    Parses ROLLING_LOG.md and extracts only the most recent
    session entry's "State of Union" / "What's Next" section.
    Outputs to stdout for agent consumption.

.EXAMPLE
    .\scripts\rolling-log-summarizer.ps1
#>

$ProjectRoot = Split-Path -Parent (Split-Path -Parent $MyInvocation.MyCommand.Path)
$rollingLog = Join-Path $ProjectRoot "ROLLING_LOG.md"

if (-not (Test-Path $rollingLog)) {
    Write-Host "ROLLING_LOG.md not found" -ForegroundColor Red
    exit 1
}

$content = Get-Content $rollingLog -Raw

# Extract the first session block (between first ## and second ##)
$sessionPattern = '(?s)(## \d{4}-\d{2}-\d{2}.*?)(?=\n## \d{4}-\d{2}-\d{2}|\Z)'
$sessionMatch = [regex]::Match($content, $sessionPattern)

if (-not $sessionMatch.Success) {
    Write-Host "Could not parse ROLLING_LOG.md" -ForegroundColor Red
    exit 1
}

$session = $sessionMatch.Value

# Print the session header
$headerMatch = [regex]::Match($session, '## \d{4}-\d{2}-\d{2}.*')
if ($headerMatch.Success) {
    Write-Host $headerMatch.Value -ForegroundColor Cyan
    Write-Host ""
}

# Print Net Progress
$netMatch = [regex]::Match($session, '(?s)\*\*Net Progress\*\*:?\s*(.*?)(?=\n\n|\n\*\*)')
if ($netMatch.Success) {
    Write-Host "NET PROGRESS:" -ForegroundColor Yellow
    Write-Host $netMatch.Groups[1].Value.Trim() -ForegroundColor DarkCyan
    Write-Host ""
}

# Print Critical Notes
$critMatch = [regex]::Match($session, '(?s)CRITICAL NOTES.*?(?=\n\*\*State|\n---|\Z)')
if ($critMatch.Success) {
    Write-Host "CRITICAL NOTES:" -ForegroundColor Yellow
    $critLines = $critMatch.Value -split "`n" | Select-Object -Skip 1 | Select-Object -First 8
    foreach ($line in $critLines) {
        Write-Host "  $($line.Trim())" -ForegroundColor DarkYellow
    }
    Write-Host ""
}

# Print State of Union / What's Next
$stateMatch = [regex]::Match($session, '(?s)State of Union.*?(?=\n---|\Z)')
if ($stateMatch.Success) {
    Write-Host "WHAT'S NEXT:" -ForegroundColor Yellow
    $stateLines = $stateMatch.Value -split "`n" | Select-Object -Skip 1 | Select-Object -First 10
    foreach ($line in $stateLines) {
        if ($line.Trim()) {
            Write-Host "  $($line.Trim())" -ForegroundColor DarkCyan
        }
    }
    Write-Host ""
}
