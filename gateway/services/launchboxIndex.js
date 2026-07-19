/**
 * launchboxIndex.js — LaunchBox Library Index Service
 *
 * Loads FastAPI's normalized LaunchBox snapshot first, then falls back to XML.
 * Builds an in-memory Map for O(1) game lookups by normalized title.
 * Resolves image paths deterministically using the canonical <Title> field.
 *
 * Two-layer architecture:
 *   Layer 1: XML → identity, metadata, MissingImage flags
 *   Layer 2: Filesystem → actual media files
 */

import fs from 'fs';
import path from 'path';
import { fileURLToPath } from 'url';
import { loadTitleAliases } from './titleAliasResolver.js';
import { isConsoleContractPlatform } from './deweyPlatformContracts.js';
import { requireDriveRoot } from '../utils/driveDetection.js';
import {
  READY_ARCHIVE_PLATFORM_ALIAS_ENTRIES,
  READY_ARCHIVE_PLATFORM_KEY_SET,
  canonicalReadyArchivePlatform,
  cleanupReadyArchiveTitle,
  normalizeReadyArchiveText,
  readyArchivePlatformContractForValue,
  readyArchiveMediaPriority,
} from '../../shared/deweyReadyArchivePlatforms.js';

const __filename = fileURLToPath(import.meta.url);
const __dirname = path.dirname(__filename);

// ── Configuration ──────────────────────────────────────────────────────────
const APP_ROOT = path.resolve(__dirname, '..', '..');
const DEWEY_IMAGE_INDEX_PATH = process.env.DEWEY_IMAGE_INDEX_PATH
  ? path.resolve(process.env.DEWEY_IMAGE_INDEX_PATH)
  : path.join(APP_ROOT, 'backend', 'data', 'dewey_image_index.json');
const DEWEY_KNOWLEDGE_INDEX_PATH = process.env.DEWEY_KNOWLEDGE_INDEX_PATH
  ? path.resolve(process.env.DEWEY_KNOWLEDGE_INDEX_PATH)
  : path.join(APP_ROOT, 'backend', 'data', 'dewey_knowledge_index.json');
const LIBRARY_ROOTS = [
  'Dewey Images Artwork for Arcade Assistant General Questions/',
  'LaunchBox/Images/',
  'LaunchBox/Videos/',
  'LaunchBox/Manuals/',
];
let launchboxPaths = null;
let deweyArtworkRoot = null;

// ponytail: Dewey artwork is a second image store alongside LaunchBox images.
// It lives at 'W:\Arcade Assistant Master Build\Dewey Images Artwork...' and is
// served by Express at /api/dewey/artwork. We probe the same candidates as server.js.
function getDeweyArtworkRoot() {
  if (deweyArtworkRoot !== undefined) return deweyArtworkRoot;
  try {
    const driveRoot = requireDriveRoot();
    const candidates = [
      path.join(driveRoot, 'Arcade Assistant Master Build', 'Dewey Images Artwork for Arcade Assistant General Questions'),
      path.join(driveRoot, 'Dewey Images Artwork for Arcade Assistant General Questions'),
    ];
    deweyArtworkRoot = candidates.find(p => fs.existsSync(p)) || null;
  } catch {
    deweyArtworkRoot = null;
  }
  return deweyArtworkRoot;
}


function getLaunchboxPaths() {
  if (launchboxPaths) return launchboxPaths;
  try {
    const launchboxRoot = path.join(requireDriveRoot(), 'LaunchBox');
    launchboxPaths = {
      launchboxRoot,
      platformsDir: path.join(launchboxRoot, 'Data', 'Platforms'),
      imagesRoot: path.join(launchboxRoot, 'Images'),
      videosRoot: path.join(launchboxRoot, 'Videos'),
      manualsRoot: path.join(launchboxRoot, 'Manuals')
    };
    return launchboxPaths;
  } catch (error) {
    console.warn('[LaunchBox Index] Drive root unavailable; index will stay empty until configured:', error.message);
    return null;
  }
}

// Image types to resolve, in priority order
const IMAGE_TYPES = [
  { folder: 'Console Photo',            label: 'Console Photo', missingFlag: null },
  { folder: 'Controller',               label: 'Controller', missingFlag: null },
  { folder: 'Accessories',              label: 'Accessories', missingFlag: null },
  { folder: 'Box - Front',              label: 'Box Art',   missingFlag: 'missingBoxFront' },
  { folder: 'Box - Back',               label: 'Back Cover', missingFlag: null },
  { folder: 'Box - 3D',                 label: '3D Box Art', missingFlag: null },
  { folder: 'Box - Spine',              label: 'Box Spine',  missingFlag: null },
  { folder: 'Box - Full',               label: 'Full Cover', missingFlag: null },
  { folder: 'Cart - Front',             label: 'Cartridge',  missingFlag: null },
  { folder: 'Cart - Back',              label: 'Cartridge Back', missingFlag: null },
  { folder: 'Cart - 3D',                label: '3D Cartridge', missingFlag: null },
  { folder: 'Disc',                     label: 'Disc',       missingFlag: null },
  { folder: 'Arcade - Cabinet',         label: 'Cabinet',   missingFlag: null },
  { folder: 'Arcade - Control Panel',   label: 'Control Panel', missingFlag: null },
  { folder: 'Arcade - Controls Information', label: 'Controls Information', missingFlag: null },
  { folder: 'Arcade - Circuit Board',   label: 'Circuit Board', missingFlag: null },
  { folder: 'Clear Logo',               label: 'Logo',      missingFlag: 'missingClearLogo' },
  { folder: 'Arcade - Marquee',         label: 'Marquee',   missingFlag: 'missingMarquee' },
  { folder: 'Advertisement Flyer - Front', label: 'Advertisement Flyer', missingFlag: null },
  { folder: 'Advertisement Flyer - Back', label: 'Advertisement Flyer Back', missingFlag: null },
  { folder: 'Banner',                   label: 'Banner',    missingFlag: 'missingBanner' },
  { folder: 'Screenshot - Gameplay',    label: 'Screenshot', missingFlag: 'missingScreenshot' },
  { folder: 'Screenshot - Game Title',  label: 'Title Screen', missingFlag: null },
  { folder: 'Fanart - Box - Front',     label: 'Fanart Box Art', missingFlag: null },
  { folder: 'Fanart - Cart - Front',    label: 'Fanart Cartridge', missingFlag: null },
  { folder: 'Fanart - Disc',            label: 'Fanart Disc', missingFlag: null },
  { folder: 'Fanart - Background',      label: 'Fanart',    missingFlag: 'missingBackground' },
];

const ARCADE_GALLERY_MEDIA_TYPES = [
  // WHY(DEWEY-GALLERY-ORDER): Greg's rule — one interaction = the COMPLETE cabinet.
  // Order tells the physical story: the machine, the game playing, the controls, the sign, the guts inside.
  { folder: 'Arcade - Cabinet', label: 'Cabinet', kind: 'image' },
  { folder: 'Video - Snap', label: 'Gameplay Video', kind: 'video' },
  { folder: 'Video', label: 'Gameplay Video', kind: 'video' },
  { folder: 'Arcade - Marquee', label: 'Marquee', kind: 'image' },
  { folder: 'Arcade - Control Panel', label: 'Control Panel', kind: 'image' },
  { folder: 'Arcade - Controls Information', label: 'Controls Information', kind: 'image' },
  { folder: 'Advertisement Flyer - Front', label: 'Advertisement Flyer', kind: 'image' },
  { folder: 'Advertisement Flyer - Back', label: 'Advertisement Flyer Back', kind: 'image' },
  { folder: 'Arcade - Circuit Board', label: 'Circuit Board', kind: 'image' },
  { folder: 'Screenshot - Gameplay', label: 'Gameplay Screenshot', kind: 'image' },
  { folder: 'Screenshot - Game Title', label: 'Title Screen', kind: 'image' },
  { folder: 'Clear Logo', label: 'Logo', kind: 'image' },
];
const GENERIC_ARCADE_GALLERY_SUBJECTS = new Set([
  'a',
  'arcade',
  'arcade cabinet',
  'arcade cabinets',
  'arcade game',
  'arcade games',
  'cabinet',
  'cabinets',
  'game',
  'games',
  'machine',
  'machines',
  't',
]);

// File suffixes to try when constructing image paths
const IMAGE_SUFFIXES = ['-01.png', '-02.png', '-01.jpg', '-02.jpg', '.png', '.jpg'];
const VIDEO_SUFFIXES = ['-01.mp4', '-02.mp4', '.mp4', '-01.webm', '.webm', '-01.mkv', '.mkv', '-01.avi', '.avi'];
const VIDEO_EXTENSIONS = new Set(['.mp4', '.webm', '.mkv', '.avi']);
const MANUAL_EXTENSIONS = new Set(['.pdf']);
const CONSOLE_CONTEXT_MEDIA_FOLDERS = [
  'Box - Front',
  'Screenshot - Gameplay',
  'Clear Logo',
  'Box - Back',
  'Cart - Front',
  'Disc',
];
const PS2_CONTEXT_MEDIA_FOLDERS = [
  'Box - Front',
  'Disc',
  'Screenshot - Gameplay',
  'Clear Logo',
  'Box - Back',
];
const PS3_CONTEXT_MEDIA_FOLDERS = [
  'Box - Front',
  'Disc',
  'Screenshot - Gameplay',
  'Clear Logo',
  'Box - Back',
];
const C64_CONTEXT_MEDIA_FOLDERS = [
  'Box - Front',
  'Screenshot - Game Title',
  'Clear Logo',
];
const AMIGA_CONTEXT_MEDIA_FOLDERS = [
  'Box - Front',
  'Clear Logo',
];
const AMIGA_CD32_CONTEXT_MEDIA_FOLDERS = [
  'Box - Front',
  'Screenshot - Game Title',
  'Clear Logo',
];
const MSDOS_CONTEXT_MEDIA_FOLDERS = [
  'Clear Logo',
];
const DOSBOX_CONTEXT_MEDIA_FOLDERS = [
  'Clear Logo',
];
const OPENBOR_CONTEXT_MEDIA_FOLDERS = [
  'Clear Logo',
];
const ATARI_ST_CONTEXT_MEDIA_FOLDERS = [
  'Box - Front',
  'Screenshot - Gameplay',
  'Screenshot - Game Title',
  'Clear Logo',
];
const APPLE_II_CONTEXT_MEDIA_FOLDERS = [
  'Box - Front',
  'Clear Logo',
];
const ZX_SPECTRUM_CONTEXT_MEDIA_FOLDERS = [
  'Box - Front',
  'Screenshot - Game Title',
  'Screenshot - Gameplay',
  'Clear Logo',
];
const AMSTRAD_CPC_CONTEXT_MEDIA_FOLDERS = [
  'Box - Front',
  'Clear Logo',
];
const SHARP_X68000_CONTEXT_MEDIA_FOLDERS = [
  'Box - Front',
  'Screenshot - Game Title',
  'Clear Logo',
];
const WINDOWS3X_CONTEXT_MEDIA_FOLDERS = [
  'Clear Logo',
];
const MSX_CONTEXT_MEDIA_FOLDERS = [
  'Box - Front',
  'Clear Logo',
];
const MSX2_CONTEXT_MEDIA_FOLDERS = [
  'Clear Logo',
];
const MSX2_PLUS_CONTEXT_MEDIA_FOLDERS = [
  'Box - Front',
  'Clear Logo',
];
const TURBOGRAFX_CD_CONTEXT_MEDIA_FOLDERS = [
  'Box - Front',
  'Screenshot - Game Title',
  'Disc',
  'Clear Logo',
];
const SEGA_CD_CONTEXT_MEDIA_FOLDERS = [
  'Box - Front',
  'Screenshot - Game Title',
  'Disc',
  'Clear Logo',
];
const SEGA_SATURN_CONTEXT_MEDIA_FOLDERS = [
  'Box - Front',
  'Screenshot - Game Title',
  'Clear Logo',
];
const ATARI_JAGUAR_CONTEXT_MEDIA_FOLDERS = [
  'Box - Front',
  'Screenshot - Game Title',
  'Clear Logo',
];
const PANASONIC_3DO_CONTEXT_MEDIA_FOLDERS = [
  'Box - Front',
  'Clear Logo',
];
const TANDY_COCO_CONTEXT_MEDIA_FOLDERS = [
  'Screenshot - Game Title',
  'Clear Logo',
];
const MICROSOFT_XBOX_CONTEXT_MEDIA_FOLDERS = [
  'Box - Front',
  'Screenshot - Game Title',
  'Clear Logo',
];
const MICROSOFT_XBOX_360_CONTEXT_MEDIA_FOLDERS = [
  'Box - Front',
  'Screenshot - Game Title',
  'Disc',
  'Clear Logo',
];
const MASTER_SYSTEM_CONTEXT_MEDIA_FOLDERS = [
  'Box - Front',
  'Screenshot - Game Title',
  'Clear Logo',
];
const GAME_GEAR_CONTEXT_MEDIA_FOLDERS = [
  'Box - Front',
  'Clear Logo',
];
const COLECOVISION_CONTEXT_MEDIA_FOLDERS = [
  'Box - Front',
  'Screenshot - Game Title',
  'Clear Logo',
];
const MATTEL_INTELLIVISION_CONTEXT_MEDIA_FOLDERS = [
  'Box - Front',
  'Clear Logo',
];
const WONDERSWAN_CONTEXT_MEDIA_FOLDERS = [
  'Box - Front',
  'Screenshot - Game Title',
  'Clear Logo',
];
const WONDERSWAN_COLOR_CONTEXT_MEDIA_FOLDERS = [
  'Box - Front',
  'Screenshot - Game Title',
  'Clear Logo',
];
const N64_CONTEXT_MEDIA_FOLDERS = [
  'Box - Front',
  'Screenshot - Game Title',
  'Clear Logo',
];
const NINTENDO_DS_CONTEXT_MEDIA_FOLDERS = [
  'Box - Front',
  'Screenshot - Game Title',
  'Clear Logo',
];
const NINTENDO_SWITCH_CONTEXT_MEDIA_FOLDERS = [
  'Box - Front',
  'Screenshot - Game Title',
  'Screenshot - Gameplay',
  'Cart - Front',
  'Clear Logo',
];
const NINTENDO_WII_CONTEXT_MEDIA_FOLDERS = [
  'Box - Front',
  'Screenshot - Game Title',
  'Disc',
  'Clear Logo',
];
const NINTENDO_WIIWARE_CONTEXT_MEDIA_FOLDERS = [
  'Box - Front',
  'Clear Logo',
];
const NINTENDO_WII_U_WARE_CONTEXT_MEDIA_FOLDERS = [
  'Clear Logo',
];
const NINTENDO_WII_U_VC_CONTEXT_MEDIA_FOLDERS = [
  'Clear Logo',
];
const GAME_BOY_COLOR_CONTEXT_MEDIA_FOLDERS = [
  'Box - Front',
  'Screenshot - Game Title',
  'Clear Logo',
];
const N64DD_CONTEXT_MEDIA_FOLDERS = [
  'Box - Front',
  'Clear Logo',
];
const VISUAL_INTENT_RE = /\b(show me|show a|need to see|can i see|picture|pictures|image|images|photo|photos|look(?:ed)? like|what (?:does|did) .* look like|what (?:does|did) it look like|video|gameplay|footage|clip|trailer|screen recording|how it plays|how does it play|playing|game playing|show it moving)\b/i;
const VISUAL_OVERVIEW_RE = /\b(picture|pictures|image|images|photo|photos|look(?:ed)? like|what (?:does|did) .* look like|what (?:does|did) it look like)\b/i;
const VIDEO_INTENT_RE = /\b(video(?:\s*snap)?|snap|footage|clip|trailer|screen recording|play\b.{0,60}\bvideo|show(?:\s+me)?\s+(?:it|the game)?\s*moving)\b/i;
const STILL_IMAGE_INTENT_RE = /\b(screen\s*shot|screenshots?|picture|pictures|image|images|photo|photos|still|stills|freeze\s*frame)\b/i;
const GAMEPLAY_VIDEO_INTENT_RE = /\b(gameplay|game\s*play|how it plays|how does it play|how the game plays|show(?:\s+me)?\s+how\s+(?:it|the game)\s+plays?|playing|game playing|show(?:\s+me)?\s+(?:it|the game)?\s*moving)\b/i;
const EXPLICIT_GAMEPLAY_VISUAL_RE = /\b(gameplay|screen\s*shot|screenshots?|how it plays|how does it play|playing|game playing|show(?:\s+me)?\s+(?:it|the game)?\s*moving)\b/i;
const VIDEO_SNAP_RE = /\b(video\s*-\s*snap|video snap|snap video)\b/i;
const TITLE_SCREEN_RE = /\b(title screen|attract screen|start screen|screenshot\s*-\s*game\s*title|game title screenshot)\b/i;
const DEFAULT_VISUAL_OVERVIEW_FOLDERS = ['Arcade - Cabinet', 'Box - Front', 'Screenshot - Gameplay', 'Screenshot - Game Title'];
const GAMEPLAY_SCREENSHOT_RE = /\b(gameplay screenshot|gameplay screen shot|screenshot\s*-\s*gameplay|screenshot\s*-\s*game\s*play)\b/i;
const CONTROL_PANEL_RE = /\b(arcade panel|control panel|controls panel)\b/i;
const CABINET_RE = /\b(cabinet|machine|upright|cocktail cabinet|red tent|physical machine|side art|sideart|side panel|side artwork)\b/i;
const MARQUEE_RE = /\b(marquee|signage|top signage|top sign)\b/i;
const CONTROLS_RE = /\b(controls information|controls|buttons|joystick|how to play)\b/i;
const CONTROLLER_RE = /\b(controller|gamepad|control pad)\b/i;
const ACCESSORIES_RE = /\b(accessor(?:y|ies)|zapper|light\s*gun|lightgun|r\.?\s*o\.?\s*b\.?|power pad)\b/i;
const BOX_3D_RE = /\b(3d box|box\s*-\s*3d|box 3d)\b/i;
const BOX_BACK_RE = /\b(back cover|rear cover|box\s*-\s*back|box back|back box)\b/i;
const BOX_SPINE_RE = /\b(box\s*-\s*spine|box spine|spine)\b/i;
const BOX_FULL_RE = /\b(box\s*-\s*full|box full|full box|full cover)\b/i;
const BOX_ART_RE = /\b(box art|cover art|front cover|box\s*-\s*front|box front|cover)\b/i;
const CART_3D_RE = /\b(3d cart|3d cartridge|cart\s*-\s*3d|cart 3d|cartridge 3d)\b/i;
const CART_BACK_RE = /\b(back cart|back cartridge|cart\s*-\s*back|cart back|cartridge back)\b/i;
const CART_RE = /\b(cartridge|cart|cart\s*-\s*front|cart front|cartridge front)\b/i;
const DISC_RE = /\b(?:disc\s*-\s*front|disk\s*-\s*front|disc|disk|dvd)\b/i;
// WHY(DEWEY-SEGA-CD-CONTRACT-01): bare "CD" is often part of a title or
// platform name (Sonic CD, Sega CD); only media-qualified CD wording requests disc art.
const CD_DISC_MEDIA_RE = /\b(?:cd\s*(?:-| )?front|cd\s+(?:art|image|photo|picture|scan)|(?:art|image|photo|picture|scan)\s+(?:of\s+)?(?:the\s+)?cd)\b/i;
const TURBOGRAFX_CD_PLATFORM_PHRASE_RE = /\b(?:nec\s+)?(?:turbografx\s*-?\s*cd|turbografxcd|turbo\s*grafx\s*-?\s*cd|turbo\s*cd|turbocd|turbo\s*duo|turboduo|pc\s*engine\s*(?:super\s*)?cd(?:\s*-\s*rom\s*2|\s*rom\s*2)?|pc\s*-\s*engine\s*cd|pce\s*-\s*cd|pce\s*cd|pcecd|super\s*cd\s*-\s*rom\s*2|super\s*cd\s*rom\s*2)\b/i;
const SEGA_CD_PLATFORM_PHRASE_RE = /\b(?:sega\s*-?\s*cd|segacd|mega\s*-?\s*cd|megacd|sega\s+mega\s*-?\s*cd|sega\s+megacd)\b/i;
const N64DD_PLATFORM_PHRASE_RE = /\b(?:nintendo\s*64\s*(?:dd|disk\s*drive)|n64\s*(?:dd|disk\s*drive)|64\s*dd)\b/i;
const RANDNETDD_DISK_TITLE_RE = /\brandnet\s*dd\s+disk\b/i;
const LOGO_RE = /\b(clear logo|logo|title logo)\b/i;
const FANART_BOX_RE = /\b(fan\s*art\s*-\s*box\s*-\s*front|fanart\s*-\s*box\s*-\s*front|fan\s*art box|fanart box)\b/i;
const FANART_CART_RE = /\b(fan\s*art\s*-\s*cart\s*-\s*front|fanart\s*-\s*cart\s*-\s*front|fan\s*art cart|fanart cart)\b/i;
const FANART_DISC_RE = /\b(fan\s*art\s*-\s*disc|fanart\s*-\s*disc|fan\s*art disc|fanart disc)\b/i;
const FANART_RE = /\b(fan art|fanart|atmosphere|background)\b/i;
const FLYER_RE = /\b(flyer|advertisement|promo art|promotional art)\b/i;
const CONSOLE_PHOTO_RE = /\b(console\s+photo|console|system)\b/i;

// ── Index Storage ──────────────────────────────────────────────────────────
// Primary index: normalizedTitle → GameRecord
const gameIndex = new Map();
const deweyImageIndex = new Map();
const deweyMediaTitleIndex = new Map();
const deweyKnowledgeTitleIndex = new Map();
const titleCandidates = new Map();
const platformTitleIndex = new Map();
const platformHintIndex = new Map();
const videoManifest = new Map();
const manualManifest = new Map();
// Platform list for logging
const platformStats = [];
const staleIndexedImageBucketsLogged = new Set();
let videoManifestStats = { files: 0, platforms: 0, status: 'unbuilt' };
let videoManifestBuilt = false;
let manualManifestStats = { files: 0, platforms: 0, status: 'unbuilt' };
let manualManifestBuilt = false;
let indexReady = false;
let indexSource = 'uninitialized';
let indexError = '';
let backendSnapshotMeta = null;
let deweyImageIndexMtimeMs = 0;
let deweyKnowledgeIndexMtimeMs = 0;
let deweyKnowledgeStats = { status: 'unbuilt', games: 0, platforms: 0, sourcePath: DEWEY_KNOWLEDGE_INDEX_PATH };
let sortedDeweyMediaTitles = [];

export class LaunchBoxIndexNotReadyError extends Error {
  constructor(details = {}) {
    super('LaunchBox index is not ready for arcade gallery resolution');
    this.name = 'LaunchBoxIndexNotReadyError';
    this.code = 'launchbox_index_not_ready';
    this.status = 503;
    this.details = details;
  }
}

const ROMAN_NUMERAL_SUFFIX_ALIASES = new Map([
  ['i', '1'],
  ['ii', '2'],
  ['iii', '3'],
  ['iv', '4'],
  ['v', '5'],
  ['vi', '6'],
  ['vii', '7'],
  ['viii', '8'],
  ['ix', '9'],
  ['x', '10'],
]);

// ── Normalization ──────────────────────────────────────────────────────────

/**
 * Normalize a game title for index lookup.
 * Strips punctuation, collapses whitespace, lowercases.
 * "Pac-Man" and "Pac Man" and "pac man" all → "pac man"
 */
function normalizeKey(title) {
  return (title || '')
    .toLowerCase()
    .replace(/&/g, ' and ')
    // WHY(DEWEY-MSX2PLUS-CONTRACT-01): plus-bearing platform names must not
    // collapse into their non-plus siblings during archive/platform matching.
    .replace(/\+/g, ' plus ')
    .replace(/[^a-z0-9\s]/g, '')   // strip all punctuation
    .replace(/\s+/g, ' ')          // collapse whitespace
    .trim();
}

const RK_ARCADE_QUALIFIER_RE = /\br\s*\.?\s*k\s*\.?\b/gi;
const RK_ARCADE_MEDIA_CONTEXT_RE = /\b(?:arcade|cabinet|machine|upright|marquee|control\s*panel|controls?\s*panel|side\s*art|bezel)\b/i;
const TITLE_MATCH_FILLER_RE = /\b(?:this\s+one|that\s+one|this\s+game|that\s+game)\b/gi;

function normalizeQueryForTitleMatching(query = '') {
  const raw = String(query || '').replace(/&/g, ' and ');
  // WHY(DEWEY-NES-CONTRACT-01): conversational filler like "this one" matched
  // the PlayStation title "One" before the real NES title phrase was scanned.
  const withoutFiller = raw.replace(TITLE_MATCH_FILLER_RE, ' ');
  return withoutFiller.replace(RK_ARCADE_QUALIFIER_RE, (match, offset) => {
    const contextWindow = raw.slice(Math.max(0, offset - 48), offset + match.length + 48);
    // WHY(DEWEY-RK-01): Greg's screenshot/STT path used "R.K. Cabinet" as
    // an arcade-cabinet qualifier; outside media wording, keep RK literal.
    return RK_ARCADE_MEDIA_CONTEXT_RE.test(contextWindow) ? 'arcade' : match;
  });
}

function getTrailingRomanNumeralAlias(normalizedTitle = '') {
  const match = String(normalizedTitle || '').match(/^(.+?)\s+(i|ii|iii|iv|v|vi|vii|viii|ix|x)$/i);
  if (!match) return '';

  const baseTitle = normalizeKey(match[1]);
  const arabicValue = ROMAN_NUMERAL_SUFFIX_ALIASES.get(String(match[2] || '').toLowerCase());
  if (!baseTitle || !arabicValue || !/[a-z]/.test(baseTitle)) return '';

  // WHY(DEWEY-WIRE-02): only suffix aliases turn "Street Fighter II" into "Street Fighter 2"; numeric titles like "1942" stay literal.
  return `${baseTitle} ${arabicValue}`;
}

function getTitleAliases(title = '') {
  const aliases = new Set();
  const raw = String(title || '').trim();
  const normalized = normalizeKey(raw);
  if (!normalized) return [];

  const addAlias = (value = '', { allowSingleToken = true } = {}) => {
    const alias = normalizeKey(value);
    if (!alias || alias.length < 4 || alias === normalized) return;
    if (!allowSingleToken && !alias.includes(' ')) return;
    aliases.add(alias);

    const romanAlias = getTrailingRomanNumeralAlias(alias);
    if (romanAlias && romanAlias !== normalized) {
      aliases.add(romanAlias);
    }
  };

  const beforeColon = normalizeKey(raw.split(/\s*:\s*/)[0] || '');
  // WHY(DEWEY-RESOLVE-01): "History: Ice Road Truckers" generated the alias
  // "history", so a generic "some history" request rendered the wrong card.
  addAlias(beforeColon, { allowSingleToken: false });

  const withoutVsPrefix = normalized.replace(/^vs\s+/, '').trim();
  // WHY(DEWEY-ARTWORK-VERIFY-01): explicit arcade/VS wording still needs
  // "Vs." variants to be discoverable after the bare NES default changed.
  addAlias(withoutVsPrefix);

  const withoutTrailingNumber = normalized.replace(/\s+\d{4}$/, '').trim();
  addAlias(withoutTrailingNumber);

  const romanAlias = getTrailingRomanNumeralAlias(normalized);
  if (romanAlias && romanAlias !== normalized) aliases.add(romanAlias);

  for (const [alias, canonical] of Object.entries(loadTitleAliases())) {
    if (normalizeKey(canonical) !== normalized) continue;
    // WHY(DEWEY-PACMAN-ALIAS-01): common STT/spelling variants like
    // "Ms. Packman" must resolve through the curated alias ledger, not fuzzy title guessing.
    addAlias(alias);
  }

  // WHY(DEWEY-ARTWORK-01): people ask "Zelda NES" for the original
  // "The Legend of Zelda"; platform context then disambiguates it from later Zelda titles.
  if (/^(the\s+)?legend of zelda\b/.test(normalized)) {
    aliases.add('zelda');
  }

  // WHY(DEWEY-MULTI-TITLE-01): speech and chat usually say "E.T.", while
  // LaunchBox catalogs often store the full licensed title.
  if (/^et(?:\s+the\s+extraterrestrial)?$/.test(normalized)) {
    aliases.add('et');
  }

  return Array.from(aliases);
}

const HARDWARE_ENTITIES = [
  {
    title: 'PlayChoice-10',
    platform: 'Nintendo arcade hardware',
    publisher: 'Nintendo',
    developer: 'Nintendo',
    aliases: ['playchoice', 'playchoice 10', 'playchoice10', 'nintendo playchoice', 'nintendo playchoice 10'],
    mediaTitles: ['PlayChoice-10'],
    notes: 'PlayChoice-10 is a Nintendo arcade cabinet/system that let operators run selectable NES-based games in an arcade cabinet.',
  },
  {
    title: 'Nintendo VS. System',
    platform: 'Arcade',
    publisher: 'Nintendo',
    developer: 'Nintendo',
    aliases: ['nintendo vs', 'nintendo vs system', 'nintendo versus system', 'vs system', 'vs. system', 'red tent', 'nintendo red tent'],
    mediaTitles: ['Vs. Duck Hunt'],
    notes: 'Nintendo VS. System was Nintendo arcade hardware, including upright and cocktail/red-tent cabinet families.',
  },
  {
    title: 'Vs. Duck Hunt',
    platform: 'Arcade',
    publisher: 'Nintendo',
    developer: 'Nintendo',
    aliases: ['vs duck hunt', 'vs. duck hunt', 'duck hunt arcade', 'arcade duck hunt', 'nintendo arcade duck hunt', 'nintendo duck hunt arcade'],
    mediaTitles: ['Vs. Duck Hunt'],
    notes: 'Duck Hunt is famous as an NES Zapper title, but Vs. Duck Hunt existed as a Nintendo VS. System arcade release and Duck Hunt was also associated with PlayChoice-10.',
  },
];

function hasHardwareAlias(normalizedQuery, alias) {
  const normalizedAlias = normalizeKey(alias);
  if (!normalizedQuery || !normalizedAlias) return false;
  const re = new RegExp(`(?:^|\\b)${normalizedAlias.replace(/[.*+?^${}()|[\]\\]/g, '\\$&')}(?:\\b|$)`);
  return re.test(normalizedQuery);
}

function matchHardwareEntity(query = '') {
  const normalizedQuery = normalizeKey(query);
  if (!normalizedQuery) return null;

  const duckHuntArcadeContext = normalizedQuery.includes('duck hunt') &&
    ['arcade', 'cabinet', 'playchoice', 'playchoice 10', 'vs', 'nintendo vs'].some(term => normalizedQuery.includes(term));
  if (duckHuntArcadeContext) {
    return HARDWARE_ENTITIES.find(entity => entity.title === 'Vs. Duck Hunt') || null;
  }

  return HARDWARE_ENTITIES.find(entity =>
    entity.aliases.some(alias => hasHardwareAlias(normalizedQuery, alias))
  ) || null;
}

const ARCADE_BOARD_PLATFORM_RE = /\b(?:sega naomi|naomi|sammy atomiswave|atomiswave|sega model [123]|model [123]|taito type x(?:[23])?|taito nesica|capcom play system|cps(?:\s*(?:1|2|3|i|ii|iii))?)\b/i;

function isArcadePlatform(platform = '') {
  const normalized = normalizeKey(platform);
  if (!normalized) return false;
  return (
    normalized === 'arcade mame' ||
    normalized.startsWith('arcade') ||
    normalized === 'daphne' ||
    normalized.includes('mame') ||
    ARCADE_BOARD_PLATFORM_RE.test(normalized)
  );
}

function getPlatformPriority(platform = '') {
  const normalized = platform.toLowerCase().trim();
  if (normalized === 'arcade mame') return 400;
  if (normalized.startsWith('arcade')) return 300;
  if (normalized === 'daphne') return 250;
  // WHY(DEWEY-ARCADE-BOARD-01): Naomi/Atomiswave/Model boards are arcade cabinets
  // even when the LaunchBox platform name lacks the literal word "Arcade".
  if (isArcadePlatform(platform)) return 275;
  if (normalized.includes('mame')) return 200;
  return 100;
}

function shouldReplaceIndexedGame(existingGame, candidateGame) {
  if (!existingGame) return true;
  return getPlatformPriority(candidateGame?.platform) > getPlatformPriority(existingGame?.platform);
}

function normalizePathSlashes(value = '') {
  return String(value || '').replace(/\\/g, '/');
}

function stripLibraryRoot(relativePath = '') {
  const normalized = normalizePathSlashes(relativePath);
  for (const root of LIBRARY_ROOTS) {
    if (normalized.startsWith(root)) {
      return normalized.slice(root.length);
    }
  }
  return normalized;
}

function buildIndexedImageUrl(relativePath = '') {
  const stripped = stripLibraryRoot(relativePath);
  if (!stripped) return '';

  const segments = stripped
    .split('/')
    .filter(Boolean)
    .map(encodeURIComponent)
    .join('/');

  return segments ? `/api/launchbox/image/${segments}` : '';
}

function buildIndexedMediaUrl(entry = {}) {
  const relativePath = normalizePathSlashes(entry.relative_path || '');
  if (!relativePath) return '';

  if (entry.source_tree === 'launchbox_videos' || relativePath.startsWith('LaunchBox/Videos/')) {
    const stripped = relativePath.replace(/^LaunchBox\/Videos\//, '');
    const segments = stripped
      .split('/')
      .filter(Boolean)
      .map(encodeURIComponent)
      .join('/');
    return segments ? `/api/launchbox/video/${segments}` : '';
  }

  // ponytail(DEWEY-CABINET-01): Dewey artwork is served at /api/dewey/artwork/ (static mount in server.js).
  // The relative_path for dewey_artwork entries is like 'Arcade/Arcade - Cabinet/World/Pac-Man-01.png'
  // (relative to the artwork root). Build URL from that, not from the full relative_path.
  if (entry.source_tree === 'dewey_artwork') {
    const artPath = normalizePathSlashes(entry.dewey_art_path || entry.relative_path || '');
    const segments = artPath
      .split('/')
      .filter(Boolean)
      .map(encodeURIComponent)
      .join('/');
    return segments ? `/api/dewey/artwork/${segments}` : '';
  }

  return buildIndexedImageUrl(relativePath);
}


function mediaSourcePriority(entry = {}) {
  if (entry.source_tree === 'dewey_artwork') return 0;
  if (entry.source_tree === 'launchbox_images') return 1;
  if (entry.source_tree === 'launchbox_videos') return 2;
  return 9;
}

function mediaSourceLabel(sourceTree = '') {
  if (sourceTree === 'dewey_artwork') return 'Dewey artwork archive';
  if (sourceTree === 'launchbox_images') return 'LaunchBox artwork';
  if (sourceTree === 'launchbox_videos') return 'LaunchBox video snaps';
  if (sourceTree === 'launchbox_manuals') return 'LaunchBox manuals';
  return 'local media archive';
}

function mediaRegionPriority(entry = {}) {
  const region = normalizeKey(entry.region || entry.filename || '');
  if (!region) return 0;
  if (/\b(north america|usa|united states)\b/.test(region)) return 1;
  if (/\b(world)\b/.test(region)) return 2;
  if (/\b(europe)\b/.test(region)) return 3;
  if (/\b(japan)\b/.test(region)) return 4;
  return 5;
}

const MEDIA_FILE_EXTENSION_RE = /\.(?:png|jpe?g|webp|gif|bmp|svg|mp4|webm|mkv|avi|mov|flv|pdf)$/i;

function stripKnownMediaExtension(value = '') {
  // WHY(DEWEY-MSX-CONTRACT-01): dotted initials like B.C.'s are title text;
  // extension cleanup must only remove actual media suffixes.
  return String(value || '').replace(MEDIA_FILE_EXTENSION_RE, '');
}

function normalizeMediaBaseName(value = '') {
  const stem = stripKnownMediaExtension(value);
  const withoutIndex = stem.replace(/([._-]|\s)\d{1,3}$/i, '');
  const withoutUuid = withoutIndex.replace(/\.[0-9a-f-]{8,}$/i, '');
  return normalizeKey(withoutUuid);
}

function normalizeManualBaseName(value = '') {
  const stem = stripKnownMediaExtension(value);
  const withoutUuid = stem.replace(/\.[0-9a-f-]{8,}$/i, '');
  // WHY(DEWEY-MANUAL-01): unlike artwork filenames, manual PDFs use sequel
  // numbers as real title text; stripping "2" made Sonic 1 claim a Sonic 2 manual.
  return normalizeKey(stripTrailingParentheticalVariant(withoutUuid));
}

function normalizeGameTitleForMediaLookup(value = '') {
  // WHY(DEWEY-ARTWORK-01): filenames use "-01" media indexes, but real sequel titles
  // like "Super Mario Bros. 2" must keep their numeric suffix during media lookup.
  return normalizeKey(stripTrailingParentheticalVariant(value));
}

function stripMediaIndexAndUuid(value = '') {
  const stem = stripKnownMediaExtension(value);
  const withoutIndex = stem.replace(/([._-]|\s)\d{1,3}$/i, '');
  return withoutIndex.replace(/\.[0-9a-f-]{8,}$/i, '');
}

function stripTrailingParentheticalVariant(value = '') {
  let cleaned = String(value || '').trim();
  while (true) {
    const nextValue = cleaned.replace(/\s*\([^)]*\)\s*$/i, '').trim();
    if (nextValue === cleaned) return cleaned;
    cleaned = nextValue;
  }
}

function stripArchiveVersionSuffix(value = '') {
  return String(value || '').trim().replace(/(?:[_\s-]v\d[\w.() -]*)$/i, '').trim();
}

function stripLeadingArticle(value = '') {
  return String(value || '').trim().replace(/^(?:the|a|an|la|el|los|las)\s+/i, '').trim();
}

function humanizeCompressedArchiveTitle(value = '') {
  const raw = stripArchiveVersionSuffix(value);
  if (!raw) return '';
  // WHY(DEWEY-AMIGA-CONTRACT-01): Amiga WHDLoad stems compress names and
  // append version/build tags; users ask for the readable title.
  return raw
    .replace(/_s\b/g, "'s")
    .replace(/_+/g, ' ')
    .replace(/([A-Z]+)([A-Z][a-z])/g, '$1 $2')
    .replace(/([a-z])([A-Z])/g, '$1 $2')
    .replace(/([A-Za-z])(\d+)/g, '$1 $2')
    .replace(/(\d+)([A-Za-z])/g, '$1 $2')
    .replace(/\s+/g, ' ')
    .trim();
}

function reorderTrailingArticle(value = '') {
  const raw = String(value || '').trim();
  const match = raw.match(/^(.+),\s*(the|a|an|la|el|los|las)$/i);
  if (match) return `${match[2]} ${match[1]}`;
  // WHY(DEWEY-ZX-SPECTRUM-CONTRACT-01): some Spectrum archive stems compress
  // Spanish trailing-article titles without a comma, e.g. AbadiaDelCrimenLa.
  const suffixMatch = raw.match(/^(.+)\s+(the|a|an|la|el|los|las)$/i);
  if (!suffixMatch || raw.split(/\s+/).length < 3) return '';
  return `${suffixMatch[2]} ${suffixMatch[1]}`;
}

function cleanupSegaCdArchiveTitle(value = '') {
  return String(value || '')
    // WHY(DEWEY-SEGA-CD-CONTRACT-01): Sega CD archive stems can carry hardware
    // labels, Redump tags, and disc numbers that users do not say.
    .replace(/_+/g, ' ')
    .replace(/\bsega\s*cd\s*[- ]?\s*ntsc\b/gi, ' ')
    .replace(/\s*\((?:sega\s*cd|mega\s*cd|u|us|usa|e|eu|europe|j|jp|japan|world|ntsc|pal|redump)\)\s*/gi, ' ')
    .replace(/\s*\[[^\]]*redump[^\]]*\]\s*/gi, ' ')
    .replace(/\s*[- ]\s*redump\b/gi, ' ')
    .replace(/\s*\((?:disc|disk)\s*\d+(?:\s*of\s*\d+)?\)\s*/gi, ' ')
    .replace(/\s+/g, ' ')
    .trim();
}

function cleanupSegaSaturnArchiveTitle(value = '') {
  const cleaned = String(value || '')
    .normalize('NFKD')
    // WHY(DEWEY-SATURN-CONTRACT-01): Saturn archive stems carry region,
    // version, disc, and dump tags that users do not say in natural queries.
    .replace(/[\u0300-\u036f]/g, '')
    .replace(/_s\b/g, "'s")
    .replace(/_+/g, ' ')
    .replace(/\s*\((?:u|us|usa|e|eu|europe|j|jp|japan|world|ntsc|pal|rev\s*[a-z0-9]+|v[\d.]+|saturn|sega\s*saturn|disc\s*\d+(?:\s*of\s*\d+)?|disk\s*\d+(?:\s*of\s*\d+)?)\)\s*/gi, ' ')
    .replace(/\s*\[(?:[^\]]*saturn[^\]]*|[^\]]*redump[^\]]*)\]\s*/gi, ' ')
    .replace(/\s*[- ]\s*redump\b/gi, ' ')
    .replace(/\s+/g, ' ')
    .trim()
    .replace(/^nights\b/i, 'NiGHTS');
  const articleMatch = cleaned.match(/^(.+),\s*(the|a|an)\s+-\s+(.+)$/i);
  if (articleMatch) return `${articleMatch[2]} ${articleMatch[1]} - ${articleMatch[3]}`;
  return cleaned;
}

function cleanupAtariJaguarArchiveTitle(value = '') {
  const cleaned = String(value || '')
    .normalize('NFKD')
    // WHY(DEWEY-JAGUAR-CONTRACT-01): Jaguar archive filenames carry region
    // tags, platform labels, and punctuation variants users do not say.
    .replace(/[\u0300-\u036f]/g, '')
    .replace(/_s\b/g, "'s")
    .replace(/_+/g, ' ')
    .replace(/\s*\((?:u|us|usa|e|eu|europe|j|jp|japan|world|ntsc|pal|rev\s*[a-z0-9]+|v[\d.]+|atari\s*jaguar|jaguar)\)\s*/gi, ' ')
    .replace(/\s+(?:atari\s+)?jaguar$/gi, ' ')
    .replace(/\balien\s+vs\.?\s+predator\b/gi, 'Alien vs Predator')
    .replace(/\s+/g, ' ')
    .trim();
  const articleMatch = cleaned.match(/^(.+),\s*(the|a|an)\s+-\s+(.+)$/i);
  if (articleMatch) return `${articleMatch[2]} ${articleMatch[1]} - ${articleMatch[3]}`;
  return cleaned;
}

function cleanupPanasonic3doArchiveTitle(value = '') {
  const cleaned = String(value || '')
    .normalize('NFKD')
    // WHY(DEWEY-3DO-CONTRACT-01): 3DO filenames carry region tags, disc
    // markers, and casing variants; Dewey should expose natural title text.
    .replace(/[\u0300-\u036f]/g, '')
    .replace(/_s\b/g, "'s")
    .replace(/_+/g, ' ')
    .replace(/\s*\((?:u|us|usa|e|eu|europe|j|jp|japan|korea|world|ntsc|pal|rev\s*[a-z0-9]+|v[\d.]+|3do|panasonic\s*3do|3do\s+interactive\s+multiplayer|disc\s*\d+(?:\s*of\s*\d+)?|disk\s*\d+(?:\s*of\s*\d+)?)\)\s*/gi, ' ')
    .replace(/\s+(?:panasonic\s+)?3do(?:\s+interactive\s+multiplayer)?$/gi, ' ')
    .replace(/\bbladeforce\b/gi, 'Blade Force')
    .replace(/\s+/g, ' ')
    .trim();
  const articleMatch = cleaned.match(/^(.+),\s*(the|a|an)\s+-\s+(.+)$/i);
  if (articleMatch) return `${articleMatch[2]} ${articleMatch[1]} - ${articleMatch[3]}`;
  return cleaned;
}

function cleanupTandyCocoArchiveTitle(value = '') {
  const cleaned = String(value || '')
    .normalize('NFKD')
    // WHY(DEWEY-TANDY-COCO-CONTRACT-01): CoCo filenames are publisher/catalog
    // heavy; natural questions use the game title without those archival tags.
    .replace(/[\u0300-\u036f]/g, '')
    .replace(/_s\b/g, "'s")
    .replace(/_+/g, ' ')
    .replace(/\s*\((?:19\d{2}|20\d{2}|26-\d+|pmode\s*4|no\s+loader|text|dragon|tandy(?:-[^)]+)?|radio\s+shack|datasoft|mark\s+data\s+products|the\s+cornsoft\s+group|tom\s+mix\s+software|spectral\s+associates|microdeal(?:\s+cornwall)?|computerware|aardvark(?:-80)?|avalon\s+hill|t\s*&\s*d\s+software|adventure\s+international|chromasette|public\s+domain)\)\s*/gi, ' ')
    .replace(/\bmega\s*[- ]?\s*bug\b/gi, 'Mega-Bug')
    .replace(/\s+/g, ' ')
    .trim();
  const articleMatch = cleaned.match(/^(.+),\s*(the|a|an)\s+-\s+(.+)$/i);
  if (articleMatch) return `${articleMatch[2]} ${articleMatch[1]} - ${articleMatch[3]}`;
  return cleaned;
}

function cleanupMicrosoftXboxArchiveTitle(value = '') {
  const cleaned = String(value || '')
    .normalize('NFKD')
    // WHY(DEWEY-XBOX-CONTRACT-01): Xbox archive filenames carry region and
    // version suffixes; Dewey should display the natural game title.
    .replace(/[\u0300-\u036f]/g, '')
    .replace(/_s\b/g, "'s")
    .replace(/_+/g, ' ')
    .replace(/\s*\((?:u|us|usa|e|eu|europe|j|jp|japan|world|ntsc|pal|rev\s*[a-z0-9]+|v[\d.]+|xbox|microsoft\s*xbox)\)\s*/gi, ' ')
    .replace(/\s*\[[^\]]*(?:xbox|redump)[^\]]*\]\s*/gi, ' ')
    .replace(/\s+/g, ' ')
    .trim();
  const articleMatch = cleaned.match(/^(.+),\s*(the|a|an)\s+-\s+(.+)$/i);
  if (articleMatch) return `${articleMatch[2]} ${articleMatch[1]} - ${articleMatch[3]}`;
  return cleaned;
}

function cleanupMicrosoftXbox360ArchiveTitle(value = '') {
  const cleaned = String(value || '')
    .normalize('NFKD')
    // WHY(DEWEY-XBOX360-CONTRACT-01): Xbox 360 archive filenames and region
    // subfolders carry punctuation/edition text that should not drive display.
    .replace(/[\u0300-\u036f]/g, '')
    .replace(/_s\b/g, "'s")
    .replace(/_+/g, ' ')
    .replace(/\s*\((?:u|us|usa|e|eu|europe|j|jp|japan|world|ntsc|pal|rev\s*[a-z0-9]+|v[\d.]+|xbox\s*360|microsoft\s*xbox\s*360)\)\s*/gi, ' ')
    .replace(/\s+(?:platinum\s+hits|classics|game\s+of\s+the\s+year\s+edition|goty\s+edition)$/gi, ' ')
    .replace(/\s+/g, ' ')
    .trim();
  const articleMatch = cleaned.match(/^(.+),\s*(the|a|an)\s+-\s+(.+)$/i);
  if (articleMatch) return `${articleMatch[2]} ${articleMatch[1]} - ${articleMatch[3]}`;
  return cleaned;
}

function cleanupNintendo64ArchiveTitle(value = '') {
  const cleaned = String(value || '')
    // WHY(DEWEY-N64-CONTRACT-01): N64 archive stems mix Redump-style
    // suffixes, underscore punctuation, and "Title, The - Subtitle" forms.
    .replace(/_s\b/g, "'s")
    .replace(/_+/g, ' - ')
    .replace(/\s*\((?:u|us|usa|e|eu|europe|j|jp|japan|world|ntsc|pal|rev\s*[a-z0-9]+|v[\d.]+|en(?:,[a-z]{2})*)\)\s*/gi, ' ')
    .replace(/\s+/g, ' ')
    .trim();
  const articleMatch = cleaned.match(/^(.+),\s*(the|a|an)\s+-\s+(.+)$/i);
  if (articleMatch) return `${articleMatch[2]} ${articleMatch[1]} - ${articleMatch[3]}`;
  return cleaned;
}

function cleanupNintendo64DdArchiveTitle(value = '') {
  return cleanupNintendo64ArchiveTitle(value)
    // WHY(DEWEY-N64DD-CONTRACT-01): the 64DD archive uses compact spellings
    // that users often ask for with natural spacing.
    .replace(/^simcity\s*64$/i, 'Sim City 64')
    .replace(/^randnet\s*dd\s+disk$/i, 'RandnetDD Disk')
    .trim();
}

function cleanupNintendoDsArchiveTitle(value = '') {
  const cleaned = String(value || '')
    // WHY(DEWEY-DS-CONTRACT-01): DS stems use region/language/revision tags,
    // underscores for punctuation, and "Title, The - Subtitle" article order.
    .replace(/_s\b/g, "'s")
    .replace(/_+/g, ' - ')
    .replace(/\s*\((?:u|us|usa|e|eu|europe|j|jp|japan|world|korea|rev\s*[a-z0-9]+|v[\d.]+|en(?:,[a-z]{2})*)\)\s*/gi, ' ')
    .replace(/\s+/g, ' ')
    .trim();
  const articleMatch = cleaned.match(/^(.+),\s*(the|a|an)\s+-\s+(.+)$/i);
  if (articleMatch) return `${articleMatch[2]} ${articleMatch[1]} - ${articleMatch[3]}`;
  return cleaned.replace(/\bpokemon\b/gi, 'Pokemon');
}

function cleanupNintendoSwitchArchiveTitle(value = '') {
  const cleaned = String(value || '')
    .normalize('NFKD')
    // WHY(DEWEY-SWITCH-CONTRACT-01): Switch archive stems carry region/version
    // tags, underscores, and platform suffixes that should not become titles.
    .replace(/[\u0300-\u036f]/g, '')
    .replace(/_s\b/g, "'s")
    .replace(/_+/g, ' - ')
    .replace(/\s*\((?:u|us|usa|e|eu|europe|j|jp|japan|world|korea|asia|rev\s*[a-z0-9]+|v[\d.]+|ver\.?\s*[\d.]+|en(?:,[a-z]{2})*)\)\s*/gi, ' ')
    .replace(/\s+(?:nintendo\s+)?switch$/gi, ' ')
    .replace(/\s+/g, ' ')
    .trim();
  const articleMatch = cleaned.match(/^(.+),\s*(the|a|an)\s+-\s+(.+)$/i);
  if (articleMatch) return `${articleMatch[2]} ${articleMatch[1]} - ${articleMatch[3]}`;
  return cleaned;
}

function cleanupNintendoWiiArchiveTitle(value = '') {
  const cleaned = String(value || '')
    .normalize('NFKD')
    // WHY(DEWEY-WII-CONTRACT-01): Wii archive stems carry region/language tags,
    // custom-disc markers, and underscore subtitle separators users do not say.
    .replace(/[\u0300-\u036f]/g, '')
    .replace(/_s\b/g, "'s")
    .replace(/_+/g, ' - ')
    .replace(/\s*\((?:u|us|usa|e|eu|europe|j|jp|japan|world|korea|ntsc|pal|rev\s*[a-z0-9]+|v[\d.]+|en(?:,[a-z]{2})*)\)\s*/gi, ' ')
    .replace(/\s+(?:custom\s+disc|disc\s*\d*|wii\s*disc\s*marker\s*us|c\s+wii(?:dvd|disc)\s+marker\s+us)$/gi, ' ')
    .replace(/\s+/g, ' ')
    .trim();
  const articleMatch = cleaned.match(/^(.+),\s*(the|a|an)\s+-\s+(.+)$/i);
  if (articleMatch) return `${articleMatch[2]} ${articleMatch[1]} - ${articleMatch[3]}`;
  return cleaned;
}

function cleanupNintendoWiiWareArchiveTitle(value = '') {
  const cleaned = String(value || '')
    .normalize('NFKD')
    // WHY(DEWEY-WIIWARE-CONTRACT-01): WiiWare filenames are region-tagged
    // service downloads; Dewey should speak/display the clean title only.
    .replace(/[\u0300-\u036f]/g, '')
    .replace(/_s\b/g, "'s")
    .replace(/_+/g, ' - ')
    .replace(/\s*\((?:u|us|usa|e|eu|europe|j|jp|japan|world|korea|ntsc|pal|rev\s*[a-z0-9]+|v[\d.]+|en(?:,[a-z]{2})*)\)\s*/gi, ' ')
    .replace(/\s+(?:nintendo\s+)?wii\s*ware$/gi, ' ')
    .replace(/\s+/g, ' ')
    .trim();
  const articleMatch = cleaned.match(/^(.+),\s*(the|a|an)\s+-\s+(.+)$/i);
  if (articleMatch) return `${articleMatch[2]} ${articleMatch[1]} - ${articleMatch[3]}`;
  return cleaned.replace(/\bre\s+birth\b/gi, 'ReBirth');
}

function cleanupNintendoWiiUWareArchiveTitle(value = '') {
  const cleaned = String(value || '')
    .normalize('NFKD')
    // WHY(DEWEY-WII-U-WARE-CONTRACT-01): Wii U Ware has logo-only coverage,
    // so filename cleanup is the only place to recover natural title text.
    .replace(/[\u0300-\u036f]/g, '')
    .replace(/_s\b/g, "'s")
    .replace(/_+/g, ' - ')
    .replace(/\s*\((?:u|us|usa|e|eu|europe|j|jp|japan|world|korea|ntsc|pal|rev\s*[a-z0-9]+|v[\d.]+|en(?:,[a-z]{2})*)\)\s*/gi, ' ')
    .replace(/\s+(?:nintendo\s+)?wii\s*u\s*ware$/gi, ' ')
    .replace(/\s+-\s*0?1$/gi, ' ')
    .replace(/\s+/g, ' ')
    .trim();
  const articleMatch = cleaned.match(/^(.+),\s*(the|a|an)\s+-\s+(.+)$/i);
  if (articleMatch) return `${articleMatch[2]} ${articleMatch[1]} - ${articleMatch[3]}`;
  return cleaned;
}

function cleanupNintendoWiiUVcArchiveTitle(value = '') {
  const cleaned = String(value || '')
    .normalize('NFKD')
    // WHY(DEWEY-WII-U-VC-CONTRACT-01): VC archive names include source-console
    // tags like VC-NES/VC-SNES; title matching should use the game name.
    .replace(/[\u0300-\u036f]/g, '')
    .replace(/_s\b/g, "'s")
    .replace(/_+/g, ' - ')
    .replace(/\s*\((?:vc\s*[- ]?\s*(?:nes|snes|gba|n64|ds)|u|us|usa|e|eu|europe|j|jp|japan|world|korea|ntsc|pal|rev\s*[a-z0-9]+|v[\d.]+|en(?:,[a-z]{2})*)\)\s*/gi, ' ')
    .replace(/\s+(?:nintendo\s+)?wii\s*u\s*(?:vc|virtual\s+console)$/gi, ' ')
    .replace(/\s+/g, ' ')
    .trim();
  const articleMatch = cleaned.match(/^(.+),\s*(the|a|an)\s+-\s+(.+)$/i);
  if (articleMatch) return `${articleMatch[2]} ${articleMatch[1]} - ${articleMatch[3]}`;
  return cleaned;
}

function cleanupNintendoGameBoyColorArchiveTitle(value = '') {
  const cleaned = String(value || '')
    .normalize('NFKD')
    // WHY(DEWEY-GBC-CONTRACT-01): GBC archive stems mix accented Pokemon
    // spelling, underscores, and region/version tags across the same games.
    .replace(/[\u0300-\u036f]/g, '')
    .replace(/_s\b/g, "'s")
    .replace(/_+/g, ' - ')
    .replace(/\s*\((?:u|us|usa|e|eu|europe|j|jp|japan|world|rev\s*[a-z0-9]+|v[\d.]+|en(?:,[a-z]{2})*)\)\s*/gi, ' ')
    .replace(/\s+/g, ' ')
    .trim()
    .replace(/^pokemon\s+-\s+/i, 'Pokemon ');
  const articleMatch = cleaned.match(/^(.+),\s*(the|a|an)\s+-\s+(.+)$/i);
  if (articleMatch) return `${articleMatch[2]} ${articleMatch[1]} - ${articleMatch[3]}`;
  return cleaned.replace(/\bpokemon\b/gi, 'Pokemon');
}

function buildMediaTitleAliases(value = '', platform = '') {
  const aliases = new Set();
  const cleaned = stripTrailingParentheticalVariant(stripMediaIndexAndUuid(value));
  const platformKey = normalizeKey(platform);
  const shouldAddArticlelessAlias = platformKey === 'microsoft msdos' || platformKey === 'atari st' || platformKey === 'apple ii' || platformKey === 'sinclair zx spectrum' || platformKey === 'amstrad cpc' || platformKey === 'sharp x68000' || platformKey === 'microsoft windows 3x' || platformKey === 'microsoft msx' || platformKey === 'microsoft msx2' || platformKey === 'microsoft msx2 plus' || platformKey === 'nec turbografxcd' || platformKey === 'sega cd' || platformKey === 'sega saturn' || platformKey === 'atari jaguar' || platformKey === 'panasonic 3do' || platformKey === 'tandy trs80 color computer' || platformKey === 'microsoft xbox 360' || platformKey === 'microsoft xbox' || platformKey === 'sega master system' || platformKey === 'sega game gear' || platformKey === 'colecovision' || platformKey === 'mattel intellivision' || platformKey === 'wonderswan color' || platformKey === 'wonderswan' || platformKey === 'nintendo 64 dd' || platformKey === 'nintendo 64' || platformKey === 'nintendo ds' || platformKey === 'nintendo switch' || platformKey === 'nintendo wii' || platformKey === 'nintendo wiiware' || platformKey === 'nintendo wii u ware' || platformKey === 'nintendo wii u vc' || platformKey === 'nintendo game boy color';
  const addAlias = (candidate = '') => {
    // WHY(DEWEY-PS3-KB-04): Dewey artwork filenames often use underscores as
    // word separators; the generic normalizer strips them, so alias generation
    // must preserve the word boundaries for natural queries.
    const normalized = normalizeKey(String(candidate || '').replace(/[_]+/g, ' '));
    if (normalized && normalized.length >= 3) aliases.add(normalized);
  };
  const addArticlelessAlias = (candidate = '') => {
    if (!shouldAddArticlelessAlias) return;
    addAlias(stripLeadingArticle(candidate));
  };

  addAlias(cleaned);
  addAlias(reorderTrailingArticle(cleaned));
  // WHY(DEWEY-ARCHIVE-TITLE-01): DOS/ST/Apple II/Spectrum/CPC/X68000/Windows 3.x/MSX/MSX2/MSX2+/TG-CD/Sega CD/Xbox/Master System/Game Gear/ColecoVision/Intellivision/WonderSwan archives carry
  // titles like "11th Hour, The" or "Abadia del Crimen, La"; users often omit the article.
  addArticlelessAlias(reorderTrailingArticle(cleaned));
  addAlias(stripArchiveVersionSuffix(cleaned));
  addAlias(humanizeCompressedArchiveTitle(cleaned));
  addAlias(reorderTrailingArticle(humanizeCompressedArchiveTitle(cleaned)));
  addArticlelessAlias(reorderTrailingArticle(humanizeCompressedArchiveTitle(cleaned)));
  if (platformKey === 'nec turbografxcd') {
    // WHY(DEWEY-TURBOGRAFX-CD-CONTRACT-01): CD-ROM archives often append disc
    // suffixes or Japanese subtitles; natural queries usually name the lead title.
    addAlias(cleaned.replace(/\s+(?:cd|cd\s*rom\s*2|super\s+cd\s*rom\s*2)$/i, ''));
    addAlias(cleaned.split(/\s+-\s+/)[0]);
  }
  if (platformKey === 'sega cd') {
    // WHY(DEWEY-SEGA-CD-CONTRACT-01): Sega CD filenames include hardware tags,
    // Redump suffixes, and disc variants absent from natural game questions.
    const cleanedSegaCdTitle = cleanupSegaCdArchiveTitle(cleaned);
    addAlias(cleanedSegaCdTitle);
    addAlias(cleanedSegaCdTitle.split(/\s+-\s+/)[0]);
    addAlias(cleaned.split(/\s+-\s+/)[0]);
  }
  if (platformKey === 'sega saturn') {
    // WHY(DEWEY-SATURN-CONTRACT-01): Saturn filenames carry region/disc tags,
    // while natural questions often use lead titles and stylized NiGHTS casing.
    const cleanedSaturnTitle = cleanupSegaSaturnArchiveTitle(cleaned);
    addAlias(cleanedSaturnTitle);
    addArticlelessAlias(cleanedSaturnTitle);
    addAlias(cleanedSaturnTitle.split(/\s+-\s+/)[0]);
    addAlias(cleaned.split(/\s+-\s+/)[0]);
    if (/^nights\s+into\s+dreams\b/i.test(cleanedSaturnTitle)) addAlias('NiGHTS into Dreams');
  }
  if (platformKey === 'atari jaguar') {
    // WHY(DEWEY-JAGUAR-CONTRACT-01): Jaguar archive names carry region and
    // punctuation variants; natural questions often use plain lead titles.
    const cleanedJaguarTitle = cleanupAtariJaguarArchiveTitle(cleaned);
    addAlias(cleanedJaguarTitle);
    addArticlelessAlias(cleanedJaguarTitle);
    addAlias(cleanedJaguarTitle.split(/\s+-\s+/)[0]);
    addAlias(cleaned.split(/\s+-\s+/)[0]);
    if (/^alien\s+vs\.?\s+predator\b/i.test(cleanedJaguarTitle)) addAlias('Alien vs. Predator');
  }
  if (platformKey === 'panasonic 3do') {
    // WHY(DEWEY-3DO-CONTRACT-01): 3DO archive names include disc/region tags
    // and casing variants; users ask for the clean title.
    const cleaned3doTitle = cleanupPanasonic3doArchiveTitle(cleaned);
    addAlias(cleaned3doTitle);
    addArticlelessAlias(cleaned3doTitle);
    addAlias(cleaned3doTitle.split(/\s+-\s+/)[0]);
    addAlias(cleaned.split(/\s+-\s+/)[0]);
    if (/^blade force\b/i.test(cleaned3doTitle)) addAlias('BladeForce');
    if (/^brain dead 13\b/i.test(cleaned3doTitle)) addAlias('Brain Dead 13');
  }
  if (platformKey === 'tandy trs80 color computer') {
    // WHY(DEWEY-TANDY-COCO-CONTRACT-01): CoCo archive names include catalog,
    // publisher, Dragon/no-loader variants, and hyphen differences.
    const cleanedCocoTitle = cleanupTandyCocoArchiveTitle(cleaned);
    addAlias(cleanedCocoTitle);
    addArticlelessAlias(cleanedCocoTitle);
    addAlias(cleanedCocoTitle.split(/\s+-\s+/)[0]);
    addAlias(cleaned.split(/\s+-\s+/)[0]);
    if (/^mega-bug\b/i.test(cleanedCocoTitle)) addAlias('Megabug');
  }
  if (platformKey === 'microsoft xbox') {
    // WHY(DEWEY-XBOX-CONTRACT-01): Xbox filenames carry region/version tags and
    // subtitle punctuation; natural questions often use clean title/subtitle text.
    const cleanedXboxTitle = cleanupMicrosoftXboxArchiveTitle(cleaned);
    addAlias(cleanedXboxTitle);
    addArticlelessAlias(cleanedXboxTitle);
    // WHY(DEWEY-XBOX-CONTRACT-01): unlike some older shelves, base Xbox has
    // sequel-heavy franchises; a broad "Halo" alias can steal "Halo 2" queries.
    if (/^halo\s+-\s+combat\s+evolved\b/i.test(cleanedXboxTitle)) addAlias('Halo Combat Evolved');
  }
  if (platformKey === 'microsoft xbox 360') {
    // WHY(DEWEY-XBOX360-CONTRACT-01): Xbox 360 filenames use region folders and
    // underscore punctuation; aliases must stay exact enough for sequel-heavy series.
    const cleanedXbox360Title = cleanupMicrosoftXbox360ArchiveTitle(cleaned);
    addAlias(cleanedXbox360Title);
    addArticlelessAlias(cleanedXbox360Title);
    if (/^halo\s+reach\b/i.test(cleanedXbox360Title)) addAlias('Halo Reach');
    if (/^dante'?s\s+inferno\b/i.test(cleanedXbox360Title)) addAlias("Dante's Inferno");
    if (/^fable\s+ii\b/i.test(cleanedXbox360Title)) addAlias('Fable II');
  }
  if (platformKey === 'nintendo 64') {
    // WHY(DEWEY-N64-CONTRACT-01): N64 filenames include numeric prefixes and
    // Zelda-style trailing articles; natural questions often use short names.
    const cleanedN64Title = cleanupNintendo64ArchiveTitle(cleaned);
    addAlias(cleanedN64Title);
    addArticlelessAlias(cleanedN64Title);
    addAlias(cleanedN64Title.split(/\s+-\s+/)[0]);
    if (/^007\s+-\s+goldeneye\b/i.test(cleanedN64Title)) addAlias('GoldenEye');
  }
  if (platformKey === 'nintendo 64 dd') {
    // WHY(DEWEY-N64DD-CONTRACT-01): the small 64DD shelf needs explicit
    // natural aliases for localized Doshin and compact SimCity/Randnet names.
    const cleanedN64DdTitle = cleanupNintendo64DdArchiveTitle(cleaned);
    addAlias(cleanedN64DdTitle);
    addArticlelessAlias(cleanedN64DdTitle);
    addAlias(cleanedN64DdTitle.split(/\s+-\s+/)[0]);
    if (/^sim\s*city\s*64\b/i.test(cleanedN64DdTitle)) addAlias('SimCity 64');
    if (/^randnet\s*dd\s+disk\b/i.test(cleanedN64DdTitle)) addAlias('Randnet DD Disk');
    if (/^kyojin no doshin$/i.test(cleanedN64DdTitle)) addAlias('Doshin the Giant');
  }
  if (platformKey === 'nintendo ds') {
    // WHY(DEWEY-DS-CONTRACT-01): users often omit DS suffixes, accents, and
    // region punctuation when asking for DS archive titles.
    const cleanedDsTitle = cleanupNintendoDsArchiveTitle(cleaned);
    addAlias(cleanedDsTitle);
    addArticlelessAlias(cleanedDsTitle);
    addAlias(cleanedDsTitle.split(/\s+-\s+/)[0]);
    addAlias(cleanedDsTitle.replace(/\bds\b$/i, '').trim());
    addAlias(cleanedDsTitle.replace(/\bPokemon\b/gi, 'Pokémon'));
    addAlias(cleanedDsTitle.replace(/\bPokémon\b/gi, 'Pokemon'));
  }
  if (platformKey === 'nintendo switch') {
    // WHY(DEWEY-SWITCH-CONTRACT-01): Switch filenames can carry platform
    // suffixes and Zelda-style separators; users usually ask by clean title.
    const cleanedSwitchTitle = cleanupNintendoSwitchArchiveTitle(cleaned);
    addAlias(cleanedSwitchTitle);
    addArticlelessAlias(cleanedSwitchTitle);
    addAlias(cleanedSwitchTitle.split(/\s+-\s+/)[0]);
    addAlias(cleanedSwitchTitle.replace(/\b(?:nintendo\s+)?switch\b$/i, '').trim());
    const zeldaMatch = cleanedSwitchTitle.match(/^the\s+legend\s+of\s+zelda\s+-\s+(.+)$/i);
    if (zeldaMatch) {
      addAlias(`The Legend of Zelda ${zeldaMatch[1]}`);
      addAlias(`Legend of Zelda ${zeldaMatch[1]}`);
      addAlias(`Zelda ${zeldaMatch[1]}`);
      addAlias(zeldaMatch[1]);
    }
  }
  if (platformKey === 'nintendo wii') {
    // WHY(DEWEY-WII-CONTRACT-01): Wii filenames include custom disc markers,
    // region tags, and Zelda-style separators absent from natural questions.
    const cleanedWiiTitle = cleanupNintendoWiiArchiveTitle(cleaned);
    addAlias(cleanedWiiTitle);
    addArticlelessAlias(cleanedWiiTitle);
    addAlias(cleanedWiiTitle.split(/\s+-\s+/)[0]);
    addAlias(cleanedWiiTitle.replace(/\bwii\b$/i, '').trim());
    const zeldaMatch = cleanedWiiTitle.match(/^the\s+legend\s+of\s+zelda\s+-\s+(.+)$/i);
    if (zeldaMatch) {
      addAlias(`The Legend of Zelda ${zeldaMatch[1]}`);
      addAlias(`Legend of Zelda ${zeldaMatch[1]}`);
      addAlias(`Zelda ${zeldaMatch[1]}`);
    }
  }
  if (platformKey === 'nintendo wiiware') {
    // WHY(DEWEY-WIIWARE-CONTRACT-01): WiiWare titles often have service
    // suffixes and ReBirth/Re Birth spelling variants in archive filenames.
    const cleanedWiiWareTitle = cleanupNintendoWiiWareArchiveTitle(cleaned);
    addAlias(cleanedWiiWareTitle);
    addArticlelessAlias(cleanedWiiWareTitle);
    addAlias(cleanedWiiWareTitle.split(/\s+-\s+/)[0]);
    addAlias(cleanedWiiWareTitle.replace(/\b(?:nintendo\s+)?wii\s*ware\b$/i, '').trim());
    addAlias(cleanedWiiWareTitle.replace(/\brebirth\b/gi, 'Re Birth'));
    addAlias(cleanedWiiWareTitle.replace(/\bre\s+birth\b/gi, 'ReBirth'));
  }
  if (platformKey === 'nintendo wii u ware') {
    // WHY(DEWEY-WII-U-WARE-CONTRACT-01): Wii U Ware is logo-only, so compact
    // numeric and stylized filename stems need explicit natural aliases.
    const cleanedWiiUWareTitle = cleanupNintendoWiiUWareArchiveTitle(cleaned);
    addAlias(cleanedWiiUWareTitle);
    addArticlelessAlias(cleanedWiiUWareTitle);
    addAlias(cleanedWiiUWareTitle.split(/\s+-\s+/)[0]);
    addAlias(cleanedWiiUWareTitle.replace(/\b(?:nintendo\s+)?wii\s*u\s*ware\b$/i, '').trim());
  }
  if (platformKey === 'nintendo wii u vc') {
    // WHY(DEWEY-WII-U-VC-CONTRACT-01): VC source-console tags are archive
    // metadata, not user-facing title text for matching.
    const cleanedWiiUVcTitle = cleanupNintendoWiiUVcArchiveTitle(cleaned);
    addAlias(cleanedWiiUVcTitle);
    addArticlelessAlias(cleanedWiiUVcTitle);
    addAlias(cleanedWiiUVcTitle.split(/\s+-\s+/)[0]);
    addAlias(cleanedWiiUVcTitle.replace(/\b(?:nintendo\s+)?wii\s*u\s*(?:vc|virtual\s+console)\b$/i, '').trim());
    const zeldaMatch = cleanedWiiUVcTitle.match(/^the\s+legend\s+of\s+zelda\s+-\s+(.+)$/i);
    if (zeldaMatch) {
      addAlias(`The Legend of Zelda ${zeldaMatch[1]}`);
      addAlias(`Legend of Zelda ${zeldaMatch[1]}`);
      addAlias(`Zelda ${zeldaMatch[1]}`);
    }
  }
  if (platformKey === 'nintendo game boy color') {
    // WHY(DEWEY-GBC-CONTRACT-01): GBC filenames vary between Pokemon accent
    // spellings, DX subtitles, and Zelda underscore separators.
    const cleanedGbcTitle = cleanupNintendoGameBoyColorArchiveTitle(cleaned);
    addAlias(cleanedGbcTitle);
    addArticlelessAlias(cleanedGbcTitle);
    addAlias(cleanedGbcTitle.split(/\s+-\s+/)[0]);
    if (/^pokemon\s+(.+?)\s+version$/i.test(cleanedGbcTitle)) {
      addAlias(cleanedGbcTitle.replace(/\s+version$/i, ''));
    }
    const zeldaMatch = cleanedGbcTitle.match(/^the\s+legend\s+of\s+zelda\s+-\s+(.+)$/i);
    if (zeldaMatch) {
      const compactSubtitle = zeldaMatch[1].replace(/\bof\b/gi, '').replace(/\s+/g, ' ').trim();
      addAlias(`The Legend of Zelda ${zeldaMatch[1]}`);
      addAlias(`Legend of Zelda ${zeldaMatch[1]}`);
      addAlias(`Zelda ${zeldaMatch[1]}`);
      addAlias(`Zelda ${compactSubtitle}`);
    }
  }
  if (platformKey === 'sega master system') {
    // WHY(DEWEY-MASTER-SYSTEM-CONTRACT-01): SMS shelf filenames often keep
    // subtitles, while common questions use lead names like "Wonder Boy III".
    addAlias(cleaned.split(/\s+-\s+/)[0]);
    if (/^alex kidd in miracle world\b/i.test(cleaned)) addAlias('Alex Kidd');
  }
  if (platformKey === 'sega game gear') {
    // WHY(DEWEY-GAME-GEAR-CONTRACT-01): Game Gear filenames carry region/
    // version suffixes and subtitles; natural queries usually use lead names.
    addAlias(cleaned.split(/\s+-\s+/)[0]);
  }
  if (platformKey === 'colecovision') {
    // WHY(DEWEY-COLECOVISION-CONTRACT-01): ColecoVision stems include arcade
    // punctuation and subtitles; natural asks often use the lead game name.
    addAlias(cleaned.split(/\s+-\s+/)[0]);
  }
  if (platformKey === 'mattel intellivision') {
    // WHY(DEWEY-INTELLIVISION-CONTRACT-01): Intellivision stems include
    // D&D, BurgerTime, Q*bert, and region punctuation variants users simplify.
    const cleanedIntellivisionTitle = cleanupMattelIntellivisionArchiveTitle(cleaned);
    addAlias(cleanedIntellivisionTitle);
    addArticlelessAlias(cleanedIntellivisionTitle);
    addAlias(cleanedIntellivisionTitle.replace(/\s+-\s+/g, ' '));
    addAlias(cleanedIntellivisionTitle.split(/\s+-\s+/)[0]);
    addAlias(cleaned.split(/\s+-\s+/)[0]);
    addAlias(cleanedIntellivisionTitle.replace(/\bD&D\b/gi, 'Dungeons & Dragons'));
    addAlias(cleanedIntellivisionTitle.replace(/\bD&D\b/gi, 'D and D'));
    addAlias(cleanedIntellivisionTitle.replace(/\bDungeons\s+&\s+Dragons\b/gi, 'D&D'));
    addAlias(cleanedIntellivisionTitle.replace(/\bBurgerTime\b/gi, 'Burger Time'));
    addAlias(cleanedIntellivisionTitle.replace(/\bQ\*bert\b/gi, 'Q-bert'));
  }
  if (platformKey === 'wonderswan') {
    // WHY(DEWEY-WONDERSWAN-CONTRACT-01): WonderSwan filenames mix Japanese
    // subtitles, "for WonderSwan" suffixes, and common western shorthand.
    const withoutPlatformSuffix = cleaned.replace(/\s+for\s+wonder\s*swan\b/i, '').trim();
    addAlias(withoutPlatformSuffix);
    addAlias(withoutPlatformSuffix.split(/\s+-\s+/)[0]);
    addAlias(cleaned.split(/\s+-\s+/)[0]);
    if (/^kaze no klonoa\b/i.test(cleaned)) addAlias('Klonoa Moonlight Museum');
    if (/^chocobo no fushigi na dungeon\b/i.test(cleaned)) addAlias('Chocobo');
    if (/^gun\s*pey\b/i.test(cleaned)) addAlias('GunPey');
  }
  if (platformKey === 'wonderswan color') {
    // WHY(DEWEY-WONDERSWAN-COLOR-CONTRACT-01): Color stems mix platform-version
    // labels and punctuation variants; natural asks use the short game name.
    const withoutVersionSuffix = cleaned
      .replace(/\s+-\s+ver\.?\s+wonder\s*swan\s*color\b/i, '')
      .replace(/\s+for\s+wonder\s*swan\s*color\b/i, '')
      .trim();
    addAlias(withoutVersionSuffix);
    addAlias(withoutVersionSuffix.split(/\s+-\s+/)[0]);
    addAlias(cleaned.split(/\s+-\s+/)[0]);
    if (/^dicing knight(?:\.| period)?\b/i.test(cleaned)) addAlias('Dicing Knight');
  }

  for (const alias of Array.from(aliases)) {
    const romanAlias = getTrailingRomanNumeralAlias(alias);
    if (romanAlias && romanAlias.length >= 3) aliases.add(romanAlias);
  }

  // WHY(DEWEY-ARTWORK-01): artwork filenames often carry "Legend of Zelda, The" while users ask "Zelda NES".
  if (/^the legend of zelda\b/i.test(reorderTrailingArticle(cleaned)) || /^legend of zelda\b/i.test(cleaned)) {
    addAlias('zelda');
  }

  return Array.from(aliases);
}

function buildManualTitleAliases(value = '') {
  const aliases = new Set();
  const cleaned = String(value || '').replace(/\.[^.]+$/, '').replace(/\.[0-9a-f-]{8,}$/i, '');
  const addAlias = (candidate = '') => {
    const normalized = normalizeManualBaseName(candidate);
    if (normalized && normalized.length >= 3) aliases.add(normalized);
  };

  addAlias(cleaned);
  addAlias(reorderTrailingArticle(cleaned));
  return Array.from(aliases);
}

function buildImageMatchInfo(filename = '', title = '', rankOverride = null) {
  // WHY(DEWEY-ARTWORK-01): the requested title is game metadata, not a media
  // filename; preserve sequel numbers while still stripping "-01" from files.
  const normalizedTitle = normalizeGameTitleForMediaLookup(title);
  if (!normalizedTitle) return null;

  const stem = stripMediaIndexAndUuid(path.parse(filename).name || filename);
  const normalizedStem = normalizeKey(stem);
  const baseStem = stripTrailingParentheticalVariant(stem);
  const normalizedBase = normalizeKey(baseStem);
  const hasVariantSuffix = Boolean(normalizedBase && normalizedBase !== normalizedStem);

  let rank = null;
  if (rankOverride !== null && normalizedStem === normalizedTitle) {
    rank = rankOverride;
  } else if (normalizedStem === normalizedTitle) {
    rank = 1;
  } else if (hasVariantSuffix && normalizedBase === normalizedTitle) {
    rank = 2;
  }

  if (rank === null) return null;

  return {
    rank,
    variantKey: hasVariantSuffix ? normalizeKey(stem.slice(baseStem.length)) : '',
    filenameKey: String(filename || '').toLowerCase(),
  };
}

function normalizeCompactKey(value = '') {
  return normalizeKey(value).replace(/\s+/g, '');
}

function getRomAliasFromPath(value = '') {
  const raw = String(value || '').trim();
  if (!raw) return '';
  const parsed = path.parse(raw.replace(/\\/g, '/'));
  return normalizeMediaBaseName(parsed.name || parsed.base || raw);
}

function getTitleIndexAliases(game = {}) {
  const aliases = new Set(getTitleAliases(game.title));
  const normalizedTitle = normalizeKey(game.title);
  const compactTitle = normalizeCompactKey(game.title);
  if (compactTitle && compactTitle.length >= 3 && compactTitle !== normalizedTitle) {
    aliases.add(compactTitle);
  }

  const romAlias = getRomAliasFromPath(game.applicationPath || game.romPath || '');
  if (romAlias && romAlias.length >= 3 && romAlias !== normalizedTitle) {
    aliases.add(romAlias);
  }

  return Array.from(aliases).filter(Boolean);
}

function titleKey(platform = '', title = '') {
  const platformKey = normalizeKey(platform);
  const titleValue = normalizeKey(title);
  return platformKey && titleValue ? `${platformKey}::${titleValue}` : '';
}

function appendVideoCandidate(platform, title, entry) {
  const key = titleKey(platform, title);
  if (!key || !entry?.filename) return;
  const existing = videoManifest.get(key) || [];
  if (!existing.some(candidate => candidate.filename === entry.filename && candidate.platform === entry.platform)) {
    existing.push(entry);
    videoManifest.set(key, existing);
  }
}

function appendManualCandidate(platform, title, entry) {
  const key = titleKey(platform, title);
  if (!key || !entry?.filename) return;
  const existing = manualManifest.get(key) || [];
  if (!existing.some(candidate => candidate.filename === entry.filename && candidate.platform === entry.platform)) {
    existing.push(entry);
    manualManifest.set(key, existing);
  }
}

function selectBestVideoCandidate(candidates = [], preferredPlatform = '') {
  if (!candidates.length) return null;
  if (candidates.length === 1) return candidates[0];

  const preferredPlatformKey = normalizeKey(preferredPlatform);
  const scored = candidates.map(entry => ({
    entry,
    score:
      (preferredPlatformKey && normalizeKey(entry.platform) === preferredPlatformKey ? 1000 : 0) +
      getPlatformPriority(entry.platform) +
      (/-01\./i.test(entry.filename) ? 30 : 0) +
      (entry.extension === '.mp4' ? 20 : 0),
  }));
  scored.sort((a, b) => b.score - a.score);
  return scored[0]?.entry || candidates[0];
}

function selectBestManualCandidate(candidates = [], preferredPlatform = '') {
  if (!candidates.length) return null;
  if (candidates.length === 1) return candidates[0];

  const preferredPlatformKey = normalizeKey(preferredPlatform);
  const scored = candidates.map(entry => ({
    entry,
    score:
      (preferredPlatformKey && normalizeKey(entry.platform) === preferredPlatformKey ? 1000 : 0) +
      (entry.extension === '.pdf' ? 20 : 0) -
      String(entry.filename || '').length,
  }));
  scored.sort((a, b) => b.score - a.score);
  return scored[0]?.entry || candidates[0];
}

function buildVideoManifest(paths) {
  videoManifest.clear();
  videoManifestStats = { files: 0, platforms: 0, status: 'ok' };
  videoManifestBuilt = true;
  if (!paths?.videosRoot || !fs.existsSync(paths.videosRoot)) {
    console.warn(`[LaunchBox Index] Video snaps directory not found: ${paths?.videosRoot || '(unconfigured)'}`);
    videoManifestStats.status = 'missing_root';
    return;
  }

  try {
    const platforms = fs.readdirSync(paths.videosRoot, { withFileTypes: true })
      .filter(entry => entry.isDirectory())
      .map(entry => entry.name)
      .sort();

    for (const platform of platforms) {
      const platformDir = path.join(paths.videosRoot, platform);
      let files = [];
      try {
        files = fs.readdirSync(platformDir, { withFileTypes: true })
          .filter(entry => entry.isFile())
          .map(entry => entry.name);
      } catch (error) {
        console.debug('[LaunchBox Index] Video manifest platform scan failed:', platform, error.message);
        continue;
      }

      let platformHasVideo = false;
      for (const filename of files) {
        const extension = path.extname(filename).toLowerCase();
        if (!VIDEO_EXTENSIONS.has(extension)) continue;

        const normalizedStem = normalizeMediaBaseName(filename);
        if (!normalizedStem) continue;

        const entry = {
          platform,
          filename,
          extension,
          normalizedStem,
          url: buildVideoUrl(platform, filename),
        };
        appendVideoCandidate(platform, normalizedStem, entry);
        const compactStem = normalizeCompactKey(normalizedStem);
        if (compactStem && compactStem !== normalizedStem) appendVideoCandidate(platform, compactStem, entry);
        videoManifestStats.files += 1;
        platformHasVideo = true;
      }
      if (platformHasVideo) videoManifestStats.platforms += 1;
    }
    console.log(`[LaunchBox Index] Video snap manifest ready - ${videoManifestStats.files.toLocaleString()} files across ${videoManifestStats.platforms.toLocaleString()} platforms`);
  } catch (error) {
    videoManifestStats.status = 'scan_failed';
    console.warn(`[LaunchBox Index] Failed to build video snap manifest: ${error.message}`);
  }
}

function ensureVideoManifestBuilt() {
  if (videoManifestBuilt) return;
  buildVideoManifest(getLaunchboxPaths());
}

function buildManualManifest(paths) {
  manualManifest.clear();
  manualManifestStats = { files: 0, platforms: 0, status: 'ok' };
  manualManifestBuilt = true;
  if (!paths?.manualsRoot || !fs.existsSync(paths.manualsRoot)) {
    manualManifestStats.status = 'missing_root';
    console.warn(`[LaunchBox Index] Manuals directory not found: ${paths?.manualsRoot || '(unconfigured)'}`);
    return;
  }

  try {
    const platforms = fs.readdirSync(paths.manualsRoot, { withFileTypes: true })
      .filter(entry => entry.isDirectory())
      .map(entry => entry.name)
      .sort();

    for (const platform of platforms) {
      const platformDir = path.join(paths.manualsRoot, platform);
      let files = [];
      try {
        files = fs.readdirSync(platformDir, { withFileTypes: true })
          .filter(entry => entry.isFile())
          .map(entry => entry.name);
      } catch (error) {
        console.debug('[LaunchBox Index] Manual manifest platform scan failed:', platform, error.message);
        continue;
      }

      let platformHasManual = false;
      for (const filename of files) {
        const extension = path.extname(filename).toLowerCase();
        if (!MANUAL_EXTENSIONS.has(extension)) continue;

        const normalizedStem = normalizeManualBaseName(filename);
        if (!normalizedStem) continue;

        const entry = {
          platform,
          filename,
          extension,
          normalizedStem,
          url: buildManualUrl(platform, filename),
        };
        appendManualCandidate(platform, normalizedStem, entry);
        const compactStem = normalizeCompactKey(normalizedStem);
        if (compactStem && compactStem !== normalizedStem) appendManualCandidate(platform, compactStem, entry);
        for (const alias of buildManualTitleAliases(filename)) {
          appendManualCandidate(platform, alias, entry);
        }
        manualManifestStats.files += 1;
        platformHasManual = true;
      }
      if (platformHasManual) manualManifestStats.platforms += 1;
    }
    console.log(`[LaunchBox Index] Manual manifest ready - ${manualManifestStats.files.toLocaleString()} PDFs across ${manualManifestStats.platforms.toLocaleString()} platforms`);
  } catch (error) {
    manualManifestStats.status = 'scan_failed';
    console.warn(`[LaunchBox Index] Failed to build manual manifest: ${error.message}`);
  }
}

function ensureManualManifestBuilt() {
  if (manualManifestBuilt) return;
  buildManualManifest(getLaunchboxPaths());
}

function platformMatchKeys(platform = '') {
  const normalized = normalizeKey(platform);
  if (!normalized) return new Set();

  const keys = new Set([normalized]);
  if (isArcadePlatform(platform)) keys.add('arcade');
  for (const alias of PLATFORM_HINT_ALIASES[normalized] || []) {
    const aliasKey = normalizeKey(alias);
    if (aliasKey) keys.add(aliasKey);
  }

  for (const [canonical, aliases] of Object.entries(PLATFORM_HINT_ALIASES)) {
    const canonicalKey = normalizeKey(canonical);
    const aliasKeys = aliases.map(alias => normalizeKey(alias)).filter(Boolean);
    if (canonicalKey === normalized || aliasKeys.includes(normalized)) {
      keys.add(canonicalKey);
      for (const aliasKey of aliasKeys) keys.add(aliasKey);
    }
  }

  return keys;
}

function platformLooselyMatches(indexPlatform = '', gamePlatform = '') {
  const indexReadyContract = readyArchivePlatformContractForValue(indexPlatform);
  const gameReadyContract = readyArchivePlatformContractForValue(gamePlatform);
  if (indexReadyContract || gameReadyContract) {
    return indexReadyContract?.platform === gameReadyContract?.platform;
  }

  const indexKeys = platformMatchKeys(indexPlatform);
  const gameKeys = platformMatchKeys(gamePlatform);
  if (!indexKeys.size || !gameKeys.size) return false;

  for (const key of indexKeys) {
    if (gameKeys.has(key)) return true;
  }
  // WHY(DEWEY-PLATFORM-WII-02): substring platform matching made "Wii U"
  // match plain "Wii"; only explicit aliases may bridge platform folder names.
  return false;
}

function appendTitleCandidate(titleKey, game) {
  if (!titleKey || !game) return;
  const existing = titleCandidates.get(titleKey) || [];
  const duplicate = existing.some(entry =>
    normalizeKey(entry.title) === normalizeKey(game.title) &&
    normalizeKey(entry.platform) === normalizeKey(game.platform)
  );
  if (!duplicate) {
    existing.push(game);
    titleCandidates.set(titleKey, existing);
  }
}

function registerPlatformTitle(platform = '', titleKey = '', game, options = {}) {
  const platformKey = normalizeKey(platform);
  if (!platformKey || !titleKey || !game) return;
  const titles = platformTitleIndex.get(platformKey) || new Map();
  const nextMatchKind = options.matchKind === 'exact' ? 'exact' : 'alias';
  const existing = titles.get(titleKey);
  if (!existing || (nextMatchKind === 'exact' && existing.matchKind !== 'exact')) {
    // WHY(DEWEY-OFFER-01): platform-hinted exact titles like NES "Super Mario Bros"
    // must outrank sequel aliases that collapse back to the same base title key.
    titles.set(titleKey, { game, matchKind: nextMatchKind });
  }
  platformTitleIndex.set(platformKey, titles);
}

function platformTitleEntryGame(entry) {
  if (!entry) return null;
  return entry.game || entry;
}

export function canonicalPlatform(platform = '') {
  const platformKey = normalizeKey(platform);
  if (!platformKey) return '';

  const hintedPlatforms = platformHintIndex.get(platformKey);
  if (hintedPlatforms?.size === 1) {
    return Array.from(hintedPlatforms)[0];
  }

  for (const stat of platformStats) {
    if (normalizeKey(stat.platform) === platformKey) return stat.platform;
  }

  for (const [canonical, aliases] of Object.entries(PLATFORM_HINT_ALIASES)) {
    const aliasKeys = [canonical, ...(aliases || [])].map(normalizeKey);
    if (!aliasKeys.includes(platformKey)) continue;
    const indexedPlatform = platformStats.find(stat => normalizeKey(stat.platform) === canonical);
    return indexedPlatform?.platform || canonical;
  }

  return platform;
}

function deweyMediaTitleExistsOnPlatform(titleKey = '', platform = '') {
  ensureDeweyImageIndexFresh();
  const entries = deweyMediaTitleIndex.get(titleKey) || [];
  return entries.some(entry => platformLooselyMatches(entry.platform, platform));
}

function deweyMediaTitleHasMediaOnPlatform(titleKey = '', platform = '', mediaTypeKey = '') {
  ensureDeweyImageIndexFresh();
  const entries = deweyMediaTitleIndex.get(titleKey) || [];
  return entries.some(entry =>
    platformLooselyMatches(entry.platform, platform) &&
    normalizeKey(entry.image_type_key || entry.image_type) === mediaTypeKey
  );
}

function deweyPlatformsWithExactMedia(titleKey = '', mediaTypeKey = '') {
  ensureDeweyImageIndexFresh();
  const platforms = new Set();
  const entries = deweyMediaTitleIndex.get(titleKey) || [];
  for (const entry of entries) {
    if (normalizeKey(entry.image_type_key || entry.image_type) === mediaTypeKey && entry.platform) {
      platforms.add(entry.platform);
    }
  }
  return Array.from(platforms).sort();
}

function platformDisplayName(platformKey = '') {
  const stat = platformStats.find(item => normalizeKey(item.platform) === platformKey);
  return stat?.platform || platformKey;
}

const HARDWARE_MEDIA_TYPE_LABELS = new Map([
  ['console photo', 'Console Photo'],
  ['controller', 'Controller'],
  ['accessories', 'Accessories'],
]);
const NES_ACCESSORY_TITLE_ALIASES = new Map([
  ['zapper', 'nintendo entertainment system zapper'],
  ['nes zapper', 'nintendo entertainment system zapper'],
  ['nintendo zapper', 'nintendo entertainment system zapper'],
  ['nintendo entertainment system zapper', 'nintendo entertainment system zapper'],
  ['light gun', 'nintendo entertainment system zapper'],
  ['lightgun', 'nintendo entertainment system zapper'],
  ['nes light gun', 'nintendo entertainment system zapper'],
  ['rob', 'nintendo entertainment system rob'],
  ['r o b', 'nintendo entertainment system rob'],
  ['nes rob', 'nintendo entertainment system rob'],
  ['nes r o b', 'nintendo entertainment system rob'],
  ['nintendo rob', 'nintendo entertainment system rob'],
  ['nintendo r o b', 'nintendo entertainment system rob'],
  ['nintendo entertainment system rob', 'nintendo entertainment system rob'],
  ['power pad', 'nintendo entertainment system power pad'],
  ['nes power pad', 'nintendo entertainment system power pad'],
  ['nintendo power pad', 'nintendo entertainment system power pad'],
  ['nintendo entertainment system power pad', 'nintendo entertainment system power pad'],
]);

function formatHardwareTitleKey(titleKey = '') {
  if (titleKey === 'nintendo entertainment system rob') return 'Nintendo Entertainment System R.O.B.';
  return String(titleKey || '')
    .split(/\s+/)
    .filter(Boolean)
    .map(part => part.charAt(0).toUpperCase() + part.slice(1))
    .join(' ');
}

export function deriveExactHardwareTitle(title = '', platform = '', mediaType = '') {
  const mediaTypeKey = normalizeKey(mediaType);
  const canonical = canonicalPlatform(platform || title);
  const canonicalKey = normalizeKey(canonical);
  const titleKey = normalizeKey(title);
  const mediaTypeLabel = HARDWARE_MEDIA_TYPE_LABELS.get(mediaTypeKey) || mediaType;

  if (mediaTypeKey === 'console photo' && canonicalKey) {
    // WHY(DEWEY-HARDWARE-01): console hardware photos use "<platform> Console"
    // catalog titles, so a bare "Dreamcast" never searches game titles.
    return {
      title: `${canonical} Console`,
      platform: canonical,
      canonical_platform: canonical,
      media_type: mediaTypeLabel,
    };
  }

  if (mediaTypeKey === 'controller' && canonicalKey) {
    // WHY(DEWEY-HARDWARE-01): controller photos use "<platform> Controller";
    // exact-only misses stay misses when that cell is absent.
    return {
      title: `${canonical} Controller`,
      platform: canonical,
      canonical_platform: canonical,
      media_type: mediaTypeLabel,
    };
  }

  if (mediaTypeKey !== 'accessories') {
    return {
      title,
      platform,
      canonical_platform: canonicalPlatform(platform),
      media_type: mediaType,
    };
  }

  const aliasTitleKey = NES_ACCESSORY_TITLE_ALIASES.get(titleKey) || '';
  let accessoryPlatform = platform ? canonicalPlatform(platform) : '';
  if (!accessoryPlatform && aliasTitleKey) {
    const platforms = deweyPlatformsWithExactMedia(aliasTitleKey, 'accessories');
    if (platforms.length === 1) {
      accessoryPlatform = platforms[0];
    }
  }

  if (accessoryPlatform) {
    const platformKey = normalizeKey(accessoryPlatform);
    const candidates = [
      aliasTitleKey,
      titleKey,
      titleKey && !titleKey.startsWith(`${platformKey} `) ? `${platformKey} ${titleKey}` : '',
    ].filter(Boolean);
    for (const candidateTitleKey of [...new Set(candidates)]) {
      if (deweyMediaTitleHasMediaOnPlatform(candidateTitleKey, accessoryPlatform, 'accessories')) {
        return {
          title: formatHardwareTitleKey(candidateTitleKey),
          platform: accessoryPlatform,
          canonical_platform: accessoryPlatform,
          media_type: mediaTypeLabel,
        };
      }
    }
  }

  return {
    title,
    platform,
    canonical_platform: accessoryPlatform,
    media_type: mediaTypeLabel,
  };
}

export function resolveExactCatalogEntry(title = '', platform = '') {
  const canonical = canonicalPlatform(platform);
  const platformKey = normalizeKey(canonical);
  const titleKey = normalizeKey(title);
  if (!titleKey || !platformKey) {
    return { outcome: 'miss', status: 'miss', catalogStatus: 'miss', canonical_platform: canonical || '' };
  }

  const titles = platformTitleIndex.get(platformKey);
  const exactEntry = titles?.get(titleKey);
  if (exactEntry?.matchKind === 'exact') {
    return {
      outcome: 'hit',
      status: 'hit',
      catalogStatus: 'hit',
      game: enrichGameWithDeweyKnowledge(exactEntry.game),
      canonical_platform: canonical,
    };
  }

  const knowledgeDocument = findDeweyKnowledgeDocumentByTitleKey(titleKey, canonical);
  if (knowledgeDocument) {
    // WHY(DEWEY-PS1-KB-01): PlayStation's installed LaunchBox XML is a subset;
    // Dewey KB is the full local title source, so a KB hit is not a local miss.
    return {
      outcome: 'hit',
      status: 'hit',
      catalogStatus: 'hit',
      game: gameFromDeweyKnowledgeDocument(knowledgeDocument, { mediaOnlyArchiveMatch: true }),
      canonical_platform: canonical,
      mediaOnlyArchiveMatch: true,
      knowledgeMetadata: true,
    };
  }

  if (deweyMediaTitleExistsOnPlatform(titleKey, canonical)) {
    return {
      outcome: 'hit',
      status: 'hit',
      catalogStatus: 'hit',
      game: {
        title,
        platform: canonical,
        publisher: '',
        developer: '',
        releaseDate: '',
        notes: 'Local Dewey artwork-only media entry.',
        genre: 'Dewey artwork',
        mediaOnlyArchiveMatch: true,
        playableMetadata: false,
      },
      canonical_platform: canonical,
      mediaOnlyArchiveMatch: true,
    };
  }

  const platformsAvailable = [];
  for (const [candidatePlatformKey, candidateTitles] of platformTitleIndex.entries()) {
    const entry = candidateTitles.get(titleKey);
    if (entry?.matchKind === 'exact') platformsAvailable.push(platformDisplayName(candidatePlatformKey));
  }
  for (const [candidateTitleKey, entries] of deweyMediaTitleIndex.entries()) {
    if (candidateTitleKey !== titleKey) continue;
    for (const entry of entries) {
      const entryPlatformKey = normalizeKey(entry.platform);
      const displayName = platformDisplayName(entryPlatformKey);
      if (displayName && !platformsAvailable.includes(displayName)) platformsAvailable.push(displayName);
    }
  }

  if (platformsAvailable.length) {
    return {
      outcome: 'clarify',
      status: 'clarify',
      catalogStatus: 'platform_mismatch',
      canonical_platform: canonical,
      platforms_available: platformsAvailable.sort(),
    };
  }

  return {
    outcome: 'miss',
    status: 'miss',
    catalogStatus: 'miss',
    canonical_platform: canonical,
  };
}

const PLATFORM_HINT_ALIASES = {
  // Superseded by backend /platform-aliases as the single alias source; delete when launchboxIndex/Dewey migrates in Step 5.
  'arcade mame': ['arcade', 'mame', 'arcade mame'],
  // WHY(DEWEY-ATARI2600-CONTRACT-02): bare "Atari" and bare "VCS" are
  // family-level terms, not a safe Atari 2600 hard platform lock.
  'atari 2600': ['atari 2600', '2600', 'atari vcs'],
  'atari 7800': ['atari 7800', '7800'],
  'atari lynx': ['atari lynx', 'lynx'],
  // WHY(DEWEY-ATARI-ST-CONTRACT-01): Atari ST aliases are explicit model
  // names; bare "ST" and bare Atari remain too ambiguous to hard-lock.
  'atari st': ['atari st', 'atarist', 'atari 520st', 'atari 520 st', 'atari 1040st', 'atari 1040 st', 'atari ste', 'atari mega st'],
  // WHY(DEWEY-APPLE2-CONTRACT-01): Apple II aliases are explicit family/model
  // names; bare Apple, bare II, and IIGS stay unclaimed for separate contracts.
  'apple ii': ['apple ii', 'apple 2', 'apple ii plus', 'apple 2 plus', 'apple iie', 'apple 2e', 'apple iic', 'apple 2c'],
  // WHY(DEWEY-ZX-SPECTRUM-CONTRACT-01): Spectrum aliases lock only the base
  // archive shelf; bare ZX/Sinclair and later/adjacent Sinclair systems stay out.
  'sinclair zx spectrum': ['sinclair zx spectrum', 'zx spectrum 48k', 'zx spectrum 128k', 'zx spectrum', 'spectrum 48k', 'spectrum 128k', 'spectrum'],
  // WHY(DEWEY-AMSTRAD-CPC-CONTRACT-01): CPC aliases identify the computer
  // archive shelf; bare Amstrad and GX4000 are intentionally not aliases.
  'amstrad cpc': ['amstrad cpc 464', 'amstrad cpc 664', 'amstrad cpc 6128', 'amstrad cpc', 'cpc 464', 'cpc464', 'cpc 664', 'cpc664', 'cpc 6128', 'cpc6128', 'cpc'],
  // WHY(DEWEY-SHARP-X68000-CONTRACT-01): X68000 aliases identify the archive
  // computer shelf; bare Sharp, X68, and X68030 stay unclaimed.
  'sharp x68000': ['sharp x68000', 'x68000', 'x 68000', 'x68k'],
  // WHY(DEWEY-WINDOWS3X-CONTRACT-01): Windows 3.x aliases must be precise so
  // generic Windows/PC/DOS and later Windows shelves stay unclaimed.
  'microsoft windows 3x': [
    'microsoft windows 3.x',
    'microsoft windows 3x',
    'microsoft windows 3 x',
    'windows 3.x',
    'windows 3x',
    'windows 3 x',
    'win 3.x',
    'win 3x',
    'win 3 x',
    'win3x',
    'windows 3.0',
    'windows 30',
    'win 3.0',
    'win 30',
    'windows 3.1',
    'windows 31',
    'win 3.1',
    'win 31',
    'windows 3.11',
    'windows 311',
    'win 3.11',
    'win 311',
  ],
  // WHY(DEWEY-MSX2PLUS-CONTRACT-01): MSX2+ is its own archive shelf; it must
  // win before plain MSX2 aliases now that plus signs are normalized as words.
  'microsoft msx2 plus': ['microsoft msx2+', 'microsoft msx 2+', 'msx2+', 'msx 2+', 'microsoft msx2 plus', 'microsoft msx 2 plus', 'msx2 plus', 'msx 2 plus'],
  // WHY(DEWEY-MSX2-CONTRACT-01): MSX2 has its own archive shelf; MSX2+ and
  // Turbo R remain separate from this contract.
  'microsoft msx2': ['microsoft msx2', 'microsoft msx 2', 'msx2', 'msx 2'],
  // WHY(DEWEY-MSX-CONTRACT-01): base MSX aliases must not collapse adjacent
  // MSX2/MSX2+/Turbo R shelves into the first-generation MSX archive.
  'microsoft msx': ['microsoft msx', 'msx', 'msx1', 'msx 1'],
  'colecovision': ['colecovision', 'coleco vision'],
  // WHY(DEWEY-WONDERSWAN-COLOR-CONTRACT-01): Color/WSC is a separate
  // archive-only shelf and must be preferred before base WonderSwan.
  'wonderswan color': ['wonderswan color', 'wonder swan color', 'bandai wonderswan color', 'bandai wonder swan color', 'wsc'],
  // WHY(DEWEY-WONDERSWAN-CONTRACT-01): base WonderSwan accepts explicit
  // WonderSwan wording only; Color/SwanCrystal/WS/bare Bandai stay out.
  'wonderswan': ['wonderswan', 'wonder swan', 'bandai wonderswan', 'bandai wonder swan'],
  'nintendo entertainment system': ['nes', 'nintendo entertainment system', 'famicom'],
  'super nintendo entertainment system': ['snes', 'super nintendo', 'super nintendo entertainment system', 'super famicom'],
  'nintendo game boy': ['game boy', 'gameboy', 'gb'],
  // WHY(DEWEY-GBC-CONTRACT-01): GBC accepts explicit full/shelf aliases only;
  // bare Nintendo, Color, and handheld remain unsafe family words.
  'nintendo game boy color': ['nintendo game boy color', 'game boy color', 'gameboy color', 'gameboycolor', 'gbc'],
  'nintendo game boy advance': ['game boy advance', 'gameboy advance', 'gba'],
  // WHY(DEWEY-N64DD-CONTRACT-01): 64DD aliases name a separate archive-only
  // add-on shelf and must be preferred before base N64 aliases.
  'nintendo 64 dd': ['nintendo 64 dd', 'nintendo 64dd', 'nintendo 64 disk drive', 'n64dd', 'n64 dd', 'n64 disk drive', '64dd', '64 dd'],
  // WHY(DEWEY-N64-CONTRACT-01): N64 aliases scope the archive-only base shelf;
  // Nintendo 64DD/64DD remain separate and are excluded below.
  'nintendo 64': ['nintendo 64', 'n64', 'n 64'],
  // WHY(DEWEY-GAMECUBE-CONTRACT-01): "GC" can be conversational shorthand
  // outside Nintendo; only full GameCube wording or GCN should hard-lock.
  'nintendo gamecube': ['nintendo gamecube', 'gamecube', 'game cube', 'gcn'],
  // WHY(DEWEY-TURBOGRAFX-CD-CONTRACT-01): CD-ROM2/TurboDuo wording names the
  // archive-only CD shelf; it must resolve before plain PC Engine/TG-16.
  'nec turbografxcd': [
    'nec turbografx cd',
    'nec turbo grafx cd',
    'turbografx cd',
    'turbografxcd',
    'turbo grafx cd',
    'turbo cd',
    'turbocd',
    'turboduo',
    'turbo duo',
    'pc engine cd',
    'pc engine cd rom2',
    'pc engine super cd rom2',
    'pc engine cd-rom2',
    'pc engine super cd-rom2',
    'pc-engine cd',
    'pce cd',
    'pce-cd',
    'pcecd',
    'super cd rom2',
    'super cd-rom2',
  ],
  // WHY(DEWEY-TURBOGRAFX-CONTRACT-01): bare "NEC" and "PCE" are family
  // shorthand, not safe hard locks for the installed TG-16 platform.
  'nec turbografx 16': ['nec turbografx 16', 'nec turbografx16', 'turbografx 16', 'turbografx16', 'turbo grafx 16', 'turbo grafx16', 'turbografx', 'turbo grafx', 'tg16', 'tg 16', 'pc engine'],
  // WHY(DEWEY-WII-U-WARE-CONTRACT-01): Wii U Ware is archive-only and must
  // stay separate from base Wii U, WiiWare, and Wii U VC shelves.
  'nintendo wii u ware': ['nintendo wii u ware', 'nintendo wiiu ware', 'wii u ware', 'wiiu ware', 'wii uware', 'wiiuware'],
  // WHY(DEWEY-WII-U-VC-CONTRACT-01): Wii U VC is archive-only and must stay
  // separate from base Wii U, WiiWare, and Wii U Ware shelves.
  'nintendo wii u vc': ['nintendo wii u vc', 'nintendo wiiu vc', 'wii u vc', 'wiiu vc', 'nintendo wii u virtual console', 'nintendo wiiu virtual console', 'wii u virtual console', 'wiiu virtual console'],
  'nintendo wii u': ['nintendo wii u', 'nintendo wiiu', 'wii u', 'wiiu'],
  // WHY(DEWEY-WIIWARE-CONTRACT-01): WiiWare is archive-only and separate
  // from base Wii, Wii U, Wii U Ware, and Wii U VC shelves.
  'nintendo wiiware': ['nintendo wiiware', 'nintendo wii ware', 'wiiware', 'wii ware'],
  // WHY(DEWEY-WII-CONTRACT-01): Wii aliases name the base archive shelf;
  // Wii U/WiiWare/bare Nintendo are excluded by preference guards below.
  'nintendo wii': ['nintendo wii', 'wii'],
  // WHY(DEWEY-C64-CONTRACT-01): Commodore 64 has no LaunchBox XML here; C64
  // wording must lock to the Dewey archive platform instead of clarifying.
  'commodore 64': ['commodore 64', 'commodore64', 'c64'],
  // WHY(DEWEY-MSDOS-CONTRACT-01): safe DOS wording maps to the archive shelf;
  // bare PC/IBM PC stay unclaimed until a separate PC contract is approved.
  'microsoft msdos': ['microsoft msdos', 'microsoft ms dos', 'msdos', 'ms dos', 'dos'],
  // WHY(DEWEY-AMIGA-CD32-CONTRACT-01): CD32 is not the base Amiga shelf; these
  // exact aliases scope the smaller console archive before bare Amiga aliases.
  'commodore amiga cd32': ['commodore amiga cd32', 'amiga cd32', 'commodore cd32', 'cd32', 'cd 32'],
  // WHY(DEWEY-AMIGA-CONTRACT-01): base Amiga is archive-only and has no
  // LaunchBox XML, so exact model aliases must scope Dewey archive search.
  'commodore amiga': ['commodore amiga', 'amiga', 'amiga 500', 'a500', 'amiga 600', 'a600', 'amiga 1200', 'a1200'],
  // WHY(DEWEY-MASTER-SYSTEM-CONTRACT-01): Master System is archive-only; SMS
  // and qualified Mark III names lock this shelf without claiming bare Sega.
  'sega master system': ['sega master system', 'master system', 'sms', 'sega mark iii', 'sega mark 3'],
  // WHY(DEWEY-GAME-GEAR-CONTRACT-01): Game Gear is archive-only; bare Sega and
  // short GG stay unclaimed so adjacent Sega shelves do not collapse into it.
  'sega game gear': ['sega game gear', 'game gear'],
  // WHY(DEWEY-DS-CONTRACT-01): DS is accepted as an exact short token; do not
  // add bare Nintendo or handheld as aliases because they are family words.
  'nintendo ds': ['nintendo ds', 'nds', 'ds', 'nintendo dual screen'],
  // WHY(DEWEY-SWITCH-CONTRACT-01): Switch aliases lock only the base archive
  // shelf; Switch 2/eShop/Online and generic UI action text stay excluded.
  'nintendo switch': ['nintendo switch', 'switch'],
  // WHY(DEWEY-SEGA-CD-CONTRACT-01): Sega CD/Mega CD aliases name the archive
  // CD add-on shelf; Genesis/Mega Drive and bare Sega/CD stay separate.
  'sega cd': ['sega cd', 'sega-cd', 'segacd', 'mega cd', 'mega-cd', 'megacd', 'sega mega cd', 'sega mega-cd', 'sega megacd'],
  // WHY(DEWEY-SATURN-CONTRACT-01): Saturn names the base archive shelf;
  // bare Sega, SS, ST-V, and Saturn Gun Games stay excluded below.
  'sega saturn': ['sega saturn', 'saturn'],
  // WHY(DEWEY-JAGUAR-CONTRACT-01): base Jaguar is archive-only here; Jaguar
  // CD, Jaguar XJ220, and bare Atari remain excluded below.
  'atari jaguar': ['atari jaguar', 'jaguar'],
  // WHY(DEWEY-3DO-CONTRACT-01): base 3DO aliases lock the archive shelf while
  // M2/FZ/Panasonic company wording stays outside this contract.
  'panasonic 3do': ['panasonic 3do', '3do', '3do interactive multiplayer'],
  // WHY(DEWEY-TANDY-COCO-CONTRACT-01): only qualified CoCo/Color Computer
  // aliases lock this shelf; bare CoCo/TRS-80/Tandy are collision-prone.
  'tandy trs80 color computer': ['tandy trs 80 color computer', 'tandy trs-80 color computer', 'trs 80 color computer', 'trs-80 color computer', 'tandy color computer', 'radio shack color computer', 'tandy coco', 'trs 80 coco', 'trs-80 coco', 'tandy color computer 2', 'tandy color computer 3', 'trs 80 color computer 2', 'trs 80 color computer 3', 'trs-80 color computer 2', 'trs-80 color computer 3', 'radio shack color computer 2', 'radio shack color computer 3'],
  // WHY(DEWEY-XBOX360-CONTRACT-01): Xbox 360 is separate from base Xbox and
  // must be resolved before shorter Xbox aliases are considered.
  'microsoft xbox 360': ['microsoft xbox 360', 'xbox 360', 'xbox360', 'x360'],
  // WHY(DEWEY-XBOX-CONTRACT-01): base Xbox is archive-only here; Xbox 360,
  // Xbox One/Series, XBLA, and bare Microsoft stay excluded below.
  'microsoft xbox': ['microsoft xbox', 'xbox', 'original xbox', 'xbox classic'],
  // WHY(DEWEY-INTELLIVISION-CONTRACT-01): Intellivision has an archive-only
  // shelf; bare Mattel/INTV/M Network remain excluded as family/publisher terms.
  'mattel intellivision': ['mattel intellivision', 'intellivision'],
  'sega genesis': ['sega genesis', 'genesis', 'mega drive', 'megadrive', 'sega mega drive'],
  'sega dreamcast': ['sega dreamcast', 'dreamcast', 'dc'],
  'sega 32x': ['sega 32x', '32x'],
  // WHY(DEWEY-PSP-MINIS-CONTRACT-01): runtime truth is Sony PSP Minis, but
  // the inherited artwork folder is named Sony Playstation Minis.
  'sony psp minis': ['sony psp minis', 'psp minis', 'sony playstation minis', 'playstation minis', 'sony playstation mini', 'playstation mini', 'sony minis', 'ps minis'],
  // WHY(DEWEY-PSP-CONTRACT-01): PSP/PlayStation Portable is a playable
  // LaunchBox platform and must not fall through to generic PS1 handling.
  'sony psp': ['sony psp', 'psp', 'sony playstation portable', 'playstation portable'],
  'sony playstation': ['playstation', 'playstation 1', 'ps1', 'psx', 'ps one', 'psone'],
  'sony playstation 2': ['sony playstation 2', 'sony playstation2', 'playstation 2', 'playstation2', 'ps2'],
  'sony playstation 3': ['sony playstation 3', 'sony playstation3', 'playstation 3', 'playstation3', 'ps3'],
};

for (const { platform, aliases } of READY_ARCHIVE_PLATFORM_ALIAS_ENTRIES) {
  // WHY(DEWEY-READY-ARCHIVE-BATCH-01): the remaining clean shelves use one
  // strict alias source instead of editing every Dewey lookup table by hand.
  PLATFORM_HINT_ALIASES[normalizeKey(platform)] = aliases;
}

const QUERY_PLATFORM_PREFERENCES = [
  ...READY_ARCHIVE_PLATFORM_ALIAS_ENTRIES.map(({ platform, aliases }) => ({
    patterns: aliases,
    platforms: [platform],
  })),
  { patterns: ['arcade mame', 'mame', 'arcade'], platforms: ['Arcade MAME', 'Arcade'] },
  // WHY(DEWEY-ATARI2600-CONTRACT-01): bare "Atari" and modern bare "VCS"
  // are family/hardware terms; only explicit 2600 wording is a hard lock.
  { patterns: ['atari 2600', '2600', 'atari vcs'], platforms: ['Atari 2600'] },
  { patterns: ['atari 7800', '7800'], platforms: ['Atari 7800'] },
  // WHY(DEWEY-JAGUAR-CONTRACT-01): Jaguar aliases scope the base archive shelf
  // without claiming Jaguar CD, Jaguar XJ220, or bare Atari.
  { patterns: ['atari jaguar', 'jaguar'], platforms: ['Atari Jaguar'] },
  // WHY(DEWEY-3DO-CONTRACT-01): 3DO aliases scope the base archive shelf
  // without claiming M2/FZ/Panasonic company or hardware context.
  { patterns: ['panasonic 3do', '3do interactive multiplayer', '3do'], platforms: ['Panasonic 3DO'] },
  // WHY(DEWEY-TANDY-COCO-CONTRACT-01): Tandy CoCo aliases scope the Color
  // Computer shelf without claiming bare CoCo, Tandy, TRS-80, or Dragon.
  { patterns: ['tandy trs 80 color computer', 'tandy trs-80 color computer', 'trs 80 color computer', 'trs-80 color computer', 'tandy color computer', 'radio shack color computer', 'tandy coco', 'trs 80 coco', 'trs-80 coco', 'tandy color computer 2', 'tandy color computer 3', 'trs 80 color computer 2', 'trs 80 color computer 3', 'trs-80 color computer 2', 'trs-80 color computer 3', 'radio shack color computer 2', 'radio shack color computer 3'], platforms: ['Tandy TRS-80 Color Computer'] },
  { patterns: ['atari lynx', 'lynx'], platforms: ['Atari Lynx'] },
  // WHY(DEWEY-ATARI-ST-CONTRACT-01): explicit ST model wording maps to the
  // archive shelf, while bare "ST" and bare Atari stay unclaimed.
  { patterns: ['atari st', 'atarist', 'atari 520st', 'atari 520 st', 'atari 1040st', 'atari 1040 st', 'atari ste', 'atari mega st'], platforms: ['Atari ST'] },
  // WHY(DEWEY-APPLE2-CONTRACT-01): Apple II wording scopes archive-only media
  // without stealing bare Apple, bare II, or Apple IIGS requests.
  { patterns: ['apple ii', 'apple 2', 'apple ii plus', 'apple 2 plus', 'apple iie', 'apple 2e', 'apple iic', 'apple 2c'], platforms: ['Apple II'] },
  // WHY(DEWEY-ZX-SPECTRUM-CONTRACT-01): Spectrum is archive-only; explicit
  // Spectrum/48K/128K wording scopes media without claiming ZX81/QL/Next.
  { patterns: ['sinclair zx spectrum', 'zx spectrum 48k', 'zx spectrum 128k', 'zx spectrum', 'spectrum 48k', 'spectrum 128k', 'spectrum'], platforms: ['Sinclair ZX Spectrum'] },
  // WHY(DEWEY-AMSTRAD-CPC-CONTRACT-01): CPC wording scopes archive-only media
  // without treating bare Amstrad or GX4000 as the same platform.
  { patterns: ['amstrad cpc 464', 'amstrad cpc 664', 'amstrad cpc 6128', 'amstrad cpc', 'cpc 464', 'cpc464', 'cpc 664', 'cpc664', 'cpc 6128', 'cpc6128', 'cpc'], platforms: ['Amstrad CPC'] },
  // WHY(DEWEY-SHARP-X68000-CONTRACT-01): X68000 wording scopes archive-only
  // media without treating bare Sharp, X68, or X68030 as the same platform.
  { patterns: ['sharp x68000', 'x68000', 'x 68000', 'x68k'], platforms: ['Sharp X68000'] },
  // WHY(DEWEY-WINDOWS3X-CONTRACT-01): Windows 3.x wording scopes the
  // logo-only archive shelf without absorbing generic Windows/PC/DOS turns.
  {
    patterns: [
      'microsoft windows 3.x',
      'microsoft windows 3x',
      'microsoft windows 3 x',
      'windows 3.x',
      'windows 3x',
      'windows 3 x',
      'win 3.x',
      'win 3x',
      'win 3 x',
      'win3x',
      'windows 3.0',
      'windows 30',
      'win 3.0',
      'win 30',
      'windows 3.1',
      'windows 31',
      'win 3.1',
      'win 31',
      'windows 3.11',
      'windows 311',
      'win 3.11',
      'win 311',
    ],
    platforms: ['Microsoft Windows 3.x'],
  },
  // WHY(DEWEY-MSX2PLUS-CONTRACT-01): MSX2+ is archive-only and distinct from
  // plain MSX2; Turbo R remains unclaimed.
  { patterns: ['microsoft msx2+', 'microsoft msx 2+', 'msx2+', 'msx 2+', 'microsoft msx2 plus', 'microsoft msx 2 plus', 'msx2 plus', 'msx 2 plus'], platforms: ['Microsoft MSX2+'] },
  // WHY(DEWEY-MSX2-CONTRACT-01): MSX2 is archive-only and distinct from base
  // MSX; MSX2+ and Turbo R are excluded below as separate/future shelves.
  { patterns: ['microsoft msx2', 'microsoft msx 2', 'msx2', 'msx 2'], platforms: ['Microsoft MSX2'] },
  // WHY(DEWEY-MSX-CONTRACT-01): base MSX is archive-only; MSX2/MSX2+ wording
  // is excluded below so adjacent MSX shelves remain separate contracts.
  { patterns: ['microsoft msx', 'msx', 'msx1', 'msx 1'], platforms: ['Microsoft MSX'] },
  { patterns: ['colecovision', 'coleco vision'], platforms: ['ColecoVision'] },
  // WHY(DEWEY-WONDERSWAN-COLOR-CONTRACT-01): Color/WSC wording names its own
  // archive shelf and must not collapse into base WonderSwan.
  { patterns: ['bandai wonderswan color', 'bandai wonder swan color', 'wonderswan color', 'wonder swan color', 'wsc'], platforms: ['WonderSwan Color'] },
  // WHY(DEWEY-WONDERSWAN-CONTRACT-01): base WonderSwan is archive-only; Color
  // and SwanCrystal aliases are excluded below for separate or unsafe shelves.
  { patterns: ['bandai wonderswan', 'bandai wonder swan', 'wonderswan', 'wonder swan'], platforms: ['WonderSwan'] },
  // WHY(DEWEY-CONSOLE-CONTRACT-10): "Super Nintendo Entertainment System"
  // contains the NES alias phrase; resolve the longer platform first.
  { patterns: ['snes', 'super nintendo', 'super nintendo entertainment system', 'super famicom'], platforms: ['Super Nintendo Entertainment System'] },
  { patterns: ['nes', 'nintendo entertainment system', 'famicom'], platforms: ['Nintendo Entertainment System'] },
  // WHY(DEWEY-GBC-CONTRACT-01): GBC is a separate archive-only shelf from
  // original Game Boy and GBA, so the full alias must strip as one platform.
  { patterns: ['nintendo game boy color', 'game boy color', 'gameboy color', 'gameboycolor', 'gbc'], platforms: ['Nintendo Game Boy Color'] },
  { patterns: ['game boy advance', 'gameboy advance', 'gba'], platforms: ['Nintendo Game Boy Advance'] },
  { patterns: ['game boy', 'gameboy', 'gb'], platforms: ['Nintendo Game Boy'] },
  // WHY(DEWEY-N64DD-CONTRACT-01): 64DD has a separate archive-only contract,
  // so its longer aliases must be evaluated before base Nintendo 64.
  { patterns: ['nintendo 64 dd', 'nintendo 64dd', 'nintendo 64 disk drive', 'n64dd', 'n64 dd', 'n64 disk drive', '64dd', '64 dd'], platforms: ['Nintendo 64 DD'] },
  // WHY(DEWEY-N64-CONTRACT-01): N64 is archive-only here; the DD add-on is a
  // separate shelf and must not collapse into the base platform.
  { patterns: ['nintendo 64', 'n64', 'n 64'], platforms: ['Nintendo 64'] },
  // WHY(DEWEY-DS-CONTRACT-01): DS/NDS are exact platform tokens here; generic
  // Nintendo/handheld and 3DS/DSi-family terms stay outside this archive shelf.
  { patterns: ['nintendo ds', 'nds', 'ds', 'nintendo dual screen'], platforms: ['Nintendo DS'] },
  // WHY(DEWEY-SWITCH-CONTRACT-01): Switch is archive-only here; Switch 2,
  // eShop, Online, and UI action text are excluded before this preference wins.
  { patterns: ['nintendo switch', 'switch'], platforms: ['Nintendo Switch'] },
  { patterns: ['nintendo gamecube', 'gamecube', 'game cube', 'gcn'], platforms: ['Nintendo GameCube'] },
  // WHY(DEWEY-TURBOGRAFX-CD-CONTRACT-01): CD-ROM2/TurboDuo aliases are a
  // distinct archive-only shelf and should not fall through to HuCard TG-16.
  {
    patterns: [
      'nec turbografx cd',
      'nec turbo grafx cd',
      'turbografx cd',
      'turbografxcd',
      'turbo grafx cd',
      'turbo cd',
      'turbocd',
      'turboduo',
      'turbo duo',
      'pc engine cd',
      'pc engine cd rom2',
      'pc engine super cd rom2',
      'pc engine cd-rom2',
      'pc engine super cd-rom2',
      'pc-engine cd',
      'pce cd',
      'pce-cd',
      'pcecd',
      'super cd rom2',
      'super cd-rom2',
    ],
    platforms: ['NEC TurboGrafx-CD'],
  },
  { patterns: ['nec turbografx 16', 'nec turbografx16', 'turbografx 16', 'turbografx16', 'turbo grafx 16', 'turbo grafx16', 'turbografx', 'turbo grafx', 'tg16', 'tg 16', 'pc engine'], platforms: ['NEC TurboGrafx-16'] },
  // WHY(DEWEY-WII-U-WARE-CONTRACT-01): service-store wording should scope the
  // logo-only archive before the shorter base Wii U alias can match.
  { patterns: ['nintendo wii u ware', 'nintendo wiiu ware', 'wii u ware', 'wiiu ware', 'wii uware', 'wiiuware'], platforms: ['Nintendo Wii U Ware'] },
  // WHY(DEWEY-WII-U-VC-CONTRACT-01): Virtual Console wording should scope the
  // video/logo archive before base Wii U or base Wii aliases can match.
  { patterns: ['nintendo wii u vc', 'nintendo wiiu vc', 'wii u vc', 'wiiu vc', 'nintendo wii u virtual console', 'nintendo wiiu virtual console', 'wii u virtual console', 'wiiu virtual console'], platforms: ['Nintendo Wii U VC'] },
  { patterns: ['nintendo wii u', 'nintendo wiiu', 'wii u', 'wiiu'], platforms: ['Nintendo Wii U'] },
  // WHY(DEWEY-WIIWARE-CONTRACT-01): WiiWare wording should scope the
  // downloadable archive shelf before the shorter base Wii alias can match.
  { patterns: ['nintendo wiiware', 'nintendo wii ware', 'wiiware', 'wii ware'], platforms: ['Nintendo WiiWare'] },
  // WHY(DEWEY-WII-CONTRACT-01): "from the Wii" is an archive-only platform
  // lock; Wii U/WiiWare/bare Nintendo are excluded by preference guards below.
  { patterns: ['nintendo wii', 'wii'], platforms: ['Nintendo Wii'] },
  // WHY(DEWEY-C64-CONTRACT-01): C64 is an archive-backed computer platform,
  // not a playable LaunchBox roster, so explicit aliases must be exact.
  { patterns: ['commodore 64', 'commodore64', 'c64'], platforms: ['Commodore 64'] },
  // WHY(DEWEY-MSDOS-CONTRACT-01): DOS is archive-only, but explicit DOS
  // aliases should not fall through to unrelated arcade/computer matches.
  { patterns: ['microsoft msdos', 'microsoft ms dos', 'msdos', 'ms dos', 'dos'], platforms: ['Microsoft MS-DOS'] },
  // WHY(DEWEY-AMIGA-CD32-CONTRACT-01): CD32 aliases must resolve before bare
  // Amiga so the console shelf does not collapse into the computer shelf.
  { patterns: ['commodore amiga cd32', 'amiga cd32', 'commodore cd32', 'cd32', 'cd 32'], platforms: ['Commodore Amiga CD32'] },
  // WHY(DEWEY-AMIGA-CONTRACT-01): base Amiga aliases are archive locks; CD32
  // and CDTV names are excluded below as separate future shelves.
  { patterns: ['commodore amiga', 'amiga', 'amiga 500', 'a500', 'amiga 600', 'a600', 'amiga 1200', 'a1200'], platforms: ['Commodore Amiga'] },
  // WHY(DEWEY-MASTER-SYSTEM-CONTRACT-01): only Master System/SMS/qualified
  // Mark III wording should scope this archive-only Sega shelf.
  { patterns: ['sega master system', 'master system', 'sms', 'sega mark iii', 'sega mark 3'], platforms: ['Sega Master System'] },
  // WHY(DEWEY-GAME-GEAR-CONTRACT-01): only full Game Gear wording scopes this
  // archive-only handheld shelf; bare Sega/GG remain unsafe.
  { patterns: ['sega game gear', 'game gear'], platforms: ['Sega Game Gear'] },
  // WHY(DEWEY-SEGA-CD-CONTRACT-01): Sega CD/Mega CD wording scopes the
  // archive-only CD shelf without changing Genesis/Mega Drive routing.
  { patterns: ['sega cd', 'sega-cd', 'segacd', 'mega cd', 'mega-cd', 'megacd', 'sega mega cd', 'sega mega-cd', 'sega megacd'], platforms: ['Sega CD'] },
  // WHY(DEWEY-SATURN-CONTRACT-01): only explicit Saturn wording scopes the
  // archive-only base Saturn shelf; ST-V and Gun Games remain separate.
  { patterns: ['sega saturn', 'saturn'], platforms: ['Sega Saturn'] },
  // WHY(DEWEY-XBOX360-CONTRACT-01): Xbox 360 aliases lock to the archive-only
  // shelf while base Xbox/One/Series/XBLA remain separate.
  { patterns: ['microsoft xbox 360', 'xbox 360', 'xbox360', 'x360'], platforms: ['Microsoft Xbox 360'] },
  // WHY(DEWEY-XBOX-CONTRACT-01): only base Xbox wording scopes the archive-only
  // shelf; 360/One/Series/XBLA and bare Microsoft stay separate or unclaimed.
  { patterns: ['microsoft xbox', 'xbox', 'original xbox', 'xbox classic'], platforms: ['Microsoft Xbox'] },
  // WHY(DEWEY-INTELLIVISION-CONTRACT-01): only exact Intellivision wording
  // scopes this archive shelf; Mattel/INTV/M Network are excluded below.
  { patterns: ['mattel intellivision', 'intellivision'], platforms: ['Mattel Intellivision'] },
  { patterns: ['sega dreamcast', 'dreamcast', 'dc'], platforms: ['Sega Dreamcast'] },
  { patterns: ['sega genesis', 'genesis', 'mega drive', 'megadrive', 'sega mega drive'], platforms: ['Sega Genesis'] },
  { patterns: ['sega 32x', '32x'], platforms: ['Sega 32X'] },
  { patterns: ['sony playstation 3', 'sony playstation3', 'playstation 3', 'playstation3', 'ps3'], platforms: ['Sony Playstation 3'] },
  { patterns: ['sony playstation 2', 'sony playstation2', 'playstation 2', 'playstation2', 'ps2'], platforms: ['Sony Playstation 2'] },
  // WHY(DEWEY-PSP-MINIS-CONTRACT-01): PlayStation Minis contains the generic
  // PlayStation word, so Minis must resolve before the original PS1 contract.
  { patterns: ['sony psp minis', 'psp minis', 'sony playstation minis', 'playstation minis', 'sony playstation mini', 'playstation mini', 'sony minis', 'ps minis'], platforms: ['Sony PSP Minis'] },
  // WHY(DEWEY-PSP-CONTRACT-01): PSP/PlayStation Portable is installed and
  // playable; it is not a future/unknown PlayStation-family fallback.
  { patterns: ['sony playstation portable', 'playstation portable', 'sony psp', 'psp'], platforms: ['Sony PSP'] },
  { patterns: ['playstation', 'playstation 1', 'ps1', 'psx', 'ps one', 'psone'], platforms: ['Sony Playstation'] },
];

const PSP_EXCLUDED_PLATFORM_HINT_RE = /(?:^|\s)(?:psp\s*minis?|playstation\s*(?:1|2|3|4|5|vita|mini|minis)|ps\s*(?:1|2|3|4|5|minis?)|psx|vita)(?=\s|$)/;
const PS1_EXCLUDED_PLATFORM_HINT_RE = /(?:^|\s)(?:playstation\s*(?:2|3|4|5|portable|mini|minis)|ps\s*(?:2|3|4|5|p|minis?)|psp|vita)(?=\s|$)/;
const TURBOGRAFX_EXCLUDED_PLATFORM_HINT_RE = /(?:^|\s)(?:turbografx\s*cd|turbografxcd|turbo\s*grafx\s*cd|turbocd|turbo\s*cd|pc\s*engine\s*(?:super\s*)?cd(?:\s*rom\s*2)?|pce\s*cd|pcecd|super\s*cd\s*rom\s*2|turbo\s*duo|turboduo)(?=\s|$)/;
const AMIGA_EXCLUDED_PLATFORM_HINT_RE = /(?:^|\s)(?:(?:commodore\s+)?amiga\s*cd\s*32|cd\s*32|amiga\s*cdtv|cdtv)(?=\s|$)/;
const ZX_SPECTRUM_EXCLUDED_PLATFORM_HINT_RE = /(?:^|\s)(?:zx\s*81|zx81|sinclair\s+ql|timex\s+sinclair|zx\s+spectrum\s+next)(?=\s|$)/;
const AMSTRAD_CPC_EXCLUDED_PLATFORM_HINT_RE = /(?:^|\s)(?:amstrad\s+gx\s*4000|gx\s*4000|gx4000)(?=\s|$)/;
const SHARP_X68000_EXCLUDED_PLATFORM_HINT_RE = /(?:^|\s)(?:x\s*68|x68030|x\s*68030)(?=\s|$)/;
const WINDOWS3X_EXCLUDED_PLATFORM_HINT_RE = /(?:^|\s)(?:windows\s*(?:95|98|me|xp|vista|7|8|10|11|2000|nt|ce)|win\s*32|pc\s+games|dos\s+box)(?=\s|$)/;
const WINDOWS_EXCLUDED_PLATFORM_HINT_RE = /(?:^|\s)(?:windows\s*3\s*(?:\.?\s*x|x|\.?\s*0|\.?\s*1|\.?\s*11)|win\s*3\s*(?:\.?\s*x|x|\.?\s*0|\.?\s*1|\.?\s*11)|win3x|win\b|pc\b|pc\s+games|dos\s+box|microsoft\s+ms\s*[-]?\s*dos|ms\s*[-]?\s*dos|msdos|dos\b|gog(?:\s+com)?|gog\s+galaxy|steam|scummvm|openbor|big\s+fish\s+games|future\s+pinball|visual\s+pinball|pinball\s*fx(?:\s*[123])?|teknoparrot|tekno\s+parrot|arcade|mame|store|launcher)(?=\s|$)/;
const SCUMMVM_EXCLUDED_PLATFORM_HINT_RE = /(?:^|\s)(?:(?<!scumm\s)vm\b|scumm\b(?!\s*vm)|adventure\s+games?|point\s+(?:and|&)\s+click|lucas\s*arts?|launcher|dos\s+box|microsoft\s+ms\s*[-]?\s*dos|ms\s*[-]?\s*dos|msdos|dos\b|windows(?:\s*(?:3\s*(?:\.?\s*x|x|\.?\s*0|\.?\s*1|\.?\s*11)|95|98|me|xp|vista|7|8|10|11|2000|nt|ce))?|win\s*32|pc\b|pc\s+games|gog(?:\s+com)?|gog\s+galaxy|steam|openbor|big\s+fish\s+games|future\s+pinball|visual\s+pinball|pinball\s*fx(?:\s*[123])?|teknoparrot|tekno\s+parrot|arcade|mame)(?=\s|$)/;
const OPENBOR_EXCLUDED_PLATFORM_HINT_RE = /(?:^|\s)(?:(?<!open\s)bor\b|beat\s+(?:em|them)\s+up|brawlers?|launcher|dos\s+box|microsoft\s+ms\s*[-]?\s*dos|ms\s*[-]?\s*dos|msdos|dos\b|windows(?:\s*(?:3\s*(?:\.?\s*x|x|\.?\s*0|\.?\s*1|\.?\s*11)|95|98|me|xp|vista|7|8|10|11|2000|nt|ce))?|win\s*32|pc\b|pc\s+games|gog(?:\s+com)?|gog\s+galaxy|steam|scummvm|big\s+fish\s+games|future\s+pinball|visual\s+pinball|pinball\s*fx(?:\s*[123])?|teknoparrot|tekno\s+parrot|arcade|mame)(?=\s|$)/;
const BIG_FISH_GAMES_EXCLUDED_PLATFORM_HINT_RE = /(?:^|\s)(?:big\s+fish\b(?!\s+games\b)|bigfish\b(?!\s*games\b)|bfg|(?<!big\s)fish(?:ing)?|hidden\s+objects?|casual\s+games?|launcher|store|pc\b|pc\s+games|windows(?:\s*(?:3\s*(?:\.?\s*x|x|\.?\s*0|\.?\s*1|\.?\s*11)|95|98|me|xp|vista|7|8|10|11|2000|nt|ce))?|win\s*32|dos\s+box|microsoft\s+ms\s*[-]?\s*dos|ms\s*[-]?\s*dos|msdos|dos\b|gog(?:\s+com)?|gog\s+galaxy|steam|scummvm|openbor|future\s+pinball|visual\s+pinball|pinball\s*fx(?:\s*[123])?|teknoparrot|tekno\s+parrot|arcade|mame)(?=\s|$)/;
const GOG_EXCLUDED_PLATFORM_HINT_RE = /(?:^|\s)(?:gog\s+galaxy|pc\s+games|windows(?:\s*(?:3\s*(?:\.?\s*x|x|\.?\s*0|\.?\s*1|\.?\s*11)|95|98|me|xp|vista|7|8|10|11|2000|nt|ce))?|win\s*32|dos\s+box|ms\s*dos|msdos|steam|scummvm|openbor|big\s+fish\s+games|future\s+pinball|visual\s+pinball|pinball\s*fx(?:\s*[123])?|teknoparrot|tekno\s+parrot|arcade|mame|store|launcher)(?=\s|$)/;
const MSDOS_EXCLUDED_PLATFORM_HINT_RE = /(?:\bdosbox\b|(?<!ms\s)\bdos\s*box\b(?!\s*(?:art|front|cover)\b))/i;
const DOSBOX_EXCLUDED_PLATFORM_HINT_RE = /(?:^|\s)(?:dos\s*box\s*(?:art|front|cover)|dos\b(?!\s*box)|microsoft\s+ms\s*[-]?\s*dos|ms\s*[-]?\s*dos|msdos|pc|windows(?:\s*(?:3\s*(?:\.?\s*x|x|\.?\s*0|\.?\s*1|\.?\s*11)|95|98|me|xp|vista|7|8|10|11|2000|nt|ce))?|win\s*32|pc\s+games|gog(?:\s+com)?|gog\s+galaxy|scummvm|openbor|big\s+fish\s+games|arcade|mame|store|launcher)(?=\s|$)/;
const DOSBOX_UNSAFE_FAMILY_HINT_RE = /(?:^|\s)(?:dos\s*box\s*(?:art|front|cover)|dos\b(?!\s*box)|microsoft\s+ms\s*[-]?\s*dos|ms\s*[-]?\s*dos|msdos|pc|windows(?:\s*(?:3\s*(?:\.?\s*x|x|\.?\s*0|\.?\s*1|\.?\s*11)|95|98|me|xp|vista|7|8|10|11|2000|nt|ce))?|win\s*32|pc\s+games|gog(?:\s+com)?|gog\s+galaxy|scummvm|openbor|big\s+fish\s+games|arcade|mame|store|launcher)(?=\s|$)/;
const PCGAMES_EXCLUDED_PLATFORM_HINT_RE = /(?:^|\s)(?:pc\s+gun\s+games|gun\s+games|windows(?:\s*(?:3\s*(?:\.?\s*x|x|\.?\s*0|\.?\s*1|\.?\s*11)|95|98|me|xp|vista|7|8|10|11|2000|nt|ce))?|win\s*32|dos\s+box|ms\s*dos|msdos|steam|gog(?:\s+com)?|gog\s+galaxy|scummvm|openbor|big\s+fish\s+games|future\s+pinball|visual\s+pinball|pinball\s*fx(?:\s*[123])?|teknoparrot|tekno\s+parrot|arcade|mame|store|launcher)(?=\s|$)/;
const TEKNOPARROT_EXCLUDED_PLATFORM_HINT_RE = /(?:^|\s)(?:pc\s+games|windows(?:\s*(?:3\s*(?:\.?\s*x|x|\.?\s*0|\.?\s*1|\.?\s*11)|95|98|me|xp|vista|7|8|10|11|2000|nt|ce))?|win\s*32|dos\s+box|ms\s*dos|msdos|steam|gog(?:\s+com)?|gog\s+galaxy|scummvm|openbor|big\s+fish\s+games|future\s+pinball|visual\s+pinball|pinball\s*fx(?:\s*[123])?|mame|launcher)(?=\s|$)/;
const MSX_EXCLUDED_PLATFORM_HINT_RE = /(?:^|\s)(?:microsoft\s+msx\s*2|msx\s*2|msx2|msx\s*turbo\s*r)(?=\s|$)/;
const MSX2_EXCLUDED_PLATFORM_HINT_RE = /(?:^|\s)(?:microsoft\s+msx\s*2\s*(?:\+|plus)|msx\s*2\s*(?:\+|plus)|msx2\s*(?:\+|plus)|msx\s*turbo\s*r)(?=\s|$)/i;
const SEGA_CD_EXCLUDED_PLATFORM_HINT_RE = /(?:^|\s)(?:sega\s+genesis|genesis|mega\s*drive|megadrive|sega\s+mega\s*drive|sega\s+master\s+system|master\s+system|sms|sega\s+game\s+gear|game\s+gear|sega\s+32x|32x|cdx|sega\s+cdx|sega\s+32x\s+cd|32x\s+cd)(?=\s|$)/;
const SEGA_SATURN_EXCLUDED_PLATFORM_HINT_RE = /(?:^|\s)(?:sega(?!\s+saturn\b)|ss|sega\s*cd|genesis|mega\s*drive|dreamcast|sega\s*32x|32x|saturn\s*st\s*[- ]?\s*v|st\s*[- ]?\s*v|saturn\s+gun\s+games)(?=\s|$)/;
const ATARI_JAGUAR_EXCLUDED_PLATFORM_HINT_RE = /(?:^|\s)(?:atari(?!\s+jaguar\b)|atari\s+jaguar\s+cd|jaguar\s+cd|jaguar\s+xj\s*220|xj\s*220|automotive|automobile|vehicle|cars?|animal|big\s+cat)(?=\s|$)/i;
const PANASONIC_3DO_EXCLUDED_PLATFORM_HINT_RE = /(?:^|\s)(?:panasonic(?!\s+3do\b)|3do\s+m2|panasonic\s+m2|m2|fz\s*(?:1|10)|the\s+3do\s+company|3do\s+company|company\s+history|hardware\s+company)(?=\s|$)/i;
const TANDY_COCO_EXCLUDED_PLATFORM_HINT_RE = /(?:^|\s)(?:tandy(?!\s+(?:trs\s*80\s+color\s+computer|color\s+computer|coco)\b)|radio\s+shack(?!\s+color\s+computer\b)|trs\s*80(?!\s+(?:color\s+computer|coco)\b)|(?<!tandy\s)(?<!trs\s80\s)(?<!trs80\s)(?<!trs-80\s)coco\s*[23]?\b|trs\s*80\s+model\s*(?:i|ii|iii|iv|1|2|3|4)|trs\s*80\s+mc\s*10|dragon\s*(?:32|64)?)(?=\s|$)/i;
const XBOX360_EXCLUDED_PLATFORM_HINT_RE = /(?:^|\s)(?:microsoft(?!\s+xbox\s*360\b)|microsoft\s+xbox(?!\s*360\b)|original\s+xbox|xbox\s+classic|xbox\s+one|xbox\s+series|xbox\s+live\s+arcade|xbla)(?=\s|$)/;
const XBOX_EXCLUDED_PLATFORM_HINT_RE = /(?:^|\s)(?:microsoft(?!\s+xbox\b)|microsoft\s+xbox\s*360|xbox\s*360|x360|xbox\s+one|xbox\s+series|xbox\s+live\s+arcade|xbla)(?=\s|$)/;
const MASTER_SYSTEM_EXCLUDED_PLATFORM_HINT_RE = /(?:^|\s)(?:master\s+system\s+gun\s+games)(?=\s|$)/;
const COLECOVISION_EXCLUDED_PLATFORM_HINT_RE = /(?:^|\s)(?:coleco\s+adam|adam|coleco\s+telstar|telstar)(?=\s|$)/;
const MATTEL_INTELLIVISION_EXCLUDED_PLATFORM_HINT_RE = /(?:^|\s)(?:mattel(?!\s+intellivision\b)|intv|m\s+network|intellivision\s+(?:amico|flashback|lives)|amico)(?=\s|$)/;
const WONDERSWAN_EXCLUDED_PLATFORM_HINT_RE = /(?:^|\s)(?:bandai\s+wonder\s*swan\s*color|wonder\s*swan\s*color|wonderswan\s*color|wsc|swan\s*crystal|swancrystal|ws)(?=\s|$)/;
const WONDERSWAN_COLOR_EXCLUDED_PLATFORM_HINT_RE = /(?:^|\s)(?:swan\s*crystal|swancrystal|ws)(?=\s|$)/;
const N64_EXCLUDED_PLATFORM_HINT_RE = /(?:^|\s)(?:nintendo(?!\s*64)|nintendo\s*64\s*dd|nintendo\s*64\s*disk\s*drive|n64\s*disk\s*drive|n64\s*dd|n64dd|64\s*dd|64dd|dd)(?=\s|$)/;
const NINTENDO_DS_EXCLUDED_PLATFORM_HINT_RE = /(?:^|\s)(?:new\s+nintendo\s*3\s*ds|nintendo\s*3\s*ds|3\s*ds|3ds|nintendo\s*dsi\s*ware|dsi\s*ware|dsiware|dsi|handheld)(?=\s|$)/;
const NINTENDO_SWITCH_EXCLUDED_PLATFORM_HINT_RE = /(?:^|\s)(?:nintendo(?!\s+switch\b)|nintendo\s+switch\s*2|switch\s*2|nintendo\s+e\s*shop|e\s*shop|eshop|nintendo\s+switch\s+online|switch\s+online|handheld|switch\s+(?:to|between|view|panel|mode|regular|chat)|(?:mode|view)\s+switch(?:er)?)(?=\s|$)/;
const NINTENDO_WII_EXCLUDED_PLATFORM_HINT_RE = /(?:^|\s)(?:nintendo(?!\s+wii\b)|nintendo\s+wii\s*u\s*ware|wii\s*u\s*ware|wiiu\s*ware|nintendo\s+wii\s*u|wii\s*u|wiiu|nintendo\s+wii\s*ware|wii\s*ware|wiiware|motion\s+controls?)(?=\s|$)/;
const NINTENDO_WIIWARE_EXCLUDED_PLATFORM_HINT_RE = /(?:^|\s)(?:nintendo(?!\s+wii\s*ware\b)|nintendo\s+wii\s*u(?:\s*ware|\s+vc)?|wii\s*u(?:\s*ware|\s+vc)?|wiiu(?:\s*ware)?|wii\b(?!\s*ware)|motion\s+controls?)(?=\s|$)/;
const NINTENDO_WII_U_WARE_EXCLUDED_PLATFORM_HINT_RE = /(?:^|\s)(?:nintendo(?!\s+wii\s*u\s*ware\b)|nintendo\s+wii\s*ware|wii\s*ware|wiiware|nintendo\s+wii\s*u\s*vc|wii\s*u\s*vc|wiiu\s*vc|wii\b(?!\s*u\s*ware)|wii\s*u(?=\s|$)(?!\s*ware)|wiiu(?=\s|$)(?!\s*ware)|motion\s+controls?)(?=\s|$)/;
const NINTENDO_WII_U_VC_EXCLUDED_PLATFORM_HINT_RE = /(?:^|\s)(?:nintendo(?!\s+wii\s*u\s*(?:vc|virtual\s+console)\b)|nintendo\s+wii\s*ware|wii\s*ware|wiiware|nintendo\s+wii\s*u\s*ware|wii\s*u\s*ware|wiiu\s*ware|wii\b(?!\s*u\s*(?:vc|virtual\s+console)\b)|wii\s*u(?=\s|$)(?!\s*(?:vc|virtual\s+console)\b)|wiiu(?=\s|$)(?!\s*(?:vc|virtual\s+console)\b)|motion\s+controls?)(?=\s|$)/;
const NINTENDO_GBC_EXCLUDED_PLATFORM_HINT_RE = /(?:^|\s)(?:nintendo(?!\s+game\s*boy\s*color)|nintendo\s+game\s*boy\s+advance|game\s*boy\s+advance|gameboy\s+advance|gba|nintendo\s+game\s*boy(?!\s*color)|game\s*boy(?!\s*color)|gameboy(?!\s*color)|gb|handheld)(?=\s|$)/;

function getPlatformHints(platform = '') {
  const normalized = normalizeKey(platform);
  if (!normalized) return [];

  const hints = new Set([normalized]);
  if (isArcadePlatform(platform)) hints.add('arcade');
  if (normalized.includes('mame')) hints.add('mame');
  // WHY(DEWEY-ATARI2600-CONTRACT-03): bare "Atari" names a hardware family,
  // not a safe Atari 2600 preference; exact aliases still come from PLATFORM_HINT_ALIASES.
  if (normalized.includes('nintendo')) hints.add('nintendo');
  if (normalized.includes('sega')) hints.add('sega');
  if (normalized.includes('playstation')) hints.add('playstation');

  const aliases = PLATFORM_HINT_ALIASES[normalized] || [];
  for (const alias of aliases) hints.add(alias);

  return Array.from(hints).map(normalizeKey).filter(Boolean);
}

function registerPlatformHints(platform = '') {
  const platformKey = normalizeKey(platform);
  if (!platformKey) return;

  for (const hint of getPlatformHints(platform)) {
    const bucket = platformHintIndex.get(hint) || new Set();
    bucket.add(platform);
    platformHintIndex.set(hint, bucket);
  }
}

function scorePlatformHints(platform = '', query = '') {
  const platformKey = normalizeKey(platform);
  if (platformKey === 'microsoft msx2' && MSX2_EXCLUDED_PLATFORM_HINT_RE.test(String(query || ''))) {
    // WHY(DEWEY-MSX2-CONTRACT-01): score fallback uses normalized hints too;
    // raw text keeps MSX2+ from gaining an accidental MSX2 preference score.
    return 0;
  }
  if (platformKey === 'wonderswan' && WONDERSWAN_EXCLUDED_PLATFORM_HINT_RE.test(normalizeKey(query))) {
    // WHY(DEWEY-WONDERSWAN-CONTRACT-01): scoring fallback sees the base
    // WonderSwan word inside Color/SwanCrystal/WS turns; keep those unclaimed.
    return 0;
  }
  if (platformKey === 'wonderswan color' && WONDERSWAN_COLOR_EXCLUDED_PLATFORM_HINT_RE.test(normalizeKey(query))) {
    // WHY(DEWEY-WONDERSWAN-COLOR-CONTRACT-01): WS/SwanCrystal are adjacent or
    // unsafe family terms, not aliases for the Color archive shelf.
    return 0;
  }
  if (platformKey === 'sega saturn' && SEGA_SATURN_EXCLUDED_PLATFORM_HINT_RE.test(normalizeKey(query))) {
    // WHY(DEWEY-SATURN-CONTRACT-01): scoring fallback sees Sega-family words;
    // only explicit Saturn wording should boost the base Saturn shelf.
    return 0;
  }
  if (platformKey === 'atari jaguar' && ATARI_JAGUAR_EXCLUDED_PLATFORM_HINT_RE.test(normalizeKey(query))) {
    // WHY(DEWEY-JAGUAR-CONTRACT-01): scoring fallback sees Jaguar-family
    // words; CD/XJ220/bare Atari/car/animal turns are not the base shelf.
    return 0;
  }
  if (platformKey === 'panasonic 3do' && PANASONIC_3DO_EXCLUDED_PLATFORM_HINT_RE.test(normalizeKey(query))) {
    // WHY(DEWEY-3DO-CONTRACT-01): scoring fallback sees 3DO-family words;
    // M2/FZ/bare Panasonic/company context is not the base archive shelf.
    return 0;
  }
  if (platformKey === 'tandy trs80 color computer' && TANDY_COCO_EXCLUDED_PLATFORM_HINT_RE.test(normalizeKey(query))) {
    // WHY(DEWEY-TANDY-COCO-CONTRACT-01): scoring fallback sees CoCo/TRS-80
    // family words; only qualified Color Computer aliases boost this shelf.
    return 0;
  }
  if (platformKey === 'microsoft xbox 360' && XBOX360_EXCLUDED_PLATFORM_HINT_RE.test(normalizeKey(query))) {
    // WHY(DEWEY-XBOX360-CONTRACT-01): scoring fallback sees Xbox-family words;
    // only exact Xbox 360 wording should boost this archive shelf.
    return 0;
  }
  if (platformKey === 'microsoft xbox' && XBOX_EXCLUDED_PLATFORM_HINT_RE.test(normalizeKey(query))) {
    // WHY(DEWEY-XBOX-CONTRACT-01): scoring fallback sees base Xbox inside
    // Xbox-family turns; 360/One/Series/XBLA are not this archive shelf.
    return 0;
  }
  if (platformKey === 'mattel intellivision' && MATTEL_INTELLIVISION_EXCLUDED_PLATFORM_HINT_RE.test(normalizeKey(query))) {
    // WHY(DEWEY-INTELLIVISION-CONTRACT-01): Mattel/INTV/M Network/Amico are
    // family or publisher words, not platform evidence for this archive shelf.
    return 0;
  }
  if (platformKey === 'sony psp' && PSP_EXCLUDED_PLATFORM_HINT_RE.test(normalizeKey(query))) {
    // WHY(DEWEY-PSP-CONTRACT-01): base PSP shares the PSP token with Minis;
    // scoring must not pull PSP Minis or other PlayStation-family turns down.
    return 0;
  }
  if (platformKey === 'gog com' && GOG_EXCLUDED_PLATFORM_HINT_RE.test(normalizeKey(query))) {
    // WHY(DEWEY-GOG-CONTRACT-01): scoring fallback sees short GOG tokens; GOG
    // Galaxy and adjacent PC/runtime buckets are not the GOG.com archive shelf.
    return 0;
  }
  if (platformKey === 'windows' && WINDOWS_EXCLUDED_PLATFORM_HINT_RE.test(normalizeKey(query))) {
    // WHY(DEWEY-WINDOWS-CONTRACT-01): scoring fallback must not treat
    // Windows 3.x, PC/DOS/store, or runtime-bucket terms as broad Windows.
    return 0;
  }
  if (platformKey === 'scummvm' && SCUMMVM_EXCLUDED_PLATFORM_HINT_RE.test(normalizeKey(query))) {
    // WHY(DEWEY-SCUMMVM-CONTRACT-01): scoring fallback must not treat genre,
    // DOS/Windows, launcher, or adjacent runtime terms as ScummVM.
    return 0;
  }
  const normalizedQuery = normalizeKey(query);
  if (!normalizedQuery) return 0;

  let score = 0;
  for (const hint of getPlatformHints(platform)) {
    if (!hint) continue;
    const exactRe = new RegExp(`(?:^|\\b)${hint.replace(/[.*+?^${}()|[\]\\]/g, '\\$&')}(?:\\b|$)`);
    if (exactRe.test(normalizedQuery)) {
      score = Math.max(score, hint.split(' ').length > 1 ? 500 : 300);
    }
  }
  return score;
}

function hasNormalizedPhrase(haystack = '', needle = '') {
  if (!haystack || !needle) return false;
  const re = new RegExp(`(?:^|\\b)${needle.replace(/[.*+?^${}()|[\]\\]/g, '\\$&')}(?:\\b|$)`);
  return re.test(haystack);
}

function isExpandedVariantTitle(game = {}) {
  const title = normalizeKey(game.title);
  const genre = normalizeKey(game.genre);
  const notes = normalizeKey(game.notes);
  const publisher = normalizeKey(game.publisher);
  const value = `${title} ${genre} ${notes} ${publisher}`;
  return /\b(anniversary|collection|compilation|multigame|multi game|classics?|edition|anthology|volume|vol)\b/.test(value);
}

function scoreTitleIntent(game = {}, query = '') {
  const normalizedQuery = normalizeKey(query);
  const compactQuery = normalizeCompactKey(query);
  const normalizedTitle = normalizeKey(game.title);
  const compactTitle = normalizeCompactKey(game.title);
  if (!normalizedQuery || !normalizedTitle) return 0;

  const fullTitleRequested =
    normalizedQuery === normalizedTitle ||
    compactQuery === compactTitle ||
    hasNormalizedPhrase(normalizedQuery, normalizedTitle) ||
    (compactTitle && compactQuery.includes(compactTitle));

  let score = 0;
  if (fullTitleRequested) {
    score += normalizedQuery === normalizedTitle || compactQuery === compactTitle ? 2400 : 1200;
  } else {
    const aliasRequested = getTitleAliases(game.title).some(alias => {
      const normalizedAlias = normalizeKey(alias);
      const compactAlias = normalizeCompactKey(alias);
      return hasNormalizedPhrase(normalizedQuery, normalizedAlias) ||
        (compactAlias && compactQuery.includes(compactAlias));
    });
    if (aliasRequested) score += 120;
  }

  if (!fullTitleRequested && isExpandedVariantTitle(game)) {
    score -= 350;
  }

  return score;
}

function isArcadeHardwareMediaQuery(query = '') {
  const raw = String(query || '');
  if (!raw.trim()) return false;
  return CONTROL_PANEL_RE.test(raw) ||
    CABINET_RE.test(raw) ||
    MARQUEE_RE.test(raw) ||
    /\barcade\b/i.test(raw);
}

function hasOriginalStarWarsArcadeHint(query = '') {
  const normalizedQuery = normalizeKey(query);
  if (!normalizedQuery || !hasNormalizedPhrase(normalizedQuery, 'star wars')) return false;
  if (!isArcadeHardwareMediaQuery(query)) return false;
  return /\b(first|original|vector|atari|1983)\b/.test(normalizedQuery);
}

function findOriginalStarWarsArcadeGame(query = '') {
  if (!hasOriginalStarWarsArcadeHint(query)) return null;

  const candidates = (titleCandidates.get('star wars') || [])
    .filter(game => normalizeKey(game?.title) === 'star wars')
    .filter(game => getPlatformPriority(game?.platform) >= 200);

  if (!candidates.length) return null;

  const scored = candidates.map(game => {
    const year = String(game.releaseDate || '').slice(0, 4);
    const makerText = normalizeKey(`${game.developer || ''} ${game.publisher || ''}`);
    let score = getPlatformPriority(game.platform);
    if (year === '1983') score += 800;
    if (/\b(atari|midway)\b/.test(makerText)) score += 300;
    return { game, score };
  });

  scored.sort((a, b) => b.score - a.score);
  return scored[0]?.game || null;
}

function selectBestGameCandidate(candidates = [], query = '') {
  if (!candidates.length) return null;
  if (candidates.length === 1) return candidates[0];

  const strictDefault = strictMarioDefaultGame(candidates, query);
  if (strictDefault) return strictDefault;

  if (isArcadeHardwareMediaQuery(query)) {
    const arcadeCandidate = candidates.find(game => getPlatformPriority(game.platform) >= 200);
    // WHY(DEWEY-DECIMAL-03): explicit cabinet/control-panel wording is a platform
    // constraint, not a weighted guess that can override unrelated subjects.
    if (arcadeCandidate) return arcadeCandidate;
  }

  const scored = candidates.map(game => ({
    game,
    score: scorePlatformHints(game.platform, query) +
      scoreTitleIntent(game, query) +
      getPlatformPriority(game.platform),
  }));

  scored.sort((a, b) => b.score - a.score);
  return scored[0]?.game || candidates[0];
}

function hasExplicitPlatformOrCabinetContext(query = '') {
  const normalized = normalizeKey(query);
  if (!normalized) return false;
  return getPreferredPlatformsFromQuery(query).length > 0 || isArcadeHardwareMediaQuery(query);
}

function hasMarioArcadeContext(query = '') {
  return /\b(?:arcade|mame|vs\.?|versus|playchoice|playchoice-10|playchoice\s+10)\b/i.test(String(query || ''));
}

function hasMarioNesContext(query = '') {
  return /\b(?:nes|famicom|nintendo entertainment system)\b/i.test(String(query || ''));
}

function strictMarioDefaultGame(candidates = [], query = '') {
  if (!Array.isArray(candidates) || candidates.length === 0) return null;
  const normalizedTitles = new Set(candidates.map(game => normalizeKey(game?.title)));
  if (normalizedTitles.has('super mario bros') && !hasMarioArcadeContext(query)) {
    // WHY(DEWEY-ARTWORK-VERIFY-01): bare "Super Mario Bros" is now Greg's
    // NES 1985 default; arcade/VS/PlayChoice words opt back into arcade.
    return candidates.find(game =>
      normalizeKey(game?.title) === 'super mario bros' &&
      normalizeKey(game?.platform) === 'nintendo entertainment system'
    ) || null;
  }
  if (normalizedTitles.has('mario bros') && !hasMarioNesContext(query)) {
    // WHY(DEWEY-ARTWORK-VERIFY-02): bare "Mario Bros" is the 1983 arcade
    // plumber game unless a console platform is explicitly named.
    return candidates.find(game =>
      normalizeKey(game?.title) === 'mario bros' &&
      platformContextForGame(game) === 'arcade'
    ) || null;
  }
  return null;
}

function stripArcadeVariantPrefix(value = '') {
  return normalizeKey(value)
    .replace(/^vs system\s+/, '')
    .replace(/^vs\s+/, '')
    .replace(/^playchoice\s*10\s+/, '')
    .trim();
}

function platformContextForGame(game = {}) {
  const normalizedPlatform = normalizeKey(game.platform);
  const normalizedTitle = normalizeKey(game.title);
  if (
    isArcadePlatform(game.platform) ||
    normalizedTitle.startsWith('vs ') ||
    normalizedPlatform.includes('arcade') ||
    normalizedPlatform.includes('daphne')
  ) {
    return 'arcade';
  }
  return 'console';
}

function compactAmbiguityCandidate(game = {}) {
  const title = String(game.title || '').trim();
  const platform = String(game.platform || '').trim();
  if (!title || !platform) return null;
  return {
    title,
    platform,
    context: platformContextForGame(game),
    year: game.releaseDate ? String(game.releaseDate).slice(0, 4) : '',
  };
}

function findRelatedPlatformCandidates(subjectKey = '') {
  const normalizedSubject = normalizeKey(subjectKey);
  if (!normalizedSubject) return [];

  const seen = new Set();
  const candidates = [];
  for (const pool of titleCandidates.values()) {
    for (const game of pool || []) {
      if (!game?.title) continue;
      const titleValue = normalizeKey(game.title);
      const strippedTitle = stripArcadeVariantPrefix(game.title);
      const aliasHit = getTitleAliases(game.title).some(alias => normalizeKey(alias) === normalizedSubject);
      if (titleValue !== normalizedSubject && strippedTitle !== normalizedSubject && !aliasHit) continue;

      const identity = gameIdentityKey(game) || `${game.platform || ''}::${game.title || ''}`;
      if (seen.has(identity)) continue;
      seen.add(identity);
      candidates.push(game);
    }
  }

  return candidates;
}

export function getPlatformAmbiguityForSubject(query = '', subjectMatch = {}) {
  if (!indexReady || !subjectMatch?.game) return { needsClarification: false, candidates: [] };
  // WHY(DEWEY-PERSONA-01): explicit platform/cabinet wording is certainty, not a clarification prompt.
  if (hasExplicitPlatformOrCabinetContext(query)) return { needsClarification: false, candidates: [] };

  const subjectKey = subjectMatch.matchedTitle || subjectMatch.game.title;
  const candidates = findRelatedPlatformCandidates(subjectKey)
    .map(compactAmbiguityCandidate)
    .filter(Boolean)
    .sort((left, right) =>
      left.context.localeCompare(right.context) ||
      left.platform.localeCompare(right.platform) ||
      left.title.localeCompare(right.title)
    );

  const contexts = new Set(candidates.map(candidate => candidate.context));
  if (!contexts.has('arcade') || !contexts.has('console')) {
    return { needsClarification: false, candidates: [] };
  }
  if (strictMarioDefaultGame(findRelatedPlatformCandidates(subjectKey), query)) {
    return { needsClarification: false, candidates: [] };
  }

  return {
    needsClarification: true,
    requestedTitle: normalizeKey(subjectKey),
    candidates,
  };
}

function detectPreferredPlatform(query = '') {
  const rawQuery = String(query || '');
  const normalizedQuery = normalizeKey(normalizeQueryForTitleMatching(query));
  if (!normalizedQuery) return '';

  const matches = [];
  for (const [hint, platforms] of platformHintIndex.entries()) {
    if (!hint) continue;
    const exactRe = new RegExp(`(?:^|\\b)${hint.replace(/[.*+?^${}()|[\]\\]/g, '\\$&')}(?:\\b|$)`);
    if (!exactRe.test(normalizedQuery)) continue;

    for (const platform of platforms) {
      if (platform === 'Sinclair ZX Spectrum' && ZX_SPECTRUM_EXCLUDED_PLATFORM_HINT_RE.test(normalizedQuery)) {
        // WHY(DEWEY-ZX-SPECTRUM-CONTRACT-01): ZX81/QL/Timex/Next are not base
        // Spectrum archive aliases even when they contain Spectrum-family words.
        continue;
      }
      if (platform === 'Amstrad CPC' && AMSTRAD_CPC_EXCLUDED_PLATFORM_HINT_RE.test(normalizedQuery)) {
        // WHY(DEWEY-AMSTRAD-CPC-CONTRACT-01): GX4000 is adjacent Amstrad
        // hardware and must not collapse into the CPC computer shelf.
        continue;
      }
      if (platform === 'Sharp X68000' && SHARP_X68000_EXCLUDED_PLATFORM_HINT_RE.test(normalizedQuery)) {
        // WHY(DEWEY-SHARP-X68000-CONTRACT-01): X68/X68030 can name adjacent
        // Sharp-family hardware, not the base X68000 archive shelf.
        continue;
      }
      if (platform === 'Microsoft Windows 3.x' && WINDOWS3X_EXCLUDED_PLATFORM_HINT_RE.test(normalizedQuery)) {
        // WHY(DEWEY-WINDOWS3X-CONTRACT-01): generic/later Windows and PC/DOS
        // family words are not aliases for the Windows 3.x archive shelf.
        continue;
      }
      if (platform === 'Windows' && WINDOWS_EXCLUDED_PLATFORM_HINT_RE.test(normalizedQuery)) {
        // WHY(DEWEY-WINDOWS-CONTRACT-01): broad Windows owns explicit later
        // Windows wording, but Windows 3.x and adjacent runtime terms stay out.
        continue;
      }
      if (platform === 'ScummVM' && SCUMMVM_EXCLUDED_PLATFORM_HINT_RE.test(normalizedQuery)) {
        // WHY(DEWEY-SCUMMVM-CONTRACT-01): ScummVM is explicit runtime media;
        // genre, DOS/Windows, and launcher words stay in adjacent lanes.
        continue;
      }
      if (platform === 'OpenBOR' && OPENBOR_EXCLUDED_PLATFORM_HINT_RE.test(normalizedQuery)) {
        // WHY(DEWEY-OPENBOR-CONTRACT-01): OpenBOR is explicit video/logo media;
        // bare BOR, brawler genre, launcher, and runtime words stay adjacent.
        continue;
      }
      if (platform === 'Big Fish Games' && BIG_FISH_GAMES_EXCLUDED_PLATFORM_HINT_RE.test(normalizedQuery)) {
        // WHY(DEWEY-BIG-FISH-CONTRACT-01): only the full Big Fish Games shelf
        // name locks; fish/fishing, genre, launcher, and store words stay out.
        continue;
      }
      if (platform === 'GOG.com' && GOG_EXCLUDED_PLATFORM_HINT_RE.test(normalizedQuery)) {
        // WHY(DEWEY-GOG-CONTRACT-01): GOG Galaxy/launcher/store and adjacent
        // PC runtime buckets are not platform locks for the GOG.com shelf.
        continue;
      }
      if (platform === 'Microsoft MS-DOS' && MSDOS_EXCLUDED_PLATFORM_HINT_RE.test(normalizedQuery)) {
        // WHY(DEWEY-DOSBOX-CONTRACT-01): "DOS Box" contains the DOS token,
        // but it is a separate runtime shelf from Microsoft MS-DOS.
        continue;
      }
      if (platform === 'DOS Box' && DOSBOX_EXCLUDED_PLATFORM_HINT_RE.test(normalizedQuery)) {
        // WHY(DEWEY-DOSBOX-CONTRACT-01): explicit DOS Box owns the shelf, but
        // bare DOS, PC/Windows, and launcher words stay adjacent.
        continue;
      }
      if (platform === 'PC GAMES' && PCGAMES_EXCLUDED_PLATFORM_HINT_RE.test(normalizedQuery)) {
        // WHY(DEWEY-PC-GAMES-CONTRACT-01): Windows, DOS, Steam, PC Gun Games,
        // and launcher/store wording are adjacent buckets, not PC GAMES aliases.
        continue;
      }
      if (platform === 'TeknoParrot' && TEKNOPARROT_EXCLUDED_PLATFORM_HINT_RE.test(normalizedQuery)) {
        // WHY(DEWEY-TEKNOPARROT-CONTRACT-01): TeknoParrot is an explicit
        // archive shelf; adjacent PC/runtime words must not become locks.
        continue;
      }
      if (platform === 'Microsoft MSX' && MSX_EXCLUDED_PLATFORM_HINT_RE.test(normalizedQuery)) {
        // WHY(DEWEY-MSX-CONTRACT-01): MSX2/MSX2+/Turbo R are adjacent shelves,
        // not aliases for the base Microsoft MSX archive pilot.
        continue;
      }
      if (platform === 'Microsoft MSX2' && MSX2_EXCLUDED_PLATFORM_HINT_RE.test(rawQuery)) {
        // WHY(DEWEY-MSX2-CONTRACT-01): plus-bearing MSX2+ wording must be
        // rejected against raw text before plain MSX2 can match.
        continue;
      }
      if (platform === 'WonderSwan' && WONDERSWAN_EXCLUDED_PLATFORM_HINT_RE.test(normalizedQuery)) {
        // WHY(DEWEY-WONDERSWAN-CONTRACT-01): WonderSwan Color/SwanCrystal/WS
        // are adjacent or unsafe terms, not aliases for the base shelf.
        continue;
      }
      if (platform === 'WonderSwan Color' && WONDERSWAN_COLOR_EXCLUDED_PLATFORM_HINT_RE.test(normalizedQuery)) {
        // WHY(DEWEY-WONDERSWAN-COLOR-CONTRACT-01): WS/SwanCrystal are adjacent
        // family terms, not accepted Color archive aliases.
        continue;
      }
      if (platform === 'Nintendo 64' && N64_EXCLUDED_PLATFORM_HINT_RE.test(normalizedQuery)) {
        // WHY(DEWEY-N64-CONTRACT-01): 64DD has its own archive shelf and must
        // not be consumed by the base Nintendo 64 contract.
        continue;
      }
      if (platform === 'Nintendo DS' && NINTENDO_DS_EXCLUDED_PLATFORM_HINT_RE.test(normalizedQuery)) {
        // WHY(DEWEY-DS-CONTRACT-01): adjacent 3DS/DSi and generic handheld
        // wording are not base DS archive aliases.
        continue;
      }
      if (platform === 'Nintendo Switch' && NINTENDO_SWITCH_EXCLUDED_PLATFORM_HINT_RE.test(normalizedQuery)) {
        // WHY(DEWEY-SWITCH-CONTRACT-01): Switch 2/eShop/Online, bare Nintendo,
        // handheld, and UI action text are not base Switch archive aliases.
        continue;
      }
      if (platform === 'Nintendo Wii' && NINTENDO_WII_EXCLUDED_PLATFORM_HINT_RE.test(normalizedQuery)) {
        // WHY(DEWEY-WII-CONTRACT-01): Wii U/WiiWare/bare Nintendo and generic
        // motion-control words are not base Wii archive aliases.
        continue;
      }
      if (platform === 'Nintendo WiiWare' && NINTENDO_WIIWARE_EXCLUDED_PLATFORM_HINT_RE.test(normalizedQuery)) {
        // WHY(DEWEY-WIIWARE-CONTRACT-01): base Wii, Wii U, Wii U Ware/VC,
        // bare Nintendo, and generic Wii wording are not WiiWare aliases.
        continue;
      }
      if (platform === 'Nintendo Wii U Ware' && NINTENDO_WII_U_WARE_EXCLUDED_PLATFORM_HINT_RE.test(normalizedQuery)) {
        // WHY(DEWEY-WII-U-WARE-CONTRACT-01): base Wii, WiiWare, Wii U/VC,
        // bare Nintendo, and generic Wii wording are not Wii U Ware aliases.
        continue;
      }
      if (platform === 'Nintendo Wii U VC' && NINTENDO_WII_U_VC_EXCLUDED_PLATFORM_HINT_RE.test(normalizedQuery)) {
        // WHY(DEWEY-WII-U-VC-CONTRACT-01): base Wii, WiiWare, Wii U Ware,
        // bare Nintendo, and base Wii U wording are not Wii U VC aliases.
        continue;
      }
      if (platform === 'Nintendo Game Boy Color' && NINTENDO_GBC_EXCLUDED_PLATFORM_HINT_RE.test(normalizedQuery)) {
        // WHY(DEWEY-GBC-CONTRACT-01): original Game Boy, GBA, and generic
        // handheld wording are adjacent shelves, not GBC aliases.
        continue;
      }
      if (platform === 'Sega Saturn' && SEGA_SATURN_EXCLUDED_PLATFORM_HINT_RE.test(normalizedQuery)) {
        // WHY(DEWEY-SATURN-CONTRACT-01): ST-V/Gun Games/SS and adjacent Sega
        // words are not aliases for the base Saturn archive shelf.
        continue;
      }
      if (platform === 'Atari Jaguar' && ATARI_JAGUAR_EXCLUDED_PLATFORM_HINT_RE.test(normalizedQuery)) {
        // WHY(DEWEY-JAGUAR-CONTRACT-01): Jaguar CD/XJ220, bare Atari, and
        // animal/car wording are not base Jaguar archive aliases.
        continue;
      }
      if (platform === 'Panasonic 3DO' && PANASONIC_3DO_EXCLUDED_PLATFORM_HINT_RE.test(normalizedQuery)) {
        // WHY(DEWEY-3DO-CONTRACT-01): M2/FZ/Panasonic company wording is not
        // the base 3DO archive shelf.
        continue;
      }
      if (platform === 'Tandy TRS-80 Color Computer' && TANDY_COCO_EXCLUDED_PLATFORM_HINT_RE.test(normalizedQuery)) {
        // WHY(DEWEY-TANDY-COCO-CONTRACT-01): bare CoCo/TRS-80/Tandy and
        // Dragon-family wording are not safe aliases for the Color Computer.
        continue;
      }
      if (platform === 'Microsoft Xbox 360' && XBOX360_EXCLUDED_PLATFORM_HINT_RE.test(normalizedQuery)) {
        // WHY(DEWEY-XBOX360-CONTRACT-01): base Xbox, One/Series/XBLA, bare
        // Microsoft, and bare 360 are not aliases for the Xbox 360 shelf.
        continue;
      }
      if (platform === 'Microsoft Xbox' && XBOX_EXCLUDED_PLATFORM_HINT_RE.test(normalizedQuery)) {
        // WHY(DEWEY-XBOX-CONTRACT-01): Xbox 360/One/Series/XBLA and bare
        // Microsoft are not aliases for the base Xbox archive shelf.
        continue;
      }
      matches.push({
        platform,
        hint,
        score: hint.split(' ').length * 100 + getPlatformPriority(platform),
      });
    }
  }

  matches.sort((a, b) => b.score - a.score);
  return matches[0]?.platform || '';
}

export function getPreferredPlatformsFromQuery(query = '') {
  const rawQuery = String(query || '');
  const normalizedQuery = normalizeKey(normalizeQueryForTitleMatching(query));
  if (!normalizedQuery) return [];

  let preferred = [];
  const readyMatchedAliasKeys = new Map();
  for (const entry of QUERY_PLATFORM_PREFERENCES) {
    let matchedReadyAliasKey = '';
    const isReadyPreference = entry.platforms.some(platform =>
      READY_ARCHIVE_PLATFORM_KEY_SET.has(normalizeReadyArchiveText(platform))
    );
    const matched = entry.patterns.some(pattern => {
      const normalizedPattern = normalizeKey(pattern);
      if (
        normalizedPattern === 'wii' &&
        (hasNormalizedPhrase(normalizedQuery, 'wii u') || hasNormalizedPhrase(normalizedQuery, 'wiiu'))
      ) {
        // WHY(DEWEY-PLATFORM-WII-02): "Wii U" is its own platform; matching the
        // nested word "Wii" would let Wii fallbacks leak into Wii U requests.
        return false;
      }
      if (
        normalizedPattern === 'nintendo entertainment system' &&
        hasNormalizedPhrase(normalizedQuery, 'super nintendo entertainment system')
      ) {
        // WHY(DEWEY-CONSOLE-CONTRACT-10): SNES contains the full NES phrase;
        // treating that as two platform locks makes artwork-only fallbacks miss.
        return false;
      }
      if (
        (normalizedPattern === 'game boy' || normalizedPattern === 'gameboy') &&
        (
          hasNormalizedPhrase(normalizedQuery, 'game boy advance') ||
          hasNormalizedPhrase(normalizedQuery, 'gameboy advance') ||
          hasNormalizedPhrase(normalizedQuery, 'game boy color') ||
          hasNormalizedPhrase(normalizedQuery, 'gameboy color')
        )
      ) {
        // WHY(DEWEY-GAMEBOY-CONTRACT-01): Game Boy Advance/Color contain the
        // shorter Game Boy alias; the handheld families must stay distinct.
        return false;
      }
      if (entry.platforms.includes('Sony Playstation') && PS1_EXCLUDED_PLATFORM_HINT_RE.test(normalizedQuery)) {
        // WHY(DEWEY-PS1-KB-03): PlayStation 2/3/Portable/Minis requests are
        // future platform contracts, not aliases for the original PS1 library.
        return false;
      }
      if (entry.platforms.includes('Sony PSP') && PSP_EXCLUDED_PLATFORM_HINT_RE.test(normalizedQuery)) {
        // WHY(DEWEY-PSP-CONTRACT-01): base PSP must not absorb PSP Minis or
        // adjacent PlayStation/Vita family wording.
        return false;
      }
      if (entry.platforms.includes('NEC TurboGrafx-16') && TURBOGRAFX_EXCLUDED_PLATFORM_HINT_RE.test(normalizedQuery)) {
        // WHY(DEWEY-TURBOGRAFX-CONTRACT-02): CD/Duo NEC-family phrases are
        // distinct future contracts and must not masquerade as HuCard TG-16.
        return false;
      }
      if (entry.platforms.includes('Commodore Amiga') && AMIGA_EXCLUDED_PLATFORM_HINT_RE.test(normalizedQuery)) {
        // WHY(DEWEY-AMIGA-CONTRACT-01): CD32/CDTV are separate Amiga-family
        // archive shelves; base Amiga must not claim those requests.
        return false;
      }
      if (entry.platforms.includes('Sinclair ZX Spectrum') && ZX_SPECTRUM_EXCLUDED_PLATFORM_HINT_RE.test(normalizedQuery)) {
        // WHY(DEWEY-ZX-SPECTRUM-CONTRACT-01): adjacent Sinclair/ZX platforms
        // need separate contracts; base Spectrum must not hard-lock them.
        return false;
      }
      if (entry.platforms.includes('Amstrad CPC') && AMSTRAD_CPC_EXCLUDED_PLATFORM_HINT_RE.test(normalizedQuery)) {
        // WHY(DEWEY-AMSTRAD-CPC-CONTRACT-01): GX4000 is a separate Amstrad
        // console-family request, not a CPC archive alias.
        return false;
      }
      if (entry.platforms.includes('Sharp X68000') && SHARP_X68000_EXCLUDED_PLATFORM_HINT_RE.test(normalizedQuery)) {
        // WHY(DEWEY-SHARP-X68000-CONTRACT-01): X68/X68030 are excluded until
        // separate Sharp-family contracts are approved.
        return false;
      }
      if (entry.platforms.includes('Microsoft Windows 3.x') && WINDOWS3X_EXCLUDED_PLATFORM_HINT_RE.test(normalizedQuery)) {
        // WHY(DEWEY-WINDOWS3X-CONTRACT-01): Windows 95/98/XP, Win32, PC Games,
        // and DOS Box are adjacent/future shelves, not Windows 3.x aliases.
        return false;
      }
      if (entry.platforms.includes('Windows') && WINDOWS_EXCLUDED_PLATFORM_HINT_RE.test(normalizedQuery)) {
        // WHY(DEWEY-WINDOWS-CONTRACT-01): broad Windows must not claim
        // Windows 3.x, PC/DOS/GOG/runtime, launcher, or store turns.
        return false;
      }
      if (entry.platforms.includes('ScummVM') && SCUMMVM_EXCLUDED_PLATFORM_HINT_RE.test(normalizedQuery)) {
        // WHY(DEWEY-SCUMMVM-CONTRACT-01): explicit ScummVM owns this runtime
        // shelf; genre, DOS/Windows, and launcher words stay outside it.
        return false;
      }
      if (entry.platforms.includes('GOG.com') && GOG_EXCLUDED_PLATFORM_HINT_RE.test(normalizedQuery)) {
        // WHY(DEWEY-GOG-CONTRACT-01): GOG Galaxy/launcher/store and adjacent
        // PC runtime buckets are not title locks for the GOG.com shelf.
        return false;
      }
      if (entry.platforms.includes('Microsoft MS-DOS') && MSDOS_EXCLUDED_PLATFORM_HINT_RE.test(normalizedQuery)) {
        // WHY(DEWEY-DOSBOX-CONTRACT-01): DOS Box is distinct from the existing
        // Microsoft MS-DOS archive lane, despite containing the DOS token.
        return false;
      }
      if (entry.platforms.includes('DOS Box') && DOSBOX_EXCLUDED_PLATFORM_HINT_RE.test(normalizedQuery)) {
        // WHY(DEWEY-DOSBOX-CONTRACT-01): DOS Box is explicit archive media;
        // adjacent runtime/platform words should not lock to it.
        return false;
      }
      if (entry.platforms.includes('PC GAMES') && PCGAMES_EXCLUDED_PLATFORM_HINT_RE.test(normalizedQuery)) {
        // WHY(DEWEY-PC-GAMES-CONTRACT-01): explicit PC GAMES owns the shelf,
        // but Windows/DOS/Steam/PC Gun Games wording must not lock to it.
        return false;
      }
      if (entry.platforms.includes('TeknoParrot') && TEKNOPARROT_EXCLUDED_PLATFORM_HINT_RE.test(normalizedQuery)) {
        // WHY(DEWEY-TEKNOPARROT-CONTRACT-01): explicit TeknoParrot wording
        // may include Arcade/Gun Games, but PC/runtime collisions stay out.
        return false;
      }
      if (entry.platforms.includes('OpenBOR') && OPENBOR_EXCLUDED_PLATFORM_HINT_RE.test(normalizedQuery)) {
        // WHY(DEWEY-OPENBOR-CONTRACT-01): explicit OpenBOR names a video/logo
        // shelf; launcher, genre, and adjacent runtime words stay outside it.
        return false;
      }
      if (entry.platforms.includes('Big Fish Games') && BIG_FISH_GAMES_EXCLUDED_PLATFORM_HINT_RE.test(normalizedQuery)) {
        // WHY(DEWEY-BIG-FISH-CONTRACT-01): Big Fish Games is an explicit
        // logo shelf; generic fish/genre/store/runtime words stay outside it.
        return false;
      }
      if (entry.platforms.includes('Microsoft MSX') && MSX_EXCLUDED_PLATFORM_HINT_RE.test(normalizedQuery)) {
        // WHY(DEWEY-MSX-CONTRACT-01): explicit MSX2/MSX2+/Turbo R wording must
        // use its own platform contract instead of falling into base MSX.
        return false;
      }
      if (entry.platforms.includes('Microsoft MSX2') && MSX2_EXCLUDED_PLATFORM_HINT_RE.test(rawQuery)) {
        // WHY(DEWEY-MSX2-CONTRACT-01): MSX2+ looks like MSX2 after key
        // normalization; raw text keeps the plus/plus-word boundary intact.
        return false;
      }
      if (entry.platforms.includes('Sega CD') && SEGA_CD_EXCLUDED_PLATFORM_HINT_RE.test(normalizedQuery)) {
        // WHY(DEWEY-SEGA-CD-CONTRACT-01): adjacent Sega platform words are not
        // CD add-on aliases; only explicit Sega CD/Mega CD wording should lock.
        return false;
      }
      if (entry.platforms.includes('Sega Saturn') && SEGA_SATURN_EXCLUDED_PLATFORM_HINT_RE.test(normalizedQuery)) {
        // WHY(DEWEY-SATURN-CONTRACT-01): Saturn ST-V, Saturn Gun Games, SS,
        // and adjacent Sega platforms are not base Saturn archive aliases.
        return false;
      }
      if (entry.platforms.includes('Atari Jaguar') && ATARI_JAGUAR_EXCLUDED_PLATFORM_HINT_RE.test(normalizedQuery)) {
        // WHY(DEWEY-JAGUAR-CONTRACT-01): Jaguar CD/XJ220, bare Atari, and
        // animal/car wording must not hard-lock to base Jaguar.
        return false;
      }
      if (entry.platforms.includes('Panasonic 3DO') && PANASONIC_3DO_EXCLUDED_PLATFORM_HINT_RE.test(normalizedQuery)) {
        // WHY(DEWEY-3DO-CONTRACT-01): M2/FZ/Panasonic company wording must
        // not hard-lock to the base 3DO archive shelf.
        return false;
      }
      if (entry.platforms.includes('Tandy TRS-80 Color Computer') && TANDY_COCO_EXCLUDED_PLATFORM_HINT_RE.test(normalizedQuery)) {
        // WHY(DEWEY-TANDY-COCO-CONTRACT-01): bare CoCo/TRS-80/Tandy and
        // Dragon-family wording must not hard-lock to the CoCo shelf.
        return false;
      }
      if (entry.platforms.includes('Microsoft Xbox 360') && XBOX360_EXCLUDED_PLATFORM_HINT_RE.test(normalizedQuery)) {
        // WHY(DEWEY-XBOX360-CONTRACT-01): base Xbox, One/Series/XBLA, bare
        // Microsoft, and bare 360 must not hard-lock to Xbox 360.
        return false;
      }
      if (entry.platforms.includes('Microsoft Xbox') && XBOX_EXCLUDED_PLATFORM_HINT_RE.test(normalizedQuery)) {
        // WHY(DEWEY-XBOX-CONTRACT-01): Xbox 360/One/Series/XBLA and bare
        // Microsoft must not hard-lock to base Xbox.
        return false;
      }
      if (entry.platforms.includes('Sega Master System') && MASTER_SYSTEM_EXCLUDED_PLATFORM_HINT_RE.test(normalizedQuery)) {
        // WHY(DEWEY-MASTER-SYSTEM-CONTRACT-01): Master System Gun Games is a
        // separate archive shelf and must not collapse into the base platform.
        return false;
      }
      if (entry.platforms.includes('ColecoVision') && COLECOVISION_EXCLUDED_PLATFORM_HINT_RE.test(normalizedQuery)) {
        // WHY(DEWEY-COLECOVISION-CONTRACT-01): ADAM and Telstar are adjacent
        // Coleco-family systems, not aliases for the ColecoVision console.
        return false;
      }
      if (entry.platforms.includes('Mattel Intellivision') && MATTEL_INTELLIVISION_EXCLUDED_PLATFORM_HINT_RE.test(normalizedQuery)) {
        // WHY(DEWEY-INTELLIVISION-CONTRACT-01): Mattel/INTV/M Network/Amico
        // are family or publisher terms, not hard locks to this archive shelf.
        return false;
      }
      if (entry.platforms.includes('WonderSwan') && WONDERSWAN_EXCLUDED_PLATFORM_HINT_RE.test(normalizedQuery)) {
        // WHY(DEWEY-WONDERSWAN-CONTRACT-01): Color/SwanCrystal/WS wording must
        // not hard-lock to the base WonderSwan archive contract.
        return false;
      }
      if (entry.platforms.includes('WonderSwan Color') && WONDERSWAN_COLOR_EXCLUDED_PLATFORM_HINT_RE.test(normalizedQuery)) {
        // WHY(DEWEY-WONDERSWAN-COLOR-CONTRACT-01): Color accepts WSC, but not
        // the short WS or SwanCrystal family terms.
        return false;
      }
      if (entry.platforms.includes('Nintendo 64') && N64_EXCLUDED_PLATFORM_HINT_RE.test(normalizedQuery)) {
        // WHY(DEWEY-N64-CONTRACT-01): 64DD wording names a different shelf, so
        // base N64 must not become the preferred platform.
        return false;
      }
      if (entry.platforms.includes('Nintendo DS') && NINTENDO_DS_EXCLUDED_PLATFORM_HINT_RE.test(normalizedQuery)) {
        // WHY(DEWEY-DS-CONTRACT-01): 3DS/DSi/DSiWare/generic handheld wording
        // must not hard-lock to the base Nintendo DS shelf.
        return false;
      }
      if (entry.platforms.includes('Nintendo Switch') && NINTENDO_SWITCH_EXCLUDED_PLATFORM_HINT_RE.test(normalizedQuery)) {
        // WHY(DEWEY-SWITCH-CONTRACT-01): Switch 2/eShop/Online, bare Nintendo,
        // handheld, and UI action text must not hard-lock to base Switch.
        return false;
      }
      if (entry.platforms.includes('Nintendo Wii') && NINTENDO_WII_EXCLUDED_PLATFORM_HINT_RE.test(normalizedQuery)) {
        // WHY(DEWEY-WII-CONTRACT-01): Wii U/WiiWare/bare Nintendo and generic
        // motion-control wording must not hard-lock to the base Wii shelf.
        return false;
      }
      if (entry.platforms.includes('Nintendo WiiWare') && NINTENDO_WIIWARE_EXCLUDED_PLATFORM_HINT_RE.test(normalizedQuery)) {
        // WHY(DEWEY-WIIWARE-CONTRACT-01): generic Wii/base Wii/Wii U wording
        // must not hard-lock to the WiiWare archive shelf.
        return false;
      }
      if (entry.platforms.includes('Nintendo Wii U Ware') && NINTENDO_WII_U_WARE_EXCLUDED_PLATFORM_HINT_RE.test(normalizedQuery)) {
        // WHY(DEWEY-WII-U-WARE-CONTRACT-01): adjacent Wii-family wording and
        // bare Nintendo must not hard-lock to the Wii U Ware logo archive.
        return false;
      }
      if (entry.platforms.includes('Nintendo Wii U VC') && NINTENDO_WII_U_VC_EXCLUDED_PLATFORM_HINT_RE.test(normalizedQuery)) {
        // WHY(DEWEY-WII-U-VC-CONTRACT-01): adjacent Wii-family wording and
        // bare Nintendo must not hard-lock to the Wii U VC video/logo archive.
        return false;
      }
      if (entry.platforms.includes('Nintendo Game Boy Color') && NINTENDO_GBC_EXCLUDED_PLATFORM_HINT_RE.test(normalizedQuery)) {
        // WHY(DEWEY-GBC-CONTRACT-01): GB/GBA/bare Nintendo/handheld wording
        // must not hard-lock to the Game Boy Color archive shelf.
        return false;
      }
      const re = new RegExp(`(?:^|\\b)${normalizedPattern.replace(/[.*+?^${}()|[\]\\]/g, '\\$&')}(?:\\b|$)`);
      const patternMatched = re.test(normalizedQuery);
      if (
        patternMatched &&
        isReadyPreference &&
        normalizedPattern.length > matchedReadyAliasKey.length
      ) {
        matchedReadyAliasKey = normalizedPattern;
      }
      return patternMatched;
    });
    if (!matched) continue;

    for (const platform of entry.platforms) {
      if (!preferred.includes(platform)) preferred.push(platform);
      if (matchedReadyAliasKey && READY_ARCHIVE_PLATFORM_KEY_SET.has(normalizeReadyArchiveText(platform))) {
        const currentAliasKey = readyMatchedAliasKeys.get(platform) || '';
        if (matchedReadyAliasKey.length > currentAliasKey.length) {
          readyMatchedAliasKeys.set(platform, matchedReadyAliasKey);
        }
      }
    }
  }

  if (readyMatchedAliasKeys.size > 1) {
    const suppressedReadyPlatforms = new Set();
    const readyMatches = Array.from(readyMatchedAliasKeys.entries());
    for (const [platform, aliasKey] of readyMatches) {
      for (const [otherPlatform, otherAliasKey] of readyMatches) {
        if (platform === otherPlatform || otherAliasKey.length <= aliasKey.length) continue;
        if (hasNormalizedPhrase(otherAliasKey, aliasKey)) {
          // WHY(DEWEY-READY-ARCHIVE-BATCH-01): family shelves such as Neo Geo
          // Pocket Color contain the base shelf phrase; the longer explicit
          // ready-platform alias must own that request.
          suppressedReadyPlatforms.add(platform);
          break;
        }
      }
    }
    if (suppressedReadyPlatforms.size) {
      preferred = preferred.filter(platform => !suppressedReadyPlatforms.has(platform));
    }
  }

  if (preferred.includes('Nintendo Wii U Ware')) {
    // WHY(DEWEY-WII-U-WARE-CONTRACT-01): "Wii U Ware" contains base Wii U
    // text, but it names a separate logo-only archive shelf.
    return preferred.filter(platform => platform !== 'Nintendo Wii U');
  }

  if (preferred.includes('Nintendo Wii U VC')) {
    // WHY(DEWEY-WII-U-VC-CONTRACT-01): "Wii U VC" contains base Wii U text,
    // and VC titles can contain a source suffix such as "Mario Kart DS"; once
    // the explicit VC shelf is named, those nested hints must not outrank it.
    return preferred.filter(platform =>
      platform !== 'Nintendo Wii U' &&
      (
        platform !== 'Nintendo DS' ||
        hasNormalizedPhrase(normalizedQuery, 'nintendo ds') ||
        hasNormalizedPhrase(normalizedQuery, 'nds')
      )
    );
  }

  if (preferred.includes('TeknoParrot')) {
    // WHY(DEWEY-TEKNOPARROT-CONTRACT-01): "TeknoParrot Arcade" contains the
    // generic arcade alias, but the explicit runtime shelf must own the turn.
    return preferred.filter(platform => platform === 'TeknoParrot');
  }

  if (preferred.includes('ScummVM')) {
    // WHY(DEWEY-SCUMMVM-CONTRACT-01): explicit ScummVM wording names this
    // archive runtime shelf and should not widen into DOS, Windows, or PC lanes.
    return preferred.filter(platform => platform === 'ScummVM');
  }

  if (preferred.includes('OpenBOR')) {
    // WHY(DEWEY-OPENBOR-CONTRACT-01): explicit OpenBOR wording names a video/logo
    // runtime shelf and must not widen into PC, arcade, DOS, or Windows lanes.
    return preferred.filter(platform => platform === 'OpenBOR');
  }

  if (preferred.includes('Big Fish Games')) {
    // WHY(DEWEY-BIG-FISH-CONTRACT-01): explicit Big Fish Games wording names a
    // logo-only archive shelf and must not widen into PC, Windows, or genre lanes.
    return preferred.filter(platform => platform === 'Big Fish Games');
  }

  if (preferred.includes('DOS Box')) {
    // WHY(DEWEY-DOSBOX-CONTRACT-01): explicit DOS Box wording contains the
    // shorter DOS alias; do not widen to Microsoft MS-DOS.
    return preferred.filter(platform => platform === 'DOS Box');
  }

  if (preferred.includes('PC GAMES')) {
    // WHY(DEWEY-PC-GAMES-CONTRACT-01): once the explicit PC GAMES shelf is
    // named, generic PC-family wording must not widen the media route.
    return preferred.filter(platform => platform === 'PC GAMES');
  }

  return preferred;
}

function getDeweyIndexEntries(payload) {
  if (Array.isArray(payload)) return payload;
  if (payload && typeof payload === 'object' && Array.isArray(payload.entries)) return payload.entries;
  return [];
}

function getDeweyEntryTitleKeys(entry = {}) {
  const keys = new Set();
  const addKey = (value = '') => {
    const normalized = normalizeKey(value);
    if (normalized && normalized.length >= 3) keys.add(normalized);
  };

  addKey(entry.title_key);
  for (const alias of buildMediaTitleAliases(entry.game_title || '', entry.platform || '')) addKey(alias);
  for (const alias of buildMediaTitleAliases(entry.filename || '', entry.platform || '')) addKey(alias);
  return Array.from(keys);
}

function addDeweyMediaTitleEntry(titleKey = '', entry = {}) {
  if (!titleKey || entry.source_tree !== 'dewey_artwork') return;
  const bucket = deweyMediaTitleIndex.get(titleKey) || [];
  const alreadyIndexed = bucket.some(candidate =>
    candidate.relative_path === entry.relative_path &&
    candidate.image_type_key === entry.image_type_key
  );
  if (!alreadyIndexed) {
    bucket.push(entry);
    deweyMediaTitleIndex.set(titleKey, bucket);
  }
}

function rebuildSortedDeweyMediaTitles() {
  sortedDeweyMediaTitles = Array.from(deweyMediaTitleIndex.keys())
    .filter(key => key.length >= 3)
    .map(norm => {
      const escaped = norm.replace(/[.*+?^${}()|[\]\\]/g, '\\$&');
      return { norm, re: new RegExp(`(?:^|\\b)${escaped}(?:\\b|$)`) };
    })
    .sort((a, b) => b.norm.length - a.norm.length || a.norm.localeCompare(b.norm));
}

function loadDeweyImageIndex() {
  deweyImageIndex.clear();
  deweyMediaTitleIndex.clear();
  sortedDeweyMediaTitles = [];
  staleIndexedImageBucketsLogged.clear();
  if (!fs.existsSync(DEWEY_IMAGE_INDEX_PATH)) {
    deweyImageIndexMtimeMs = 0;
    console.warn(`[LaunchBox Index] Dewey image index not found: ${DEWEY_IMAGE_INDEX_PATH}`);
    return;
  }

  try {
    const stat = fs.statSync(DEWEY_IMAGE_INDEX_PATH);
    const payload = JSON.parse(fs.readFileSync(DEWEY_IMAGE_INDEX_PATH, 'utf-8'));
    const entries = getDeweyIndexEntries(payload);
    for (const entry of entries) {
      const imageTypeKey = entry?.image_type_key || normalizeKey(entry?.image_type);
      if (!imageTypeKey || !entry?.relative_path) continue;

      const rawPlatform = entry.platform || '';
      const platform = canonicalReadyArchivePlatform(rawPlatform);
      const archivePlatform = rawPlatform && platform && rawPlatform !== platform
        ? rawPlatform
        : entry.archive_platform || entry.archivePlatform || '';
      if (entry.source_tree === 'dewey_artwork') registerPlatformHints(platform || entry.platform);
      const platformKey = normalizeKey(platform || entry.platform);
      const titleKeys = getDeweyEntryTitleKeys(entry);
      for (const titleKey of titleKeys) {
        const normalizedEntry = {
          ...entry,
          platform,
          archive_platform: archivePlatform,
          title_key: titleKey,
          source_title_key: entry.title_key || titleKey,
          image_type_key: imageTypeKey,
          platform_key: platformKey,
        };
        // WHY(DEWEY-DECIMAL-01): title+media alone lets "NES" collide with arcade
        // marquees; the exact catalog key must include the indexed platform folder.
        const bucketKey = `${platformKey}::${titleKey}::${imageTypeKey}`;
        const bucket = deweyImageIndex.get(bucketKey) || [];
        bucket.push(normalizedEntry);
        deweyImageIndex.set(bucketKey, bucket);
        addDeweyMediaTitleEntry(titleKey, normalizedEntry);
      }
    }
    rebuildSortedDeweyMediaTitles();
    deweyImageIndexMtimeMs = stat.mtimeMs;
    const shape = Array.isArray(payload) ? 'legacy' : 'manifest';
    console.log(`[LaunchBox Index] Dewey image index ready - ${entries.length.toLocaleString()} ${shape} entries loaded, ${sortedDeweyMediaTitles.length.toLocaleString()} artwork title keys`);
  } catch (err) {
    console.warn(`[LaunchBox Index] Failed to load Dewey image index: ${err.message}`);
  }
}

function ensureDeweyImageIndexFresh() {
  try {
    if (!fs.existsSync(DEWEY_IMAGE_INDEX_PATH)) {
      if (deweyImageIndexMtimeMs !== 0 || deweyImageIndex.size > 0) loadDeweyImageIndex();
      return;
    }
    const stat = fs.statSync(DEWEY_IMAGE_INDEX_PATH);
    if (stat.mtimeMs !== deweyImageIndexMtimeMs) {
      loadDeweyImageIndex();
    }
  } catch (err) {
    console.warn(`[LaunchBox Index] Failed to refresh Dewey image index: ${err.message}`);
  }
}

function getDeweyKnowledgeDocuments(payload) {
  if (Array.isArray(payload?.games)) return payload.games;
  if (payload?.games && typeof payload.games === 'object') return Object.values(payload.games);
  if (Array.isArray(payload?.documents)) return payload.documents;
  if (Array.isArray(payload)) return payload;
  return [];
}

function releaseDateFromKnowledgeDocument(document = {}) {
  const year = String(document.releaseYear || document.year || '').trim();
  return /^\d{4}$/.test(year) ? `${year}-01-01` : '';
}

function normalizeKnowledgeDocument(document = {}) {
  const title = String(document.title || '').trim();
  const platform = String(document.platform || '').trim();
  if (!title || !platform) return null;

  return {
    title,
    platform,
    developer: String(document.developer || '').trim(),
    publisher: String(document.publisher || '').trim(),
    genre: String(document.genre || '').trim(),
    releaseDate: releaseDateFromKnowledgeDocument(document),
    notes: String(document.notes || '').trim(),
    series: String(document.series || '').trim(),
    maxPlayers: String(document.maxPlayers || document.max_players || '').trim(),
    imageCount: Number(document.imageCount || 0),
    videoCount: Number(document.videoCount || 0),
    hasArtwork: Boolean(document.hasArtwork),
  };
}

function addDeweyKnowledgeDocument(document = {}) {
  const normalized = normalizeKnowledgeDocument(document);
  if (!normalized) return false;

  const aliases = new Set([
    normalizeKey(normalized.title),
    normalizeCompactKey(normalized.title),
    ...getTitleAliases(normalized.title),
  ].filter(Boolean));
  for (const alias of aliases) {
    const key = titleKey(normalized.platform, alias);
    if (!key || deweyKnowledgeTitleIndex.has(key)) continue;
    deweyKnowledgeTitleIndex.set(key, normalized);
  }
  return true;
}

function loadDeweyKnowledgeIndex() {
  deweyKnowledgeTitleIndex.clear();
  deweyKnowledgeStats = { status: 'unbuilt', games: 0, platforms: 0, sourcePath: DEWEY_KNOWLEDGE_INDEX_PATH };
  if (!fs.existsSync(DEWEY_KNOWLEDGE_INDEX_PATH)) {
    deweyKnowledgeIndexMtimeMs = 0;
    deweyKnowledgeStats.status = 'missing';
    console.warn(`[LaunchBox Index] Dewey knowledge index not found: ${DEWEY_KNOWLEDGE_INDEX_PATH}`);
    return;
  }

  try {
    const stat = fs.statSync(DEWEY_KNOWLEDGE_INDEX_PATH);
    const payload = JSON.parse(fs.readFileSync(DEWEY_KNOWLEDGE_INDEX_PATH, 'utf-8'));
    const documents = getDeweyKnowledgeDocuments(payload);
    const platforms = new Set();
    let indexed = 0;
    for (const document of documents) {
      if (addDeweyKnowledgeDocument(document)) {
        indexed += 1;
        platforms.add(normalizeKey(document.platform));
      }
    }
    deweyKnowledgeIndexMtimeMs = stat.mtimeMs;
    deweyKnowledgeStats = {
      status: 'ok',
      games: indexed,
      platforms: platforms.size,
      sourcePath: DEWEY_KNOWLEDGE_INDEX_PATH,
    };
    console.log(`[LaunchBox Index] Dewey knowledge index ready - ${indexed.toLocaleString()} game documents across ${platforms.size.toLocaleString()} platforms`);
  } catch (error) {
    deweyKnowledgeStats = {
      status: 'load_failed',
      games: 0,
      platforms: 0,
      sourcePath: DEWEY_KNOWLEDGE_INDEX_PATH,
      error: error?.message || String(error),
    };
    console.warn(`[LaunchBox Index] Failed to load Dewey knowledge index: ${error.message}`);
  }
}

function ensureDeweyKnowledgeIndexFresh() {
  try {
    if (!fs.existsSync(DEWEY_KNOWLEDGE_INDEX_PATH)) {
      if (deweyKnowledgeIndexMtimeMs !== 0 || deweyKnowledgeTitleIndex.size > 0) loadDeweyKnowledgeIndex();
      return;
    }
    const stat = fs.statSync(DEWEY_KNOWLEDGE_INDEX_PATH);
    if (stat.mtimeMs !== deweyKnowledgeIndexMtimeMs) {
      loadDeweyKnowledgeIndex();
    }
  } catch (error) {
    console.warn(`[LaunchBox Index] Failed to refresh Dewey knowledge index: ${error.message}`);
  }
}

function findDeweyKnowledgeDocumentByTitleKey(titleKeyValue = '', platform = '') {
  ensureDeweyKnowledgeIndexFresh();
  const key = titleKey(platform, titleKeyValue);
  return key ? deweyKnowledgeTitleIndex.get(key) || null : null;
}

function findDeweyKnowledgeDocument(title = '', platform = '') {
  const aliases = new Set([
    normalizeKey(title),
    normalizeCompactKey(title),
    ...getTitleAliases(title),
  ].filter(Boolean));
  for (const alias of aliases) {
    const document = findDeweyKnowledgeDocumentByTitleKey(alias, platform);
    if (document) return document;
  }
  return null;
}

function findDeweyKnowledgeDocumentForDeweyEntry(entry = {}) {
  if (!entry?.platform) return null;
  const keys = new Set([
    entry.title_key,
    entry.source_title_key,
    ...getDeweyEntryTitleKeys(entry),
  ].filter(Boolean));
  for (const key of keys) {
    const document = findDeweyKnowledgeDocumentByTitleKey(key, entry.platform);
    if (document) return document;
  }
  return findDeweyKnowledgeDocument(displayTitleFromDeweyEntry(entry), entry.platform);
}

function gameFromDeweyKnowledgeDocument(document = {}, options = {}) {
  const mediaOnlyArchiveMatch = options.mediaOnlyArchiveMatch !== undefined
    ? Boolean(options.mediaOnlyArchiveMatch)
    : true;
  return {
    title: document.title,
    platform: document.platform,
    developer: document.developer || '',
    publisher: document.publisher || '',
    genre: document.genre || '',
    releaseDate: document.releaseDate || '',
    notes: document.notes || 'Local Dewey knowledge catalog entry.',
    videoUrl: '',
    series: document.series || '',
    maxPlayers: document.maxPlayers || '',
    mediaOnlyArchiveMatch,
    playableMetadata: !mediaOnlyArchiveMatch,
    knowledgeMetadata: true,
    knowledgeSource: 'dewey_knowledge',
  };
}

export function enrichGameWithDeweyKnowledge(game = {}) {
  if (!game?.title || !game?.platform) return game;
  const document = findDeweyKnowledgeDocument(game.title, game.platform);
  if (!document) return game;
  return {
    ...game,
    developer: game.developer || document.developer || '',
    publisher: game.publisher || document.publisher || '',
    genre: game.genre || document.genre || '',
    releaseDate: game.releaseDate || document.releaseDate || '',
    notes: game.notes || document.notes || '',
    series: game.series || document.series || '',
    maxPlayers: game.maxPlayers || document.maxPlayers || '',
    playableMetadata: game.playableMetadata !== undefined ? Boolean(game.playableMetadata) : true,
    knowledgeMetadata: true,
    knowledgeSource: 'dewey_knowledge',
  };
}

// ── Lightweight XML Parser ─────────────────────────────────────────────────
// We use regex-based extraction instead of a full XML parser to keep
// startup fast and avoid adding dependencies for simple tag extraction.

/**
 * Extract text content between <Tag>...</Tag>.
 * Returns empty string if tag is self-closing or missing.
 */
function extractTag(xml, tag) {
  const openTag = `<${tag}>`;
  const closeTag = `</${tag}>`;
  const start = xml.indexOf(openTag);
  if (start === -1) return '';
  const contentStart = start + openTag.length;
  const end = xml.indexOf(closeTag, contentStart);
  if (end === -1) return '';
  return xml.substring(contentStart, end).trim();
}

/**
 * Extract boolean flag (returns true if tag content is "true").
 */
function extractBool(xml, tag) {
  return extractTag(xml, tag).toLowerCase() === 'true';
}

/**
 * Parse a single <Game>...</Game> block into a GameRecord.
 */
function parseGameBlock(block) {
  const title = extractTag(block, 'Title');
  if (!title) return null;

  return {
    id: extractTag(block, 'ID'),
    title,
    platform: extractTag(block, 'Platform'),
    developer: extractTag(block, 'Developer'),
    publisher: extractTag(block, 'Publisher'),
    genre: extractTag(block, 'Genre'),
    releaseDate: extractTag(block, 'ReleaseDate'),
    notes: extractTag(block, 'Notes'),
    videoUrl: extractTag(block, 'VideoUrl'),
    applicationPath: extractTag(block, 'ApplicationPath'),
    romPath: extractTag(block, 'ROMPath'),
    series: extractTag(block, 'Series'),
    maxPlayers: extractTag(block, 'MaxPlayers'),
    playMode: extractTag(block, 'PlayMode'),
    region: extractTag(block, 'Region'),
    databaseId: extractTag(block, 'DatabaseID'),
    // WHY(DEWEY-METADATA-TRUTH-01): XML rows are playable LaunchBox metadata;
    // archive-only media fallbacks opt out explicitly with playableMetadata=false.
    playableMetadata: true,
    // MissingImage flags — pre-flight skip indicators
    missingBoxFront: extractBool(block, 'MissingBoxFrontImage'),
    missingScreenshot: extractBool(block, 'MissingScreenshotImage'),
    missingMarquee: extractBool(block, 'MissingMarqueeImage'),
    missingClearLogo: extractBool(block, 'MissingClearLogoImage'),
    missingBackground: extractBool(block, 'MissingBackgroundImage'),
    missingBanner: extractBool(block, 'MissingBannerImage'),
    missingVideo: extractBool(block, 'MissingVideo'),
  };
}

/**
 * Parse a platform XML file. Splits on <Game> blocks and extracts each.
 * Returns array of GameRecords.
 */
function parsePlatformXml(filePath) {
  let content;
  try {
    content = fs.readFileSync(filePath, 'utf-8');
  } catch (err) {
    console.warn(`[LaunchBox Index] Failed to read ${filePath}: ${err.message}`);
    return [];
  }

  const games = [];
  const gameOpenTag = '<Game>';
  const gameCloseTag = '</Game>';
  let cursor = 0;

  while (true) {
    const start = content.indexOf(gameOpenTag, cursor);
    if (start === -1) break;
    const end = content.indexOf(gameCloseTag, start);
    if (end === -1) break;

    const block = content.substring(start, end + gameCloseTag.length);
    const record = parseGameBlock(block);
    if (record) {
      games.push(record);
    }
    cursor = end + gameCloseTag.length;
  }

  return games;
}

function resetIndexStorage() {
  gameIndex.clear();
  titleCandidates.clear();
  platformTitleIndex.clear();
  platformHintIndex.clear();
  deweyKnowledgeTitleIndex.clear();
  platformStats.length = 0;
  videoManifest.clear();
  videoManifestStats = { files: 0, platforms: 0, status: 'unbuilt' };
  videoManifestBuilt = false;
  manualManifest.clear();
  manualManifestStats = { files: 0, platforms: 0, status: 'unbuilt' };
  manualManifestBuilt = false;
  sortedTitles = [];
  indexReady = false;
  indexSource = 'initializing';
  indexError = '';
  backendSnapshotMeta = null;
  deweyKnowledgeStats = { status: 'unbuilt', games: 0, platforms: 0, sourcePath: DEWEY_KNOWLEDGE_INDEX_PATH };
}

function registerGameRecord(game = {}, platformName = '') {
  if (!game.platform) {
    game.platform = platformName;
  }
  registerPlatformHints(game.platform);

  const normKey = normalizeKey(game.title);
  if (!normKey) return { indexedPrimary: false, duplicateSkipped: false };
  appendTitleCandidate(normKey, game);
    registerPlatformTitle(game.platform, normKey, game, { matchKind: 'exact' });
    for (const aliasKey of getTitleIndexAliases(game)) {
      appendTitleCandidate(aliasKey, game);
      registerPlatformTitle(game.platform, aliasKey, game, { matchKind: 'alias' });
    }

  const rawKey = game.title.toLowerCase().trim();
  let indexedPrimary = false;
  let duplicateSkipped = false;

  if (!gameIndex.has(normKey)) {
    gameIndex.set(normKey, game);
    indexedPrimary = true;
  } else if (shouldReplaceIndexedGame(gameIndex.get(normKey), game)) {
    gameIndex.set(normKey, game);
  } else {
    duplicateSkipped = true;
  }

  if (rawKey !== normKey) {
    if (!gameIndex.has(rawKey) || shouldReplaceIndexedGame(gameIndex.get(rawKey), game)) {
      gameIndex.set(rawKey, game);
    }
  }

  return { indexedPrimary, duplicateSkipped };
}

function buildIndexFromGameRecords(records = [], paths, source, startedAt, sourceMeta = {}) {
  const platformCounts = new Map();
  let totalGames = 0;
  let totalDuplicatesSkipped = 0;

  for (const record of records) {
    if (!record?.title) continue;
    const platformName = record.platform || 'Unknown';
    const result = registerGameRecord(record, platformName);
    if (result.indexedPrimary) {
      platformCounts.set(platformName, (platformCounts.get(platformName) || 0) + 1);
      totalGames += 1;
    } else if (result.duplicateSkipped) {
      totalDuplicatesSkipped += 1;
    }
  }

  for (const [platform, count] of platformCounts.entries()) {
    platformStats.push({ platform, count });
  }

  const elapsed = Date.now() - startedAt;
  indexReady = true;
  indexSource = source;
  backendSnapshotMeta = sourceMeta.backendSnapshot || null;

  console.log(`[LaunchBox Index] Ready from ${source} - ${totalGames.toLocaleString()} games indexed from ${platformCounts.size} platforms in ${elapsed}ms`);
  if (totalDuplicatesSkipped > 0) {
    console.log(`[LaunchBox Index]    (${totalDuplicatesSkipped.toLocaleString()} duplicate/clone entries skipped)`);
  }

  const topPlatforms = platformStats
    .sort((a, b) => b.count - a.count)
    .slice(0, 10);
  for (const { platform, count } of topPlatforms) {
    console.log(`[LaunchBox Index]    ${platform}: ${count.toLocaleString()} games`);
  }

  buildSortedTitles();
  buildVideoManifest(paths);
}

function readSnapshotField(raw = {}, ...keys) {
  for (const key of keys) {
    const value = raw[key];
    if (value === undefined || value === null) continue;
    const text = String(value).trim();
    if (text) return text;
  }
  return '';
}

function normalizeBackendSnapshotGame(raw = {}) {
  const title = readSnapshotField(raw, 'title', 'Title');
  if (!title) return null;
  const year = readSnapshotField(raw, 'year', 'releaseYear', 'ReleaseYear');
  const releaseDate = readSnapshotField(raw, 'releaseDate', 'release_date', 'ReleaseDate') ||
    (year ? `${year}-01-01` : '');

  return {
    id: readSnapshotField(raw, 'id', 'Id'),
    title,
    platform: readSnapshotField(raw, 'platform', 'Platform') || 'Unknown',
    developer: readSnapshotField(raw, 'developer', 'Developer'),
    publisher: readSnapshotField(raw, 'publisher', 'Publisher'),
    genre: readSnapshotField(raw, 'genre', 'Genre'),
    releaseDate,
    notes: readSnapshotField(raw, 'notes', 'Notes'),
    videoUrl: readSnapshotField(raw, 'videoUrl', 'video_url', 'video_snap_path', 'VideoUrl', 'VideoPath'),
    applicationPath: readSnapshotField(raw, 'applicationPath', 'application_path', 'rom_path', 'ApplicationPath'),
    romPath: readSnapshotField(raw, 'romPath', 'rom_path', 'ROMPath'),
    series: readSnapshotField(raw, 'series', 'Series'),
    maxPlayers: readSnapshotField(raw, 'maxPlayers', 'max_players', 'MaxPlayers'),
    databaseId: readSnapshotField(raw, 'databaseId', 'database_id', 'DatabaseID'),
    missingBoxFront: false,
    missingScreenshot: false,
    missingMarquee: false,
    missingClearLogo: false,
    missingBackground: false,
    missingBanner: false,
    missingVideo: false,
  };
}

function getFastapiBaseUrl(options = {}) {
  return String(options.fastapiUrl || process.env.FASTAPI_URL || 'http://127.0.0.1:8000').replace(/\/+$/, '');
}

async function tryLoadBackendSnapshot(options = {}) {
  if (options.preferBackendSnapshot === false || process.env.AA_LAUNCHBOX_INDEX_SOURCE === 'xml') {
    return null;
  }
  if (typeof fetch !== 'function') {
    throw new Error('global fetch is not available for backend library snapshot');
  }

  const timeoutMs = Number(process.env.AA_GATEWAY_LIBRARY_SNAPSHOT_TIMEOUT_MS || 30000);
  const controller = new AbortController();
  const timeout = setTimeout(() => controller.abort(), Math.max(1000, timeoutMs));
  try {
    const response = await fetch(`${getFastapiBaseUrl(options)}/api/launchbox/library-snapshot`, {
      signal: controller.signal,
    });
    if (!response.ok) {
      throw new Error(`backend snapshot returned HTTP ${response.status}`);
    }
    const payload = await response.json();
    const rawGames = Array.isArray(payload?.games) ? payload.games : [];
    const games = rawGames.map(normalizeBackendSnapshotGame).filter(Boolean);
    if (!games.length) {
      throw new Error('backend snapshot contained no usable games');
    }
    return {
      games,
      meta: {
        source: payload?.source || payload?.cache_source || 'backend_snapshot',
        total: Number(payload?.total || games.length),
        platformCount: Number(payload?.platformCount || payload?.platform_count || 0),
        timestamp: payload?.timestamp || '',
      },
    };
  } finally {
    clearTimeout(timeout);
  }
}

// ── Index Initialization ───────────────────────────────────────────────────

/**
 * Initialize the LaunchBox index from FastAPI snapshot or XML fallback.
 * Call this once at gateway startup.
 */
export async function initIndex(options = {}) {
  const startTime = Date.now();
  resetIndexStorage();
  loadDeweyImageIndex();
  loadDeweyKnowledgeIndex();
  const paths = getLaunchboxPaths();
  if (!paths) {
    indexReady = true;
    indexSource = 'no_drive_root';
    indexError = 'Drive root unavailable';
    return;
  }

  try {
    const snapshot = await tryLoadBackendSnapshot(options);
    if (snapshot?.games?.length) {
      buildIndexFromGameRecords(
        snapshot.games,
        paths,
        'backend_snapshot',
        startTime,
        { backendSnapshot: snapshot.meta },
      );
      return;
    }
  } catch (error) {
    // WHY(PLUGIN-BRIDGE-01): gateway must remain usable if FastAPI is still
    // warming or the snapshot endpoint fails; XML remains authoritative.
    indexError = error?.message || String(error);
    console.warn(`[LaunchBox Index] Backend snapshot unavailable; falling back to XML: ${indexError}`);
  }

  const platformsDir = paths.platformsDir;
  console.log('[LaunchBox Index] Initializing — scanning all platform XMLs...');

  if (!fs.existsSync(platformsDir)) {
    console.warn(`[LaunchBox Index] Platforms directory not found: ${platformsDir}`);
    indexReady = true;
    indexSource = 'xml_unavailable';
    indexError = `Platforms directory not found: ${platformsDir}`;
    return;
  }

  let xmlFiles;
  try {
    xmlFiles = fs.readdirSync(platformsDir)
      .filter(f => f.endsWith('.xml'))
      .sort();
  } catch (err) {
    console.warn(`[LaunchBox Index] Failed to read platforms directory: ${err.message}`);
    indexReady = true;
    indexSource = 'xml_unavailable';
    indexError = err.message;
    return;
  }

  let totalGames = 0;
  let totalDuplicatesSkipped = 0;

  for (const xmlFile of xmlFiles) {
    const filePath = path.join(platformsDir, xmlFile);
    const games = parsePlatformXml(filePath);
    const platformName = xmlFile.replace('.xml', '');
    let platformCount = 0;

    for (const game of games) {
      if (!game.platform) {
        game.platform = platformName;
      }
      registerPlatformHints(game.platform);

      // Index under normalized key
      const normKey = normalizeKey(game.title);
      if (!normKey) continue;
      appendTitleCandidate(normKey, game);
      registerPlatformTitle(game.platform, normKey, game, { matchKind: 'exact' });
      for (const aliasKey of getTitleIndexAliases(game)) {
        appendTitleCandidate(aliasKey, game);
        registerPlatformTitle(game.platform, aliasKey, game, { matchKind: 'alias' });
      }

      // Also index under raw lowercase title (for exact match attempts)
      const rawKey = game.title.toLowerCase().trim();

      // Prefer arcade records when the same title exists across multiple platforms.
      if (!gameIndex.has(normKey)) {
        gameIndex.set(normKey, game);
        platformCount++;
      } else if (shouldReplaceIndexedGame(gameIndex.get(normKey), game)) {
        gameIndex.set(normKey, game);
      } else {
        totalDuplicatesSkipped++;
      }

      // Also add raw key as alias if different, using the same platform preference.
      if (rawKey !== normKey) {
        if (!gameIndex.has(rawKey) || shouldReplaceIndexedGame(gameIndex.get(rawKey), game)) {
          gameIndex.set(rawKey, game);
        }
      }
    }

    if (platformCount > 0) {
      platformStats.push({ platform: platformName, count: platformCount });
    }
    totalGames += platformCount;
  }

  const elapsed = Date.now() - startTime;
  indexReady = true;
  indexSource = 'xml_parse';

  console.log(`[LaunchBox Index] ✅ Ready — ${totalGames.toLocaleString()} games indexed from ${xmlFiles.length} platforms in ${elapsed}ms`);
  if (totalDuplicatesSkipped > 0) {
    console.log(`[LaunchBox Index]    (${totalDuplicatesSkipped.toLocaleString()} duplicate/clone entries skipped)`);
  }

  // Log top platforms
  const topPlatforms = platformStats
    .sort((a, b) => b.count - a.count)
    .slice(0, 10);
  for (const { platform, count } of topPlatforms) {
    console.log(`[LaunchBox Index]    ${platform}: ${count.toLocaleString()} games`);
  }

  // Build sorted title list for subject extraction
  buildSortedTitles();
  buildVideoManifest(paths);
}

// ── Game Lookup ────────────────────────────────────────────────────────────

/**
 * Look up a game by title. Tries normalized key first, then raw lowercase.
 * Returns GameRecord or null.
 */
export function lookupGame(query) {
  if (!indexReady || !query) return null;

  const normKey = normalizeKey(query);
  if (titleCandidates.has(normKey)) {
    return selectBestGameCandidate(titleCandidates.get(normKey), query);
  }
  if (gameIndex.has(normKey)) return gameIndex.get(normKey);

  // Try raw lowercase
  const rawKey = (query || '').toLowerCase().trim();
  if (gameIndex.has(rawKey)) return gameIndex.get(rawKey);

  return null;
}

export function findIndexedGames(predicate, options = {}) {
  const limit = Number.isFinite(Number(options.limit)) ? Math.max(0, Number(options.limit)) : 200;
  if (!indexReady || typeof predicate !== 'function') {
    return { ready: indexReady, games: [], total: 0 };
  }

  const seen = new Set();
  const games = [];
  let total = 0;

  for (const candidates of titleCandidates.values()) {
    const pool = Array.isArray(candidates) ? candidates : [];
    for (const game of pool) {
      if (!game) continue;
      const key = [
        game.databaseId,
        game.platform,
        game.title,
        game.applicationPath,
        game.romPath
      ].filter(Boolean).join('::');
      const dedupeKey = key || `${game.platform || ''}::${game.title || ''}`;
      if (seen.has(dedupeKey)) continue;
      seen.add(dedupeKey);

      if (!predicate(game)) continue;
      total += 1;
      if (games.length < limit) {
        games.push(game);
      }
    }
  }

  return { ready: true, games, total };
}

// ── Subject Extraction (Intent Parser) ─────────────────────────────────────
// Sorted title list for substring matching (longest first to avoid partial hits)
let sortedTitles = []; // populated after initIndex

/**
 * Build the sorted titles list from the index.
 * Called at end of initIndex(). Longest titles first so "Street Fighter II"
 * matches before "Street Fighter".
 */
function buildSortedTitles() {
  const seen = new Set();
  sortedTitles = [];
  for (const [key, candidates] of titleCandidates) {
    const norm = normalizeKey(key);
    const game = selectBestGameCandidate(candidates, key);
    if ((norm.length >= 3 || norm === 'et') && !seen.has(norm)) {
      seen.add(norm);
      // Pre-compile word-boundary regex for fast matching at query time.
      // normalizeKey output only contains [a-z0-9 ], so \b works correctly.
      const escaped = norm.replace(/[.*+?^${}()|[\]\\]/g, '\\$&');
      const re = new RegExp(`(?:^|\\b)${escaped}(?:\\b|$)`);
      sortedTitles.push({ norm, title: game.title, re });
    }
  }
  // Sort by length descending — longest match wins
  sortedTitles.sort((a, b) => b.norm.length - a.norm.length);
  console.log(`[LaunchBox Index] Subject extraction ready — ${sortedTitles.length} unique titles indexed`);
}

export function findTitleRegexMatches(text = '') {
  const normalizedText = normalizeKey(normalizeQueryForTitleMatching(text));
  return sortedTitles
    .map(entry => {
      const match = entry.re.exec(normalizedText);
      return match ? { entry, index: match.index, end: match.index + match[0].length } : null;
    })
    .filter(Boolean)
    // WHY(DEWEY-MEDIA-TRUTH-01): compare prompts like "Pac-Man and Ms. Pac-Man"
    // should seed media from the first named title, while same-position hits still prefer the longer title.
    .sort((left, right) =>
      left.index - right.index ||
      right.entry.norm.length - left.entry.norm.length ||
      left.entry.norm.localeCompare(right.entry.norm)
    );
}

export function findMultiSubjectTitleMentions(text = '') {
  // WHY(DEWEY-NES-CONTRACT-04): the multi-title guard runs before subject
  // extraction, so it must strip filler like "this one" the same way.
  const queryText = normalizeQueryForTitleMatching(text);
  const normalizedText = normalizeKey(queryText);
  if (!normalizedText) return [];

  const mentions = [];
  for (const match of findTitleRegexMatches(queryText)) {
    const overlapsExisting = mentions.some(existing =>
      match.index < existing.end && match.end > existing.index
    );
    if (overlapsExisting) continue;
    if (mentions.some(existing => existing.entry.norm === match.entry.norm)) continue;
    mentions.push(match);
  }

  if (mentions.length < 2) return [];
  const connectedMentions = [mentions[0]];
  for (let index = 1; index < mentions.length; index += 1) {
    const previous = connectedMentions[connectedMentions.length - 1];
    const current = mentions[index];
    const separator = normalizedText.slice(previous.end, current.index);
    if (!/\b(and|or)\b|,|&/.test(separator)) break;
    connectedMentions.push(current);
  }

  return connectedMentions.length > 1
    ? connectedMentions.map(match => ({
        title: match.entry.title,
        normalizedTitle: match.entry.norm,
        index: match.index,
      }))
    : [];
}

/**
 * Extract a game subject from freeform user text.
 * Scans the user's message against the entire game index.
 * Returns the best-matching GameRecord or null.
 *
 * Uses word-boundary matching to avoid false positives where a short
 * game title appears as a substring of an unrelated word
 * (e.g. "tron" inside "electronic").
 *
 * Example: "show me what Pac-Man looks like" → GameRecord for Pac-Man
 * Example: "tell me about Street Fighter II" → GameRecord for Street Fighter II
 */
const FUZZY_QUERY_STOP_WORDS = new Set([
  'show', 'me', 'the', 'a', 'an', 'can', 'you', 'please', 'video', 'snap',
  'clip', 'footage', 'gameplay', 'playing', 'moving', 'play', 'what', 'does',
  'did', 'look', 'like', 'for', 'of', 'game', 'arcade', 'cabinet',
]);
const DISCUSSION_SUBJECT_PATTERNS = [
  /\b(?:discussion|conversation|chat)\s+(?:about|on|over)\s+(.+?)\s*[.!?]*$/i,
  /\b(?:discussing|talking|chatting)\s+(?:about|on|over)\s+(.+?)\s*[.!?]*$/i,
  /\b(?:discuss|talk|chat)\s+(?:about|on|over)\s+(.+?)\s*[.!?]*$/i,
];
const GENERIC_DISCUSSION_SUBJECTS = new Set([
  'arcade',
  'arcade cabinet',
  'arcade cabinets',
  'arcade game',
  'arcade games',
  'cabinet',
  'cabinets',
  'game',
  'games',
  'it',
  'that',
  'this',
]);

function extractDiscussionSubjectTitle(text = '') {
  const raw = String(text || '').trim();
  if (!raw) return '';

  for (const pattern of DISCUSSION_SUBJECT_PATTERNS) {
    const match = raw.match(pattern);
    const candidate = String(match?.[1] || '')
      .replace(/^[\s"'`]+|[\s"'`.?!]+$/g, '')
      .trim();
    const normalized = normalizeKey(candidate);
    if (!candidate || !normalized || GENERIC_DISCUSSION_SUBJECTS.has(normalized)) continue;
    return candidate;
  }

  return '';
}

function trigrams(value = '') {
  const compact = normalizeCompactKey(value);
  if (!compact) return new Set();
  if (compact.length <= 3) return new Set([compact]);
  const grams = new Set();
  for (let index = 0; index <= compact.length - 3; index += 1) {
    grams.add(compact.slice(index, index + 3));
  }
  return grams;
}

function trigramSimilarity(left = '', right = '') {
  const leftGrams = trigrams(left);
  const rightGrams = trigrams(right);
  if (!leftGrams.size || !rightGrams.size) return 0;

  let intersection = 0;
  for (const gram of leftGrams) {
    if (rightGrams.has(gram)) intersection += 1;
  }
  return (2 * intersection) / (leftGrams.size + rightGrams.size);
}

function normalizeFuzzyQuery(text = '') {
  return normalizeKey(text)
    .split(' ')
    .filter(token => token && !FUZZY_QUERY_STOP_WORDS.has(token))
    .join(' ');
}

function findFuzzySubject(text = '', preferredPlatform = '') {
  const fuzzyQuery = normalizeFuzzyQuery(text);
  const compactQuery = normalizeCompactKey(fuzzyQuery);
  if (compactQuery.length < 4) return null;

  let best = null;
  for (const entry of sortedTitles) {
    const compactTitle = normalizeCompactKey(entry.norm);
    if (!compactTitle || compactTitle.length < 4) continue;

    const similarity = trigramSimilarity(compactQuery, compactTitle);
    if (similarity < 0.72) continue;

    const candidates = titleCandidates.get(entry.norm) || [];
    const game = selectBestGameCandidate(candidates, text) || gameIndex.get(entry.norm);
    if (!game) continue;
    if (preferredPlatform && !platformLooselyMatches(game.platform, preferredPlatform)) {
      // WHY(DEWEY-MASTER-SYSTEM-CONTRACT-01): explicit platform wording like
      // "SMS" must not fuzzy-match a different installed platform title.
      continue;
    }

    const platformBonus = preferredPlatform && platformLooselyMatches(game.platform, preferredPlatform) ? 0.12 : 0;
    const score = similarity + platformBonus;
    if (!best || score > best.score) {
      best = {
        game,
        score,
        matchStrategy: 'trigram_fuzzy',
        matchedTitle: entry.norm,
      };
    }
  }

  if (!best || best.score < 0.78) return null;
  console.log(`[LaunchBox Index] extractSubject fuzzy matched: "${fuzzyQuery}" -> "${best.game.title}" (${best.game.platform}) score=${best.score.toFixed(2)}`);
  return best;
}

function findPreferredPlatformTitleGame(titleKey = '', preferredPlatforms = []) {
  const normalizedTitle = normalizeKey(titleKey);
  if (!normalizedTitle || !preferredPlatforms.length) return null;

  for (const platform of preferredPlatforms) {
    const preferredTitles = platformTitleIndex.get(normalizeKey(platform));
    const preferredGame = platformTitleEntryGame(preferredTitles?.get(normalizedTitle));
    if (preferredGame) return preferredGame;

    const looseMatches = [];
    for (const [candidatePlatform, candidateTitles] of platformTitleIndex.entries()) {
      if (!platformLooselyMatches(candidatePlatform, platform)) continue;
      const looseGame = platformTitleEntryGame(candidateTitles?.get(normalizedTitle));
      if (looseGame) looseMatches.push(looseGame);
    }
    looseMatches.sort((left, right) =>
      getPlatformPriority(right?.platform) - getPlatformPriority(left?.platform) ||
      String(left?.platform || '').localeCompare(String(right?.platform || ''))
    );
    if (looseMatches[0]) return looseMatches[0];
  }

  return null;
}

function preferredPlatformMiss(titleKey = '', preferredPlatforms = [], strategy = 'preferred_platform_miss') {
  // WHY(DEWEY-PLATFORM-TITLE-01): when a user names a platform, showing the
  // same title from another platform is a false archive claim, not a fallback.
  return {
    game: null,
    matchStrategy: strategy,
    score: 0,
    matchedTitle: normalizeKey(titleKey),
    preferredPlatform: preferredPlatforms[0] || '',
    preferredPlatforms,
  };
}

function isTurboGrafxExcludedFamilyQuery(query = '') {
  const normalized = normalizeKey(query);
  return /\b(?:turbografx cd|turbografxcd|turbo grafx cd|turbocd|turbo cd|pc engine cd|pc engine cd rom2|pc engine super cd rom2|pce cd|pcecd|super cd rom2|turbo duo|turboduo)\b/.test(normalized);
}

function isAllowedPlatformFamilyCandidate(game = {}, query = '') {
  if (
    isTurboGrafxExcludedFamilyQuery(query) &&
    normalizeKey(game.platform) === 'nec turbografx16'
  ) {
    // WHY(DEWEY-TURBOGRAFX-CONTRACT-03): TurboGrafx-CD/PC Engine CD/TurboDuo
    // are future CD-family contracts; a HuCard TG-16 match would be a false card.
    return false;
  }
  return true;
}

function findPreferredPlatformTitleRegexGame(query = '', preferredPlatforms = []) {
  if (!query || !preferredPlatforms.length) return null;
  for (const { entry } of findTitleRegexMatches(query)) {
    const preferredGame = findPreferredPlatformTitleGame(entry.norm, preferredPlatforms);
    if (preferredGame) {
      // WHY(DEWEY-GBA-CONTRACT-02): shorthand like "Mario Kart" may be an
      // exact alias for another platform, but active GBA should still find
      // "Mario Kart: Super Circuit" before declaring a platform miss.
      return { game: preferredGame, matchedTitle: entry.norm };
    }
  }
  return null;
}

export function extractSubjectMatch(text) {
  if (!indexReady || !text) return { game: null, matchStrategy: 'none', score: 0 };

  const queryText = normalizeQueryForTitleMatching(text);
  const norm = normalizeKey(queryText);
  if (!norm) return { game: null, matchStrategy: 'none', score: 0 };
  const explicitPreferredPlatforms = getPreferredPlatformsFromQuery(queryText);
  const preferredPlatform = detectPreferredPlatform(queryText) || explicitPreferredPlatforms[0] || '';

  const originalStarWarsArcadeGame = findOriginalStarWarsArcadeGame(text);
  if (originalStarWarsArcadeGame) {
    // WHY(DEWEY-STARWARS-01): "first/vector Star Wars arcade" names the 1983 Atari/Midway game,
    // while the longer LaunchBox title "Star Wars Arcade" is Sega's 1993 sequel-era cabinet.
    console.log(`[LaunchBox Index] extractSubject matched original Star Wars arcade hint -> "${originalStarWarsArcadeGame.title}" (${originalStarWarsArcadeGame.platform})`);
    return {
      game: originalStarWarsArcadeGame,
      matchStrategy: 'star_wars_original_arcade_hint',
      score: 1,
      matchedTitle: 'star wars',
    };
  }

  // Strategy 1: Exact index hit (user typed just a game title)
  const platformStrippedTitleQuery = explicitPreferredPlatforms.length
    ? stripPreferredPlatformAliasesForTitleQuery(queryText)
    : '';
  if (platformStrippedTitleQuery && platformStrippedTitleQuery !== norm) {
    const strippedExact = lookupGame(platformStrippedTitleQuery);
    if (strippedExact) {
      const preferredGame = findPreferredPlatformTitleGame(strippedExact.title, explicitPreferredPlatforms);
      if (preferredGame) {
        // WHY(DEWEY-GENESIS-CONTRACT-01): suffix wording like
        // "Sonic the Hedgehog Genesis" must not miss before the title scan.
        return { game: enrichGameWithDeweyKnowledge(preferredGame), matchStrategy: 'exact_or_alias_preferred_platform', score: 1, matchedTitle: normalizeKey(strippedExact.title) };
      }
      if (!explicitPreferredPlatforms.some(platform => platformLooselyMatches(strippedExact.platform, platform))) {
        const preferredRegexGame = findPreferredPlatformTitleRegexGame(norm, explicitPreferredPlatforms);
        if (preferredRegexGame) {
          return {
            game: enrichGameWithDeweyKnowledge(preferredRegexGame.game),
            matchStrategy: 'title_regex_preferred_platform',
            score: 1,
            matchedTitle: preferredRegexGame.matchedTitle,
          };
        }
        return preferredPlatformMiss(strippedExact.title, explicitPreferredPlatforms, 'exact_or_alias_preferred_platform_miss');
      }
      return { game: enrichGameWithDeweyKnowledge(strippedExact), matchStrategy: 'exact_or_alias', score: 1, matchedTitle: normalizeKey(strippedExact.title) };
    }
  }

  const exact = lookupGame(queryText);
  if (exact) {
    const preferredGame = findPreferredPlatformTitleGame(exact.title, explicitPreferredPlatforms);
    if (preferredGame) {
      return { game: enrichGameWithDeweyKnowledge(preferredGame), matchStrategy: 'exact_or_alias_preferred_platform', score: 1, matchedTitle: normalizeKey(exact.title) };
    }
    if (
      explicitPreferredPlatforms.length > 0 &&
      !explicitPreferredPlatforms.some(platform => platformLooselyMatches(exact.platform, platform))
    ) {
      const preferredRegexGame = findPreferredPlatformTitleRegexGame(norm, explicitPreferredPlatforms);
      if (preferredRegexGame) {
        return {
          game: enrichGameWithDeweyKnowledge(preferredRegexGame.game),
          matchStrategy: 'title_regex_preferred_platform',
          score: 1,
          matchedTitle: preferredRegexGame.matchedTitle,
        };
      }
      return preferredPlatformMiss(exact.title, explicitPreferredPlatforms, 'exact_or_alias_preferred_platform_miss');
    }
    return { game: enrichGameWithDeweyKnowledge(exact), matchStrategy: 'exact_or_alias', score: 1, matchedTitle: norm };
  }

  // Strategy 2: Word-boundary scan — find the earliest named title in the text.
  // Same-position hits still prefer longer titles so sequels and subtitles win.
  const discussionTitle = extractDiscussionSubjectTitle(text);
  if (discussionTitle) {
    const discussionExact = lookupGame(discussionTitle);
    if (discussionExact) {
      console.log(`[LaunchBox Index] extractSubject matched discussion subject: "${discussionTitle}" -> "${discussionExact.title}" (${discussionExact.platform})`);
      return {
        game: enrichGameWithDeweyKnowledge(discussionExact),
        matchStrategy: 'discussion_subject_exact',
        score: 1,
        matchedTitle: normalizeKey(discussionExact.title),
        originalRequestedTitle: discussionTitle,
      };
    }

    const discussionFuzzy = findFuzzySubject(discussionTitle, preferredPlatform);
    if (discussionFuzzy) {
      return {
        ...discussionFuzzy,
        matchStrategy: 'discussion_subject_fuzzy',
        originalRequestedTitle: discussionTitle,
      };
    }

    // WHY(DEWEY-DISCUSSION-01): when live chat is down, "discussion about X"
    // still names a title; carry that miss forward instead of blaming context.
    return {
      game: null,
      matchStrategy: 'discussion_subject_miss',
      score: 0,
      matchedTitle: normalizeKey(discussionTitle),
      originalRequestedTitle: discussionTitle,
      preferredPlatform,
      preferredPlatforms: explicitPreferredPlatforms,
    };
  }

  const titleMatches = findTitleRegexMatches(norm);
  for (const { entry } of titleMatches) {
    if (explicitPreferredPlatforms.length > 0) {
      const preferredGame = findPreferredPlatformTitleGame(entry.norm, explicitPreferredPlatforms);
      if (preferredGame) {
        console.log(`[LaunchBox Index] extractSubject matched preferred platform: "${entry.norm}" -> "${preferredGame.title}" (${preferredGame.platform})`);
        return { game: enrichGameWithDeweyKnowledge(preferredGame), matchStrategy: 'title_regex_preferred_platform', score: 1, matchedTitle: entry.norm };
      }

      const candidates = titleCandidates.get(entry.norm) || [];
      if (candidates.length > 0) {
        console.warn(`[LaunchBox Index] extractSubject refused cross-platform fallback for "${entry.norm}" on ${explicitPreferredPlatforms.join(', ')}`);
        return preferredPlatformMiss(entry.norm, explicitPreferredPlatforms, 'title_regex_preferred_platform_miss');
      }
    } else if (preferredPlatform) {
      const preferredGame = findPreferredPlatformTitleGame(entry.norm, [preferredPlatform]);
      if (preferredGame) {
        console.log(`[LaunchBox Index] extractSubject matched preferred platform: "${entry.norm}" -> "${preferredGame.title}" (${preferredGame.platform})`);
        return { game: enrichGameWithDeweyKnowledge(preferredGame), matchStrategy: 'title_regex_preferred_platform', score: 1, matchedTitle: entry.norm };
      }
    }

    const candidates = (titleCandidates.get(entry.norm) || [])
      .filter(candidate => isAllowedPlatformFamilyCandidate(candidate, queryText));
    const fallbackGame = gameIndex.get(entry.norm);
    const game = selectBestGameCandidate(candidates, queryText) ||
      (fallbackGame && isAllowedPlatformFamilyCandidate(fallbackGame, queryText) ? fallbackGame : null);
    if (game) {
      console.log(`[LaunchBox Index] extractSubject matched: "${entry.norm}" → "${game.title}" (${game.platform})`);
      return { game: enrichGameWithDeweyKnowledge(game), matchStrategy: 'title_regex', score: 1, matchedTitle: entry.norm };
    }
  }

  const fuzzy = findFuzzySubject(queryText, preferredPlatform);
  if (fuzzy) return fuzzy;

  return { game: null, matchStrategy: 'none', score: 0 };
}

export function extractSubject(text) {
  return extractSubjectMatch(text).game;
}

const MEDIA_QUERY_STOP_WORDS = new Set([
  'a', 'an', 'and', 'art', 'artwork', 'back', 'box', 'cabinet', 'can', 'cart',
  'cartridge', 'cd', 'cover', 'disc', 'disk', 'for', 'front', 'game', 'gameplay',
  'image', 'images', 'in', 'logo', 'me', 'media', 'need', 'of', 'on', 'photo',
  'picture', 'please', 'screen', 'screenshot', 'see', 'show', 'snap', 'the',
  'title', 'to', 'video', 'with',
  'arcade', 'mame', 'nes', 'nintendo', 'entertainment', 'system', 'playstation',
  'sony', 'sega', 'genesis', 'atari', 'apple', 'sinclair', 'spectrum', 'amstrad', 'cpc', 'sharp', 'x68000', 'x68k', 'microsoft', 'windows', 'win', 'win3x', 'msx', 'msx1', 'msx2', 'plus', 'colecovision', 'coleco', 'mattel', 'intellivision', 'wonderswan', 'wonder', 'swan', 'bandai', 'color', 'wsc', 'panasonic', '3do', 'interactive', 'multiplayer', 'tandy', 'trs', '80', 'radio', 'shack', 'computer', 'coco', 'n64', 'n64dd', '64dd',
]);

function meaningfulMediaQueryTokens(query = '') {
  return normalizeKey(query)
    .split(/\s+/)
    // WHY(DEWEY-XBOX360-CONTRACT-01): numbered sequel titles like "Gears of
    // War 3" and "Project Gotham Racing 4" need their digit token preserved.
    .filter(token => (token.length >= 3 || /^\d+$/.test(token)) && !MEDIA_QUERY_STOP_WORDS.has(token));
}

function mediaFolderPreferenceScore(entry = {}, requested = null) {
  const imageTypeKey = normalizeKey(entry.image_type || entry.image_type_key || '');
  if (requested?.kind === 'image' && requested.folder) {
    return imageTypeKey === normalizeKey(requested.folder) ? 500 : 0;
  }
  if (requested?.kind === 'video') {
    return (entry.media_kind || '').toLowerCase() === 'video' || imageTypeKey.includes('video') ? 500 : 0;
  }
  const readyArchiveRank = readyArchiveMediaPriority(
    imageTypeKey,
    entry.platform || '',
    entry.media_kind || '',
  );
  if (readyArchiveRank !== null) {
    // WHY(DEWEY-READY-ARCHIVE-BATCH-01): these no-XML shelves share the same
    // archive-only contract; broad cards should use each shelf's actual media shape.
    return 200 - readyArchiveRank * 20;
  }
  if (normalizeKey(entry.platform) === 'sharp x68000') {
    // WHY(DEWEY-SHARP-X68000-CONTRACT-01): X68000 archive coverage is led by
    // video snaps, so broad visual cards should not default to box-first.
    if ((entry.media_kind || '').toLowerCase() === 'video' || imageTypeKey.includes('video')) return 140;
    if (imageTypeKey === 'box front') return 120;
    if (imageTypeKey === 'screenshot game title') return 100;
    if (imageTypeKey === 'clear logo') return 80;
  }
  if (normalizeKey(entry.platform) === 'microsoft windows 3x') {
    // WHY(DEWEY-WINDOWS3X-CONTRACT-01): this shelf is intentionally logo-only;
    // broad visual cards should use logos without treating other media as gaps.
    if (imageTypeKey === 'clear logo') return 140;
  }
  if (normalizeKey(entry.platform) === 'microsoft msx') {
    // WHY(DEWEY-MSX-CONTRACT-01): MSX archive coverage is led by video snaps;
    // boxes and logos are supporting evidence, not required title screens.
    if ((entry.media_kind || '').toLowerCase() === 'video' || imageTypeKey.includes('video')) return 140;
    if (imageTypeKey === 'box front') return 120;
    if (imageTypeKey === 'clear logo') return 100;
  }
  if (normalizeKey(entry.platform) === 'microsoft msx2') {
    // WHY(DEWEY-MSX2-CONTRACT-01): MSX2 archive coverage is video/logo-only;
    // broad visual cards should not wait for boxes or screenshots that do not exist.
    if ((entry.media_kind || '').toLowerCase() === 'video' || imageTypeKey.includes('video')) return 140;
    if (imageTypeKey === 'clear logo') return 100;
  }
  if (normalizeKey(entry.platform) === 'microsoft msx2 plus') {
    // WHY(DEWEY-MSX2PLUS-CONTRACT-01): MSX2+ archive coverage is video-led,
    // with some boxes and logos but no title/gameplay stills.
    if ((entry.media_kind || '').toLowerCase() === 'video' || imageTypeKey.includes('video')) return 140;
    if (imageTypeKey === 'box front') return 120;
    if (imageTypeKey === 'clear logo') return 100;
  }
  if (normalizeKey(entry.platform) === 'nec turbografxcd') {
    // WHY(DEWEY-TURBOGRAFX-CD-CONTRACT-01): TG-CD has strong box/video/title/
    // disc/logo coverage; broad cards should not default to HuCard ordering.
    if (imageTypeKey === 'box front') return 160;
    if ((entry.media_kind || '').toLowerCase() === 'video' || imageTypeKey.includes('video')) return 140;
    if (imageTypeKey === 'screenshot game title') return 120;
    if (imageTypeKey === 'disc') return 100;
    if (imageTypeKey === 'clear logo') return 80;
  }
  if (normalizeKey(entry.platform) === 'sega cd') {
    // WHY(DEWEY-SEGA-CD-CONTRACT-01): Sega CD broad cards follow the archive
    // evidence order: box, video, title screen, sparse disc art, then logo.
    if (imageTypeKey === 'box front') return 160;
    if ((entry.media_kind || '').toLowerCase() === 'video' || imageTypeKey.includes('video')) return 140;
    if (imageTypeKey === 'screenshot game title') return 120;
    if (imageTypeKey === 'disc') return 100;
    if (imageTypeKey === 'clear logo') return 80;
  }
  if (normalizeKey(entry.platform) === 'sega saturn') {
    // WHY(DEWEY-SATURN-CONTRACT-01): Saturn broad cards follow the archive
    // evidence order: box, video, title screen, then logo.
    if (imageTypeKey === 'box front') return 160;
    if ((entry.media_kind || '').toLowerCase() === 'video' || imageTypeKey.includes('video')) return 140;
    if (imageTypeKey === 'screenshot game title') return 120;
    if (imageTypeKey === 'clear logo') return 80;
  }
  if (normalizeKey(entry.platform) === 'atari jaguar') {
    // WHY(DEWEY-JAGUAR-CONTRACT-01): Jaguar broad cards follow the archive
    // evidence order: box, video, title screen, then logo.
    if (imageTypeKey === 'box front') return 160;
    if ((entry.media_kind || '').toLowerCase() === 'video' || imageTypeKey.includes('video')) return 140;
    if (imageTypeKey === 'screenshot game title') return 120;
    if (imageTypeKey === 'clear logo') return 80;
  }
  if (normalizeKey(entry.platform) === 'panasonic 3do') {
    // WHY(DEWEY-3DO-CONTRACT-01): 3DO broad cards follow the archive evidence
    // order: box, video, then logo; title/screens/discs are not expected.
    if (imageTypeKey === 'box front') return 160;
    if ((entry.media_kind || '').toLowerCase() === 'video' || imageTypeKey.includes('video')) return 140;
    if (imageTypeKey === 'clear logo') return 100;
  }
  if (normalizeKey(entry.platform) === 'tandy trs80 color computer') {
    // WHY(DEWEY-TANDY-COCO-CONTRACT-01): CoCo is logo-heavy with only three
    // videos; broad cards should lead with motion when the archive has it.
    if ((entry.media_kind || '').toLowerCase() === 'video' || imageTypeKey.includes('video')) return 160;
    if (imageTypeKey === 'screenshot game title') return 140;
    if (imageTypeKey === 'clear logo') return 100;
  }
  if (normalizeKey(entry.platform) === 'microsoft xbox') {
    // WHY(DEWEY-XBOX-CONTRACT-01): Xbox broad cards follow the archive evidence
    // order: box, video, title screen, then logo.
    if (imageTypeKey === 'box front') return 160;
    if ((entry.media_kind || '').toLowerCase() === 'video' || imageTypeKey.includes('video')) return 140;
    if (imageTypeKey === 'screenshot game title') return 120;
    if (imageTypeKey === 'clear logo') return 80;
  }
  if (normalizeKey(entry.platform) === 'microsoft xbox 360') {
    // WHY(DEWEY-XBOX360-CONTRACT-01): Xbox 360 broad cards have no videos;
    // show box, title screen, disc, then logo as archive evidence.
    if (imageTypeKey === 'box front') return 160;
    if (imageTypeKey === 'screenshot game title') return 140;
    if (imageTypeKey === 'disc') return 120;
    if (imageTypeKey === 'clear logo') return 80;
  }
  if (normalizeKey(entry.platform) === 'sega master system') {
    // WHY(DEWEY-MASTER-SYSTEM-CONTRACT-01): Master System archive cards should
    // show box art first, then motion/title evidence, then logos.
    if (imageTypeKey === 'box front') return 160;
    if ((entry.media_kind || '').toLowerCase() === 'video' || imageTypeKey.includes('video')) return 140;
    if (imageTypeKey === 'screenshot game title') return 120;
    if (imageTypeKey === 'clear logo') return 80;
  }
  if (normalizeKey(entry.platform) === 'sega game gear') {
    // WHY(DEWEY-GAME-GEAR-CONTRACT-01): Game Gear archive cards should show
    // box art first, then motion, then logos; title screens are not expected.
    if (imageTypeKey === 'box front') return 160;
    if ((entry.media_kind || '').toLowerCase() === 'video' || imageTypeKey.includes('video')) return 140;
    if (imageTypeKey === 'clear logo') return 100;
  }
  if (normalizeKey(entry.platform) === 'colecovision') {
    // WHY(DEWEY-COLECOVISION-CONTRACT-01): broad ColecoVision cards should use
    // box, video, title-screen, then logo evidence without expecting manuals.
    if (imageTypeKey === 'box front') return 160;
    if ((entry.media_kind || '').toLowerCase() === 'video' || imageTypeKey.includes('video')) return 140;
    if (imageTypeKey === 'screenshot game title') return 120;
    if (imageTypeKey === 'clear logo') return 80;
  }
  if (normalizeKey(entry.platform) === 'mattel intellivision') {
    // WHY(DEWEY-INTELLIVISION-CONTRACT-01): broad Intellivision cards should
    // show box art first, then motion, then logos; support art is not fallback.
    if (imageTypeKey === 'box front') return 160;
    if ((entry.media_kind || '').toLowerCase() === 'video' || imageTypeKey.includes('video')) return 140;
    if (imageTypeKey === 'clear logo') return 100;
  }
  if (normalizeKey(entry.platform) === 'wonderswan') {
    // WHY(DEWEY-WONDERSWAN-CONTRACT-01): broad WonderSwan cards should use
    // box, video, title-screen, then logo evidence without expecting manuals.
    if (imageTypeKey === 'box front') return 160;
    if ((entry.media_kind || '').toLowerCase() === 'video' || imageTypeKey.includes('video')) return 140;
    if (imageTypeKey === 'screenshot game title') return 120;
    if (imageTypeKey === 'clear logo') return 80;
  }
  if (normalizeKey(entry.platform) === 'wonderswan color') {
    // WHY(DEWEY-WONDERSWAN-COLOR-CONTRACT-01): Color cards follow the same
    // box/video/title/logo evidence order while cart/marquee stay explicit.
    if (imageTypeKey === 'box front') return 160;
    if ((entry.media_kind || '').toLowerCase() === 'video' || imageTypeKey.includes('video')) return 140;
    if (imageTypeKey === 'screenshot game title') return 120;
    if (imageTypeKey === 'clear logo') return 80;
  }
  if (normalizeKey(entry.platform) === 'nintendo 64') {
    // WHY(DEWEY-N64-CONTRACT-01): broad N64 cards should show the box first,
    // then motion, title screen, and logo; cart/marquee stay explicit media.
    if (imageTypeKey === 'box front') return 160;
    if ((entry.media_kind || '').toLowerCase() === 'video' || imageTypeKey.includes('video')) return 140;
    if (imageTypeKey === 'screenshot game title') return 120;
    if (imageTypeKey === 'clear logo') return 80;
  }
  if (normalizeKey(entry.platform) === 'nintendo 64 dd') {
    // WHY(DEWEY-N64DD-CONTRACT-01): broad 64DD cards should show box art,
    // then motion, then logo; other media folders are absent by archive shape.
    if (imageTypeKey === 'box front') return 160;
    if ((entry.media_kind || '').toLowerCase() === 'video' || imageTypeKey.includes('video')) return 140;
    if (imageTypeKey === 'clear logo') return 80;
  }
  if (normalizeKey(entry.platform) === 'nintendo ds') {
    // WHY(DEWEY-DS-CONTRACT-01): broad DS cards should use box, motion, title
    // screen, then logo; carts/marquees/support art remain explicit media.
    if (imageTypeKey === 'box front') return 160;
    if ((entry.media_kind || '').toLowerCase() === 'video' || imageTypeKey.includes('video')) return 140;
    if (imageTypeKey === 'screenshot game title') return 120;
    if (imageTypeKey === 'clear logo') return 80;
  }
  if (normalizeKey(entry.platform) === 'nintendo switch') {
    // WHY(DEWEY-SWITCH-CONTRACT-01): broad Switch cards should use box, title
    // screen, gameplay still, cart art, then logo; fanart stays supporting art.
    if (imageTypeKey === 'box front') return 160;
    if (imageTypeKey === 'screenshot game title') return 140;
    if (imageTypeKey === 'screenshot gameplay') return 120;
    if (imageTypeKey === 'cart front') return 100;
    if (imageTypeKey === 'clear logo') return 80;
  }
  if (normalizeKey(entry.platform) === 'nintendo wii') {
    // WHY(DEWEY-WII-CONTRACT-01): Wii broad cards should show box, motion,
    // title screen, sparse disc art, then logo.
    if (imageTypeKey === 'box front') return 160;
    if ((entry.media_kind || '').toLowerCase() === 'video' || imageTypeKey.includes('video')) return 140;
    if (imageTypeKey === 'screenshot game title') return 120;
    if (imageTypeKey === 'disc') return 100;
    if (imageTypeKey === 'clear logo') return 80;
  }
  if (normalizeKey(entry.platform) === 'nintendo wii u ware') {
    // WHY(DEWEY-WII-U-WARE-CONTRACT-01): Wii U Ware is logo-only; the
    // Empty_Genre_List fanart file must not outrank per-title clear logos.
    if (imageTypeKey === 'clear logo') return 160;
  }
  if (normalizeKey(entry.platform) === 'nintendo wii u vc') {
    // WHY(DEWEY-WII-U-VC-CONTRACT-01): Wii U VC has video/logo coverage only;
    // video snaps are the richest broad evidence when present.
    if ((entry.media_kind || '').toLowerCase() === 'video' || imageTypeKey.includes('video')) return 160;
    if (imageTypeKey === 'clear logo') return 120;
  }
  if (normalizeKey(entry.platform) === 'nintendo game boy color') {
    // WHY(DEWEY-GBC-CONTRACT-01): broad GBC cards should use box, motion,
    // title screen, then logo; cart/gameplay/support art stay explicit.
    if (imageTypeKey === 'box front') return 160;
    if ((entry.media_kind || '').toLowerCase() === 'video' || imageTypeKey.includes('video')) return 140;
    if (imageTypeKey === 'screenshot game title') return 120;
    if (imageTypeKey === 'clear logo') return 80;
  }

  const defaults = ['box front', 'arcade cabinet', 'screenshot gameplay', 'screenshot game title', 'clear logo'];
  const index = defaults.indexOf(imageTypeKey);
  return index === -1 ? 0 : 100 - index;
}

function cleanupWonderSwanDisplayTitle(value = '') {
  return String(value || '')
    // WHY(DEWEY-WONDERSWAN-CONTRACT-01): several base WonderSwan stems append
    // the platform name; display the game title, not the shelf qualifier.
    .replace(/\s+for\s+wonder\s*swan\b/i, '')
    .replace(/^gunpey\b/i, 'GunPey')
    .trim();
}

function cleanupWonderSwanColorDisplayTitle(value = '') {
  return String(value || '')
    // WHY(DEWEY-WONDERSWAN-COLOR-CONTRACT-01): Color stems use "Ver.
    // WonderSwan Color" and "Period" dump variants that users do not say.
    .replace(/\s+-\s+ver\.?\s+wonder\s*swan\s*color\b/i, '')
    .replace(/\s+for\s+wonder\s*swan\s*color\b/i, '')
    .replace(/^dicing knight(?:\.| period)?$/i, 'Dicing Knight')
    .trim();
}

function cleanupMattelIntellivisionArchiveTitle(value = '') {
  const cleaned = String(value || '')
    .normalize('NFKD')
    // WHY(DEWEY-INTELLIVISION-CONTRACT-01): Intellivision filenames carry
    // region/media indexes and punctuation/casing variants users do not say.
    .replace(/[\u0300-\u036f]/g, '')
    .replace(/_s\b/g, "'s")
    .replace(/_+/g, ' ')
    .replace(/\s*\((?:u|us|usa|e|eu|europe|j|jp|japan|world|rev\s*[a-z0-9]+|v[\d.]+|intellivision|mattel\s+intellivision)\)\s*/gi, ' ')
    .replace(/\s+/g, ' ')
    .trim()
    .replace(/\bburgertime\b/gi, 'BurgerTime')
    .replace(/\btron\b/gi, 'TRON')
    .replace(/\bq[- ]bert\b/gi, 'Q*bert')
    .replace(/\bd\s*&\s*d\b/gi, 'D&D');
  const articleMatch = cleaned.match(/^(.+),\s*(the|a|an)\s+-\s+(.+)$/i);
  if (articleMatch) return `${articleMatch[2]} ${articleMatch[1]} - ${articleMatch[3]}`;
  return cleaned;
}

function displayTitleFromDeweyEntry(entry = {}) {
  const platformKey = normalizeKey(entry.platform);
  const isReadyArchivePlatform = READY_ARCHIVE_PLATFORM_KEY_SET.has(normalizeReadyArchiveText(platformKey));
  const rawEntryTitle = entry.game_title || entry.filename || '';
  const baseTitle = platformKey === 'nintendo 64 dd' && /^sim\s*city\s*64(?:\s*[-_.]\s*\d{1,3})?$/i.test(stripKnownMediaExtension(rawEntryTitle))
    // WHY(DEWEY-N64DD-CONTRACT-01): the generic media-index stripper treats
    // bare trailing "64" as an index; here it is part of the 64DD title.
    ? 'Sim City 64'
    : stripTrailingParentheticalVariant(stripMediaIndexAndUuid(rawEntryTitle));
  const displaySource = isReadyArchivePlatform || platformKey === 'commodore amiga cd32' || platformKey === 'microsoft msdos' || platformKey === 'atari st' || platformKey === 'apple ii' || platformKey === 'amstrad cpc' || platformKey === 'sharp x68000' || platformKey === 'microsoft windows 3x' || platformKey === 'microsoft msx' || platformKey === 'microsoft msx2' || platformKey === 'microsoft msx2 plus' || platformKey === 'nec turbografxcd' || platformKey === 'sega cd' || platformKey === 'sega saturn' || platformKey === 'atari jaguar' || platformKey === 'panasonic 3do' || platformKey === 'tandy trs80 color computer' || platformKey === 'microsoft xbox 360' || platformKey === 'microsoft xbox' || platformKey === 'sega master system' || platformKey === 'sega game gear' || platformKey === 'colecovision' || platformKey === 'mattel intellivision' || platformKey === 'wonderswan color' || platformKey === 'wonderswan' || platformKey === 'nintendo 64 dd' || platformKey === 'nintendo 64' || platformKey === 'nintendo ds' || platformKey === 'nintendo switch' || platformKey === 'nintendo wii' || platformKey === 'nintendo wiiware' || platformKey === 'nintendo wii u ware' || platformKey === 'nintendo wii u vc' || platformKey === 'nintendo game boy color'
    // WHY(DEWEY-ARCHIVE-TITLE-02): archive-only titles, including the ready
    // batch shelves, are readable after region/year/disk cleanup.
    // are readable after region/year/disk cleanup; CamelCase splitting would corrupt "3D", "10Rogue", and "221b".
    ? baseTitle
    : humanizeCompressedArchiveTitle(baseTitle);
  const rawTitle = displaySource
    // WHY(DEWEY-PS3-KB-05): media-only PS3 cards may be sourced from sanitized
    // filenames; users should see a readable title, not raw archive separators.
    .replace(/_s\b/g, "'s")
    .replace(/_+/g, platformKey === 'nintendo game boy color' || platformKey === 'nintendo switch' || platformKey === 'nintendo wii' || platformKey === 'nintendo wiiware' || platformKey === 'nintendo wii u ware' || platformKey === 'nintendo wii u vc' ? ' - ' : ' ')
    .replace(/\s+/g, ' ')
    .trim();
  const cleanedTitle = isReadyArchivePlatform
    ? cleanupReadyArchiveTitle(rawTitle)
    : platformKey === 'wonderswan color'
    ? cleanupWonderSwanColorDisplayTitle(rawTitle)
    : platformKey === 'wonderswan' ? cleanupWonderSwanDisplayTitle(rawTitle)
      : platformKey === 'mattel intellivision' ? cleanupMattelIntellivisionArchiveTitle(rawTitle)
        : platformKey === 'sega cd' ? cleanupSegaCdArchiveTitle(rawTitle)
          : platformKey === 'sega saturn' ? cleanupSegaSaturnArchiveTitle(rawTitle)
            : platformKey === 'atari jaguar' ? cleanupAtariJaguarArchiveTitle(rawTitle)
              : platformKey === 'panasonic 3do' ? cleanupPanasonic3doArchiveTitle(rawTitle)
                : platformKey === 'tandy trs80 color computer' ? cleanupTandyCocoArchiveTitle(rawTitle)
                  : platformKey === 'microsoft xbox 360' ? cleanupMicrosoftXbox360ArchiveTitle(rawTitle)
                    : platformKey === 'microsoft xbox' ? cleanupMicrosoftXboxArchiveTitle(rawTitle)
                      : platformKey === 'nintendo 64 dd' ? cleanupNintendo64DdArchiveTitle(rawTitle)
                        : platformKey === 'nintendo 64' ? cleanupNintendo64ArchiveTitle(rawTitle)
                          : platformKey === 'nintendo ds' ? cleanupNintendoDsArchiveTitle(rawTitle)
                            : platformKey === 'nintendo switch' ? cleanupNintendoSwitchArchiveTitle(rawTitle)
                              : platformKey === 'nintendo wii' ? cleanupNintendoWiiArchiveTitle(rawTitle)
                                : platformKey === 'nintendo wiiware' ? cleanupNintendoWiiWareArchiveTitle(rawTitle)
                                  : platformKey === 'nintendo wii u ware' ? cleanupNintendoWiiUWareArchiveTitle(rawTitle)
                                    : platformKey === 'nintendo wii u vc' ? cleanupNintendoWiiUVcArchiveTitle(rawTitle)
                                      : platformKey === 'nintendo game boy color' ? cleanupNintendoGameBoyColorArchiveTitle(rawTitle)
                                        : rawTitle;
  const articleTitle = reorderTrailingArticle(cleanedTitle);
  return articleTitle || cleanedTitle;
}

function compactDeweyArtworkCandidate(entry = {}) {
  if (!entry?.platform) return null;
  const platform = canonicalReadyArchivePlatform(entry.platform);
  return {
    title: displayTitleFromDeweyEntry(entry),
    platform,
    context: platformContextForGame({ platform }),
    year: '',
    sourceTree: entry.source_tree || 'dewey_artwork',
  };
}

function uniqueDeweyArtworkCandidates(entries = []) {
  const seen = new Set();
  const candidates = [];
  for (const entry of entries) {
    const candidate = compactDeweyArtworkCandidate(entry);
    const key = candidate
      ? `${normalizeKey(candidate.title)}::${normalizeKey(candidate.platform)}::${candidate.context || ''}`
      : '';
    if (!candidate || !key || seen.has(key)) continue;
    seen.add(key);
    candidates.push(candidate);
  }
  return candidates;
}

function selectBestDeweyArtworkEntry(entries = [], query = '', matchedTitleKey = '') {
  const requested = inferRequestedMedia(query);
  const preferredPlatforms = getPreferredPlatformsFromQuery(query);
  const existingEntries = entries.filter(indexedImageFileExists);
  const candidates = existingEntries.length ? existingEntries : entries;
  if (!candidates.length) return null;

  const preferredPlatformEntries = preferredPlatforms.length
    ? candidates.filter(entry => preferredPlatforms.some(platform => platformLooselyMatches(entry.platform, platform)))
    : candidates;
  const scopedEntries = preferredPlatforms.length ? preferredPlatformEntries : candidates;
  if (preferredPlatforms.length && !scopedEntries.length) return null;

  return scopedEntries
    .slice()
    .sort((left, right) =>
      mediaSourcePriority(left) - mediaSourcePriority(right) ||
      Number(!preferredPlatforms.some(platform => platformLooselyMatches(left.platform, platform))) -
        Number(!preferredPlatforms.some(platform => platformLooselyMatches(right.platform, platform))) ||
      // WHY(DEWEY-GAME-GEAR-CONTRACT-01): lead-title aliases can group
      // "Sonic the Hedgehog" with subtitle variants; exact display titles must win.
      Number(normalizeKey(displayTitleFromDeweyEntry(left)) !== matchedTitleKey) -
        Number(normalizeKey(displayTitleFromDeweyEntry(right)) !== matchedTitleKey) ||
      mediaFolderPreferenceScore(right, requested) - mediaFolderPreferenceScore(left, requested) ||
      mediaRegionPriority(left) - mediaRegionPriority(right) ||
      String(left.filename || '').localeCompare(String(right.filename || ''))
    )[0] || null;
}

function buildMediaOnlyGame(entry = {}, options = {}) {
  const runtimePlatform = options.runtimePlatform || '';
  const canonicalPlatform = canonicalReadyArchivePlatform(runtimePlatform || entry.platform || '');
  const archivePlatform = entry.archive_platform || entry.archivePlatform || entry.platform || '';
  const resolvedArchivePlatform = canonicalPlatform && archivePlatform && archivePlatform !== canonicalPlatform
    ? archivePlatform
    : '';
  const knowledgeDocument = findDeweyKnowledgeDocumentForDeweyEntry(entry);
  if (knowledgeDocument) {
    const game = gameFromDeweyKnowledgeDocument(knowledgeDocument, { mediaOnlyArchiveMatch: true });
    return runtimePlatform
      ? {
          ...game,
          platform: canonicalPlatform,
          archivePlatform: resolvedArchivePlatform,
        }
      : {
          ...game,
          platform: canonicalPlatform || game.platform,
          archivePlatform: resolvedArchivePlatform,
        };
  }

  return {
    title: displayTitleFromDeweyEntry(entry),
    platform: canonicalPlatform,
    archivePlatform: resolvedArchivePlatform,
    developer: '',
    publisher: '',
    genre: '',
    releaseDate: '',
    notes: 'Local Dewey artwork archive media. Playable LaunchBox metadata was not available for this title.',
    videoUrl: '',
    series: '',
    maxPlayers: '',
    mediaOnlyArchiveMatch: true,
    playableMetadata: false,
  };
}

function findDeweyArtworkTitleKeyByTokens(query = '') {
  const preferredPlatforms = getPreferredPlatformsFromQuery(query);
  if (!preferredPlatforms.length) return '';

  const queryTokens = meaningfulMediaQueryTokens(stripPreferredPlatformAliasesForTitleQuery(query) || query);
  if (!queryTokens.length) return '';

  const requiredOverlap = Math.min(2, queryTokens.length);
  const scored = [];
  const optionalMediaTitleTokens = new Set(['a', 'an', 'and', 'of', 'the', 'usa', 'world', 'europe', 'japan', 'rev', 'revision']);
  for (const [titleKey, entries] of deweyMediaTitleIndex.entries()) {
    const titleTokens = new Set(titleKey.split(/\s+/).filter(Boolean));
    // WHY(DEWEY-GENESIS-CONTRACT-02): platform-locked artwork fallback is an
    // archive miss guard, not a fuzzy recommender; "Street Fighter Genesis"
    // must not drift into "Streets of Rage 2" just because one stem overlaps.
    const overlap = queryTokens.filter(token => titleTokens.has(token));
    if (overlap.length < requiredOverlap) continue;
    // WHY(DEWEY-PS3-KB-06): natural PS3 title fallback may ignore region tags,
    // but it must not turn "Street Fighter PS3" into "Street Fighter IV".
    const missingTitleTokens = Array.from(titleTokens).filter(token =>
      !queryTokens.includes(token) && !optionalMediaTitleTokens.has(token)
    );
    if (missingTitleTokens.length) continue;

    const hasPreferredPlatform = entries.some(entry =>
      preferredPlatforms.some(platform => platformLooselyMatches(entry.platform, platform))
    );
    if (!hasPreferredPlatform) continue;

    scored.push({
      titleKey,
      score: overlap.length * 100 + (overlap.length === queryTokens.length ? 50 : 0) - Math.abs(titleTokens.size - queryTokens.length),
    });
  }

  scored.sort((left, right) => right.score - left.score || left.titleKey.localeCompare(right.titleKey));
  return scored[0]?.titleKey || '';
}

function stripPreferredPlatformAliasesForTitleQuery(query = '') {
  let stripped = normalizeKey(query);
  if (!stripped) return '';
  const preferredPlatforms = getPreferredPlatformsFromQuery(query);
  const preferredPlatformKeys = preferredPlatforms.map(normalizeKey);
  const aliases = [];
  for (const platform of preferredPlatforms) {
    aliases.push(platform, ...(PLATFORM_HINT_ALIASES[normalizeKey(platform)] || []));
  }
  for (const alias of aliases.map(normalizeKey).filter(Boolean).sort((left, right) => right.length - left.length)) {
    if (alias === 'dc' && preferredPlatformKeys.some(platform => platform !== 'sega dreamcast')) {
      // WHY(DEWEY-MSX2PLUS-CONTRACT-01): D.C. Connection normalizes to
      // "dc connection"; a coincidental Dreamcast short alias must not erase
      // dotted initials when another explicit platform is also present.
      continue;
    }
    if ((alias === 'ds' || alias === 'nds') && preferredPlatformKeys.some(platform => platform !== 'nintendo ds')) {
      // WHY(DEWEY-WII-U-VC-CONTRACT-01): Wii U VC titles can include source
      // suffixes like "Mario Kart DS"; keep DS as title text when another
      // explicit platform is already providing the route lock.
      continue;
    }
    // WHY(DEWEY-CONSOLE-CONTRACT-11): artwork-only titles can coexist with
    // platform-hardware media; strip platform words before title regex scans.
    stripped = stripped.replace(new RegExp(`(^|\\s)${alias.replace(/[.*+?^${}()|[\]\\]/g, '\\$&')}(?=\\s|$)`, 'g'), ' ');
  }
  return stripped.replace(/\s+/g, ' ').trim();
}

function findDeweyArtworkTitleKey(query = '') {
  ensureDeweyImageIndexFresh();
  const normalizedQuery = normalizeKey(query);
  if (!normalizedQuery) return '';
  const normalizedTitleQuery = stripPreferredPlatformAliasesForTitleQuery(query);
  const preferredTokenTitleKey = findDeweyArtworkTitleKeyByTokens(query);
  if (preferredTokenTitleKey) return preferredTokenTitleKey;
  const queryCandidates = Array.from(new Set([
    normalizedTitleQuery,
    getTrailingRomanNumeralAlias(normalizedTitleQuery),
    normalizedQuery,
    getTrailingRomanNumeralAlias(normalizedQuery),
  ].filter(Boolean)));

  for (const candidate of queryCandidates) {
    for (const entry of sortedDeweyMediaTitles) {
      if (entry.re.test(candidate)) return entry.norm;
    }
  }

  return findDeweyArtworkTitleKeyByTokens(query);
}

// WHY(DEWEY-PS3-KB-02): PS3 artwork coverage is broad, but PS4/PS5/PSP/Sony
// family wording must not silently collapse to PS3 when no PS3 alias was said.
const NON_PS3_PLAYSTATION_FAMILY_HINT_RE = /\b(?:sony|playstation\s*(?:4|5|portable|mini|minis)|ps\s*(?:4|5|p|minis?)|psp|vita)\b/i;
// WHY(DEWEY-MASTER-SYSTEM-CONTRACT-01): bare Sega, bare Mark III, and adjacent
// Sega shelves are family hints, not proof that the Master System archive was requested.
const NON_MASTER_SYSTEM_SEGA_FAMILY_HINT_RE = /\b(?:sega|mark\s*(?:iii|3)|game\s*gear|genesis|mega\s*drive|sega\s*cd|mega\s*cd|master\s+system\s+gun\s+games)\b/i;
// WHY(DEWEY-SEGA-CD-CONTRACT-01): adjacent Sega shelf names are not proof
// that the Sega CD archive shelf was requested unless a CD/Mega CD alias hit.
const NON_SEGA_CD_SEGA_FAMILY_HINT_RE = /\b(?:sega|genesis|mega\s*drive|master\s*system|game\s*gear|sega\s*32x|32x|cdx|sega\s*cdx)\b/i;
// WHY(DEWEY-SATURN-CONTRACT-01): title-only fallback must not infer base
// Saturn from generic Sega, SS, Saturn ST-V, or Saturn Gun Games wording.
const NON_SEGA_SATURN_FAMILY_HINT_RE = /\b(?:sega(?!\s+saturn\b)|ss|sega\s*cd|genesis|mega\s*drive|dreamcast|sega\s*32x|32x|saturn\s*st\s*[- ]?\s*v|st\s*[- ]?\s*v|saturn\s+gun\s+games)\b/i;
// WHY(DEWEY-JAGUAR-CONTRACT-01): title-only fallback must not infer base
// Atari Jaguar from Jaguar CD, Jaguar XJ220, bare Atari, or animal/car wording.
const NON_ATARI_JAGUAR_FAMILY_HINT_RE = /\b(?:atari(?!\s+jaguar\b)|atari\s+jaguar\s+cd|jaguar\s+cd|jaguar\s+xj\s*220|xj\s*220|automotive|automobile|vehicle|cars?|animal|big\s+cat)\b/i;
// WHY(DEWEY-3DO-CONTRACT-01): title-only fallback must not infer base 3DO from
// M2/FZ/Panasonic company or hardware wording.
const NON_PANASONIC_3DO_FAMILY_HINT_RE = /\b(?:panasonic(?!\s+3do\b)|3do\s+m2|panasonic\s+m2|m2|fz\s*[- ]?\s*(?:1|10)|the\s+3do\s+company|3do\s+company|company\s+history|hardware\s+company)\b/i;
// WHY(DEWEY-TANDY-COCO-CONTRACT-01): title-only fallback must not infer the
// CoCo shelf from bare Tandy/TRS-80/CoCo or Dragon-family wording.
const NON_TANDY_COCO_FAMILY_HINT_RE = /\b(?:tandy(?!\s+(?:trs\s*80\s+color\s+computer|color\s+computer|coco)\b)|radio\s+shack(?!\s+color\s+computer\b)|trs\s*80(?!\s+(?:color\s+computer|coco)\b)|(?<!tandy\s)(?<!trs\s80\s)(?<!trs80\s)(?<!trs-80\s)coco\s*[23]?\b|trs\s*80\s+model\s*(?:i|ii|iii|iv|1|2|3|4)|trs\s*80\s+mc\s*10|dragon\s*(?:32|64)?\b)\b/i;
// WHY(DEWEY-XBOX360-CONTRACT-01): title-only fallback must not infer Xbox 360
// from base Xbox/One/Series/XBLA, bare Microsoft, or bare 360 wording.
const NON_MICROSOFT_XBOX_360_FAMILY_HINT_RE = /\b(?:microsoft(?!\s+xbox\s*360\b)|microsoft\s+xbox(?!\s*360\b)|original\s+xbox|xbox\s+classic|xbox\s+one|xbox\s+series|xbox\s+live\s+arcade|xbla|(?<!xbox\s)360)\b/i;
// WHY(DEWEY-XBOX-CONTRACT-01): title-only fallback must not infer base Xbox
// from Xbox 360/One/Series/XBLA or bare Microsoft family wording.
const NON_MICROSOFT_XBOX_FAMILY_HINT_RE = /\b(?:microsoft(?!\s+xbox\b)|microsoft\s+xbox\s*360|xbox\s*360|x360|xbox\s+one|xbox\s+series|xbox\s+live\s+arcade|xbla)\b/i;
// WHY(DEWEY-COLECOVISION-CONTRACT-01): bare Coleco and adjacent Coleco-family
// words are not proof that the ColecoVision archive shelf was requested.
const NON_COLECOVISION_FAMILY_HINT_RE = /\b(?:coleco|adam|telstar)\b/i;
// WHY(DEWEY-INTELLIVISION-CONTRACT-01): bare Mattel/INTV/M Network/Amico
// words are not proof that the Intellivision archive shelf was requested.
const NON_MATTEL_INTELLIVISION_FAMILY_HINT_RE = /\b(?:mattel(?!\s+intellivision\b)|intv|m\s+network|intellivision\s+(?:amico|flashback|lives)|amico)\b/i;
// WHY(DEWEY-WONDERSWAN-CONTRACT-01): bare Bandai, WS/WSC, and Color/SwanCrystal
// words are not proof that the base WonderSwan archive shelf was requested.
const NON_WONDERSWAN_FAMILY_HINT_RE = /\b(?:bandai|ws|wsc|wonder\s*swan\s*color|wonderswan\s*color|swan\s*crystal|swancrystal)\b/i;
// WHY(DEWEY-WONDERSWAN-COLOR-CONTRACT-01): bare Bandai, WS, and SwanCrystal
// should not silently pick the Color shelf without a Color/WSC alias.
const NON_WONDERSWAN_COLOR_FAMILY_HINT_RE = /\b(?:bandai|ws|swan\s*crystal|swancrystal)\b/i;
// WHY(DEWEY-N64-CONTRACT-01): bare Nintendo and 64DD-family words should not
// silently select the base N64 archive shelf without an explicit N64 alias.
const NON_N64_NINTENDO_FAMILY_HINT_RE = /\b(?:nintendo(?!\s*64)|nintendo\s*64\s*dd|nintendo\s*64\s*disk\s*drive|n64\s*disk\s*drive|n64\s*dd|n64dd|64\s*dd|64dd|dd)\b/i;
// WHY(DEWEY-DS-CONTRACT-01): bare Nintendo, 3DS/DSi-family, and generic
// handheld wording should not select DS without an exact DS/NDS alias.
const NON_NINTENDO_DS_FAMILY_HINT_RE = /\b(?:nintendo(?!\s*ds)|new\s+nintendo\s*3\s*ds|nintendo\s*3\s*ds|3\s*ds|3ds|nintendo\s*dsi\s*ware|dsi\s*ware|dsiware|dsi|handheld)\b/i;
// WHY(DEWEY-SWITCH-CONTRACT-01): title-only fallback must not infer Switch
// from Switch 2/eShop/Online, bare Nintendo, handheld, or UI action wording.
const NON_NINTENDO_SWITCH_FAMILY_HINT_RE = /\b(?:nintendo(?!\s+switch\b)|nintendo\s+switch\s*2|switch\s*2|nintendo\s+e\s*shop|e\s*shop|eshop|nintendo\s+switch\s+online|switch\s+online|handheld|switch\s+(?:to|between|view|panel|mode|regular|chat)|(?:mode|view)\s+switch(?:er)?)\b/i;
// WHY(DEWEY-WII-CONTRACT-01): title-only fallback must not infer base Wii
// from Wii U/WiiWare, bare Nintendo, or generic motion-control wording.
const NON_NINTENDO_WII_FAMILY_HINT_RE = /\b(?:nintendo(?!\s+wii\b)|nintendo\s+wii\s*u\s*ware|wii\s*u\s*ware|wiiu\s*ware|nintendo\s+wii\s*u|wii\s*u|wiiu|nintendo\s+wii\s*ware|wii\s*ware|wiiware|motion\s+controls?)\b/i;
// WHY(DEWEY-WIIWARE-CONTRACT-01): title-only fallback must not infer WiiWare
// from base Wii/Wii U/Wii U Ware/VC, bare Nintendo, or generic Wii wording.
const NON_NINTENDO_WIIWARE_FAMILY_HINT_RE = /\b(?:nintendo(?!\s+wii\s*ware\b)|nintendo\s+wii\s*u(?:\s*ware|\s+vc)?|wii\s*u(?:\s*ware|\s+vc)?|wiiu(?:\s*ware)?|wii\b(?!\s*ware)|motion\s+controls?)\b/i;
// WHY(DEWEY-WII-U-WARE-CONTRACT-01): title-only fallback must not infer Wii U
// Ware from base Wii, WiiWare, Wii U/VC, bare Nintendo, or bare Ware wording.
const NON_NINTENDO_WII_U_WARE_FAMILY_HINT_RE = /\b(?:nintendo(?!\s+wii\s*u\s*ware\b)|nintendo\s+wii\s*ware|wii\s*ware|wiiware|nintendo\s+wii\s*u\s*vc|wii\s*u\s*vc|wiiu\s*vc|wii\b(?!\s*u\s*ware)|wii\s*u\b(?!\s*ware)|wiiu\b(?!\s*ware)|ware|motion\s+controls?)\b/i;
// WHY(DEWEY-WII-U-VC-CONTRACT-01): title-only fallback must not infer Wii U
// VC from adjacent Wii shelves, bare Nintendo, bare VC, or generic Wii wording.
const NON_NINTENDO_WII_U_VC_FAMILY_HINT_RE = /\b(?:nintendo(?!\s+wii\s*u\s*(?:vc|virtual\s+console)\b)|nintendo\s+wii\s*ware|wii\s*ware|wiiware|nintendo\s+wii\s*u\s*ware|wii\s*u\s*ware|wiiu\s*ware|wii\b(?!\s*u\s*(?:vc|virtual\s+console)\b)|wii\s*u\b(?!\s*(?:vc|virtual\s+console)\b)|wiiu\b(?!\s*(?:vc|virtual\s+console)\b)|vc|virtual\s+console|motion\s+controls?)\b/i;
// WHY(DEWEY-GBC-CONTRACT-01): title-only fallback must not infer GBC from
// adjacent Game Boy/GBA family words or generic Nintendo/handheld phrasing.
const NON_NINTENDO_GBC_FAMILY_HINT_RE = /\b(?:nintendo(?!\s+game\s*boy\s*color)|nintendo\s+game\s*boy\s+advance|game\s*boy\s+advance|gameboy\s+advance|gba|nintendo\s+game\s*boy(?!\s*color)|game\s*boy(?!\s*color)|gameboy(?!\s*color)|gb|handheld|color)\b/i;
// WHY(DEWEY-DOSBOX-CONTRACT-01): title-only fallback must not infer DOS Box
// from bare DOS/PC/Windows or neighboring runtime/platform buckets.
const NON_DOSBOX_FAMILY_HINT_RE = /\b(?:dos\s*box\s*(?:art|front|cover)|dos\b(?!\s*box)|microsoft\s+ms\s*[-]?\s*dos|ms\s*[-]?\s*dos|msdos|pc|windows(?:\s*(?:3\s*(?:\.?\s*x|x|\.?\s*0|\.?\s*1|\.?\s*11)|95|98|me|xp|vista|7|8|10|11|2000|nt|ce))?|win\s*32|pc\s+games|gog(?:\s+com)?|gog\s+galaxy|scummvm|openbor|big\s+fish\s+games|arcade|mame|store|launcher)\b/i;
// WHY(DEWEY-PC-GAMES-CONTRACT-01): title-only fallback must not infer PC GAMES
// from bare PC/games wording or adjacent runtime/store/platform buckets.
const NON_PC_GAMES_FAMILY_HINT_RE = /\b(?:pc|games?|pc\s+gun\s+games|gun\s+games|windows(?:\s*(?:3\s*(?:\.?\s*x|x|\.?\s*0|\.?\s*1|\.?\s*11)|95|98|me|xp|vista|7|8|10|11|2000|nt|ce))?|win\s*32|dos\s+box|ms\s*dos|msdos|steam|gog(?:\s+com)?|gog\s+galaxy|scummvm|openbor|big\s+fish\s+games|future\s+pinball|visual\s+pinball|pinball\s*fx(?:\s*[123])?|teknoparrot|tekno\s+parrot|arcade|mame|store|launcher)\b/i;
// WHY(DEWEY-SCUMMVM-CONTRACT-01): title-only fallback must not infer ScummVM
// from bare SCUMM, adventure genre, or adjacent DOS/Windows/runtime words.
const NON_SCUMMVM_FAMILY_HINT_RE = /\b(?:(?<!scumm\s)vm\b|scumm\b(?!\s*vm)|adventure\s+games?|point\s+(?:and|&)\s+click|lucas\s*arts?|launcher|dos\s+box|microsoft\s+ms\s*[-]?\s*dos|ms\s*[-]?\s*dos|msdos|dos\b|windows(?:\s*(?:3\s*(?:\.?\s*x|x|\.?\s*0|\.?\s*1|\.?\s*11)|95|98|me|xp|vista|7|8|10|11|2000|nt|ce))?|win\s*32|pc\b|pc\s+games|gog(?:\s+com)?|gog\s+galaxy|steam|openbor|big\s+fish\s+games|future\s+pinball|visual\s+pinball|pinball\s*fx(?:\s*[123])?|teknoparrot|tekno\s+parrot|arcade|mame)\b/i;
// WHY(DEWEY-OPENBOR-CONTRACT-01): title-only fallback must not infer OpenBOR
// from bare BOR, brawler genre, launcher, or adjacent runtime/platform words.
const NON_OPENBOR_FAMILY_HINT_RE = /\b(?:(?<!open\s)bor\b|beat\s+(?:em|them)\s+up|brawlers?|launcher|dos\s+box|microsoft\s+ms\s*[-]?\s*dos|ms\s*[-]?\s*dos|msdos|dos\b|windows(?:\s*(?:3\s*(?:\.?\s*x|x|\.?\s*0|\.?\s*1|\.?\s*11)|95|98|me|xp|vista|7|8|10|11|2000|nt|ce))?|win\s*32|pc\b|pc\s+games|gog(?:\s+com)?|gog\s+galaxy|steam|scummvm|big\s+fish\s+games|future\s+pinball|visual\s+pinball|pinball\s*fx(?:\s*[123])?|teknoparrot|tekno\s+parrot|arcade|mame)\b/i;
// WHY(DEWEY-BIG-FISH-CONTRACT-01): title-only fallback must not infer Big Fish
// Games from bare fish/fishing, casual/hidden-object genre, or launcher words.
const NON_BIG_FISH_GAMES_FAMILY_HINT_RE = /\b(?:big\s+fish\b(?!\s+games\b)|bigfish\b(?!\s*games\b)|bfg|(?<!big\s)fish(?:ing)?|hidden\s+objects?|casual\s+games?|launcher|store|pc\b|pc\s+games|windows(?:\s*(?:3\s*(?:\.?\s*x|x|\.?\s*0|\.?\s*1|\.?\s*11)|95|98|me|xp|vista|7|8|10|11|2000|nt|ce))?|win\s*32|dos\s+box|microsoft\s+ms\s*[-]?\s*dos|ms\s*[-]?\s*dos|msdos|dos\b|gog(?:\s+com)?|gog\s+galaxy|steam|scummvm|openbor|future\s+pinball|visual\s+pinball|pinball\s*fx(?:\s*[123])?|teknoparrot|tekno\s+parrot|arcade|mame)\b/i;
// WHY(DEWEY-TEKNOPARROT-CONTRACT-01): title-only fallback must not infer the
// TeknoParrot archive shelf from generic arcade, MAME, PC, or launcher words.
const NON_TEKNOPARROT_FAMILY_HINT_RE = /\b(?:arcade|mame|gun\s+games|pc\s+games|windows(?:\s*(?:3\s*(?:\.?\s*x|x|\.?\s*0|\.?\s*1|\.?\s*11)|95|98|me|xp|vista|7|8|10|11|2000|nt|ce))?|win\s*32|dos\s+box|ms\s*dos|msdos|steam|gog(?:\s+com)?|gog\s+galaxy|scummvm|openbor|big\s+fish\s+games|future\s+pinball|visual\s+pinball|pinball\s*fx(?:\s*[123])?|launcher)\b/i;
// WHY(DEWEY-WINDOWS-CONTRACT-01): title-only fallback must not infer broad
// Windows from Windows 3.x, bare PC/Win, or adjacent runtime/store buckets.
const NON_WINDOWS_FAMILY_HINT_RE = /\b(?:windows\s*3\s*(?:\.?\s*x|x|\.?\s*0|\.?\s*1|\.?\s*11)|win\s*3\s*(?:\.?\s*x|x|\.?\s*0|\.?\s*1|\.?\s*11)|win3x|win\b|pc\b|pc\s+games|dos\s+box|microsoft\s+ms\s*[-]?\s*dos|ms\s*[-]?\s*dos|msdos|dos\b|gog(?:\s+com)?|gog\s+galaxy|steam|scummvm|openbor|big\s+fish\s+games|future\s+pinball|visual\s+pinball|pinball\s*fx(?:\s*[123])?|teknoparrot|tekno\s+parrot|arcade|mame|store|launcher)\b/i;

export function extractDeweyArtworkSubjectMatch(text = '') {
  let titleKey = findDeweyArtworkTitleKey(text);
  if (!titleKey) return { game: null, matchStrategy: 'dewey_artwork_none', score: 0 };

  let entries = deweyMediaTitleIndex.get(titleKey) || [];
  const preferredPlatforms = getPreferredPlatformsFromQuery(text);
  let platformEntries = preferredPlatforms.length
    ? entries.filter(entry => preferredPlatforms.some(platform => platformLooselyMatches(entry.platform, platform)))
    : entries;
  let scopedEntries = preferredPlatforms.length ? platformEntries : entries;
  if (preferredPlatforms.length && !scopedEntries.length) {
    const tokenTitleKey = findDeweyArtworkTitleKeyByTokens(text);
    const tokenEntries = tokenTitleKey && tokenTitleKey !== titleKey
      ? deweyMediaTitleIndex.get(tokenTitleKey) || []
      : [];
    const tokenPlatformEntries = tokenEntries.filter(entry =>
      preferredPlatforms.some(platform => platformLooselyMatches(entry.platform, platform))
    );
    if (tokenPlatformEntries.length) {
      // WHY(DEWEY-PS3-KB-03): Dewey artwork indexes can contain both spaced
      // title keys and compact region keys; a wrong-platform regex hit must
      // not prevent a preferred-platform token hit like Batman PS3.
      titleKey = tokenTitleKey;
      entries = tokenEntries;
      platformEntries = tokenPlatformEntries;
      scopedEntries = tokenPlatformEntries;
    }
  }
  if (preferredPlatforms.length && !scopedEntries.length) {
    return {
      game: null,
      matchStrategy: 'dewey_artwork_preferred_platform_miss',
      matchedTitle: titleKey,
      preferredPlatform: preferredPlatforms[0] || '',
      preferredPlatforms,
      score: 0,
    };
  }

  if (!preferredPlatforms.length && GOG_EXCLUDED_PLATFORM_HINT_RE.test(normalizeKey(text))) {
    const nonGogEntries = scopedEntries.filter(entry => !platformLooselyMatches(entry.platform, 'GOG.com'));
    if (nonGogEntries.length !== scopedEntries.length) {
      scopedEntries = nonGogEntries;
      if (!scopedEntries.length) {
        return {
          game: null,
          matchStrategy: 'dewey_artwork_excluded_gog_family_miss',
          matchedTitle: titleKey,
          score: 0,
        };
      }
    }
  }

  if (!preferredPlatforms.length && NON_DOSBOX_FAMILY_HINT_RE.test(normalizeKey(text))) {
    const nonDosBoxEntries = scopedEntries.filter(entry => !platformLooselyMatches(entry.platform, 'DOS Box'));
    if (nonDosBoxEntries.length !== scopedEntries.length) {
      scopedEntries = nonDosBoxEntries;
      if (!scopedEntries.length) {
        return {
          game: null,
          matchStrategy: 'dewey_artwork_excluded_dosbox_family_miss',
          matchedTitle: titleKey,
          score: 0,
        };
      }
    }
  }

  if (!preferredPlatforms.length && NON_TEKNOPARROT_FAMILY_HINT_RE.test(normalizeKey(text))) {
    const nonTeknoParrotEntries = scopedEntries.filter(entry => !platformLooselyMatches(entry.platform, 'TeknoParrot'));
    if (nonTeknoParrotEntries.length !== scopedEntries.length) {
      scopedEntries = nonTeknoParrotEntries;
      if (!scopedEntries.length) {
        return {
          game: null,
          matchStrategy: 'dewey_artwork_excluded_teknoparrot_family_miss',
          matchedTitle: titleKey,
          score: 0,
        };
      }
    }
  }

  if (!preferredPlatforms.length && NON_SCUMMVM_FAMILY_HINT_RE.test(normalizeKey(text))) {
    const nonScummVmEntries = scopedEntries.filter(entry => !platformLooselyMatches(entry.platform, 'ScummVM'));
    if (nonScummVmEntries.length !== scopedEntries.length) {
      scopedEntries = nonScummVmEntries;
      if (!scopedEntries.length) {
        return {
          game: null,
          matchStrategy: 'dewey_artwork_excluded_scummvm_family_miss',
          matchedTitle: titleKey,
          score: 0,
        };
      }
    }
  }

  if (!preferredPlatforms.length && NON_OPENBOR_FAMILY_HINT_RE.test(normalizeKey(text))) {
    const nonOpenBorEntries = scopedEntries.filter(entry => !platformLooselyMatches(entry.platform, 'OpenBOR'));
    if (nonOpenBorEntries.length !== scopedEntries.length) {
      scopedEntries = nonOpenBorEntries;
      if (!scopedEntries.length) {
        return {
          game: null,
          matchStrategy: 'dewey_artwork_excluded_openbor_family_miss',
          matchedTitle: titleKey,
          score: 0,
        };
      }
    }
  }

  if (!preferredPlatforms.length && NON_BIG_FISH_GAMES_FAMILY_HINT_RE.test(normalizeKey(text))) {
    const nonBigFishEntries = scopedEntries.filter(entry => !platformLooselyMatches(entry.platform, 'Big Fish Games'));
    if (nonBigFishEntries.length !== scopedEntries.length) {
      scopedEntries = nonBigFishEntries;
      if (!scopedEntries.length) {
        return {
          game: null,
          matchStrategy: 'dewey_artwork_excluded_big_fish_family_miss',
          matchedTitle: titleKey,
          score: 0,
        };
      }
    }
  }

  if (!preferredPlatforms.length && NON_WINDOWS_FAMILY_HINT_RE.test(normalizeKey(text))) {
    const nonWindowsEntries = scopedEntries.filter(entry => !platformLooselyMatches(entry.platform, 'Windows'));
    if (nonWindowsEntries.length !== scopedEntries.length) {
      scopedEntries = nonWindowsEntries;
      if (!scopedEntries.length) {
        return {
          game: null,
          matchStrategy: 'dewey_artwork_excluded_windows_family_miss',
          matchedTitle: titleKey,
          score: 0,
        };
      }
    }
  }

  if (!preferredPlatforms.length && NON_PC_GAMES_FAMILY_HINT_RE.test(normalizeKey(text))) {
    const nonPcGamesEntries = scopedEntries.filter(entry => !platformLooselyMatches(entry.platform, 'PC GAMES'));
    if (nonPcGamesEntries.length !== scopedEntries.length) {
      scopedEntries = nonPcGamesEntries;
      if (!scopedEntries.length) {
        return {
          game: null,
          matchStrategy: 'dewey_artwork_excluded_pc_games_family_miss',
          matchedTitle: titleKey,
          score: 0,
        };
      }
    }
  }

  if (!preferredPlatforms.length && NON_PS3_PLAYSTATION_FAMILY_HINT_RE.test(String(text || ''))) {
    const nonPs3Entries = scopedEntries.filter(entry => !platformLooselyMatches(entry.platform, 'Sony Playstation 3'));
    if (nonPs3Entries.length !== scopedEntries.length) {
      scopedEntries = nonPs3Entries;
      if (!scopedEntries.length) {
        return {
          game: null,
          matchStrategy: 'dewey_artwork_excluded_playstation_family_miss',
          matchedTitle: titleKey,
          score: 0,
        };
      }
    }
  }

  if (!preferredPlatforms.length && NON_MASTER_SYSTEM_SEGA_FAMILY_HINT_RE.test(String(text || ''))) {
    const nonMasterSystemEntries = scopedEntries.filter(entry => !platformLooselyMatches(entry.platform, 'Sega Master System'));
    if (nonMasterSystemEntries.length !== scopedEntries.length) {
      scopedEntries = nonMasterSystemEntries;
      if (!scopedEntries.length) {
        return {
          game: null,
          matchStrategy: 'dewey_artwork_excluded_master_system_family_miss',
          matchedTitle: titleKey,
          score: 0,
        };
      }
    }
  }

  if (!preferredPlatforms.length && NON_SEGA_CD_SEGA_FAMILY_HINT_RE.test(String(text || ''))) {
    const nonSegaCdEntries = scopedEntries.filter(entry => !platformLooselyMatches(entry.platform, 'Sega CD'));
    if (nonSegaCdEntries.length !== scopedEntries.length) {
      scopedEntries = nonSegaCdEntries;
      if (!scopedEntries.length) {
        return {
          game: null,
          matchStrategy: 'dewey_artwork_excluded_sega_cd_family_miss',
          matchedTitle: titleKey,
          score: 0,
        };
      }
    }
  }

  if (!preferredPlatforms.length && NON_SEGA_SATURN_FAMILY_HINT_RE.test(String(text || ''))) {
    const nonSegaSaturnEntries = scopedEntries.filter(entry => !platformLooselyMatches(entry.platform, 'Sega Saturn'));
    if (nonSegaSaturnEntries.length !== scopedEntries.length) {
      scopedEntries = nonSegaSaturnEntries;
      if (!scopedEntries.length) {
        return {
          game: null,
          matchStrategy: 'dewey_artwork_excluded_sega_saturn_family_miss',
          matchedTitle: titleKey,
          score: 0,
        };
      }
    }
  }

  if (!preferredPlatforms.length && NON_ATARI_JAGUAR_FAMILY_HINT_RE.test(String(text || ''))) {
    const nonAtariJaguarEntries = scopedEntries.filter(entry => !platformLooselyMatches(entry.platform, 'Atari Jaguar'));
    if (nonAtariJaguarEntries.length !== scopedEntries.length) {
      scopedEntries = nonAtariJaguarEntries;
      if (!scopedEntries.length) {
        return {
          game: null,
          matchStrategy: 'dewey_artwork_excluded_atari_jaguar_family_miss',
          matchedTitle: titleKey,
          score: 0,
        };
      }
    }
  }

  if (!preferredPlatforms.length && NON_PANASONIC_3DO_FAMILY_HINT_RE.test(String(text || ''))) {
    const nonPanasonic3doEntries = scopedEntries.filter(entry => !platformLooselyMatches(entry.platform, 'Panasonic 3DO'));
    if (nonPanasonic3doEntries.length !== scopedEntries.length) {
      scopedEntries = nonPanasonic3doEntries;
      if (!scopedEntries.length) {
        return {
          game: null,
          matchStrategy: 'dewey_artwork_excluded_3do_family_miss',
          matchedTitle: titleKey,
          score: 0,
        };
      }
    }
  }

  if (!preferredPlatforms.length && NON_TANDY_COCO_FAMILY_HINT_RE.test(String(text || ''))) {
    const nonTandyCocoEntries = scopedEntries.filter(entry => !platformLooselyMatches(entry.platform, 'Tandy TRS-80 Color Computer'));
    if (nonTandyCocoEntries.length !== scopedEntries.length) {
      scopedEntries = nonTandyCocoEntries;
      if (!scopedEntries.length) {
        return {
          game: null,
          matchStrategy: 'dewey_artwork_excluded_tandy_coco_family_miss',
          matchedTitle: titleKey,
          score: 0,
        };
      }
    }
  }

  if (!preferredPlatforms.length && NON_MICROSOFT_XBOX_360_FAMILY_HINT_RE.test(String(text || ''))) {
    const nonMicrosoftXbox360Entries = scopedEntries.filter(entry => !platformLooselyMatches(entry.platform, 'Microsoft Xbox 360'));
    if (nonMicrosoftXbox360Entries.length !== scopedEntries.length) {
      scopedEntries = nonMicrosoftXbox360Entries;
      if (!scopedEntries.length) {
        return {
          game: null,
          matchStrategy: 'dewey_artwork_excluded_xbox360_family_miss',
          matchedTitle: titleKey,
          score: 0,
        };
      }
    }
  }

  if (!preferredPlatforms.length && NON_MICROSOFT_XBOX_FAMILY_HINT_RE.test(String(text || ''))) {
    const nonMicrosoftXboxEntries = scopedEntries.filter(entry => !platformLooselyMatches(entry.platform, 'Microsoft Xbox'));
    if (nonMicrosoftXboxEntries.length !== scopedEntries.length) {
      scopedEntries = nonMicrosoftXboxEntries;
      if (!scopedEntries.length) {
        return {
          game: null,
          matchStrategy: 'dewey_artwork_excluded_xbox_family_miss',
          matchedTitle: titleKey,
          score: 0,
        };
      }
    }
  }

  if (!preferredPlatforms.length && NON_COLECOVISION_FAMILY_HINT_RE.test(String(text || ''))) {
    const nonColecoVisionEntries = scopedEntries.filter(entry => !platformLooselyMatches(entry.platform, 'ColecoVision'));
    if (nonColecoVisionEntries.length !== scopedEntries.length) {
      scopedEntries = nonColecoVisionEntries;
      if (!scopedEntries.length) {
        return {
          game: null,
          matchStrategy: 'dewey_artwork_excluded_colecovision_family_miss',
          matchedTitle: titleKey,
          score: 0,
        };
      }
    }
  }

  if (!preferredPlatforms.length && NON_MATTEL_INTELLIVISION_FAMILY_HINT_RE.test(String(text || ''))) {
    const nonMattelIntellivisionEntries = scopedEntries.filter(entry => !platformLooselyMatches(entry.platform, 'Mattel Intellivision'));
    if (nonMattelIntellivisionEntries.length !== scopedEntries.length) {
      scopedEntries = nonMattelIntellivisionEntries;
      if (!scopedEntries.length) {
        return {
          game: null,
          matchStrategy: 'dewey_artwork_excluded_intellivision_family_miss',
          matchedTitle: titleKey,
          score: 0,
        };
      }
    }
  }

  if (!preferredPlatforms.length && NON_WONDERSWAN_FAMILY_HINT_RE.test(String(text || ''))) {
    const nonWonderSwanEntries = scopedEntries.filter(entry => !platformLooselyMatches(entry.platform, 'WonderSwan'));
    if (nonWonderSwanEntries.length !== scopedEntries.length) {
      scopedEntries = nonWonderSwanEntries;
      if (!scopedEntries.length) {
        return {
          game: null,
          matchStrategy: 'dewey_artwork_excluded_wonderswan_family_miss',
          matchedTitle: titleKey,
          score: 0,
        };
      }
    }
  }

  if (!preferredPlatforms.length && NON_WONDERSWAN_COLOR_FAMILY_HINT_RE.test(String(text || ''))) {
    const nonWonderSwanColorEntries = scopedEntries.filter(entry => !platformLooselyMatches(entry.platform, 'WonderSwan Color'));
    if (nonWonderSwanColorEntries.length !== scopedEntries.length) {
      scopedEntries = nonWonderSwanColorEntries;
      if (!scopedEntries.length) {
        return {
          game: null,
          matchStrategy: 'dewey_artwork_excluded_wonderswan_color_family_miss',
          matchedTitle: titleKey,
          score: 0,
        };
      }
    }
  }

  if (!preferredPlatforms.length && NON_N64_NINTENDO_FAMILY_HINT_RE.test(String(text || ''))) {
    const nonNintendo64Entries = scopedEntries.filter(entry => !platformLooselyMatches(entry.platform, 'Nintendo 64'));
    if (nonNintendo64Entries.length !== scopedEntries.length) {
      scopedEntries = nonNintendo64Entries;
      if (!scopedEntries.length) {
        return {
          game: null,
          matchStrategy: 'dewey_artwork_excluded_n64_family_miss',
          matchedTitle: titleKey,
          score: 0,
        };
      }
    }
  }

  if (!preferredPlatforms.length && NON_NINTENDO_DS_FAMILY_HINT_RE.test(String(text || ''))) {
    const nonNintendoDsEntries = scopedEntries.filter(entry => !platformLooselyMatches(entry.platform, 'Nintendo DS'));
    if (nonNintendoDsEntries.length !== scopedEntries.length) {
      scopedEntries = nonNintendoDsEntries;
      if (!scopedEntries.length) {
        return {
          game: null,
          matchStrategy: 'dewey_artwork_excluded_ds_family_miss',
          matchedTitle: titleKey,
          score: 0,
        };
      }
    }
  }

  if (!preferredPlatforms.length && NON_NINTENDO_SWITCH_FAMILY_HINT_RE.test(String(text || ''))) {
    const nonNintendoSwitchEntries = scopedEntries.filter(entry => !platformLooselyMatches(entry.platform, 'Nintendo Switch'));
    if (nonNintendoSwitchEntries.length !== scopedEntries.length) {
      scopedEntries = nonNintendoSwitchEntries;
      if (!scopedEntries.length) {
        return {
          game: null,
          matchStrategy: 'dewey_artwork_excluded_switch_family_miss',
          matchedTitle: titleKey,
          score: 0,
        };
      }
    }
  }

  if (!preferredPlatforms.length && NON_NINTENDO_WII_FAMILY_HINT_RE.test(String(text || ''))) {
    const nonNintendoWiiEntries = scopedEntries.filter(entry => !platformLooselyMatches(entry.platform, 'Nintendo Wii'));
    if (nonNintendoWiiEntries.length !== scopedEntries.length) {
      scopedEntries = nonNintendoWiiEntries;
      if (!scopedEntries.length) {
        return {
          game: null,
          matchStrategy: 'dewey_artwork_excluded_wii_family_miss',
          matchedTitle: titleKey,
          score: 0,
        };
      }
    }
  }

  if (!preferredPlatforms.length && NON_NINTENDO_WIIWARE_FAMILY_HINT_RE.test(String(text || ''))) {
    const nonNintendoWiiWareEntries = scopedEntries.filter(entry => !platformLooselyMatches(entry.platform, 'Nintendo WiiWare'));
    if (nonNintendoWiiWareEntries.length !== scopedEntries.length) {
      scopedEntries = nonNintendoWiiWareEntries;
      if (!scopedEntries.length) {
        return {
          game: null,
          matchStrategy: 'dewey_artwork_excluded_wiiware_family_miss',
          matchedTitle: titleKey,
          score: 0,
        };
      }
    }
  }

  if (!preferredPlatforms.length && NON_NINTENDO_WII_U_WARE_FAMILY_HINT_RE.test(String(text || ''))) {
    const nonNintendoWiiUWareEntries = scopedEntries.filter(entry => !platformLooselyMatches(entry.platform, 'Nintendo Wii U Ware'));
    if (nonNintendoWiiUWareEntries.length !== scopedEntries.length) {
      scopedEntries = nonNintendoWiiUWareEntries;
      if (!scopedEntries.length) {
        return {
          game: null,
          matchStrategy: 'dewey_artwork_excluded_wii_u_ware_family_miss',
          matchedTitle: titleKey,
          score: 0,
        };
      }
    }
  }

  if (!preferredPlatforms.length && NON_NINTENDO_WII_U_VC_FAMILY_HINT_RE.test(String(text || ''))) {
    const nonNintendoWiiUVcEntries = scopedEntries.filter(entry => !platformLooselyMatches(entry.platform, 'Nintendo Wii U VC'));
    if (nonNintendoWiiUVcEntries.length !== scopedEntries.length) {
      scopedEntries = nonNintendoWiiUVcEntries;
      if (!scopedEntries.length) {
        return {
          match: null,
          strategy: 'dewey_artwork_excluded_wii_u_vc_family_miss',
          rejected: true,
          reason: 'platform_family_mismatch',
        };
      }
    }
  }

  if (!preferredPlatforms.length && NON_NINTENDO_GBC_FAMILY_HINT_RE.test(String(text || ''))) {
    const nonNintendoGameBoyColorEntries = scopedEntries.filter(entry => !platformLooselyMatches(entry.platform, 'Nintendo Game Boy Color'));
    if (nonNintendoGameBoyColorEntries.length !== scopedEntries.length) {
      scopedEntries = nonNintendoGameBoyColorEntries;
      if (!scopedEntries.length) {
        return {
          game: null,
          matchStrategy: 'dewey_artwork_excluded_gbc_family_miss',
          matchedTitle: titleKey,
          score: 0,
        };
      }
    }
  }

  if (!preferredPlatforms.length) {
    const contexts = new Set(scopedEntries.map(entry => platformContextForGame({ platform: entry.platform })));
    const platforms = new Set(scopedEntries.map(entry => normalizeKey(entry.platform)).filter(Boolean));
    if (contexts.size > 1 || platforms.size > 1) {
      return {
        game: null,
        needsClarification: true,
        requestedTitle: titleKey,
        // WHY(DEWEY-C64-CONTRACT-02): computer archives can have several media
        // files per title; clarification should list unique title/platform pairs.
        candidates: uniqueDeweyArtworkCandidates(scopedEntries).slice(0, 8),
        matchStrategy: 'dewey_artwork_platform_ambiguous',
        score: 0.8,
      };
    }
  }

  const entry = selectBestDeweyArtworkEntry(scopedEntries, text, titleKey);
  if (!entry) return { game: null, matchStrategy: 'dewey_artwork_no_media', score: 0 };
  const runtimePlatform = preferredPlatforms.find(platform => platformLooselyMatches(entry.platform, platform)) || '';

  return {
    game: buildMediaOnlyGame(entry, { runtimePlatform }),
    matchStrategy: 'dewey_artwork_media_only',
    matchedTitle: titleKey,
    mediaOnlyArchiveMatch: true,
    playableMetadata: false,
    score: 0.9,
  };
}

// ── Media Resolution ───────────────────────────────────────────────────────

/**
 * Build a LaunchBox image URL for the static server.
 * The gateway serves images at /api/launchbox/image/{platform}/{imageType}/{filename}
 */
function buildImageUrl(platform, imageType, filename) {
  const segments = [platform, imageType, filename].map(encodeURIComponent).join('/');
  return `/api/launchbox/image/${segments}`;
}

function buildVideoUrl(platform, filename) {
  const segments = [platform, filename].map(encodeURIComponent).join('/');
  return `/api/launchbox/video/${segments}`;
}

function buildManualUrl(platform, filename) {
  const segments = [platform, filename].map(encodeURIComponent).join('/');
  return `/api/launchbox/manual/${segments}`;
}

/**
 * Try to find an image file for a given game title and image type folder.
 * Checks deterministic paths ({Title}-01.png, etc.) first,
 * then falls back to a directory scan if needed.
 *
 * Also checks region subdirs (North America/, World/, etc.)
 */

// ponytail(DEWEY-CABINET-01): simplified version of findImageFile for arbitrary directories.
// Used to check Dewey artwork folder as a fallback when LaunchBox images are absent.
// Searches top-level dir and one level of subfolders (region dirs like World, North America).
function findImageFileInDir(dir, title) {
  if (!dir || !fs.existsSync(dir)) return null;
  const imageExtensions = new Set(IMAGE_SUFFIXES.map(s => path.extname(s).toLowerCase()));
  const normalized = title.toLowerCase().replace(/[^a-z0-9]/g, '');

  const scoreFile = (filename) => {
    const base = path.basename(filename, path.extname(filename)).toLowerCase().replace(/[^a-z0-9]/g, '');
    if (base.startsWith(normalized)) return 0;
    if (base.includes(normalized)) return 1;
    return 99;
  };

  const searchDir = (searchPath) => {
    if (!fs.existsSync(searchPath)) return [];
    try {
      return fs.readdirSync(searchPath)
        .filter(f => imageExtensions.has(path.extname(f).toLowerCase()))
        .map(f => ({ f: path.join(searchPath, f), score: scoreFile(f) }))
        .filter(x => x.score < 99);
    } catch { return []; }
  };

  try {
    // Gather results from top-level dir + all immediate subfolders (region dirs)
    const allCandidates = [...searchDir(dir)];
    for (const entry of fs.readdirSync(dir, { withFileTypes: true })) {
      if (entry.isDirectory()) {
        allCandidates.push(...searchDir(path.join(dir, entry.name)));
      }
    }
    allCandidates.sort((a, b) => a.score - b.score);
    return allCandidates.length > 0 ? allCandidates[0].f : null;
  } catch {
    return null;
  }
}


function findImageFile(platform, imageTypeFolder, title) {
  const paths = getLaunchboxPaths();
  if (!paths) return null;
  const typeDir = path.join(paths.imagesRoot, platform, imageTypeFolder);
  const imageExtensions = new Set(IMAGE_SUFFIXES.map(suffix => path.extname(suffix).toLowerCase()));

  // Search locations: top-level dir + any region subdirectories
  const searchDirs = [typeDir];
  try {
    if (fs.existsSync(typeDir)) {
      const entries = fs.readdirSync(typeDir, { withFileTypes: true });
      for (const entry of entries.filter(item => item.isDirectory()).sort((a, b) => a.name.localeCompare(b.name))) {
        searchDirs.push(path.join(typeDir, entry.name));
      }
    }
  } catch (error) {
    console.debug('[LaunchBox Index] Image directory scan failed:', error.message);
  }

  // Directory hits are ranked after normalizing LaunchBox punctuation, indexes, and region suffixes.
  const candidates = new Map();
  const addCandidate = (dir, filename, rankOverride = null) => {
    const extension = path.extname(filename).toLowerCase();
    if (!imageExtensions.has(extension)) return;

    const matchInfo = buildImageMatchInfo(filename, title, rankOverride);
    if (!matchInfo) return;

    const fullPath = path.join(dir, filename);
    const subPath = dir === typeDir ? '' : path.basename(dir);
    const existing = candidates.get(fullPath);
    const next = {
      ...matchInfo,
      dir,
      filename,
      subPath,
      subPathKey: subPath.toLowerCase(),
    };
    if (!existing || next.rank < existing.rank) {
      candidates.set(fullPath, next);
    }
  };

  for (const dir of searchDirs) {
    if (!fs.existsSync(dir)) continue;

    // Strategy 1: Deterministic path — try known suffixes
    for (const suffix of IMAGE_SUFFIXES) {
      const candidate = path.join(dir, `${title}${suffix}`);
      if (fs.existsSync(candidate)) {
        addCandidate(dir, `${title}${suffix}`, 0);
      }
    }

    // Strategy 2: Directory scan fallback - compare LaunchBox-normalized stems.
    try {
      const files = fs.readdirSync(dir, { withFileTypes: true })
        .filter(entry => entry.isFile())
        .map(entry => entry.name)
        .sort((a, b) => a.localeCompare(b));
      for (const file of files) {
        addCandidate(dir, file);
      }
    } catch (error) {
      console.debug('[LaunchBox Index] Image file scan failed:', error.message);
    }
  }

  const selected = Array.from(candidates.values())
    // WHY: LaunchBox sanitizes punctuation and appends region/index suffixes; sorting prevents readdir-order roulette.
    .sort((a, b) =>
      a.rank - b.rank ||
      a.variantKey.localeCompare(b.variantKey) ||
      a.filenameKey.localeCompare(b.filenameKey) ||
      a.subPathKey.localeCompare(b.subPathKey)
    )[0];

  if (!selected) return null;

  return selected.subPath
    ? buildImageUrl(platform, imageTypeFolder, `${selected.subPath}/${selected.filename}`)
    : buildImageUrl(platform, imageTypeFolder, selected.filename);
}

function indexedImageFileExists(entry = {}) {
  const relativePath = normalizePathSlashes(entry.relative_path || '');
  if (!relativePath) return false;

  const candidates = [];
  if (path.isAbsolute(relativePath)) {
    candidates.push(relativePath);
  } else {
    // ponytail(DEWEY-CABINET-01): dewey_artwork relative_path is relative to DEWEY_ART_ROOT.
    // Use getDeweyArtworkRoot() which already probes the correct W-drive location.
    if (entry.source_tree === 'dewey_artwork') {
      const artRoot = getDeweyArtworkRoot();
      if (artRoot) candidates.push(path.join(artRoot, relativePath));
    }
    const paths = getLaunchboxPaths();
    if (paths?.launchboxRoot) {
      candidates.push(path.join(path.dirname(paths.launchboxRoot), relativePath));
    }
  }

  return candidates.some(candidate => {
    try {
      return fs.existsSync(candidate);
    } catch {
      return false;
    }
  });
}


function findIndexedImages(game, imageTypeFolder) {
  ensureDeweyImageIndexFresh();

  const titleKey = normalizeGameTitleForMediaLookup(game?.title);
  const platformKey = normalizeKey(game?.platform);
  if (!titleKey || !imageTypeFolder) return [];

  const imageTypeKey = normalizeKey(imageTypeFolder);
  const bucketKey = `${platformKey}::${titleKey}::${imageTypeKey}`;
  const exactMatches = deweyImageIndex.get(bucketKey) || [];
  const seenKeys = new Set(exactMatches.map(entry => `${entry.relative_path}::${entry.image_type_key}`));
  const loosePlatformMatches = [];
  const titleKeys = new Set([
    titleKey,
    normalizeCompactKey(titleKey),
    ...getTitleAliases(game?.title),
  ].filter(Boolean));

  for (const candidateTitleKey of titleKeys) {
    const titleEntries = deweyMediaTitleIndex.get(candidateTitleKey) || [];
    for (const entry of titleEntries) {
      const entryKey = `${entry.relative_path}::${entry.image_type_key}`;
      if (seenKeys.has(entryKey)) continue;
      if (normalizeKey(entry.image_type_key || entry.image_type) !== imageTypeKey) continue;
      if (!platformLooselyMatches(entry.platform, game?.platform)) continue;

      // WHY(DEWEY-CABINET-01): LaunchBox playable metadata uses "Arcade MAME",
      // while the cabinet artwork catalog may use the equivalent "Arcade" platform.
      // Exact cabinet asks must consult that local artwork before falling back to box art.
      seenKeys.add(entryKey);
      loosePlatformMatches.push(entry);
    }
  }

  const matches = [...exactMatches, ...loosePlatformMatches];
  if (!matches.length) return [];

  const existingCandidates = matches.filter(entry => indexedImageFileExists(entry));
  if (!existingCandidates.length) {
    if (!staleIndexedImageBucketsLogged.has(bucketKey)) {
      staleIndexedImageBucketsLogged.add(bucketKey);
      console.warn(`[LaunchBox Index] Dewey image index stale for ${bucketKey}; falling through to live probe`);
    }
    return [];
  }

  const hasExactIndexedCandidate = existingCandidates.some(entry =>
    normalizeKey(entry.source_title_key || entry.title_key) === titleKey ||
    normalizeMediaBaseName(entry.filename || '') === titleKey
  );
  if (!hasExactIndexedCandidate && findImageFile(game.platform, imageTypeFolder, game.title)) {
    // WHY(DEWEY-ARTWORK-01): an alias index hit for a base title must not stop
    // the live probe from finding exact sequel media such as Super Mario Bros. 2.
    return [];
  }

  return existingCandidates
    .sort((left, right) =>
      Number(normalizeKey(left.source_title_key || left.title_key) !== titleKey) -
        Number(normalizeKey(right.source_title_key || right.title_key) !== titleKey) ||
      // WHY(DEWEY-ARTWORK-01): alias buckets let "Super Mario Bros." support
      // sequel searches, but exact sequel media must outrank a base-title alias.
      mediaSourcePriority(left) - mediaSourcePriority(right) ||
      mediaRegionPriority(left) - mediaRegionPriority(right) ||
      String(left.filename || '').localeCompare(String(right.filename || ''))
    )
    .map(entry => ({
      ...entry,
      url: buildIndexedMediaUrl(entry),
    }))
    .filter(entry => entry.url);
}

function findIndexedVideos(game) {
  const videoSnapEntries = findIndexedImages(game, 'Video - Snap');
  const genericVideoEntries = findIndexedImages(game, 'Video');
  const entries = [...videoSnapEntries, ...genericVideoEntries]
    .filter(entry => (entry.media_kind || '').toLowerCase() === 'video' || /\.mp4$/i.test(entry.filename || entry.url || ''));

  return entries.map(entry => ({
    url: entry.url,
    thumbnail: '',
    source: 'local',
    sourceTree: entry.source_tree || '',
    source_tree: entry.source_tree || '',
    sourceLabel: mediaSourceLabel(entry.source_tree || ''),
    type: 'Gameplay Video',
    folder: entry.image_type || 'Video - Snap',
    platform: entry.platform || game.platform,
    kind: 'video',
    manifestHit: true,
    selectedVideoFilename: entry.filename || '',
  }));
}

function findVideoFile(platform, title, game = {}) {
  if (!platform || !title) return null;
  ensureVideoManifestBuilt();

  const romAlias = getRomAliasFromPath(game.applicationPath || game.romPath || '');
  const aliases = new Set([
    normalizeKey(title),
    normalizeMediaBaseName(title),
    normalizeCompactKey(title),
    // WHY(DEWEY-ARCADE-BOARD-02): arcade-board videos are often named for ROM ids
    // such as crzytaxi.mp4 instead of the display title "Crazy Taxi".
    romAlias,
    ...getTitleAliases(title),
  ].filter(Boolean));

  for (const alias of aliases) {
    const candidates = videoManifest.get(titleKey(platform, alias)) || [];
    const selected = selectBestVideoCandidate(candidates, platform);
    if (selected) {
      return {
        ...selected,
        manifestHit: true,
        selectedVideoFilename: selected.filename,
      };
    }
  }

  return null;
}

function inferRequestedMedia(query = '') {
  const raw = String(query || '').toLowerCase();
  if (!raw) return null;
  const rawWithoutPlatformCd = raw
    .replace(TURBOGRAFX_CD_PLATFORM_PHRASE_RE, ' ')
    .replace(SEGA_CD_PLATFORM_PHRASE_RE, ' ')
    .replace(N64DD_PLATFORM_PHRASE_RE, ' ');
  const rawWithoutDiscTitleWords = rawWithoutPlatformCd
    // WHY(DEWEY-N64DD-CONTRACT-01): "RandnetDD Disk" is the 64DD title, not
    // a request for absent disc media unless the user also says disc/disk art.
    .replace(RANDNETDD_DISK_TITLE_RE, ' ');
  const rawWithoutPlatformAliases = stripPreferredPlatformAliasesForTitleQuery(query) || raw;
  if (VIDEO_SNAP_RE.test(raw)) return { kind: 'video' };
  if (TITLE_SCREEN_RE.test(raw)) return { kind: 'image', folder: 'Screenshot - Game Title' };
  if (CONSOLE_PHOTO_RE.test(rawWithoutPlatformAliases) && VISUAL_INTENT_RE.test(raw)) {
    // WHY(DEWEY-MASTER-SYSTEM-CONTRACT-01): platform names like "Master System"
    // are not hardware-photo requests when a title/media card is being resolved.
    return { kind: 'image', folder: 'Console Photo' };
  }
  if (GAMEPLAY_SCREENSHOT_RE.test(raw)) return { kind: 'image', folder: 'Screenshot - Gameplay' };
  if (CONTROL_PANEL_RE.test(raw)) return { kind: 'image', folder: 'Arcade - Control Panel' };
  if (CABINET_RE.test(raw)) return { kind: 'image', folder: 'Arcade - Cabinet' };
  if (MARQUEE_RE.test(raw)) return { kind: 'image', folder: 'Arcade - Marquee' };
  if (CONTROLLER_RE.test(raw)) return { kind: 'image', folder: 'Controller' };
  if (ACCESSORIES_RE.test(raw)) return { kind: 'image', folder: 'Accessories' };
  if (CONTROLS_RE.test(raw)) return { kind: 'image', folder: 'Arcade - Controls Information' };
  if (FANART_BOX_RE.test(raw)) return { kind: 'image', folder: 'Fanart - Box - Front' };
  if (FANART_CART_RE.test(raw)) return { kind: 'image', folder: 'Fanart - Cart - Front' };
  if (FANART_DISC_RE.test(raw)) return { kind: 'image', folder: 'Fanart - Disc' };
  if (BOX_BACK_RE.test(raw)) return { kind: 'image', folder: 'Box - Back' };
  if (BOX_3D_RE.test(raw)) return { kind: 'image', folder: 'Box - 3D' };
  if (BOX_SPINE_RE.test(raw)) return { kind: 'image', folder: 'Box - Spine' };
  if (BOX_FULL_RE.test(raw)) return { kind: 'image', folder: 'Box - Full' };
  if (CART_3D_RE.test(raw)) return { kind: 'image', folder: 'Cart - 3D' };
  if (CART_BACK_RE.test(raw)) return { kind: 'image', folder: 'Cart - Back' };
  if (CART_RE.test(raw)) return { kind: 'image', folder: 'Cart - Front' };
  if (DISC_RE.test(rawWithoutDiscTitleWords) || CD_DISC_MEDIA_RE.test(rawWithoutDiscTitleWords)) return { kind: 'image', folder: 'Disc' };
  if (BOX_ART_RE.test(raw)) return { kind: 'image', folder: 'Box - Front' };
  if (LOGO_RE.test(raw)) return { kind: 'image', folder: 'Clear Logo' };
  if (FANART_RE.test(raw)) return { kind: 'image', folder: 'Fanart - Background' };
  if (FLYER_RE.test(raw)) return { kind: 'image', folder: 'Advertisement Flyer - Front' };
  if (/\barcade\b/i.test(raw) && VISUAL_INTENT_RE.test(raw) && !EXPLICIT_GAMEPLAY_VISUAL_RE.test(raw)) {
    // WHY(DEWEY-STARWARS-01): "need to see the vector Star Wars arcade" is a hardware/archive ask,
    // not a gameplay screenshot ask unless the user names gameplay or screenshots.
    return { kind: 'image', folder: 'Arcade - Cabinet' };
  }
  if (VIDEO_INTENT_RE.test(raw)) return { kind: 'video' };
  if (GAMEPLAY_VIDEO_INTENT_RE.test(raw) && !STILL_IMAGE_INTENT_RE.test(raw)) return { kind: 'video' };
  if (VISUAL_OVERVIEW_RE.test(raw) && !EXPLICIT_GAMEPLAY_VISUAL_RE.test(raw)) {
    return { kind: 'image-set', folders: DEFAULT_VISUAL_OVERVIEW_FOLDERS, defaultOverview: true };
  }
  if (VISUAL_INTENT_RE.test(raw)) return { kind: 'image-set', folders: DEFAULT_VISUAL_OVERVIEW_FOLDERS, defaultOverview: true };
  return null;
}

function collectImagesByFolders(images = [], folders = []) {
  const results = [];
  const seenUrls = new Set();
  for (const folder of folders) {
    const asset = images.find(candidate => candidate?.folder === folder && !seenUrls.has(candidate.url));
    if (!asset) continue;
    seenUrls.add(asset.url);
    results.push(asset);
  }
  for (const folder of folders) {
    for (const asset of images) {
      if (!asset || asset.folder !== folder || seenUrls.has(asset.url)) continue;
      seenUrls.add(asset.url);
      results.push(asset);
    }
  }
  return results;
}

function gameIdentityKey(game = {}) {
  return [
    normalizeKey(game.databaseId),
    normalizeKey(game.platform),
    normalizeKey(game.title),
    normalizeKey(game.applicationPath || game.romPath),
  ].filter(Boolean).join('::');
}

function getRelatedTitleCandidates(game = {}) {
  const keys = new Set([
    normalizeKey(game.title),
    normalizeCompactKey(game.title),
    ...getTitleAliases(game.title),
  ].filter(Boolean));
  const seen = new Set();
  const candidates = [];

  for (const key of keys) {
    const titlePool = titleCandidates.get(key) || [];
    for (const candidate of titlePool) {
      const identity = gameIdentityKey(candidate);
      if (!identity || seen.has(identity) || identity === gameIdentityKey(game)) continue;
      seen.add(identity);
      candidates.push(candidate);
    }
  }

  return candidates.sort((left, right) => getPlatformPriority(right.platform) - getPlatformPriority(left.platform));
}

function selectCrossPlatformMediaFallback(game = {}, requested = null) {
  const candidates = getRelatedTitleCandidates(game);
  for (const candidate of candidates) {
    const images = resolveGameMedia(candidate);
    if (!images.length) continue;

    const requestedImages = requested?.kind === 'image' && requested.folder
      ? images.filter(asset => asset.folder === requested.folder)
      : requested?.kind === 'image-set' && requested.folders?.length
      ? collectImagesByFolders(images, requested.folders)
      : [];
    const selectedImages = requestedImages.length ? requestedImages : images;
    const requestedMediaFound = requested?.defaultOverview
      ? selectedImages.length > 0
      : requestedImages.length > 0;

    return {
      game: candidate,
      primaryMedia: selectedImages[0] || null,
      images: selectedImages,
      localAlternates: images,
      requestedMediaFound,
    };
  }

  return null;
}

function selectMissingRequestedImageFallback(selectedImage = null, images = [], video = null) {
  if (selectedImage) return selectedImage;
  // WHY(DEWEY-WIRE-03c): a missing cabinet folder should still yield a truthful local video card for corrected media asks.
  return images.length === 0 && video ? video : null;
}

/**
 * Resolve all available media for a GameRecord.
 * Returns array of { url, type, source } objects.
 */
export function resolveGameMedia(game) {
  if (!game || !game.platform || !game.title) return [];

  const results = [];

  for (const imageType of IMAGE_TYPES) {
    const indexedImages = findIndexedImages(game, imageType.folder);
    if (indexedImages.length > 0) {
      for (const entry of indexedImages) {
        results.push({
          url: entry.url,
          thumbnail: entry.url,
          source: 'local',
          sourceTree: entry.source_tree || '',
          source_tree: entry.source_tree || '',
          sourceLabel: mediaSourceLabel(entry.source_tree || ''),
          type: imageType.label,
          folder: imageType.folder,
          platform: entry.platform || game.platform,
          kind: 'image',
        });
      }
      continue;
    }

    // Pre-flight skip: if XML says the image is missing, don't bother looking
    if (imageType.missingFlag && game[imageType.missingFlag]) continue;

    const url = findImageFile(game.platform, imageType.folder, game.title);
    // ponytail: Arcade MAME artwork is often stored under the 'Arcade' platform folder in LaunchBox.
    // Fallback: if nothing found for Arcade MAME, try the plain 'Arcade' folder before giving up.
    const fallbackPlatform = !url && game.platform === 'Arcade MAME' ? 'Arcade' : null;
    const launchboxUrl = url || (fallbackPlatform ? findImageFile(fallbackPlatform, imageType.folder, game.title) : null);
    // ponytail(DEWEY-CABINET-01): LaunchBox Arcade - Cabinet folders are empty; Dewey artwork has 2,896 photos.
    // Third fallback: check Dewey artwork sibling folder before giving up entirely.
    // upgrade path: bulk-download cabinet images via LaunchBox to eliminate this fallback.
    const deweyArtRoot = !launchboxUrl ? getDeweyArtworkRoot() : null;
    const deweyPlatform = (game.platform === 'Arcade MAME' || game.platform === 'Arcade') ? 'Arcade' : game.platform;
    const deweyFilePath = !launchboxUrl && deweyArtRoot
      ? findImageFileInDir(path.join(deweyArtRoot, deweyPlatform, imageType.folder), game.title)
      : null;
    const resolvedUrl = launchboxUrl || deweyFilePath;
    if (resolvedUrl) {
      const isDewey = !launchboxUrl && Boolean(deweyFilePath);
      const deweyUrl = isDewey
        ? '/api/dewey/artwork/' + deweyPlatform + '/' + encodeURIComponent(imageType.folder) + '/' + encodeURIComponent(path.basename(deweyFilePath))
        : null;
      results.push({
        url: isDewey ? deweyUrl : resolvedUrl,
        thumbnail: isDewey ? deweyUrl : resolvedUrl,
        source: isDewey ? 'dewey_artwork' : 'local',
        sourceTree: isDewey ? 'dewey_artwork' : 'launchbox_images',
        source_tree: isDewey ? 'dewey_artwork' : 'launchbox_images',
        sourceLabel: isDewey ? 'Dewey Archive' : mediaSourceLabel('launchbox_images'),
        type: imageType.label,
        folder: imageType.folder,
        platform: game.platform,
        kind: 'image',
      });
    }
  }

  return results;
}

export function resolveGameVideo(game) {
  if (!game || !game.platform || !game.title) return null;

  // WHY(DEWEY-MEDIA-TRUTH-03): the displayed clip must match the resolved
  // game/platform when a native LaunchBox video exists; broad archive index
  // entries can contain same-title clips from other platforms.
  const match = findVideoFile(game.platform, game.title, game);
  if (!match?.url) {
    return findIndexedVideos(game)[0] || null;
  }

  return {
    url: match.url,
    thumbnail: '',
    source: 'local',
    sourceTree: 'launchbox_videos',
    source_tree: 'launchbox_videos',
    sourceLabel: mediaSourceLabel('launchbox_videos'),
    type: 'Gameplay Video',
    folder: 'LaunchBox Video Snap',
    platform: match.platform || game.platform,
    kind: 'video',
    manifestHit: true,
    selectedVideoFilename: match.selectedVideoFilename || match.filename || '',
  };
}

export function resolveGameManual(game) {
  if (!game || !game.platform || !game.title) return null;
  ensureManualManifestBuilt();
  if (manualManifestStats.status === 'missing_root') return null;

  const romAlias = getRomAliasFromPath(game.applicationPath || game.romPath || '');
  const aliases = new Set([
    normalizeKey(game.title),
    normalizeMediaBaseName(game.title),
    normalizeManualBaseName(game.title),
    normalizeCompactKey(game.title),
    romAlias,
    ...getTitleAliases(game.title),
  ].filter(Boolean));

  for (const alias of aliases) {
    const candidates = manualManifest.get(titleKey(game.platform, alias)) || [];
    const selected = selectBestManualCandidate(candidates, game.platform);
    if (selected?.url) {
      return {
        url: selected.url,
        thumbnail: '',
        source: 'local',
        sourceTree: 'launchbox_manuals',
        source_tree: 'launchbox_manuals',
        sourceLabel: mediaSourceLabel('launchbox_manuals'),
        type: 'Manual',
        folder: 'Manual',
        platform: selected.platform || game.platform,
        kind: 'manual',
        manifestHit: true,
        selectedManualFilename: selected.filename || '',
      };
    }
  }

  return null;
}

function manualStatusFromManifest(manual = null) {
  if (manual?.url) return 'found';
  if (manualManifestStats.status === 'missing_root') return 'manuals_root_missing';
  return 'missing';
}

function videoStatusFromManifest(video = null) {
  if (video?.url) return 'found';
  if (videoManifestStats.status === 'missing_root') return 'videos_root_missing';
  return 'missing';
}

function uniqueMediaKey(asset = null) {
  if (!asset?.url) return '';
  return `${asset.kind || 'image'}:${asset.url}`;
}

function consoleContextMediaFoldersForGame(game = {}) {
  const readyArchiveContract = readyArchivePlatformContractForValue(game?.platform || '');
  if (readyArchiveContract) {
    // WHY(DEWEY-READY-ARCHIVE-BATCH-01): every ready shelf has its own media
    // shape; context cards should not ask for absent manuals/discs/screens.
    return readyArchiveContract.mediaOrder;
  }
  if (normalizeKey(game?.platform) === 'sony playstation 2') {
    // WHY(DEWEY-PS2-KB-01): PS2 local video/manual coverage is sparse, while
    // disc art is broad; surface disc evidence immediately after the box face.
    return PS2_CONTEXT_MEDIA_FOLDERS;
  }
  if (normalizeKey(game?.platform) === 'sony playstation 3') {
    // WHY(DEWEY-PS3-KB-01): PS3 general-answer cards come from Dewey artwork;
    // disc art is useful support but should follow the gameplay snap.
    return PS3_CONTEXT_MEDIA_FOLDERS;
  }
  if (normalizeKey(game?.platform) === 'commodore 64') {
    // WHY(DEWEY-C64-KB-01): C64 archive media is box/logo/title-screen/video;
    // there are no local manuals or discs to put in the library-card sequence.
    return C64_CONTEXT_MEDIA_FOLDERS;
  }
  if (normalizeKey(game?.platform) === 'commodore amiga cd32') {
    // WHY(DEWEY-AMIGA-CD32-CONTRACT-01): CD32 archive coverage includes title
    // screens, but no local manuals/discs to place in the support sequence.
    return AMIGA_CD32_CONTEXT_MEDIA_FOLDERS;
  }
  if (normalizeKey(game?.platform) === 'commodore amiga') {
    // WHY(DEWEY-AMIGA-CONTRACT-01): base Amiga archive has box/video/logo,
    // with no title-screen/manual/disc coverage to treat as expected context.
    return AMIGA_CONTEXT_MEDIA_FOLDERS;
  }
  if (normalizeKey(game?.platform) === 'microsoft msdos') {
    // WHY(DEWEY-MSDOS-CONTRACT-01): MS-DOS archive coverage is video/logo
    // only; boxes, screenshots, manuals, and discs are not expected gaps.
    return MSDOS_CONTEXT_MEDIA_FOLDERS;
  }
  if (normalizeKey(game?.platform) === 'dos box') {
    // WHY(DEWEY-DOSBOX-CONTRACT-01): DOS Box archive coverage is video/logo
    // only; boxes, screenshots, manuals, and discs are not expected gaps.
    return DOSBOX_CONTEXT_MEDIA_FOLDERS;
  }
  if (normalizeKey(game?.platform) === 'openbor') {
    // WHY(DEWEY-OPENBOR-CONTRACT-01): OpenBOR archive coverage is video/logo
    // only; boxes, screenshots, manuals, and discs are not expected gaps.
    return OPENBOR_CONTEXT_MEDIA_FOLDERS;
  }
  if (normalizeKey(game?.platform) === 'atari st') {
    // WHY(DEWEY-ATARI-ST-CONTRACT-01): Atari ST archive coverage is mostly
    // logos/screenshots with sparse boxes/videos, and no manual/disc contract.
    return ATARI_ST_CONTEXT_MEDIA_FOLDERS;
  }
  if (normalizeKey(game?.platform) === 'apple ii') {
    // WHY(DEWEY-APPLE2-CONTRACT-01): Apple II archive coverage is box/logo
    // only; missing videos, screenshots, manuals, and discs are not gaps.
    return APPLE_II_CONTEXT_MEDIA_FOLDERS;
  }
  if (normalizeKey(game?.platform) === 'sinclair zx spectrum') {
    // WHY(DEWEY-ZX-SPECTRUM-CONTRACT-01): Spectrum archive cards use box,
    // title/gameplay stills, and logos; videos are inserted separately.
    return ZX_SPECTRUM_CONTEXT_MEDIA_FOLDERS;
  }
  if (normalizeKey(game?.platform) === 'amstrad cpc') {
    // WHY(DEWEY-AMSTRAD-CPC-CONTRACT-01): CPC archive coverage is box/video/logo
    // only; title screens, screenshots, manuals, and discs are not expected gaps.
    return AMSTRAD_CPC_CONTEXT_MEDIA_FOLDERS;
  }
  if (normalizeKey(game?.platform) === 'sharp x68000') {
    // WHY(DEWEY-SHARP-X68000-CONTRACT-01): X68000 archive coverage is
    // video/box/title/logo, with no manual/disc/screenshot gap contract.
    return SHARP_X68000_CONTEXT_MEDIA_FOLDERS;
  }
  if (normalizeKey(game?.platform) === 'microsoft windows 3x') {
    // WHY(DEWEY-WINDOWS3X-CONTRACT-01): Windows 3.x archive coverage is
    // logo-only; boxes/videos/screens/manuals/discs are not expected gaps.
    return WINDOWS3X_CONTEXT_MEDIA_FOLDERS;
  }
  if (normalizeKey(game?.platform) === 'microsoft msx') {
    // WHY(DEWEY-MSX-CONTRACT-01): MSX archive coverage is video/box/logo only;
    // title screens, gameplay stills, manuals, and discs are not expected gaps.
    return MSX_CONTEXT_MEDIA_FOLDERS;
  }
  if (normalizeKey(game?.platform) === 'microsoft msx2') {
    // WHY(DEWEY-MSX2-CONTRACT-01): MSX2 archive coverage is video/logo only;
    // boxes, screenshots, manuals, and discs are not expected gaps.
    return MSX2_CONTEXT_MEDIA_FOLDERS;
  }
  if (normalizeKey(game?.platform) === 'microsoft msx2 plus') {
    // WHY(DEWEY-MSX2PLUS-CONTRACT-01): MSX2+ archive coverage is video/box/logo
    // only; title screens, gameplay stills, manuals, and discs are not gaps.
    return MSX2_PLUS_CONTEXT_MEDIA_FOLDERS;
  }
  if (normalizeKey(game?.platform) === 'nec turbografxcd') {
    // WHY(DEWEY-TURBOGRAFX-CD-CONTRACT-01): TG-CD archive cards use box,
    // video, title screen, disc, then logo; manuals are not part of this shelf.
    return TURBOGRAFX_CD_CONTEXT_MEDIA_FOLDERS;
  }
  if (normalizeKey(game?.platform) === 'sega cd') {
    // WHY(DEWEY-SEGA-CD-CONTRACT-01): Sega CD archive cards use box, video,
    // title screen, sparse disc art, then logo; manuals are not part of this shelf.
    return SEGA_CD_CONTEXT_MEDIA_FOLDERS;
  }
  if (normalizeKey(game?.platform) === 'sega saturn') {
    // WHY(DEWEY-SATURN-CONTRACT-01): Saturn archive cards use box, video,
    // title screen, then logo; hardware/support art is not per-title fallback.
    return SEGA_SATURN_CONTEXT_MEDIA_FOLDERS;
  }
  if (normalizeKey(game?.platform) === 'atari jaguar') {
    // WHY(DEWEY-JAGUAR-CONTRACT-01): Jaguar archive cards use box, video,
    // title screen, then logo; cart/support art is explicit-request media.
    return ATARI_JAGUAR_CONTEXT_MEDIA_FOLDERS;
  }
  if (normalizeKey(game?.platform) === 'panasonic 3do') {
    // WHY(DEWEY-3DO-CONTRACT-01): 3DO archive cards use box, video, then
    // logo; console/controller photos are support art, not per-title fallback.
    return PANASONIC_3DO_CONTEXT_MEDIA_FOLDERS;
  }
  if (normalizeKey(game?.platform) === 'tandy trs80 color computer') {
    // WHY(DEWEY-TANDY-COCO-CONTRACT-01): CoCo cards use sparse video/title/
    // logo evidence; missing boxes/manuals/discs are not expected gaps.
    return TANDY_COCO_CONTEXT_MEDIA_FOLDERS;
  }
  if (normalizeKey(game?.platform) === 'microsoft xbox') {
    // WHY(DEWEY-XBOX-CONTRACT-01): Xbox archive cards use box, video, title
    // screen, then logo; console/controller art is support-only.
    return MICROSOFT_XBOX_CONTEXT_MEDIA_FOLDERS;
  }
  if (normalizeKey(game?.platform) === 'microsoft xbox 360') {
    // WHY(DEWEY-XBOX360-CONTRACT-01): Xbox 360 archive cards have no video
    // snaps; use box, title screen, disc, then logo.
    return MICROSOFT_XBOX_360_CONTEXT_MEDIA_FOLDERS;
  }
  if (normalizeKey(game?.platform) === 'sega master system') {
    // WHY(DEWEY-MASTER-SYSTEM-CONTRACT-01): Master System cards use box,
    // video, title screen, then logo; console/controller images are support art.
    return MASTER_SYSTEM_CONTEXT_MEDIA_FOLDERS;
  }
  if (normalizeKey(game?.platform) === 'sega game gear') {
    // WHY(DEWEY-GAME-GEAR-CONTRACT-01): Game Gear cards use box, video, then
    // logo; console photos are support art and title screens are not expected.
    return GAME_GEAR_CONTEXT_MEDIA_FOLDERS;
  }
  if (normalizeKey(game?.platform) === 'colecovision') {
    // WHY(DEWEY-COLECOVISION-CONTRACT-01): ColecoVision cards use box, video,
    // title screen, and logo; cart/marquee are explicit-request support media.
    return COLECOVISION_CONTEXT_MEDIA_FOLDERS;
  }
  if (normalizeKey(game?.platform) === 'mattel intellivision') {
    // WHY(DEWEY-INTELLIVISION-CONTRACT-01): Intellivision cards use box,
    // video, and logo only; console/controller images are support art.
    return MATTEL_INTELLIVISION_CONTEXT_MEDIA_FOLDERS;
  }
  if (normalizeKey(game?.platform) === 'wonderswan') {
    // WHY(DEWEY-WONDERSWAN-CONTRACT-01): WonderSwan cards use box, video,
    // title screen, and logo; cart/marquee are explicit-request support media.
    return WONDERSWAN_CONTEXT_MEDIA_FOLDERS;
  }
  if (normalizeKey(game?.platform) === 'wonderswan color') {
    // WHY(DEWEY-WONDERSWAN-COLOR-CONTRACT-01): Color cards use box, video,
    // title screen, and logo; cart/marquee are explicit-request support media.
    return WONDERSWAN_COLOR_CONTEXT_MEDIA_FOLDERS;
  }
  if (normalizeKey(game?.platform) === 'nintendo 64') {
    // WHY(DEWEY-N64-CONTRACT-01): base N64 cards use box, video, title screen,
    // and logo; cart/marquee/support art are explicit-request media.
    return N64_CONTEXT_MEDIA_FOLDERS;
  }
  if (normalizeKey(game?.platform) === 'nintendo ds') {
    // WHY(DEWEY-DS-CONTRACT-01): DS cards use box, video, title screen, and
    // logo as the broad evidence sequence; cart/marquee/support art is explicit.
    return NINTENDO_DS_CONTEXT_MEDIA_FOLDERS;
  }
  if (normalizeKey(game?.platform) === 'nintendo switch') {
    // WHY(DEWEY-SWITCH-CONTRACT-01): Switch cards use box, title screen,
    // gameplay still, cart art, then logo; fanart/support art is explicit.
    return NINTENDO_SWITCH_CONTEXT_MEDIA_FOLDERS;
  }
  if (normalizeKey(game?.platform) === 'nintendo wii') {
    // WHY(DEWEY-WII-CONTRACT-01): Wii cards use box, video, title screen,
    // sparse disc art, and logo; Wii U/WiiWare are separate contracts.
    return NINTENDO_WII_CONTEXT_MEDIA_FOLDERS;
  }
  if (normalizeKey(game?.platform) === 'nintendo wiiware') {
    // WHY(DEWEY-WIIWARE-CONTRACT-01): WiiWare has box/video/logo coverage
    // only; title screens, discs, and manuals are not expected gaps.
    return NINTENDO_WIIWARE_CONTEXT_MEDIA_FOLDERS;
  }
  if (normalizeKey(game?.platform) === 'nintendo wii u ware') {
    // WHY(DEWEY-WII-U-WARE-CONTRACT-01): Wii U Ware is logo-only; the
    // Empty_Genre_List fanart background is support noise, not title media.
    return NINTENDO_WII_U_WARE_CONTEXT_MEDIA_FOLDERS;
  }
  if (normalizeKey(game?.platform) === 'nintendo wii u vc') {
    // WHY(DEWEY-WII-U-VC-CONTRACT-01): Wii U VC has video/logo coverage only;
    // missing boxes, title screens, and support art are intentional non-gaps.
    return NINTENDO_WII_U_VC_CONTEXT_MEDIA_FOLDERS;
  }
  if (normalizeKey(game?.platform) === 'nintendo game boy color') {
    // WHY(DEWEY-GBC-CONTRACT-01): GBC cards use box, video, title screen, and
    // logo as broad evidence; cart/gameplay/support art is explicit media.
    return GAME_BOY_COLOR_CONTEXT_MEDIA_FOLDERS;
  }
  if (normalizeKey(game?.platform) === 'nintendo 64 dd') {
    // WHY(DEWEY-N64DD-CONTRACT-01): 64DD cards use box, video, and logo only;
    // title screens/carts/discs/manuals are absent from this archive shelf.
    return N64DD_CONTEXT_MEDIA_FOLDERS;
  }
  return CONSOLE_CONTEXT_MEDIA_FOLDERS;
}

function orderedConsoleImages(images = [], game = {}) {
  const selected = [];
  const seen = new Set();
  for (const folder of consoleContextMediaFoldersForGame(game)) {
    for (const asset of images) {
      if (!asset?.url || asset.folder !== folder) continue;
      const key = uniqueMediaKey(asset);
      if (!key || seen.has(key)) continue;
      seen.add(key);
      selected.push(asset);
      break;
    }
  }
  return selected;
}

function addContextMedia(contextMedia = [], seen = new Set(), asset = null) {
  const key = uniqueMediaKey(asset);
  if (!key || seen.has(key)) return;
  seen.add(key);
  contextMedia.push(asset);
}

export function buildConsoleMediaBundle(game, query = '', options = {}) {
  if (!game || platformContextForGame(game) === 'arcade') {
    return {
      contextMedia: [],
      manuals: [],
      primaryManual: null,
      manualStatus: 'missing',
      videoStatus: 'missing',
    };
  }

  const images = Array.isArray(options.images) ? options.images : resolveGameMedia(game);
  const video = options.video === undefined ? resolveGameVideo(game) : options.video;
  const manual = resolveGameManual(game);
  const orderedImages = orderedConsoleImages(images, game);
  const poster = orderedImages.find(asset => asset.folder === 'Screenshot - Gameplay') ||
    orderedImages[0] ||
    images.find(asset => asset?.kind === 'image') ||
    null;
  const contextMedia = [];
  const seen = new Set();
  const platformKey = normalizeKey(game.platform);

  if (platformKey === 'microsoft msdos' || platformKey === 'dos box' || platformKey === 'openbor') {
    // WHY(DEWEY-RUNTIME-VIDEO-LOGO-01): these runtime archive shelves have
    // video/logo coverage here; broad cards should lead with motion, then logo.
    if (video?.url) {
      addContextMedia(contextMedia, seen, {
        ...video,
        thumbnail: video.thumbnail || poster?.url || '',
        poster: video.poster || poster?.url || '',
      });
    }
    for (const image of orderedImages) addContextMedia(contextMedia, seen, image);

    return {
      contextMedia,
      manuals: [],
      primaryManual: null,
      manualStatus: 'missing',
      videoStatus: videoStatusFromManifest(video),
    };
  }

  if (platformKey === 'microsoft windows 3x') {
    for (const image of orderedImages) addContextMedia(contextMedia, seen, image);

    return {
      contextMedia,
      manuals: [],
      primaryManual: null,
      manualStatus: 'missing',
      videoStatus: videoStatusFromManifest(video),
    };
  }

  if (platformKey === 'microsoft msx') {
    if (video?.url) {
      addContextMedia(contextMedia, seen, {
        ...video,
        thumbnail: video.thumbnail || poster?.url || '',
        poster: video.poster || poster?.url || '',
      });
    }
    for (const image of orderedImages) addContextMedia(contextMedia, seen, image);

    return {
      contextMedia,
      manuals: [],
      primaryManual: null,
      manualStatus: 'missing',
      videoStatus: videoStatusFromManifest(video),
    };
  }

  if (platformKey === 'microsoft msx2') {
    if (video?.url) {
      addContextMedia(contextMedia, seen, {
        ...video,
        thumbnail: video.thumbnail || poster?.url || '',
        poster: video.poster || poster?.url || '',
      });
    }
    for (const image of orderedImages) addContextMedia(contextMedia, seen, image);

    return {
      contextMedia,
      manuals: [],
      primaryManual: null,
      manualStatus: 'missing',
      videoStatus: videoStatusFromManifest(video),
    };
  }

  if (platformKey === 'microsoft msx2 plus') {
    if (video?.url) {
      addContextMedia(contextMedia, seen, {
        ...video,
        thumbnail: video.thumbnail || poster?.url || '',
        poster: video.poster || poster?.url || '',
      });
    }
    for (const image of orderedImages) addContextMedia(contextMedia, seen, image);

    return {
      contextMedia,
      manuals: [],
      primaryManual: null,
      manualStatus: 'missing',
      videoStatus: videoStatusFromManifest(video),
    };
  }

  if (platformKey === 'nec turbografxcd' || platformKey === 'sega cd') {
    addContextMedia(contextMedia, seen, orderedImages.find(asset => asset.folder === 'Box - Front') || orderedImages[0] || null);
    if (video?.url) {
      addContextMedia(contextMedia, seen, {
        ...video,
        thumbnail: video.thumbnail || poster?.url || '',
        poster: video.poster || poster?.url || '',
      });
    }
    for (const image of orderedImages) addContextMedia(contextMedia, seen, image);

    return {
      contextMedia,
      manuals: [],
      primaryManual: null,
      manualStatus: 'missing',
      videoStatus: videoStatusFromManifest(video),
    };
  }

  if (platformKey === 'tandy trs80 color computer') {
    if (video?.url) {
      addContextMedia(contextMedia, seen, {
        ...video,
        thumbnail: video.thumbnail || poster?.url || '',
        poster: video.poster || poster?.url || '',
      });
    }
    for (const image of orderedImages) addContextMedia(contextMedia, seen, image);

    return {
      contextMedia,
      manuals: [],
      primaryManual: null,
      manualStatus: 'missing',
      videoStatus: videoStatusFromManifest(video),
    };
  }

  if (platformKey === 'sega saturn' || platformKey === 'atari jaguar' || platformKey === 'panasonic 3do' || platformKey === 'microsoft xbox' || platformKey === 'microsoft xbox 360' || platformKey === 'sega master system') {
    addContextMedia(contextMedia, seen, orderedImages.find(asset => asset.folder === 'Box - Front') || orderedImages[0] || null);
    if (video?.url) {
      addContextMedia(contextMedia, seen, {
        ...video,
        thumbnail: video.thumbnail || poster?.url || '',
        poster: video.poster || poster?.url || '',
      });
    }
    for (const image of orderedImages) addContextMedia(contextMedia, seen, image);

    return {
      contextMedia,
      manuals: [],
      primaryManual: null,
      manualStatus: 'missing',
      videoStatus: videoStatusFromManifest(video),
    };
  }

  if (platformKey === 'colecovision' || platformKey === 'mattel intellivision') {
    addContextMedia(contextMedia, seen, orderedImages.find(asset => asset.folder === 'Box - Front') || orderedImages[0] || null);
    if (video?.url) {
      addContextMedia(contextMedia, seen, {
        ...video,
        thumbnail: video.thumbnail || poster?.url || '',
        poster: video.poster || poster?.url || '',
      });
    }
    for (const image of orderedImages) addContextMedia(contextMedia, seen, image);

    return {
      contextMedia,
      manuals: [],
      primaryManual: null,
      manualStatus: 'missing',
      videoStatus: videoStatusFromManifest(video),
    };
  }

  if (platformKey === 'nintendo wii u vc') {
    if (video?.url) {
      addContextMedia(contextMedia, seen, {
        ...video,
        thumbnail: video.thumbnail || poster?.url || '',
        poster: video.poster || poster?.url || '',
      });
    }
    for (const image of orderedImages) addContextMedia(contextMedia, seen, image);

    return {
      contextMedia,
      manuals: [],
      primaryManual: null,
      manualStatus: 'missing',
      videoStatus: videoStatusFromManifest(video),
    };
  }

  if (platformKey === 'sega game gear' || platformKey === 'wonderswan' || platformKey === 'wonderswan color' || platformKey === 'nintendo 64 dd' || platformKey === 'nintendo 64' || platformKey === 'nintendo ds' || platformKey === 'nintendo switch' || platformKey === 'nintendo wii' || platformKey === 'nintendo wiiware' || platformKey === 'nintendo wii u ware' || platformKey === 'nintendo wii u vc' || platformKey === 'nintendo game boy color') {
    addContextMedia(contextMedia, seen, orderedImages.find(asset => asset.folder === 'Box - Front') || orderedImages[0] || null);
    if (video?.url) {
      addContextMedia(contextMedia, seen, {
        ...video,
        thumbnail: video.thumbnail || poster?.url || '',
        poster: video.poster || poster?.url || '',
      });
    }
    for (const image of orderedImages) addContextMedia(contextMedia, seen, image);

    return {
      contextMedia,
      manuals: [],
      primaryManual: null,
      manualStatus: 'missing',
      videoStatus: videoStatusFromManifest(video),
    };
  }

  if (platformKey === 'atari st') {
    addContextMedia(contextMedia, seen,
      orderedImages.find(asset => asset.folder === 'Box - Front') ||
      orderedImages.find(asset => asset.folder === 'Screenshot - Gameplay') ||
      orderedImages[0] ||
      null
    );
    addContextMedia(contextMedia, seen, orderedImages.find(asset => asset.folder === 'Screenshot - Gameplay') || null);
    if (video?.url) {
      addContextMedia(contextMedia, seen, {
        ...video,
        thumbnail: video.thumbnail || poster?.url || '',
        poster: video.poster || poster?.url || '',
      });
    }
    for (const image of orderedImages) addContextMedia(contextMedia, seen, image);

    return {
      contextMedia,
      manuals: [],
      primaryManual: null,
      manualStatus: 'missing',
      videoStatus: videoStatusFromManifest(video),
    };
  }

  if (platformKey === 'sharp x68000') {
    if (video?.url) {
      addContextMedia(contextMedia, seen, {
        ...video,
        thumbnail: video.thumbnail || poster?.url || '',
        poster: video.poster || poster?.url || '',
      });
    }
    for (const image of orderedImages) addContextMedia(contextMedia, seen, image);

    return {
      contextMedia,
      manuals: [],
      primaryManual: null,
      manualStatus: 'missing',
      videoStatus: videoStatusFromManifest(video),
    };
  }

  addContextMedia(contextMedia, seen, orderedImages.find(asset => asset.folder === 'Box - Front') || orderedImages[0] || null);
  if (platformKey === 'sony playstation 2') {
    addContextMedia(contextMedia, seen, orderedImages.find(asset => asset.folder === 'Disc') || null);
  }
  if (video?.url) {
    addContextMedia(contextMedia, seen, {
      ...video,
      thumbnail: video.thumbnail || poster?.url || '',
      poster: video.poster || poster?.url || '',
    });
  }
  if (platformKey === 'sony playstation 3') {
    addContextMedia(contextMedia, seen, orderedImages.find(asset => asset.folder === 'Disc') || null);
  }
  if (manual?.url) addContextMedia(contextMedia, seen, manual);
  for (const image of orderedImages) addContextMedia(contextMedia, seen, image);

  return {
    contextMedia,
    manuals: manual?.url ? [manual] : [],
    primaryManual: manual?.url ? manual : null,
    manualStatus: manualStatusFromManifest(manual),
    videoStatus: videoStatusFromManifest(video),
  };
}

function preferredArcadeGalleryPoster(images = []) {
  return (
    images.find(asset => asset.folder === 'Screenshot - Gameplay') ||
    images.find(asset => asset.folder === 'Screenshot - Game Title') ||
    images.find(asset => asset.folder === 'Arcade - Cabinet') ||
    images.find(asset => asset.kind === 'image') ||
    null
  );
}

function arcadeGalleryGamePayload(game = {}) {
  return {
    title: game.title || '',
    platform: game.platform || '',
    developer: game.developer || '',
    publisher: game.publisher || '',
    genre: game.genre || '',
    releaseDate: game.releaseDate || '',
    year: game.year || (game.releaseDate ? String(game.releaseDate).slice(0, 4) : ''),
    notes: game.notes || '',
    series: game.series || '',
    maxPlayers: game.maxPlayers || '',
  };
}

function arcadeGalleryImageItem(game = {}, asset = {}, mediaType = {}) {
  return {
    url: asset.url,
    thumbnail: asset.thumbnail || asset.url,
    poster: asset.poster || asset.thumbnail || asset.url,
    source: asset.source || 'local',
    sourceTree: asset.sourceTree || asset.source_tree || '',
    source_tree: asset.source_tree || asset.sourceTree || '',
    sourceLabel: asset.sourceLabel || mediaSourceLabel(asset.sourceTree || asset.source_tree || ''),
    type: mediaType.label || asset.type || asset.folder || 'Image',
    folder: mediaType.folder || asset.folder || '',
    platform: asset.platform || game.platform || '',
    kind: 'image',
  };
}

function arcadeGalleryVideoItem(game = {}, video = {}, poster = null, mediaType = {}) {
  return {
    ...video,
    url: video.url,
    thumbnail: poster?.url || video.thumbnail || '',
    poster: poster?.url || video.poster || video.thumbnail || '',
    source: video.source || 'local',
    sourceTree: video.sourceTree || video.source_tree || 'launchbox_videos',
    source_tree: video.source_tree || video.sourceTree || 'launchbox_videos',
    sourceLabel: video.sourceLabel || mediaSourceLabel(video.sourceTree || video.source_tree || 'launchbox_videos'),
    type: mediaType.label || video.type || 'Gameplay Video',
    folder: video.folder || mediaType.folder || 'Video - Snap',
    platform: video.platform || game.platform || '',
    kind: 'video',
  };
}

function ensureArcadeGalleryIndexReady() {
  if (indexReady) return;

  throw new LaunchBoxIndexNotReadyError({
    ready: indexReady,
    source: indexSource,
    error: indexError,
  });
}

function genericArcadeGallerySubject(value = '') {
  const normalized = normalizeKey(value);
  if (!normalized) return false;
  if (GENERIC_ARCADE_GALLERY_SUBJECTS.has(normalized)) return true;

  const tokens = normalized.split(/\s+/).filter(Boolean);
  return tokens.length > 0 && tokens.every(token => GENERIC_ARCADE_GALLERY_SUBJECTS.has(token));
}

function extractGenericArcadeSubject(queryOrGame = '', subjectMatch = {}) {
  const candidates = [
    subjectMatch?.matchedTitle,
    subjectMatch?.originalRequestedTitle,
    subjectMatch?.game?.title,
    typeof queryOrGame === 'object' ? queryOrGame?.title : '',
  ];

  for (const candidate of candidates) {
    if (genericArcadeGallerySubject(candidate)) return normalizeKey(candidate);
  }

  if (typeof queryOrGame !== 'string') return '';
  const possibleSubject = normalizeKey(queryOrGame)
    .replace(/\b(show|me|the|tell|about|what|does|did|look|like|please|picture|pictures|image|images|photo|photos|video|gameplay|of|for)\b/g, ' ')
    .replace(/\s+/g, ' ')
    .trim();
  return genericArcadeGallerySubject(possibleSubject) ? possibleSubject : '';
}

function arcadeGalleryMatchType(subjectMatch = {}) {
  const strategy = String(subjectMatch?.matchStrategy || 'none');
  if (/fuzzy/.test(strategy)) return 'fuzzy_arcade_match';

  const gameTitle = normalizeKey(subjectMatch?.game?.title || '');
  const matchedTitle = normalizeKey(subjectMatch?.matchedTitle || subjectMatch?.originalRequestedTitle || '');
  if (matchedTitle && gameTitle && matchedTitle !== gameTitle) return 'alias';
  if (/alias/.test(strategy)) return 'alias';
  if (strategy === 'none') return 'none';
  return 'exact';
}

function arcadeTitleMentionRegex(title = '') {
  const tokens = String(title || '').toLowerCase().match(/[a-z0-9]+/g) || [];
  if (!tokens.length) return null;

  const escapedTokens = tokens.map(token => token.replace(/[.*+?^${}()|[\]\\]/g, '\\$&'));
  const phrase = escapedTokens.join('[\\s._:;\'"’`/+&-]+');
  // WHY(DEWEY-RELATED-01): post-narration cross-references must not turn
  // adjective phrases like "Asteroids-style" into a related cabinet card.
  return new RegExp(`(^|[^a-z0-9])(${phrase})(?=$|[^a-z0-9-])`, 'gi');
}

const RELATED_ARCADE_TITLE_SCAN_BLOCKLIST = new Set([
  // WHY(DEWEY-RELATED-03): Missile Command narration says "THE END" as
  // outcome text; matching the generic game title made a bogus related card.
  'the end',
]);

function scanCandidateOverlaps(candidate = {}, accepted = []) {
  return accepted.some(match =>
    candidate.start < match.end &&
    candidate.end > match.start
  );
}

export function scanTextForArcadeTitles(text = '', excludeTitle = '', limit = 2) {
  ensureArcadeGalleryIndexReady();

  const rawText = String(text || '');
  const normalizedText = normalizeKey(rawText);
  const requestedLimit = Number.parseInt(limit, 10);
  const maxMatches = Number.isFinite(requestedLimit) && requestedLimit > 0
    ? Math.min(requestedLimit, 2)
    : 2;
  if (!normalizedText || maxMatches <= 0) return [];

  const excludeKey = normalizeKey(excludeTitle);
  const candidatesByTitle = new Map();
  for (const pool of titleCandidates.values()) {
    for (const game of pool || []) {
      const title = String(game?.title || '').trim();
      const titleKey = normalizeKey(title);
      if (!title || titleKey.length < 4 || candidatesByTitle.has(titleKey)) continue;
      if (RELATED_ARCADE_TITLE_SCAN_BLOCKLIST.has(titleKey)) continue;
      if (titleKey === excludeKey) continue;
      if (platformContextForGame(game) !== 'arcade') continue;
      candidatesByTitle.set(titleKey, {
        title,
        titleKey,
        re: arcadeTitleMentionRegex(title),
      });
    }
  }

  const accepted = [];
  const seenTitles = new Set();
  const candidates = Array.from(candidatesByTitle.values())
    .filter(candidate => candidate.re)
    .sort((left, right) =>
      right.titleKey.length - left.titleKey.length ||
      left.title.localeCompare(right.title)
    );

  for (const candidate of candidates) {
    candidate.re.lastIndex = 0;
    let match = candidate.re.exec(rawText);
    while (match) {
      const start = match.index + String(match[1] || '').length;
      const matchedText = String(match[2] || '');
      const found = {
        title: candidate.title,
        titleKey: candidate.titleKey,
        start,
        end: start + matchedText.length,
      };

      if (!scanCandidateOverlaps(found, accepted) && !seenTitles.has(found.titleKey)) {
        accepted.push(found);
        seenTitles.add(found.titleKey);
        break;
      }

      match = candidate.re.exec(rawText);
    }
  }

  return accepted
    .sort((left, right) => left.start - right.start || right.titleKey.length - left.titleKey.length)
    .slice(0, maxMatches)
    .map(match => match.title);
}

function prioritizeArcadeGalleryPrimary(media = []) {
  if (!media.length || media[0]?.folder === 'Arcade - Cabinet') return media;

  // WHY(DEWEY-GALLERY-ORDER): without a cabinet image, the physical sign or gameplay screen is a better first card than a video shell.
  for (const fallbackFolder of ['Arcade - Marquee', 'Screenshot - Gameplay']) {
    const index = media.findIndex(asset => asset?.folder === fallbackFolder);
    if (index > 0) {
      return [
        media[index],
        ...media.slice(0, index),
        ...media.slice(index + 1),
      ];
    }
  }

  return media;
}

export function resolveAllArcadeMedia(queryOrGame = '') {
  ensureArcadeGalleryIndexReady();

  const subjectMatch = typeof queryOrGame === 'object' && queryOrGame?.title
    ? { game: queryOrGame, matchStrategy: 'provided_game' }
    : extractSubjectMatch(String(queryOrGame || ''));
  const game = subjectMatch?.game || null;
  const genericSubject = extractGenericArcadeSubject(queryOrGame, subjectMatch);

  if (genericSubject) {
    return {
      found: false,
      game: null,
      media: [],
      diagnostic: {
        reason: 'rejected_generic_subject',
        matchStrategy: subjectMatch?.matchStrategy || 'none',
        matchType: 'rejected_generic_subject',
        rejectedSubject: genericSubject,
      },
    };
  }

  if (!game || platformContextForGame(game) !== 'arcade') {
    return {
      found: false,
      game: null,
      media: [],
      diagnostic: {
        reason: game ? 'non_arcade_subject' : 'arcade_subject_miss',
        matchStrategy: subjectMatch?.matchStrategy || 'none',
        matchType: arcadeGalleryMatchType(subjectMatch),
      },
    };
  }

  const images = resolveGameMedia(game);
  const video = resolveGameVideo(game);
  const poster = preferredArcadeGalleryPoster(images);
  const media = [];
  const seenUrls = new Set();
  let videoConsumed = false;

  const addMedia = (asset = null) => {
    const url = asset?.url || '';
    if (!url || seenUrls.has(url)) return;
    seenUrls.add(url);
    media.push(asset);
  };

  for (const mediaType of ARCADE_GALLERY_MEDIA_TYPES) {
    if (mediaType.kind === 'video') {
      if (videoConsumed || !video?.url) continue;
      addMedia(arcadeGalleryVideoItem(game, video, poster, mediaType));
      videoConsumed = true;
      continue;
    }

    const asset = images.find(candidate => candidate?.folder === mediaType.folder);
    if (!asset?.url) continue;
    addMedia(arcadeGalleryImageItem(game, asset, mediaType));
  }

  const prioritizedMedia = prioritizeArcadeGalleryPrimary(media);

  if (!prioritizedMedia.length) {
    return {
      found: false,
      game: arcadeGalleryGamePayload(game),
      media: [],
      diagnostic: {
        reason: 'arcade_media_missing',
        matchStrategy: subjectMatch?.matchStrategy || 'none',
        matchType: arcadeGalleryMatchType(subjectMatch),
      },
    };
  }

  const imageItems = prioritizedMedia.filter(asset => asset.kind !== 'video');
  const videoItems = prioritizedMedia.filter(asset => asset.kind === 'video');
  return {
    found: true,
    game: arcadeGalleryGamePayload(game),
    media: prioritizedMedia,
    images: imageItems,
    videos: videoItems,
    primaryMedia: prioritizedMedia[0],
    primaryImage: imageItems[0] || null,
    primaryVideo: videoItems[0] || null,
    diagnostic: {
      reason: 'arcade_media_gallery',
      matchStrategy: subjectMatch?.matchStrategy || 'none',
      matchType: arcadeGalleryMatchType(subjectMatch),
      media_count: prioritizedMedia.length,
      image_count: imageItems.length,
      video_count: videoItems.length,
    },
  };
}

export function resolvePreferredMedia(game, query = '', options = {}) {
  const exactOnly = Boolean(options.exactOnly);
  const preferredPlatforms = getPreferredPlatformsFromQuery(query);
  let resolvedGame = game;
  for (const platform of preferredPlatforms) {
    const preferredTitles = platformTitleIndex.get(normalizeKey(platform));
    const preferredGame = platformTitleEntryGame(preferredTitles?.get(normalizeKey(game?.title)));
    if (preferredGame) {
      resolvedGame = preferredGame;
      break;
    }
  }

  const images = resolveGameMedia(resolvedGame);
  const isResolvedContractConsoleGame = isConsoleContractPlatform(resolvedGame?.platform);
  const resolvedPlatformKey = normalizeKey(resolvedGame?.platform);
  const isMsdosArchiveGame = resolvedPlatformKey === 'microsoft msdos';
  const isDosBoxArchiveGame = resolvedPlatformKey === 'dos box';
  const isWiiUVcArchiveGame = resolvedPlatformKey === 'nintendo wii u vc';
  const isTandyCocoArchiveGame = resolvedPlatformKey === 'tandy trs80 color computer';
  const contractConsoleBoxFrontImage = isResolvedContractConsoleGame
    ? images.find(asset => asset?.kind === 'image' && asset.folder === 'Box - Front') || null
    : null;
  let video = resolveGameVideo(resolvedGame);
  let matchedPreferredVideo = preferredPlatforms.length === 0 ||
    (video && preferredPlatforms.some(platform => platformLooselyMatches(video.platform, platform)));
  if (preferredPlatforms.length > 0) {
    if (!matchedPreferredVideo) {
      for (const platform of preferredPlatforms) {
        const preferredVideo = findVideoFile(platform, resolvedGame?.title || game?.title);
        if (preferredVideo?.url) {
          video = {
            url: preferredVideo.url,
            thumbnail: '',
            source: 'local',
            sourceTree: preferredVideo.sourceTree || 'launchbox_videos',
            source_tree: preferredVideo.source_tree || preferredVideo.sourceTree || 'launchbox_videos',
            sourceLabel: preferredVideo.sourceLabel || mediaSourceLabel(preferredVideo.sourceTree || 'launchbox_videos'),
            type: 'Gameplay Video',
            folder: preferredVideo.folder || 'LaunchBox Video Snap',
            platform: preferredVideo.platform || platform,
            kind: 'video',
            manifestHit: true,
            selectedVideoFilename: preferredVideo.selectedVideoFilename || preferredVideo.filename || '',
          };
          matchedPreferredVideo = true;
          break;
        }
      }
    }
    if (!matchedPreferredVideo) {
      video = null;
    }
  }
  const requested = inferRequestedMedia(query);

  const preferredPoster =
    images.find(asset =>
      asset.folder === 'Screenshot - Gameplay' &&
      (preferredPlatforms.length === 0 || preferredPlatforms.some(platform => platformLooselyMatches(asset.platform, platform)))
    ) ||
    images.find(asset => asset.folder === 'Screenshot - Gameplay') ||
    images.find(asset => asset.folder === 'Screenshot - Game Title') ||
    images.find(asset => asset.folder === 'Box - Front') ||
    images[0] ||
    null;

  if (requested?.kind === 'image' && requested.folder) {
    const requestedImages = images.filter(asset => asset.folder === requested.folder);
    const image = requestedImages[0] || null;
    const localFallbackMedia = exactOnly ? image : selectMissingRequestedImageFallback(image, images, video);
    const fallback = !exactOnly && !image && images.length === 0
      ? selectCrossPlatformMediaFallback(resolvedGame, requested)
      : null;
    if (fallback?.primaryMedia) {
      return {
        resolvedGame: fallback.game,
        originalResolvedGame: resolvedGame,
        primaryMedia: fallback.primaryMedia,
        images: fallback.images,
        localAlternates: fallback.localAlternates,
        video,
        requestedMediaFound: fallback.requestedMediaFound,
        requestedMediaType: requested.folder,
        crossPlatformAlternateUsed: true,
        diagnostics: {
          manifestHit: Boolean(video?.manifestHit),
          selectedVideoFilename: video?.selectedVideoFilename || '',
        },
      };
    }
    return {
      resolvedGame,
      primaryMedia: localFallbackMedia,
      images: requestedImages,
      localAlternates: exactOnly ? [] : images,
      video,
      requestedMediaFound: requestedImages.length > 0,
      requestedMediaType: requested.folder,
      crossPlatformAlternateUsed: false,
      diagnostics: {
        manifestHit: Boolean(video?.manifestHit),
        selectedVideoFilename: video?.selectedVideoFilename || '',
      },
    };
  }

  if (requested?.kind === 'image-set' && requested.folders?.length) {
    const requestedImages = collectImagesByFolders(images, requested.folders);
    const image = requestedImages[0] || null;
    const localFallbackMedia = exactOnly ? image : selectMissingRequestedImageFallback(image, images, video);
    const selectedImages = requestedImages.length
      ? requestedImages
      : (requested.defaultOverview && !exactOnly ? images : requestedImages);
    const defaultOverviewFound = Boolean(requested.defaultOverview && (selectedImages.length > 0 || localFallbackMedia));
    const fallback = !exactOnly && !image && images.length === 0
      ? selectCrossPlatformMediaFallback(resolvedGame, requested)
      : null;
    if (fallback?.primaryMedia) {
      return {
        resolvedGame: fallback.game,
        originalResolvedGame: resolvedGame,
        primaryMedia: fallback.primaryMedia,
        images: fallback.images,
        localAlternates: fallback.localAlternates,
        video,
        requestedMediaFound: fallback.requestedMediaFound,
        requestedMediaType: requested.defaultOverview ? 'visual overview' : requested.folders.join(', '),
        crossPlatformAlternateUsed: true,
        diagnostics: {
          manifestHit: Boolean(video?.manifestHit),
          selectedVideoFilename: video?.selectedVideoFilename || '',
        },
      };
    }
    return {
      resolvedGame,
      // WHY(DEWEY-CONSOLE-CONTRACT-06): ordinary contracted-console visual
      // overview turns should look like library cards first; video-only shelves lead with snaps.
      primaryMedia: requested.defaultOverview && (isMsdosArchiveGame || isDosBoxArchiveGame || isWiiUVcArchiveGame || isTandyCocoArchiveGame) && video
        // WHY(DEWEY-DOSBOX-CONTRACT-01): video-led archive shelves have no
        // reliable box-front broad card; show motion first and keep stills as context.
        ? { ...video, thumbnail: preferredPoster?.url || '', poster: preferredPoster?.url || '' }
        : (requested.defaultOverview && contractConsoleBoxFrontImage ? contractConsoleBoxFrontImage : localFallbackMedia),
      images: selectedImages,
      localAlternates: exactOnly ? [] : images,
      video,
      // WHY(DEWEY-MEDIA-TRUTH-04): broad "show me/pictures" asks are default visual
      // preference, not an exact screenshot/cabinet request that should create a false miss.
      requestedMediaFound: requested.defaultOverview ? defaultOverviewFound : requestedImages.length > 0,
      requestedMediaType: requested.defaultOverview ? 'visual overview' : requested.folders.join(', '),
      crossPlatformAlternateUsed: false,
      diagnostics: {
        manifestHit: Boolean(video?.manifestHit),
        selectedVideoFilename: video?.selectedVideoFilename || '',
      },
    };
  }

  if (requested?.kind === 'video' && video) {
    return {
      resolvedGame,
      primaryMedia: {
        ...video,
        thumbnail: preferredPoster?.url || '',
        poster: preferredPoster?.url || '',
      },
      images,
      localAlternates: images,
      video,
      requestedMediaFound: true,
      requestedMediaType: 'Gameplay Video',
      crossPlatformAlternateUsed: false,
      diagnostics: {
        manifestHit: true,
        selectedVideoFilename: video.selectedVideoFilename || '',
      },
    };
  }

  if (requested?.kind === 'video') {
    return {
      resolvedGame,
      primaryMedia: exactOnly ? null : preferredPoster,
      images: exactOnly ? [] : (preferredPoster ? [preferredPoster] : images),
      localAlternates: exactOnly ? [] : images,
      video,
      // WHY(DEWEY-MEDIA-TRUTH-01): a still screenshot is a useful fallback, not proof that a video snap exists.
      requestedMediaFound: false,
      requestedMediaType: 'Gameplay Video',
      crossPlatformAlternateUsed: false,
      diagnostics: {
        manifestHit: false,
        selectedVideoFilename: '',
      },
    };
  }

  return {
    resolvedGame,
    primaryMedia:
      ((isMsdosArchiveGame || isDosBoxArchiveGame || isWiiUVcArchiveGame || isTandyCocoArchiveGame) && video ? { ...video, thumbnail: preferredPoster?.url || '', poster: preferredPoster?.url || '' } : null) ||
      contractConsoleBoxFrontImage ||
      ((preferredPlatforms.length > 0 && !video && preferredPoster) ?
        preferredPoster :
        (images[0] || (video ? { ...video, thumbnail: preferredPoster?.url || '', poster: preferredPoster?.url || '' } : null))),
    images,
    localAlternates: images,
    video,
    requestedMediaFound: images.length > 0 || Boolean(video),
    requestedMediaType: requested?.folder || '',
    crossPlatformAlternateUsed: false,
    diagnostics: {
      manifestHit: Boolean(video?.manifestHit),
      selectedVideoFilename: video?.selectedVideoFilename || '',
    },
  };
}

export function resolveHardwareMediaQuery(query = '') {
  const entity = matchHardwareEntity(query);
  if (!entity) return null;

  const mediaTitles = entity.mediaTitles?.length ? entity.mediaTitles : [entity.title];
  let best = null;

  for (const mediaTitle of mediaTitles) {
    const syntheticMediaGame = {
      title: mediaTitle,
      platform: entity.platform,
      developer: entity.developer,
      publisher: entity.publisher,
      genre: 'Arcade hardware',
      releaseDate: '',
      notes: entity.notes,
      series: entity.title,
      maxPlayers: '',
    };
    const media = resolvePreferredMedia(syntheticMediaGame, `${query} ${mediaTitle}`);
    if (!best || media.images.length > best.images.length || (!best.primaryMedia && media.primaryMedia)) {
      best = media;
    }
    if (media.images.length > 0) break;
  }

  return {
    entity,
    game: {
      title: entity.title,
      platform: entity.platform,
      developer: entity.developer,
      publisher: entity.publisher,
      genre: 'Arcade hardware',
      releaseDate: '',
      notes: entity.notes,
      series: entity.title,
      maxPlayers: '',
    },
    primaryMedia: best?.primaryMedia || best?.images?.[0] || null,
    images: best?.images || [],
    video: best?.video || null,
    diagnostics: best?.diagnostics || {
      manifestHit: Boolean(best?.video?.manifestHit),
      selectedVideoFilename: best?.video?.selectedVideoFilename || '',
    },
  };
}

/**
 * Get index stats for health checks.
 */
export function getIndexStats() {
  return {
    ready: indexReady,
    source: indexSource,
    error: indexError,
    backendSnapshot: backendSnapshotMeta,
    knowledgeCatalog: deweyKnowledgeStats,
    totalEntries: gameIndex.size,
    platforms: platformStats,
    videoManifest: videoManifestStats,
    manualManifest: manualManifestStats,
  };
}
