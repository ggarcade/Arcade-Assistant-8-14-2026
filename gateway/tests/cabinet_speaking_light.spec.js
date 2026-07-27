import { afterAll, afterEach, beforeAll, describe, expect, it, jest } from '@jest/globals';
import express from 'express';
import request from 'supertest';

let app;
let originalFetch;
let originalSpeakingLightFlag;

const jsonResponse = (body, status = 200) => new Response(JSON.stringify(body), {
  status,
  headers: { 'content-type': 'application/json' }
});

describe('Cabinet speaking light hardware boundary', () => {
  beforeAll(async () => {
    originalFetch = global.fetch;
    originalSpeakingLightFlag = process.env.AA_TTS_SPEAKING_LIGHT_ENABLED;
    const { default: cabinetRoutes } = await import(`../routes/cabinet.js?speaking=${Date.now()}`);
    app = express();
    app.use(express.json());
    app.locals.fastapiUrl = 'http://fastapi.test';
    app.use('/api/cabinet', cabinetRoutes);
  });

  afterAll(() => {
    global.fetch = originalFetch;
    if (originalSpeakingLightFlag === undefined) {
      delete process.env.AA_TTS_SPEAKING_LIGHT_ENABLED;
    } else {
      process.env.AA_TTS_SPEAKING_LIGHT_ENABLED = originalSpeakingLightFlag;
    }
    jest.restoreAllMocks();
  });

  afterEach(() => {
    delete process.env.AA_TTS_SPEAKING_LIGHT_ENABLED;
    jest.restoreAllMocks();
  });

  it('defaults to a successful hardware-free no-op', async () => {
    global.fetch = jest.fn();

    const started = await request(app)
      .post('/api/cabinet/lighting/speaking')
      .set('x-device-id', 'cabinet-test')
      .send({ enabled: true });
    const cleared = await request(app)
      .post('/api/cabinet/lighting/speaking')
      .set('x-device-id', 'cabinet-test')
      .send({ enabled: false });

    expect(started.status).toBe(200);
    expect(started.body).toMatchObject({
      success: true,
      status: 'disabled',
      speaking: false,
      effect: 'disabled',
      hardware_effects: false
    });
    expect(cleared.status).toBe(200);
    expect(global.fetch).not.toHaveBeenCalled();
  });

  it('does not clear an effect that this process never started', async () => {
    process.env.AA_TTS_SPEAKING_LIGHT_ENABLED = 'true';
    global.fetch = jest.fn();

    const response = await request(app)
      .post('/api/cabinet/lighting/speaking')
      .set('x-device-id', 'cabinet-test')
      .send({ enabled: false });

    expect(response.status).toBe(200);
    expect(response.body).toMatchObject({
      success: true,
      status: 'idle',
      speaking: false,
      effect: 'none',
      hardware_effects: false
    });
    expect(global.fetch).not.toHaveBeenCalled();
  });

  it('uses commercial LEDBlinky only after explicit opt-in', async () => {
    process.env.AA_TTS_SPEAKING_LIGHT_ENABLED = 'true';
    global.fetch = jest.fn()
      .mockResolvedValueOnce(jsonResponse({
        status: 'playing',
        pattern: 'breathe',
        authority: 'commercial_ledblinky'
      }))
      .mockResolvedValueOnce(jsonResponse({
        status: 'cleared',
        authority: 'commercial_ledblinky'
      }));

    const started = await request(app)
      .post('/api/cabinet/lighting/speaking')
      .set('x-device-id', 'cabinet-test')
      .send({ enabled: true });
    const cleared = await request(app)
      .post('/api/cabinet/lighting/speaking')
      .set('x-device-id', 'cabinet-test')
      .send({ enabled: false });

    expect(started.status).toBe(200);
    expect(started.body).toMatchObject({
      success: true,
      speaking: true,
      authority: 'commercial_ledblinky',
      effect: 'breathe'
    });
    expect(cleared.body).toMatchObject({
      success: true,
      speaking: false,
      authority: 'commercial_ledblinky',
      effect: 'clear'
    });
    expect(global.fetch).toHaveBeenCalledTimes(2);
    expect(global.fetch.mock.calls[0][0]).toBe('http://fastapi.test/api/local/led/pattern/run');
    expect(JSON.parse(global.fetch.mock.calls[0][1].body)).toEqual({
      pattern: 'breathe',
      params: { source: 'tts' }
    });
    expect(global.fetch.mock.calls[1][0]).toBe('http://fastapi.test/api/local/led/pattern/clear');
  });

  it('fails visibly after opt-in when commercial LEDBlinky rejects the effect', async () => {
    process.env.AA_TTS_SPEAKING_LIGHT_ENABLED = 'true';
    global.fetch = jest.fn(async () => jsonResponse({
      detail: 'Commercial LEDBlinky is not available'
    }, 502));

    const response = await request(app)
      .post('/api/cabinet/lighting/speaking')
      .set('x-device-id', 'cabinet-test')
      .send({ enabled: true });

    expect(response.status).toBe(502);
    expect(response.body).toEqual(expect.objectContaining({
      success: false,
      status: 'blocked',
      speaking: false,
      authority: 'commercial_ledblinky',
      error: 'Commercial LEDBlinky is not available'
    }));
  });
});
