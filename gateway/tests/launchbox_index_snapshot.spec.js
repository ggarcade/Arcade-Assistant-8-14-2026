import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import { afterEach, beforeEach, describe, expect, it, jest } from '@jest/globals';

let tempRoot;
let originalDriveRoot;
let originalDeweyImageIndexPath;
let originalFetch;

function writeFile(relativePath, content = '') {
  const fullPath = path.isAbsolute(relativePath)
    ? relativePath
    : path.join(tempRoot, relativePath);
  fs.mkdirSync(path.dirname(fullPath), { recursive: true });
  fs.writeFileSync(fullPath, content, 'utf-8');
}

function snapshotResponse(payload) {
  return new Response(JSON.stringify(payload), {
    status: 200,
    headers: { 'content-type': 'application/json' },
  });
}

beforeEach(() => {
  originalDriveRoot = process.env.AA_DRIVE_ROOT;
  originalDeweyImageIndexPath = process.env.DEWEY_IMAGE_INDEX_PATH;
  originalFetch = global.fetch;
  tempRoot = fs.mkdtempSync(path.join(os.tmpdir(), 'aa-index-snapshot-'));
  process.env.AA_DRIVE_ROOT = tempRoot;
  process.env.DEWEY_IMAGE_INDEX_PATH = path.join(tempRoot, 'backend', 'data', 'dewey_image_index.json');
  fs.mkdirSync(path.join(tempRoot, 'LaunchBox', 'Images'), { recursive: true });
  fs.mkdirSync(path.join(tempRoot, 'LaunchBox', 'Videos'), { recursive: true });
  writeFile(process.env.DEWEY_IMAGE_INDEX_PATH, '{"entries":[]}');
});

afterEach(() => {
  global.fetch = originalFetch;
  if (originalDriveRoot === undefined) delete process.env.AA_DRIVE_ROOT;
  else process.env.AA_DRIVE_ROOT = originalDriveRoot;
  if (originalDeweyImageIndexPath === undefined) delete process.env.DEWEY_IMAGE_INDEX_PATH;
  else process.env.DEWEY_IMAGE_INDEX_PATH = originalDeweyImageIndexPath;
  if (tempRoot) fs.rmSync(tempRoot, { recursive: true, force: true });
  jest.restoreAllMocks();
});

describe('LaunchBox index backend snapshot source order', () => {
  it('builds the index from FastAPI library snapshot when available', async () => {
    global.fetch = jest.fn(async () => snapshotResponse({
      source: 'plugin_bridge',
      total: 1,
      platformCount: 1,
      timestamp: '2026-06-14T12:00:00Z',
      games: [{
        id: 'mk',
        title: 'Mortal Kombat',
        platform: 'Arcade MAME',
        developer: 'Midway',
        publisher: 'Midway',
        genre: 'Fighting',
        year: 1992,
        notes: 'Digitized actors and a famous arcade control panel.',
        application_path: 'Roms/Arcade/mk.zip',
        emulator_id: 'mame',
        video_snap_path: 'Videos/Arcade/Mortal Kombat.mp4',
      }],
    }));

    const launchboxIndex = await import(`../services/launchboxIndex.js?snapshot=${Date.now()}`);
    await launchboxIndex.initIndex({ fastapiUrl: 'http://fastapi.test' });

    expect(global.fetch).toHaveBeenCalledWith(
      'http://fastapi.test/api/launchbox/library-snapshot',
      expect.objectContaining({ signal: expect.any(AbortSignal) }),
    );
    expect(launchboxIndex.getIndexStats()).toMatchObject({
      ready: true,
      source: 'backend_snapshot',
      backendSnapshot: {
        source: 'plugin_bridge',
        total: 1,
        platformCount: 1,
        timestamp: '2026-06-14T12:00:00Z',
      },
    });
    expect(launchboxIndex.lookupGame('Mortal Kombat')).toMatchObject({
      title: 'Mortal Kombat',
      platform: 'Arcade MAME',
      notes: 'Digitized actors and a famous arcade control panel.',
      applicationPath: 'Roms/Arcade/mk.zip',
    });
  });

  it('falls back to XML when the backend snapshot is unavailable', async () => {
    global.fetch = jest.fn(async () => {
      throw new Error('backend offline');
    });
    writeFile(path.join('LaunchBox', 'Data', 'Platforms', 'Arcade MAME.xml'), `<?xml version="1.0" encoding="utf-8"?>
<LaunchBox>
  <Game>
    <ApplicationPath>..\\Roms\\MAME\\robotron.zip</ApplicationPath>
    <Developer>Williams</Developer>
    <Notes>Original Robotron arcade entry.</Notes>
    <Platform>Arcade MAME</Platform>
    <Publisher>Williams</Publisher>
    <ReleaseDate>1982-01-01</ReleaseDate>
    <Title>Robotron 2084</Title>
    <Genre>Shooter</Genre>
  </Game>
</LaunchBox>`);

    const launchboxIndex = await import(`../services/launchboxIndex.js?fallback=${Date.now()}`);
    await launchboxIndex.initIndex({ fastapiUrl: 'http://fastapi.test' });

    expect(launchboxIndex.getIndexStats()).toMatchObject({
      ready: true,
      source: 'xml_parse',
      error: 'backend offline',
    });
    expect(launchboxIndex.lookupGame('Robotron 2084')).toMatchObject({
      title: 'Robotron 2084',
      platform: 'Arcade MAME',
      notes: 'Original Robotron arcade entry.',
    });
  });
});
