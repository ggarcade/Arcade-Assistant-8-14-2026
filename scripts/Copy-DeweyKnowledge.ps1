#!/usr/bin/env pwsh
# Copy-DeweyKnowledge.ps1
# Copies media from R:\Arcade\Media\ and databases from R:\Arcade\Databases\
# into the Dewey knowledge folder following the Formation Specification.
#
# Usage:
#   .\Copy-DeweyKnowledge.ps1              # Full copy
#   .\Copy-DeweyKnowledge.ps1 -DryRun      # Preview only (no files copied)

param(
    [switch]$DryRun = $false
)

$ErrorActionPreference = 'Continue'

# === PATHS ===
$srcMedia = "R:\Arcade\Media"
$srcDatabases = "R:\Arcade\Databases"
$destRoot = "W:\Arcade Assistant Master Build\Dewey Images Artwork for Arcade Assistant General Questions"
$logFile = "W:\Arcade Assistant Master Build\dewey-copy-log.txt"
$manifestFile = "W:\Arcade Assistant Master Build\dewey-copy-manifest.json"

# === PLATFORM NAME MAP (HyperSpin → Dewey/LaunchBox) ===
$platformMap = @{
    'Mame'                       = 'Arcade'
    'Nintendo Gamecube'          = 'Nintendo GameCube'
    'Nintendo Gamecube Asia'     = 'Nintendo GameCube'
    'Bandai WonderSwan'          = 'WonderSwan'
    'Bandai WonderSwan Color'    = 'WonderSwan Color'
    'NEC Turbografx-16'          = 'NEC TurboGrafx-16'
    'NEC Turbografx-CD'          = 'NEC TurboGrafx-CD'
    'NEC PC Engine'              = 'NEC TurboGrafx-16'
    'NEC PC-Engine CD'           = 'NEC TurboGrafx-CD'
    'NEC PC Engine-CD'           = 'NEC TurboGrafx-CD'
    'Sony Playstation Asia'      = 'Sony Playstation'
    'Sony Playstation 2 Asia'    = 'Sony Playstation 2'
    'Sega Saturn Japan'          = 'Sega Saturn'
    'Sega Megadrive'             = 'Sega Genesis'
    'Sega Mega Drive'            = 'Sega Genesis'
    'Sega Mega-CD'               = 'Sega CD'
    'Nintendo Famicom'           = 'Nintendo Entertainment System'
    'Nintendo Super Famicom'     = 'Super Nintendo Entertainment System'
    'Sega Mark III'              = 'Sega Master System'
    'Xbox 360'                   = 'Microsoft Xbox 360'
    'Nintendo Pokimon Mini'      = 'Nintendo Pokemon Mini'
    'Panasonic 3D0'              = 'Panasonic 3DO'
    'Sharp x68000'               = 'Sharp X68000'
    'Sega S-TV'                  = 'Sega ST-V'
    'Nintendo 64 Import'         = 'Nintendo 64'
    'Nintendo 64 DD'             = 'Nintendo 64 DD'
    'Sega Dreamcast Import'      = 'Sega Dreamcast'
    'Sega Dreamcast Japan'       = 'Sega Dreamcast'
    'Sega Dreamcast Indies'      = 'Sega Dreamcast'
    'Nintendo Super Game Boy'    = 'Nintendo Super Game Boy'
    'Nintendo Entertainment System Hacks' = 'Nintendo Entertainment System'
    'Nintendo Entertainment System Imports' = 'Nintendo Entertainment System'
    'Super Nintendo Entertainment System Hacks' = 'Super Nintendo Entertainment System'
}

# === DIRECTORIES TO SKIP (not game platforms) ===
$skipDirs = @(
    'AAE','cache','CAVE','CoinOPS-Basic Arcade Build','Config',
    'Doujin Games','Emulators','Homebrew Mame',
    'MUGEN','Netflix','Plex','XBMC','RocketLauncher','Run N Gun',
    'Scripts','Settings','Tools','Slots','Swappers','Xpadder','Zinc',
    'wmc','PC Fighting Games','Technos','PopCap','Shmup wheel',
    'XNA','Win3xO','WoW Action Max','Shmup wheel',
    # Curated sub-collections that duplicate content
    'Midway Classics','Namco Classics','Sega Classics','Taito Classics',
    'Williams Classics','SNK Classics','Technos Classics','Tecmo Classics',
    'Toaplan Classics','Retro Gamer Collection',
    # Game-specific collections
    'Mortal Kombat Kollection','Sonic Collection','Pokemon Collection',
    'Super Mario Collection','Streetfighter Collection','Tekken Collection',
    'TMNT Collection','Resident Evil Collection','Star Wars Collection',
    'Star Trek Collection','Rayman Collection','Need for Speed Collection',
    'Raiden Collection','Samurai Shodown Collection','Shining Force Collection',
    'Silent Hill Collection','Simpsons Collection','Treasure Collection',
    'WWF Collection','World Heroes collection',
    'The King of Fighters Collection','Pac Man Collection',
    'Pacman Championship Edition DX','PacMAME','MiSFiT MAME',
    # Hardware-specific
    'Namco System 22','NESiCAxLive','PCLauncher',
    'Pinball Arcade','Pinball FX2','Pinball FX3',
    'Pioneer Palcom Laserdisc','Visual Pinball',
    'Sammy Seta Visco SSV','SEIBU SPI','Seibu Kaihatsu',
    'Sega Ring','Sega System 18','Sega X Board','Sega Y Board',
    'PolyGame Master','Psikyo','Taito G-Net',
    # Duplicates with different names
    'Sega Ages','Sega Mega-CD',
    'SNK Neo Geo','SNK Neo Geo MVS',  # These are basically MAME/Arcade
    'Tecknoparrot',  # Duplicate of teknoparrot
    'Nintendo Classics',
    # Generic/meta
    'Steam','Swapper','Trackball Games','Shotgun Games',
    'Triforce','Windows Games','Windows Media Center',
    'RCA Studio II','Sega Pico','Sony Pocketstation',
    'Touhou','Touhou Project',
    'Nintendo 3DS',  # No ROMs on R: for this
    'Casio PV-1000','Amstrad GX4000'  # Very niche, likely empty media
)

# === IMAGE TYPE MAP (HyperSpin → Dewey) ===
$imageTypeMap = @{
    'Wheel'       = 'Clear Logo'
    'Artwork1'    = 'Screenshot - Gameplay'
    'Artwork2'    = 'Box - Front'
    'Artwork3'    = 'Box - Front'
    'Backgrounds' = 'Fanart - Background'
}

# Artwork4 mapping differs per platform type
$arcadePlatforms = @('Arcade')  # Platforms where Artwork4 = Marquee

# Types to skip entirely
$skipImageTypes = @('Themes','Sound','Wheel Sounds','Letters','Special','Genre','Particle','Other')

# Junk file patterns
$junkPatterns = @('*.DS_Store','._*','Thumbs.db','desktop.ini','*.db','*.ini')

# === COUNTERS ===
$stats = @{
    PlatformsProcessed = 0
    PlatformsCreated = 0
    FilesCopied = 0
    FilesSkipped = 0
    BytesCopied = 0
    Errors = 0
}

# === LOGGING ===
function Log($msg) {
    $ts = Get-Date -Format "HH:mm:ss"
    $line = "[$ts] $msg"
    Write-Host $line
    if (-not $DryRun) {
        $line | Add-Content $logFile -Encoding UTF8
    }
}

# === SAFE FILENAME ===
function Get-SafeFileName($baseName) {
    # Replace colons and forward slashes with underscores
    $safe = $baseName -replace ':', '_' -replace '/', '_'
    return $safe
}

# === GET NEXT NUMBER ===
function Get-NextNumber($destFolder, $baseName, $ext) {
    $num = 1
    while ($true) {
        $candidate = "{0}-{1:D2}{2}" -f $baseName, $num, $ext
        $candidatePath = Join-Path $destFolder $candidate
        if (-not (Test-Path $candidatePath)) {
            return $num
        }
        $num++
        if ($num -gt 99) { return $num }  # Safety limit
    }
}

# === MAIN ===
$startTime = Get-Date
Log "========================================="
Log "DEWEY KNOWLEDGE COPY - $(if($DryRun){'DRY RUN'}else{'LIVE'})"
Log "Source: $srcMedia"
Log "Destination: $destRoot"
Log "========================================="

# Get all platform directories in R:\Arcade\Media
$mediaPlatforms = Get-ChildItem $srcMedia -Directory -ErrorAction SilentlyContinue

Log "Found $($mediaPlatforms.Count) platform directories in source"

foreach ($srcPlatform in $mediaPlatforms) {
    $hsName = $srcPlatform.Name  # HyperSpin name
    
    # Skip non-platform directories
    if ($skipDirs -contains $hsName) {
        Log "SKIP: $hsName (non-platform directory)"
        continue
    }
    
    # Map to Dewey name
    $deweyName = if ($platformMap.ContainsKey($hsName)) { $platformMap[$hsName] } else { $hsName }
    
    $stats.PlatformsProcessed++
    Log ""
    Log "--- Platform $($stats.PlatformsProcessed): $hsName -> $deweyName ---"
    
    # Create destination platform folder if needed
    $destPlatform = Join-Path $destRoot $deweyName
    if (-not (Test-Path $destPlatform)) {
        if (-not $DryRun) {
            New-Item -Path $destPlatform -ItemType Directory -Force | Out-Null
        }
        $stats.PlatformsCreated++
        Log "  CREATED platform folder: $deweyName"
    }
    
    # Process each image type subfolder
    # HyperSpin structure: {Platform}\Images\{Type}\ and {Platform}\Video\
    
    # --- IMAGES ---
    $imagesPath = Join-Path $srcPlatform.FullName "Images"
    if (Test-Path $imagesPath) {
        $imageTypes = Get-ChildItem $imagesPath -Directory -ErrorAction SilentlyContinue
        foreach ($imgType in $imageTypes) {
            $hsType = $imgType.Name
            
            # Skip types we don't need
            if ($skipImageTypes -contains $hsType) {
                continue
            }
            
            # Map to Dewey image type
            if ($imageTypeMap.ContainsKey($hsType)) {
                $deweyType = $imageTypeMap[$hsType]
            } elseif ($hsType -eq 'Artwork4') {
                # MAME/Arcade: Artwork4 = Marquee; Consoles: Artwork4 = Title Screen
                if ($arcadePlatforms -contains $deweyName) {
                    $deweyType = 'Arcade - Marquee'
                } else {
                    $deweyType = 'Screenshot - Game Title'
                }
            } else {
                Log "  WARN: Unknown image type '$hsType' - skipping"
                continue
            }
            
            # Create destination image type folder
            $destTypeFolder = Join-Path $destPlatform $deweyType
            if (-not (Test-Path $destTypeFolder)) {
                if (-not $DryRun) {
                    New-Item -Path $destTypeFolder -ItemType Directory -Force | Out-Null
                }
            }
            
            # Copy files
            $files = Get-ChildItem $imgType.FullName -File -ErrorAction SilentlyContinue |
                     Where-Object { 
                         $dominated = $false
                         foreach ($pattern in $junkPatterns) {
                             if ($_.Name -like $pattern) { $dominated = $true; break }
                         }
                         -not $dominated -and $_.Extension -in @('.png','.jpg','.jpeg','.gif')
                     }
            
            $typeCount = 0
            foreach ($file in $files) {
                $baseName = Get-SafeFileName $file.BaseName
                $ext = $file.Extension.ToLower()
                
                # Get next available number
                $num = Get-NextNumber $destTypeFolder $baseName $ext
                $newName = "{0}-{1:D2}{2}" -f $baseName, $num, $ext
                $destFile = Join-Path $destTypeFolder $newName
                
                if (-not $DryRun) {
                    try {
                        Copy-Item $file.FullName $destFile -ErrorAction Stop
                        $stats.FilesCopied++
                        $stats.BytesCopied += $file.Length
                        $typeCount++
                    } catch {
                        Log "  ERROR copying $($file.Name): $_"
                        $stats.Errors++
                    }
                } else {
                    $stats.FilesCopied++
                    $stats.BytesCopied += $file.Length
                    $typeCount++
                }
            }
            
            if ($typeCount -gt 0) {
                Log "  $hsType -> $deweyType : $typeCount files"
            }
        }
    }
    
    # --- VIDEO ---
    $videoPath = Join-Path $srcPlatform.FullName "Video"
    if (Test-Path $videoPath) {
        $destVideoFolder = Join-Path $destPlatform "Video - Snap"
        if (-not (Test-Path $destVideoFolder)) {
            if (-not $DryRun) {
                New-Item -Path $destVideoFolder -ItemType Directory -Force | Out-Null
            }
        }
        
        $videos = Get-ChildItem $videoPath -File -ErrorAction SilentlyContinue |
                  Where-Object { $_.Extension -in @('.mp4','.avi','.flv','.wmv','.mkv') }
        
        $vidCount = 0
        foreach ($video in $videos) {
            $baseName = Get-SafeFileName $video.BaseName
            $ext = $video.Extension.ToLower()
            $num = Get-NextNumber $destVideoFolder $baseName $ext
            $newName = "{0}-{1:D2}{2}" -f $baseName, $num, $ext
            $destFile = Join-Path $destVideoFolder $newName
            
            if (-not $DryRun) {
                try {
                    Copy-Item $video.FullName $destFile -ErrorAction Stop
                    $stats.FilesCopied++
                    $stats.BytesCopied += $video.Length
                    $vidCount++
                } catch {
                    Log "  ERROR copying video $($video.Name): $_"
                    $stats.Errors++
                }
            } else {
                $stats.FilesCopied++
                $stats.BytesCopied += $video.Length
                $vidCount++
            }
        }
        
        if ($vidCount -gt 0) {
            Log "  Video -> Video - Snap : $vidCount files"
        }
    }
    
    # Progress report every 10 platforms
    if ($stats.PlatformsProcessed % 10 -eq 0) {
        $elapsed = (Get-Date) - $startTime
        $copiedGB = [math]::Round($stats.BytesCopied / 1GB, 1)
        Log ""
        Log "=== PROGRESS: $($stats.PlatformsProcessed) platforms | $($stats.FilesCopied) files | $copiedGB GB | $([math]::Round($elapsed.TotalMinutes,0)) min ==="
        Log ""
    }
}

# === DATABASES ===
Log ""
Log "--- Copying Database XMLs ---"
$dbDest = Join-Path $destRoot "databases"
if (-not (Test-Path $dbDest)) {
    if (-not $DryRun) {
        New-Item -Path $dbDest -ItemType Directory -Force | Out-Null
    }
}

$dbFiles = Get-ChildItem $srcDatabases -Recurse -File -Filter "*.xml" -ErrorAction SilentlyContinue
$dbCount = 0
foreach ($dbFile in $dbFiles) {
    $destFile = Join-Path $dbDest $dbFile.Name
    if (-not (Test-Path $destFile)) {
        if (-not $DryRun) {
            try {
                Copy-Item $dbFile.FullName $destFile -ErrorAction Stop
                $dbCount++
            } catch {
                Log "  ERROR copying DB $($dbFile.Name): $_"
            }
        } else {
            $dbCount++
        }
    }
}
Log "  Copied $dbCount database XML files"

# === FINAL REPORT ===
$elapsed = (Get-Date) - $startTime
$copiedGB = [math]::Round($stats.BytesCopied / 1GB, 1)

Log ""
Log "========================================="
Log "DEWEY KNOWLEDGE COPY - COMPLETE"
Log "========================================="
Log "Mode:               $(if($DryRun){'DRY RUN (nothing copied)'}else{'LIVE'})"
Log "Duration:           $([math]::Round($elapsed.TotalMinutes,0)) minutes"
Log "Platforms processed: $($stats.PlatformsProcessed)"
Log "Platforms created:   $($stats.PlatformsCreated)"
Log "Files copied:        $($stats.FilesCopied)"
Log "Data copied:         $copiedGB GB"
Log "Errors:              $($stats.Errors)"
Log "========================================="

# Save manifest
if (-not $DryRun) {
    $manifest = @{
        completed = (Get-Date -Format "yyyy-MM-dd HH:mm:ss")
        duration_minutes = [math]::Round($elapsed.TotalMinutes, 0)
        platforms_processed = $stats.PlatformsProcessed
        platforms_created = $stats.PlatformsCreated
        files_copied = $stats.FilesCopied
        data_copied_gb = $copiedGB
        errors = $stats.Errors
    }
    $manifest | ConvertTo-Json | Set-Content $manifestFile -Encoding UTF8
    Log "Manifest saved to: $manifestFile"
}
