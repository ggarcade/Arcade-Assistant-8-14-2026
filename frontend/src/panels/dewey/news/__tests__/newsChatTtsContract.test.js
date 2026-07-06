import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import nodeTest from 'node:test';

const testFn = globalThis.test || nodeTest;

function readNewsSource(fileName) {
  return readFileSync(new URL(`../${fileName}`, import.meta.url), 'utf8');
}

testFn('Dewey news chat uses the shared Dewey TTS profile path', () => {
  const source = readNewsSource('useNewsChat.js');

  assert.match(source, /speakAsDewey/);
  assert.match(source, /stopSpeaking as stopTtsSpeaking/);
  assert.doesNotMatch(source, /voice_id:\s*['"]/);
  assert.doesNotMatch(source, /new Audio\s*\(/);
});
