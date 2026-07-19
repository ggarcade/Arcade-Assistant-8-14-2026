/**
 * build-dewey-art-index.cjs
 *
 * Scans the Dewey artwork folder and generates a JSON index for instant lookups.
 * Run: node scripts/build-dewey-art-index.cjs
 *
 * Output: gateway/data/dewey_art_index.json
 *
 * WHY (P8 + P1): The index must be 100% dynamic (readdir on platforms + all media subfolders).
 * No hardcoded game titles or special cases. New artwork added to the folder is picked up on re-run.
 * Each image entry now preserves human-readable folder details so the resolver + chat layer
 * can build accurate MEDIA EVIDENCE blocks. Composite keys (title|platform) preserve multi-platform
 * truth instead of collapsing. lastScanned + platforms metadata allow freshness reporting.
 */

const fs = require('fs');
const path = require('path');

// ─── Configuration ───────────────────────────────────────────────────────────
// WHY: The local repo lives one folder under the master drive root; deriving that parent keeps
// the builder portable when the golden drive letter changes.
// ponytail: AA_DRIVE_ROOT=W:\ (drive root), but artwork is at W:\Arcade Assistant Master Build\Dewey Images...
// So we probe sibling-of-app-root first, then drive-root variants. Never rely on a single join.
const _appRoot = path.resolve(__dirname, '..');
const _driveRoot = process.env.AA_DRIVE_ROOT || path.resolve(_appRoot, '..');
const DEWEY_ART_ROOT = process.env.DEWEY_ART_ROOT || [
  path.join(_appRoot, '..', 'Dewey Images Artwork for Arcade Assistant General Questions'),
  path.join(_driveRoot, 'Arcade Assistant Master Build', 'Dewey Images Artwork for Arcade Assistant General Questions'),
  path.join(_driveRoot, 'Dewey Images Artwork for Arcade Assistant General Questions'),
].find(p => require('fs').existsSync(p)) || path.join(_appRoot, '..', 'Dewey Images Artwork for Arcade Assistant General Questions');

console.log('[Dewey Indexer] Using DEWEY_ART_ROOT:', DEWEY_ART_ROOT);

const OUTPUT_PATH = path.join(__dirname, '..', 'gateway', 'data', 'dewey_art_index.json');

function metadataRootPath() {
  // WHY: Store path relative to output so the index is portable across drive letters.
  return path.relative(path.dirname(OUTPUT_PATH), DEWEY_ART_ROOT).replace(/\\/g, '/') || '.';
}

// Map LaunchBox folder names (human media_type) to compact index keys.
// WHY: This is the canonical translation from folder names to resolver types.
// Extended for consoles per P9 but arcade entries untouched. Used to populate media_type in rich entries.
const IMAGE_TYPE_MAP = {
  'Arcade - Cabinet':             'cabinet',
  'Arcade - Marquee':             'marquee',
  'Arcade - Control Panel':       'control_panel',
  'Arcade - Circuit Board':       'circuit_board',
  'Arcade - Controls Information': 'controls_info',
  'Clear Logo':                   'clear_logo',
  'Box - Front':                  'box_front',
  'Box - Front - Reconstructed':  'box_front',
  'Box - Back':                   'box_back',
  'Box - 3D':                     'box_3d',
  'Box - Full':                   'box_full',
  'Cart - Front':                 'cart_front',
  'Cart - 3D':                    'cart_3d',
  'Screenshot - Gameplay':        'screenshot',
  'Screenshot - Game Title':      'screenshot_title',
  'Screenshot - Game Select':     'screenshot_select',
  'Screenshot - Game Over':       'screenshot_gameover',
  'Screenshot - High Scores':     'screenshot_hiscore',
  'Advertisement Flyer - Front':  'flyer_front',
  'Advertisement Flyer - Back':   'flyer_back',
  'Fanart - Background':          'fanart',
  'Fanart - Box - Front':         'fanart_box',
  'Banner':                       'banner',
  'Disc':                         'disc',
  // Console hardware media types — added for Dewey KB Expansion.
  // WHY: The archive is being expanded with physical console photos (Console Photo/),
  // controller images (Controller/), accessory photos (Accessories/), and retail
  // packaging (Console Packaging/). Without these mappings, the scanner ignores
  // these folders entirely (line 184: `if (!imageType) continue`).
  'Console Photo':                'console_photo',
  'Controller':                   'controller_photo',
  'Accessories':                  'accessories',
  'Console Packaging':            'console_packaging',
};

const IMAGE_EXTENSIONS = new Set(['.png', '.jpg', '.jpeg', '.gif', '.bmp', '.webp']);

// ─── Helpers ─────────────────────────────────────────────────────────────────

/**
 * Extract the game title from a filename like "Ms. Pac-Man-01.png" → "Ms. Pac-Man"
 *
 * WHY: Many files in the artwork folder use short/abbreviated names (jrpacman, mspacman, pacmania, etc).
 * We do light cleanup so the stored title is more human readable and the dynamic
 * resolver in deweySearch.js can match natural language queries ("Pac-Man Jr. cabinet")
 * against what is actually present in the folder.
 */
function normalizeTitle(value) {
  return String(value || '')
    .toLowerCase()
    .replace(/\([^)]*\)/g, ' ')
    .replace(/\[[^\]]*\]/g, ' ')
    .replace(/[^a-z0-9]+/g, ' ')
    .replace(/\s+/g, ' ')
    .trim();
}

function extractTitle(filename) {
  // WHY: Defensive extraction. Some filenames in the archive may be edge cases
  // (empty stems, unexpected formats in subfolders like "databases" or "GOG.com").
  // We guarantee a string is always returned so downstream .toLowerCase() never fails.
  if (!filename || typeof filename !== 'string') {
    return 'Unknown';
  }
  const stem = path.parse(filename).name; // remove extension
  // LaunchBox naming convention: "Title-01", "Title-02", etc.
  const match = stem.match(/^(.+)-(\d{1,2})$/);
  let title = match ? match[1].trim() : (stem || '').trim();

  if (typeof title !== 'string' || !title) {
    title = 'Unknown';
  }

  // Common short-name / MAME-style cleanups for well-known variants.
  // This makes the index itself more useful as a "dynamic repository of information".
  const lower = title.toLowerCase().replace(/[^a-z0-9]/g, '');
  const cleanups = {
    'jrpacman': 'Jr. Pac-Man',
    'jrpacmanf': 'Jr. Pac-Man',
    'mspacman': 'Ms. Pac-Man',
    'mspacmanf': 'Ms. Pac-Man',
    'pacman': 'Pac-Man',
    'pacmania': 'Pac-Mania',
    'pacmanplus': 'Pac-Man Plus',
    'superpacman': 'Super Pac-Man',
  };
  if (cleanups[lower]) {
    title = cleanups[lower];
  } else {
    // Light heuristic cleanup: turn glued words into spaced titles
    title = title
      .replace(/([a-z])([A-Z])/g, '$1 $2')
      .replace(/([a-z])(\d)/g, '$1 $2')
      .replace(/_/g, ' ')
      .trim();
  }

  return title;
}

/**
 * Check if a directory exists and is accessible
 */
function dirExists(dirPath) {
  try {
    return fs.statSync(dirPath).isDirectory();
  } catch { return false; }
}

/**
 * Parse optional region from filename or parent dir (e.g. "(USA)", "(Japan)", "North America").
 * WHY (P1): Region info is part of the local evidence we must surface to the AI so it can
 * be accurate instead of guessing variants.
 */
function extractRegion(filename, dirPath) {
  const combined = `${filename} ${dirPath}`.toLowerCase();
  const regionMatch = combined.match(/\((usa|us|japan|jp|eur|europe|world|na|north america)\)/i);
  if (regionMatch) return regionMatch[1].toUpperCase();
  if (/north america|world/i.test(dirPath)) return 'WORLD';
  return null;
}

/**
 * Build a rich image entry object (not just string path).
 * WHY (P1): Preserves platform, media_type (original folder), folder path, filename, region
 * and is_local_artwork flag. This becomes the ground truth injected into chat context.
 */
function makeRichImageEntry(relativePath, folderName, fullEntryPath, title) {
  const filename = path.basename(fullEntryPath);
  const folder = path.dirname(relativePath).replace(/\\/g, '/');
  return {
    path: relativePath,
    media_type: folderName, // human readable e.g. "Box - Front"
    folder: folder,
    filename: filename,
    region: extractRegion(filename, folder),
    is_local_artwork: true
  };
}

/**
 * Correct platform mislabeling caused by the source "Arcade" folder's Clear Logo catch-all.
 *
 * WHY: The source `Arcade/Clear Logo/` directory is a catch-all that holds clear logos for
 * THOUSANDS of NON-arcade games (Game Boy Advance, Wii, console titles). Indexed naively that
 * produced two defects that made the resolver prefer the wrong version
 * (e.g. a bare "Mario" query resolved to "Mario Pinball Land (Arcade)"):
 *   (a) spurious `title|arcade` entries that hold ONLY a clear_logo and no real arcade media, and
 *   (b) plain `title` keys whose platform was force-collapsed to "Arcade" (see the titleKey block
 *       in the scanner) even though the game's actual box art / screenshots live on a console.
 *
 * This pass repairs both WITHOUT touching genuine arcade games — a real arcade title carries
 * physical-cabinet media (cabinet / marquee / control panel / circuit board), never a lone logo:
 *   1. Drop a `title|arcade` entry that is clear_logo-ONLY when a richer non-arcade sibling exists.
 *   2. Re-point a plain `title` key labelled "Arcade" to its richest real (non-arcade) platform.
 *
 * Returns { droppedArcadeStubs, replatformedPlainKeys } for the build summary.
 */
function cleanupPlatformMislabels(games) {
  const typeCount = (e) => (e && e.images ? Object.keys(e.images).length : 0);
  const isLogoOnly = (e) => {
    const t = e && e.images ? Object.keys(e.images) : [];
    return t.length > 0 && t.every(x => x === 'clear_logo');
  };

  // Group composite (title|platform) keys by their base title.
  const byBase = new Map();
  for (const key of Object.keys(games)) {
    const bar = key.lastIndexOf('|');
    if (bar === -1) continue; // plain keys handled in step 2
    const base = key.slice(0, bar);
    if (!byBase.has(base)) byBase.set(base, []);
    byBase.get(base).push(key);
  }

  // 1. Drop logo-only Arcade stubs that have a richer non-arcade sibling.
  let droppedArcadeStubs = 0;
  for (const [, keyList] of byBase) {
    const arcadeKey = keyList.find(k => games[k] && (games[k].platform || '').toLowerCase() === 'arcade');
    if (!arcadeKey || !isLogoOnly(games[arcadeKey])) continue;
    const richerNonArcade = keyList.some(k => {
      const e = games[k];
      return e && (e.platform || '').toLowerCase() !== 'arcade'
        && Object.keys(e.images || {}).some(t => t !== 'clear_logo');
    });
    if (richerNonArcade) { delete games[arcadeKey]; droppedArcadeStubs++; }
  }

  // 2. Re-point plain keys mislabeled "Arcade" to their richest real platform.
  let replatformedPlainKeys = 0;
  for (const key of Object.keys(games)) {
    if (key.includes('|')) continue; // plain keys only
    if ((games[key].platform || '').toLowerCase() !== 'arcade') continue;
    let best = null;
    for (const k of (byBase.get(key) || [])) {
      const e = games[k];
      if (!e) continue; // sibling may have been dropped in step 1
      const isArc = (e.platform || '').toLowerCase() === 'arcade';
      const c = typeCount(e);
      if (!best || c > best.c || (c === best.c && best.isArc && !isArc)) best = { plat: e.platform, c, isArc };
    }
    if (best && !best.isArc) { games[key].platform = best.plat; replatformedPlainKeys++; }
  }

  return { droppedArcadeStubs, replatformedPlainKeys };
}

// ─── Main Scanner ────────────────────────────────────────────────────────────

function imageTypeCount(entry) {
  return Object.keys(entry?.images || {}).length;
}

function variantPreference(entry) {
  const title = String(entry?.title || '');
  if (!/[\[(]/.test(title)) return 0;
  if (/\((?:usa|us|world|north america)\b/i.test(title) || /\[(?:usa|us|world|north america)\b/i.test(title)) {
    return 1;
  }
  return 2;
}

function chooseCatalogVariant(current, candidate) {
  if (!current) return candidate;
  const currentPreference = variantPreference(current.entry);
  const candidatePreference = variantPreference(candidate.entry);
  if (candidatePreference !== currentPreference) {
    return candidatePreference < currentPreference ? candidate : current;
  }
  const currentTypeCount = imageTypeCount(current.entry);
  const candidateTypeCount = imageTypeCount(candidate.entry);
  if (candidateTypeCount !== currentTypeCount) {
    return candidateTypeCount > currentTypeCount ? candidate : current;
  }
  return candidate.compositeKey.localeCompare(current.compositeKey) < 0 ? candidate : current;
}

function buildCatalog(games) {
  const byTitleAndPlatform = new Map();
  for (const [compositeKey, entry] of Object.entries(games || {})) {
    if (!compositeKey.includes('|') || !entry?.title || !entry?.platform) continue;
    const titleKey = normalizeTitle(entry.title);
    const platform = String(entry.platform || '').trim();
    if (!titleKey || !platform) continue;
    const bucketKey = `${titleKey}|${platform}`;
    byTitleAndPlatform.set(
      bucketKey,
      chooseCatalogVariant(byTitleAndPlatform.get(bucketKey), { compositeKey, entry })
    );
  }

  const catalog = Object.create(null);
  for (const [bucketKey, chosen] of byTitleAndPlatform.entries()) {
    const separator = bucketKey.lastIndexOf('|');
    const titleKey = bucketKey.slice(0, separator);
    const platform = bucketKey.slice(separator + 1);
    if (!catalog[titleKey]) {
      catalog[titleKey] = {
        display: chosen.entry.title,
        platforms: {}
      };
    }
    // WHY(DEWEY-DECIMAL-01): this chooses only among same-title region/media variants
    // after the LLM identified the game; game/platform identity is never chosen here.
    catalog[titleKey].platforms[platform] = chosen.compositeKey;
    if (variantPreference(chosen.entry) < variantPreference({ title: catalog[titleKey].display })) {
      catalog[titleKey].display = chosen.entry.title;
    }
  }

  return Object.fromEntries(
    Object.entries(catalog).sort(([left], [right]) => left.localeCompare(right))
  );
}

function buildIndex() {
  console.log(`[Dewey Indexer] Scanning: ${DEWEY_ART_ROOT}`);

  if (!dirExists(DEWEY_ART_ROOT)) {
    console.error(`[Dewey Indexer] ERROR: Root path not found: ${DEWEY_ART_ROOT}`);
    process.exit(1);
  }

  const games = {};         // key: lowercased title → game entry
  let totalImages = 0;
  const platforms = [];

  // Iterate platform directories
  const platformDirs = fs.readdirSync(DEWEY_ART_ROOT, { withFileTypes: true })
    .filter(d => d.isDirectory())
    .filter(d => !['Cache-BB', 'Cache-LB', 'Media Packs', 'Platform Categories',
                    'Platform Icons', 'Platforms', 'Playlists'].includes(d.name));

  for (const platformDir of platformDirs) {
    const platformName = platformDir.name;
    const platformPath = path.join(DEWEY_ART_ROOT, platformName);
    platforms.push(platformName);

    console.log(`  [${platformName}] Scanning...`);

    // Iterate image type directories within this platform
    const typeDirs = fs.readdirSync(platformPath, { withFileTypes: true })
      .filter(d => d.isDirectory());

    for (const typeDir of typeDirs) {
      const folderName = typeDir.name;
      const imageType = IMAGE_TYPE_MAP[folderName];
      if (!imageType) continue; // skip unmapped folders (Steam, GOG, etc.)

      const typePath = path.join(platformPath, folderName);

      // Scan this image type directory (including region subdirectories)
      const scanDir = (dirPath) => {
        let entries;
        try {
          entries = fs.readdirSync(dirPath, { withFileTypes: true });
        } catch { return; }

        for (const entry of entries) {
          if (entry.isDirectory()) {
            // Region subdirectories (e.g., "North America", "World", "Japan")
            scanDir(path.join(dirPath, entry.name));
            continue;
          }

          if (!entry.isFile()) continue;
          const ext = path.extname(entry.name).toLowerCase();
          if (!IMAGE_EXTENSIONS.has(ext)) continue;

          const title = extractTitle(entry.name);
          // WHY: Extra safety after extractTitle. Guarantees titleKey is always a usable string
          // even if extractTitle ever returns non-string due to unexpected archive content.
          const titleKey = String(title || 'unknown').toLowerCase();
          const compositeKey = `${titleKey}|${platformName.toLowerCase()}`;

          // Relative path from the art root
          const relativePath = path.relative(DEWEY_ART_ROOT, path.join(dirPath, entry.name))
            .replace(/\\/g, '/'); // normalize to forward slashes

          // WHY (P1 + P5): Use composite title|platform keys so a single title on multiple platforms
          // (Donkey Kong on Arcade + NES + Atari 2600) remains distinguishable. Resolver can then
          // detect ambiguity and return disambiguation_needed instead of silently picking Arcade.
          if (!games[compositeKey]) {
            games[compositeKey] = {
              title: title,
              platform: platformName,
              images: {}
            };
          }

          const richEntry = makeRichImageEntry(relativePath, folderName, path.join(dirPath, entry.name), title);

          // Add rich image object to type array (P1)
          if (!games[compositeKey].images[imageType]) {
            games[compositeKey].images[imageType] = [];
          }
          games[compositeKey].images[imageType].push(richEntry);

          totalImages++;
        }
      };

      scanDir(typePath);
    }
  }

  // Correct platform mislabeling from the source Arcade/Clear Logo catch-all before output.
  const cleanupStats = cleanupPlatformMislabels(games);
  const catalog = buildCatalog(games);

  // Sort image arrays for deterministic output.
  // WHY: Rich objects are sorted by .path to keep output stable across rebuilds.
  for (const game of Object.values(games)) {
    for (const type of Object.keys(game.images)) {
      game.images[type].sort((a, b) => {
        const pa = (typeof a === 'string' ? a : a.path) || '';
        const pb = (typeof b === 'string' ? b : b.path) || '';
        return pa.localeCompare(pb);
      });
    }
  }

  const now = new Date().toISOString();
  const index = {
    metadata: {
      generated_at: now,
      lastScanned: now,
      root_path: metadataRootPath(),
      total_games: Object.keys(games).length,
      catalog_titles: Object.keys(catalog).length,
      total_images: totalImages,
      platforms: platforms.sort()
    },
    games,
    catalog
  };

  // Ensure output directory exists
  const outputDir = path.dirname(OUTPUT_PATH);
  if (!fs.existsSync(outputDir)) {
    fs.mkdirSync(outputDir, { recursive: true });
  }

  fs.writeFileSync(OUTPUT_PATH, JSON.stringify(index, null, 2), 'utf-8');
  console.log(`[Dewey Indexer] Catalog titles: ${index.metadata.catalog_titles}`);

  console.log(`\n[Dewey Indexer] ✅ Index generated successfully!`);
  console.log(`  📁 Output: ${OUTPUT_PATH}`);
  console.log(`  🎮 Games indexed: ${index.metadata.total_games}`);
  console.log(`  🧹 Mislabel cleanup: dropped ${cleanupStats.droppedArcadeStubs} logo-only Arcade stubs, re-platformed ${cleanupStats.replatformedPlainKeys} plain keys`);
  console.log(`  🖼️  Total images: ${index.metadata.total_images}`);
  console.log(`  📦 Platforms: ${platforms.length}`);
  console.log(`  ⏱️  lastScanned: ${index.metadata.lastScanned}`);
  console.log(`  📄 File size: ${(fs.statSync(OUTPUT_PATH).size / 1024 / 1024).toFixed(2)} MB`);
  console.log(`  ℹ️  Index now uses composite keys + rich image entries (media_type, folder, is_local_artwork) per P1/P8`);
}

// ─── Run ─────────────────────────────────────────────────────────────────────
// WHY (require.main guard): lets this module be require()'d to reuse cleanupPlatformMislabels()
// (e.g. to repair an existing index) WITHOUT triggering a full multi-minute disk rescan.
if (require.main === module) {
  buildIndex();
}

module.exports = { buildIndex, cleanupPlatformMislabels, normalizeTitle, buildCatalog };
