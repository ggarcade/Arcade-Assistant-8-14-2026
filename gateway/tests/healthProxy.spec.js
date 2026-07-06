import { afterEach, beforeEach, describe, expect, it, jest } from '@jest/globals';
import express from 'express';
import request from 'supertest';

import healthProxyRoutes from '../routes/healthProxy.js';

let originalFetch;

function jsonResponse(body, status = 200) {
  return new Response(JSON.stringify(body), {
    status,
    headers: { 'content-type': 'application/json' }
  });
}

function createApp() {
  const app = express();
  app.locals.fastapiUrl = 'http://fastapi.test';
  app.use(express.json());
  app.use('/api/local/health', healthProxyRoutes);
  return app;
}

describe('healthProxy Doc appliance routes', () => {
  beforeEach(() => {
    originalFetch = global.fetch;
  });

  afterEach(() => {
    global.fetch = originalFetch;
    jest.restoreAllMocks();
  });

  it('proxies appliance readiness through /api/local/health', async () => {
    global.fetch = jest.fn(async (url, init = {}) => {
      expect(String(url)).toBe('http://fastapi.test/health/appliance-readiness');
      expect(init.headers['x-panel']).toBe('doc');
      expect(init.headers['x-scope']).toBe('state');
      return jsonResponse({ status: 'ready', owner_panel: 'Doc' });
    });

    const response = await request(createApp()).get('/api/local/health/appliance-readiness');

    expect(response.status).toBe(200);
    expect(response.body.status).toBe('ready');
  });

  it('proxies cabinet overview through /api/local/health with turn-mode headers', async () => {
    global.fetch = jest.fn(async (url, init = {}) => {
      expect(String(url)).toBe('http://fastapi.test/health/cabinet-overview');
      expect(init.headers['x-panel']).toBe('doc');
      expect(init.headers['x-scope']).toBe('state');
      expect(init.headers['x-turn-mode']).toBe('voice');
      expect(init.headers['x-user-profile']).toBe('dad');
      expect(init.headers['x-user-name']).toBe('Dad');
      return jsonResponse({ status: 'needs_setup', panels: [] });
    });

    const response = await request(createApp())
      .get('/api/local/health/cabinet-overview')
      .set('x-turn-mode', 'voice')
      .set('x-corr-id', 'corr-1')
      .set('x-user-profile', 'dad')
      .set('x-user-name', 'Dad');

    expect(response.status).toBe(200);
    expect(response.body.status).toBe('needs_setup');
  });

  it('proxies diagnose through /api/local/health', async () => {
    global.fetch = jest.fn(async (url) => {
      expect(String(url)).toBe('http://fastapi.test/health/diagnose');
      return jsonResponse({ status: 'degraded', issue_count: 1 });
    });

    const response = await request(createApp()).get('/api/local/health/diagnose');

    expect(response.status).toBe(200);
    expect(response.body.issue_count).toBe(1);
  });
});
