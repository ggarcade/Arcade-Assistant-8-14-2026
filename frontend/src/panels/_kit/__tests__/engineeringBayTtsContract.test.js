import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import nodeTest from 'node:test';

const testFn = globalThis.test || nodeTest;

function readKitSource(fileName) {
  return readFileSync(new URL(`../${fileName}`, import.meta.url), 'utf8');
}

testFn('Engineering Bay TTS resolves persona voice profiles before direct voice IDs', () => {
  const source = readKitSource('EngineeringBaySidebar.jsx');

  assert.match(source, /const getPersonaTtsOptions = \(persona = \{\}\) =>/);
  assert.match(source, /if \(persona\.voiceProfile\) return \{ voice_profile: persona\.voiceProfile \};/);
  assert.match(source, /if \(persona\.voiceId\) return \{ voice_id: persona\.voiceId \};/);
  assert.doesNotMatch(source, /const ttsOpts = persona\.voiceId/);
});
