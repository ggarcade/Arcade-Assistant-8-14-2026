import { afterEach, beforeEach, describe, expect, it, jest } from '@jest/globals';

import {
  createSpeechStream,
  getTtsDiagnostics,
  resetTtsDiagnostics,
  speak,
  speakAsBlinky,
  speakAsDewey,
  speakAsLora,
  stopSpeaking,
} from '../ttsClient.js';

let originalFetch;

function jsonResponse(body, status = 200) {
  return new Response(JSON.stringify(body), {
    status,
    headers: { 'content-type': 'application/json' },
  });
}

function audioResponse(bytes = [1, 2, 3]) {
  return new Response(new Uint8Array(bytes), {
    status: 200,
    headers: { 'content-type': 'audio/mpeg' },
  });
}

const flushMicrotasks = async (turns = 12) => {
  for (let index = 0; index < turns; index += 1) {
    await Promise.resolve();
  }
};

function installFakeAudio({
  readyOnSource = true,
  synchronousCanPlay = false,
  emitCanPlayOnLoad = false,
  autoEnd = true,
  playImpl = null,
} = {}) {
  const instances = [];

  class FakeAudio {
    constructor() {
      this.readyState = 0;
      this.currentTime = 0;
      this.paused = true;
      this.volume = 0.5;
      this.loadCalls = 0;
      this.playCalls = 0;
      this.pauseCalls = 0;
      this.handlersBoundAtSource = false;
      instances.push(this);
    }

    set src(value) {
      this._src = value;
      this.handlersBoundAtSource = [
        this.oncanplay,
        this.onplaying,
        this.onended,
        this.onerror,
      ].every(handler => typeof handler === 'function');
      if (readyOnSource || synchronousCanPlay) this.readyState = 3;
      if (synchronousCanPlay) this.oncanplay?.();
    }

    get src() {
      return this._src;
    }

    load() {
      this.loadCalls += 1;
      if (emitCanPlayOnLoad) {
        this.readyState = 3;
        queueMicrotask(() => this.oncanplay?.());
      }
    }

    play() {
      this.playCalls += 1;
      if (typeof playImpl === 'function') {
        return playImpl(this, this.playCalls);
      }
      queueMicrotask(() => {
        this.paused = false;
        this.onplaying?.();
        if (autoEnd) {
          queueMicrotask(() => {
            this.paused = true;
            this.onended?.();
          });
        }
      });
      return Promise.resolve();
    }

    pause() {
      this.pauseCalls += 1;
      this.paused = true;
    }
  }

  global.Audio = FakeAudio;
  return { instances, FakeAudio };
}

function installBrowserSpeech() {
  const synth = {
    cancel: jest.fn(),
    getVoices: jest.fn(() => []),
    speak: jest.fn(),
    speaking: false,
  };
  class FakeUtterance {
    constructor(text) {
      this.text = text;
    }
  }
  global.window = {
    speechSynthesis: synth,
    SpeechSynthesisUtterance: FakeUtterance,
  };
  return synth;
}

function lightingCalls(fetchMock) {
  return fetchMock.mock.calls
    .filter(([url]) => String(url).includes('/api/cabinet/lighting/speaking'))
    .map(([, init]) => JSON.parse(init.body).enabled);
}

function providerCallCount(fetchMock) {
  return fetchMock.mock.calls
    .filter(([url]) => String(url).includes('/api/voice/tts'))
    .length;
}

function installAudioFetch(responseFactory = () => audioResponse()) {
  global.fetch = jest.fn(async (url) => {
    if (String(url).includes('/api/cabinet/lighting/speaking')) {
      return jsonResponse({ success: true });
    }
    return responseFactory();
  });
  return global.fetch;
}

describe('ttsClient Dewey persona', () => {
  beforeEach(() => {
    originalFetch = global.fetch;
    resetTtsDiagnostics('test setup');
  });

  afterEach(() => {
    global.fetch = originalFetch;
    jest.restoreAllMocks();
  });

  it('uses the named Dewey voice profile and trims filler before sending TTS', async () => {
    global.fetch = jest.fn(async () => jsonResponse({ code: 'NOT_CONFIGURED', service: 'tts' }, 501));

    await speakAsDewey('Absolutely. Robotron is a twin-stick landmark.').catch(() => {});

    expect(global.fetch).toHaveBeenCalledTimes(1);
    const [, init] = global.fetch.mock.calls[0];
    const body = JSON.parse(init.body);
    expect(body).toMatchObject({
      text: 'Robotron is a twin-stick landmark.',
      voice_profile: 'dewey',
    });
    expect(body).not.toHaveProperty('voice_id');
  });

  it('uses the named LoRa voice profile instead of a hardcoded voice ID', async () => {
    global.fetch = jest.fn(async () => jsonResponse({ code: 'NOT_CONFIGURED', service: 'tts' }, 501));

    await speakAsLora('LoRa launch voice check.').catch(() => {});

    expect(global.fetch).toHaveBeenCalledTimes(1);
    const [, init] = global.fetch.mock.calls[0];
    const body = JSON.parse(init.body);
    expect(body).toMatchObject({
      text: 'LoRa launch voice check.',
      voice_profile: 'lora',
    });
    expect(body).not.toHaveProperty('voice_id');
  });

  it('classifies provider unavailability separately from the circuit breaker', async () => {
    global.fetch = jest.fn(async () => jsonResponse({ code: 'NOT_CONFIGURED', service: 'tts' }, 501));

    await speakAsDewey('Dewey diagnostic voice check.').catch(() => {});

    expect(getTtsDiagnostics()).toMatchObject({
      lastOutcome: {
        status: 'browser_fallback',
        code: 'NOT_CONFIGURED',
        voiceProfile: 'dewey',
      },
      circuitBreaker: {
        state: 'CLOSED',
      },
    });
  });
});

describe('ttsClient Wiz-only playback contract', () => {
  let originalAudio;
  let originalWindow;
  let originalCreateObjectURL;
  let originalRevokeObjectURL;

  const wizOptions = (overrides = {}) => ({
    voice_profile: 'wiz',
    model_id: 'eleven_turbo_v2',
    ...overrides,
  });

  beforeEach(() => {
    originalFetch = global.fetch;
    originalAudio = global.Audio;
    originalWindow = global.window;
    originalCreateObjectURL = URL.createObjectURL;
    originalRevokeObjectURL = URL.revokeObjectURL;
    URL.createObjectURL = jest.fn(() => 'blob:wiz-test');
    URL.revokeObjectURL = jest.fn();
    resetTtsDiagnostics('Wiz playback test setup');
    jest.spyOn(console, 'log').mockImplementation(() => {});
    jest.spyOn(console, 'debug').mockImplementation(() => {});
    jest.spyOn(console, 'warn').mockImplementation(() => {});
    jest.spyOn(console, 'error').mockImplementation(() => {});
  });

  afterEach(() => {
    stopSpeaking();
    jest.useRealTimers();
    global.fetch = originalFetch;
    if (originalAudio === undefined) delete global.Audio;
    else global.Audio = originalAudio;
    if (originalWindow === undefined) delete global.window;
    else global.window = originalWindow;
    URL.createObjectURL = originalCreateObjectURL;
    URL.revokeObjectURL = originalRevokeObjectURL;
    jest.restoreAllMocks();
  });

  it('returns spoken only after configured Wiz audio completes and cannot override persona identity', async () => {
    const { instances } = installFakeAudio();
    const browserSpeech = installBrowserSpeech();
    const fetchMock = installAudioFetch();

    const outcome = await speak('Wiz provider success.', wizOptions({
      voice_id: 'forbidden-direct-voice',
      manageSpeakingSignal: true,
    }));

    expect(outcome).toEqual({
      status: 'spoken',
      code: 'TTS_SPOKEN',
      message: 'Wiz voice guidance completed',
    });
    expect(instances).toHaveLength(1);
    expect(instances[0].playCalls).toBe(1);
    expect(browserSpeech.speak).not.toHaveBeenCalled();
    expect(lightingCalls(fetchMock)).toEqual([]);
    expect(fetchMock.mock.calls.map(([url]) => String(url))).toEqual([
      expect.stringContaining('/api/voice/tts'),
    ]);

    const [, init] = fetchMock.mock.calls[0];
    const body = JSON.parse(init.body);
    expect(body).toMatchObject({
      text: 'Wiz provider success.',
      voice_profile: 'wiz',
      model_id: 'eleven_turbo_v2',
    });
    expect(body).not.toHaveProperty('voice_id');
    expect(body).not.toHaveProperty('api_key');
    expect(body).not.toHaveProperty('authorization');
    expect(getTtsDiagnostics().lastOutcome).toMatchObject({
      status: 'spoken',
      code: 'TTS_SPOKEN',
      voiceProfile: 'wiz',
    });
  });

  it('returns muted without fetching or interrupting speech already in progress', async () => {
    const { instances } = installFakeAudio({ autoEnd: false });
    installBrowserSpeech();
    const fetchMock = installAudioFetch();
    const activeSpeech = speakAsLora('Managed speech remains active.', { allowRapidRepeat: true });
    await flushMicrotasks();

    expect(instances).toHaveLength(1);
    expect(instances[0].pauseCalls).toBe(0);
    expect(lightingCalls(fetchMock)).toEqual([true]);

    const outcome = await speak('Muted Wiz guidance.', wizOptions({ muted: true }));

    expect(outcome).toEqual({
      status: 'muted',
      code: 'TTS_MUTED',
      message: 'Voice guidance is muted',
    });
    expect(providerCallCount(fetchMock)).toBe(1);
    expect(instances[0].pauseCalls).toBe(0);
    expect(lightingCalls(fetchMock)).toEqual([true]);

    stopSpeaking();
    await activeSpeech;
    expect(lightingCalls(fetchMock)).toEqual([true, false]);
  });

  it('returns cancelled when Stop aborts a pending Wiz provider request', async () => {
    installFakeAudio();
    const browserSpeech = installBrowserSpeech();
    let abortObserved = false;
    global.fetch = jest.fn((_url, init) => new Promise((_resolve, reject) => {
      init.signal.addEventListener('abort', () => {
        abortObserved = true;
        const error = new Error('aborted');
        error.name = 'AbortError';
        reject(error);
      });
    }));

    const pending = speak('Stop pending Wiz guidance.', wizOptions({ allowRapidRepeat: true }));
    await flushMicrotasks(2);
    stopSpeaking();

    await expect(pending).resolves.toEqual({
      status: 'cancelled',
      code: 'TTS_CANCELLED',
      message: 'Voice guidance was cancelled',
    });
    expect(abortObserved).toBe(true);
    expect(browserSpeech.speak).not.toHaveBeenCalled();
    expect(lightingCalls(global.fetch)).toEqual([]);
    expect(getTtsDiagnostics().circuitBreaker.consecutiveFailures).toBe(0);
  });

  it('settles superseded and duplicate Wiz narration as cancelled without stale playback', async () => {
    const { instances } = installFakeAudio();
    const browserSpeech = installBrowserSpeech();
    let resolveFirst;
    let providerCalls = 0;
    global.fetch = jest.fn(async (url) => {
      if (String(url).includes('/api/cabinet/lighting/speaking')) {
        return jsonResponse({ success: true });
      }
      providerCalls += 1;
      if (providerCalls === 1) {
        return new Promise(resolve => {
          resolveFirst = resolve;
        });
      }
      return audioResponse();
    });

    const first = speak('Superseded Wiz guidance.', wizOptions({ allowRapidRepeat: true }));
    await flushMicrotasks(2);
    const second = speak('Current Wiz guidance.', wizOptions());
    await second;
    resolveFirst(audioResponse());

    await expect(first).resolves.toMatchObject({ status: 'cancelled', code: 'TTS_CANCELLED' });
    expect(instances).toHaveLength(1);
    expect(browserSpeech.speak).not.toHaveBeenCalled();
    expect(lightingCalls(global.fetch)).toEqual([]);

    const duplicate = await speak('Current Wiz guidance.', wizOptions());
    expect(duplicate).toMatchObject({
      status: 'cancelled',
      code: 'TTS_DUPLICATE_SUPPRESSED',
    });
    expect(providerCalls).toBe(2);
  });

  it.each([
    ['unconfigured', () => jsonResponse({ code: 'TTS_NOT_CONFIGURED' }, 501), 'TTS_NOT_CONFIGURED'],
    ['quota', () => jsonResponse({ code: 'TTS_QUOTA_EXCEEDED' }, 429), 'TTS_QUOTA_EXCEEDED'],
    ['provider HTTP', () => jsonResponse({ code: 'TTS_PROVIDER_ERROR', message: 'provider failed' }, 502), 'TTS_PROVIDER_ERROR'],
    ['empty audio', () => audioResponse([]), 'TTS_EMPTY_AUDIO'],
  ])('classifies %s as provider_failed without browser or cabinet fallback', async (_label, responseFactory, code) => {
    const { instances } = installFakeAudio();
    const browserSpeech = installBrowserSpeech();
    const fetchMock = installAudioFetch(responseFactory);

    const outcome = await speak(`Wiz provider failure ${code}.`, wizOptions({ allowRapidRepeat: true }));

    expect(outcome).toMatchObject({ status: 'provider_failed', code });
    expect(typeof outcome.message).toBe('string');
    expect(instances).toHaveLength(0);
    expect(browserSpeech.speak).not.toHaveBeenCalled();
    expect(lightingCalls(fetchMock)).toEqual([]);
    expect(getTtsDiagnostics().lastOutcome).toMatchObject({
      status: 'provider_failed',
      code,
      voiceProfile: 'wiz',
    });
  });

  it('classifies a network failure as provider_failed without exposing the exception', async () => {
    installFakeAudio();
    const browserSpeech = installBrowserSpeech();
    global.fetch = jest.fn(async () => {
      throw new Error('network detail must stay private');
    });

    const outcome = await speak('Wiz network failure.', wizOptions({ allowRapidRepeat: true }));

    expect(outcome).toEqual({
      status: 'provider_failed',
      code: 'TTS_REQUEST_FAILED',
      message: 'Wiz voice request failed',
    });
    expect(browserSpeech.speak).not.toHaveBeenCalled();
    expect(lightingCalls(global.fetch)).toEqual([]);
  });

  it('bounds a hung Wiz provider request and reports a structured timeout', async () => {
    jest.useFakeTimers();
    installFakeAudio();
    const browserSpeech = installBrowserSpeech();
    let abortObserved = false;
    global.fetch = jest.fn((_url, init) => new Promise((_resolve, reject) => {
      init.signal.addEventListener('abort', () => {
        abortObserved = true;
        const error = new Error('timed out');
        error.name = 'AbortError';
        reject(error);
      });
    }));

    const pending = speak('Wiz hung provider request.', wizOptions({ allowRapidRepeat: true }));
    await flushMicrotasks();
    await jest.advanceTimersByTimeAsync(35001);

    await expect(pending).resolves.toEqual({
      status: 'provider_failed',
      code: 'TTS_TIMEOUT',
      message: 'Wiz voice request timed out',
    });
    expect(abortObserved).toBe(true);
    expect(browserSpeech.speak).not.toHaveBeenCalled();
    expect(lightingCalls(global.fetch)).toEqual([]);
    expect(getTtsDiagnostics().circuitBreaker.consecutiveFailures).toBe(1);
  });

  it('classifies Audio construction failure as playback_failed without fallback', async () => {
    installBrowserSpeech();
    const fetchMock = installAudioFetch();
    global.Audio = class ThrowingAudio {
      constructor() {
        throw new Error('Electron media unavailable');
      }
    };

    const outcome = await speak('Wiz Audio construction failure.', wizOptions({ allowRapidRepeat: true }));

    expect(outcome).toEqual({
      status: 'playback_failed',
      code: 'TTS_PLAYBACK_FAILED',
      message: 'Wiz audio playback could not be initialized',
    });
    expect(URL.revokeObjectURL).toHaveBeenCalledTimes(1);
    expect(global.window.speechSynthesis.speak).not.toHaveBeenCalled();
    expect(lightingCalls(fetchMock)).toEqual([]);
    expect(getTtsDiagnostics().circuitBreaker).toMatchObject({
      state: 'CLOSED',
      consecutiveFailures: 0,
    });
  });

  it('classifies never-ready Wiz audio as playback_failed and quiesces late callbacks', async () => {
    jest.useFakeTimers();
    const { instances } = installFakeAudio({ readyOnSource: false });
    const browserSpeech = installBrowserSpeech();
    const fetchMock = installAudioFetch();
    const pending = speak('Wiz never-ready audio.', wizOptions({ allowRapidRepeat: true }));

    await flushMicrotasks();
    const audio = instances[0];
    const latePlaying = audio.onplaying;
    const lateEnded = audio.onended;
    await jest.advanceTimersByTimeAsync(10001);

    await expect(pending).resolves.toEqual({
      status: 'playback_failed',
      code: 'TTS_AUDIO_NOT_PLAYABLE',
      message: 'Wiz audio never became playable',
    });
    latePlaying?.();
    lateEnded?.();
    await flushMicrotasks();

    expect(audio.pauseCalls).toBe(1);
    expect(URL.revokeObjectURL).toHaveBeenCalledTimes(1);
    expect(browserSpeech.speak).not.toHaveBeenCalled();
    expect(lightingCalls(fetchMock)).toEqual([]);
    expect(getTtsDiagnostics().lastOutcome).toMatchObject({
      status: 'playback_failed',
      code: 'TTS_AUDIO_NOT_PLAYABLE',
    });
  });

  it('classifies repeated autoplay rejection as playback_failed without system voice', async () => {
    const { instances } = installFakeAudio({
      readyOnSource: true,
      playImpl: () => Promise.reject(new Error('autoplay rejected')),
    });
    const browserSpeech = installBrowserSpeech();
    const fetchMock = installAudioFetch();

    const outcome = await speak('Wiz autoplay failure.', wizOptions({ allowRapidRepeat: true }));

    expect(outcome).toEqual({
      status: 'playback_failed',
      code: 'TTS_PLAYBACK_FAILED',
      message: 'Wiz audio playback failed',
    });
    expect(instances[0].playCalls).toBe(2);
    expect(browserSpeech.speak).not.toHaveBeenCalled();
    expect(lightingCalls(fetchMock)).toEqual([]);
    expect(getTtsDiagnostics().circuitBreaker.consecutiveFailures).toBe(0);
  });

  it('classifies a media decode error as playback_failed without browser fallback', async () => {
    const { instances } = installFakeAudio({ readyOnSource: false });
    const browserSpeech = installBrowserSpeech();
    const fetchMock = installAudioFetch();
    const pending = speak('Wiz media decode failure.', wizOptions({ allowRapidRepeat: true }));
    await flushMicrotasks();

    instances[0].error = { code: 3, message: 'decode failed' };
    instances[0].onerror?.(new Error('decode failed'));

    await expect(pending).resolves.toMatchObject({
      status: 'playback_failed',
      code: 'TTS_PLAYBACK_FAILED',
    });
    expect(browserSpeech.speak).not.toHaveBeenCalled();
    expect(lightingCalls(fetchMock)).toEqual([]);
  });

  it('keeps an open circuit and a cancelled half-open probe fail-closed for Wiz', async () => {
    jest.useFakeTimers();
    installFakeAudio();
    const browserSpeech = installBrowserSpeech();
    let mode = 'empty';
    let providerCalls = 0;
    let probeAborted = false;
    global.fetch = jest.fn((url, init) => {
      if (String(url).includes('/api/cabinet/lighting/speaking')) {
        return Promise.resolve(jsonResponse({ success: true }));
      }
      providerCalls += 1;
      if (mode === 'empty') return Promise.resolve(audioResponse([]));
      if (mode === 'pending') {
        return new Promise((_resolve, reject) => {
          init.signal.addEventListener('abort', () => {
            probeAborted = true;
            const error = new Error('cancelled probe');
            error.name = 'AbortError';
            reject(error);
          });
        });
      }
      return Promise.resolve(audioResponse());
    });

    for (const text of ['Wiz circuit one.', 'Wiz circuit two.', 'Wiz circuit three.']) {
      await expect(speak(text, wizOptions({ allowRapidRepeat: true }))).resolves.toMatchObject({
        status: 'provider_failed',
        code: 'TTS_EMPTY_AUDIO',
      });
    }
    expect(getTtsDiagnostics().circuitBreaker.state).toBe('OPEN');

    await expect(speak('Wiz open circuit.', wizOptions({ allowRapidRepeat: true }))).resolves.toMatchObject({
      status: 'provider_failed',
      code: 'TTS_CIRCUIT_OPEN',
    });
    expect(providerCalls).toBe(3);
    expect(browserSpeech.speak).not.toHaveBeenCalled();

    await jest.advanceTimersByTimeAsync(60001);
    mode = 'pending';
    const probe = speak('Wiz half-open probe.', wizOptions({ allowRapidRepeat: true }));
    await flushMicrotasks();
    stopSpeaking();
    await jest.advanceTimersByTimeAsync(0);
    await expect(probe).resolves.toMatchObject({ status: 'cancelled' });
    expect(probeAborted).toBe(true);
    expect(getTtsDiagnostics().circuitBreaker).toMatchObject({
      state: 'HALF_OPEN',
      probeInFlight: false,
    });

    mode = 'recovered';
    const recovery = speak('Wiz recovery probe.', wizOptions({ allowRapidRepeat: true }));
    await jest.advanceTimersByTimeAsync(0);
    await expect(recovery).resolves.toMatchObject({
      status: 'spoken',
      code: 'TTS_SPOKEN',
    });
    expect(getTtsDiagnostics().circuitBreaker.state).toBe('CLOSED');
    expect(browserSpeech.speak).not.toHaveBeenCalled();
    expect(lightingCalls(global.fetch)).toEqual([]);
  });

  it('redacts narration and provider secrets from client logs', async () => {
    const narrationSecret = 'WIZ_NARRATION_SECRET_42';
    const providerSecret = 'PROVIDER_SECRET_99';
    installFakeAudio();
    installBrowserSpeech();
    global.fetch = jest.fn(async () => jsonResponse({
      code: 'TTS_PROVIDER_ERROR',
      message: `provider failed ${providerSecret}`,
      api_key: providerSecret,
      authorization: `Bearer ${providerSecret}`,
    }, 502));

    await expect(speak(narrationSecret, wizOptions({ allowRapidRepeat: true }))).resolves.toMatchObject({
      status: 'provider_failed',
      code: 'TTS_PROVIDER_ERROR',
    });

    const logged = [console.log, console.debug, console.warn, console.error]
      .flatMap(spy => spy.mock.calls)
      .map(args => JSON.stringify(args))
      .join(' ');
    expect(logged).not.toContain(narrationSecret);
    expect(logged).not.toContain(providerSecret);
    expect(logged).toContain('TTS_PROVIDER_ERROR');
  });

  it('redacts raw streamed playback failures from client logs', async () => {
    const streamSecret = 'STREAM_PLAYBACK_SECRET_77';
    const { instances } = installFakeAudio({ readyOnSource: false, autoEnd: false });
    const browserSpeech = installBrowserSpeech();
    installAudioFetch();
    const stream = createSpeechStream({ voice_profile: 'dewey' });

    expect(stream.enqueue('Stream failure log redaction.')).toBe(true);
    const done = stream.finish();
    await flushMicrotasks();
    expect(instances).toHaveLength(1);

    instances[0].error = { code: 3, message: streamSecret };
    instances[0].onerror?.(new Error(streamSecret));
    await flushMicrotasks();
    expect(browserSpeech.speak).toHaveBeenCalledTimes(1);
    const utterance = browserSpeech.speak.mock.calls[0][0];
    utterance.onstart?.();
    utterance.onend?.();
    await done;

    const logged = [console.log, console.debug, console.warn, console.error]
      .flatMap(spy => spy.mock.calls)
      .map(args => JSON.stringify(args))
      .join(' ');
    expect(logged).not.toContain(streamSecret);
  });

  it('rejects Wiz streaming before identity, provider, browser, or cabinet work', () => {
    installFakeAudio();
    const browserSpeech = installBrowserSpeech();
    const fetchMock = installAudioFetch(() => jsonResponse({ code: 'TTS_NOT_CONFIGURED' }, 501));

    expect(() => createSpeechStream({
      voice_profile: 'wiz',
      voice_id: 'forbidden-stream-voice',
    })).toThrow(expect.objectContaining({
      code: 'TTS_WIZ_STREAM_UNSUPPORTED',
      ttsFailure: true,
    }));

    expect(browserSpeech.speak).not.toHaveBeenCalled();
    expect(fetchMock).not.toHaveBeenCalled();
    expect(lightingCalls(fetchMock)).toEqual([]);
  });
});

describe('ttsClient Blinky playback safety', () => {
  let originalAudio;
  let originalWindow;
  let originalCreateObjectURL;
  let originalRevokeObjectURL;

  beforeEach(() => {
    originalFetch = global.fetch;
    originalAudio = global.Audio;
    originalWindow = global.window;
    originalCreateObjectURL = URL.createObjectURL;
    originalRevokeObjectURL = URL.revokeObjectURL;
    URL.createObjectURL = jest.fn(() => 'blob:blinky-test');
    URL.revokeObjectURL = jest.fn();
    resetTtsDiagnostics('Blinky playback test setup');
    jest.spyOn(console, 'log').mockImplementation(() => {});
    jest.spyOn(console, 'debug').mockImplementation(() => {});
    jest.spyOn(console, 'warn').mockImplementation(() => {});
    jest.spyOn(console, 'error').mockImplementation(() => {});
  });

  afterEach(() => {
    stopSpeaking();
    jest.useRealTimers();
    global.fetch = originalFetch;
    if (originalAudio === undefined) delete global.Audio;
    else global.Audio = originalAudio;
    if (originalWindow === undefined) delete global.window;
    else global.window = originalWindow;
    URL.createObjectURL = originalCreateObjectURL;
    URL.revokeObjectURL = originalRevokeObjectURL;
    jest.restoreAllMocks();
  });

  it('binds handlers before src, calls load, and plays already-ready Blinky audio once without cabinet lighting', async () => {
    const { instances } = installFakeAudio({ readyOnSource: true });
    const fetchMock = installAudioFetch();

    await speakAsBlinky('Blinky provider success.', {
      allowRapidRepeat: true,
      manageSpeakingSignal: false,
    });

    expect(instances).toHaveLength(1);
    expect(instances[0].handlersBoundAtSource).toBe(true);
    expect(instances[0].loadCalls).toBe(1);
    expect(instances[0].playCalls).toBe(1);
    expect(URL.revokeObjectURL).toHaveBeenCalledTimes(1);
    expect(lightingCalls(fetchMock)).toEqual([]);
    expect(getTtsDiagnostics()).toMatchObject({
      currentAudioActive: false,
      lastOutcome: {
        status: 'provider_audio_completed',
        voiceProfile: 'blinky',
      },
    });
  });

  it('does not miss a synchronous canplay event during source assignment', async () => {
    const { instances } = installFakeAudio({
      readyOnSource: false,
      synchronousCanPlay: true,
    });
    installAudioFetch();

    await speakAsBlinky('Synchronous canplay check.', {
      allowRapidRepeat: true,
      manageSpeakingSignal: false,
    });

    expect(instances[0].handlersBoundAtSource).toBe(true);
    expect(instances[0].loadCalls).toBe(1);
    expect(instances[0].playCalls).toBe(1);
  });

  it('plays once when load asynchronously makes cold audio ready', async () => {
    const { instances } = installFakeAudio({
      readyOnSource: false,
      emitCanPlayOnLoad: true,
    });
    installAudioFetch();

    await speakAsBlinky('Cold load canplay check.', {
      allowRapidRepeat: true,
      manageSpeakingSignal: false,
    });

    expect(instances[0].loadCalls).toBe(1);
    expect(instances[0].playCalls).toBe(1);
  });

  it('bounds audio that never becomes playable and returns a structured Blinky failure', async () => {
    jest.useFakeTimers();
    const { instances } = installFakeAudio({ readyOnSource: false });
    const fetchMock = installAudioFetch();
    const speech = speakAsBlinky('Never ready audio check.', {
      allowRapidRepeat: true,
      manageSpeakingSignal: false,
    });
    const rejected = expect(speech).rejects.toMatchObject({
      code: 'TTS_AUDIO_NOT_PLAYABLE',
      ttsFailure: true,
    });

    await flushMicrotasks();
    expect(instances).toHaveLength(1);
    expect(instances[0].playCalls).toBe(0);
    await jest.advanceTimersByTimeAsync(10001);

    await rejected;
    expect(URL.revokeObjectURL).toHaveBeenCalledTimes(1);
    expect(lightingCalls(fetchMock)).toEqual([]);
    expect(getTtsDiagnostics()).toMatchObject({
      currentAudioActive: false,
      activeSpeechToken: 0,
      lastOutcome: { code: 'TTS_AUDIO_NOT_PLAYABLE' },
      circuitBreaker: { consecutiveFailures: 0 },
    });
  });

  it('bounds a play promise that never reaches onplaying', async () => {
    jest.useFakeTimers();
    let resolvePlay;
    const { instances } = installFakeAudio({
      readyOnSource: true,
      playImpl: () => new Promise(resolve => {
        resolvePlay = resolve;
      }),
    });
    const fetchMock = installAudioFetch();
    const speech = speakAsBlinky('Never starting audio check.', {
      allowRapidRepeat: true,
      manageSpeakingSignal: false,
    });
    const rejected = expect(speech).rejects.toMatchObject({ code: 'TTS_AUDIO_NOT_PLAYABLE' });

    await flushMicrotasks();
    const audio = instances[0];
    const latePlaying = audio.onplaying;
    const lateEnded = audio.onended;
    const lateError = audio.onerror;
    expect(audio.playCalls).toBe(1);
    await jest.advanceTimersByTimeAsync(10001);

    await rejected;
    expect(audio.pauseCalls).toBe(1);
    resolvePlay();
    latePlaying?.();
    lateEnded?.();
    lateError?.(new Error('late provider callback'));
    await flushMicrotasks();

    expect(audio.pauseCalls).toBe(1);
    expect(lightingCalls(fetchMock)).toEqual([]);
    expect(getTtsDiagnostics()).toMatchObject({
      currentAudioActive: false,
      lastOutcome: { code: 'TTS_AUDIO_NOT_PLAYABLE' },
      circuitBreaker: { consecutiveFailures: 0 },
    });
  });

  it('quiesces provider audio and ignores late callbacks while managed fallback speaks', async () => {
    jest.useFakeTimers();
    let resolvePlay;
    const { instances } = installFakeAudio({
      readyOnSource: true,
      playImpl: () => new Promise(resolve => {
        resolvePlay = resolve;
      }),
    });
    const browserSpeech = installBrowserSpeech();
    const fetchMock = installAudioFetch();
    let speechSettled = false;
    const speech = speakAsLora('Managed fallback race check.', {
      allowRapidRepeat: true,
    });
    speech.then(
      () => { speechSettled = true; },
      () => { speechSettled = true; },
    );

    await flushMicrotasks();
    const audio = instances[0];
    const latePlaying = audio.onplaying;
    const lateEnded = audio.onended;
    const lateError = audio.onerror;
    await jest.advanceTimersByTimeAsync(10001);
    await flushMicrotasks();

    expect(audio.pauseCalls).toBe(1);
    expect(browserSpeech.speak).toHaveBeenCalledTimes(1);
    const utterance = browserSpeech.speak.mock.calls[0][0];
    resolvePlay();
    latePlaying?.();
    lateEnded?.();
    lateError?.(new Error('late provider callback'));
    await flushMicrotasks();

    expect(speechSettled).toBe(false);
    expect(audio.playCalls).toBe(1);
    expect(audio.pauseCalls).toBe(1);
    expect(lightingCalls(fetchMock)).toEqual([]);
    expect(getTtsDiagnostics()).toMatchObject({
      lastOutcome: { code: 'TTS_AUDIO_NOT_PLAYABLE' },
      circuitBreaker: { consecutiveFailures: 0 },
    });

    utterance.onstart?.();
    utterance.onend?.();
    await speech;

    expect(lightingCalls(fetchMock)).toEqual([true, false]);
    expect(getTtsDiagnostics()).toMatchObject({
      currentAudioActive: false,
      browserFallbackActive: false,
      lastOutcome: { code: 'TTS_AUDIO_NOT_PLAYABLE' },
      circuitBreaker: { consecutiveFailures: 0 },
    });
  });

  it('aborts and settles a stopped pending provider request without audio or lighting', async () => {
    const { instances } = installFakeAudio();
    let abortObserved = false;
    global.fetch = jest.fn((_url, init) => new Promise((_resolve, reject) => {
      init.signal.addEventListener('abort', () => {
        abortObserved = true;
        const error = new Error('aborted');
        error.name = 'AbortError';
        reject(error);
      });
    }));

    const speech = speakAsBlinky('Pending request cancellation.', {
      allowRapidRepeat: true,
      manageSpeakingSignal: false,
    });
    await flushMicrotasks(2);
    stopSpeaking();

    await expect(speech).resolves.toBeUndefined();
    expect(abortObserved).toBe(true);
    expect(instances).toHaveLength(0);
    expect(lightingCalls(global.fetch)).toEqual([]);
    expect(getTtsDiagnostics().circuitBreaker.consecutiveFailures).toBe(0);
  });

  it('drops a superseded late response and lets only the current request play', async () => {
    const { instances } = installFakeAudio();
    let resolveFirst;
    let providerCalls = 0;
    global.fetch = jest.fn(async (url) => {
      if (String(url).includes('/api/cabinet/lighting/speaking')) {
        return jsonResponse({ success: true });
      }
      providerCalls += 1;
      if (providerCalls === 1) {
        return new Promise(resolve => {
          resolveFirst = resolve;
        });
      }
      return audioResponse();
    });

    const first = speakAsBlinky('Stale request A.', {
      allowRapidRepeat: true,
      manageSpeakingSignal: false,
    });
    await flushMicrotasks(2);
    const second = speakAsBlinky('Current request B.', {
      allowRapidRepeat: true,
      manageSpeakingSignal: false,
    });

    await second;
    resolveFirst(audioResponse());
    await first;

    expect(instances).toHaveLength(1);
    expect(instances[0].playCalls).toBe(1);
    expect(lightingCalls(global.fetch)).toEqual([]);
    expect(getTtsDiagnostics().lastOutcome).toMatchObject({
      status: 'provider_audio_completed',
      voiceProfile: 'blinky',
    });
  });

  it('makes late media callbacks and play rejection inert after Stop', async () => {
    let rejectPlay;
    const { instances } = installFakeAudio({
      readyOnSource: true,
      playImpl: () => new Promise((_resolve, reject) => {
        rejectPlay = reject;
      }),
    });
    const fetchMock = installAudioFetch();
    const speech = speakAsBlinky('Late callback cancellation.', {
      allowRapidRepeat: true,
      manageSpeakingSignal: false,
    });

    await flushMicrotasks();
    const audio = instances[0];
    const latePlaying = audio.onplaying;
    const lateEnded = audio.onended;
    const lateError = audio.onerror;
    stopSpeaking();
    stopSpeaking();
    await speech;

    latePlaying?.();
    lateEnded?.();
    lateError?.(new Error('late media error'));
    rejectPlay(new Error('late play rejection'));
    await flushMicrotasks();

    expect(audio.pauseCalls).toBe(1);
    expect(lightingCalls(fetchMock)).toEqual([]);
    expect(getTtsDiagnostics().circuitBreaker.consecutiveFailures).toBe(0);
  });

  it('retries autoplay once at full volume and succeeds without Blinky lighting', async () => {
    const { instances } = installFakeAudio({
      readyOnSource: true,
      playImpl: (audio, callNumber) => {
        if (callNumber === 1) return Promise.reject(new Error('autoplay rejected'));
        queueMicrotask(() => {
          audio.paused = false;
          audio.onplaying?.();
          queueMicrotask(() => {
            audio.paused = true;
            audio.onended?.();
          });
        });
        return Promise.resolve();
      },
    });
    const fetchMock = installAudioFetch();

    await speakAsBlinky('Autoplay retry succeeds.', {
      allowRapidRepeat: true,
      manageSpeakingSignal: false,
    });

    expect(instances[0].playCalls).toBe(2);
    expect(instances[0].volume).toBe(1);
    expect(lightingCalls(fetchMock)).toEqual([]);
    expect(getTtsDiagnostics().circuitBreaker.state).toBe('CLOSED');
  });

  it('heals provider failure history on valid audio even when playback fails', async () => {
    const { instances } = installFakeAudio({
      readyOnSource: true,
      playImpl: () => Promise.reject(new Error('autoplay rejected')),
    });
    const browserSpeech = installBrowserSpeech();
    let providerCalls = 0;
    const fetchMock = installAudioFetch(() => {
      providerCalls += 1;
      return providerCalls <= 2 ? audioResponse([]) : audioResponse();
    });

    for (const text of ['Provider failure before recovery one.', 'Provider failure before recovery two.']) {
      await speakAsBlinky(text, {
        allowRapidRepeat: true,
        manageSpeakingSignal: false,
      }).catch(() => {});
    }
    expect(getTtsDiagnostics().circuitBreaker.consecutiveFailures).toBe(2);

    await expect(speakAsBlinky('Autoplay retry fails.', {
      allowRapidRepeat: true,
      manageSpeakingSignal: false,
    })).rejects.toMatchObject({
      code: 'TTS_PLAYBACK_FAILED',
      ttsFailure: true,
    });

    expect(instances[0].playCalls).toBe(2);
    expect(browserSpeech.speak).not.toHaveBeenCalled();
    expect(lightingCalls(fetchMock)).toEqual([]);
    expect(getTtsDiagnostics()).toMatchObject({
      lastOutcome: {
        status: 'playback_failed',
        code: 'TTS_PLAYBACK_FAILED',
      },
      circuitBreaker: {
        state: 'CLOSED',
        consecutiveFailures: 0,
      },
    });
  });

  it('heals provider health before playback ends and keeps cancellation neutral', async () => {
    const { instances } = installFakeAudio({ autoEnd: false });
    let providerCalls = 0;
    const fetchMock = installAudioFetch(() => {
      providerCalls += 1;
      return providerCalls <= 2 ? audioResponse([]) : audioResponse();
    });

    for (const text of ['Pre-playback recovery failure one.', 'Pre-playback recovery failure two.']) {
      await speakAsBlinky(text, {
        allowRapidRepeat: true,
        manageSpeakingSignal: false,
      }).catch(() => {});
    }
    expect(getTtsDiagnostics().circuitBreaker.consecutiveFailures).toBe(2);

    const speech = speakAsBlinky('Valid audio waits for explicit cancellation.', {
      allowRapidRepeat: true,
      manageSpeakingSignal: false,
    });
    await flushMicrotasks();

    expect(instances).toHaveLength(1);
    expect(getTtsDiagnostics().circuitBreaker).toMatchObject({
      state: 'CLOSED',
      consecutiveFailures: 0,
    });

    stopSpeaking();
    await speech;

    expect(getTtsDiagnostics().circuitBreaker).toMatchObject({
      state: 'CLOSED',
      consecutiveFailures: 0,
    });
    expect(lightingCalls(fetchMock)).toEqual([]);
  });

  it('uses the same provider-health boundary for streamed audio', async () => {
    const { instances } = installFakeAudio({ readyOnSource: false, autoEnd: false });
    let providerCalls = 0;
    installAudioFetch(() => {
      providerCalls += 1;
      return providerCalls <= 2 ? audioResponse([]) : audioResponse();
    });

    for (const text of ['Stream recovery failure one.', 'Stream recovery failure two.']) {
      await speakAsBlinky(text, {
        allowRapidRepeat: true,
        manageSpeakingSignal: false,
      }).catch(() => {});
    }
    expect(getTtsDiagnostics().circuitBreaker.consecutiveFailures).toBe(2);

    const stream = createSpeechStream({ voice_profile: 'dewey' });
    expect(stream.enqueue('Valid streamed provider audio.')).toBe(true);
    await flushMicrotasks();

    expect(instances).toHaveLength(1);
    expect(getTtsDiagnostics().circuitBreaker).toMatchObject({
      state: 'CLOSED',
      consecutiveFailures: 0,
    });

    const latePlaybackError = instances[0].onerror;
    const outcomeBeforeCancel = getTtsDiagnostics().lastOutcome;
    await stream.cancel();
    latePlaybackError?.(new Error('late local playback failure'));
    expect(getTtsDiagnostics().circuitBreaker).toMatchObject({
      state: 'CLOSED',
      consecutiveFailures: 0,
    });
    expect(getTtsDiagnostics().lastOutcome).toEqual(outcomeBeforeCancel);
  });

  it('releases a cancelled half-open probe for the immediate replacement request', async () => {
    jest.useFakeTimers();
    installFakeAudio();
    installAudioFetch(() => audioResponse([]));

    for (const text of ['Open circuit one.', 'Open circuit two.', 'Open circuit three.']) {
      await speakAsBlinky(text, {
        allowRapidRepeat: true,
        manageSpeakingSignal: false,
      }).catch(() => {});
    }
    expect(getTtsDiagnostics().circuitBreaker.state).toBe('OPEN');
    await jest.advanceTimersByTimeAsync(60001);

    let providerCalls = 0;
    let firstAborted = false;
    global.fetch = jest.fn((url, init) => {
      if (String(url).includes('/api/cabinet/lighting/speaking')) {
        return Promise.resolve(jsonResponse({ success: true }));
      }
      providerCalls += 1;
      if (providerCalls === 1) {
        return new Promise((_resolve, reject) => {
          init.signal.addEventListener('abort', () => {
            firstAborted = true;
            const error = new Error('superseded');
            error.name = 'AbortError';
            reject(error);
          });
        });
      }
      return Promise.resolve(audioResponse());
    });

    const probe = speakAsBlinky('Half-open request that will be superseded.', {
      allowRapidRepeat: true,
      manageSpeakingSignal: false,
    });
    await flushMicrotasks();
    expect(getTtsDiagnostics().circuitBreaker).toMatchObject({
      state: 'HALF_OPEN',
      probeInFlight: true,
    });

    const replacement = speakAsBlinky('Immediate replacement probe.', {
      allowRapidRepeat: true,
      manageSpeakingSignal: false,
    });
    await jest.advanceTimersByTimeAsync(0);
    await probe;
    await replacement;

    expect(firstAborted).toBe(true);
    expect(providerCalls).toBe(2);
    expect(getTtsDiagnostics().circuitBreaker).toMatchObject({
      state: 'CLOSED',
      consecutiveFailures: 0,
      probeInFlight: false,
    });
  });

  it('releases a half-open probe when the provider is not configured', async () => {
    jest.useFakeTimers();
    installFakeAudio();
    let providerCalls = 0;
    installAudioFetch(() => {
      providerCalls += 1;
      if (providerCalls <= 3) return audioResponse([]);
      if (providerCalls === 4) {
        return jsonResponse({ code: 'TTS_NOT_CONFIGURED', service: 'tts' }, 501);
      }
      return audioResponse();
    });

    for (const text of ['Open for 501 one.', 'Open for 501 two.', 'Open for 501 three.']) {
      await speakAsBlinky(text, {
        allowRapidRepeat: true,
        manageSpeakingSignal: false,
      }).catch(() => {});
    }
    await jest.advanceTimersByTimeAsync(60001);

    await expect(speakAsBlinky('Half-open unconfigured probe.', {
      allowRapidRepeat: true,
      manageSpeakingSignal: false,
    })).rejects.toMatchObject({ code: 'TTS_NOT_CONFIGURED', ttsFailure: true });
    expect(getTtsDiagnostics().circuitBreaker).toMatchObject({
      state: 'HALF_OPEN',
      probeInFlight: false,
    });

    const recovery = speakAsBlinky('Probe after unconfigured response.', {
      allowRapidRepeat: true,
      manageSpeakingSignal: false,
    });
    await jest.advanceTimersByTimeAsync(0);
    await recovery;

    expect(providerCalls).toBe(5);
    expect(getTtsDiagnostics().circuitBreaker).toMatchObject({
      state: 'CLOSED',
      consecutiveFailures: 0,
      probeInFlight: false,
    });
  });

  it('releases a half-open streamed probe when the stream is cancelled', async () => {
    jest.useFakeTimers();
    installFakeAudio();
    installAudioFetch(() => audioResponse([]));

    for (const text of ['Open for stream one.', 'Open for stream two.', 'Open for stream three.']) {
      await speakAsBlinky(text, {
        allowRapidRepeat: true,
        manageSpeakingSignal: false,
      }).catch(() => {});
    }
    await jest.advanceTimersByTimeAsync(60001);

    let providerCalls = 0;
    global.fetch = jest.fn((url, init) => {
      if (String(url).includes('/api/cabinet/lighting/speaking')) {
        return Promise.resolve(jsonResponse({ success: true }));
      }
      providerCalls += 1;
      if (providerCalls === 1) {
        return new Promise((_resolve, reject) => {
          init.signal.addEventListener('abort', () => {
            const error = new Error('stream cancelled');
            error.name = 'AbortError';
            reject(error);
          });
        });
      }
      return Promise.resolve(audioResponse());
    });

    const stream = createSpeechStream({ voice_profile: 'dewey' });
    stream.enqueue('Half-open streamed probe.');
    await flushMicrotasks();
    expect(getTtsDiagnostics().circuitBreaker).toMatchObject({
      state: 'HALF_OPEN',
      probeInFlight: true,
    });

    await stream.cancel();
    expect(getTtsDiagnostics().circuitBreaker).toMatchObject({
      state: 'HALF_OPEN',
      probeInFlight: false,
    });

    const recovery = speakAsBlinky('Probe after stream cancellation.', {
      allowRapidRepeat: true,
      manageSpeakingSignal: false,
    });
    await jest.advanceTimersByTimeAsync(0);
    await recovery;

    expect(providerCalls).toBe(2);
    expect(getTtsDiagnostics().circuitBreaker).toMatchObject({
      state: 'CLOSED',
      consecutiveFailures: 0,
      probeInFlight: false,
    });
  });

  it('classifies post-response Audio construction failure as playback-only', async () => {
    installFakeAudio();
    let providerCalls = 0;
    const fetchMock = installAudioFetch(() => {
      providerCalls += 1;
      return providerCalls <= 2 ? audioResponse([]) : audioResponse();
    });
    const browserSpeech = installBrowserSpeech();

    for (const text of ['Setup recovery failure one.', 'Setup recovery failure two.']) {
      await speakAsBlinky(text, {
        allowRapidRepeat: true,
        manageSpeakingSignal: false,
      }).catch(() => {});
    }
    global.Audio = class ThrowingAudio {
      constructor() {
        throw new Error('Electron media unavailable');
      }
    };

    await expect(speakAsBlinky('Valid provider audio with local setup failure.', {
      allowRapidRepeat: true,
      manageSpeakingSignal: false,
    })).rejects.toMatchObject({
      code: 'TTS_PLAYBACK_FAILED',
      ttsFailure: true,
    });

    expect(URL.revokeObjectURL).toHaveBeenCalledTimes(1);
    expect(browserSpeech.speak).not.toHaveBeenCalled();
    expect(lightingCalls(fetchMock)).toEqual([]);
    expect(getTtsDiagnostics()).toMatchObject({
      lastOutcome: {
        status: 'playback_failed',
        code: 'TTS_PLAYBACK_FAILED',
      },
      circuitBreaker: {
        state: 'CLOSED',
        consecutiveFailures: 0,
      },
    });
  });

  it('rejects empty Blinky audio without substituting a browser voice', async () => {
    installFakeAudio();
    const browserSpeech = installBrowserSpeech();
    const fetchMock = installAudioFetch(() => audioResponse([]));

    await expect(speakAsBlinky('Empty audio failure.', {
      allowRapidRepeat: true,
      manageSpeakingSignal: false,
    })).rejects.toMatchObject({
      code: 'TTS_EMPTY_AUDIO',
      ttsFailure: true,
    });

    expect(browserSpeech.speak).not.toHaveBeenCalled();
    expect(lightingCalls(fetchMock)).toEqual([]);
  });

  it('opens the circuit after genuine failures and keeps Blinky fail-closed', async () => {
    installFakeAudio();
    const browserSpeech = installBrowserSpeech();
    const fetchMock = installAudioFetch(() => audioResponse([]));

    for (const text of ['Circuit failure one.', 'Circuit failure two.', 'Circuit failure three.']) {
      await speakAsBlinky(text, {
        allowRapidRepeat: true,
        manageSpeakingSignal: false,
      }).catch(() => {});
    }

    expect(getTtsDiagnostics().circuitBreaker).toMatchObject({
      state: 'OPEN',
      consecutiveFailures: 3,
    });
    await expect(speakAsBlinky('Circuit-open Blinky request.', {
      allowRapidRepeat: true,
      manageSpeakingSignal: false,
    })).rejects.toMatchObject({ code: 'TTS_CIRCUIT_OPEN', ttsFailure: true });
    expect(providerCallCount(fetchMock)).toBe(3);
    expect(browserSpeech.speak).not.toHaveBeenCalled();
    expect(lightingCalls(fetchMock)).toEqual([]);
  });

  it('allows an explicit same-text replay after a Blinky failure', async () => {
    installFakeAudio();
    const fetchMock = installAudioFetch(() => audioResponse([]));

    await speakAsBlinky('Replay this guidance.', {
      allowRapidRepeat: true,
      manageSpeakingSignal: false,
    }).catch(() => {});
    await speakAsBlinky('Replay this guidance.', {
      allowRapidRepeat: true,
      manageSpeakingSignal: false,
    }).catch(() => {});

    expect(providerCallCount(fetchMock)).toBe(2);
  });

  it('preserves exactly one speaking-light ON/OFF pair for managed personas', async () => {
    installFakeAudio();
    const fetchMock = installAudioFetch();

    await speakAsLora('Managed speaking signal check.', { allowRapidRepeat: true });

    expect(lightingCalls(fetchMock)).toEqual([true, false]);
  });

  it('turns off an older managed speech before starting suppressed Blinky narration', async () => {
    const { instances } = installFakeAudio({ autoEnd: false });
    const fetchMock = installAudioFetch();
    const managed = speakAsLora('Managed speech before Blinky.', { allowRapidRepeat: true });
    await flushMicrotasks();
    expect(lightingCalls(fetchMock)).toEqual([true]);

    const blinky = speakAsBlinky('Suppressed Blinky follows.', {
      allowRapidRepeat: true,
      manageSpeakingSignal: false,
    });
    await managed;
    await flushMicrotasks();
    instances[1].onended?.();
    await blinky;

    expect(lightingCalls(fetchMock)).toEqual([true, false]);
  });

  it('does not emit an OFF for suppressed Blinky before a managed persona starts', async () => {
    const { instances } = installFakeAudio({ autoEnd: false });
    const fetchMock = installAudioFetch();
    const blinky = speakAsBlinky('Suppressed Blinky first.', {
      allowRapidRepeat: true,
      manageSpeakingSignal: false,
    });
    await flushMicrotasks();
    expect(lightingCalls(fetchMock)).toEqual([]);

    const managed = speakAsLora('Managed persona follows.', { allowRapidRepeat: true });
    await blinky;
    await flushMicrotasks();
    expect(lightingCalls(fetchMock)).toEqual([true]);
    instances[1].onended?.();
    await managed;

    expect(lightingCalls(fetchMock)).toEqual([true, false]);
  });
});
