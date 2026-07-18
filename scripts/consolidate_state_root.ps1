param(
    [string]$DriveRoot = $env:AA_DRIVE_ROOT,
    [string]$IdentityRoot = $env:AA_IDENTITY_ROOT,
    [switch]$Apply,
    [switch]$InstallJunction
)

$ErrorActionPreference = 'Stop'

if ([string]::IsNullOrWhiteSpace($DriveRoot)) {
    throw 'DriveRoot is required.'
}
if ([string]::IsNullOrWhiteSpace($IdentityRoot)) {
    throw 'IdentityRoot is required.'
}

$resolvedDrive = [System.IO.Path]::GetFullPath($DriveRoot).TrimEnd('\')
$resolvedIdentity = [System.IO.Path]::GetFullPath($IdentityRoot).TrimEnd('\')
$legacyRoot = [System.IO.Path]::GetFullPath((Join-Path $resolvedDrive '.aa')).TrimEnd('\')
$canonicalRoot = [System.IO.Path]::GetFullPath((Join-Path $resolvedIdentity '.aa')).TrimEnd('\')

if (-not $legacyRoot.StartsWith($resolvedDrive + '\', [System.StringComparison]::OrdinalIgnoreCase)) {
    throw "Legacy root escaped the configured drive: $legacyRoot"
}
if (-not $canonicalRoot.StartsWith($resolvedIdentity + '\', [System.StringComparison]::OrdinalIgnoreCase)) {
    throw "Canonical root escaped the identity root: $canonicalRoot"
}
if ($legacyRoot -eq $canonicalRoot) {
    throw 'Legacy and canonical roots are already identical.'
}

$stamp = Get-Date -Format 'yyyyMMdd-HHmmss'
$backupRoot = Join-Path $canonicalRoot "backups\state-root-migration\$stamp"
$python = Join-Path $resolvedIdentity '.venv\Scripts\python.exe'
if (-not (Test-Path -LiteralPath $python)) {
    throw "Python runtime not found: $python"
}

if ($Apply) {
    $listeningPorts = Get-NetTCPConnection -State Listen -ErrorAction SilentlyContinue |
        Where-Object { $_.LocalPort -in @(8000, 8787, 9123) }
    if ($listeningPorts) {
        throw 'Arcade Assistant is still running. Stop it with stop-aa.bat before applying the state migration.'
    }
}

$arguments = @(
    '-m', 'backend.services.state_root_migration',
    '--legacy-aa-root', $legacyRoot,
    '--canonical-aa-root', $canonicalRoot,
    '--backup-root', $backupRoot
)
if ($Apply) {
    $arguments += '--apply'
}

Push-Location $resolvedIdentity
try {
    & $python @arguments
    if ($LASTEXITCODE -ne 0) {
        throw "State migration exited with code $LASTEXITCODE"
    }
}
finally {
    Pop-Location
}

if ($Apply -and $InstallJunction) {
    $legacyItem = Get-Item -LiteralPath $legacyRoot -Force
    if ($legacyItem.LinkType -eq 'Junction') {
        Write-Output "Compatibility junction already installed: $legacyRoot"
        exit 0
    }

    $quarantineRoot = "$legacyRoot.legacy-$stamp"
    if (-not $quarantineRoot.StartsWith($resolvedDrive + '\', [System.StringComparison]::OrdinalIgnoreCase)) {
        throw "Quarantine root escaped the configured drive: $quarantineRoot"
    }
    if (Test-Path -LiteralPath $quarantineRoot) {
        throw "Quarantine target already exists: $quarantineRoot"
    }

    Move-Item -LiteralPath $legacyRoot -Destination $quarantineRoot
    New-Item -ItemType Junction -Path $legacyRoot -Target $canonicalRoot | Out-Null
    Write-Output "Legacy state quarantined at: $quarantineRoot"
    Write-Output "Compatibility junction installed: $legacyRoot -> $canonicalRoot"
}
