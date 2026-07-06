import { afterEach, beforeEach, describe, expect, it, jest } from '@jest/globals';

import {
  fetchHealthApplianceReadiness,
  getCabinetOverview,
  runHealthDiagnosis,
} from '../systemHealthApi.js';

let originalFetch;

function jsonResponse(body, status = 200) {
  return new Response(JSON.stringify(body), {
    status,
    headers: { 'content-type': 'application/json' }
  });
}

describe('systemHealthApi Doc appliance reads', () => {
  beforeEach(() => {
    originalFetch = global.fetch;
  });

  afterEach(() => {
    global.fetch = originalFetch;
    jest.restoreAllMocks();
  });

  it('fetches appliance readiness with Doc headers', async () => {
    global.fetch = jest.fn(async (url, init = {}) => {
      expect(url).toBe('/api/local/health/appliance-readiness');
      expect(init.headers['x-panel']).toBe('doc');
      expect(init.headers['x-scope']).toBe('state');
      return jsonResponse({ status: 'ready' });
    });

    await expect(fetchHealthApplianceReadiness()).resolves.toEqual({ status: 'ready' });
  });

  it('fetches cabinet overview with Doc headers', async () => {
    global.fetch = jest.fn(async (url, init = {}) => {
      expect(url).toBe('/api/local/health/cabinet-overview');
      expect(init.headers['x-panel']).toBe('doc');
      expect(init.headers['x-scope']).toBe('state');
      return jsonResponse({ status: 'needs_setup', panels: [] });
    });

    await expect(getCabinetOverview()).resolves.toEqual({ status: 'needs_setup', panels: [] });
  });

  it('fetches full diagnosis with Doc headers', async () => {
    global.fetch = jest.fn(async (url, init = {}) => {
      expect(url).toBe('/api/local/health/diagnose');
      expect(init.headers['x-panel']).toBe('doc');
      return jsonResponse({ status: 'degraded', issue_count: 1 });
    });

    await expect(runHealthDiagnosis()).resolves.toEqual({ status: 'degraded', issue_count: 1 });
  });
});
