import assert from 'node:assert/strict';
import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';

import {
  canonicalPlatform,
  isConsoleHardwareQuery,
  normalizeTitle,
  resolveLocalImage,
  resolveFromCatalog,
} from '../gateway/routes/deweySearch.js';

const __filename = fileURLToPath(import.meta.url);
const __dirname = path.dirname(__filename);
const repoRoot = path.resolve(__dirname, '..');
const indexPath = path.join(repoRoot, 'gateway', 'data', 'dewey_art_index.json');

function loadIndex() {
  return JSON.parse(fs.readFileSync(indexPath, 'utf8'));
}

function assertHit(index, title, platform, expectedKey) {
  const result = resolveFromCatalog(title, platform, index);
  assert.equal(result.status, 'hit', `${title} on ${platform} should hit`);
  assert.equal(result.compositeKey, expectedKey);
}

function main() {
  const index = loadIndex();

  const normalizeCases = [
    ['Super Mario Bros. (USA)', 'super mario bros'],
    ['Ms. Pac-Man', 'ms pac man'],
    ['Pac-Man', 'pac man'],
    ['Sonic the Hedgehog (USA, Europe)', 'sonic the hedgehog'],
    ['Super Mario Bros. + Duck Hunt (USA)', 'super mario bros duck hunt'],
  ];
  for (const [input, expected] of normalizeCases) {
    assert.equal(normalizeTitle(input), expected, `normalizeTitle(${input})`);
  }

  assert.equal(canonicalPlatform('nes', index), 'Nintendo Entertainment System');
  assert.equal(canonicalPlatform('super famicom', index), 'Super Nintendo Entertainment System');
  assert.equal(canonicalPlatform('coin-op', index), 'Arcade');

  assertHit(index, 'Pac-Man', 'Arcade', 'pac-man|arcade');
  assertHit(index, 'Ms. Pac-Man', 'Arcade', 'ms. pac-man|arcade');
  assertHit(index, 'Super Mario Bros', 'Nintendo Entertainment System', 'super mario bros.|nintendo entertainment system');
  assertHit(index, 'Super Mario Bros', 'nes', 'super mario bros.|nintendo entertainment system');
  assertHit(index, 'Sonic the Hedgehog', 'Sega Genesis', 'sonic the hedgehog|sega genesis');
  assertHit(index, 'Tetris', 'Nintendo Entertainment System', 'tetris|nintendo entertainment system');
  assertHit(index, 'Super Mario World', 'Super Nintendo Entertainment System', 'super mario world|super nintendo entertainment system');
  assertHit(index, 'Donkey Kong', 'Arcade', 'donkey kong|arcade');

  const pinball = resolveFromCatalog('Mario Pinball Land', 'Game Boy Advance', index);
  assert.equal(pinball.status, 'hit');
  assert.ok(pinball.compositeKey.endsWith('|nintendo game boy advance'));
  assert.ok(!pinball.compositeKey.endsWith('|arcade'));

  assert.equal(isConsoleHardwareQuery('Show me the Dreamcast'), true);
  const dreamcastHardware = resolveLocalImage('Sega Dreamcast', 'Show me the Dreamcast');
  assert.equal(dreamcastHardware?.isConsoleHardware, true);
  assert.equal(dreamcastHardware?.resolvedImageTypeKey, 'console_photo');

  const miss = resolveFromCatalog('A title not in the archive', 'Arcade', index);
  assert.equal(miss.status, 'miss');

  console.log('[Dewey Verify] Catalog exact lookup checks passed.');
}

main();
