import { afterEach, beforeEach, describe, expect, it, jest } from '@jest/globals';

const ORIGINAL_ENV = { ...process.env };

function restoreEnv() {
  for (const key of Object.keys(process.env)) {
    if (!(key in ORIGINAL_ENV)) delete process.env[key];
  }
  Object.assign(process.env, ORIGINAL_ENV);
}

async function importAdapter() {
  return import(`../lib/sttAdapter.js?test=${Date.now()}-${Math.random()}`);
}

describe('STT adapter Supabase auth handling', () => {
  let originalFetch;

  beforeEach(() => {
    originalFetch = global.fetch;
    restoreEnv();
    process.env.STT_PROVIDER = 'openai';
    process.env.STT_MODEL = 'whisper-1';
    process.env.SUPABASE_URL = 'https://example.supabase.co';
    process.env.SUPABASE_PUBLISHABLE_KEY = 'sb_publishable_test_key';
    process.env.AA_SERVICE_TOKEN = 'scoped-device-token';
    process.env.AA_DEVICE_ID = 'cabinet-under-test';
    delete process.env.SUPABASE_ANON_KEY;
    delete process.env.STT_FORCE_DIRECT;
    delete process.env.WHISPER_API_KEY;
    delete process.env.OPENAI_API_KEY;
  });

  afterEach(() => {
    global.fetch = originalFetch;
    jest.restoreAllMocks();
    restoreEnv();
  });

  it('uses publishable key plus scoped cabinet headers', async () => {
    global.fetch = jest.fn(async () => new Response(JSON.stringify({ text: 'hello dewey' }), { status: 200 }));

    const { getSttConfig, transcribeAudio } = await importAdapter();
    const config = getSttConfig();

    expect(config.useSupabaseProxy).toBe(true);

    const text = await transcribeAudio({
      audioBuffer: Buffer.from('fake audio'),
      requestId: 'stt-opaque-key',
      logger: silentLogger()
    });

    expect(text).toBe('hello dewey');
    const [, init] = global.fetch.mock.calls[0];
    expect(init.headers.apikey).toBe('sb_publishable_test_key');
    expect(init.headers.Authorization).toBeUndefined();
    expect(init.headers['x-device-id']).toBe('cabinet-under-test');
    expect(init.headers['x-device-token']).toBe('scoped-device-token');
  });

  it('classifies rejected scoped credentials as NOT_AUTHORIZED', async () => {
    global.fetch = jest.fn(async () => new Response(JSON.stringify({ message: 'Invalid JWT' }), { status: 401 }));

    const { transcribeAudio } = await importAdapter();

    await expect(transcribeAudio({
      audioBuffer: Buffer.from('fake audio'),
      requestId: 'stt-no-fallback',
      logger: silentLogger()
    })).rejects.toMatchObject({
      status: 401,
      code: 'NOT_AUTHORIZED'
    });
  });

  it('does not treat placeholder OpenAI keys as a direct STT fallback', async () => {
    delete process.env.AA_SERVICE_TOKEN;
    process.env.OPENAI_API_KEY = 'placeholder-boot-only';

    const { getSttConfig, transcribeAudio } = await importAdapter();
    const config = getSttConfig();

    expect(config.useSupabaseProxy).toBe(false);
    expect(config.directApiKey).toBe('');

    await expect(transcribeAudio({
      audioBuffer: Buffer.from('fake audio'),
      requestId: 'stt-placeholder-openai',
      logger: silentLogger()
    })).rejects.toMatchObject({
      status: 501,
      code: 'NOT_CONFIGURED'
    });
  });
});

function silentLogger() {
  return {
    info: () => {},
    warn: () => {},
    error: () => {}
  };
}
