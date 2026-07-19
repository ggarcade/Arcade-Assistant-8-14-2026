/**
 * download-pass3-ratelimited.cjs
 * ==============================
 * Retries items that were found on Wikimedia Commons but got HTTP 429 (rate limited).
 * Uses 3-second delay between downloads to be extra polite.
 */

const https = require('https');
const http = require('http');
const fs = require('fs');
const path = require('path');
const { URL } = require('url');

const ART_ROOT = 'W:\\Arcade Assistant Master Build\\Dewey Images Artwork for Arcade Assistant General Questions';
const PREFERRED_WIDTH = 1200;
const DOWNLOAD_DELAY_MS = 3000;  // 3 seconds — extra polite for rate limit recovery

// These items were FOUND on Commons (imageinfo returned data) but download got 429'd
const RETRY_MANIFEST = [
  {
    targetFile: 'Microsoft Xbox Controller-02.jpg',
    targetFolder: 'Microsoft Xbox\\Controller',
    description: 'Xbox Controller S (smaller)',
    commonsFile: 'Xbox-Controller-S-BL.jpg'
  },
  {
    targetFile: 'Nintendo Wii Controller-01.jpg',
    targetFolder: 'Nintendo Wii\\Controller',
    description: 'Wii Remote / Wiimote',
    commonsFile: 'Wiimote-Safety-First.jpg'
  },
  {
    targetFile: 'Nintendo Wii Controller-02.jpg',
    targetFolder: 'Nintendo Wii\\Controller',
    description: 'Wiimote + Nunchuk combo',
    commonsFile: 'Nintendo-Wii-Remote-wNunchuck.jpg'
  },
  {
    targetFile: 'Atari 7800 Controller-01.jpg',
    targetFolder: 'Atari 7800\\Controller',
    description: 'Atari 7800 CX78 controller',
    commonsFile: 'Atari-CX78-7800-Controller-FL.jpg'
  },
  {
    targetFile: 'SNK Neo Geo AES Controller-01.jpg',
    targetFolder: 'SNK Neo Geo AES\\Controller',
    description: 'Neo Geo AES arcade-style joystick',
    commonsFile: 'Neo-Geo-AES-Controller-BL.jpg'
  },
  {
    targetFile: 'Nintendo Entertainment System Zapper-01.jpg',
    targetFolder: 'Nintendo Entertainment System\\Accessories',
    description: 'NES Zapper light gun (orange)',
    commonsFile: 'Nintendo-Entertainment-System-NES-Zapper-Orange-R.jpg'
  },
  {
    targetFile: 'Atari 2600 Paddle-01.jpg',
    targetFolder: 'Atari 2600\\Accessories',
    description: 'Atari 2600 Paddle controllers',
    commonsFile: 'Atari-2600-Paddle-Controller-FR.jpg'
  },
  {
    targetFile: 'Microsoft Xbox DVD Remote-01.jpg',
    targetFolder: 'Microsoft Xbox\\Accessories',
    description: 'Xbox DVD Remote',
    commonsFile: 'Xbox-Remote-wReceiver.jpg'
  },
  {
    targetFile: 'Nintendo Wii Balance Board-01.jpg',
    targetFolder: 'Nintendo Wii\\Accessories',
    description: 'Wii Balance Board',
    commonsFile: 'Wii Balance Board transparent.png'
  },
];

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
          if (pageId === '-1' || !pages[pageId].imageinfo) { resolve({ found: false }); return; }
          const info = pages[pageId].imageinfo[0];
          resolve({ found: true, downloadUrl: info.thumburl || info.url, width: info.thumbwidth || info.width, height: info.thumbheight || info.height, size: info.size });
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
      ws.on('finish', () => { ws.close(); resolve({ size: fs.statSync(destPath).size }); });
      ws.on('error', (e) => { try { fs.unlinkSync(destPath); } catch(x){} reject(e); });
    }).on('error', reject);
  });
}

function delay(ms) { return new Promise(r => setTimeout(r, ms)); }

async function main() {
  console.log('================================================================');
  console.log('  Pass 3: Rate-Limit Retry (3s delays)');
  console.log(`  Retrying ${RETRY_MANIFEST.length} items that got HTTP 429`);
  console.log('================================================================\n');

  let success = 0, fail = 0;

  for (let i = 0; i < RETRY_MANIFEST.length; i++) {
    const item = RETRY_MANIFEST[i];
    const targetPath = path.join(ART_ROOT, item.targetFolder, item.targetFile);
    console.log(`[${i + 1}/${RETRY_MANIFEST.length}] ${item.description}`);
    console.log(`  Source: ${item.commonsFile}`);

    try {
      // Wait before each request to let rate limit recover
      if (i > 0) await delay(DOWNLOAD_DELAY_MS);

      const info = await getCommonsImageInfo(item.commonsFile);
      if (!info.found) { console.log(`  ❌ Not found (unexpected)`); fail++; continue; }

      console.log(`  📐 ${info.width}x${info.height}, ${Math.round(info.size / 1024)}KB`);

      await delay(1000); // Extra pause before download

      const dl = await downloadFile(info.downloadUrl, targetPath);
      console.log(`  ✅ Downloaded: ${Math.round(dl.size / 1024)}KB → ${item.targetFile}`);
      success++;
    } catch (e) {
      console.log(`  ❌ Failed: ${e.message}`);
      fail++;
    }
    console.log('');
  }

  console.log('================================================================');
  console.log(`  ✅ Success: ${success}/${RETRY_MANIFEST.length}`);
  console.log(`  ❌ Failed:  ${fail}/${RETRY_MANIFEST.length}`);
  console.log('================================================================');
}

main().catch(e => { console.error('Fatal:', e); process.exit(1); });
