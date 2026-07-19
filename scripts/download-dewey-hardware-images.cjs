/**
 * download-dewey-hardware-images.cjs
 * ===================================
 * Downloads verified console hardware images from Wikimedia Commons
 * into Dewey's local knowledge base on the W: drive.
 *
 * WHY: Dewey was fetching console hardware photos from Wikipedia at runtime,
 * which was slow, fragile, and sometimes returned wrong images. This script
 * pre-populates the archive with verified, high-resolution images so hardware
 * queries are instant, reliable, and offline-capable.
 *
 * SOURCE: Primarily Evan Amos / Vanamo Media on Wikimedia Commons — studio-quality,
 * public domain photos of virtually every gaming hardware item.
 *
 * USAGE: node scripts/download-dewey-hardware-images.cjs [--dry-run] [--priority 1|2|3]
 *
 * DEPENDS ON: Node.js built-in modules only (https, fs, path, url). No npm packages.
 */

const https = require('https');
const http = require('http');
const fs = require('fs');
const path = require('path');
const { URL } = require('url');

// ============================================================================
// CONFIGURATION
// ============================================================================

const ART_ROOT = 'W:\\Arcade Assistant Master Build\\Dewey Images Artwork for Arcade Assistant General Questions';
const MIN_FILE_SIZE_KB = 50;   // Minimum acceptable file size (relaxed from 200KB — many Evan Amos originals are compressed efficiently)
const PREFERRED_WIDTH = 1200;  // Request this width from Wikimedia API (will get original if smaller)
const DOWNLOAD_DELAY_MS = 500; // Polite delay between downloads (respect Wikimedia rate limits)

// ============================================================================
// FULL ASSET MANIFEST — 80 images mapped to Wikimedia Commons filenames
// ============================================================================
// Each entry: { targetFile, targetFolder, commonsFile, description, priority, action }
//
// commonsFile = the filename on Wikimedia Commons (without "File:" prefix)
// These are primarily Evan Amos studio shots (public domain).
//
// Priority: 1 = REPLACE (wrong images), 2 = UPGRADE/FILL, 3 = FILL (accessories/packaging)
// Action: "replace" = delete existing + download, "upgrade" = overwrite with better, "fill" = new file

const MANIFEST = [

  // =========================================================================
  // 🔴 PRIORITY 1: REPLACE — Wrong Images
  // =========================================================================

  // Microsoft Xbox 360 — current files show original Xbox, not 360
  {
    targetFile: 'Microsoft Xbox 360 Console-01.jpg',
    targetFolder: 'Microsoft Xbox 360\\Console Photo',
    commonsFile: 'Xbox-360-Pro-wController.png',
    description: 'Xbox 360 white console (front/hero)',
    priority: 1, action: 'replace'
  },
  {
    targetFile: 'Microsoft Xbox 360 Console-02.jpg',
    targetFolder: 'Microsoft Xbox 360\\Console Photo',
    commonsFile: 'Xbox-360-Elite-wController.png',
    description: 'Xbox 360 Elite black model',
    priority: 1, action: 'replace'
  },

  // SNK Neo Geo AES — may show Neo Geo CD instead
  {
    targetFile: 'SNK Neo Geo AES Console-01.jpg',
    targetFolder: 'SNK Neo Geo AES\\Console Photo',
    commonsFile: 'Neo-Geo-AES-Console-Set.jpg',
    description: 'Neo Geo AES home console (black, large)',
    priority: 1, action: 'replace'
  },
  {
    targetFile: 'SNK Neo Geo AES Console-02.jpg',
    targetFolder: 'SNK Neo Geo AES\\Console Photo',
    commonsFile: 'Neo-Geo-AES-Console-wController.jpg',
    description: 'Neo Geo AES with controller',
    priority: 1, action: 'replace'
  },

  // =========================================================================
  // 🟡 PRIORITY 2: UPGRADE — Console Photos Too Small (under 100KB)
  // =========================================================================

  // NES (64KB + 74KB — both need upgrade)
  {
    targetFile: 'Nintendo Entertainment System Console-01.jpg',
    targetFolder: 'Nintendo Entertainment System\\Console Photo',
    commonsFile: 'NES-Console-Set.jpg',
    description: 'NES front-loader console + controller',
    priority: 2, action: 'upgrade'
  },
  {
    targetFile: 'Nintendo Entertainment System Console-02.jpg',
    targetFolder: 'Nintendo Entertainment System\\Console Photo',
    commonsFile: 'NES-101-Console-Set.jpg',
    description: 'NES top-loader (NES-101)',
    priority: 2, action: 'upgrade'
  },

  // Microsoft Xbox (85KB + 104KB)
  {
    targetFile: 'Microsoft Xbox Console-01.jpg',
    targetFolder: 'Microsoft Xbox\\Console Photo',
    commonsFile: 'Xbox-Console-wDuke-Controller.jpg',
    description: 'Original Xbox console (front)',
    priority: 2, action: 'upgrade'
  },
  {
    targetFile: 'Microsoft Xbox Console-02.jpg',
    targetFolder: 'Microsoft Xbox\\Console Photo',
    commonsFile: 'Xbox-Console-Set.jpg',
    description: 'Xbox with controller',
    priority: 2, action: 'upgrade'
  },

  // Sony PSP (92KB + 80KB)
  {
    targetFile: 'Sony PSP Console-01.jpg',
    targetFolder: 'Sony PSP\\Console Photo',
    commonsFile: 'PSP-1000.jpg',
    description: 'PSP-1000 (front, screen on)',
    priority: 2, action: 'upgrade'
  },
  {
    targetFile: 'Sony PSP Console-02.jpg',
    targetFolder: 'Sony PSP\\Console Photo',
    commonsFile: 'Sony-PSP-1000-Body.jpg',
    description: 'PSP alternate angle',
    priority: 2, action: 'upgrade'
  },

  // Atari Jaguar (79KB + 101KB)
  {
    targetFile: 'Atari Jaguar Console-01.jpg',
    targetFolder: 'Atari Jaguar\\Console Photo',
    commonsFile: 'Atari-Jaguar-Console-Set.jpg',
    description: 'Jaguar console (front)',
    priority: 2, action: 'upgrade'
  },
  {
    targetFile: 'Atari Jaguar Console-02.jpg',
    targetFolder: 'Atari Jaguar\\Console Photo',
    commonsFile: 'Atari-Jaguar-Console-wController.jpg',
    description: 'Jaguar with controller',
    priority: 2, action: 'upgrade'
  },

  // Sega 32X (85KB + 96KB)
  {
    targetFile: 'Sega 32X Console-01.jpg',
    targetFolder: 'Sega 32X\\Console Photo',
    commonsFile: 'Sega-Genesis-Model2-32X.jpg',
    description: '32X mushroom add-on (mounted on Genesis)',
    priority: 2, action: 'upgrade'
  },
  {
    targetFile: 'Sega 32X Console-02.jpg',
    targetFolder: 'Sega 32X\\Console Photo',
    commonsFile: 'Sega-32X-Console-Set.jpg',
    description: '32X standalone unit',
    priority: 2, action: 'upgrade'
  },

  // Sega CD (95KB + 87KB)
  {
    targetFile: 'Sega CD Console-01.jpg',
    targetFolder: 'Sega CD\\Console Photo',
    commonsFile: 'Sega-CD-Model1-Set.jpg',
    description: 'Sega CD Model 1 (under Genesis)',
    priority: 2, action: 'upgrade'
  },
  {
    targetFile: 'Sega CD Console-02.jpg',
    targetFolder: 'Sega CD\\Console Photo',
    commonsFile: 'Sega-CD-Model2-Set.jpg',
    description: 'Sega CD Model 2 (side-by-side)',
    priority: 2, action: 'upgrade'
  },

  // Sega Dreamcast (Console-02 only — 40KB, tiny)
  {
    targetFile: 'Sega Dreamcast Console-02.jpg',
    targetFolder: 'Sega Dreamcast\\Console Photo',
    commonsFile: 'Dreamcast-Console-Set.jpg',
    description: 'Dreamcast with controller + VMU',
    priority: 2, action: 'upgrade'
  },

  // Sony PS3 (Console-02 only — 65KB)
  {
    targetFile: 'Sony Playstation 3 Console-02.jpg',
    targetFolder: 'Sony Playstation 3\\Console Photo',
    commonsFile: 'PS3-Slim-Console-Set.jpg',
    description: 'PS3 Slim model',
    priority: 2, action: 'upgrade'
  },

  // =========================================================================
  // 🟡 PRIORITY 2: FILL — Controller Photos (Tier 1 — 15 consoles)
  // =========================================================================

  // Sega Dreamcast controllers
  {
    targetFile: 'Sega Dreamcast Controller-01.jpg',
    targetFolder: 'Sega Dreamcast\\Controller',
    commonsFile: 'Dreamcast-Controller-wVMU.jpg',
    description: 'Standard white Dreamcast controller',
    priority: 2, action: 'fill'
  },
  {
    targetFile: 'Sega Dreamcast Controller-02.jpg',
    targetFolder: 'Sega Dreamcast\\Controller',
    commonsFile: 'Sega-Dreamcast-Controller-wVMU-Mod-FR.jpg',
    description: 'Dreamcast controller with VMU inserted',
    priority: 2, action: 'fill'
  },

  // NES controllers
  {
    targetFile: 'Nintendo Entertainment System Controller-01.jpg',
    targetFolder: 'Nintendo Entertainment System\\Controller',
    commonsFile: 'NES-Controller-Flat.jpg',
    description: 'NES rectangular controller',
    priority: 2, action: 'fill'
  },
  {
    targetFile: 'Nintendo Entertainment System Controller-02.jpg',
    targetFolder: 'Nintendo Entertainment System\\Controller',
    commonsFile: 'NES-Dogbone-Controller.jpg',
    description: 'NES dogbone controller (NES-101)',
    priority: 2, action: 'fill'
  },

  // SNES controller
  {
    targetFile: 'Super Nintendo Entertainment System Controller-01.jpg',
    targetFolder: 'Super Nintendo Entertainment System\\Controller',
    commonsFile: 'SNES-Controller.jpg',
    description: 'Super NES controller (purple/gray)',
    priority: 2, action: 'fill'
  },

  // Sega Genesis controllers
  {
    targetFile: 'Sega Genesis Controller-01.jpg',
    targetFolder: 'Sega Genesis\\Controller',
    commonsFile: 'Sega-Genesis-3button-controller.jpg',
    description: 'Genesis 3-button controller',
    priority: 2, action: 'fill'
  },
  {
    targetFile: 'Sega Genesis Controller-02.jpg',
    targetFolder: 'Sega Genesis\\Controller',
    commonsFile: 'Sega-Genesis-6But-Cont.jpg',
    description: 'Genesis 6-button fighting controller',
    priority: 2, action: 'fill'
  },

  // Nintendo 64 controller
  {
    targetFile: 'Nintendo 64 Controller-01.jpg',
    targetFolder: 'Nintendo 64\\Controller',
    commonsFile: 'N64-Controller-Gray.jpg',
    description: 'N64 gray trident controller',
    priority: 2, action: 'fill'
  },

  // Sony PlayStation controllers
  {
    targetFile: 'Sony Playstation Controller-01.jpg',
    targetFolder: 'Sony Playstation\\Controller',
    commonsFile: 'PSX-Original-Controller.jpg',
    description: 'Original PS1 controller (no analog)',
    priority: 2, action: 'fill'
  },
  {
    targetFile: 'Sony Playstation Controller-02.jpg',
    targetFolder: 'Sony Playstation\\Controller',
    commonsFile: 'PSX-DualShock-Controller.jpg',
    description: 'PS1 DualShock (analog sticks)',
    priority: 2, action: 'fill'
  },

  // Sony PlayStation 2 controller
  {
    targetFile: 'Sony Playstation 2 Controller-01.jpg',
    targetFolder: 'Sony Playstation 2\\Controller',
    commonsFile: 'PS2-DualShock-2-Controller-Flat.jpg',
    description: 'DualShock 2 controller',
    priority: 2, action: 'fill'
  },

  // Nintendo GameCube controllers
  {
    targetFile: 'Nintendo GameCube Controller-01.jpg',
    targetFolder: 'Nintendo GameCube\\Controller',
    commonsFile: 'GameCube-Controller-Indigo.jpg',
    description: 'GameCube standard purple controller',
    priority: 2, action: 'fill'
  },
  {
    targetFile: 'Nintendo GameCube Controller-02.jpg',
    targetFolder: 'Nintendo GameCube\\Controller',
    commonsFile: 'Nintendo-GameCube-Wavebird-Silver.jpg',
    description: 'GameCube WaveBird wireless controller',
    priority: 2, action: 'fill'
  },

  // Sega Saturn controller
  {
    targetFile: 'Sega Saturn Controller-01.jpg',
    targetFolder: 'Sega Saturn\\Controller',
    commonsFile: 'Sega-Saturn-Controller-Mk-II-PAL.jpg',
    description: 'Saturn standard controller',
    priority: 2, action: 'fill'
  },

  // Atari 2600 controller
  {
    targetFile: 'Atari 2600 Controller-01.jpg',
    targetFolder: 'Atari 2600\\Controller',
    commonsFile: 'Atari-2600-Joystick.jpg',
    description: 'CX40 joystick',
    priority: 2, action: 'fill'
  },

  // Microsoft Xbox controllers
  {
    targetFile: 'Microsoft Xbox Controller-01.jpg',
    targetFolder: 'Microsoft Xbox\\Controller',
    commonsFile: 'Xbox-Duke-Controller.jpg',
    description: 'Xbox "Duke" controller (original large)',
    priority: 2, action: 'fill'
  },
  {
    targetFile: 'Microsoft Xbox Controller-02.jpg',
    targetFolder: 'Microsoft Xbox\\Controller',
    commonsFile: 'Xbox-Controller-S.jpg',
    description: 'Xbox Controller S (smaller)',
    priority: 2, action: 'fill'
  },

  // Nintendo Wii controllers
  {
    targetFile: 'Nintendo Wii Controller-01.jpg',
    targetFolder: 'Nintendo Wii\\Controller',
    commonsFile: 'Wii-Remote-Wiimote.jpg',
    description: 'Wii Remote (Wiimote)',
    priority: 2, action: 'fill'
  },
  {
    targetFile: 'Nintendo Wii Controller-02.jpg',
    targetFolder: 'Nintendo Wii\\Controller',
    commonsFile: 'Wii-Nunchuk-and-Wiimote.jpg',
    description: 'Wiimote + Nunchuk combo',
    priority: 2, action: 'fill'
  },

  // Nintendo GBA controller (the handheld IS the controller)
  {
    targetFile: 'Nintendo Game Boy Advance Controller-01.jpg',
    targetFolder: 'Nintendo Game Boy Advance\\Controller',
    commonsFile: 'Game-Boy-Advance-1stGen.jpg',
    description: 'GBA front (showing buttons/d-pad)',
    priority: 2, action: 'fill'
  },

  // =========================================================================
  // 🟡 PRIORITY 2: FILL — Controller Photos (Tier 2 — 11 consoles)
  // =========================================================================

  {
    targetFile: 'Sony Playstation 3 Controller-01.jpg',
    targetFolder: 'Sony Playstation 3\\Controller',
    commonsFile: 'PS3-DualShock3.jpg',
    description: 'DualShock 3 / SixAxis controller',
    priority: 2, action: 'fill'
  },
  {
    targetFile: 'Microsoft Xbox 360 Controller-01.jpg',
    targetFolder: 'Microsoft Xbox 360\\Controller',
    commonsFile: 'Xbox-360-Controller-White.jpg',
    description: 'Xbox 360 white wireless controller',
    priority: 2, action: 'fill'
  },
  {
    targetFile: 'Sega Master System Controller-01.jpg',
    targetFolder: 'Sega Master System\\Controller',
    commonsFile: 'Sega-Master-System-Controllers.jpg',
    description: 'Master System Control Pad',
    priority: 2, action: 'fill'
  },
  {
    targetFile: 'Atari 7800 Controller-01.jpg',
    targetFolder: 'Atari 7800\\Controller',
    commonsFile: 'Atari-7800-ProLine-Joystick.jpg',
    description: 'Atari 7800 ProLine joystick',
    priority: 2, action: 'fill'
  },
  {
    targetFile: 'Atari Jaguar Controller-01.jpg',
    targetFolder: 'Atari Jaguar\\Controller',
    commonsFile: 'Atari-Jaguar-Controller.jpg',
    description: 'Jaguar controller (with number pad)',
    priority: 2, action: 'fill'
  },
  {
    targetFile: 'NEC TurboGrafx-16 Controller-01.jpg',
    targetFolder: 'NEC TurboGrafx-16\\Controller',
    commonsFile: 'TurboGrafx-16-Controller.jpg',
    description: 'TurboGrafx-16 pad',
    priority: 2, action: 'fill'
  },
  {
    targetFile: 'ColecoVision Controller-01.jpg',
    targetFolder: 'ColecoVision\\Controller',
    commonsFile: 'ColecoVision-Controller-Flat.jpg',
    description: 'ColecoVision controller (number pad + joystick)',
    priority: 2, action: 'fill'
  },
  {
    targetFile: 'Mattel Intellivision Controller-01.jpg',
    targetFolder: 'Mattel Intellivision\\Controller',
    commonsFile: 'Intellivision-Controller.jpg',
    description: 'Intellivision controller (gold disc)',
    priority: 2, action: 'fill'
  },
  {
    targetFile: 'Nintendo Virtual Boy Controller-01.jpg',
    targetFolder: 'Nintendo Virtual Boy\\Controller',
    commonsFile: 'Virtual-Boy-Controller.jpg',
    description: 'Virtual Boy controller',
    priority: 2, action: 'fill'
  },
  {
    targetFile: 'Panasonic 3DO Controller-01.jpg',
    targetFolder: 'Panasonic 3DO\\Controller',
    commonsFile: '3DO-FZ1-Controller.jpg',
    description: '3DO FZ-1 controller',
    priority: 2, action: 'fill'
  },
  {
    targetFile: 'SNK Neo Geo AES Controller-01.jpg',
    targetFolder: 'SNK Neo Geo AES\\Controller',
    commonsFile: 'Neo-Geo-AES-Joystick-Controller.jpg',
    description: 'Neo Geo AES arcade-style joystick',
    priority: 2, action: 'fill'
  },

  // =========================================================================
  // 🟢 PRIORITY 3: FILL — Key Accessories
  // =========================================================================

  // Dreamcast VMU
  {
    targetFile: 'Sega Dreamcast VMU-01.jpg',
    targetFolder: 'Sega Dreamcast\\Accessories',
    commonsFile: 'Dreamcast-VMU.jpg',
    description: 'VMU (Visual Memory Unit)',
    priority: 3, action: 'fill'
  },

  // NES Accessories
  {
    targetFile: 'Nintendo Entertainment System Zapper-01.jpg',
    targetFolder: 'Nintendo Entertainment System\\Accessories',
    commonsFile: 'NES-Zapper-Orange.jpg',
    description: 'NES Zapper light gun (orange)',
    priority: 3, action: 'fill'
  },
  {
    targetFile: 'Nintendo Entertainment System ROB-01.jpg',
    targetFolder: 'Nintendo Entertainment System\\Accessories',
    commonsFile: 'NES-ROB.jpg',
    description: 'R.O.B. (Robotic Operating Buddy)',
    priority: 3, action: 'fill'
  },
  {
    targetFile: 'Nintendo Entertainment System Power Pad-01.jpg',
    targetFolder: 'Nintendo Entertainment System\\Accessories',
    commonsFile: 'NES-Power-Pad.jpg',
    description: 'NES Power Pad floor mat',
    priority: 3, action: 'fill'
  },

  // SNES Accessories
  {
    targetFile: 'Super Nintendo Entertainment System Super Scope-01.jpg',
    targetFolder: 'Super Nintendo Entertainment System\\Accessories',
    commonsFile: 'Nintendo-Super-Scope-Set.jpg',
    description: 'SNES Super Scope light gun',
    priority: 3, action: 'fill'
  },
  {
    targetFile: 'Super Nintendo Entertainment System Mouse-01.jpg',
    targetFolder: 'Super Nintendo Entertainment System\\Accessories',
    commonsFile: 'SNES-Mouse-and-Pad.jpg',
    description: 'SNES Mouse + pad',
    priority: 3, action: 'fill'
  },

  // N64 Accessories
  {
    targetFile: 'Nintendo 64 Rumble Pak-01.jpg',
    targetFolder: 'Nintendo 64\\Accessories',
    commonsFile: 'N64-Rumble-Pak.jpg',
    description: 'N64 Rumble Pak',
    priority: 3, action: 'fill'
  },
  {
    targetFile: 'Nintendo 64 Controller Pak-01.jpg',
    targetFolder: 'Nintendo 64\\Accessories',
    commonsFile: 'N64-Controller-Pak.jpg',
    description: 'N64 Controller Pak (memory)',
    priority: 3, action: 'fill'
  },
  {
    targetFile: 'Nintendo 64 Transfer Pak-01.jpg',
    targetFolder: 'Nintendo 64\\Accessories',
    commonsFile: 'N64-Transfer-Pak.jpg',
    description: 'N64 Transfer Pak',
    priority: 3, action: 'fill'
  },

  // PlayStation Accessories
  {
    targetFile: 'Sony Playstation Memory Card-01.jpg',
    targetFolder: 'Sony Playstation\\Accessories',
    commonsFile: 'PSX-Memory-Card.jpg',
    description: 'PS1 Memory Card',
    priority: 3, action: 'fill'
  },
  {
    targetFile: 'Sony Playstation Multitap-01.jpg',
    targetFolder: 'Sony Playstation\\Accessories',
    commonsFile: 'PlayStation-Multitap-Adaptor.jpg',
    description: 'PS1 Multitap adapter',
    priority: 3, action: 'fill'
  },

  // PS2 Accessories
  {
    targetFile: 'Sony Playstation 2 Memory Card-01.jpg',
    targetFolder: 'Sony Playstation 2\\Accessories',
    commonsFile: 'PS2-Memory-Card.jpg',
    description: 'PS2 Memory Card (8MB)',
    priority: 3, action: 'fill'
  },
  {
    targetFile: 'Sony Playstation 2 EyeToy-01.jpg',
    targetFolder: 'Sony Playstation 2\\Accessories',
    commonsFile: 'EyeToy-Camera.jpg',
    description: 'PS2 EyeToy camera',
    priority: 3, action: 'fill'
  },

  // GameCube Accessories
  {
    targetFile: 'Nintendo GameCube Memory Card-01.jpg',
    targetFolder: 'Nintendo GameCube\\Accessories',
    commonsFile: 'Nintendo-GameCube-Memory-Card-59.jpg',
    description: 'GameCube Memory Card (59 block)',
    priority: 3, action: 'fill'
  },
  {
    targetFile: 'Nintendo GameCube GBA Player-01.jpg',
    targetFolder: 'Nintendo GameCube\\Accessories',
    commonsFile: 'Game-Boy-Player-Attached.jpg',
    description: 'GameCube GBA Player (base unit)',
    priority: 3, action: 'fill'
  },

  // Sega Saturn 3D Pad
  {
    targetFile: 'Sega Saturn 3D Pad-01.jpg',
    targetFolder: 'Sega Saturn\\Accessories',
    commonsFile: 'Sega-Saturn-3D-Controller.jpg',
    description: 'Saturn 3D Control Pad',
    priority: 3, action: 'fill'
  },

  // Atari 2600 Paddle
  {
    targetFile: 'Atari 2600 Paddle-01.jpg',
    targetFolder: 'Atari 2600\\Accessories',
    commonsFile: 'Atari-2600-Paddle-Controllers.jpg',
    description: 'Atari 2600 Paddle controllers (pair)',
    priority: 3, action: 'fill'
  },

  // Xbox DVD Remote
  {
    targetFile: 'Microsoft Xbox DVD Remote-01.jpg',
    targetFolder: 'Microsoft Xbox\\Accessories',
    commonsFile: 'Xbox-DVD-Remote.jpg',
    description: 'Xbox DVD Remote',
    priority: 3, action: 'fill'
  },

  // Wii Accessories
  {
    targetFile: 'Nintendo Wii Balance Board-01.jpg',
    targetFolder: 'Nintendo Wii\\Accessories',
    commonsFile: 'Wii-Balance-Board.jpg',
    description: 'Wii Balance Board',
    priority: 3, action: 'fill'
  },
  {
    targetFile: 'Nintendo Wii Classic Controller-01.jpg',
    targetFolder: 'Nintendo Wii\\Accessories',
    commonsFile: 'Wii-Classic-Controller-White.jpg',
    description: 'Wii Classic Controller',
    priority: 3, action: 'fill'
  },

  // =========================================================================
  // 🟢 PRIORITY 3: FILL — Console Packaging (Retail Boxes)
  // =========================================================================

  {
    targetFile: 'Nintendo Entertainment System Box-01.jpg',
    targetFolder: 'Nintendo Entertainment System\\Console Packaging',
    commonsFile: 'NES-Console-Set-Box.jpg',
    description: 'NES Action Set box (gray, Zapper + R.O.B.)',
    priority: 3, action: 'fill'
  },
  {
    targetFile: 'Super Nintendo Entertainment System Box-01.jpg',
    targetFolder: 'Super Nintendo Entertainment System\\Console Packaging',
    commonsFile: 'SNES-Console-Box.jpg',
    description: 'SNES retail box (Super Set)',
    priority: 3, action: 'fill'
  },
  {
    targetFile: 'Sega Genesis Box-01.jpg',
    targetFolder: 'Sega Genesis\\Console Packaging',
    commonsFile: 'Sega-Genesis-Console-Box.jpg',
    description: 'Genesis "Welcome to the Next Level" box',
    priority: 3, action: 'fill'
  },
  {
    targetFile: 'Nintendo 64 Box-01.jpg',
    targetFolder: 'Nintendo 64\\Console Packaging',
    commonsFile: 'N64-Console-Box.jpg',
    description: 'N64 blue/orange retail box',
    priority: 3, action: 'fill'
  },
  {
    targetFile: 'Sony Playstation Box-01.jpg',
    targetFolder: 'Sony Playstation\\Console Packaging',
    commonsFile: 'PSX-Console-Box.jpg',
    description: 'PlayStation gray retail box (SCPH-1001)',
    priority: 3, action: 'fill'
  },
  {
    targetFile: 'Sega Dreamcast Box-01.jpg',
    targetFolder: 'Sega Dreamcast\\Console Packaging',
    commonsFile: 'Dreamcast-Console-Box.jpg',
    description: 'Dreamcast white box with orange swirl',
    priority: 3, action: 'fill'
  },
  {
    targetFile: 'Atari 2600 Box-01.jpg',
    targetFolder: 'Atari 2600\\Console Packaging',
    commonsFile: 'Atari-2600-Console-Box.jpg',
    description: 'Atari 2600 wood-panel era box',
    priority: 3, action: 'fill'
  },
  {
    targetFile: 'Nintendo Game Boy Box-01.jpg',
    targetFolder: 'Nintendo Game Boy\\Console Packaging',
    commonsFile: 'Game-Boy-Console-Box.jpg',
    description: 'Game Boy green/white retail box',
    priority: 3, action: 'fill'
  },
  {
    targetFile: 'Sony Playstation 2 Box-01.jpg',
    targetFolder: 'Sony Playstation 2\\Console Packaging',
    commonsFile: 'PS2-Console-Box.jpg',
    description: 'PS2 dark blue retail box',
    priority: 3, action: 'fill'
  },
  {
    targetFile: 'Nintendo GameCube Box-01.jpg',
    targetFolder: 'Nintendo GameCube\\Console Packaging',
    commonsFile: 'GameCube-Console-Box.jpg',
    description: 'GameCube indigo retail box',
    priority: 3, action: 'fill'
  },
  {
    targetFile: 'Microsoft Xbox Box-01.jpg',
    targetFolder: 'Microsoft Xbox\\Console Packaging',
    commonsFile: 'Xbox-Console-Box.jpg',
    description: 'Xbox green/black retail box',
    priority: 3, action: 'fill'
  },
  {
    targetFile: 'Sega Saturn Box-01.jpg',
    targetFolder: 'Sega Saturn\\Console Packaging',
    commonsFile: 'Sega-Saturn-Console-Box.jpg',
    description: 'Saturn black retail box',
    priority: 3, action: 'fill'
  },
  {
    targetFile: 'Nintendo 64 Box-02.jpg',
    targetFolder: 'Nintendo 64\\Console Packaging',
    commonsFile: 'N64-Funtastic-Console-Box.jpg',
    description: 'N64 Funtastic color variant box',
    priority: 3, action: 'fill'
  },
];

// ============================================================================
// DOWNLOAD ENGINE
// ============================================================================

/**
 * Query Wikimedia Commons API for image info (URL, dimensions, size).
 * Uses the imageinfo API to get the direct download URL at a preferred width.
 */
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
            found: true,
            filename: commonsFilename,
            // WHY thumburl: Wikimedia generates a resized version at our preferred width.
            // If the original is smaller, thumburl may not exist — fall back to original url.
            downloadUrl: info.thumburl || info.url,
            originalUrl: info.url,
            width: info.thumbwidth || info.width,
            height: info.thumbheight || info.height,
            size: info.size,
            mime: info.mime
          });
        } catch (e) {
          reject(new Error(`Failed to parse API response for ${commonsFilename}: ${e.message}`));
        }
      });
      res.on('error', reject);
    }).on('error', reject);
  });
}

/**
 * Download a file from a URL to a local path.
 * Follows redirects (Wikimedia often 301/302s to the actual CDN).
 */
function downloadFile(url, destPath, maxRedirects = 5) {
  return new Promise((resolve, reject) => {
    if (maxRedirects <= 0) {
      reject(new Error('Too many redirects'));
      return;
    }

    const parsedUrl = new URL(url);
    const protocol = parsedUrl.protocol === 'https:' ? https : http;

    protocol.get(url, {
      headers: { 'User-Agent': 'DeweyKnowledgeBase/1.0 (GG Arcade; greg@ggarcade.com)' }
    }, (res) => {
      // Follow redirects
      if (res.statusCode >= 300 && res.statusCode < 400 && res.headers.location) {
        const redirectUrl = res.headers.location.startsWith('http')
          ? res.headers.location
          : `${parsedUrl.protocol}//${parsedUrl.host}${res.headers.location}`;
        resolve(downloadFile(redirectUrl, destPath, maxRedirects - 1));
        return;
      }

      if (res.statusCode !== 200) {
        reject(new Error(`HTTP ${res.statusCode} for ${url}`));
        return;
      }

      const dir = path.dirname(destPath);
      fs.mkdirSync(dir, { recursive: true });

      const fileStream = fs.createWriteStream(destPath);
      res.pipe(fileStream);

      fileStream.on('finish', () => {
        fileStream.close();
        const stats = fs.statSync(destPath);
        resolve({ path: destPath, size: stats.size });
      });

      fileStream.on('error', (err) => {
        fs.unlinkSync(destPath);
        reject(err);
      });
    }).on('error', reject);
  });
}

/**
 * Polite delay between downloads to respect Wikimedia rate limits.
 */
function delay(ms) {
  return new Promise(resolve => setTimeout(resolve, ms));
}

// ============================================================================
// MAIN EXECUTION
// ============================================================================

async function main() {
  const args = process.argv.slice(2);
  const dryRun = args.includes('--dry-run');
  const priorityFilter = args.find(a => a.startsWith('--priority'));
  const filterPriority = priorityFilter ? parseInt(priorityFilter.split('=')[1] || args[args.indexOf('--priority') + 1]) : null;

  console.log('==========================================================');
  console.log('  Dewey Knowledge Base — Console Hardware Image Downloader');
  console.log('==========================================================');
  console.log(`  Art Root: ${ART_ROOT}`);
  console.log(`  Mode: ${dryRun ? 'DRY RUN (no files written)' : 'LIVE DOWNLOAD'}`);
  console.log(`  Priority Filter: ${filterPriority ? `P${filterPriority} only` : 'All priorities'}`);
  console.log(`  Total assets in manifest: ${MANIFEST.length}`);
  console.log('');

  // Verify art root exists
  if (!fs.existsSync(ART_ROOT)) {
    console.error(`❌ Art root not found: ${ART_ROOT}`);
    console.error('   Is the W: drive mounted?');
    process.exit(1);
  }

  // Filter manifest by priority if requested
  const items = filterPriority
    ? MANIFEST.filter(m => m.priority === filterPriority)
    : MANIFEST;

  console.log(`Processing ${items.length} assets...\n`);

  const results = { success: [], failed: [], notFound: [], skipped: [] };

  for (let i = 0; i < items.length; i++) {
    const item = items[i];
    const targetPath = path.join(ART_ROOT, item.targetFolder, item.targetFile);
    const priorityLabel = item.priority === 1 ? '🔴' : item.priority === 2 ? '🟡' : '🟢';

    console.log(`[${i + 1}/${items.length}] ${priorityLabel} ${item.action.toUpperCase()} | ${item.description}`);
    console.log(`  Source: commons:${item.commonsFile}`);
    console.log(`  Target: ${targetPath}`);

    if (dryRun) {
      console.log(`  ⏭️  DRY RUN — skipped\n`);
      results.skipped.push(item);
      continue;
    }

    try {
      // Step 1: Query Wikimedia Commons for image info
      const info = await getCommonsImageInfo(item.commonsFile);

      if (!info.found) {
        console.log(`  ⚠️  NOT FOUND on Commons — needs manual sourcing`);
        results.notFound.push({ ...item, reason: 'Not found on Wikimedia Commons' });
        console.log('');
        await delay(DOWNLOAD_DELAY_MS);
        continue;
      }

      console.log(`  📐 ${info.width}x${info.height} | ${Math.round(info.size / 1024)}KB | ${info.mime}`);

      // Step 2: Download the image
      const dlResult = await downloadFile(info.downloadUrl, targetPath);
      const dlSizeKB = Math.round(dlResult.size / 1024);

      if (dlSizeKB < MIN_FILE_SIZE_KB) {
        console.log(`  ⚠️  Downloaded but too small (${dlSizeKB}KB < ${MIN_FILE_SIZE_KB}KB minimum)`);
        results.failed.push({ ...item, reason: `Too small: ${dlSizeKB}KB`, downloadedSize: dlSizeKB });
      } else {
        console.log(`  ✅ Downloaded: ${dlSizeKB}KB`);
        results.success.push({ ...item, downloadedSize: dlSizeKB, width: info.width, height: info.height });
      }

    } catch (err) {
      console.log(`  ❌ ERROR: ${err.message}`);
      results.failed.push({ ...item, reason: err.message });
    }

    console.log('');
    await delay(DOWNLOAD_DELAY_MS);
  }

  // ========================================================================
  // REPORT
  // ========================================================================

  console.log('\n==========================================================');
  console.log('  DOWNLOAD REPORT');
  console.log('==========================================================');
  console.log(`  ✅ Success:   ${results.success.length}`);
  console.log(`  ⚠️  Not Found: ${results.notFound.length}`);
  console.log(`  ❌ Failed:    ${results.failed.length}`);
  console.log(`  ⏭️  Skipped:   ${results.skipped.length}`);
  console.log(`  📊 Total:     ${items.length}`);
  console.log('');

  if (results.notFound.length > 0) {
    console.log('  ⚠️  NOT FOUND (need manual sourcing or alternate Commons filename):');
    results.notFound.forEach(r => {
      console.log(`     - ${r.description} (commons:${r.commonsFile})`);
    });
    console.log('');
  }

  if (results.failed.length > 0) {
    console.log('  ❌ FAILED:');
    results.failed.forEach(r => {
      console.log(`     - ${r.description}: ${r.reason}`);
    });
    console.log('');
  }

  // Save report to file
  const reportPath = path.join(__dirname, '..', 'logs', 'dewey-hardware-download-report.json');
  fs.mkdirSync(path.dirname(reportPath), { recursive: true });
  fs.writeFileSync(reportPath, JSON.stringify(results, null, 2));
  console.log(`  📄 Full report saved: ${reportPath}`);
  console.log('');

  // Return exit code based on results
  if (results.failed.length > 0 || results.notFound.length > 0) {
    console.log('  ⚡ Some items need attention. Review the report above.');
    process.exit(results.failed.length > 0 ? 1 : 0);
  } else {
    console.log('  🎉 All items downloaded successfully!');
  }
}

main().catch(err => {
  console.error('Fatal error:', err);
  process.exit(1);
});
