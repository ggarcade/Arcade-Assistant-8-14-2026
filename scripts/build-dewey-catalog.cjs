/**
 * build-dewey-catalog.cjs
 *
 * Builds Dewey's quarantined XML catalog by:
 *   1. Reading LaunchBox platform XMLs (READ ONLY — never modified)
 *   2. Scanning the Dewey artwork folder for matching image files
 *   3. Cross-referencing games with artwork
 *   4. Writing dewey_catalog.xml into the Dewey artwork folder root
 *
 * Run:  node scripts/build-dewey-catalog.cjs
 *
 * This file is Dewey's own — completely decoupled from LaunchBox.
 * LaunchBox continues to work independently.
 */

const fs = require('fs');
const path = require('path');

// ─── Configuration ───────────────────────────────────────────────────────────

const LAUNCHBOX_PLATFORMS_DIR = process.env.LAUNCHBOX_PLATFORMS_DIR
  || 'W:\\Arcade Assistant Master Build\\LaunchBox\\Data\\Platforms';

const DEWEY_ART_ROOT = process.env.DEWEY_ART_ROOT
  || 'W:\\Arcade Assistant Master Build\\Dewey Images Artwork for Arcade Assistant General Questions';

const OUTPUT_XML = path.join(DEWEY_ART_ROOT, 'dewey_catalog.xml');
const OUTPUT_JSON = path.join(__dirname, '..', 'gateway', 'data', 'dewey_art_index.json');

// Artwork folder name → XML image element name
const IMAGE_TYPE_MAP = {
  'Arcade - Cabinet':               'CabinetImage',
  'Arcade - Marquee':               'MarqueeImage',
  'Arcade - Control Panel':         'ControlPanelImage',
  'Arcade - Circuit Board':         'CircuitBoardImage',
  'Arcade - Controls Information':  'ControlsInfoImage',
  'Clear Logo':                     'ClearLogoImage',
  'Box - Front':                    'BoxFrontImage',
  'Box - Front - Reconstructed':    'BoxFrontReconstructedImage',
  'Box - Back':                     'BoxBackImage',
  'Box - 3D':                       'Box3DImage',
  'Box - Full':                     'BoxFullImage',
  'Cart - Front':                   'CartFrontImage',
  'Cart - 3D':                      'Cart3DImage',
  'Screenshot - Gameplay':          'ScreenshotImage',
  'Screenshot - Game Title':        'ScreenshotTitleImage',
  'Screenshot - Game Select':       'ScreenshotSelectImage',
  'Screenshot - Game Over':         'ScreenshotGameOverImage',
  'Screenshot - High Scores':       'ScreenshotHighScoresImage',
  'Advertisement Flyer - Front':    'FlyerFrontImage',
  'Advertisement Flyer - Back':     'FlyerBackImage',
  'Fanart - Background':            'FanartImage',
  'Fanart - Box - Front':           'FanartBoxImage',
  'Banner':                         'BannerImage',
  'Disc':                           'DiscImage',
};

// Reverse mapping for JSON index (compact keys)
const IMAGE_TYPE_COMPACT = {
  'CabinetImage':                  'cabinet',
  'MarqueeImage':                  'marquee',
  'ControlPanelImage':             'control_panel',
  'CircuitBoardImage':             'circuit_board',
  'ControlsInfoImage':             'controls_info',
  'ClearLogoImage':                'clear_logo',
  'BoxFrontImage':                 'box_front',
  'BoxFrontReconstructedImage':    'box_front',
  'BoxBackImage':                  'box_back',
  'Box3DImage':                    'box_3d',
  'BoxFullImage':                  'box_full',
  'CartFrontImage':                'cart_front',
  'Cart3DImage':                   'cart_3d',
  'ScreenshotImage':               'screenshot',
  'ScreenshotTitleImage':          'screenshot_title',
  'ScreenshotSelectImage':         'screenshot_select',
  'ScreenshotGameOverImage':       'screenshot_gameover',
  'ScreenshotHighScoresImage':     'screenshot_hiscore',
  'FlyerFrontImage':               'flyer_front',
  'FlyerBackImage':                'flyer_back',
  'FanartImage':                   'fanart',
  'FanartBoxImage':                'fanart_box',
  'BannerImage':                   'banner',
  'DiscImage':                     'disc',
};

const IMAGE_EXTENSIONS = new Set(['.png', '.jpg', '.jpeg', '.gif', '.bmp', '.webp']);

const SKIP_DIRS = new Set([
  'Cache-BB', 'Cache-LB', 'Media Packs', 'Platform Categories',
  'Platform Icons', 'Platforms', 'Playlists'
]);

// Fields to extract from LaunchBox XML
const LB_FIELDS = [
  'Title', 'DatabaseID', 'Platform', 'Developer', 'Publisher', 'Genre',
  'ReleaseDate', 'Series', 'Version', 'PlayMode', 'CloneOf', 'Notes',
  'Source', 'MaxPlayers', 'CommunityStarRating', 'CommunityStarRatingTotalVotes',
  'VideoUrl', 'WikipediaURL', 'Status'
];

// ─── XML Parsing (regex-based, no dependencies) ─────────────────────────────

/**
 * Extract all <Game>...</Game> blocks from a LaunchBox XML file
 * and parse their child elements into plain objects.
 */
function parseLaunchBoxXml(filePath) {
  const content = fs.readFileSync(filePath, 'utf-8');
  const games = [];

  // Match each <Game>...</Game> block
  const gameBlockRegex = /<Game>([\s\S]*?)<\/Game>/g;
  let match;

  while ((match = gameBlockRegex.exec(content)) !== null) {
    const block = match[1];
    const game = {};

    for (const field of LB_FIELDS) {
      const fieldRegex = new RegExp(`<${field}>([\\s\\S]*?)<\\/${field}>`);
      const fieldMatch = block.match(fieldRegex);
      if (fieldMatch) {
        game[field] = fieldMatch[1].trim();
      }
    }

    // Only include games that have a title
    if (game.Title) {
      games.push(game);
    }
  }

  return games;
}

// ─── Artwork Scanner ─────────────────────────────────────────────────────────

/**
 * Extract game title from a filename like "Ms. Pac-Man-01.png" → "Ms. Pac-Man"
 */
function extractTitle(filename) {
  const stem = path.parse(filename).name;
  const match = stem.match(/^(.+)-(\d{1,2})$/);
  return match ? match[1].trim() : stem.trim();
}

/**
 * Scan the Dewey artwork folder and build a map of:
 *   compositeKey → { images: { ImageType: [relativePaths] } }
 *
 * compositeKey = "lowercased title|platform"
 */
function scanArtwork() {
  console.log(`[Catalog] Scanning artwork: ${DEWEY_ART_ROOT}`);
  const artMap = {}; // "title|platform" → { images }
  let totalImages = 0;

  const platformDirs = fs.readdirSync(DEWEY_ART_ROOT, { withFileTypes: true })
    .filter(d => d.isDirectory())
    .filter(d => !SKIP_DIRS.has(d.name));

  for (const platformDir of platformDirs) {
    const platformName = platformDir.name;
    const platformPath = path.join(DEWEY_ART_ROOT, platformName);

    const typeDirs = fs.readdirSync(platformPath, { withFileTypes: true })
      .filter(d => d.isDirectory());

    for (const typeDir of typeDirs) {
      const folderName = typeDir.name;
      const imageTypeXml = IMAGE_TYPE_MAP[folderName];
      if (!imageTypeXml) continue;

      const typePath = path.join(platformPath, folderName);

      const scanDir = (dirPath) => {
        let entries;
        try { entries = fs.readdirSync(dirPath, { withFileTypes: true }); }
        catch { return; }

        for (const entry of entries) {
          if (entry.isDirectory()) {
            scanDir(path.join(dirPath, entry.name));
            continue;
          }
          if (!entry.isFile()) continue;
          const ext = path.extname(entry.name).toLowerCase();
          if (!IMAGE_EXTENSIONS.has(ext)) continue;

          const title = extractTitle(entry.name);
          const key = `${title.toLowerCase()}|${platformName.toLowerCase()}`;

          const relativePath = path.relative(DEWEY_ART_ROOT, path.join(dirPath, entry.name))
            .replace(/\\/g, '/');

          if (!artMap[key]) {
            artMap[key] = { title, platform: platformName, images: {} };
          }

          if (!artMap[key].images[imageTypeXml]) {
            artMap[key].images[imageTypeXml] = [];
          }
          artMap[key].images[imageTypeXml].push(relativePath);
          totalImages++;
        }
      };

      scanDir(typePath);
    }
  }

  // Sort image arrays
  for (const entry of Object.values(artMap)) {
    for (const type of Object.keys(entry.images)) {
      entry.images[type].sort();
    }
  }

  console.log(`[Catalog] Artwork scan complete: ${Object.keys(artMap).length} entries, ${totalImages} images`);
  return { artMap, totalImages };
}

// ─── XML Escaping ────────────────────────────────────────────────────────────

function escapeXml(str) {
  if (!str) return '';
  return str
    .replace(/&/g, '&amp;')
    .replace(/</g, '&lt;')
    .replace(/>/g, '&gt;')
    .replace(/"/g, '&quot;')
    .replace(/'/g, '&apos;');
}

// ─── Main Builder ────────────────────────────────────────────────────────────

function buildCatalog() {
  console.log('='.repeat(70));
  console.log('  DEWEY CATALOG BUILDER v2');
  console.log('  Quarantined XML — LaunchBox is READ ONLY');
  console.log('='.repeat(70));
  console.log();

  // ── Step 1: Read LaunchBox XMLs ──────────────────────────────────────────
  console.log('[Step 1] Reading LaunchBox platform XMLs (read-only)...');

  if (!fs.existsSync(LAUNCHBOX_PLATFORMS_DIR)) {
    console.error(`ERROR: LaunchBox platforms directory not found: ${LAUNCHBOX_PLATFORMS_DIR}`);
    process.exit(1);
  }

  const xmlFiles = fs.readdirSync(LAUNCHBOX_PLATFORMS_DIR)
    .filter(f => f.endsWith('.xml'));

  console.log(`  Found ${xmlFiles.length} platform XML files`);

  // Parse all games from all platform XMLs
  // Key by "lowercased title|lowercased platform" for cross-referencing
  const lbGames = new Map(); // compositeKey → game object
  const seriesMap = new Map(); // series name → [compositeKeys]

  for (const xmlFile of xmlFiles) {
    const filePath = path.join(LAUNCHBOX_PLATFORMS_DIR, xmlFile);
    const games = parseLaunchBoxXml(filePath);

    // Normalize platform name: "Arcade MAME" → "Arcade"
    // The Dewey artwork folder uses "Arcade", not "Arcade MAME"
    const xmlPlatform = path.parse(xmlFile).name;

    console.log(`  [${xmlPlatform}] ${games.length} games`);

    for (const game of games) {
      // Map LaunchBox platform names to Dewey artwork folder names
      let artPlatform = xmlPlatform;
      if (xmlPlatform === 'Arcade MAME') artPlatform = 'Arcade';
      if (xmlPlatform === 'MAME Gun Games') artPlatform = 'Arcade';

      const key = `${game.Title.toLowerCase()}|${artPlatform.toLowerCase()}`;

      // If duplicate, prefer the one with more metadata
      if (lbGames.has(key)) {
        const existing = lbGames.get(key);
        const existingScore = (existing.Notes ? 1 : 0) + (existing.DatabaseID ? 1 : 0);
        const newScore = (game.Notes ? 1 : 0) + (game.DatabaseID ? 1 : 0);
        if (newScore <= existingScore) continue;
      }

      game._artPlatform = artPlatform;
      lbGames.set(key, game);

      // Build series index
      if (game.Series && game.Series.trim()) {
        const series = game.Series.trim();
        if (!seriesMap.has(series)) seriesMap.set(series, []);
        seriesMap.get(series).push(key);
      }
    }
  }

  console.log(`  Total LaunchBox games parsed: ${lbGames.size}`);
  console.log(`  Series groups: ${seriesMap.size}`);
  console.log();

  // ── Step 2: Scan Dewey Artwork Folder ────────────────────────────────────
  console.log('[Step 2] Scanning Dewey artwork folder...');
  const { artMap, totalImages } = scanArtwork();
  console.log();

  // ── Step 3: Cross-Reference ──────────────────────────────────────────────
  console.log('[Step 3] Cross-referencing LaunchBox metadata with artwork...');

  const catalog = [];       // final catalog entries
  let matchedCount = 0;
  let artOnlyCount = 0;
  let metaOnlyCount = 0;

  // First: process all entries that have BOTH metadata and artwork
  const processedKeys = new Set();

  for (const [key, lbGame] of lbGames.entries()) {
    const artEntry = artMap[key];
    const entry = {
      // Core metadata from LaunchBox
      Title: lbGame.Title,
      Platform: lbGame._artPlatform,
      DatabaseID: lbGame.DatabaseID || '',
      Developer: lbGame.Developer || '',
      Publisher: lbGame.Publisher || '',
      Genre: lbGame.Genre || '',
      ReleaseDate: lbGame.ReleaseDate || '',
      Series: lbGame.Series || '',
      Version: lbGame.Version || '',
      PlayMode: lbGame.PlayMode || '',
      MaxPlayers: lbGame.MaxPlayers || '',
      CloneOf: lbGame.CloneOf || '',
      Notes: lbGame.Notes || '',
      Source: lbGame.Source || '',
      CommunityRating: lbGame.CommunityStarRating || '',
      CommunityVotes: lbGame.CommunityStarRatingTotalVotes || '',
      VideoUrl: lbGame.VideoUrl || '',
      WikipediaURL: lbGame.WikipediaURL || '',
      Status: lbGame.Status || '',
      // Artwork paths (empty if no matching artwork found)
      images: artEntry ? artEntry.images : {},
      hasArtwork: !!artEntry,
      // Enhanced fields (empty in v1, ready for AI enrichment)
      InputType: '',
      JoystickDirections: '',
      ButtonCount: '',
      CabinetType: '',
      MonitorOrientation: '',
      DeweyNotes: '',
      PersonalLore: '',
      CollectorTips: '',
      FamilyFriendly: '',
      ArcadeConnection: '',
    };

    catalog.push(entry);
    processedKeys.add(key);

    if (artEntry) matchedCount++;
    else metaOnlyCount++;
  }

  // Second: add artwork-only entries (images exist but no LaunchBox metadata)
  for (const [key, artEntry] of Object.entries(artMap)) {
    if (processedKeys.has(key)) continue;

    catalog.push({
      Title: artEntry.title,
      Platform: artEntry.platform,
      DatabaseID: '',
      Developer: '',
      Publisher: '',
      Genre: '',
      ReleaseDate: '',
      Series: '',
      Version: '',
      PlayMode: '',
      MaxPlayers: '',
      CloneOf: '',
      Notes: '',
      Source: '',
      CommunityRating: '',
      CommunityVotes: '',
      VideoUrl: '',
      WikipediaURL: '',
      Status: '',
      images: artEntry.images,
      hasArtwork: true,
      InputType: '',
      JoystickDirections: '',
      ButtonCount: '',
      CabinetType: '',
      MonitorOrientation: '',
      DeweyNotes: '',
      PersonalLore: '',
      CollectorTips: '',
      FamilyFriendly: '',
      ArcadeConnection: '',
    });

    artOnlyCount++;
  }

  // Sort catalog by title then platform
  catalog.sort((a, b) => {
    const titleCmp = a.Title.toLowerCase().localeCompare(b.Title.toLowerCase());
    return titleCmp !== 0 ? titleCmp : a.Platform.localeCompare(b.Platform);
  });

  console.log(`  Matched (metadata + artwork): ${matchedCount}`);
  console.log(`  Metadata only (no artwork):   ${metaOnlyCount}`);
  console.log(`  Artwork only (no metadata):   ${artOnlyCount}`);
  console.log(`  Total catalog entries:         ${catalog.length}`);
  console.log();

  // ── Step 4: Write XML Catalog ────────────────────────────────────────────
  console.log('[Step 4] Writing dewey_catalog.xml...');

  const xmlLines = [];
  xmlLines.push('<?xml version="1.0" encoding="utf-8" standalone="yes"?>');
  xmlLines.push('<!-- ============================================================ -->');
  xmlLines.push('<!-- DEWEY CATALOG — Quarantined XML for Arcade Assistant         -->');
  xmlLines.push('<!-- This file is auto-generated. DO NOT edit LaunchBox files.     -->');
  xmlLines.push(`<!-- Generated: ${new Date().toISOString()}                        -->`);
  xmlLines.push('<!-- ============================================================ -->');
  xmlLines.push('<DeweyCatalog>');

  // Metadata block
  xmlLines.push('  <Metadata>');
  xmlLines.push(`    <GeneratedAt>${new Date().toISOString()}</GeneratedAt>`);
  xmlLines.push(`    <Version>2</Version>`);
  xmlLines.push(`    <TotalGames>${catalog.length}</TotalGames>`);
  xmlLines.push(`    <TotalImages>${totalImages}</TotalImages>`);
  xmlLines.push(`    <GamesWithArtwork>${matchedCount + artOnlyCount}</GamesWithArtwork>`);
  xmlLines.push(`    <GamesWithMetadata>${matchedCount + metaOnlyCount}</GamesWithMetadata>`);
  xmlLines.push(`    <SeriesCount>${seriesMap.size}</SeriesCount>`);
  xmlLines.push(`    <ArtworkRoot>${escapeXml(DEWEY_ART_ROOT)}</ArtworkRoot>`);
  xmlLines.push('  </Metadata>');
  xmlLines.push('');

  // Game entries
  for (const entry of catalog) {
    xmlLines.push('  <Game>');

    // Core metadata
    xmlLines.push(`    <Title>${escapeXml(entry.Title)}</Title>`);
    xmlLines.push(`    <Platform>${escapeXml(entry.Platform)}</Platform>`);
    xmlLines.push(`    <DatabaseID>${escapeXml(entry.DatabaseID)}</DatabaseID>`);
    xmlLines.push(`    <Developer>${escapeXml(entry.Developer)}</Developer>`);
    xmlLines.push(`    <Publisher>${escapeXml(entry.Publisher)}</Publisher>`);
    xmlLines.push(`    <Genre>${escapeXml(entry.Genre)}</Genre>`);
    xmlLines.push(`    <ReleaseDate>${escapeXml(entry.ReleaseDate)}</ReleaseDate>`);
    xmlLines.push(`    <Series>${escapeXml(entry.Series)}</Series>`);
    xmlLines.push(`    <Version>${escapeXml(entry.Version)}</Version>`);
    xmlLines.push(`    <PlayMode>${escapeXml(entry.PlayMode)}</PlayMode>`);
    xmlLines.push(`    <MaxPlayers>${escapeXml(entry.MaxPlayers)}</MaxPlayers>`);
    xmlLines.push(`    <CloneOf>${escapeXml(entry.CloneOf)}</CloneOf>`);
    xmlLines.push(`    <Notes>${escapeXml(entry.Notes)}</Notes>`);
    xmlLines.push(`    <Source>${escapeXml(entry.Source)}</Source>`);
    xmlLines.push(`    <CommunityRating>${escapeXml(entry.CommunityRating)}</CommunityRating>`);
    xmlLines.push(`    <CommunityVotes>${escapeXml(entry.CommunityVotes)}</CommunityVotes>`);
    xmlLines.push(`    <VideoUrl>${escapeXml(entry.VideoUrl)}</VideoUrl>`);
    xmlLines.push(`    <WikipediaURL>${escapeXml(entry.WikipediaURL)}</WikipediaURL>`);
    xmlLines.push(`    <Status>${escapeXml(entry.Status)}</Status>`);

    // Artwork paths (only populated fields)
    for (const [imageType, paths] of Object.entries(entry.images)) {
      if (paths && paths.length > 0) {
        // Write first image as the primary, additional as numbered elements
        xmlLines.push(`    <${imageType}>${escapeXml(paths[0])}</${imageType}>`);
        for (let i = 1; i < paths.length; i++) {
          xmlLines.push(`    <${imageType}_${i + 1}>${escapeXml(paths[i])}</${imageType}_${i + 1}>`);
        }
      }
    }

    // Enhanced fields (empty in v1 — hooks for future AI enrichment)
    xmlLines.push(`    <InputType>${escapeXml(entry.InputType)}</InputType>`);
    xmlLines.push(`    <JoystickDirections>${escapeXml(entry.JoystickDirections)}</JoystickDirections>`);
    xmlLines.push(`    <ButtonCount>${escapeXml(entry.ButtonCount)}</ButtonCount>`);
    xmlLines.push(`    <CabinetType>${escapeXml(entry.CabinetType)}</CabinetType>`);
    xmlLines.push(`    <MonitorOrientation>${escapeXml(entry.MonitorOrientation)}</MonitorOrientation>`);
    xmlLines.push(`    <DeweyNotes>${escapeXml(entry.DeweyNotes)}</DeweyNotes>`);
    xmlLines.push(`    <PersonalLore>${escapeXml(entry.PersonalLore)}</PersonalLore>`);
    xmlLines.push(`    <CollectorTips>${escapeXml(entry.CollectorTips)}</CollectorTips>`);
    xmlLines.push(`    <FamilyFriendly>${escapeXml(entry.FamilyFriendly)}</FamilyFriendly>`);
    xmlLines.push(`    <ArcadeConnection>${escapeXml(entry.ArcadeConnection)}</ArcadeConnection>`);

    xmlLines.push('  </Game>');
  }

  // Series index (for browsing "show me all Pac-Man games")
  xmlLines.push('');
  xmlLines.push('  <!-- Series Index for browsable game families -->');
  for (const [series, keys] of [...seriesMap.entries()].sort((a, b) => a[0].localeCompare(b[0]))) {
    xmlLines.push(`  <Series name="${escapeXml(series)}">`);
    // Look up titles for these keys
    for (const key of keys) {
      const game = lbGames.get(key);
      if (game) {
        xmlLines.push(`    <GameRef title="${escapeXml(game.Title)}" platform="${escapeXml(game._artPlatform)}" />`);
      }
    }
    xmlLines.push('  </Series>');
  }

  xmlLines.push('</DeweyCatalog>');

  const xmlContent = xmlLines.join('\n');
  fs.writeFileSync(OUTPUT_XML, xmlContent, 'utf-8');

  const xmlSizeMB = (Buffer.byteLength(xmlContent, 'utf-8') / 1024 / 1024).toFixed(2);
  console.log(`  Written: ${OUTPUT_XML}`);
  console.log(`  Size: ${xmlSizeMB} MB`);
  console.log();

  // ── Step 5: Write JSON Index (for gateway fast-loading) ──────────────────
  console.log('[Step 5] Writing JSON index for gateway...');

  const jsonIndex = {
    metadata: {
      version: 2,
      generated_at: new Date().toISOString(),
      source: 'dewey_catalog.xml',
      total_games: catalog.length,
      total_images: totalImages,
      games_with_artwork: matchedCount + artOnlyCount,
      games_with_metadata: matchedCount + metaOnlyCount,
      series_count: seriesMap.size,
    },
    games: {},
    series: {},
  };

  for (const entry of catalog) {
    const key = entry.Title.toLowerCase();
    const compositeKey = `${key}|${entry.Platform.toLowerCase()}`;

    // Convert image types to compact keys for the JSON index
    const compactImages = {};
    for (const [xmlType, paths] of Object.entries(entry.images)) {
      const compactKey = IMAGE_TYPE_COMPACT[xmlType] || xmlType.toLowerCase();
      if (compactImages[compactKey]) {
        compactImages[compactKey].push(...paths);
      } else {
        compactImages[compactKey] = [...paths];
      }
    }

    const jsonEntry = {
      title: entry.Title,
      platform: entry.Platform,
      database_id: entry.DatabaseID || null,
      year: entry.ReleaseDate ? entry.ReleaseDate.substring(0, 4) : null,
      developer: entry.Developer || null,
      publisher: entry.Publisher || null,
      genre: entry.Genre || null,
      series: entry.Series || null,
      play_mode: entry.PlayMode || null,
      max_players: entry.MaxPlayers || null,
      notes: entry.Notes || null,
      community_rating: entry.CommunityRating ? parseFloat(entry.CommunityRating) : null,
      community_votes: entry.CommunityVotes ? parseInt(entry.CommunityVotes) : null,
      wikipedia_url: entry.WikipediaURL || null,
      images: compactImages,
    };

    // Store by composite key for platform isolation
    jsonIndex.games[compositeKey] = jsonEntry;

    // Also store by title-only key (for backwards compatibility / simple lookups)
    // Prefer Arcade platform if there's a conflict
    if (!jsonIndex.games[key] || entry.Platform === 'Arcade') {
      jsonIndex.games[key] = jsonEntry;
    }
  }

  // Series index
  for (const [series, keys] of seriesMap.entries()) {
    jsonIndex.series[series] = keys.map(k => {
      const game = lbGames.get(k);
      return game ? { title: game.Title, platform: game._artPlatform } : null;
    }).filter(Boolean);
  }

  const outputDir = path.dirname(OUTPUT_JSON);
  if (!fs.existsSync(outputDir)) {
    fs.mkdirSync(outputDir, { recursive: true });
  }

  fs.writeFileSync(OUTPUT_JSON, JSON.stringify(jsonIndex, null, 2), 'utf-8');

  const jsonSizeMB = (fs.statSync(OUTPUT_JSON).size / 1024 / 1024).toFixed(2);
  console.log(`  Written: ${OUTPUT_JSON}`);
  console.log(`  Size: ${jsonSizeMB} MB`);
  console.log();

  // ── Summary ──────────────────────────────────────────────────────────────
  console.log('='.repeat(70));
  console.log('  CATALOG BUILD COMPLETE');
  console.log('='.repeat(70));
  console.log(`  Total catalog entries:  ${catalog.length}`);
  console.log(`  Total images mapped:    ${totalImages}`);
  console.log(`  Matched (meta+art):     ${matchedCount}`);
  console.log(`  Artwork only:           ${artOnlyCount}`);
  console.log(`  Metadata only:          ${metaOnlyCount}`);
  console.log(`  Series groups:          ${seriesMap.size}`);
  console.log(`  XML catalog:            ${OUTPUT_XML} (${xmlSizeMB} MB)`);
  console.log(`  JSON index:             ${OUTPUT_JSON} (${jsonSizeMB} MB)`);
  console.log('='.repeat(70));
}

// ─── Run ─────────────────────────────────────────────────────────────────────
buildCatalog();
