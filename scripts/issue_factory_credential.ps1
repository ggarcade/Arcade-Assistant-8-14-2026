Param(
  [Parameter(Mandatory = $true)][string]$SupabaseUrl,
  [Parameter(Mandatory = $true)][string]$CabinetName,
  [Parameter(Mandatory = $true)][string]$CabinetSerial,
  [string]$Version = 'unknown',
  [string]$Root = (Resolve-Path "$PSScriptRoot\..").Path
)

$ErrorActionPreference = 'Stop'
if (-not $env:SUPABASE_SERVICE_ROLE_KEY) {
  throw 'Run this command only at the secured factory station with SUPABASE_SERVICE_ROLE_KEY in process memory.'
}

$PythonExe = Join-Path $Root '.venv\Scripts\python.exe'
if (-not (Test-Path -LiteralPath $PythonExe)) { $PythonExe = 'python' }

& $PythonExe (Join-Path $Root 'scripts\factory_provision.py') issue `
  --supabase-url $SupabaseUrl `
  --name $CabinetName `
  --serial $CabinetSerial `
  --version $Version
if ($LASTEXITCODE -ne 0) { throw "Factory credential issuance failed with exit code $LASTEXITCODE" }
