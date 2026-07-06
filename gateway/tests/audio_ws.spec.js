import http from 'node:http';
import { afterEach, describe, expect, it } from '@jest/globals';
import { WebSocket, WebSocketServer } from 'ws';

const ORIGINAL_ENV = { ...process.env };

const waitForServer = (server) => new Promise((resolve, reject) => {
  server.once('listening', resolve);
  server.once('error', reject);
});

const waitForMessage = (ws, predicate, label) => new Promise((resolve, reject) => {
  const timer = setTimeout(() => {
    ws.off('message', handleMessage);
    reject(new Error(`Timed out waiting for ${label}`));
  }, 3000);

  const handleMessage = (raw) => {
    const payload = JSON.parse(String(raw));
    if (!predicate(payload)) return;
    clearTimeout(timer);
    ws.off('message', handleMessage);
    resolve(payload);
  };

  ws.on('message', handleMessage);
});

describe('Audio WebSocket session lifecycle', () => {
  afterEach(() => {
    for (const key of Object.keys(process.env)) {
      if (!(key in ORIGINAL_ENV)) delete process.env[key];
    }
    Object.assign(process.env, ORIGINAL_ENV);
  });

  it('ignores late chunks after AUDIO_TOO_LONG instead of recreating a session', async () => {
    process.env.STT_MAX_AUDIO_BYTES = '4';
    process.env.STT_MAX_MS = '30000';
    const { setupAudioWebSocket } = await import(`../ws/audio.js?late-chunk=${Date.now()}-${Math.random()}`);

    const server = http.createServer();
    const wss = new WebSocketServer({ server });
    setupAudioWebSocket(wss, { resolveDeviceId: () => 'test-device-id' });
    server.listen(0, '127.0.0.1');
    await waitForServer(server);

    const { port } = server.address();
    const ws = new WebSocket(`ws://127.0.0.1:${port}/ws/audio?panel=dewey&corr_id=late-chunk-test`);

    try {
      await waitForMessage(ws, payload => payload.type === 'connected', 'connected');
      ws.send(JSON.stringify({ type: 'start_recording' }));
      await waitForMessage(ws, payload => payload.type === 'recording_started', 'recording_started');

      ws.send(JSON.stringify({
        type: 'audio_chunk',
        sequence: 1,
        chunk: Buffer.alloc(8).toString('base64'),
      }));
      const rejection = await waitForMessage(ws, payload => payload.code === 'AUDIO_TOO_LONG', 'AUDIO_TOO_LONG');
      expect(rejection).toMatchObject({
        type: 'transcription',
        status: 413,
        code: 'AUDIO_TOO_LONG',
      });

      ws.send(JSON.stringify({
        type: 'audio_chunk',
        sequence: 2,
        chunk: Buffer.alloc(8).toString('base64'),
      }));
      await expect(waitForMessage(ws, payload => payload.type === 'chunk_ignored', 'chunk_ignored'))
        .resolves.toMatchObject({
          type: 'chunk_ignored',
          code: 'AUDIO_TOO_LONG',
        });

      ws.send(JSON.stringify({ type: 'stop_recording', lastSequence: 2 }));
      await expect(waitForMessage(ws, payload => payload.type === 'recording_stopped', 'recording_stopped'))
        .resolves.toMatchObject({
          type: 'recording_stopped',
          code: 'AUDIO_TOO_LONG',
        });
    } finally {
      if (ws.readyState !== WebSocket.CLOSED) ws.terminate();
      for (const client of wss.clients) client.terminate();
      await new Promise(resolve => wss.close(resolve));
      await new Promise(resolve => server.close(resolve));
    }
  });
});
