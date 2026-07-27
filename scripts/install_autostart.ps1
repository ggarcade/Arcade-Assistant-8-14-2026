Param(
  [string]$Root = (Resolve-Path "$PSScriptRoot\..\").Path,
  [string]$TaskName = 'ArcadeAssistantAutoStart'
)

$ErrorActionPreference = 'Stop'
$launcher = Join-Path $Root 'start-aa.bat'
if (-not (Test-Path -LiteralPath $launcher)) {
  throw "Launcher not found: $launcher"
}

Write-Host "Installing auto-start scheduled task: $TaskName" -ForegroundColor Cyan

$action = New-ScheduledTaskAction -Execute 'cmd.exe' -Argument "/c call `"$launcher`"" -WorkingDirectory $Root
$trigger = New-ScheduledTaskTrigger -AtLogOn
$principal = New-ScheduledTaskPrincipal -UserId "$env:USERNAME" -RunLevel Highest
$runKey = 'HKCU:\Software\Microsoft\Windows\CurrentVersion\Run'
$runCommand = "cmd.exe /d /c call `"$launcher`""
$expectedTaskArguments = "/c call `"$launcher`""
try {
  Register-ScheduledTask -TaskName $TaskName -Action $action -Trigger $trigger -Principal $principal -Force | Out-Null
  Remove-ItemProperty -Path $runKey -Name $TaskName -ErrorAction SilentlyContinue
  Write-Host "Auto-start task installed. It will run at next logon." -ForegroundColor Green
} catch {
  if ($_.Exception.Message -notmatch 'Access is denied') {
    throw
  }

  $existingTask = Get-ScheduledTask -TaskName $TaskName -ErrorAction SilentlyContinue
  $existingAction = @($existingTask.Actions) | Select-Object -First 1
  $existingWorkingDirectory = if ($existingAction) {
    try { [IO.Path]::GetFullPath([string]$existingAction.WorkingDirectory).TrimEnd('\') } catch { '' }
  } else {
    ''
  }
  $expectedWorkingDirectory = [IO.Path]::GetFullPath($Root).TrimEnd('\')
  $taskMatches = $existingAction `
    -and ([IO.Path]::GetFileName([string]$existingAction.Execute) -ieq 'cmd.exe') `
    -and ([string]$existingAction.Arguments -ieq $expectedTaskArguments) `
    -and ($existingWorkingDirectory -ieq $expectedWorkingDirectory)
  if ($taskMatches) {
    Remove-ItemProperty -Path $runKey -Name $TaskName -ErrorAction SilentlyContinue
    Write-Host "The existing administrator-owned task already targets the current production launcher." -ForegroundColor Green
    return
  }

  New-Item -Path $runKey -Force | Out-Null
  New-ItemProperty -Path $runKey -Name $TaskName -Value $runCommand -PropertyType String -Force | Out-Null
  Write-Warning "The administrator-owned scheduled task could not be updated. Installed the current-user logon launcher instead."
}
