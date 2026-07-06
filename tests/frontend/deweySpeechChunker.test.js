import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';

import { describe, expect, it } from '@jest/globals';

import {
  createDeweySpeechChunker,
  DEWEY_SPEECH_CHUNKER_LIMITS,
} from '../../frontend/src/panels/dewey/deweySpeechChunker.js';

const __filename = fileURLToPath(import.meta.url);
const repoRoot = path.resolve(path.dirname(__filename), '..', '..');
const deweyPanelSource = fs.readFileSync(
  path.join(repoRoot, 'frontend', 'src', 'panels', 'dewey', 'DeweyPanel.jsx'),
  'utf8'
);

describe('Dewey speech chunker', () => {
  it('emits the first completed sentence and trims Dewey filler only once', () => {
    const chunker = createDeweySpeechChunker();

    const chunks = chunker.push('Absolutely, Pac-Man arrived in 1980. It mattered fast. Cabinets followed.');

    expect(chunks).toEqual([
      'Pac-Man arrived in 1980.',
      'It mattered fast. Cabinets followed.',
    ]);
  });

  it('uses the 160 character first-chunk rule at a word boundary', () => {
    const chunker = createDeweySpeechChunker();
    const longLead = `${'This cabinet story keeps moving through the arcade floor with enough context '.repeat(3)}before a sentence ending appears`;

    const chunks = chunker.push(longLead);

    expect(chunks).toHaveLength(1);
    expect(chunks[0].length).toBeLessThanOrEqual(DEWEY_SPEECH_CHUNKER_LIMITS.firstChunkTargetChars);
    expect(chunks[0]).toMatch(/\S$/);
    expect(chunker.getState().buffer.length).toBeGreaterThan(0);
  });

  it('enforces the shared sentence and character cap across the queue', () => {
    const chunker = createDeweySpeechChunker({ maxSentences: 3, maxChars: 90 });

    const chunks = [
      ...chunker.push('First sentence sets context. Second sentence adds detail. Third sentence closes it. Fourth sentence should not play.'),
      ...chunker.finish(),
    ];
    const spoken = chunks.join(' ');

    expect(spoken).toContain('First sentence sets context.');
    expect(spoken).toContain('Second sentence adds detail.');
    expect(spoken).toContain('Third sentence closes it.');
    expect(spoken).not.toContain('Fourth sentence should not play.');
    expect(spoken.length).toBeLessThanOrEqual(90);
    expect(chunker.getState().closed).toBe(true);
  });

  it('flushes the final partial sentence when the stream ends', () => {
    const chunker = createDeweySpeechChunker();

    expect(chunker.push('Robotron uses twin sticks')).toEqual([]);
    expect(chunker.finish()).toEqual(['Robotron uses twin sticks']);
  });
});

describe('Dewey panel streamed speech contract', () => {
  it('feeds reply deltas into the queue before the stream done event', () => {
    const deltaIndex = deweyPanelSource.indexOf('onReplyDelta?.(delta)');
    const doneIndex = deweyPanelSource.indexOf('parsed?.done && parsed.target_gem');

    expect(deweyPanelSource).toContain("createSpeechStream({ voice_profile: 'dewey', turnId })");
    expect(deweyPanelSource).toContain('createDeweySpeechChunker({');
    expect(deltaIndex).toBeGreaterThan(-1);
    expect(doneIndex).toBeGreaterThan(-1);
    expect(deltaIndex).toBeLessThan(doneIndex);
  });

  it('removes Dewey chat one-shot speech while preserving stopSpeaking cancellation paths', () => {
    const sendMessageIndex = deweyPanelSource.indexOf('const sendMessage = () =>');
    const interruptInSendIndex = deweyPanelSource.indexOf('interruptSpeech()', sendMessageIndex);
    const respondInSendIndex = deweyPanelSource.indexOf('deweyRespond(message)', sendMessageIndex);
    const recordingStartIndex = deweyPanelSource.indexOf('const handleGemRecordingStart = useCallback');
    const interruptInRecordingIndex = deweyPanelSource.indexOf('interruptSpeech()', recordingStartIndex);

    expect(deweyPanelSource).not.toContain('speakAsDewey(speechText)');
    expect(interruptInSendIndex).toBeGreaterThan(sendMessageIndex);
    expect(interruptInSendIndex).toBeLessThan(respondInSendIndex);
    expect(interruptInRecordingIndex).toBeGreaterThan(recordingStartIndex);
  });
});
