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
    process.env.SUPABASE_SERVICE_ROLE_KEY = 'sb_secret_test_key';
    process.env.SUPABASE_ANON_KEY = fakeAnonJwt();
    process.env.AA_DEVICE_ID = 'cabinet-under-test';

    const { buildSupabaseProxyHeaders } = await importAuth();
    const headers = buildSupabaseProxyHeaders({ 'content-type': 'application/json' });

    expect(headers.apikey).toBe('sb_secret_test_key');
    expect(headers.Authorization).toBe(`Bearer ${process.env.SUPABASE_ANON_KEY}`);
    expect(headers['x-device-id']).toBe('cabinet-under-test');
  });
});
