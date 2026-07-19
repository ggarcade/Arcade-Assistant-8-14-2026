/**
 * create-console-hardware-folders.cjs
 * 
 * Phase 1 of Dewey KB Expansion: Creates the folder structure for console
 * hardware photos across all 30 priority consoles.
 * 
 * WHY: The Dewey artwork archive (179 platforms, 415K files, 340GB) has zero
 * console hardware photos. When a kid asks "What does a Dreamcast look like?",
 * there's nothing local to show. This script creates the folder skeleton so
 * the Wikimedia download script (and Greg's manual additions) have a place to go.
 * 
 * Run: node scripts/create-console-hardware-folders.cjs
 * 
 * Creates 4 subfolders per console:
 *   - Console Photo/    → Front/hero shots of the console itself
 *   - Controller/       → Standard + alternate controllers
 *   - Accessories/      → VMU, memory cards, multitap, link cables, etc.
 *   - Console Packaging/→ Retail box the console shipped in
 * 
 * Safe to re-run: uses { recursive: true } so existing folders are untouched.
 */

const fs = require('fs');
const path = require('path');

// ─── Configuration ───────────────────────────────────────────────────────────

const DEWEY_ART_ROOT = process.env.DEWEY_ART_ROOT
  || 'W:\\Arcade Assistant Master Build\\Dewey Images Artwork for Arcade Assistant General Questions';

// The 4 new media type folders to create inside each platform directory.
// Names match exactly what IMAGE_TYPE_MAP expects in build-dewey-art-index.cjs.
const HARDWARE_FOLDERS = [
  'Console Photo',
  'Controller',
  'Accessories',
  'Console Packaging',
];

// Priority consoles — Tier 1 (15) + Tier 2 (15) = 30 total.
// Folder names must EXACTLY match what already exists in the Dewey art root.
// Verified against actual W: drive folder listing.
const PRIORITY_CONSOLES = [
  // ── Tier 1: "Every kid will ask about these" ──
  'Sega Dreamcast',
  'Nintendo Entertainment System',
  'Super Nintendo Entertainment System',
  'Sega Genesis',
  'Nintendo 64',
  'Sony Playstation',
  'Sony Playstation 2',
  'Nintendo GameCube',
  'Nintendo Game Boy',
  'Sega Saturn',
  'Atari 2600',
  'Microsoft Xbox',
  'Nintendo Wii',
  'Sega Game Gear',
  'Nintendo Game Boy Advance',
  // ── Tier 2: "Common follow-up questions" ──
  'Sony Playstation 3',
  'Microsoft Xbox 360',
  'Nintendo DS',
  'Sony PSP',
  'Sega Master System',
  'Atari 7800',
  'Atari Jaguar',
  'NEC TurboGrafx-16',
  'ColecoVision',
  'Mattel Intellivision',
  'Sega 32X',
  'Sega CD',
  'Nintendo Virtual Boy',
  'Panasonic 3DO',
  'SNK Neo Geo AES',
];

// ─── Main ────────────────────────────────────────────────────────────────────

function createFolders() {
  console.log(`[Console Folders] Creating hardware folders in: ${DEWEY_ART_ROOT}`);
  console.log(`[Console Folders] Consoles: ${PRIORITY_CONSOLES.length}`);
  console.log(`[Console Folders] Folders per console: ${HARDWARE_FOLDERS.length}`);
  console.log('');

  let created = 0;
  let existed = 0;
  const missing = [];

  for (const console_name of PRIORITY_CONSOLES) {
    const consolePath = path.join(DEWEY_ART_ROOT, console_name);

    // Check if the platform folder exists in the art root
    if (!fs.existsSync(consolePath)) {
      console.log(`  ⚠️  [${console_name}] Platform folder NOT FOUND — skipping`);
      missing.push(console_name);
      continue;
    }

    for (const folder of HARDWARE_FOLDERS) {
      const folderPath = path.join(consolePath, folder);
      if (fs.existsSync(folderPath)) {
        existed++;
      } else {
        fs.mkdirSync(folderPath, { recursive: true });
        created++;
        console.log(`  ✅ Created: ${console_name}/${folder}/`);
      }
    }
  }

  console.log('');
  console.log(`[Console Folders] ── Summary ──`);
  console.log(`  📁 Folders created: ${created}`);
  console.log(`  📂 Already existed: ${existed}`);
  if (missing.length > 0) {
    console.log(`  ⚠️  Missing platform folders (${missing.length}):`);
    missing.forEach(m => console.log(`     - ${m}`));
    console.log(`     These consoles need to be added to the art root first.`);
  }
  console.log(`  ✅ Done. Ready for Wikimedia downloads or manual photo additions.`);
}

createFolders();
