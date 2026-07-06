import fs from 'fs';
import os from 'os';
import path from 'path';
import request from 'supertest';
import { afterAll, beforeAll, describe, expect, it } from '@jest/globals';
import { WebSocket } from 'ws';

import { createServer, extractSpaBuildId } from '../server.js';

const ORIGINAL_ENV = { ...process.env };

function makeManifest(root) {
  const aaRoot = path.join(root, '.aa');
  fs.mkdirSync(aaRoot, { recursive: true });
  fs.writeFileSync(path.join(aaRoot, 'manifest.json'), JSON.stringify({
    manifest_version: '1.0',
    drive_root: root,
    sanctioned_paths: ['.aa', '.aa/logs', '.aa/state', 'config/mappings', 'configs/console_wizard', 'logs']
  }, null, 2));
  fs.writeFileSync(path.join(aaRoot, 'device_id.txt'), 'test-device-id\n');
  fs.writeFileSync(path.join(aaRoot, 'cabinet_manifest.json'), JSON.stringify({
    device_id: 'test-device-id',
    device_name: 'Arcade Cabinet',
    device_serial: 'UNPROVISIONED'
  }, null, 2));
}

describe('Gateway SPA shell boot contract', () => {
  let server;
  let driveRoot;

  beforeAll(async () => {
    driveRoot = fs.mkdtempSync(path.join(os.tmpdir(), 'aa-gateway-'));
    makeManifest(driveRoot);

    process.env.AA_DRIVE_ROOT = driveRoot;
    process.env.AA_IDENTITY_ROOT = driveRoot;
    process.env.AA_BACKUP_ON_WRITE = 'true';
    process.env.AA_DRY_RUN_DEFAULT = 'false';
    process.env.FASTAPI_URL = 'http://127.0.0.1:65534';
    process.env.PORT = '0';
    process.env.NODE_ENV = 'production';

    server = await createServer({
      installShutdownHandlers: false,
      mountDeweyResolver: false
    });
    if (!server.listening) {
      await new Promise((resolve, reject) => {
        server.once('listening', resolve);
        server.once('error', reject);
      });
    }
  });

  afterAll(async () => {
    if (server?.aaWebSocketServer) {
      for (const client of server.aaWebSocketServer.clients) {
        client.terminate();
      }
      await new Promise((resolve) => {
        const timer = setTimeout(resolve, 1000);
        server.aaWebSocketServer.close(() => {
          clearTimeout(timer);
          resolve();
        });
      });
    }
    if (server) {
      server.closeIdleConnections?.();
      server.closeAllConnections?.();
      await new Promise((resolve) => {
        const timer = setTimeout(resolve, 1000);
        server.close(() => {
          clearTimeout(timer);
          resolve();
        });
      });
    }
    for (const key of Object.keys(process.env)) {
      if (!(key in ORIGINAL_ENV)) delete process.env[key];
    }
    Object.assign(process.env, ORIGINAL_ENV);
  });

  it('serves index.html with no-store headers, build hash, and injected device identity', async () => {
    const indexHtml = fs.readFileSync(path.join(process.cwd(), 'frontend', 'dist', 'index.html'), 'utf8');
    const buildId = extractSpaBuildId(indexHtml);

    const res = await request(server).get('/index.html');

    expect(res.status).toBe(200);
    expect(res.headers['cache-control']).toContain('no-store');
    expect(res.headers['x-aa-spa-build']).toBe(buildId);
    expect(res.text).toContain('window.AA_DEVICE_ID="test-device-id"');
    expect(res.text).toContain('window.__DEVICE_ID__=window.AA_DEVICE_ID');
    expect(res.text).toContain(`window.__AA_SPA_BUILD__="${buildId}"`);
  });

  it('does not serve the SPA shell for missing hashed asset chunks', async () => {
    const res = await request(server).get('/assets/DeweyPanel-deadbeef.js');

    expect(res.status).toBe(404);
    expect(res.headers['content-type']).toContain('text/plain');
    expect(res.headers['cache-control']).toContain('no-store');
    expect(res.text).toContain('Frontend asset not found');
    expect(res.text).not.toContain('<!DOCTYPE html>');
  });

  it('lets the audio WebSocket use gateway cabinet identity when the browser omits device', async () => {
    const { port } = server.address();
    const ws = new WebSocket(`ws://127.0.0.1:${port}/ws/audio?panel=console-wizard&corr_id=audio-test`);

    const payload = await new Promise((resolve, reject) => {
      const timer = setTimeout(() => reject(new Error('Timed out waiting for audio WebSocket bootstrap')), 3000);
      ws.on('message', (data) => {
        clearTimeout(timer);
        resolve(JSON.parse(String(data)));
      });
      ws.on('close', (code, reason) => {
        clearTimeout(timer);
        reject(new Error(`Audio WebSocket closed early: ${code} ${String(reason)}`));
      });
      ws.on('error', (err) => {
        clearTimeout(timer);
        reject(err);
      });
    });

    expect(payload.type).toBe('connected');
    expect(payload.device).toBe('test-device-id');
    expect(payload.panel).toBe('console-wizard');
    await new Promise((resolve) => {
      const cleanupTimer = setTimeout(() => {
        if (ws.readyState !== WebSocket.CLOSED) ws.terminate();
        resolve();
      }, 500);
      ws.once('close', () => {
        clearTimeout(cleanupTimer);
        resolve();
      });
      ws.close();
    });
  });
});

