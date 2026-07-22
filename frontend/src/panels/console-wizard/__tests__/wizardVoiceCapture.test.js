/**
 * Regression coverage for Wizard voice capture.
 *
 * Runs with the repo's Jest command and uses source assertions to avoid adding
 * browser MediaRecorder mocks to the test stack:
 *   npm test -- frontend/src/panels/console-wizard/__tests__/wizardVoiceCapture.test.js
 */

import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';

function readSource(fileName) {
  return readFileSync(new URL(`../${fileName}`, import.meta.url), 'utf8');
}

function readKitSource(fileName) {
  return readFileSync(new URL(`../../_kit/${fileName}`, import.meta.url), 'utf8');
}

test('Wiz-owned mic handler is preferred over the shared gateway mic', () => {
  const sidebarSource = readKitSource('EngineeringBaySidebar.jsx');
  assert.match(
    sidebarSource,
    /const activeMicHandlers = micHandlers \|\| defaultMic;/,
    'EngineeringBaySidebar must use Wizard micHandlers before its shared /ws/audio handler',
  );
  assert.doesNotMatch(
    sidebarSource,
    /startListeningRef\.current\?\.\(\)/,
    'EngineeringBaySidebar must not retain a competing Web Speech listener',
  );
});

test('Wizard voice recorder tolerates natural pauses before auto-stop', () => {
  const panelSource = readSource('useWizardVoice.js');

  assert.match(panelSource, /const WIZ_VOICE_MIN_CAPTURE_MS = 2500;/);
  assert.match(panelSource, /const WIZ_VOICE_SILENCE_DURATION_MS = 3500;/);
  assert.match(panelSource, /const WIZ_VOICE_HARD_STOP_MS = 20000;/);
  assert.match(panelSource, /const WIZ_VOICE_SILENCE_THRESHOLD = 0\.006;/);
  assert.match(
    panelSource,
    /elapsed > WIZ_VOICE_MIN_CAPTURE_MS && silenceMs > WIZ_VOICE_SILENCE_DURATION_MS/,
    'auto-stop must require both minimum capture time and a longer silence window',
  );
});

test('Wizard voice stop waits for pending chunks before final transcription signal', () => {
  const panelSource = readSource('useWizardVoice.js');

  assert.match(panelSource, /pendingVoiceChunkPromisesRef = useRef\(new Set\(\)\)/);
  assert.match(panelSource, /recorder\.onstop = async \(\) =>/);
  assert.match(panelSource, /await Promise\.allSettled\(pendingChunks\);/);
  assert.match(
    panelSource,
    /sendVoiceMessage\(\{ type: 'stop_recording', lastSequence: chunkSequenceRef\.current \}\);/,
    'stop_recording must include the last emitted chunk sequence',
  );
  assert.doesNotMatch(
    panelSource,
    /sendVoiceMessage\(\{ type: 'stop_recording' \}\);/,
    'stopVoiceRecording must not finalize STT before MediaRecorder emits its final dataavailable chunk',
  );
});

test('Wizard microphone transcripts are explicitly marked as voice turns', () => {
  const panelSource = readSource('useWizardVoice.js');

  assert.match(
    panelSource,
    /wizSendRef\.current\(text, \{ turnMode: 'voice' \}\)/,
    'the authoritative backend voice-write guard depends on the microphone path carrying x-turn-mode=voice',
  );
});
