import { afterEach, describe, expect, it } from '@jest/globals';

const ORIGINAL_ENV = { ...process.env };

function restoreEnv() {
  for (const key of Object.keys(process.env)) {
    if (!(key in ORIGINAL_ENV)) delete process.env[key];
  }
  Object.assign(process.env, ORIGINAL_ENV);
}

function fakeAnonJwt() {
  return [
    'eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9',
    'eyJyb2xlIjoiYW5vbiJ9',
    'signature'
  ].join('.');
}

async function importAuth() {
  return import(`../lib/supabaseProxyAuth.js?test=${Date.now()}-${Math.random()}`);
}

describe('Supabase proxy auth headers', () => {
  afterEach(() => {
    restoreEnv();
  });

  it('adds cabinet identity when AA_DEVICE_ID is configured', async () => {
    process.env.SUPABASE_PUBLISHABLE_KEY = 'sb_publishable_test_key';
    delete process.env.AA_SERVICE_TOKEN;
    process.env.AA_DEVICE_TOKEN = 'scoped-device-token';
    process.env.AA_DEVICE_ID = 'cabinet-under-test';

    const { buildSupabaseProxyHeaders } = await importAuth();
    const headers = buildSupabaseProxyHeaders({ 'content-type': 'application/json' });

    expect(headers.apikey).toBe('sb_publishable_test_key');
    expect(headers.Authorization).toBeUndefined();
    expect(headers['x-device-id']).toBe('cabinet-under-test');
    expect(headers['x-device-token']).toBe('scoped-device-token');
  });

  it('marks shared AI providers configured without a service-role key', async () => {
    process.env.SUPABASE_URL = 'https://example.supabase.co';
    process.env.SUPABASE_PUBLISHABLE_KEY = 'sb_publishable_test_key';
    delete process.env.AA_SERVICE_TOKEN;
    process.env.AA_DEVICE_TOKEN = 'scoped-device-token';
    process.env.AA_DEVICE_ID = 'cabinet-under-test';
    delete process.env.SUPABASE_SERVICE_ROLE_KEY;

    const { ensureConfigured } = await import(`../config/env.js?test=${Date.now()}-${Math.random()}`);

    expect(ensureConfigured('gemini')).toBe(true);
    expect(ensureConfigured('claude')).toBe(true);
    expect(ensureConfigured('gpt')).toBe(true);
  });
});
