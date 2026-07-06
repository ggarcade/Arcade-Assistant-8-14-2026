import express from 'express';
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import request from 'supertest';
import { afterEach, beforeEach, describe, expect, it, jest } from '@jest/globals';

import geminiChat from '../adapters/gemini.js';
import deweySearchRoutes from '../routes/deweySearch.js';
import { resetDeweySearchCatalogForTests } from '../services/deweySearchV2.js';
import { sanitizeTelemetryForSupabase } from '../services/supabase_client.js';
import { READY_ARCHIVE_PLATFORM_CONTRACTS } from '../../shared/deweyReadyArchivePlatforms.js';

let tempRoot;
let sourcePath;
let cachePath;

function normalizeMediaKey(value) {
  return String(value || '').toLowerCase().replace(/[^a-z0-9\s]/g, ' ').replace(/\s+/g, ' ').trim();
}

function entry({
  title,
  platform,
  mediaType = 'Box - Front',
  filename,
  sourceTree = 'dewey_artwork',
  publisher = '',
  developer = '',
  year = '',
  genre = '',
  description = '',
  series = '',
  maxPlayers = '',
  mediaKind = 'image',
}) {
  return {
    title,
    game_title: title,
    title_key: normalizeMediaKey(title),
    platform,
    image_type: mediaType,
    image_type_key: normalizeMediaKey(mediaType),
    media_type: mediaType,
    media_type_key: normalizeMediaKey(mediaType),
    relative_path: path.posix.join(
      'Dewey Images Artwork for Arcade Assistant General Questions',
      platform,
      mediaType,
      filename || `${title}-01.png`,
    ),
    source_tree: sourceTree,
    media_kind: mediaKind,
    publisher,
    developer,
    year,
    genre,
    description,
    tags: [title, platform, genre].filter(Boolean),
    series,
    max_players: maxPlayers,
  };
}

function writeFixtureIndex(entries) {
  fs.mkdirSync(path.dirname(sourcePath), { recursive: true });
  fs.writeFileSync(sourcePath, JSON.stringify({ entries }, null, 2), 'utf8');
}

function readyArchiveBatchFixtureEntries(contract, title) {
  return [
    entry({
      title,
      platform: 'Arcade',
      mediaType: 'Arcade - Cabinet',
      filename: `${title} Arcade-01.png`,
      description: 'Wrong-platform arcade fixture used to prove explicit archive wording wins.',
    }),
    ...contract.mediaOrder.map((mediaType, index) => entry({
      title,
      platform: contract.platform,
      mediaType,
      filename: `${title}-${index + 1}.${mediaType === 'Video - Snap' ? 'mp4' : 'png'}`,
      mediaKind: mediaType === 'Video - Snap' ? 'video' : 'image',
      description: `${contract.platform} ready archive fixture for ${title}.`,
    })),
  ];
}

function createApp({
  local = true,
  searchMode = 'v2',
  geminiChat: groundedChat,
  arcadeMediaResolver,
  arcadeTitleScanner,
  hardwareResolver,
  archiveSearch,
} = {}) {
  const app = express();
  app.use(express.json());
  app.locals.deweySearchArtIndexPath = sourcePath;
  app.locals.deweySearchCachePath = cachePath;
  if (searchMode !== null) app.locals.deweySearchMode = searchMode;
  if (groundedChat) app.locals.deweySearchGeminiChat = groundedChat;
  if (arcadeMediaResolver) app.locals.deweySearchResolveAllArcadeMedia = arcadeMediaResolver;
  if (arcadeTitleScanner) app.locals.deweySearchScanTextForArcadeTitles = arcadeTitleScanner;
  if (hardwareResolver) app.locals.deweySearchResolveHardwareMediaQuery = hardwareResolver;
  if (archiveSearch) app.locals.deweySearchArchiveSearch = archiveSearch;
  app.use(local ? '/api/local/dewey/search' : '/api/dewey/search', deweySearchRoutes);
  return app;
}

function arcadeGalleryFixture(title, {
  matchType = 'exact',
  matchStrategy = 'title_regex',
  mediaCount = 3,
} = {}) {
  const media = [
    {
      url: `/api/launchbox/image/Arcade/Arcade%20-%20Cabinet/${encodeURIComponent(title)}-01.png`,
      type: 'Cabinet',
      folder: 'Arcade - Cabinet',
      sourceTree: 'dewey_artwork',
      kind: 'image',
    },
    {
      url: `/api/launchbox/video/Arcade/${encodeURIComponent(title)}-01.mp4`,
      poster: `/api/launchbox/image/Arcade/Screenshot%20-%20Gameplay/${encodeURIComponent(title)}-01.png`,
      type: 'Gameplay Video',
      folder: 'Video - Snap',
      sourceTree: 'launchbox_videos',
      kind: 'video',
    },
    {
      url: `/api/launchbox/image/Arcade/Arcade%20-%20Marquee/${encodeURIComponent(title)}-01.png`,
      type: 'Marquee',
      folder: 'Arcade - Marquee',
      sourceTree: 'dewey_artwork',
      kind: 'image',
    },
  ].slice(0, mediaCount);

  return {
    found: true,
    game: {
      title,
      platform: 'Arcade',
      publisher: 'Local Publisher',
      developer: 'Local Developer',
      year: '1985',
      genre: 'Arcade',
      notes: `${title} local arcade gallery fixture.`,
    },
    media,
    diagnostic: {
      reason: 'arcade_media_gallery',
      matchStrategy,
      matchType,
      media_count: media.length,
    },
  };
}

function seedIndex() {
  writeFixtureIndex([
    entry({
      title: 'Super Mario Bros.',
      platform: 'Nintendo Entertainment System',
      mediaType: 'Box - Front',
      filename: 'Super Mario Bros.-01.png',
      publisher: 'Nintendo',
      developer: 'Nintendo',
      year: '1985',
      genre: 'Platform',
      description: 'The NES side-scrolling platformer that made Mario a household cabinet request.',
      series: 'Mario',
      maxPlayers: '2',
    }),
    entry({
      title: 'Pac Man',
      platform: 'Arcade',
      mediaType: 'Arcade - Cabinet',
      filename: 'Pac Man-01.png',
      publisher: 'Namco',
      developer: 'Namco',
      year: '1980',
      genre: 'Maze / Collect',
      description: 'The original arcade maze chase game.',
      series: 'Pac-Man',
      maxPlayers: '2',
    }),
    entry({
      title: 'Galaga',
      platform: 'Arcade',
      mediaType: 'Arcade - Cabinet',
      filename: 'Galaga Arcade-01.png',
      publisher: 'Namco',
      developer: 'Namco',
      year: '1981',
      genre: 'Shooter',
      description: 'The original Galaga arcade cabinet.',
      series: 'Galaga',
      maxPlayers: '2',
    }),
    entry({
      title: 'Pac-Man',
      platform: 'Atari 2600',
      mediaType: 'Box - Front',
      filename: 'Pac-Man Atari 2600-01.png',
      publisher: 'Atari',
      developer: 'Atari',
      year: '1982',
      genre: 'Maze',
      description: 'The Atari 2600 home version of Pac-Man.',
      series: 'Pac-Man',
      maxPlayers: '1',
    }),
    entry({
      title: 'Space Invaders',
      platform: 'Atari 2600',
      mediaType: 'Box - Front',
      filename: 'Space Invaders Atari 2600-01.png',
      publisher: 'Atari',
      developer: 'Atari',
      year: '1980',
      genre: 'Shooter',
      description: 'The Atari 2600 home version of Space Invaders.',
      series: 'Space Invaders',
      maxPlayers: '2',
    }),
    entry({
      title: 'Adventure',
      platform: 'Atari 2600',
      mediaType: 'Box - Front',
      filename: 'Adventure Atari 2600-01.png',
      publisher: 'Atari',
      developer: 'Atari',
      year: '1980',
      genre: 'Adventure',
      description: 'The Atari 2600 adventure fixture.',
      series: 'Adventure',
      maxPlayers: '1',
    }),
    entry({
      title: 'Asteroids',
      platform: 'Atari 2600',
      mediaType: 'Box - Front',
      filename: 'Asteroids Atari 2600-01.png',
      publisher: 'Atari',
      developer: 'Atari',
      year: '1981',
      genre: 'Shooter',
      description: 'The Atari 2600 home version of Asteroids.',
      series: 'Asteroids',
      maxPlayers: '2',
    }),
    entry({
      title: 'Donkey Kong',
      platform: 'Atari 2600',
      mediaType: 'Box - Front',
      filename: 'Donkey Kong Atari 2600-01.png',
      publisher: 'Coleco',
      developer: 'Coleco',
      year: '1982',
      genre: 'Platform',
      description: 'The Atari 2600 home version of Donkey Kong.',
      series: 'Donkey Kong',
      maxPlayers: '1',
    }),
    entry({
      title: 'Galaga',
      platform: 'Atari 7800',
      mediaType: 'Box - Front',
      filename: 'Galaga Atari 7800-01.png',
      publisher: 'Atari',
      developer: 'Atari',
      year: '1984',
      genre: 'Shooter',
      description: 'The Atari 7800 home version of Galaga.',
      series: 'Galaga',
      maxPlayers: '2',
    }),
    entry({
      title: 'Food Fight',
      platform: 'Atari 7800',
      mediaType: 'Box - Front',
      filename: 'Food Fight Atari 7800-01.png',
      publisher: 'Atari',
      developer: 'Atari',
      year: '1986',
      genre: 'Action',
      description: 'The Atari 7800 home version of Food Fight.',
      series: 'Food Fight',
      maxPlayers: '1',
    }),
    entry({
      title: 'Robotron: 2084',
      platform: 'Atari 7800',
      mediaType: 'Box - Front',
      filename: 'Robotron 2084 Atari 7800-01.png',
      publisher: 'Atari',
      developer: 'Atari',
      year: '1987',
      genre: 'Shooter',
      description: 'The Atari 7800 home version of Robotron: 2084.',
      series: 'Robotron',
      maxPlayers: '2',
    }),
    entry({
      title: 'Donkey Kong',
      platform: 'Atari 7800',
      mediaType: 'Box - Front',
      filename: 'Donkey Kong Atari 7800-01.png',
      publisher: 'Atari',
      developer: 'Nintendo',
      year: '1988',
      genre: 'Platform',
      description: 'The Atari 7800 home version of Donkey Kong.',
      series: 'Donkey Kong',
      maxPlayers: '1',
    }),
    entry({
      title: 'California Games',
      platform: 'Atari Lynx',
      mediaType: 'Box - Front',
      filename: 'California Games Atari Lynx-01.png',
      publisher: 'Atari',
      developer: 'Epyx',
      year: '1989',
      genre: 'Sports',
      description: 'The Atari Lynx pack-in sports fixture.',
      series: 'California Games',
      maxPlayers: '4',
    }),
    entry({
      title: 'Blue Lightning',
      platform: 'Atari Lynx',
      mediaType: 'Box - Front',
      filename: 'Blue Lightning Atari Lynx-01.png',
      publisher: 'Atari',
      developer: 'Epyx',
      year: '1989',
      genre: 'Action',
      description: 'The Atari Lynx flight action fixture.',
      series: 'Blue Lightning',
      maxPlayers: '1',
    }),
    entry({
      title: 'Rampage',
      platform: 'Atari Lynx',
      mediaType: 'Box - Front',
      filename: 'Rampage Atari Lynx-01.png',
      publisher: 'Atari',
      developer: 'Atari',
      year: '1990',
      genre: 'Action',
      description: 'The Atari Lynx home version of Rampage.',
      series: 'Rampage',
      maxPlayers: '2',
    }),
    entry({
      title: 'Double Dragon',
      platform: 'Atari Lynx',
      mediaType: 'Box - Front',
      filename: 'Double Dragon Atari Lynx-01.png',
      publisher: 'Telegames',
      developer: 'Technos Japan',
      year: '1993',
      genre: 'Beat em up',
      description: 'The Atari Lynx home version of Double Dragon.',
      series: 'Double Dragon',
      maxPlayers: '2',
    }),
    entry({
      title: 'Pac-Man',
      platform: 'Nintendo Entertainment System',
      mediaType: 'Box - Front',
      filename: 'Pac-Man NES-01.png',
      publisher: 'Tengen',
      developer: 'Namco',
      year: '1990',
      genre: 'Maze',
      description: 'The NES home version of Pac-Man.',
      series: 'Pac-Man',
      maxPlayers: '2',
    }),
    entry({
      title: 'The Legend of Zelda',
      platform: 'Nintendo Entertainment System',
      mediaType: 'Box - Front',
      filename: 'The Legend of Zelda-01.png',
      publisher: 'Nintendo',
      developer: 'Nintendo R&D4',
      year: '1986',
      genre: 'Action / Adventure',
      description: 'The original NES adventure that introduced Hyrule.',
      series: 'The Legend of Zelda',
      maxPlayers: '1',
    }),
    entry({
      title: 'Super Mario World',
      platform: 'Super Nintendo Entertainment System',
      mediaType: 'Box - Front',
      filename: 'Super Mario World-01.png',
      publisher: 'Nintendo',
      developer: 'Nintendo EAD',
      year: '1990',
      genre: 'Platform',
      description: 'The SNES pack-in platformer.',
      series: 'Mario',
      maxPlayers: '2',
    }),
    entry({
      title: 'Super Metroid',
      platform: 'Super Nintendo Entertainment System',
      mediaType: 'Box - Front',
      filename: 'Super Metroid-01.png',
      publisher: 'Nintendo',
      developer: 'Nintendo R&D1',
      year: '1994',
      genre: 'Action / Adventure',
      description: 'The SNES exploration action game.',
      series: 'Metroid',
      maxPlayers: '1',
    }),
    entry({
      title: 'NBA Jam',
      platform: 'Super Nintendo Entertainment System',
      mediaType: 'Box - Front',
      filename: 'NBA Jam SNES-01.png',
      publisher: 'Acclaim',
      developer: 'Iguana Entertainment',
      year: '1994',
      genre: 'Sports',
      description: 'The SNES home version of NBA Jam.',
      series: 'NBA Jam',
      maxPlayers: '4',
    }),
    entry({
      title: 'Sonic the Hedgehog',
      platform: 'Sega Genesis',
      mediaType: 'Box - Front',
      filename: 'Sonic the Hedgehog-01.png',
      publisher: 'Sega',
      developer: 'Sonic Team',
      year: '1991',
      genre: 'Platform',
      description: 'Sega Genesis platformer starring Sonic.',
      series: 'Sonic',
      maxPlayers: '1',
    }),
    entry({
      title: 'Golden Axe',
      platform: 'Sega Genesis',
      mediaType: 'Box - Front',
      filename: 'Golden Axe-01.png',
      publisher: 'Sega',
      developer: 'Sega',
      year: '1989',
      genre: 'Beat em up',
      description: 'Sega Genesis home version of Golden Axe.',
      series: 'Golden Axe',
      maxPlayers: '2',
    }),
    entry({
      title: 'Altered Beast',
      platform: 'Sega Genesis',
      mediaType: 'Box - Front',
      filename: 'Altered Beast-01.png',
      publisher: 'Sega',
      developer: 'Sega',
      year: '1989',
      genre: 'Action',
      description: 'Sega Genesis home version of Altered Beast.',
      series: 'Altered Beast',
      maxPlayers: '2',
    }),
    entry({
      title: 'NBA Jam',
      platform: 'Sega Genesis',
      mediaType: 'Box - Front',
      filename: 'NBA Jam Genesis-01.png',
      publisher: 'Acclaim',
      developer: 'Iguana Entertainment',
      year: '1994',
      genre: 'Sports',
      description: 'The Sega Genesis home version of NBA Jam.',
      series: 'NBA Jam',
      maxPlayers: '4',
    }),
    entry({
      title: 'Crazy Taxi',
      platform: 'Sega Dreamcast',
      mediaType: 'Box - Front',
      filename: 'Crazy Taxi Dreamcast-01.png',
      publisher: 'Sega',
      developer: 'Hitmaker',
      year: '2000',
      genre: 'Driving',
      description: 'The Dreamcast home version of Crazy Taxi.',
      series: 'Crazy Taxi',
      maxPlayers: '1',
    }),
    entry({
      title: 'Sonic Adventure',
      platform: 'Sega Dreamcast',
      mediaType: 'Box - Front',
      filename: 'Sonic Adventure Dreamcast-01.png',
      publisher: 'Sega',
      developer: 'Sonic Team',
      year: '1999',
      genre: 'Platform',
      description: 'The Dreamcast Sonic launch-era adventure.',
      series: 'Sonic',
      maxPlayers: '1',
    }),
    entry({
      title: 'Soulcalibur',
      platform: 'Sega Dreamcast',
      mediaType: 'Box - Front',
      filename: 'Soulcalibur Dreamcast-01.png',
      publisher: 'Namco',
      developer: 'Project Soul',
      year: '1999',
      genre: 'Fighting',
      description: 'The Dreamcast weapon fighter showcase.',
      series: 'Soulcalibur',
      maxPlayers: '2',
    }),
    entry({
      title: 'Metroid Prime',
      platform: 'Nintendo GameCube',
      mediaType: 'Box - Front',
      filename: 'Metroid Prime-01.png',
      publisher: 'Nintendo',
      developer: 'Retro Studios',
      year: '2002',
      genre: 'Action / Adventure',
      description: 'The GameCube first-person adventure fixture.',
      series: 'Metroid',
      maxPlayers: '1',
    }),
    entry({
      title: 'Super Smash Bros. Melee',
      platform: 'Nintendo GameCube',
      mediaType: 'Box - Front',
      filename: 'Super Smash Bros. Melee-01.png',
      publisher: 'Nintendo',
      developer: 'HAL Laboratory',
      year: '2001',
      genre: 'Fighting',
      description: 'The GameCube platform fighter fixture.',
      series: 'Super Smash Bros.',
      maxPlayers: '4',
    }),
    entry({
      title: 'Mario Kart: Double Dash!!',
      platform: 'Nintendo GameCube',
      mediaType: 'Box - Front',
      filename: 'Mario Kart Double Dash-01.png',
      publisher: 'Nintendo',
      developer: 'Nintendo EAD',
      year: '2003',
      genre: 'Racing',
      description: 'The GameCube Mario Kart fixture.',
      series: 'Mario Kart',
      maxPlayers: '4',
    }),
    entry({
      title: 'F-Zero GX',
      platform: 'Nintendo GameCube',
      mediaType: 'Box - Front',
      filename: 'F-Zero GX-01.png',
      publisher: 'Nintendo',
      developer: 'Amusement Vision',
      year: '2003',
      genre: 'Racing',
      description: 'The GameCube futuristic racing fixture.',
      series: 'F-Zero',
      maxPlayers: '4',
    }),
    entry({
      title: "Bonk's Adventure",
      platform: 'NEC TurboGrafx-16',
      mediaType: 'Box - Front',
      filename: 'Bonks Adventure TG16-01.png',
      publisher: 'NEC',
      developer: 'Red Company',
      year: '1990',
      genre: 'Platform',
      description: 'The TurboGrafx-16 mascot platformer fixture.',
      series: 'Bonk',
      maxPlayers: '1',
    }),
    entry({
      title: 'Blazing Lazers',
      platform: 'NEC TurboGrafx-16',
      mediaType: 'Box - Front',
      filename: 'Blazing Lazers TG16-01.png',
      publisher: 'Hudson Soft',
      developer: 'Compile',
      year: '1989',
      genre: 'Shooter',
      description: 'The TurboGrafx-16 vertical shooter fixture.',
      series: 'Blazing Lazers',
      maxPlayers: '1',
    }),
    entry({
      title: 'R-Type',
      platform: 'NEC TurboGrafx-16',
      mediaType: 'Box - Front',
      filename: 'R-Type TG16-01.png',
      publisher: 'NEC',
      developer: 'Irem',
      year: '1989',
      genre: 'Shooter',
      description: 'The TurboGrafx-16 home version of R-Type.',
      series: 'R-Type',
      maxPlayers: '1',
    }),
    entry({
      title: 'Splatterhouse',
      platform: 'NEC TurboGrafx-16',
      mediaType: 'Box - Front',
      filename: 'Splatterhouse TG16-01.png',
      publisher: 'Namco',
      developer: 'Namco',
      year: '1990',
      genre: 'Action',
      description: 'The TurboGrafx-16 arcade conversion fixture.',
      series: 'Splatterhouse',
      maxPlayers: '1',
    }),
    entry({
      title: "Galaga '90",
      platform: 'NEC TurboGrafx-16',
      mediaType: 'Box - Front',
      filename: 'Galaga 90 TG16-01.png',
      publisher: 'NEC',
      developer: 'Namco',
      year: '1990',
      genre: 'Shooter',
      description: 'The TurboGrafx-16 Galaga sequel fixture.',
      series: 'Galaga',
      maxPlayers: '1',
    }),
    entry({
      title: 'Akumajou Dracula X - Chi no Rondo (Japan)',
      platform: 'NEC TurboGrafx-CD',
      mediaType: 'Box - Front',
      filename: 'Akumajou Dracula X - Chi no Rondo (Japan)-01.png',
      publisher: 'Konami',
      developer: 'Konami',
      year: '1993',
      genre: 'Action',
      description: 'The TurboGrafx-CD archive fixture for Rondo of Blood.',
      series: 'Castlevania',
      maxPlayers: '1',
    }),
    entry({
      title: 'Akumajou Dracula X - Chi no Rondo (Japan)',
      platform: 'NEC TurboGrafx-CD',
      mediaType: 'Video - Snap',
      filename: 'Akumajou Dracula X - Chi no Rondo (Japan)-01.mp4',
      mediaKind: 'video',
    }),
    entry({
      title: 'Akumajou Dracula X - Chi no Rondo (Japan)',
      platform: 'NEC TurboGrafx-CD',
      mediaType: 'Screenshot - Game Title',
      filename: 'Akumajou Dracula X - Chi no Rondo (Japan)-01.png',
    }),
    entry({
      title: 'Akumajou Dracula X - Chi no Rondo (Japan)',
      platform: 'NEC TurboGrafx-CD',
      mediaType: 'Disc',
      filename: 'Akumajou Dracula X - Chi no Rondo (Japan)-01.png',
    }),
    entry({
      title: 'Akumajou Dracula X - Chi no Rondo (Japan)',
      platform: 'NEC TurboGrafx-CD',
      mediaType: 'Clear Logo',
      filename: 'Akumajou Dracula X - Chi no Rondo (Japan)-01.png',
    }),
    entry({
      title: 'Gate of Thunder (Japan)',
      platform: 'NEC TurboGrafx-CD',
      mediaType: 'Video - Snap',
      filename: 'Gate of Thunder (Japan)-01.mp4',
      mediaKind: 'video',
    }),
    entry({
      title: 'R-Type Complete (Japan)',
      platform: 'NEC TurboGrafx-CD',
      mediaType: 'Screenshot - Game Title',
      filename: 'R-Type Complete (Japan)-01.png',
    }),
    entry({
      title: 'Lords of Thunder (USA)',
      platform: 'NEC TurboGrafx-CD',
      mediaType: 'Disc',
      filename: 'Lords of Thunder (USA)-01.png',
    }),
    entry({
      title: '007 - GoldenEye (USA)',
      platform: 'Nintendo 64',
      mediaType: 'Box - Front',
      filename: '007 - GoldenEye (USA)-01.png',
      publisher: 'Nintendo',
      developer: 'Rare',
      year: '1997',
      genre: 'Shooter',
      description: 'The N64 archive-only fixture for GoldenEye.',
      series: 'GoldenEye',
      maxPlayers: '4',
    }),
    entry({
      title: '007 - GoldenEye (USA)',
      platform: 'Nintendo 64',
      mediaType: 'Video - Snap',
      filename: '007 - GoldenEye (USA)-01.mp4',
      mediaKind: 'video',
    }),
    entry({
      title: '007 - GoldenEye (USA)',
      platform: 'Nintendo 64',
      mediaType: 'Screenshot - Game Title',
      filename: '007 - GoldenEye (USA)-01.png',
    }),
    entry({
      title: '007 - GoldenEye (USA)',
      platform: 'Nintendo 64',
      mediaType: 'Clear Logo',
      filename: '007 - GoldenEye (USA)-01.png',
    }),
    entry({
      title: '007 - GoldenEye (USA)',
      platform: 'Nintendo 64',
      mediaType: 'Cart - Front',
      filename: '007 - GoldenEye (USA)-01.png',
    }),
    entry({
      title: 'Super Mario 64 (USA)',
      platform: 'Nintendo 64',
      mediaType: 'Video - Snap',
      filename: 'Super Mario 64 (USA)-01.mp4',
      mediaKind: 'video',
    }),
    entry({
      title: 'Legend of Zelda, The - Ocarina of Time (USA) (Rev B)',
      platform: 'Nintendo 64',
      mediaType: 'Screenshot - Game Title',
      filename: 'Legend of Zelda, The - Ocarina of Time (USA) (Rev B)-01.png',
    }),
    entry({
      title: 'Mario Kart 64 (USA)',
      platform: 'Nintendo 64',
      mediaType: 'Clear Logo',
      filename: 'Mario Kart 64 (USA)-01.png',
    }),
    entry({
      title: 'New Super Mario Bros. (USA)',
      platform: 'Nintendo DS',
      mediaType: 'Box - Front',
      filename: 'New Super Mario Bros. (USA)-01.png',
      publisher: 'Nintendo',
      developer: 'Nintendo',
      year: '2006',
      genre: 'Platformer',
      description: 'The Nintendo DS archive-only fixture for New Super Mario Bros.',
      series: 'Mario',
      maxPlayers: '2',
    }),
    entry({
      title: 'New Super Mario Bros. (USA)',
      platform: 'Nintendo DS',
      mediaType: 'Video - Snap',
      filename: 'New Super Mario Bros. (USA)-01.mp4',
      mediaKind: 'video',
    }),
    entry({
      title: 'New Super Mario Bros. (USA)',
      platform: 'Nintendo DS',
      mediaType: 'Screenshot - Game Title',
      filename: 'New Super Mario Bros. (USA)-01.png',
    }),
    entry({
      title: 'New Super Mario Bros. (USA)',
      platform: 'Nintendo DS',
      mediaType: 'Clear Logo',
      filename: 'New Super Mario Bros. (USA)-01.png',
    }),
    entry({
      title: 'Mario Kart DS',
      platform: 'Nintendo DS',
      mediaType: 'Video - Snap',
      filename: 'Mario Kart DS-01.mp4',
      mediaKind: 'video',
    }),
    entry({
      title: 'Mario Kart DS',
      platform: 'Nintendo DS',
      mediaType: 'Cart - Front',
      filename: 'Mario Kart DS-01.png',
    }),
    entry({
      title: 'Legend of Zelda, The - Phantom Hourglass (USA) (En,Fr,Es)',
      platform: 'Nintendo DS',
      mediaType: 'Screenshot - Game Title',
      filename: 'Legend of Zelda, The - Phantom Hourglass (USA) (En,Fr,Es)-01.png',
    }),
    entry({
      title: 'Pokemon Diamond (U)',
      platform: 'Nintendo DS',
      mediaType: 'Clear Logo',
      filename: 'Pokemon Diamond (U)-01.png',
    }),
    entry({
      title: 'The Legend of Zelda_ Breath of the Wild (USA)',
      platform: 'Nintendo Switch',
      mediaType: 'Box - Front',
      filename: 'The Legend of Zelda_ Breath of the Wild (USA)-01.png',
      publisher: 'Nintendo',
      developer: 'Nintendo EPD',
      year: '2017',
      genre: 'Action-adventure',
      description: 'The Nintendo Switch archive-only fixture for Breath of the Wild.',
      series: 'The Legend of Zelda',
      maxPlayers: '1',
    }),
    entry({
      title: 'The Legend of Zelda_ Breath of the Wild (USA)',
      platform: 'Nintendo Switch',
      mediaType: 'Screenshot - Game Title',
      filename: 'The Legend of Zelda_ Breath of the Wild (USA)-01.png',
    }),
    entry({
      title: 'Super Mario Odyssey (USA)',
      platform: 'Nintendo Switch',
      mediaType: 'Screenshot - Game Title',
      filename: 'Super Mario Odyssey (USA)-01.png',
    }),
    entry({
      title: 'Mario Kart 8 Deluxe (USA)',
      platform: 'Nintendo Switch',
      mediaType: 'Screenshot - Gameplay',
      filename: 'Mario Kart 8 Deluxe (USA)-01.png',
    }),
    entry({
      title: 'Animal Crossing_ New Horizons (USA)',
      platform: 'Nintendo Switch',
      mediaType: 'Cart - Front',
      filename: 'Animal Crossing_ New Horizons (USA)-01.png',
    }),
    entry({
      title: 'Metroid Dread (USA)',
      platform: 'Nintendo Switch',
      mediaType: 'Box - Front',
      filename: 'Metroid Dread (USA)-01.png',
    }),
    entry({
      title: 'Axiom Verge (USA)',
      platform: 'Nintendo Switch',
      mediaType: 'Clear Logo',
      filename: 'Axiom Verge (USA)-01.png',
    }),
    entry({
      title: 'Wii Sports (USA)',
      platform: 'Nintendo Wii',
      mediaType: 'Box - Front',
      filename: 'Wii Sports (USA)-01.png',
      publisher: 'Nintendo',
      developer: 'Nintendo EAD',
      year: '2006',
      genre: 'Sports',
      description: 'The Nintendo Wii archive-only fixture for Wii Sports.',
      series: 'Wii',
      maxPlayers: '4',
    }),
    entry({
      title: 'Wii Sports (USA)',
      platform: 'Nintendo Wii',
      mediaType: 'Video - Snap',
      filename: 'Wii Sports (USA)-01.mp4',
      mediaKind: 'video',
    }),
    entry({
      title: 'Wii Sports (USA)',
      platform: 'Nintendo Wii',
      mediaType: 'Screenshot - Game Title',
      filename: 'Wii Sports (USA)-01.png',
    }),
    entry({
      title: 'Wii Sports (USA)',
      platform: 'Nintendo Wii',
      mediaType: 'Disc',
      filename: 'Wii Sports (USA)-01.png',
    }),
    entry({
      title: 'Wii Sports (USA)',
      platform: 'Nintendo Wii',
      mediaType: 'Clear Logo',
      filename: 'Wii Sports (USA)-01.png',
    }),
    entry({
      title: 'Super Mario Galaxy (USA)',
      platform: 'Nintendo Wii',
      mediaType: 'Video - Snap',
      filename: 'Super Mario Galaxy (USA)-01.mp4',
      mediaKind: 'video',
    }),
    entry({
      title: 'Legend of Zelda, The - Twilight Princess (USA)',
      platform: 'Nintendo Wii',
      mediaType: 'Screenshot - Game Title',
      filename: 'Legend of Zelda, The - Twilight Princess (USA)-01.png',
    }),
    entry({
      title: 'Metroid Prime Trilogy (USA)',
      platform: 'Nintendo Wii',
      mediaType: 'Disc',
      filename: 'Metroid Prime Trilogy (USA)-01.png',
    }),
    entry({
      title: 'World of Goo (USA)',
      platform: 'Nintendo WiiWare',
      mediaType: 'Box - Front',
      filename: 'World of Goo (USA)-01.png',
      publisher: '2D Boy',
      developer: '2D Boy',
      year: '2008',
      genre: 'Puzzle',
      description: 'The Nintendo WiiWare archive-only fixture for World of Goo.',
    }),
    entry({
      title: 'World of Goo (USA)',
      platform: 'Nintendo WiiWare',
      mediaType: 'Video - Snap',
      filename: 'World of Goo (USA)-01.mp4',
      mediaKind: 'video',
    }),
    entry({
      title: 'World of Goo (USA)',
      platform: 'Nintendo WiiWare',
      mediaType: 'Clear Logo',
      filename: 'World of Goo (USA)-01.png',
    }),
    entry({
      title: 'Alien Crush Returns (USA)',
      platform: 'Nintendo WiiWare',
      mediaType: 'Video - Snap',
      filename: 'Alien Crush Returns (USA)-01.mp4',
      mediaKind: 'video',
    }),
    entry({
      title: 'Adventure Island - The Beginning (USA)',
      platform: 'Nintendo WiiWare',
      mediaType: 'Box - Front',
      filename: 'Adventure Island - The Beginning (USA)-01.png',
    }),
    entry({
      title: '2 Fast 4 Gnomz (USA)',
      platform: 'Nintendo WiiWare',
      mediaType: 'Clear Logo',
      filename: '2 Fast 4 Gnomz (USA)-01.png',
    }),
    entry({
      title: 'Castlevania - The Adventure Re Birth (USA)',
      platform: 'Nintendo WiiWare',
      mediaType: 'Box - Front',
      filename: 'Castlevania - The Adventure Re Birth (USA)-01.png',
    }),
    entry({
      title: 'Axiom Verge',
      platform: 'Nintendo Wii U Ware',
      mediaType: 'Clear Logo',
      filename: 'Axiom Verge-01.png',
      publisher: 'Thomas Happ Games',
      developer: 'Thomas Happ Games',
      year: '2016',
      genre: 'Action',
      description: 'The Nintendo Wii U Ware archive-only fixture for Axiom Verge.',
    }),
    entry({
      title: '1001 Spikes',
      platform: 'Nintendo Wii U Ware',
      mediaType: 'Clear Logo',
      filename: '1001 Spikes-01.png',
    }),
    entry({
      title: '140',
      platform: 'Nintendo Wii U Ware',
      mediaType: 'Clear Logo',
      filename: '140-01.png',
    }),
    entry({
      title: '6180 The Moon',
      platform: 'Nintendo Wii U Ware',
      mediaType: 'Clear Logo',
      filename: '6180 The Moon-01.png',
    }),
    entry({
      title: '3Souls',
      platform: 'Nintendo Wii U Ware',
      mediaType: 'Clear Logo',
      filename: '3Souls-01.png',
    }),
    entry({
      title: 'Earthbound (VC-SNES)',
      platform: 'Nintendo Wii U VC',
      mediaType: 'Video - Snap',
      filename: 'Earthbound (VC-SNES)-01.mp4',
      mediaKind: 'video',
      publisher: 'Nintendo',
      developer: 'Ape / HAL Laboratory',
      year: '2013',
      genre: 'RPG',
      description: 'The Nintendo Wii U VC archive-only fixture for Earthbound.',
    }),
    entry({
      title: 'Earthbound (VC-SNES)',
      platform: 'Nintendo Wii U VC',
      mediaType: 'Clear Logo',
      filename: 'Earthbound (VC-SNES)-01.png',
    }),
    entry({
      title: 'Donkey Kong 64 (VC-N64)',
      platform: 'Nintendo Wii U VC',
      mediaType: 'Video - Snap',
      filename: 'Donkey Kong 64 (VC-N64)-01.mp4',
      mediaKind: 'video',
    }),
    entry({
      title: 'Donkey Kong 64 (VC-N64)',
      platform: 'Nintendo Wii U VC',
      mediaType: 'Clear Logo',
      filename: 'Donkey Kong 64 (VC-N64)-01.png',
    }),
    entry({
      title: 'Mario Kart DS (VC-DS)',
      platform: 'Nintendo Wii U VC',
      mediaType: 'Video - Snap',
      filename: 'Mario Kart DS (VC-DS)-01.mp4',
      mediaKind: 'video',
    }),
    entry({
      title: 'Mario Kart DS (VC-DS)',
      platform: 'Nintendo Wii U VC',
      mediaType: 'Clear Logo',
      filename: 'Mario Kart DS (VC-DS)-01.png',
    }),
    entry({
      title: 'Adventures of Bayou Billy, The (VC-NES)',
      platform: 'Nintendo Wii U VC',
      mediaType: 'Clear Logo',
      filename: 'Adventures of Bayou Billy, The (VC-NES)-01.png',
    }),
    entry({
      title: 'Balloon Fight (VC-NES)',
      platform: 'Nintendo Wii U VC',
      mediaType: 'Video - Snap',
      filename: 'Balloon Fight (VC-NES)-01.mp4',
      mediaKind: 'video',
    }),
    entry({
      title: 'Balloon Fight (VC-NES)',
      platform: 'Nintendo Wii U VC',
      mediaType: 'Clear Logo',
      filename: 'Balloon Fight (VC-NES)-01.png',
    }),
    entry({
      title: 'Mario Kart 8',
      platform: 'Nintendo Wii U',
      mediaType: 'Box - Front',
      filename: 'Mario Kart 8-01.png',
    }),
    entry({
      title: 'F-Zero X Expansion Kit',
      platform: 'Nintendo 64 DD',
      mediaType: 'Box - Front',
      filename: 'F-Zero X Expansion Kit-01.png',
    }),
    entry({
      title: 'F-Zero X Expansion Kit',
      platform: 'Nintendo 64 DD',
      mediaType: 'Video - Snap',
      filename: 'F-Zero X Expansion Kit-01.mp4',
      mediaKind: 'video',
    }),
    entry({
      title: 'F-Zero X Expansion Kit',
      platform: 'Nintendo 64 DD',
      mediaType: 'Clear Logo',
      filename: 'F-Zero X Expansion Kit-01.png',
    }),
    entry({
      title: 'Mario Artist Paint Studio',
      platform: 'Nintendo 64 DD',
      mediaType: 'Video - Snap',
      filename: 'Mario Artist Paint Studio-01.mp4',
      mediaKind: 'video',
    }),
    entry({
      title: 'Sim City 64',
      platform: 'Nintendo 64 DD',
      mediaType: 'Clear Logo',
      filename: 'Sim City 64-01.png',
    }),
    entry({
      title: 'Kyojin no Doshin',
      platform: 'Nintendo 64 DD',
      mediaType: 'Box - Front',
      filename: 'Kyojin no Doshin-01.png',
    }),
    entry({
      title: 'Sonic CD (USA)',
      platform: 'Sega CD',
      mediaType: 'Box - Front',
      filename: 'Sonic CD (USA)-01.png',
      publisher: 'Sega',
      developer: 'Sonic Team',
      year: '1993',
      genre: 'Platformer',
      description: 'The Sega CD archive-only fixture for Sonic CD.',
      series: 'Sonic the Hedgehog',
      maxPlayers: '1',
    }),
    entry({
      title: 'Sonic CD (USA)',
      platform: 'Sega CD',
      mediaType: 'Video - Snap',
      filename: 'Sonic CD (USA)-01.mp4',
      mediaKind: 'video',
    }),
    entry({
      title: 'Sonic CD (USA)',
      platform: 'Sega CD',
      mediaType: 'Screenshot - Game Title',
      filename: 'Sonic CD (USA)-01.png',
    }),
    entry({
      title: 'Sonic CD (USA)',
      platform: 'Sega CD',
      mediaType: 'Clear Logo',
      filename: 'Sonic CD (USA)-01.png',
    }),
    entry({
      title: 'Batman Returns (Sega CD) (U)',
      platform: 'Sega CD',
      mediaType: 'Video - Snap',
      filename: 'Batman Returns (Sega CD) (U)-01.mp4',
      mediaKind: 'video',
    }),
    entry({
      title: 'Ecco the Dolphin (U)',
      platform: 'Sega CD',
      mediaType: 'Screenshot - Game Title',
      filename: 'Ecco the Dolphin (U)-01.png',
    }),
    entry({
      title: 'Iron Helix (USA)',
      platform: 'Sega CD',
      mediaType: 'Disc',
      filename: 'Iron Helix-01.png',
    }),
    entry({
      title: 'Lawnmower Man, The (USA)',
      platform: 'Sega CD',
      mediaType: 'Box - Front',
      filename: 'Lawnmower Man, The (USA)-01.png',
    }),
    entry({
      title: 'NiGHTS into Dreams (USA)',
      platform: 'Sega Saturn',
      mediaType: 'Box - Front',
      filename: 'NiGHTS into Dreams (USA)-01.png',
      publisher: 'Sega',
      developer: 'Sonic Team',
      year: '1996',
      genre: 'Action',
      description: 'The Saturn archive-only fixture for NiGHTS into Dreams.',
      series: 'NiGHTS',
      maxPlayers: '1',
    }),
    entry({
      title: 'NiGHTS into Dreams (USA)',
      platform: 'Sega Saturn',
      mediaType: 'Video - Snap',
      filename: 'NiGHTS into Dreams (USA)-01.mp4',
      mediaKind: 'video',
    }),
    entry({
      title: 'NiGHTS into Dreams (USA)',
      platform: 'Sega Saturn',
      mediaType: 'Screenshot - Game Title',
      filename: 'NiGHTS into Dreams (USA)-01.png',
    }),
    entry({
      title: 'NiGHTS into Dreams (USA)',
      platform: 'Sega Saturn',
      mediaType: 'Clear Logo',
      filename: 'NiGHTS into Dreams (USA)-01.png',
    }),
    entry({
      title: 'Panzer Dragoon (USA)',
      platform: 'Sega Saturn',
      mediaType: 'Video - Snap',
      filename: 'Panzer Dragoon (USA)-01.mp4',
      mediaKind: 'video',
    }),
    entry({
      title: 'Virtua Fighter 2 (USA)',
      platform: 'Sega Saturn',
      mediaType: 'Screenshot - Game Title',
      filename: 'Virtua Fighter 2 (USA)-01.png',
    }),
    entry({
      title: 'Daytona USA (USA)',
      platform: 'Sega Saturn',
      mediaType: 'Box - Front',
      filename: 'Daytona USA (USA)-01.png',
    }),
    entry({
      title: 'Guardian Heroes (USA)',
      platform: 'Sega Saturn',
      mediaType: 'Clear Logo',
      filename: 'Guardian Heroes (USA)-01.png',
    }),
    entry({
      title: 'Alien vs Predator (USA)',
      platform: 'Atari Jaguar',
      mediaType: 'Box - Front',
      filename: 'Alien vs Predator (USA)-01.png',
      publisher: 'Atari',
      developer: 'Rebellion Developments',
      year: '1994',
      genre: 'First-person shooter',
      description: 'The Atari Jaguar archive-only fixture for Alien vs Predator.',
      series: 'Alien vs Predator',
      maxPlayers: '1',
    }),
    entry({
      title: 'Alien vs Predator (USA)',
      platform: 'Atari Jaguar',
      mediaType: 'Video - Snap',
      filename: 'Alien vs Predator (USA)-01.mp4',
      mediaKind: 'video',
    }),
    entry({
      title: 'Alien vs Predator (USA)',
      platform: 'Atari Jaguar',
      mediaType: 'Screenshot - Game Title',
      filename: 'Alien vs Predator (USA)-01.png',
    }),
    entry({
      title: 'Alien vs Predator (USA)',
      platform: 'Atari Jaguar',
      mediaType: 'Clear Logo',
      filename: 'Alien vs Predator (USA)-01.png',
    }),
    entry({
      title: 'Tempest 2000 (USA)',
      platform: 'Atari Jaguar',
      mediaType: 'Video - Snap',
      filename: 'Tempest 2000 (USA)-01.mp4',
      mediaKind: 'video',
    }),
    entry({
      title: 'Rayman (USA)',
      platform: 'Atari Jaguar',
      mediaType: 'Screenshot - Game Title',
      filename: 'Rayman (USA)-01.png',
    }),
    entry({
      title: 'Doom (USA)',
      platform: 'Atari Jaguar',
      mediaType: 'Cart - Front',
      filename: 'Doom (USA)-01.png',
    }),
    entry({
      title: 'Alone in the Dark (USA)',
      platform: 'Panasonic 3DO',
      mediaType: 'Box - Front',
      filename: 'Alone in the Dark (USA)-01.png',
      publisher: 'Interplay',
      developer: 'Infogrames',
      year: '1994',
      genre: 'Survival horror',
      description: 'The Panasonic 3DO archive-only fixture for Alone in the Dark.',
      series: 'Alone in the Dark',
      maxPlayers: '1',
    }),
    entry({
      title: 'Alone in the Dark (USA)',
      platform: 'Panasonic 3DO',
      mediaType: 'Video - Snap',
      filename: 'Alone in the Dark (USA)-01.mp4',
      mediaKind: 'video',
    }),
    entry({
      title: 'Alone in the Dark (USA)',
      platform: 'Panasonic 3DO',
      mediaType: 'Clear Logo',
      filename: 'Alone in the Dark (USA)-01.png',
    }),
    entry({
      title: 'Road Rash (USA)',
      platform: 'Panasonic 3DO',
      mediaType: 'Video - Snap',
      filename: 'Road Rash (USA)-01.mp4',
      mediaKind: 'video',
    }),
    entry({
      title: 'Gex (USA)',
      platform: 'Panasonic 3DO',
      mediaType: 'Clear Logo',
      filename: 'Gex (USA)-01.png',
    }),
    entry({
      title: 'BattleSport (USA)',
      platform: 'Panasonic 3DO',
      mediaType: 'Box - Front',
      filename: 'BattleSport (USA)-01.png',
    }),
    entry({
      title: 'Brain Dead 13 Starring Fritz (USA) (Disc 1 of 2)',
      platform: 'Panasonic 3DO',
      mediaType: 'Box - Front',
      filename: 'Brain Dead 13 Starring Fritz (USA) (Disc 1 of 2)-01.png',
    }),
    entry({
      title: 'Brain Dead 13 Starring Fritz (USA) (Disc 2 of 2)',
      platform: 'Panasonic 3DO',
      mediaType: 'Video - Snap',
      filename: 'Brain Dead 13 Starring Fritz (USA) (Disc 2 of 2)-01.mp4',
      mediaKind: 'video',
    }),
    entry({
      title: 'BladeForce (USA)',
      platform: 'Panasonic 3DO',
      mediaType: 'Box - Front',
      filename: 'BladeForce (USA)-01.png',
    }),
    entry({
      title: 'Dungeons of Daggorath (Tandy)',
      platform: 'Tandy TRS-80 Color Computer',
      mediaType: 'Video - Snap',
      filename: 'Dungeons of Daggorath (Tandy)-01.mp4',
      mediaKind: 'video',
      publisher: 'Tandy',
      year: '1982',
      genre: 'Dungeon crawler',
      description: 'The Tandy TRS-80 Color Computer archive-only fixture for Dungeons of Daggorath.',
    }),
    entry({
      title: 'Dungeons of Daggorath (1982) (26-3093) (Tandy)',
      platform: 'Tandy TRS-80 Color Computer',
      mediaType: 'Screenshot - Game Title',
      filename: 'Dungeons of Daggorath (1982) (26-3093) (Tandy)-01.jpg',
    }),
    entry({
      title: 'Dungeons of Daggorath (Tandy)',
      platform: 'Tandy TRS-80 Color Computer',
      mediaType: 'Clear Logo',
      filename: 'Dungeons of Daggorath (Tandy)-01.png',
    }),
    entry({
      title: 'Megabug (Tandy)',
      platform: 'Tandy TRS-80 Color Computer',
      mediaType: 'Video - Snap',
      filename: 'Megabug (Tandy)-01.mp4',
      mediaKind: 'video',
    }),
    entry({
      title: 'Mega-Bug (1982) (26-3076) (Tandy)',
      platform: 'Tandy TRS-80 Color Computer',
      mediaType: 'Screenshot - Game Title',
      filename: 'Mega-Bug (1982) (26-3076) (Tandy)-01.jpg',
    }),
    entry({
      title: 'Frogger (The Cornsoft Group)',
      platform: 'Tandy TRS-80 Color Computer',
      mediaType: 'Video - Snap',
      filename: 'Frogger (The Cornsoft Group)-01.mp4',
      mediaKind: 'video',
    }),
    entry({
      title: 'Zaxxon (Datasoft )',
      platform: 'Tandy TRS-80 Color Computer',
      mediaType: 'Clear Logo',
      filename: 'Zaxxon (Datasoft )-01.png',
    }),
    entry({
      title: 'Black Sanctum, The (Mark Data Products)',
      platform: 'Tandy TRS-80 Color Computer',
      mediaType: 'Clear Logo',
      filename: 'Black Sanctum, The (Mark Data Products)-01.png',
    }),
    entry({
      title: 'Halo 2 (USA)',
      platform: 'Microsoft Xbox',
      mediaType: 'Box - Front',
      filename: 'Halo 2 (USA)-01.png',
      publisher: 'Microsoft Game Studios',
      developer: 'Bungie',
      year: '2004',
      genre: 'First-person shooter',
      description: 'The Xbox archive-only fixture for Halo 2.',
      series: 'Halo',
      maxPlayers: '4',
    }),
    entry({
      title: 'Halo 2 (USA)',
      platform: 'Microsoft Xbox',
      mediaType: 'Video - Snap',
      filename: 'Halo 2 (USA)-01.mp4',
      mediaKind: 'video',
    }),
    entry({
      title: 'Halo 2 (USA)',
      platform: 'Microsoft Xbox',
      mediaType: 'Screenshot - Game Title',
      filename: 'Halo 2 (USA)-01.png',
    }),
    entry({
      title: 'Halo 2 (USA)',
      platform: 'Microsoft Xbox',
      mediaType: 'Clear Logo',
      filename: 'Halo 2 (USA)-01.png',
    }),
    entry({
      title: 'Fable (USA)',
      platform: 'Microsoft Xbox',
      mediaType: 'Video - Snap',
      filename: 'Fable (USA)-01.mp4',
      mediaKind: 'video',
    }),
    entry({
      title: 'Ninja Gaiden (USA)',
      platform: 'Microsoft Xbox',
      mediaType: 'Screenshot - Game Title',
      filename: 'Ninja Gaiden (USA)-01.png',
    }),
    entry({
      title: 'Project Gotham Racing (USA)',
      platform: 'Microsoft Xbox',
      mediaType: 'Box - Front',
      filename: 'Project Gotham Racing (USA)-01.png',
    }),
    entry({
      title: 'Halo - Combat Evolved (USA)',
      platform: 'Microsoft Xbox',
      mediaType: 'Clear Logo',
      filename: 'Halo - Combat Evolved (USA)-01.png',
    }),
    entry({
      title: 'Halo 3 (USA)',
      platform: 'Microsoft Xbox 360',
      mediaType: 'Box - Front',
      filename: 'Halo 3 (USA)-01.png',
      publisher: 'Microsoft Game Studios',
      developer: 'Bungie',
      year: '2007',
      genre: 'First-person shooter',
      description: 'The Xbox 360 archive-only fixture for Halo 3.',
      series: 'Halo',
      maxPlayers: '4',
    }),
    entry({
      title: 'Halo 3 (USA)',
      platform: 'Microsoft Xbox 360',
      mediaType: 'Screenshot - Game Title',
      filename: 'Halo 3 (USA)-01.png',
    }),
    entry({
      title: 'Halo 3 (USA)',
      platform: 'Microsoft Xbox 360',
      mediaType: 'Disc',
      filename: 'Halo 3 (USA)-01.png',
    }),
    entry({
      title: 'Halo 3 (USA)',
      platform: 'Microsoft Xbox 360',
      mediaType: 'Clear Logo',
      filename: 'Halo 3 (USA)-01.png',
    }),
    entry({
      title: 'Halo_ Reach (USA)',
      platform: 'Microsoft Xbox 360',
      mediaType: 'Screenshot - Game Title',
      filename: 'Halo_ Reach (USA)-01.png',
    }),
    entry({
      title: 'Gears of War 3 (USA)',
      platform: 'Microsoft Xbox 360',
      mediaType: 'Disc',
      filename: 'Gears of War 3 (USA)-01.png',
    }),
    entry({
      title: 'Red Dead Redemption (USA)',
      platform: 'Microsoft Xbox 360',
      mediaType: 'Screenshot - Gameplay',
      filename: 'Red Dead Redemption (USA)-01.png',
    }),
    entry({
      title: 'Dante_s Inferno (USA)',
      platform: 'Microsoft Xbox 360',
      mediaType: 'Clear Logo',
      filename: 'Dante_s Inferno (USA)-01.png',
    }),
    entry({
      title: 'Project Gotham Racing 4 (USA)',
      platform: 'Microsoft Xbox 360',
      mediaType: 'Box - Front',
      filename: 'Project Gotham Racing 4 (USA)-01.png',
    }),
    entry({
      title: 'Fable II_ Platinum Hits (USA)',
      platform: 'Microsoft Xbox 360',
      mediaType: 'Box - Front',
      filename: 'Fable II_ Platinum Hits (USA)-01.png',
    }),
    entry({
      title: 'Alex Kidd in Miracle World (USA, Europe) (v1.1)',
      platform: 'Sega Master System',
      mediaType: 'Box - Front',
      filename: 'Alex Kidd in Miracle World (USA, Europe) (v1.1)-01.png',
      publisher: 'Sega',
      developer: 'Sega',
      year: '1986',
      genre: 'Platformer',
      description: 'The Master System archive fixture for Alex Kidd.',
      series: 'Alex Kidd',
      maxPlayers: '1',
    }),
    entry({
      title: 'Alex Kidd in Miracle World (USA, Europe) (v1.1)',
      platform: 'Sega Master System',
      mediaType: 'Video - Snap',
      filename: 'Alex Kidd in Miracle World (USA, Europe) (v1.1)-01.mp4',
      mediaKind: 'video',
    }),
    entry({
      title: 'Alex Kidd in Miracle World (USA, Europe) (v1.1)',
      platform: 'Sega Master System',
      mediaType: 'Screenshot - Game Title',
      filename: 'Alex Kidd in Miracle World (USA, Europe) (v1.1)-01.png',
    }),
    entry({
      title: 'Alex Kidd in Miracle World (USA, Europe) (v1.1)',
      platform: 'Sega Master System',
      mediaType: 'Clear Logo',
      filename: 'Alex Kidd in Miracle World (USA, Europe) (v1.1)-01.png',
    }),
    entry({
      title: 'Phantasy Star (USA, Europe)',
      platform: 'Sega Master System',
      mediaType: 'Video - Snap',
      filename: 'Phantasy Star (USA, Europe)-01.mp4',
      mediaKind: 'video',
    }),
    entry({
      title: "Wonder Boy III - The Dragon's Trap (USA, Europe)",
      platform: 'Sega Master System',
      mediaType: 'Screenshot - Game Title',
      filename: 'Wonder Boy III - The Dragon_s Trap (USA, Europe)-01.png',
    }),
    entry({
      title: 'Addams Family, The (Europe)',
      platform: 'Sega Master System',
      mediaType: 'Box - Front',
      filename: 'Addams Family, The (Europe)-01.png',
    }),
    entry({
      title: '20 em 1 (Brazil)',
      platform: 'Sega Master System',
      mediaType: 'Clear Logo',
      filename: '20 em 1 (Brazil)-01.png',
    }),
    entry({
      title: 'Sonic The Hedgehog (World) (v1.1)',
      platform: 'Sega Game Gear',
      mediaType: 'Box - Front',
      filename: 'Sonic The Hedgehog (World) (v1.1)-01.png',
      publisher: 'Sega',
      developer: 'Sega',
      year: '1991',
      genre: 'Platformer',
      description: 'The Game Gear archive-only fixture for Sonic.',
      series: 'Sonic the Hedgehog',
      maxPlayers: '1',
    }),
    entry({
      title: 'Sonic The Hedgehog (World) (v1.1)',
      platform: 'Sega Game Gear',
      mediaType: 'Video - Snap',
      filename: 'Sonic The Hedgehog (World) (v1.1)-01.mp4',
      mediaKind: 'video',
    }),
    entry({
      title: 'Sonic The Hedgehog (World) (v1.1)',
      platform: 'Sega Game Gear',
      mediaType: 'Clear Logo',
      filename: 'Sonic The Hedgehog (World) (v1.1)-01.png',
    }),
    entry({
      title: 'Sonic The Hedgehog - Triple Trouble (USA, Europe)',
      platform: 'Sega Game Gear',
      mediaType: 'Box - Front',
      filename: 'Sonic The Hedgehog - Triple Trouble (USA, Europe)-01.png',
    }),
    entry({
      title: 'Shinobi (USA, Europe)',
      platform: 'Sega Game Gear',
      mediaType: 'Video - Snap',
      filename: 'Shinobi (USA, Europe)-01.mp4',
      mediaKind: 'video',
    }),
    entry({
      title: 'Addams Family, The (USA, Europe)',
      platform: 'Sega Game Gear',
      mediaType: 'Box - Front',
      filename: 'Addams Family, The (USA, Europe)-01.png',
    }),
    entry({
      title: 'Sonic Chaos (USA, Europe)',
      platform: 'Sega Game Gear',
      mediaType: 'Clear Logo',
      filename: 'Sonic Chaos (USA, Europe)-01.png',
    }),
    entry({
      title: 'Donkey Kong (USA, Europe)',
      platform: 'ColecoVision',
      mediaType: 'Box - Front',
      filename: 'Donkey Kong (USA, Europe)-01.png',
      publisher: 'Coleco',
      developer: 'Coleco',
      year: '1982',
      genre: 'Platformer',
      description: 'The ColecoVision archive-only fixture for Donkey Kong.',
      series: 'Donkey Kong',
      maxPlayers: '1',
    }),
    entry({
      title: 'Donkey Kong (USA, Europe)',
      platform: 'ColecoVision',
      mediaType: 'Video - Snap',
      filename: 'Donkey Kong (USA, Europe)-01.mp4',
      mediaKind: 'video',
    }),
    entry({
      title: 'Donkey Kong (USA, Europe)',
      platform: 'ColecoVision',
      mediaType: 'Screenshot - Game Title',
      filename: 'Donkey Kong (USA, Europe)-01.png',
    }),
    entry({
      title: 'Donkey Kong (USA, Europe)',
      platform: 'ColecoVision',
      mediaType: 'Clear Logo',
      filename: 'Donkey Kong (USA, Europe)-01.png',
    }),
    entry({
      title: 'Zaxxon (USA, Europe)',
      platform: 'ColecoVision',
      mediaType: 'Video - Snap',
      filename: 'Zaxxon (USA, Europe)-01.mp4',
      mediaKind: 'video',
    }),
    entry({
      title: 'Q*bert (USA)',
      platform: 'ColecoVision',
      mediaType: 'Screenshot - Game Title',
      filename: 'Qbert (USA)-01.png',
    }),
    entry({
      title: 'Venture (USA, Europe)',
      platform: 'ColecoVision',
      mediaType: 'Cart - Front',
      filename: 'Venture (USA, Europe)-01.png',
    }),
    entry({
      title: 'Dam Busters, The (USA, Europe)',
      platform: 'ColecoVision',
      mediaType: 'Box - Front',
      filename: 'Dam Busters, The (USA, Europe)-01.png',
    }),
    entry({
      title: 'Astrosmash (World)',
      platform: 'Mattel Intellivision',
      mediaType: 'Box - Front',
      filename: 'Astrosmash (World)-01.png',
      publisher: 'Mattel Electronics',
      developer: 'Mattel Electronics',
      year: '1981',
      genre: 'Shooter',
      description: 'The Mattel Intellivision archive-only fixture for Astrosmash.',
      series: 'Astrosmash',
      maxPlayers: '2',
    }),
    entry({
      title: 'Astrosmash (World)',
      platform: 'Mattel Intellivision',
      mediaType: 'Video - Snap',
      filename: 'Astrosmash (World)-01.mp4',
      mediaKind: 'video',
    }),
    entry({
      title: 'Astrosmash (World)',
      platform: 'Mattel Intellivision',
      mediaType: 'Clear Logo',
      filename: 'Astrosmash (World)-01.png',
    }),
    entry({
      title: 'Advanced D&D - Treasure of Tarmin (World)',
      platform: 'Mattel Intellivision',
      mediaType: 'Video - Snap',
      filename: 'Advanced D&D - Treasure of Tarmin (World)-01.mp4',
      mediaKind: 'video',
    }),
    entry({
      title: 'B-17 Bomber (World)',
      platform: 'Mattel Intellivision',
      mediaType: 'Clear Logo',
      filename: 'B-17 Bomber (World)-01.png',
    }),
    entry({
      title: 'Q-bert (World)',
      platform: 'Mattel Intellivision',
      mediaType: 'Box - Front',
      filename: 'Q-bert (World)-01.png',
    }),
    entry({
      title: 'GunPey (Japan)',
      platform: 'WonderSwan',
      mediaType: 'Box - Front',
      filename: 'GunPey (Japan)-01.png',
      publisher: 'Bandai',
      developer: 'Koto Laboratory',
      year: '1999',
      genre: 'Puzzle',
      description: 'The WonderSwan archive-only fixture for GunPey.',
      series: 'GunPey',
      maxPlayers: '1',
    }),
    entry({
      title: 'GunPey (Japan)',
      platform: 'WonderSwan',
      mediaType: 'Video - Snap',
      filename: 'GunPey (Japan)-01.mp4',
      mediaKind: 'video',
    }),
    entry({
      title: 'GunPey (Japan)',
      platform: 'WonderSwan',
      mediaType: 'Screenshot - Game Title',
      filename: 'GunPey (Japan)-01.png',
    }),
    entry({
      title: 'GunPey (Japan)',
      platform: 'WonderSwan',
      mediaType: 'Clear Logo',
      filename: 'GunPey (Japan)-01.png',
    }),
    entry({
      title: 'Kaze no Klonoa - Moonlight Museum (Japan)',
      platform: 'WonderSwan',
      mediaType: 'Video - Snap',
      filename: 'Kaze no Klonoa - Moonlight Museum (Japan)-01.mp4',
      mediaKind: 'video',
    }),
    entry({
      title: 'Rockman & Forte - Mirai Kara no Chousensha (Japan)',
      platform: 'WonderSwan',
      mediaType: 'Screenshot - Game Title',
      filename: 'Rockman & Forte - Mirai Kara no Chousensha (Japan)-01.png',
    }),
    entry({
      title: 'Makaimura for WonderSwan (Japan)',
      platform: 'WonderSwan',
      mediaType: 'Cart - Front',
      filename: 'Makaimura for WonderSwan (Japan)-01.png',
    }),
    entry({
      title: 'Chocobo no Fushigi na Dungeon for WonderSwan (Japan)',
      platform: 'WonderSwan',
      mediaType: 'Clear Logo',
      filename: 'Chocobo no Fushigi na Dungeon for WonderSwan (Japan)-01.png',
    }),
    entry({
      title: 'Final Fantasy (Japan)',
      platform: 'WonderSwan Color',
      mediaType: 'Box - Front',
      filename: 'Final Fantasy (Japan)-01.png',
      publisher: 'Square',
      developer: 'Square',
      year: '2000',
      genre: 'Role-Playing',
      description: 'The WonderSwan Color archive-only fixture for Final Fantasy.',
      series: 'Final Fantasy',
      maxPlayers: '1',
    }),
    entry({
      title: 'Final Fantasy (Japan)',
      platform: 'WonderSwan Color',
      mediaType: 'Video - Snap',
      filename: 'Final Fantasy (Japan)-01.mp4',
      mediaKind: 'video',
    }),
    entry({
      title: 'Final Fantasy (Japan)',
      platform: 'WonderSwan Color',
      mediaType: 'Screenshot - Game Title',
      filename: 'Final Fantasy (Japan)-01.png',
    }),
    entry({
      title: 'Final Fantasy (Japan)',
      platform: 'WonderSwan Color',
      mediaType: 'Clear Logo',
      filename: 'Final Fantasy (Japan)-01.png',
    }),
    entry({
      title: 'Dicing Knight. (Japan)',
      platform: 'WonderSwan Color',
      mediaType: 'Video - Snap',
      filename: 'Dicing Knight. (Japan)-01.mp4',
      mediaKind: 'video',
    }),
    entry({
      title: 'Golden Axe (Japan)',
      platform: 'WonderSwan Color',
      mediaType: 'Screenshot - Game Title',
      filename: 'Golden Axe (Japan)-01.png',
    }),
    entry({
      title: 'Digital Monster Card Game - Ver. WonderSwan Color (Japan)',
      platform: 'WonderSwan Color',
      mediaType: 'Clear Logo',
      filename: 'Digital Monster Card Game - Ver. WonderSwan Color (Japan)-01.png',
    }),
    entry({
      title: 'Blue Wing Blitz (Japan)',
      platform: 'WonderSwan Color',
      mediaType: 'Cart - Front',
      filename: 'Blue Wing Blitz (Japan)-01.png',
    }),
    entry({
      title: 'Blue Wing Blitz (Japan)',
      platform: 'WonderSwan Color',
      mediaType: 'Arcade - Marquee',
      filename: 'Blue Wing Blitz (Japan)-01.png',
    }),
    entry({
      title: 'The Last Ninja',
      platform: 'Commodore 64',
      mediaType: 'Box - Front',
      filename: 'The Last Ninja C64-01.png',
      publisher: 'System 3',
      developer: 'System 3',
      year: '1987',
      genre: 'Action / Adventure',
      description: 'The C64 archive-only fixture for The Last Ninja.',
      series: 'The Last Ninja',
      maxPlayers: '1',
    }),
    entry({
      title: 'The Last Ninja',
      platform: 'Atari ST',
      mediaType: 'Box - Front',
      filename: 'The Last Ninja Atari ST-01.png',
      publisher: 'System 3',
      developer: 'System 3',
      year: '1988',
      genre: 'Action / Adventure',
      description: 'The Atari ST fixture used to prove explicit C64 wording wins.',
      series: 'The Last Ninja',
      maxPlayers: '1',
    }),
    entry({
      title: '1943 - The Battle of Midway',
      platform: 'Atari ST',
      mediaType: 'Box - Front',
      filename: '1943 - The Battle of Midway Atari ST-01.png',
      publisher: 'Go!',
      developer: 'Capcom',
      year: '1988',
      genre: 'Shooter',
      description: 'The Atari ST archive-only fixture for 1943.',
      series: '1943',
      maxPlayers: '1',
    }),
    entry({
      title: 'Addams Family, The',
      platform: 'Atari ST',
      mediaType: 'Screenshot - Game Title',
      filename: 'Addams Family, The-01.png',
      publisher: 'Ocean',
      developer: 'Ocean',
      year: '1992',
      genre: 'Platform',
      description: 'The Atari ST archive-only fixture for The Addams Family.',
      series: 'The Addams Family',
      maxPlayers: '1',
    }),
    entry({
      title: 'Alien Storm',
      platform: 'Atari ST',
      mediaType: 'Screenshot - Gameplay',
      filename: 'Alien Storm-01.png',
      publisher: 'U.S. Gold',
      developer: 'Sega',
      year: '1991',
      genre: 'Action',
      description: 'The Atari ST archive-only fixture for Alien Storm.',
      series: 'Alien Storm',
      maxPlayers: '2',
    }),
    entry({
      title: '221b Baker Street',
      platform: 'Atari ST',
      mediaType: 'Screenshot - Gameplay',
      filename: '221b Baker Street-01.png',
      publisher: 'Datasoft',
      developer: 'Datasoft',
      year: '1987',
      genre: 'Adventure',
      description: 'The Atari ST archive-only fixture for 221b Baker Street.',
      series: '221b Baker Street',
      maxPlayers: '1',
    }),
    entry({
      title: 'Karateka',
      platform: 'Apple II',
      mediaType: 'Box - Front',
      filename: 'Karateka (USA)-01.png',
      publisher: 'Broderbund',
      developer: 'Jordan Mechner',
      year: '1984',
      genre: 'Action',
      description: 'The Apple II archive-only fixture for Karateka.',
      series: 'Karateka',
      maxPlayers: '1',
    }),
    entry({
      title: "Bard's Tale, The (USA) (Disk 1)",
      platform: 'Apple II',
      mediaType: 'Box - Front',
      filename: "Bard's Tale, The (USA) (Disk 1)-01.png",
      publisher: 'Electronic Arts',
      developer: 'Interplay',
      year: '1985',
      genre: 'Role-Playing',
      description: "The Apple II archive-only fixture for The Bard's Tale.",
      series: "The Bard's Tale",
      maxPlayers: '1',
    }),
    entry({
      title: 'Prince of Persia',
      platform: 'Apple II',
      mediaType: 'Clear Logo',
      filename: 'Prince of Persia-01.png',
      publisher: 'Broderbund',
      developer: 'Jordan Mechner',
      year: '1989',
      genre: 'Action / Platform',
      description: 'The Apple II archive-only fixture for Prince of Persia.',
      series: 'Prince of Persia',
      maxPlayers: '1',
    }),
    entry({
      title: '221b Baker Street (USA) (Disk 1 Side A)',
      platform: 'Apple II',
      mediaType: 'Box - Front',
      filename: '221b Baker Street (USA) (Disk 1 Side A)-01.png',
      publisher: 'Datasoft',
      developer: 'Datasoft',
      year: '1987',
      genre: 'Adventure',
      description: 'The Apple II archive-only fixture for 221b Baker Street.',
      series: '221b Baker Street',
      maxPlayers: '1',
    }),
    entry({
      title: 'Knight Lore (Europe)',
      platform: 'Sinclair ZX Spectrum',
      mediaType: 'Box - Front',
      filename: 'Knight Lore (Europe)-01.png',
      publisher: 'Ultimate Play the Game',
      developer: 'Ultimate Play the Game',
      year: '1984',
      genre: 'Action Adventure',
      description: 'The Spectrum archive-only fixture for Knight Lore.',
      series: 'Knight Lore',
      maxPlayers: '1',
    }),
    entry({
      title: '1942 (Europe)',
      platform: 'Sinclair ZX Spectrum',
      mediaType: 'Video - Snap',
      filename: '1942 (Europe)-01.mp4',
      publisher: 'Elite Systems',
      developer: 'Capcom',
      year: '1986',
      genre: 'Shooter',
      description: 'The Spectrum archive-only fixture for 1942.',
      series: '1942',
      maxPlayers: '1',
      mediaKind: 'video',
    }),
    entry({
      title: 'AbadiaDelCrimenLa',
      platform: 'Sinclair ZX Spectrum',
      mediaType: 'Screenshot - Game Title',
      filename: 'AbadiaDelCrimenLa-01.png',
      publisher: 'Opera Soft',
      developer: 'Opera Soft',
      year: '1987',
      genre: 'Adventure',
      description: 'The Spectrum archive-only fixture for La Abadia del Crimen.',
      series: 'La Abadia del Crimen',
      maxPlayers: '1',
    }),
    entry({
      title: 'Bubble Bobble (Europe)',
      platform: 'Sinclair ZX Spectrum',
      mediaType: 'Clear Logo',
      filename: 'Bubble Bobble (Europe)-01.png',
      publisher: 'Firebird',
      developer: 'Taito',
      year: '1987',
      genre: 'Platform',
      description: 'The Spectrum archive-only fixture for Bubble Bobble.',
      series: 'Bubble Bobble',
      maxPlayers: '2',
    }),
    entry({
      title: '1942 (Europe)',
      platform: 'Amstrad CPC',
      mediaType: 'Box - Front',
      filename: '1942 (Europe)-01.png',
      publisher: 'Elite Systems',
      developer: 'Capcom',
      year: '1986',
      genre: 'Shooter',
      description: 'The Amstrad CPC archive-only fixture for 1942.',
      series: '1942',
      maxPlayers: '1',
    }),
    entry({
      title: 'Addams Family, The (Europe)',
      platform: 'Amstrad CPC',
      mediaType: 'Box - Front',
      filename: 'Addams Family, The (Europe)-01.png',
      publisher: 'Ocean',
      developer: 'Ocean',
      year: '1992',
      genre: 'Platform',
      description: 'The Amstrad CPC archive-only fixture for The Addams Family.',
      series: 'The Addams Family',
      maxPlayers: '1',
    }),
    entry({
      title: '3D Snooker (Europe)',
      platform: 'Amstrad CPC',
      mediaType: 'Clear Logo',
      filename: '3D Snooker (Europe)-01.png',
      publisher: 'Players',
      developer: 'Players',
      year: '1989',
      genre: 'Sports',
      description: 'The Amstrad CPC archive-only fixture for 3D Snooker.',
      series: '3D Snooker',
      maxPlayers: '2',
    }),
    entry({
      title: 'Akumajou Dracula (1993)(Konami)(Hdf)',
      platform: 'Sharp X68000',
      mediaType: 'Box - Front',
      filename: 'Akumajou Dracula (1993)(Konami)(Hdf)-01.png',
      publisher: 'Konami',
      developer: 'Konami',
      year: '1993',
      genre: 'Action',
      description: 'The Sharp X68000 archive-only fixture for Akumajou Dracula.',
      series: 'Castlevania',
      maxPlayers: '1',
    }),
    entry({
      title: 'A-Jax (1989)(Craig)',
      platform: 'Sharp X68000',
      mediaType: 'Box - Front',
      filename: 'A-Jax (1989)(Konami)(Hdf)-01.png',
      publisher: 'Konami',
      developer: 'Konami',
      year: '1989',
      genre: 'Shooter',
      description: 'The Sharp X68000 archive-only fixture for A-Jax.',
      series: 'A-Jax',
      maxPlayers: '2',
    }),
    entry({
      title: 'Afterburner II (1989)(Dempa)(Disk 1 of 2)',
      platform: 'Sharp X68000',
      mediaType: 'Screenshot - Game Title',
      filename: 'Afterburner II (1989)(Dempa)(Disk 1 of 2)-01.png',
      publisher: 'Dempa',
      developer: 'Sega',
      year: '1989',
      genre: 'Shooter',
      description: 'The Sharp X68000 archive-only fixture for Afterburner II.',
      series: 'Afterburner',
      maxPlayers: '1',
    }),
    entry({
      title: '4th Unit, The (1988)(Data West)(Disk 1 of 2)(Disk A)',
      platform: 'Sharp X68000',
      mediaType: 'Box - Front',
      filename: '4th Unit, The (1988)(Data West)(Disk 1 of 2)(Disk A)-01.png',
      publisher: 'Data West',
      developer: 'Data West',
      year: '1988',
      genre: 'Adventure',
      description: 'The Sharp X68000 archive-only fixture for The 4th Unit.',
      series: 'The 4th Unit',
      maxPlayers: '1',
    }),
    entry({
      title: 'Bad Mojo (1996)',
      platform: 'Microsoft Windows 3.x',
      mediaType: 'Clear Logo',
      filename: 'Bad Mojo (1996)-01.png',
      publisher: 'Acclaim',
      developer: 'Pulse Entertainment',
      year: '1996',
      genre: 'Adventure',
      description: 'The Windows 3.x archive-only fixture for Bad Mojo.',
      series: 'Bad Mojo',
      maxPlayers: '1',
    }),
    entry({
      title: '3-D Ultra Pinball (1995)',
      platform: 'Microsoft Windows 3.x',
      mediaType: 'Clear Logo',
      filename: '3-D Ultra Pinball (1995)-01.png',
      publisher: 'Sierra On-Line',
      developer: 'Dynamix',
      year: '1995',
      genre: 'Pinball',
      description: 'The Windows 3.x archive-only fixture for 3-D Ultra Pinball.',
      series: '3-D Ultra Pinball',
      maxPlayers: '1',
    }),
    entry({
      title: 'Black Pyramid (Bally 1984)',
      platform: 'Future Pinball',
      mediaType: 'Box - Front',
      filename: 'Black Pyramid (Bally 1984)-01.png',
      publisher: 'Bally',
      developer: 'Future Pinball Community',
      year: '1984',
      genre: 'Pinball',
      description: 'The Future Pinball archive-only fixture for Black Pyramid.',
      series: 'Black Pyramid',
      maxPlayers: '4',
    }),
    entry({
      title: 'Black Pyramid (Bally 1984)',
      platform: 'Future Pinball',
      mediaType: 'Video - Snap',
      mediaKind: 'video',
      filename: 'Black Pyramid (Bally 1984)-01.mp4',
      publisher: 'Bally',
      developer: 'Future Pinball Community',
      year: '1984',
      genre: 'Pinball',
      description: 'The Future Pinball archive-only fixture for Black Pyramid video.',
      series: 'Black Pyramid',
      maxPlayers: '4',
    }),
    entry({
      title: 'Black Pyramid (Bally 1984)',
      platform: 'Future Pinball',
      mediaType: 'Clear Logo',
      filename: 'Black Pyramid (Bally 1984)-01.png',
      publisher: 'Bally',
      developer: 'Future Pinball Community',
      year: '1984',
      genre: 'Pinball',
      description: 'The Future Pinball archive-only fixture for Black Pyramid logo.',
      series: 'Black Pyramid',
      maxPlayers: '4',
    }),
    entry({
      title: 'Bad Cats (Williams 1989)',
      platform: 'Future Pinball',
      mediaType: 'Video - Snap',
      mediaKind: 'video',
      filename: 'Bad Cats (Williams 1989)-01.mp4',
      publisher: 'Williams',
      developer: 'Future Pinball Community',
      year: '1989',
      genre: 'Pinball',
      description: 'The Future Pinball archive-only fixture for Bad Cats video.',
      series: 'Bad Cats',
      maxPlayers: '4',
    }),
    entry({
      title: 'Bubble Bobble',
      platform: 'Future Pinball',
      mediaType: 'Box - Front',
      filename: 'Bubble Bobble-01.png',
      publisher: 'Future Pinball Community',
      developer: 'Future Pinball Community',
      year: '2008',
      genre: 'Pinball',
      description: 'The Future Pinball archive-only fixture for Bubble Bobble.',
      series: 'Bubble Bobble',
      maxPlayers: '4',
    }),
    entry({
      title: 'Baldurs Gate',
      platform: 'GOG.com',
      mediaType: 'Box - Front',
      filename: 'baldurs gate-01.png',
      publisher: 'Interplay',
      developer: 'BioWare',
      year: '1998',
      genre: 'Role-Playing',
      description: 'The GOG.com archive-only fixture for Baldurs Gate box art.',
      series: 'Baldurs Gate',
      maxPlayers: '6',
    }),
    entry({
      title: 'Baldurs Gate',
      platform: 'GOG.com',
      mediaType: 'Screenshot - Gameplay',
      filename: 'baldurs gate-01.png',
      publisher: 'Interplay',
      developer: 'BioWare',
      year: '1998',
      genre: 'Role-Playing',
      description: 'The GOG.com archive-only fixture for Baldurs Gate gameplay.',
      series: 'Baldurs Gate',
      maxPlayers: '6',
    }),
    entry({
      title: 'Baldurs Gate',
      platform: 'GOG.com',
      mediaType: 'Clear Logo',
      filename: 'Baldurs_Gate_Enhanced_Edition-01.png',
      publisher: 'Interplay',
      developer: 'BioWare',
      year: '1998',
      genre: 'Role-Playing',
      description: 'The GOG.com archive-only fixture for Baldurs Gate logo.',
      series: 'Baldurs Gate',
      maxPlayers: '6',
    }),
    entry({
      title: 'Arcanum',
      platform: 'GOG.com',
      mediaType: 'Screenshot - Gameplay',
      filename: 'arcanum-01.png',
      publisher: 'Sierra On-Line',
      developer: 'Troika Games',
      year: '2001',
      genre: 'Role-Playing',
      description: 'The GOG.com archive-only fixture for Arcanum gameplay.',
      series: 'Arcanum',
      maxPlayers: '1',
    }),
    entry({
      title: 'Beneath a Steel Sky',
      platform: 'GOG.com',
      mediaType: 'Clear Logo',
      filename: 'Beneath_A_Steel_Sky-01.png',
      publisher: 'Virgin Interactive',
      developer: 'Revolution Software',
      year: '1994',
      genre: 'Adventure',
      description: 'The GOG.com archive-only fixture for Beneath a Steel Sky logo.',
      series: 'Beneath a Steel Sky',
      maxPlayers: '1',
    }),
    entry({
      title: 'tentacle',
      platform: 'ScummVM',
      mediaType: 'Video - Snap',
      mediaKind: 'video',
      filename: 'tentacle-01.mp4',
      publisher: 'LucasArts',
      developer: 'LucasArts',
      year: '1993',
      genre: 'Adventure',
      description: 'The ScummVM archive-only fixture for tentacle video.',
      series: 'Maniac Mansion',
      maxPlayers: '1',
    }),
    entry({
      title: 'samnmax',
      platform: 'ScummVM',
      mediaType: 'Clear Logo',
      filename: 'samnmax-01.png',
      publisher: 'LucasArts',
      developer: 'LucasArts',
      year: '1993',
      genre: 'Adventure',
      description: 'The ScummVM archive-only fixture for samnmax logo.',
      series: 'Sam and Max',
      maxPlayers: '1',
    }),
    entry({
      title: 'monkey',
      platform: 'ScummVM',
      mediaType: 'Box - Front',
      filename: 'monkey-01.png',
      publisher: 'LucasArts',
      developer: 'LucasArts',
      year: '1990',
      genre: 'Adventure',
      description: 'The ScummVM archive-only fixture for monkey box art.',
      series: 'Monkey Island',
      maxPlayers: '1',
    }),
    entry({
      title: 'sky',
      platform: 'ScummVM',
      mediaType: 'Video - Snap',
      mediaKind: 'video',
      filename: 'sky-01.mp4',
      publisher: 'Virgin Interactive',
      developer: 'Revolution Software',
      year: '1994',
      genre: 'Adventure',
      description: 'The ScummVM archive-only fixture for sky video.',
      series: 'Beneath a Steel Sky',
      maxPlayers: '1',
    }),
    entry({
      title: 'A Tale of Vengeance',
      platform: 'OpenBOR',
      mediaType: 'Video - Snap',
      mediaKind: 'video',
      filename: 'A Tale of Vengeance-01.mp4',
      publisher: 'OpenBOR Community',
      developer: 'OpenBOR Community',
      year: '2008',
      genre: 'Beat em Up',
      description: 'The OpenBOR archive-only fixture for A Tale of Vengeance video.',
      series: 'A Tale of Vengeance',
      maxPlayers: '2',
    }),
    entry({
      title: 'Avengers - United Battle Force',
      platform: 'OpenBOR',
      mediaType: 'Video - Snap',
      mediaKind: 'video',
      filename: 'Avengers - United Battle Force-01.mp4',
      publisher: 'OpenBOR Community',
      developer: 'OpenBOR Community',
      year: '2015',
      genre: 'Beat em Up',
      description: 'The OpenBOR archive-only fixture for Avengers - United Battle Force video.',
      series: 'Avengers',
      maxPlayers: '4',
    }),
    entry({
      title: 'Battle Toads',
      platform: 'OpenBOR',
      mediaType: 'Clear Logo',
      filename: 'Battle Toads-01.png',
      publisher: 'OpenBOR Community',
      developer: 'OpenBOR Community',
      year: '2010',
      genre: 'Beat em Up',
      description: 'The OpenBOR archive-only fixture for Battle Toads logo.',
      series: 'Battletoads',
      maxPlayers: '2',
    }),
    entry({
      title: 'X-Men',
      platform: 'OpenBOR',
      mediaType: 'Video - Snap',
      mediaKind: 'video',
      filename: 'X-Men-01.mp4',
      publisher: 'OpenBOR Community',
      developer: 'OpenBOR Community',
      year: '2012',
      genre: 'Beat em Up',
      description: 'The OpenBOR archive-only fixture for X-Men video.',
      series: 'X-Men',
      maxPlayers: '4',
    }),
    entry({
      title: '9 - The Dark Side of Notre Dame',
      platform: 'Big Fish Games',
      mediaType: 'Clear Logo',
      filename: '9 - The Dark Side of Notre Dame-01.png',
      publisher: 'Big Fish Games',
      developer: 'Big Fish Games',
      year: '2012',
      genre: 'Hidden Object',
      description: 'The Big Fish Games archive-only fixture for 9 - The Dark Side of Notre Dame logo.',
      series: '9',
      maxPlayers: '1',
    }),
    entry({
      title: 'Abyss - The Wraiths of Eden',
      platform: 'Big Fish Games',
      mediaType: 'Clear Logo',
      filename: 'Abyss - The Wraiths of Eden-01.png',
      publisher: 'Big Fish Games',
      developer: 'Big Fish Games',
      year: '2012',
      genre: 'Hidden Object',
      description: 'The Big Fish Games archive-only fixture for Abyss - The Wraiths of Eden logo.',
      series: 'Abyss',
      maxPlayers: '1',
    }),
    entry({
      title: 'Aloha Solitaire',
      platform: 'Big Fish Games',
      mediaType: 'Clear Logo',
      filename: 'Aloha Solitaire-01.png',
      publisher: 'Big Fish Games',
      developer: 'Big Fish Games',
      year: '2004',
      genre: 'Card Game',
      description: 'The Big Fish Games archive-only fixture for Aloha Solitaire logo.',
      series: 'Aloha',
      maxPlayers: '1',
    }),
    entry({
      title: 'Awakening - The Dreamless Castle',
      platform: 'Big Fish Games',
      mediaType: 'Clear Logo',
      filename: 'Awakening - The Dreamless Castle-01.png',
      publisher: 'Big Fish Games',
      developer: 'Big Fish Games',
      year: '2010',
      genre: 'Hidden Object',
      description: 'The Big Fish Games archive-only fixture for Awakening - The Dreamless Castle logo.',
      series: 'Awakening',
      maxPlayers: '1',
    }),
    entry({
      title: '10th Frame',
      platform: 'DOS Box',
      mediaType: 'Video - Snap',
      mediaKind: 'video',
      filename: '10th Frame-01.flv',
      publisher: 'Access Software',
      developer: 'Access Software',
      year: '1987',
      genre: 'Sports',
      description: 'The DOS Box archive-only fixture for 10th Frame video.',
      series: '10th Frame',
      maxPlayers: '4',
    }),
    entry({
      title: '10th Frame',
      platform: 'DOS Box',
      mediaType: 'Clear Logo',
      filename: '10th Frame-01.png',
      publisher: 'Access Software',
      developer: 'Access Software',
      year: '1987',
      genre: 'Sports',
      description: 'The DOS Box archive-only fixture for 10th Frame logo.',
      series: '10th Frame',
      maxPlayers: '4',
    }),
    entry({
      title: 'Abuse',
      platform: 'DOS Box',
      mediaType: 'Clear Logo',
      filename: 'Abuse-01.png',
      publisher: 'Origin Systems',
      developer: 'Crack dot Com',
      year: '1996',
      genre: 'Action',
      description: 'The DOS Box archive-only fixture for Abuse logo.',
      series: 'Abuse',
      maxPlayers: '1',
    }),
    entry({
      title: 'Aladdin',
      platform: 'DOS Box',
      mediaType: 'Video - Snap',
      mediaKind: 'video',
      filename: 'Aladdin-01.flv',
      publisher: 'Virgin Interactive',
      developer: 'Virgin Interactive',
      year: '1994',
      genre: 'Platform',
      description: 'The DOS Box archive-only fixture for Aladdin video.',
      series: 'Aladdin',
      maxPlayers: '1',
    }),
    entry({
      title: 'Ben10',
      platform: 'Windows',
      mediaType: 'Box - Front',
      filename: 'Ben10-01.png',
      publisher: 'Outright Games',
      developer: 'Torus Games',
      year: '2017',
      genre: 'Action',
      description: 'The Windows archive-only fixture for Ben10 box art.',
      series: 'Ben 10',
      maxPlayers: '1',
    }),
    entry({
      title: 'Batman Arkham Asylum GOTY Edition',
      platform: 'Windows',
      mediaType: 'Screenshot - Gameplay',
      filename: 'Batman_ Arkham Asylum GOTY Edition-01.jpg',
      publisher: 'Warner Bros.',
      developer: 'Rocksteady Studios',
      year: '2010',
      genre: 'Action',
      description: 'The Windows archive-only fixture for Batman Arkham Asylum gameplay.',
      series: 'Batman Arkham',
      maxPlayers: '1',
    }),
    entry({
      title: 'Batman Arkham Knight',
      platform: 'Windows',
      mediaType: 'Screenshot - Game Title',
      filename: 'Batman_ Arkham Knight-01.jpg',
      publisher: 'Warner Bros.',
      developer: 'Rocksteady Studios',
      year: '2015',
      genre: 'Action',
      description: 'The Windows archive-only fixture for Batman Arkham Knight title screen.',
      series: 'Batman Arkham',
      maxPlayers: '1',
    }),
    entry({
      title: 'Akimbot',
      platform: 'Windows',
      mediaType: 'Clear Logo',
      filename: 'Akimbot-01.png',
      publisher: 'PLAION',
      developer: 'Evil Raptor',
      year: '2024',
      genre: 'Action',
      description: 'The Windows archive-only fixture for Akimbot logo.',
      series: 'Akimbot',
      maxPlayers: '1',
    }),
    entry({
      title: 'Devil May Cry 4',
      platform: 'PC GAMES',
      mediaType: 'Box - Front',
      filename: 'Devil May Cry 4-01.png',
      publisher: 'Capcom',
      developer: 'Capcom',
      year: '2008',
      genre: 'Action',
      description: 'The PC GAMES archive-only fixture for Devil May Cry 4 box art.',
      series: 'Devil May Cry',
      maxPlayers: '1',
    }),
    entry({
      title: 'GRID',
      platform: 'PC GAMES',
      mediaType: 'Screenshot - Gameplay',
      filename: 'GRID-01.png',
      publisher: 'Codemasters',
      developer: 'Codemasters',
      year: '2008',
      genre: 'Racing',
      description: 'The PC GAMES archive-only fixture for GRID gameplay screenshot.',
      series: 'GRID',
      maxPlayers: '1',
    }),
    entry({
      title: 'Abobos Big Adventure',
      platform: 'PC GAMES',
      mediaType: 'Video - Snap',
      mediaKind: 'video',
      filename: 'Abobos Big Adventure-01.mp4',
      publisher: 'Team Bobo',
      developer: 'Team Bobo',
      year: '2012',
      genre: 'Action',
      description: 'The PC GAMES archive-only fixture for Abobos Big Adventure video.',
      series: 'Abobos Big Adventure',
      maxPlayers: '1',
    }),
    entry({
      title: '007 Quantum of Solace',
      platform: 'PC GAMES',
      mediaType: 'Screenshot - Game Title',
      filename: '007-Quantum-of-Solace-01.png',
      publisher: 'Activision',
      developer: 'Treyarch',
      year: '2008',
      genre: 'Shooter',
      description: 'The PC GAMES archive-only fixture for Quantum of Solace title screen.',
      series: 'James Bond',
      maxPlayers: '1',
    }),
    entry({
      title: "Assassin's Creed",
      platform: 'PC GAMES',
      mediaType: 'Clear Logo',
      filename: "Assassin's Creed-01.png",
      publisher: 'Ubisoft',
      developer: 'Ubisoft Montreal',
      year: '2007',
      genre: 'Action',
      description: "The PC GAMES archive-only fixture for Assassin's Creed logo.",
      series: "Assassin's Creed",
      maxPlayers: '1',
    }),
    entry({
      title: 'Blade Arcus from Shining',
      platform: 'teknoparrot',
      mediaType: 'Box - Front',
      filename: 'Blade Arcus from Shining-01.jpg',
      publisher: 'Sega',
      developer: 'Studio Saizensen',
      year: '2014',
      genre: 'Fighting',
      description: 'The TeknoParrot archive-only fixture for Blade Arcus box art.',
      series: 'Blade Arcus',
      maxPlayers: '2',
    }),
    entry({
      title: 'Battle Fantasia',
      platform: 'teknoparrot',
      mediaType: 'Video - Snap',
      mediaKind: 'video',
      filename: 'BattleFantasia-01.mp4',
      publisher: 'Arc System Works',
      developer: 'Arc System Works',
      year: '2007',
      genre: 'Fighting',
      description: 'The TeknoParrot archive-only fixture for Battle Fantasia video.',
      series: 'Battle Fantasia',
      maxPlayers: '2',
    }),
    entry({
      title: 'Aliens Armageddon',
      platform: 'teknoparrot',
      mediaType: 'Arcade - Cabinet',
      filename: 'Aliens_ Armageddon-01.png',
      publisher: 'Raw Thrills',
      developer: 'Play Mechanix',
      year: '2014',
      genre: 'Shooter',
      description: 'The TeknoParrot archive-only fixture for Aliens Armageddon cabinet.',
      series: 'Aliens',
      maxPlayers: '2',
    }),
    entry({
      title: 'Alpine Racer',
      platform: 'teknoparrot',
      mediaType: 'Arcade - Marquee',
      filename: 'Alpine Racer-01.jpg',
      publisher: 'Namco',
      developer: 'Namco',
      year: '1994',
      genre: 'Racing',
      description: 'The TeknoParrot archive-only fixture for Alpine Racer marquee.',
      series: 'Alpine Racer',
      maxPlayers: '2',
    }),
    entry({
      title: 'Ballistics',
      platform: 'teknoparrot',
      mediaType: 'Clear Logo',
      filename: 'Ballistics-01.png',
      publisher: 'Atari',
      developer: 'Grin',
      year: '2002',
      genre: 'Racing',
      description: 'The TeknoParrot archive-only fixture for Ballistics logo.',
      series: 'Ballistics',
      maxPlayers: '1',
    }),
    entry({
      title: 'Adventure of Hyperman, The (1995)',
      platform: 'Microsoft Windows 3.x',
      mediaType: 'Clear Logo',
      filename: 'Adventure of Hyperman, The (1995)-01.png',
      publisher: 'IBM',
      developer: 'IBM',
      year: '1995',
      genre: 'Adventure',
      description: 'The Windows 3.x archive-only fixture for The Adventure of Hyperman.',
      series: 'The Adventure of Hyperman',
      maxPlayers: '1',
    }),
    entry({
      title: '1942 (Japan)',
      platform: 'Microsoft MSX',
      mediaType: 'Box - Front',
      filename: '1942 (Japan)-01.png',
      publisher: 'ASCII',
      developer: 'Capcom',
      year: '1986',
      genre: 'Shooter',
      description: 'The MSX archive-only fixture for 1942.',
      series: '1942',
      maxPlayers: '1',
    }),
    entry({
      title: 'Antarctic Adventure',
      platform: 'Microsoft MSX',
      mediaType: 'Box - Front',
      filename: 'Antarctic Adventure-01.jpg',
      publisher: 'Konami',
      developer: 'Konami',
      year: '1984',
      genre: 'Action',
      description: 'The MSX archive-only fixture for Antarctic Adventure.',
      series: 'Antarctic Adventure',
      maxPlayers: '1',
    }),
    entry({
      title: 'Chess Game, The',
      platform: 'Microsoft MSX',
      mediaType: 'Box - Front',
      filename: 'Chess Game, The-01.png',
      publisher: 'Unknown',
      developer: 'Unknown',
      year: '1984',
      genre: 'Strategy',
      description: 'The MSX archive-only fixture for The Chess Game.',
      series: 'The Chess Game',
      maxPlayers: '2',
    }),
    entry({
      title: "B.C.'s Quest for Tires",
      platform: 'Microsoft MSX',
      mediaType: 'Clear Logo',
      filename: 'B.C._s Quest for Tires-01.png',
      publisher: 'Sierra On-Line',
      developer: 'Sydney Development',
      year: '1984',
      genre: 'Action',
      description: "The MSX archive-only fixture for B.C.'s Quest for Tires.",
      series: "B.C.'s Quest for Tires",
      maxPlayers: '1',
    }),
    entry({
      title: '1942 (Japan)',
      platform: 'Microsoft MSX2',
      mediaType: 'Video - Snap',
      filename: '1942 (Japan)-01.mp4',
      publisher: 'ASCII',
      developer: 'Capcom',
      year: '1986',
      genre: 'Shooter',
      description: 'The MSX2 archive-only fixture for 1942.',
      series: '1942',
      maxPlayers: '1',
      mediaKind: 'video',
    }),
    entry({
      title: '1942 (Japan)',
      platform: 'Microsoft MSX2',
      mediaType: 'Clear Logo',
      filename: '1942 (Japan)-01.png',
      publisher: 'ASCII',
      developer: 'Capcom',
      year: '1986',
      genre: 'Shooter',
      description: 'The MSX2 archive-only fixture for 1942.',
      series: '1942',
      maxPlayers: '1',
    }),
    entry({
      title: 'Aleste (Japan)',
      platform: 'Microsoft MSX2',
      mediaType: 'Video - Snap',
      filename: 'Aleste (Japan)-01.mp4',
      publisher: 'Compile',
      developer: 'Compile',
      year: '1988',
      genre: 'Shooter',
      description: 'The MSX2 archive-only fixture for Aleste.',
      series: 'Aleste',
      maxPlayers: '1',
      mediaKind: 'video',
    }),
    entry({
      title: 'Aleste (Japan)',
      platform: 'Microsoft MSX2',
      mediaType: 'Clear Logo',
      filename: 'Aleste (Japan)-01.png',
      publisher: 'Compile',
      developer: 'Compile',
      year: '1988',
      genre: 'Shooter',
      description: 'The MSX2 archive-only fixture for Aleste.',
      series: 'Aleste',
      maxPlayers: '1',
    }),
    entry({
      title: 'Arkanoid II - Revenge of Doh (Japan)',
      platform: 'Microsoft MSX2',
      mediaType: 'Video - Snap',
      filename: 'Arkanoid II - Revenge of Doh (Japan)-01.mp4',
      publisher: 'Taito',
      developer: 'Taito',
      year: '1988',
      genre: 'Action',
      description: 'The MSX2 archive-only fixture for Arkanoid II - Revenge of Doh.',
      series: 'Arkanoid',
      maxPlayers: '1',
      mediaKind: 'video',
    }),
    entry({
      title: 'Cockpit, The (Japan)',
      platform: 'Microsoft MSX2',
      mediaType: 'Clear Logo',
      filename: 'Cockpit, The (Japan)-01.png',
      publisher: 'Ascii',
      developer: 'Ascii',
      year: '1988',
      genre: 'Simulation',
      description: 'The MSX2 archive-only fixture for The Cockpit.',
      series: 'The Cockpit',
      maxPlayers: '1',
    }),
    entry({
      title: 'Space Manbow (Japan)',
      platform: 'Microsoft MSX2+',
      mediaType: 'Video - Snap',
      filename: 'Space Manbow (Japan)-01.mp4',
      publisher: 'Konami',
      developer: 'Konami',
      year: '1989',
      genre: 'Shooter',
      description: 'The MSX2+ archive-only fixture for Space Manbow.',
      series: 'Space Manbow',
      maxPlayers: '1',
      mediaKind: 'video',
    }),
    entry({
      title: 'Space Manbow (1989) (Konami) (J)',
      platform: 'Microsoft MSX2+',
      mediaType: 'Box - Front',
      filename: 'Space Manbow (1989) (Konami) (J)-01.png',
      publisher: 'Konami',
      developer: 'Konami',
      year: '1989',
      genre: 'Shooter',
      description: 'The MSX2+ archive-only fixture for Space Manbow box art.',
      series: 'Space Manbow',
      maxPlayers: '1',
    }),
    entry({
      title: 'Space Manbow (Japan)',
      platform: 'Microsoft MSX2+',
      mediaType: 'Clear Logo',
      filename: 'Space Manbow (Japan)-01.png',
      publisher: 'Konami',
      developer: 'Konami',
      year: '1989',
      genre: 'Shooter',
      description: 'The MSX2+ archive-only fixture for Space Manbow logo.',
      series: 'Space Manbow',
      maxPlayers: '1',
    }),
    entry({
      title: 'Gradius III Legends (Spain)',
      platform: 'Microsoft MSX2+',
      mediaType: 'Clear Logo',
      filename: 'Gradius III Legends (Spain)-01.png',
      publisher: 'Konami',
      developer: 'Konami',
      year: '1990',
      genre: 'Shooter',
      description: 'The MSX2+ archive-only fixture for Gradius III Legends.',
      series: 'Gradius',
      maxPlayers: '1',
    }),
    entry({
      title: 'Arc (Netherlands)',
      platform: 'Microsoft MSX2+',
      mediaType: 'Video - Snap',
      filename: 'Arc (Netherlands)-01.mp4',
      publisher: 'Unknown',
      developer: 'Unknown',
      year: '1990',
      genre: 'Action',
      description: 'The MSX2+ archive-only fixture for Arc.',
      series: 'Arc',
      maxPlayers: '1',
      mediaKind: 'video',
    }),
    entry({
      title: 'D.C. Connection (Japan)(Disk 1 of 3)',
      platform: 'Microsoft MSX2+',
      mediaType: 'Video - Snap',
      filename: 'D.C. Connection (Japan)(Disk 1 of 3)-01.mp4',
      publisher: 'Unknown',
      developer: 'Unknown',
      year: '1989',
      genre: 'Adventure',
      description: 'The MSX2+ archive-only fixture for D.C. Connection.',
      series: 'D.C. Connection',
      maxPlayers: '1',
      mediaKind: 'video',
    }),
    entry({
      title: 'Impossible Mission',
      platform: 'Commodore 64',
      mediaType: 'Box - Front',
      filename: 'Impossible Mission C64-01.png',
      publisher: 'Epyx',
      developer: 'Dennis Caswell',
      year: '1984',
      genre: 'Action / Puzzle',
      description: 'The C64 archive-only fixture for Impossible Mission.',
      series: 'Impossible Mission',
      maxPlayers: '1',
    }),
    entry({
      title: 'ShadowOfTheBeast_v2.1b_1357',
      platform: 'Commodore Amiga',
      mediaType: 'Box - Front',
      filename: 'ShadowOfTheBeast_v2.1b_1357-01.png',
      publisher: 'Psygnosis',
      developer: 'Reflections',
      year: '1989',
      genre: 'Action',
      description: 'The Amiga archive-only fixture for Shadow of the Beast.',
      series: 'Shadow of the Beast',
      maxPlayers: '1',
    }),
    entry({
      title: 'Lemmings_v1.4_1Disk_0270',
      platform: 'Commodore Amiga',
      mediaType: 'Box - Front',
      filename: 'Lemmings_v1.4_1Disk_0270-01.png',
      publisher: 'Psygnosis',
      developer: 'DMA Design',
      year: '1991',
      genre: 'Puzzle',
      description: 'The Amiga archive-only fixture for Lemmings.',
      series: 'Lemmings',
      maxPlayers: '1',
    }),
    entry({
      title: 'Turrican2_v1.5_0029',
      platform: 'Commodore Amiga',
      mediaType: 'Box - Front',
      filename: 'Turrican2_v1.5_0029-01.png',
      publisher: 'Rainbow Arts',
      developer: 'Factor 5',
      year: '1991',
      genre: 'Action',
      description: 'The Amiga archive-only fixture for Turrican II.',
      series: 'Turrican',
      maxPlayers: '1',
    }),
    entry({
      title: 'CannonFodder_v1.0_0860',
      platform: 'Commodore Amiga',
      mediaType: 'Box - Front',
      filename: 'CannonFodder_v1.0_0860-01.png',
      publisher: 'Sensible Software',
      developer: 'Sensible Software',
      year: '1993',
      genre: 'Action',
      description: 'The base Amiga archive-only fixture for Cannon Fodder.',
      series: 'Cannon Fodder',
      maxPlayers: '1',
    }),
    entry({
      title: 'Alien Breed 3D (Europe)',
      platform: 'Commodore Amiga CD32',
      mediaType: 'Box - Front',
      filename: 'Alien Breed 3D (Europe)-01.png',
      publisher: 'Team17',
      developer: 'Team17',
      year: '1995',
      genre: 'Shooter',
      description: 'The CD32 archive-only fixture for Alien Breed 3D.',
      series: 'Alien Breed',
      maxPlayers: '1',
    }),
    entry({
      title: 'Cannon Fodder (Europe)',
      platform: 'Commodore Amiga CD32',
      mediaType: 'Box - Front',
      filename: 'Cannon Fodder (Europe)-01.png',
      publisher: 'Sensible Software',
      developer: 'Sensible Software',
      year: '1993',
      genre: 'Action',
      description: 'The CD32 archive-only fixture for Cannon Fodder.',
      series: 'Cannon Fodder',
      maxPlayers: '1',
    }),
    entry({
      title: '1000 Miglia (1992)',
      platform: 'Microsoft MS-DOS',
      mediaType: 'Video - Snap',
      filename: '1000 Miglia (1992)-01.mp4',
      publisher: 'Simulmondo',
      developer: 'Simulmondo',
      year: '1992',
      genre: 'Racing',
      description: 'The MS-DOS archive-only fixture for 1000 Miglia.',
      series: '1000 Miglia',
      maxPlayers: '1',
      mediaKind: 'video',
    }),
    entry({
      title: '11th Hour, The (1995)',
      platform: 'Microsoft MS-DOS',
      mediaType: 'Video - Snap',
      filename: '11th Hour, The (1995)-01.mp4',
      publisher: 'Virgin Interactive',
      developer: 'Trilobyte',
      year: '1995',
      genre: 'Adventure',
      description: 'The MS-DOS archive-only fixture for The 11th Hour.',
      series: 'The 7th Guest',
      maxPlayers: '1',
      mediaKind: 'video',
    }),
    entry({
      title: 'Metal Gear Solid',
      platform: 'Sony Playstation',
      mediaType: 'Box - Front',
      filename: 'Metal Gear Solid PS1-01.png',
      publisher: 'Konami',
      developer: 'Konami Computer Entertainment Japan',
      year: '1998',
      genre: 'Action',
      description: 'The PS1 stealth action fixture from the Dewey knowledge-backed archive.',
      series: 'Metal Gear',
      maxPlayers: '1',
    }),
    entry({
      title: 'Tekken 3',
      platform: 'Sony Playstation',
      mediaType: 'Box - Front',
      filename: 'Tekken 3 PS1-01.png',
      publisher: 'Namco',
      developer: 'Namco',
      year: '1998',
      genre: 'Fighting',
      description: 'The PS1 fighting game fixture.',
      series: 'Tekken',
      maxPlayers: '2',
    }),
    entry({
      title: 'Ridge Racer',
      platform: 'Sony Playstation',
      mediaType: 'Box - Front',
      filename: 'Ridge Racer PS1-01.png',
      publisher: 'Namco',
      developer: 'Namco',
      year: '1995',
      genre: 'Racing',
      description: 'The PS1 racing game fixture.',
      series: 'Ridge Racer',
      maxPlayers: '1',
    }),
    entry({
      title: 'Final Fantasy X',
      platform: 'Sony Playstation 2',
      mediaType: 'Box - Front',
      filename: 'Final Fantasy X PS2-01.png',
      publisher: 'Square',
      developer: 'Square Product Development Division 1',
      year: '2001',
      genre: 'Role-Playing',
      description: 'The PS2 role-playing game fixture from the Dewey knowledge-backed archive.',
      series: 'Final Fantasy',
      maxPlayers: '1',
    }),
    entry({
      title: 'God of War',
      platform: 'Sony Playstation 2',
      mediaType: 'Box - Front',
      filename: 'God of War PS2-01.png',
      publisher: 'Sony Computer Entertainment',
      developer: 'Santa Monica Studio',
      year: '2005',
      genre: 'Action',
      description: 'The PS2 action game fixture.',
      series: 'God of War',
      maxPlayers: '1',
    }),
    entry({
      title: 'Tekken Tag Tournament',
      platform: 'Sony Playstation 2',
      mediaType: 'Box - Front',
      filename: 'Tekken Tag Tournament PS2-01.png',
      publisher: 'Namco',
      developer: 'Namco',
      year: '2000',
      genre: 'Fighting',
      description: 'The PS2 fighting game fixture.',
      series: 'Tekken',
      maxPlayers: '2',
    }),
    entry({
      title: 'Batman: Arkham Asylum',
      platform: 'Sony Playstation 3',
      mediaType: 'Box - Front',
      filename: 'Batman Arkham Asylum PS3-01.png',
      publisher: 'Eidos',
      developer: 'Rocksteady Studios',
      year: '2009',
      genre: 'Action',
      description: 'The PS3 action game fixture from the Dewey knowledge-backed archive.',
      series: 'Batman',
      maxPlayers: '1',
    }),
    entry({
      title: 'God of War III',
      platform: 'Sony Playstation 3',
      mediaType: 'Box - Front',
      filename: 'God of War III PS3-01.png',
      publisher: 'Sony Computer Entertainment',
      developer: 'Santa Monica Studio',
      year: '2010',
      genre: 'Action',
      description: 'The PS3 action game fixture.',
      series: 'God of War',
      maxPlayers: '1',
    }),
    entry({
      title: 'Grand Theft Auto V',
      platform: 'Sony Playstation 3',
      mediaType: 'Box - Front',
      filename: 'Grand Theft Auto V PS3-01.png',
      publisher: 'Rockstar Games',
      developer: 'Rockstar North',
      year: '2013',
      genre: 'Action',
      description: 'The PS3 open-world game fixture.',
      series: 'Grand Theft Auto',
      maxPlayers: '1',
    }),
    entry({
      title: 'NBA Jam',
      platform: 'Sony Playstation 3',
      mediaType: 'Box - Front',
      filename: 'NBA Jam PS3-01.png',
      publisher: 'EA Sports',
      developer: 'EA Canada',
      year: '2010',
      genre: 'Sports',
      description: 'The PS3 home version of NBA Jam.',
      series: 'NBA Jam',
      maxPlayers: '4',
    }),
    entry({
      title: 'Ridge Racer 7',
      platform: 'Sony Playstation 3',
      mediaType: 'Box - Front',
      filename: 'Ridge Racer 7 PS3-01.png',
      publisher: 'Namco Bandai Games',
      developer: 'Namco',
      year: '2006',
      genre: 'Racing',
      description: 'The PS3 Ridge Racer launch fixture.',
      series: 'Ridge Racer',
      maxPlayers: '1',
    }),
    entry({
      title: 'Street Fighter IV',
      platform: 'Sony Playstation 3',
      mediaType: 'Box - Front',
      filename: 'Street Fighter IV PS3-01.png',
      publisher: 'Capcom',
      developer: 'Capcom',
      year: '2009',
      genre: 'Fighting',
      description: 'The PS3 numbered Street Fighter sequel fixture.',
      series: 'Street Fighter',
      maxPlayers: '2',
    }),
    entry({
      title: 'Tekken 6',
      platform: 'Sony PSP',
      mediaType: 'Box - Front',
      filename: 'Tekken 6 PSP-01.png',
      publisher: 'Namco Bandai Games',
      developer: 'Bandai Namco Games',
      year: '2009',
      genre: 'Fighting',
      description: 'The PSP fighting game fixture.',
      series: 'Tekken',
      maxPlayers: '2',
    }),
    entry({
      title: 'God of War: Ghost of Sparta',
      platform: 'Sony PSP',
      mediaType: 'Box - Front',
      filename: 'God of War Ghost of Sparta PSP-01.png',
      publisher: 'Sony Computer Entertainment',
      developer: 'Ready at Dawn',
      year: '2010',
      genre: 'Action',
      description: 'The PSP action game fixture.',
      series: 'God of War',
      maxPlayers: '1',
    }),
    entry({
      title: 'History: Ice Road Truckers',
      platform: 'Sony PSP Minis',
      mediaType: 'Box - Front',
      filename: 'History Ice Road Truckers PSP Minis-01.png',
      publisher: 'Digital Tales',
      developer: 'Slitherine',
      year: '2010',
      genre: 'Driving',
      description: 'The PSP Minis driving fixture.',
      series: 'History',
      maxPlayers: '1',
    }),
    entry({
      title: 'Metroid Fusion',
      platform: 'Nintendo Game Boy Advance',
      mediaType: 'Box - Front',
      filename: 'Metroid Fusion-01.png',
      publisher: 'Nintendo',
      developer: 'Nintendo R&D1',
      year: '2002',
      genre: 'Action / Adventure',
      description: 'The GBA Metroid sequel.',
      series: 'Metroid',
      maxPlayers: '1',
    }),
    entry({
      title: 'Sonic Advance',
      platform: 'Nintendo Game Boy Advance',
      mediaType: 'Box - Front',
      filename: 'Sonic Advance-01.png',
      publisher: 'Sega',
      developer: 'Dimps',
      year: '2001',
      genre: 'Platform',
      description: 'The GBA Sonic platformer.',
      series: 'Sonic',
      maxPlayers: '1',
    }),
    entry({
      title: 'Mario Kart: Super Circuit',
      platform: 'Nintendo Game Boy Advance',
      mediaType: 'Box - Front',
      filename: 'Mario Kart Super Circuit-01.png',
      publisher: 'Nintendo',
      developer: 'Intelligent Systems',
      year: '2001',
      genre: 'Racing',
      description: 'The GBA Mario Kart game.',
      series: 'Mario Kart',
      maxPlayers: '4',
    }),
    entry({
      title: 'Advance Wars',
      platform: 'Nintendo Game Boy Advance',
      mediaType: 'Box - Front',
      filename: 'Advance Wars-01.png',
      publisher: 'Nintendo',
      developer: 'Intelligent Systems',
      year: '2001',
      genre: 'Strategy',
      description: 'The GBA tactics game.',
      series: 'Advance Wars',
      maxPlayers: '4',
    }),
    entry({
      title: 'Tetris',
      platform: 'Nintendo Game Boy',
      mediaType: 'Box - Front',
      filename: 'Tetris-01.png',
      publisher: 'Nintendo',
      developer: 'Bullet-Proof Software',
      year: '1989',
      genre: 'Puzzle',
      description: 'The original Game Boy puzzle fixture.',
      series: 'Tetris',
      maxPlayers: '2',
    }),
    entry({
      title: 'Super Mario Land',
      platform: 'Nintendo Game Boy',
      mediaType: 'Box - Front',
      filename: 'Super Mario Land-01.png',
      publisher: 'Nintendo',
      developer: 'Nintendo R&D1',
      year: '1989',
      genre: 'Platform',
      description: 'The first Game Boy Mario platformer.',
      series: 'Super Mario',
      maxPlayers: '1',
    }),
    entry({
      title: "The Legend of Zelda: Link's Awakening",
      platform: 'Nintendo Game Boy',
      mediaType: 'Box - Front',
      filename: 'The Legend of Zelda Link_s Awakening-01.png',
      publisher: 'Nintendo',
      developer: 'Nintendo EAD',
      year: '1993',
      genre: 'Action / Adventure',
      description: 'The Game Boy Zelda adventure.',
      series: 'The Legend of Zelda',
      maxPlayers: '1',
    }),
    entry({
      title: 'Donkey Kong',
      platform: 'Nintendo Game Boy',
      mediaType: 'Box - Front',
      filename: 'Donkey Kong Game Boy-01.png',
      publisher: 'Nintendo',
      developer: 'Nintendo EAD',
      year: '1994',
      genre: 'Platform',
      description: 'The Game Boy Donkey Kong puzzle-platformer.',
      series: 'Donkey Kong',
      maxPlayers: '1',
    }),
    entry({
      title: 'Pac-Man',
      platform: 'Nintendo Game Boy',
      mediaType: 'Box - Front',
      filename: 'Pac-Man Game Boy-01.png',
      publisher: 'Namco',
      developer: 'Namco',
      year: '1991',
      genre: 'Maze',
      description: 'The Game Boy Pac-Man port.',
      series: 'Pac-Man',
      maxPlayers: '1',
    }),
    entry({
      title: 'Street Fighter',
      platform: 'Arcade',
      mediaType: 'Arcade - Cabinet',
      filename: 'Street Fighter-01.png',
      publisher: 'Capcom',
      developer: 'Capcom',
      year: '1987',
      genre: 'Fighting',
      description: 'The original arcade Street Fighter.',
    }),
    entry({
      title: 'NBA Jam',
      platform: 'Arcade',
      mediaType: 'Arcade - Cabinet',
      filename: 'NBA Jam Arcade-01.png',
      publisher: 'Midway',
      developer: 'Midway',
      year: '1993',
      genre: 'Sports',
      description: 'The original NBA Jam arcade cabinet.',
    }),
    entry({
      title: 'Rampage',
      platform: 'Arcade',
      mediaType: 'Arcade - Cabinet',
      filename: 'Rampage Arcade-01.png',
      publisher: 'Bally Midway',
      developer: 'Bally Midway',
      year: '1986',
      genre: 'Action',
      description: 'The original Rampage arcade cabinet.',
    }),
    entry({
      title: 'Pokemon Crystal',
      platform: 'Nintendo Game Boy Color',
      mediaType: 'Box - Front',
      filename: 'Pokemon Crystal-01.png',
      publisher: 'Nintendo',
      developer: 'Game Freak',
      year: '2000',
      genre: 'Role-Playing',
      description: 'The Game Boy Color Pokemon entry used for GBC platform routing checks.',
    }),
    entry({
      title: 'Pokemon Crystal',
      platform: 'Nintendo Game Boy Color',
      mediaType: 'Video - Snap',
      filename: 'Pokemon Crystal-01.mp4',
      mediaKind: 'video',
      publisher: 'Nintendo',
      developer: 'Game Freak',
      year: '2000',
      genre: 'Role-Playing',
      description: 'The Game Boy Color Pokemon video entry.',
    }),
    entry({
      title: 'Pokemon Crystal',
      platform: 'Nintendo Game Boy Color',
      mediaType: 'Screenshot - Game Title',
      filename: 'Pokemon Crystal-01.png',
      publisher: 'Nintendo',
      developer: 'Game Freak',
      year: '2000',
      genre: 'Role-Playing',
      description: 'The Game Boy Color Pokemon title-screen entry.',
    }),
    entry({
      title: 'Pokemon Crystal',
      platform: 'Nintendo Game Boy Color',
      mediaType: 'Clear Logo',
      filename: 'Pokemon Crystal-01.png',
      publisher: 'Nintendo',
      developer: 'Game Freak',
      year: '2000',
      genre: 'Role-Playing',
      description: 'The Game Boy Color Pokemon logo entry.',
    }),
    entry({
      title: 'Super Mario Bros. Deluxe',
      platform: 'Nintendo Game Boy Color',
      mediaType: 'Video - Snap',
      filename: 'Super Mario Bros. Deluxe-01.mp4',
      mediaKind: 'video',
      publisher: 'Nintendo',
      developer: 'Nintendo',
      year: '1999',
      genre: 'Platformer',
      description: 'The GBC Mario video snap used for archive media ordering checks.',
    }),
    entry({
      title: 'Tetris DX',
      platform: 'Nintendo Game Boy Color',
      mediaType: 'Screenshot - Game Title',
      filename: 'Tetris DX-01.png',
      publisher: 'Nintendo',
      developer: 'Nintendo',
      year: '1998',
      genre: 'Puzzle',
      description: 'The GBC Tetris title screen used for explicit media checks.',
    }),
    entry({
      title: 'Wario Land 3',
      platform: 'Nintendo Game Boy Color',
      mediaType: 'Cart - Front',
      filename: 'Wario Land 3-01.png',
      publisher: 'Nintendo',
      developer: 'Nintendo',
      year: '2000',
      genre: 'Platformer',
      description: 'The GBC Wario cart art used for explicit media checks.',
    }),
    entry({
      title: 'The Legend of Zelda_ Oracle of Ages',
      platform: 'Nintendo Game Boy Color',
      mediaType: 'Screenshot - Gameplay',
      filename: 'The Legend of Zelda_ Oracle of Ages-01.png',
      publisher: 'Nintendo',
      developer: 'Capcom',
      year: '2001',
      genre: 'Action-Adventure',
      description: 'The GBC Zelda gameplay screenshot used for title cleanup checks.',
    }),
    entry({
      title: '1942',
      platform: 'Nintendo Game Boy Color',
      mediaType: 'Box - Front',
      filename: '1942 GBC-01.png',
      publisher: 'Capcom',
      developer: 'Capcom',
      year: '2000',
      genre: 'Shooter',
      description: 'The Game Boy Color 1942 card must not satisfy original Game Boy locks.',
    }),
    entry({
      title: 'Double Dragon',
      platform: 'Arcade',
      mediaType: 'Arcade - Cabinet',
      filename: 'Double Dragon Arcade-01.png',
      publisher: 'Technos Japan',
      developer: 'Technos Japan',
      year: '1987',
      genre: 'Beat em up',
      description: 'The original arcade beat em up.',
    }),
    entry({
      title: 'Double Dragon',
      platform: 'Nintendo Entertainment System',
      mediaType: 'Box - Front',
      filename: 'Double Dragon NES-01.png',
      publisher: 'Tradewest',
      developer: 'Technos Japan',
      year: '1988',
      genre: 'Beat em up',
      description: 'The NES home version of Double Dragon.',
    }),
  ]);
}

beforeEach(() => {
  tempRoot = fs.mkdtempSync(path.join(os.tmpdir(), 'dewey-search-v2-'));
  sourcePath = path.join(tempRoot, 'gateway', 'data', 'dewey_art_index.json');
  cachePath = path.join(tempRoot, '.aa', 'cache', 'dewey-search-v2.sqlite');
});

afterEach(() => {
  jest.restoreAllMocks();
  resetDeweySearchCatalogForTests();
  fs.rmSync(tempRoot, { recursive: true, force: true });
});

describe('Dewey Search V2 route', () => {
  it.each(READY_ARCHIVE_PLATFORM_CONTRACTS.map(contract => [
    contract.platform,
    contract.aliases[0],
    contract.sampleTitles[0],
    contract.mediaOrder[0],
  ]))('filters ready archive aliases to %s', async (platform, alias, title, expectedMediaType) => {
    const contract = READY_ARCHIVE_PLATFORM_CONTRACTS.find(candidate => candidate.platform === platform);
    writeFixtureIndex(readyArchiveBatchFixtureEntries(contract, title));

    const response = await request(createApp())
      .post('/api/local/dewey/search')
      .set('x-scope', 'state')
      .send({ query: `show me ${title} ${alias}` })
      .expect(200);

    expect(response.body.items[0]).toMatchObject({
      title,
      platform,
      sourceType: 'local',
      isLocalArtwork: true,
      mediaTypeDisplayed: expectedMediaType,
    });
    expect(response.body.items[0].platform).not.toBe('Arcade');
    expect(response.body.diagnostic).toMatchObject({
      reason: 'platform_title_request',
    });
  });

  it('fails loud when the gateway art index source is missing', async () => {
    const response = await request(createApp())
      .post('/api/local/dewey/search')
      .set('x-scope', 'state')
      .send({ query: 'Show me pictures of Mario, please' })
      .expect(503);

    expect(response.body).toMatchObject({
      items: [],
      error: 'archive_index_unavailable',
    });
  });

  it('requires x-scope on the live local search route', async () => {
    seedIndex();

    const response = await request(createApp())
      .post('/api/local/dewey/search')
      .send({ query: 'Pac-Man' })
      .expect(400);

    expect(response.body).toMatchObject({
      items: [],
      error: 'missing_scope',
    });
  });

  it('rejects overlong cabinet search queries before opening the archive', async () => {
    seedIndex();

    const response = await request(createApp())
      .post('/api/local/dewey/search')
      .set('x-scope', 'state')
      .send({ query: 'x'.repeat(501) })
      .expect(400);

    expect(response.body).toMatchObject({
      items: [],
      error: 'query too long (max 500 characters)',
    });
  });

  it('serves hardware queries from the local resolver without calling Gemini', async () => {
    const primaryMedia = {
      url: '/api/launchbox/image/Nintendo%20Entertainment%20System/Console%20Photo/NES-01.png',
      type: 'Console Photo',
      folder: 'Console Photo',
      sourceTree: 'dewey_artwork',
    };
    const hardwareResolver = jest.fn(() => ({
      entity: {
        title: 'Nintendo Entertainment System Console',
        platform: 'Nintendo Entertainment System',
        developer: 'Nintendo',
        publisher: 'Nintendo',
        notes: 'Nintendo home console hardware.',
      },
      game: {
        title: 'Nintendo Entertainment System Console',
        platform: 'Nintendo Entertainment System',
        developer: 'Nintendo',
        publisher: 'Nintendo',
        genre: 'Arcade hardware',
        notes: 'Nintendo home console hardware.',
        series: 'Nintendo Entertainment System Console',
      },
      primaryMedia,
      images: [primaryMedia],
    }));
    const groundedChat = jest.fn();

    const response = await request(createApp({ searchMode: 'hybrid', hardwareResolver, geminiChat: groundedChat }))
      .post('/api/local/dewey/search')
      .set('x-scope', 'state')
      .send({ query: 'Show me the NES console' })
      .expect(200);

    expect(hardwareResolver).toHaveBeenCalledWith('Show me the NES console');
    expect(groundedChat).not.toHaveBeenCalled();
    expect(response.body.items[0]).toMatchObject({
      title: 'Nintendo Entertainment System Console',
      platform: 'Nintendo Entertainment System',
      sourceType: 'local',
      isLocalArtwork: true,
      mediaTypeDisplayed: 'Console Photo',
      image: primaryMedia.url,
    });
    expect(response.body.diagnostic).toMatchObject({
      reason: 'hardware_entity',
      sourceType: 'local',
    });
  });

  it('serves Atari 2600 hardware media locally without calling Wright or arcade gallery search', async () => {
    const primaryMedia = {
      url: '/api/launchbox/image/Atari%202600/Console%20Photo/Atari%202600-01.png',
      type: 'Console Photo',
      folder: 'Console Photo',
      sourceTree: 'dewey_artwork',
    };
    const hardwareResolver = jest.fn(() => ({
      entity: {
        title: 'Atari 2600 Console',
        platform: 'Atari 2600',
        developer: 'Atari',
        publisher: 'Atari',
        notes: 'Atari home console hardware.',
      },
      game: {
        title: 'Atari 2600 Console',
        platform: 'Atari 2600',
        developer: 'Atari',
        publisher: 'Atari',
        genre: 'Arcade hardware',
        notes: 'Atari home console hardware.',
      },
      primaryMedia,
      images: [primaryMedia],
    }));
    const arcadeMediaResolver = jest.fn(() => {
      throw new Error('arcade resolver should not run for hardware hits');
    });
    const groundedChat = jest.fn();

    const response = await request(createApp({
      searchMode: 'hybrid',
      hardwareResolver,
      arcadeMediaResolver,
      geminiChat: groundedChat,
    }))
      .post('/api/local/dewey/search')
      .set('x-scope', 'state')
      .send({ query: 'Show me the Atari 2600' })
      .expect(200);

    expect(hardwareResolver).toHaveBeenCalledWith('Show me the Atari 2600');
    expect(arcadeMediaResolver).not.toHaveBeenCalled();
    expect(groundedChat).not.toHaveBeenCalled();
    expect(response.body.items[0]).toMatchObject({
      title: 'Atari 2600 Console',
      platform: 'Atari 2600',
      sourceType: 'local',
      isLocalArtwork: true,
      mediaTypeDisplayed: 'Console Photo',
      image: primaryMedia.url,
    });
    expect(response.body.diagnostic).toMatchObject({
      reason: 'hardware_entity',
      persona: 'dewey',
      sourceType: 'local',
    });
  });

  it('serves arcade cabinet galleries locally before Wright grounded search', async () => {
    const hardwareResolver = jest.fn(() => null);
    const arcadeMediaResolver = jest.fn(() => ({
      found: true,
      game: {
        title: 'Pac-Man',
        platform: 'Arcade',
        publisher: 'Namco',
        developer: 'Namco',
        year: '1980',
        genre: 'Maze',
        notes: 'Pac-Man turned maze chasing into a worldwide arcade icon.',
      },
      media: [
        {
          url: '/api/launchbox/image/Arcade/Arcade%20-%20Cabinet/Pac-Man-01.png',
          type: 'Cabinet',
          folder: 'Arcade - Cabinet',
          sourceTree: 'dewey_artwork',
          kind: 'image',
        },
        {
          url: '/api/launchbox/video/Arcade/Pac-Man-01.mp4',
          poster: '/api/launchbox/image/Arcade/Screenshot%20-%20Gameplay/Pac-Man-01.png',
          type: 'Gameplay Video',
          folder: 'Video - Snap',
          sourceTree: 'launchbox_videos',
          kind: 'video',
        },
        {
          url: '/api/launchbox/image/Arcade/Arcade%20-%20Marquee/Pac-Man-01.png',
          type: 'Marquee',
          folder: 'Arcade - Marquee',
          sourceTree: 'dewey_artwork',
          kind: 'image',
        },
        {
          url: '/api/launchbox/image/Arcade/Arcade%20-%20Control%20Panel/Pac-Man-01.png',
          type: 'Control Panel',
          folder: 'Arcade - Control Panel',
          sourceTree: 'dewey_artwork',
          kind: 'image',
        },
        {
          url: '/api/launchbox/image/Arcade/Advertisement%20Flyer%20-%20Front/Pac-Man-01.jpg',
          type: 'Advertisement Flyer',
          folder: 'Advertisement Flyer - Front',
          sourceTree: 'dewey_artwork',
          kind: 'image',
        },
      ],
      diagnostic: {
        reason: 'arcade_media_gallery',
        media_count: 5,
      },
    }));
    const groundedChat = jest.fn();

    const response = await request(createApp({
      searchMode: 'hybrid',
      hardwareResolver,
      arcadeMediaResolver,
      geminiChat: groundedChat,
    }))
      .post('/api/local/dewey/search')
      .set('x-scope', 'state')
      .send({ query: 'Tell me about Pac-Man' })
      .expect(200);

    expect(hardwareResolver).toHaveBeenCalledWith('Tell me about Pac-Man');
    expect(arcadeMediaResolver).toHaveBeenCalledWith('Tell me about Pac-Man');
    expect(groundedChat).not.toHaveBeenCalled();
    expect(response.body.items).toHaveLength(5);
    expect(response.body.items[0]).toMatchObject({
      title: 'Pac-Man',
      platform: 'Arcade',
      kind: 'image',
      mediaTypeDisplayed: 'Cabinet',
      image: '/api/launchbox/image/Arcade/Arcade%20-%20Cabinet/Pac-Man-01.png',
      sourceType: 'local',
      isLocalArtwork: true,
    });
    expect(response.body.items[1]).toMatchObject({
      kind: 'video',
      mediaTypeDisplayed: 'Gameplay Video',
      url: '/api/launchbox/video/Arcade/Pac-Man-01.mp4',
      videoUrl: '/api/launchbox/video/Arcade/Pac-Man-01.mp4',
      image: '/api/launchbox/image/Arcade/Screenshot%20-%20Gameplay/Pac-Man-01.png',
      poster: '/api/launchbox/image/Arcade/Screenshot%20-%20Gameplay/Pac-Man-01.png',
    });
    expect(response.body.items.map(item => item.mediaTypeDisplayed)).toEqual([
      'Cabinet',
      'Gameplay Video',
      'Marquee',
      'Control Panel',
      'Advertisement Flyer',
    ]);
    expect(response.body.diagnostic).toMatchObject({
      reason: 'arcade_media_gallery',
      persona: 'dewey',
      sourceType: 'local',
      items: 5,
    });
  });

  it.each(['Spy Hunter', 'Galaga', 'Ridge Racer'])(
    'serves %s as a multi-item local arcade gallery before Wright',
    async (title) => {
      const hardwareResolver = jest.fn(() => null);
      const arcadeMediaResolver = jest.fn(() => arcadeGalleryFixture(title));
      const groundedChat = jest.fn();

      const response = await request(createApp({
        searchMode: 'hybrid',
        hardwareResolver,
        arcadeMediaResolver,
        geminiChat: groundedChat,
      }))
        .post('/api/local/dewey/search')
        .set('x-scope', 'state')
        .send({ query: `Show me the ${title} arcade cabinet` })
        .expect(200);

      expect(groundedChat).not.toHaveBeenCalled();
      expect(response.body.items).toHaveLength(3);
      expect(response.body.items[0]).toMatchObject({
        title,
        platform: 'Arcade',
        kind: 'image',
        mediaTypeDisplayed: 'Cabinet',
        sourceType: 'local',
        isLocalArtwork: true,
      });
      expect(response.body.items[1]).toMatchObject({
        title,
        kind: 'video',
        mediaTypeDisplayed: 'Gameplay Video',
        videoUrl: `/api/launchbox/video/Arcade/${encodeURIComponent(title)}-01.mp4`,
      });
      expect(response.body.items.map(item => item.mediaTypeDisplayed)).toEqual([
        'Cabinet',
        'Gameplay Video',
        'Marquee',
      ]);
      expect(response.body.diagnostic).toMatchObject({
        reason: 'arcade_media_gallery',
        persona: 'dewey',
        sourceType: 'local',
        matchType: 'exact',
        items: 3,
      });
    },
  );

  it.each([
    ['OutRun 2006', 'Out Run'],
    ['NBA Jam 2001', 'NBA Jam'],
  ])('exposes fuzzy arcade diagnostics for %s -> %s', async (queryTitle, resolvedTitle) => {
    const hardwareResolver = jest.fn(() => null);
    const arcadeMediaResolver = jest.fn(() => arcadeGalleryFixture(resolvedTitle, {
      matchType: 'fuzzy_arcade_match',
      matchStrategy: 'trigram_fuzzy',
    }));
    const groundedChat = jest.fn();

    const response = await request(createApp({
      searchMode: 'hybrid',
      hardwareResolver,
      arcadeMediaResolver,
      geminiChat: groundedChat,
    }))
      .post('/api/local/dewey/search')
      .set('x-scope', 'state')
      .send({ query: `Show me ${queryTitle} arcade cabinet` })
      .expect(200);

    expect(groundedChat).not.toHaveBeenCalled();
    expect(response.body.items[0]).toMatchObject({
      title: resolvedTitle,
      platform: 'Arcade',
      sourceType: 'local',
    });
    expect(response.body.diagnostic).toMatchObject({
      reason: 'arcade_media_gallery',
      persona: 'dewey',
      matchStrategy: 'trigram_fuzzy',
      matchType: 'fuzzy_arcade_match',
    });
  });

  it.each([
    ['Pac-Man', 'Pac-Man', 'exact'],
    ['Ms Packman', 'Ms. Pac-Man', 'alias'],
  ])('preserves %s arcade gallery match diagnostics', async (queryTitle, resolvedTitle, matchType) => {
    const hardwareResolver = jest.fn(() => null);
    const arcadeMediaResolver = jest.fn(() => arcadeGalleryFixture(resolvedTitle, {
      matchType,
      matchStrategy: matchType === 'alias' ? 'exact_or_alias' : 'title_regex',
    }));
    const groundedChat = jest.fn();

    const response = await request(createApp({
      searchMode: 'hybrid',
      hardwareResolver,
      arcadeMediaResolver,
      geminiChat: groundedChat,
    }))
      .post('/api/local/dewey/search')
      .set('x-scope', 'state')
      .send({ query: `Tell me about ${queryTitle} cabinet` })
      .expect(200);

    expect(response.body.items[0].title).toBe(resolvedTitle);
    expect(response.body.diagnostic).toMatchObject({
      reason: 'arcade_media_gallery',
      matchType,
    });
    expect(groundedChat).not.toHaveBeenCalled();
  });

  it('returns rejected_generic_subject without falling through to Wright', async () => {
    const hardwareResolver = jest.fn(() => null);
    const arcadeMediaResolver = jest.fn(() => ({
      found: false,
      game: null,
      media: [],
      diagnostic: {
        reason: 'rejected_generic_subject',
        matchStrategy: 'none',
        matchType: 'rejected_generic_subject',
        rejectedSubject: 'arcade',
      },
    }));
    const groundedChat = jest.fn();

    const response = await request(createApp({
      searchMode: 'hybrid',
      hardwareResolver,
      arcadeMediaResolver,
      geminiChat: groundedChat,
    }))
      .post('/api/local/dewey/search')
      .set('x-scope', 'state')
      .send({ query: 'Show me the arcade cabinet' })
      .expect(200);

    expect(response.body.items).toEqual([]);
    expect(response.body.diagnostic).toMatchObject({
      reason: 'rejected_generic_subject',
      persona: 'dewey',
      matchType: 'rejected_generic_subject',
      rejectedSubject: 'arcade',
    });
    expect(groundedChat).not.toHaveBeenCalled();
  });

  it('fails loud when arcade gallery resolution runs before the LaunchBox index is ready', async () => {
    const hardwareResolver = jest.fn(() => null);
    const notReadyError = Object.assign(new Error('index is still warming'), {
      code: 'launchbox_index_not_ready',
      status: 503,
      details: { source: 'uninitialized' },
    });
    const arcadeMediaResolver = jest.fn(() => {
      throw notReadyError;
    });
    const groundedChat = jest.fn();

    const response = await request(createApp({
      searchMode: 'hybrid',
      hardwareResolver,
      arcadeMediaResolver,
      geminiChat: groundedChat,
    }))
      .post('/api/local/dewey/search')
      .set('x-scope', 'state')
      .send({ query: 'Show me Galaga arcade cabinet' })
      .expect(503);

    expect(response.body).toMatchObject({
      items: [],
      error: 'launchbox_index_not_ready',
      diagnostic: {
        reason: 'index_not_ready',
        persona: 'dewey',
        sourceType: 'local',
        details: { source: 'uninitialized' },
      },
    });
    expect(groundedChat).not.toHaveBeenCalled();
  });

  it('serves platform-only console photos locally before cloud search', async () => {
    const hardwareResolver = jest.fn(() => null);
    const groundedChat = jest.fn();

    const response = await request(createApp({ searchMode: 'hybrid', hardwareResolver, geminiChat: groundedChat }))
      .post('/api/local/dewey/search')
      .set('x-scope', 'state')
      .send({ query: 'Show me the Dreamcast' })
      .expect(200);

    expect(groundedChat).not.toHaveBeenCalled();
    expect(response.body.items[0]).toMatchObject({
      title: 'Sega Dreamcast Console',
      platform: 'Sega Dreamcast',
      sourceType: 'local',
      isLocalArtwork: true,
      mediaTypeDisplayed: 'Console Photo',
    });
    expect(response.body.items[0].image).toContain('/api/launchbox/image/Sega%20Dreamcast/Console%20Photo/');
  }, 15000);

  it('serves platform controller photos locally before cloud search', async () => {
    const hardwareResolver = jest.fn(() => null);
    const groundedChat = jest.fn();

    const response = await request(createApp({ searchMode: 'hybrid', hardwareResolver, geminiChat: groundedChat }))
      .post('/api/local/dewey/search')
      .set('x-scope', 'state')
      .send({ query: 'What does an NES controller look like?' })
      .expect(200);

    expect(groundedChat).not.toHaveBeenCalled();
    expect(response.body.items[0]).toMatchObject({
      title: 'Nintendo Entertainment System Controller',
      platform: 'Nintendo Entertainment System',
      sourceType: 'local',
      isLocalArtwork: true,
      mediaTypeDisplayed: 'Controller',
    });
    expect(response.body.items[0].image).toContain('/api/launchbox/image/Nintendo%20Entertainment%20System/Controller/');
  });

  it('does not treat game cabinet wording as platform hardware', async () => {
    const hardwareResolver = jest.fn(() => null);
    const arcadeMediaResolver = jest.fn(() => null);
    const groundedChat = jest.fn(async () => ({
      message: {
        role: 'assistant',
        content: JSON.stringify({
          items: [{
            title: 'Robotron: 2084 cabinet',
            description: 'Robotron: 2084 cabinet information from grounded web search.',
            sourceUrl: 'https://www.arcade-museum.com/Videogame/robotron-2084',
          }],
          sources: [{ title: 'Robotron source', url: 'https://www.arcade-museum.com/Videogame/robotron-2084' }],
        }),
      },
      grounding_metadata: null,
    }));

    const response = await request(createApp({
      searchMode: 'hybrid',
      hardwareResolver,
      arcadeMediaResolver,
      geminiChat: groundedChat,
    }))
      .post('/api/local/dewey/search')
      .set('x-scope', 'state')
      .send({ query: 'Robotron 2084 cabinet' })
      .expect(200);

    expect(groundedChat).toHaveBeenCalledTimes(1);
    expect(response.body.items[0]).toMatchObject({
      title: 'Robotron: 2084 cabinet',
      source: 'web-grounded',
      sourceType: 'web',
      sourceUrl: 'https://www.arcade-museum.com/Videogame/robotron-2084',
    });
  });

  it('defaults non-hardware searches to grounded Gemini and normalizes web items', async () => {
    const originalSearchMode = process.env.DEWEY_SEARCH_MODE;
    delete process.env.DEWEY_SEARCH_MODE;

    try {
      const hardwareResolver = jest.fn(() => null);
      const arcadeMediaResolver = jest.fn(() => null);
      const groundedChat = jest.fn(async () => ({
        message: {
          role: 'assistant',
          content: JSON.stringify({
            items: [{
              title: 'RoboCharm',
              description: 'RoboCharm is a modern indie arcade-style game referenced in public web material.',
              year: '2024',
              publisher: 'RoboCharm Studio',
              genre: 'Puzzle',
              image: 'https://example.test/robocharm.png',
              sourceUrl: 'https://en.wikipedia.org/wiki/RoboCharm',
            }],
            sources: [{ title: 'RoboCharm source', url: 'https://en.wikipedia.org/wiki/RoboCharm' }],
          }),
        },
        grounding_metadata: {
          search_queries: ['RoboCharm arcade game'],
          grounding_chunks: [{ web: { title: 'Grounded source', uri: 'https://www.mobygames.com/game/robocharm' } }],
        },
      }));

      const response = await request(createApp({
        searchMode: null,
        hardwareResolver,
        arcadeMediaResolver,
        geminiChat: groundedChat,
      }))
        .post('/api/local/dewey/search')
        .set('x-scope', 'state')
        .send({ query: 'Tell me about RoboCharm' })
        .expect(200);

      expect(hardwareResolver).toHaveBeenCalledWith('Tell me about RoboCharm');
      expect(groundedChat).toHaveBeenCalledTimes(1);
      expect(groundedChat.mock.calls[0][0]).toMatchObject({
        panel: 'dewey-search',
        grounding: true,
      });
      expect(groundedChat.mock.calls[0][0].system).toContain('You are Wright');
      expect(response.body.items[0]).toMatchObject({
        title: 'RoboCharm',
        source: 'web-grounded',
        sourceType: 'web',
        sourceUrl: 'https://en.wikipedia.org/wiki/RoboCharm',
        image: 'https://example.test/robocharm.png',
      });
      expect(response.body.sources).toEqual([
        { title: 'RoboCharm source', url: 'https://en.wikipedia.org/wiki/RoboCharm' },
        { title: 'Grounded source', url: 'https://www.mobygames.com/game/robocharm' },
      ]);
      expect(response.body.grounding_metadata.search_queries).toEqual(['RoboCharm arcade game']);
      expect(response.body.diagnostic).toMatchObject({
        reason: 'grounded_web_search',
        persona: 'wright',
        sourceType: 'web',
      });
    } finally {
      if (originalSearchMode === undefined) delete process.env.DEWEY_SEARCH_MODE;
      else process.env.DEWEY_SEARCH_MODE = originalSearchMode;
    }
  });

  it('serves explicit NES title lore from local archive before Wright', async () => {
    seedIndex();
    const hardwareResolver = jest.fn(() => null);
    const arcadeMediaResolver = jest.fn(() => null);
    const groundedChat = jest.fn();

    const response = await request(createApp({
      searchMode: 'hybrid',
      hardwareResolver,
      arcadeMediaResolver,
      geminiChat: groundedChat,
    }))
      .post('/api/local/dewey/search')
      .set('x-scope', 'state')
      .send({ query: 'Tell me about Zelda for NES' })
      .expect(200);

    expect(hardwareResolver).toHaveBeenCalledWith('Tell me about Zelda for NES');
    expect(arcadeMediaResolver).not.toHaveBeenCalled();
    expect(groundedChat).not.toHaveBeenCalled();
    expect(response.body.items[0]).toMatchObject({
      title: 'The Legend of Zelda',
      platform: 'Nintendo Entertainment System',
      sourceType: 'local',
      isLocalArtwork: true,
      mediaTypeDisplayed: 'Box - Front',
      resolvedImageTypeKey: 'box front',
    });
    expect(response.body.diagnostic).toMatchObject({
      reason: 'platform_title_request',
    });
  });

  it('serves explicit SNES title lore from local archive before Wright', async () => {
    seedIndex();
    const hardwareResolver = jest.fn(() => null);
    const arcadeMediaResolver = jest.fn(() => null);
    const groundedChat = jest.fn();

    const response = await request(createApp({
      searchMode: 'hybrid',
      hardwareResolver,
      arcadeMediaResolver,
      geminiChat: groundedChat,
    }))
      .post('/api/local/dewey/search')
      .set('x-scope', 'state')
      .send({ query: 'Tell me about Super Mario World for SNES' })
      .expect(200);

    expect(hardwareResolver).toHaveBeenCalledWith('Tell me about Super Mario World for SNES');
    expect(arcadeMediaResolver).not.toHaveBeenCalled();
    expect(groundedChat).not.toHaveBeenCalled();
    expect(response.body.items[0]).toMatchObject({
      title: 'Super Mario World',
      platform: 'Super Nintendo Entertainment System',
      sourceType: 'local',
      isLocalArtwork: true,
      mediaTypeDisplayed: 'Box - Front',
      resolvedImageTypeKey: 'box front',
    });
    expect(response.body.diagnostic).toMatchObject({
      reason: 'platform_title_request',
    });
  });

  it.each([
    ['Tell me about Sonic the Hedgehog for Genesis', 'Sonic the Hedgehog'],
    ['Golden Axe Mega Drive', 'Golden Axe'],
    ['Altered Beast Genesis', 'Altered Beast'],
  ])('serves explicit Genesis title lore for "%s" from local archive before Wright', async (query, expectedTitle) => {
    seedIndex();
    const hardwareResolver = jest.fn(() => null);
    const arcadeMediaResolver = jest.fn(() => null);
    const groundedChat = jest.fn();

    const response = await request(createApp({
      searchMode: 'hybrid',
      hardwareResolver,
      arcadeMediaResolver,
      geminiChat: groundedChat,
    }))
      .post('/api/local/dewey/search')
      .set('x-scope', 'state')
      .send({ query })
      .expect(200);

    expect(hardwareResolver).toHaveBeenCalledWith(query);
    expect(arcadeMediaResolver).not.toHaveBeenCalled();
    expect(groundedChat).not.toHaveBeenCalled();
    expect(response.body.items[0]).toMatchObject({
      title: expectedTitle,
      platform: 'Sega Genesis',
      sourceType: 'local',
      isLocalArtwork: true,
      mediaTypeDisplayed: 'Box - Front',
      resolvedImageTypeKey: 'box front',
    });
    expect(response.body.diagnostic).toMatchObject({
      reason: 'platform_title_request',
    });
  });

  it.each([
    ['Sega Dreamcast Crazy Taxi', 'Crazy Taxi'],
    ['Crazy Taxi Dreamcast', 'Crazy Taxi'],
    ['Tell me about Soulcalibur on Dreamcast', 'Soulcalibur'],
    ['Sonic Adventure DC', 'Sonic Adventure'],
  ])('serves explicit Dreamcast title lore for "%s" from local archive before Wright', async (query, expectedTitle) => {
    seedIndex();
    const hardwareResolver = jest.fn(() => null);
    const arcadeMediaResolver = jest.fn(() => null);
    const groundedChat = jest.fn();

    const response = await request(createApp({
      searchMode: 'hybrid',
      hardwareResolver,
      arcadeMediaResolver,
      geminiChat: groundedChat,
    }))
      .post('/api/local/dewey/search')
      .set('x-scope', 'state')
      .send({ query })
      .expect(200);

    expect(hardwareResolver).toHaveBeenCalledWith(query);
    expect(arcadeMediaResolver).not.toHaveBeenCalled();
    expect(groundedChat).not.toHaveBeenCalled();
    expect(response.body.items[0]).toMatchObject({
      title: expectedTitle,
      platform: 'Sega Dreamcast',
      sourceType: 'local',
      isLocalArtwork: true,
      mediaTypeDisplayed: 'Box - Front',
      resolvedImageTypeKey: 'box front',
    });
  expect(response.body.diagnostic).toMatchObject({
    reason: 'platform_title_request',
  });
});

  it.each([
    ['Metroid Prime GameCube', 'Metroid Prime'],
    ['Super Smash Bros. Melee Nintendo GameCube', 'Super Smash Bros. Melee'],
    ['F-Zero GX GCN', 'F-Zero GX'],
  ])('serves explicit GameCube title lore for "%s" from local archive before Wright', async (query, expectedTitle) => {
    seedIndex();
    const hardwareResolver = jest.fn(() => null);
    const arcadeMediaResolver = jest.fn(() => null);
    const groundedChat = jest.fn();

    const response = await request(createApp({
      searchMode: 'hybrid',
      hardwareResolver,
      arcadeMediaResolver,
      geminiChat: groundedChat,
    }))
      .post('/api/local/dewey/search')
      .set('x-scope', 'state')
      .send({ query })
      .expect(200);

    expect(hardwareResolver).toHaveBeenCalledWith(query);
    expect(arcadeMediaResolver).not.toHaveBeenCalled();
    expect(groundedChat).not.toHaveBeenCalled();
    expect(response.body.items[0]).toMatchObject({
      title: expectedTitle,
      platform: 'Nintendo GameCube',
      sourceType: 'local',
      isLocalArtwork: true,
      mediaTypeDisplayed: 'Box - Front',
      resolvedImageTypeKey: 'box front',
    });
    expect(response.body.diagnostic).toMatchObject({
      reason: 'platform_title_request',
    });
  });

  it.each([
    ["Bonk's Adventure TurboGrafx-16", "Bonk's Adventure"],
    ['Blazing Lazers TG16', 'Blazing Lazers'],
    ['R-Type TG-16', 'R-Type'],
    ['Splatterhouse PC Engine', 'Splatterhouse'],
  ])('serves explicit TurboGrafx title lore for "%s" from local archive before Wright', async (query, expectedTitle) => {
    seedIndex();
    const hardwareResolver = jest.fn(() => null);
    const arcadeMediaResolver = jest.fn(() => null);
    const groundedChat = jest.fn();

    const response = await request(createApp({
      searchMode: 'hybrid',
      hardwareResolver,
      arcadeMediaResolver,
      geminiChat: groundedChat,
    }))
      .post('/api/local/dewey/search')
      .set('x-scope', 'state')
      .send({ query })
      .expect(200);

    expect(hardwareResolver).toHaveBeenCalledWith(query);
    expect(arcadeMediaResolver).not.toHaveBeenCalled();
    expect(groundedChat).not.toHaveBeenCalled();
    expect(response.body.items[0]).toMatchObject({
      title: expectedTitle,
      platform: 'NEC TurboGrafx-16',
      sourceType: 'local',
      isLocalArtwork: true,
      mediaTypeDisplayed: 'Box - Front',
      resolvedImageTypeKey: 'box front',
    });
    expect(response.body.diagnostic).toMatchObject({
      reason: 'platform_title_request',
    });
  });

  it.each([
    ['Akumajou Dracula X TurboGrafx-CD', 'Akumajou Dracula X - Chi no Rondo', 'Box - Front', 'box front'],
    ['Gate of Thunder PC Engine CD video', 'Gate of Thunder', 'Video - Snap', 'video snap'],
    ['R-Type Complete PCE-CD title screen', 'R-Type Complete', 'Screenshot - Game Title', 'screenshot game title'],
    ['Lords of Thunder TurboDuo disc', 'Lords of Thunder', 'Disc', 'disc'],
  ])('serves explicit TurboGrafx-CD title lore for "%s" from the archive', async (query, expectedTitle, expectedMediaType, expectedImageTypeKey) => {
    seedIndex();
    const hardwareResolver = jest.fn(() => null);
    const arcadeMediaResolver = jest.fn(() => null);
    const groundedChat = jest.fn();

    const response = await request(createApp({
      searchMode: 'hybrid',
      hardwareResolver,
      arcadeMediaResolver,
      geminiChat: groundedChat,
    }))
      .post('/api/local/dewey/search')
      .set('x-scope', 'state')
      .send({ query })
      .expect(200);

    expect(hardwareResolver).toHaveBeenCalledWith(query);
    expect(arcadeMediaResolver).not.toHaveBeenCalled();
    expect(groundedChat).not.toHaveBeenCalled();
    expect(response.body.items[0]).toMatchObject({
      title: expectedTitle,
      platform: 'NEC TurboGrafx-CD',
      sourceType: 'local',
      isLocalArtwork: true,
      mediaTypeDisplayed: expectedMediaType,
      resolvedImageTypeKey: expectedImageTypeKey,
    });
    expect(response.body.diagnostic).toMatchObject({
      reason: 'platform_title_request',
    });
  });

  it.each([
    ['GoldenEye N64', '007 - GoldenEye', 'Box - Front', 'box front'],
    ['Super Mario 64 Nintendo 64 video', 'Super Mario 64', 'Video - Snap', 'video snap'],
    ['Legend of Zelda Ocarina of Time N64 title screen', 'The Legend of Zelda - Ocarina of Time', 'Screenshot - Game Title', 'screenshot game title'],
    ['Mario Kart 64 N64 logo', 'Mario Kart 64', 'Clear Logo', 'clear logo'],
  ])('serves explicit Nintendo 64 title lore for "%s" from the archive', async (query, expectedTitle, expectedMediaType, expectedImageTypeKey) => {
    seedIndex();
    const hardwareResolver = jest.fn(() => null);
    const arcadeMediaResolver = jest.fn(() => null);
    const groundedChat = jest.fn();

    const response = await request(createApp({
      searchMode: 'hybrid',
      hardwareResolver,
      arcadeMediaResolver,
      geminiChat: groundedChat,
    }))
      .post('/api/local/dewey/search')
      .set('x-scope', 'state')
      .send({ query })
      .expect(200);

    expect(hardwareResolver).toHaveBeenCalledWith(query);
    expect(arcadeMediaResolver).not.toHaveBeenCalled();
    expect(groundedChat).not.toHaveBeenCalled();
    expect(response.body.items[0]).toMatchObject({
      title: expectedTitle,
      platform: 'Nintendo 64',
      sourceType: 'local',
      isLocalArtwork: true,
      mediaTypeDisplayed: expectedMediaType,
      resolvedImageTypeKey: expectedImageTypeKey,
    });
    expect(response.body.diagnostic).toMatchObject({
      reason: 'platform_title_request',
    });
  });

  it.each([
    ['New Super Mario Bros Nintendo DS', 'New Super Mario Bros.', 'Box - Front', 'box front'],
    ['Mario Kart DS video', 'Mario Kart DS', 'Video - Snap', 'video snap'],
    ['Legend of Zelda Phantom Hourglass NDS title screen', 'The Legend of Zelda - Phantom Hourglass', 'Screenshot - Game Title', 'screenshot game title'],
    ['Pokemon Diamond DS logo', 'Pokemon Diamond', 'Clear Logo', 'clear logo'],
  ])('serves explicit Nintendo DS title lore for "%s" from the archive', async (query, expectedTitle, expectedMediaType, expectedImageTypeKey) => {
    seedIndex();
    const hardwareResolver = jest.fn(() => null);
    const arcadeMediaResolver = jest.fn(() => null);
    const groundedChat = jest.fn();

    const response = await request(createApp({
      searchMode: 'hybrid',
      hardwareResolver,
      arcadeMediaResolver,
      geminiChat: groundedChat,
    }))
      .post('/api/local/dewey/search')
      .set('x-scope', 'state')
      .send({ query })
      .expect(200);

    expect(hardwareResolver).toHaveBeenCalledWith(query);
    expect(arcadeMediaResolver).not.toHaveBeenCalled();
    expect(groundedChat).not.toHaveBeenCalled();
    expect(response.body.items[0]).toMatchObject({
      title: expectedTitle,
      platform: 'Nintendo DS',
      sourceType: 'local',
      isLocalArtwork: true,
      mediaTypeDisplayed: expectedMediaType,
      resolvedImageTypeKey: expectedImageTypeKey,
    });
    expect(response.body.diagnostic).toMatchObject({
      reason: 'platform_title_request',
    });
  });

  it.each([
    ['Breath of the Wild Nintendo Switch', 'The Legend of Zelda - Breath of the Wild', 'Box - Front', 'box front'],
    ['Super Mario Odyssey Switch title screen', 'Super Mario Odyssey', 'Screenshot - Game Title', 'screenshot game title'],
    ['Mario Kart 8 Deluxe Switch gameplay screenshot', 'Mario Kart 8 Deluxe', 'Screenshot - Gameplay', 'screenshot gameplay'],
    ['Animal Crossing New Horizons Nintendo Switch cartridge', 'Animal Crossing - New Horizons', 'Cart Front', 'cart front'],
    ['Metroid Dread Switch box art', 'Metroid Dread', 'Box - Front', 'box front'],
    ['Axiom Verge Nintendo Switch logo', 'Axiom Verge', 'Clear Logo', 'clear logo'],
  ])('serves explicit Nintendo Switch title lore for "%s" from the archive', async (query, expectedTitle, expectedMediaType, expectedImageTypeKey) => {
    seedIndex();
    const hardwareResolver = jest.fn(() => null);
    const arcadeMediaResolver = jest.fn(() => null);
    const groundedChat = jest.fn();

    const response = await request(createApp({
      searchMode: 'hybrid',
      hardwareResolver,
      arcadeMediaResolver,
      geminiChat: groundedChat,
    }))
      .post('/api/local/dewey/search')
      .set('x-scope', 'state')
      .send({ query })
      .expect(200);

    expect(hardwareResolver).toHaveBeenCalledWith(query);
    expect(arcadeMediaResolver).not.toHaveBeenCalled();
    expect(groundedChat).not.toHaveBeenCalled();
    expect(response.body.items[0]).toMatchObject({
      title: expectedTitle,
      platform: 'Nintendo Switch',
      sourceType: 'local',
      isLocalArtwork: true,
      mediaTypeDisplayed: expectedMediaType,
      resolvedImageTypeKey: expectedImageTypeKey,
    });
    expect(response.body.diagnostic).toMatchObject({
      reason: 'platform_title_request',
    });
  });

  it.each([
    ['Wii Sports Nintendo Wii', 'Wii Sports', 'Box - Front', 'box front'],
    ['Super Mario Galaxy Wii video', 'Super Mario Galaxy', 'Video - Snap', 'video snap'],
    ['Legend of Zelda Twilight Princess Wii title screen', 'The Legend of Zelda - Twilight Princess', 'Screenshot - Game Title', 'screenshot game title'],
    ['Metroid Prime Trilogy Wii disc', 'Metroid Prime Trilogy', 'Disc', 'disc'],
  ])('serves explicit Nintendo Wii title lore for "%s" from the archive', async (query, expectedTitle, expectedMediaType, expectedImageTypeKey) => {
    seedIndex();
    const hardwareResolver = jest.fn(() => null);
    const arcadeMediaResolver = jest.fn(() => null);
    const groundedChat = jest.fn();

    const response = await request(createApp({
      searchMode: 'hybrid',
      hardwareResolver,
      arcadeMediaResolver,
      geminiChat: groundedChat,
    }))
      .post('/api/local/dewey/search')
      .set('x-scope', 'state')
      .send({ query })
      .expect(200);

    expect(hardwareResolver).toHaveBeenCalledWith(query);
    expect(arcadeMediaResolver).not.toHaveBeenCalled();
    expect(groundedChat).not.toHaveBeenCalled();
    expect(response.body.items[0]).toMatchObject({
      title: expectedTitle,
      platform: 'Nintendo Wii',
      sourceType: 'local',
      isLocalArtwork: true,
      mediaTypeDisplayed: expectedMediaType,
      resolvedImageTypeKey: expectedImageTypeKey,
    });
    expect(response.body.diagnostic).toMatchObject({
      reason: 'platform_title_request',
    });
  });

  it.each([
    ['World of Goo WiiWare', 'World of Goo', 'Box - Front', 'box front'],
    ['Alien Crush Returns Wii Ware video', 'Alien Crush Returns', 'Video - Snap', 'video snap'],
    ['Adventure Island The Beginning Nintendo WiiWare box art', 'Adventure Island - The Beginning', 'Box - Front', 'box front'],
    ['2 Fast 4 Gnomz WiiWare logo', '2 Fast 4 Gnomz', 'Clear Logo', 'clear logo'],
  ])('serves explicit Nintendo WiiWare title lore for "%s" from the archive', async (query, expectedTitle, expectedMediaType, expectedImageTypeKey) => {
    seedIndex();
    const hardwareResolver = jest.fn(() => null);
    const arcadeMediaResolver = jest.fn(() => null);
    const groundedChat = jest.fn();

    const response = await request(createApp({
      searchMode: 'hybrid',
      hardwareResolver,
      arcadeMediaResolver,
      geminiChat: groundedChat,
    }))
      .post('/api/local/dewey/search')
      .set('x-scope', 'state')
      .send({ query })
      .expect(200);

    expect(hardwareResolver).toHaveBeenCalledWith(query);
    expect(arcadeMediaResolver).not.toHaveBeenCalled();
    expect(groundedChat).not.toHaveBeenCalled();
    expect(response.body.items[0]).toMatchObject({
      title: expectedTitle,
      platform: 'Nintendo WiiWare',
      sourceType: 'local',
      isLocalArtwork: true,
      mediaTypeDisplayed: expectedMediaType,
      resolvedImageTypeKey: expectedImageTypeKey,
    });
    expect(response.body.diagnostic).toMatchObject({
      reason: 'platform_title_request',
    });
  });

  it.each([
    ['Axiom Verge Wii U Ware', 'Axiom Verge'],
    ['1001 Spikes Nintendo Wii U Ware logo', '1001 Spikes'],
    ['140 WiiUWare logo', '140'],
    ['6180 The Moon Wii UWare', '6180 The Moon'],
    ['3Souls Nintendo WiiU Ware', '3Souls'],
  ])('serves explicit Nintendo Wii U Ware title lore for "%s" from the logo archive', async (query, expectedTitle) => {
    seedIndex();
    const hardwareResolver = jest.fn(() => null);
    const arcadeMediaResolver = jest.fn(() => null);
    const groundedChat = jest.fn();

    const response = await request(createApp({
      searchMode: 'hybrid',
      hardwareResolver,
      arcadeMediaResolver,
      geminiChat: groundedChat,
    }))
      .post('/api/local/dewey/search')
      .set('x-scope', 'state')
      .send({ query })
      .expect(200);

    expect(hardwareResolver).toHaveBeenCalledWith(query);
    expect(arcadeMediaResolver).not.toHaveBeenCalled();
    expect(groundedChat).not.toHaveBeenCalled();
    expect(response.body.items[0]).toMatchObject({
      title: expectedTitle,
      platform: 'Nintendo Wii U Ware',
      sourceType: 'local',
      isLocalArtwork: true,
      mediaTypeDisplayed: 'Clear Logo',
      resolvedImageTypeKey: 'clear logo',
    });
    expect(response.body.diagnostic).toMatchObject({
      reason: 'platform_title_request',
    });
  });

  it.each([
    ['Earthbound Wii U VC', 'Earthbound', 'Video - Snap', 'video snap'],
    ['Donkey Kong 64 Nintendo Wii U VC video', 'Donkey Kong 64', 'Video - Snap', 'video snap'],
    ['Mario Kart DS Nintendo Wii U VC video', 'Mario Kart DS', 'Video - Snap', 'video snap'],
    ['Adventures of Bayou Billy Wii U Virtual Console logo', 'The Adventures of Bayou Billy', 'Clear Logo', 'clear logo'],
    ['Balloon Fight Nintendo WiiU VC', 'Balloon Fight', 'Video - Snap', 'video snap'],
  ])('serves explicit Nintendo Wii U VC title lore for "%s" from the archive', async (query, expectedTitle, expectedMediaType, expectedImageTypeKey) => {
    seedIndex();
    const hardwareResolver = jest.fn(() => null);
    const arcadeMediaResolver = jest.fn(() => null);
    const groundedChat = jest.fn();

    const response = await request(createApp({
      searchMode: 'hybrid',
      hardwareResolver,
      arcadeMediaResolver,
      geminiChat: groundedChat,
    }))
      .post('/api/local/dewey/search')
      .set('x-scope', 'state')
      .send({ query })
      .expect(200);

    expect(hardwareResolver).toHaveBeenCalledWith(query);
    expect(arcadeMediaResolver).not.toHaveBeenCalled();
    expect(groundedChat).not.toHaveBeenCalled();
    expect(response.body.items[0]).toMatchObject({
      title: expectedTitle,
      platform: 'Nintendo Wii U VC',
      sourceType: 'local',
      isLocalArtwork: true,
      mediaTypeDisplayed: expectedMediaType,
      resolvedImageTypeKey: expectedImageTypeKey,
    });
    expect(response.body.diagnostic).toMatchObject({
      reason: 'platform_title_request',
    });
  });

  it.each([
    ['Mario Kart 8 Wii U', 'Mario Kart 8'],
    ['Mario Kart 8 Nintendo WiiU box art', 'Mario Kart 8'],
  ])('serves explicit Nintendo Wii U title lore for "%s" without falling to base Wii', async (query, expectedTitle) => {
    seedIndex();
    const hardwareResolver = jest.fn(() => null);
    const arcadeMediaResolver = jest.fn(() => null);
    const groundedChat = jest.fn();

    const response = await request(createApp({
      searchMode: 'hybrid',
      hardwareResolver,
      arcadeMediaResolver,
      geminiChat: groundedChat,
    }))
      .post('/api/local/dewey/search')
      .set('x-scope', 'state')
      .send({ query })
      .expect(200);

    expect(hardwareResolver).toHaveBeenCalledWith(query);
    expect(arcadeMediaResolver).not.toHaveBeenCalled();
    expect(groundedChat).not.toHaveBeenCalled();
    expect(response.body.items[0]).toMatchObject({
      title: expectedTitle,
      platform: 'Nintendo Wii U',
      sourceType: 'local',
      isLocalArtwork: true,
      mediaTypeDisplayed: 'Box - Front',
      resolvedImageTypeKey: 'box front',
    });
    expect(response.body.diagnostic).toMatchObject({
      reason: 'platform_title_request',
    });
  });

  it.each([
    ['F-Zero X Expansion Kit Nintendo 64 DD', 'F-Zero X Expansion Kit', 'Box - Front', 'box front'],
    ['Mario Artist Paint Studio N64DD video', 'Mario Artist Paint Studio', 'Video - Snap', 'video snap'],
    ['SimCity 64 64DD logo', 'Sim City 64', 'Clear Logo', 'clear logo'],
    ['Doshin the Giant N64 Disk Drive box art', 'Kyojin no Doshin', 'Box - Front', 'box front'],
  ])('serves explicit Nintendo 64 DD title lore for "%s" from the archive', async (query, expectedTitle, expectedMediaType, expectedImageTypeKey) => {
    seedIndex();
    const hardwareResolver = jest.fn(() => null);
    const arcadeMediaResolver = jest.fn(() => null);
    const groundedChat = jest.fn();

    const response = await request(createApp({
      searchMode: 'hybrid',
      hardwareResolver,
      arcadeMediaResolver,
      geminiChat: groundedChat,
    }))
      .post('/api/local/dewey/search')
      .set('x-scope', 'state')
      .send({ query })
      .expect(200);

    expect(hardwareResolver).toHaveBeenCalledWith(query);
    expect(arcadeMediaResolver).not.toHaveBeenCalled();
    expect(groundedChat).not.toHaveBeenCalled();
    expect(response.body.items[0]).toMatchObject({
      title: expectedTitle,
      platform: 'Nintendo 64 DD',
      sourceType: 'local',
      isLocalArtwork: true,
      mediaTypeDisplayed: expectedMediaType,
      resolvedImageTypeKey: expectedImageTypeKey,
    });
    expect(response.body.diagnostic).toMatchObject({
      reason: 'platform_title_request',
    });
  });

  it.each([
    ['Sonic CD Sega CD', 'Sonic CD', 'Box - Front', 'box front'],
    ['Batman Returns Mega CD video', 'Batman Returns', 'Video - Snap', 'video snap'],
    ['Ecco the Dolphin Sega-CD title screen', 'Ecco the Dolphin', 'Screenshot - Game Title', 'screenshot game title'],
    ['Iron Helix Sega CD disc', 'Iron Helix', 'Disc', 'disc'],
    ['Lawnmower Man Sega CD box art', 'The Lawnmower Man', 'Box - Front', 'box front'],
  ])('serves explicit Sega CD title lore for "%s" from the archive', async (query, expectedTitle, expectedMediaType, expectedImageTypeKey) => {
    seedIndex();
    const hardwareResolver = jest.fn(() => null);
    const arcadeMediaResolver = jest.fn(() => null);
    const groundedChat = jest.fn();

    const response = await request(createApp({
      searchMode: 'hybrid',
      hardwareResolver,
      arcadeMediaResolver,
      geminiChat: groundedChat,
    }))
      .post('/api/local/dewey/search')
      .set('x-scope', 'state')
      .send({ query })
      .expect(200);

    expect(hardwareResolver).toHaveBeenCalledWith(query);
    expect(arcadeMediaResolver).not.toHaveBeenCalled();
    expect(groundedChat).not.toHaveBeenCalled();
    expect(response.body.items[0]).toMatchObject({
      title: expectedTitle,
      platform: 'Sega CD',
      sourceType: 'local',
      isLocalArtwork: true,
      mediaTypeDisplayed: expectedMediaType,
      resolvedImageTypeKey: expectedImageTypeKey,
    });
    expect(response.body.diagnostic).toMatchObject({
      reason: 'platform_title_request',
    });
  });

  it.each([
    ['NiGHTS into Dreams Sega Saturn', 'NiGHTS into Dreams', 'Box - Front', 'box front'],
    ['Panzer Dragoon Saturn video', 'Panzer Dragoon', 'Video - Snap', 'video snap'],
    ['Virtua Fighter 2 Saturn title screen', 'Virtua Fighter 2', 'Screenshot - Game Title', 'screenshot game title'],
    ['Daytona USA Sega Saturn box art', 'Daytona USA', 'Box - Front', 'box front'],
    ['Guardian Heroes Saturn logo', 'Guardian Heroes', 'Clear Logo', 'clear logo'],
  ])('serves explicit Sega Saturn title lore for "%s" from the archive', async (query, expectedTitle, expectedMediaType, expectedImageTypeKey) => {
    seedIndex();
    const hardwareResolver = jest.fn(() => null);
    const arcadeMediaResolver = jest.fn(() => null);
    const groundedChat = jest.fn();

    const response = await request(createApp({
      searchMode: 'hybrid',
      hardwareResolver,
      arcadeMediaResolver,
      geminiChat: groundedChat,
    }))
      .post('/api/local/dewey/search')
      .set('x-scope', 'state')
      .send({ query })
      .expect(200);

    expect(hardwareResolver).toHaveBeenCalledWith(query);
    expect(arcadeMediaResolver).not.toHaveBeenCalled();
    expect(groundedChat).not.toHaveBeenCalled();
    expect(response.body.items[0]).toMatchObject({
      title: expectedTitle,
      platform: 'Sega Saturn',
      sourceType: 'local',
      isLocalArtwork: true,
      mediaTypeDisplayed: expectedMediaType,
      resolvedImageTypeKey: expectedImageTypeKey,
    });
    expect(response.body.diagnostic).toMatchObject({
      reason: 'platform_title_request',
    });
  });

  it.each([
    ['Alien vs Predator Atari Jaguar', 'Alien vs Predator', 'Box - Front', 'box front'],
    ['Tempest 2000 Jaguar video', 'Tempest 2000', 'Video - Snap', 'video snap'],
    ['Rayman Jaguar title screen', 'Rayman', 'Screenshot - Game Title', 'screenshot game title'],
    ['Doom Atari Jaguar cartridge', 'Doom', 'Cart Front', 'cart front'],
    ['Alien vs. Predator Jaguar logo', 'Alien vs Predator', 'Clear Logo', 'clear logo'],
  ])('serves explicit Atari Jaguar title lore for "%s" from the archive', async (query, expectedTitle, expectedMediaType, expectedImageTypeKey) => {
    seedIndex();
    const hardwareResolver = jest.fn(() => null);
    const arcadeMediaResolver = jest.fn(() => null);
    const groundedChat = jest.fn();

    const response = await request(createApp({
      searchMode: 'hybrid',
      hardwareResolver,
      arcadeMediaResolver,
      geminiChat: groundedChat,
    }))
      .post('/api/local/dewey/search')
      .set('x-scope', 'state')
      .send({ query })
      .expect(200);

    expect(hardwareResolver).toHaveBeenCalledWith(query);
    expect(arcadeMediaResolver).not.toHaveBeenCalled();
    expect(groundedChat).not.toHaveBeenCalled();
    expect(response.body.items[0]).toMatchObject({
      title: expectedTitle,
      platform: 'Atari Jaguar',
      sourceType: 'local',
      isLocalArtwork: true,
      mediaTypeDisplayed: expectedMediaType,
      resolvedImageTypeKey: expectedImageTypeKey,
    });
    expect(response.body.diagnostic).toMatchObject({
      reason: 'platform_title_request',
    });
  });

  it.each([
    'Alien vs Predator Atari',
    'Alien vs Predator Jaguar CD',
    'Alien vs Predator Atari Jaguar CD',
    'Jaguar XJ220',
    'Jaguar animal photos',
  ])('does not treat "%s" as an Atari Jaguar hard lock', async (query) => {
    seedIndex();
    const response = await request(createApp({ searchMode: 'v2' }))
      .post('/api/local/dewey/search')
      .set('x-scope', 'state')
      .send({ query })
      .expect(200);

    expect(response.body.items?.[0]?.platform).not.toBe('Atari Jaguar');
    expect(response.body.diagnostic?.requestedPlatform).not.toBe('Atari Jaguar');
    expect(response.body.diagnostic?.requested_platform).not.toBe('Atari Jaguar');
    expect(response.body.diagnostic?.reason).not.toBe('platform_title_request');
  });

  it.each([
    ['Alone in the Dark Panasonic 3DO', 'Alone in the Dark', 'Box - Front', 'box front'],
    ['Road Rash 3DO video', 'Road Rash', 'Video - Snap', 'video snap'],
    ['Gex 3DO logo', 'Gex', 'Clear Logo', 'clear logo'],
    ['BattleSport Panasonic 3DO box art', 'BattleSport', 'Box - Front', 'box front'],
    ['Brain Dead 13 3DO', 'Brain Dead 13 Starring Fritz', 'Box - Front', 'box front'],
    ['BladeForce 3DO', 'Blade Force', 'Box - Front', 'box front'],
    ['Alone in the Dark 3DO title screen', 'Alone in the Dark', 'Box - Front', 'box front'],
  ])('serves explicit Panasonic 3DO title lore for "%s" from the archive', async (query, expectedTitle, expectedMediaType, expectedImageTypeKey) => {
    seedIndex();
    const hardwareResolver = jest.fn(() => null);
    const arcadeMediaResolver = jest.fn(() => null);
    const groundedChat = jest.fn();

    const response = await request(createApp({
      searchMode: 'hybrid',
      hardwareResolver,
      arcadeMediaResolver,
      geminiChat: groundedChat,
    }))
      .post('/api/local/dewey/search')
      .set('x-scope', 'state')
      .send({ query })
      .expect(200);

    expect(hardwareResolver).toHaveBeenCalledWith(query);
    expect(arcadeMediaResolver).not.toHaveBeenCalled();
    expect(groundedChat).not.toHaveBeenCalled();
    expect(response.body.items[0]).toMatchObject({
      title: expectedTitle,
      platform: 'Panasonic 3DO',
      sourceType: 'local',
      isLocalArtwork: true,
      mediaTypeDisplayed: expectedMediaType,
      resolvedImageTypeKey: expectedImageTypeKey,
    });
    expect(response.body.diagnostic).toMatchObject({
      reason: 'platform_title_request',
    });
  });

  it.each([
    'Alone in the Dark Panasonic',
    'Alone in the Dark 3DO M2',
    'Alone in the Dark Panasonic M2',
    'Alone in the Dark M2',
    'Alone in the Dark FZ-1',
    'The 3DO Company',
  ])('does not treat "%s" as a Panasonic 3DO hard lock', async (query) => {
    seedIndex();
    const response = await request(createApp({ searchMode: 'v2' }))
      .post('/api/local/dewey/search')
      .set('x-scope', 'state')
      .send({ query })
      .expect(200);

    expect(response.body.items?.[0]?.platform).not.toBe('Panasonic 3DO');
    expect(response.body.diagnostic?.requestedPlatform).not.toBe('Panasonic 3DO');
    expect(response.body.diagnostic?.requested_platform).not.toBe('Panasonic 3DO');
    expect(response.body.diagnostic?.reason).not.toBe('platform_title_request');
  });

  it.each([
    ['Dungeons of Daggorath Tandy TRS-80 Color Computer', 'Dungeons of Daggorath', 'Video - Snap', 'video snap'],
    ['Dungeons of Daggorath TRS-80 CoCo video', 'Dungeons of Daggorath', 'Video - Snap', 'video snap'],
    ['Mega-Bug Tandy CoCo title screen', 'Mega-Bug', 'Screenshot - Game Title', 'screenshot game title'],
    ['Megabug Tandy CoCo title screen', 'Mega-Bug', 'Screenshot - Game Title', 'screenshot game title'],
    ['Zaxxon TRS-80 Color Computer logo', 'Zaxxon', 'Clear Logo', 'clear logo'],
    ['Black Sanctum Tandy Color Computer logo', 'The Black Sanctum', 'Clear Logo', 'clear logo'],
  ])('serves explicit Tandy CoCo title lore for "%s" from the archive', async (query, expectedTitle, expectedMediaType, expectedImageTypeKey) => {
    seedIndex();
    const hardwareResolver = jest.fn(() => null);
    const arcadeMediaResolver = jest.fn(() => null);
    const groundedChat = jest.fn();

    const response = await request(createApp({
      searchMode: 'hybrid',
      hardwareResolver,
      arcadeMediaResolver,
      geminiChat: groundedChat,
    }))
      .post('/api/local/dewey/search')
      .set('x-scope', 'state')
      .send({ query })
      .expect(200);

    expect(hardwareResolver).toHaveBeenCalledWith(query);
    expect(arcadeMediaResolver).not.toHaveBeenCalled();
    expect(groundedChat).not.toHaveBeenCalled();
    expect(response.body.items[0]).toMatchObject({
      title: expectedTitle,
      platform: 'Tandy TRS-80 Color Computer',
      sourceType: 'local',
      isLocalArtwork: true,
      mediaTypeDisplayed: expectedMediaType,
      resolvedImageTypeKey: expectedImageTypeKey,
    });
    expect(response.body.diagnostic).toMatchObject({
      reason: 'platform_title_request',
    });
  });

  it.each([
    'Dungeons of Daggorath Tandy',
    'Dungeons of Daggorath TRS-80',
    'Dungeons of Daggorath CoCo',
    'Dungeons of Daggorath CoCo 2',
    'Dungeons of Daggorath TRS-80 Model III',
    'Dungeons of Daggorath Dragon 32',
    'Dungeons of Daggorath Radio Shack',
  ])('does not treat "%s" as a Tandy CoCo hard lock', async (query) => {
    seedIndex();
    const response = await request(createApp({ searchMode: 'v2' }))
      .post('/api/local/dewey/search')
      .set('x-scope', 'state')
      .send({ query })
      .expect(200);

    expect(response.body.items?.[0]?.platform).not.toBe('Tandy TRS-80 Color Computer');
    expect(response.body.diagnostic?.requestedPlatform).not.toBe('Tandy TRS-80 Color Computer');
    expect(response.body.diagnostic?.requested_platform).not.toBe('Tandy TRS-80 Color Computer');
    expect(response.body.diagnostic?.reason).not.toBe('platform_title_request');
  });

  it.each([
    ['Halo 2 Xbox', 'Halo 2', 'Box - Front', 'box front'],
    ['Fable Microsoft Xbox video', 'Fable', 'Video - Snap', 'video snap'],
    ['Ninja Gaiden Original Xbox title screen', 'Ninja Gaiden', 'Screenshot - Game Title', 'screenshot game title'],
    ['Project Gotham Racing Xbox box art', 'Project Gotham Racing', 'Box - Front', 'box front'],
    ['Halo Combat Evolved Xbox logo', 'Halo - Combat Evolved', 'Clear Logo', 'clear logo'],
  ])('serves explicit Microsoft Xbox title lore for "%s" from the archive', async (query, expectedTitle, expectedMediaType, expectedImageTypeKey) => {
    seedIndex();
    const hardwareResolver = jest.fn(() => null);
    const arcadeMediaResolver = jest.fn(() => null);
    const groundedChat = jest.fn();

    const response = await request(createApp({
      searchMode: 'hybrid',
      hardwareResolver,
      arcadeMediaResolver,
      geminiChat: groundedChat,
    }))
      .post('/api/local/dewey/search')
      .set('x-scope', 'state')
      .send({ query })
      .expect(200);

    expect(hardwareResolver).toHaveBeenCalledWith(query);
    expect(arcadeMediaResolver).not.toHaveBeenCalled();
    expect(groundedChat).not.toHaveBeenCalled();
    expect(response.body.items[0]).toMatchObject({
      title: expectedTitle,
      platform: 'Microsoft Xbox',
      sourceType: 'local',
      isLocalArtwork: true,
      mediaTypeDisplayed: expectedMediaType,
      resolvedImageTypeKey: expectedImageTypeKey,
    });
    expect(response.body.diagnostic).toMatchObject({
      reason: 'platform_title_request',
    });
  });

  it.each([
    ['Halo 3 Xbox 360', 'Halo 3', 'Box - Front', 'box front'],
    ['Halo Reach X360 title screen', 'Halo Reach', 'Screenshot - Game Title', 'screenshot game title'],
    ['Gears of War 3 Microsoft Xbox 360 disc', 'Gears of War 3', 'Disc', 'disc'],
    ['Red Dead Redemption Xbox360 gameplay screenshot', 'Red Dead Redemption', 'Screenshot - Gameplay', 'screenshot gameplay'],
    ['Dante\'s Inferno Xbox 360 logo', 'Dante\'s Inferno', 'Clear Logo', 'clear logo'],
  ])('serves explicit Microsoft Xbox 360 title lore for "%s" from the archive', async (query, expectedTitle, expectedMediaType, expectedImageTypeKey) => {
    seedIndex();
    const hardwareResolver = jest.fn(() => null);
    const arcadeMediaResolver = jest.fn(() => null);
    const groundedChat = jest.fn();

    const response = await request(createApp({
      searchMode: 'hybrid',
      hardwareResolver,
      arcadeMediaResolver,
      geminiChat: groundedChat,
    }))
      .post('/api/local/dewey/search')
      .set('x-scope', 'state')
      .send({ query })
      .expect(200);

    expect(hardwareResolver).toHaveBeenCalledWith(query);
    expect(arcadeMediaResolver).not.toHaveBeenCalled();
    expect(groundedChat).not.toHaveBeenCalled();
    expect(response.body.items[0]).toMatchObject({
      title: expectedTitle,
      platform: 'Microsoft Xbox 360',
      sourceType: 'local',
      isLocalArtwork: true,
      mediaTypeDisplayed: expectedMediaType,
      resolvedImageTypeKey: expectedImageTypeKey,
    });
    expect(response.body.diagnostic).toMatchObject({
      reason: 'platform_title_request',
    });
  });

  it.each([
    ['Alex Kidd in Miracle World Master System', 'Alex Kidd in Miracle World', 'Box - Front', 'box front'],
    ['Phantasy Star SMS video', 'Phantasy Star', 'Video - Snap', 'video snap'],
    ['Wonder Boy III Master System title screen', "Wonder Boy III - The Dragon's Trap", 'Screenshot - Game Title', 'screenshot game title'],
    ['Addams Family Sega Master System box art', 'The Addams Family', 'Box - Front', 'box front'],
    ['20 em 1 Master System logo', '20 em 1', 'Clear Logo', 'clear logo'],
  ])('serves explicit Master System title lore for "%s" from the archive', async (query, expectedTitle, expectedMediaType, expectedImageTypeKey) => {
    seedIndex();
    const hardwareResolver = jest.fn(() => null);
    const arcadeMediaResolver = jest.fn(() => null);
    const groundedChat = jest.fn();

    const response = await request(createApp({
      searchMode: 'hybrid',
      hardwareResolver,
      arcadeMediaResolver,
      geminiChat: groundedChat,
    }))
      .post('/api/local/dewey/search')
      .set('x-scope', 'state')
      .send({ query })
      .expect(200);

    expect(hardwareResolver).toHaveBeenCalledWith(query);
    expect(arcadeMediaResolver).not.toHaveBeenCalled();
    expect(groundedChat).not.toHaveBeenCalled();
    expect(response.body.items[0]).toMatchObject({
      title: expectedTitle,
      platform: 'Sega Master System',
      sourceType: 'local',
      isLocalArtwork: true,
      mediaTypeDisplayed: expectedMediaType,
      resolvedImageTypeKey: expectedImageTypeKey,
    });
    expect(response.body.diagnostic).toMatchObject({
      reason: 'platform_title_request',
    });
  });

  it.each([
    ['Sonic the Hedgehog Game Gear', 'Sonic The Hedgehog', 'Box - Front', 'box front'],
    ['Shinobi Sega Game Gear video', 'Shinobi', 'Video - Snap', 'video snap'],
    ['Addams Family Game Gear box art', 'The Addams Family', 'Box - Front', 'box front'],
    ['Sonic Chaos Game Gear logo', 'Sonic Chaos', 'Clear Logo', 'clear logo'],
  ])('serves explicit Game Gear title lore for "%s" from the archive', async (query, expectedTitle, expectedMediaType, expectedImageTypeKey) => {
    seedIndex();
    const hardwareResolver = jest.fn(() => null);
    const arcadeMediaResolver = jest.fn(() => null);
    const groundedChat = jest.fn();

    const response = await request(createApp({
      searchMode: 'hybrid',
      hardwareResolver,
      arcadeMediaResolver,
      geminiChat: groundedChat,
    }))
      .post('/api/local/dewey/search')
      .set('x-scope', 'state')
      .send({ query })
      .expect(200);

    expect(hardwareResolver).toHaveBeenCalledWith(query);
    expect(arcadeMediaResolver).not.toHaveBeenCalled();
    expect(groundedChat).not.toHaveBeenCalled();
    expect(response.body.items[0]).toMatchObject({
      title: expectedTitle,
      platform: 'Sega Game Gear',
      sourceType: 'local',
      isLocalArtwork: true,
      mediaTypeDisplayed: expectedMediaType,
      resolvedImageTypeKey: expectedImageTypeKey,
    });
    expect(response.body.diagnostic).toMatchObject({
      reason: 'platform_title_request',
    });
  });

  it.each([
    ['Donkey Kong ColecoVision', 'Donkey Kong', 'Box - Front', 'box front'],
    ['Zaxxon Coleco Vision video', 'Zaxxon', 'Video - Snap', 'video snap'],
    ['Q*bert ColecoVision title screen', 'Q*bert', 'Screenshot - Game Title', 'screenshot game title'],
    ['Venture ColecoVision cartridge', 'Venture', 'Cart Front', 'cart front'],
    ['Dam Busters ColecoVision box art', 'The Dam Busters', 'Box - Front', 'box front'],
  ])('serves explicit ColecoVision title lore for "%s" from the archive', async (query, expectedTitle, expectedMediaType, expectedImageTypeKey) => {
    seedIndex();
    const hardwareResolver = jest.fn(() => null);
    const arcadeMediaResolver = jest.fn(() => null);
    const groundedChat = jest.fn();

    const response = await request(createApp({
      searchMode: 'hybrid',
      hardwareResolver,
      arcadeMediaResolver,
      geminiChat: groundedChat,
    }))
      .post('/api/local/dewey/search')
      .set('x-scope', 'state')
      .send({ query })
      .expect(200);

    expect(hardwareResolver).toHaveBeenCalledWith(query);
    expect(arcadeMediaResolver).not.toHaveBeenCalled();
    expect(groundedChat).not.toHaveBeenCalled();
    expect(response.body.items[0]).toMatchObject({
      title: expectedTitle,
      platform: 'ColecoVision',
      sourceType: 'local',
      isLocalArtwork: true,
      mediaTypeDisplayed: expectedMediaType,
      resolvedImageTypeKey: expectedImageTypeKey,
    });
    expect(response.body.diagnostic).toMatchObject({
      reason: 'platform_title_request',
    });
  });

  it.each([
    ['Astrosmash Intellivision', 'Astrosmash', 'Box - Front', 'box front'],
    ['Advanced D&D Treasure of Tarmin Mattel Intellivision video', 'Advanced D&D - Treasure of Tarmin', 'Video - Snap', 'video snap'],
    ['B-17 Bomber Intellivision logo', 'B-17 Bomber', 'Clear Logo', 'clear logo'],
    ['Q*bert Intellivision box art', 'Q*bert', 'Box - Front', 'box front'],
  ])('serves explicit Intellivision title lore for "%s" from the archive', async (query, expectedTitle, expectedMediaType, expectedImageTypeKey) => {
    seedIndex();
    const hardwareResolver = jest.fn(() => null);
    const arcadeMediaResolver = jest.fn(() => null);
    const groundedChat = jest.fn();

    const response = await request(createApp({
      searchMode: 'hybrid',
      hardwareResolver,
      arcadeMediaResolver,
      geminiChat: groundedChat,
    }))
      .post('/api/local/dewey/search')
      .set('x-scope', 'state')
      .send({ query })
      .expect(200);

    expect(hardwareResolver).toHaveBeenCalledWith(query);
    expect(arcadeMediaResolver).not.toHaveBeenCalled();
    expect(groundedChat).not.toHaveBeenCalled();
    expect(response.body.items[0]).toMatchObject({
      title: expectedTitle,
      platform: 'Mattel Intellivision',
      sourceType: 'local',
      isLocalArtwork: true,
      mediaTypeDisplayed: expectedMediaType,
      resolvedImageTypeKey: expectedImageTypeKey,
    });
    expect(response.body.diagnostic).toMatchObject({
      reason: 'platform_title_request',
    });
  });

  it.each([
    'Astrosmash Mattel',
    'Astrosmash INTV',
    'Astrosmash M Network',
    'Astrosmash Intellivision Amico',
    'Astrosmash Amico',
    'Astrosmash Intellivision Lives',
  ])('does not treat "%s" as a Mattel Intellivision hard lock', async (query) => {
    seedIndex();
    const response = await request(createApp({ searchMode: 'v2' }))
      .post('/api/local/dewey/search')
      .set('x-scope', 'state')
      .send({ query })
      .expect(200);

    expect(response.body.items?.[0]?.platform).not.toBe('Mattel Intellivision');
    expect(response.body.diagnostic?.requestedPlatform).not.toBe('Mattel Intellivision');
  });

  it.each([
    ['Gunpey WonderSwan', 'GunPey', 'Box - Front', 'box front'],
    ['Klonoa Moonlight Museum Bandai WonderSwan video', 'Kaze no Klonoa - Moonlight Museum', 'Video - Snap', 'video snap'],
    ['Rockman & Forte Wonder Swan title screen', 'Rockman & Forte - Mirai Kara no Chousensha', 'Screenshot - Game Title', 'screenshot game title'],
    ['Makaimura WonderSwan cartridge', 'Makaimura', 'Cart Front', 'cart front'],
    ['Chocobo WonderSwan logo', 'Chocobo no Fushigi na Dungeon', 'Clear Logo', 'clear logo'],
  ])('serves explicit WonderSwan title lore for "%s" from the archive', async (query, expectedTitle, expectedMediaType, expectedImageTypeKey) => {
    seedIndex();
    const hardwareResolver = jest.fn(() => null);
    const arcadeMediaResolver = jest.fn(() => null);
    const groundedChat = jest.fn();

    const response = await request(createApp({
      searchMode: 'hybrid',
      hardwareResolver,
      arcadeMediaResolver,
      geminiChat: groundedChat,
    }))
      .post('/api/local/dewey/search')
      .set('x-scope', 'state')
      .send({ query })
      .expect(200);

    expect(hardwareResolver).toHaveBeenCalledWith(query);
    expect(arcadeMediaResolver).not.toHaveBeenCalled();
    expect(groundedChat).not.toHaveBeenCalled();
    expect(response.body.items[0]).toMatchObject({
      title: expectedTitle,
      platform: 'WonderSwan',
      sourceType: 'local',
      isLocalArtwork: true,
      mediaTypeDisplayed: expectedMediaType,
      resolvedImageTypeKey: expectedImageTypeKey,
    });
    expect(response.body.diagnostic).toMatchObject({
      reason: 'platform_title_request',
    });
  });

  it.each([
    ['Final Fantasy WonderSwan Color', 'Final Fantasy', 'Box - Front', 'box front'],
    ['Dicing Knight WSC video', 'Dicing Knight', 'Video - Snap', 'video snap'],
    ['Golden Axe Wonder Swan Color title screen', 'Golden Axe', 'Screenshot - Game Title', 'screenshot game title'],
    ['Digital Monster Card Game Bandai WonderSwan Color logo', 'Digital Monster Card Game', 'Clear Logo', 'clear logo'],
    ['Blue Wing Blitz WonderSwan Color cartridge', 'Blue Wing Blitz', 'Cart Front', 'cart front'],
  ])('serves explicit WonderSwan Color title lore for "%s" from the archive', async (query, expectedTitle, expectedMediaType, expectedImageTypeKey) => {
    seedIndex();
    const hardwareResolver = jest.fn(() => null);
    const arcadeMediaResolver = jest.fn(() => null);
    const groundedChat = jest.fn();

    const response = await request(createApp({
      searchMode: 'hybrid',
      hardwareResolver,
      arcadeMediaResolver,
      geminiChat: groundedChat,
    }))
      .post('/api/local/dewey/search')
      .set('x-scope', 'state')
      .send({ query })
      .expect(200);

    expect(hardwareResolver).toHaveBeenCalledWith(query);
    expect(arcadeMediaResolver).not.toHaveBeenCalled();
    expect(groundedChat).not.toHaveBeenCalled();
    expect(response.body.items[0]).toMatchObject({
      title: expectedTitle,
      platform: 'WonderSwan Color',
      sourceType: 'local',
      isLocalArtwork: true,
      mediaTypeDisplayed: expectedMediaType,
      resolvedImageTypeKey: expectedImageTypeKey,
    });
    expect(response.body.diagnostic).toMatchObject({
      reason: 'platform_title_request',
    });
  });

  it.each([
    ['The Last Ninja C64', 'The Last Ninja'],
    ['Impossible Mission Commodore 64', 'Impossible Mission'],
    ['The Last Ninja Commodore64', 'The Last Ninja'],
  ])('serves explicit C64 title lore for "%s" from the Commodore 64 archive', async (query, expectedTitle) => {
    seedIndex();
    const hardwareResolver = jest.fn(() => null);
    const arcadeMediaResolver = jest.fn(() => null);
    const groundedChat = jest.fn();

    const response = await request(createApp({
      searchMode: 'hybrid',
      hardwareResolver,
      arcadeMediaResolver,
      geminiChat: groundedChat,
    }))
      .post('/api/local/dewey/search')
      .set('x-scope', 'state')
      .send({ query })
      .expect(200);

    expect(hardwareResolver).toHaveBeenCalledWith(query);
    expect(arcadeMediaResolver).not.toHaveBeenCalled();
    expect(groundedChat).not.toHaveBeenCalled();
    expect(response.body.items[0]).toMatchObject({
      title: expectedTitle,
      platform: 'Commodore 64',
      sourceType: 'local',
      isLocalArtwork: true,
      mediaTypeDisplayed: 'Box - Front',
      resolvedImageTypeKey: 'box front',
    });
    expect(response.body.items.some(item => item.platform === 'Atari ST')).toBe(false);
    expect(response.body.diagnostic).toMatchObject({
      reason: 'platform_title_request',
    });
  });

  it.each([
    ['1943 - The Battle of Midway Atari ST', '1943 - The Battle of Midway', 'Box - Front', 'box front'],
    ['Addams Family Atari ST', 'The Addams Family', 'Screenshot - Game Title', 'screenshot game title'],
    ['Alien Storm AtariST', 'Alien Storm', 'Screenshot - Gameplay', 'screenshot gameplay'],
    ['221b Baker Street Atari 1040ST', '221b Baker Street', 'Screenshot - Gameplay', 'screenshot gameplay'],
  ])('serves explicit Atari ST title lore for "%s" from the Atari ST archive', async (query, expectedTitle, expectedMediaType, expectedImageTypeKey) => {
    seedIndex();
    const hardwareResolver = jest.fn(() => null);
    const arcadeMediaResolver = jest.fn(() => null);
    const groundedChat = jest.fn();

    const response = await request(createApp({
      searchMode: 'hybrid',
      hardwareResolver,
      arcadeMediaResolver,
      geminiChat: groundedChat,
    }))
      .post('/api/local/dewey/search')
      .set('x-scope', 'state')
      .send({ query })
      .expect(200);

    expect(hardwareResolver).toHaveBeenCalledWith(query);
    expect(arcadeMediaResolver).not.toHaveBeenCalled();
    expect(groundedChat).not.toHaveBeenCalled();
    expect(response.body.items[0]).toMatchObject({
      title: expectedTitle,
      platform: 'Atari ST',
      sourceType: 'local',
      isLocalArtwork: true,
      mediaTypeDisplayed: expectedMediaType,
      resolvedImageTypeKey: expectedImageTypeKey,
    });
    expect(response.body.diagnostic).toMatchObject({
      reason: 'platform_title_request',
    });
  });

  it.each([
    ['Karateka Apple II', 'Karateka', 'Box - Front', 'box front'],
    ["Bard's Tale Apple II", "The Bard's Tale", 'Box - Front', 'box front'],
    ['Prince of Persia Apple 2c', 'Prince of Persia', 'Clear Logo', 'clear logo'],
    ['221b Baker Street Apple IIe', '221b Baker Street', 'Box - Front', 'box front'],
  ])('serves explicit Apple II title lore for "%s" from the Apple II archive', async (query, expectedTitle, expectedMediaType, expectedImageTypeKey) => {
    seedIndex();
    const hardwareResolver = jest.fn(() => null);
    const arcadeMediaResolver = jest.fn(() => null);
    const groundedChat = jest.fn();

    const response = await request(createApp({
      searchMode: 'hybrid',
      hardwareResolver,
      arcadeMediaResolver,
      geminiChat: groundedChat,
    }))
      .post('/api/local/dewey/search')
      .set('x-scope', 'state')
      .send({ query })
      .expect(200);

    expect(hardwareResolver).toHaveBeenCalledWith(query);
    expect(arcadeMediaResolver).not.toHaveBeenCalled();
    expect(groundedChat).not.toHaveBeenCalled();
    expect(response.body.items[0]).toMatchObject({
      title: expectedTitle,
      platform: 'Apple II',
      sourceType: 'local',
      isLocalArtwork: true,
      mediaTypeDisplayed: expectedMediaType,
      resolvedImageTypeKey: expectedImageTypeKey,
    });
    expect(response.body.diagnostic).toMatchObject({
      reason: 'platform_title_request',
    });
  });

  it.each([
    ['Knight Lore ZX Spectrum', 'Knight Lore', 'Box - Front', 'box front'],
    ['1942 Spectrum', '1942', 'Video Snap', 'video snap'],
    ['La Abadia del Crimen ZX Spectrum', 'La Abadia Del Crimen', 'Screenshot - Game Title', 'screenshot game title'],
    ['Bubble Bobble Spectrum 48K', 'Bubble Bobble', 'Clear Logo', 'clear logo'],
  ])('serves explicit ZX Spectrum title lore for "%s" from the Spectrum archive', async (query, expectedTitle, expectedMediaType, expectedImageTypeKey) => {
    seedIndex();
    const hardwareResolver = jest.fn(() => null);
    const arcadeMediaResolver = jest.fn(() => null);
    const groundedChat = jest.fn();

    const response = await request(createApp({
      searchMode: 'hybrid',
      hardwareResolver,
      arcadeMediaResolver,
      geminiChat: groundedChat,
    }))
      .post('/api/local/dewey/search')
      .set('x-scope', 'state')
      .send({ query })
      .expect(200);

    expect(hardwareResolver).toHaveBeenCalledWith(query);
    expect(arcadeMediaResolver).not.toHaveBeenCalled();
    expect(groundedChat).not.toHaveBeenCalled();
    expect(response.body.items[0]).toMatchObject({
      title: expectedTitle,
      platform: 'Sinclair ZX Spectrum',
      sourceType: 'local',
      isLocalArtwork: true,
      mediaTypeDisplayed: expectedMediaType,
      resolvedImageTypeKey: expectedImageTypeKey,
    });
    expect(response.body.diagnostic).toMatchObject({
      reason: 'platform_title_request',
    });
  });

  it.each([
    ['1942 Amstrad CPC', '1942', 'Box - Front', 'box front'],
    ['Addams Family CPC', 'The Addams Family', 'Box - Front', 'box front'],
    ['3D Snooker CPC6128', '3D Snooker', 'Clear Logo', 'clear logo'],
  ])('serves explicit Amstrad CPC title lore for "%s" from the CPC archive', async (query, expectedTitle, expectedMediaType, expectedImageTypeKey) => {
    seedIndex();
    const hardwareResolver = jest.fn(() => null);
    const arcadeMediaResolver = jest.fn(() => null);
    const groundedChat = jest.fn();

    const response = await request(createApp({
      searchMode: 'hybrid',
      hardwareResolver,
      arcadeMediaResolver,
      geminiChat: groundedChat,
    }))
      .post('/api/local/dewey/search')
      .set('x-scope', 'state')
      .send({ query })
      .expect(200);

    expect(hardwareResolver).toHaveBeenCalledWith(query);
    expect(arcadeMediaResolver).not.toHaveBeenCalled();
    expect(groundedChat).not.toHaveBeenCalled();
    expect(response.body.items[0]).toMatchObject({
      title: expectedTitle,
      platform: 'Amstrad CPC',
      sourceType: 'local',
      isLocalArtwork: true,
      mediaTypeDisplayed: expectedMediaType,
      resolvedImageTypeKey: expectedImageTypeKey,
    });
    expect(response.body.diagnostic).toMatchObject({
      reason: 'platform_title_request',
    });
  });

  it.each([
    ['Akumajou Dracula Sharp X68000', 'Akumajou Dracula', 'Box - Front', 'box front'],
    ['Afterburner II X68K', 'Afterburner II', 'Screenshot - Game Title', 'screenshot game title'],
    ['4th Unit X68000', 'The 4th Unit', 'Box - Front', 'box front'],
  ])('serves explicit Sharp X68000 title lore for "%s" from the X68000 archive', async (query, expectedTitle, expectedMediaType, expectedImageTypeKey) => {
    seedIndex();
    const hardwareResolver = jest.fn(() => null);
    const arcadeMediaResolver = jest.fn(() => null);
    const groundedChat = jest.fn();

    const response = await request(createApp({
      searchMode: 'hybrid',
      hardwareResolver,
      arcadeMediaResolver,
      geminiChat: groundedChat,
    }))
      .post('/api/local/dewey/search')
      .set('x-scope', 'state')
      .send({ query })
      .expect(200);

    expect(hardwareResolver).toHaveBeenCalledWith(query);
    expect(arcadeMediaResolver).not.toHaveBeenCalled();
    expect(groundedChat).not.toHaveBeenCalled();
    expect(response.body.items[0]).toMatchObject({
      title: expectedTitle,
      platform: 'Sharp X68000',
      sourceType: 'local',
      isLocalArtwork: true,
      mediaTypeDisplayed: expectedMediaType,
      resolvedImageTypeKey: expectedImageTypeKey,
    });
    expect(response.body.diagnostic).toMatchObject({
      reason: 'platform_title_request',
    });
  });

  it.each([
    ['Bad Mojo Windows 3.x', 'Bad Mojo'],
    ['3-D Ultra Pinball Windows 3.1', '3-D Ultra Pinball'],
    ['Adventure of Hyperman Windows 3x', 'The Adventure of Hyperman'],
  ])('serves explicit Windows 3.x title lore for "%s" from the logo-only archive', async (query, expectedTitle) => {
    seedIndex();
    const hardwareResolver = jest.fn(() => null);
    const arcadeMediaResolver = jest.fn(() => null);
    const groundedChat = jest.fn();

    const response = await request(createApp({
      searchMode: 'hybrid',
      hardwareResolver,
      arcadeMediaResolver,
      geminiChat: groundedChat,
    }))
      .post('/api/local/dewey/search')
      .set('x-scope', 'state')
      .send({ query })
      .expect(200);

    expect(hardwareResolver).toHaveBeenCalledWith(query);
    expect(arcadeMediaResolver).not.toHaveBeenCalled();
    expect(groundedChat).not.toHaveBeenCalled();
    expect(response.body.items[0]).toMatchObject({
      title: expectedTitle,
      platform: 'Microsoft Windows 3.x',
      sourceType: 'local',
      isLocalArtwork: true,
      mediaTypeDisplayed: 'Clear Logo',
      resolvedImageTypeKey: 'clear logo',
    });
    expect(response.body.diagnostic).toMatchObject({
      reason: 'platform_title_request',
    });
  });

  it.each([
    ['Black Pyramid Future Pinball box art', 'Black Pyramid', 'Box - Front', 'box front'],
    ['Bad Cats FuturePinball video', 'Bad Cats', 'Video - Snap', 'video snap'],
    ['Bubble Bobble Future Pinball', 'Bubble Bobble', 'Box - Front', 'box front'],
  ])('serves explicit Future Pinball title lore for "%s" from archive media', async (query, expectedTitle, expectedMediaType, expectedImageTypeKey) => {
    seedIndex();
    const hardwareResolver = jest.fn(() => null);
    const arcadeMediaResolver = jest.fn(() => null);
    const groundedChat = jest.fn();

    const response = await request(createApp({
      searchMode: 'hybrid',
      hardwareResolver,
      arcadeMediaResolver,
      geminiChat: groundedChat,
    }))
      .post('/api/local/dewey/search')
      .set('x-scope', 'state')
      .send({ query: `show me ${query}` })
      .expect(200);

    expect(hardwareResolver).toHaveBeenCalledWith(`show me ${query}`);
    expect(arcadeMediaResolver).not.toHaveBeenCalled();
    expect(groundedChat).not.toHaveBeenCalled();
    expect(response.body.items[0]).toMatchObject({
      title: expectedTitle,
      platform: 'Future Pinball',
      sourceType: 'local',
      isLocalArtwork: true,
      mediaTypeDisplayed: expectedMediaType,
      resolvedImageTypeKey: expectedImageTypeKey,
    });
    expect(response.body.items[0].platform).not.toBe('Arcade');
    expect(response.body.diagnostic).toMatchObject({
      reason: 'platform_title_request',
    });
  });

  it.each(['3-D Ultra Pinball Windows 3.x', 'Pinball FX', 'pinball games'])(
    'does not treat "%s" as a Future Pinball title lock',
    async (query) => {
      seedIndex();

      const response = await request(createApp())
        .post('/api/local/dewey/search')
        .set('x-scope', 'state')
        .send({ query })
        .expect(200);

      expect(response.body.diagnostic?.requested_platform).not.toBe('Future Pinball');
      if (query.includes('Windows')) {
        expect(response.body.items[0]).toMatchObject({
          title: '3-D Ultra Pinball',
          platform: 'Microsoft Windows 3.x',
        });
        expect(response.body.diagnostic).toMatchObject({
          reason: 'platform_title_request',
        });
      } else {
        expect(response.body.diagnostic?.reason).not.toBe('platform_title_request');
      }
    },
  );

  it.each([
    ['Baldurs Gate GOG.com box art', 'Baldurs Gate', 'Box - Front', 'box front'],
    ['Arcanum GOG gameplay screenshot', 'Arcanum', 'Screenshot - Gameplay', 'screenshot gameplay'],
    ['Beneath a Steel Sky Good Old Games logo', 'Beneath a Steel Sky', 'Clear Logo', 'clear logo'],
  ])('serves explicit GOG.com title lore for "%s" from archive media', async (query, expectedTitle, expectedMediaType, expectedImageTypeKey) => {
    seedIndex();
    const hardwareResolver = jest.fn(() => null);
    const arcadeMediaResolver = jest.fn(() => null);
    const groundedChat = jest.fn();

    const response = await request(createApp({
      searchMode: 'hybrid',
      hardwareResolver,
      arcadeMediaResolver,
      geminiChat: groundedChat,
    }))
      .post('/api/local/dewey/search')
      .set('x-scope', 'state')
      .send({ query: `show me ${query}` })
      .expect(200);

    expect(hardwareResolver).toHaveBeenCalledWith(`show me ${query}`);
    expect(arcadeMediaResolver).not.toHaveBeenCalled();
    expect(groundedChat).not.toHaveBeenCalled();
    expect(response.body.items[0]).toMatchObject({
      title: expectedTitle,
      platform: 'GOG.com',
      sourceType: 'local',
      isLocalArtwork: true,
      mediaTypeDisplayed: expectedMediaType,
      resolvedImageTypeKey: expectedImageTypeKey,
    });
    expect(response.body.items[0].playableMetadata).toBe(false);
    expect(response.body.items[0].mediaOnlyArchiveMatch).toBe(true);
    expect(response.body.diagnostic).toMatchObject({
      reason: 'platform_title_request',
    });
  });

  it.each([
    'Baldurs Gate PC GAMES',
    'Baldurs Gate Windows',
    'Baldurs Gate DOS Box',
    'GOG Galaxy',
    'GOG Galaxy games',
    'GOG store',
  ])('does not treat "%s" as a GOG.com title lock', async (query) => {
    seedIndex();

    const response = await request(createApp())
      .post('/api/local/dewey/search')
      .set('x-scope', 'state')
      .send({ query: `show me ${query}` })
      .expect(200);

    expect(response.body.diagnostic?.requested_platform).not.toBe('GOG.com');
    expect(response.body.items.some(item => item.platform === 'GOG.com')).toBe(false);
  });

  it.each([
    ['tentacle ScummVM video', 'tentacle', 'Video - Snap', 'video snap'],
    ['samnmax ScummVM logo', 'samnmax', 'Clear Logo', 'clear logo'],
    ['monkey ScummVM box art', 'monkey', 'Box - Front', 'box front'],
    ['sky Scumm VM video', 'sky', 'Video - Snap', 'video snap'],
  ])('serves explicit ScummVM title lore for "%s" from archive media', async (query, expectedTitle, expectedMediaType, expectedImageTypeKey) => {
    seedIndex();
    const hardwareResolver = jest.fn(() => null);
    const arcadeMediaResolver = jest.fn(() => null);
    const groundedChat = jest.fn();

    const response = await request(createApp({
      searchMode: 'hybrid',
      hardwareResolver,
      arcadeMediaResolver,
      geminiChat: groundedChat,
    }))
      .post('/api/local/dewey/search')
      .set('x-scope', 'state')
      .send({ query: `show me ${query}` })
      .expect(200);

    expect(hardwareResolver).toHaveBeenCalledWith(`show me ${query}`);
    expect(arcadeMediaResolver).not.toHaveBeenCalled();
    expect(groundedChat).not.toHaveBeenCalled();
    expect(response.body.items[0]).toMatchObject({
      title: expectedTitle,
      platform: 'ScummVM',
      sourceType: 'local',
      isLocalArtwork: true,
      mediaTypeDisplayed: expectedMediaType,
      resolvedImageTypeKey: expectedImageTypeKey,
      playableMetadata: false,
      mediaOnlyArchiveMatch: true,
      knowledgeStatus: 'archive_only',
      playableStatus: 'not_installed',
    });
    expect(response.body.diagnostic).toMatchObject({
      reason: 'platform_title_request',
    });
  });

  it.each([
    'Monkey Island DOS Box',
    'Aladdin Microsoft MS-DOS',
    'samnmax Windows',
    'Baldurs Gate GOG.com',
    'Battle Fantasia TeknoParrot',
    'SCUMM games',
    'VM games',
    'point and click games',
    'LucasArts games',
    'ScummVM launcher',
    'arcade games',
    'MAME games',
  ])('does not treat "%s" as a ScummVM title lock', async (query) => {
    seedIndex();

    const response = await request(createApp())
      .post('/api/local/dewey/search')
      .set('x-scope', 'state')
      .send({ query: `show me ${query}` })
      .expect(200);

    expect(response.body.diagnostic?.requested_platform).not.toBe('ScummVM');
    expect(response.body.items.some(item => item.platform === 'ScummVM')).toBe(false);
  });

  it.each([
    ['A Tale of Vengeance OpenBOR video', 'A Tale of Vengeance', 'Video - Snap', 'video snap'],
    ['Avengers - United Battle Force Open BOR video', 'Avengers - United Battle Force', 'Video - Snap', 'video snap'],
    ['Battle Toads OpenBOR logo', 'Battle Toads', 'Clear Logo', 'clear logo'],
    ['X-Men OpenBOR video', 'X-Men', 'Video - Snap', 'video snap'],
  ])('serves explicit OpenBOR title lore for "%s" from archive media', async (query, expectedTitle, expectedMediaType, expectedImageTypeKey) => {
    seedIndex();
    const hardwareResolver = jest.fn(() => null);
    const arcadeMediaResolver = jest.fn(() => null);
    const groundedChat = jest.fn();

    const response = await request(createApp({
      searchMode: 'hybrid',
      hardwareResolver,
      arcadeMediaResolver,
      geminiChat: groundedChat,
    }))
      .post('/api/local/dewey/search')
      .set('x-scope', 'state')
      .send({ query: `show me ${query}` })
      .expect(200);

    expect(hardwareResolver).toHaveBeenCalledWith(`show me ${query}`);
    expect(arcadeMediaResolver).not.toHaveBeenCalled();
    expect(groundedChat).not.toHaveBeenCalled();
    expect(response.body.items[0]).toMatchObject({
      title: expectedTitle,
      platform: 'OpenBOR',
      sourceType: 'local',
      isLocalArtwork: true,
      mediaTypeDisplayed: expectedMediaType,
      resolvedImageTypeKey: expectedImageTypeKey,
      playableMetadata: false,
      mediaOnlyArchiveMatch: true,
      knowledgeStatus: 'archive_only',
      playableStatus: 'not_installed',
    });
    expect(response.body.diagnostic).toMatchObject({
      reason: 'platform_title_request',
    });
  });

  it.each([
    'Battle Toads arcade',
    'Battle Toads MAME',
    'Battle Toads Windows',
    'Battle Toads DOS Box',
    'Battle Toads ScummVM',
    'beat em up games',
    'BOR games',
    'OpenBOR launcher',
  ])('does not treat "%s" as an OpenBOR title lock', async (query) => {
    seedIndex();

    const response = await request(createApp())
      .post('/api/local/dewey/search')
      .set('x-scope', 'state')
      .send({ query: `show me ${query}` })
      .expect(200);

    expect(response.body.diagnostic?.requested_platform).not.toBe('OpenBOR');
    expect(response.body.items.some(item => item.platform === 'OpenBOR')).toBe(false);
  });

  it.each([
    ['Abyss - The Wraiths of Eden Big Fish Games logo', 'Abyss - The Wraiths of Eden'],
    ['Aloha Solitaire BigFishGames logo', 'Aloha Solitaire'],
    ['Awakening - The Dreamless Castle BigFish Games logo', 'Awakening - The Dreamless Castle'],
    ['9 - The Dark Side of Notre Dame Big Fish Games logo', '9 - The Dark Side of Notre Dame'],
  ])('serves explicit Big Fish Games title lore for "%s" from archive media', async (query, expectedTitle) => {
    seedIndex();
    const hardwareResolver = jest.fn(() => null);
    const arcadeMediaResolver = jest.fn(() => null);
    const groundedChat = jest.fn();

    const response = await request(createApp({
      searchMode: 'hybrid',
      hardwareResolver,
      arcadeMediaResolver,
      geminiChat: groundedChat,
    }))
      .post('/api/local/dewey/search')
      .set('x-scope', 'state')
      .send({ query: `show me ${query}` })
      .expect(200);

    expect(hardwareResolver).toHaveBeenCalledWith(`show me ${query}`);
    expect(arcadeMediaResolver).not.toHaveBeenCalled();
    expect(groundedChat).not.toHaveBeenCalled();
    expect(response.body.items[0]).toMatchObject({
      title: expectedTitle,
      platform: 'Big Fish Games',
      sourceType: 'local',
      isLocalArtwork: true,
      mediaTypeDisplayed: 'Clear Logo',
      resolvedImageTypeKey: 'clear logo',
      playableMetadata: false,
      mediaOnlyArchiveMatch: true,
      knowledgeStatus: 'archive_only',
      playableStatus: 'not_installed',
    });
    expect(response.body.diagnostic).toMatchObject({
      reason: 'platform_title_request',
    });
  });

  it.each([
    'fish games',
    'fishing games',
    'hidden object games',
    'casual games',
    'Big Fish launcher',
    'Big Fish Games store',
    'Sea Bass Fishing big fish',
    'Abyss - The Wraiths of Eden Windows',
    'Abyss - The Wraiths of Eden DOS Box',
    'Abyss - The Wraiths of Eden GOG.com',
    'Abyss - The Wraiths of Eden ScummVM',
    'Abyss - The Wraiths of Eden OpenBOR',
    'Abyss - The Wraiths of Eden TeknoParrot',
    'Abyss - The Wraiths of Eden arcade',
    'Abyss - The Wraiths of Eden MAME',
  ])('does not treat "%s" as a Big Fish Games title lock', async (query) => {
    seedIndex();

    const response = await request(createApp())
      .post('/api/local/dewey/search')
      .set('x-scope', 'state')
      .send({ query: `show me ${query}` })
      .expect(200);

    expect(response.body.diagnostic?.requested_platform).not.toBe('Big Fish Games');
    expect(response.body.items.some(item => item.platform === 'Big Fish Games')).toBe(false);
  });

  it.each([
    ['10th Frame DOS Box video', '10th Frame', 'Video - Snap', 'video snap'],
    ['Abuse DOSBox logo', 'Abuse', 'Clear Logo', 'clear logo'],
    ['Aladdin DOS Box video', 'Aladdin', 'Video - Snap', 'video snap'],
  ])('serves explicit DOS Box title lore for "%s" from archive media', async (query, expectedTitle, expectedMediaType, expectedImageTypeKey) => {
    seedIndex();
    const hardwareResolver = jest.fn(() => null);
    const arcadeMediaResolver = jest.fn(() => null);
    const groundedChat = jest.fn();

    const response = await request(createApp({
      searchMode: 'hybrid',
      hardwareResolver,
      arcadeMediaResolver,
      geminiChat: groundedChat,
    }))
      .post('/api/local/dewey/search')
      .set('x-scope', 'state')
      .send({ query: `show me ${query}` })
      .expect(200);

    expect(hardwareResolver).toHaveBeenCalledWith(`show me ${query}`);
    expect(arcadeMediaResolver).not.toHaveBeenCalled();
    expect(groundedChat).not.toHaveBeenCalled();
    expect(response.body.items[0]).toMatchObject({
      title: expectedTitle,
      platform: 'DOS Box',
      sourceType: 'local',
      isLocalArtwork: true,
      mediaTypeDisplayed: expectedMediaType,
      resolvedImageTypeKey: expectedImageTypeKey,
      playableMetadata: false,
      mediaOnlyArchiveMatch: true,
      knowledgeStatus: 'archive_only',
      playableStatus: 'not_installed',
    });
    expect(response.body.diagnostic).toMatchObject({
      reason: 'platform_title_request',
    });
  });

  it.each([
    'Aladdin DOS',
    'Aladdin Microsoft MS-DOS',
    'Aladdin Windows 3.x',
    'Aladdin PC GAMES',
    'Aladdin GOG.com',
    'Aladdin ScummVM',
    'Aladdin OpenBOR',
    'Aladdin Big Fish Games',
    'Aladdin arcade',
    'Aladdin MAME',
    'DOS Box launcher',
  ])('does not treat "%s" as a DOS Box title lock', async (query) => {
    seedIndex();

    const response = await request(createApp())
      .post('/api/local/dewey/search')
      .set('x-scope', 'state')
      .send({ query: `show me ${query}` })
      .expect(200);

    expect(response.body.diagnostic?.requested_platform).not.toBe('DOS Box');
    expect(response.body.items.some(item => item.platform === 'DOS Box')).toBe(false);
  });

  it.each([
    ['Ben10 Windows box art', 'Ben10', 'Box - Front', 'box front'],
    ['Batman Arkham Asylum GOTY Edition Windows gameplay screenshot', 'Batman Arkham Asylum GOTY Edition', 'Screenshot - Gameplay', 'screenshot gameplay'],
    ['Batman Arkham Knight Windows title screen', 'Batman Arkham Knight', 'Screenshot - Game Title', 'screenshot game title'],
    ['Akimbot Windows logo', 'Akimbot', 'Clear Logo', 'clear logo'],
  ])('serves explicit Windows title lore for "%s" from archive media', async (query, expectedTitle, expectedMediaType, expectedImageTypeKey) => {
    seedIndex();
    const hardwareResolver = jest.fn(() => null);
    const arcadeMediaResolver = jest.fn(() => null);
    const groundedChat = jest.fn();

    const response = await request(createApp({
      searchMode: 'hybrid',
      hardwareResolver,
      arcadeMediaResolver,
      geminiChat: groundedChat,
    }))
      .post('/api/local/dewey/search')
      .set('x-scope', 'state')
      .send({ query: `show me ${query}` })
      .expect(200);

    expect(hardwareResolver).toHaveBeenCalledWith(`show me ${query}`);
    expect(arcadeMediaResolver).not.toHaveBeenCalled();
    expect(groundedChat).not.toHaveBeenCalled();
    expect(response.body.items[0]).toMatchObject({
      title: expectedTitle,
      platform: 'Windows',
      sourceType: 'local',
      isLocalArtwork: true,
      mediaTypeDisplayed: expectedMediaType,
      resolvedImageTypeKey: expectedImageTypeKey,
      playableMetadata: false,
      mediaOnlyArchiveMatch: true,
      knowledgeStatus: 'archive_only',
      playableStatus: 'not_installed',
    });
    expect(response.body.diagnostic).toMatchObject({
      reason: 'platform_title_request',
    });
  });

  it.each([
    'Bad Mojo Windows 3.x',
    'Devil May Cry 4 PC GAMES',
    'Aladdin DOS Box',
    'Aladdin Microsoft MS-DOS',
    'Baldurs Gate GOG.com',
    'Battle Fantasia TeknoParrot',
    'arcade games',
    'MAME games',
    'Windows launcher',
    'Windows store',
    'Win games',
    'PC games',
  ])('does not treat "%s" as a broad Windows title lock', async (query) => {
    seedIndex();

    const response = await request(createApp())
      .post('/api/local/dewey/search')
      .set('x-scope', 'state')
      .send({ query: `show me ${query}` })
      .expect(200);

    expect(response.body.diagnostic?.requested_platform).not.toBe('Windows');
    expect(response.body.items.some(item => item.platform === 'Windows')).toBe(false);
  });

  it.each([
    ['Devil May Cry 4 PC GAMES box art', 'Devil May Cry 4', 'Box - Front', 'box front'],
    ['GRID PC Games gameplay screenshot', 'GRID', 'Screenshot - Gameplay', 'screenshot gameplay'],
    ['Abobos Big Adventure PC GAMES video', 'Abobos Big Adventure', 'Video - Snap', 'video snap'],
    ['007 Quantum of Solace PC Games title screen', '007 Quantum of Solace', 'Screenshot - Game Title', 'screenshot game title'],
    ["Assassin's Creed PCGames logo", "Assassin's Creed", 'Clear Logo', 'clear logo'],
  ])('serves explicit PC GAMES title lore for "%s" from archive media', async (query, expectedTitle, expectedMediaType, expectedImageTypeKey) => {
    seedIndex();
    const hardwareResolver = jest.fn(() => null);
    const arcadeMediaResolver = jest.fn(() => null);
    const groundedChat = jest.fn();

    const response = await request(createApp({
      searchMode: 'hybrid',
      hardwareResolver,
      arcadeMediaResolver,
      geminiChat: groundedChat,
    }))
      .post('/api/local/dewey/search')
      .set('x-scope', 'state')
      .send({ query: `show me ${query}` })
      .expect(200);

    expect(hardwareResolver).toHaveBeenCalledWith(`show me ${query}`);
    expect(arcadeMediaResolver).not.toHaveBeenCalled();
    expect(groundedChat).not.toHaveBeenCalled();
    expect(response.body.items[0]).toMatchObject({
      title: expectedTitle,
      platform: 'PC GAMES',
      sourceType: 'local',
      isLocalArtwork: true,
      mediaTypeDisplayed: expectedMediaType,
      resolvedImageTypeKey: expectedImageTypeKey,
      playableMetadata: false,
      mediaOnlyArchiveMatch: true,
      knowledgeStatus: 'archive_only',
      playableStatus: 'not_installed',
    });
    expect(response.body.diagnostic).toMatchObject({
      reason: 'platform_title_request',
    });
  });

  it.each([
    'Devil May Cry 4 PC',
    'Devil May Cry 4 Windows',
    'Devil May Cry 4 DOS Box',
    'Devil May Cry 4 Steam',
    'Devil May Cry 4 arcade',
    'Devil May Cry 4 MAME',
    'Devil May Cry 4 PC Gun Games',
    'PC GAMES launcher',
    'games',
  ])('does not treat "%s" as a PC GAMES title lock', async (query) => {
    seedIndex();

    const response = await request(createApp())
      .post('/api/local/dewey/search')
      .set('x-scope', 'state')
      .send({ query: `show me ${query}` })
      .expect(200);

    expect(response.body.diagnostic?.requested_platform).not.toBe('PC GAMES');
    expect(response.body.items.some(item => item.platform === 'PC GAMES')).toBe(false);
  });

  it.each([
    ['Blade Arcus from Shining TeknoParrot box art', 'Blade Arcus from Shining', 'Box - Front', 'box front'],
    ['Battle Fantasia Tekno Parrot video', 'Battle Fantasia', 'Video - Snap', 'video snap'],
    ['Aliens Armageddon TeknoParrot cabinet', 'Aliens Armageddon', 'Arcade - Cabinet', 'arcade cabinet'],
    ['Alpine Racer TeknoParrot marquee', 'Alpine Racer', 'Arcade - Marquee', 'arcade marquee'],
    ['Ballistics TeknoParrot logo', 'Ballistics', 'Clear Logo', 'clear logo'],
  ])('serves explicit TeknoParrot title lore for "%s" from archive media', async (query, expectedTitle, expectedMediaType, expectedImageTypeKey) => {
    seedIndex();
    const hardwareResolver = jest.fn(() => null);
    const arcadeMediaResolver = jest.fn(() => null);
    const groundedChat = jest.fn();

    const response = await request(createApp({
      searchMode: 'hybrid',
      hardwareResolver,
      arcadeMediaResolver,
      geminiChat: groundedChat,
    }))
      .post('/api/local/dewey/search')
      .set('x-scope', 'state')
      .send({ query: `show me ${query}` })
      .expect(200);

    expect(hardwareResolver).toHaveBeenCalledWith(`show me ${query}`);
    expect(arcadeMediaResolver).not.toHaveBeenCalled();
    expect(groundedChat).not.toHaveBeenCalled();
    expect(response.body.items[0]).toMatchObject({
      title: expectedTitle,
      platform: 'TeknoParrot',
      sourceType: 'local',
      isLocalArtwork: true,
      mediaTypeDisplayed: expectedMediaType,
      resolvedImageTypeKey: expectedImageTypeKey,
      playableMetadata: false,
      mediaOnlyArchiveMatch: true,
      knowledgeStatus: 'archive_only',
      playableStatus: 'not_installed',
    });
    expect(response.body.items[0].platform).not.toBe('teknoparrot');
    expect(response.body.diagnostic).toMatchObject({
      reason: 'platform_title_request',
    });
  });

  it.each([
    'Battle Fantasia arcade',
    'Battle Fantasia MAME',
    'Blade Arcus from Shining Windows',
    'Blade Arcus from Shining PC GAMES',
    'arcade games',
    'TeknoParrot launcher',
  ])('does not treat "%s" as a TeknoParrot title lock', async (query) => {
    seedIndex();

    const response = await request(createApp())
      .post('/api/local/dewey/search')
      .set('x-scope', 'state')
      .send({ query: `show me ${query}` })
      .expect(200);

    expect(response.body.diagnostic?.requested_platform).not.toBe('TeknoParrot');
    expect(response.body.items.some(item => item.platform === 'TeknoParrot')).toBe(false);
  });

  it.each([
    ['1942 MSX', '1942', 'Box - Front', 'box front'],
    ['Antarctic Adventure Microsoft MSX', 'Antarctic Adventure', 'Box - Front', 'box front'],
    ['Chess Game MSX', 'The Chess Game', 'Box - Front', 'box front'],
    ["B.C.'s Quest for Tires MSX", "B.C.'s Quest for Tires", 'Clear Logo', 'clear logo'],
  ])('serves explicit MSX title lore for "%s" from the base MSX archive', async (query, expectedTitle, expectedMediaType, expectedImageTypeKey) => {
    seedIndex();
    const hardwareResolver = jest.fn(() => null);
    const arcadeMediaResolver = jest.fn(() => null);
    const groundedChat = jest.fn();

    const response = await request(createApp({
      searchMode: 'hybrid',
      hardwareResolver,
      arcadeMediaResolver,
      geminiChat: groundedChat,
    }))
      .post('/api/local/dewey/search')
      .set('x-scope', 'state')
      .send({ query })
      .expect(200);

    expect(hardwareResolver).toHaveBeenCalledWith(query);
    expect(arcadeMediaResolver).not.toHaveBeenCalled();
    expect(groundedChat).not.toHaveBeenCalled();
    expect(response.body.items[0]).toMatchObject({
      title: expectedTitle,
      platform: 'Microsoft MSX',
      sourceType: 'local',
      isLocalArtwork: true,
      mediaTypeDisplayed: expectedMediaType,
      resolvedImageTypeKey: expectedImageTypeKey,
    });
    expect(response.body.diagnostic).toMatchObject({
      reason: 'platform_title_request',
    });
  });

  it.each([
    ['1942 MSX2', '1942', 'Video - Snap', 'video snap'],
    ['Aleste Microsoft MSX2', 'Aleste', 'Video - Snap', 'video snap'],
    ['Arkanoid II Revenge of Doh MSX 2', 'Arkanoid II - Revenge of Doh', 'Video - Snap', 'video snap'],
    ['Cockpit MSX2', 'The Cockpit', 'Clear Logo', 'clear logo'],
  ])('serves explicit MSX2 title lore for "%s" from the MSX2 archive', async (query, expectedTitle, expectedMediaType, expectedImageTypeKey) => {
    seedIndex();
    const hardwareResolver = jest.fn(() => null);
    const arcadeMediaResolver = jest.fn(() => null);
    const groundedChat = jest.fn();

    const response = await request(createApp({
      searchMode: 'hybrid',
      hardwareResolver,
      arcadeMediaResolver,
      geminiChat: groundedChat,
    }))
      .post('/api/local/dewey/search')
      .set('x-scope', 'state')
      .send({ query })
      .expect(200);

    expect(hardwareResolver).toHaveBeenCalledWith(query);
    expect(arcadeMediaResolver).not.toHaveBeenCalled();
    expect(groundedChat).not.toHaveBeenCalled();
    expect(response.body.items[0]).toMatchObject({
      title: expectedTitle,
      platform: 'Microsoft MSX2',
      sourceType: 'local',
      isLocalArtwork: true,
      mediaTypeDisplayed: expectedMediaType,
      resolvedImageTypeKey: expectedImageTypeKey,
    });
    expect(response.body.diagnostic).toMatchObject({
      reason: 'platform_title_request',
    });
  });

  it.each([
    ['Space Manbow MSX2+', 'Space Manbow', 'Video - Snap', 'video snap'],
    ['Space Manbow Microsoft MSX2 Plus', 'Space Manbow', 'Video - Snap', 'video snap'],
    ['D.C. Connection MSX 2+', 'D.C. Connection', 'Video - Snap', 'video snap'],
    ['Gradius III Legends MSX2+ logo', 'Gradius III Legends', 'Clear Logo', 'clear logo'],
  ])('serves explicit MSX2+ title lore for "%s" from the MSX2+ archive', async (query, expectedTitle, expectedMediaType, expectedImageTypeKey) => {
    seedIndex();
    const hardwareResolver = jest.fn(() => null);
    const arcadeMediaResolver = jest.fn(() => null);
    const groundedChat = jest.fn();

    const response = await request(createApp({
      searchMode: 'hybrid',
      hardwareResolver,
      arcadeMediaResolver,
      geminiChat: groundedChat,
    }))
      .post('/api/local/dewey/search')
      .set('x-scope', 'state')
      .send({ query })
      .expect(200);

    expect(hardwareResolver).toHaveBeenCalledWith(query);
    expect(arcadeMediaResolver).not.toHaveBeenCalled();
    expect(groundedChat).not.toHaveBeenCalled();
    expect(response.body.items[0]).toMatchObject({
      title: expectedTitle,
      platform: 'Microsoft MSX2+',
      sourceType: 'local',
      isLocalArtwork: true,
      mediaTypeDisplayed: expectedMediaType,
      resolvedImageTypeKey: expectedImageTypeKey,
    });
    expect(response.body.diagnostic).toMatchObject({
      reason: 'platform_title_request',
    });
  });

  it.each([
    ['Shadow of the Beast Amiga', 'Shadow Of The Beast'],
    ['Lemmings Commodore Amiga', 'Lemmings'],
    ['Turrican II A500', 'Turrican 2'],
    ['Cannon Fodder Amiga', 'Cannon Fodder'],
  ])('serves explicit Amiga title lore for "%s" from compressed archive names', async (query, expectedTitle) => {
    seedIndex();
    const hardwareResolver = jest.fn(() => null);
    const arcadeMediaResolver = jest.fn(() => null);
    const groundedChat = jest.fn();

    const response = await request(createApp({
      searchMode: 'hybrid',
      hardwareResolver,
      arcadeMediaResolver,
      geminiChat: groundedChat,
    }))
      .post('/api/local/dewey/search')
      .set('x-scope', 'state')
      .send({ query })
      .expect(200);

    expect(hardwareResolver).toHaveBeenCalledWith(query);
    expect(arcadeMediaResolver).not.toHaveBeenCalled();
    expect(groundedChat).not.toHaveBeenCalled();
    expect(response.body.items[0]).toMatchObject({
      title: expectedTitle,
      platform: 'Commodore Amiga',
      sourceType: 'local',
      isLocalArtwork: true,
      mediaTypeDisplayed: 'Box - Front',
      resolvedImageTypeKey: 'box front',
    });
    expect(response.body.items[0].title).not.toMatch(/_v\d/i);
    expect(response.body.diagnostic).toMatchObject({
      reason: 'platform_title_request',
    });
  });

  it.each([
    ['Alien Breed 3D CD32', 'Alien Breed 3D'],
    ['Cannon Fodder Amiga CD32', 'Cannon Fodder'],
  ])('serves explicit CD32 title lore for "%s" from the Commodore Amiga CD32 archive', async (query, expectedTitle) => {
    seedIndex();
    const hardwareResolver = jest.fn(() => null);
    const arcadeMediaResolver = jest.fn(() => null);
    const groundedChat = jest.fn();

    const response = await request(createApp({
      searchMode: 'hybrid',
      hardwareResolver,
      arcadeMediaResolver,
      geminiChat: groundedChat,
    }))
      .post('/api/local/dewey/search')
      .set('x-scope', 'state')
      .send({ query })
      .expect(200);

    expect(hardwareResolver).toHaveBeenCalledWith(query);
    expect(arcadeMediaResolver).not.toHaveBeenCalled();
    expect(groundedChat).not.toHaveBeenCalled();
    expect(response.body.items[0]).toMatchObject({
      title: expectedTitle,
      platform: 'Commodore Amiga CD32',
      sourceType: 'local',
      isLocalArtwork: true,
      mediaTypeDisplayed: 'Box - Front',
      resolvedImageTypeKey: 'box front',
    });
    expect(response.body.items.some(item => item.platform === 'Commodore Amiga')).toBe(false);
    expect(response.body.diagnostic).toMatchObject({
      reason: 'platform_title_request',
    });
  });

  it.each([
    ['1000 Miglia DOS', '1000 Miglia'],
    ['11th Hour MS-DOS', 'The 11th Hour'],
    ['1000 Miglia MSDOS', '1000 Miglia'],
  ])('serves explicit MS-DOS title lore for "%s" from the Microsoft MS-DOS archive', async (query, expectedTitle) => {
    seedIndex();
    const hardwareResolver = jest.fn(() => null);
    const arcadeMediaResolver = jest.fn(() => null);
    const groundedChat = jest.fn();

    const response = await request(createApp({
      searchMode: 'hybrid',
      hardwareResolver,
      arcadeMediaResolver,
      geminiChat: groundedChat,
    }))
      .post('/api/local/dewey/search')
      .set('x-scope', 'state')
      .send({ query })
      .expect(200);

    expect(hardwareResolver).toHaveBeenCalledWith(query);
    expect(arcadeMediaResolver).not.toHaveBeenCalled();
    expect(groundedChat).not.toHaveBeenCalled();
    expect(response.body.items[0]).toMatchObject({
      title: expectedTitle,
      platform: 'Microsoft MS-DOS',
      sourceType: 'local',
      isLocalArtwork: true,
      mediaTypeDisplayed: 'Video Snap',
      resolvedImageTypeKey: 'video snap',
    });
    expect(response.body.diagnostic).toMatchObject({
      reason: 'platform_title_request',
    });
  });

  it.each([
    ['Metal Gear Solid PlayStation', 'Metal Gear Solid'],
    ['Tekken 3 PS1', 'Tekken 3'],
    ['Ridge Racer PSX', 'Ridge Racer'],
  ])('serves explicit PlayStation title lore for "%s" from local archive before Wright', async (query, expectedTitle) => {
    seedIndex();
    const hardwareResolver = jest.fn(() => null);
    const arcadeMediaResolver = jest.fn(() => null);
    const groundedChat = jest.fn();

    const response = await request(createApp({
      searchMode: 'hybrid',
      hardwareResolver,
      arcadeMediaResolver,
      geminiChat: groundedChat,
    }))
      .post('/api/local/dewey/search')
      .set('x-scope', 'state')
      .send({ query })
      .expect(200);

    expect(hardwareResolver).toHaveBeenCalledWith(query);
    expect(arcadeMediaResolver).not.toHaveBeenCalled();
    expect(groundedChat).not.toHaveBeenCalled();
    expect(response.body.items[0]).toMatchObject({
      title: expectedTitle,
      platform: 'Sony Playstation',
      sourceType: 'local',
      isLocalArtwork: true,
      mediaTypeDisplayed: 'Box - Front',
      resolvedImageTypeKey: 'box front',
    });
    expect(response.body.diagnostic).toMatchObject({
      reason: 'platform_title_request',
    });
  });

  it.each([
    ['Final Fantasy X PS2', 'Final Fantasy X'],
    ['God of War PlayStation 2', 'God of War'],
    ['Tekken Tag Tournament PS2', 'Tekken Tag Tournament'],
  ])('serves explicit PlayStation 2 title lore for "%s" from local archive before Wright', async (query, expectedTitle) => {
    seedIndex();
    const hardwareResolver = jest.fn(() => null);
    const arcadeMediaResolver = jest.fn(() => null);
    const groundedChat = jest.fn();

    const response = await request(createApp({
      searchMode: 'hybrid',
      hardwareResolver,
      arcadeMediaResolver,
      geminiChat: groundedChat,
    }))
      .post('/api/local/dewey/search')
      .set('x-scope', 'state')
      .send({ query })
      .expect(200);

    expect(hardwareResolver).toHaveBeenCalledWith(query);
    expect(arcadeMediaResolver).not.toHaveBeenCalled();
    expect(groundedChat).not.toHaveBeenCalled();
    expect(response.body.items[0]).toMatchObject({
      title: expectedTitle,
      platform: 'Sony Playstation 2',
      sourceType: 'local',
      isLocalArtwork: true,
      mediaTypeDisplayed: 'Box - Front',
      resolvedImageTypeKey: 'box front',
    });
    expect(response.body.diagnostic).toMatchObject({
      reason: 'platform_title_request',
    });
  });

  it.each([
    ['Batman Arkham Asylum PS3', 'Batman: Arkham Asylum'],
    ['Tell me about God of War III on PlayStation 3', 'God of War III'],
    ['Grand Theft Auto V Sony Playstation 3', 'Grand Theft Auto V'],
  ])('serves explicit PlayStation 3 title lore for "%s" from local archive before Wright', async (query, expectedTitle) => {
    seedIndex();
    const hardwareResolver = jest.fn(() => null);
    const arcadeMediaResolver = jest.fn(() => null);
    const groundedChat = jest.fn();

    const response = await request(createApp({
      searchMode: 'hybrid',
      hardwareResolver,
      arcadeMediaResolver,
      geminiChat: groundedChat,
    }))
      .post('/api/local/dewey/search')
      .set('x-scope', 'state')
      .send({ query })
      .expect(200);

    expect(hardwareResolver).toHaveBeenCalledWith(query);
    expect(arcadeMediaResolver).not.toHaveBeenCalled();
    expect(groundedChat).not.toHaveBeenCalled();
    expect(response.body.items[0]).toMatchObject({
      title: expectedTitle,
      platform: 'Sony Playstation 3',
      sourceType: 'local',
      isLocalArtwork: true,
      mediaTypeDisplayed: 'Box - Front',
      resolvedImageTypeKey: 'box front',
    });
    expect(response.body.diagnostic).toMatchObject({
      reason: 'platform_title_request',
    });
  });

  it.each([
    ['Tell me about Metroid Fusion for GBA', 'Metroid Fusion'],
    ['Show me Sonic Advance on Game Boy Advance', 'Sonic Advance'],
    ['Mario Kart: Super Circuit GBA', 'Mario Kart: Super Circuit'],
    ['Advance Wars GBA', 'Advance Wars'],
  ])('serves explicit GBA title lore for "%s" from local archive before Wright', async (query, expectedTitle) => {
    seedIndex();
    const hardwareResolver = jest.fn(() => null);
    const arcadeMediaResolver = jest.fn(() => null);
    const groundedChat = jest.fn();

    const response = await request(createApp({
      searchMode: 'hybrid',
      hardwareResolver,
      arcadeMediaResolver,
      geminiChat: groundedChat,
    }))
      .post('/api/local/dewey/search')
      .set('x-scope', 'state')
      .send({ query })
      .expect(200);

    expect(hardwareResolver).toHaveBeenCalledWith(query);
    expect(arcadeMediaResolver).not.toHaveBeenCalled();
    expect(groundedChat).not.toHaveBeenCalled();
    expect(response.body.items[0]).toMatchObject({
      title: expectedTitle,
      platform: 'Nintendo Game Boy Advance',
      sourceType: 'local',
      isLocalArtwork: true,
      mediaTypeDisplayed: 'Box - Front',
      resolvedImageTypeKey: 'box front',
    });
    expect(response.body.diagnostic).toMatchObject({
      reason: 'platform_title_request',
    });
  });

  it.each([
    ['Tell me about Tetris for Game Boy', 'Tetris'],
    ['Show me Super Mario Land GB', 'Super Mario Land'],
    ['Donkey Kong Game Boy', 'Donkey Kong'],
    ['Pac-Man Game Boy', 'Pac-Man'],
  ])('serves explicit Game Boy title lore for "%s" from local archive before Wright', async (query, expectedTitle) => {
    seedIndex();
    const hardwareResolver = jest.fn(() => null);
    const arcadeMediaResolver = jest.fn(() => null);
    const groundedChat = jest.fn();

    const response = await request(createApp({
      searchMode: 'hybrid',
      hardwareResolver,
      arcadeMediaResolver,
      geminiChat: groundedChat,
    }))
      .post('/api/local/dewey/search')
      .set('x-scope', 'state')
      .send({ query })
      .expect(200);

    expect(hardwareResolver).toHaveBeenCalledWith(query);
    expect(arcadeMediaResolver).not.toHaveBeenCalled();
    expect(groundedChat).not.toHaveBeenCalled();
    expect(response.body.items[0]).toMatchObject({
      title: expectedTitle,
      platform: 'Nintendo Game Boy',
      sourceType: 'local',
      isLocalArtwork: true,
      mediaTypeDisplayed: 'Box - Front',
      resolvedImageTypeKey: 'box front',
    });
    expect(response.body.diagnostic).toMatchObject({
      reason: 'platform_title_request',
    });
  });

  it.each([
    ['Pac-Man Atari 2600', 'Pac-Man'],
    ['Space Invaders 2600', 'Space Invaders'],
    ['Tell me about Adventure on Atari 2600', 'Adventure'],
    ['Asteroids Atari VCS', 'Asteroids'],
  ])('serves explicit Atari 2600 title lore for "%s" from local archive before Wright', async (query, expectedTitle) => {
    seedIndex();
    const hardwareResolver = jest.fn(() => null);
    const arcadeMediaResolver = jest.fn(() => null);
    const groundedChat = jest.fn();

    const response = await request(createApp({
      searchMode: 'hybrid',
      hardwareResolver,
      arcadeMediaResolver,
      geminiChat: groundedChat,
    }))
      .post('/api/local/dewey/search')
      .set('x-scope', 'state')
      .send({ query })
      .expect(200);

    expect(hardwareResolver).toHaveBeenCalledWith(query);
    expect(arcadeMediaResolver).not.toHaveBeenCalled();
    expect(groundedChat).not.toHaveBeenCalled();
    expect(response.body.items[0]).toMatchObject({
      title: expectedTitle,
      platform: 'Atari 2600',
      sourceType: 'local',
      isLocalArtwork: true,
      mediaTypeDisplayed: 'Box - Front',
      resolvedImageTypeKey: 'box front',
    });
    expect(response.body.diagnostic).toMatchObject({
      reason: 'platform_title_request',
    });
  });

  it.each([
    ['Galaga Atari 7800', 'Galaga'],
    ['Galaga 7800', 'Galaga'],
    ['Tell me about Food Fight on Atari 7800', 'Food Fight'],
  ])('serves explicit Atari 7800 title lore for "%s" from local archive before Wright', async (query, expectedTitle) => {
    seedIndex();
    const hardwareResolver = jest.fn(() => null);
    const arcadeMediaResolver = jest.fn(() => null);
    const groundedChat = jest.fn();

    const response = await request(createApp({
      searchMode: 'hybrid',
      hardwareResolver,
      arcadeMediaResolver,
      geminiChat: groundedChat,
    }))
      .post('/api/local/dewey/search')
      .set('x-scope', 'state')
      .send({ query })
      .expect(200);

    expect(hardwareResolver).toHaveBeenCalledWith(query);
    expect(arcadeMediaResolver).not.toHaveBeenCalled();
    expect(groundedChat).not.toHaveBeenCalled();
    expect(response.body.items[0]).toMatchObject({
      title: expectedTitle,
      platform: 'Atari 7800',
      sourceType: 'local',
      isLocalArtwork: true,
      mediaTypeDisplayed: 'Box - Front',
      resolvedImageTypeKey: 'box front',
    });
    expect(response.body.diagnostic).toMatchObject({
      reason: 'platform_title_request',
    });
  });

  it.each([
    ['California Games Atari Lynx', 'California Games'],
    ['California Games Lynx', 'California Games'],
    ['Tell me about Blue Lightning on Atari Lynx', 'Blue Lightning'],
  ])('serves explicit Atari Lynx title lore for "%s" from local archive before Wright', async (query, expectedTitle) => {
    seedIndex();
    const hardwareResolver = jest.fn(() => null);
    const arcadeMediaResolver = jest.fn(() => null);
    const groundedChat = jest.fn();

    const response = await request(createApp({
      searchMode: 'hybrid',
      hardwareResolver,
      arcadeMediaResolver,
      geminiChat: groundedChat,
    }))
      .post('/api/local/dewey/search')
      .set('x-scope', 'state')
      .send({ query })
      .expect(200);

    expect(hardwareResolver).toHaveBeenCalledWith(query);
    expect(arcadeMediaResolver).not.toHaveBeenCalled();
    expect(groundedChat).not.toHaveBeenCalled();
    expect(response.body.items[0]).toMatchObject({
      title: expectedTitle,
      platform: 'Atari Lynx',
      sourceType: 'local',
      isLocalArtwork: true,
      mediaTypeDisplayed: 'Box - Front',
      resolvedImageTypeKey: 'box front',
    });
    expect(response.body.diagnostic).toMatchObject({
      reason: 'platform_title_request',
    });
  });

  it('returns concrete NES archive misses before Wright can invent a web card', async () => {
    const hardwareResolver = jest.fn(() => null);
    const arcadeMediaResolver = jest.fn(() => null);
    const groundedChat = jest.fn();
    const archiveSearch = jest.fn(async query => ({
      items: [],
      diagnostic: {
        reason: 'miss',
        query,
        subject: 'gimmick',
      },
    }));

    const response = await request(createApp({
      searchMode: 'hybrid',
      hardwareResolver,
      arcadeMediaResolver,
      geminiChat: groundedChat,
      archiveSearch,
    }))
      .post('/api/local/dewey/search')
      .set('x-scope', 'state')
      .send({ query: 'NES Gimmick' })
      .expect(200);

    expect(hardwareResolver).toHaveBeenCalledWith('NES Gimmick');
    expect(archiveSearch).toHaveBeenCalledWith('NES Gimmick', expect.any(Object));
    expect(arcadeMediaResolver).not.toHaveBeenCalled();
    expect(groundedChat).not.toHaveBeenCalled();
    expect(response.body.items).toEqual([]);
    expect(response.body.diagnostic).toMatchObject({
      reason: 'miss',
      subject: 'gimmick',
    });
  });

  it('returns concrete SNES archive misses before Wright can invent a web card', async () => {
    const hardwareResolver = jest.fn(() => null);
    const arcadeMediaResolver = jest.fn(() => null);
    const groundedChat = jest.fn();
    const archiveSearch = jest.fn(async query => ({
      items: [],
      diagnostic: {
        reason: 'miss',
        query,
        subject: 'gimmick',
      },
    }));

    const response = await request(createApp({
      searchMode: 'hybrid',
      hardwareResolver,
      arcadeMediaResolver,
      geminiChat: groundedChat,
      archiveSearch,
    }))
      .post('/api/local/dewey/search')
      .set('x-scope', 'state')
      .send({ query: 'SNES Gimmick' })
      .expect(200);

    expect(hardwareResolver).toHaveBeenCalledWith('SNES Gimmick');
    expect(archiveSearch).toHaveBeenCalledWith('SNES Gimmick', expect.any(Object));
    expect(arcadeMediaResolver).not.toHaveBeenCalled();
    expect(groundedChat).not.toHaveBeenCalled();
    expect(response.body.items).toEqual([]);
    expect(response.body.diagnostic).toMatchObject({
      reason: 'miss',
      subject: 'gimmick',
    });
  });

  it('returns concrete Genesis archive misses before Wright can invent a web card', async () => {
    const hardwareResolver = jest.fn(() => null);
    const arcadeMediaResolver = jest.fn(() => null);
    const groundedChat = jest.fn();
    const archiveSearch = jest.fn(async query => ({
      items: [],
      diagnostic: {
        reason: 'miss',
        query,
        subject: 'gimmick',
      },
    }));

    const response = await request(createApp({
      searchMode: 'hybrid',
      hardwareResolver,
      arcadeMediaResolver,
      geminiChat: groundedChat,
      archiveSearch,
    }))
      .post('/api/local/dewey/search')
      .set('x-scope', 'state')
      .send({ query: 'Genesis Gimmick' })
      .expect(200);

    expect(hardwareResolver).toHaveBeenCalledWith('Genesis Gimmick');
    expect(archiveSearch).toHaveBeenCalledWith('Genesis Gimmick', expect.any(Object));
    expect(arcadeMediaResolver).not.toHaveBeenCalled();
    expect(groundedChat).not.toHaveBeenCalled();
    expect(response.body.items).toEqual([]);
    expect(response.body.diagnostic).toMatchObject({
      reason: 'miss',
      subject: 'gimmick',
    });
  });

  it('returns concrete Dreamcast archive misses before Wright can invent a web card', async () => {
    const hardwareResolver = jest.fn(() => null);
    const arcadeMediaResolver = jest.fn(() => null);
    const groundedChat = jest.fn();
    const archiveSearch = jest.fn(async query => ({
      items: [],
      diagnostic: {
        reason: 'miss',
        query,
        subject: 'gimmick',
      },
    }));

    const response = await request(createApp({
      searchMode: 'hybrid',
      hardwareResolver,
      arcadeMediaResolver,
      geminiChat: groundedChat,
      archiveSearch,
    }))
      .post('/api/local/dewey/search')
      .set('x-scope', 'state')
      .send({ query: 'Dreamcast Gimmick' })
      .expect(200);

    expect(hardwareResolver).toHaveBeenCalledWith('Dreamcast Gimmick');
    expect(archiveSearch).toHaveBeenCalledWith('Dreamcast Gimmick', expect.any(Object));
    expect(arcadeMediaResolver).not.toHaveBeenCalled();
    expect(groundedChat).not.toHaveBeenCalled();
    expect(response.body.items).toEqual([]);
    expect(response.body.diagnostic).toMatchObject({
      reason: 'miss',
      subject: 'gimmick',
    });
  });

  it('returns concrete GameCube archive misses before Wright can invent a web card', async () => {
    const hardwareResolver = jest.fn(() => null);
    const arcadeMediaResolver = jest.fn(() => null);
    const groundedChat = jest.fn();
    const archiveSearch = jest.fn(async query => ({
      items: [],
      diagnostic: {
        reason: 'miss',
        query,
        subject: 'gimmick',
      },
    }));

    const response = await request(createApp({
      searchMode: 'hybrid',
      hardwareResolver,
      arcadeMediaResolver,
      geminiChat: groundedChat,
      archiveSearch,
    }))
      .post('/api/local/dewey/search')
      .set('x-scope', 'state')
      .send({ query: 'GameCube Gimmick' })
      .expect(200);

    expect(hardwareResolver).toHaveBeenCalledWith('GameCube Gimmick');
    expect(archiveSearch).toHaveBeenCalledWith('GameCube Gimmick', expect.any(Object));
    expect(arcadeMediaResolver).not.toHaveBeenCalled();
    expect(groundedChat).not.toHaveBeenCalled();
    expect(response.body.items).toEqual([]);
    expect(response.body.diagnostic).toMatchObject({
      reason: 'miss',
      subject: 'gimmick',
    });
  });

  it('returns concrete Atari 2600 archive misses before Wright can invent a web card', async () => {
    const hardwareResolver = jest.fn(() => null);
    const arcadeMediaResolver = jest.fn(() => null);
    const groundedChat = jest.fn();
    const archiveSearch = jest.fn(async query => ({
      items: [],
      diagnostic: {
        reason: 'miss',
        query,
        subject: 'gimmick',
      },
    }));

    const response = await request(createApp({
      searchMode: 'hybrid',
      hardwareResolver,
      arcadeMediaResolver,
      geminiChat: groundedChat,
      archiveSearch,
    }))
      .post('/api/local/dewey/search')
      .set('x-scope', 'state')
      .send({ query: 'Atari 2600 Gimmick' })
      .expect(200);

    expect(hardwareResolver).toHaveBeenCalledWith('Atari 2600 Gimmick');
    expect(archiveSearch).toHaveBeenCalledWith('Atari 2600 Gimmick', expect.any(Object));
    expect(arcadeMediaResolver).not.toHaveBeenCalled();
    expect(groundedChat).not.toHaveBeenCalled();
    expect(response.body.items).toEqual([]);
    expect(response.body.diagnostic).toMatchObject({
      reason: 'miss',
      subject: 'gimmick',
    });
  });

  it('returns concrete Atari 7800 archive misses before Wright can invent a web card', async () => {
    const hardwareResolver = jest.fn(() => null);
    const arcadeMediaResolver = jest.fn(() => null);
    const groundedChat = jest.fn();
    const archiveSearch = jest.fn(async query => ({
      items: [],
      diagnostic: {
        reason: 'miss',
        query,
        subject: 'gimmick',
      },
    }));

    const response = await request(createApp({
      searchMode: 'hybrid',
      hardwareResolver,
      arcadeMediaResolver,
      geminiChat: groundedChat,
      archiveSearch,
    }))
      .post('/api/local/dewey/search')
      .set('x-scope', 'state')
      .send({ query: 'Atari 7800 Gimmick' })
      .expect(200);

    expect(hardwareResolver).toHaveBeenCalledWith('Atari 7800 Gimmick');
    expect(archiveSearch).toHaveBeenCalledWith('Atari 7800 Gimmick', expect.any(Object));
    expect(arcadeMediaResolver).not.toHaveBeenCalled();
    expect(groundedChat).not.toHaveBeenCalled();
    expect(response.body.items).toEqual([]);
    expect(response.body.diagnostic).toMatchObject({
      reason: 'miss',
      subject: 'gimmick',
    });
  });

  it('returns concrete Atari Lynx archive misses before Wright can invent a web card', async () => {
    const hardwareResolver = jest.fn(() => null);
    const arcadeMediaResolver = jest.fn(() => null);
    const groundedChat = jest.fn();
    const archiveSearch = jest.fn(async query => ({
      items: [],
      diagnostic: {
        reason: 'miss',
        query,
        subject: 'gimmick',
      },
    }));

    const response = await request(createApp({
      searchMode: 'hybrid',
      hardwareResolver,
      arcadeMediaResolver,
      geminiChat: groundedChat,
      archiveSearch,
    }))
      .post('/api/local/dewey/search')
      .set('x-scope', 'state')
      .send({ query: 'Atari Lynx Gimmick' })
      .expect(200);

    expect(hardwareResolver).toHaveBeenCalledWith('Atari Lynx Gimmick');
    expect(archiveSearch).toHaveBeenCalledWith('Atari Lynx Gimmick', expect.any(Object));
    expect(arcadeMediaResolver).not.toHaveBeenCalled();
    expect(groundedChat).not.toHaveBeenCalled();
    expect(response.body.items).toEqual([]);
    expect(response.body.diagnostic).toMatchObject({
      reason: 'miss',
      subject: 'gimmick',
    });
  });

  it('returns concrete GBA archive misses before Wright can invent a web card', async () => {
    const hardwareResolver = jest.fn(() => null);
    const arcadeMediaResolver = jest.fn(() => null);
    const groundedChat = jest.fn();
    const archiveSearch = jest.fn(async query => ({
      items: [],
      diagnostic: {
        reason: 'miss',
        query,
        subject: 'gimmick',
      },
    }));

    const response = await request(createApp({
      searchMode: 'hybrid',
      hardwareResolver,
      arcadeMediaResolver,
      geminiChat: groundedChat,
      archiveSearch,
    }))
      .post('/api/local/dewey/search')
      .set('x-scope', 'state')
      .send({ query: 'GBA Gimmick' })
      .expect(200);

    expect(hardwareResolver).toHaveBeenCalledWith('GBA Gimmick');
    expect(archiveSearch).toHaveBeenCalledWith('GBA Gimmick', expect.any(Object));
    expect(arcadeMediaResolver).not.toHaveBeenCalled();
    expect(groundedChat).not.toHaveBeenCalled();
    expect(response.body.items).toEqual([]);
    expect(response.body.diagnostic).toMatchObject({
      reason: 'miss',
      subject: 'gimmick',
    });
  });

  it('honors forced Wright routing without touching hardware or arcade media resolvers', async () => {
    const hardwareResolver = jest.fn(() => {
      throw new Error('hardware resolver should not run for forced Wright routing');
    });
    const arcadeMediaResolver = jest.fn(() => {
      throw new Error('arcade media resolver should not run for forced Wright routing');
    });
    const groundedChat = jest.fn(async () => ({
      message: {
        role: 'assistant',
        content: JSON.stringify({
          items: [{
            title: 'Primal Rage home versions',
            description: 'Primal Rage had home ports after the arcade release, with each version adjusted for its console hardware.',
            year: '1995',
            publisher: 'Time Warner Interactive',
            developer: 'Atari Games',
            genre: 'Fighting',
            platform: 'Super Nintendo Entertainment System',
            sourceUrl: 'https://en.wikipedia.org/wiki/Primal_Rage',
          }],
          sources: [{ title: 'Primal Rage', url: 'https://en.wikipedia.org/wiki/Primal_Rage' }],
        }),
      },
      grounding_metadata: null,
    }));

    const response = await request(createApp({
      searchMode: 'hybrid',
      hardwareResolver,
      arcadeMediaResolver,
      geminiChat: groundedChat,
    }))
      .post('/api/local/dewey/search')
      .set('x-scope', 'state')
      .send({ query: 'Primal Rage SNES version', route: 'wright' })
      .expect(200);

    expect(hardwareResolver).not.toHaveBeenCalled();
    expect(arcadeMediaResolver).not.toHaveBeenCalled();
    expect(groundedChat).toHaveBeenCalledTimes(1);
    expect(groundedChat.mock.calls[0][0].system).toContain('You are Wright');
    expect(response.body.items[0]).toMatchObject({
      title: 'Primal Rage home versions',
      source: 'web-grounded',
      sourceType: 'web',
      sourceUrl: 'https://en.wikipedia.org/wiki/Primal_Rage',
    });
    expect(response.body.diagnostic).toMatchObject({
      reason: 'wright_forced',
      persona: 'wright',
      sourceType: 'web',
      bypassed_local_media: true,
    });
  });

  it('scans related arcade titles locally without touching hardware, arcade media, or Wright', async () => {
    const text = 'Run and Gun often gets compared with NBA Jam, then Galaga comes up as an older reference.';
    const hardwareResolver = jest.fn(() => {
      throw new Error('hardware resolver should not run for related title scanning');
    });
    const arcadeMediaResolver = jest.fn(() => {
      throw new Error('arcade media resolver should not run for related title scanning');
    });
    const arcadeTitleScanner = jest.fn(() => ['NBA Jam', 'Galaga']);
    const groundedChat = jest.fn();

    const response = await request(createApp({
      searchMode: 'hybrid',
      hardwareResolver,
      arcadeMediaResolver,
      arcadeTitleScanner,
      geminiChat: groundedChat,
    }))
      .post('/api/local/dewey/search')
      .set('x-scope', 'state')
      .send({
        mode: 'related_arcade_titles',
        text,
        excludeTitle: 'Run and Gun',
        limit: 5,
      })
      .expect(200);

    expect(arcadeTitleScanner).toHaveBeenCalledWith(text, 'Run and Gun', 5);
    expect(hardwareResolver).not.toHaveBeenCalled();
    expect(arcadeMediaResolver).not.toHaveBeenCalled();
    expect(groundedChat).not.toHaveBeenCalled();
    expect(response.body).toMatchObject({
      status: 'ok',
      items: [],
      relatedTitles: ['NBA Jam', 'Galaga'],
      diagnostic: {
        reason: 'related_arcade_title_scan',
        persona: 'dewey',
        sourceType: 'local',
        items: 2,
        excludedTitle: 'Run and Gun',
      },
    });
  });

  it('fails related arcade title scans visibly when the LaunchBox index is not ready', async () => {
    const indexError = new Error('LaunchBox index is warming up');
    indexError.code = 'launchbox_index_not_ready';
    indexError.status = 503;
    indexError.details = { ready: false };
    const arcadeTitleScanner = jest.fn(() => {
      throw indexError;
    });
    const groundedChat = jest.fn();

    const response = await request(createApp({
      searchMode: 'hybrid',
      arcadeTitleScanner,
      geminiChat: groundedChat,
    }))
      .post('/api/local/dewey/search')
      .set('x-scope', 'state')
      .send({
        mode: 'related_arcade_titles',
        text: 'NBA Jam gets mentioned here.',
        excludeTitle: 'Run and Gun',
      })
      .expect(503);

    expect(groundedChat).not.toHaveBeenCalled();
    expect(response.body).toMatchObject({
      status: 'unavailable',
      items: [],
      relatedTitles: [],
      error: 'launchbox_index_not_ready',
      diagnostic: {
        reason: 'index_not_ready',
        persona: 'dewey',
        sourceType: 'local',
        details: { ready: false },
      },
    });
  });

  it('keeps trusted grounded source URLs on items and source lists', async () => {
    const hardwareResolver = jest.fn(() => null);
    const arcadeMediaResolver = jest.fn(() => null);
    const groundedChat = jest.fn(async () => ({
      message: {
        role: 'assistant',
        content: JSON.stringify({
          items: [{
            title: 'Pac-Man',
            description: 'Pac-Man is a classic arcade maze game from Namco.',
            sourceUrl: 'https://en.wikipedia.org/wiki/Pac-Man',
          }],
          sources: [{ title: 'Pac-Man source', url: 'https://en.wikipedia.org/wiki/Pac-Man' }],
        }),
      },
      grounding_metadata: {
        grounding_chunks: [{ web: { title: 'MobyGames Pac-Man', uri: 'https://www.mobygames.com/game/1081/pac-man/' } }],
      },
    }));

    const response = await request(createApp({
      searchMode: 'hybrid',
      hardwareResolver,
      arcadeMediaResolver,
      geminiChat: groundedChat,
    }))
      .post('/api/local/dewey/search')
      .set('x-scope', 'state')
      .send({ query: 'Tell me about Pac-Man' })
      .expect(200);

    expect(response.body.items[0].sourceUrl).toBe('https://en.wikipedia.org/wiki/Pac-Man');
    expect(response.body.sources).toEqual([
      { title: 'Pac-Man source', url: 'https://en.wikipedia.org/wiki/Pac-Man' },
      { title: 'MobyGames Pac-Man', url: 'https://www.mobygames.com/game/1081/pac-man/' },
    ]);
    expect(response.body.items[0].sources).toEqual(response.body.sources);
  });

  it('strips untrusted grounded source URLs without dropping the answer item', async () => {
    const hardwareResolver = jest.fn(() => null);
    const arcadeMediaResolver = jest.fn(() => null);
    const groundedChat = jest.fn(async () => ({
      message: {
        role: 'assistant',
        content: JSON.stringify({
          items: [{
            title: 'Sketchy Cabinet Fact',
            description: 'This answer should remain visible, but its citation should be removed.',
            sourceUrl: 'https://example-sketchy-site.com/arcade',
          }],
          sources: [{ title: 'Sketchy source', url: 'https://example-sketchy-site.com/arcade' }],
        }),
      },
      grounding_metadata: {
        grounding_chunks: [{ web: { title: 'Sketchy duplicate', uri: 'https://example-sketchy-site.com/arcade' } }],
      },
    }));

    const response = await request(createApp({
      searchMode: 'hybrid',
      hardwareResolver,
      arcadeMediaResolver,
      geminiChat: groundedChat,
    }))
      .post('/api/local/dewey/search')
      .set('x-scope', 'state')
      .send({ query: 'Tell me a sketchy cabinet fact' })
      .expect(200);

    expect(response.body.items[0]).toMatchObject({
      title: 'Sketchy Cabinet Fact',
      source: 'web-grounded',
      sourceType: 'web',
      sourceUrl: '',
    });
    expect(response.body.sources).toEqual([]);
    expect(response.body.items[0].sources).toEqual([]);
  });

  it('falls back to the V2 archive when grounded Gemini fails in hybrid mode', async () => {
    seedIndex();
    const hardwareResolver = jest.fn(() => null);
    const arcadeMediaResolver = jest.fn(() => null);
    const groundedChat = jest.fn(async () => {
      throw new Error('quota exhausted');
    });

    const response = await request(createApp({
      searchMode: 'hybrid',
      hardwareResolver,
      arcadeMediaResolver,
      geminiChat: groundedChat,
    }))
      .post('/api/local/dewey/search')
      .set('x-scope', 'state')
      .send({ query: 'Zelda' })
      .expect(200);

    expect(groundedChat).toHaveBeenCalledTimes(1);
    expect(response.body.items[0]).toMatchObject({
      title: 'The Legend of Zelda',
      platform: 'Nintendo Entertainment System',
      sourceType: 'local',
    });
    expect(response.body.diagnostic.cloud_fallback).toBe(true);
    expect(response.body.diagnostic.cloud_error.message).toBe('quota exhausted');
  });

  it('skips hybrid hardware and cloud paths when forced to V2 mode', async () => {
    seedIndex();
    const hardwareResolver = jest.fn(() => {
      throw new Error('hardware resolver should not be called in v2 mode');
    });
    const groundedChat = jest.fn();

    const response = await request(createApp({ searchMode: 'v2', hardwareResolver, geminiChat: groundedChat }))
      .post('/api/local/dewey/search')
      .set('x-scope', 'state')
      .send({ query: 'Zelda' })
      .expect(200);

    expect(hardwareResolver).not.toHaveBeenCalled();
    expect(groundedChat).not.toHaveBeenCalled();
    expect(response.body.items[0]).toMatchObject({
      title: 'The Legend of Zelda',
      platform: 'Nintendo Entertainment System',
    });
  });

  it('builds the sqlite cache from the art index and resolves FTS candidates', async () => {
    seedIndex();

    const response = await request(createApp())
      .post('/api/local/dewey/search')
      .set('x-scope', 'state')
      .send({ query: 'Sega Genesis Sonic the Hedgehog' })
      .expect(200);

    expect(fs.existsSync(cachePath)).toBe(true);
    expect(response.body.items).toHaveLength(1);
    expect(response.body.items[0]).toMatchObject({
      title: 'Sonic the Hedgehog',
      platform: 'Sega Genesis',
      sourceType: 'local',
      isLocalArtwork: true,
      mediaTypeDisplayed: 'Box - Front',
      resolvedImageTypeKey: 'box front',
    });
    expect(response.body.items[0].image).toContain('/api/launchbox/image/Sega%20Genesis/Box%20-%20Front/');
  });

  it('keeps the legacy compatibility alias on the same resolver', async () => {
    seedIndex();

    const response = await request(createApp({ local: false }))
      .post('/api/dewey/search')
      .send({ query: 'Zelda' })
      .expect(200);

    expect(response.body.items[0]).toMatchObject({
      title: 'The Legend of Zelda',
      platform: 'Nintendo Entertainment System',
    });
  });

  it('maps bare iconic titles to their most famous local version', async () => {
    seedIndex();
    const app = createApp();

    const mario = await request(app)
      .post('/api/local/dewey/search')
      .set('x-scope', 'state')
      .send({ query: 'Show me pictures of Mario, please' })
      .expect(200);
    const pacman = await request(app)
      .post('/api/local/dewey/search')
      .set('x-scope', 'state')
      .send({ query: 'Pac-Man' })
      .expect(200);
    const zelda = await request(app)
      .post('/api/local/dewey/search')
      .set('x-scope', 'state')
      .send({ query: 'Zelda' })
      .expect(200);

    expect(mario.body.items[0]).toMatchObject({ title: 'Super Mario Bros.', platform: 'Nintendo Entertainment System' });
    expect(pacman.body.items[0]).toMatchObject({ title: 'Pac Man', platform: 'Arcade' });
    expect(zelda.body.items[0]).toMatchObject({ title: 'The Legend of Zelda', platform: 'Nintendo Entertainment System' });
  });

  it('resolves wrapped lore questions before using local archive fallback', async () => {
    seedIndex();

    const response = await request(createApp())
      .post('/api/local/dewey/search')
      .set('x-scope', 'state')
      .send({ query: 'Tell me about Zelda' })
      .expect(200);

    expect(response.body.items[0]).toMatchObject({
      title: 'The Legend of Zelda',
      platform: 'Nintendo Entertainment System',
      sourceType: 'local',
    });
    expect(response.body.diagnostic.reason).toBe('iconic_alias');
  });

  it('lets explicit NES wording override the Pac-Man arcade iconic alias', async () => {
    seedIndex();
    const app = createApp();

    for (const query of ['Pacman NES', 'Pac-Man NES']) {
      const response = await request(app)
        .post('/api/local/dewey/search')
        .set('x-scope', 'state')
        .send({ query })
        .expect(200);

      expect(response.body.items[0]).toMatchObject({
        title: 'Pac-Man',
        platform: 'Nintendo Entertainment System',
        sourceType: 'local',
      });
      expect(response.body.diagnostic.reason).toBe('platform_title_request');
    }
  });

  it('returns explicit SNES title requests from the local archive', async () => {
    seedIndex();
    const app = createApp();

    for (const [query, title] of [
      ['Super Mario World SNES', 'Super Mario World'],
      ['Tell me about Super Mario World on Super Nintendo', 'Super Mario World'],
      ['Show me Super Metroid SNES', 'Super Metroid'],
    ]) {
      const response = await request(app)
        .post('/api/local/dewey/search')
        .set('x-scope', 'state')
        .send({ query })
        .expect(200);

      expect(response.body.items[0]).toMatchObject({
        title,
        platform: 'Super Nintendo Entertainment System',
        sourceType: 'local',
        mediaTypeDisplayed: 'Box - Front',
      });
      expect(response.body.diagnostic.reason).toBe('platform_title_request');
    }
  });

  it('resolves cabinet wording to the iconic local arcade title', async () => {
    seedIndex();

    const response = await request(createApp())
      .post('/api/local/dewey/search')
      .set('x-scope', 'state')
      .send({ query: 'Show me the Pac-Man cabinet' })
      .expect(200);

    expect(response.body.items[0]).toMatchObject({
      title: 'Pac Man',
      platform: 'Arcade',
      sourceType: 'local',
      mediaTypeDisplayed: 'Arcade - Cabinet',
      resolvedImageTypeKey: 'arcade cabinet',
    });
    expect(response.body.items[0].image).toContain('/api/launchbox/image/Arcade/Arcade%20-%20Cabinet/');
    expect(response.body.diagnostic.reason).toBe('iconic_alias');
  });

  it('uses rich image buckets from the generated art index shape', async () => {
    fs.mkdirSync(path.dirname(sourcePath), { recursive: true });
    fs.writeFileSync(sourcePath, JSON.stringify({
      games: {
        'pac-man|arcade': {
          title: 'Pac-Man',
          platform: 'Arcade',
          images: {
            cabinet: [{
              path: 'Arcade/Arcade - Cabinet/Pac-Man-01.png',
              media_type: 'Arcade - Cabinet',
            }],
          },
        },
      },
    }, null, 2), 'utf8');

    const response = await request(createApp())
      .post('/api/local/dewey/search')
      .set('x-scope', 'state')
      .send({ query: 'Pac-Man cabinet' })
      .expect(200);

    expect(response.body.items[0]).toMatchObject({
      title: 'Pac-Man',
      platform: 'Arcade',
      mediaTypeDisplayed: 'Arcade - Cabinet',
      resolvedImageTypeKey: 'arcade cabinet',
    });
    expect(response.body.items[0].image).toContain('/api/launchbox/image/Arcade/Arcade%20-%20Cabinet/Pac-Man-01.png');
  });

  it('matches Game Boy Color aliases without relying on compact substring platform detection', async () => {
    seedIndex();
    const app = createApp();

    for (const query of [
      'nintendo game boy color Pokemon Crystal',
      'gbc Pokemon Crystal',
      'game boy color Pokemon Crystal',
      'gameboy color Pokemon Crystal',
      'gameboycolor Pokemon Crystal',
    ]) {
      const response = await request(app)
        .post('/api/local/dewey/search')
        .set('x-scope', 'state')
        .send({ query })
        .expect(200);

      expect(response.body.items[0]).toMatchObject({
        title: 'Pokemon Crystal',
        platform: 'Nintendo Game Boy Color',
      });
    }
  });

  it.each([
    ['Pokemon Crystal GBC', 'Pokemon Crystal', 'Box - Front', 'box front'],
    ['Super Mario Bros Deluxe GBC video', 'Super Mario Bros. Deluxe', 'Video - Snap', 'video snap'],
    ['Tetris DX Game Boy Color title screen', 'Tetris DX', 'Screenshot - Game Title', 'screenshot game title'],
    ['Zelda Oracle of Ages Game Boy Color gameplay screenshot', 'The Legend of Zelda - Oracle of Ages', 'Screenshot - Gameplay', 'screenshot gameplay'],
  ])('serves explicit Game Boy Color archive media for "%s"', async (query, expectedTitle, expectedMediaType, expectedImageTypeKey) => {
    seedIndex();

    const response = await request(createApp())
      .post('/api/local/dewey/search')
      .set('x-scope', 'state')
      .send({ query })
      .expect(200);

    expect(response.body.items[0]).toMatchObject({
      title: expectedTitle,
      platform: 'Nintendo Game Boy Color',
      mediaTypeDisplayed: expectedMediaType,
      resolvedImageTypeKey: expectedImageTypeKey,
    });
  });

  it.each([
    'Pokemon Crystal Nintendo',
    'Pokemon Crystal handheld',
    'Pokemon Crystal color',
    '1942 Game Boy',
    '1942 GB',
    '1942 Game Boy Advance',
    '1942 GBA',
  ])('does not treat "%s" as a Game Boy Color title lock', async (query) => {
    seedIndex();

    const response = await request(createApp())
      .post('/api/local/dewey/search')
      .set('x-scope', 'state')
      .send({ query })
      .expect(200);

    expect(response.body.items.some(item => item.platform === 'Nintendo Game Boy Color')).toBe(false);
    expect(response.body.diagnostic?.requested_platform).not.toBe('Nintendo Game Boy Color');
  });

  it('does not treat platform aliases as substrings inside unrelated words', async () => {
    seedIndex();

    const response = await request(createApp())
      .post('/api/local/dewey/search')
      .set('x-scope', 'state')
      .send({ query: 'business' })
      .expect(200);

    expect(response.body.items).toEqual([]);
    expect(response.body.diagnostic).toMatchObject({
      reason: 'miss',
      query: 'business',
    });
    expect(response.body.diagnostic.requested_platform).toBeUndefined();
  });

  it('flags filler-only media asks without attaching a card', async () => {
    seedIndex();

    const response = await request(createApp())
      .post('/api/local/dewey/search')
      .set('x-scope', 'state')
      .send({ query: 'Some of the pictures of, uh...' })
      .expect(200);

    expect(response.body.items).toEqual([]);
    expect(response.body.diagnostic).toMatchObject({
      reason: 'titleless_media_request',
    });
  });

  it('flags multi-subject requests instead of guessing one title', async () => {
    seedIndex();

    const response = await request(createApp())
      .post('/api/local/dewey/search')
      .set('x-scope', 'state')
      .send({ query: 'Show me pictures of Pac-Man and E.T.' })
      .expect(200);

    expect(response.body.items).toEqual([]);
    expect(response.body.diagnostic).toMatchObject({
      reason: 'multi_subject',
      disambiguation_needed: true,
    });
  });

  it('asks for platform clarification when a platform-neutral exact title has multiple archive platforms', async () => {
    seedIndex();

    const response = await request(createApp())
      .post('/api/local/dewey/search')
      .set('x-scope', 'state')
      .send({ query: 'Double Dragon' })
      .expect(200);

    expect(response.body.items).toEqual([]);
    expect(response.body.diagnostic).toMatchObject({
      reason: 'platform_disambiguation',
      disambiguation_needed: true,
      subject: 'double dragon',
    });
    expect(response.body.platforms_available).toEqual(['Arcade', 'Atari Lynx', 'Nintendo Entertainment System']);
  });

  it('resolves an explicit valid platform when a title exists on multiple archive platforms', async () => {
    seedIndex();

    const response = await request(createApp())
      .post('/api/local/dewey/search')
      .set('x-scope', 'state')
      .send({ query: 'NES Double Dragon' })
      .expect(200);

    expect(response.body.items[0]).toMatchObject({
      title: 'Double Dragon',
      platform: 'Nintendo Entertainment System',
    });
  });

  it('does not auto-select an arcade title when Genesis is the requested platform', async () => {
    seedIndex();

    const response = await request(createApp())
      .post('/api/local/dewey/search')
      .set('x-scope', 'state')
      .send({ query: 'Sega Genesis Street Fighter' })
      .expect(200);

    expect(response.body.items).toEqual([]);
    expect(response.body.diagnostic).toMatchObject({
      reason: 'platform_mismatch',
      requested_platform: 'Sega Genesis',
    });
    expect(response.body.diagnostic.reason).not.toBe('single_platform_auto_select');
    expect(response.body.platforms_available).toEqual(['Arcade']);
  });

  it('does not auto-select an arcade title when Dreamcast is the requested platform', async () => {
    seedIndex();

    const response = await request(createApp())
      .post('/api/local/dewey/search')
      .set('x-scope', 'state')
      .send({ query: 'Street Fighter Dreamcast' })
      .expect(200);

    expect(response.body.items).toEqual([]);
    expect(response.body.diagnostic).toMatchObject({
      reason: 'platform_mismatch',
      requested_platform: 'Sega Dreamcast',
    });
    expect(response.body.diagnostic.reason).not.toBe('single_platform_auto_select');
    expect(response.body.platforms_available).toEqual(['Arcade']);
  });

  it('does not auto-select an arcade title when GameCube is the requested platform', async () => {
    seedIndex();

    const response = await request(createApp())
      .post('/api/local/dewey/search')
      .set('x-scope', 'state')
      .send({ query: 'Street Fighter GameCube' })
      .expect(200);

    expect(response.body.items).toEqual([]);
    expect(response.body.diagnostic).toMatchObject({
      reason: 'platform_mismatch',
      requested_platform: 'Nintendo GameCube',
    });
    expect(response.body.diagnostic.reason).not.toBe('single_platform_auto_select');
    expect(response.body.platforms_available).toEqual(['Arcade']);
  });

  it('does not treat bare GC as a GameCube title lock', async () => {
    seedIndex();

    const response = await request(createApp())
      .post('/api/local/dewey/search')
      .set('x-scope', 'state')
      .send({ query: 'GC Metroid Prime' })
      .expect(200);

    expect(response.body.items.some(item => item.platform === 'Nintendo GameCube')).toBe(false);
    expect(response.body.diagnostic?.requested_platform).not.toBe('Nintendo GameCube');
    expect(response.body.diagnostic?.reason).not.toBe('platform_title_request');
  });

  it('does not auto-select an arcade title when Nintendo 64 is the requested platform', async () => {
    seedIndex();

    const response = await request(createApp())
      .post('/api/local/dewey/search')
      .set('x-scope', 'state')
      .send({ query: 'Street Fighter N64' })
      .expect(200);

    expect(response.body.items).toEqual([]);
    expect(response.body.diagnostic).toMatchObject({
      reason: 'platform_mismatch',
      requested_platform: 'Nintendo 64',
    });
    expect(response.body.diagnostic.reason).not.toBe('single_platform_auto_select');
    expect(response.body.platforms_available).toEqual(['Arcade']);
  });

  it.each(['GoldenEye Nintendo', 'GoldenEye Nintendo 64 DD', 'GoldenEye N64DD', 'GoldenEye N64 DD', 'GoldenEye 64DD', 'GoldenEye DD'])(
    'does not treat "%s" as a base Nintendo 64 title lock',
    async (query) => {
      seedIndex();

      const response = await request(createApp())
        .post('/api/local/dewey/search')
        .set('x-scope', 'state')
        .send({ query })
        .expect(200);

      expect(response.body.items.some(item => item.platform === 'Nintendo 64')).toBe(false);
      expect(response.body.diagnostic?.requested_platform).not.toBe('Nintendo 64');
      expect(response.body.diagnostic?.reason).not.toBe('platform_title_request');
    },
  );

  it('does not auto-select an arcade title when Nintendo DS is the requested platform', async () => {
    seedIndex();

    const response = await request(createApp())
      .post('/api/local/dewey/search')
      .set('x-scope', 'state')
      .send({ query: 'Street Fighter DS' })
      .expect(200);

    expect(response.body.items).toEqual([]);
    expect(response.body.diagnostic).toMatchObject({
      reason: 'platform_mismatch',
      requested_platform: 'Nintendo DS',
    });
    expect(response.body.diagnostic.reason).not.toBe('single_platform_auto_select');
    expect(response.body.platforms_available).toEqual(['Arcade']);
  });

  it.each(['Mario Kart Nintendo', 'Mario Kart Nintendo 3DS', 'Mario Kart 3DS', 'Mario Kart DSiWare', 'Mario Kart DSi', 'Mario Kart handheld'])(
    'does not treat "%s" as a Nintendo DS title lock',
    async (query) => {
      seedIndex();

      const response = await request(createApp())
        .post('/api/local/dewey/search')
        .set('x-scope', 'state')
        .send({ query })
        .expect(200);

      expect(response.body.items.some(item => item.platform === 'Nintendo DS')).toBe(false);
      expect(response.body.diagnostic?.requested_platform).not.toBe('Nintendo DS');
      expect(response.body.diagnostic?.reason).not.toBe('platform_title_request');
    },
  );

  it('does not auto-select an arcade title when Nintendo Switch is the requested platform', async () => {
    seedIndex();

    const response = await request(createApp())
      .post('/api/local/dewey/search')
      .set('x-scope', 'state')
      .send({ query: 'Street Fighter Switch' })
      .expect(200);

    expect(response.body.items).toEqual([]);
    expect(response.body.diagnostic).toMatchObject({
      reason: 'platform_mismatch',
      requested_platform: 'Nintendo Switch',
    });
    expect(response.body.diagnostic.reason).not.toBe('single_platform_auto_select');
    expect(response.body.platforms_available).toEqual(['Arcade']);
  });

  it.each(['Breath of the Wild Nintendo', 'Breath of the Wild Switch 2', 'Breath of the Wild Nintendo Switch 2', 'Axiom Verge eShop', 'Axiom Verge Nintendo eShop', 'Axiom Verge Switch Online', 'Axiom Verge Nintendo Switch Online', 'Mario Kart handheld', 'switch to chat', 'switch view'])(
    'does not treat "%s" as a Nintendo Switch title lock',
    async (query) => {
      seedIndex();

      const response = await request(createApp())
        .post('/api/local/dewey/search')
        .set('x-scope', 'state')
        .send({ query })
        .expect(200);

      expect(response.body.items.some(item => item.platform === 'Nintendo Switch')).toBe(false);
      expect(response.body.diagnostic?.requested_platform).not.toBe('Nintendo Switch');
      expect(response.body.diagnostic?.reason).not.toBe('platform_title_request');
    },
  );

  it('does not auto-select an arcade title when Nintendo Wii is the requested platform', async () => {
    seedIndex();

    const response = await request(createApp())
      .post('/api/local/dewey/search')
      .set('x-scope', 'state')
      .send({ query: 'Street Fighter Wii' })
      .expect(200);

    expect(response.body.items).toEqual([]);
    expect(response.body.diagnostic).toMatchObject({
      reason: 'platform_mismatch',
      requested_platform: 'Nintendo Wii',
    });
    expect(response.body.diagnostic.reason).not.toBe('single_platform_auto_select');
    expect(response.body.platforms_available).toEqual(['Arcade']);
  });

  it.each(['Wii Sports Nintendo', 'Wii Sports Wii U', 'Wii Sports WiiU', 'Wii Sports WiiWare', 'Wii Sports Wii Ware', 'Wii Sports motion controls'])(
    'does not treat "%s" as a base Nintendo Wii title lock',
    async (query) => {
      seedIndex();

      const response = await request(createApp())
        .post('/api/local/dewey/search')
        .set('x-scope', 'state')
        .send({ query })
        .expect(200);

      expect(response.body.items.some(item => item.platform === 'Nintendo Wii')).toBe(false);
      expect(response.body.diagnostic?.requested_platform).not.toBe('Nintendo Wii');
    },
  );

  it('does not auto-select an arcade title when Nintendo Wii U is the requested platform', async () => {
    seedIndex();

    const response = await request(createApp())
      .post('/api/local/dewey/search')
      .set('x-scope', 'state')
      .send({ query: 'Street Fighter Wii U' })
      .expect(200);

    expect(response.body.items).toEqual([]);
    expect(response.body.diagnostic).toMatchObject({
      reason: 'platform_mismatch',
      requested_platform: 'Nintendo Wii U',
    });
    expect(response.body.diagnostic.reason).not.toBe('single_platform_auto_select');
    expect(response.body.platforms_available).toEqual(['Arcade']);
  });

  it.each(['Mario Kart 8 Nintendo', 'Wii Sports Wii', 'World of Goo WiiWare', 'Axiom Verge Wii U Ware', 'Earthbound Wii U VC', 'Mario Kart 8 motion controls'])(
    'does not treat "%s" as a Nintendo Wii U title lock',
    async (query) => {
      seedIndex();

      const response = await request(createApp())
        .post('/api/local/dewey/search')
        .set('x-scope', 'state')
        .send({ query })
        .expect(200);

      expect(response.body.items.some(item => item.platform === 'Nintendo Wii U')).toBe(false);
      expect(response.body.diagnostic?.requested_platform).not.toBe('Nintendo Wii U');
    },
  );

  it('does not auto-select an arcade title when Nintendo WiiWare is the requested platform', async () => {
    seedIndex();

    const response = await request(createApp())
      .post('/api/local/dewey/search')
      .set('x-scope', 'state')
      .send({ query: 'Street Fighter WiiWare' })
      .expect(200);

    expect(response.body.items).toEqual([]);
    expect(response.body.diagnostic).toMatchObject({
      reason: 'platform_mismatch',
      requested_platform: 'Nintendo WiiWare',
    });
    expect(response.body.diagnostic.reason).not.toBe('single_platform_auto_select');
    expect(response.body.platforms_available).toEqual(['Arcade']);
  });

  it.each(['World of Goo Nintendo', 'World of Goo Wii', 'Mario Kart 8 Wii U', 'World of Goo Wii U Ware', 'World of Goo Wii U VC', 'World of Goo motion controls'])(
    'does not treat "%s" as a Nintendo WiiWare title lock',
    async (query) => {
      seedIndex();

      const response = await request(createApp())
        .post('/api/local/dewey/search')
        .set('x-scope', 'state')
        .send({ query })
        .expect(200);

      expect(response.body.items.some(item => item.platform === 'Nintendo WiiWare')).toBe(false);
      expect(response.body.diagnostic?.requested_platform).not.toBe('Nintendo WiiWare');
    },
  );

  it('does not auto-select an arcade title when Nintendo Wii U Ware is the requested platform', async () => {
    seedIndex();

    const response = await request(createApp())
      .post('/api/local/dewey/search')
      .set('x-scope', 'state')
      .send({ query: 'Street Fighter Wii U Ware' })
      .expect(200);

    expect(response.body.items).toEqual([]);
    expect(response.body.diagnostic).toMatchObject({
      reason: 'platform_mismatch',
      requested_platform: 'Nintendo Wii U Ware',
    });
    expect(response.body.diagnostic.reason).not.toBe('single_platform_auto_select');
    expect(response.body.platforms_available).toEqual(['Arcade']);
  });

  it.each(['Axiom Verge Nintendo', 'Axiom Verge Wii', 'World of Goo WiiWare', 'Axiom Verge Wii U', 'Axiom Verge Wii U VC', 'Axiom Verge Ware', 'Axiom Verge motion controls'])(
    'does not treat "%s" as a Nintendo Wii U Ware title lock',
    async (query) => {
      seedIndex();

      const response = await request(createApp())
        .post('/api/local/dewey/search')
        .set('x-scope', 'state')
        .send({ query })
        .expect(200);

      expect(response.body.items.some(item => item.platform === 'Nintendo Wii U Ware')).toBe(false);
      expect(response.body.diagnostic?.requested_platform).not.toBe('Nintendo Wii U Ware');
    },
  );

  it('does not auto-select an arcade title when Nintendo Wii U VC is the requested platform', async () => {
    seedIndex();

    const response = await request(createApp())
      .post('/api/local/dewey/search')
      .set('x-scope', 'state')
      .send({ query: 'Street Fighter Wii U VC' })
      .expect(200);

    expect(response.body.items).toEqual([]);
    expect(response.body.diagnostic).toMatchObject({
      reason: 'platform_mismatch',
      requested_platform: 'Nintendo Wii U VC',
    });
    expect(response.body.diagnostic.reason).not.toBe('single_platform_auto_select');
    expect(response.body.platforms_available).toEqual(['Arcade']);
  });

  it.each(['Earthbound Nintendo', 'Earthbound Wii', 'World of Goo WiiWare', 'Axiom Verge Wii U Ware', 'Earthbound Wii U', 'Earthbound VC', 'Earthbound Virtual Console', 'Earthbound motion controls'])(
    'does not treat "%s" as a Nintendo Wii U VC title lock',
    async (query) => {
      seedIndex();

      const response = await request(createApp())
        .post('/api/local/dewey/search')
        .set('x-scope', 'state')
        .send({ query })
        .expect(200);

      expect(response.body.items.some(item => item.platform === 'Nintendo Wii U VC')).toBe(false);
      expect(response.body.diagnostic?.requested_platform).not.toBe('Nintendo Wii U VC');
    },
  );

  it('does not auto-select an arcade title when Nintendo 64 DD is the requested platform', async () => {
    seedIndex();

    const response = await request(createApp())
      .post('/api/local/dewey/search')
      .set('x-scope', 'state')
      .send({ query: 'Street Fighter N64DD' })
      .expect(200);

    expect(response.body.items).toEqual([]);
    expect(response.body.diagnostic).toMatchObject({
      reason: 'platform_mismatch',
      requested_platform: 'Nintendo 64 DD',
    });
    expect(response.body.diagnostic.reason).not.toBe('single_platform_auto_select');
    expect(response.body.platforms_available).toEqual(['Arcade']);
  });

  it.each(['F-Zero X Expansion Kit N64', 'F-Zero X Expansion Kit Nintendo', 'F-Zero X Expansion Kit DD', 'F-Zero X Expansion Kit Disk Drive'])(
    'does not treat "%s" as a Nintendo 64 DD hard lock',
    async (query) => {
      seedIndex();

      const response = await request(createApp())
        .post('/api/local/dewey/search')
        .set('x-scope', 'state')
        .send({ query })
        .expect(200);

      expect(response.body.diagnostic?.requested_platform).not.toBe('Nintendo 64 DD');
      if (response.body.diagnostic?.reason === 'platform_title_request') {
        expect(response.body.items.some(item => item.platform === 'Nintendo 64 DD')).toBe(false);
      }
    },
  );

  it('does not auto-select an arcade title when TurboGrafx-16 is the requested platform', async () => {
    seedIndex();

    const response = await request(createApp())
      .post('/api/local/dewey/search')
      .set('x-scope', 'state')
      .send({ query: 'Street Fighter TurboGrafx-16' })
      .expect(200);

    expect(response.body.items).toEqual([]);
    expect(response.body.diagnostic).toMatchObject({
      reason: 'platform_mismatch',
      requested_platform: 'NEC TurboGrafx-16',
    });
    expect(response.body.diagnostic.reason).not.toBe('single_platform_auto_select');
    expect(response.body.platforms_available).toEqual(['Arcade']);
  });

  it('does not auto-select an arcade title when TurboGrafx-CD is the requested platform', async () => {
    seedIndex();

    const response = await request(createApp())
      .post('/api/local/dewey/search')
      .set('x-scope', 'state')
      .send({ query: 'Street Fighter TurboGrafx-CD' })
      .expect(200);

    expect(response.body.items).toEqual([]);
    expect(response.body.diagnostic).toMatchObject({
      reason: 'platform_mismatch',
      requested_platform: 'NEC TurboGrafx-CD',
    });
    expect(response.body.diagnostic.reason).not.toBe('single_platform_auto_select');
    expect(response.body.platforms_available).toEqual(['Arcade']);
  });

  it('does not auto-select an arcade title when Sega CD is the requested platform', async () => {
    seedIndex();

    const response = await request(createApp())
      .post('/api/local/dewey/search')
      .set('x-scope', 'state')
      .send({ query: 'Street Fighter Sega CD' })
      .expect(200);

    expect(response.body.items).toEqual([]);
    expect(response.body.diagnostic).toMatchObject({
      reason: 'platform_mismatch',
      requested_platform: 'Sega CD',
    });
    expect(response.body.diagnostic.reason).not.toBe('single_platform_auto_select');
    expect(response.body.platforms_available).toEqual(['Arcade']);
  });

  it('does not auto-select an arcade title when Sega Saturn is the requested platform', async () => {
    seedIndex();

    const response = await request(createApp())
      .post('/api/local/dewey/search')
      .set('x-scope', 'state')
      .send({ query: 'Street Fighter Sega Saturn' })
      .expect(200);

    expect(response.body.items).toEqual([]);
    expect(response.body.diagnostic).toMatchObject({
      reason: 'platform_mismatch',
      requested_platform: 'Sega Saturn',
    });
    expect(response.body.diagnostic.reason).not.toBe('single_platform_auto_select');
    expect(response.body.platforms_available).toEqual(['Arcade']);
  });

  it('does not auto-select an arcade title when Atari Jaguar is the requested platform', async () => {
    seedIndex();

    const response = await request(createApp())
      .post('/api/local/dewey/search')
      .set('x-scope', 'state')
      .send({ query: 'Street Fighter Atari Jaguar' })
      .expect(200);

    expect(response.body.items).toEqual([]);
    expect(response.body.diagnostic).toMatchObject({
      reason: 'platform_mismatch',
      requested_platform: 'Atari Jaguar',
    });
    expect(response.body.diagnostic.reason).not.toBe('single_platform_auto_select');
    expect(response.body.platforms_available).toEqual(['Arcade']);
  });

  it('does not auto-select an arcade title when Panasonic 3DO is the requested platform', async () => {
    seedIndex();

    const response = await request(createApp())
      .post('/api/local/dewey/search')
      .set('x-scope', 'state')
      .send({ query: 'Street Fighter Panasonic 3DO' })
      .expect(200);

    expect(response.body.items).toEqual([]);
    expect(response.body.diagnostic).toMatchObject({
      reason: 'platform_mismatch',
      requested_platform: 'Panasonic 3DO',
    });
    expect(response.body.diagnostic.reason).not.toBe('single_platform_auto_select');
    expect(response.body.platforms_available).toEqual(['Arcade']);
  });

  it('does not auto-select an arcade title when Tandy CoCo is the requested platform', async () => {
    seedIndex();

    const response = await request(createApp())
      .post('/api/local/dewey/search')
      .set('x-scope', 'state')
      .send({ query: 'Street Fighter Tandy TRS-80 Color Computer' })
      .expect(200);

    expect(response.body.items).toEqual([]);
    expect(response.body.diagnostic).toMatchObject({
      reason: 'platform_mismatch',
      requested_platform: 'Tandy TRS-80 Color Computer',
    });
    expect(response.body.diagnostic.reason).not.toBe('single_platform_auto_select');
    expect(response.body.platforms_available).toEqual(['Arcade']);
  });

  it('does not auto-select an arcade title when Microsoft Xbox is the requested platform', async () => {
    seedIndex();

    const response = await request(createApp())
      .post('/api/local/dewey/search')
      .set('x-scope', 'state')
      .send({ query: 'Street Fighter Xbox' })
      .expect(200);

    expect(response.body.items).toEqual([]);
    expect(response.body.diagnostic).toMatchObject({
      reason: 'platform_mismatch',
      requested_platform: 'Microsoft Xbox',
    });
    expect(response.body.diagnostic.reason).not.toBe('single_platform_auto_select');
    expect(response.body.platforms_available).toEqual(['Arcade']);
  });

  it('does not auto-select an arcade title when Microsoft Xbox 360 is the requested platform', async () => {
    seedIndex();

    const response = await request(createApp())
      .post('/api/local/dewey/search')
      .set('x-scope', 'state')
      .send({ query: 'Street Fighter Xbox 360' })
      .expect(200);

    expect(response.body.items).toEqual([]);
    expect(response.body.diagnostic).toMatchObject({
      reason: 'platform_mismatch',
      requested_platform: 'Microsoft Xbox 360',
    });
    expect(response.body.diagnostic.reason).not.toBe('single_platform_auto_select');
    expect(response.body.platforms_available).toEqual(['Arcade']);
  });

  it('does not auto-select an arcade title when Master System is the requested platform', async () => {
    seedIndex();

    const response = await request(createApp())
      .post('/api/local/dewey/search')
      .set('x-scope', 'state')
      .send({ query: 'Street Fighter Master System' })
      .expect(200);

    expect(response.body.items).toEqual([]);
    expect(response.body.diagnostic).toMatchObject({
      reason: 'platform_mismatch',
      requested_platform: 'Sega Master System',
    });
    expect(response.body.diagnostic.reason).not.toBe('single_platform_auto_select');
    expect(response.body.platforms_available).toEqual(['Arcade']);
  });

  it('does not auto-select an arcade title when Game Gear is the requested platform', async () => {
    seedIndex();

    const response = await request(createApp())
      .post('/api/local/dewey/search')
      .set('x-scope', 'state')
      .send({ query: 'Street Fighter Game Gear' })
      .expect(200);

    expect(response.body.items).toEqual([]);
    expect(response.body.diagnostic).toMatchObject({
      reason: 'platform_mismatch',
      requested_platform: 'Sega Game Gear',
    });
    expect(response.body.diagnostic.reason).not.toBe('single_platform_auto_select');
    expect(response.body.platforms_available).toEqual(['Arcade']);
  });

  it('does not auto-select an arcade title when ColecoVision is the requested platform', async () => {
    seedIndex();

    const response = await request(createApp())
      .post('/api/local/dewey/search')
      .set('x-scope', 'state')
      .send({ query: 'Street Fighter ColecoVision' })
      .expect(200);

    expect(response.body.items).toEqual([]);
    expect(response.body.diagnostic).toMatchObject({
      reason: 'platform_mismatch',
      requested_platform: 'ColecoVision',
    });
    expect(response.body.diagnostic.reason).not.toBe('single_platform_auto_select');
    expect(response.body.platforms_available).toEqual(['Arcade']);
  });

  it('does not auto-select an arcade title when WonderSwan is the requested platform', async () => {
    seedIndex();

    const response = await request(createApp())
      .post('/api/local/dewey/search')
      .set('x-scope', 'state')
      .send({ query: 'Street Fighter WonderSwan' })
      .expect(200);

    expect(response.body.items).toEqual([]);
    expect(response.body.diagnostic).toMatchObject({
      reason: 'platform_mismatch',
      requested_platform: 'WonderSwan',
    });
    expect(response.body.diagnostic.reason).not.toBe('single_platform_auto_select');
    expect(response.body.platforms_available).toEqual(['Arcade']);
  });

  it('does not auto-select an arcade title when WonderSwan Color is the requested platform', async () => {
    seedIndex();

    const response = await request(createApp())
      .post('/api/local/dewey/search')
      .set('x-scope', 'state')
      .send({ query: 'Street Fighter WonderSwan Color' })
      .expect(200);

    expect(response.body.items).toEqual([]);
    expect(response.body.diagnostic).toMatchObject({
      reason: 'platform_mismatch',
      requested_platform: 'WonderSwan Color',
    });
    expect(response.body.diagnostic.reason).not.toBe('single_platform_auto_select');
    expect(response.body.platforms_available).toEqual(['Arcade']);
  });

  it.each(['Gunpey WS', 'Gunpey WSC', 'Gunpey WonderSwan Color', 'Gunpey Wonder Swan Color', 'Gunpey Bandai WonderSwan Color', 'Gunpey SwanCrystal', 'Gunpey Swan Crystal', 'Gunpey Bandai'])(
    'does not treat "%s" as a WonderSwan title lock',
    async (query) => {
      seedIndex();

      const response = await request(createApp())
        .post('/api/local/dewey/search')
        .set('x-scope', 'state')
        .send({ query })
        .expect(200);

      expect(response.body.items.some(item => item.platform === 'WonderSwan')).toBe(false);
      expect(response.body.diagnostic?.requested_platform).not.toBe('WonderSwan');
      expect(response.body.diagnostic?.reason).not.toBe('platform_title_request');
    },
  );

  it.each(['Final Fantasy WS', 'Final Fantasy SwanCrystal', 'Final Fantasy Swan Crystal', 'Final Fantasy Bandai'])(
    'does not treat "%s" as a WonderSwan Color title lock',
    async (query) => {
      seedIndex();

      const response = await request(createApp())
        .post('/api/local/dewey/search')
        .set('x-scope', 'state')
        .send({ query })
        .expect(200);

      expect(response.body.items.some(item => item.platform === 'WonderSwan Color')).toBe(false);
      expect(response.body.diagnostic?.requested_platform).not.toBe('WonderSwan Color');
      expect(response.body.diagnostic?.reason).not.toBe('platform_title_request');
    },
  );

  it('does not auto-select an arcade title when Commodore 64 is the requested platform', async () => {
    seedIndex();

    const response = await request(createApp())
      .post('/api/local/dewey/search')
      .set('x-scope', 'state')
      .send({ query: 'Street Fighter C64' })
      .expect(200);

    expect(response.body.items).toEqual([]);
    expect(response.body.diagnostic).toMatchObject({
      reason: 'platform_mismatch',
      requested_platform: 'Commodore 64',
    });
    expect(response.body.diagnostic.reason).not.toBe('single_platform_auto_select');
    expect(response.body.platforms_available).toEqual(['Arcade']);
  });

  it('does not auto-select an arcade title when Atari ST is the requested platform', async () => {
    seedIndex();

    const response = await request(createApp())
      .post('/api/local/dewey/search')
      .set('x-scope', 'state')
      .send({ query: 'Street Fighter Atari ST' })
      .expect(200);

    expect(response.body.items).toEqual([]);
    expect(response.body.diagnostic).toMatchObject({
      reason: 'platform_mismatch',
      requested_platform: 'Atari ST',
    });
    expect(response.body.diagnostic.reason).not.toBe('single_platform_auto_select');
    expect(response.body.platforms_available).toEqual(['Arcade']);
  });

  it.each(['The Last Ninja ST', 'Atari The Last Ninja'])(
    'does not treat "%s" as an Atari ST title lock',
    async (query) => {
      seedIndex();

      const response = await request(createApp())
        .post('/api/local/dewey/search')
        .set('x-scope', 'state')
        .send({ query })
        .expect(200);

      expect(response.body.diagnostic?.requested_platform).not.toBe('Atari ST');
      expect(response.body.diagnostic?.reason).not.toBe('platform_title_request');
    },
  );

  it('does not auto-select an arcade title when Apple II is the requested platform', async () => {
    seedIndex();

    const response = await request(createApp())
      .post('/api/local/dewey/search')
      .set('x-scope', 'state')
      .send({ query: 'Street Fighter Apple II' })
      .expect(200);

    expect(response.body.items).toEqual([]);
    expect(response.body.diagnostic).toMatchObject({
      reason: 'platform_mismatch',
      requested_platform: 'Apple II',
    });
    expect(response.body.diagnostic.reason).not.toBe('single_platform_auto_select');
    expect(response.body.platforms_available).toEqual(['Arcade']);
  });

  it.each(['Karateka Apple IIGS', 'Apple Karateka', 'Karateka II'])(
    'does not treat "%s" as an Apple II title lock',
    async (query) => {
      seedIndex();

      const response = await request(createApp())
        .post('/api/local/dewey/search')
        .set('x-scope', 'state')
        .send({ query })
        .expect(200);

      expect(response.body.diagnostic?.requested_platform).not.toBe('Apple II');
      expect(response.body.diagnostic?.reason).not.toBe('platform_title_request');
    },
  );

  it('does not auto-select an arcade title when ZX Spectrum is the requested platform', async () => {
    seedIndex();

    const response = await request(createApp())
      .post('/api/local/dewey/search')
      .set('x-scope', 'state')
      .send({ query: 'Street Fighter ZX Spectrum' })
      .expect(200);

    expect(response.body.items).toEqual([]);
    expect(response.body.diagnostic).toMatchObject({
      reason: 'platform_mismatch',
      requested_platform: 'Sinclair ZX Spectrum',
    });
    expect(response.body.diagnostic.reason).not.toBe('single_platform_auto_select');
    expect(response.body.platforms_available).toEqual(['Arcade']);
  });

  it.each(['Knight Lore ZX', 'Sinclair Knight Lore', 'Knight Lore ZX81', 'Knight Lore Sinclair QL', 'Knight Lore Timex Sinclair', 'Knight Lore ZX Spectrum Next'])(
    'does not treat "%s" as a ZX Spectrum title lock',
    async (query) => {
      seedIndex();

      const response = await request(createApp())
        .post('/api/local/dewey/search')
        .set('x-scope', 'state')
        .send({ query })
        .expect(200);

      expect(response.body.diagnostic?.requested_platform).not.toBe('Sinclair ZX Spectrum');
      expect(response.body.diagnostic?.reason).not.toBe('platform_title_request');
    },
  );

  it('does not auto-select an arcade title when Amstrad CPC is the requested platform', async () => {
    seedIndex();

    const response = await request(createApp())
      .post('/api/local/dewey/search')
      .set('x-scope', 'state')
      .send({ query: 'Street Fighter CPC' })
      .expect(200);

    expect(response.body.items).toEqual([]);
    expect(response.body.diagnostic).toMatchObject({
      reason: 'platform_mismatch',
      requested_platform: 'Amstrad CPC',
    });
    expect(response.body.diagnostic.reason).not.toBe('single_platform_auto_select');
    expect(response.body.platforms_available).toEqual(['Arcade']);
  });

  it.each(['1942 Amstrad', '1942 GX4000', '1942 GX 4000', '1942 Amstrad GX4000'])(
    'does not treat "%s" as an Amstrad CPC title lock',
    async (query) => {
      seedIndex();

      const response = await request(createApp())
        .post('/api/local/dewey/search')
        .set('x-scope', 'state')
        .send({ query })
        .expect(200);

      expect(response.body.diagnostic?.requested_platform).not.toBe('Amstrad CPC');
      expect(response.body.diagnostic?.reason).not.toBe('platform_title_request');
    },
  );

  it('does not auto-select an arcade title when Sharp X68000 is the requested platform', async () => {
    seedIndex();

    const response = await request(createApp())
      .post('/api/local/dewey/search')
      .set('x-scope', 'state')
      .send({ query: 'Street Fighter X68000' })
      .expect(200);

    expect(response.body.items).toEqual([]);
    expect(response.body.diagnostic).toMatchObject({
      reason: 'platform_mismatch',
      requested_platform: 'Sharp X68000',
    });
    expect(response.body.diagnostic.reason).not.toBe('single_platform_auto_select');
    expect(response.body.platforms_available).toEqual(['Arcade']);
  });

  it.each(['Akumajou Dracula Sharp', 'Akumajou Dracula X68', 'Akumajou Dracula X68030'])(
    'does not treat "%s" as a Sharp X68000 title lock',
    async (query) => {
      seedIndex();

      const response = await request(createApp())
        .post('/api/local/dewey/search')
        .set('x-scope', 'state')
        .send({ query })
        .expect(200);

      expect(response.body.diagnostic?.requested_platform).not.toBe('Sharp X68000');
      expect(response.body.diagnostic?.reason).not.toBe('platform_title_request');
    },
  );

  it('does not auto-select an arcade title when Windows 3.x is the requested platform', async () => {
    seedIndex();

    const response = await request(createApp())
      .post('/api/local/dewey/search')
      .set('x-scope', 'state')
      .send({ query: 'Street Fighter Windows 3.x' })
      .expect(200);

    expect(response.body.items).toEqual([]);
    expect(response.body.diagnostic).toMatchObject({
      reason: 'platform_mismatch',
      requested_platform: 'Microsoft Windows 3.x',
    });
    expect(response.body.diagnostic.reason).not.toBe('single_platform_auto_select');
    expect(response.body.platforms_available).toEqual(['Arcade']);
  });

  it.each(['Bad Mojo Windows', 'Bad Mojo Win', 'Bad Mojo PC', 'Bad Mojo PC Games', 'Bad Mojo DOS Box', 'Bad Mojo Windows 95', 'Bad Mojo Windows 98', 'Bad Mojo Windows XP'])(
    'does not treat "%s" as a Windows 3.x title lock',
    async (query) => {
      seedIndex();

      const response = await request(createApp())
        .post('/api/local/dewey/search')
        .set('x-scope', 'state')
        .send({ query })
        .expect(200);

      expect(response.body.diagnostic?.requested_platform).not.toBe('Microsoft Windows 3.x');
    },
  );

  it('does not auto-select an arcade title when MSX is the requested platform', async () => {
    seedIndex();

    const response = await request(createApp())
      .post('/api/local/dewey/search')
      .set('x-scope', 'state')
      .send({ query: 'Street Fighter MSX' })
      .expect(200);

    expect(response.body.items).toEqual([]);
    expect(response.body.diagnostic).toMatchObject({
      reason: 'platform_mismatch',
      requested_platform: 'Microsoft MSX',
    });
    expect(response.body.diagnostic.reason).not.toBe('single_platform_auto_select');
    expect(response.body.platforms_available).toEqual(['Arcade']);
  });

  it('does not auto-select an arcade title when MSX2 is the requested platform', async () => {
    seedIndex();

    const response = await request(createApp())
      .post('/api/local/dewey/search')
      .set('x-scope', 'state')
      .send({ query: 'Street Fighter MSX2' })
      .expect(200);

    expect(response.body.items).toEqual([]);
    expect(response.body.diagnostic).toMatchObject({
      reason: 'platform_mismatch',
      requested_platform: 'Microsoft MSX2',
    });
    expect(response.body.diagnostic.reason).not.toBe('single_platform_auto_select');
    expect(response.body.platforms_available).toEqual(['Arcade']);
  });

  it('does not auto-select an arcade title when MSX2+ is the requested platform', async () => {
    seedIndex();

    const response = await request(createApp())
      .post('/api/local/dewey/search')
      .set('x-scope', 'state')
      .send({ query: 'Street Fighter MSX2+' })
      .expect(200);

    expect(response.body.items).toEqual([]);
    expect(response.body.diagnostic).toMatchObject({
      reason: 'platform_mismatch',
      requested_platform: 'Microsoft MSX2+',
    });
    expect(response.body.diagnostic.reason).not.toBe('single_platform_auto_select');
    expect(response.body.platforms_available).toEqual(['Arcade']);
  });

  it.each(['1942 Microsoft', '1942 MSX2', '1942 MSX 2', '1942 Microsoft MSX2', '1942 MSX2+', '1942 Microsoft MSX2+', '1942 MSX Turbo R'])(
    'does not treat "%s" as a base MSX title lock',
    async (query) => {
      seedIndex();

      const response = await request(createApp())
        .post('/api/local/dewey/search')
        .set('x-scope', 'state')
        .send({ query })
        .expect(200);

      expect(response.body.diagnostic?.requested_platform).not.toBe('Microsoft MSX');
    },
  );

  it.each(['1942 Microsoft', '1942 MSX', '1942 MSX1', '1942 MSX2+', '1942 Microsoft MSX2+', '1942 MSX Turbo R'])(
    'does not treat "%s" as an MSX2 title lock',
    async (query) => {
      seedIndex();

      const response = await request(createApp())
        .post('/api/local/dewey/search')
        .set('x-scope', 'state')
        .send({ query })
        .expect(200);

      expect(response.body.diagnostic?.requested_platform).not.toBe('Microsoft MSX2');
    },
  );

  it.each(['1942 Microsoft', '1942 MSX', '1942 MSX1', '1942 MSX2', '1942 MSX 2', '1942 Microsoft MSX2', '1942 MSX Turbo R'])(
    'does not treat "%s" as an MSX2+ title lock',
    async (query) => {
      seedIndex();

      const response = await request(createApp())
        .post('/api/local/dewey/search')
        .set('x-scope', 'state')
        .send({ query })
        .expect(200);

      expect(response.body.diagnostic?.requested_platform).not.toBe('Microsoft MSX2+');
    },
  );

  it('does not auto-select an arcade title when Commodore Amiga is the requested platform', async () => {
    seedIndex();

    const response = await request(createApp())
      .post('/api/local/dewey/search')
      .set('x-scope', 'state')
      .send({ query: 'Street Fighter Amiga' })
      .expect(200);

    expect(response.body.items).toEqual([]);
    expect(response.body.diagnostic).toMatchObject({
      reason: 'platform_mismatch',
      requested_platform: 'Commodore Amiga',
    });
    expect(response.body.diagnostic.reason).not.toBe('single_platform_auto_select');
    expect(response.body.platforms_available).toEqual(['Arcade']);
  });

  it('does not auto-select an arcade title when Commodore Amiga CD32 is the requested platform', async () => {
    seedIndex();

    const response = await request(createApp())
      .post('/api/local/dewey/search')
      .set('x-scope', 'state')
      .send({ query: 'Street Fighter CD32' })
      .expect(200);

    expect(response.body.items).toEqual([]);
    expect(response.body.diagnostic).toMatchObject({
      reason: 'platform_mismatch',
      requested_platform: 'Commodore Amiga CD32',
    });
    expect(response.body.diagnostic.reason).not.toBe('single_platform_auto_select');
    expect(response.body.platforms_available).toEqual(['Arcade']);
  });

  it('does not let base Amiga wording return CD32-only archive rows', async () => {
    seedIndex();

    const response = await request(createApp())
      .post('/api/local/dewey/search')
      .set('x-scope', 'state')
      .send({ query: 'Alien Breed 3D Amiga' })
      .expect(200);

    expect(response.body.items).toEqual([]);
    expect(response.body.diagnostic).toMatchObject({
      reason: 'platform_mismatch',
      requested_platform: 'Commodore Amiga',
    });
    expect(response.body.platforms_available).toEqual(['Commodore Amiga CD32']);
  });

  it('does not auto-select an arcade title when Microsoft MS-DOS is the requested platform', async () => {
    seedIndex();

    const response = await request(createApp())
      .post('/api/local/dewey/search')
      .set('x-scope', 'state')
      .send({ query: 'Street Fighter DOS' })
      .expect(200);

    expect(response.body.items).toEqual([]);
    expect(response.body.diagnostic).toMatchObject({
      reason: 'platform_mismatch',
      requested_platform: 'Microsoft MS-DOS',
    });
    expect(response.body.diagnostic.reason).not.toBe('single_platform_auto_select');
    expect(response.body.platforms_available).toEqual(['Arcade']);
  });

  it('does not treat bare PC wording as an MS-DOS title lock', async () => {
    seedIndex();

    const response = await request(createApp())
      .post('/api/local/dewey/search')
      .set('x-scope', 'state')
      .send({ query: '1000 Miglia PC' })
      .expect(200);

    expect(response.body.diagnostic?.requested_platform).not.toBe('Microsoft MS-DOS');
    expect(response.body.diagnostic?.reason).not.toBe('platform_title_request');
  });

  it.each(['NEC Bonk', 'PCE Bonk'])(
    'does not treat "%s" as a TurboGrafx-16 title lock',
    async (query) => {
      seedIndex();

      const response = await request(createApp())
        .post('/api/local/dewey/search')
        .set('x-scope', 'state')
        .send({ query })
        .expect(200);

      expect(response.body.items.some(item => item.platform === 'NEC TurboGrafx-16')).toBe(false);
      expect(response.body.diagnostic?.requested_platform).not.toBe('NEC TurboGrafx-16');
      expect(response.body.diagnostic?.reason).not.toBe('platform_title_request');
    }
  );

  it.each(['Gate of Thunder TurboGrafx-CD', 'Gate of Thunder PC Engine CD', 'Gate of Thunder TurboDuo'])(
    'treats "%s" as a TurboGrafx-CD title lock, not TurboGrafx-16',
    async (query) => {
      seedIndex();

      const response = await request(createApp())
        .post('/api/local/dewey/search')
        .set('x-scope', 'state')
        .send({ query })
        .expect(200);

      expect(response.body.items[0]).toMatchObject({
        title: 'Gate of Thunder',
        platform: 'NEC TurboGrafx-CD',
      });
      expect(response.body.items.some(item => item.platform === 'NEC TurboGrafx-16')).toBe(false);
      expect(response.body.diagnostic).toMatchObject({
        reason: 'platform_title_request',
      });
    }
  );

  it.each(['Sonic CD Sega CD', 'Sonic CD Sega-CD', 'Sonic CD SegaCD', 'Sonic CD Mega CD', 'Sonic CD Sega Mega-CD'])(
    'treats "%s" as a Sega CD title lock',
    async (query) => {
      seedIndex();

      const response = await request(createApp())
        .post('/api/local/dewey/search')
        .set('x-scope', 'state')
        .send({ query })
        .expect(200);

      expect(response.body.items[0]).toMatchObject({
        title: 'Sonic CD',
        platform: 'Sega CD',
      });
      expect(response.body.items.some(item => item.platform === 'Sega Genesis')).toBe(false);
      expect(response.body.diagnostic).toMatchObject({
        reason: 'platform_title_request',
      });
    }
  );

  it.each(['Sonic Sega', 'Sonic Genesis', 'Sonic Mega Drive', 'Sonic Master System', 'Sonic Game Gear', 'Sonic 32X', 'Sonic CDX'])(
    'does not treat "%s" as a Sega CD title lock',
    async (query) => {
      seedIndex();

      const response = await request(createApp())
        .post('/api/local/dewey/search')
        .set('x-scope', 'state')
        .send({ query })
        .expect(200);

      expect(response.body.items.some(item => item.platform === 'Sega CD')).toBe(false);
      expect(response.body.diagnostic?.requested_platform).not.toBe('Sega CD');
    }
  );

  it.each(['Panzer Dragoon Sega Saturn', 'Panzer Dragoon Saturn'])(
    'treats "%s" as a Sega Saturn title lock',
    async (query) => {
      seedIndex();

      const response = await request(createApp())
        .post('/api/local/dewey/search')
        .set('x-scope', 'state')
        .send({ query })
        .expect(200);

      expect(response.body.items[0]).toMatchObject({
        title: 'Panzer Dragoon',
        platform: 'Sega Saturn',
      });
      expect(response.body.diagnostic).toMatchObject({
        reason: 'platform_title_request',
      });
    }
  );

  it.each(['Panzer Dragoon Sega', 'Panzer Dragoon SS', 'Panzer Dragoon Sega CD', 'Panzer Dragoon Genesis', 'Panzer Dragoon Mega Drive', 'Panzer Dragoon Dreamcast', 'Panzer Dragoon 32X', 'Panzer Dragoon ST-V', 'Panzer Dragoon Saturn Gun Games'])(
    'does not treat "%s" as a Sega Saturn title lock',
    async (query) => {
      seedIndex();

      const response = await request(createApp())
        .post('/api/local/dewey/search')
        .set('x-scope', 'state')
        .send({ query })
        .expect(200);

      expect(response.body.items.some(item => item.platform === 'Sega Saturn')).toBe(false);
      expect(response.body.diagnostic?.requested_platform).not.toBe('Sega Saturn');
      expect(response.body.diagnostic?.reason).not.toBe('platform_title_request');
    }
  );

  it.each(['Halo 2 Microsoft Xbox', 'Halo 2 Xbox', 'Halo 2 Original Xbox', 'Halo 2 Xbox Classic'])(
    'treats "%s" as a Microsoft Xbox title lock',
    async (query) => {
      seedIndex();

      const response = await request(createApp())
        .post('/api/local/dewey/search')
        .set('x-scope', 'state')
        .send({ query })
        .expect(200);

      expect(response.body.items[0]).toMatchObject({
        title: 'Halo 2',
        platform: 'Microsoft Xbox',
      });
      expect(response.body.diagnostic).toMatchObject({
        reason: 'platform_title_request',
      });
    }
  );

  it.each(['Halo 3 Microsoft Xbox 360', 'Halo 3 Xbox 360', 'Halo 3 Xbox360', 'Halo 3 X360'])(
    'treats "%s" as a Microsoft Xbox 360 title lock',
    async (query) => {
      seedIndex();

      const response = await request(createApp())
        .post('/api/local/dewey/search')
        .set('x-scope', 'state')
        .send({ query })
        .expect(200);

      expect(response.body.items[0]).toMatchObject({
        title: 'Halo 3',
        platform: 'Microsoft Xbox 360',
      });
      expect(response.body.diagnostic).toMatchObject({
        reason: 'platform_title_request',
      });
    }
  );

  it.each(['Halo 3 Microsoft', 'Halo 3 Xbox', 'Halo 3 Original Xbox', 'Halo 3 Xbox Classic', 'Halo 3 Xbox One', 'Halo 3 Xbox Series', 'Halo 3 Xbox Live Arcade', 'Halo 3 XBLA', 'Halo 3 360'])(
    'does not treat "%s" as a Microsoft Xbox 360 title lock',
    async (query) => {
      seedIndex();

      const response = await request(createApp())
        .post('/api/local/dewey/search')
        .set('x-scope', 'state')
        .send({ query })
        .expect(200);

      expect(response.body.items.some(item => item.platform === 'Microsoft Xbox 360')).toBe(false);
      expect(response.body.diagnostic?.requested_platform).not.toBe('Microsoft Xbox 360');
      expect(response.body.diagnostic?.reason).not.toBe('platform_title_request');
    }
  );

  it.each(['Halo 2 Microsoft', 'Halo 2 Xbox 360', 'Halo 2 X360', 'Halo 2 Xbox One', 'Halo 2 Xbox Series', 'Halo 2 Xbox Live Arcade', 'Halo 2 XBLA'])(
    'does not treat "%s" as a Microsoft Xbox title lock',
    async (query) => {
      seedIndex();

      const response = await request(createApp())
        .post('/api/local/dewey/search')
        .set('x-scope', 'state')
        .send({ query })
        .expect(200);

      expect(response.body.items.some(item => item.platform === 'Microsoft Xbox')).toBe(false);
      expect(response.body.diagnostic?.requested_platform).not.toBe('Microsoft Xbox');
      expect(response.body.diagnostic?.reason).not.toBe('platform_title_request');
    }
  );

  it.each(['Alex Kidd Sega Master System', 'Alex Kidd Master System', 'Alex Kidd SMS', 'Alex Kidd Sega Mark III'])(
    'treats "%s" as a Master System title lock',
    async (query) => {
      seedIndex();

      const response = await request(createApp())
        .post('/api/local/dewey/search')
        .set('x-scope', 'state')
        .send({ query })
        .expect(200);

      expect(response.body.items[0]).toMatchObject({
        title: 'Alex Kidd in Miracle World',
        platform: 'Sega Master System',
      });
      expect(response.body.diagnostic).toMatchObject({
        reason: 'platform_title_request',
      });
    }
  );

  it.each(['Alex Kidd Sega', 'Alex Kidd Mark III', 'Alex Kidd Mark 3', 'Alex Kidd Game Gear', 'Alex Kidd Sega CD', 'Alex Kidd Mega CD', 'Alex Kidd Genesis', 'Alex Kidd Mega Drive', 'Alex Kidd Master System Gun Games'])(
    'does not treat "%s" as a Master System title lock',
    async (query) => {
      seedIndex();

      const response = await request(createApp())
        .post('/api/local/dewey/search')
        .set('x-scope', 'state')
        .send({ query })
        .expect(200);

      expect(response.body.items.some(item => item.platform === 'Sega Master System')).toBe(false);
      expect(response.body.diagnostic?.requested_platform).not.toBe('Sega Master System');
      expect(response.body.diagnostic?.reason).not.toBe('platform_title_request');
    }
  );

  it.each(['Sonic Sega', 'Sonic GG', 'Sonic Genesis', 'Sonic Mega Drive', 'Sonic Master System', 'Sonic Sega CD', 'Sonic Mega CD'])(
    'does not treat "%s" as a Game Gear title lock',
    async (query) => {
      seedIndex();

      const response = await request(createApp())
        .post('/api/local/dewey/search')
        .set('x-scope', 'state')
        .send({ query })
        .expect(200);

      expect(response.body.items.some(item => item.platform === 'Sega Game Gear')).toBe(false);
      expect(response.body.diagnostic?.requested_platform).not.toBe('Sega Game Gear');
    }
  );

  it.each(['Donkey Kong Coleco', 'Donkey Kong Coleco ADAM', 'Donkey Kong ADAM', 'Donkey Kong Coleco Telstar', 'Donkey Kong Telstar'])(
    'does not treat "%s" as a ColecoVision title lock',
    async (query) => {
      seedIndex();

      const response = await request(createApp())
        .post('/api/local/dewey/search')
        .set('x-scope', 'state')
        .send({ query })
        .expect(200);

      expect(response.body.items.some(item => item.platform === 'ColecoVision')).toBe(false);
      expect(response.body.diagnostic?.requested_platform).not.toBe('ColecoVision');
      expect(response.body.diagnostic?.reason).not.toBe('platform_title_request');
    }
  );

  it('does not auto-select an arcade title when PlayStation is the requested platform', async () => {
    seedIndex();

    const response = await request(createApp())
      .post('/api/local/dewey/search')
      .set('x-scope', 'state')
      .send({ query: 'Street Fighter PlayStation' })
      .expect(200);

    expect(response.body.items).toEqual([]);
    expect(response.body.diagnostic).toMatchObject({
      reason: 'platform_mismatch',
      requested_platform: 'Sony Playstation',
    });
    expect(response.body.diagnostic.reason).not.toBe('single_platform_auto_select');
    expect(response.body.platforms_available).toEqual(['Arcade']);
  });

  it('does not auto-select an arcade title when PlayStation 2 is the requested platform', async () => {
    seedIndex();

    const response = await request(createApp())
      .post('/api/local/dewey/search')
      .set('x-scope', 'state')
      .send({ query: 'Street Fighter PlayStation 2' })
      .expect(200);

    expect(response.body.items).toEqual([]);
    expect(response.body.diagnostic).toMatchObject({
      reason: 'platform_mismatch',
      requested_platform: 'Sony Playstation 2',
    });
    expect(response.body.diagnostic.reason).not.toBe('single_platform_auto_select');
    expect(response.body.platforms_available).toEqual(['Arcade']);
  });

  it('does not auto-select an arcade title when PlayStation 3 is the requested platform', async () => {
    seedIndex();

    const response = await request(createApp())
      .post('/api/local/dewey/search')
      .set('x-scope', 'state')
      .send({ query: 'Street Fighter PS3' })
      .expect(200);

    expect(response.body.items).toEqual([]);
    expect(['platform_mismatch', 'miss']).toContain(response.body.diagnostic.reason);
    if (response.body.diagnostic.reason === 'platform_mismatch') {
      expect(response.body.diagnostic.requested_platform).toBe('Sony Playstation 3');
    }
    expect(response.body.diagnostic.reason).not.toBe('single_platform_auto_select');
    if (response.body.platforms_available) {
      expect(response.body.platforms_available).toEqual(expect.arrayContaining(['Arcade']));
    }
  });

  it('does not treat PlayStation 2 wording as PS1 or bare Sony as a PlayStation lock', async () => {
    seedIndex();

    const ps2Response = await request(createApp())
      .post('/api/local/dewey/search')
      .set('x-scope', 'state')
      .send({ query: 'Tekken 3 PlayStation 2' })
      .expect(200);

    expect(ps2Response.body.items).toEqual([]);
    expect(ps2Response.body.items.some(item => item.platform === 'Sony Playstation')).toBe(false);
    expect(ps2Response.body.diagnostic?.requested_platform).not.toBe('Sony Playstation');

    const sonyResponse = await request(createApp())
      .post('/api/local/dewey/search')
      .set('x-scope', 'state')
      .send({ query: 'Sony Tekken 3' })
      .expect(200);

    expect(sonyResponse.body.diagnostic?.requested_platform).not.toBe('Sony Playstation');
    expect(sonyResponse.body.diagnostic?.requested_platform).not.toBe('Sony Playstation 2');
    expect(sonyResponse.body.diagnostic?.reason).not.toBe('platform_mismatch');
  });

  it('does not treat PS3 or PSP wording as PlayStation 2 locks', async () => {
    seedIndex();

    for (const query of ['Tekken 3 PS3', 'God of War PSP']) {
      const response = await request(createApp())
        .post('/api/local/dewey/search')
        .set('x-scope', 'state')
        .send({ query })
        .expect(200);

      expect(response.body.items.some(item => item.platform === 'Sony Playstation 2')).toBe(false);
      expect(response.body.diagnostic?.requested_platform).not.toBe('Sony Playstation 2');
    }
  });

  it('does not treat other PlayStation-family wording as a PlayStation 3 lock', async () => {
    seedIndex();

    for (const query of [
      'Batman Arkham Asylum PS2',
      'Batman Arkham Asylum PSP',
      'Batman Arkham Asylum PS4',
      'Batman Arkham Asylum PS5',
      'PlayStation Batman Arkham Asylum',
      'Sony Batman Arkham Asylum',
    ]) {
      const response = await request(createApp())
        .post('/api/local/dewey/search')
        .set('x-scope', 'state')
        .send({ query })
        .expect(200);

      expect(response.body.items.some(item => item.platform === 'Sony Playstation 3')).toBe(false);
      expect(response.body.diagnostic?.requested_platform).not.toBe('Sony Playstation 3');
    }
  });

  it('filters PSP wording to Sony PSP without matching PS1 PS2 or PS3', async () => {
    seedIndex();

    for (const query of ['Tekken 6 PSP', 'God of War PlayStation Portable']) {
      const response = await request(createApp())
        .post('/api/local/dewey/search')
        .set('x-scope', 'state')
        .send({ query })
        .expect(200);

      expect(response.body.items.length).toBeGreaterThan(0);
      expect(response.body.items.every(item => item.platform === 'Sony PSP')).toBe(true);
      expect(response.body.items.some(item => item.platform === 'Sony Playstation')).toBe(false);
      expect(response.body.items.some(item => item.platform === 'Sony Playstation 2')).toBe(false);
      expect(response.body.items.some(item => item.platform === 'Sony Playstation 3')).toBe(false);
    }
  });

  it('filters PSP Minis and PlayStation Minis wording to Sony PSP Minis only', async () => {
    seedIndex();

    for (const query of ['History Ice Road Truckers PSP Minis', 'History Ice Road Truckers PlayStation Minis']) {
      const response = await request(createApp())
        .post('/api/local/dewey/search')
        .set('x-scope', 'state')
        .send({ query })
        .expect(200);

      expect(response.body.items.length).toBeGreaterThan(0);
      expect(response.body.items.every(item => item.platform === 'Sony PSP Minis')).toBe(true);
      expect(response.body.items.some(item => item.platform === 'Sony PSP')).toBe(false);
      expect(response.body.items.some(item => item.platform === 'Sony Playstation')).toBe(false);
      expect(response.body.diagnostic?.requested_platform).not.toBe('Sony Playstation');
    }
  });

  it('does not let base PSP absorb PSP Minis titles', async () => {
    seedIndex();

    const response = await request(createApp())
      .post('/api/local/dewey/search')
      .set('x-scope', 'state')
      .send({ query: 'History Ice Road Truckers PSP' })
      .expect(200);

    expect(response.body.items.some(item => item.platform === 'Sony PSP Minis')).toBe(false);
    expect(response.body.diagnostic?.requested_platform).not.toBe('Sony PSP Minis');
  });

  it('does not auto-select an arcade title when NES is the requested platform', async () => {
    seedIndex();

    const response = await request(createApp())
      .post('/api/local/dewey/search')
      .set('x-scope', 'state')
      .send({ query: 'NES Street Fighter' })
      .expect(200);

    expect(response.body.items).toEqual([]);
    expect(response.body.diagnostic).toMatchObject({
      reason: 'platform_mismatch',
      requested_platform: 'Nintendo Entertainment System',
    });
    expect(response.body.diagnostic.reason).not.toBe('single_platform_auto_select');
    expect(response.body.platforms_available).toEqual(['Arcade']);
  });

  it('does not auto-select an arcade title when SNES is the requested platform', async () => {
    seedIndex();

    const response = await request(createApp())
      .post('/api/local/dewey/search')
      .set('x-scope', 'state')
      .send({ query: 'SNES Street Fighter' })
      .expect(200);

    expect(response.body.items).toEqual([]);
    expect(response.body.diagnostic).toMatchObject({
      reason: 'platform_mismatch',
      requested_platform: 'Super Nintendo Entertainment System',
    });
    expect(response.body.diagnostic.reason).not.toBe('single_platform_auto_select');
    expect(response.body.platforms_available).toEqual(['Arcade']);
  });

  it('does not auto-select an arcade title when GBA is the requested platform', async () => {
    seedIndex();

    const response = await request(createApp())
      .post('/api/local/dewey/search')
      .set('x-scope', 'state')
      .send({ query: 'Street Fighter GBA' })
      .expect(200);

    expect(response.body.items).toEqual([]);
    expect(response.body.diagnostic).toMatchObject({
      reason: 'platform_mismatch',
      requested_platform: 'Nintendo Game Boy Advance',
    });
    expect(response.body.diagnostic.reason).not.toBe('single_platform_auto_select');
    expect(response.body.platforms_available).toEqual(['Arcade']);
  });

  it('does not auto-select an arcade title when Atari 2600 is the requested platform', async () => {
    seedIndex();

    const response = await request(createApp())
      .post('/api/local/dewey/search')
      .set('x-scope', 'state')
      .send({ query: 'Street Fighter Atari 2600' })
      .expect(200);

    expect(response.body.items).toEqual([]);
    expect(response.body.diagnostic).toMatchObject({
      reason: 'platform_mismatch',
      requested_platform: 'Atari 2600',
    });
    expect(response.body.diagnostic.reason).not.toBe('single_platform_auto_select');
    expect(response.body.platforms_available).toEqual(['Arcade']);
  });

  it('does not treat bare Atari or bare VCS as Atari 2600 title locks', async () => {
    seedIndex();

    for (const query of ['Atari Pac-Man', 'VCS Pac-Man']) {
      const response = await request(createApp())
        .post('/api/local/dewey/search')
        .set('x-scope', 'state')
        .send({ query })
        .expect(200);

      expect(response.body.items.some(item => item.platform === 'Atari 2600')).toBe(false);
      expect(response.body.diagnostic?.requested_platform).not.toBe('Atari 2600');
      expect(response.body.diagnostic?.reason).not.toBe('platform_title_request');
    }
  });

  it('does not auto-select an arcade title when Atari 7800 is the requested platform', async () => {
    seedIndex();

    const response = await request(createApp())
      .post('/api/local/dewey/search')
      .set('x-scope', 'state')
      .send({ query: 'Street Fighter Atari 7800' })
      .expect(200);

    expect(response.body.items).toEqual([]);
    expect(response.body.diagnostic).toMatchObject({
      reason: 'platform_mismatch',
      requested_platform: 'Atari 7800',
    });
    expect(response.body.diagnostic.reason).not.toBe('single_platform_auto_select');
    expect(response.body.platforms_available).toEqual(['Arcade']);
  });

  it('does not treat bare Atari as an Atari 7800 title lock', async () => {
    seedIndex();

    const response = await request(createApp())
      .post('/api/local/dewey/search')
      .set('x-scope', 'state')
      .send({ query: 'Atari Galaga' })
      .expect(200);

    expect(response.body.items.some(item => item.platform === 'Atari 7800')).toBe(false);
    expect(response.body.diagnostic?.requested_platform).not.toBe('Atari 7800');
    expect(response.body.diagnostic?.reason).not.toBe('platform_title_request');
  });

  it('does not auto-select an arcade title when Atari Lynx is the requested platform', async () => {
    seedIndex();

    const response = await request(createApp())
      .post('/api/local/dewey/search')
      .set('x-scope', 'state')
      .send({ query: 'Street Fighter Atari Lynx' })
      .expect(200);

    expect(response.body.items).toEqual([]);
    expect(response.body.diagnostic).toMatchObject({
      reason: 'platform_mismatch',
      requested_platform: 'Atari Lynx',
    });
    expect(response.body.diagnostic.reason).not.toBe('single_platform_auto_select');
    expect(response.body.platforms_available).toEqual(['Arcade']);
  });

  it('does not treat bare Atari as an Atari Lynx title lock', async () => {
    seedIndex();

    const response = await request(createApp())
      .post('/api/local/dewey/search')
      .set('x-scope', 'state')
      .send({ query: 'Atari Rampage' })
      .expect(200);

    expect(response.body.items.some(item => item.platform === 'Atari Lynx')).toBe(false);
    expect(response.body.diagnostic?.requested_platform).not.toBe('Atari Lynx');
    expect(response.body.diagnostic?.reason).not.toBe('platform_title_request');
  });

  it('does not auto-select an arcade title when Game Boy is the requested platform', async () => {
    seedIndex();

    const response = await request(createApp())
      .post('/api/local/dewey/search')
      .set('x-scope', 'state')
      .send({ query: 'Street Fighter Game Boy' })
      .expect(200);

    expect(response.body.items).toEqual([]);
    expect(response.body.diagnostic).toMatchObject({
      reason: 'platform_mismatch',
      requested_platform: 'Nintendo Game Boy',
    });
    expect(response.body.diagnostic.reason).not.toBe('single_platform_auto_select');
    expect(response.body.platforms_available).toEqual(['Arcade']);
  });

  it('does not treat Game Boy Color artwork as an original Game Boy platform match', async () => {
    seedIndex();

    const response = await request(createApp())
      .post('/api/local/dewey/search')
      .set('x-scope', 'state')
      .send({ query: '1942 Game Boy' })
      .expect(200);

    expect(response.body.items).toEqual([]);
    expect(response.body.diagnostic).toMatchObject({
      reason: 'platform_mismatch',
      requested_platform: 'Nintendo Game Boy',
    });
    expect(response.body.platforms_available).toContain('Nintendo Game Boy Color');
    expect(response.body.platforms_available).not.toContain('Nintendo Game Boy');
  });

  it('does not silently auto-select when a wrong-platform title has multiple archive platforms', async () => {
    seedIndex();

    const response = await request(createApp())
      .post('/api/local/dewey/search')
      .set('x-scope', 'state')
      .send({ query: 'Sega Genesis Double Dragon' })
      .expect(200);

    expect(response.body.items).toEqual([]);
    expect(response.body.diagnostic).toMatchObject({
      reason: 'platform_mismatch',
      requested_platform: 'Sega Genesis',
    });
    expect(response.body.platforms_available).toEqual(['Arcade', 'Atari Lynx', 'Nintendo Entertainment System']);
  });
});

describe('Gateway telemetry sanitation', () => {
  it('strips null bytes from nested telemetry payload strings', () => {
    const sanitized = sanitizeTelemetryForSupabase({
      message: 'grounding\u0000metadata',
      payload: {
        source: 'google\u0000search',
        chunks: ['safe', 'bad\u0000chunk'],
        nested: {
          value: 'null\u0000byte',
          count: 2,
          enabled: true,
          missing: null,
        },
      },
    });

    expect(sanitized).toEqual({
      message: 'groundingmetadata',
      payload: {
        source: 'googlesearch',
        chunks: ['safe', 'badchunk'],
        nested: {
          value: 'nullbyte',
          count: 2,
          enabled: true,
          missing: null,
        },
      },
    });
  });
});

describe('Gemini adapter grounding', () => {
  it('forwards the grounding switch and exposes grounding metadata', async () => {
    const envSnapshot = {
      SUPABASE_URL: process.env.SUPABASE_URL,
      SUPABASE_SERVICE_ROLE_KEY: process.env.SUPABASE_SERVICE_ROLE_KEY,
      SUPABASE_SERVICE_KEY: process.env.SUPABASE_SERVICE_KEY,
      SUPABASE_ANON_KEY: process.env.SUPABASE_ANON_KEY,
    };
    process.env.SUPABASE_URL = 'https://supabase.example.test';
    process.env.SUPABASE_SERVICE_ROLE_KEY = 'eyJ.test.test';
    delete process.env.SUPABASE_SERVICE_KEY;
    delete process.env.SUPABASE_ANON_KEY;

    try {
      const fetchSpy = jest.spyOn(global, 'fetch').mockResolvedValue(new Response(JSON.stringify({
        id: 'gemini-test',
        model: 'gemini-2.5-pro',
        content: [{ type: 'text', text: '{"items":[]}' }],
        stop_reason: 'end_turn',
        usage: { input_tokens: 4, output_tokens: 5 },
        grounding_metadata: {
          search_queries: ['Robotron history'],
          grounding_chunks: [{ web: { title: 'Robotron source', uri: 'https://example.test/robotron' } }],
          search_entry_point: null,
        },
      }), {
        status: 200,
        headers: { 'content-type': 'application/json' },
      }));

      const result = await geminiChat({
        panel: 'dewey-search',
        grounding: true,
        messages: [{ role: 'user', content: 'Robotron history' }],
      });

      const requestBody = JSON.parse(fetchSpy.mock.calls[0][1].body);
      expect(requestBody.grounding).toBe(true);
      expect(requestBody.panel).toBe('dewey-search');
      expect(result.grounding_metadata).toMatchObject({
        search_queries: ['Robotron history'],
      });
    } finally {
      for (const [key, value] of Object.entries(envSnapshot)) {
        if (value === undefined) delete process.env[key];
        else process.env[key] = value;
      }
    }
  });
});
