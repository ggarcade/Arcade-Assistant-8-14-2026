import { afterEach, beforeEach, describe, expect, it, jest } from '@jest/globals';

import { getTriviaSchedulerStatus } from '../../frontend/src/services/deweyClient.js';
import {
  buildTriviaFreshnessState,
  formatTriviaRelativeTime
} from '../../frontend/src/panels/dewey/trivia/triviaFreshness.js';

const NOW = new Date('2026-06-11T23:00:00.000Z');

const response = (body, options = {}) => ({
  ok: options.ok ?? true,
  status: options.status ?? 200,
  json: async () => body
});

let originalFetch;

beforeEach(() => {
  originalFetch = global.fetch;
  global.fetch = jest.fn();
});

afterEach(() => {
  global.fetch = originalFetch;
  jest.restoreAllMocks();
});

describe('Dewey trivia freshness', () => {
  it('formats recent scheduler timestamps as relative freshness', () => {
    expect(formatTriviaRelativeTime('2026-06-11T22:55:00.000Z', NOW)).toBe('5 minutes ago');
    expect(formatTriviaRelativeTime('2026-06-11T21:00:00.000Z', NOW)).toBe('2 hours ago');
    expect(formatTriviaRelativeTime('2026-06-09T23:00:00.000Z', NOW)).toBe('2 days ago');
  });

  it('reports a refreshed state when the scheduler has run', () => {
    const state = buildTriviaFreshnessState({
      enabled: true,
      running: true,
      last_run: '2026-06-11T22:55:00.000Z'
    }, NOW);

    expect(state).toEqual({
      tone: 'running',
      label: 'Trivia refreshed 5 minutes ago.'
    });
  });

  it('reports the never-run scheduler state honestly', () => {
    expect(buildTriviaFreshnessState({ enabled: true, running: false, last_run: null }, NOW)).toEqual({
      tone: 'never',
      label: 'Trivia has not refreshed yet.'
    });
  });

  it('reports the disabled scheduler state honestly', () => {
    expect(buildTriviaFreshnessState({ enabled: false, running: false, last_run: null }, NOW)).toEqual({
      tone: 'disabled',
      label: 'Trivia refresh is disabled.'
    });
  });

  it('reports unavailable freshness for missing or invalid payloads', () => {
    expect(buildTriviaFreshnessState(null, NOW)).toEqual({
      tone: 'unavailable',
      label: 'Trivia freshness unavailable.'
    });
    expect(buildTriviaFreshnessState({ enabled: true, last_run: 'not a date' }, NOW)).toEqual({
      tone: 'unavailable',
      label: 'Trivia freshness unavailable.'
    });
  });

  it('fetches the existing scheduler status route', async () => {
    const payload = { enabled: true, running: true, last_run: '2026-06-11T22:55:00.000Z' };
    global.fetch.mockResolvedValue(response(payload));

    await expect(getTriviaSchedulerStatus()).resolves.toEqual(payload);

    expect(global.fetch).toHaveBeenCalledWith('/api/local/dewey/trivia/scheduler/status', {
      method: 'GET',
      headers: expect.objectContaining({
        'x-panel': 'dewey',
        'x-scope': 'state'
      })
    });
  });
});
