import { afterEach, describe, expect, it, jest } from '@jest/globals';
import express from 'express';
import request from 'supertest';

import localProxyRoutes from '../routes/localProxy.js';
import profileRoutes from '../routes/profile.js';
import ttsRoutes from '../routes/tts.js';
import gunnerRoutes from '../routes/gunner.js';
import launchboxProxyRoutes from '../routes/launchboxProxy.js';
import ledRoutes from '../routes/led.js';
import blinkyRoutes from '../routes/blinky.js';

function jsonResponse(body = {}) {
  return new Response(JSON.stringify(body), {
    status: 200,
    headers: { 'content-type': 'application/json' }
  });
}

afterEach(() => {
  jest.restoreAllMocks();
});

describe('x-turn-mode gateway forwarding', () => {
  it('forwards x-turn-mode through the generic local proxy', async () => {
    const fetchSpy = jest.spyOn(global, 'fetch').mockResolvedValue(jsonResponse({ ok: true }));
    const app = express();
    app.locals.fastapiUrl = 'http://fastapi.test';
    app.use(express.json());
    app.use('/api/local', localProxyRoutes);

    const response = await request(app)
      .post('/api/local/profile/save-and-broadcast')
      .set('x-scope', 'state')
      .set('x-turn-mode', 'voice')
      .set('x-aa-preview-required', 'true')
      .set('x-user-profile', 'dad')
      .set('x-user-name', 'Dad')
      .send({ display_name: 'Dad' });

    expect(response.status).toBe(200);
    expect(fetchSpy).toHaveBeenCalledTimes(1);
    const [, options] = fetchSpy.mock.calls[0];
    expect(options.headers['x-turn-mode']).toBe('voice');
    expect(options.headers['x-aa-preview-required']).toBe('true');
    expect(options.headers['x-user-profile']).toBe('dad');
    expect(options.headers['x-user-name']).toBe('Dad');
  });

  it('forwards voice origin to Chuck configure-all writes', async () => {
    const fetchSpy = jest.spyOn(global, 'fetch').mockResolvedValue(jsonResponse({ ok: true }));
    const app = express();
    app.locals.fastapiUrl = 'http://fastapi.test';
    app.use(express.json());
    app.use('/api/local', localProxyRoutes);

    const response = await request(app)
      .post('/api/local/chuck/configure-all/apply')
      .set('x-scope', 'config')
      .set('x-turn-mode', 'voice')
      .set('x-device-id', 'cabinet-1')
      .set('x-panel', 'controller-chuck')
      .send({ preview_id: 'preview-1' });

    expect(response.status).toBe(200);
    const [url, options] = fetchSpy.mock.calls[0];
    expect(url).toBe('http://fastapi.test/api/local/chuck/configure-all/apply');
    expect(options.headers['x-turn-mode']).toBe('voice');
    expect(options.headers['x-device-id']).toBe('cabinet-1');
    expect(options.headers['x-panel']).toBe('controller-chuck');
  });

  it('streams text/event-stream through the generic local proxy without buffering', async () => {
    const stream = new ReadableStream({
      start(controller) {
        controller.enqueue(new TextEncoder().encode('data: {"delta":"Hello"}\n\n'));
        controller.close();
      }
    });
    const backendResponse = new Response(stream, {
      status: 200,
      headers: { 'content-type': 'text/event-stream' }
    });
    const textSpy = jest.fn(() => Promise.reject(new Error('SSE responses must not be buffered')));
    backendResponse.text = textSpy;
    const fetchSpy = jest.spyOn(global, 'fetch').mockResolvedValue(backendResponse);
    const app = express();
    app.locals.fastapiUrl = 'http://fastapi.test';
    app.use(express.json());
    app.use('/api/local', localProxyRoutes);

    const response = await request(app)
      .post('/api/local/dewey/chat')
      .set('x-scope', 'state')
      .set('x-turn-mode', 'chat')
      .send({ message: 'hello' });

    expect(response.status).toBe(200);
    expect(response.headers['content-type']).toContain('text/event-stream');
    expect(response.text).toBe('data: {"delta":"Hello"}\n\n');
    expect(textSpy).not.toHaveBeenCalled();
    expect(fetchSpy).toHaveBeenCalledTimes(1);
  });

  it('forwards x-turn-mode through the legacy profile proxy', async () => {
    const fetchSpy = jest.spyOn(global, 'fetch').mockResolvedValue(jsonResponse({ ok: true }));
    const app = express();
    app.locals.fastapiUrl = 'http://fastapi.test';
    app.use(express.json());
    app.use('/api', profileRoutes);

    const response = await request(app)
      .post('/api/profile/save-and-broadcast')
      .set('x-scope', 'state')
      .set('x-turn-mode', 'voice')
      .send({ display_name: 'Dad' });

    expect(response.status).toBe(200);
    const [url, options] = fetchSpy.mock.calls[0];
    expect(url).toBe('http://fastapi.test/api/local/profile/save-and-broadcast');
    expect(options.headers['x-turn-mode']).toBe('voice');
  });

  it.each([
    ['/api/profile', '/api/local/profile'],
    ['/api/profile/active-actor', '/api/local/profile/active-actor']
  ])('routes legacy profile truth %s to the mounted FastAPI path', async (requestPath, backendPath) => {
    const fetchSpy = jest.spyOn(global, 'fetch').mockResolvedValue(jsonResponse({ ok: true }));
    const app = express();
    app.locals.fastapiUrl = 'http://fastapi.test';
    app.use('/api', profileRoutes);

    const response = await request(app).get(requestPath);

    expect(response.status).toBe(200);
    expect(fetchSpy).toHaveBeenCalledWith(
      `http://fastapi.test${backendPath}`,
      expect.objectContaining({ method: 'GET' })
    );
  });

  it('forwards x-turn-mode through the voice lighting proxy', async () => {
    const stream = new ReadableStream({
      start(controller) {
        controller.enqueue(new TextEncoder().encode('data: {"status":"complete"}\n\n'));
        controller.close();
      }
    });
    const fetchSpy = jest.spyOn(global, 'fetch').mockResolvedValue(new Response(stream, {
      status: 200,
      headers: { 'content-type': 'text/event-stream' }
    }));
    const app = express();
    app.locals.fastapiUrl = 'http://fastapi.test';
    app.use(express.json());
    app.use('/api/voice', ttsRoutes);

    const response = await request(app)
      .post('/api/voice/lighting-command')
      .set('x-scope', 'state')
      .set('x-turn-mode', 'voice')
      .send({ transcript: 'make player one red' });

    expect(response.status).toBe(200);
    const [, options] = fetchSpy.mock.calls[0];
    expect(options.headers['x-turn-mode']).toBe('voice');
  });

  it('rejects voice lighting before backend work when state scope is missing', async () => {
    const fetchSpy = jest.spyOn(global, 'fetch').mockResolvedValue(jsonResponse({ ok: true }));
    const app = express();
    app.locals.fastapiUrl = 'http://fastapi.test';
    app.use(express.json());
    app.use('/api/voice', ttsRoutes);

    const response = await request(app)
      .post('/api/voice/lighting-command')
      .set('x-turn-mode', 'voice')
      .send({ transcript: 'make player one red' });

    expect(response.status).toBe(400);
    expect(fetchSpy).not.toHaveBeenCalled();
  });

  it('forwards x-turn-mode through the Gunner proxy', async () => {
    const fetchSpy = jest.spyOn(global, 'fetch').mockResolvedValue(jsonResponse({ ok: true }));
    const app = express();
    app.locals.fastapiUrl = 'http://fastapi.test';
    app.use(express.json());
    app.use('/api/local/gunner', gunnerRoutes);

    const response = await request(app)
      .post('/api/local/gunner/profile/save')
      .set('x-scope', 'state')
      .set('x-turn-mode', 'voice')
      .set('x-device-id', 'cabinet-1')
      .send({ user_id: 'dad', game: 'default', points: [] });

    expect(response.status).toBe(200);
    const [, options] = fetchSpy.mock.calls[0];
    expect(options.headers['x-turn-mode']).toBe('voice');
    expect(options.headers['x-device-id']).toBe('cabinet-1');
    expect(options.headers['x-panel']).toBe('gunner');
  });

  it('forwards voice origin and confirmation through the LED proxy', async () => {
    const fetchSpy = jest.spyOn(global, 'fetch').mockResolvedValue(jsonResponse({ ok: true }));
    const app = express();
    app.locals.fastapiUrl = 'http://fastapi.test';
    app.use(express.json());
    app.use('/api/local/led', ledRoutes);

    const response = await request(app)
      .post('/api/local/led/profile/apply')
      .set('x-scope', 'config')
      .set('x-device-id', 'cabinet-1')
      .set('x-turn-mode', 'voice')
      .set('x-aa-voice-confirmed', 'true')
      .set('x-aa-preview-required', 'true')
      .send({ profile_name: 'test', buttons: { p1_b1: { color: '#00E5FF' } } });

    expect(response.status).toBe(200);
    const [, options] = fetchSpy.mock.calls[0];
    expect(options.headers['x-turn-mode']).toBe('voice');
    expect(options.headers['x-aa-voice-confirmed']).toBe('true');
    expect(options.headers['x-aa-preview-required']).toBe('true');
  });

  it('forwards voice origin and confirmation through the commercial Blinky proxy', async () => {
    const fetchSpy = jest.spyOn(global, 'fetch').mockResolvedValue(jsonResponse({ ok: true }));
    const app = express();
    app.locals.fastapiUrl = 'http://fastapi.test';
    app.use(express.json());
    app.use('/api/local/blinky', blinkyRoutes);

    const response = await request(app)
      .post('/api/local/blinky/translate')
      .set('x-scope', 'config')
      .set('x-device-id', 'cabinet-1')
      .set('x-turn-mode', 'voice')
      .set('x-aa-voice-confirmed', 'true')
      .send({});

    expect(response.status).toBe(200);
    const [url, options] = fetchSpy.mock.calls[0];
    expect(url).toBe('http://fastapi.test/api/local/led/blinky/translate');
    expect(options.headers['x-turn-mode']).toBe('voice');
    expect(options.headers['x-aa-voice-confirmed']).toBe('true');
  });

  it('forwards x-turn-mode and player identity through the LaunchBox proxy', async () => {
    const fetchSpy = jest.spyOn(global, 'fetch').mockResolvedValue(jsonResponse({ success: true }));
    const app = express();
    app.locals.fastapiUrl = 'http://fastapi.test';
    app.use(express.json());
    app.use('/api/launchbox', launchboxProxyRoutes);

    const response = await request(app)
      .post('/api/launchbox/launch/game-1')
      .set('x-scope', 'state')
      .set('x-turn-mode', 'chat')
      .set('x-device-id', 'cabinet-1')
      .set('x-panel', 'launchbox')
      .set('x-user-profile', 'dad-profile')
      .set('x-user-name', 'Dad')
      .send({});

    expect(response.status).toBe(200);
    const [, options] = fetchSpy.mock.calls[0];
    expect(options.headers['x-turn-mode']).toBe('chat');
    expect(options.headers['x-user-profile']).toBe('dad-profile');
    expect(options.headers['x-user-name']).toBe('Dad');
    expect(options.headers['x-device-id']).toBe('cabinet-1');
  });

  it('preserves safe LaunchBox shader defaults when callers omit headers', async () => {
    const fetchSpy = jest.spyOn(global, 'fetch').mockResolvedValue(jsonResponse({ shaders: [] }));
    const app = express();
    app.locals.fastapiUrl = 'http://fastapi.test';
    app.use(express.json());
    app.use('/api/launchbox', launchboxProxyRoutes);

    const response = await request(app).get('/api/launchbox/shaders/catalog');

    expect(response.status).toBe(200);
    const [, options] = fetchSpy.mock.calls[0];
    expect(options.headers['x-scope']).toBe('state');
    expect(options.headers['x-device-id']).toBe('unknown');
    expect(options.headers['x-panel']).toBe('launchbox');
  });
});
