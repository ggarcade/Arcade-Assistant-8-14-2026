import { afterEach, beforeEach, describe, expect, it, jest } from '@jest/globals';

import {
  createSpeechStream,
  getTtsDiagnostics,
  resetTtsDiagnostics,
  speakAsDewey,
} from '../../frontend/src/services/ttsClient.js';
import { createDeweySpeechChunker } from '../../frontend/src/panels/dewey/deweySpeechChunker.js';

let originalFetch;
let originalAudio;
let originalWindow;
let originalSpeechSynthesisUtterance;
let originalCreateObjectUrl;
let originalRevokeObjectUrl;
let ttsRequests;
let providerResponses;
let lightSignals;
let browserSpoken;
let objectUrlSeq;

const flush = async (cycles = 6) => {
  for (let i = 0; i < cycles; i += 1) {
    await Promise.resolve();
    await new Promise(resolve => setTimeout(resolve, 0));
  }
};

const audioResponse = (label = 'audio') => new Response(
  new Blob([label], { type: 'audio/mpeg' }),
  { status: 200, headers: { 'content-type': 'audio/mpeg' } }
);

const jsonResponse = (body, status = 200) => new Response(JSON.stringify(body), {
  status,
  headers: { 'content-type': 'application/json' },
});

class FakeAudio {
  static instances = [];

  constructor() {
    this.readyState = 0;
    this.paused = true;
    this.currentTime = 0;
    this.preload = '';
    this.loop = false;
    this.volume = 1;
    this.pauseCalls = 0;
    FakeAudio.instances.push(this);
  }

  set src(value) {
    this._src = value;
    queueMicrotask(() => {
      this.readyState = 4;
      if (typeof this.oncanplay === 'function') {
        this.oncanplay();
      }
    });
  }

  get src() {
    return this._src;
  }

  play() {
    this.paused = false;
    this.readyState = 4;
    if (typeof this.onplaying === 'function') {
      this.onplaying();
    }
    return Promise.resolve();
  }

  pause() {
    this.paused = true;
    this.pauseCalls += 1;
  }

  end() {
    this.paused = true;
    if (typeof this.onended === 'function') {
      this.onended();
    }
  }
}

class FakeUtterance {
  constructor(text) {
    this.text = text;
    this.rate = 1;
    this.pitch = 1;
  }
}

function installBrowserSpeechMock() {
  const speechSynthesis = {
    speaking: false,
    getVoices: jest.fn(() => []),
    cancel: jest.fn(() => {
      speechSynthesis.speaking = false;
    }),
    speak: jest.fn((utterance) => {
      browserSpoken.push(utterance.text);
      speechSynthesis.speaking = true;
      queueMicrotask(() => {
        if (typeof utterance.onstart === 'function') utterance.onstart();
        queueMicrotask(() => {
          speechSynthesis.speaking = false;
          if (typeof utterance.onend === 'function') utterance.onend();
        });
      });
    }),
  };

  global.window = {
    speechSynthesis,
    SpeechSynthesisUtterance: FakeUtterance,
  };
  global.SpeechSynthesisUtterance = FakeUtterance;
}

function installFetchMock() {
  global.fetch = jest.fn(async (url, init = {}) => {
    const urlText = String(url);
    if (urlText.includes('/api/cabinet/lighting/speaking')) {
      lightSignals.push(JSON.parse(init.body || '{}'));
      return jsonResponse({ ok: true });
    }

    if (urlText.includes('/api/voice/tts')) {
      ttsRequests.push(JSON.parse(init.body || '{}'));
      const next = providerResponses.length > 0
        ? providerResponses.shift()
        : audioResponse(`audio-${ttsRequests.length}`);
      return typeof next === 'function' ? next() : next;
    }

    return jsonResponse({ ok: true });
  });
}

describe('createSpeechStream', () => {
  beforeEach(() => {
    originalFetch = global.fetch;
    originalAudio = global.Audio;
    originalWindow = global.window;
    originalSpeechSynthesisUtterance = global.SpeechSynthesisUtterance;
    originalCreateObjectUrl = URL.createObjectURL;
    originalRevokeObjectUrl = URL.revokeObjectURL;
    ttsRequests = [];
    providerResponses = [];
    lightSignals = [];
    browserSpoken = [];
    objectUrlSeq = 0;

    FakeAudio.instances = [];
    global.Audio = FakeAudio;
    URL.createObjectURL = jest.fn(() => {
      objectUrlSeq += 1;
      return `blob:stream-${objectUrlSeq}`;
    });
    URL.revokeObjectURL = jest.fn();
    installBrowserSpeechMock();
    installFetchMock();
    resetTtsDiagnostics('speech stream test setup');
  });

  afterEach(() => {
    resetTtsDiagnostics('speech stream test teardown');
    global.fetch = originalFetch;
    global.Audio = originalAudio;
    global.window = originalWindow;
    global.SpeechSynthesisUtterance = originalSpeechSynthesisUtterance;
    URL.createObjectURL = originalCreateObjectUrl;
    URL.revokeObjectURL = originalRevokeObjectUrl;
    jest.restoreAllMocks();
  });

  it('plays enqueued chunks strictly in order', async () => {
    const stream = createSpeechStream({ voice_profile: 'dewey' });

    stream.enqueue('First chunk.');
    stream.enqueue('Second chunk.');
    stream.finish();
    await flush();

    expect(ttsRequests.map(request => request.text)).toEqual(['First chunk.', 'Second chunk.']);
    expect(FakeAudio.instances).toHaveLength(1);
    expect(FakeAudio.instances[0].src).toBe('blob:stream-1');

    FakeAudio.instances[0].end();
    await flush();

    expect(FakeAudio.instances).toHaveLength(2);
    expect(FakeAudio.instances[1].src).toBe('blob:stream-2');

    FakeAudio.instances[1].end();
    await stream.done;

    expect(getTtsDiagnostics().speechStream).toMatchObject({
      chunksEnqueued: 2,
      chunksFetched: 2,
      chunksPlayed: 2,
      cancelled: false,
    });
  });

  it('prefetches the next chunk while the current chunk is still playing', async () => {
    const stream = createSpeechStream({ voice_profile: 'dewey' });

    stream.enqueue('Chunk one.');
    await flush();

    expect(FakeAudio.instances).toHaveLength(1);
    expect(FakeAudio.instances[0].paused).toBe(false);
    expect(ttsRequests.map(request => request.text)).toEqual(['Chunk one.']);

    stream.enqueue('Chunk two.');
    await flush();

    expect(ttsRequests.map(request => request.text)).toEqual(['Chunk one.', 'Chunk two.']);
    expect(FakeAudio.instances).toHaveLength(1);

    stream.cancel();
    await stream.done;
  });

  it('cancels active playback and prevents later chunks from playing', async () => {
    const stream = createSpeechStream({ voice_profile: 'dewey' });

    stream.enqueue('Cancelable chunk.');
    stream.enqueue('Queued chunk.');
    await flush();

    stream.cancel();
    await stream.done;
    await flush();

    expect(FakeAudio.instances[0].pauseCalls).toBe(1);
    expect(FakeAudio.instances).toHaveLength(1);
    expect(getTtsDiagnostics().speechStream).toMatchObject({
      active: false,
      cancelled: true,
    });
  });

  it('continues remaining chunks in browser voice after a provider failure', async () => {
    providerResponses = [
      audioResponse('first'),
      jsonResponse({ code: 'TTS_PROVIDER_ERROR', message: 'provider down' }, 500),
    ];
    const stream = createSpeechStream({ voice_profile: 'dewey' });

    stream.enqueue('Provider chunk.');
    stream.enqueue('Fallback chunk.');
    stream.enqueue('Browser-only chunk.');
    stream.finish();
    await flush();

    expect(ttsRequests.map(request => request.text)).toEqual(['Provider chunk.', 'Fallback chunk.']);

    FakeAudio.instances[0].end();
    await stream.done;

    expect(ttsRequests.map(request => request.text)).toEqual(['Provider chunk.', 'Fallback chunk.']);
    expect(browserSpoken).toEqual(['Fallback chunk.', 'Browser-only chunk.']);
    expect(getTtsDiagnostics().speechStream.providerFallback).toBe(true);
  });

  it('signals the cabinet speaking light on once and off once for a multi-chunk stream', async () => {
    const stream = createSpeechStream({ voice_profile: 'dewey' });

    stream.enqueue('First light chunk.');
    stream.enqueue('Second light chunk.');
    stream.finish();
    await flush();
    FakeAudio.instances[0].end();
    await flush();
    FakeAudio.instances[1].end();
    await stream.done;

    expect(lightSignals.map(signal => signal.enabled)).toEqual([true, false]);
  });

  it('leaves one-shot Dewey speech on the existing speak contract', async () => {
    providerResponses = [jsonResponse({ code: 'NOT_CONFIGURED', service: 'tts' }, 501)];

    await speakAsDewey('Absolutely. Robotron is a twin-stick landmark.');

    expect(ttsRequests).toHaveLength(1);
    expect(ttsRequests[0]).toMatchObject({
      text: 'Robotron is a twin-stick landmark.',
      voice_profile: 'dewey',
    });
    expect(ttsRequests[0]).not.toHaveProperty('voice_id');
  });

  it('starts audible playback before a three-paragraph Dewey reply finishes streaming', async () => {
    const timingSpy = jest.spyOn(console, 'debug').mockImplementation(() => {});
    const stream = createSpeechStream({ voice_profile: 'dewey', turnId: 'dewey-r3-latency' });
    const chunker = createDeweySpeechChunker();

    chunker.push('Pac-Man changed arcade pacing. ').forEach(chunk => stream.enqueue(chunk));
    await flush();

    expect(FakeAudio.instances).toHaveLength(1);
    expect(FakeAudio.instances[0].paused).toBe(false);
    expect(ttsRequests.map(request => request.text)).toEqual(['Pac-Man changed arcade pacing.']);
    expect(getTtsDiagnostics().speechStream).toMatchObject({
      turnId: 'dewey-r3-latency',
      streamActive: true,
      chunksEnqueued: 1,
      chunksFetched: 1,
      firstAudioLatencyMs: expect.any(Number),
    });

    chunker.push('Players understood the maze in a heartbeat. ').forEach(chunk => stream.enqueue(chunk));
    chunker.push('Operators saw repeat plays rise. ').forEach(chunk => stream.enqueue(chunk));
    chunker.finish().forEach(chunk => stream.enqueue(chunk));
    stream.finish();

    expect(ttsRequests.map(request => request.text)).toHaveLength(2);
    FakeAudio.instances[0].end();
    await flush();
    FakeAudio.instances[1].end();
    await stream.done;

    expect(timingSpy).toHaveBeenCalledWith('[Dewey TTS timing]', expect.objectContaining({
      turnId: 'dewey-r3-latency',
      phase: 'completed',
      chunksEnqueued: 2,
      chunksPlayed: 2,
      firstAudioLatencyMs: expect.any(Number),
    }));
  });
});
