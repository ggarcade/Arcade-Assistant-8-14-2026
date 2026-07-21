Param(
  [string]$Root = (Resolve-Path "$PSScriptRoot\..").Path,
  [string]$DriveRoot,
  [string]$DeviceId,
  [string]$SupabaseUrl,
  [string]$PublishableKey,
  [string]$CabinetName = $env:COMPUTERNAME,
  [string]$CabinetSerial = ""
)

$ErrorActionPreference = 'Stop'

if ($env:SUPABASE_SERVICE_ROLE_KEY -or $env:SUPABASE_SERVICE_KEY) {
  throw 'Target provisioning refuses to run in a process containing a Supabase service-role key.'
}

if (-not $DriveRoot) {
  $DriveRoot = (Resolve-Path (Join-Path $Root '..')).Path
}
if (-not (Test-Path -LiteralPath $Root -PathType Container)) {
  throw "Repository root does not exist: $Root"
}
if (-not (Test-Path -LiteralPath $DriveRoot -PathType Container)) {
  throw "Cabinet drive root does not exist: $DriveRoot"
}

$EnvFile = Join-Path $Root '.env'
if (Test-Path -LiteralPath $EnvFile) {
  Get-Content -LiteralPath $EnvFile | ForEach-Object {
    $line = $_.Trim()
    if ($line -and -not $line.StartsWith('#') -and $line.Contains('=')) {
      $key, $value = $line.Split('=', 2)
      if ($key.Trim() -eq 'SUPABASE_URL' -and -not $SupabaseUrl) { $SupabaseUrl = $value.Trim() }
      if ($key.Trim() -in @('SUPABASE_PUBLISHABLE_KEY', 'SUPABASE_ANON_KEY') -and -not $PublishableKey) { $PublishableKey = $value.Trim() }
    }
  }
}

if (-not $DeviceId) { $DeviceId = Read-Host 'Factory-issued device UUID' }
if (-not $SupabaseUrl) { $SupabaseUrl = Read-Host 'Supabase URL' }
if (-not $PublishableKey) { $PublishableKey = Read-Host 'Supabase publishable key' }
if (-not $CabinetSerial) { $CabinetSerial = Read-Host 'Cabinet serial' }
$SecureToken = Read-Host 'Factory-issued device token' -AsSecureString

$PythonExe = Join-Path $Root '.venv\Scripts\python.exe'
if (-not (Test-Path -LiteralPath $PythonExe)) { $PythonExe = 'python' }
$Bstr = [IntPtr]::Zero
$PlainToken = $null

try {
  $Bstr = [Runtime.InteropServices.Marshal]::SecureStringToBSTR($SecureToken)
  $PlainToken = [Runtime.InteropServices.Marshal]::PtrToStringBSTR($Bstr)
  $PlainToken | & $PythonExe (Join-Path $Root 'scripts\factory_provision.py') install `
    --repo-root $Root `
    --drive-root $DriveRoot `
    --device-id $DeviceId `
    --supabase-url $SupabaseUrl `
    --publishable-key $PublishableKey `
    --name $CabinetName `
    --serial $CabinetSerial
  if ($LASTEXITCODE -ne 0) { throw "Cabinet provisioning failed with exit code $LASTEXITCODE" }
} finally {
  $PlainToken = $null
  $SecureToken = $null
  if ($Bstr -ne [IntPtr]::Zero) { [Runtime.InteropServices.Marshal]::ZeroFreeBSTR($Bstr) }
  try { Set-Clipboard -Value '' } catch { }
}

Write-Host 'Scoped cabinet credential verified.' -ForegroundColor Green
Write-Host 'Activate this cabinet LaunchBox and LEDBlinky licenses, then run:' -ForegroundColor Yellow
Write-Host "  python scripts\preflight_clone.py --root `"$DriveRoot`" --stage provisioned --seal-report <external-report.json>"
