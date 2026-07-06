import { afterEach, beforeEach, describe, expect, it, jest } from '@jest/globals';
import request from 'supertest';
import express from 'express';

import launchboxRouter, {
  buildSelectionReply,
  createCandidateEnvelope,
  detectConceptualGenreQuery,
  buildGeminiProxyPayload,
  buildLibraryCountReply,
  cancelCandidateEnvelope,
  extractLibraryQuestionSubject,
  extractLibraryBrowseSubject,
  expireCandidateEnvelope,
  findExactTitleCandidate,
  filterCandidatesByPlatform,
  extractPlatformHintFromText,
  findLaunchConfirmationCandidateFromReply,
  getCanonicalPacManVariantArcade,
  getLaunchSafeCandidateFromEnvelope,
  getLoRaInputSource,
  isCandidateEnvelopeFresh,
  isAlternativeLaunchRejection,
  isAffirmativeLaunchConfirmation,
  isConversationResetUtterance,
  isOriginalBrowseSelection,
  looksLikeLibraryBrowseQuestion,
  looksLikeLibraryCountQuestion,
  looksLikeLibraryDiscoveryTurn,
  LORA_CONVERSATION_STATES,
  normalizeBrowseTitleAlias,
  normalizeLoRaChatRequest,
  resolveLikelyLibrarySubject,
  selectCandidateByNumericChoice,
  selectCandidateEnvelopeByNumericChoice,
  selectOriginalBrowseCandidate,
  selectLaunchboxToolsForMessage,
  stripOriginalTitleQualifiers,
  shouldResolveCanonicalPacManArcade,
  withPanelReply
} from '../routes/launchboxAI.js';
import {
  candidateMatchesExplicitHints,
  detectGeneralBrowseIntent,
  detectPlatformBrowseIntent,
  flattenResolveSuggestions,
  getPrimaryResolvedCandidate,
  isGenericBrowseTitle,
  shouldAutoLaunchResolvedCandidate
} from '../gems/aa-lora/reliable_routing.js';
import { sessionStore, SessionState } from '../gems/aa-lora/index.js';
import {
  __hydrateLoRaSessionFromPersistence,
  __packLoRaSessionForPersistence
} from '../gems/aa-lora/session_store.js';
import { normalizeTitleForMatch, parseRequestedGame } from '../gems/aa-lora/parsers.js';
import { extractGameName } from '../gems/aa-lora/fast_path.js';
import {
  LORA_BROWSE_INTENT_PHRASES,
  looksLikeFreshLibraryQuery
} from '../gems/aa-lora/conversation_engine.js';
import { getPlatformMetadata } from '../services/platformResolver.js';
import { invalidateAllCache } from '../services/panel_config_resolver.js';
import { startupState } from '../startup_manager.js';

let originalFetch;
let originalSupabaseUrl;
let originalSupabaseAnonKey;
let originalSupabaseRoleKey;
let originalGeminiModel;

const TEST_ANON_JWT = [
  'eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9',
  'eyJyb2xlIjoiYW5vbiJ9',
  'signature'
].join('.');

function jsonResponse(body, status = 200) {
  return new Response(JSON.stringify(body), {
    status,
    headers: { 'content-type': 'application/json' }
  });
}

function createLoRaRouteTestApp(backendUrl = 'http://backend.test') {
  const app = express();
  app.locals.fastapiUrl = backendUrl;
  app.use(express.json());
  app.use('/api/launchbox', launchboxRouter);
  return app;
}

function resetBackendStartupState(overrides = {}) {
  Object.assign(startupState, {
    backendReady: true,
    backendReachable: true,
    backendStatus: 'ready',
    backendStartupError: null,
    startedAt: Date.now(),
    gracePeriodMs: 90000,
    lastBackendError: null,
    backendErrorCount: 0,
    ...overrides
  });
}

function installPinballLibraryFetchMock() {
  const calls = [];
  const pinballFx3Games = [
    { id: 'fx3-alien-isolation', title: 'Alien Isolation', platform: 'Pinball FX3', year: null },
    { id: 'fx3-the-walking-dead', title: 'The Walking Dead', platform: 'Pinball FX3', year: null },
    { id: 'fx3-fish-tales', title: 'Fish Tales', platform: 'Pinball FX3', year: null },
    { id: 'fx3-portal', title: 'Portal', platform: 'Pinball FX3', year: null },
    { id: 'fx3-medieval', title: 'Medieval Madness', platform: 'Pinball FX3', year: 1997 },
    { id: 'fx3-family', title: 'Family Guy', platform: 'Pinball FX3', year: 2007 }
  ];
  const pinballFx2Games = [
    { id: 'fx2-andromeda', title: 'Andromeda', platform: 'Pinball FX2', year: 1985 },
    { id: 'fx2-portal', title: 'Portal', platform: 'Pinball FX2', year: null },
    { id: 'fx2-pasha', title: 'Pasha', platform: 'Pinball FX2', year: null }
  ];
  const genrePinballGames = [
    { id: 'nes-pinball', title: 'Pinball', platform: 'Nintendo Entertainment System', genre: 'Pinball', year: 1984 },
    { id: 'future-pinball-decoy', title: 'Fish Tales', platform: 'Future Pinball', genre: 'Pinball', year: 1992 },
    { id: 'visual-pinball-decoy', title: 'The Walking Dead', platform: 'Visual Pinball', genre: 'Pinball', year: 2014 },
    { id: 'arcade-pinball-decoy', title: 'Video Pinball', platform: 'Arcade MAME', genre: 'Pinball', year: 1978 }
  ];
  const allPinballGames = [...pinballFx3Games, ...pinballFx2Games, ...genrePinballGames];

  function matchGame(title, platform = null) {
    const titleText = normalizeTitleForMatch(title);
    const platformText = normalizeTitleForMatch(platform);
    if (!titleText) return [];
    return allPinballGames.filter(game => {
      const gameTitle = normalizeTitleForMatch(game.title);
      const gamePlatform = normalizeTitleForMatch(game.platform);
      return (!platformText || gamePlatform === platformText) && (
        gameTitle === titleText ||
        gameTitle.includes(titleText) ||
        titleText.includes(gameTitle)
      );
    });
  }

  global.fetch = jest.fn(async (url, init = {}) => {
    const parsed = new URL(String(url));
    const body = init?.body ? JSON.parse(init.body) : null;
    calls.push({ url: String(url), path: parsed.pathname, search: parsed.search, body, init });
    if (parsed.pathname === '/api/launchbox/platforms') {
      return jsonResponse(['Nintendo Entertainment System', 'Arcade MAME', 'Future Pinball', 'Visual Pinball', 'Pinball FX2', 'Pinball FX3']);
    }
    if (parsed.pathname === '/api/launchbox/platform-aliases') {
      return jsonResponse({
        fx2: ['Pinball FX2'],
        'pinball fx2': ['Pinball FX2'],
        'pinball fx 2': ['Pinball FX2'],
        'pinball fx two': ['Pinball FX2'],
        fx3: ['Pinball FX3'],
        'pinball fx3': ['Pinball FX3'],
        'pinball fx 3': ['Pinball FX3'],
        'pinball fx three': ['Pinball FX3']
      });
    }
    if (parsed.pathname === '/api/launchbox/games') {
      const platform = parsed.searchParams.get('platform');
      const genre = parsed.searchParams.get('genre');
      const search = parsed.searchParams.get('search');
      if (platform === 'Pinball FX3') return jsonResponse({ games: pinballFx3Games, total: pinballFx3Games.length });
      if (platform === 'Pinball FX2') return jsonResponse({ games: pinballFx2Games, total: pinballFx2Games.length });
      if (search) return jsonResponse({ games: matchGame(search, platform), total: matchGame(search, platform).length });
      if (genre && genre.includes('Pinball')) return jsonResponse({ games: genrePinballGames, total: genrePinballGames.length });
      return jsonResponse({ games: [], total: 0 });
    }
    if (parsed.pathname === '/api/launchbox/resolve') {
      const matches = matchGame(body?.title, body?.platform);
      if (matches.length === 1) {
        return jsonResponse({
          status: 'resolved',
          source: 'cache_exact',
          confidence: 1,
          game: matches[0],
          candidates: matches
        });
      }
      if (matches.length > 1) {
        return jsonResponse({
          status: 'multiple_matches',
          source: 'cache_fuzzy',
          count: matches.length,
          suggestions: matches,
          candidates: matches
        });
      }
      return jsonResponse({ status: 'not_found', candidates: [] });
    }
    if (parsed.pathname.includes('/api/launchbox/launch/')) {
      const gameId = parsed.pathname.split('/').pop();
      const game = allPinballGames.find(candidate => candidate.id === gameId);
      return jsonResponse({ success: Boolean(game), game_id: gameId, game_title: game?.title || 'Pinball' }, game ? 200 : 404);
    }
    return jsonResponse({}, 404);
  });

  return { calls, pinballFx3Games, pinballFx2Games, genrePinballGames };
}

function installFootballLibraryFetchMock() {
  const calls = [];
  const footballChamp = { id: 'football-champ', title: 'Football Champ', platform: 'Arcade MAME', genre: 'Sports / Football', year: 1990 };
  const footballFrenzy = { id: 'football-frenzy', title: 'Football Frenzy', platform: 'Arcade MAME', genre: 'Sports / Football', year: 1992 };
  const tenYardFight = { id: 'ten-yard-fight', title: '10-Yard Fight', platform: 'Arcade MAME', genre: 'Sports / Football', year: 1984 };
  const tecmoBowl = { id: 'tecmo-bowl', title: 'Tecmo Bowl', platform: 'Nintendo Entertainment System', genre: 'Sports', year: 1989 };
  const nflBlitz = { id: 'nfl-blitz', title: 'NFL Blitz', platform: 'Arcade MAME', genre: 'Sports / Football', year: 1997 };
  const madden = { id: 'madden-genesis', title: 'John Madden Football', platform: 'Sega Genesis', genre: 'Sports', year: 1990 };
  const realSports = { id: 'realsports-football', title: 'RealSports Football', platform: 'Atari 2600', genre: 'Sports', year: 1982 };
  const soccerFalsePositive = { id: 'football-power', title: 'Football Power', platform: 'Arcade MAME', genre: 'Sports / Soccer', year: 1999 };
  const pinballFalsePositive = { id: 'football-barcelona', title: 'Football Barcelona', platform: 'Pinball FX2', genre: '', year: null };

  global.fetch = jest.fn(async (url, init = {}) => {
    const parsed = new URL(String(url));
    const body = init?.body ? JSON.parse(init.body) : null;
    calls.push({ url: String(url), path: parsed.pathname, search: parsed.search, body, init });

    if (parsed.pathname === '/api/launchbox/platforms') {
      return jsonResponse(['Arcade MAME', 'Atari 2600', 'Nintendo Entertainment System', 'Sega Genesis', 'Pinball FX2']);
    }
    if (parsed.pathname === '/api/launchbox/platform-aliases') {
      return jsonResponse({ arcade: ['Arcade MAME'], mame: ['Arcade MAME'], atari: ['Atari 2600'] });
    }
    if (parsed.pathname === '/api/launchbox/games') {
      const search = String(parsed.searchParams.get('search') || '').toLowerCase();
      const genre = parsed.searchParams.get('genre');
      const platform = parsed.searchParams.get('platform');

      if (search === 'football' && platform === 'Arcade MAME') {
        return jsonResponse({ games: [footballChamp, footballFrenzy, nflBlitz, soccerFalsePositive], total: 4 });
      }
      if (search === 'football') {
        return jsonResponse({
          games: [
            footballChamp,
            footballFrenzy,
            realSports,
            soccerFalsePositive,
            pinballFalsePositive
          ],
          total: 151
        });
      }
      if (search === 'football champ') return jsonResponse({ games: [footballChamp], total: 1 });
      if (search === 'football frenzy') return jsonResponse({ games: [footballFrenzy], total: 1 });
      if (search === 'nfl') return jsonResponse({ games: [nflBlitz], total: 1 });
      if (search === 'madden') return jsonResponse({ games: [madden], total: 1 });
      if (search === 'tecmo bowl') return jsonResponse({ games: [tecmoBowl], total: 1 });
      if (search === '10-yard fight') return jsonResponse({ games: [tenYardFight], total: 1 });
      if (search === '10-year fight') return jsonResponse({ games: [tenYardFight], total: 1 });
      if (genre === 'Sports / Football') {
        return jsonResponse({ games: [footballChamp, footballFrenzy, nflBlitz], total: 3 });
      }
      return jsonResponse({ games: [], total: 0 });
    }
    if (parsed.pathname === '/api/launchbox/resolve') {
      if (String(body?.title || '').toLowerCase() === 'football champ') {
        return jsonResponse({
          status: 'resolved',
          source: 'cache_exact',
          confidence: 1,
          game: footballChamp,
          candidates: [footballChamp, footballFrenzy, nflBlitz, tecmoBowl]
        });
      }
      if (/^10-y(?:ar|ear)d?\s+fight$/i.test(String(body?.title || '')) || /^10-year\s+fight$/i.test(String(body?.title || ''))) {
        return jsonResponse({
          candidates: [tenYardFight]
        });
      }
      return jsonResponse({ status: 'not_found', candidates: [] });
    }
    if (parsed.pathname === '/api/launchbox/launch/football-champ') {
      return jsonResponse({ success: true, game_id: 'football-champ', game_title: 'Football Champ' });
    }
    if (parsed.pathname === '/api/launchbox/launch/ten-yard-fight') {
      return jsonResponse({ success: true, game_id: 'ten-yard-fight', game_title: '10-Yard Fight' });
    }
    if (parsed.pathname.startsWith('/api/launchbox/launch/')) {
      return jsonResponse({ success: true });
    }
    return jsonResponse({}, 404);
  });

  return { calls, footballChamp, footballFrenzy, nflBlitz, tecmoBowl };
}

function installArcadeLibraryFetchMock() {
  const calls = [];
  const galaga = { id: 'arcade-galaga', title: 'Galaga', platform: 'Arcade MAME', year: 1981 };
  const atariGalaga = { id: 'atari7800-galaga', title: 'Galaga', platform: 'Atari 7800', year: 1984 };
  const pacman = { id: 'arcade-pacman', title: 'Pac-Man', platform: 'Arcade MAME', year: 1980 };
  const donkeyKong = { id: 'arcade-dk', title: 'Donkey Kong', platform: 'Arcade MAME', year: 1981 };
  const arcadeGames = [
    galaga,
    pacman,
    donkeyKong,
    { id: 'arcade-1942', title: '1942', platform: 'Arcade MAME', year: 1984 },
    { id: 'arcade-sf2', title: 'Street Fighter II', platform: 'Arcade MAME', year: 1991 }
  ];
  const sonicCandidates = [
    { id: 'arcade-sonic', title: 'Sonic the Hedgehog', platform: 'Arcade MAME', year: 1991 },
    { id: 'genesis-sonic', title: 'Sonic the Hedgehog', platform: 'Sega Genesis', year: 1991 }
  ];

  global.fetch = jest.fn(async (url, init = {}) => {
    const parsed = new URL(String(url));
    const body = init?.body ? JSON.parse(init.body) : null;
    calls.push({ url: String(url), path: parsed.pathname, search: parsed.search, body, init });

    if (parsed.pathname === '/api/launchbox/platforms') {
      return jsonResponse(platformCountMetadata.platforms);
    }
    if (parsed.pathname === '/api/launchbox/platform-aliases') {
      return jsonResponse({
        ...platformCountMetadata.aliases,
        arcade: ['Arcade MAME'],
        mame: ['Arcade MAME']
      });
    }
    if (parsed.pathname === '/api/launchbox/games') {
      const platform = parsed.searchParams.get('platform');
      if (platform === 'Arcade MAME') {
        return jsonResponse({ games: arcadeGames, total: 9000 });
      }
      if (!platform && !parsed.searchParams.get('search')) {
        return jsonResponse({ games: arcadeGames, total: 9000 });
      }
      return jsonResponse({ games: [], total: 0 });
    }
    if (parsed.pathname === '/api/launchbox/resolve') {
      const title = String(body?.title || '').toLowerCase();
      if (title === 'galaga') {
        if (body?.platform === 'Arcade MAME') {
          return jsonResponse({ candidates: [galaga] });
        }
        return jsonResponse({
          status: 'multiple_matches',
          suggestions: [
            { platform: 'Arcade MAME', games: [galaga] },
            { platform: 'Atari 7800', games: [atariGalaga] }
          ]
        });
      }
      if (title === 'galaga single') {
        return jsonResponse({ candidates: [galaga] });
      }
      if (title === 'pac-man' || title === 'pac man') {
        return jsonResponse({ candidates: [pacman] });
      }
      if (title === 'donkey kong') {
        return jsonResponse({ candidates: [donkeyKong] });
      }
      if (title === 'sonic') {
        return jsonResponse({ candidates: sonicCandidates });
      }
      return jsonResponse({ status: 'not_found', candidates: [] });
    }
    if (parsed.pathname === '/api/launchbox/launch/arcade-galaga') {
      return jsonResponse({ success: true, game_id: galaga.id, game_title: galaga.title });
    }
    if (parsed.pathname === '/api/launchbox/launch/arcade-pacman') {
      return jsonResponse({ success: true, game_id: pacman.id, game_title: pacman.title });
    }
    if (parsed.pathname === '/api/launchbox/launch/arcade-dk') {
      return jsonResponse({ success: true, game_id: donkeyKong.id, game_title: donkeyKong.title });
    }
    return jsonResponse({}, 404);
  });

  return { arcadeGames, calls, galaga, atariGalaga, pacman, donkeyKong, sonicCandidates };
}

const platformCountMetadata = Object.freeze({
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
    'PSX Gun Games',
    'NEC TurboGrafx-16',
    'Super Nintendo Entertainment System',
    'Nintendo Game Boy Advance',
    'Sony Playstation 2',
    'Sony Playstation 3',
    'PS3 Gun Games',
    'Nintendo GameCube',
    'Nintendo Wii U',
    'Sony PSP',
    'Sony PSP Minis',
    'Wii Gun Games',
    'Pinball FX2',
    'Pinball FX3',
    'Arcade MAME',
    'Atari 2600',
    'Atari 7800'
  ],
  aliases: {
    'mega drive': ['Sega Genesis'],
    psx: ['Sony Playstation'],
    ps1: ['Sony Playstation'],
    'playstation 1': ['Sony Playstation'],
    'sony playstation': ['Sony Playstation'],
    ps2: ['Sony Playstation 2'],
    'playstation 2': ['Sony Playstation 2'],
    playstation2: ['Sony Playstation 2'],
    'sony ps2': ['Sony Playstation 2'],
    'sony playstation 2': ['Sony Playstation 2'],
    'sony playstation2': ['Sony Playstation 2'],
    ps3: ['Sony Playstation 3'],
    'playstation 3': ['Sony Playstation 3'],
    playstation3: ['Sony Playstation 3'],
    'sony ps3': ['Sony Playstation 3'],
    'sony playstation 3': ['Sony Playstation 3'],
    'sony playstation3': ['Sony Playstation 3'],
    rpcs3: ['Sony Playstation 3'],
    gba: ['Nintendo Game Boy Advance'],
    gamecube: ['Nintendo GameCube'],
    'game cube': ['Nintendo GameCube'],
    gcn: ['Nintendo GameCube'],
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
    psp: ['Sony PSP'],
    'sony psp': ['Sony PSP'],
    'playstation portable': ['Sony PSP'],
    'psp minis': ['Sony PSP Minis'],
    'sony psp minis': ['Sony PSP Minis'],
    'playstation minis': ['Sony PSP Minis'],
    dreamcast: ['Sega Dreamcast'],
    'sega dreamcast': ['Sega Dreamcast'],
    dc: ['Sega Dreamcast'],
    naomi: ['Sega Naomi'],
    'sega naomi': ['Sega Naomi'],
    tg16: ['NEC TurboGrafx-16'],
    'pc engine': ['NEC TurboGrafx-16'],
    '2600': ['Atari 2600'],
    'atari 2600': ['Atari 2600'],
    vcs: ['Atari 2600'],
    'atari vcs': ['Atari 2600'],
    '7800': ['Atari 7800'],
    'atari 7800': ['Atari 7800'],
    fx2: ['Pinball FX2'],
    'pinball fx2': ['Pinball FX2'],
    'pinball fx 2': ['Pinball FX2'],
    'pinball fx two': ['Pinball FX2'],
    fx3: ['Pinball FX3'],
    'pinball fx3': ['Pinball FX3'],
    'pinball fx 3': ['Pinball FX3'],
    'pinball fx three': ['Pinball FX3'],
    atari: ['Atari 2600', 'Atari 7800']
  }
});

function makeLibraryGames(prefix, platform, count, highlightedTitles = []) {
  const highlighted = highlightedTitles.map((title, index) => ({
    id: `${prefix}-highlight-${index + 1}`,
    title,
    platform,
    year: 1990 + index
  }));
  const generated = Array.from({ length: Math.max(0, count - highlighted.length) }, (_, index) => ({
    id: `${prefix}-${index + 1}`,
    title: `${platform} Game ${index + 1}`,
    platform,
    year: 2000 + index
  }));
  return [...highlighted, ...generated];
}

function installPlatformCountFetchMock() {
  const gameRequests = [];
  const sega32xGames = makeLibraryGames('sega32x', 'Sega 32X', 35, ['NBA Jam Tournament Edition']);
  const genesisGames = makeLibraryGames('genesis', 'Sega Genesis', 12, ['Sonic the Hedgehog']);
  const playstationGames = makeLibraryGames('psx', 'Sony Playstation', 4, ['Crash Bandicoot']);
  const atari2600Games = makeLibraryGames('atari2600', 'Atari 2600', 558, ['Adventure']);
  const atari7800Games = makeLibraryGames('atari7800', 'Atari 7800', 25, ['Food Fight']);
  const pacManGames = [
    { id: 'pac-arcade', title: 'Pac-Man', platform: 'Arcade MAME', year: 1980 },
    { id: 'pac-nes', title: 'Pac-Man', platform: 'Nintendo Entertainment System', year: 1984 },
    { id: 'pac-plus', title: 'Pac-Man Plus', platform: 'Arcade MAME', year: 1982 }
  ];

  global.fetch = jest.fn(async (url) => {
    const parsed = new URL(String(url));
    if (parsed.pathname === '/api/launchbox/platforms') {
      return jsonResponse(platformCountMetadata.platforms);
    }
    if (parsed.pathname === '/api/launchbox/platform-aliases') {
      return jsonResponse(platformCountMetadata.aliases);
    }
    if (parsed.pathname === '/api/launchbox/games') {
      gameRequests.push(parsed);
      const platform = parsed.searchParams.get('platform');
      const search = parsed.searchParams.get('search');
      if (platform === 'Sega 32X') return jsonResponse({ games: sega32xGames, total: sega32xGames.length });
      if (platform === 'Sega Genesis') return jsonResponse({ games: genesisGames, total: genesisGames.length });
      if (platform === 'Sony Playstation') return jsonResponse({ games: playstationGames, total: playstationGames.length });
      if (platform === 'Atari 2600') return jsonResponse({ games: atari2600Games.slice(0, 20), total: atari2600Games.length });
      if (platform === 'Atari 7800') return jsonResponse({ games: atari7800Games.slice(0, 20), total: atari7800Games.length });
      if (search === 'Pac-Man') return jsonResponse({ games: pacManGames, total: pacManGames.length });
      if (search === 'blernsball') return jsonResponse({ games: [], total: 0 });
      return jsonResponse({ games: [], total: 0 });
    }
    return jsonResponse({}, 404);
  });

  return { gameRequests };
}

function installPacManContextualLaunchFetchMock() {
  const calls = [];
  const pacManGames = [
    { id: 'pac-arcade', title: 'Pac-Man', platform: 'Arcade MAME', year: 1980 },
    { id: 'pac-atari2600', title: 'Pac-Man', platform: 'Atari 2600', year: 1982 },
    { id: 'pac-gameboy', title: 'Pac-Man', platform: 'Nintendo Game Boy', year: 1991 },
    { id: 'pac-nes', title: 'Pac-Man', platform: 'Nintendo Entertainment System', year: 1984 },
    { id: 'super-pac', title: 'Super Pac-Man', platform: 'Arcade MAME', year: 1982 }
  ];
  const unrelatedAtariGames = [
    { id: 'atari-baseball', title: 'Atari Baseball', platform: 'Arcade MAME', year: 1979 },
    { id: 'atari-soccer', title: 'Atari Soccer', platform: 'Arcade MAME', year: 1980 }
  ];

  global.fetch = jest.fn(async (url, init = {}) => {
    const parsed = new URL(String(url));
    const body = init?.body ? JSON.parse(init.body) : null;
    calls.push({ url: String(url), path: parsed.pathname, searchParams: parsed.searchParams, body, init });

    if (parsed.pathname === '/api/launchbox/platforms') {
      return jsonResponse([
        'Arcade MAME',
        'Atari 2600',
        'Nintendo Game Boy',
        'Nintendo Entertainment System',
        'Sega Genesis'
      ]);
    }
    if (parsed.pathname === '/api/launchbox/platform-aliases') {
      return jsonResponse({
        arcade: ['Arcade MAME'],
        mame: ['Arcade MAME'],
        genesis: ['Sega Genesis'],
        'mega drive': ['Sega Genesis']
      });
    }
    if (parsed.pathname === '/api/launchbox/games') {
      const search = parsed.searchParams.get('search');
      const platform = parsed.searchParams.get('platform');
      if (search === 'Pac-Man' && platform === 'Sega Genesis') {
        return jsonResponse({
          games: [
            {
              id: 'pacman2-genesis',
              title: 'Pac-Man 2: The New Adventures',
              platform: 'Sega Genesis',
              year: 1994
            },
            {
              id: 'pachinko-genesis',
              title: 'Pachinko Kuunyan',
              platform: 'Sega Genesis',
              year: 1992
            }
          ],
          total: 2
        });
      }
      if (search === 'Pac-Man' && platform) {
        return jsonResponse({
          games: pacManGames.filter(game => game.platform === platform),
          total: pacManGames.filter(game => game.platform === platform).length
        });
      }
      if (search === 'Pac-Man') {
        return jsonResponse({ games: pacManGames, total: 137 });
      }
      if (search === 'the Atari version') {
        return jsonResponse({ games: unrelatedAtariGames, total: unrelatedAtariGames.length });
      }
      return jsonResponse({ games: [], total: 0 });
    }
    if (parsed.pathname === '/api/launchbox/launch/pac-atari2600') {
      return jsonResponse({ success: true, game_id: 'pac-atari2600', game_title: 'Pac-Man' });
    }
    if (parsed.pathname.startsWith('/api/launchbox/launch/')) {
      return jsonResponse({ success: true });
    }
    return jsonResponse({}, 404);
  });

  return { calls, pacManGames, unrelatedAtariGames };
}

function installNesMarioLibraryFetchMock() {
  const calls = [];
  const nesPlatform = 'Nintendo Entertainment System';
  const superMario = { id: 'nes-super-mario-bros', title: 'Super Mario Bros.', platform: nesPlatform, year: 1985 };
  const marioBros = { id: 'nes-mario-bros', title: 'Mario Bros.', platform: nesPlatform, year: 1986 };
  const browseGames = [
    { id: 'nes-10-yard', title: '10-Yard Fight', platform: nesPlatform, year: 1985 },
    { id: 'nes-1942', title: '1942', platform: nesPlatform, year: 1985 },
    { id: 'nes-tetris-dr-mario', title: 'Tetris & Dr. Mario', platform: nesPlatform, year: 1994 },
    { id: 'nes-t2', title: 'T2: The Arcade Game', platform: nesPlatform, year: 1992 },
    { id: 'nes-smart-ball', title: 'Smart Ball', platform: nesPlatform, year: 1991 },
    { id: 'nes-super-bases-loaded-2', title: 'Super Bases Loaded 2', platform: nesPlatform, year: 1994 },
    { id: 'nes-super-solitaire', title: 'Super Solitaire', platform: nesPlatform, year: 1992 },
    { id: 'nes-game-genie', title: 'Game Genie', platform: nesPlatform, year: 1991 }
  ];

  const titleMatches = (rawTitle = '') => {
    const title = rawTitle.toLowerCase().replace(/\./g, '').trim();
    if (title === 'super mario bros' || title === 'super mario brothers') return [superMario];
    if (title === 'mario bros' || title === 'mario brothers') return [marioBros, superMario];
    return [];
  };

  global.fetch = jest.fn(async (url, init = {}) => {
    const parsed = new URL(String(url));
    const body = init?.body ? JSON.parse(init.body) : null;
    calls.push({ url: String(url), path: parsed.pathname, search: parsed.search, body, init });

    if (parsed.pathname === '/api/launchbox/platforms') {
      return jsonResponse([...platformCountMetadata.platforms, nesPlatform]);
    }
    if (parsed.pathname === '/api/launchbox/platform-aliases') {
      return jsonResponse({
        ...platformCountMetadata.aliases,
        nes: [nesPlatform],
        nintendo: [nesPlatform]
      });
    }
    if (parsed.pathname === '/api/launchbox/games') {
      const platform = parsed.searchParams.get('platform');
      const search = parsed.searchParams.get('search');
      if (platform === nesPlatform && search) {
        const matches = titleMatches(search);
        return jsonResponse({ games: matches, total: matches.length });
      }
      if (platform === nesPlatform) {
        return jsonResponse({ games: browseGames, total: 888 });
      }
      if (search) {
        const matches = titleMatches(search);
        return jsonResponse({ games: matches, total: matches.length });
      }
      return jsonResponse({ games: [], total: 0 });
    }
    if (parsed.pathname === '/api/launchbox/resolve') {
      const matches = titleMatches(body?.title || '');
      if (matches.length === 1) {
        return jsonResponse({
          status: 'resolved',
          source: 'cache_exact',
          confidence: 1,
          game: matches[0],
          candidates: matches
        });
      }
      if (matches.length > 1) {
        return jsonResponse({ candidates: matches });
      }
      return jsonResponse({ status: 'not_found', candidates: [] });
    }
    if (parsed.pathname === '/api/launchbox/launch/nes-super-mario-bros') {
      return jsonResponse({ success: true, game_id: superMario.id, game_title: superMario.title });
    }
    if (parsed.pathname === '/api/launchbox/launch/nes-mario-bros') {
      return jsonResponse({ success: true, game_id: marioBros.id, game_title: marioBros.title });
    }
    return jsonResponse({}, 404);
  });

  return { calls, superMario, marioBros, browseGames };
}

function installAtari2600DemonAttackFetchMock({ confidence = 0.952 } = {}) {
  const calls = [];
  const demonAttack = {
    id: 'atari2600-demon-attack',
    title: 'Demon Attack',
    platform: 'Atari 2600',
    year: 1982
  };

  global.fetch = jest.fn(async (url, init = {}) => {
    const parsed = new URL(String(url));
    const body = init?.body ? JSON.parse(init.body) : null;
    calls.push({ url: String(url), path: parsed.pathname, search: parsed.search, body, init });

    if (parsed.pathname === '/api/launchbox/platforms') {
      return jsonResponse(platformCountMetadata.platforms);
    }
    if (parsed.pathname === '/api/launchbox/platform-aliases') {
      return jsonResponse(platformCountMetadata.aliases);
    }
    if (parsed.pathname === '/api/launchbox/games') {
      const search = parsed.searchParams.get('search');
      const platform = parsed.searchParams.get('platform');
      if (search === 'Demon Attack' && platform === 'Atari 2600') {
        return jsonResponse({ games: [demonAttack], total: 1 });
      }
      return jsonResponse({ games: [], total: 0 });
    }
    if (parsed.pathname === '/api/launchbox/resolve') {
      if (String(body?.title || '').toLowerCase() === 'demon attack' && body?.platform === 'Atari 2600') {
        return jsonResponse({
          status: 'resolved',
          source: 'cache_fuzzy',
          confidence,
          game: { ...demonAttack, confidence }
        });
      }
      return jsonResponse({ status: 'not_found', candidates: [] });
    }
    if (parsed.pathname === '/api/launchbox/launch/atari2600-demon-attack') {
      return jsonResponse({
        success: true,
        game_id: demonAttack.id,
        game_title: demonAttack.title
      });
    }
    return jsonResponse({}, 404);
  });

  return { calls, demonAttack };
}

function installAmbiguousDemonAttackFetchMock({ resolveExact = false } = {}) {
  const calls = [];
  const candidates = [
    { id: 'arcade-demon', title: 'Demon', platform: 'Arcade MAME', year: 1982 },
    { id: 'atari2600-demon-attack', title: 'Demon Attack', platform: 'Atari 2600', year: 1982 },
    { id: 'arcade-attack-ufo', title: 'Attack UFO', platform: 'Arcade MAME', year: 1980 }
  ];
  const demonAttack = candidates[1];

  global.fetch = jest.fn(async (url, init = {}) => {
    const parsed = new URL(String(url));
    const body = init?.body ? JSON.parse(init.body) : null;
    calls.push({ url: String(url), path: parsed.pathname, search: parsed.search, body, init });

    if (parsed.pathname === '/api/launchbox/platforms') {
      return jsonResponse(platformCountMetadata.platforms);
    }
    if (parsed.pathname === '/api/launchbox/platform-aliases') {
      return jsonResponse(platformCountMetadata.aliases);
    }
    if (parsed.pathname === '/api/launchbox/games') {
      const search = parsed.searchParams.get('search');
      const platform = parsed.searchParams.get('platform');
      if (search === 'Demon Attack' && platform === 'Atari 2600') {
        return jsonResponse({ games: [demonAttack], total: 1 });
      }
      return jsonResponse({ games: [], total: 0 });
    }
    if (parsed.pathname === '/api/launchbox/resolve') {
      const title = String(body?.title || '').toLowerCase();
      if (title === 'demon attack' && body?.platform === 'Atari 2600') {
        return jsonResponse({
          status: 'resolved',
          source: 'cache_exact',
          confidence: 1,
          game: demonAttack,
          candidates: [demonAttack]
        });
      }
      if (title === 'demon attack' && resolveExact) {
        return jsonResponse({
          status: 'resolved',
          source: 'cache_exact',
          confidence: 1,
          game: demonAttack,
          candidates: [demonAttack]
        });
      }
      if (title === 'demon attack') {
        return jsonResponse({ candidates });
      }
      return jsonResponse({ status: 'not_found', candidates: [] });
    }
    if (parsed.pathname === '/api/launchbox/launch/atari2600-demon-attack') {
      return jsonResponse({
        success: true,
        game_id: demonAttack.id,
        game_title: demonAttack.title
      });
    }
    return jsonResponse({}, 404);
  });

  return { calls, candidates, demonAttack };
}

function installMsPacManArcadeFetchMock() {
  const calls = [];
  const msPacMan = { id: 'arcade-ms-pac-man', title: 'Ms. Pac-Man', platform: 'Arcade MAME', year: 1982 };
  const pacMan = { id: 'arcade-pac-man', title: 'Pac Man', platform: 'Arcade MAME', year: 1980 };

  global.fetch = jest.fn(async (url, init = {}) => {
    const parsed = new URL(String(url));
    const body = init?.body ? JSON.parse(init.body) : null;
    calls.push({ url: String(url), path: parsed.pathname, search: parsed.search, body, init });

    if (parsed.pathname === '/api/launchbox/platforms') {
      return jsonResponse(platformCountMetadata.platforms);
    }
    if (parsed.pathname === '/api/launchbox/platform-aliases') {
      return jsonResponse(platformCountMetadata.aliases);
    }
    if (parsed.pathname === '/api/launchbox/games') {
      const search = parsed.searchParams.get('search');
      const platform = parsed.searchParams.get('platform');
      if (search === 'Ms. Pac-Man' && platform === 'Arcade MAME') {
        return jsonResponse({ games: [msPacMan, pacMan], total: 2 });
      }
      return jsonResponse({ games: [], total: 0 });
    }
    if (parsed.pathname === '/api/launchbox/resolve') {
      if (String(body?.title || '') === 'Ms. Pac-Man' && body?.platform === 'Arcade MAME') {
        return jsonResponse({
          status: 'resolved',
          source: 'cache_exact',
          confidence: 1,
          game: msPacMan,
          candidates: [msPacMan, pacMan]
        });
      }
      return jsonResponse({ status: 'not_found', candidates: [] });
    }
    if (parsed.pathname === '/api/launchbox/launch/arcade-ms-pac-man') {
      return jsonResponse({
        success: true,
        game_id: msPacMan.id,
        game_title: msPacMan.title
      });
    }
    return jsonResponse({}, 404);
  });

  return { calls, msPacMan };
}

function installFZeroGameCubeFetchMock() {
  const calls = [];
  const fzeroSnes = { id: 'snes-f-zero', title: 'F-Zero', platform: 'Super Nintendo Entertainment System', year: 1990 };
  const fzeroGx = { id: 'gamecube-f-zero-gx', title: 'F-Zero GX', platform: 'Nintendo GameCube', year: 2003 };
  const mixedCandidates = [fzeroSnes, fzeroGx];

  global.fetch = jest.fn(async (url, init = {}) => {
    const parsed = new URL(String(url));
    const body = init?.body ? JSON.parse(init.body) : null;
    calls.push({ url: String(url), path: parsed.pathname, search: parsed.search, body, init });

    if (parsed.pathname === '/api/launchbox/platforms') {
      return jsonResponse(platformCountMetadata.platforms);
    }
    if (parsed.pathname === '/api/launchbox/platform-aliases') {
      return jsonResponse(platformCountMetadata.aliases);
    }
    if (parsed.pathname === '/api/launchbox/games') {
      return jsonResponse({ games: [], total: 0 });
    }
    if (parsed.pathname === '/api/launchbox/resolve') {
      if (String(body?.title || '').toLowerCase() === 'f-zero' && body?.platform === 'Nintendo GameCube') {
        return jsonResponse({ candidates: mixedCandidates });
      }
      return jsonResponse({ status: 'not_found', candidates: [] });
    }
    if (parsed.pathname === '/api/launchbox/launch/gamecube-f-zero-gx') {
      return jsonResponse({
        success: true,
        game_id: fzeroGx.id,
        game_title: fzeroGx.title
      });
    }
    return jsonResponse({}, 404);
  });

  return { calls, fzeroGx };
}

function installPspPlatformFetchMock() {
  const calls = [];
  const tekken = { id: 'psp-tekken-6', title: 'Tekken 6', platform: 'Sony PSP', year: 2009 };
  const godOfWar = { id: 'psp-god-of-war-ghost-of-sparta', title: 'God of War: Ghost of Sparta', platform: 'Sony PSP', year: 2010 };
  const iceRoadTruckers = { id: 'psp-minis-ice-road-truckers', title: 'History: Ice Road Truckers', platform: 'Sony PSP Minis', year: 2011 };

  global.fetch = jest.fn(async (url, init = {}) => {
    const parsed = new URL(String(url));
    const body = init?.body ? JSON.parse(init.body) : null;
    calls.push({ url: String(url), path: parsed.pathname, search: parsed.search, body, init });

    if (parsed.pathname === '/api/launchbox/platforms') {
      return jsonResponse(platformCountMetadata.platforms);
    }
    if (parsed.pathname === '/api/launchbox/platform-aliases') {
      return jsonResponse(platformCountMetadata.aliases);
    }
    if (parsed.pathname === '/api/launchbox/games') {
      return jsonResponse({ games: [], total: 0 });
    }
    if (parsed.pathname === '/api/launchbox/resolve') {
      const title = String(body?.title || '').toLowerCase();
      if (title === 'tekken 6' && body?.platform === 'Sony PSP') {
        return jsonResponse({
          status: 'resolved',
          source: 'cache_exact',
          confidence: 1,
          game: tekken,
          candidates: [tekken]
        });
      }
      if (title === 'god of war' && body?.platform === 'Sony PSP') {
        return jsonResponse({
          status: 'resolved',
          source: 'cache_fuzzy',
          confidence: 0.94,
          game: { ...godOfWar, confidence: 0.94 },
          candidates: [godOfWar]
        });
      }
      if (title === 'history ice road truckers' && body?.platform === 'Sony PSP Minis') {
        return jsonResponse({
          status: 'resolved',
          source: 'cache_exact',
          confidence: 1,
          game: iceRoadTruckers,
          candidates: [iceRoadTruckers]
        });
      }
      return jsonResponse({ status: 'not_found', candidates: [] });
    }
    if (parsed.pathname === '/api/launchbox/launch/psp-tekken-6') {
      return jsonResponse({ success: true, game_id: tekken.id, game_title: tekken.title });
    }
    if (parsed.pathname === '/api/launchbox/launch/psp-god-of-war-ghost-of-sparta') {
      return jsonResponse({ success: true, game_id: godOfWar.id, game_title: godOfWar.title });
    }
    if (parsed.pathname === '/api/launchbox/launch/psp-minis-ice-road-truckers') {
      return jsonResponse({ success: true, game_id: iceRoadTruckers.id, game_title: iceRoadTruckers.title });
    }
    return jsonResponse({}, 404);
  });

  return { calls, tekken, godOfWar, iceRoadTruckers };
}

function installPs2PlatformFetchMock() {
  const calls = [];
  const nesCastlevania = { id: 'nes-castlevania', title: 'Castlevania', platform: 'Nintendo Entertainment System', year: 1987 };
  const ps1Castlevania = { id: 'ps1-castlevania-sotn', title: 'Castlevania: Symphony of the Night', platform: 'Sony Playstation', year: 1997 };
  const curseOfDarkness = { id: 'ps2-castlevania-curse-of-darkness', title: 'Castlevania: Curse of Darkness', platform: 'Sony Playstation 2', year: 2005 };
  const lamentOfInnocence = { id: 'ps2-castlevania-lament-of-innocence', title: 'Castlevania: Lament of Innocence', platform: 'Sony Playstation 2', year: 2003 };
  const burnout3 = { id: 'ps2-burnout-3-takedown', title: 'Burnout 3: Takedown', platform: 'Sony Playstation 2', year: 2004 };
  const ico = { id: 'ps2-ico', title: 'ICO', platform: 'Sony Playstation 2', year: 2001 };
  const devilMayCry3 = { id: 'ps2-devil-may-cry-3', title: "Devil May Cry 3: Dante's Awakening", platform: 'Sony Playstation 2', year: 2005 };

  global.fetch = jest.fn(async (url, init = {}) => {
    const parsed = new URL(String(url));
    const body = init?.body ? JSON.parse(init.body) : null;
    calls.push({ url: String(url), path: parsed.pathname, search: parsed.search, body, init });

    if (parsed.pathname === '/api/launchbox/platforms') {
      return jsonResponse([...platformCountMetadata.platforms, 'PS2 Gun Games']);
    }
    if (parsed.pathname === '/api/launchbox/platform-aliases') {
      return jsonResponse(platformCountMetadata.aliases);
    }
    if (parsed.pathname === '/api/launchbox/games') {
      return jsonResponse({ games: [], total: 0 });
    }
    if (parsed.pathname === '/api/launchbox/resolve') {
      const title = String(body?.title || '').toLowerCase();
      if (body?.platform !== 'Sony Playstation 2') {
        return jsonResponse({
          status: 'multiple_matches',
          source: 'cache_fuzzy',
          count: 4,
          suggestions: [nesCastlevania, ps1Castlevania, curseOfDarkness, lamentOfInnocence]
        });
      }
      if (title === 'castlevania') {
        return jsonResponse({
          status: 'multiple_matches',
          source: 'cache_fuzzy',
          count: 2,
          suggestions: [
            { ...curseOfDarkness, confidence: 1 },
            { ...lamentOfInnocence, confidence: 1 }
          ]
        });
      }
      if (title === 'burnout 3') {
        return jsonResponse({ status: 'resolved', source: 'cache_fuzzy', confidence: 0.96, game: { ...burnout3, confidence: 0.96 }, candidates: [burnout3] });
      }
      if (title === 'ico') {
        return jsonResponse({ status: 'resolved', source: 'cache_exact', confidence: 1, game: ico, candidates: [ico] });
      }
      if (title === 'devil may cry 3') {
        return jsonResponse({ status: 'resolved', source: 'cache_fuzzy', confidence: 0.95, game: { ...devilMayCry3, confidence: 0.95 }, candidates: [devilMayCry3] });
      }
      return jsonResponse({ status: 'not_found', candidates: [] });
    }
    if (parsed.pathname === '/api/launchbox/launch/ps2-burnout-3-takedown') {
      return jsonResponse({ success: true, game_id: burnout3.id, game_title: burnout3.title });
    }
    if (parsed.pathname === '/api/launchbox/launch/ps2-ico') {
      return jsonResponse({ success: true, game_id: ico.id, game_title: ico.title });
    }
    if (parsed.pathname === '/api/launchbox/launch/ps2-devil-may-cry-3') {
      return jsonResponse({ success: true, game_id: devilMayCry3.id, game_title: devilMayCry3.title });
    }
    return jsonResponse({}, 404);
  });

  return { calls, curseOfDarkness, lamentOfInnocence, burnout3, ico, devilMayCry3 };
}

function installPs1PlatformFetchMock() {
  const calls = [];
  const castlevania = { id: 'ps1-castlevania-sotn', title: 'Castlevania: Symphony of the Night', platform: 'Sony Playstation', year: 1997 };
  const tekken3 = { id: 'ps1-tekken-3', title: 'Tekken 3', platform: 'Sony Playstation', year: 1998 };
  const tonyHawk2 = { id: 'ps1-tony-hawk-2', title: "Tony Hawk's Pro Skater 2", platform: 'Sony Playstation', year: 2000 };
  const metalGearDisc1 = { id: 'ps1-metal-gear-solid-disc-1', title: 'Metal Gear Solid', platform: 'Sony Playstation', year: 1998 };
  const metalGearDisc2 = { id: 'ps1-metal-gear-solid-disc-2', title: 'Metal Gear Solid', platform: 'Sony Playstation', year: 1998 };
  const ps2Castlevania = { id: 'ps2-castlevania-curse-of-darkness', title: 'Castlevania: Curse of Darkness', platform: 'Sony Playstation 2', year: 2005 };
  const ps3Castlevania = { id: 'ps3-castlevania-lords-of-shadow-2', title: 'Castlevania: Lords of Shadow 2', platform: 'Sony Playstation 3', year: 2014 };
  const psxGunTimeCrisis = { id: 'psx-gun-time-crisis', title: 'Time Crisis', platform: 'PSX Gun Games', year: 1997 };

  global.fetch = jest.fn(async (url, init = {}) => {
    const parsed = new URL(String(url));
    const body = init?.body ? JSON.parse(init.body) : null;
    calls.push({ url: String(url), path: parsed.pathname, search: parsed.search, body, init });

    if (parsed.pathname === '/api/launchbox/platforms') {
      return jsonResponse(platformCountMetadata.platforms);
    }
    if (parsed.pathname === '/api/launchbox/platform-aliases') {
      return jsonResponse(platformCountMetadata.aliases);
    }
    if (parsed.pathname === '/api/launchbox/games') {
      return jsonResponse({ games: [], total: 0 });
    }
    if (parsed.pathname === '/api/launchbox/resolve') {
      const title = normalizeTitleForMatch(body?.title);
      if (body?.platform !== 'Sony Playstation') {
        return jsonResponse({
          status: 'multiple_matches',
          source: 'cache_fuzzy',
          count: 4,
          suggestions: [castlevania, ps2Castlevania, ps3Castlevania, psxGunTimeCrisis],
          candidates: [castlevania, ps2Castlevania, ps3Castlevania, psxGunTimeCrisis]
        });
      }
      if (title === normalizeTitleForMatch('Castlevania')) {
        return jsonResponse({ status: 'resolved', source: 'cache_fuzzy', confidence: 0.94, game: { ...castlevania, confidence: 0.94 }, candidates: [castlevania] });
      }
      if (title === normalizeTitleForMatch('Tekken 3')) {
        return jsonResponse({ status: 'resolved', source: 'cache_exact', confidence: 1, game: tekken3, candidates: [tekken3] });
      }
      if (title === normalizeTitleForMatch('Tony Hawk 2')) {
        return jsonResponse({ status: 'resolved', source: 'cache_fuzzy', confidence: 0.95, game: { ...tonyHawk2, confidence: 0.95 }, candidates: [tonyHawk2] });
      }
      if (title === normalizeTitleForMatch('Metal Gear Solid')) {
        return jsonResponse({
          status: 'multiple_matches',
          source: 'cache_exact',
          count: 2,
          suggestions: [metalGearDisc1, metalGearDisc2],
          candidates: [metalGearDisc1, metalGearDisc2]
        });
      }
      if (title === normalizeTitleForMatch('Time Crisis')) {
        return jsonResponse({ status: 'not_found', candidates: [] });
      }
      return jsonResponse({ status: 'not_found', candidates: [] });
    }
    if (parsed.pathname === '/api/launchbox/launch/ps1-castlevania-sotn') {
      return jsonResponse({ success: true, game_id: castlevania.id, game_title: castlevania.title });
    }
    if (parsed.pathname === '/api/launchbox/launch/ps1-tekken-3') {
      return jsonResponse({ success: true, game_id: tekken3.id, game_title: tekken3.title });
    }
    if (parsed.pathname === '/api/launchbox/launch/ps1-tony-hawk-2') {
      return jsonResponse({ success: true, game_id: tonyHawk2.id, game_title: tonyHawk2.title });
    }
    if (parsed.pathname === '/api/launchbox/launch/ps1-metal-gear-solid-disc-1') {
      return jsonResponse({ success: true, game_id: metalGearDisc1.id, game_title: metalGearDisc1.title });
    }
    if (parsed.pathname === '/api/launchbox/launch/ps1-metal-gear-solid-disc-2') {
      return jsonResponse({ success: true, game_id: metalGearDisc2.id, game_title: metalGearDisc2.title });
    }
    if (parsed.pathname === '/api/launchbox/launch/psx-gun-time-crisis') {
      return jsonResponse({ success: true, game_id: psxGunTimeCrisis.id, game_title: psxGunTimeCrisis.title });
    }
    return jsonResponse({}, 404);
  });

  return { calls, castlevania, tekken3, tonyHawk2, metalGearDisc1, metalGearDisc2, psxGunTimeCrisis };
}

function installPs3PlatformFetchMock() {
  const calls = [];
  const ps1Castlevania = { id: 'ps1-castlevania-sotn', title: 'Castlevania: Symphony of the Night', platform: 'Sony Playstation', year: 1997 };
  const ps2Castlevania = { id: 'ps2-castlevania-curse-of-darkness', title: 'Castlevania: Curse of Darkness', platform: 'Sony Playstation 2', year: 2005 };
  const pspGodOfWar = { id: 'psp-god-of-war-ghost-of-sparta', title: 'God of War: Ghost of Sparta', platform: 'Sony PSP', year: 2010 };
  const ps3GunTimeCrisis = { id: 'ps3-gun-time-crisis-4', title: 'Time Crisis 4', platform: 'PS3 Gun Games', year: 2007 };
  const godOfWar3 = { id: 'ps3-god-of-war-3', title: 'God of War III', platform: 'Sony Playstation 3', year: 2010 };
  const granTurismo5 = { id: 'ps3-gran-turismo-5', title: 'Gran Turismo 5', platform: 'Sony Playstation 3', year: 2010 };
  const mortalKombat = { id: 'ps3-mortal-kombat', title: 'Mortal Kombat', platform: 'Sony Playstation 3', year: 2011 };
  const castlevania = { id: 'ps3-castlevania-lords-of-shadow-2', title: 'Castlevania: Lords of Shadow 2', platform: 'Sony Playstation 3', year: 2014 };
  const lastOfUs = { id: 'ps3-the-last-of-us', title: 'The Last of Us', platform: 'Sony Playstation 3', year: 2013 };
  const ratchetNexus = { id: 'ps3-ratchet-clank-nexus', title: 'Ratchet & Clank: Nexus', platform: 'Sony Playstation 3', year: 2013 };
  const ratchetTrilogy = { id: 'ps3-ratchet-clank-trilogy', title: 'The Ratchet & Clank Trilogy', platform: 'Sony Playstation 3', year: 2012 };
  const nesRatchet = { id: 'nes-ratchet-clank-decoy', title: 'Ratchet and Clank', platform: 'Nintendo Entertainment System', year: 1990 };
  const arcadeRatchet = { id: 'arcade-ratchet-clank-decoy', title: 'Ratchet and Clank', platform: 'Arcade MAME', year: 1991 };
  const genesisRatchet = { id: 'genesis-ratchet-clank-decoy', title: 'Ratchet and Clank', platform: 'Sega Genesis', year: 1992 };
  const pcGunRatchet = { id: 'pc-gun-ratchet-clank-decoy', title: 'Ratchet and Clank', platform: 'PC Gun Games', year: 2004 };

  global.fetch = jest.fn(async (url, init = {}) => {
    const parsed = new URL(String(url));
    const body = init?.body ? JSON.parse(init.body) : null;
    calls.push({ url: String(url), path: parsed.pathname, search: parsed.search, body, init });

    if (parsed.pathname === '/api/launchbox/platforms') {
      return jsonResponse(platformCountMetadata.platforms);
    }
    if (parsed.pathname === '/api/launchbox/platform-aliases') {
      return jsonResponse(platformCountMetadata.aliases);
    }
    if (parsed.pathname === '/api/launchbox/games') {
      return jsonResponse({ games: [], total: 0 });
    }
    if (parsed.pathname === '/api/launchbox/resolve') {
      const title = String(body?.title || '').toLowerCase();
      if (title.includes('ratchet')) {
        const ps3RatchetChoices = [ratchetNexus, ratchetTrilogy];
        if (body?.platform === 'Sony Playstation 3') {
          return jsonResponse({
            status: 'multiple_matches',
            source: 'cache_fuzzy',
            count: ps3RatchetChoices.length,
            suggestions: ps3RatchetChoices,
            candidates: ps3RatchetChoices
          });
        }
        return jsonResponse({
          status: 'multiple_matches',
          source: 'cache_fuzzy',
          count: 6,
          suggestions: [ratchetNexus, ratchetTrilogy, nesRatchet, arcadeRatchet, genesisRatchet, pcGunRatchet],
          candidates: [ratchetNexus, ratchetTrilogy, nesRatchet, arcadeRatchet, genesisRatchet, pcGunRatchet]
        });
      }
      if (body?.platform !== 'Sony Playstation 3') {
        return jsonResponse({
          status: 'multiple_matches',
          source: 'cache_fuzzy',
          count: 5,
          suggestions: [ps1Castlevania, ps2Castlevania, pspGodOfWar, ps3GunTimeCrisis, godOfWar3]
        });
      }
      if (title === 'god of war iii') {
        return jsonResponse({ status: 'resolved', source: 'cache_exact', confidence: 1, game: godOfWar3, candidates: [godOfWar3] });
      }
      if (title === 'gran turismo 5') {
        return jsonResponse({ status: 'resolved', source: 'cache_exact', confidence: 1, game: granTurismo5, candidates: [granTurismo5] });
      }
      if (title === 'mortal kombat') {
        return jsonResponse({ status: 'resolved', source: 'cache_exact', confidence: 1, game: mortalKombat, candidates: [mortalKombat] });
      }
      if (title === 'castlevania') {
        return jsonResponse({ status: 'resolved', source: 'cache_fuzzy', confidence: 0.94, game: { ...castlevania, confidence: 0.94 }, candidates: [castlevania] });
      }
      if (title === 'the last of us' || title === 'last of us') {
        return jsonResponse({ status: 'resolved', source: 'cache_exact', confidence: 1, game: lastOfUs, candidates: [lastOfUs] });
      }
      if (title === 'time crisis 4') {
        return jsonResponse({ status: 'not_found', candidates: [] });
      }
      return jsonResponse({ status: 'not_found', candidates: [] });
    }
    if (parsed.pathname === '/api/launchbox/launch/ps3-god-of-war-3') {
      return jsonResponse({ success: true, game_id: godOfWar3.id, game_title: godOfWar3.title });
    }
    if (parsed.pathname === '/api/launchbox/launch/ps3-gran-turismo-5') {
      return jsonResponse({ success: true, game_id: granTurismo5.id, game_title: granTurismo5.title });
    }
    if (parsed.pathname === '/api/launchbox/launch/ps3-mortal-kombat') {
      return jsonResponse({ success: true, game_id: mortalKombat.id, game_title: mortalKombat.title });
    }
    if (parsed.pathname === '/api/launchbox/launch/ps3-castlevania-lords-of-shadow-2') {
      return jsonResponse({ success: true, game_id: castlevania.id, game_title: castlevania.title });
    }
    if (parsed.pathname === '/api/launchbox/launch/ps3-the-last-of-us') {
      return jsonResponse({ success: true, game_id: lastOfUs.id, game_title: lastOfUs.title });
    }
    if (parsed.pathname === '/api/launchbox/launch/ps3-ratchet-clank-trilogy') {
      return jsonResponse({ success: true, game_id: ratchetTrilogy.id, game_title: ratchetTrilogy.title });
    }
    if (parsed.pathname === '/api/launchbox/launch/ps3-gun-time-crisis-4') {
      return jsonResponse({ success: true, game_id: ps3GunTimeCrisis.id, game_title: ps3GunTimeCrisis.title });
    }
    return jsonResponse({}, 404);
  });

  return { calls, godOfWar3, granTurismo5, mortalKombat, castlevania, lastOfUs, ratchetNexus, ratchetTrilogy };
}

function installDreamcastPlatformFetchMock() {
  const calls = [];
  const sonicAdventure = { id: 'dreamcast-sonic-adventure', title: 'Sonic Adventure', platform: 'Sega Dreamcast', year: 1998 };
  const crazyTaxi = { id: 'dreamcast-crazy-taxi', title: 'Crazy Taxi', platform: 'Sega Dreamcast', year: 2000 };
  const soulCalibur = { id: 'dreamcast-soul-calibur', title: 'Soul Calibur', platform: 'Sega Dreamcast', year: 1999 };
  const ready2Rumble = { id: 'dreamcast-ready-2-rumble-boxing', title: 'Ready 2 Rumble Boxing', platform: 'Sega Dreamcast', year: 1999 };
  const ready2RumbleRound2 = { id: 'dreamcast-ready-2-rumble-boxing-round-2', title: 'Ready 2 Rumble Boxing: Round 2', platform: 'Sega Dreamcast', year: 2000 };

  global.fetch = jest.fn(async (url, init = {}) => {
    const parsed = new URL(String(url));
    const body = init?.body ? JSON.parse(init.body) : null;
    calls.push({ url: String(url), path: parsed.pathname, search: parsed.search, body, init });

    if (parsed.pathname === '/api/launchbox/platforms') {
      return jsonResponse(platformCountMetadata.platforms);
    }
    if (parsed.pathname === '/api/launchbox/platform-aliases') {
      return jsonResponse(platformCountMetadata.aliases);
    }
    if (parsed.pathname === '/api/launchbox/games') {
      return jsonResponse({ games: [], total: 0 });
    }
    if (parsed.pathname === '/api/launchbox/resolve') {
      const title = String(body?.title || '').toLowerCase();
      if (body?.platform !== 'Sega Dreamcast') {
        return jsonResponse({ status: 'not_found', candidates: [] });
      }
      if (title === 'sonic adventure') {
        return jsonResponse({ status: 'resolved', source: 'cache_exact', confidence: 1, game: sonicAdventure, candidates: [sonicAdventure] });
      }
      if (title === 'crazy taxi') {
        return jsonResponse({ status: 'resolved', source: 'cache_exact', confidence: 1, game: crazyTaxi, candidates: [crazyTaxi] });
      }
      if (title === 'soulcalibur') {
        return jsonResponse({ status: 'resolved', source: 'cache_fuzzy', confidence: 0.95, game: { ...soulCalibur, confidence: 0.95 }, candidates: [soulCalibur] });
      }
      if (title === 'ready 2 rumble boxing') {
        return jsonResponse({ status: 'resolved', source: 'cache_exact', confidence: 1, game: ready2Rumble, candidates: [ready2Rumble] });
      }
      if (title === 'ready 2 rumble boxing: round 2') {
        return jsonResponse({ status: 'resolved', source: 'cache_exact', confidence: 1, game: ready2RumbleRound2, candidates: [ready2RumbleRound2] });
      }
      if (title === 'ready 2 rumble') {
        return jsonResponse({
          status: 'multiple_matches',
          source: 'cache_fuzzy',
          count: 2,
          suggestions: [
            { ...ready2RumbleRound2, confidence: 0.895 },
            { ...ready2Rumble, confidence: 0.895 }
          ],
          candidates: [ready2RumbleRound2, ready2Rumble]
        });
      }
      return jsonResponse({ status: 'not_found', candidates: [] });
    }
    if (parsed.pathname === '/api/launchbox/launch/dreamcast-sonic-adventure') {
      return jsonResponse({ success: true, game_id: sonicAdventure.id, game_title: sonicAdventure.title });
    }
    if (parsed.pathname === '/api/launchbox/launch/dreamcast-crazy-taxi') {
      return jsonResponse({ success: true, game_id: crazyTaxi.id, game_title: crazyTaxi.title });
    }
    if (parsed.pathname === '/api/launchbox/launch/dreamcast-soul-calibur') {
      return jsonResponse({ success: true, game_id: soulCalibur.id, game_title: soulCalibur.title });
    }
    if (parsed.pathname === '/api/launchbox/launch/dreamcast-ready-2-rumble-boxing') {
      return jsonResponse({ success: true, game_id: ready2Rumble.id, game_title: ready2Rumble.title });
    }
    if (parsed.pathname === '/api/launchbox/launch/dreamcast-ready-2-rumble-boxing-round-2') {
      return jsonResponse({ success: true, game_id: ready2RumbleRound2.id, game_title: ready2RumbleRound2.title });
    }
    return jsonResponse({}, 404);
  });

  return { calls, sonicAdventure, crazyTaxi, soulCalibur, ready2Rumble, ready2RumbleRound2 };
}

function installNaomiPlatformFetchMock() {
  const calls = [];
  const naomiGames = [
    { id: 'naomi-marvel-vs-capcom-2', title: 'Marvel vs. Capcom 2: New Age of Heroes', platform: 'Sega Naomi', year: 2000 },
    { id: 'naomi-power-stone', title: 'Power Stone', platform: 'Sega Naomi', year: 1999 },
    { id: 'naomi-power-stone-2', title: 'Power Stone 2', platform: 'Sega Naomi', year: 2000 },
    { id: 'naomi-virtua-tennis', title: 'Virtua Tennis', platform: 'Sega Naomi', year: 1999 },
    { id: 'naomi-crazy-taxi', title: 'Crazy Taxi', platform: 'Sega Naomi', year: 1999 },
    { id: 'naomi-initial-d-arcade-stage-ver-3', title: 'Initial D Arcade Stage Ver. 3', platform: 'Sega Naomi', year: 2004 },
    { id: 'naomi-spawn', title: "Spawn: In the Demon's Hand", platform: 'Sega Naomi', year: 2000 },
    { id: 'naomi-cannon-spike', title: 'Cannon Spike / Gun Spike', platform: 'Sega Naomi', year: 2000 }
  ];
  const dreamcastGames = [
    { id: 'dreamcast-marvel-vs-capcom-2', title: 'Marvel vs. Capcom 2', platform: 'Sega Dreamcast', year: 2000 },
    { id: 'dreamcast-power-stone', title: 'Power Stone', platform: 'Sega Dreamcast', year: 1999 },
    { id: 'dreamcast-power-stone-2', title: 'Power Stone 2', platform: 'Sega Dreamcast', year: 2000 },
    { id: 'dreamcast-virtua-tennis', title: 'Virtua Tennis', platform: 'Sega Dreamcast', year: 2000 },
    { id: 'dreamcast-crazy-taxi', title: 'Crazy Taxi', platform: 'Sega Dreamcast', year: 2000 },
    { id: 'dreamcast-spawn', title: "Spawn: In the Demon's Hand", platform: 'Sega Dreamcast', year: 2000 },
    { id: 'dreamcast-cannon-spike', title: 'Cannon Spike', platform: 'Sega Dreamcast', year: 2000 }
  ];
  const allGames = [...naomiGames, ...dreamcastGames];

  function platformGames(platform) {
    return allGames.filter(game => !platform || game.platform === platform);
  }

  function findGame(title, platform) {
    const titleText = normalizeTitleForMatch(title).replace(/\bver\s+(\d)\b/g, 'ver $1');
    const candidates = platformGames(platform);
    return candidates.find(game => normalizeTitleForMatch(game.title) === titleText)
      || candidates.find(game => normalizeTitleForMatch(game.title).startsWith(titleText))
      || candidates.find(game => titleText && normalizeTitleForMatch(game.title).includes(titleText));
  }

  global.fetch = jest.fn(async (url, init = {}) => {
    const parsed = new URL(String(url));
    const body = init?.body ? JSON.parse(init.body) : null;
    calls.push({ url: String(url), path: parsed.pathname, search: parsed.search, body, init });

    if (parsed.pathname === '/api/launchbox/platforms') {
      return jsonResponse(platformCountMetadata.platforms);
    }
    if (parsed.pathname === '/api/launchbox/platform-aliases') {
      return jsonResponse(platformCountMetadata.aliases);
    }
    if (parsed.pathname === '/api/launchbox/games') {
      const platform = parsed.searchParams.get('platform');
      const search = parsed.searchParams.get('search');
      const games = platformGames(platform).filter(game => (
        !search || normalizeTitleForMatch(game.title).includes(normalizeTitleForMatch(search))
      ));
      return jsonResponse({ games, total: games.length });
    }
    if (parsed.pathname === '/api/launchbox/resolve') {
      const platform = body?.platform || null;
      const game = findGame(body?.title || '', platform);
      if (!game) {
        return jsonResponse({ status: 'not_found', candidates: [] });
      }
      return jsonResponse({
        status: 'resolved',
        source: 'cache_exact',
        confidence: 1,
        game,
        candidates: [game]
      });
    }
    for (const game of allGames) {
      if (parsed.pathname === `/api/launchbox/launch/${game.id}`) {
        return jsonResponse({ success: true, game_id: game.id, game_title: game.title });
      }
    }
    return jsonResponse({}, 404);
  });

  return { calls, naomiGames, dreamcastGames };
}

function installWiiGunGamesFetchMock() {
  const calls = [];
  const ghostSquad = { id: 'wii-gun-ghost-squad', title: 'Ghost Squad', platform: 'Wii Gun Games', year: 2007 };
  const linksCrossbow = {
    id: 'wii-gun-links-crossbow-training',
    title: "Link's Crossbow Training",
    platform: 'Wii Gun Games',
    year: 2007
  };
  const deadSpaceExtraction = {
    id: 'wii-gun-dead-space-extraction',
    title: 'Dead Space: Extraction',
    platform: 'Wii Gun Games',
    year: 2009
  };
  const bigBuckHunterPro = {
    id: 'wii-gun-big-buck-hunter-pro',
    title: 'Big Buck Hunter Pro',
    platform: 'Wii Gun Games',
    year: 2010
  };
  const gamecubeCollision = {
    id: 'gamecube-ghost-squad-collision',
    title: 'Ghost Squad',
    platform: 'Nintendo GameCube',
    year: 2007
  };
  const wiiuCollision = {
    id: 'wiiu-ghost-squad-collision',
    title: 'Ghost Squad',
    platform: 'Nintendo Wii U',
    year: 2014
  };

  global.fetch = jest.fn(async (url, init = {}) => {
    const parsed = new URL(String(url));
    const body = init?.body ? JSON.parse(init.body) : null;
    calls.push({ url: String(url), path: parsed.pathname, search: parsed.search, body, init });

    if (parsed.pathname === '/api/launchbox/platforms') {
      return jsonResponse(platformCountMetadata.platforms);
    }
    if (parsed.pathname === '/api/launchbox/platform-aliases') {
      return jsonResponse(platformCountMetadata.aliases);
    }
    if (parsed.pathname === '/api/launchbox/games') {
      return jsonResponse({ games: [], total: 0 });
    }
    if (parsed.pathname === '/api/launchbox/resolve') {
      const title = String(body?.title || '').toLowerCase();
      if (body?.platform !== 'Wii Gun Games') {
        return jsonResponse({
          status: 'multiple_matches',
          source: 'cache_fuzzy',
          count: 3,
          suggestions: [gamecubeCollision, wiiuCollision, ghostSquad],
          candidates: [gamecubeCollision, wiiuCollision, ghostSquad]
        });
      }
      if (title === 'ghost squad') {
        return jsonResponse({ status: 'resolved', source: 'cache_exact', confidence: 1, game: ghostSquad, candidates: [ghostSquad] });
      }
      if (title === "link's crossbow training" || title === 'links crossbow training') {
        return jsonResponse({ status: 'resolved', source: 'cache_exact', confidence: 1, game: linksCrossbow, candidates: [linksCrossbow] });
      }
      if (title === 'dead space extraction') {
        return jsonResponse({
          status: 'resolved',
          source: 'cache_fuzzy',
          confidence: 0.95,
          game: { ...deadSpaceExtraction, confidence: 0.95 },
          candidates: [deadSpaceExtraction]
        });
      }
      if (title === 'big buck hunter pro') {
        return jsonResponse({ status: 'resolved', source: 'cache_exact', confidence: 1, game: bigBuckHunterPro, candidates: [bigBuckHunterPro] });
      }
      return jsonResponse({ status: 'not_found', candidates: [] });
    }
    if (parsed.pathname === '/api/launchbox/launch/wii-gun-ghost-squad') {
      return jsonResponse({ success: true, game_id: ghostSquad.id, game_title: ghostSquad.title });
    }
    if (parsed.pathname === '/api/launchbox/launch/wii-gun-links-crossbow-training') {
      return jsonResponse({ success: true, game_id: linksCrossbow.id, game_title: linksCrossbow.title });
    }
    if (parsed.pathname === '/api/launchbox/launch/wii-gun-dead-space-extraction') {
      return jsonResponse({ success: true, game_id: deadSpaceExtraction.id, game_title: deadSpaceExtraction.title });
    }
    if (parsed.pathname === '/api/launchbox/launch/wii-gun-big-buck-hunter-pro') {
      return jsonResponse({ success: true, game_id: bigBuckHunterPro.id, game_title: bigBuckHunterPro.title });
    }
    return jsonResponse({}, 404);
  });

  return { calls, ghostSquad, linksCrossbow, deadSpaceExtraction, bigBuckHunterPro };
}

function installWiiUPlatformFetchMock() {
  const calls = [];
  const marioKart8 = { id: 'wiiu-mario-kart-8', title: 'Mario Kart 8', platform: 'Nintendo Wii U', year: 2014 };
  const superMario3DWorld = { id: 'wiiu-super-mario-3d-world', title: 'Super Mario 3D World', platform: 'Nintendo Wii U', year: 2013 };
  const windWakerHd = { id: 'wiiu-wind-waker-hd', title: 'The Legend of Zelda: The Wind Waker HD', platform: 'Nintendo Wii U', year: 2013 };
  const smashWiiU = { id: 'wiiu-super-smash-bros', title: 'Super Smash Bros. for Wii U', platform: 'Nintendo Wii U', year: 2014 };
  const nintendoLand = { id: 'wiiu-nintendo-land', title: 'Nintendo Land', platform: 'Nintendo Wii U', year: 2012 };
  const gamecubeMarioKart = { id: 'gamecube-mario-kart-double-dash', title: 'Mario Kart: Double Dash!!', platform: 'Nintendo GameCube', year: 2003 };
  const wiiGunGhostSquad = { id: 'wii-gun-ghost-squad', title: 'Ghost Squad', platform: 'Wii Gun Games', year: 2007 };

  global.fetch = jest.fn(async (url, init = {}) => {
    const parsed = new URL(String(url));
    const body = init?.body ? JSON.parse(init.body) : null;
    calls.push({ url: String(url), path: parsed.pathname, search: parsed.search, body, init });

    if (parsed.pathname === '/api/launchbox/platforms') {
      return jsonResponse(platformCountMetadata.platforms);
    }
    if (parsed.pathname === '/api/launchbox/platform-aliases') {
      return jsonResponse(platformCountMetadata.aliases);
    }
    if (parsed.pathname === '/api/launchbox/games') {
      return jsonResponse({ games: [], total: 0 });
    }
    if (parsed.pathname === '/api/launchbox/resolve') {
      const title = String(body?.title || '').toLowerCase();
      if (body?.platform !== 'Nintendo Wii U') {
        return jsonResponse({
          status: 'multiple_matches',
          source: 'cache_fuzzy',
          count: 2,
          suggestions: [gamecubeMarioKart, marioKart8],
          candidates: [gamecubeMarioKart, marioKart8]
        });
      }
      if (title === 'mario kart 8') {
        return jsonResponse({ status: 'resolved', source: 'cache_exact', confidence: 1, game: marioKart8, candidates: [marioKart8] });
      }
      if (title === 'super mario 3d world') {
        return jsonResponse({ status: 'resolved', source: 'cache_exact', confidence: 1, game: superMario3DWorld, candidates: [superMario3DWorld] });
      }
      if (title === 'wind waker hd') {
        return jsonResponse({ status: 'resolved', source: 'cache_fuzzy', confidence: 0.96, game: { ...windWakerHd, confidence: 0.96 }, candidates: [windWakerHd] });
      }
      if (title === 'super smash bros') {
        return jsonResponse({ status: 'resolved', source: 'cache_fuzzy', confidence: 0.94, game: { ...smashWiiU, confidence: 0.94 }, candidates: [smashWiiU] });
      }
      if (title === 'nintendo land') {
        return jsonResponse({ status: 'resolved', source: 'cache_exact', confidence: 1, game: nintendoLand, candidates: [nintendoLand] });
      }
      if (title === 'ghost squad') {
        return jsonResponse({ status: 'not_found', candidates: [] });
      }
      return jsonResponse({ status: 'not_found', candidates: [] });
    }
    if (parsed.pathname === '/api/launchbox/launch/wiiu-mario-kart-8') {
      return jsonResponse({ success: true, game_id: marioKart8.id, game_title: marioKart8.title });
    }
    if (parsed.pathname === '/api/launchbox/launch/wiiu-super-mario-3d-world') {
      return jsonResponse({ success: true, game_id: superMario3DWorld.id, game_title: superMario3DWorld.title });
    }
    if (parsed.pathname === '/api/launchbox/launch/wiiu-wind-waker-hd') {
      return jsonResponse({ success: true, game_id: windWakerHd.id, game_title: windWakerHd.title });
    }
    if (parsed.pathname === '/api/launchbox/launch/wiiu-super-smash-bros') {
      return jsonResponse({ success: true, game_id: smashWiiU.id, game_title: smashWiiU.title });
    }
    if (parsed.pathname === '/api/launchbox/launch/wiiu-nintendo-land') {
      return jsonResponse({ success: true, game_id: nintendoLand.id, game_title: nintendoLand.title });
    }
    if (parsed.pathname === '/api/launchbox/launch/wii-gun-ghost-squad') {
      return jsonResponse({ success: true, game_id: wiiGunGhostSquad.id, game_title: wiiGunGhostSquad.title });
    }
    return jsonResponse({}, 404);
  });

  return { calls, marioKart8, superMario3DWorld, windWakerHd, smashWiiU, nintendoLand };
}

async function seedPlatformResolverFixture(url = 'http://platform-parser-fixture.test') {
  installPlatformCountFetchMock();
  await getPlatformMetadata(url);
}

beforeEach(() => {
  originalFetch = global.fetch;
  originalSupabaseUrl = process.env.SUPABASE_URL;
  originalSupabaseAnonKey = process.env.SUPABASE_ANON_KEY;
  originalSupabaseRoleKey = process.env.SUPABASE_SERVICE_ROLE_KEY;
  originalGeminiModel = process.env.GEMINI_MODEL;
  delete process.env.SUPABASE_URL;
  delete process.env.SUPABASE_ANON_KEY;
  delete process.env.SUPABASE_SERVICE_ROLE_KEY;
  delete process.env.GEMINI_MODEL;
  invalidateAllCache();
  resetBackendStartupState();
});

afterEach(() => {
  global.fetch = originalFetch;
  if (originalSupabaseUrl === undefined) delete process.env.SUPABASE_URL;
  else process.env.SUPABASE_URL = originalSupabaseUrl;
  if (originalSupabaseAnonKey === undefined) delete process.env.SUPABASE_ANON_KEY;
  else process.env.SUPABASE_ANON_KEY = originalSupabaseAnonKey;
  if (originalSupabaseRoleKey === undefined) delete process.env.SUPABASE_SERVICE_ROLE_KEY;
  else process.env.SUPABASE_SERVICE_ROLE_KEY = originalSupabaseRoleKey;
  if (originalGeminiModel === undefined) delete process.env.GEMINI_MODEL;
  else process.env.GEMINI_MODEL = originalGeminiModel;
  invalidateAllCache();
  resetBackendStartupState();
  jest.restoreAllMocks();
});

describe('LaunchBox LoRa chat compatibility', () => {
  it('returns a friendly warmup response before backend or session calls', async () => {
    resetBackendStartupState({
      backendReady: false,
      backendReachable: false,
      backendStatus: 'starting',
      startedAt: Date.now()
    });
    global.fetch = jest.fn(async () => {
      throw new Error('unexpected backend fetch');
    });

    const app = createLoRaRouteTestApp();
    const response = await request(app)
      .post('/api/launchbox/chat')
      .send({ message: 'launch Galaga' });

    expect(response.status).toBe(200);
    expect(response.body.success).toBe(true);
    expect(response.body.response).toContain("I'm starting up right now");
    expect(response.body.rounds).toBe(0);
    expect(response.body.game_launched).toBe(false);
    expect(global.fetch).not.toHaveBeenCalled();
  });

  it('reports warming_up in LoRa health when backend is not fully ready', async () => {
    resetBackendStartupState({
      backendReady: false,
      backendReachable: true,
      backendStatus: 'warming_up',
      startedAt: Date.now()
    });
    global.fetch = jest.fn(async () => jsonResponse({}, 404));

    const app = createLoRaRouteTestApp();
    const response = await request(app).get('/api/launchbox/ai/health');

    expect(response.status).toBe(200);
    expect(response.body.success).toBe(true);
    expect(response.body.warming_up).toBe(true);
    expect(response.body.backend).toMatchObject({
      ready: false,
      reachable: true,
      status: 'warming_up'
    });
  });

  it('accepts simple message body shape', () => {
    const normalized = normalizeLoRaChatRequest({
      message: 'What games do you have with Mario?',
      context: { source: 'simple' }
    });

    expect(normalized).toEqual({
      message: 'What games do you have with Mario?',
      context: { source: 'simple', handoff: null }
    });
  });

  it('accepts mounted panel messages body shape', () => {
    const normalized = normalizeLoRaChatRequest({
      messages: [
        { role: 'assistant', content: 'Hi' },
        { role: 'user', content: 'What games do you have with Mario?' }
      ],
      extraContext: { source: 'panel' }
    });

    expect(normalized).toEqual({
      message: 'What games do you have with Mario?',
      context: { source: 'panel', handoff: null }
    });
  });

  it('adds reply for mounted panel compatibility', () => {
    expect(withPanelReply({
      success: true,
      response: 'Here are some Mario games.'
    })).toMatchObject({
      success: true,
      response: 'Here are some Mario games.',
      reply: 'Here are some Mario games.'
    });
  });

  it('keeps mounted panel reply text TTS-clean', () => {
    expect(withPanelReply({
      success: true,
      response: '🎮 Launching Pac-Man! 🕹️ Say wrong game — if that is not it.'
    })).toMatchObject({
      success: true,
      response: 'Launching Pac-Man! Say wrong game - if that is not it.',
      reply: 'Launching Pac-Man! Say wrong game - if that is not it.'
    });
  });

  it('supplies panel and cabinet_id to the Gemini proxy payload', () => {
    const payload = buildGeminiProxyPayload(
      'system',
      [{ role: 'user', content: [{ type: 'text', text: 'Mario games' }] }],
      {
        panel: 'lora',
        cabinetId: 'cabinet-123',
        tools: []
      }
    );

    expect(payload).toMatchObject({
      panel: 'lora',
      cabinet_id: 'cabinet-123',
      system: 'system'
    });
    expect(payload.messages).toHaveLength(1);
  });

  it('uses apikey plus anon bearer for opaque Supabase keys on LoRa Gemini turns', async () => {
    const deviceId = 'lora-opaque-proxy-auth-test';
    await sessionStore.set(deviceId, {
      chatState: SessionState.IDLE,
      history: [],
      lastCandidates: [],
      lastTitle: null,
      lastPlatform: null,
      pendingLaunch: null,
      lastAccess: Date.now()
    });

    process.env.SUPABASE_URL = 'https://test.supabase.co';
    process.env.SUPABASE_SERVICE_ROLE_KEY = 'sb_secret_test_key';
    process.env.SUPABASE_ANON_KEY = TEST_ANON_JWT;
    process.env.GEMINI_MODEL = 'gemini-test-model';

    const calls = [];
    global.fetch = jest.fn(async (url, init = {}) => {
      const parsed = new URL(String(url));
      const body = init?.body ? JSON.parse(init.body) : null;
      calls.push({ url: String(url), path: parsed.pathname, init, body });

      if (parsed.hostname === 'backend.test') {
        if (parsed.pathname === '/api/launchbox/platforms') {
          return jsonResponse(['Nintendo Entertainment System']);
        }
        if (parsed.pathname === '/api/launchbox/platform-aliases') {
          return jsonResponse({});
        }
      }

      if (parsed.pathname === '/rest/v1/panel_config') {
        return jsonResponse([{
          provider: 'gemini',
          model: 'gemini-test-model',
          enabled: true,
          fallback_provider: null,
          fallback_model: null,
          cabinet_id: null
        }]);
      }

      if (parsed.pathname === '/functions/v1/gemini-proxy') {
        return jsonResponse({
          content: [{ type: 'text', text: 'Glad you liked it. Ready when you want the next game.' }],
          stop_reason: 'end_turn',
          model: 'gemini-test-model',
          usage: { prompt_tokens: 5, completion_tokens: 7 }
        });
      }

      if (parsed.pathname.includes('/aa_lora_sessions') || parsed.pathname.includes('/telemetry')) {
        return jsonResponse([]);
      }

      return jsonResponse({}, 404);
    });

    const app = createLoRaRouteTestApp();
    const response = await request(app)
      .post('/api/launchbox/chat')
      .set('x-device-id', deviceId)
      .set('x-user-name', 'Guest')
      .send({ message: 'That was awesome' });

    expect(response.status).toBe(200);
    expect(response.body.success).toBe(true);
    expect(response.body.response).toContain('Glad you liked it');

    const geminiCall = calls.find(call => call.path === '/functions/v1/gemini-proxy');
    expect(geminiCall).toBeTruthy();
    expect(geminiCall.init.headers.apikey).toBe('sb_secret_test_key');
    expect(geminiCall.init.headers.Authorization).toBe(`Bearer ${TEST_ANON_JWT}`);
    expect(geminiCall.body.panel).toBe('lora');
    expect(geminiCall.body.cabinet_id).toBe(deviceId);
  });

  it('does not expose launch_game for a general library question', () => {
    const selection = selectLaunchboxToolsForMessage('What games do you have with Mario?');

    expect(selection.toolDefinitions.some((tool) => tool.name === 'launch_game')).toBe(false);
    expect(Object.keys(selection.tools)).not.toContain('launch_game');
  });

  it('does not expose launch_game for a recommendation question', () => {
    const selection = selectLaunchboxToolsForMessage('What should I play?');

    expect(selection.toolDefinitions.some((tool) => tool.name === 'launch_game')).toBe(false);
    expect(Object.keys(selection.tools)).not.toContain('launch_game');
  });

  it('keeps launch_game available for explicit launch commands', () => {
    const selection = selectLaunchboxToolsForMessage('launch Pac Man');

    expect(selection.toolDefinitions.some((tool) => tool.name === 'launch_game')).toBe(true);
    expect(Object.keys(selection.tools)).toContain('launch_game');
  });

  it('detects voice-origin chat requests from headers', () => {
    const source = getLoRaInputSource({
      headers: { 'x-input-source': 'voice' },
      body: {}
    }, {});

    expect(source).toBe('voice');
  });

  it('can withhold launch_game from voice-origin explicit launch turns', () => {
    const selection = selectLaunchboxToolsForMessage('launch Pac Man', {
      allowLaunchTool: false
    });

    expect(selection.toolDefinitions.some((tool) => tool.name === 'launch_game')).toBe(false);
    expect(Object.keys(selection.tools)).not.toContain('launch_game');
  });

  it('accepts spoken confirmation for a pending launch', () => {
    expect(isAffirmativeLaunchConfirmation('yes')).toBe(true);
    expect(isAffirmativeLaunchConfirmation('launch it')).toBe(true);
    expect(isAffirmativeLaunchConfirmation('just launch it')).toBe(true);
    expect(isAffirmativeLaunchConfirmation('go ahead and launch that')).toBe(true);
    expect(isAffirmativeLaunchConfirmation('Yes, launch it, please.')).toBe(true);
    expect(isAffirmativeLaunchConfirmation('show me Pac Man games')).toBe(false);
  });

  it('recognizes rejection wording before pending launch refinement can auto-launch', () => {
    expect(isAlternativeLaunchRejection('something else')).toBe(true);
    expect(isAlternativeLaunchRejection('not that one')).toBe(true);
    expect(isAlternativeLaunchRejection('wrong game')).toBe(true);
    expect(isAlternativeLaunchRejection('undo')).toBe(true);
    expect(isAlternativeLaunchRejection('go back')).toBe(true);
    expect(isAlternativeLaunchRejection('yes')).toBe(false);
  });

  it('routes vague pinball requests to conceptual library browse, not exact-title launch', () => {
    expect(detectConceptualGenreQuery('I want to play a pinball game')).toMatchObject({ key: 'pinball' });
    expect(detectConceptualGenreQuery('play a pinball game')).toMatchObject({ key: 'pinball' });
    expect(detectConceptualGenreQuery('launch Pinball NES')).toBeNull();
  });

  it('routes vague football requests to conceptual library browse, not exact-title launch', () => {
    expect(LORA_BROWSE_INTENT_PHRASES).toContain('tell me all');
    expect(LORA_BROWSE_INTENT_PHRASES).toContain('list');
    expect(LORA_BROWSE_INTENT_PHRASES).toContain('do you have');
    expect(LORA_BROWSE_INTENT_PHRASES).toContain("don't you have");
    expect(LORA_BROWSE_INTENT_PHRASES).toContain('got any');
    expect(detectConceptualGenreQuery('I want to play a football game')).toMatchObject({ key: 'football' });
    expect(detectConceptualGenreQuery('play a football game')).toMatchObject({ key: 'football' });
    expect(detectConceptualGenreQuery('Pick a football game for me')).toMatchObject({ key: 'football' });
    expect(detectConceptualGenreQuery('Tell me all the football games that you have')).toMatchObject({ key: 'football' });
    expect(detectConceptualGenreQuery('Launch Football Champ')).toBeNull();
  });

  it('treats bare greetings as a conversation reset instead of a pending refinement', () => {
    expect(isConversationResetUtterance('Hello')).toBe(true);
    expect(isConversationResetUtterance('hey LoRa')).toBe(true);
    expect(isConversationResetUtterance('Hello Sonic')).toBe(false);
  });

  it('asks a natural qualifier instead of dumping numbered Pac-Man matches', () => {
    const reply = buildSelectionReply([
      { id: 'gba', title: 'Classic NES Series: Pac-Man', platform: 'Nintendo Game Boy Advance' },
      { id: 'jr-arcade', title: 'Jr. Pac-Man', platform: 'Arcade MAME' },
      { id: 'ms-arcade', title: 'Ms. Pac-Man', platform: 'Arcade MAME' }
    ], 'Pac-Man');

    expect(reply).toContain('Which Pac-Man version did you want to play');
    expect(reply).toContain('arcade');
    expect(reply).not.toMatch(/Reply with the number|^\s*\d+[.)]/m);
  });

  it('parses conversational platform wording from resolver metadata', async () => {
    await seedPlatformResolverFixture('http://platform-parser-arcade.test');

    expect(parseRequestedGame('Pac-Man from the arcade')).toMatchObject({
      title: 'Pac-Man',
      platform: 'Arcade MAME'
    });
    expect(parseRequestedGame('Galaga arcade 1981')).toMatchObject({
      title: 'Galaga',
      platform: 'Arcade MAME',
      year: 1981
    });
    expect(parseRequestedGame('Sonic mega drive')).toMatchObject({
      title: 'Sonic',
      platform: 'Sega Genesis'
    });
    expect(parseRequestedGame('F-Zero GameCube')).toMatchObject({
      title: 'F-Zero',
      platform: 'Nintendo GameCube'
    });
    expect(parseRequestedGame('Tekken 6 PSP')).toMatchObject({
      title: 'Tekken 6',
      platform: 'Sony PSP'
    });
    expect(parseRequestedGame('God of War PlayStation Portable')).toMatchObject({
      title: 'God of War',
      platform: 'Sony PSP'
    });
    expect(parseRequestedGame('History Ice Road Truckers PSP Minis')).toMatchObject({
      title: 'History Ice Road Truckers',
      platform: 'Sony PSP Minis'
    });
    expect(parseRequestedGame('Castlevania PS2')).toMatchObject({
      title: 'Castlevania',
      platform: 'Sony Playstation 2'
    });
    expect(parseRequestedGame('Burnout 3 PlayStation 2')).toMatchObject({
      title: 'Burnout 3',
      platform: 'Sony Playstation 2'
    });
    expect(parseRequestedGame('ICO on PS2')).toMatchObject({
      title: 'ICO',
      platform: 'Sony Playstation 2'
    });
    expect(parseRequestedGame('Devil May Cry 3 Sony PS2')).toMatchObject({
      title: 'Devil May Cry 3',
      platform: 'Sony Playstation 2'
    });
    expect(parseRequestedGame('God of War III PS3')).toMatchObject({
      title: 'God of War III',
      platform: 'Sony Playstation 3'
    });
    expect(parseRequestedGame('Gran Turismo 5 PlayStation 3')).toMatchObject({
      title: 'Gran Turismo 5',
      platform: 'Sony Playstation 3'
    });
    expect(parseRequestedGame('Mortal Kombat on PS3')).toMatchObject({
      title: 'Mortal Kombat',
      platform: 'Sony Playstation 3'
    });
    expect(parseRequestedGame('The Last of Us Sony PlayStation 3')).toMatchObject({
      title: 'The Last of Us',
      platform: 'Sony Playstation 3'
    });
    expect(parseRequestedGame('Sonic Adventure Dreamcast')).toMatchObject({
      title: 'Sonic Adventure',
      platform: 'Sega Dreamcast'
    });
    expect(parseRequestedGame('Crazy Taxi DC')).toMatchObject({
      title: 'Crazy Taxi',
      platform: 'Sega Dreamcast'
    });
    expect(parseRequestedGame('Ready to Rumble 2 Dreamcast')).toMatchObject({
      title: 'Ready 2 Rumble Boxing: Round 2',
      platform: 'Sega Dreamcast'
    });
    expect(parseRequestedGame('Ready to Rumble Boxing Dreamcast')).toMatchObject({
      title: 'Ready 2 Rumble Boxing',
      platform: 'Sega Dreamcast'
    });
    expect(parseRequestedGame('Ghost Squad Wii')).toMatchObject({
      title: 'Ghost Squad',
      platform: 'Wii Gun Games'
    });
    expect(parseRequestedGame('Ghost Squad Wii Gun Games')).toMatchObject({
      title: 'Ghost Squad',
      platform: 'Wii Gun Games'
    });
    expect(parseRequestedGame("Link's Crossbow Training on Wii")).toMatchObject({
      title: "Link's Crossbow Training",
      platform: 'Wii Gun Games'
    });
    expect(parseRequestedGame('Dead Space Extraction Wii')).toMatchObject({
      title: 'Dead Space Extraction',
      platform: 'Wii Gun Games'
    });
    expect(parseRequestedGame('Big Buck Hunter Pro Wii')).toMatchObject({
      title: 'Big Buck Hunter Pro',
      platform: 'Wii Gun Games'
    });
    expect(parseRequestedGame('Mario Kart 8 Wii U')).toMatchObject({
      title: 'Mario Kart 8',
      platform: 'Nintendo Wii U'
    });
    expect(parseRequestedGame('Super Mario 3D World Wii U')).toMatchObject({
      title: 'Super Mario 3D World',
      platform: 'Nintendo Wii U'
    });
    expect(parseRequestedGame('Wind Waker HD Wii U')).toMatchObject({
      title: 'Wind Waker HD',
      platform: 'Nintendo Wii U'
    });
    expect(parseRequestedGame('Super Smash Bros Wii U')).toMatchObject({
      title: 'Super Smash Bros',
      platform: 'Nintendo Wii U'
    });
    expect(parseRequestedGame('Nintendo Land Wii U')).toMatchObject({
      title: 'Nintendo Land',
      platform: 'Nintendo Wii U'
    });
    expect(parseRequestedGame('007 on gba')).toMatchObject({
      title: '007',
      platform: 'Nintendo Game Boy Advance'
    });
    expect(parseRequestedGame('Demon Attack from 2600')).toMatchObject({
      title: 'Demon Attack',
      platform: 'Atari 2600'
    });
    expect(parseRequestedGame('Demon Attack from Atari 2600')).toMatchObject({
      title: 'Demon Attack',
      platform: 'Atari 2600'
    });
    expect(parseRequestedGame('Demon Attack on 2600')).toMatchObject({
      title: 'Demon Attack',
      platform: 'Atari 2600'
    });
    expect(parseRequestedGame('show me a game from 1982')).toMatchObject({
      platform: null
    });
    expect(parseRequestedGame('007')).toMatchObject({
      platform: null
    });
    expect(parseRequestedGame('play pac-man')).toMatchObject({
      platform: null
    });
    expect(parseRequestedGame('Demon Attack for me, please.')).toMatchObject({
      title: 'Demon Attack',
      platform: null
    });
    expect(parseRequestedGame('Ms. Pac-Man arcade. Come on, come on, come on. Come on, man. Hey, Zach.')).toMatchObject({
      title: 'Ms. Pac-Man',
      platform: 'Arcade MAME'
    });
  });

  it('recognizes clear original arcade Pac-Man follow-ups', () => {
    const pending = {
      requestedTitle: 'Pac-Man arcade',
      candidates: [
        { id: 'jr', title: 'Jr. Pac-Man', platform: 'Arcade MAME' },
        { id: 'ms', title: 'Ms. Pac-Man', platform: 'Arcade MAME' }
      ],
      originalCandidates: [
        { id: 'jr', title: 'Jr. Pac-Man', platform: 'Arcade MAME' },
        { id: 'ms', title: 'Ms. Pac-Man', platform: 'Arcade MAME' }
      ]
    };

    expect(shouldResolveCanonicalPacManArcade('Pac-Man arcade the original version 1980', null, pending)).toBe(true);
    expect(shouldResolveCanonicalPacManArcade('Yes the classic version of Pac-Man', null, null, 'Pac-Man', [])).toBe(true);
    expect(shouldResolveCanonicalPacManArcade('Ms. Pac-Man arcade', null, pending)).toBe(false);
  });

  it('fast-paths conversational mood requests', () => {
    expect(extractGameName("I'm in the mood for Pac-Man")).toMatchObject({
      gameName: 'pac-man'
    });
  });

  it('normalizes Miss Pac-Man to the canonical Ms. Pac-Man title', async () => {
    await seedPlatformResolverFixture('http://platform-parser-mspacman.test');

    expect(parseRequestedGame('Miss Pac-Man arcade')).toMatchObject({
      title: 'Ms. Pac-Man',
      platform: 'Arcade MAME'
    });
    expect(parseRequestedGame('Miz Pacman arcade')).toMatchObject({
      title: 'Ms. Pac-Man',
      platform: 'Arcade MAME'
    });
  });

  it('recognizes Ms. Pac-Man arcade follow-ups without falling back to Pac-Man family choices', async () => {
    await seedPlatformResolverFixture('http://platform-parser-mspacman-followup.test');

    const pending = {
      requestedTitle: 'Miss Pac-Man',
      candidates: [
        { id: 'gb', title: 'Ms. Pac-Man', platform: 'Nintendo Game Boy' },
        { id: 'arcade', title: 'Ms. Pac-Man', platform: 'Arcade MAME' }
      ],
      originalCandidates: [
        { id: 'gb', title: 'Ms. Pac-Man', platform: 'Nintendo Game Boy' },
        { id: 'arcade', title: 'Ms. Pac-Man', platform: 'Arcade MAME' }
      ]
    };

    expect(getCanonicalPacManVariantArcade('The arcade version', null, pending)).toBe('ms');
    expect(getCanonicalPacManVariantArcade('Miss Pac-Man arcade', null, pending)).toBe('ms');
    expect(getCanonicalPacManVariantArcade('Large Miss Pac-Man arcade', null, pending)).toBe('ms');
    expect(extractGameName('Lots Miss Pacman arcade')).toMatchObject({
      gameName: 'Ms. Pac-Man',
      platformHint: 'Arcade MAME'
    });
  });

  it('detects unclear library count questions without treating them as launches', () => {
    expect(looksLikeLibraryCountQuestion('how many simple minds we have')).toBe(true);
    expect(extractLibraryQuestionSubject('how many simple minds we have')).toBe('simple minds');
    expect(looksLikeLibraryCountQuestion('how many Simpsons games')).toBe(true);
    expect(extractLibraryQuestionSubject('how many Simpsons games')).toBe('Simpsons');
    expect(looksLikeLibraryCountQuestion('How many Sega games?')).toBe(true);
    expect(extractLibraryQuestionSubject('How many Sega games?')).toBe('Sega');
    expect(extractLibraryQuestionSubject('How many Atari games do we have in this uh game library')).toBe('Atari');
    expect(looksLikeLibraryCountQuestion('How many football games do you have')).toBe(true);
    expect(extractLibraryQuestionSubject('How many football games do you have')).toBe('football');
    expect(extractLibraryQuestionSubject('How many Super Mario Brothers do we have what games do we have')).toBe('Super Mario Brothers');
    expect(selectLaunchboxToolsForMessage('how many simple minds we have').toolDefinitions.some((tool) => tool.name === 'launch_game')).toBe(false);
  });

  it('asks for clarification on likely speech-transcribed library subjects', () => {
    expect(resolveLikelyLibrarySubject('simple minds')).toMatchObject({
      type: 'title',
      canonical: 'The Simpsons',
      requiresClarification: true
    });
  });

  it('builds conversational library count replies', () => {
    const reply = buildLibraryCountReply(
      { type: 'title', canonical: 'The Simpsons' },
      {
        total: 2,
        games: [
          { title: 'The Simpsons', platform: 'Arcade MAME' },
          { title: 'The Simpsons: Bart vs. the Space Mutants', platform: 'Nintendo Entertainment System' }
        ]
      }
    );

    expect(reply).toContain('We have 2 The Simpsons matches');
    expect(reply).toContain('Arcade MAME');
    expect(reply).toContain('Nintendo Entertainment System');
  });

  it('counts spoken Sega 32 platform questions by the canonical Sega 32X platform', async () => {
    const app = createLoRaRouteTestApp('http://platform-count-sega32.test');
    const { gameRequests } = installPlatformCountFetchMock();
    const deviceId = 'sega32-count-test';
    await sessionStore.clear(deviceId);

    const res = await request(app)
      .post('/api/launchbox/chat')
      .set('x-device-id', deviceId)
      .send({ message: 'How many Sega 32 games do we have?' });

    const countRequest = gameRequests.find((url) => url.searchParams.get('platform') === 'Sega 32X');
    expect(res.status).toBe(200);
    expect(res.body.rounds).toBe(0);
    expect(res.body.response).toContain('We have 35 Sega 32X games');
    expect(res.body.response).toContain('NBA Jam Tournament Edition');
    expect(countRequest).toBeDefined();
    expect(countRequest.searchParams.get('search')).toBeNull();
  });

  it('counts 32x shorthand by the same canonical Sega 32X platform', async () => {
    const app = createLoRaRouteTestApp('http://platform-count-32x.test');
    const { gameRequests } = installPlatformCountFetchMock();
    const deviceId = 'thirty-two-x-count-test';
    await sessionStore.clear(deviceId);

    const res = await request(app)
      .post('/api/launchbox/chat')
      .set('x-device-id', deviceId)
      .send({ message: 'how many 32x games' });

    const countRequest = gameRequests.find((url) => url.searchParams.get('platform') === 'Sega 32X');
    expect(res.status).toBe(200);
    expect(res.body.rounds).toBe(0);
    expect(res.body.response).toContain('We have 35 Sega 32X games');
    expect(countRequest).toBeDefined();
    expect(countRequest.searchParams.get('search')).toBeNull();
  });

  it('lists Sega platform candidates instead of guessing a broad family count', async () => {
    const app = createLoRaRouteTestApp('http://platform-count-sega-family.test');
    const { gameRequests } = installPlatformCountFetchMock();
    const deviceId = 'sega-family-count-test';
    await sessionStore.clear(deviceId);

    const res = await request(app)
      .post('/api/launchbox/chat')
      .set('x-device-id', deviceId)
      .send({ message: 'How many Sega games do we have?' });

    expect(res.status).toBe(200);
    expect(res.body.rounds).toBe(0);
    expect(res.body.response).toBe('Which system did you mean: Sega 32X, Sega Naomi, Sega Saturn, Sega Genesis, Sega Dreamcast, or Sega Master System?');
    expect(gameRequests).toHaveLength(0);
  });

  it('resolves a Sega platform count clarification through the shared resolver', async () => {
    const app = createLoRaRouteTestApp('http://platform-count-genesis-followup.test');
    const { gameRequests } = installPlatformCountFetchMock();
    const deviceId = 'sega-genesis-followup-test';
    await sessionStore.clear(deviceId);

    const first = await request(app)
      .post('/api/launchbox/chat')
      .set('x-device-id', deviceId)
      .send({ message: 'How many Sega games?' });
    const second = await request(app)
      .post('/api/launchbox/chat')
      .set('x-device-id', deviceId)
      .send({ message: 'Genesis' });

    const genesisRequest = gameRequests.find((url) => url.searchParams.get('platform') === 'Sega Genesis');
    expect(first.body.response).toBe('Which system did you mean: Sega 32X, Sega Naomi, Sega Saturn, Sega Genesis, Sega Dreamcast, or Sega Master System?');
    expect(second.status).toBe(200);
    expect(second.body.rounds).toBe(0);
    expect(second.body.response).toContain('We have 12 Sega Genesis games');
    expect(second.body.response).toContain('Sonic the Hedgehog');
    expect(genesisRequest).toBeDefined();
    expect(genesisRequest.searchParams.get('search')).toBeNull();
  });

  it('counts Mega Drive questions through the backend alias contract', async () => {
    const app = createLoRaRouteTestApp('http://platform-count-megadrive.test');
    const { gameRequests } = installPlatformCountFetchMock();
    const deviceId = 'mega-drive-count-test';
    await sessionStore.clear(deviceId);

    const res = await request(app)
      .post('/api/launchbox/chat')
      .set('x-device-id', deviceId)
      .send({ message: 'how many mega drive games' });

    const genesisRequest = gameRequests.find((url) => url.searchParams.get('platform') === 'Sega Genesis');
    expect(res.status).toBe(200);
    expect(res.body.rounds).toBe(0);
    expect(res.body.response).toContain('We have 12 Sega Genesis games');
    expect(genesisRequest).toBeDefined();
    expect(genesisRequest.searchParams.get('search')).toBeNull();
  });

  it('counts PSX questions through the backend alias contract', async () => {
    const app = createLoRaRouteTestApp('http://platform-count-psx.test');
    const { gameRequests } = installPlatformCountFetchMock();
    const deviceId = 'psx-count-test';
    await sessionStore.clear(deviceId);

    const res = await request(app)
      .post('/api/launchbox/chat')
      .set('x-device-id', deviceId)
      .send({ message: 'how many psx games' });

    const playstationRequest = gameRequests.find((url) => url.searchParams.get('platform') === 'Sony Playstation');
    expect(res.status).toBe(200);
    expect(res.body.rounds).toBe(0);
    expect(res.body.response).toContain('We have 4 Sony Playstation games');
    expect(playstationRequest).toBeDefined();
    expect(playstationRequest.searchParams.get('search')).toBeNull();
  });

  it('counts Atari as a platform family without AI fallback', async () => {
    const app = createLoRaRouteTestApp('http://platform-count-atari-family.test');
    const { gameRequests } = installPlatformCountFetchMock();
    const deviceId = 'atari-family-count-test';
    await sessionStore.clear(deviceId);

    const resolved = resolveLikelyLibrarySubject('Atari', platformCountMetadata);
    expect(resolved).toMatchObject({
      type: 'platform_family',
      canonical: 'Atari',
      candidates: ['Atari 2600', 'Atari 7800']
    });

    const res = await request(app)
      .post('/api/launchbox/chat')
      .set('x-device-id', deviceId)
      .send({ message: 'How many Atari games do we have in this uh game library' });

    const atari2600Request = gameRequests.find((url) => url.searchParams.get('platform') === 'Atari 2600');
    const atari7800Request = gameRequests.find((url) => url.searchParams.get('platform') === 'Atari 7800');
    expect(res.status).toBe(200);
    expect(res.body.rounds).toBe(0);
    expect(res.body.game_launched).toBe(false);
    expect(res.body.response).toContain('We have 583 Atari games');
    expect(res.body.response).toContain('Atari 2600 (558)');
    expect(res.body.response).toContain('Atari 7800 (25)');
    expect(atari2600Request).toBeDefined();
    expect(atari7800Request).toBeDefined();
    expect(gameRequests.some((url) => url.searchParams.get('search') === 'Atari')).toBe(false);
  });

  it('treats spoken tar count questions as Atari instead of title search', async () => {
    const app = createLoRaRouteTestApp('http://platform-count-tar-atari.test');
    const { gameRequests } = installPlatformCountFetchMock();
    const deviceId = 'tar-atari-count-test';
    await sessionStore.clear(deviceId);

    const res = await request(app)
      .post('/api/launchbox/chat')
      .set('x-device-id', deviceId)
      .send({ message: 'How many tar games do we have' });

    expect(res.status).toBe(200);
    expect(res.body.rounds).toBe(0);
    expect(res.body.game_launched).toBe(false);
    expect(res.body.response).toContain('I heard that as Atari');
    expect(res.body.response).toContain('We have 583 Atari games');
    expect(gameRequests.some((url) => url.searchParams.get('search') === 'tar')).toBe(false);
  });

  it('keeps Pac-Man library counts on the title search path', async () => {
    const app = createLoRaRouteTestApp('http://platform-count-pacman.test');
    const { gameRequests } = installPlatformCountFetchMock();
    const deviceId = 'pacman-title-count-test';
    await sessionStore.clear(deviceId);

    const res = await request(app)
      .post('/api/launchbox/chat')
      .set('x-device-id', deviceId)
      .send({ message: 'How many Pac-Man games do we have?' });

    const titleRequest = gameRequests.find((url) => url.searchParams.get('search') === 'Pac-Man');
    expect(res.status).toBe(200);
    expect(res.body.rounds).toBe(0);
    expect(res.body.response).toContain('We have 3 Pac-Man matches');
    expect(titleRequest).toBeDefined();
    expect(titleRequest.searchParams.get('platform')).toBeNull();
  });

  it('keeps Pac-Man sticky for unavailable Genesis and Atari follow-up launches', async () => {
    const app = createLoRaRouteTestApp('http://pacman-contextual-launch.test');
    const { calls } = installPacManContextualLaunchFetchMock();
    const deviceId = 'pacman-contextual-launch-test';
    await sessionStore.clear(deviceId);

    const count = await request(app)
      .post('/api/launchbox/chat')
      .set('x-device-id', deviceId)
      .send({ message: 'How many versions of Pac-Man do we have' });

    const genesis = await request(app)
      .post('/api/launchbox/chat')
      .set('x-device-id', deviceId)
      .send({ message: 'Play the Genesis version of Pac-Man' });

    const atari = await request(app)
      .post('/api/launchbox/chat')
      .set('x-device-id', deviceId)
      .send({ message: 'Play the Atari version' });

    const literalAtariSearch = calls.find(call =>
      call.path === '/api/launchbox/games' &&
      call.searchParams.get('search') === 'the Atari version'
    );
    const genesisSearch = calls.find(call =>
      call.path === '/api/launchbox/games' &&
      call.searchParams.get('search') === 'Pac-Man' &&
      call.searchParams.get('platform') === 'Sega Genesis'
    );
    const launchCall = calls.find(call => call.path === '/api/launchbox/launch/pac-atari2600');

    expect(count.status).toBe(200);
    expect(count.body.response).toContain('We have 137 Pac-Man matches');
    expect(genesis.status).toBe(200);
    expect(genesis.body.game_launched).toBe(false);
    expect(genesis.body.response).toContain("I don't see Pac-Man on Sega Genesis");
    expect(genesis.body.response).toContain('Atari 2600');
    expect(atari.status).toBe(200);
    expect(atari.body.game_launched).toBe(true);
    expect(atari.body.response).toContain('Launching Pac-Man');
    expect(atari.body.response).toContain('Atari 2600');
    expect(genesisSearch).toBeDefined();
    expect(literalAtariSearch).toBeUndefined();
    expect(launchCall).toBeDefined();
  });

  it('keeps unknown library count subjects graceful', async () => {
    const app = createLoRaRouteTestApp('http://platform-count-unknown.test');
    const { gameRequests } = installPlatformCountFetchMock();
    const deviceId = 'unknown-title-count-test';
    await sessionStore.clear(deviceId);

    const res = await request(app)
      .post('/api/launchbox/chat')
      .set('x-device-id', deviceId)
      .send({ message: 'How many blernsball games do we have?' });

    const unknownRequest = gameRequests.find((url) => url.searchParams.get('search') === 'blernsball');
    expect(res.status).toBe(200);
    expect(res.body.rounds).toBe(0);
    expect(res.body.response).toBe('I could not find any games matching blernsball. What exact game or series should I check?');
    expect(unknownRequest).toBeDefined();
    expect(unknownRequest.searchParams.get('platform')).toBeNull();
  });

  it('normalizes spoken Super Mario Brothers library questions to the library title', () => {
    expect(resolveLikelyLibrarySubject('Super Mario Brothers')).toMatchObject({
      type: 'title',
      canonical: 'Super Mario Bros.',
      requiresClarification: false
    });
    expect(normalizeBrowseTitleAlias('Super Mario Brothers')).toBe('Super Mario Bros.');

    const reply = buildLibraryCountReply(
      { type: 'title', canonical: 'Super Mario Bros.' },
      {
        total: 3,
        games: [
          { title: 'Super Mario Bros.', platform: 'Nintendo Entertainment System' },
          { title: 'Super Mario Bros. 2', platform: 'Nintendo Entertainment System' },
          { title: 'Classic NES Series: Super Mario Bros.', platform: 'Nintendo Game Boy Advance' }
        ]
      }
    );

    expect(reply).toContain('We have 3 Super Mario Bros. matches');
    expect(reply).toContain('A few I see are Super Mario Bros. 2');
  });

  it('normalizes spoken Tecmo Bowl variants to the library title', () => {
    expect(normalizeBrowseTitleAlias('Techno Bowl')).toBe('Tecmo Bowl');
    expect(normalizeBrowseTitleAlias('Technoble')).toBe('Tecmo Bowl');
    expect(normalizeBrowseTitleAlias('Techno Bowl arcade')).toBe('Tecmo Bowl');
  });

  it('persists pending browse context inside the existing session payload column', () => {
    const pendingBrowse = {
      state: LORA_CONVERSATION_STATES.BROWSING,
      subject: 'football',
      candidates: [{ id: 'tecmo-bowl', title: 'Tecmo Bowl', platform: 'Nintendo Entertainment System' }],
      originalCandidates: [{ id: 'tecmo-bowl', title: 'Tecmo Bowl', platform: 'Nintendo Entertainment System' }],
      createdAt: 123
    };

    const packed = __packLoRaSessionForPersistence({
      chatState: 'IDLE',
      pendingLaunch: null,
      pendingLibraryBrowse: pendingBrowse,
      lastCandidates: pendingBrowse.candidates,
      lastTitle: 'football',
      lastPlatform: null,
      loraConversationState: LORA_CONVERSATION_STATES.BROWSING
    });
    const hydrated = __hydrateLoRaSessionFromPersistence({
      chat_state: 'IDLE',
      history: [],
      pending_launch: packed,
      last_launched: null,
      active_player: null
    });

    expect(packed.__type).toBe('aa_lora_session_v1');
    expect(hydrated.pendingLibraryBrowse).toMatchObject({ subject: 'football' });
    expect(hydrated.lastCandidates).toHaveLength(1);
    expect(hydrated.lastTitle).toBe('football');
    expect(hydrated.loraConversationState).toBe(LORA_CONVERSATION_STATES.BROWSING);
  });

  it('hydrates legacy pendingLaunch-only session rows', () => {
    const legacyPendingLaunch = {
      requestedTitle: 'Galaga',
      candidates: [{ id: 'galaga', title: 'Galaga', platform: 'Arcade MAME' }],
      platformHint: 'Arcade MAME',
      state: LORA_CONVERSATION_STATES.AWAITING_CONFIRMATION
    };

    const hydrated = __hydrateLoRaSessionFromPersistence({
      chat_state: 'PENDING_SELECTION',
      history: [],
      pending_launch: legacyPendingLaunch,
      last_launched: null,
      active_player: null
    });

    expect(hydrated.pendingLaunch).toBe(legacyPendingLaunch);
    expect(hydrated.pendingLibraryBrowse).toBeNull();
    expect(hydrated.pendingLibraryQuestion).toBeNull();
    expect(hydrated.lastCandidates).toHaveLength(1);
    expect(hydrated.lastTitle).toBe('Galaga');
    expect(hydrated.lastPlatform).toBe('Arcade MAME');
    expect(hydrated.loraConversationState).toBe(LORA_CONVERSATION_STATES.AWAITING_CONFIRMATION);
  });

  it('rehydrates active pending launch choices even when the chat_state column is stale', () => {
    const pendingLaunch = {
      requestedTitle: 'Ratchet & Clank',
      candidates: [
        { id: 'ps3-ratchet-clank-nexus', title: 'Ratchet & Clank: Nexus', platform: 'Sony Playstation 3' },
        { id: 'ps3-ratchet-clank-trilogy', title: 'The Ratchet & Clank Trilogy', platform: 'Sony Playstation 3' }
      ],
      originalCandidates: [
        { id: 'ps3-ratchet-clank-nexus', title: 'Ratchet & Clank: Nexus', platform: 'Sony Playstation 3' },
        { id: 'ps3-ratchet-clank-trilogy', title: 'The Ratchet & Clank Trilogy', platform: 'Sony Playstation 3' }
      ],
      platformHint: 'Sony Playstation 3',
      state: LORA_CONVERSATION_STATES.ASKING_TITLE_VARIANT
    };

    const packed = __packLoRaSessionForPersistence({
      chatState: SessionState.PENDING_SELECTION,
      pendingLaunch,
      lastCandidates: pendingLaunch.candidates,
      lastTitle: 'Ratchet & Clank',
      lastPlatform: 'Sony Playstation 3',
      loraConversationState: LORA_CONVERSATION_STATES.ASKING_TITLE_VARIANT
    });
    const hydrated = __hydrateLoRaSessionFromPersistence({
      chat_state: SessionState.IDLE,
      history: [],
      pending_launch: packed,
      last_launched: null,
      active_player: null
    });

    expect(hydrated.chatState).toBe(SessionState.PENDING_SELECTION);
    expect(hydrated.pendingLaunch).toMatchObject({ requestedTitle: 'Ratchet & Clank' });
    expect(hydrated.lastCandidates).toHaveLength(2);
    expect(hydrated.lastPlatform).toBe('Sony Playstation 3');
  });

  it('keeps broad franchise browse questions separate from launch requests', () => {
    const question = 'What games do you have with Sonic in them';

    expect(looksLikeLibraryBrowseQuestion(question)).toBe(true);
    expect(extractLibraryBrowseSubject(question)).toBe('Sonic');
    expect(selectLaunchboxToolsForMessage(question).toolDefinitions.some((tool) => tool.name === 'launch_game')).toBe(false);
  });

  it('uses the shared browse list for fresh library and launch-tool exclusion checks', () => {
    expect(looksLikeFreshLibraryQuery('List arcade games')).toBe(true);
    expect(selectLaunchboxToolsForMessage('List football games').toolDefinitions.some((tool) => tool.name === 'launch_game')).toBe(false);
  });

  it('detects platform and generic browse requests without treating them as titles', () => {
    expect(detectPlatformBrowseIntent('I want to launch arcade games', platformCountMetadata)).toMatchObject({
      type: 'platform_browse',
      platform: 'Arcade MAME'
    });
    expect(detectPlatformBrowseIntent('play some MAME games', platformCountMetadata)).toMatchObject({
      platform: 'Arcade MAME'
    });
    expect(detectPlatformBrowseIntent('I would like to launch Galaga arcade version', platformCountMetadata)).toBeNull();

    expect(detectGeneralBrowseIntent('I want to play retro games')).toMatchObject({
      type: 'general_browse',
      label: 'retro games'
    });
    expect(isGenericBrowseTitle('games')).toBe(true);
    expect(isGenericBrowseTitle('arcade games')).toBe(false);
  });

  it('normalizes grouped resolver suggestions into backend-sourced candidates', () => {
    const grouped = [
      {
        platform: 'Arcade MAME',
        games: [
          { id: 'galaga-arcade', title: 'Galaga', year: 1981 },
          { id: 'galaga-arcade', title: 'Galaga', year: 1981 }
        ]
      },
      {
        platform: 'Atari 7800',
        games: [
          { id: 'galaga-atari', title: 'Galaga', platform: 'Atari 7800', year: 1984 }
        ]
      },
      { title: 'Invented Galaga', platform: 'Unknown' }
    ];

    expect(flattenResolveSuggestions(grouped)).toEqual([
      { id: 'galaga-arcade', title: 'Galaga', platform: 'Arcade MAME', year: 1981 },
      { id: 'galaga-atari', title: 'Galaga', platform: 'Atari 7800', year: 1984 }
    ]);
  });

  it('classifies only one launchable resolver candidate as a primary resolved candidate', () => {
    const galaga = { id: 'galaga-arcade', title: 'Galaga', platform: 'Arcade MAME', year: 1981 };

    expect(getPrimaryResolvedCandidate({ status: 'resolved', source: 'cache_exact', game: galaga })).toMatchObject({
      candidate: galaga,
      source: 'cache_exact',
      cameFromSingleCandidate: false
    });
    expect(getPrimaryResolvedCandidate({ candidates: [galaga] })).toMatchObject({
      candidate: galaga,
      cameFromSingleCandidate: true
    });
    expect(getPrimaryResolvedCandidate({ candidates: [galaga, { id: 'galaga-atari', title: 'Galaga', platform: 'Atari 7800' }] })).toBeNull();
  });

  it('keeps voice auto-launch gated to safe title/platform matches', () => {
    const galaga = { id: 'galaga-arcade', title: 'Galaga', platform: 'Arcade MAME', year: 1981 };

    expect(candidateMatchesExplicitHints(galaga, 'Arcade MAME', 1981)).toBe(true);
    expect(candidateMatchesExplicitHints(galaga, 'Atari 7800', 1981)).toBe(false);
    expect(shouldAutoLaunchResolvedCandidate({
      candidate: galaga,
      requestedTitle: 'Galaga',
      platformHint: 'Arcade MAME',
      isVoiceInput: true,
      cameFromSingleCandidate: true
    })).toBe(true);
    expect(shouldAutoLaunchResolvedCandidate({
      candidate: { ...galaga, title: 'Retro Cave Flyer', platform: 'Sony PSP Minis' },
      requestedTitle: 'retro games',
      isVoiceInput: true,
      source: 'cache_fuzzy_score_leader',
      confidence: 0.99,
      cameFromSingleCandidate: true
    })).toBe(false);
    expect(shouldAutoLaunchResolvedCandidate({
      candidate: galaga,
      requestedTitle: 'Gálaga maybe',
      isVoiceInput: true,
      confidence: 0.5,
      cameFromSingleCandidate: true
    })).toBe(false);
    expect(shouldAutoLaunchResolvedCandidate({
      candidate: { id: 'atari2600-demon-attack', title: 'Demon Attack', platform: 'Atari 2600', year: 1982 },
      requestedTitle: 'daemon attack',
      source: 'cache_fuzzy',
      confidence: 0.95,
      platformHint: 'Atari 2600',
      isVoiceInput: true,
      cameFromSingleCandidate: false
    })).toBe(true);
    expect(shouldAutoLaunchResolvedCandidate({
      candidate: { id: 'atari2600-demon-attack', title: 'Demon Attack', platform: 'Atari 2600', year: 1982 },
      requestedTitle: 'daemon attack',
      source: 'cache_fuzzy',
      confidence: 0.81,
      platformHint: 'Atari 2600',
      isVoiceInput: true,
      cameFromSingleCandidate: false
    })).toBe(false);
  });

  it.each([
    'launch Demon Attack from 2600',
    'launch Demon Attack from Atari 2600',
    'play Demon Attack on 2600'
  ])('auto-launches Atari 2600 shorthand after canonical platform filtering: %s', async (message) => {
    const app = createLoRaRouteTestApp();
    const deviceId = `demon-attack-${message.replace(/\W+/g, '-').toLowerCase()}`;
    const { calls } = installAtari2600DemonAttackFetchMock({ confidence: 0.952 });
    await sessionStore.clear(deviceId);

    const res = await request(app)
      .post('/api/launchbox/chat')
      .set('x-device-id', deviceId)
      .set('x-input-source', 'voice')
      .send({ message });

    expect(res.status).toBe(200);
    expect(res.body.game_launched).toBe(true);
    expect(res.body.response).toContain('Launching Demon Attack');
    expect(calls.some(call => (
      call.path === '/api/launchbox/games' &&
      new URL(`http://x${call.search}`).searchParams.get('search') === 'Demon Attack' &&
      new URL(`http://x${call.search}`).searchParams.get('platform') === 'Atari 2600'
    ))).toBe(true);
    expect(calls.some(call => call.path === '/api/launchbox/launch/atari2600-demon-attack')).toBe(true);
  });

  it('strips polite voice filler before resolving a direct Demon Attack launch', async () => {
    const app = createLoRaRouteTestApp();
    const deviceId = 'demon-attack-polite-filler-test';
    const { calls } = installAmbiguousDemonAttackFetchMock({ resolveExact: true });
    await sessionStore.clear(deviceId);

    const res = await request(app)
      .post('/api/launchbox/chat')
      .set('x-device-id', deviceId)
      .set('x-input-source', 'voice')
      .send({ message: 'Launch demon attack for me, please.' });

    expect(res.status).toBe(200);
    expect(res.body.game_launched).toBe(true);
    expect(res.body.response).toContain('Launching Demon Attack');
    expect(calls.some(call => call.path === '/api/launchbox/resolve' && String(call.body?.title || '').toLowerCase() === 'demon attack')).toBe(true);
    expect(calls.some(call => /for me/i.test(String(call.body?.title || '')))).toBe(false);
    expect(calls.some(call => call.path === '/api/launchbox/launch/atari2600-demon-attack')).toBe(true);
  });

  it('treats platform-plus-title browse wording as a pending Demon Attack clarification', async () => {
    const app = createLoRaRouteTestApp();
    const deviceId = 'demon-attack-pending-platform-title-test';
    const { calls } = installAmbiguousDemonAttackFetchMock();
    await sessionStore.clear(deviceId);

    const first = await request(app)
      .post('/api/launchbox/chat')
      .set('x-device-id', deviceId)
      .set('x-input-source', 'voice')
      .send({ message: 'Launch demon attack' });

    expect(first.status).toBe(200);
    expect(first.body.game_launched).toBe(false);
    expect(first.body.response).toContain('Atari 2600');

    const followup = await request(app)
      .post('/api/launchbox/chat')
      .set('x-device-id', deviceId)
      .set('x-input-source', 'voice')
      .send({ message: 'Atari 2600, do you have an attack?' });

    expect(followup.status).toBe(200);
    expect(followup.body.game_launched).toBe(true);
    expect(followup.body.response).toContain('Launching Demon Attack');
    expect(calls.some(call => call.path === '/api/launchbox/launch/atari2600-demon-attack')).toBe(true);
  });

  it('launches Ms. Pac-Man Arcade while ignoring trailing voice chatter', async () => {
    const app = createLoRaRouteTestApp();
    const deviceId = 'ms-pacman-arcade-side-chatter-test';
    const { calls } = installMsPacManArcadeFetchMock();
    await sessionStore.clear(deviceId);

    const res = await request(app)
      .post('/api/launchbox/chat')
      .set('x-device-id', deviceId)
      .set('x-input-source', 'voice')
      .send({ message: 'Launch Ms. Pac-Man Arcade. Come on, come on, come on. Come on, man. Hey, Zach.' });

    expect(res.status).toBe(200);
    expect(res.body.game_launched).toBe(true);
    expect(res.body.response).toContain('Launching Ms. Pac-Man');
    expect(calls.some(call => (
      call.path === '/api/launchbox/resolve' &&
      call.body?.title === 'Ms. Pac-Man' &&
      call.body?.platform === 'Arcade MAME'
    ))).toBe(true);
    expect(calls.some(call => call.path === '/api/launchbox/launch/arcade-ms-pac-man')).toBe(true);
  });

  it('launches the only GameCube F-Zero candidate instead of asking SNES versus GameCube', async () => {
    const app = createLoRaRouteTestApp();
    const deviceId = 'fzero-gamecube-platform-filter-test';
    const { calls } = installFZeroGameCubeFetchMock();
    await sessionStore.clear(deviceId);

    const res = await request(app)
      .post('/api/launchbox/chat')
      .set('x-device-id', deviceId)
      .set('x-input-source', 'voice')
      .send({ message: 'Launch F-Zero GameCube.' });

    expect(res.status).toBe(200);
    expect(res.body.game_launched).toBe(true);
    expect(res.body.response).toContain('F-Zero GX');
    expect(res.body.response).not.toContain('Reply with the number');
    expect(calls.some(call => (
      call.path === '/api/launchbox/resolve' &&
      String(call.body?.title || '').toLowerCase() === 'f-zero' &&
      call.body?.platform === 'Nintendo GameCube'
    ))).toBe(true);
    expect(calls.some(call => call.path === '/api/launchbox/launch/gamecube-f-zero-gx')).toBe(true);
  });

  it.each([
    {
      message: 'Launch Tekken 6 PSP',
      title: 'Tekken 6',
      platform: 'Sony PSP',
      launchPath: '/api/launchbox/launch/psp-tekken-6',
      expectedReply: 'Tekken 6'
    },
    {
      message: 'Launch God of War PlayStation Portable',
      title: 'God of War',
      platform: 'Sony PSP',
      launchPath: '/api/launchbox/launch/psp-god-of-war-ghost-of-sparta',
      expectedReply: 'God of War'
    },
    {
      message: 'Launch History Ice Road Truckers PSP Minis',
      title: 'History Ice Road Truckers',
      platform: 'Sony PSP Minis',
      launchPath: '/api/launchbox/launch/psp-minis-ice-road-truckers',
      expectedReply: 'History: Ice Road Truckers'
    }
  ])('launches PSP platform-scoped request: $message', async ({ message, title, platform, launchPath, expectedReply }) => {
    const app = createLoRaRouteTestApp();
    const deviceId = `psp-platform-${message.replace(/\W+/g, '-').toLowerCase()}`;
    const { calls } = installPspPlatformFetchMock();
    await sessionStore.clear(deviceId);

    const res = await request(app)
      .post('/api/launchbox/chat')
      .set('x-device-id', deviceId)
      .set('x-input-source', 'voice')
      .send({ message });

    expect(res.status).toBe(200);
    expect(res.body.game_launched).toBe(true);
    expect(res.body.response).toContain(expectedReply);
    expect(res.body.response).not.toContain('Reply with the number');
    expect(calls.some(call => (
      call.path === '/api/launchbox/resolve' &&
      String(call.body?.title || '').toLowerCase() === title.toLowerCase() &&
      call.body?.platform === platform
    ))).toBe(true);
    expect(calls.some(call => call.path === launchPath)).toBe(true);
  });

  it.each([
    {
      message: 'Launch Burnout 3 PS2',
      title: 'Burnout 3',
      launchPath: '/api/launchbox/launch/ps2-burnout-3-takedown',
      expectedReply: 'Burnout 3: Takedown'
    },
    {
      message: 'Play ICO on PS2',
      title: 'ICO',
      launchPath: '/api/launchbox/launch/ps2-ico',
      expectedReply: 'ICO'
    },
    {
      message: 'Launch Devil May Cry 3 PlayStation 2',
      title: 'Devil May Cry 3',
      launchPath: '/api/launchbox/launch/ps2-devil-may-cry-3',
      expectedReply: 'Devil May Cry 3'
    }
  ])('launches PS2 platform-scoped request through PCSX2 lane: $message', async ({ message, title, launchPath, expectedReply }) => {
    const app = createLoRaRouteTestApp();
    const deviceId = `ps2-platform-${message.replace(/\W+/g, '-').toLowerCase()}`;
    const { calls } = installPs2PlatformFetchMock();
    await sessionStore.clear(deviceId);

    const res = await request(app)
      .post('/api/launchbox/chat')
      .set('x-device-id', deviceId)
      .set('x-input-source', 'voice')
      .send({ message });

    expect(res.status).toBe(200);
    expect(res.body.game_launched).toBe(true);
    expect(res.body.response).toContain(expectedReply);
    expect(res.body.response).not.toContain('Reply with the number');
    expect(calls.some(call => (
      call.path === '/api/launchbox/resolve' &&
      String(call.body?.title || '').toLowerCase() === title.toLowerCase() &&
      call.body?.platform === 'Sony Playstation 2'
    ))).toBe(true);
    expect(calls.some(call => call.path === launchPath)).toBe(true);
  });

  it.each([
    'Launch Castlevania PS2',
    'Launch Castlevania PlayStation 2'
  ])('keeps ambiguous Castlevania requests inside the PS2 lane: %s', async (message) => {
    const app = createLoRaRouteTestApp();
    const deviceId = `ps2-castlevania-${message.replace(/\W+/g, '-').toLowerCase()}`;
    const { calls } = installPs2PlatformFetchMock();
    await sessionStore.clear(deviceId);

    const res = await request(app)
      .post('/api/launchbox/chat')
      .set('x-device-id', deviceId)
      .set('x-input-source', 'voice')
      .send({ message });

    expect(res.status).toBe(200);
    expect(res.body.game_launched).toBe(false);
    expect(res.body.response).toContain('Castlevania: Curse of Darkness');
    expect(res.body.response).toContain('Castlevania: Lament of Innocence');
    expect(res.body.response).not.toContain('Nintendo Entertainment System');
    expect(res.body.response).not.toContain('Sony Playstation, 1997');
    expect(calls.some(call => (
      call.path === '/api/launchbox/resolve' &&
      String(call.body?.title || '').toLowerCase() === 'castlevania' &&
      call.body?.platform === 'Sony Playstation 2'
    ))).toBe(true);
    expect(calls.some(call => call.path.includes('/api/launchbox/launch/'))).toBe(false);
  });

  it.each([
    {
      message: 'Launch God of War III PS3',
      title: 'God of War III',
      launchPath: '/api/launchbox/launch/ps3-god-of-war-3',
      expectedReply: 'God of War III'
    },
    {
      message: 'Launch Gran Turismo 5 PlayStation 3',
      title: 'Gran Turismo 5',
      launchPath: '/api/launchbox/launch/ps3-gran-turismo-5',
      expectedReply: 'Gran Turismo 5'
    },
    {
      message: 'Play Mortal Kombat on PS3',
      title: 'Mortal Kombat',
      launchPath: '/api/launchbox/launch/ps3-mortal-kombat',
      expectedReply: 'Mortal Kombat'
    },
    {
      message: 'Launch Castlevania PS3',
      title: 'Castlevania',
      launchPath: '/api/launchbox/launch/ps3-castlevania-lords-of-shadow-2',
      expectedReply: 'Castlevania: Lords of Shadow 2'
    },
    {
      message: 'Launch The Last of Us Sony PlayStation 3',
      title: 'Last of Us',
      launchPath: '/api/launchbox/launch/ps3-the-last-of-us',
      expectedReply: 'The Last of Us'
    }
  ])('launches PS3 platform-scoped request through RPCS3 lane: $message', async ({ message, title, launchPath, expectedReply }) => {
    const app = createLoRaRouteTestApp();
    const deviceId = `ps3-platform-${message.replace(/\W+/g, '-').toLowerCase()}`;
    const { calls } = installPs3PlatformFetchMock();
    await sessionStore.clear(deviceId);

    const res = await request(app)
      .post('/api/launchbox/chat')
      .set('x-device-id', deviceId)
      .set('x-input-source', 'voice')
      .send({ message });

    expect(res.status).toBe(200);
    expect(res.body.game_launched).toBe(true);
    expect(res.body.response).toContain(expectedReply);
    expect(res.body.response).not.toContain('Reply with the number');
    expect(calls.some(call => (
      call.path === '/api/launchbox/resolve' &&
      String(call.body?.title || '').toLowerCase() === title.toLowerCase() &&
      call.body?.platform === 'Sony Playstation 3'
    ))).toBe(true);
    expect(calls.some(call => call.path === launchPath)).toBe(true);
    expect(calls.some(call => call.path === '/api/launchbox/launch/ps3-gun-time-crisis-4')).toBe(false);
  });

  it('does not bleed PS3 wording into PS3 Gun Games or other PlayStation-family lanes', async () => {
    const app = createLoRaRouteTestApp();
    const deviceId = 'ps3-platform-collision-test';
    const { calls } = installPs3PlatformFetchMock();
    await sessionStore.clear(deviceId);

    const res = await request(app)
      .post('/api/launchbox/chat')
      .set('x-device-id', deviceId)
      .set('x-input-source', 'voice')
      .send({ message: 'Launch Time Crisis 4 PS3' });

    expect(res.status).toBe(200);
    expect(calls.some(call => (
      call.path === '/api/launchbox/resolve' &&
      String(call.body?.title || '').toLowerCase() === 'time crisis 4' &&
      call.body?.platform === 'Sony Playstation 3'
    ))).toBe(true);
    expect(calls.some(call => call.path === '/api/launchbox/launch/ps3-gun-time-crisis-4')).toBe(false);
    expect(calls.some(call => call.path.includes('/api/launchbox/launch/ps1-'))).toBe(false);
    expect(calls.some(call => call.path.includes('/api/launchbox/launch/ps2-'))).toBe(false);
    expect(calls.some(call => call.path.includes('/api/launchbox/launch/psp-'))).toBe(false);
  });

  it('keeps Ratchet PS3 choices anchored during title-only follow-up', async () => {
    const app = createLoRaRouteTestApp();
    const deviceId = 'ps3-ratchet-pending-title-followup-test';
    const { calls } = installPs3PlatformFetchMock();
    await sessionStore.clear(deviceId);

    const first = await request(app)
      .post('/api/launchbox/chat')
      .set('x-device-id', deviceId)
      .set('x-input-source', 'voice')
      .send({ message: 'Launch Ratchet & Clank PS3.' });

    expect(first.status).toBe(200);
    expect(first.body.game_launched).toBe(false);
    expect(first.body.response).toContain('Ratchet & Clank: Nexus');
    expect(first.body.response).toContain('The Ratchet & Clank Trilogy');
    expect(calls.some(call => (
      call.path === '/api/launchbox/resolve' &&
      String(call.body?.title || '').toLowerCase().includes('ratchet') &&
      call.body?.platform === 'Sony Playstation 3'
    ))).toBe(true);

    const followup = await request(app)
      .post('/api/launchbox/chat')
      .set('x-device-id', deviceId)
      .set('x-input-source', 'voice')
      .send({ message: 'Ratchet and Clank.' });

    expect(followup.status).toBe(200);
    expect(followup.body.game_launched).toBe(false);
    expect(followup.body.response).toContain('Ratchet & Clank: Nexus');
    expect(followup.body.response).toContain('The Ratchet & Clank Trilogy');
    expect(followup.body.response).not.toContain('Which platform');
    expect(followup.body.response).not.toContain('Nintendo Entertainment System');
    expect(followup.body.response).not.toContain('Arcade MAME');
    expect(followup.body.response).not.toContain('Sega Genesis');
    expect(followup.body.response).not.toContain('PC Gun Games');
    expect(calls.some(call => (
      call.path === '/api/launchbox/resolve' &&
      String(call.body?.title || '').toLowerCase().includes('ratchet') &&
      call.body?.platform === 'Sony Playstation 3'
    ))).toBe(true);
    expect(calls.some(call => call.path.includes('/api/launchbox/launch/'))).toBe(false);
  });

  it('arms the named Ratchet PS3 candidate when LoRa asks to launch that one', () => {
    const { ratchetNexus, ratchetTrilogy } = installPs3PlatformFetchMock();
    const candidate = findLaunchConfirmationCandidateFromReply(
      'Ha, found it - you meant **The Ratchet & Clank Trilogy**! Want me to launch that one?',
      [ratchetNexus, ratchetTrilogy]
    );

    expect(candidate).toMatchObject({
      id: 'ps3-ratchet-clank-trilogy',
      title: 'The Ratchet & Clank Trilogy',
      platform: 'Sony Playstation 3'
    });
  });

  it('launches pending Ratchet PS3 candidate after yes-launch-it confirmation', async () => {
    const app = createLoRaRouteTestApp();
    const deviceId = 'ps3-ratchet-pronoun-confirmation-test';
    const { calls, ratchetNexus, ratchetTrilogy } = installPs3PlatformFetchMock();
    await sessionStore.clear(deviceId);
    const pendingLaunch = createCandidateEnvelope({
      candidates: [ratchetTrilogy],
      originalCandidates: [ratchetNexus, ratchetTrilogy],
      selectedCandidate: ratchetTrilogy,
      state: LORA_CONVERSATION_STATES.AWAITING_CONFIRMATION,
      source: 'assistant_launch_confirmation_prompt',
      originalUserText: 'The Ratchett Clinic Trilogy.',
      platformHint: 'Sony Playstation 3',
      requiresConfirmation: true,
      createdAt: Date.now()
    });
    await sessionStore.set(deviceId, {
      chatState: SessionState.PENDING_SELECTION,
      history: [],
      lastCandidates: [ratchetTrilogy],
      lastTitle: ratchetTrilogy.title,
      lastPlatform: ratchetTrilogy.platform,
      pendingLaunch,
      pendingLibraryBrowse: null,
      pendingLibraryQuestion: null,
      loraConversationState: LORA_CONVERSATION_STATES.AWAITING_CONFIRMATION,
      lastAccess: Date.now()
    });

    const res = await request(app)
      .post('/api/launchbox/chat')
      .set('x-device-id', deviceId)
      .set('x-input-source', 'voice')
      .send({ message: 'Yes, launch it, please.' });

    expect(res.status).toBe(200);
    expect(res.body.game_launched).toBe(true);
    expect(res.body.response).toContain('Launching The Ratchet & Clank Trilogy');
    expect(calls.some(call => call.path === '/api/launchbox/launch/ps3-ratchet-clank-trilogy')).toBe(true);
    expect(calls.some(call =>
      call.path === '/api/launchbox/resolve' &&
      String(call.body?.title || '').toLowerCase() === 'it'
    )).toBe(false);
  });

  it.each([
    {
      message: 'Launch Castlevania PS1',
      title: 'Castlevania',
      launchPath: '/api/launchbox/launch/ps1-castlevania-sotn',
      expectedReply: 'Castlevania: Symphony of the Night'
    },
    {
      message: 'Launch Tekken 3 PSX',
      title: 'Tekken 3',
      launchPath: '/api/launchbox/launch/ps1-tekken-3',
      expectedReply: 'Tekken 3'
    },
    {
      message: 'Play Tony Hawk 2 PlayStation 1',
      title: 'Tony Hawk 2',
      launchPath: '/api/launchbox/launch/ps1-tony-hawk-2',
      expectedReply: "Tony Hawk's Pro Skater 2"
    }
  ])('launches PS1 platform-scoped request through DuckStation lane: $message', async ({ message, title, launchPath, expectedReply }) => {
    const app = createLoRaRouteTestApp();
    const deviceId = `ps1-platform-${message.replace(/\W+/g, '-').toLowerCase()}`;
    const { calls } = installPs1PlatformFetchMock();
    await sessionStore.clear(deviceId);

    const res = await request(app)
      .post('/api/launchbox/chat')
      .set('x-device-id', deviceId)
      .set('x-input-source', 'voice')
      .send({ message });

    expect(res.status).toBe(200);
    expect(res.body.game_launched).toBe(true);
    expect(res.body.response).toContain(expectedReply);
    expect(res.body.response).not.toContain('Reply with the number');
    expect(calls.some(call => (
      call.path === '/api/launchbox/resolve' &&
      normalizeTitleForMatch(call.body?.title) === normalizeTitleForMatch(title) &&
      call.body?.platform === 'Sony Playstation'
    ))).toBe(true);
    expect(calls.some(call => call.path === launchPath)).toBe(true);
    expect(calls.some(call => call.path === '/api/launchbox/launch/psx-gun-time-crisis')).toBe(false);
  });

  it('keeps Metal Gear Solid routing inside the PS1 lane', async () => {
    const app = createLoRaRouteTestApp();
    const deviceId = 'ps1-metal-gear-disc-ambiguity-test';
    const { calls } = installPs1PlatformFetchMock();
    await sessionStore.clear(deviceId);

    const res = await request(app)
      .post('/api/launchbox/chat')
      .set('x-device-id', deviceId)
      .set('x-input-source', 'voice')
      .send({ message: 'Launch Metal Gear Solid Sony Playstation' });

    expect(res.status).toBe(200);
    expect(res.body.game_launched).toBe(true);
    expect(res.body.response).toContain('Metal Gear Solid');
    expect(res.body.response).not.toContain('Sony Playstation 2');
    expect(res.body.response).not.toContain('Sony Playstation 3');
    expect(res.body.response).not.toContain('PSX Gun Games');
    expect(calls.some(call => (
      call.path === '/api/launchbox/resolve' &&
      normalizeTitleForMatch(call.body?.title) === normalizeTitleForMatch('Metal Gear Solid') &&
      call.body?.platform === 'Sony Playstation'
    ))).toBe(true);
    expect(calls.some(call => call.path === '/api/launchbox/launch/ps1-metal-gear-solid-disc-1')).toBe(true);
    expect(calls.some(call => call.path === '/api/launchbox/launch/psx-gun-time-crisis')).toBe(false);
    expect(calls.some(call => call.path.includes('/api/launchbox/launch/ps2-'))).toBe(false);
    expect(calls.some(call => call.path.includes('/api/launchbox/launch/ps3-'))).toBe(false);
  });

  it('does not let explicit PS1 wording launch PSX Gun Games', async () => {
    const app = createLoRaRouteTestApp();
    const deviceId = 'ps1-time-crisis-gun-collision-test';
    const { calls } = installPs1PlatformFetchMock();
    await sessionStore.clear(deviceId);

    const res = await request(app)
      .post('/api/launchbox/chat')
      .set('x-device-id', deviceId)
      .set('x-input-source', 'voice')
      .send({ message: 'Launch Time Crisis PS1' });

    expect(res.status).toBe(200);
    expect(res.body.game_launched).toBe(false);
    expect(calls.some(call => (
      call.path === '/api/launchbox/resolve' &&
      normalizeTitleForMatch(call.body?.title) === normalizeTitleForMatch('Time Crisis') &&
      call.body?.platform === 'Sony Playstation'
    ))).toBe(true);
    expect(calls.some(call => call.path === '/api/launchbox/launch/psx-gun-time-crisis')).toBe(false);
  });

  it.each([
    {
      message: 'Launch Alien Isolation Pinball FX3',
      title: 'Alien Isolation',
      platform: 'Pinball FX3',
      launchPath: '/api/launchbox/launch/fx3-alien-isolation',
      expectedReply: 'Alien Isolation'
    },
    {
      message: 'Play The Walking Dead on FX3',
      title: 'Walking Dead',
      platform: 'Pinball FX3',
      launchPath: '/api/launchbox/launch/fx3-the-walking-dead',
      expectedReply: 'The Walking Dead'
    },
    {
      message: 'Launch Fish Tales FX3',
      title: 'Fish Tales',
      platform: 'Pinball FX3',
      launchPath: '/api/launchbox/launch/fx3-fish-tales',
      expectedReply: 'Fish Tales'
    },
    {
      message: 'Launch Andromeda Pinball FX2',
      title: 'Andromeda',
      platform: 'Pinball FX2',
      launchPath: '/api/launchbox/launch/fx2-andromeda',
      expectedReply: 'Andromeda'
    },
    {
      message: 'Launch Pasha Pinball FX2',
      title: 'Pasha',
      platform: 'Pinball FX2',
      launchPath: '/api/launchbox/launch/fx2-pasha',
      expectedReply: 'Pasha'
    }
  ])('launches Pinball FX platform-scoped table request: $message', async ({ message, title, platform, launchPath, expectedReply }) => {
    const app = createLoRaRouteTestApp();
    const deviceId = `pinball-fx-platform-${message.replace(/\W+/g, '-').toLowerCase()}`;
    const { calls } = installPinballLibraryFetchMock();
    await sessionStore.clear(deviceId);

    const res = await request(app)
      .post('/api/launchbox/chat')
      .set('x-device-id', deviceId)
      .set('x-input-source', 'voice')
      .send({ message });

    expect(res.status).toBe(200);
    expect(res.body.game_launched).toBe(true);
    expect(res.body.response).toContain(expectedReply);
    expect(res.body.response).not.toContain('Reply with the number');
    expect(calls.some(call => (
      call.path === '/api/launchbox/resolve' &&
      normalizeTitleForMatch(call.body?.title) === normalizeTitleForMatch(title) &&
      call.body?.platform === platform
    ))).toBe(true);
    expect(calls.some(call => call.path === launchPath)).toBe(true);
    expect(calls.some(call => call.path === '/api/launchbox/launch/future-pinball-decoy')).toBe(false);
    expect(calls.some(call => call.path === '/api/launchbox/launch/visual-pinball-decoy')).toBe(false);
    expect(calls.some(call => call.path === '/api/launchbox/launch/nes-pinball')).toBe(false);
    expect(calls.some(call => call.path === '/api/launchbox/launch/arcade-pinball-decoy')).toBe(false);
  });

  it('keeps bare Pinball FX ambiguity inside FX2 and FX3 choices', async () => {
    const app = createLoRaRouteTestApp();
    const deviceId = 'pinball-fx-bare-family-ambiguity-test';
    const { calls } = installPinballLibraryFetchMock();
    await sessionStore.clear(deviceId);

    const first = await request(app)
      .post('/api/launchbox/chat')
      .set('x-device-id', deviceId)
      .set('x-input-source', 'voice')
      .send({ message: 'Launch Portal Pinball FX' });

    expect(first.status).toBe(200);
    expect(first.body.game_launched).toBe(false);
    expect(first.body.response.toLowerCase()).toContain('portal');
    expect(first.body.response).toContain('Pinball FX3');
    expect(first.body.response).toContain('Pinball FX2');
    expect(first.body.response).not.toContain('Future Pinball');
    expect(first.body.response).not.toContain('Visual Pinball');
    expect(calls.some(call => (
      call.path === '/api/launchbox/resolve' &&
      normalizeTitleForMatch(call.body?.title) === 'portal'
    ))).toBe(true);
    expect(calls.some(call => call.path.includes('/api/launchbox/launch/'))).toBe(false);

    const followup = await request(app)
      .post('/api/launchbox/chat')
      .set('x-device-id', deviceId)
      .set('x-input-source', 'voice')
      .send({ message: 'FX2' });

    expect(followup.status).toBe(200);
    expect(followup.body.game_launched).toBe(true);
    expect(followup.body.response).toContain('Portal');
    expect(calls.some(call => call.path === '/api/launchbox/launch/fx2-portal')).toBe(true);
    expect(calls.some(call => call.path === '/api/launchbox/launch/fx3-portal')).toBe(false);
  });

  it.each([
    {
      message: 'Launch Sonic Adventure Dreamcast',
      title: 'Sonic Adventure',
      launchPath: '/api/launchbox/launch/dreamcast-sonic-adventure',
      expectedReply: 'Sonic Adventure'
    },
    {
      message: 'Launch Crazy Taxi DC',
      title: 'Crazy Taxi',
      launchPath: '/api/launchbox/launch/dreamcast-crazy-taxi',
      expectedReply: 'Crazy Taxi'
    },
    {
      message: 'Launch Soulcalibur Sega Dreamcast',
      title: 'Soulcalibur',
      launchPath: '/api/launchbox/launch/dreamcast-soul-calibur',
      expectedReply: 'Soul Calibur'
    },
    {
      message: 'Launch Ready to Rumble 2 Dreamcast',
      title: 'Ready 2 Rumble Boxing: Round 2',
      launchPath: '/api/launchbox/launch/dreamcast-ready-2-rumble-boxing-round-2',
      expectedReply: 'Ready 2 Rumble Boxing: Round 2'
    },
    {
      message: 'Launch Ready to Rumble Boxing Dreamcast',
      title: 'Ready 2 Rumble Boxing',
      launchPath: '/api/launchbox/launch/dreamcast-ready-2-rumble-boxing',
      expectedReply: 'Ready 2 Rumble Boxing'
    }
  ])('launches Dreamcast platform-scoped request through ReDream lane: $message', async ({ message, title, launchPath, expectedReply }) => {
    const app = createLoRaRouteTestApp();
    const deviceId = `dreamcast-platform-${message.replace(/\W+/g, '-').toLowerCase()}`;
    const { calls } = installDreamcastPlatformFetchMock();
    await sessionStore.clear(deviceId);

    const res = await request(app)
      .post('/api/launchbox/chat')
      .set('x-device-id', deviceId)
      .set('x-input-source', 'voice')
      .send({ message });

    expect(res.status).toBe(200);
    expect(res.body.game_launched).toBe(true);
    expect(res.body.response).toContain(expectedReply);
    expect(res.body.response).not.toContain('Reply with the number');
    expect(calls.some(call => (
      call.path === '/api/launchbox/resolve' &&
      String(call.body?.title || '').toLowerCase() === title.toLowerCase() &&
      call.body?.platform === 'Sega Dreamcast'
    ))).toBe(true);
    expect(calls.some(call => call.path === launchPath)).toBe(true);
  });

  it.each([
    {
      message: 'Launch Marvel vs Capcom 2 Naomi',
      title: 'Marvel vs Capcom 2',
      launchPath: '/api/launchbox/launch/naomi-marvel-vs-capcom-2',
      expectedReply: 'Marvel vs. Capcom 2: New Age of Heroes'
    },
    {
      message: 'Launch Marvel vs. Capcom 2 Sega Naomi',
      title: 'Marvel vs. Capcom 2',
      launchPath: '/api/launchbox/launch/naomi-marvel-vs-capcom-2',
      expectedReply: 'Marvel vs. Capcom 2: New Age of Heroes'
    },
    {
      message: 'Play Power Stone on Naomi',
      title: 'Power Stone',
      launchPath: '/api/launchbox/launch/naomi-power-stone',
      expectedReply: 'Power Stone'
    },
    {
      message: 'Launch Virtua Tennis Naomi',
      title: 'Virtua Tennis',
      launchPath: '/api/launchbox/launch/naomi-virtua-tennis',
      expectedReply: 'Virtua Tennis'
    },
    {
      message: 'Launch Crazy Taxi Naomi',
      title: 'Crazy Taxi',
      launchPath: '/api/launchbox/launch/naomi-crazy-taxi',
      expectedReply: 'Crazy Taxi'
    },
    {
      message: 'Launch Initial D Arcade Stage Ver 3 Naomi',
      title: 'Initial D Arcade Stage Ver 3',
      launchPath: '/api/launchbox/launch/naomi-initial-d-arcade-stage-ver-3',
      expectedReply: 'Initial D Arcade Stage Ver. 3'
    }
  ])('launches Naomi platform-scoped request through Sega Naomi lane: $message', async ({ message, title, launchPath, expectedReply }) => {
    const app = createLoRaRouteTestApp();
    const deviceId = `naomi-platform-${message.replace(/\W+/g, '-').toLowerCase()}`;
    const { calls } = installNaomiPlatformFetchMock();
    await sessionStore.clear(deviceId);

    const res = await request(app)
      .post('/api/launchbox/chat')
      .set('x-device-id', deviceId)
      .set('x-input-source', 'voice')
      .send({ message });

    expect(res.status).toBe(200);
    expect(res.body.game_launched).toBe(true);
    expect(res.body.response).toContain(expectedReply);
    expect(res.body.response).not.toContain('Reply with the number');
    expect(calls.some(call => (
      call.path === '/api/launchbox/resolve' &&
      normalizeTitleForMatch(call.body?.title) === normalizeTitleForMatch(title) &&
      call.body?.platform === 'Sega Naomi'
    ))).toBe(true);
    expect(calls.some(call => call.path === launchPath)).toBe(true);
    expect(calls.some(call => call.path.startsWith('/api/launchbox/launch/dreamcast-'))).toBe(false);
  });

  it.each([
    {
      message: 'Launch Power Stone Dreamcast',
      title: 'Power Stone',
      launchPath: '/api/launchbox/launch/dreamcast-power-stone',
      blockedPath: '/api/launchbox/launch/naomi-power-stone'
    },
    {
      message: 'Launch Crazy Taxi Dreamcast',
      title: 'Crazy Taxi',
      launchPath: '/api/launchbox/launch/dreamcast-crazy-taxi',
      blockedPath: '/api/launchbox/launch/naomi-crazy-taxi'
    },
    {
      message: 'Launch Cannon Spike Dreamcast',
      title: 'Cannon Spike',
      launchPath: '/api/launchbox/launch/dreamcast-cannon-spike',
      blockedPath: '/api/launchbox/launch/naomi-cannon-spike'
    }
  ])('keeps explicit Dreamcast collision requests out of Naomi: $message', async ({ message, title, launchPath, blockedPath }) => {
    const app = createLoRaRouteTestApp();
    const deviceId = `dreamcast-naomi-collision-${message.replace(/\W+/g, '-').toLowerCase()}`;
    const { calls } = installNaomiPlatformFetchMock();
    await sessionStore.clear(deviceId);

    const res = await request(app)
      .post('/api/launchbox/chat')
      .set('x-device-id', deviceId)
      .set('x-input-source', 'voice')
      .send({ message });

    expect(res.status).toBe(200);
    expect(res.body.game_launched).toBe(true);
    expect(calls.some(call => (
      call.path === '/api/launchbox/resolve' &&
      normalizeTitleForMatch(call.body?.title) === normalizeTitleForMatch(title) &&
      call.body?.platform === 'Sega Dreamcast'
    ))).toBe(true);
    expect(calls.some(call => call.path === launchPath)).toBe(true);
    expect(calls.some(call => call.path === blockedPath)).toBe(false);
  });

  it.each([
    {
      message: 'Launch Ghost Squad Wii',
      title: 'Ghost Squad',
      launchPath: '/api/launchbox/launch/wii-gun-ghost-squad',
      expectedReply: 'Ghost Squad'
    },
    {
      message: 'Launch Ghost Squad Wii Gun Games',
      title: 'Ghost Squad',
      launchPath: '/api/launchbox/launch/wii-gun-ghost-squad',
      expectedReply: 'Ghost Squad'
    },
    {
      message: "Play Link's Crossbow Training on Wii",
      title: "Link's Crossbow Training",
      launchPath: '/api/launchbox/launch/wii-gun-links-crossbow-training',
      expectedReply: "Link's Crossbow Training"
    },
    {
      message: 'Launch Dead Space Extraction Wii',
      title: 'Dead Space Extraction',
      launchPath: '/api/launchbox/launch/wii-gun-dead-space-extraction',
      expectedReply: 'Dead Space: Extraction'
    },
    {
      message: 'Launch Big Buck Hunter Pro Wii',
      title: 'Big Buck Hunter Pro',
      launchPath: '/api/launchbox/launch/wii-gun-big-buck-hunter-pro',
      expectedReply: 'Big Buck Hunter Pro'
    }
  ])('launches Wii Gun Games platform-scoped request through live gun shelf: $message', async ({ message, title, launchPath, expectedReply }) => {
    const app = createLoRaRouteTestApp();
    const deviceId = `wii-gun-platform-${message.replace(/\W+/g, '-').toLowerCase()}`;
    const { calls } = installWiiGunGamesFetchMock();
    await sessionStore.clear(deviceId);

    const res = await request(app)
      .post('/api/launchbox/chat')
      .set('x-device-id', deviceId)
      .set('x-input-source', 'voice')
      .send({ message });

    expect(res.status).toBe(200);
    expect(res.body.game_launched).toBe(true);
    expect(res.body.response).toContain(expectedReply);
    expect(res.body.response).not.toContain('Reply with the number');
    expect(calls.some(call => (
      call.path === '/api/launchbox/resolve' &&
      String(call.body?.title || '').toLowerCase() === title.toLowerCase() &&
      call.body?.platform === 'Wii Gun Games'
    ))).toBe(true);
    expect(calls.some(call => call.path === launchPath)).toBe(true);
  });

  it.each([
    {
      message: 'Launch Mario Kart 8 Wii U',
      title: 'Mario Kart 8',
      launchPath: '/api/launchbox/launch/wiiu-mario-kart-8',
      expectedReply: 'Mario Kart 8'
    },
    {
      message: 'Launch Super Mario 3D World Wii U',
      title: 'Super Mario 3D World',
      launchPath: '/api/launchbox/launch/wiiu-super-mario-3d-world',
      expectedReply: 'Super Mario 3D World'
    },
    {
      message: 'Play Wind Waker HD Wii U',
      title: 'Wind Waker HD',
      launchPath: '/api/launchbox/launch/wiiu-wind-waker-hd',
      expectedReply: 'The Legend of Zelda: The Wind Waker HD'
    },
    {
      message: 'Launch Super Smash Bros Wii U',
      title: 'Super Smash Bros',
      launchPath: '/api/launchbox/launch/wiiu-super-smash-bros',
      expectedReply: 'Super Smash Bros. for Wii U'
    },
    {
      message: 'Launch Nintendo Land Wii U',
      title: 'Nintendo Land',
      launchPath: '/api/launchbox/launch/wiiu-nintendo-land',
      expectedReply: 'Nintendo Land'
    }
  ])('launches Wii U platform-scoped request through Cemu lane: $message', async ({ message, title, launchPath, expectedReply }) => {
    const app = createLoRaRouteTestApp();
    const deviceId = `wiiu-platform-${message.replace(/\W+/g, '-').toLowerCase()}`;
    const { calls } = installWiiUPlatformFetchMock();
    await sessionStore.clear(deviceId);

    const res = await request(app)
      .post('/api/launchbox/chat')
      .set('x-device-id', deviceId)
      .set('x-input-source', 'voice')
      .send({ message });

    expect(res.status).toBe(200);
    expect(res.body.game_launched).toBe(true);
    expect(res.body.response).toContain(expectedReply);
    expect(res.body.response).not.toContain('Reply with the number');
    expect(calls.some(call => (
      call.path === '/api/launchbox/resolve' &&
      String(call.body?.title || '').toLowerCase() === title.toLowerCase() &&
      call.body?.platform === 'Nintendo Wii U'
    ))).toBe(true);
    expect(calls.some(call => call.path === launchPath)).toBe(true);
    expect(calls.some(call => call.path === '/api/launchbox/launch/wii-gun-ghost-squad')).toBe(false);
  });

  it('does not bleed Wii U wording into GameCube or Wii Gun Games candidates', async () => {
    const app = createLoRaRouteTestApp();
    const deviceId = 'wii-u-platform-collision-test';
    const { calls } = installWiiUPlatformFetchMock();
    await sessionStore.clear(deviceId);

    const res = await request(app)
      .post('/api/launchbox/chat')
      .set('x-device-id', deviceId)
      .set('x-input-source', 'voice')
      .send({ message: 'Launch Ghost Squad Wii U' });

    expect(res.status).toBe(200);
    expect(calls.some(call => (
      call.path === '/api/launchbox/resolve' &&
      call.body?.platform === 'Nintendo Wii U'
    ))).toBe(true);
    expect(calls.some(call => call.path === '/api/launchbox/launch/wii-gun-ghost-squad')).toBe(false);
    expect(calls.some(call => call.path === '/api/launchbox/launch/gamecube-mario-kart-double-dash')).toBe(false);
  });

  it('does not bleed Wii U wording into the Wii Gun Games shelf', async () => {
    const app = createLoRaRouteTestApp();
    const deviceId = 'wii-u-does-not-bleed-into-wii-gun-test';
    const { calls } = installWiiGunGamesFetchMock();
    await sessionStore.clear(deviceId);

    const res = await request(app)
      .post('/api/launchbox/chat')
      .set('x-device-id', deviceId)
      .set('x-input-source', 'voice')
      .send({ message: 'Launch Ghost Squad Wii U' });

    expect(res.status).toBe(200);
    expect(calls.some(call => (
      call.path === '/api/launchbox/resolve' &&
      call.body?.platform === 'Nintendo Wii U'
    ))).toBe(true);
    expect(calls.some(call => call.path === '/api/launchbox/launch/wii-gun-ghost-squad')).toBe(false);
  });

  it('keeps Ready 2 Rumble Dreamcast choices anchored during title-only refinement', async () => {
    const app = createLoRaRouteTestApp();
    const deviceId = 'dreamcast-ready-2-rumble-pending-refinement-test';
    const { calls, ready2Rumble, ready2RumbleRound2 } = installDreamcastPlatformFetchMock();
    const pendingLaunch = createCandidateEnvelope({
      requestedTitle: 'Ready 2 Rumble',
      candidates: [ready2RumbleRound2, ready2Rumble],
      originalCandidates: [ready2RumbleRound2, ready2Rumble],
      inputSource: 'voice',
      source: 'backend_resolve',
      originalUserText: 'ready-to-rumble Dreamcast.',
      platformHint: 'Sega Dreamcast',
      createdAt: Date.now()
    });
    await sessionStore.clear(deviceId);
    await sessionStore.set(deviceId, {
      chatState: SessionState.PENDING_SELECTION,
      history: [],
      lastCandidates: [ready2RumbleRound2, ready2Rumble],
      lastTitle: 'Ready 2 Rumble',
      lastPlatform: 'Sega Dreamcast',
      pendingLaunch,
      lastAccess: Date.now()
    });

    const followup = await request(app)
      .post('/api/launchbox/chat')
      .set('x-device-id', deviceId)
      .set('x-input-source', 'voice')
      .send({ message: 'Ready to rumble, boxing.' });

    expect(followup.status).toBe(200);
    expect(followup.body.game_launched).toBe(true);
    expect(followup.body.response).toContain('Launching Ready 2 Rumble Boxing');
    expect(followup.body.response).not.toContain('boxing lineup');
    expect(calls.some(call => call.path === '/api/launchbox/launch/dreamcast-ready-2-rumble-boxing')).toBe(true);
  });

  it('browses Arcade MAME for broad voice arcade requests instead of resolving a fake title', async () => {
    const app = createLoRaRouteTestApp();
    const deviceId = 'arcade-browse-test';
    const { calls } = installArcadeLibraryFetchMock();
    await sessionStore.clear(deviceId);

    const res = await request(app)
      .post('/api/launchbox/chat')
      .set('x-device-id', deviceId)
      .set('x-input-source', 'voice')
      .send({ message: 'I want to launch arcade games' });

    expect(res.status).toBe(200);
    expect(res.body.game_launched).toBe(false);
    expect(res.body.response).toContain('Arcade');
    expect(res.body.response).toContain('Galaga');
    expect(calls.some(call => call.path === '/api/launchbox/games' && new URL(`http://x${call.search}`).searchParams.get('platform') === 'Arcade MAME')).toBe(true);
    expect(calls.some(call => call.path === '/api/launchbox/resolve' && call.body?.title === 'arcade games')).toBe(false);
    expect(calls.some(call => call.path.includes('/api/launchbox/launch/'))).toBe(false);
  });

  it.each([
    'show me arcade games',
    'I want arcade games'
  ])('browses Arcade MAME for chat request: %s', async (message) => {
    const app = createLoRaRouteTestApp();
    const deviceId = `arcade-chat-${message.replace(/\W+/g, '-').toLowerCase()}`;
    const { calls } = installArcadeLibraryFetchMock();
    await sessionStore.clear(deviceId);

    const res = await request(app)
      .post('/api/launchbox/chat')
      .set('x-device-id', deviceId)
      .send({ message });

    expect(res.status).toBe(200);
    expect(res.body.game_launched).toBe(false);
    expect(res.body.response).toContain('Galaga');
    expect(calls.some(call => call.path === '/api/launchbox/games' && new URL(`http://x${call.search}`).searchParams.get('platform') === 'Arcade MAME')).toBe(true);
    expect(calls.some(call => call.path === '/api/launchbox/resolve')).toBe(false);
  });

  it('browses broadly for retro games instead of resolving a title named retro games', async () => {
    const app = createLoRaRouteTestApp();
    const deviceId = 'retro-browse-test';
    const { calls } = installArcadeLibraryFetchMock();
    await sessionStore.clear(deviceId);

    const res = await request(app)
      .post('/api/launchbox/chat')
      .set('x-device-id', deviceId)
      .set('x-input-source', 'voice')
      .send({ message: 'I want to play retro games' });

    expect(res.status).toBe(200);
    expect(res.body.game_launched).toBe(false);
    expect(res.body.response).toContain('Retro');
    expect(res.body.response).toContain('Galaga');
    expect(calls.some(call => call.path === '/api/launchbox/games' && call.search.includes('limit=200'))).toBe(true);
    expect(calls.some(call => call.path === '/api/launchbox/resolve' && call.body?.title === 'retro games')).toBe(false);
  });

  it('voice-launches a single safe Arcade MAME Galaga result', async () => {
    const app = createLoRaRouteTestApp();
    const deviceId = 'galaga-voice-launch-test';
    const { calls } = installArcadeLibraryFetchMock();
    await sessionStore.clear(deviceId);

    const res = await request(app)
      .post('/api/launchbox/chat')
      .set('x-device-id', deviceId)
      .set('x-input-source', 'voice')
      .send({ message: 'I would like to launch Galaga arcade version' });

    expect(res.status).toBe(200);
    expect(res.body.game_launched).toBe(true);
    expect(res.body.response).toContain('Launching Galaga');
    expect(calls.some(call => call.path === '/api/launchbox/resolve' && call.body?.title === 'galaga' && call.body?.platform === 'Arcade MAME')).toBe(true);
    expect(calls.some(call => call.path === '/api/launchbox/launch/arcade-galaga')).toBe(true);
  });

  it.each([
    ['Launch Galaga Arcade', 'Galaga', '/api/launchbox/launch/arcade-galaga'],
    ['Launch Donkey Kong arcade', 'Donkey Kong', '/api/launchbox/launch/arcade-dk'],
    ['Launch Pac-Man arcade', 'Pac-Man', '/api/launchbox/launch/arcade-pacman']
  ])('auto-launches explicit title plus arcade platform request: %s', async (message, title, launchPath) => {
    const app = createLoRaRouteTestApp();
    const deviceId = `explicit-arcade-${title.replace(/\W+/g, '-').toLowerCase()}`;
    const { calls } = installArcadeLibraryFetchMock();
    await sessionStore.clear(deviceId);

    const res = await request(app)
      .post('/api/launchbox/chat')
      .set('x-device-id', deviceId)
      .set('x-input-source', 'voice')
      .send({ message });

    expect(res.status).toBe(200);
    expect(res.body.game_launched).toBe(true);
    expect(res.body.response).toContain(`Launching ${title}`);
    expect(res.body.response).toContain("say 'wrong game'");
    expect(calls.some(call => call.path === launchPath)).toBe(true);
  });

  it('does not claim an exact MAME title launched when the backend only soft-confirms it', async () => {
    const app = createLoRaRouteTestApp();
    const deviceId = 'mame-unconfirmed-launch-test';
    const calls = [];
    const eightyeight = {
      id: 'mame-88games',
      title: "'88 Games",
      platform: 'Arcade MAME',
      year: 1988
    };
    global.fetch = jest.fn(async (url, init = {}) => {
      const parsed = new URL(String(url));
      const body = init?.body ? JSON.parse(init.body) : null;
      calls.push({ path: parsed.pathname, body });

      if (parsed.pathname === '/api/launchbox/platforms') {
        return jsonResponse(['Arcade MAME']);
      }
      if (parsed.pathname === '/api/launchbox/platform-aliases') {
        return jsonResponse({ arcade: ['Arcade MAME'] });
      }
      if (parsed.pathname === '/api/launchbox/resolve') {
        return jsonResponse({
          status: 'resolved',
          source: 'cache_exact',
          confidence: 1,
          game: eightyeight
        });
      }
      if (parsed.pathname === '/api/launchbox/launch/mame-88games') {
        return jsonResponse({
          success: true,
          game_id: eightyeight.id,
          game_title: eightyeight.title,
          method_used: 'direct_unconfirmed',
          message: "Launch command was issued for '88 Games, but the process could not be confirmed."
        });
      }
      return jsonResponse({}, 404);
    });
    await sessionStore.clear(deviceId);

    const res = await request(app)
      .post('/api/launchbox/chat')
      .set('x-device-id', deviceId)
      .set('x-input-source', 'voice')
      .send({ message: 'I want to play 88 games' });

    expect(res.status).toBe(200);
    expect(res.body.game_launched).toBe(false);
    expect(res.body.launch_unconfirmed).toBe(true);
    expect(res.body.response).toContain("I sent '88 Games from Arcade MAME to the launcher");
    expect(res.body.response).toContain('could not confirm it opened');
    expect(res.body.response).not.toContain('Launching');
    expect(calls.some(call => call.path === '/api/launchbox/launch/mame-88games')).toBe(true);
  });

  it('keeps ambiguous voice title requests pending instead of launching', async () => {
    const app = createLoRaRouteTestApp();
    const deviceId = 'galaga-ambiguous-test';
    const { calls } = installArcadeLibraryFetchMock();
    await sessionStore.clear(deviceId);

    const res = await request(app)
      .post('/api/launchbox/chat')
      .set('x-device-id', deviceId)
      .set('x-input-source', 'voice')
      .send({ message: 'Want to play Galaga' });

    expect(res.status).toBe(200);
    expect(res.body.game_launched).toBe(false);
    expect(res.body.response).toContain('Which platform');
    expect(res.body.response).toContain('arcade');
    expect(res.body.response).toContain('Atari 7800');
    expect(calls.some(call => call.path.includes('/api/launchbox/launch/'))).toBe(false);
  });

  it('launches the narrowed backend candidate after an arcade platform-only follow-up', async () => {
    const app = createLoRaRouteTestApp();
    const deviceId = 'galaga-platform-followup-test';
    const { calls } = installArcadeLibraryFetchMock();
    await sessionStore.clear(deviceId);

    const first = await request(app)
      .post('/api/launchbox/chat')
      .set('x-device-id', deviceId)
      .set('x-input-source', 'voice')
      .send({ message: 'Want to play Galaga' });

    expect(first.status).toBe(200);
    expect(first.body.game_launched).toBe(false);

    const followup = await request(app)
      .post('/api/launchbox/chat')
      .set('x-device-id', deviceId)
      .set('x-input-source', 'voice')
      .send({ message: 'Arcade' });

    expect(followup.status).toBe(200);
    expect(followup.body.game_launched).toBe(true);
    expect(followup.body.response).toContain('Launching Galaga');
    expect(calls.some(call => call.path === '/api/launchbox/launch/arcade-galaga')).toBe(true);
  });

  it('clears stale Galaga pending state so a filler-prefixed Pac-Man request starts fresh', async () => {
    const app = createLoRaRouteTestApp();
    const deviceId = 'galaga-pacman-supersession-test';
    const { calls } = installArcadeLibraryFetchMock();
    await sessionStore.clear(deviceId);

    const first = await request(app)
      .post('/api/launchbox/chat')
      .set('x-device-id', deviceId)
      .set('x-input-source', 'voice')
      .send({ message: 'Want to play Galaga' });

    const galaga = await request(app)
      .post('/api/launchbox/chat')
      .set('x-device-id', deviceId)
      .set('x-input-source', 'voice')
      .send({ message: 'galaga arcade' });

    const pacman = await request(app)
      .post('/api/launchbox/chat')
      .set('x-device-id', deviceId)
      .set('x-input-source', 'voice')
      .send({ message: 'That was awesome now I want to play Pac-Man' });

    expect(first.status).toBe(200);
    expect(first.body.response).toContain('Which platform');
    expect(galaga.status).toBe(200);
    expect(galaga.body.game_launched).toBe(true);
    expect(pacman.status).toBe(200);
    expect(pacman.body.game_launched).toBe(true);
    expect(pacman.body.response).toContain('Launching Pac-Man');
    expect(pacman.body.response).not.toContain('Galaga');
    expect(calls.some(call => call.path === '/api/launchbox/launch/arcade-galaga')).toBe(true);
    expect(calls.some(call => call.path === '/api/launchbox/launch/arcade-pacman')).toBe(true);
  });

  it('browses football library context for a vague voice launch request', async () => {
    const app = createLoRaRouteTestApp();
    const deviceId = 'football-browse-test';
    const { calls } = installFootballLibraryFetchMock();
    await sessionStore.clear(deviceId);

    const res = await request(app)
      .post('/api/launchbox/chat')
      .set('x-device-id', deviceId)
      .set('x-input-source', 'voice')
      .send({ message: 'I want to play a football game' });

    expect(res.status).toBe(200);
    expect(res.body.game_launched).toBe(false);
    expect(res.body.response).toContain('football games');
    expect(res.body.response).toContain('Football Frenzy');
    expect(res.body.response).toContain('10-Yard Fight');
    expect(res.body.response).not.toContain('Football Barcelona');
    expect(res.body.response).not.toContain('Football Power');
    expect(calls.some(call => call.path === '/api/launchbox/resolve' && call.body?.title === 'a football game')).toBe(false);
    expect(calls.some(call => call.path.startsWith('/api/launchbox/launch/'))).toBe(false);
  });

  it('browses football library context for tell-me-all phrasing without launching', async () => {
    const app = createLoRaRouteTestApp();
    const deviceId = 'football-tell-me-all-browse-test';
    const { calls } = installFootballLibraryFetchMock();
    await sessionStore.clear(deviceId);

    const res = await request(app)
      .post('/api/launchbox/chat')
      .set('x-device-id', deviceId)
      .set('x-input-source', 'voice')
      .send({ message: 'Tell me all the football games that you have' });

    expect(res.status).toBe(200);
    expect(res.body.game_launched).toBe(false);
    expect(res.body.response).toContain('football games');
    expect(res.body.response).toContain('Football Frenzy');
    expect(res.body.response).toContain('10-Yard Fight');
    expect(res.body.response).not.toContain('Football Barcelona');
    expect(res.body.response).not.toContain('Football Power');
    expect(calls.some(call => call.path === '/api/launchbox/resolve')).toBe(false);
    expect(calls.some(call => call.path.startsWith('/api/launchbox/launch/'))).toBe(false);
  });

  it('answers football library count questions as category browse without launching', async () => {
    const app = createLoRaRouteTestApp();
    const deviceId = 'football-count-test';
    const { calls } = installFootballLibraryFetchMock();
    await sessionStore.clear(deviceId);

    const res = await request(app)
      .post('/api/launchbox/chat')
      .set('x-device-id', deviceId)
      .send({ message: 'How many football games do you have' });

    expect(res.status).toBe(200);
    expect(res.body.rounds).toBe(0);
    expect(res.body.game_launched).toBe(false);
    expect(res.body.response).toContain('We have 151 football games');
    expect(res.body.response).toContain('Football Frenzy');
    expect(res.body.response).toContain('10-Yard Fight');
    expect(res.body.response).not.toContain('Football Barcelona');
    expect(res.body.response).not.toContain('Football Power');
    expect(calls.some(call => call.path === '/api/launchbox/resolve')).toBe(false);
    expect(calls.some(call => call.path.startsWith('/api/launchbox/launch/'))).toBe(false);
  });

  it('recommends football choices without launching when asked to pick one', async () => {
    const app = createLoRaRouteTestApp();
    const deviceId = 'football-pick-test';
    const { calls } = installFootballLibraryFetchMock();
    await sessionStore.clear(deviceId);

    const res = await request(app)
      .post('/api/launchbox/chat')
      .set('x-device-id', deviceId)
      .set('x-input-source', 'voice')
      .send({ message: 'Pick a football game for me' });

    expect(res.status).toBe(200);
    expect(res.body.game_launched).toBe(false);
    expect(res.body.response).toContain('football games');
    expect(res.body.response).toContain('Football Frenzy');
    expect(calls.some(call => call.path === '/api/launchbox/resolve')).toBe(false);
    expect(calls.some(call => call.path.startsWith('/api/launchbox/launch/'))).toBe(false);
  });

  it('launches a platform-qualified fuzzy title from LoRa last-offered football picks', async () => {
    const app = createLoRaRouteTestApp();
    const deviceId = 'football-last-offered-launch-test';
    const { calls } = installFootballLibraryFetchMock();
    await sessionStore.clear(deviceId);

    const browse = await request(app)
      .post('/api/launchbox/chat')
      .set('x-device-id', deviceId)
      .set('x-input-source', 'voice')
      .send({ message: 'Tell me all the football games that you have' });

    const followup = await request(app)
      .post('/api/launchbox/chat')
      .set('x-device-id', deviceId)
      .set('x-input-source', 'voice')
      .send({ message: '10-Year fight arcade' });

    expect(browse.status).toBe(200);
    expect(browse.body.response).toContain('10-Yard Fight');
    expect(browse.body.response).not.toContain('or number');
    expect(followup.status).toBe(200);
    expect(followup.body.game_launched).toBe(true);
    expect(followup.body.response).toContain('Launching 10-Yard Fight');
    expect(followup.body.response).toContain("say 'wrong game'");
    expect(calls.some(call => call.path === '/api/launchbox/launch/ten-yard-fight')).toBe(true);
  });

  it('asks one confirmation question for a fuzzy last-offered title when no platform was supplied', async () => {
    const app = createLoRaRouteTestApp();
    const deviceId = 'football-last-offered-no-platform-test';
    const { calls } = installFootballLibraryFetchMock();
    await sessionStore.clear(deviceId);

    await request(app)
      .post('/api/launchbox/chat')
      .set('x-device-id', deviceId)
      .set('x-input-source', 'voice')
      .send({ message: 'Tell me all the football games that you have' });

    const followup = await request(app)
      .post('/api/launchbox/chat')
      .set('x-device-id', deviceId)
      .set('x-input-source', 'voice')
      .send({ message: '10-Year fight' });

    expect(followup.status).toBe(200);
    expect(followup.body.game_launched).toBe(false);
    expect(followup.body.response).toContain('I heard "10-Year fight"');
    expect(followup.body.response).toContain('10-Yard Fight');
    expect(followup.body.response).toContain('Say yes to launch it');
    expect(calls.some(call => call.path.startsWith('/api/launchbox/launch/'))).toBe(false);
  });

  it('keeps misheard Tecmo Bowl football follow-ups out of literal not-found search', async () => {
    const app = createLoRaRouteTestApp();
    const deviceId = 'football-tecmo-speech-followup-test';
    const { calls } = installFootballLibraryFetchMock();
    await sessionStore.clear(deviceId);

    const browse = await request(app)
      .post('/api/launchbox/chat')
      .set('x-device-id', deviceId)
      .set('x-input-source', 'voice')
      .send({ message: 'I want to play a football game' });

    const misheardTitle = await request(app)
      .post('/api/launchbox/chat')
      .set('x-device-id', deviceId)
      .set('x-input-source', 'voice')
      .send({ message: 'Technoble' });

    const wrongPlatform = await request(app)
      .post('/api/launchbox/chat')
      .set('x-device-id', deviceId)
      .set('x-input-source', 'voice')
      .send({ message: 'Techno Bowl arcade' });

    expect(browse.status).toBe(200);
    expect(browse.body.response).toContain('Tecmo Bowl');
    expect(misheardTitle.status).toBe(200);
    expect(misheardTitle.body.game_launched).toBe(false);
    expect(misheardTitle.body.response).toContain('Tecmo Bowl');
    expect(misheardTitle.body.response).toContain('Say yes to launch it');
    expect(wrongPlatform.status).toBe(200);
    expect(wrongPlatform.body.game_launched).toBe(false);
    expect(wrongPlatform.body.response).toContain('I heard "Tecmo Bowl"');
    expect(wrongPlatform.body.response).toContain('not arcade');
    expect(wrongPlatform.body.response).toContain('NES');
    expect(calls.some(call => call.path.startsWith('/api/launchbox/launch/'))).toBe(false);
    expect(calls.some(call =>
      call.path === '/api/launchbox/games' &&
      new URLSearchParams(call.search).get('search') === 'Techno Bowl'
    )).toBe(false);
  });

  it('finds Tecmo Bowl on NES for a fresh wrong-platform request without pending browse context', async () => {
    const app = createLoRaRouteTestApp();
    const deviceId = 'football-tecmo-cold-platform-mismatch-test';
    const { calls } = installFootballLibraryFetchMock();
    await sessionStore.clear(deviceId);

    const res = await request(app)
      .post('/api/launchbox/chat')
      .set('x-device-id', deviceId)
      .set('x-input-source', 'voice')
      .send({ message: 'Techno Bowl arcade' });

    expect(res.status).toBe(200);
    expect(res.body.game_launched).toBe(false);
    expect(res.body.response).toContain('I heard "Tecmo Bowl"');
    expect(res.body.response).toContain('Tecmo Bowl');
    expect(res.body.response).toContain('NES');
    expect(res.body.response).toContain('not arcade');
    expect(res.body.response).toContain('Say yes to launch that one');
    expect(calls.some(call => call.path.startsWith('/api/launchbox/launch/'))).toBe(false);
    expect(calls.some(call =>
      call.path === '/api/launchbox/games' &&
      new URLSearchParams(call.search).get('search') === 'Tecmo Bowl' &&
      !new URLSearchParams(call.search).get('platform')
    )).toBe(true);
  });

  it('keeps football browse follow-up selection as confirmation instead of launching immediately', async () => {
    const app = createLoRaRouteTestApp();
    const deviceId = 'football-number-followup-test';
    const { calls } = installFootballLibraryFetchMock();
    await sessionStore.clear(deviceId);

    const first = await request(app)
      .post('/api/launchbox/chat')
      .set('x-device-id', deviceId)
      .set('x-input-source', 'voice')
      .send({ message: 'I want to play a football game' });

    expect(first.status).toBe(200);
    expect(first.body.game_launched).toBe(false);

    const followup = await request(app)
      .post('/api/launchbox/chat')
      .set('x-device-id', deviceId)
      .set('x-input-source', 'voice')
      .send({ message: '1' });

    expect(followup.status).toBe(200);
    expect(followup.body.game_launched).toBe(false);
    expect(followup.body.response).toContain('Say yes to launch it');
    expect(calls.some(call => call.path.startsWith('/api/launchbox/launch/'))).toBe(false);
  });

  it('preserves exact-title football launches', async () => {
    const app = createLoRaRouteTestApp();
    const deviceId = 'football-exact-launch-test';
    const { calls } = installFootballLibraryFetchMock();
    await sessionStore.clear(deviceId);

    const res = await request(app)
      .post('/api/launchbox/chat')
      .set('x-device-id', deviceId)
      .set('x-input-source', 'voice')
      .send({ message: 'Launch Football Champ' });

    expect(res.status).toBe(200);
    expect(res.body.game_launched).toBe(true);
    expect(res.body.response).toContain('Launching Football Champ');
    expect(calls.some(call => call.path === '/api/launchbox/resolve' && call.body?.title === 'football champ')).toBe(true);
    expect(calls.some(call => call.path === '/api/launchbox/launch/football-champ')).toBe(true);
  });

  it('offers spoken undo after exact-title auto-launch and reopens next-best candidates', async () => {
    const app = createLoRaRouteTestApp();
    const deviceId = 'football-auto-launch-undo-test';
    const { calls } = installFootballLibraryFetchMock();
    await sessionStore.clear(deviceId);

    const launched = await request(app)
      .post('/api/launchbox/chat')
      .set('x-device-id', deviceId)
      .set('x-input-source', 'voice')
      .send({ message: 'Launch Football Champ' });

    expect(launched.status).toBe(200);
    expect(launched.body.game_launched).toBe(true);
    expect(launched.body.response).toContain("say 'wrong game'");

    const undo = await request(app)
      .post('/api/launchbox/chat')
      .set('x-device-id', deviceId)
      .set('x-input-source', 'voice')
      .send({ message: 'wrong game' });

    const launchCalls = calls.filter(call => call.path.startsWith('/api/launchbox/launch/'));
    expect(undo.status).toBe(200);
    expect(undo.body.game_launched).toBe(false);
    expect(undo.body.response).toContain("I won't treat Football Champ as the final pick");
    expect(undo.body.response).toContain('Football Frenzy');
    expect(undo.body.response).toContain('NFL Blitz');
    expect(undo.body.response).not.toMatch(/\b1[.)]/);
    expect(launchCalls).toHaveLength(1);
  });

  it('keeps unrelated commands inside the undo window on their normal route', async () => {
    const app = createLoRaRouteTestApp();
    const deviceId = 'football-auto-launch-unrelated-test';
    const { calls } = installFootballLibraryFetchMock();
    await sessionStore.clear(deviceId);

    const launched = await request(app)
      .post('/api/launchbox/chat')
      .set('x-device-id', deviceId)
      .set('x-input-source', 'voice')
      .send({ message: 'Launch Football Champ' });

    const browse = await request(app)
      .post('/api/launchbox/chat')
      .set('x-device-id', deviceId)
      .set('x-input-source', 'voice')
      .send({ message: 'Tell me all the football games that you have' });

    const launchCalls = calls.filter(call => call.path.startsWith('/api/launchbox/launch/'));
    expect(launched.body.game_launched).toBe(true);
    expect(browse.status).toBe(200);
    expect(browse.body.game_launched).toBe(false);
    expect(browse.body.response).toContain('football games');
    expect(browse.body.response).toContain('Football Frenzy');
    expect(browse.body.response).not.toContain('final pick');
    expect(launchCalls).toHaveLength(1);
  });

  it('handles spoken undo gracefully with no recent launch', async () => {
    const app = createLoRaRouteTestApp();
    const deviceId = 'football-undo-no-recent-launch-test';
    installFootballLibraryFetchMock();
    await sessionStore.clear(deviceId);

    const res = await request(app)
      .post('/api/launchbox/chat')
      .set('x-device-id', deviceId)
      .set('x-input-source', 'voice')
      .send({ message: 'wrong game' });

    expect(res.status).toBe(200);
    expect(res.body.game_launched).toBe(false);
    expect(res.body.response).toContain("I don't have a recent launch");
  });

  it('handles spoken undo gracefully when recent launch candidates are gone', async () => {
    const app = createLoRaRouteTestApp();
    const deviceId = 'football-undo-missing-candidates-test';
    installFootballLibraryFetchMock();
    await sessionStore.set(deviceId, {
      chatState: SessionState.IDLE,
      history: [],
      lastCandidates: [],
      lastTitle: 'Football Champ',
      lastLaunchedGameId: 'football-champ',
      lastLaunchedTitle: 'Football Champ',
      lastLaunchedAt: Date.now(),
      lastAccess: Date.now()
    });

    const res = await request(app)
      .post('/api/launchbox/chat')
      .set('x-device-id', deviceId)
      .set('x-input-source', 'voice')
      .send({ message: 'wrong game' });

    expect(res.status).toBe(200);
    expect(res.body.game_launched).toBe(false);
    expect(res.body.response).toContain("I don't have the alternate matches anymore");
  });

  it('keeps short post-launch acknowledgement local and anchored to the launched game', async () => {
    const app = createLoRaRouteTestApp();
    const deviceId = 'demon-attack-post-launch-ack-test';
    const { calls } = installAtari2600DemonAttackFetchMock();
    await sessionStore.set(deviceId, {
      chatState: SessionState.IDLE,
      history: [],
      lastCandidates: [],
      lastTitle: 'Demon Attack',
      lastPlatform: 'Atari 2600',
      lastLaunchedGameId: 'atari2600-demon-attack',
      lastLaunchedTitle: 'Demon Attack',
      lastLaunchedAt: Date.now(),
      activeGameSubject: {
        title: 'Demon Attack',
        platform: 'Atari 2600',
        updatedAt: Date.now()
      },
      lastAccess: Date.now()
    });

    const res = await request(app)
      .post('/api/launchbox/chat')
      .set('x-device-id', deviceId)
      .set('x-input-source', 'voice')
      .send({ message: 'That was awesome' });

    expect(res.status).toBe(200);
    expect(res.body.game_launched).toBe(false);
    expect(res.body.response).toContain('Glad Demon Attack from Atari 2600 worked');
    expect(calls.some(call => call.path.includes('/api/launchbox/launch/'))).toBe(false);
    expect(calls.some(call => call.path === '/functions/v1/gemini-proxy')).toBe(false);
  });

  it('keeps post-launch acknowledgement plus aside from clearing launch context', async () => {
    const app = createLoRaRouteTestApp();
    const deviceId = 'demon-attack-post-launch-aside-test';
    const { calls } = installAtari2600DemonAttackFetchMock();
    await sessionStore.set(deviceId, {
      chatState: SessionState.IDLE,
      history: [],
      lastCandidates: [],
      lastTitle: 'Demon Attack',
      lastPlatform: 'Atari 2600',
      lastLaunchedGameId: 'atari2600-demon-attack',
      lastLaunchedTitle: 'Demon Attack',
      lastLaunchedAt: Date.now(),
      activeGameSubject: {
        title: 'Demon Attack',
        platform: 'Atari 2600',
        updatedAt: Date.now()
      },
      lastAccess: Date.now()
    });

    const firstCallCount = calls.length;
    const aside = await request(app)
      .post('/api/launchbox/chat')
      .set('x-device-id', deviceId)
      .set('x-input-source', 'voice')
      .send({ message: 'That was awesome. Please tighten up the TTS as well.' });

    const asideCalls = calls.slice(firstCallCount);
    expect(aside.status).toBe(200);
    expect(aside.body.game_launched).toBe(false);
    expect(aside.body.response).toContain('Demon Attack from Atari 2600 is still my last launch');
    expect(aside.body.response).not.toContain('could not finish');
    expect(asideCalls.some(call => call.path === '/api/launchbox/resolve')).toBe(false);
    expect(asideCalls.some(call => call.path.includes('/api/launchbox/launch/'))).toBe(false);
    expect(asideCalls.some(call => call.path === '/functions/v1/gemini-proxy')).toBe(false);

    const secondCallCount = calls.length;
    const acknowledgement = await request(app)
      .post('/api/launchbox/chat')
      .set('x-device-id', deviceId)
      .set('x-input-source', 'voice')
      .send({ message: 'That was awesome' });

    const acknowledgementCalls = calls.slice(secondCallCount);
    expect(acknowledgement.status).toBe(200);
    expect(acknowledgement.body.game_launched).toBe(false);
    expect(acknowledgement.body.response).toContain('Glad Demon Attack from Atari 2600 worked');
    expect(acknowledgement.body.response).not.toContain('could not finish');
    expect(acknowledgementCalls.some(call => call.path === '/api/launchbox/resolve')).toBe(false);
    expect(acknowledgementCalls.some(call => call.path.includes('/api/launchbox/launch/'))).toBe(false);
    expect(acknowledgementCalls.some(call => call.path === '/functions/v1/gemini-proxy')).toBe(false);
  });

  it('keeps post-launch acknowledgement context after the undo window closes', async () => {
    const app = createLoRaRouteTestApp();
    const deviceId = 'demon-attack-post-launch-context-window-test';
    const { calls } = installAtari2600DemonAttackFetchMock();
    await sessionStore.set(deviceId, {
      chatState: SessionState.IDLE,
      history: [],
      lastCandidates: [],
      lastTitle: 'Demon Attack',
      lastPlatform: 'Atari 2600',
      lastLaunchedGameId: 'atari2600-demon-attack',
      lastLaunchedTitle: 'Demon Attack',
      lastLaunchedAt: Date.now() - (2 * 60 * 1000),
      activeGameSubject: {
        title: 'Demon Attack',
        platform: 'Atari 2600',
        updatedAt: Date.now()
      },
      lastAccess: Date.now()
    });

    const res = await request(app)
      .post('/api/launchbox/chat')
      .set('x-device-id', deviceId)
      .set('x-input-source', 'voice')
      .send({ message: 'That was awesome' });

    expect(res.status).toBe(200);
    expect(res.body.game_launched).toBe(false);
    expect(res.body.response).toContain('Glad Demon Attack from Atari 2600 worked');
    expect(calls.some(call => call.path === '/functions/v1/gemini-proxy')).toBe(false);
    expect(calls.some(call => call.path.includes('/api/launchbox/launch/'))).toBe(false);
  });

  it('still honors a period-separated launch command after post-launch praise', async () => {
    const app = createLoRaRouteTestApp();
    const deviceId = 'post-launch-praise-then-galaga-test';
    const { calls } = installArcadeLibraryFetchMock();
    await sessionStore.set(deviceId, {
      chatState: SessionState.IDLE,
      history: [],
      lastCandidates: [],
      lastTitle: 'Demon Attack',
      lastPlatform: 'Atari 2600',
      lastLaunchedGameId: 'atari2600-demon-attack',
      lastLaunchedTitle: 'Demon Attack',
      lastLaunchedAt: Date.now(),
      activeGameSubject: {
        title: 'Demon Attack',
        platform: 'Atari 2600',
        updatedAt: Date.now()
      },
      lastAccess: Date.now()
    });

    const res = await request(app)
      .post('/api/launchbox/chat')
      .set('x-device-id', deviceId)
      .set('x-input-source', 'voice')
      .send({ message: 'That was awesome. Launch Galaga arcade' });

    expect(res.status).toBe(200);
    expect(res.body.game_launched).toBe(true);
    expect(res.body.response).toContain('Launching Galaga');
    expect(calls.some(call => call.path === '/api/launchbox/launch/arcade-galaga')).toBe(true);
  });

  it('answers NES possession questions with the exact title and keeps real Mario ties natural', async () => {
    const app = createLoRaRouteTestApp('http://nes-mario-possession.test');
    const deviceId = 'nes-mario-possession-test';
    const { calls } = installNesMarioLibraryFetchMock();
    await sessionStore.clear(deviceId);

    const browse = await request(app)
      .post('/api/launchbox/chat')
      .set('x-device-id', deviceId)
      .set('x-input-source', 'voice')
      .send({ message: 'Show me NES games' });

    const possession = await request(app)
      .post('/api/launchbox/chat')
      .set('x-device-id', deviceId)
      .set('x-input-source', 'voice')
      .send({ message: "Don't you have Super Mario Bros" });

    const launch = await request(app)
      .post('/api/launchbox/chat')
      .set('x-device-id', deviceId)
      .set('x-input-source', 'voice')
      .send({ message: 'Super Mario Bros' });

    const tie = await request(app)
      .post('/api/launchbox/chat')
      .set('x-device-id', deviceId)
      .set('x-input-source', 'voice')
      .send({ message: 'Uh Mario Bros' });

    expect(browse.status).toBe(200);
    expect(browse.body.game_launched).toBe(false);
    expect(browse.body.response).toContain('10-Yard Fight');
    expect(possession.status).toBe(200);
    expect(possession.body.game_launched).toBe(false);
    expect(possession.body.response).toContain('Yes - Super Mario Bros. is on NES');
    expect(possession.body.response).toContain('Want me to start it?');
    expect(possession.body.response).not.toContain('I narrowed NES to NES');
    expect(possession.body.response).not.toContain('Game Genie');
    expect(launch.status).toBe(200);
    expect(launch.body.game_launched).toBe(true);
    expect(launch.body.response).toContain('Launching Super Mario Bros.');
    expect(tie.status).toBe(200);
    expect(tie.body.game_launched).toBe(false);
    expect(tie.body.response).toContain('Which one did you mean');
    expect(tie.body.response).toContain('Mario Bros.');
    expect(tie.body.response).toContain('Super Mario Bros.');
    expect(tie.body.response).not.toContain('I narrowed NES to NES');
    expect(calls.some(call => call.path === '/api/launchbox/launch/nes-super-mario-bros')).toBe(true);
  });

  it('routes fresh possession questions through the classified read-only front door', async () => {
    const app = createLoRaRouteTestApp('http://nes-mario-front-door.test');
    const deviceId = 'nes-mario-possession-front-door-test';
    const { calls } = installNesMarioLibraryFetchMock();
    await sessionStore.clear(deviceId);

    const res = await request(app)
      .post('/api/launchbox/chat')
      .set('x-device-id', deviceId)
      .set('x-input-source', 'voice')
      .send({ message: "Don't you have Super Mario Bros" });

    expect(res.status).toBe(200);
    expect(res.body.game_launched).toBe(false);
    expect(res.body.response).toContain('Yes - Super Mario Bros. is on NES');
    expect(res.body.response).toContain('Want me to start it?');
    expect(calls.some(call =>
      call.path === '/api/launchbox/resolve' &&
      call.body?.title === 'Super Mario Bros'
    )).toBe(true);
    expect(calls.some(call => call.path.startsWith('/api/launchbox/launch/'))).toBe(false);
  });

  it('keeps unrelated no-title text in a pending browse context on the pending re-prompt', async () => {
    const app = createLoRaRouteTestApp('http://nes-unrelated-pending-browse.test');
    const deviceId = 'nes-unrelated-pending-browse-test';
    installNesMarioLibraryFetchMock();
    await sessionStore.clear(deviceId);

    await request(app)
      .post('/api/launchbox/chat')
      .set('x-device-id', deviceId)
      .set('x-input-source', 'voice')
      .send({ message: 'Show me NES games' });

    const followup = await request(app)
      .post('/api/launchbox/chat')
      .set('x-device-id', deviceId)
      .set('x-input-source', 'voice')
      .send({ message: 'that sounds fun' });

    expect(followup.status).toBe(200);
    expect(followup.body.game_launched).toBe(false);
    expect(followup.body.response).toContain("I'm still with you on NES");
    expect(followup.body.response).not.toContain('I narrowed NES to NES');
  });

  it('browses live pinball library context for a vague voice launch request', async () => {
    const app = createLoRaRouteTestApp();
    const deviceId = 'pinball-browse-test';
    installPinballLibraryFetchMock();
    await sessionStore.clear(deviceId);

    const res = await request(app)
      .post('/api/launchbox/chat')
      .set('x-device-id', deviceId)
      .set('x-input-source', 'voice')
      .send({ message: 'I want to play a pinball game' });

    expect(res.status).toBe(200);
    expect(res.body.game_launched).toBe(false);
    expect(res.body.response).toContain('pinball games');
    expect(res.body.response).toContain('Medieval Madness');
    expect(res.body.response).toContain('Pinball FX3');
    expect(global.fetch).not.toHaveBeenCalledWith(expect.stringContaining('/api/launchbox/launch/'), expect.anything());
  });

  it('opens pinball alternatives when "something else" rejects a pending Pinball launch', async () => {
    const app = createLoRaRouteTestApp();
    const deviceId = 'pinball-reject-test';
    const pendingCandidate = {
      id: 'nes-pinball',
      title: 'Pinball',
      platform: 'Nintendo Entertainment System',
      genre: 'Pinball'
    };
    installPinballLibraryFetchMock();
    const pendingLaunch = createCandidateEnvelope({
      candidates: [pendingCandidate],
      originalCandidates: [pendingCandidate],
      selectedCandidate: pendingCandidate,
      state: LORA_CONVERSATION_STATES.AWAITING_CONFIRMATION,
      source: 'backend_resolve',
      originalUserText: 'I want to play a pinball game',
      createdAt: Date.now()
    });
    pendingLaunch.requestedTitle = 'pinball';
    await sessionStore.set(deviceId, {
      chatState: SessionState.PENDING_SELECTION,
      history: [],
      lastCandidates: [pendingCandidate],
      lastTitle: 'pinball',
      pendingLaunch,
      lastAccess: Date.now()
    });

    const res = await request(app)
      .post('/api/launchbox/chat')
      .set('x-device-id', deviceId)
      .set('x-input-source', 'voice')
      .send({ message: 'Something else' });

    expect(res.status).toBe(200);
    expect(res.body.game_launched).toBe(false);
    expect(res.body.response).toContain('pinball games');
    expect(res.body.response).toContain('Medieval Madness');
    expect(res.body.response).not.toContain('Launching Pinball');
    expect(global.fetch).not.toHaveBeenCalledWith(expect.stringContaining('/api/launchbox/launch/'), expect.anything());
  });

  it('normalizes spoken Sonic and Knuckles follow-ups', async () => {
    await seedPlatformResolverFixture('http://platform-parser-sonic-followup.test');

    expect(extractPlatformHintFromText('You know the ones from Genesis')).toBe('Sega Genesis');
    expect(extractPlatformHintFromText('the arcade version')).toBe('Arcade MAME');
    expect(extractPlatformHintFromText('007')).toBeNull();
    expect(extractPlatformHintFromText('play pac-man')).toBeNull();
    expect(normalizeBrowseTitleAlias('Sonic had Knuckles would be good')).toBe('Sonic & Knuckles');
    expect(normalizeBrowseTitleAlias('Sonic and Knuckles')).toBe('Sonic & Knuckles');
  });

  it('narrows pending launch candidates by platform-only follow-up', () => {
    const candidates = [
      { id: 'arcade', title: 'Sonic the Hedgehog', platform: 'Arcade MAME' },
      { id: 'genesis', title: 'Sonic the Hedgehog', platform: 'Sega Genesis' },
      { id: 'gba', title: 'Sonic the Hedgehog', platform: 'Nintendo Game Boy Advance' }
    ];

    expect(filterCandidatesByPlatform(candidates, 'Sega Genesis')).toEqual([
      { id: 'genesis', title: 'Sonic the Hedgehog', platform: 'Sega Genesis' }
    ]);
  });

  it('selects pending numeric choices without changing backend-sourced game IDs', () => {
    const candidates = [
      { id: 'backend-arcade-id', title: 'Sonic the Hedgehog', platform: 'Arcade MAME' },
      { id: 'backend-genesis-id', title: 'Sonic the Hedgehog', platform: 'Sega Genesis' }
    ];

    const selected = selectCandidateByNumericChoice(candidates, '2');

    expect(selected).toBe(candidates[1]);
    expect(selected).toMatchObject({ id: 'backend-genesis-id' });
    expect(selectCandidateByNumericChoice(candidates, '3')).toBeNull();
    expect(selectCandidateByNumericChoice(candidates, 'Genesis')).toBeNull();
  });

  it('creates pending candidate envelopes without accepting invented IDs', () => {
    const envelope = createCandidateEnvelope({
      candidates: [
        { id: 'backend-arcade-id', title: 'Sonic the Hedgehog', platform: 'Arcade MAME' },
        { title: 'Invented Sonic', platform: 'Sega Genesis' },
        { id: 'backend-genesis-id', title: 'Sonic the Hedgehog', platform: 'Sega Genesis' }
      ],
      source: 'backend_resolve',
      originalUserText: 'Sonic the Hedgehog',
      platformHint: 'Sega Genesis',
      createdAt: 1000
    });

    expect(envelope).toMatchObject({
      source: 'backend_resolve',
      state: LORA_CONVERSATION_STATES.ASKING_PLATFORM,
      originalUserText: 'Sonic the Hedgehog',
      platformHint: 'Sega Genesis',
      createdAt: 1000,
      updatedAt: 1000
    });
    expect(envelope.candidates).toHaveLength(2);
    expect(envelope.candidates.map(candidate => candidate.id)).toEqual([
      'backend-arcade-id',
      'backend-genesis-id'
    ]);
  });

  it('does not treat expired candidate state as launchable', () => {
    const envelope = createCandidateEnvelope({
      candidates: [{ id: 'backend-sonic-id', title: 'Sonic the Hedgehog', platform: 'Sega Genesis' }],
      source: 'backend_resolve',
      originalUserText: 'Sonic the Hedgehog Genesis',
      state: LORA_CONVERSATION_STATES.AWAITING_CONFIRMATION,
      createdAt: 1000
    });

    expect(isCandidateEnvelopeFresh(envelope, 1100, 500)).toBe(true);
    expect(isCandidateEnvelopeFresh(envelope, 2000, 500)).toBe(false);
    expect(getLaunchSafeCandidateFromEnvelope(envelope, 'yes', 2000, 500)).toBeNull();
  });

  it('selects numeric choices through the envelope using backend-sourced candidate IDs', () => {
    const envelope = createCandidateEnvelope({
      candidates: [
        { id: 'backend-arcade-id', title: 'Sonic the Hedgehog', platform: 'Arcade MAME' },
        { id: 'backend-genesis-id', title: 'Sonic the Hedgehog', platform: 'Sega Genesis' }
      ],
      source: 'backend_resolve',
      originalUserText: 'Sonic the Hedgehog',
      createdAt: 1000
    });

    const selection = selectCandidateEnvelopeByNumericChoice(envelope, '2', 1100, 5000);

    expect(selection.expired).toBe(false);
    expect(selection.candidate).toMatchObject({ id: 'backend-genesis-id' });
    expect(selection.envelope.selectedCandidate).toMatchObject({ id: 'backend-genesis-id' });
    expect(selection.envelope.state).toBe(LORA_CONVERSATION_STATES.AWAITING_CONFIRMATION);
  });

  it('allows yes only when candidate state is launch-safe', () => {
    const browsingEnvelope = createCandidateEnvelope({
      candidates: [
        { id: 'backend-sonic-id', title: 'Sonic the Hedgehog', platform: 'Sega Genesis' }
      ],
      source: 'backend_search',
      state: LORA_CONVERSATION_STATES.BROWSING,
      originalUserText: 'What Sonic games do we have?',
      createdAt: 1000
    });
    const confirmationEnvelope = createCandidateEnvelope({
      candidates: [
        { id: 'backend-sonic-id', title: 'Sonic the Hedgehog', platform: 'Sega Genesis' }
      ],
      source: 'backend_resolve',
      state: LORA_CONVERSATION_STATES.AWAITING_CONFIRMATION,
      originalUserText: 'Sonic the Hedgehog Genesis',
      createdAt: 1000
    });

    expect(getLaunchSafeCandidateFromEnvelope(browsingEnvelope, 'yes', 1100, 5000)).toBeNull();
    expect(getLaunchSafeCandidateFromEnvelope(confirmationEnvelope, 'yes', 1100, 5000)).toMatchObject({
      id: 'backend-sonic-id'
    });
    expect(getLaunchSafeCandidateFromEnvelope(confirmationEnvelope, 'show me Sonic games', 1100, 5000)).toBeNull();
  });

  it('cancels pending candidate envelopes without leaving launchable state', () => {
    const envelope = createCandidateEnvelope({
      candidates: [{ id: 'backend-sonic-id', title: 'Sonic the Hedgehog', platform: 'Sega Genesis' }],
      source: 'backend_resolve',
      state: LORA_CONVERSATION_STATES.AWAITING_CONFIRMATION,
      createdAt: 1000
    });
    const cancelled = cancelCandidateEnvelope(envelope, 1200);
    const expired = expireCandidateEnvelope(envelope, 1300);

    expect(cancelled.state).toBe(LORA_CONVERSATION_STATES.CANCELLED);
    expect(cancelled.candidates).toEqual([]);
    expect(getLaunchSafeCandidateFromEnvelope(cancelled, 'yes', 1400, 5000)).toBeNull();
    expect(expired).toMatchObject({
      state: LORA_CONVERSATION_STATES.CANCELLED,
      expired: true
    });
  });

  it('keeps browse, search, and count turns out of unsafe launch state', () => {
    expect(looksLikeLibraryDiscoveryTurn('What games do we have with Sonic in them')).toBe(true);
    expect(looksLikeLibraryDiscoveryTurn('how many Super Mario games do we have')).toBe(true);

    const envelope = createCandidateEnvelope({
      candidates: [
        { id: 'backend-sonic-id', title: 'Sonic the Hedgehog', platform: 'Sega Genesis' }
      ],
      source: 'backend_search',
      state: LORA_CONVERSATION_STATES.BROWSING,
      originalUserText: 'What games do we have with Sonic in them?',
      createdAt: 1000
    });

    expect(envelope.state).toBe(LORA_CONVERSATION_STATES.BROWSING);
    expect(getLaunchSafeCandidateFromEnvelope(envelope, 'yes', 1100, 5000)).toBeNull();
  });

  it('resolves "the first one" inside a narrowed Sonic browse context', () => {
    const candidates = [
      { id: 's3', title: 'Sonic the Hedgehog 3', platform: 'Sega Genesis', year: 1994 },
      { id: 's1', title: 'Sonic the Hedgehog', platform: 'Sega Genesis', year: 1991 },
      { id: 's2', title: 'Sonic the Hedgehog 2', platform: 'Sega Genesis', year: 1992 },
      { id: 'gba', title: 'Sonic the Hedgehog', platform: 'Nintendo Game Boy Advance', year: 2006 }
    ];

    expect(isOriginalBrowseSelection('The first one')).toBe(true);
    expect(selectOriginalBrowseCandidate(candidates, 'Sonic the Hedgehog', 'Sega Genesis')).toMatchObject({
      id: 's1',
      title: 'Sonic the Hedgehog',
      platform: 'Sega Genesis'
    });
  });

  it('prefers the exact Genesis base title over Sonic sequels and bundles', async () => {
    await seedPlatformResolverFixture('http://platform-parser-sonic-exact.test');

    const candidates = [
      { id: 'sk1', title: 'Sonic & Knuckles + Sonic The Hedgehog', platform: 'Sega Genesis', year: 1994 },
      { id: 's2', title: 'Sonic the Hedgehog 2', platform: 'Sega Genesis', year: 1992 },
      { id: 's1', title: 'Sonic the Hedgehog', platform: 'Sega Genesis', year: 1991 },
      { id: 'gba', title: 'Sonic the Hedgehog', platform: 'Nintendo Game Boy Advance', year: 2006 }
    ];

    expect(stripOriginalTitleQualifiers('Sonic the Hedgehog the first game')).toBe('Sonic the Hedgehog');
    expect(findExactTitleCandidate(candidates, 'Sonic the Hedgehog the first game', 'Sega Genesis')).toMatchObject({
      id: 's1',
      title: 'Sonic the Hedgehog',
      platform: 'Sega Genesis'
    });
    expect(parseRequestedGame('Sonic the Hedgehog the first game on Genesis')).toMatchObject({
      title: 'Sonic the Hedgehog',
      platform: 'Sega Genesis'
    });
  });
});
