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

function fakeAnonJwt() {
  return [
    'eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9',
    'eyJyb2xlIjoiYW5vbiJ9',
    'signature'
  ].join('.');
}

describe('STT adapter Supabase auth handling', () => {
  let originalFetch;

  beforeEach(() => {
    originalFetch = global.fetch;
    restoreEnv();
    process.env.STT_PROVIDER = 'openai';
    process.env.STT_MODEL = 'whisper-1';
    process.env.SUPABASE_URL = 'https://example.supabase.co';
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

  it('uses apikey plus anon bearer for new Supabase opaque secret keys', async () => {
    process.env.SUPABASE_SERVICE_ROLE_KEY = 'sb_secret_test_key';
    process.env.SUPABASE_ANON_KEY = fakeAnonJwt();
    global.fetch = jest.fn(async () => new Response(JSON.stringify({ text: 'hello dewey' }), { status: 200 }));

    const { getSttConfig, transcribeAudio } = await importAdapter();
    const config = getSttConfig();

    expect(config.useSupabaseProxy).toBe(true);
    expect(config.supabaseAuthMode).toBe('apikey_with_anon_bearer');

    const text = await transcribeAudio({
      audioBuffer: Buffer.from('fake audio'),
      requestId: 'stt-opaque-key',
      logger: silentLogger()
    });

    expect(text).toBe('hello dewey');
    const [, init] = global.fetch.mock.calls[0];
    expect(init.headers.apikey).toBe('sb_secret_test_key');
    expect(init.headers.Authorization).toBe(`Bearer ${process.env.SUPABASE_ANON_KEY}`);
  });

  it('keeps Authorization bearer for legacy Supabase JWT service keys', async () => {
    process.env.SUPABASE_SERVICE_ROLE_KEY = [
      'eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9',
      'eyJyb2xlIjoic2VydmljZV9yb2xlIn0',
      'signature'
    ].join('.');
    global.fetch = jest.fn(async () => new Response(JSON.stringify({ text: 'legacy ok' }), { status: 200 }));

    const { getSttConfig, transcribeAudio } = await importAdapter();
    const config = getSttConfig();

    expect(config.useSupabaseProxy).toBe(true);
    expect(config.supabaseAuthMode).toBe('bearer_jwt');

    await transcribeAudio({
      audioBuffer: Buffer.from('fake audio'),
      requestId: 'stt-jwt-key',
      logger: silentLogger()
    });

    const [, init] = global.fetch.mock.calls[0];
    expect(init.headers.Authorization).toContain('Bearer eyJhbGci');
    expect(init.headers.apikey).toBeUndefined();
  });

  it('falls back to direct OpenAI STT when Supabase proxy rejects credentials as invalid JWT', async () => {
    process.env.SUPABASE_SERVICE_ROLE_KEY = 'sb_secret_test_key';
    process.env.SUPABASE_ANON_KEY = fakeAnonJwt();
    process.env.OPENAI_API_KEY = 'sk-test-openai-key';
    global.fetch = jest.fn()
      .mockResolvedValueOnce(new Response(JSON.stringify({ message: 'Invalid JWT' }), { status: 401 }))
      .mockResolvedValueOnce(new Response(JSON.stringify({ text: 'fallback transcript' }), { status: 200 }));

    const { transcribeAudio } = await importAdapter();
    const text = await transcribeAudio({
      audioBuffer: Buffer.from('fake audio'),
      requestId: 'stt-fallback',
      logger: silentLogger()
    });

    expect(text).toBe('fallback transcript');
    expect(global.fetch).toHaveBeenCalledTimes(2);
    expect(String(global.fetch.mock.calls[0][0])).toBe('https://example.supabase.co/functions/v1/whisper-proxy');
    expect(String(global.fetch.mock.calls[1][0])).toBe('https://api.openai.com/v1/audio/transcriptions');
    expect(global.fetch.mock.calls[1][1].headers.Authorization).toBe('Bearer sk-test-openai-key');
  });

  it('classifies unrecoverable Supabase invalid JWT as NOT_AUTHORIZED', async () => {
    process.env.SUPABASE_SERVICE_ROLE_KEY = 'sb_secret_test_key';
    process.env.SUPABASE_ANON_KEY = fakeAnonJwt();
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
    process.env.SUPABASE_SERVICE_ROLE_KEY = 'sb_secret_test_key';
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
