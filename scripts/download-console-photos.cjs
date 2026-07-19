/**
 * download-console-photos.cjs
 * 
 * Phase 1 (Part 2) of Dewey KB Expansion: Downloads console hardware photos
 * from Wikimedia Commons for all 30 priority consoles.
 * 
 * WHY: The Dewey art archive has zero console hardware photos. This script
 * downloads Creative Commons / public domain images from Wikimedia Commons API
 * for each console. Greg reviews and supplements with better ones from his
 * personal collection or LaunchBox forums.
 * 
 * Run: node scripts/download-console-photos.cjs
 * 
 * Downloads to: W:\...\Dewey Images\[Platform]\Console Photo\[Platform] Console-01.jpg
 * 
 * Uses Wikimedia Commons API (not Wikipedia) for higher resolution images.
 * All images are CC-BY-SA or public domain — safe for local use.
 * 
 * Safe to re-run: skips consoles that already have photos in Console Photo/.
 */

const fs = require('fs');
const path = require('path');
const https = require('https');
const http = require('http');

// ─── Configuration ───────────────────────────────────────────────────────────

const DEWEY_ART_ROOT = process.env.DEWEY_ART_ROOT
  || 'W:\\Arcade Assistant Master Build\\Dewey Images Artwork for Arcade Assistant General Questions';

// Wikimedia Commons search terms for each console.
// WHY: The Wikimedia Commons API uses free-text search. Console names alone may
// return game screenshots or logos. These search terms are tuned to find the
// physical hardware photo specifically.
const CONSOLE_SEARCH_MAP = {
  'Sega Dreamcast':                       'Sega Dreamcast console',
  'Nintendo Entertainment System':        'Nintendo Entertainment System console NES',
  'Super Nintendo Entertainment System':  'Super Nintendo console SNES',
  'Sega Genesis':                         'Sega Genesis console Mega Drive',
  'Nintendo 64':                          'Nintendo 64 console',
  'Sony Playstation':                     'PlayStation 1 console PS1',
  'Sony Playstation 2':                   'PlayStation 2 console PS2',
  'Nintendo GameCube':                    'Nintendo GameCube console',
  'Nintendo Game Boy':                    'Nintendo Game Boy handheld',
  'Sega Saturn':                          'Sega Saturn console',
  'Atari 2600':                           'Atari 2600 console',
  'Microsoft Xbox':                       'Xbox original console',
  'Nintendo Wii':                         'Nintendo Wii console',
  'Sega Game Gear':                       'Sega Game Gear handheld',
  'Nintendo Game Boy Advance':            'Game Boy Advance handheld GBA',
  'Sony Playstation 3':                   'PlayStation 3 console PS3',
  'Microsoft Xbox 360':                   'Xbox 360 console',
  'Nintendo DS':                          'Nintendo DS handheld',
  'Sony PSP':                             'PlayStation Portable PSP',
  'Sega Master System':                   'Sega Master System console',
  'Atari 7800':                           'Atari 7800 console',
  'Atari Jaguar':                         'Atari Jaguar console',
  'NEC TurboGrafx-16':                    'TurboGrafx-16 console PC Engine',
  'ColecoVision':                         'ColecoVision console',
  'Mattel Intellivision':                 'Intellivision console',
  'Sega 32X':                             'Sega 32X add-on',
  'Sega CD':                              'Sega CD add-on console',
  'Nintendo Virtual Boy':                 'Nintendo Virtual Boy',
  'Panasonic 3DO':                        '3DO Interactive Multiplayer console',
  'SNK Neo Geo AES':                      'Neo Geo AES console SNK',
};

// ─── Helpers ─────────────────────────────────────────────────────────────────

/**
 * Make an HTTPS GET request and return the response body as a string.
 */
function httpsGet(url) {
  return new Promise((resolve, reject) => {
    const client = url.startsWith('https') ? https : http;
    const req = client.get(url, {
      headers: {
        'User-Agent': 'ArcadeAssistant/1.0 (dewey-kb-expansion; greg@ggarcade.com)',
      },
    }, (res) => {
      // Follow redirects (Wikimedia uses 301/302)
      if (res.statusCode >= 300 && res.statusCode < 400 && res.headers.location) {
        return httpsGet(res.headers.location).then(resolve).catch(reject);
      }
      if (res.statusCode !== 200) {
        reject(new Error(`HTTP ${res.statusCode} for ${url}`));
        res.resume();
        return;
      }
      const chunks = [];
      res.on('data', chunk => chunks.push(chunk));
      res.on('end', () => resolve(Buffer.concat(chunks)));
      res.on('error', reject);
    });
    req.on('error', reject);
    req.setTimeout(15000, () => { req.destroy(); reject(new Error('Timeout')); });
  });
}

/**
 * Download a file to disk.
 */
async function downloadFile(url, destPath) {
  const data = await httpsGet(url);
  fs.writeFileSync(destPath, data);
  return data.length;
}

/**
 * Search Wikimedia Commons for images matching a query.
 * Returns an array of { title, url, width, height, descriptionUrl }.
 */
async function searchCommonsImages(searchTerm, limit = 5) {
  // Step 1: Search for files matching the term
  const searchUrl = `https://commons.wikimedia.org/w/api.php?action=query&list=search&srsearch=${encodeURIComponent(searchTerm)}&srnamespace=6&srlimit=${limit}&format=json`;
  const searchData = JSON.parse(await httpsGet(searchUrl));

  if (!searchData?.query?.search?.length) return [];

  // Step 2: Get image info (URL, dimensions) for each result
  const titles = searchData.query.search.map(s => s.title).join('|');
  const infoUrl = `https://commons.wikimedia.org/w/api.php?action=query&titles=${encodeURIComponent(titles)}&prop=imageinfo&iiprop=url|size|mime&iiurlwidth=1200&format=json`;
  const infoData = JSON.parse(await httpsGet(infoUrl));

  const results = [];
  if (infoData?.query?.pages) {
    for (const page of Object.values(infoData.query.pages)) {
      const info = page.imageinfo?.[0];
      if (!info) continue;
      // Only accept actual images (not SVG, PDF, etc.)
      if (!info.mime || !info.mime.startsWith('image/') || info.mime === 'image/svg+xml') continue;
      results.push({
        title: page.title,
        url: info.thumburl || info.url, // Prefer the 1200px thumbnail
        fullUrl: info.url,
        width: info.width,
        height: info.height,
        descriptionUrl: info.descriptionurl,
      });
    }
  }

  return results;
}

// ─── Main ────────────────────────────────────────────────────────────────────

async function main() {
  console.log(`[Wikimedia DL] Downloading console hardware photos from Wikimedia Commons`);
  console.log(`[Wikimedia DL] Art root: ${DEWEY_ART_ROOT}`);
  console.log(`[Wikimedia DL] Consoles: ${Object.keys(CONSOLE_SEARCH_MAP).length}`);
  console.log('');

  let downloaded = 0;
  let skipped = 0;
  let failed = 0;
  const results = [];

  for (const [consoleName, searchTerm] of Object.entries(CONSOLE_SEARCH_MAP)) {
    const photoDir = path.join(DEWEY_ART_ROOT, consoleName, 'Console Photo');

    // Skip if Console Photo folder doesn't exist
    if (!fs.existsSync(photoDir)) {
      console.log(`  ⚠️  [${consoleName}] Console Photo folder missing — run create-console-hardware-folders.cjs first`);
      failed++;
      continue;
    }

    // Skip if already has photos (safe re-run)
    const existing = fs.readdirSync(photoDir).filter(f => /\.(jpg|jpeg|png|webp)$/i.test(f));
    if (existing.length > 0) {
      console.log(`  ⏭️  [${consoleName}] Already has ${existing.length} photo(s) — skipping`);
      skipped++;
      continue;
    }

    // Search Wikimedia Commons
    console.log(`  🔍 [${consoleName}] Searching: "${searchTerm}"...`);
    try {
      const images = await searchCommonsImages(searchTerm, 3);

      if (images.length === 0) {
        console.log(`  ❌ [${consoleName}] No images found on Wikimedia Commons`);
        failed++;
        results.push({ console: consoleName, status: 'NO_IMAGES' });
        continue;
      }

      // Download top result (Greg will review + supplement)
      const best = images[0];
      const ext = path.extname(new URL(best.url).pathname) || '.jpg';
      const filename = `${consoleName} Console-01${ext}`;
      const destPath = path.join(photoDir, filename);

      console.log(`  ⬇️  [${consoleName}] Downloading: ${best.title} (${best.width}x${best.height})`);
      const bytes = await downloadFile(best.url, destPath);
      console.log(`  ✅ [${consoleName}] Saved: ${filename} (${(bytes / 1024).toFixed(0)} KB)`);
      downloaded++;
      results.push({ console: consoleName, status: 'OK', file: filename, bytes, source: best.descriptionUrl });

      // If we got more results, download a second one for variety
      if (images.length > 1) {
        const second = images[1];
        const ext2 = path.extname(new URL(second.url).pathname) || '.jpg';
        const filename2 = `${consoleName} Console-02${ext2}`;
        const destPath2 = path.join(photoDir, filename2);
        try {
          const bytes2 = await downloadFile(second.url, destPath2);
          console.log(`  ✅ [${consoleName}] Saved: ${filename2} (${(bytes2 / 1024).toFixed(0)} KB)`);
        } catch (e) {
          // Second image is nice-to-have, don't fail
          console.log(`  ⚠️  [${consoleName}] Second image failed: ${e.message}`);
        }
      }

      // Be polite to Wikimedia servers — 1 second delay between consoles
      await new Promise(r => setTimeout(r, 1000));

    } catch (err) {
      console.log(`  ❌ [${consoleName}] Error: ${err.message}`);
      failed++;
      results.push({ console: consoleName, status: 'ERROR', error: err.message });
    }
  }

  console.log('');
  console.log(`[Wikimedia DL] ── Summary ──`);
  console.log(`  ✅ Downloaded: ${downloaded} consoles`);
  console.log(`  ⏭️  Skipped (already have photos): ${skipped}`);
  console.log(`  ❌ Failed: ${failed}`);
  console.log('');

  // Write a manifest for Greg to review
  const manifestPath = path.join(DEWEY_ART_ROOT, '_console_photo_manifest.json');
  fs.writeFileSync(manifestPath, JSON.stringify({
    generated: new Date().toISOString(),
    note: 'Auto-downloaded from Wikimedia Commons. Greg: review and supplement with better photos.',
    results,
  }, null, 2), 'utf-8');
  console.log(`  📋 Manifest: ${manifestPath}`);
  console.log(`  👀 Greg: Review downloaded photos and replace low-quality ones from your collection or LaunchBox forums.`);
}

main().catch(err => {
  console.error(`[Wikimedia DL] Fatal error: ${err.message}`);
  process.exit(1);
});
