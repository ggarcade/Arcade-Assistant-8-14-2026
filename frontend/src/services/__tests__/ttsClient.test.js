import { afterEach, beforeEach, describe, expect, it, jest } from '@jest/globals';

import {
  getTtsDiagnostics,
  resetTtsDiagnostics,
  speakAsDewey,
  speakAsLora,
} from '../ttsClient.js';

let originalFetch;

function jsonResponse(body, status = 200) {
  return new Response(JSON.stringify(body), {
    status,
    headers: { 'content-type': 'application/json' },
  });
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
