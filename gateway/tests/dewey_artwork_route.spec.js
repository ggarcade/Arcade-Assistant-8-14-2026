import express from 'express';
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import request from 'supertest';
import { afterAll, beforeAll, describe, expect, it } from '@jest/globals';

const ART_FOLDER = 'Dewey Images Artwork for Arcade Assistant General Questions';
const FIXTURE_BYTES = 'png-fixture-tron-cabinet';

let app;
let tempRoot;
let originalDriveRoot;

describe('GET /api/dewey/artwork', () => {
  beforeAll(async () => {
    tempRoot = fs.mkdtempSync(path.join(os.tmpdir(), 'aa-dewey-artwork-'));
    const cabinetDir = path.join(tempRoot, ART_FOLDER, 'Arcade', 'Arcade - Cabinet');
    fs.mkdirSync(cabinetDir, { recursive: true });
    fs.writeFileSync(path.join(cabinetDir, 'Tron-01.png'), FIXTURE_BYTES);
    fs.writeFileSync(path.join(tempRoot, 'outside-secret.txt'), 'must-never-serve');

    originalDriveRoot = process.env.AA_DRIVE_ROOT;
    process.env.AA_DRIVE_ROOT = tempRoot;

    const { default: deweyArtworkRoutes } = await import('../routes/deweyArtwork.js');
    app = express();
    app.use('/api/dewey/artwork', deweyArtworkRoutes);
  });

  afterAll(() => {
    if (originalDriveRoot === undefined) {
      delete process.env.AA_DRIVE_ROOT;
    } else {
      process.env.AA_DRIVE_ROOT = originalDriveRoot;
    }
    fs.rmSync(tempRoot, { recursive: true, force: true });
  });

  it('serves resolver shape A: leading artwork-folder segment (live payload shape)', async () => {
    const url = `/api/dewey/artwork/${encodeURIComponent(ART_FOLDER)}/Arcade/${encodeURIComponent('Arcade - Cabinet')}/Tron-01.png`;
    const res = await request(app).get(url);
    expect(res.status).toBe(200);
    expect(res.headers['content-type']).toContain('image/png');
    expect(res.body.toString()).toBe(FIXTURE_BYTES);
  });

  it('serves resolver shape B: platform-first path without the folder segment', async () => {
    const res = await request(app).get(`/api/dewey/artwork/Arcade/${encodeURIComponent('Arcade - Cabinet')}/Tron-01.png`);
    expect(res.status).toBe(200);
    expect(res.body.toString()).toBe(FIXTURE_BYTES);
  });

  it('returns JSON 404 for a missing file, never HTML fallthrough', async () => {
    const res = await request(app).get('/api/dewey/artwork/Arcade/Arcade%20-%20Cabinet/Nope-01.png');
    expect(res.status).toBe(404);
    expect(res.headers['content-type']).toContain('application/json');
  });

  it('blocks path traversal out of the artwork root', async () => {
    const res = await request(app).get('/api/dewey/artwork/Arcade/..%2F..%2Foutside-secret.txt');
    expect([400, 403, 404]).toContain(res.status);
    expect(res.text).not.toContain('must-never-serve');
  });
});
