/**
 * find-commons-filenames.cjs
 * ==========================
 * Uses the Wikimedia Commons search API to find the correct filenames
 * for items that failed to download because the guessed filename was wrong.
 *
 * WHY: Evan Amos's naming conventions vary (e.g., "Xbox-Duke-Controller" vs 
 * "Xbox-Duke-Cont" vs "Xbox-Duke"). This script searches Commons programmatically
 * instead of guessing.
 *
 * USAGE: node scripts/find-commons-filenames.cjs
 */

const https = require('https');
const fs = require('fs');
const path = require('path');

// All items that need correct filenames, with search terms optimized for Commons
const MISSING_ITEMS = [
  // P1 misses
  { id: 'xbox360-elite', search: 'Xbox 360 Elite console Evan Amos', description: 'Xbox 360 Elite black console' },
  { id: 'neogeo-aes-ctrl', search: 'Neo Geo AES controller', description: 'Neo Geo AES with controller' },
  
  // P2 console photo misses
  { id: 'xbox-front', search: 'Xbox console Duke controller Evan Amos', description: 'Original Xbox console front' },
  { id: 'xbox-set', search: 'Xbox console set Evan Amos', description: 'Xbox with controller set' },
  { id: 'psp-1000', search: 'PSP 1000 PlayStation Portable', description: 'PSP-1000 handheld' },
  { id: 'jaguar-ctrl', search: 'Atari Jaguar console controller', description: 'Atari Jaguar with controller' },
  { id: '32x-set', search: 'Sega 32X console set', description: 'Sega 32X standalone' },
  
  // P2 controller misses
  { id: 'dreamcast-ctrl1', search: 'Dreamcast controller white', description: 'Dreamcast controller standard' },
  { id: 'dreamcast-ctrl2', search: 'Dreamcast controller VMU', description: 'Dreamcast controller with VMU' },
  { id: 'nes-dogbone', search: 'NES dogbone controller 101', description: 'NES dogbone controller' },
  { id: 'genesis-3btn', search: 'Sega Genesis 3 button controller', description: 'Genesis 3-button controller' },
  { id: 'ps2-dualshock2', search: 'DualShock 2 PlayStation controller', description: 'PS2 DualShock 2' },
  { id: 'gamecube-ctrl', search: 'GameCube controller indigo purple', description: 'GameCube controller indigo' },
  { id: 'saturn-ctrl', search: 'Sega Saturn controller pad', description: 'Saturn controller' },
  { id: 'xbox-ctrl-s', search: 'Xbox Controller S small', description: 'Xbox Controller S' },
  { id: 'wiimote', search: 'Wii Remote Wiimote', description: 'Wii Remote' },
  { id: 'wiimote-nunchuk', search: 'Wii Nunchuk Wiimote remote', description: 'Wiimote + Nunchuk' },
  { id: 'xbox360-ctrl', search: 'Xbox 360 controller white wireless', description: 'Xbox 360 controller' },
  { id: 'atari7800-proline', search: 'Atari 7800 ProLine joystick', description: '7800 ProLine joystick' },
  { id: 'colecovision-ctrl', search: 'ColecoVision controller', description: 'ColecoVision controller' },
  { id: '3do-ctrl', search: '3DO controller FZ-1 Panasonic', description: '3DO controller' },
  { id: 'neogeo-joystick', search: 'Neo Geo joystick arcade stick AES', description: 'Neo Geo AES joystick' },

  // P3 accessory misses
  { id: 'nes-zapper', search: 'NES Zapper light gun orange', description: 'NES Zapper (orange)' },
  { id: 'nes-powerpad', search: 'NES Power Pad mat', description: 'NES Power Pad' },
  { id: 'snes-superscope', search: 'Super Scope SNES Nintendo bazooka', description: 'SNES Super Scope' },
  { id: 'ps2-memcard', search: 'PlayStation 2 memory card 8MB', description: 'PS2 Memory Card' },
  { id: 'ps2-eyetoy', search: 'EyeToy camera PlayStation 2', description: 'PS2 EyeToy' },
  { id: 'gc-memcard', search: 'GameCube memory card Nintendo', description: 'GameCube Memory Card' },
  { id: 'gc-gbaplayer', search: 'Game Boy Player GameCube', description: 'GBA Player' },
  { id: 'atari-paddles', search: 'Atari 2600 paddle controller', description: 'Atari 2600 Paddles' },
  { id: 'xbox-dvdremote', search: 'Xbox DVD remote control', description: 'Xbox DVD Remote' },
  { id: 'wii-balanceboard', search: 'Wii Balance Board Fit', description: 'Wii Balance Board' },

  // P3 packaging misses (ALL retail boxes)
  { id: 'nes-box', search: 'NES Action Set box retail packaging', description: 'NES retail box' },
  { id: 'snes-box', search: 'Super Nintendo SNES box retail', description: 'SNES retail box' },
  { id: 'genesis-box', search: 'Sega Genesis box retail packaging', description: 'Genesis retail box' },
  { id: 'n64-box', search: 'Nintendo 64 box retail packaging', description: 'N64 retail box' },
  { id: 'psx-box', search: 'PlayStation box retail SCPH', description: 'PS1 retail box' },
  { id: 'dreamcast-box', search: 'Dreamcast box retail packaging Sega', description: 'Dreamcast retail box' },
  { id: 'atari2600-box', search: 'Atari 2600 box retail packaging', description: 'Atari 2600 retail box' },
  { id: 'gameboy-box', search: 'Game Boy box retail packaging Nintendo', description: 'Game Boy retail box' },
  { id: 'ps2-box', search: 'PlayStation 2 box retail packaging', description: 'PS2 retail box' },
  { id: 'gamecube-box', search: 'GameCube box retail packaging Nintendo', description: 'GameCube retail box' },
  { id: 'xbox-box', search: 'Xbox box retail packaging Microsoft', description: 'Xbox retail box' },
  { id: 'saturn-box', search: 'Sega Saturn box retail packaging', description: 'Saturn retail box' },
  { id: 'n64-funtastic', search: 'Nintendo 64 Funtastic box color', description: 'N64 Funtastic box' },
];

function searchCommons(searchTerm) {
  return new Promise((resolve, reject) => {
    const apiUrl = `https://commons.wikimedia.org/w/api.php?action=query&list=search&srsearch=${encodeURIComponent(searchTerm)}&srnamespace=6&srlimit=5&format=json`;
    
    https.get(apiUrl, { 
      headers: { 'User-Agent': 'DeweyKnowledgeBase/1.0 (GG Arcade; greg@ggarcade.com)' } 
    }, (res) => {
      let data = '';
      res.on('data', chunk => data += chunk);
      res.on('end', () => {
        try {
          const json = JSON.parse(data);
          const results = json.query.search.map(r => ({
            title: r.title,           // e.g., "File:Xbox-360-Elite-Console.png"
            snippet: r.snippet.replace(/<[^>]*>/g, '').substring(0, 100)
          }));
          resolve(results);
        } catch (e) {
          reject(e);
        }
      });
      res.on('error', reject);
    }).on('error', reject);
  });
}

function delay(ms) {
  return new Promise(resolve => setTimeout(resolve, ms));
}

async function main() {
  console.log('================================================================');
  console.log('  Wikimedia Commons Filename Finder');
  console.log('  Searching for correct filenames for missing items...');
  console.log('================================================================\n');

  const results = [];

  for (let i = 0; i < MISSING_ITEMS.length; i++) {
    const item = MISSING_ITEMS[i];
    console.log(`[${i + 1}/${MISSING_ITEMS.length}] ${item.description}`);
    console.log(`  Search: "${item.search}"`);

    try {
      const matches = await searchCommons(item.search);
      if (matches.length > 0) {
        console.log(`  Found ${matches.length} results:`);
        matches.forEach((m, j) => {
          const marker = j === 0 ? '  ➡️ ' : '     ';
          console.log(`${marker}${m.title}`);
        });
        results.push({
          id: item.id,
          description: item.description,
          bestMatch: matches[0].title.replace('File:', ''),
          allMatches: matches.map(m => m.title.replace('File:', ''))
        });
      } else {
        console.log(`  ❌ No results found`);
        results.push({
          id: item.id,
          description: item.description,
          bestMatch: null,
          allMatches: []
        });
      }
    } catch (err) {
      console.log(`  ❌ Error: ${err.message}`);
      results.push({
        id: item.id,
        description: item.description,
        bestMatch: null,
        allMatches: [],
        error: err.message
      });
    }

    console.log('');
    await delay(300);  // Polite delay
  }

  // Save results
  const outPath = path.join(__dirname, '..', 'logs', 'commons-filename-search-results.json');
  fs.writeFileSync(outPath, JSON.stringify(results, null, 2));
  
  console.log('================================================================');
  console.log('  SUMMARY');
  console.log('================================================================');
  console.log(`  Total searched: ${results.length}`);
  console.log(`  Found:          ${results.filter(r => r.bestMatch).length}`);
  console.log(`  Not found:      ${results.filter(r => !r.bestMatch).length}`);
  console.log(`  Results saved:  ${outPath}`);
  console.log('');

  // Print the mapping table for easy use
  console.log('  RECOMMENDED FILENAME MAPPING:');
  console.log('  ─────────────────────────────');
  results.forEach(r => {
    if (r.bestMatch) {
      console.log(`  ${r.id}: ${r.bestMatch}`);
    } else {
      console.log(`  ${r.id}: ❌ MANUAL SOURCING NEEDED`);
    }
  });
}

main().catch(err => {
  console.error('Fatal error:', err);
  process.exit(1);
});
