import { afterEach, describe, expect, it, jest } from '@jest/globals';

import { extractPlatformFromText, resolvePlatform } from '../services/platformResolver.js';
import { launchboxTools, setFastapiUrl } from '../tools/launchbox.js';

const fixtureMetadata = Object.freeze({
  platforms: [
    'Sega 32X',
    'Sega Genesis',
    'Sega Dreamcast',
    'Sega Naomi',
    'Sega Saturn',
    'Sega Master System',
    'Genesis Gun Games',
    'Dreamcast Gun Games',
    'Sony Playstation',
    'NEC TurboGrafx-16',
    'Super Nintendo Entertainment System',
    'Nintendo Game Boy Advance',
    'Nintendo GameCube',
    'Nintendo Wii U',
    'Sony Playstation 2',
    'Sony Playstation 3',
    'PS3 Gun Games',
    'Sony PSP',
    'Sony PSP Minis',
    'Wii Gun Games',
    'Pinball FX2',
    'Pinball FX3',
    'Arcade MAME',
  ],
  aliases: {
    'mega drive': ['Sega Genesis'],
    psx: ['Sony Playstation'],
    ps1: ['Sony Playstation'],
    'playstation 1': ['Sony Playstation'],
    'sony playstation': ['Sony Playstation'],
    ps3: ['Sony Playstation 3'],
    'playstation 3': ['Sony Playstation 3'],
    playstation3: ['Sony Playstation 3'],
    'sony ps3': ['Sony Playstation 3'],
    'sony playstation 3': ['Sony Playstation 3'],
    'sony playstation3': ['Sony Playstation 3'],
    rpcs3: ['Sony Playstation 3'],
    gba: ['Nintendo Game Boy Advance'],
    psp: ['Sony PSP'],
    'playstation portable': ['Sony PSP'],
    'psp minis': ['Sony PSP Minis'],
    'playstation minis': ['Sony PSP Minis'],
    dreamcast: ['Sega Dreamcast'],
    'sega dreamcast': ['Sega Dreamcast'],
    dc: ['Sega Dreamcast'],
    naomi: ['Sega Naomi'],
    'sega naomi': ['Sega Naomi'],
    gamecube: ['Nintendo GameCube'],
    'wii u': ['Nintendo Wii U'],
    wiiu: ['Nintendo Wii U'],
    'nintendo wii u': ['Nintendo Wii U'],
    wii: ['Wii Gun Games'],
    'nintendo wii': ['Wii Gun Games'],
    'wii gun games': ['Wii Gun Games'],
    'wii gun': ['Wii Gun Games'],
    'wii guns': ['Wii Gun Games'],
    'wii light gun': ['Wii Gun Games'],
    'wii light guns': ['Wii Gun Games'],
    'wii shooter': ['Wii Gun Games'],
    'wii shooters': ['Wii Gun Games'],
    tg16: ['NEC TurboGrafx-16'],
    'pc engine': ['NEC TurboGrafx-16'],
    fx2: ['Pinball FX2'],
    'pinball fx2': ['Pinball FX2'],
    'pinball fx 2': ['Pinball FX2'],
    'pinball fx two': ['Pinball FX2'],
    fx3: ['Pinball FX3'],
    'pinball fx3': ['Pinball FX3'],
    'pinball fx 3': ['Pinball FX3'],
    'pinball fx three': ['Pinball FX3'],
    'pinball fx': ['Pinball FX2', 'Pinball FX3'],
  },
});

function jsonResponse(body, status = 200) {
  return new Response(JSON.stringify(body), {
    status,
    headers: { 'content-type': 'application/json' },
  });
}

afterEach(() => {
  jest.restoreAllMocks();
});

describe('shared platform resolver', () => {
  it('resolves exact canonical platform names', () => {
    expect(resolvePlatform('Sega 32X', fixtureMetadata)).toEqual({
      canonical: 'Sega 32X',
      candidates: ['Sega 32X'],
      ambiguous: false,
    });
  });

  it('derives generated-key nicknames from live canonical names', () => {
    expect(resolvePlatform('snes', fixtureMetadata)).toMatchObject({
      canonical: 'Super Nintendo Entertainment System',
      ambiguous: false,
    });
    expect(resolvePlatform('ps2', fixtureMetadata)).toMatchObject({
      canonical: 'Sony Playstation 2',
      ambiguous: false,
    });
  });

  it('resolves curated alias groups without a per-consumer map', () => {
    expect(resolvePlatform('mega drive', fixtureMetadata)).toEqual({
      canonical: 'Sega Genesis',
      candidates: ['Sega Genesis'],
      ambiguous: false,
    });
  });

  it('resolves backend nickname aliases through the alias contract', () => {
    expect(resolvePlatform('psx', fixtureMetadata)).toEqual({
      canonical: 'Sony Playstation',
      candidates: ['Sony Playstation'],
      ambiguous: false,
    });
    expect(resolvePlatform('sony playstation', fixtureMetadata)).toEqual({
      canonical: 'Sony Playstation',
      candidates: ['Sony Playstation'],
      ambiguous: false,
    });
    expect(resolvePlatform('ps3', fixtureMetadata)).toEqual({
      canonical: 'Sony Playstation 3',
      candidates: ['Sony Playstation 3'],
      ambiguous: false,
    });
    expect(resolvePlatform('playstation 3', fixtureMetadata)).toEqual({
      canonical: 'Sony Playstation 3',
      candidates: ['Sony Playstation 3'],
      ambiguous: false,
    });
    expect(resolvePlatform('tg16', fixtureMetadata)).toEqual({
      canonical: 'NEC TurboGrafx-16',
      candidates: ['NEC TurboGrafx-16'],
      ambiguous: false,
    });
    expect(resolvePlatform('playstation portable', fixtureMetadata)).toEqual({
      canonical: 'Sony PSP',
      candidates: ['Sony PSP'],
      ambiguous: false,
    });
    expect(resolvePlatform('psp minis', fixtureMetadata)).toEqual({
      canonical: 'Sony PSP Minis',
      candidates: ['Sony PSP Minis'],
      ambiguous: false,
    });
    expect(resolvePlatform('dreamcast', fixtureMetadata)).toEqual({
      canonical: 'Sega Dreamcast',
      candidates: ['Sega Dreamcast'],
      ambiguous: false,
    });
    expect(resolvePlatform('dc', fixtureMetadata)).toEqual({
      canonical: 'Sega Dreamcast',
      candidates: ['Sega Dreamcast'],
      ambiguous: false,
    });
    expect(resolvePlatform('naomi', fixtureMetadata)).toEqual({
      canonical: 'Sega Naomi',
      candidates: ['Sega Naomi'],
      ambiguous: false,
    });
    expect(resolvePlatform('sega naomi', fixtureMetadata)).toEqual({
      canonical: 'Sega Naomi',
      candidates: ['Sega Naomi'],
      ambiguous: false,
    });
    expect(resolvePlatform('wii', fixtureMetadata)).toEqual({
      canonical: 'Wii Gun Games',
      candidates: ['Wii Gun Games'],
      ambiguous: false,
    });
    expect(resolvePlatform('wii gun games', fixtureMetadata)).toEqual({
      canonical: 'Wii Gun Games',
      candidates: ['Wii Gun Games'],
      ambiguous: false,
    });
    expect(resolvePlatform('fx3', fixtureMetadata)).toEqual({
      canonical: 'Pinball FX3',
      candidates: ['Pinball FX3'],
      ambiguous: false,
    });
    expect(resolvePlatform('pinball fx two', fixtureMetadata)).toEqual({
      canonical: 'Pinball FX2',
      candidates: ['Pinball FX2'],
      ambiguous: false,
    });
    expect(resolvePlatform('pinball', fixtureMetadata)).toEqual({
      canonical: 'Pinball FX3',
      candidates: ['Pinball FX3', 'Pinball FX2'],
      ambiguous: true,
    });
  });

  it('uses prefix matching for spoken partial platform names', () => {
    expect(resolvePlatform('sega 32', fixtureMetadata)).toEqual({
      canonical: 'Sega 32X',
      candidates: ['Sega 32X'],
      ambiguous: false,
    });
  });

  it('uses suffix matching when the user gives only the distinguishing suffix', () => {
    expect(resolvePlatform('fx3', fixtureMetadata)).toEqual({
      canonical: 'Pinball FX3',
      candidates: ['Pinball FX3'],
      ambiguous: false,
    });
  });

  it('prefers the primary library platform over specialized gun-game collections for short follow-ups', () => {
    expect(resolvePlatform('Genesis', fixtureMetadata)).toEqual({
      canonical: 'Sega Genesis',
      candidates: ['Sega Genesis'],
      ambiguous: false,
    });
  });

  it('exposes ambiguous platform families instead of hiding the candidate set', () => {
    const resolved = resolvePlatform('sega', fixtureMetadata);

    expect(resolved.ambiguous).toBe(true);
    expect(resolved.canonical).toBe('Sega 32X');
    expect(resolved.candidates).toEqual([
      'Sega 32X',
      'Sega Naomi',
      'Sega Saturn',
      'Sega Genesis',
      'Sega Dreamcast',
      'Sega Master System',
    ]);
  });

  it('returns an explicit no-match contract for unknown platforms', () => {
    expect(resolvePlatform('blernsball', fixtureMetadata)).toEqual({
      canonical: null,
      candidates: [],
      ambiguous: false,
    });
  });

  it('extracts launch hints from live aliases and platform names', () => {
    expect(extractPlatformFromText('Galaga arcade 1981', fixtureMetadata)).toEqual({
      canonical: 'Arcade MAME',
      matchedText: 'arcade',
    });
    expect(extractPlatformFromText('Sonic mega drive', fixtureMetadata)).toEqual({
      canonical: 'Sega Genesis',
      matchedText: 'mega drive',
    });
    expect(extractPlatformFromText('007 on gba', fixtureMetadata)).toEqual({
      canonical: 'Nintendo Game Boy Advance',
      matchedText: 'gba',
    });
    expect(extractPlatformFromText('Tekken 6 PSP', fixtureMetadata)).toEqual({
      canonical: 'Sony PSP',
      matchedText: 'PSP',
    });
    expect(extractPlatformFromText('History Ice Road Truckers PSP Minis', fixtureMetadata)).toEqual({
      canonical: 'Sony PSP Minis',
      matchedText: 'PSP Minis',
    });
    expect(extractPlatformFromText('God of War III PS3', fixtureMetadata)).toEqual({
      canonical: 'Sony Playstation 3',
      matchedText: 'PS3',
    });
    expect(extractPlatformFromText('Gran Turismo 5 PlayStation 3', fixtureMetadata)).toEqual({
      canonical: 'Sony Playstation 3',
      matchedText: 'PlayStation 3',
    });
    expect(extractPlatformFromText('Crazy Taxi Dreamcast', fixtureMetadata)).toEqual({
      canonical: 'Sega Dreamcast',
      matchedText: 'Dreamcast',
    });
    expect(extractPlatformFromText('Sonic Adventure DC', fixtureMetadata)).toEqual({
      canonical: 'Sega Dreamcast',
      matchedText: 'DC',
    });
    expect(extractPlatformFromText('Marvel vs Capcom 2 Naomi', fixtureMetadata)).toEqual({
      canonical: 'Sega Naomi',
      matchedText: 'Naomi',
    });
    expect(extractPlatformFromText('Power Stone Sega Naomi', fixtureMetadata)).toEqual({
      canonical: 'Sega Naomi',
      matchedText: 'Sega Naomi',
    });
    expect(extractPlatformFromText('Ghost Squad Wii', fixtureMetadata)).toEqual({
      canonical: 'Wii Gun Games',
      matchedText: 'Wii',
    });
    expect(extractPlatformFromText('Ghost Squad Wii Gun Games', fixtureMetadata)).toEqual({
      canonical: 'Wii Gun Games',
      matchedText: 'Wii Gun Games',
    });
    expect(extractPlatformFromText('Mario Kart Wii U', fixtureMetadata)).toEqual({
      canonical: 'Nintendo Wii U',
      matchedText: 'Wii U',
    });
    expect(extractPlatformFromText('Alien Isolation Pinball FX3', fixtureMetadata)).toEqual({
      canonical: 'Pinball FX3',
      matchedText: 'Pinball FX3',
    });
    expect(extractPlatformFromText('Andromeda FX2', fixtureMetadata)).toEqual({
      canonical: 'Pinball FX2',
      matchedText: 'FX2',
    });
    expect(extractPlatformFromText('show me pinball tables', fixtureMetadata)).toEqual({
      canonical: null,
      matchedText: null,
    });
  });

  it('leaves no-platform launch phrases without a platform hint', () => {
    expect(extractPlatformFromText('007', fixtureMetadata)).toEqual({
      canonical: null,
      matchedText: null,
    });
    expect(extractPlatformFromText('play pac-man', fixtureMetadata)).toEqual({
      canonical: null,
      matchedText: null,
    });
  });
});

describe('LaunchBox tool platform normalization', () => {
  it('keeps filter_games and search_games on the shared resolver', async () => {
    const requestedGameUrls = [];
    const resolveBodies = [];
    setFastapiUrl('http://platform-tools-filter-search.test');

    global.fetch = jest.fn(async (url, init = {}) => {
      const parsed = new URL(String(url));
      if (parsed.pathname === '/api/launchbox/platforms') {
        return jsonResponse(fixtureMetadata.platforms);
      }
      if (parsed.pathname === '/api/launchbox/platform-aliases') {
        return jsonResponse(fixtureMetadata.aliases);
      }
      if (parsed.pathname === '/api/launchbox/games') {
        requestedGameUrls.push(parsed);
        return jsonResponse({ games: [], total: 0 });
      }
      if (parsed.pathname === '/api/launchbox/resolve') {
        resolveBodies.push(JSON.parse(init.body));
        return jsonResponse({ candidates: [] });
      }
      throw new Error(`unexpected_fetch=${parsed.pathname}`);
    });

    await launchboxTools.filter_games({ platform: '32x' });
    await launchboxTools.search_games({ query: 'Mario', platform: 'snes' });

    expect(requestedGameUrls[0].searchParams.get('platform')).toBe('Sega 32X');
    expect(resolveBodies[0].platform).toBe('Super Nintendo Entertainment System');
  });

  it('normalizes get_random_game platforms before calling the random endpoint', async () => {
    const randomUrls = [];
    setFastapiUrl('http://platform-tools-random.test');

    global.fetch = jest.fn(async (url) => {
      const parsed = new URL(String(url));
      if (parsed.pathname === '/api/launchbox/platforms') {
        return jsonResponse(fixtureMetadata.platforms);
      }
      if (parsed.pathname === '/api/launchbox/platform-aliases') {
        return jsonResponse(fixtureMetadata.aliases);
      }
      if (parsed.pathname === '/api/launchbox/random') {
        randomUrls.push(parsed);
        return jsonResponse({ id: 'game-1', title: 'Example', platform: parsed.searchParams.get('platform') });
      }
      throw new Error(`unexpected_fetch=${parsed.pathname}`);
    });

    await launchboxTools.get_random_game({ platform: 'snes' });
    await launchboxTools.get_random_game({ platform: '32x' });

    expect(randomUrls.map((url) => url.searchParams.get('platform'))).toEqual([
      'Super Nintendo Entertainment System',
      'Sega 32X',
    ]);
  });

  it('preserves ambiguous platform families instead of silently choosing one', async () => {
    const observedPlatforms = [];
    setFastapiUrl('http://platform-tools-ambiguous.test');

    global.fetch = jest.fn(async (url, init = {}) => {
      const parsed = new URL(String(url));
      if (parsed.pathname === '/api/launchbox/platforms') {
        return jsonResponse(fixtureMetadata.platforms);
      }
      if (parsed.pathname === '/api/launchbox/platform-aliases') {
        return jsonResponse(fixtureMetadata.aliases);
      }
      if (parsed.pathname === '/api/launchbox/games') {
        observedPlatforms.push(parsed.searchParams.get('platform'));
        return jsonResponse({ games: [], total: 0 });
      }
      if (parsed.pathname === '/api/launchbox/resolve') {
        observedPlatforms.push(JSON.parse(init.body).platform);
        return jsonResponse({ candidates: [] });
      }
      if (parsed.pathname === '/api/launchbox/random') {
        observedPlatforms.push(parsed.searchParams.get('platform'));
        return jsonResponse({ id: 'game-1', title: 'Example', platform: 'pinball' });
      }
      throw new Error(`unexpected_fetch=${parsed.pathname}`);
    });

    await launchboxTools.filter_games({ platform: 'pinball' });
    await launchboxTools.search_games({ query: 'Example', platform: 'pinball' });
    await launchboxTools.get_random_game({ platform: 'pinball' });

    expect(observedPlatforms).toEqual(['pinball', 'pinball', 'pinball']);
  });
});
