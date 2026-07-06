import { afterAll, beforeAll, describe, expect, it, jest } from '@jest/globals';
import express from 'express';
import request from 'supertest';

let originalFetch;
let originalEnv = {};

const voiceEnv = {
  DEWEY_VOICE_ID: 'dewey-health-voice',
  LORA_VOICE_ID: 'lora-health-voice',
  SAM_VOICE_ID: 'sam-health-voice',
  DOC_VOICE_ID: 'doc-health-voice',
  WIZ_VOICE_ID: 'wiz-health-voice',
  CHUCK_VOICE_ID: 'chuck-health-voice',
  BLINKY_VOICE_ID: 'blinky-health-voice',
  GUNNER_VOICE_ID: 'gunner-health-voice',
  VICKY_VOICE_ID: 'vicky-health-voice'
};

describe('Gateway TTS health voice map', () => {
  let app;

  beforeAll(async () => {
    originalFetch = global.fetch;
    originalEnv = Object.fromEntries(
      Object.keys(voiceEnv).map((key) => [key, process.env[key]])
    );
    Object.assign(process.env, voiceEnv);

    global.fetch = jest.fn(async () => new Response(JSON.stringify({
      status: 'ok',
      library: {
        loaded: true,
        source: 'plugin_bridge',
        game_count: 1,
        platform_count: 1
      },
      services: {
        launchbox_plugin: 'ready'
      }
    }), {
      status: 200,
      headers: { 'content-type': 'application/json' }
    }));

    const { default: healthRoutes } = await import(`../routes/health.js?ttsHealth=${Date.now()}`);
    app = express();
    app.locals.fastapiUrl = 'http://fastapi.test';
    app.use('/api/health', healthRoutes);
  });

  afterAll(() => {
    global.fetch = originalFetch;
    for (const key of Object.keys(voiceEnv)) {
      if (originalEnv[key] === undefined) delete process.env[key];
      else process.env[key] = originalEnv[key];
    }
    jest.restoreAllMocks();
  });

  it('reports every demo persona voice profile', async () => {
    const response = await request(app).get('/api/health');

    expect(response.status).toBe(200);
    expect(response.body.services.tts.voices).toMatchObject({
      dewey: 'dewey-health-voice',
      lora: 'lora-health-voice',
      sam: 'sam-health-voice',
      doc: 'doc-health-voice',
      wiz: 'wiz-health-voice',
      chuck: 'chuck-health-voice',
      blinky: 'blinky-health-voice',
      gunner: 'gunner-health-voice',
      vicky: 'vicky-health-voice'
    });
  });

  it('reports the LaunchBox index readiness snapshot', async () => {
    const response = await request(app).get('/api/health');

    expect(response.status).toBe(200);
    expect(response.body.services.launchbox_index).toEqual(expect.objectContaining({
      ready: expect.any(Boolean),
      source: expect.any(String),
      total_entries: expect.any(Number),
      platform_count: expect.any(Number),
      video_files: expect.any(Number),
      backend_library: expect.objectContaining({
        loaded: true,
        source: 'plugin_bridge',
        game_count: 1,
        platform_count: 1
      })
    }));
    expect(response.body.services.plugin_bridge).toEqual(expect.objectContaining({
      active: true,
      source: 'plugin_bridge',
      startup_service: 'ready'
    }));
  });
});
