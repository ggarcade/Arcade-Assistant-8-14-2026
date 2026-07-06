import { describe, expect, it } from '@jest/globals';
import express from 'express';
import request from 'supertest';

import { installUnknownApiRouteGuard } from '../server.js';

function createApp() {
  const app = express();
  app.get('/api/real-route', (_req, res) => {
    res.json({ ok: true });
  });
  installUnknownApiRouteGuard(app);
  app.get('*', (_req, res) => {
    res.type('html').send('<!DOCTYPE html><html><body>SPA shell</body></html>');
  });
  return app;
}

describe('unknown API route guard', () => {
  it('leaves mounted API routes alone', async () => {
    const response = await request(createApp()).get('/api/real-route');

    expect(response.status).toBe(200);
    expect(response.body).toEqual({ ok: true });
  });

  it('returns JSON 404 for unknown API paths instead of the SPA shell', async () => {
    const response = await request(createApp()).get('/api/not-a-real-route');

    expect(response.status).toBe(404);
    expect(response.headers['content-type']).toContain('application/json');
    expect(response.body).toEqual({
      error: 'unknown API route',
      path: '/api/not-a-real-route'
    });
    expect(response.text).not.toContain('<!DOCTYPE html>');
  });

  it('still lets non-API paths reach the SPA shell', async () => {
    const response = await request(createApp()).get('/assistants');

    expect(response.status).toBe(200);
    expect(response.headers['content-type']).toContain('text/html');
    expect(response.text).toContain('<!DOCTYPE html>');
  });
});
