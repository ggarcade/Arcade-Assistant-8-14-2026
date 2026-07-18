import { afterEach, describe, expect, it, jest } from '@jest/globals';

const ORIGINAL_ENV = { ...process.env };
const ORIGINAL_FETCH = global.fetch;

function restoreEnvironment() {
  for (const key of Object.keys(process.env)) {
    if (!(key in ORIGINAL_ENV)) delete process.env[key];
  }
  Object.assign(process.env, ORIGINAL_ENV);
  global.fetch = ORIGINAL_FETCH;
}

describe('ScoreKeeper scoped cloud sync', () => {
  afterEach(restoreEnvironment);

  it('sends the supported score schema through cabinet-api', async () => {
    process.env.SUPABASE_URL = 'https://example.supabase.co';
    process.env.SUPABASE_PUBLISHABLE_KEY = 'sb_publishable_test_key';
    process.env.AA_SERVICE_TOKEN = 'scoped-device-token';
    process.env.AA_DEVICE_ID = 'cabinet-under-test';
    global.fetch = jest.fn(async () => ({ ok: true }));
    const { insertScore } = await import(`../services/supabase_client.js?test=${Date.now()}`);

    const result = await insertScore('cabinet-under-test', 'pacman', 'AAA', 12345, {
      source: 'hiscore_watcher',
      game_title: 'Pac-Man',
      ignored: 'not forwarded',
    });

    expect(result).toBe(true);
    expect(global.fetch).toHaveBeenCalledTimes(1);
    const [url, request] = global.fetch.mock.calls[0];
    expect(url).toBe('https://example.supabase.co/functions/v1/cabinet-api');
    expect(request.headers.Authorization).toBeUndefined();
    expect(request.headers['x-device-token']).toBe('scoped-device-token');
    expect(JSON.parse(request.body)).toEqual({
      action: 'score_insert',
      game_id: 'pacman',
      player: 'AAA',
      score: 12345,
      game_title: 'Pac-Man',
      source: 'hiscore_watcher',
    });
  });
});
