#!/usr/bin/env node
import fs from 'node:fs';
import path from 'node:path';
import {
  buildConsoleMediaBundle,
  extractDeweyArtworkSubjectMatch,
  extractSubjectMatch,
  initIndex,
  resolveGameManual,
  resolveGameMedia,
  resolveGameVideo,
  resolvePreferredMedia,
} from '../gateway/services/launchboxIndex.js';
import { getRuntimePaths } from '../gateway/utils/driveDetection.js';
import {
  READY_ARCHIVE_AUDIT_SAMPLE_TITLES,
  READY_ARCHIVE_PLATFORM_ALIAS_ENTRIES,
} from '../shared/deweyReadyArchivePlatforms.js';

const MAX_GAP_ROWS = 40;
const VIDEO_EXTENSIONS = new Set(['.mp4', '.webm', '.mkv', '.avi', '.mov', '.m4v', '.flv']);
const IMAGE_EXTENSIONS = new Set(['.png', '.jpg', '.jpeg', '.webp', '.gif']);
const MANUAL_EXTENSIONS = new Set(['.pdf']);
const PLATFORM_ALIASES = new Map([
  ['nes', 'Nintendo Entertainment System'],
  ['nintendo entertainment system', 'Nintendo Entertainment System'],
  ['snes', 'Super Nintendo Entertainment System'],
  ['super nintendo', 'Super Nintendo Entertainment System'],
  ['super nintendo entertainment system', 'Super Nintendo Entertainment System'],
  ['genesis', 'Sega Genesis'],
  ['sega genesis', 'Sega Genesis'],
  ['mega drive', 'Sega Genesis'],
  ['megadrive', 'Sega Genesis'],
  ['sega mega drive', 'Sega Genesis'],
  ['dreamcast', 'Sega Dreamcast'],
  ['sega dreamcast', 'Sega Dreamcast'],
  ['dc', 'Sega Dreamcast'],
  ['playstation 2', 'Sony Playstation 2'],
  ['playstation2', 'Sony Playstation 2'],
  ['sony playstation 2', 'Sony Playstation 2'],
  ['sony playstation2', 'Sony Playstation 2'],
  ['ps2', 'Sony Playstation 2'],
  ['playstation 3', 'Sony Playstation 3'],
  ['playstation3', 'Sony Playstation 3'],
  ['sony playstation 3', 'Sony Playstation 3'],
  ['sony playstation3', 'Sony Playstation 3'],
  ['ps3', 'Sony Playstation 3'],
  // WHY(DEWEY-PSP-MINIS-CONTRACT-01): audit aliases must mirror resolver
  // truth: PlayStation Minis routes as playable Sony PSP Minis.
  ['sony psp minis', 'Sony PSP Minis'],
  ['psp minis', 'Sony PSP Minis'],
  ['sony playstation minis', 'Sony PSP Minis'],
  ['playstation minis', 'Sony PSP Minis'],
  ['sony playstation mini', 'Sony PSP Minis'],
  ['playstation mini', 'Sony PSP Minis'],
  ['sony minis', 'Sony PSP Minis'],
  ['ps minis', 'Sony PSP Minis'],
  // WHY(DEWEY-PSP-CONTRACT-01): PSP/PlayStation Portable is installed
  // LaunchBox metadata and should audit as a playable platform.
  ['sony psp', 'Sony PSP'],
  ['psp', 'Sony PSP'],
  ['sony playstation portable', 'Sony PSP'],
  ['playstation portable', 'Sony PSP'],
  ['playstation', 'Sony Playstation'],
  ['playstation 1', 'Sony Playstation'],
  ['sony playstation', 'Sony Playstation'],
  ['ps1', 'Sony Playstation'],
  ['psx', 'Sony Playstation'],
  ['ps one', 'Sony Playstation'],
  ['psone', 'Sony Playstation'],
  ['atari 2600', 'Atari 2600'],
  ['2600', 'Atari 2600'],
  ['atari vcs', 'Atari 2600'],
  ['atari 7800', 'Atari 7800'],
  ['7800', 'Atari 7800'],
  ['atari lynx', 'Atari Lynx'],
  ['lynx', 'Atari Lynx'],
  ['atari st', 'Atari ST'],
  ['atarist', 'Atari ST'],
  ['atari 520st', 'Atari ST'],
  ['atari 520 st', 'Atari ST'],
  ['atari 1040st', 'Atari ST'],
  ['atari 1040 st', 'Atari ST'],
  ['atari ste', 'Atari ST'],
  ['atari mega st', 'Atari ST'],
  ['apple ii', 'Apple II'],
  ['apple 2', 'Apple II'],
  ['apple ii plus', 'Apple II'],
  ['apple 2 plus', 'Apple II'],
  ['apple iie', 'Apple II'],
  ['apple 2e', 'Apple II'],
  ['apple iic', 'Apple II'],
  ['apple 2c', 'Apple II'],
  ['sinclair zx spectrum', 'Sinclair ZX Spectrum'],
  ['zx spectrum', 'Sinclair ZX Spectrum'],
  ['spectrum', 'Sinclair ZX Spectrum'],
  ['zx spectrum 48k', 'Sinclair ZX Spectrum'],
  ['zx spectrum 128k', 'Sinclair ZX Spectrum'],
  ['spectrum 48k', 'Sinclair ZX Spectrum'],
  ['spectrum 128k', 'Sinclair ZX Spectrum'],
  ['amstrad cpc', 'Amstrad CPC'],
  ['amstrad cpc 464', 'Amstrad CPC'],
  ['amstrad cpc 664', 'Amstrad CPC'],
  ['amstrad cpc 6128', 'Amstrad CPC'],
  ['cpc', 'Amstrad CPC'],
  ['cpc 464', 'Amstrad CPC'],
  ['cpc464', 'Amstrad CPC'],
  ['cpc 664', 'Amstrad CPC'],
  ['cpc664', 'Amstrad CPC'],
  ['cpc 6128', 'Amstrad CPC'],
  ['cpc6128', 'Amstrad CPC'],
  ['sharp x68000', 'Sharp X68000'],
  ['x68000', 'Sharp X68000'],
  ['x 68000', 'Sharp X68000'],
  ['x68k', 'Sharp X68000'],
  ['microsoft windows 3.x', 'Microsoft Windows 3.x'],
  ['microsoft windows 3x', 'Microsoft Windows 3.x'],
  ['microsoft windows 3 x', 'Microsoft Windows 3.x'],
  ['windows 3.x', 'Microsoft Windows 3.x'],
  ['windows 3x', 'Microsoft Windows 3.x'],
  ['windows 3 x', 'Microsoft Windows 3.x'],
  ['win 3.x', 'Microsoft Windows 3.x'],
  ['win 3x', 'Microsoft Windows 3.x'],
  ['win 3 x', 'Microsoft Windows 3.x'],
  ['win3x', 'Microsoft Windows 3.x'],
  ['windows 3.0', 'Microsoft Windows 3.x'],
  ['windows 3.1', 'Microsoft Windows 3.x'],
  ['windows 3.11', 'Microsoft Windows 3.x'],
  ['win 3.0', 'Microsoft Windows 3.x'],
  ['win 3.1', 'Microsoft Windows 3.x'],
  ['win 3.11', 'Microsoft Windows 3.x'],
  // WHY(DEWEY-MSX2PLUS-CONTRACT-01): audit normalization preserves plus as a
  // word so the MSX2+ archive does not resolve to the plain MSX2 shelf.
  ['microsoft msx2+', 'Microsoft MSX2+'],
  ['microsoft msx 2+', 'Microsoft MSX2+'],
  ['msx2+', 'Microsoft MSX2+'],
  ['msx 2+', 'Microsoft MSX2+'],
  ['microsoft msx2 plus', 'Microsoft MSX2+'],
  ['microsoft msx 2 plus', 'Microsoft MSX2+'],
  ['msx2 plus', 'Microsoft MSX2+'],
  ['msx 2 plus', 'Microsoft MSX2+'],
  ['microsoft msx2', 'Microsoft MSX2'],
  ['microsoft msx 2', 'Microsoft MSX2'],
  ['msx2', 'Microsoft MSX2'],
  ['msx 2', 'Microsoft MSX2'],
  ['microsoft msx', 'Microsoft MSX'],
  ['msx', 'Microsoft MSX'],
  ['msx1', 'Microsoft MSX'],
  ['msx 1', 'Microsoft MSX'],
  ['gba', 'Nintendo Game Boy Advance'],
  ['game boy advance', 'Nintendo Game Boy Advance'],
  ['gameboy advance', 'Nintendo Game Boy Advance'],
  ['nintendo game boy advance', 'Nintendo Game Boy Advance'],
  // WHY(DEWEY-GBC-CONTRACT-01): GBC audit aliases mirror resolver routing and
  // keep bare Nintendo/Color/handheld out of this archive-only shelf.
  ['nintendo game boy color', 'Nintendo Game Boy Color'],
  ['game boy color', 'Nintendo Game Boy Color'],
  ['gameboy color', 'Nintendo Game Boy Color'],
  ['gameboycolor', 'Nintendo Game Boy Color'],
  ['gbc', 'Nintendo Game Boy Color'],
  ['gb', 'Nintendo Game Boy'],
  ['game boy', 'Nintendo Game Boy'],
  ['gameboy', 'Nintendo Game Boy'],
  ['nintendo game boy', 'Nintendo Game Boy'],
  ['gamecube', 'Nintendo GameCube'],
  ['game cube', 'Nintendo GameCube'],
  ['gcn', 'Nintendo GameCube'],
  ['nintendo gamecube', 'Nintendo GameCube'],
  // WHY(DEWEY-N64-CONTRACT-01): audit aliases mirror resolver routing while
  // leaving bare Nintendo and every 64DD spelling for a separate future pass.
  ['nintendo 64', 'Nintendo 64'],
  ['n64', 'Nintendo 64'],
  ['n 64', 'Nintendo 64'],
  // WHY(DEWEY-DS-CONTRACT-01): DS/NDS audit aliases mirror resolver routing
  // while bare Nintendo/handheld and 3DS/DSi stay outside this contract.
  ['nintendo ds', 'Nintendo DS'],
  ['nds', 'Nintendo DS'],
  ['ds', 'Nintendo DS'],
  ['nintendo dual screen', 'Nintendo DS'],
  // WHY(DEWEY-SWITCH-CONTRACT-01): audit aliases mirror resolver routing while
  // Switch 2/eShop/Online, bare Nintendo, and UI action text stay unclaimed.
  ['nintendo switch', 'Nintendo Switch'],
  ['switch', 'Nintendo Switch'],
  // WHY(DEWEY-WII-CONTRACT-01): audit aliases mirror resolver routing while
  // Wii U, WiiWare, bare Nintendo, and motion-control wording stay unclaimed.
  ['nintendo wii', 'Nintendo Wii'],
  ['wii', 'Nintendo Wii'],
  // WHY(DEWEY-WIIWARE-CONTRACT-01): WiiWare is a separate archive-only shelf;
  // base Wii, Wii U, and Wii U Ware remain distinct platform contracts.
  ['nintendo wiiware', 'Nintendo WiiWare'],
  ['nintendo wii ware', 'Nintendo WiiWare'],
  ['wiiware', 'Nintendo WiiWare'],
  ['wii ware', 'Nintendo WiiWare'],
  // WHY(DEWEY-WII-U-WARE-CONTRACT-01): Wii U Ware is a logo-only archive
  // shelf; base Wii, WiiWare, Wii U, and Wii U VC remain separate contracts.
  ['nintendo wii u ware', 'Nintendo Wii U Ware'],
  ['nintendo wiiu ware', 'Nintendo Wii U Ware'],
  ['wii u ware', 'Nintendo Wii U Ware'],
  ['wiiu ware', 'Nintendo Wii U Ware'],
  ['wii uware', 'Nintendo Wii U Ware'],
  ['wiiuware', 'Nintendo Wii U Ware'],
  // WHY(DEWEY-WII-U-VC-CONTRACT-01): Wii U VC is a separate video/logo
  // archive shelf; base Wii, WiiWare, Wii U Ware, and Wii U stay separate.
  ['nintendo wii u vc', 'Nintendo Wii U VC'],
  ['nintendo wiiu vc', 'Nintendo Wii U VC'],
  ['wii u vc', 'Nintendo Wii U VC'],
  ['wiiu vc', 'Nintendo Wii U VC'],
  ['nintendo wii u virtual console', 'Nintendo Wii U VC'],
  ['nintendo wiiu virtual console', 'Nintendo Wii U VC'],
  ['wii u virtual console', 'Nintendo Wii U VC'],
  ['wiiu virtual console', 'Nintendo Wii U VC'],
  // WHY(DEWEY-N64DD-CONTRACT-01): 64DD is a separate archive-only shelf from
  // base N64; bare Nintendo and bare DD remain intentionally unclaimed.
  ['nintendo 64 dd', 'Nintendo 64 DD'],
  ['nintendo 64dd', 'Nintendo 64 DD'],
  ['nintendo 64 disk drive', 'Nintendo 64 DD'],
  ['n64dd', 'Nintendo 64 DD'],
  ['n64 dd', 'Nintendo 64 DD'],
  ['n64 disk drive', 'Nintendo 64 DD'],
  ['64dd', 'Nintendo 64 DD'],
  ['64 dd', 'Nintendo 64 DD'],
  // WHY(DEWEY-TURBOGRAFX-CD-CONTRACT-01): audit aliases must keep CD-ROM2/
  // TurboDuo on the archive-only CD shelf instead of the TG-16 HuCard shelf.
  ['nec turbografx cd', 'NEC TurboGrafx-CD'],
  ['nec turbo grafx cd', 'NEC TurboGrafx-CD'],
  ['turbografx cd', 'NEC TurboGrafx-CD'],
  ['turbografxcd', 'NEC TurboGrafx-CD'],
  ['turbo grafx cd', 'NEC TurboGrafx-CD'],
  ['turbo cd', 'NEC TurboGrafx-CD'],
  ['turbocd', 'NEC TurboGrafx-CD'],
  ['turboduo', 'NEC TurboGrafx-CD'],
  ['turbo duo', 'NEC TurboGrafx-CD'],
  ['pc engine cd', 'NEC TurboGrafx-CD'],
  ['pc engine cd rom2', 'NEC TurboGrafx-CD'],
  ['pc engine super cd rom2', 'NEC TurboGrafx-CD'],
  ['pce cd', 'NEC TurboGrafx-CD'],
  ['pcecd', 'NEC TurboGrafx-CD'],
  ['super cd rom2', 'NEC TurboGrafx-CD'],
  // WHY(DEWEY-SEGA-CD-CONTRACT-01): audit aliases mirror resolver aliases
  // while keeping Genesis/Mega Drive, bare Sega, and bare CD separate.
  ['sega cd', 'Sega CD'],
  ['sega-cd', 'Sega CD'],
  ['segacd', 'Sega CD'],
  ['mega cd', 'Sega CD'],
  ['mega-cd', 'Sega CD'],
  ['megacd', 'Sega CD'],
  ['sega mega cd', 'Sega CD'],
  ['sega mega-cd', 'Sega CD'],
  ['sega megacd', 'Sega CD'],
  // WHY(DEWEY-SATURN-CONTRACT-01): audit aliases mirror resolver routing and
  // intentionally omit bare Sega, SS, ST-V, and Saturn Gun Games.
  ['sega saturn', 'Sega Saturn'],
  ['saturn', 'Sega Saturn'],
  // WHY(DEWEY-JAGUAR-CONTRACT-01): audit aliases mirror the base cartridge
  // resolver contract and intentionally leave Jaguar CD/XJ220/bare Atari out.
  ['atari jaguar', 'Atari Jaguar'],
  ['jaguar', 'Atari Jaguar'],
  // WHY(DEWEY-3DO-CONTRACT-01): audit aliases mirror the base 3DO resolver
  // contract and intentionally omit bare Panasonic, M2, FZ, and company terms.
  ['panasonic 3do', 'Panasonic 3DO'],
  ['3do', 'Panasonic 3DO'],
  ['3do interactive multiplayer', 'Panasonic 3DO'],
  // WHY(DEWEY-TANDY-COCO-CONTRACT-01): audit aliases mirror qualified CoCo
  // resolver routing and intentionally omit bare Tandy/TRS-80/CoCo/Dragon.
  ['tandy trs 80 color computer', 'Tandy TRS-80 Color Computer'],
  ['tandy trs-80 color computer', 'Tandy TRS-80 Color Computer'],
  ['trs 80 color computer', 'Tandy TRS-80 Color Computer'],
  ['trs-80 color computer', 'Tandy TRS-80 Color Computer'],
  ['tandy color computer', 'Tandy TRS-80 Color Computer'],
  ['radio shack color computer', 'Tandy TRS-80 Color Computer'],
  ['tandy coco', 'Tandy TRS-80 Color Computer'],
  ['trs 80 coco', 'Tandy TRS-80 Color Computer'],
  ['trs-80 coco', 'Tandy TRS-80 Color Computer'],
  ['tandy color computer 2', 'Tandy TRS-80 Color Computer'],
  ['tandy color computer 3', 'Tandy TRS-80 Color Computer'],
  ['trs 80 color computer 2', 'Tandy TRS-80 Color Computer'],
  ['trs 80 color computer 3', 'Tandy TRS-80 Color Computer'],
  ['trs-80 color computer 2', 'Tandy TRS-80 Color Computer'],
  ['trs-80 color computer 3', 'Tandy TRS-80 Color Computer'],
  ['radio shack color computer 2', 'Tandy TRS-80 Color Computer'],
  ['radio shack color computer 3', 'Tandy TRS-80 Color Computer'],
  // WHY(DEWEY-XBOX360-CONTRACT-01): audit aliases mirror Xbox 360 resolver
  // routing and intentionally omit base Xbox/One/Series/XBLA/bare Microsoft.
  ['microsoft xbox 360', 'Microsoft Xbox 360'],
  ['xbox 360', 'Microsoft Xbox 360'],
  ['xbox360', 'Microsoft Xbox 360'],
  ['x360', 'Microsoft Xbox 360'],
  // WHY(DEWEY-XBOX-CONTRACT-01): audit aliases mirror base Xbox routing and
  // intentionally omit Xbox 360/One/Series, XBLA, and bare Microsoft.
  ['microsoft xbox', 'Microsoft Xbox'],
  ['xbox', 'Microsoft Xbox'],
  ['original xbox', 'Microsoft Xbox'],
  ['xbox classic', 'Microsoft Xbox'],
  // WHY(DEWEY-MASTER-SYSTEM-CONTRACT-01): audit aliases mirror resolver
  // aliases while leaving bare Sega/Mark III out of the base SMS contract.
  ['sega master system', 'Sega Master System'],
  ['master system', 'Sega Master System'],
  ['sms', 'Sega Master System'],
  ['sega mark iii', 'Sega Master System'],
  ['sega mark 3', 'Sega Master System'],
  // WHY(DEWEY-GAME-GEAR-CONTRACT-01): audit aliases mirror resolver aliases
  // while leaving bare Sega/GG out of the handheld archive contract.
  ['sega game gear', 'Sega Game Gear'],
  ['game gear', 'Sega Game Gear'],
  // WHY(DEWEY-COLECOVISION-CONTRACT-01): audit aliases mirror the resolver
  // contract and intentionally leave bare Coleco/ADAM/Telstar unclaimed.
  ['colecovision', 'ColecoVision'],
  ['coleco vision', 'ColecoVision'],
  // WHY(DEWEY-WONDERSWAN-COLOR-CONTRACT-01): audit aliases mirror the
  // resolver contract and keep Color/WSC separate from base WonderSwan.
  ['wonderswan color', 'WonderSwan Color'],
  ['wonder swan color', 'WonderSwan Color'],
  ['bandai wonderswan color', 'WonderSwan Color'],
  ['bandai wonder swan color', 'WonderSwan Color'],
  ['wsc', 'WonderSwan Color'],
  // WHY(DEWEY-WONDERSWAN-CONTRACT-01): audit aliases mirror the base resolver
  // contract and intentionally leave WS/SwanCrystal/bare Bandai unclaimed.
  ['wonderswan', 'WonderSwan'],
  ['wonder swan', 'WonderSwan'],
  ['bandai wonderswan', 'WonderSwan'],
  ['bandai wonder swan', 'WonderSwan'],
  ['nec turbografx 16', 'NEC TurboGrafx-16'],
  ['turbografx 16', 'NEC TurboGrafx-16'],
  ['turbo grafx 16', 'NEC TurboGrafx-16'],
  ['turbografx', 'NEC TurboGrafx-16'],
  ['turbo grafx', 'NEC TurboGrafx-16'],
  ['tg16', 'NEC TurboGrafx-16'],
  ['tg 16', 'NEC TurboGrafx-16'],
  ['pc engine', 'NEC TurboGrafx-16'],
  ['commodore 64', 'Commodore 64'],
  ['commodore64', 'Commodore 64'],
  ['c64', 'Commodore 64'],
  ['microsoft ms dos', 'Microsoft MS-DOS'],
  ['microsoft msdos', 'Microsoft MS-DOS'],
  ['ms dos', 'Microsoft MS-DOS'],
  ['msdos', 'Microsoft MS-DOS'],
  ['dos', 'Microsoft MS-DOS'],
  ['commodore amiga cd32', 'Commodore Amiga CD32'],
  ['amiga cd32', 'Commodore Amiga CD32'],
  ['commodore cd32', 'Commodore Amiga CD32'],
  ['cd32', 'Commodore Amiga CD32'],
  ['cd 32', 'Commodore Amiga CD32'],
  ['commodore amiga', 'Commodore Amiga'],
  ['amiga', 'Commodore Amiga'],
  ['amiga 500', 'Commodore Amiga'],
  ['a500', 'Commodore Amiga'],
  ['amiga 600', 'Commodore Amiga'],
  ['a600', 'Commodore Amiga'],
  ['amiga 1200', 'Commodore Amiga'],
  ['a1200', 'Commodore Amiga'],
]);

for (const { platform, aliases } of READY_ARCHIVE_PLATFORM_ALIAS_ENTRIES) {
  for (const alias of aliases) {
    // WHY(DEWEY-READY-ARCHIVE-BATCH-01): audit aliases must mirror resolver
    // aliases so archive-only checks target the exact Dewey shelf.
    PLATFORM_ALIASES.set(normalizeKey(alias), platform);
  }
}

const CONTRACT_SAMPLE_TITLES_BY_PLATFORM = new Map([
  ['Nintendo Entertainment System', [
    'Super Mario Bros. 3',
    'Stadium Events',
    'Little Samson',
    'Panic Restaurant',
    'Cheetahmen II',
    'DuckTales',
    'The Legend of Zelda',
  ]],
  ['Super Nintendo Entertainment System', [
    'Super Mario World',
    'The Legend of Zelda: A Link to the Past',
    'Super Metroid',
    'Donkey Kong Country',
    'Street Fighter II',
    'NBA Jam',
    'Chrono Trigger',
  ]],
  ['Nintendo 64', [
    'GoldenEye',
    'Super Mario 64',
    'The Legend of Zelda - Ocarina of Time',
    'Mario Kart 64',
    'The Legend of Zelda - Majora\'s Mask',
    'Banjo-Kazooie',
    'Star Fox 64',
    'Perfect Dark',
  ]],
  ['Nintendo 64 DD', [
    'F-Zero X Expansion Kit',
    'Mario Artist Paint Studio',
    'Mario Artist Polygon Studio',
    'Mario Artist Talent Studio',
    'Mario Artist Communication Kit',
    'Sim City 64',
    'Doshin the Giant',
    'RandnetDD Disk',
  ]],
  ['Nintendo DS', [
    'New Super Mario Bros.',
    'Mario Kart DS',
    'The Legend of Zelda - Phantom Hourglass',
    'Pokemon Diamond',
    'Brain Age - Train Your Brain in Minutes a Day!',
    'Animal Crossing - Wild World',
    'Castlevania - Dawn of Sorrow',
    'Nintendogs',
  ]],
  ['Nintendo Switch', [
    'The Legend of Zelda - Breath of the Wild',
    'Super Mario Odyssey',
    'Mario Kart 8 Deluxe',
    'Animal Crossing - New Horizons',
    'Bayonetta',
    'Celeste',
    'Super Mario RPG',
    'Axiom Verge',
  ]],
  ['Nintendo Wii', [
    'Wii Sports',
    'Super Mario Galaxy',
    'The Legend of Zelda - Twilight Princess',
    'Metroid Prime Trilogy',
    'Mario Kart Wii',
    'Super Smash Bros. Brawl',
    'Wii Play',
    'Xenoblade Chronicles',
  ]],
  ['Nintendo WiiWare', [
    'World of Goo',
    'Alien Crush Returns',
    'Adventure Island - The Beginning',
    '2 Fast 4 Gnomz',
    'Castlevania - The Adventure ReBirth',
    '3D Pixel Racing',
    'LostWinds',
    'Zombie Panic in Wonderland',
  ]],
  ['Nintendo Wii U Ware', [
    'Axiom Verge',
    '1001 Spikes',
    '140',
    '6180 The Moon',
    '3Souls',
    '8Bit Hero',
    'Art of Balance',
    'Armikrog',
  ]],
  ['Nintendo Wii U VC', [
    'Earthbound',
    'Donkey Kong 64',
    'The Adventures of Bayou Billy',
    'Balloon Fight',
    'Castlevania',
    'Golden Sun',
    'The Legend of Zelda - A Link to the Past',
    'Mario Kart DS',
  ]],
  ['Nintendo Game Boy Color', [
    'Pokemon Crystal',
    'Pokemon Gold Version',
    'Super Mario Bros. Deluxe',
    'Tetris DX',
    'Wario Land 3',
    'The Legend of Zelda - Oracle of Ages',
    'The Legend of Zelda - Link\'s Awakening DX',
    'Pokemon Trading Card Game',
  ]],
  ['Sega Genesis', [
    'Sonic the Hedgehog',
    'Streets of Rage 2',
    'Golden Axe',
    'Altered Beast',
    'Mortal Kombat',
    'NBA Jam',
    'Phantasy Star IV',
    'Shinobi III',
  ]],
  ['Sega Dreamcast', [
    'Sonic Adventure',
    'Crazy Taxi',
    'Soulcalibur',
    'Shenmue',
    'Marvel vs. Capcom 2',
    'Ready 2 Rumble Boxing',
    'Virtua Tennis',
    'The House of the Dead 2',
    'Jet Set Radio',
    'Skies of Arcadia',
    'Resident Evil Code: Veronica',
    'Power Stone',
  ]],
  ['Sony PSP', [
    'Tekken 6',
    'God of War: Ghost of Sparta',
    'Need for Speed: Most Wanted 5-1-0',
    'Steambot Chronicles: Battle Tournament',
  ]],
  ['Sony PSP Minis', [
    'History: Ice Road Truckers',
    'Zombie Tycoon',
    'Where Is My Heart?',
    'Wizorb',
  ]],
  ['Sony Playstation', [
    'Final Fantasy VII',
    'Metal Gear Solid',
    'Castlevania: Symphony of the Night',
    'Crash Bandicoot',
    'Resident Evil',
    'Tekken 3',
    'Ridge Racer',
    'Tomb Raider',
    "Tony Hawk's Pro Skater 2",
    'Xenogears',
    'Suikoden II',
    'Gran Turismo',
  ]],
  ['Sony Playstation 2', [
    'Grand Theft Auto: San Andreas',
    'Metal Gear Solid 2',
    'Metal Gear Solid 3',
    'Final Fantasy X',
    'Kingdom Hearts',
    'God of War',
    'Shadow of the Colossus',
    'Gran Turismo 3',
    'Tekken Tag Tournament',
    "Tony Hawk's Pro Skater 3",
    'Devil May Cry',
    'Jak and Daxter',
  ]],
  ['Sony Playstation 3', [
    'Batman: Arkham Asylum',
    'God of War III',
    'Grand Theft Auto V',
    'Uncharted 2: Among Thieves',
    "Uncharted 3: Drake's Deception",
    "Demon's Souls",
    'LittleBigPlanet',
    'NBA Jam',
    'Ridge Racer 7',
    'SoulCalibur IV',
    "Assassin's Creed II",
    'Battlefield 3',
  ]],
  ['Atari 2600', [
    'Pac-Man',
    'Space Invaders',
    'Asteroids',
    'Missile Command',
    'Centipede',
    'Donkey Kong',
    'Frogger',
    'Q*bert',
    'Adventure',
    'Pitfall!',
  ]],
  ['Atari 7800', [
    'Galaga',
    'Food Fight',
    'Robotron: 2084',
    'Ms. Pac-Man',
    'Asteroids',
    'Centipede',
    'Dig Dug',
    'Joust',
    'Donkey Kong',
    'Pole Position II',
    'Ballblazer',
    'Super Huey UH-1X',
  ]],
  ['Panasonic 3DO', [
    'Alone in the Dark',
    'Road Rash',
    'Gex',
    'BattleSport',
    'Brain Dead 13',
    'Blade Force',
    '3D Atlas',
    '20th Century Video Almanac',
  ]],
  ['Tandy TRS-80 Color Computer', [
    'Dungeons of Daggorath',
    'Frogger',
    'Mega-Bug',
    'Megabug',
    'Zaxxon',
    'The Black Sanctum',
    'Demon Attack',
    'Rampage',
  ]],
  ['Atari Lynx', [
    'California Games',
    'Blue Lightning',
    "Chip's Challenge",
    'Electrocop',
    'Gates of Zendocon',
    'Klax',
    'Rampage',
    'Rygar: Legendary Warrior',
    'Ninja Gaiden',
    'Raiden',
    'Double Dragon',
    'NFL Football',
  ]],
  ['Atari ST', [
    '1943 - The Battle of Midway',
    'The Addams Family',
    'Alien Storm',
    '221b Baker Street',
    '3D Construction Kit',
    'Airball',
    'Arkanoid',
    "The Bard's Tale - Tales of the Unknown",
  ]],
  ['Apple II', [
    'Karateka',
    "The Bard's Tale",
    'Prince of Persia',
    '221b Baker Street',
    'Akalabeth - World of Doom',
    'Castle Wolfenstein',
    'Ultima IV - Quest of the Avatar',
    'Wizardry',
  ]],
  ['Sinclair ZX Spectrum', [
    'Knight Lore',
    'Alien 8',
    'Sabre Wulf',
    'Bubble Bobble',
    'La Abadia del Crimen',
    'Abu Simbel Profanation',
    '1942',
    'Cauldron II - The Pumpkin Strikes Back',
  ]],
  ['Amstrad CPC', [
    '1942',
    '3D Snooker',
    'The Addams Family',
    '10th Frame',
    '180',
    'Afterburner',
    'Ace of Aces',
    'Action Fighter',
  ]],
  ['Sharp X68000', [
    'Akumajou Dracula',
    'A-Jax',
    'The 4th Unit',
    '38 Man Kilo No Kokuu',
    '3 Danhenkei Meka Fuzzy',
    '2096 AD',
    'Alien Syndrome',
    'Air Hork',
  ]],
  ['Microsoft Windows 3.x', [
    'Bad Mojo',
    '3-D Ultra Pinball',
    'The Adventure of Hyperman',
    'After Dark 3.2',
    '101 Dalmatians - Escape From DeVil Manor',
    '3D Maze',
    'Alien Arcade',
    'Atmoids',
  ]],
  ['Microsoft MSX', [
    '1942',
    'Antarctic Adventure',
    'The Chess Game',
    "B.C.'s Quest for Tires",
    'Alien 8',
    'Bomber Man',
    'Boulder Dash',
    'Circus Charlie',
  ]],
  ['Microsoft MSX2', [
    '1942',
    'Aleste',
    'Arkanoid II - Revenge of Doh',
    'The Cockpit',
    'Bubble Bobble',
    'Contra',
    'Crimson',
    'Daikoukai Jidai',
  ]],
  ['Microsoft MSX2+', [
    'Space Manbow',
    'Gradius III Legends',
    'Arc',
    'Barunba',
    'D.C. Connection',
    'F-1 Spirit 3D Special',
    'Golvellius II',
    'Aura Battle Dunbine',
  ]],
  ['Nintendo Game Boy Advance', [
    'Metroid Fusion',
    'Metroid: Zero Mission',
    'The Legend of Zelda: The Minish Cap',
    'Mario Kart: Super Circuit',
    'Sonic Advance',
    'Castlevania: Aria of Sorrow',
    'Pokemon: Leaf Green Version',
    'Mega Man Battle Network',
    'Advance Wars',
    'Super Mario Advance 4: Super Mario Bros. 3',
  ]],
  ['Nintendo Game Boy', [
    'Tetris',
    'Super Mario Land',
    'Super Mario Land 2: 6 Golden Coins',
    "The Legend of Zelda: Link's Awakening",
    'Metroid II: Return of Samus',
    "Kirby's Dream Land",
    'Donkey Kong',
    'Pac-Man',
    'Dr. Mario',
    'Wario Land: Super Mario Land 3',
  ]],
  ['Nintendo GameCube', [
    'Super Smash Bros. Melee',
    'Metroid Prime',
    'The Legend of Zelda: The Wind Waker',
    'Super Mario Sunshine',
    "Luigi's Mansion",
    'Resident Evil 4',
    'F-Zero GX',
    'Paper Mario: The Thousand-Year Door',
    'Mario Kart: Double Dash!!',
    'Pikmin',
    "Eternal Darkness: Sanity's Requiem",
    'Skies of Arcadia Legends',
  ]],
  ['NEC TurboGrafx-16', [
    "Bonk's Adventure",
    "Bonk's Revenge",
    'Blazing Lazers',
    'R-Type',
    'Splatterhouse',
    'Ninja Spirit',
    "Galaga '90",
    'Military Madness',
    "Devil's Crush: Naxat Pinball",
    'Neutopia',
    'Dungeon Explorer',
    'Air Zonk',
  ]],
  ['NEC TurboGrafx-CD', [
    'Akumajou Dracula X - Chi no Rondo',
    'Gate of Thunder',
    'R-Type Complete',
    'Lords of Thunder',
    'Ys Book I & II - Ancient Ys Vanished',
    'Bonk 3 - Bonk\'s Big Adventure',
    'Gradius II - Gofer no Yabou',
    'Spriggan Mark 2',
  ]],
  ['Sega CD', [
    'Sonic CD',
    'Batman Returns',
    'Ecco the Dolphin',
    'Iron Helix',
    'Jaguar XJ220',
    'Dracula Unleashed',
    'Lunar - Eternal Blue',
    'Snatcher',
    'Popful Mail',
    'Dark Wizard',
  ]],
  ['Sega Saturn', [
    'NiGHTS into Dreams',
    'Panzer Dragoon',
    'Virtua Fighter 2',
    'Daytona USA',
    'Guardian Heroes',
    'Astal',
    'Albert Odyssey - Legend of Eldean',
    'Sega Rally Championship',
  ]],
  ['Atari Jaguar', [
    'Alien vs Predator',
    'Tempest 2000',
    'Rayman',
    'Doom',
    'Cybermorph',
    'Iron Soldier',
    'Raiden',
    'Wolfenstein 3D',
  ]],
  ['Microsoft Xbox', [
    'Halo 2',
    'Fable',
    'Ninja Gaiden',
    'Project Gotham Racing',
    'Jet Set Radio Future',
    '007 - Agent Under Fire',
    'Advent Rising',
    'Alien Hominid',
  ]],
  ['Microsoft Xbox 360', [
    'Halo 3',
    'Halo Reach',
    'Gears of War 3',
    'Red Dead Redemption',
    'Project Gotham Racing 4',
    'Bayonetta',
    'Dante\'s Inferno',
    'Fable II',
  ]],
  ['Sega Master System', [
    'Alex Kidd in Miracle World',
    'Phantasy Star',
    'Wonder Boy III - The Dragon\'s Trap',
    'The Addams Family',
    '20 em 1',
    'Zaxxon 3-D',
    'Sonic The Hedgehog',
    'Shinobi',
  ]],
  ['Sega Game Gear', [
    'Sonic The Hedgehog',
    'Shinobi',
    'The Addams Family',
    'Sonic Chaos',
    'Aerial Assault',
    'Aladdin',
    'Alien Syndrome',
    '5 in 1 Funpak',
  ]],
  ['ColecoVision', [
    'Donkey Kong',
    'Zaxxon',
    'Q*bert',
    'Venture',
    'The Dam Busters',
    'H.E.R.O.',
    '2010: The Graphic Action Game',
    "Smurf: Rescue in Gargamel's Castle",
  ]],
  ['WonderSwan', [
    'GunPey',
    'Klonoa Moonlight Museum',
    'Rockman & Forte',
    'Makaimura',
    'Chocobo',
    'Anchorz Field',
    'Armored Unit',
    'Beatmania',
  ]],
  ['WonderSwan Color', [
    'Final Fantasy',
    'Dicing Knight',
    'Golden Axe',
    'Digital Monster Card Game',
    'Blue Wing Blitz',
    'Arc the Lad',
    'Guilty Gear Petit',
    'Front Mission',
  ]],
  ['Commodore 64', [
    'The Last Ninja',
    'Impossible Mission',
    'Boulder Dash',
    'Elite',
    'Maniac Mansion',
    'International Karate',
    'Wizball',
  ]],
  ['Commodore Amiga', [
    'Shadow of the Beast',
    'Lemmings',
    'Turrican II',
    'The Secret of Monkey Island',
    'Cannon Fodder',
    'Another World',
    'Alien Breed',
    'Sensible Soccer',
    'Speedball 2',
  ]],
  ['Commodore Amiga CD32', [
    'Alien Breed 3D',
    'Cannon Fodder',
    'Banshee',
    'Battletoads',
    'Beneath A Steel Sky',
    'Brian the Lion',
    'Pinball Fantasies',
    'Super Stardust',
  ]],
  ['Microsoft MS-DOS', [
    '1000 Miglia',
    'The 11th Hour',
    '1942 The Pacific Air War',
    '1869',
    '10Rogue',
    '1 Ton',
    '007 - Licence to Kill',
    '1830 Railroads & Robber Barons',
  ]],
]);

for (const [platform, sampleTitles] of READY_ARCHIVE_AUDIT_SAMPLE_TITLES.entries()) {
  // WHY(DEWEY-READY-ARCHIVE-BATCH-01): each remaining clean shelf gets a small
  // deterministic smoke set without expanding this legacy audit table by hand.
  CONTRACT_SAMPLE_TITLES_BY_PLATFORM.set(platform, sampleTitles);
}

function hasFlag(flag) {
  return process.argv.slice(2).includes(flag);
}

function argValue(name) {
  const args = process.argv.slice(2);
  const index = args.indexOf(name);
  return index >= 0 ? args[index + 1] || '' : '';
}

function resolveAuditPlatform() {
  const raw = argValue('--platform') || process.env.DEWEY_AUDIT_PLATFORM || 'Nintendo Entertainment System';
  const normalized = normalizeKey(raw);
  return PLATFORM_ALIASES.get(normalized) || raw;
}

const PLATFORM = resolveAuditPlatform();
const CONTRACT_SAMPLE_TITLES = CONTRACT_SAMPLE_TITLES_BY_PLATFORM.get(PLATFORM) || [];
const ARCHIVE_ONLY_AUDIT = hasFlag('--archive-only');
const DEWEY_ARTWORK_PLATFORM_ALIASES = new Map([
  // WHY(DEWEY-PSP-MINIS-CONTRACT-01): runtime/playable platform is Sony PSP
  // Minis, but the inherited local artwork folder remains Sony Playstation Minis.
  ['Sony PSP Minis', 'Sony Playstation Minis'],
]);
const DEWEY_IMAGE_INDEX_PATH = process.env.DEWEY_IMAGE_INDEX_PATH ||
  path.join(process.cwd(), 'backend', 'data', 'dewey_image_index.json');
const DEWEY_KNOWLEDGE_INDEX_PATH = process.env.DEWEY_KNOWLEDGE_INDEX_PATH ||
  path.join(process.cwd(), 'backend', 'data', 'dewey_knowledge_index.json');

function deweyArtworkPlatformForAudit(platform = PLATFORM) {
  return DEWEY_ARTWORK_PLATFORM_ALIASES.get(platform) || platform;
}

function decodeXml(value = '') {
  return String(value)
    .replace(/&amp;/g, '&')
    .replace(/&lt;/g, '<')
    .replace(/&gt;/g, '>')
    .replace(/&quot;/g, '"')
    .replace(/&apos;/g, "'");
}

function readTag(block = '', tag = '') {
  const match = block.match(new RegExp(`<${tag}>([\\s\\S]*?)</${tag}>`, 'i'));
  return decodeXml(match?.[1] || '').trim();
}

function parsePlatformGames(platformsDir, platform) {
  const xmlPath = path.join(platformsDir, `${platform}.xml`);
  if (!fs.existsSync(xmlPath)) {
    throw new Error(`Platform XML not found: ${xmlPath}`);
  }

  const xml = fs.readFileSync(xmlPath, 'utf8');
  const games = [];
  const gameBlocks = xml.match(/<Game>[\s\S]*?<\/Game>/gi) || [];
  for (const block of gameBlocks) {
    const title = readTag(block, 'Title');
    if (!title) continue;
    games.push({
      title,
      platform: readTag(block, 'Platform') || platform,
      applicationPath: readTag(block, 'ApplicationPath'),
      developer: readTag(block, 'Developer'),
      publisher: readTag(block, 'Publisher'),
      releaseDate: readTag(block, 'ReleaseDate'),
      genre: readTag(block, 'Genre'),
      notes: readTag(block, 'Notes'),
    });
  }
  return games.filter(game => game.platform === platform);
}

function normalizeKey(value = '') {
  return String(value)
    .toLowerCase()
    .replace(/&/g, ' and ')
    // WHY(DEWEY-MSX2PLUS-CONTRACT-01): plus-bearing platform names must remain
    // distinguishable from non-plus MSX2 during audit alias resolution.
    .replace(/\+/g, ' plus ')
    .replace(/[_:.,'`"]/g, ' ')
    .replace(/[^a-z0-9]+/g, ' ')
    .replace(/\s+/g, ' ')
    .trim();
}

function knowledgeDocumentsForPlatform(platform) {
  if (!fs.existsSync(DEWEY_KNOWLEDGE_INDEX_PATH)) {
    return { status: 'missing', documents: [] };
  }

  try {
    const payload = JSON.parse(fs.readFileSync(DEWEY_KNOWLEDGE_INDEX_PATH, 'utf8'));
    const documents = Array.isArray(payload.games)
      ? payload.games
      : (payload.games && typeof payload.games === 'object' ? Object.values(payload.games) : []);
    return {
      status: 'ok',
      documents: documents.filter(document => document?.platform === platform),
    };
  } catch (error) {
    return { status: 'load_failed', error: error?.message || String(error), documents: [] };
  }
}

function documentHasImageType(document = {}, imageType = '') {
  const wanted = normalizeKey(imageType);
  return (Array.isArray(document.images) ? document.images : []).some(image =>
    normalizeKey(image.typeKey || image.type || image.media_type || image.folder) === wanted
  );
}

function printKnowledgeCoverage(platform) {
  const knowledge = knowledgeDocumentsForPlatform(platform);
  if (knowledge.status !== 'ok') {
    console.log(`Dewey KB: status=${knowledge.status}${knowledge.error ? `, error=${knowledge.error}` : ''}`);
    return;
  }

  const rows = knowledge.documents;
  const box = rows.filter(document => documentHasImageType(document, 'Box - Front')).length;
  const disc = rows.filter(document => documentHasImageType(document, 'Disc')).length;
  const screenshot = rows.filter(document => documentHasImageType(document, 'Screenshot - Gameplay')).length;
  const video = rows.filter(document => Array.isArray(document.videos) && document.videos.length > 0).length;
  console.log(`Dewey KB: games=${rows.length}, box_front=${box}, gameplay_video=${video}, disc=${disc}, gameplay_screenshot=${screenshot}`);
}

function stripExtension(value = '') {
  return String(value).replace(/\.[^.]+$/, '');
}

function stripMediaIndex(value = '') {
  // WHY(DEWEY-CONSOLE-AUDIT-03): LaunchBox media counters use separators such
  // as "-01"; a bare title number is often the real sequel number, as in
  // "Jumping Flash! 2.pdf", and must not satisfy a request for part one.
  return String(value).replace(/[._-]\d{1,3}$/i, '');
}

function stripTrailingParentheticalVariant(value = '') {
  let cleaned = String(value || '').trim();
  while (true) {
    const nextValue = cleaned.replace(/\s*\([^)]*\)\s*$/i, '').trim();
    if (nextValue === cleaned) return cleaned;
    cleaned = nextValue;
  }
}

function reorderTrailingArticle(value = '') {
  const match = String(value || '').trim().match(/^(.+),\s*(the|a|an)$/i);
  return match ? `${match[2]} ${match[1]}` : '';
}

function titleAliases(title = '') {
  const aliases = new Set();
  const add = value => {
    const normalized = normalizeKey(value);
    if (normalized) aliases.add(normalized);
  };
  add(title);
  add(title.replace(/^the\s+/i, ''));
  if (/^the legend of zelda$/i.test(title)) add('zelda');
  return aliases;
}

function filenameAliases(filename = '') {
  const cleaned = stripTrailingParentheticalVariant(stripMediaIndex(stripExtension(filename)));
  const aliases = new Set();
  const add = value => {
    const normalized = normalizeKey(value);
    if (normalized) aliases.add(normalized);
  };
  add(cleaned);
  add(reorderTrailingArticle(cleaned));
  return aliases;
}

function collectFiles(root, extensions) {
  if (!root || !fs.existsSync(root)) return [];
  const files = [];
  const stack = [root];
  while (stack.length) {
    const current = stack.pop();
    let entries = [];
    try {
      entries = fs.readdirSync(current, { withFileTypes: true });
    } catch (error) {
          console.warn(`[Dewey Media Audit] Skipping unreadable directory for ${PLATFORM}: ${current} (${error.message})`);
      continue;
    }
    for (const entry of entries) {
      const fullPath = path.join(current, entry.name);
      if (entry.isDirectory()) {
        stack.push(fullPath);
        continue;
      }
      if (entry.isFile() && extensions.has(path.extname(entry.name).toLowerCase())) {
        files.push({ name: entry.name, fullPath });
      }
    }
  }
  return files;
}

function hasMatchingFile(files, title) {
  const wanted = titleAliases(title);
  return files.some(file => {
    for (const alias of filenameAliases(file.name)) {
      if (wanted.has(alias)) return true;
    }
    return false;
  });
}

function buildDiskMediaIndex(paths) {
  const deweyArtworkPlatform = deweyArtworkPlatformForAudit();
  const launchboxBoxFront = collectFiles(
    path.join(paths.launchboxImages, PLATFORM, 'Box - Front'),
    IMAGE_EXTENSIONS,
  );
  const deweyBoxFront = collectFiles(
    path.join(paths.driveRoot, 'Dewey Images Artwork for Arcade Assistant General Questions', deweyArtworkPlatform, 'Box - Front'),
    IMAGE_EXTENSIONS,
  );
  const launchboxVideos = collectFiles(path.join(paths.launchboxVideos, PLATFORM), VIDEO_EXTENSIONS);
  const deweyVideos = collectFiles(
    path.join(paths.driveRoot, 'Dewey Images Artwork for Arcade Assistant General Questions', deweyArtworkPlatform, 'Video - Snap'),
    VIDEO_EXTENSIONS,
  );
  return {
    box: [...launchboxBoxFront, ...deweyBoxFront],
    video: [...launchboxVideos, ...deweyVideos],
    manual: collectFiles(path.join(paths.launchboxManuals, PLATFORM), MANUAL_EXTENSIONS),
  };
}

function countDistinctMediaTitles(files = []) {
  const titles = new Set();
  for (const file of files) {
    for (const alias of filenameAliases(file.name)) {
      if (alias) titles.add(alias);
    }
  }
  return titles.size;
}

function printDeweyArtworkCoverage(paths, platform) {
  const deweyArtworkPlatform = deweyArtworkPlatformForAudit(platform);
  const root = path.join(paths.driveRoot, 'Dewey Images Artwork for Arcade Assistant General Questions', deweyArtworkPlatform);
  if (!fs.existsSync(root)) {
    console.log('Dewey artwork: status=missing_platform_folder');
    return;
  }

  const box = collectFiles(path.join(root, 'Box - Front'), IMAGE_EXTENSIONS);
  const video = collectFiles(path.join(root, 'Video - Snap'), VIDEO_EXTENSIONS);
  const disc = collectFiles(path.join(root, 'Disc'), IMAGE_EXTENSIONS);
  const screenshot = collectFiles(path.join(root, 'Screenshot - Gameplay'), IMAGE_EXTENSIONS);
  const titleScreen = collectFiles(path.join(root, 'Screenshot - Game Title'), IMAGE_EXTENSIONS);
  const logo = collectFiles(path.join(root, 'Clear Logo'), IMAGE_EXTENSIONS);
  const archiveFiles = collectFiles(root, new Set([...IMAGE_EXTENSIONS, ...VIDEO_EXTENSIONS])).length;
  // WHY(DEWEY-TGCD-AUDIT-01): CD archive folders include supporting media such
  // as backs, spines, fanart, banners, and marquees; keep core resolver media
  // separate so the audit does not under-report the full source archive.
  const coreMediaFiles = box.length + video.length + disc.length + screenshot.length + titleScreen.length + logo.length;
  const bridgedFolder = deweyArtworkPlatform !== platform ? `folder=${deweyArtworkPlatform}, ` : '';
  console.log(
    'Dewey artwork: ' +
    bridgedFolder +
    `archive_files=${archiveFiles}, core_media_files=${coreMediaFiles}, ` +
    `box_front_files=${box.length}, box_front_titles=${countDistinctMediaTitles(box)}, ` +
    `gameplay_video_files=${video.length}, gameplay_video_titles=${countDistinctMediaTitles(video)}, ` +
    `disc_files=${disc.length}, disc_titles=${countDistinctMediaTitles(disc)}, ` +
    `gameplay_screenshot_files=${screenshot.length}, gameplay_screenshot_titles=${countDistinctMediaTitles(screenshot)}, ` +
    `title_screen_files=${titleScreen.length}, title_screen_titles=${countDistinctMediaTitles(titleScreen)}, ` +
    `clear_logo_files=${logo.length}, clear_logo_titles=${countDistinctMediaTitles(logo)}`,
  );
}

function getDeweyImageIndexEntries(payload = {}) {
  if (Array.isArray(payload)) return payload;
  if (Array.isArray(payload.entries)) return payload.entries;
  if (payload.entries && typeof payload.entries === 'object') return Object.values(payload.entries);
  if (Array.isArray(payload.images)) return payload.images;
  return [];
}

function archiveState(found) {
  return {
    resolverFound: Boolean(found),
    resolverMismatch: false,
    missing: false,
  };
}

function loadArchiveOnlyRows(platform) {
  if (!fs.existsSync(DEWEY_IMAGE_INDEX_PATH)) {
    throw new Error(`Dewey image index not found: ${DEWEY_IMAGE_INDEX_PATH}`);
  }

  const payload = JSON.parse(fs.readFileSync(DEWEY_IMAGE_INDEX_PATH, 'utf8'));
  const titleBuckets = new Map();
  for (const entry of getDeweyImageIndexEntries(payload)) {
    if (normalizeKey(entry?.platform) !== normalizeKey(platform)) continue;
    if (entry?.source_tree && entry.source_tree !== 'dewey_artwork') continue;
    const titleKey = normalizeKey(entry.title_key || entry.game_title || entry.filename);
    if (!titleKey) continue;
    const bucket = titleBuckets.get(titleKey) || {
      title: stripTrailingParentheticalVariant(stripMediaIndex(stripExtension(entry.game_title || entry.filename || titleKey))),
      box: false,
      titleScreen: false,
      logo: false,
      video: false,
    };
    const mediaType = normalizeKey(entry.image_type_key || entry.image_type);
    const mediaKind = normalizeKey(entry.media_kind);
    if (mediaType === 'box front') bucket.box = true;
    if (mediaType === 'screenshot game title') bucket.titleScreen = true;
    if (mediaType === 'clear logo') bucket.logo = true;
    // WHY(DEWEY-C64-AUDIT-01): the C64 archive has Video - Snap clips but no
    // LaunchBox video folder; index media_kind is the local truth here.
    if (mediaType === 'video snap' || mediaKind === 'video') bucket.video = true;
    titleBuckets.set(titleKey, bucket);
  }

  return Array.from(titleBuckets.values())
    .sort((left, right) => left.title.localeCompare(right.title))
    .map(row => ({
      title: row.title,
      source: 'dewey_archive_index',
      box: archiveState(row.box),
      titleScreen: archiveState(row.titleScreen),
      logo: archiveState(row.logo),
      video: archiveState(row.video),
      manual: archiveState(false),
    }));
}

function summarizeKind(rows, kind) {
  const found = rows.filter(row => row[kind].resolverFound).length;
  const mismatch = rows.filter(row => row[kind].resolverMismatch).length;
  const missing = rows.filter(row => row[kind].missing).length;
  return { found, mismatch, missing };
}

function printGapRows(rows, kind, label) {
  const gaps = rows.filter(row => row[kind].resolverMismatch || row[kind].missing);
  if (!gaps.length) return;
  console.log(`\n${label} gaps (${gaps.length}):`);
  for (const row of gaps.slice(0, MAX_GAP_ROWS)) {
    const reason = row[kind].resolverMismatch ? 'resolver_mismatch' : 'missing_file';
    console.log(`- ${reason}: ${row.title}`);
  }
  if (gaps.length > MAX_GAP_ROWS) {
    console.log(`- ... ${gaps.length - MAX_GAP_ROWS} more`);
  }
}

function resolverStateLabel(state = {}) {
  if (state.resolverFound) return 'found';
  if (state.resolverMismatch) return 'resolver_mismatch';
  return 'missing';
}

function sampleMediaState(found) {
  return {
    resolverFound: Boolean(found),
    resolverMismatch: false,
    missing: !found,
  };
}

function artworkOnlySampleRow(title = '') {
  const query = `${title} ${PLATFORM}`;
  const match = extractDeweyArtworkSubjectMatch(query);
  if (!match.game) return null;

  const media = resolvePreferredMedia(match.game, query);
  const bundle = buildConsoleMediaBundle(match.game, query, {
    primaryMedia: media.primaryMedia,
    primaryVideo: media.primaryVideo,
    images: media.images,
    videos: media.videos,
  });
  const contextMedia = Array.isArray(bundle.contextMedia) ? bundle.contextMedia : [];
  // WHY(DEWEY-CONSOLE-AUDIT-02): production SNES can have verified Dewey media
  // without a playable LaunchBox XML row; samples must mirror app resolution.
  return {
    title: match.game.title || title,
    source: match.mediaOnlyArchiveMatch ? 'artwork_only' : 'resolver',
    box: sampleMediaState(contextMedia.some(asset => asset.kind === 'image' && asset.folder === 'Box - Front')),
    titleScreen: sampleMediaState(contextMedia.some(asset => asset.kind === 'image' && asset.folder === 'Screenshot - Game Title')),
    logo: sampleMediaState(contextMedia.some(asset => asset.kind === 'image' && asset.folder === 'Clear Logo')),
    video: sampleMediaState(contextMedia.some(asset => asset.kind === 'video')),
    manual: sampleMediaState(Array.isArray(bundle.manuals) && bundle.manuals.length > 0),
  };
}

function resolverSampleRow(title = '') {
  const query = `${title} ${PLATFORM}`;
  const match = extractSubjectMatch(query);
  if (!match.game || match.game.platform !== PLATFORM) return null;

  const media = resolvePreferredMedia(match.game, query);
  const bundle = buildConsoleMediaBundle(match.game, query, {
    primaryMedia: media.primaryMedia,
    primaryVideo: media.primaryVideo,
    images: media.images,
    videos: media.videos,
  });
  const contextMedia = Array.isArray(bundle.contextMedia) ? bundle.contextMedia : [];
  return {
    title: match.game.title || title,
    source: match.matchStrategy && match.matchStrategy !== 'exact_or_alias' ? match.matchStrategy : '',
    box: sampleMediaState(contextMedia.some(asset => asset.kind === 'image' && asset.folder === 'Box - Front')),
    titleScreen: sampleMediaState(contextMedia.some(asset => asset.kind === 'image' && asset.folder === 'Screenshot - Game Title')),
    logo: sampleMediaState(contextMedia.some(asset => asset.kind === 'image' && asset.folder === 'Clear Logo')),
    video: sampleMediaState(contextMedia.some(asset => asset.kind === 'video')),
    manual: sampleMediaState(Array.isArray(bundle.manuals) && bundle.manuals.length > 0),
  };
}

function printContractSamples(rows) {
  if (!CONTRACT_SAMPLE_TITLES.length) return;
  const rowsByTitle = new Map(rows.map(row => [normalizeKey(row.title), row]));
  console.log(`\n${PLATFORM} contract samples:`);
  for (const title of CONTRACT_SAMPLE_TITLES) {
    const row = ARCHIVE_ONLY_AUDIT
      ? (resolverSampleRow(title) || artworkOnlySampleRow(title) || rowsByTitle.get(normalizeKey(title)))
      : (rowsByTitle.get(normalizeKey(title)) || resolverSampleRow(title) || artworkOnlySampleRow(title));
    if (!row) {
      console.log(`- ${title}: not_in_platform_xml`);
      continue;
    }
    const sourceLabel = row.source ? `, source=${row.source}` : '';
    if (ARCHIVE_ONLY_AUDIT) {
      console.log(
        `- ${row.title}: box=${resolverStateLabel(row.box)}, ` +
        `video=${resolverStateLabel(row.video)}, title_screen=${resolverStateLabel(row.titleScreen)}, ` +
        `logo=${resolverStateLabel(row.logo)}${sourceLabel}`,
      );
      continue;
    }
    console.log(
      `- ${row.title}: box=${resolverStateLabel(row.box)}, ` +
      `video=${resolverStateLabel(row.video)}, manual=${resolverStateLabel(row.manual)}${sourceLabel}`,
    );
  }
}

function mediaState({ resolverFound, diskFound }) {
  return {
    resolverFound,
    diskFound,
    // WHY(DEWEY-CONSOLE-AUDIT-01): a disk hit with no resolver hit is the exact
    // failure class from the Zelda screenshot, so separate it from ordinary gaps.
    resolverMismatch: Boolean(diskFound && !resolverFound),
    missing: Boolean(!diskFound && !resolverFound),
  };
}

async function main() {
  const paths = getRuntimePaths();
  if (!paths.driveRoot) {
    throw new Error(`AA_DRIVE_ROOT is not configured; cannot audit Dewey archive media for ${PLATFORM}`);
  }
  if (!ARCHIVE_ONLY_AUDIT && !paths.launchboxPlatforms) {
    throw new Error(`AA_DRIVE_ROOT is not configured; cannot audit LaunchBox media for ${PLATFORM}`);
  }

  await initIndex({ preferBackendSnapshot: false });
  const games = ARCHIVE_ONLY_AUDIT ? [] : parsePlatformGames(paths.launchboxPlatforms, PLATFORM);
  const diskMedia = ARCHIVE_ONLY_AUDIT ? null : buildDiskMediaIndex(paths);

  const rows = ARCHIVE_ONLY_AUDIT ? loadArchiveOnlyRows(PLATFORM) : games.map(game => {
    const images = resolveGameMedia(game);
    const video = resolveGameVideo(game);
    const manual = resolveGameManual(game);
    const boxFound = images.some(asset => asset.kind === 'image' && asset.folder === 'Box - Front');
    return {
      title: game.title,
      box: mediaState({
        resolverFound: boxFound,
        diskFound: hasMatchingFile(diskMedia.box, game.title),
      }),
      video: mediaState({
        resolverFound: Boolean(video?.url),
        diskFound: hasMatchingFile(diskMedia.video, game.title),
      }),
      manual: mediaState({
        resolverFound: Boolean(manual?.url),
        diskFound: hasMatchingFile(diskMedia.manual, game.title),
      }),
    };
  });

  console.log('Dewey console media audit');
  console.log(`Platform: ${PLATFORM}`);
  if (ARCHIVE_ONLY_AUDIT) {
    console.log('Mode: archive-only Dewey artwork index');
  }
  // WHY(DEWEY-PS-KB-02): PlayStation-family KB coverage is much larger than the
  // installed LaunchBox ROM subsets, so the audit reports both sources side by side.
  if (ARCHIVE_ONLY_AUDIT || PLATFORM === 'Sony Playstation' || PLATFORM === 'Sony Playstation 2' || PLATFORM === 'Sony Playstation 3') {
    printKnowledgeCoverage(PLATFORM);
  }
  printDeweyArtworkCoverage(paths, PLATFORM);
  console.log(`Games: ${rows.length}`);
  const mediaKinds = ARCHIVE_ONLY_AUDIT
    ? [
        ['box', 'Box - Front'],
        ['video', 'Gameplay Video'],
        ['titleScreen', 'Title Screen'],
        ['logo', 'Clear Logo'],
      ]
    : [
        ['box', 'Box - Front'],
        ['video', 'Gameplay Video'],
        ['manual', 'Manual PDF'],
      ];
  for (const [kind, label] of mediaKinds) {
    const summary = summarizeKind(rows, kind);
    console.log(`${label}: resolver_found=${summary.found}, resolver_mismatch=${summary.mismatch}, missing=${summary.missing}`);
  }
  for (const [kind, label] of mediaKinds) {
    printGapRows(rows, kind, label);
  }
  printContractSamples(rows);

  const mismatchCount = rows.reduce((count, row) => (
    count + mediaKinds.reduce((kindCount, [kind]) => kindCount + Number(row[kind]?.resolverMismatch), 0)
  ), 0);
  const missingCount = rows.reduce((count, row) => (
    count + mediaKinds.reduce((kindCount, [kind]) => kindCount + Number(row[kind]?.missing), 0)
  ), 0);

  if (hasFlag('--fail-on-gaps') && (mismatchCount || missingCount)) {
    process.exitCode = 1;
  }
}

main().catch(error => {
  console.error('[Dewey Media Audit] failed:', error?.message || error);
  process.exitCode = 2;
});
