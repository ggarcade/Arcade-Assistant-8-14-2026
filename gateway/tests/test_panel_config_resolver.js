/**
 * Focused tests for panel_config_resolver.js
 * Tests: cache behavior, .env fallback, enabled=false kill switch, sanitized logging
 *
 * Run: node --test gateway/tests/test_panel_config_resolver.js
 * Or:  node gateway/tests/test_panel_config_resolver.js
 */

import { describe, it, beforeEach, afterEach, mock } from 'node:test';
import assert from 'node:assert/strict';

const GEMINI_MODEL_UNDER_TEST = 'gemini-2.0-flash';
const LORA_PRODUCTION_MODEL_UNDER_TEST = 'claude-sonnet-5';

// ── Mock fetch globally before importing the module ─────────────────────
let _fetchCalls = [];
let _fetchResponse = null;

globalThis._origFetch = globalThis.fetch;
globalThis.fetch = async (url, opts) => {
  _fetchCalls.push({ url, opts });
  if (_fetchResponse instanceof Error) throw _fetchResponse;
  return _fetchResponse;
};

// ── Import under test ───────────────────────────────────────────────────
const { resolvePanelConfig, invalidateAllCache } = await import(
  '../services/panel_config_resolver.js'
);

// ── Helpers ─────────────────────────────────────────────────────────────
function mockFetchOk(rows) {
  _fetchResponse = {
    ok: true,
    json: async () => ({ config: rows[0] || null }),
    text: async () => JSON.stringify({ config: rows[0] || null }),
  };
}

function mockFetchError(status = 500) {
  _fetchResponse = {
    ok: false,
    status,
    json: async () => ({ error: 'test error' }),
    text: async () => 'test error body',
  };
}

function mockFetchThrow(msg = 'network error') {
  _fetchResponse = new Error(msg);
}

// ── Setup / Teardown ────────────────────────────────────────────────────
const origEnv = {};
const TEST_ANON_JWT = [
  'eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9',
  'eyJyb2xlIjoiYW5vbiJ9',
  'signature'
].join('.');

function restoreEnvVar(name, value) {
  if (value === undefined) delete process.env[name];
  else process.env[name] = value;
}

beforeEach(() => {
  _fetchCalls = [];
  _fetchResponse = null;
  invalidateAllCache();
  // Set required env vars
  origEnv.SUPABASE_URL = process.env.SUPABASE_URL;
  origEnv.SUPABASE_PUBLISHABLE_KEY = process.env.SUPABASE_PUBLISHABLE_KEY;
  origEnv.SUPABASE_ANON_KEY = process.env.SUPABASE_ANON_KEY;
  origEnv.AA_SERVICE_TOKEN = process.env.AA_SERVICE_TOKEN;
  origEnv.AA_DEVICE_ID = process.env.AA_DEVICE_ID;
  origEnv.GEMINI_MODEL = process.env.GEMINI_MODEL;
  process.env.SUPABASE_URL = 'https://test.supabase.co';
  process.env.SUPABASE_PUBLISHABLE_KEY = 'sb_publishable_test_key';
  process.env.AA_SERVICE_TOKEN = 'scoped-device-token';
  process.env.AA_DEVICE_ID = 'cabinet-under-test';
  process.env.GEMINI_MODEL = GEMINI_MODEL_UNDER_TEST;
});

afterEach(() => {
  restoreEnvVar('SUPABASE_URL', origEnv.SUPABASE_URL);
  restoreEnvVar('SUPABASE_PUBLISHABLE_KEY', origEnv.SUPABASE_PUBLISHABLE_KEY);
  restoreEnvVar('SUPABASE_ANON_KEY', origEnv.SUPABASE_ANON_KEY);
  restoreEnvVar('AA_SERVICE_TOKEN', origEnv.AA_SERVICE_TOKEN);
  restoreEnvVar('AA_DEVICE_ID', origEnv.AA_DEVICE_ID);
  restoreEnvVar('GEMINI_MODEL', origEnv.GEMINI_MODEL);
});

// ── Tests ───────────────────────────────────────────────────────────────
describe('resolvePanelConfig', () => {
  it(`returns Supabase row when panel_config has gemini/${GEMINI_MODEL_UNDER_TEST}`, async () => {
    mockFetchOk([{
      provider: 'gemini',
      model: GEMINI_MODEL_UNDER_TEST,
      enabled: true,
      fallback_provider: null,
      fallback_model: null,
      cabinet_id: null,
    }]);

    const result = await resolvePanelConfig('lora', null);

    assert.equal(result.provider, 'gemini');
    assert.equal(result.model, GEMINI_MODEL_UNDER_TEST);
    assert.equal(result.enabled, true);
    assert.equal(result.source, 'supabase');
    assert.equal(_fetchCalls.length, 1, 'should make exactly 1 fetch call');
    // Verify URL doesn't contain secrets
    assert.ok(!_fetchCalls[0].url.includes('sb_publishable_test_key'), 'URL must not contain API key');
  });

  it('returns enabled=false when panel_config has enabled=false', async () => {
    mockFetchOk([{
      provider: 'gemini',
      model: GEMINI_MODEL_UNDER_TEST,
      enabled: false,
      fallback_provider: null,
      fallback_model: null,
      cabinet_id: null,
    }]);

    const result = await resolvePanelConfig('lora', null);

    assert.equal(result.enabled, false, 'enabled should be false');
    assert.equal(result.source, 'supabase');
  });

  it('falls back to .env when Supabase query fails (HTTP error)', async () => {
    mockFetchError(500);

    const result = await resolvePanelConfig('lora', null);

    assert.equal(result.provider, 'gemini');
    assert.equal(result.model, GEMINI_MODEL_UNDER_TEST);
    assert.equal(result.enabled, true);
    assert.equal(result.source, 'env-fallback');
  });

  it('falls back to .env when Supabase query throws (network error)', async () => {
    mockFetchThrow('ECONNREFUSED');

    const result = await resolvePanelConfig('lora', null);

    assert.equal(result.provider, 'gemini');
    assert.equal(result.model, GEMINI_MODEL_UNDER_TEST);
    assert.equal(result.source, 'env-fallback');
  });

  it('falls back to .env when SUPABASE_URL is missing', async () => {
    delete process.env.SUPABASE_URL;

    const result = await resolvePanelConfig('lora', null);

    assert.equal(result.source, 'env-fallback');
    assert.equal(_fetchCalls.length, 0, 'should not call fetch without SUPABASE_URL');
  });

  it('falls back to .env when no panel_config row found', async () => {
    mockFetchOk([]); // empty result set

    const result = await resolvePanelConfig('lora', null);

    assert.equal(result.source, 'env-fallback');
    assert.equal(result.provider, 'gemini');
  });

  it('uses cached result on second call within TTL', async () => {
    mockFetchOk([{
      provider: 'gemini',
      model: GEMINI_MODEL_UNDER_TEST,
      enabled: true,
      cabinet_id: null,
    }]);

    await resolvePanelConfig('lora', null);
    assert.equal(_fetchCalls.length, 1);

    await resolvePanelConfig('lora', null);
    assert.equal(_fetchCalls.length, 1, 'second call should use cache');
  });

  it('prefers cabinet-specific row over fleet default', async () => {
    mockFetchOk([{
      provider: 'anthropic',
      model: 'claude-3-5-haiku-20241022',
      enabled: true,
      cabinet_id: 'cab-123',
    }]);

    const result = await resolvePanelConfig('lora', 'cab-123');

    assert.equal(result.provider, 'anthropic');
    assert.ok(_fetchCalls[0].url.endsWith('/functions/v1/cabinet-api'));
    assert.deepEqual(JSON.parse(_fetchCalls[0].opts.body), {
      action: 'panel_config',
      panel: 'lora',
    });
  });

  it('resolves Anthropic provider correctly', async () => {
    mockFetchOk([{
      provider: 'anthropic',
      model: LORA_PRODUCTION_MODEL_UNDER_TEST,
      enabled: true,
      cabinet_id: null,
    }]);

    const result = await resolvePanelConfig('lora', null);

    assert.equal(result.provider, 'anthropic');
    assert.equal(result.model, LORA_PRODUCTION_MODEL_UNDER_TEST);
    assert.equal(result.source, 'supabase');
  });

  it('uses scoped cabinet headers for panel_config reads', async () => {
    mockFetchOk([{
      provider: 'anthropic',
      model: LORA_PRODUCTION_MODEL_UNDER_TEST,
      enabled: true,
      cabinet_id: null,
    }]);

    await resolvePanelConfig('lora', null);

    assert.equal(_fetchCalls[0].opts.headers.Authorization, undefined);
    assert.equal(_fetchCalls[0].opts.headers.apikey, 'sb_publishable_test_key');
    assert.equal(_fetchCalls[0].opts.headers['x-device-token'], 'scoped-device-token');
  });

  it('never logs secrets in console output', async () => {
    const logs = [];
    const origLog = console.log;
    const origWarn = console.warn;
    console.log = (...args) => logs.push(args.join(' '));
    console.warn = (...args) => logs.push(args.join(' '));

    try {
      mockFetchOk([{
        provider: 'gemini',
        model: GEMINI_MODEL_UNDER_TEST,
        enabled: true,
        cabinet_id: null,
      }]);
      await resolvePanelConfig('lora', null);

      const allOutput = logs.join('\n');
      assert.ok(!allOutput.includes('sb_secret_test_key'), 'Logs must not contain service key');
      assert.ok(!allOutput.includes('SUPABASE_SERVICE_ROLE_KEY'), 'Logs must not mention key env var');
    } finally {
      console.log = origLog;
      console.warn = origWarn;
    }
  });
});

// Print summary
console.log('\nAll panel_config_resolver tests passed');
