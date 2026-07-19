# prune-empty-artwork-folders.ps1
# Purpose: Remove empty placeholder folders from the Dewey artwork directory
#          to reduce noise in the art index and resolver.
#
# Usage:
#   .\prune-empty-artwork-folders.ps1              # Dry run (preview only)
#   .\prune-empty-artwork-folders.ps1 -Execute     # Actually delete
#
# Safety: Dry-run by default. Only deletes folders with ZERO files.
#         Never touches folders containing even 1 file.
#         Fully reversible - LaunchBox re-scrape recreates the structure.

param(
    [switch]$Execute
)

$root = "W:\Arcade Assistant Master Build\Dewey Images Artwork for Arcade Assistant General Questions"
$logFile = Join-Path $PSScriptRoot "..\logs\prune-empty-folders-$(Get-Date -Format 'yyyy-MM-dd-HHmmss').log"

# Ensure log directory exists
$logDir = Split-Path $logFile -Parent
if (!(Test-Path $logDir)) { New-Item -ItemType Directory -Path $logDir -Force | Out-Null }

function Write-Log {
    param([string]$Message)
    $timestamp = Get-Date -Format "yyyy-MM-dd HH:mm:ss"
    $line = "[$timestamp] $Message"
    Write-Host $line
    Add-Content -Path $logFile -Value $line
}

if ($Execute) { $mode = "EXECUTE" } else { $mode = "DRY RUN" }
Write-Log "=========================================="
Write-Log "Dewey Artwork Folder Pruning - $mode"
Write-Log "Root: $root"
Write-Log "=========================================="

# --- Counters ---
$tier1Deleted = 0
$tier2Deleted = 0
$totalFoldersScanned = 0
$skippedHasFiles = 0

# =============================================
# TIER 1: Entirely empty platform folders
# These have ZERO files anywhere in their tree.
# Includes non-platform folders (Sounds, Themes, etc.)
# =============================================
Write-Log ""
Write-Log "--- TIER 1: Entirely Empty Platform Folders ---"

$platforms = Get-ChildItem $root -Directory
foreach ($platform in $platforms) {
    $fileCount = (Get-ChildItem $platform.FullName -File -Recurse -ErrorAction SilentlyContinue | Measure-Object).Count
    
    if ($fileCount -eq 0) {
        $subfolderCount = (Get-ChildItem $platform.FullName -Directory -Recurse -ErrorAction SilentlyContinue | Measure-Object).Count
        $msg = "[TIER 1] EMPTY PLATFORM: " + $platform.Name + " (" + $subfolderCount + " subfolders, 0 files)"
        Write-Log $msg
        
        if ($Execute) {
            Remove-Item $platform.FullName -Recurse -Force -ErrorAction SilentlyContinue
            Write-Log ("  DELETED: " + $platform.FullName)
        } else {
            Write-Log ("  Would delete: " + $platform.FullName)
        }
        $tier1Deleted++
    }
}

Write-Log ""
Write-Log "Tier 1 result: $tier1Deleted entirely empty platform folders"

# =============================================
# TIER 2: Empty media-type subfolders
# Within populated platforms, remove media-type
# folders that have ZERO files.
# =============================================
Write-Log ""
Write-Log "--- TIER 2: Empty Media-Type Subfolders ---"

$platforms = Get-ChildItem $root -Directory
foreach ($platform in $platforms) {
    # Skip platforms that were already identified as empty in Tier 1
    $platFileCount = (Get-ChildItem $platform.FullName -File -Recurse -ErrorAction SilentlyContinue | Measure-Object).Count
    if ($platFileCount -eq 0) { continue }
    
    $mediaTypeDirs = Get-ChildItem $platform.FullName -Directory -ErrorAction SilentlyContinue
    $platEmptyCount = 0
    
    foreach ($mediaDir in $mediaTypeDirs) {
        $totalFoldersScanned++
        $mediaFileCount = (Get-ChildItem $mediaDir.FullName -File -Recurse -ErrorAction SilentlyContinue | Measure-Object).Count
        
        if ($mediaFileCount -eq 0) {
            if ($Execute) {
                Remove-Item $mediaDir.FullName -Recurse -Force -ErrorAction SilentlyContinue
            }
            $tier2Deleted++
            $platEmptyCount++
        } else {
            $skippedHasFiles++
        }
    }
    
    if ($platEmptyCount -gt 0) {
        if ($Execute) { $action = "Deleted" } else { $action = "Would delete" }
        $kept = $mediaTypeDirs.Count - $platEmptyCount
        $msg = "[TIER 2] " + $platform.Name + ": " + $action + " " + $platEmptyCount + " empty media-type folders (kept " + $kept + " with art)"
        Write-Log $msg
    }
}

# =============================================
# SUMMARY
# =============================================
Write-Log ""
Write-Log "=========================================="
Write-Log "SUMMARY - $mode"
Write-Log "=========================================="
Write-Log "Tier 1 - Empty platform folders:     $tier1Deleted"
Write-Log "Tier 2 - Empty media-type folders:    $tier2Deleted"
$totalRemoved = $tier1Deleted + $tier2Deleted
Write-Log "Total folders removed/would remove:   $totalRemoved"
Write-Log "Folders kept (have files):            $skippedHasFiles"
Write-Log "=========================================="

if (!$Execute) {
    Write-Log ""
    Write-Log "This was a DRY RUN. No folders were deleted."
    Write-Log "To execute for real, run with -Execute flag."
}

Write-Log ""
Write-Log "Log saved to: $logFile"
