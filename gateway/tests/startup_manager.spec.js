import { afterEach, beforeEach, describe, expect, it, jest } from '@jest/globals';

import {
  getBackendStartupStatus,
  initializeApp,
  isBackendFullyReady,
  isBackendReachable,
  startupState,
  validateEnvironment
} from '../startup_manager.js';

let originalFetch;
let originalFastapiUrl;
let originalPort;
let originalDriveRoot;
let originalAllowDemoMode;

function jsonResponse(body, status = 200) {
  return new Response(JSON.stringify(body), {
    status,
    headers: { 'content-type': 'application/json' }
  });
}

function resetStartupState() {
  Object.assign(startupState, {
    backendReady: false,
    backendReachable: false,
    backendStatus: 'starting',
    backendStartupError: null,
    startedAt: Date.now(),
    gracePeriodMs: 90000,
    lastBackendError: null,
    backendErrorCount: 0
  });
}

beforeEach(() => {
  jest.useFakeTimers();
  originalFetch = global.fetch;
  originalFastapiUrl = process.env.FASTAPI_URL;
  originalPort = process.env.PORT;
  originalDriveRoot = process.env.AA_DRIVE_ROOT;
  originalAllowDemoMode = process.env.AA_ALLOW_DEMO_MODE;
  process.env.FASTAPI_URL = 'http://backend.test';
  process.env.PORT = '8787';
  resetStartupState();
});

afterEach(() => {
  jest.clearAllTimers();
  jest.useRealTimers();
  global.fetch = originalFetch;
  if (originalFastapiUrl === undefined) delete process.env.FASTAPI_URL;
  else process.env.FASTAPI_URL = originalFastapiUrl;
  if (originalPort === undefined) delete process.env.PORT;
  else process.env.PORT = originalPort;
  if (originalDriveRoot === undefined) delete process.env.AA_DRIVE_ROOT;
  else process.env.AA_DRIVE_ROOT = originalDriveRoot;
  if (originalAllowDemoMode === undefined) delete process.env.AA_ALLOW_DEMO_MODE;
  else process.env.AA_ALLOW_DEMO_MODE = originalAllowDemoMode;
  resetStartupState();
  jest.restoreAllMocks();
});

describe('gateway startup manager backend readiness', () => {
  it('treats health 200 with ready false as reachable but not ready', async () => {
    global.fetch = jest.fn(async () => jsonResponse({ status: 'warming_up', ready: false }));

    const app = { locals: {} };
    await initializeApp(app);

    expect(global.fetch).toHaveBeenCalledWith('http://backend.test/health');
    expect(isBackendReachable()).toBe(true);
    expect(isBackendFullyReady()).toBe(false);
    expect(getBackendStartupStatus()).toMatchObject({
      ready: false,
      reachable: true,
      status: 'warming_up'
    });
  });

  it('treats health 200 with ready true as fully ready', async () => {
    global.fetch = jest.fn(async () => jsonResponse({ status: 'ok', ready: true }));

    const app = { locals: {} };
    await initializeApp(app);

    expect(isBackendReachable()).toBe(true);
    expect(isBackendFullyReady()).toBe(true);
    expect(getBackendStartupStatus()).toMatchObject({
      ready: true,
      reachable: true,
      status: 'ready'
    });
  });

  it('blocks missing AA_DRIVE_ROOT unless demo mode is explicit', async () => {
    delete process.env.AA_DRIVE_ROOT;
    delete process.env.AA_ALLOW_DEMO_MODE;

    await expect(validateEnvironment()).rejects.toThrow('AA_DRIVE_ROOT is not set');
  });

  it('allows missing AA_DRIVE_ROOT when AA_ALLOW_DEMO_MODE is explicit', async () => {
    delete process.env.AA_DRIVE_ROOT;
    process.env.AA_ALLOW_DEMO_MODE = '1';

    await expect(validateEnvironment()).resolves.toBeUndefined();
  });
});
