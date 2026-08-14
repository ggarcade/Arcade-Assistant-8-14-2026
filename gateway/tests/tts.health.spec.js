import {
  afterAll,
  afterEach,
  beforeAll,
  beforeEach,
  describe,
  expect,
  it,
  jest
} from '@jest/globals';
import express from 'express';
import { readFileSync } from 'node:fs';
import request from 'supertest';

let originalFetch;
let originalEnv = {};
let logSpy;
let errorSpy;
let getEffectiveTtsConfiguration;

const voiceEnv = {
  DEWEY_VOICE_ID: 'dewey-health-voice',
  LORA_VOICE_ID: 'lora-health-voice',
  SAM_VOICE_ID: 'sam-health-voice',
  DOC_VOICE_ID: 'doc-health-voice',
  WIZ_VOICE_ID: 'wiz-health-voice',
  CHUCK_VOICE_ID: 'chuck-health-voice',
  BLINKY_VOICE_ID: 'blinky-health-voice',
  GUNNER_VOICE_ID: 'gunner-health-voice',
  VICKY_VOICE_ID: 'vicky-health-voice'
};

const managedEnvKeys = [
  ...Object.keys(voiceEnv),
  'ELEVENLABS_API_KEY',
  'SUPABASE_URL',
  'SUPABASE_PUBLISHABLE_KEY',
  'SUPABASE_ANON_KEY',
  'AA_DEVICE_ID',
  'AA_CABINET_ID',
  'AA_DEVICE_TOKEN',
  'AA_SERVICE_TOKEN',
  'TTS_FORCE_DIRECT'
];

function fastApiHealthResponse() {
  return new Response(JSON.stringify({
    status: 'ok',
    library: {
      loaded: true,
      source: 'plugin_bridge',
      game_count: 1,
      platform_count: 1
    },
    services: {
      launchbox_plugin: 'ready'
    }
  }), {
    status: 200,
    headers: { 'content-type': 'application/json' }
  });
}

function configureTts({ directKey = null, proxy = false, forceDirect = false } = {}) {
  for (const key of [
    'ELEVENLABS_API_KEY',
    'SUPABASE_URL',
    'SUPABASE_PUBLISHABLE_KEY',
    'SUPABASE_ANON_KEY',
    'AA_DEVICE_ID',
    'AA_CABINET_ID',
    'AA_DEVICE_TOKEN',
    'AA_SERVICE_TOKEN',
    'TTS_FORCE_DIRECT'
  ]) {
    delete process.env[key];
  }
  if (directKey) process.env.ELEVENLABS_API_KEY = directKey;
  if (proxy) {
    process.env.SUPABASE_URL = 'https://tts-health.supabase.test';
    process.env.SUPABASE_PUBLISHABLE_KEY = 'publishable-health-test-key';
    process.env.AA_DEVICE_ID = 'gateway-health-cabinet';
    process.env.AA_DEVICE_TOKEN = 'device-token-private-health-test';
  }
  if (forceDirect) process.env.TTS_FORCE_DIRECT = 'true';
}

function extractConsoleData(calls) {
  const seen = new WeakSet();
  const values = [];
  const visit = (value) => {
    if (value === null || (typeof value !== 'object' && typeof value !== 'function')) {
      values.push(String(value));
      return;
    }
    if (seen.has(value)) return;
    seen.add(value);
    if (value instanceof Error) {
      values.push(String(value.name), String(value.message), String(value.stack));
      visit(value.cause);
    }
    for (const key of Reflect.ownKeys(value)) {
      values.push(String(key));
      const descriptor = Object.getOwnPropertyDescriptor(value, key);
      if (descriptor && Object.prototype.hasOwnProperty.call(descriptor, 'value')) {
        visit(descriptor.value);
      }
    }
  };

  for (const call of calls) {
    for (const argument of call) visit(argument);
  }
  return values.join('\n');
}

describe('Gateway TTS health voice map', () => {
  let app;

  beforeAll(async () => {
    originalFetch = global.fetch;
    originalEnv = Object.fromEntries(
      managedEnvKeys.map((key) => [key, process.env[key]])
    );
    Object.assign(process.env, voiceEnv);
    configureTts({ proxy: true });

    global.fetch = jest.fn();

    const ttsModule = await import('../routes/tts.js');
    getEffectiveTtsConfiguration = ttsModule.getEffectiveTtsConfiguration;
    const { default: healthRoutes } = await import(`../routes/health.js?ttsHealth=${Date.now()}`);
    app = express();
    app.use(express.json());
    app.locals.fastapiUrl = 'http://fastapi.test';
    app.use('/api/health', healthRoutes);
    app.use('/api/voice', ttsModule.default);
  });

  beforeEach(() => {
    configureTts({ proxy: true });
    app.locals.fastapiUrl = 'http://fastapi.test';
    global.fetch.mockReset();
    global.fetch.mockImplementation(async (url) => {
      if (String(url) === 'http://fastapi.test/health') return fastApiHealthResponse();
      throw new Error('Unexpected fetch target');
    });
    logSpy = jest.spyOn(console, 'log').mockImplementation(() => {});
    errorSpy = jest.spyOn(console, 'error').mockImplementation(() => {});
  });

  afterEach(() => {
    logSpy.mockRestore();
    errorSpy.mockRestore();
  });

  afterAll(() => {
    global.fetch = originalFetch;
    for (const key of managedEnvKeys) {
      if (originalEnv[key] === undefined) delete process.env[key];
      else process.env[key] = originalEnv[key];
    }
    jest.restoreAllMocks();
  });

  it('reports every demo persona voice profile', async () => {
    const response = await request(app).get('/api/health');

    expect(response.status).toBe(200);
    expect(response.body.services.tts.voices).toMatchObject({
      dewey: 'dewey-health-voice',
      lora: 'lora-health-voice',
      sam: 'sam-health-voice',
      doc: 'doc-health-voice',
      wiz: 'wiz-health-voice',
      chuck: 'chuck-health-voice',
      blinky: 'blinky-health-voice',
      gunner: 'gunner-health-voice',
      vicky: 'vicky-health-voice'
    });
  });

  it.each([
    [
      'prefers the scoped proxy when direct and proxy are configured',
      { directKey: 'direct-health-test-key', proxy: true },
      'http://fastapi.test',
      { configured: true, provider: 'supabase-elevenlabs-proxy' }
    ],
    [
      'uses direct when force-direct has a valid direct key',
      { directKey: 'direct-health-test-key', proxy: true, forceDirect: true },
      'http://fastapi.test',
      { configured: true, provider: 'elevenlabs-direct' }
    ],
    [
      'fails closed when force-direct has a proxy but no direct key',
      { proxy: true, forceDirect: true },
      'http://fastapi.test',
      { configured: false, provider: 'unconfigured' }
    ],
    [
      'uses FastAPI when no cloud provider is configured',
      {},
      'http://fastapi.test',
      { configured: true, provider: 'fastapi-local' }
    ],
    [
      'preserves FastAPI fallback when force-direct has no cloud provider',
      { forceDirect: true },
      'http://fastapi.test',
      { configured: true, provider: 'fastapi-local' }
    ],
    [
      'rejects a placeholder direct key when no fallback is configured',
      { directKey: 'placeholder-boot-only' },
      null,
      { configured: false, provider: 'unconfigured' }
    ]
  ])('%s', (_name, configuration, fastapiUrl, expected) => {
    configureTts(configuration);
    expect(getEffectiveTtsConfiguration({ fastapiUrl })).toEqual(expected);
  });

  it('reports configured TTS as unverified without probing a provider', async () => {
    const response = await request(app).get('/api/health');

    expect(response.status).toBe(200);
    expect(response.body.services.tts).toEqual(expect.objectContaining({
      configured: true,
      available: null,
      status: 'configured_unverified',
      provider: 'supabase-elevenlabs-proxy'
    }));
    expect(global.fetch).toHaveBeenCalledTimes(1);
    expect(global.fetch.mock.calls[0][0]).toBe('http://fastapi.test/health');
  });

  it('treats placeholder direct credentials as unconfigured without probing a provider', async () => {
    configureTts({ directKey: 'placeholder-boot-only' });
    app.locals.fastapiUrl = null;

    const response = await request(app).get('/api/health');

    expect(response.status).toBe(200);
    expect(response.body.services.tts).toEqual(expect.objectContaining({
      configured: false,
      available: null,
      status: 'unconfigured',
      provider: 'unconfigured'
    }));
    expect(global.fetch).not.toHaveBeenCalled();
  });

  it('reports the configured FastAPI fallback without a TTS provider probe', async () => {
    configureTts();

    const response = await request(app).get('/api/health');

    expect(response.status).toBe(200);
    expect(response.body.services.tts).toEqual(expect.objectContaining({
      configured: true,
      available: null,
      status: 'configured_unverified',
      provider: 'fastapi-local'
    }));
    expect(global.fetch).toHaveBeenCalledTimes(1);
    expect(global.fetch.mock.calls[0][0]).toBe('http://fastapi.test/health');
  });

  it('reports the LaunchBox index readiness snapshot', async () => {
    const response = await request(app).get('/api/health');

    expect(response.status).toBe(200);
    expect(response.body.services.launchbox_index).toEqual(expect.objectContaining({
      ready: expect.any(Boolean),
      source: expect.any(String),
      total_entries: expect.any(Number),
      platform_count: expect.any(Number),
      video_files: expect.any(Number),
      backend_library: expect.objectContaining({
        loaded: true,
        source: 'plugin_bridge',
        game_count: 1,
        platform_count: 1
      })
    }));
    expect(response.body.services.plugin_bridge).toEqual(expect.objectContaining({
      active: true,
      source: 'plugin_bridge',
      startup_service: 'ready'
    }));
  });

  it('keeps the allowlisted outcome logger as the only console call in the TTS route', () => {
    const source = readFileSync(new URL('../routes/tts.js', import.meta.url), 'utf8');
    const routeSource = source.slice(
      source.indexOf("router.post('/tts'"),
      source.indexOf('// List available voices')
    );

    expect((source.match(/console\.log\('\[TTS\]'/g) || []).length).toBe(1);
    expect((routeSource.match(/console\.(log|error|warn)/g) || []).length).toBe(0);
  });

  it('keeps Edge provider failures classified without logging or returning raw bodies', () => {
    const source = readFileSync(
      new URL('../../supabase/functions/elevenlabs-proxy/index.ts', import.meta.url),
      'utf8'
    );

    expect(source).toContain('TTS_EDGE_AUTH_FAILED');
    expect(source).toContain('TTS_UPSTREAM_AUTH_FAILED');
    expect(source).toContain('[TTS_ERROR_CODE_HEADER]: errorCode');
    expect(source).not.toMatch(/elevenLabsResponse\.text\s*\(/);
    expect(source).not.toMatch(/detail\s*:\s*errorText/);
    expect(source).not.toMatch(/voice:\s*\$\{voiceId\}/);
    expect(source).not.toMatch(/error instanceof Error \? error\.message/);
  });

  it('detects raw errors nested inside cyclic console arguments', () => {
    const errorSecret = 'cycle-safe-error-private-marker';
    const causeSecret = 'cycle-safe-cause-private-marker';
    const nestedError = new Error(errorSecret);
    nestedError.cause = new Error(causeSecret);
    const cyclic = { nested: [{ error: nestedError }] };
    cyclic.self = cyclic;

    const extracted = extractConsoleData([['prefix', cyclic]]);

    expect(extracted.includes(errorSecret)).toBe(true);
    expect(extracted.includes(causeSecret)).toBe(true);
  });

  it('privately logs invalid cloud requests without dispatching a provider call', async () => {
    const requestBodySecret = 'invalid-request-private-marker';

    const response = await request(app)
      .post('/api/voice/tts')
      .set('x-device-id', 'Cabinet Invalid')
      .send({ voice_profile: 'blinky', private_marker: requestBodySecret });

    expect(response.status).toBe(400);
    expect(global.fetch).not.toHaveBeenCalled();
    const logged = extractConsoleData([...logSpy.mock.calls, ...errorSpy.mock.calls]);
    expect(logged.includes(requestBodySecret)).toBe(false);
    expect(logSpy.mock.calls.flat().find((value) => value?.result === 'invalid_request')).toEqual({
      device_id: 'Cabinet_Invalid',
      persona: 'blinky',
      text_length: 0,
      provider: 'supabase-elevenlabs-proxy',
      provider_status: null,
      result: 'invalid_request',
      latency_ms: expect.any(Number),
      error_code: 'TTS_INVALID_TEXT'
    });
  });

  it('fails closed and logs privately when forced direct lacks a direct key', async () => {
    const narrationSecret = 'forced-direct-unconfigured-private-marker';
    const requestBodySecret = 'forced-direct-body-private-marker';
    configureTts({ proxy: true, forceDirect: true });

    const response = await request(app)
      .post('/api/voice/tts')
      .set('x-device-id', 'Cabinet Unconfigured')
      .send({
        text: narrationSecret,
        voice_profile: 'blinky',
        private_marker: requestBodySecret
      });

    expect(response.status).toBe(501);
    expect(global.fetch).not.toHaveBeenCalled();
    const logged = extractConsoleData([...logSpy.mock.calls, ...errorSpy.mock.calls]);
    expect(logged.includes(narrationSecret)).toBe(false);
    expect(logged.includes(requestBodySecret)).toBe(false);
    expect(logSpy.mock.calls.flat().find((value) => value?.result === 'unconfigured')).toEqual({
      device_id: 'Cabinet_Unconfigured',
      persona: 'blinky',
      text_length: narrationSecret.length,
      provider: null,
      provider_status: null,
      result: 'unconfigured',
      latency_ms: expect.any(Number),
      error_code: 'TTS_NOT_CONFIGURED'
    });
  });

  it('validates missing text before rejecting forced direct without a direct key', async () => {
    const requestBodySecret = 'forced-direct-missing-text-private-marker';
    configureTts({ proxy: true, forceDirect: true });

    const response = await request(app)
      .post('/api/voice/tts')
      .set('x-device-id', 'Cabinet Forced Missing')
      .send({ voice_profile: 'blinky', private_marker: requestBodySecret });

    expect(response.status).toBe(400);
    expect(global.fetch).not.toHaveBeenCalled();
    const logged = extractConsoleData([...logSpy.mock.calls, ...errorSpy.mock.calls]);
    expect(logged.includes(requestBodySecret)).toBe(false);
    expect(logSpy.mock.calls).toHaveLength(1);
    expect(logSpy.mock.calls.flat().find((value) => value?.result === 'invalid_request')).toEqual({
      device_id: 'Cabinet_Forced_Missing',
      persona: 'blinky',
      text_length: 0,
      provider: null,
      provider_status: null,
      result: 'invalid_request',
      latency_ms: expect.any(Number),
      error_code: 'TTS_INVALID_TEXT'
    });
  });

  it('validates text length before rejecting forced direct without a direct key', async () => {
    const overlengthSecret = `forced-direct-overlength-private-marker-${'x'.repeat(2501)}`;
    configureTts({ proxy: true, forceDirect: true });

    const response = await request(app)
      .post('/api/voice/tts')
      .set('x-device-id', 'Cabinet Forced Length')
      .send({ text: overlengthSecret, voice_profile: 'blinky' });

    expect(response.status).toBe(400);
    expect(global.fetch).not.toHaveBeenCalled();
    const logged = extractConsoleData([...logSpy.mock.calls, ...errorSpy.mock.calls]);
    expect(logged.includes(overlengthSecret)).toBe(false);
    expect(logSpy.mock.calls).toHaveLength(1);
    expect(logSpy.mock.calls.flat().find((value) => value?.result === 'invalid_request')).toEqual({
      device_id: 'Cabinet_Forced_Length',
      persona: 'blinky',
      text_length: overlengthSecret.length,
      provider: null,
      provider_status: null,
      result: 'invalid_request',
      latency_ms: expect.any(Number),
      error_code: 'TTS_TEXT_TOO_LONG'
    });
  });

  it('labels a successful FastAPI fallback outcome', async () => {
    const narrationSecret = 'fastapi-success-private-marker';
    configureTts();
    global.fetch.mockResolvedValueOnce(new Response(Uint8Array.from([4, 5, 6]), {
      status: 200,
      headers: { 'content-type': 'audio/mpeg' }
    }));

    const response = await request(app)
      .post('/api/voice/tts')
      .set('x-device-id', 'Cabinet FastAPI Success')
      .send({ text: narrationSecret, voice_profile: 'blinky' });

    expect(response.status).toBe(200);
    const logged = extractConsoleData([...logSpy.mock.calls, ...errorSpy.mock.calls]);
    expect(logged.includes(narrationSecret)).toBe(false);
    expect(logSpy.mock.calls.flat().find((value) => value?.result === 'success')).toEqual({
      device_id: 'Cabinet_FastAPI_Success',
      persona: 'blinky',
      text_length: narrationSecret.length,
      provider: 'fastapi-local',
      provider_status: 200,
      result: 'success',
      latency_ms: expect.any(Number),
      error_code: null
    });
  });

  it('labels a FastAPI fallback HTTP error without logging its response body', async () => {
    const narrationSecret = 'fastapi-http-private-marker';
    const providerErrorSecret = 'fastapi-response-private-marker';
    configureTts();
    global.fetch.mockResolvedValueOnce(new Response(providerErrorSecret, {
      status: 503,
      headers: { 'content-type': 'text/plain' }
    }));

    const response = await request(app)
      .post('/api/voice/tts')
      .set('x-device-id', 'Cabinet FastAPI Error')
      .send({ text: narrationSecret, voice_profile: 'blinky' });

    expect(response.status).toBe(503);
    const logged = extractConsoleData([...logSpy.mock.calls, ...errorSpy.mock.calls]);
    expect(logged.includes(narrationSecret)).toBe(false);
    expect(logged.includes(providerErrorSecret)).toBe(false);
    expect(logSpy.mock.calls.flat().find((value) => value?.result === 'provider_error')).toEqual({
      device_id: 'Cabinet_FastAPI_Error',
      persona: 'blinky',
      text_length: narrationSecret.length,
      provider: 'fastapi-local',
      provider_status: 503,
      result: 'provider_error',
      latency_ms: expect.any(Number),
      error_code: 'TTS_BACKEND_HTTP_ERROR'
    });
  });

  it('labels an unavailable FastAPI fallback without logging the raw error', async () => {
    const narrationSecret = 'fastapi-unavailable-private-marker';
    const rawErrorSecret = 'fastapi-raw-error-private-marker';
    configureTts();
    global.fetch.mockRejectedValueOnce(new Error(rawErrorSecret));

    const response = await request(app)
      .post('/api/voice/tts')
      .set('x-device-id', 'Cabinet FastAPI Unavailable')
      .send({ text: narrationSecret, voice_profile: 'blinky' });

    expect(response.status).toBe(503);
    const logged = extractConsoleData([...logSpy.mock.calls, ...errorSpy.mock.calls]);
    expect(logged.includes(narrationSecret)).toBe(false);
    expect(logged.includes(rawErrorSecret)).toBe(false);
    expect(logSpy.mock.calls.flat().find((value) => value?.result === 'backend_unavailable')).toEqual({
      device_id: 'Cabinet_FastAPI_Unavailable',
      persona: 'blinky',
      text_length: narrationSecret.length,
      provider: 'fastapi-local',
      provider_status: null,
      result: 'backend_unavailable',
      latency_ms: expect.any(Number),
      error_code: 'TTS_BACKEND_UNAVAILABLE'
    });
  });

  it('logs only allowlisted TTS outcome fields after provider success', async () => {
    const narrationSecret = 'narration-private-success-marker';
    const requestBodySecret = 'request-body-private-success-marker';
    const rawVoiceSecret = 'raw-voice-private-success-marker';
    global.fetch.mockImplementationOnce(async () => new Response(Uint8Array.from([1, 2, 3]), {
      status: 200,
      headers: { 'content-type': 'audio/mpeg' }
    }));

    const response = await request(app)
      .post('/api/voice/tts')
      .set('x-device-id', 'Cabinet 01')
      .send({
        text: narrationSecret,
        voice_profile: 'blinky',
        voice_id: rawVoiceSecret,
        private_marker: requestBodySecret
      });

    expect(response.status).toBe(200);
    const logged = extractConsoleData([...logSpy.mock.calls, ...errorSpy.mock.calls]);
    for (const secret of [
      narrationSecret,
      requestBodySecret,
      rawVoiceSecret,
      process.env.AA_DEVICE_TOKEN
    ]) {
      expect(logged.includes(secret)).toBe(false);
    }

    const outcome = logSpy.mock.calls.flat().find((value) => value?.result === 'success');
    expect(Object.keys(outcome).sort()).toEqual([
      'device_id',
      'error_code',
      'latency_ms',
      'persona',
      'provider',
      'provider_status',
      'result',
      'text_length'
    ]);
    expect(outcome).toEqual({
      device_id: 'Cabinet_01',
      persona: 'blinky',
      text_length: narrationSecret.length,
      provider: 'supabase-elevenlabs-proxy',
      provider_status: 200,
      result: 'success',
      latency_ms: expect.any(Number),
      error_code: null
    });
    expect(Number.isInteger(outcome.latency_ms)).toBe(true);
    expect(outcome.latency_ms).toBeGreaterThanOrEqual(0);
    expect(outcome.latency_ms).toBeLessThanOrEqual(60000);
  });

  it('classifies an Edge cabinet-auth rejection without leaking private data', async () => {
    const narrationSecret = 'narration-private-edge-auth-marker';
    const requestBodySecret = 'request-body-private-edge-auth-marker';
    const providerErrorSecret = 'provider-response-private-edge-auth-marker';
    const providerResponse = new Response(providerErrorSecret, {
      status: 401,
      headers: {
        'content-type': 'application/json',
        'x-aa-tts-error-code': 'TTS_EDGE_AUTH_FAILED'
      }
    });
    global.fetch.mockResolvedValueOnce(providerResponse);

    const response = await request(app)
      .post('/api/voice/tts')
      .set('x-device-id', 'Cabinet Edge Auth')
      .send({
        text: narrationSecret,
        voice_profile: 'blinky',
        private_marker: requestBodySecret
      });

    expect(response.status).toBe(401);
    expect(response.body).toEqual({
      error: 'TTS API error',
      message: 'Failed to generate speech',
      code: 'TTS_EDGE_AUTH_FAILED',
      service: 'tts'
    });
    const logged = extractConsoleData([...logSpy.mock.calls, ...errorSpy.mock.calls]);
    for (const secret of [
      narrationSecret,
      requestBodySecret,
      providerErrorSecret,
      process.env.AA_DEVICE_TOKEN
    ]) {
      expect(logged.includes(secret)).toBe(false);
      expect(JSON.stringify(response.body).includes(secret)).toBe(false);
    }
    expect(providerResponse.bodyUsed).toBe(true);
    expect(logSpy.mock.calls.flat().find((value) => value?.result === 'provider_error')).toEqual({
      device_id: 'Cabinet_Edge_Auth',
      persona: 'blinky',
      text_length: narrationSecret.length,
      provider: 'supabase-elevenlabs-proxy',
      provider_status: 401,
      result: 'provider_error',
      latency_ms: expect.any(Number),
      error_code: 'TTS_EDGE_AUTH_FAILED'
    });
  });

  it('classifies an upstream ElevenLabs auth rejection as a proxy failure', async () => {
    const narrationSecret = 'narration-private-upstream-auth-marker';
    const requestBodySecret = 'request-body-private-upstream-auth-marker';
    const providerErrorSecret = 'provider-response-private-upstream-auth-marker';
    const providerResponse = new Response(providerErrorSecret, {
      status: 502,
      headers: {
        'content-type': 'application/json',
        'x-aa-tts-error-code': 'TTS_UPSTREAM_AUTH_FAILED'
      }
    });
    global.fetch.mockResolvedValueOnce(providerResponse);

    const response = await request(app)
      .post('/api/voice/tts')
      .set('x-device-id', 'Cabinet Upstream Auth')
      .send({
        text: narrationSecret,
        voice_profile: 'blinky',
        private_marker: requestBodySecret
      });

    expect(response.status).toBe(502);
    expect(response.body).toEqual({
      error: 'TTS API error',
      message: 'Failed to generate speech',
      code: 'TTS_UPSTREAM_AUTH_FAILED',
      service: 'tts'
    });
    const logged = extractConsoleData([...logSpy.mock.calls, ...errorSpy.mock.calls]);
    for (const secret of [
      narrationSecret,
      requestBodySecret,
      providerErrorSecret,
      process.env.AA_DEVICE_TOKEN
    ]) {
      expect(logged.includes(secret)).toBe(false);
      expect(JSON.stringify(response.body).includes(secret)).toBe(false);
    }
    expect(providerResponse.bodyUsed).toBe(true);
    expect(logSpy.mock.calls.flat().find((value) => value?.result === 'provider_error')).toEqual({
      device_id: 'Cabinet_Upstream_Auth',
      persona: 'blinky',
      text_length: narrationSecret.length,
      provider: 'supabase-elevenlabs-proxy',
      provider_status: 502,
      result: 'provider_error',
      latency_ms: expect.any(Number),
      error_code: 'TTS_UPSTREAM_AUTH_FAILED'
    });
  });

  it.each([401, 403, 429])(
    'fails closed on unmarked proxy HTTP %i without impersonating caller auth or quota',
    async (providerStatus) => {
      const narrationSecret = 'narration-private-failure-marker';
      const requestBodySecret = 'request-body-private-failure-marker';
      const providerErrorSecret = 'provider-response-private-failure-marker';
      const providerResponse = new Response(providerErrorSecret, {
        status: providerStatus,
        headers: { 'content-type': 'text/plain' }
      });
      global.fetch.mockResolvedValueOnce(providerResponse);

      const response = await request(app)
        .post('/api/voice/tts')
        .set('x-device-id', 'Cabinet 02')
        .send({
          text: narrationSecret,
          voice_profile: 'blinky',
          private_marker: requestBodySecret
        });

      expect(response.status).toBe(502);
      expect(response.body).toEqual({
        error: 'TTS API error',
        message: 'Failed to generate speech',
        code: 'TTS_PROVIDER_HTTP_ERROR',
        service: 'tts'
      });
      const logged = extractConsoleData([...logSpy.mock.calls, ...errorSpy.mock.calls]);
      for (const secret of [
        narrationSecret,
        requestBodySecret,
        providerErrorSecret,
        process.env.AA_DEVICE_TOKEN
      ]) {
        expect(logged.includes(secret)).toBe(false);
      }
      expect(providerResponse.bodyUsed).toBe(true);

      const outcome = logSpy.mock.calls.flat().find((value) => value?.result === 'provider_error');
      expect(outcome).toEqual({
        device_id: 'Cabinet_02',
        persona: 'blinky',
        text_length: narrationSecret.length,
        provider: 'supabase-elevenlabs-proxy',
        provider_status: providerStatus,
        result: 'provider_error',
        latency_ms: expect.any(Number),
        error_code: 'TTS_PROVIDER_HTTP_ERROR'
      });
    }
  );

  it.each([
    [401, 'TTS_UPSTREAM_AUTH_FAILED'],
    [403, 'TTS_UPSTREAM_AUTH_FAILED'],
    [429, 'TTS_UPSTREAM_RATE_LIMITED']
  ])(
    'normalizes direct upstream HTTP %i without impersonating caller auth or quota',
    async (providerStatus, expectedCode) => {
      const providerErrorSecret = `direct-provider-private-${providerStatus}`;
      configureTts({ directKey: 'direct-health-test-key', forceDirect: true });
      global.fetch.mockResolvedValueOnce(new Response(providerErrorSecret, {
        status: providerStatus,
        headers: { 'content-type': 'application/json' }
      }));

      const response = await request(app)
        .post('/api/voice/tts')
        .set('x-device-id', 'Cabinet Direct Provider')
        .send({ text: 'Direct provider classification', voice_profile: 'blinky' });

      expect(response.status).toBe(502);
      expect(response.body).toEqual({
        error: 'TTS API error',
        message: 'Failed to generate speech',
        code: expectedCode,
        service: 'tts'
      });
      const logged = extractConsoleData([...logSpy.mock.calls, ...errorSpy.mock.calls]);
      expect(logged.includes(providerErrorSecret)).toBe(false);
      expect(logSpy.mock.calls.flat().find((value) => value?.result === 'provider_error')).toEqual({
        device_id: 'Cabinet_Direct_Provider',
        persona: 'blinky',
        text_length: 'Direct provider classification'.length,
        provider: 'elevenlabs-direct',
        provider_status: providerStatus,
        result: 'provider_error',
        latency_ms: expect.any(Number),
        error_code: expectedCode
      });
    }
  );

  it('does not log raw provider errors', async () => {
    const narrationSecret = 'narration-private-error-marker';
    const rawErrorSecret = 'raw-error-private-marker';
    global.fetch.mockRejectedValueOnce(new Error(rawErrorSecret));

    const response = await request(app)
      .post('/api/voice/tts')
      .set('x-device-id', 'Cabinet 03')
      .send({ text: narrationSecret, voice_profile: 'blinky' });

    expect(response.status).toBe(500);
    const logged = extractConsoleData([...logSpy.mock.calls, ...errorSpy.mock.calls]);
    expect(logged.includes(narrationSecret)).toBe(false);
    expect(logged.includes(rawErrorSecret)).toBe(false);
    expect(logSpy.mock.calls.flat().find((value) => value?.result === 'internal_error')).toEqual({
      device_id: 'Cabinet_03',
      persona: 'blinky',
      text_length: narrationSecret.length,
      provider: 'supabase-elevenlabs-proxy',
      provider_status: null,
      result: 'internal_error',
      latency_ms: expect.any(Number),
      error_code: 'TTS_INTERNAL_ERROR'
    });
  });
});
