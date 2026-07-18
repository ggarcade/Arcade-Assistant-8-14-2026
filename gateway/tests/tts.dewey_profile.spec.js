import { afterAll, beforeAll, describe, expect, it, jest } from '@jest/globals';
import express from 'express';
import request from 'supertest';

let capturedFetch;
let originalFetch;
let originalElevenLabsKey;
let originalSupabaseUrl;
let originalSupabaseRoleKey;
let originalSupabaseAnonKey;
let originalSupabasePublishableKey;
let originalDeviceToken;
let originalDeviceId;
let originalVoiceEnv = {};

const personaVoiceProfiles = [
  ['dewey', 'DEWEY_VOICE_ID', 'dewey-test-voice-id'],
  ['lora', 'LORA_VOICE_ID', 'lora-test-voice-id'],
  ['sam', 'SAM_VOICE_ID', 'sam-test-voice-id'],
  ['doc', 'DOC_VOICE_ID', 'doc-test-voice-id'],
  ['wiz', 'WIZ_VOICE_ID', 'wiz-test-voice-id'],
  ['chuck', 'CHUCK_VOICE_ID', 'chuck-test-voice-id'],
  ['blinky', 'BLINKY_VOICE_ID', 'blinky-test-voice-id'],
  ['gunner', 'GUNNER_VOICE_ID', 'gunner-test-voice-id'],
  ['vicky', 'VICKY_VOICE_ID', 'vicky-test-voice-id']
];

async function createTestApp(importLabel) {
  const { default: ttsRouter } = await import(`../routes/tts.js?${importLabel}=${Date.now()}`);
  const testApp = express();
  testApp.use(express.json());
  testApp.use('/api/voice', ttsRouter);
  return testApp;
}

beforeAll(async () => {
  originalFetch = global.fetch;
  originalElevenLabsKey = process.env.ELEVENLABS_API_KEY;
  originalSupabaseUrl = process.env.SUPABASE_URL;
  originalSupabaseRoleKey = process.env.SUPABASE_SERVICE_ROLE_KEY;
  originalSupabaseAnonKey = process.env.SUPABASE_ANON_KEY;
  originalSupabasePublishableKey = process.env.SUPABASE_PUBLISHABLE_KEY;
  originalDeviceToken = process.env.AA_SERVICE_TOKEN;
  originalDeviceId = process.env.AA_DEVICE_ID;
  originalVoiceEnv = Object.fromEntries(
    personaVoiceProfiles.map(([, envName]) => [envName, process.env[envName]])
  );

  process.env.ELEVENLABS_API_KEY = 'test-elevenlabs-key';
  delete process.env.SUPABASE_URL;
  delete process.env.SUPABASE_SERVICE_ROLE_KEY;

  global.fetch = jest.fn(async (url, init = {}) => {
    capturedFetch = { url: String(url), init };
    return new Response(new Uint8Array([1, 2, 3]), {
      status: 200,
      headers: { 'content-type': 'audio/mpeg' },
    });
  });
});

afterAll(() => {
  global.fetch = originalFetch;
  if (originalElevenLabsKey === undefined) delete process.env.ELEVENLABS_API_KEY;
  else process.env.ELEVENLABS_API_KEY = originalElevenLabsKey;
  if (originalSupabaseUrl === undefined) delete process.env.SUPABASE_URL;
  else process.env.SUPABASE_URL = originalSupabaseUrl;
  if (originalSupabaseRoleKey === undefined) delete process.env.SUPABASE_SERVICE_ROLE_KEY;
  else process.env.SUPABASE_SERVICE_ROLE_KEY = originalSupabaseRoleKey;
  if (originalSupabaseAnonKey === undefined) delete process.env.SUPABASE_ANON_KEY;
  else process.env.SUPABASE_ANON_KEY = originalSupabaseAnonKey;
  if (originalSupabasePublishableKey === undefined) delete process.env.SUPABASE_PUBLISHABLE_KEY;
  else process.env.SUPABASE_PUBLISHABLE_KEY = originalSupabasePublishableKey;
  if (originalDeviceToken === undefined) delete process.env.AA_SERVICE_TOKEN;
  else process.env.AA_SERVICE_TOKEN = originalDeviceToken;
  if (originalDeviceId === undefined) delete process.env.AA_DEVICE_ID;
  else process.env.AA_DEVICE_ID = originalDeviceId;
  for (const [, envName] of personaVoiceProfiles) {
    if (originalVoiceEnv[envName] === undefined) delete process.env[envName];
    else process.env[envName] = originalVoiceEnv[envName];
  }
  jest.restoreAllMocks();
});

describe('TTS voice profiles', () => {
  it.each(personaVoiceProfiles)('resolves voice_profile %s through %s', async (profile, envName, voiceId) => {
    process.env[envName] = voiceId;
    const app = await createTestApp(`profile-${profile}`);

    const response = await request(app)
      .post('/api/voice/tts')
      .send({ text: `${profile} voice check.`, voice_profile: profile });

    expect(response.status).toBe(200);
    expect(capturedFetch.url).toBe(`https://api.elevenlabs.io/v1/text-to-speech/${voiceId}`);
  });

  it('uses the original Dewey voice when DEWEY_VOICE_ID is not configured', async () => {
    delete process.env.DEWEY_VOICE_ID;
    const app = await createTestApp('deweyProfileDefault');

    const response = await request(app)
      .post('/api/voice/tts')
      .send({ text: 'The cabinet art is part of the story.', voice_profile: 'dewey' });

    expect(response.status).toBe(200);
    expect(capturedFetch.url).toBe('https://api.elevenlabs.io/v1/text-to-speech/t0A4EWIngExKpUqW6AWI');
  });

  it('uses publishable key plus scoped cabinet headers for Supabase TTS', async () => {
    delete process.env.ELEVENLABS_API_KEY;
    process.env.SUPABASE_URL = 'https://example.supabase.co';
    process.env.SUPABASE_PUBLISHABLE_KEY = 'sb_publishable_test_key';
    process.env.AA_SERVICE_TOKEN = 'scoped-device-token';
    process.env.AA_DEVICE_ID = 'cabinet-under-test';
    process.env.DEWEY_VOICE_ID = 'dewey-test-voice-id';

    const app = await createTestApp('deweySupabaseOpaqueKey');

    const response = await request(app)
      .post('/api/voice/tts')
      .send({ text: 'The archive lights are on.', voice_profile: 'dewey' });

    expect(response.status).toBe(200);
    expect(capturedFetch.url).toBe('https://example.supabase.co/functions/v1/elevenlabs-proxy');
    expect(capturedFetch.init.headers.apikey).toBe('sb_publishable_test_key');
    expect(capturedFetch.init.headers.Authorization).toBeUndefined();
    expect(capturedFetch.init.headers['x-device-token']).toBe('scoped-device-token');

    const body = JSON.parse(capturedFetch.init.body);
    expect(body.voice_id).toBe('dewey-test-voice-id');
  });
});
