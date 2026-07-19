<#
.SYNOPSIS
    Task Dispatch Runner — Executes task specs and generates summaries.

.DESCRIPTION
    Reads a task spec JSON file, executes the command, captures output,
    generates a human-readable summary, and moves the spec to completed/.
    Designed to let cloud AI agents hand off grunt work to local execution.

.PARAMETER TaskFile
    Path to a single task spec JSON file to execute.

.PARAMETER All
    Run all task specs in tasks/active/ sequentially.

.EXAMPLE
    .\run-task.ps1 -TaskFile tasks\active\dewey-rebuild.json
    .\run-task.ps1 -All
#>

param(
    [Parameter(Mandatory=$false)]
    [string]$TaskFile,

    [Parameter(Mandatory=$false)]
    [switch]$All
)

$ErrorActionPreference = "Continue"
$repoRoot = Split-Path -Parent (Split-Path -Parent $MyInvocation.MyCommand.Path)

function Run-TaskSpec {
    param([string]$SpecPath)

    if (-not (Test-Path $SpecPath)) {
        Write-Error "Task spec not found: $SpecPath"
        return
    }

    $spec = Get-Content $SpecPath -Raw | ConvertFrom-Json
    $taskId = $spec.task_id
    $description = $spec.description
    $command = $spec.command
    $cwd = $spec.cwd
    $logFile = Join-Path $repoRoot ($spec.log_file -replace '/', '\')
    $summaryFile = Join-Path $repoRoot ($spec.summary_file -replace '/', '\')

    Write-Host ""
    Write-Host "========================================" -ForegroundColor Cyan
    Write-Host " TASK: $taskId" -ForegroundColor Cyan
    Write-Host " $description" -ForegroundColor Gray
    Write-Host "========================================" -ForegroundColor Cyan
    Write-Host ""

    # Ensure output directories exist
    $logDir = Split-Path -Parent $logFile
    $summaryDir = Split-Path -Parent $summaryFile
    if (-not (Test-Path $logDir)) { New-Item -ItemType Directory -Path $logDir -Force | Out-Null }
    if (-not (Test-Path $summaryDir)) { New-Item -ItemType Directory -Path $summaryDir -Force | Out-Null }

    # Execute the command
    $startTime = Get-Date
    $exitCode = 0

    try {
        Write-Host "Running: $command" -ForegroundColor Yellow
        Write-Host "CWD: $cwd" -ForegroundColor Gray
        Write-Host ""

        # Run command and capture output
        $output = & cmd /c "cd /d `"$cwd`" && $command 2>&1"
        $exitCode = $LASTEXITCODE
        if ($null -eq $exitCode) { $exitCode = 0 }

        # Write raw log
        $output | Out-File -FilePath $logFile -Encoding UTF8
    }
    catch {
        $exitCode = 1
        $errorMsg = $_.Exception.Message
        "ERROR: $errorMsg" | Out-File -FilePath $logFile -Encoding UTF8
    }

    $endTime = Get-Date
    $duration = $endTime - $startTime

    # Count output lines for summary
    $lineCount = 0
    $errorLines = @()
    if (Test-Path $logFile) {
        $lines = Get-Content $logFile
        $lineCount = $lines.Count
        $errorLines = $lines | Where-Object { $_ -match '(?i)(error|fail|exception|traceback)' } | Select-Object -First 10
    }

    # Determine status
    $status = if ($exitCode -eq 0) { "SUCCESS" } else { "FAILED (exit code $exitCode)" }

    # Generate summary
    $summary = @"
# Task Summary: $taskId

| Field | Value |
|-------|-------|
| **Status** | $status |
| **Description** | $description |
| **Command** | ``$command`` |
| **Started** | $($startTime.ToString("yyyy-MM-dd HH:mm:ss")) |
| **Finished** | $($endTime.ToString("yyyy-MM-dd HH:mm:ss")) |
| **Duration** | $($duration.ToString("hh\:mm\:ss")) |
| **Exit Code** | $exitCode |
| **Log Lines** | $lineCount |
| **Log File** | ``$($spec.log_file)`` |

"@

    if ($errorLines.Count -gt 0) {
        $summary += @"

## Errors Found

``````
$($errorLines -join "`n")
``````

"@
    }

    # Add last 20 lines of output as quick preview
    if ($lineCount -gt 0) {
        $previewLines = $lines | Select-Object -Last 20
        $summary += @"

## Output Preview (last 20 lines)

``````
$($previewLines -join "`n")
``````
"@
    }

    $summary | Out-File -FilePath $summaryFile -Encoding UTF8

    # Move spec to completed
    $completedDir = Join-Path $repoRoot "tasks\completed"
    if (-not (Test-Path $completedDir)) { New-Item -ItemType Directory -Path $completedDir -Force | Out-Null }
    $completedPath = Join-Path $completedDir (Split-Path -Leaf $SpecPath)
    Move-Item -Path $SpecPath -Destination $completedPath -Force

    # Print result
    Write-Host ""
    if ($exitCode -eq 0) {
        Write-Host "DONE: $taskId — $status" -ForegroundColor Green
    } else {
        Write-Host "DONE: $taskId — $status" -ForegroundColor Red
    }
    Write-Host "Summary: $summaryFile" -ForegroundColor Gray
    Write-Host "Full log: $logFile" -ForegroundColor Gray
    Write-Host ""
}

# Main execution
if ($All) {
    $activeDir = Join-Path $repoRoot "tasks\active"
    $specs = Get-ChildItem -Path $activeDir -Filter "*.json" -ErrorAction SilentlyContinue
    if ($specs.Count -eq 0) {
        Write-Host "No active tasks found in $activeDir" -ForegroundColor Yellow
        return
    }
    Write-Host "Found $($specs.Count) active task(s)" -ForegroundColor Cyan
    foreach ($spec in $specs) {
        Run-TaskSpec $spec.FullName
    }
}
elseif ($TaskFile) {
    $resolvedPath = Resolve-Path $TaskFile -ErrorAction SilentlyContinue
    if (-not $resolvedPath) {
        $resolvedPath = Join-Path $repoRoot $TaskFile
    }
    Run-TaskSpec $resolvedPath
}
else {
    Write-Host "Usage:" -ForegroundColor Yellow
    Write-Host "  .\run-task.ps1 -TaskFile tasks\active\my-task.json" -ForegroundColor Gray
    Write-Host "  .\run-task.ps1 -All" -ForegroundColor Gray
}
