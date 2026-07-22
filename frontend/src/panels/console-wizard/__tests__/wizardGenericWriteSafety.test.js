import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';

const source = readFileSync(new URL('../ConsoleWizardPanel.jsx', import.meta.url), 'utf8');

test('generic Wizard writes require the reviewed backend preview token', () => {
  assert.match(source, /wizardGenericPreviewTokensRef = useRef\(\{\}\)/);
  assert.match(source, /wizardGenericPreviewTokensRef\.current\[normalizedEmulator\]/);
  assert.match(source, /Refresh and review this emulator preview before applying changes/);
});

test('generic apply and restore submit explicit confirmation and one-use tokens', () => {
  assert.match(source, /JSON\.stringify\(\{ patch, preview_id: previewId, confirmed: true \}\)/);
  assert.match(source, /JSON\.stringify\(\{ preview_id: previewId, confirmed: true \}\)/);
  assert.match(source, /data\.restore_preview_id/);
});

test('execution-card and restore writes carry backend preview fingerprints', () => {
  assert.match(source, /previewFingerprint: response\?\.preview_fingerprint \|\| null/);
  assert.match(source, /preview_fingerprint: previewResult\.previewFingerprint/);
  assert.match(source, /preview_fingerprint: preview\?\.preview_fingerprint/);
  assert.match(source, /confirmed: true/);
});
