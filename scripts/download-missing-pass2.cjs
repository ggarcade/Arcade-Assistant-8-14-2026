/**
 * download-missing-pass2.cjs — UPDATED with researcher-verified filenames
 * ========================================================================
 * Second pass: downloads items that failed pass 1 using verified filenames
 * from Wikimedia Commons API research.
 */

const https = require('https');
const http = require('http');
const fs = require('fs');
const path = require('path');
const { URL } = require('url');

const ART_ROOT = 'W:\\Arcade Assistant Master Build\\Dewey Images Artwork for Arcade Assistant General Questions';
const PREFERRED_WIDTH = 1200;
const DOWNLOAD_DELAY_MS = 400;

// Researcher-verified filenames — ordered by confidence (best first)
const PASS2_MANIFEST = [

  // ===== P1 MISSES =====
  {
    targetFile: 'Microsoft Xbox 360 Console-02.jpg',
    targetFolder: 'Microsoft Xbox 360\\Console Photo',
    description: 'Xbox 360 Elite black console',
    candidates: ['Xbox-360-Elite-wController.jpg', 'Xbox-360-S-Console-Set.jpg', 'Xbox-360-Slim-Console-Set.jpg']
  },
  {
    targetFile: 'SNK Neo Geo AES Console-02.jpg',
    targetFolder: 'SNK Neo Geo AES\\Console Photo',
    description: 'Neo Geo AES alternate (front-left view)',
    candidates: ['Neo-Geo-AES-FL.png', 'SNK-Neo-Geo-AES.jpg']
  },

  // ===== P2 CONSOLE PHOTO MISSES =====
  {
    targetFile: 'Microsoft Xbox Console-01.jpg',
    targetFolder: 'Microsoft Xbox\\Console Photo',
    description: 'Original Xbox console',
    candidates: ['Xbox-Console-Set.png', 'Xbox-Console-wDuke-R.jpg']
  },
  {
    targetFile: 'Microsoft Xbox Console-02.jpg',
    targetFolder: 'Microsoft Xbox\\Console Photo',
    description: 'Xbox console with Duke controller (alt angle)',
    candidates: ['Xbox-Console-wDuke-R.jpg', 'Xbox-Console-Set.png']
  },
  {
    targetFile: 'Sony PSP Console-01.jpg',
    targetFolder: 'Sony PSP\\Console Photo',
    description: 'PSP-1000 handheld',
    candidates: ['Psp-1000.jpg', 'Sony-PSP-1000-Body.jpg', 'PSP-1000.jpg']
  },
  {
    targetFile: 'Sony PSP Console-02.jpg',
    targetFolder: 'Sony PSP\\Console Photo',
    description: 'PSP alternate angle',
    candidates: ['Sony-PSP-1000-Body.jpg', 'Psp-1000.jpg', 'PSP-2000.jpg', 'PSP-3000-Piano-Black.jpg']
  },
  {
    targetFile: 'Atari Jaguar Console-02.jpg',
    targetFolder: 'Atari Jaguar\\Console Photo',
    description: 'Jaguar with controller',
    candidates: ['Atari-Jaguar-wController-R.jpg', 'Atari-Jaguar-Console-Set.jpg']
  },
  {
    targetFile: 'Sega 32X Console-02.jpg',
    targetFolder: 'Sega 32X\\Console Photo',
    description: '32X unit',
    candidates: ['Sega-Genesis-32X-04.jpg', 'Sega-Genesis-Model2-32X.png', 'Sega-32X-Console-Set.jpg']
  },

  // ===== P2 CONTROLLER MISSES =====
  {
    targetFile: 'Sega Dreamcast Controller-01.jpg',
    targetFolder: 'Sega Dreamcast\\Controller',
    description: 'Dreamcast controller standard white',
    candidates: ['Sega-Dreamcast-Controller-FL.jpg', 'Dreamcast-Controller-FL.jpg']
  },
  {
    targetFile: 'Sega Dreamcast Controller-02.jpg',
    targetFolder: 'Sega Dreamcast\\Controller',
    description: 'Dreamcast controller with VMU',
    candidates: ['Sega-Dreamcast-Controller-wVMU-FL.jpg', 'Sega-Dreamcast-Cont-n-VMU.jpg']
  },
  {
    targetFile: 'Nintendo Entertainment System Controller-02.jpg',
    targetFolder: 'Nintendo Entertainment System\\Controller',
    description: 'NES dogbone controller',
    candidates: ['NES-Dogbone-Controller-Flat.jpg', 'NES-Dogbone-Controller.jpg', 'Nintendo-Famicom-NES-Dogbone-Controller-FL.jpg']
  },
  {
    targetFile: 'Sega Genesis Controller-01.jpg',
    targetFolder: 'Sega Genesis\\Controller',
    description: 'Genesis 3-button controller',
    candidates: ['Sega-Genesis-3But-Cont.jpg', 'Sega-Genesis-3button-controller.jpg', 'Sega-Genesis-Controller-FL.jpg']
  },
  {
    targetFile: 'Sony Playstation 2 Controller-01.jpg',
    targetFolder: 'Sony Playstation 2\\Controller',
    description: 'PS2 DualShock 2 controller',
    candidates: ['PS2-DualShock2.jpg', 'DualShock 2.jpg', 'PlayStation2-DualShock2.png', 'PS2-DualShock-2-Controller-Flat.jpg']
  },
  {
    targetFile: 'Nintendo GameCube Controller-01.jpg',
    targetFolder: 'Nintendo GameCube\\Controller',
    description: 'GameCube controller indigo/purple',
    candidates: ['GameCube controller.png', 'Gamecube-controller.jpg', 'GameCube-Controller-Indigo.jpg', 'Nintendo-GameCube-Controller.jpg']
  },
  {
    targetFile: 'Sega Saturn Controller-01.jpg',
    targetFolder: 'Sega Saturn\\Controller',
    description: 'Sega Saturn standard controller',
    candidates: ['Sega-Saturn-Controller-NA-Mk-II-FL.jpg', 'Sega-Saturn-Controller-Mk-I-NA-FL.jpg', 'Sega-Saturn-Controller.jpg']
  },
  {
    targetFile: 'Microsoft Xbox Controller-02.jpg',
    targetFolder: 'Microsoft Xbox\\Controller',
    description: 'Xbox Controller S (smaller)',
    candidates: ['Xbox-Controller-S-BL.jpg', 'Xbox-Controller-S.jpg']
  },
  {
    targetFile: 'Nintendo Wii Controller-01.jpg',
    targetFolder: 'Nintendo Wii\\Controller',
    description: 'Wii Remote / Wiimote',
    candidates: ['Wiimote-Safety-First.jpg', 'Wiimote-with-Motionplus-Attach.jpg', 'Wii-Remote.jpg', 'Wiimote.jpg']
  },
  {
    targetFile: 'Nintendo Wii Controller-02.jpg',
    targetFolder: 'Nintendo Wii\\Controller',
    description: 'Wiimote + Nunchuk combo',
    candidates: ['Nintendo-Wii-Remote-wNunchuck.jpg', 'Wii-Nunchuk-and-Wiimote.jpg']
  },
  {
    targetFile: 'Microsoft Xbox 360 Controller-01.jpg',
    targetFolder: 'Microsoft Xbox 360\\Controller',
    description: 'Xbox 360 white wireless controller',
    candidates: ['Xbox-360-Wireless-Controller-White.jpg', 'Xbox-360-S-Controller.jpg', 'Xbox-360-Controller-Black.jpg']
  },
  {
    targetFile: 'Atari 7800 Controller-01.jpg',
    targetFolder: 'Atari 7800\\Controller',
    description: 'Atari 7800 controller/joystick',
    candidates: ['Atari-CX78-7800-Controller-FL.jpg', 'Atari-7800-ProLine-Joystick.jpg', 'Atari-7800-Controller.jpg']
  },
  {
    targetFile: 'ColecoVision Controller-01.jpg',
    targetFolder: 'ColecoVision\\Controller',
    description: 'ColecoVision controller',
    candidates: ['ColecoVision-Controller-FR.jpg', 'ColecoVision-wController-L.jpg', 'ColecoVision-Controller-Flat.jpg']
  },
  {
    targetFile: 'Panasonic 3DO Controller-01.jpg',
    targetFolder: 'Panasonic 3DO\\Controller',
    description: '3DO controller',
    candidates: ['3DO-101M-Controller.jpg', '3DO-FZ1-Console-Set.jpg', '3DO-FZ1-Controller.jpg']
  },
  {
    targetFile: 'SNK Neo Geo AES Controller-01.jpg',
    targetFolder: 'SNK Neo Geo AES\\Controller',
    description: 'Neo Geo AES arcade-style joystick',
    candidates: ['Neo-Geo-AES-Controller-BL.jpg', 'Neo-Geo-Advanced-Controller.jpg', 'Neo-Geo-AES-Joystick-Controller.jpg']
  },

  // ===== P3 ACCESSORY MISSES =====
  {
    targetFile: 'Nintendo Entertainment System Zapper-01.jpg',
    targetFolder: 'Nintendo Entertainment System\\Accessories',
    description: 'NES Zapper light gun (orange)',
    candidates: ['Nintendo-Entertainment-System-NES-Zapper-Orange-R.jpg', 'NES-Zapper-Orange.jpg', 'NES-Zapper.jpg']
  },
  {
    targetFile: 'Nintendo Entertainment System Power Pad-01.jpg',
    targetFolder: 'Nintendo Entertainment System\\Accessories',
    description: 'NES Power Pad floor mat',
    candidates: ['NES-Power-Pad.jpg', 'NES-PowerPad.jpg', 'Nintendo-Power-Pad.jpg']
  },
  {
    targetFile: 'Super Nintendo Entertainment System Super Scope-01.jpg',
    targetFolder: 'Super Nintendo Entertainment System\\Accessories',
    description: 'SNES Super Scope light gun',
    candidates: ['Nintendo-scope.jpg', 'Nintendo-Scope.jpg', 'Nintendo-Super-Scope-Set.jpg', 'Super-Scope.jpg', 'Nintendo-Super-Scope.jpg']
  },
  {
    targetFile: 'Sony Playstation 2 Memory Card-01.jpg',
    targetFolder: 'Sony Playstation 2\\Accessories',
    description: 'PS2 Memory Card (8MB)',
    candidates: ['PS2-Memory-Card.jpg', 'Memory Card for PlayStation 2.jpg', 'PlayStation-2-Memory-Card.jpg']
  },
  {
    targetFile: 'Sony Playstation 2 EyeToy-01.jpg',
    targetFolder: 'Sony Playstation 2\\Accessories',
    description: 'PS2 EyeToy camera',
    candidates: ['PS2-Eyetoy.jpg', 'EyeToy.png', 'EyeToy camera 2.jpg', 'EyeToy-Camera.jpg']
  },
  {
    targetFile: 'Nintendo GameCube Memory Card-01.jpg',
    targetFolder: 'Nintendo GameCube\\Accessories',
    description: 'GameCube Memory Card',
    candidates: ['Nintendo GameCube memory card.png', 'GameCube-Memory-Card.jpg', 'Nintendo-GameCube-Memory-Card-59.jpg']
  },
  {
    targetFile: 'Nintendo GameCube GBA Player-01.jpg',
    targetFolder: 'Nintendo GameCube\\Accessories',
    description: 'GameCube GBA Player',
    candidates: ['GameCube-Game-Boy-Player.jpg', 'Game-Boy-Advance-Player.jpg', 'Game-Boy-Player-Attached.jpg']
  },
  {
    targetFile: 'Atari 2600 Paddle-01.jpg',
    targetFolder: 'Atari 2600\\Accessories',
    description: 'Atari 2600 Paddle controllers',
    candidates: ['Atari-2600-Paddle-Controller-FR.jpg', 'Atari-2600-Paddle-Controllers.jpg']
  },
  {
    targetFile: 'Microsoft Xbox DVD Remote-01.jpg',
    targetFolder: 'Microsoft Xbox\\Accessories',
    description: 'Xbox DVD Remote',
    candidates: ['Xbox-Remote-wReceiver.jpg', 'Xbox-DVD-Remote.jpg']
  },
  {
    targetFile: 'Nintendo Wii Balance Board-01.jpg',
    targetFolder: 'Nintendo Wii\\Accessories',
    description: 'Wii Balance Board',
    candidates: ['Wii Balance Board transparent.png', 'Wii-Balance-Board.png', 'Wii-Balance-Board.jpg']
  },

  // ===== P3 CONSOLE PACKAGING — these are genuinely rare on Commons =====
  // We'll try but expect most to fail. That's OK — these are Priority 3.
  {
    targetFile: 'Nintendo Entertainment System Box-01.jpg',
    targetFolder: 'Nintendo Entertainment System\\Console Packaging',
    description: 'NES retail box',
    candidates: ['NES-Console-Box-Art.jpg', 'NES-Action-Set-Box.jpg', 'NES-Box.jpg']
  },
  {
    targetFile: 'Super Nintendo Entertainment System Box-01.jpg',
    targetFolder: 'Super Nintendo Entertainment System\\Console Packaging',
    description: 'SNES retail box',
    candidates: ['SNES-Console-Box.jpg', 'SNES-Box.jpg', 'Super-Nintendo-Box.jpg']
  },
  {
    targetFile: 'Sega Genesis Box-01.jpg',
    targetFolder: 'Sega Genesis\\Console Packaging',
    description: 'Genesis retail box',
    candidates: ['Sega-Genesis-Box.jpg', 'Sega-Genesis-Console-Box.jpg', 'Genesis-Box.jpg']
  },
  {
    targetFile: 'Nintendo 64 Box-01.jpg',
    targetFolder: 'Nintendo 64\\Console Packaging',
    description: 'N64 retail box',
    candidates: ['N64-Console-Box.jpg', 'Nintendo-64-Box.jpg', 'N64-Box.jpg']
  },
  {
    targetFile: 'Sony Playstation Box-01.jpg',
    targetFolder: 'Sony Playstation\\Console Packaging',
    description: 'PlayStation retail box',
    candidates: ['PSX-Console-Box.jpg', 'PlayStation-Box.jpg', 'PSX-Box.jpg']
  },
  {
    targetFile: 'Sega Dreamcast Box-01.jpg',
    targetFolder: 'Sega Dreamcast\\Console Packaging',
    description: 'Dreamcast retail box',
    candidates: ['Dreamcast-Box.jpg', 'Dreamcast-Console-Box.jpg', 'Sega-Dreamcast-Box.jpg']
  },
  {
    targetFile: 'Atari 2600 Box-01.jpg',
    targetFolder: 'Atari 2600\\Console Packaging',
    description: 'Atari 2600 retail box',
    candidates: ['Atari-2600-Box.jpg', 'Atari-2600-Console-Box.jpg', 'Atari-VCS-Box.jpg']
  },
  {
    targetFile: 'Nintendo Game Boy Box-01.jpg',
    targetFolder: 'Nintendo Game Boy\\Console Packaging',
    description: 'Game Boy retail box',
    candidates: ['Game-Boy-Box.jpg', 'Game-Boy-Console-Box.jpg', 'Nintendo-Game-Boy-Box.jpg']
  },
  {
    targetFile: 'Sony Playstation 2 Box-01.jpg',
    targetFolder: 'Sony Playstation 2\\Console Packaging',
    description: 'PS2 retail box',
    candidates: ['PS2-Console-Box.jpg', 'PlayStation-2-Box.jpg', 'PS2-Box.jpg']
  },
  {
    targetFile: 'Nintendo GameCube Box-01.jpg',
    targetFolder: 'Nintendo GameCube\\Console Packaging',
    description: 'GameCube retail box',
    candidates: ['GameCube-Box.jpg', 'GameCube-Console-Box.jpg', 'Nintendo-GameCube-Box.jpg']
  },
  {
    targetFile: 'Microsoft Xbox Box-01.jpg',
    targetFolder: 'Microsoft Xbox\\Console Packaging',
    description: 'Xbox retail box',
    candidates: ['Xbox-Box.jpg', 'Xbox-Console-Box.jpg', 'Microsoft-Xbox-Box.jpg']
  },
  {
    targetFile: 'Sega Saturn Box-01.jpg',
    targetFolder: 'Sega Saturn\\Console Packaging',
    description: 'Saturn retail box',
    candidates: ['Sega-Saturn-Box.jpg', 'Saturn-Box.jpg', 'Sega-Saturn-Console-Box.jpg']
  },
  {
    targetFile: 'Nintendo 64 Box-02.jpg',
    targetFolder: 'Nintendo 64\\Console Packaging',
    description: 'N64 Funtastic color variant box',
    candidates: ['N64-Funtastic-Box.jpg', 'N64-Funtastic-Console-Box.jpg', 'Nintendo-64-Funtastic.jpg']
  },
];

// ============================================================================
// ENGINE
// ============================================================================

function getCommonsImageInfo(commonsFilename) {
  return new Promise((resolve, reject) => {
    const apiUrl = `https://commons.wikimedia.org/w/api.php?action=query&titles=File:${encodeURIComponent(commonsFilename)}&prop=imageinfo&iiprop=url|size|mime&iiurlwidth=${PREFERRED_WIDTH}&format=json`;
    https.get(apiUrl, { headers: { 'User-Agent': 'DeweyKnowledgeBase/1.0 (GG Arcade; greg@ggarcade.com)' } }, (res) => {
      let data = '';
      res.on('data', chunk => data += chunk);
      res.on('end', () => {
        try {
          const json = JSON.parse(data);
          const pages = json.query.pages;
          const pageId = Object.keys(pages)[0];
          if (pageId === '-1' || !pages[pageId].imageinfo) {
            resolve({ found: false, filename: commonsFilename });
            return;
          }
          const info = pages[pageId].imageinfo[0];
          resolve({
            found: true, filename: commonsFilename,
            downloadUrl: info.thumburl || info.url, originalUrl: info.url,
            width: info.thumbwidth || info.width, height: info.thumbheight || info.height,
            size: info.size, mime: info.mime
          });
        } catch (e) { reject(e); }
      });
      res.on('error', reject);
    }).on('error', reject);
  });
}

function downloadFile(url, destPath, maxRedirects = 5) {
  return new Promise((resolve, reject) => {
    if (maxRedirects <= 0) { reject(new Error('Too many redirects')); return; }
    const parsedUrl = new URL(url);
    const protocol = parsedUrl.protocol === 'https:' ? https : http;
    protocol.get(url, { headers: { 'User-Agent': 'DeweyKnowledgeBase/1.0 (GG Arcade; greg@ggarcade.com)' } }, (res) => {
      if (res.statusCode >= 300 && res.statusCode < 400 && res.headers.location) {
        const rUrl = res.headers.location.startsWith('http') ? res.headers.location : `${parsedUrl.protocol}//${parsedUrl.host}${res.headers.location}`;
        resolve(downloadFile(rUrl, destPath, maxRedirects - 1)); return;
      }
      if (res.statusCode !== 200) { reject(new Error(`HTTP ${res.statusCode}`)); return; }
      fs.mkdirSync(path.dirname(destPath), { recursive: true });
      const ws = fs.createWriteStream(destPath);
      res.pipe(ws);
      ws.on('finish', () => { ws.close(); resolve({ path: destPath, size: fs.statSync(destPath).size }); });
      ws.on('error', (e) => { fs.unlinkSync(destPath); reject(e); });
    }).on('error', reject);
  });
}

function delay(ms) { return new Promise(r => setTimeout(r, ms)); }

async function main() {
  console.log('================================================================');
  console.log('  Pass 2: Researcher-Verified Filenames');
  console.log('  Trying multiple candidates per item (best first)');
  console.log(`  Total items: ${PASS2_MANIFEST.length}`);
  console.log('================================================================\n');

  const results = { success: [], notFound: [], failed: [] };

  for (let i = 0; i < PASS2_MANIFEST.length; i++) {
    const item = PASS2_MANIFEST[i];
    const targetPath = path.join(ART_ROOT, item.targetFolder, item.targetFile);
    console.log(`[${i + 1}/${PASS2_MANIFEST.length}] ${item.description}`);

    let downloaded = false;
    for (const candidate of item.candidates) {
      const info = await getCommonsImageInfo(candidate);
      if (info.found) {
        console.log(`  ✅ HIT: ${candidate} (${info.width}x${info.height}, ${Math.round(info.size / 1024)}KB)`);
        try {
          const dl = await downloadFile(info.downloadUrl, targetPath);
          console.log(`  📥 Saved: ${Math.round(dl.size / 1024)}KB → ${item.targetFile}`);
          results.success.push({ ...item, commonsFile: candidate, sizeKB: Math.round(dl.size / 1024), width: info.width, height: info.height });
          downloaded = true;
          break;
        } catch (e) {
          console.log(`  ⚠️  Download failed: ${e.message}`);
        }
      }
      await delay(200);
    }

    if (!downloaded) {
      console.log(`  ❌ ALL candidates missed`);
      results.notFound.push(item);
    }
    console.log('');
    await delay(DOWNLOAD_DELAY_MS);
  }

  console.log('================================================================');
  console.log('  PASS 2 RESULTS');
  console.log('================================================================');
  console.log(`  ✅ Downloaded: ${results.success.length}`);
  console.log(`  ❌ Still missing: ${results.notFound.length}`);
  console.log(`  📊 Total: ${PASS2_MANIFEST.length}\n`);

  if (results.notFound.length > 0) {
    console.log('  STILL MISSING (need manual sourcing or are not on Wikimedia Commons):');
    results.notFound.forEach(r => console.log(`     - ${r.description} → ${r.targetFile}`));
    console.log('');
  }

  if (results.success.length > 0) {
    console.log('  SUCCESSFULLY DOWNLOADED:');
    results.success.forEach(r => console.log(`     ✅ ${r.description} (${r.sizeKB}KB, ${r.width}x${r.height}) ← ${r.commonsFile}`));
    console.log('');
  }

  const reportPath = path.join(__dirname, '..', 'logs', 'dewey-hardware-pass2-report.json');
  fs.writeFileSync(reportPath, JSON.stringify(results, null, 2));
  console.log(`  📄 Report: ${reportPath}`);
}

main().catch(e => { console.error('Fatal:', e); process.exit(1); });
