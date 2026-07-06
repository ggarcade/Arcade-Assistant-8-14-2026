Param(
  [string]$Root = (Resolve-Path "$PSScriptRoot\..\").Path,
  [string]$TaskName = 'ArcadeAssistantAutoStart'
)

$ErrorActionPreference = 'Stop'
# start-aa.bat is the canonical golden-drive launcher; the 8787 launcher is dev-only (finding Q2).
$launcher = Join-Path $Root 'start-aa.bat'
if (-not (Test-Path -LiteralPath $launcher)) {
  throw "Launcher not found: $launcher"
}

Write-Host "Installing auto-start scheduled task: $TaskName" -ForegroundColor Cyan

$action = New-ScheduledTaskAction -Execute 'cmd.exe' -Argument "/c cd /d `"$Root`" && `"$launcher`""
$trigger = New-ScheduledTaskTrigger -AtLogOn
$principal = New-ScheduledTaskPrincipal -UserId "$env:USERNAME" -RunLevel Highest
try { Unregister-ScheduledTask -TaskName $TaskName -Confirm:$false -ErrorAction SilentlyContinue } catch {}
Register-ScheduledTask -TaskName $TaskName -Action $action -Trigger $trigger -Principal $principal | Out-Null

Write-Host "Auto-start task installed. It will run at next logon." -ForegroundColor Green

