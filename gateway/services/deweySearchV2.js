import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';
import { isConsoleContractPlatform } from './deweyPlatformContracts.js';
import {
  READY_ARCHIVE_PLATFORM_ALIAS_ENTRIES,
  READY_ARCHIVE_PLATFORM_KEY_SET,
  canonicalReadyArchivePlatform,
  cleanupReadyArchiveTitle,
  normalizeReadyArchiveText,
  readyArchiveMediaPriority,
} from '../../shared/deweyReadyArchivePlatforms.js';

const __filename = fileURLToPath(import.meta.url);
const __dirname = path.dirname(__filename);
const GATEWAY_ROOT = path.resolve(__dirname, '..');
const PROJECT_ROOT = path.resolve(GATEWAY_ROOT, '..');

const DEFAULT_SOURCE_PATH = path.join(GATEWAY_ROOT, 'data', 'dewey_art_index.json');
const DEFAULT_CACHE_PATH = path.join(PROJECT_ROOT, '.aa', 'cache', 'dewey-search-v2.sqlite');
const SCHEMA_VERSION = 'dewey-search-v2.4';
const AUTO_ACCEPT_SCORE = 0.95;
const BORDERLINE_SCORE = 0.75;
const MAX_CANDIDATES = 20;

const LIBRARY_ROOTS = [
  'Dewey Images Artwork for Arcade Assistant General Questions/',
  'LaunchBox/Images/',
  'LaunchBox/Videos/',
];

const MEDIA_TYPE_DISPLAY = new Map([
  ['arcade cabinet', 'Arcade - Cabinet'],
  ['cabinet', 'Arcade - Cabinet'],
  ['console photo', 'Console Photo'],
  ['box front', 'Box - Front'],
  ['box', 'Box - Front'],
  ['screenshot gameplay', 'Screenshot - Gameplay'],
  ['gameplay', 'Screenshot - Gameplay'],
  ['screenshot game title', 'Screenshot - Game Title'],
  ['title screen', 'Screenshot - Game Title'],
  ['clear logo', 'Clear Logo'],
  ['cart front', 'Cart Front'],
  ['cartridge', 'Cart Front'],
  ['cart', 'Cart Front'],
  ['arcade marquee', 'Arcade - Marquee'],
  ['marquee', 'Arcade - Marquee'],
  ['fanart background', 'Fanart - Background'],
  ['advertisement flyer front', 'Advertisement Flyer - Front'],
]);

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

const VISUAL_OVERVIEW_PRIORITY = new Map([
  ['arcade cabinet', 0],
  ['cabinet', 0],
  ['console photo', 1],
  ['box front', 2],
  ['box', 2],
  ['screenshot gameplay', 3],
  ['gameplay', 3],
  ['screenshot game title', 4],
  ['title screen', 4],
  ['clear logo', 5],
  ['cart front', 6],
  ['cartridge', 6],
  ['cart', 6],
  ['arcade marquee', 7],
  ['marquee', 7],
  ['fanart background', 6],
  ['advertisement flyer front', 8],
]);

const ICONIC_TITLE_ALIASES = new Map([
  ['mario', { title: 'Super Mario Bros.', titleKey: 'super mario bros', platform: 'Nintendo Entertainment System' }],
  ['pac man', { title: 'Pac-Man', titleKey: 'pac man', alternateTitleKeys: ['pacman'], platform: 'Arcade' }],
  ['pacman', { title: 'Pac-Man', titleKey: 'pac man', alternateTitleKeys: ['pacman'], platform: 'Arcade' }],
  ['zelda', { title: 'The Legend of Zelda', titleKey: 'the legend of zelda', platform: 'Nintendo Entertainment System' }],
]);

const KNOWN_AND_TITLE_KEYS = new Set([
  // WHY(DEWEY-WONDERSWAN-CONTRACT-01): "&" normalizes to "and"; this is one
  // WonderSwan title, not a multi-title request for Rockman plus Forte.
  'rockman and forte',
  // WHY(DEWEY-INTELLIVISION-CONTRACT-01): D&D/Dungeons & Dragons are title
  // initials here, not two requested subjects split by "and".
  'advanced d and d treasure of tarmin',
  'advanced dungeons and dragons treasure of tarmin',
]);

const PLATFORM_ALIASES = [
  // WHY(DEWEY-READY-ARCHIVE-BATCH-01): ready archive-only shelves all use the
  // same strict alias contract; keep them out of per-platform copy/paste.
  ...READY_ARCHIVE_PLATFORM_ALIAS_ENTRIES,
  { platform: 'Sega Genesis', aliases: ['sega genesis', 'genesis', 'mega drive', 'megadrive', 'sega mega drive'] },
  { platform: 'Sega Dreamcast', aliases: ['sega dreamcast', 'dreamcast', 'dc'] },
  // WHY(DEWEY-SEGA-CD-CONTRACT-01): Sega CD/Mega CD names the archive-only
  // add-on shelf; Genesis/Mega Drive and bare Sega/CD remain separate.
  { platform: 'Sega CD', aliases: ['sega cd', 'sega-cd', 'segacd', 'mega cd', 'mega-cd', 'megacd', 'sega mega cd', 'sega mega-cd', 'sega megacd'] },
  // WHY(DEWEY-SATURN-CONTRACT-01): Saturn names the archive-only base shelf;
  // bare Sega, SS, ST-V, and Saturn Gun Games stay unclaimed.
  { platform: 'Sega Saturn', aliases: ['sega saturn', 'saturn'] },
  // WHY(DEWEY-XBOX360-CONTRACT-01): Xbox 360 has its own archive shelf and
  // must win before base Xbox wording consumes Xbox-family queries.
  { platform: 'Microsoft Xbox 360', aliases: ['microsoft xbox 360', 'xbox 360', 'xbox360', 'x360'] },
  // WHY(DEWEY-XBOX-CONTRACT-01): base Xbox is archive-only here; Xbox 360,
  // Xbox One/Series, XBLA, and bare Microsoft stay out of this contract.
  { platform: 'Microsoft Xbox', aliases: ['microsoft xbox', 'xbox', 'original xbox', 'xbox classic'] },
  // WHY(DEWEY-MASTER-SYSTEM-CONTRACT-01): SMS and qualified Mark III names
  // identify the archive-only Master System shelf; bare Sega/Mark III do not.
  { platform: 'Sega Master System', aliases: ['sega master system', 'master system', 'sms', 'sega mark iii', 'sega mark 3'] },
  // WHY(DEWEY-GAME-GEAR-CONTRACT-01): only full Game Gear wording identifies
  // the handheld archive shelf; bare Sega/GG stay out of Search V2 locks.
  { platform: 'Sega Game Gear', aliases: ['sega game gear', 'game gear'] },
  // WHY(DEWEY-COLECOVISION-CONTRACT-01): only explicit ColecoVision wording
  // locks this archive shelf; bare Coleco/ADAM/Telstar remain unclaimed.
  { platform: 'ColecoVision', aliases: ['colecovision', 'coleco vision'] },
  // WHY(DEWEY-INTELLIVISION-CONTRACT-01): Intellivision is archive-only here;
  // bare Mattel/INTV/M Network are publisher/family terms, not safe locks.
  { platform: 'Mattel Intellivision', aliases: ['mattel intellivision', 'intellivision'] },
  // WHY(DEWEY-WONDERSWAN-COLOR-CONTRACT-01): Color/WSC names a separate
  // archive shelf and must win before base WonderSwan aliases.
  { platform: 'WonderSwan Color', aliases: ['wonderswan color', 'wonder swan color', 'bandai wonderswan color', 'bandai wonder swan color', 'wsc'] },
  // WHY(DEWEY-WONDERSWAN-CONTRACT-01): only explicit base WonderSwan wording
  // locks this archive shelf; Color is separate and SwanCrystal/WS/Bandai stay out.
  { platform: 'WonderSwan', aliases: ['wonderswan', 'wonder swan', 'bandai wonderswan', 'bandai wonder swan'] },
  { platform: 'Sony Playstation 2', aliases: ['sony playstation 2', 'sony playstation2', 'playstation 2', 'playstation2', 'ps2'] },
  { platform: 'Sony Playstation 3', aliases: ['sony playstation 3', 'sony playstation3', 'playstation 3', 'playstation3', 'ps3'] },
  // WHY(DEWEY-PSP-MINIS-CONTRACT-01): PlayStation Minis is PSP Minis runtime
  // metadata; this must win before generic PlayStation/PS1 aliases.
  { platform: 'Sony PSP Minis', aliases: ['sony psp minis', 'psp minis', 'sony playstation minis', 'playstation minis', 'sony playstation mini', 'playstation mini', 'sony minis', 'ps minis'] },
  // WHY(DEWEY-PSP-CONTRACT-01): PSP/PlayStation Portable is a playable
  // LaunchBox platform, not a generic PlayStation fallback.
  { platform: 'Sony PSP', aliases: ['sony psp', 'psp', 'sony playstation portable', 'playstation portable'] },
  { platform: 'Sony Playstation', aliases: ['sony playstation', 'playstation', 'playstation 1', 'ps1', 'psx', 'ps one', 'psone'] },
  // WHY(DEWEY-CONSOLE-CONTRACT-10): full "Super Nintendo Entertainment System"
  // contains the NES alias phrase, so the longer contract must win first.
  { platform: 'Super Nintendo Entertainment System', aliases: ['super nintendo entertainment system', 'super nintendo', 'snes', 'super famicom'] },
  { platform: 'Nintendo Entertainment System', aliases: ['nintendo entertainment system', 'nes', 'famicom'] },
  { platform: 'Arcade', aliases: ['arcade', 'mame', 'arcade mame'] },
  { platform: 'Atari 2600', aliases: ['atari 2600', '2600', 'atari vcs'] },
  { platform: 'Atari 7800', aliases: ['atari 7800', '7800'] },
  // WHY(DEWEY-JAGUAR-CONTRACT-01): base Jaguar accepts explicit Jaguar
  // wording only; Jaguar CD, Jaguar XJ220, and bare Atari stay out.
  { platform: 'Atari Jaguar', aliases: ['atari jaguar', 'jaguar'] },
  // WHY(DEWEY-3DO-CONTRACT-01): 3DO aliases lock only the base archive shelf;
  // bare Panasonic, M2, and company/history wording remain unclaimed.
  { platform: 'Panasonic 3DO', aliases: ['panasonic 3do', '3do', '3do interactive multiplayer'] },
  // WHY(DEWEY-TANDY-COCO-CONTRACT-01): only qualified CoCo/Color Computer
  // aliases lock this shelf; bare CoCo/TRS-80/Tandy collide with other data.
  { platform: 'Tandy TRS-80 Color Computer', aliases: ['tandy trs 80 color computer', 'tandy trs-80 color computer', 'trs 80 color computer', 'trs-80 color computer', 'tandy color computer', 'radio shack color computer', 'tandy coco', 'trs 80 coco', 'trs-80 coco', 'tandy color computer 2', 'tandy color computer 3', 'trs 80 color computer 2', 'trs 80 color computer 3', 'trs-80 color computer 2', 'trs-80 color computer 3', 'radio shack color computer 2', 'radio shack color computer 3'] },
  { platform: 'Atari Lynx', aliases: ['atari lynx', 'lynx'] },
  // WHY(DEWEY-ATARI-ST-CONTRACT-01): ST is too short for a hard lock; only
  // explicit Atari ST/model names scope Search V2 to the archive shelf.
  { platform: 'Atari ST', aliases: ['atari st', 'atarist', 'atari 520st', 'atari 520 st', 'atari 1040st', 'atari 1040 st', 'atari ste', 'atari mega st'] },
  // WHY(DEWEY-APPLE2-CONTRACT-01): Apple II aliases are explicit model names;
  // bare Apple, bare II, and IIGS are intentionally not platform locks.
  { platform: 'Apple II', aliases: ['apple ii', 'apple 2', 'apple ii plus', 'apple 2 plus', 'apple iie', 'apple 2e', 'apple iic', 'apple 2c'] },
  // WHY(DEWEY-ZX-SPECTRUM-CONTRACT-01): Spectrum aliases lock the base archive
  // shelf without claiming bare ZX/Sinclair or later/adjacent Sinclair systems.
  { platform: 'Sinclair ZX Spectrum', aliases: ['sinclair zx spectrum', 'zx spectrum 48k', 'zx spectrum 128k', 'zx spectrum', 'spectrum 48k', 'spectrum 128k', 'spectrum'] },
  // WHY(DEWEY-AMSTRAD-CPC-CONTRACT-01): CPC is archive-only; aliases must not
  // claim bare Amstrad or GX4000, which can name adjacent hardware.
  { platform: 'Amstrad CPC', aliases: ['amstrad cpc 464', 'amstrad cpc 664', 'amstrad cpc 6128', 'amstrad cpc', 'cpc 464', 'cpc464', 'cpc 664', 'cpc664', 'cpc 6128', 'cpc6128', 'cpc'] },
  // WHY(DEWEY-SHARP-X68000-CONTRACT-01): X68000 is archive-only; aliases
  // should not claim bare Sharp, X68, or X68030.
  { platform: 'Sharp X68000', aliases: ['sharp x68000', 'x68000', 'x 68000', 'x68k'] },
  // WHY(DEWEY-WINDOWS3X-CONTRACT-01): Windows 3.x is archive-only; aliases
  // must not claim generic Windows/PC/DOS or later Windows requests.
  {
    platform: 'Microsoft Windows 3.x',
    aliases: [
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
      'windows 3.1',
      'windows 3.11',
      'win 3.0',
      'win 3.1',
      'win 3.11',
    ],
  },
  // WHY(DEWEY-MSX2PLUS-CONTRACT-01): MSX2+ is a separate archive shelf from
  // plain MSX2 and must win before non-plus MSX2 aliases.
  { platform: 'Microsoft MSX2+', aliases: ['microsoft msx2+', 'microsoft msx 2+', 'msx2+', 'msx 2+', 'microsoft msx2 plus', 'microsoft msx 2 plus', 'msx2 plus', 'msx 2 plus'] },
  // WHY(DEWEY-MSX2-CONTRACT-01): MSX2 is a separate archive shelf from base
  // MSX; MSX2+ and Turbo R stay separate from this contract.
  { platform: 'Microsoft MSX2', aliases: ['microsoft msx2', 'microsoft msx 2', 'msx2', 'msx 2'] },
  // WHY(DEWEY-MSX-CONTRACT-01): base MSX aliases should scope Search V2 to
  // the MSX archive without stealing MSX2/MSX2+/Turbo R requests.
  { platform: 'Microsoft MSX', aliases: ['microsoft msx', 'msx', 'msx1', 'msx 1'] },
  // WHY(DEWEY-N64DD-CONTRACT-01): 64DD is a separate archive-only shelf and
  // must be tested before base N64 aliases consume N64-prefixed wording.
  { platform: 'Nintendo 64 DD', aliases: ['nintendo 64 dd', 'nintendo 64dd', 'nintendo 64 disk drive', 'n64dd', 'n64 dd', 'n64 disk drive', '64dd', '64 dd'] },
  // WHY(DEWEY-N64-CONTRACT-01): base N64 is archive-only here; 64DD and
  // bare Nintendo remain separate/unsafe family terms.
  { platform: 'Nintendo 64', aliases: ['nintendo 64', 'n64', 'n 64'] },
  // WHY(DEWEY-DS-CONTRACT-01): DS is a short but accepted exact platform token;
  // 3DS/DSi/DSiWare/bare Nintendo stay outside this archive-only contract.
  { platform: 'Nintendo DS', aliases: ['nintendo ds', 'nds', 'ds', 'nintendo dual screen'] },
  // WHY(DEWEY-SWITCH-CONTRACT-01): Switch is archive-only here; exact Switch
  // wording must not absorb Switch 2/eShop/Online or generic UI action text.
  { platform: 'Nintendo Switch', aliases: ['nintendo switch', 'switch'] },
  { platform: 'Nintendo GameCube', aliases: ['nintendo gamecube', 'gamecube', 'game cube', 'gcn'] },
  // WHY(DEWEY-TURBOGRAFX-CD-CONTRACT-01): CD-ROM2/TurboDuo aliases identify
  // the archive-only CD shelf and must win before plain PC Engine/TG-16.
  {
    platform: 'NEC TurboGrafx-CD',
    aliases: [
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
  },
  // WHY(DEWEY-TURBOGRAFX-CONTRACT-01): NEC/PCE are family shorthand; these
  // aliases specifically lock the installed HuCard TurboGrafx-16 platform.
  { platform: 'NEC TurboGrafx-16', aliases: ['nec turbografx 16', 'turbografx 16', 'turbo grafx 16', 'turbografx', 'turbo grafx', 'tg16', 'tg 16', 'pc engine'] },
  // WHY(DEWEY-WIIWARE-CONTRACT-01): WiiWare is a separate artwork-only shelf;
  // it must not collapse into base Wii or Wii U Ware during platform locks.
  { platform: 'Nintendo WiiWare', aliases: ['nintendo wiiware', 'nintendo wii ware', 'wiiware', 'wii ware'] },
  // WHY(DEWEY-WII-U-WARE-CONTRACT-01): Wii U Ware is a separate logo-only
  // shelf and must not collapse into base Wii, WiiWare, or Wii U VC.
  { platform: 'Nintendo Wii U Ware', aliases: ['nintendo wii u ware', 'nintendo wiiu ware', 'wii u ware', 'wiiu ware', 'wii uware', 'wiiuware'] },
  // WHY(DEWEY-WII-U-VC-CONTRACT-01): Wii U Virtual Console is a separate
  // video/logo shelf and must win before base Wii U or Wii U Ware aliases.
  { platform: 'Nintendo Wii U VC', aliases: ['nintendo wii u vc', 'nintendo wiiu vc', 'wii u vc', 'wiiu vc', 'nintendo wii u virtual console', 'nintendo wiiu virtual console', 'wii u virtual console', 'wiiu virtual console'] },
  // WHY(DEWEY-WII-U-CONTRACT-01): base Wii U is playable LaunchBox metadata;
  // keep it after Ware/VC and before shorter base Wii aliases.
  { platform: 'Nintendo Wii U', aliases: ['nintendo wii u', 'nintendo wiiu', 'wii u', 'wiiu'] },
  // WHY(DEWEY-WII-CONTRACT-01): Wii is an archive-only shelf here; exact Wii
  // wording should lock search without absorbing Wii U, WiiWare, or bare Nintendo.
  { platform: 'Nintendo Wii', aliases: ['nintendo wii', 'wii'] },
  { platform: 'Nintendo Game Boy Advance', aliases: ['nintendo game boy advance', 'game boy advance', 'gameboy advance', 'gba'] },
  // WHY(DEWEY-GBC-CONTRACT-01): GBC is archive-only and must not be inferred
  // from bare Nintendo/handheld or the neighboring GB/GBA shelves.
  { platform: 'Nintendo Game Boy Color', aliases: ['nintendo game boy color', 'game boy color', 'gameboy color', 'gameboycolor', 'gbc'] },
  { platform: 'Nintendo Game Boy', aliases: ['nintendo game boy', 'game boy', 'gameboy', 'gb'] },
  // WHY(DEWEY-C64-CONTRACT-01): C64 is archive-only in this build, but
  // platform-hinted search must still stay inside the Commodore 64 shelf.
  { platform: 'Commodore 64', aliases: ['commodore 64', 'commodore64', 'c64'] },
  // WHY(DEWEY-MSDOS-CONTRACT-01): DOS aliases are safe archive locks, while
  // bare PC/IBM PC remain unclaimed until there is a separate PC contract.
  { platform: 'Microsoft MS-DOS', aliases: ['microsoft ms dos', 'microsoft msdos', 'ms dos', 'msdos', 'dos'] },
  // WHY(DEWEY-AMIGA-CD32-CONTRACT-01): CD32 is a separate archive shelf and
  // must be tested before bare Amiga aliases consume "Amiga CD32" wording.
  { platform: 'Commodore Amiga CD32', aliases: ['commodore amiga cd32', 'amiga cd32', 'commodore cd32', 'cd32', 'cd 32'] },
  // WHY(DEWEY-AMIGA-CONTRACT-01): base Amiga is archive-only in this build;
  // CD32/CDTV are excluded during hint extraction as separate future shelves.
  { platform: 'Commodore Amiga', aliases: ['commodore amiga', 'amiga', 'amiga 500', 'a500', 'amiga 600', 'a600', 'amiga 1200', 'a1200'] },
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
const XBOX360_EXCLUDED_PLATFORM_HINT_RE = /(?:^|\s)(?:microsoft(?!\s+xbox\s*360\b)|microsoft\s+xbox(?!\s*360\b)|original\s+xbox|xbox\s+classic|xbox\s+one|xbox\s+series|xbox\s+live\s+arcade|xbla)(?=\s|$)/;
const XBOX_EXCLUDED_PLATFORM_HINT_RE = /(?:^|\s)(?:microsoft(?!\s+xbox\b)|microsoft\s+xbox\s*360|xbox\s*360|x360|xbox\s+one|xbox\s+series|xbox\s+live\s+arcade|xbla)(?=\s|$)/;
const MASTER_SYSTEM_EXCLUDED_PLATFORM_HINT_RE = /(?:^|\s)(?:master\s+system\s+gun\s+games)(?=\s|$)/;
const COLECOVISION_EXCLUDED_PLATFORM_HINT_RE = /(?:^|\s)(?:coleco\s+adam|adam|coleco\s+telstar|telstar)(?=\s|$)/;
const MATTEL_INTELLIVISION_EXCLUDED_PLATFORM_HINT_RE = /(?:^|\s)(?:mattel(?!\s+intellivision\b)|intv|m\s+network|intellivision\s+(?:amico|flashback|lives)|amico)(?=\s|$)/;
const WONDERSWAN_EXCLUDED_PLATFORM_HINT_RE = /(?:^|\s)(?:bandai\s+wonder\s*swan\s*color|wonder\s*swan\s*color|wonderswan\s*color|wsc|swan\s*crystal|swancrystal|ws)(?=\s|$)/;
const WONDERSWAN_COLOR_EXCLUDED_PLATFORM_HINT_RE = /(?:^|\s)(?:swan\s*crystal|swancrystal|ws)(?=\s|$)/;
const N64_EXCLUDED_PLATFORM_HINT_RE = /(?:^|\s)(?:nintendo(?!\s*64)|nintendo\s*64\s*dd|nintendo\s*64\s*disk\s*drive|n64\s*disk\s*drive|n64\s*dd|n64dd|64\s*dd|64dd|dd)(?=\s|$)/;
const NINTENDO_DS_EXCLUDED_PLATFORM_HINT_RE = /(?:^|\s)(?:new\s+nintendo\s*3\s*ds|nintendo\s*3\s*ds|3\s*ds|3ds|nintendo\s*dsi\s*ware|dsi\s*ware|dsiware|dsi|nintendo\s+wii\s*u(?:\s*(?:vc|virtual\s+console|ware))?|wii\s*u(?:\s*(?:vc|virtual\s+console|ware))?|wiiu(?:\s*(?:vc|ware))?|handheld)(?=\s|$)/;
const NINTENDO_SWITCH_EXCLUDED_PLATFORM_HINT_RE = /(?:^|\s)(?:nintendo(?!\s+switch\b)|nintendo\s+switch\s*2|switch\s*2|nintendo\s+e\s*shop|e\s*shop|eshop|nintendo\s+switch\s+online|switch\s+online|handheld|switch\s+(?:to|between|view|panel|mode|regular|chat)|(?:mode|view)\s+switch(?:er)?)(?=\s|$)/;
const NINTENDO_SWITCH_UNSAFE_FAMILY_HINT_RE = /(?:^|\s)(?:nintendo(?!\s+switch\b)|nintendo\s+switch\s*2|switch\s*2|nintendo\s+e\s*shop|e\s*shop|eshop|nintendo\s+switch\s+online|switch\s+online|handheld|switch\s+(?:to|between|view|panel|mode|regular|chat)|(?:mode|view)\s+switch(?:er)?)(?=\s|$)/;
const NINTENDO_WII_EXCLUDED_PLATFORM_HINT_RE = /(?:^|\s)(?:nintendo(?!\s+wii\b)|nintendo\s+wii\s*u\s*ware|wii\s*u\s*ware|wiiu\s*ware|nintendo\s+wii\s*u|wii\s*u|wiiu|nintendo\s+wii\s*ware|wii\s*ware|wiiware|motion\s+controls?)(?=\s|$)/;
const NINTENDO_WII_UNSAFE_FAMILY_HINT_RE = /(?:^|\s)(?:nintendo(?!\s+wii\b)|nintendo\s+wii\s*u\s*ware|wii\s*u\s*ware|wiiu\s*ware|nintendo\s+wii\s*u|wii\s*u|wiiu|nintendo\s+wii\s*ware|wii\s*ware|wiiware|motion\s+controls?)(?=\s|$)/;
const NINTENDO_WIIWARE_EXCLUDED_PLATFORM_HINT_RE = /(?:^|\s)(?:nintendo(?!\s+wii\s*ware\b)|nintendo\s+wii\s*u(?:\s*ware|\s+vc)?|wii\s*u(?:\s*ware|\s+vc)?|wiiu(?:\s*ware)?|wii\b(?!\s*ware)|motion\s+controls?)(?=\s|$)/;
const NINTENDO_WIIWARE_UNSAFE_FAMILY_HINT_RE = /(?:^|\s)(?:nintendo(?!\s+wii\s*ware\b)|nintendo\s+wii\s*u(?:\s*ware|\s+vc)?|wii\s*u(?:\s*ware|\s+vc)?|wiiu(?:\s*ware)?|wii\b(?!\s*ware)|motion\s+controls?)(?=\s|$)/;
const NINTENDO_WII_U_WARE_EXCLUDED_PLATFORM_HINT_RE = /(?:^|\s)(?:nintendo(?!\s+wii\s*u\s*ware\b)|nintendo\s+wii\s*ware|wii\s*ware|wiiware|nintendo\s+wii\s*u\s*vc|wii\s*u\s*vc|wiiu\s*vc|wii\b(?!\s*u\s*ware)|wii\s*u(?=\s|$)(?!\s*ware)|wiiu(?=\s|$)(?!\s*ware)|motion\s+controls?)(?=\s|$)/;
const NINTENDO_WII_U_WARE_UNSAFE_FAMILY_HINT_RE = /(?:^|\s)(?:nintendo(?!\s+wii\s*u\s*ware\b)|nintendo\s+wii\s*ware|wii\s*ware|wiiware|nintendo\s+wii\s*u\s*vc|wii\s*u\s*vc|wiiu\s*vc|wii\b(?!\s*u\s*ware)|wii\s*u(?=\s|$)(?!\s*ware)|wiiu(?=\s|$)(?!\s*ware)|ware|motion\s+controls?)(?=\s|$)/;
const NINTENDO_WII_U_VC_EXCLUDED_PLATFORM_HINT_RE = /(?:^|\s)(?:nintendo(?!\s+wii\s*u\s*(?:vc|virtual\s+console)\b)|nintendo\s+wii\s*ware|wii\s*ware|wiiware|nintendo\s+wii\s*u\s*ware|wii\s*u\s*ware|wiiu\s*ware|wii\b(?!\s*u\s*(?:vc|virtual\s+console)\b)|wii\s*u(?=\s|$)(?!\s*(?:vc|virtual\s+console)\b)|wiiu(?=\s|$)(?!\s*(?:vc|virtual\s+console)\b)|motion\s+controls?)(?=\s|$)/;
const NINTENDO_WII_U_VC_UNSAFE_FAMILY_HINT_RE = /(?:^|\s)(?:nintendo(?!\s+wii\s*u\s*(?:vc|virtual\s+console)\b)|nintendo\s+wii\s*ware|wii\s*ware|wiiware|nintendo\s+wii\s*u\s*ware|wii\s*u\s*ware|wiiu\s*ware|wii\b(?!\s*u\s*(?:vc|virtual\s+console)\b)|wii\s*u(?=\s|$)(?!\s*(?:vc|virtual\s+console)\b)|wiiu(?=\s|$)(?!\s*(?:vc|virtual\s+console)\b)|vc|virtual\s+console|motion\s+controls?)(?=\s|$)/;
const NINTENDO_WII_U_EXCLUDED_PLATFORM_HINT_RE = /(?:^|\s)(?:nintendo(?!\s+wii\s*u\b|\s+wiiu\b)|nintendo\s+wii\s*ware|wii\s*ware|wiiware|nintendo\s+wii\s*u\s*(?:ware|vc|virtual\s+console)|nintendo\s+wiiu\s*(?:ware|vc|virtual\s+console)|wii\s*u\s*(?:ware|vc|virtual\s+console)|wiiu\s*(?:ware|vc|virtual\s+console)|wii\b(?!\s*u\b)|motion\s+controls?)(?=\s|$)/;
const NINTENDO_WII_U_UNSAFE_FAMILY_HINT_RE = NINTENDO_WII_U_EXCLUDED_PLATFORM_HINT_RE;
const NINTENDO_GBC_EXCLUDED_PLATFORM_HINT_RE = /(?:^|\s)(?:nintendo(?!\s+game\s*boy\s*color)|nintendo\s+game\s*boy\s+advance|game\s*boy\s+advance|gameboy\s+advance|gba|nintendo\s+game\s*boy(?!\s*color)|game\s*boy(?!\s*color)|gameboy(?!\s*color)|gb|handheld)(?=\s|$)/;
const NINTENDO_GBC_UNSAFE_FAMILY_HINT_RE = /(?:^|\s)(?:nintendo(?!\s+game\s*boy\s*color)|handheld|color)(?=\s|$)/;
const PCGAMES_UNSAFE_FAMILY_HINT_RE = /(?:^|\s)(?:pc|games?|pc\s+gun\s+games|gun\s+games|windows(?:\s*(?:3\s*(?:\.?\s*x|x|\.?\s*0|\.?\s*1|\.?\s*11)|95|98|me|xp|vista|7|8|10|11|2000|nt|ce))?|win\s*32|dos\s+box|ms\s*dos|msdos|steam|gog(?:\s+com)?|gog\s+galaxy|scummvm|openbor|big\s+fish\s+games|future\s+pinball|visual\s+pinball|pinball\s*fx(?:\s*[123])?|teknoparrot|tekno\s+parrot|arcade|mame|store|launcher)(?=\s|$)/;
const WINDOWS_UNSAFE_FAMILY_HINT_RE = WINDOWS_EXCLUDED_PLATFORM_HINT_RE;
const SCUMMVM_UNSAFE_FAMILY_HINT_RE = SCUMMVM_EXCLUDED_PLATFORM_HINT_RE;
const OPENBOR_UNSAFE_FAMILY_HINT_RE = OPENBOR_EXCLUDED_PLATFORM_HINT_RE;
const BIG_FISH_GAMES_UNSAFE_FAMILY_HINT_RE = BIG_FISH_GAMES_EXCLUDED_PLATFORM_HINT_RE;
const TEKNOPARROT_UNSAFE_FAMILY_HINT_RE = /(?:^|\s)(?:arcade|mame|gun\s+games|pc\s+games|windows(?:\s*(?:3\s*(?:\.?\s*x|x|\.?\s*0|\.?\s*1|\.?\s*11)|95|98|me|xp|vista|7|8|10|11|2000|nt|ce))?|win\s*32|dos\s+box|ms\s*dos|msdos|steam|gog(?:\s+com)?|gog\s+galaxy|scummvm|openbor|big\s+fish\s+games|future\s+pinball|visual\s+pinball|pinball\s*fx(?:\s*[123])?|launcher)(?=\s|$)/;
const ATARI_JAGUAR_EXCLUDED_PLATFORM_HINT_RE = /(?:^|\s)(?:atari(?!\s+jaguar\b)|atari\s+jaguar\s+cd|jaguar\s+cd|jaguar\s+xj\s*220|xj\s*220|automotive|automobile|vehicle|cars?|animal|big\s+cat)(?=\s|$)/i;
const ATARI_JAGUAR_UNSAFE_FAMILY_HINT_RE = /(?:^|\s)(?:atari(?!\s+jaguar\b)|atari\s+jaguar\s+cd|jaguar\s+cd|jaguar\s+xj\s*220|xj\s*220|automotive|automobile|vehicle|cars?|animal|big\s+cat)(?=\s|$)/i;
const PANASONIC_3DO_EXCLUDED_PLATFORM_HINT_RE = /(?:^|\s)(?:panasonic(?!\s+3do\b)|3do\s+m2|panasonic\s+m2|m2|fz\s*(?:1|10)|the\s+3do\s+company|3do\s+company|company\s+history|hardware\s+company)(?=\s|$)/i;
const PANASONIC_3DO_UNSAFE_FAMILY_HINT_RE = /(?:^|\s)(?:panasonic(?!\s+3do\b)|3do\s+m2|panasonic\s+m2|m2|fz\s*(?:1|10)|the\s+3do\s+company|3do\s+company|company\s+history|hardware\s+company)(?=\s|$)/i;
const TANDY_COCO_EXCLUDED_PLATFORM_HINT_RE = /(?:^|\s)(?:tandy(?!\s+(?:trs\s*80\s+color\s+computer|color\s+computer|coco)\b)|radio\s+shack(?!\s+color\s+computer\b)|trs\s*80(?!\s+(?:color\s+computer|coco)\b)|(?<!tandy\s)(?<!trs\s80\s)(?<!trs80\s)(?<!trs-80\s)coco\s*[23]?\b|trs\s*80\s+model\s*(?:i|ii|iii|iv|1|2|3|4)|trs\s*80\s+mc\s*10|dragon\s*(?:32|64)?)(?=\s|$)/i;
const TANDY_COCO_UNSAFE_FAMILY_HINT_RE = TANDY_COCO_EXCLUDED_PLATFORM_HINT_RE;
const SEGA_SATURN_UNSAFE_FAMILY_HINT_RE = /(?:^|\s)(?:sega(?!\s+saturn\b)|ss|sega\s*cd|genesis|mega\s*drive|dreamcast|sega\s*32x|32x|saturn\s*st\s*[- ]?\s*v|st\s*[- ]?\s*v|saturn\s+gun\s+games)(?=\s|$)/;
const XBOX360_UNSAFE_FAMILY_HINT_RE = /(?:^|\s)(?:microsoft(?!\s+xbox\s*360\b)|microsoft\s+xbox(?!\s*360\b)|original\s+xbox|xbox\s+classic|xbox\s+one|xbox\s+series|xbox\s+live\s+arcade|xbla|(?<!xbox\s)360)(?=\s|$)/;
const XBOX_UNSAFE_FAMILY_HINT_RE = /(?:^|\s)(?:microsoft(?!\s+xbox\b)|microsoft\s+xbox\s*360|xbox\s*360|x360|xbox\s+one|xbox\s+series|xbox\s+live\s+arcade|xbla)(?=\s|$)/;
const MATTEL_INTELLIVISION_UNSAFE_FAMILY_HINT_RE = MATTEL_INTELLIVISION_EXCLUDED_PLATFORM_HINT_RE;
const STRICT_FUTURE_PLAYSTATION_PLATFORM_KEYS = new Set([
  'sony playstation 3',
  'sony playstation 4',
  'sony playstation 5',
  'sony psp',
  'sony psp minis',
  'sony playstation portable',
  'sony playstation vita',
]);

const MEDIA_REQUEST_WORDS = new Set([
  'a',
  'an',
  'art',
  'cabinet',
  'can',
  'cart',
  'cartridge',
  'could',
  'display',
  'image',
  'images',
  'marquee',
  'me',
  'photo',
  'photos',
  'picture',
  'pictures',
  'please',
  'pull',
  'show',
  'some',
  'uh',
  'um',
  'you',
]);

const FILLER_SUBJECT_WORDS = new Set(['a', 'an', 'and', 'of', 'the', 'uh', 'um']);
const QUERY_WRAPPER_RE = /^(?:tell\s+me\s+about|tell\s+me|what\s+(?:is|was|does|did)|who\s+(?:is|was|made)|when\s+(?:did|was)|show\s+me)\s+/i;
const LEADING_ARTICLE_RE = /^(?:the|a|an|la|el|los|las)\s+/;

const NO_SEARCH_RE = /^(?:hello|hi|hey|thanks|thank you|ok|okay|yes|no|help)(?:\s+dewey)?[.!?\s]*$/i;

let sqliteModulePromise = null;
const catalogCache = new Map();

export class DeweySearchUnavailableError extends Error {
  constructor(message, details = {}) {
    super(message);
    this.name = 'DeweySearchUnavailableError';
    this.status = 503;
    this.code = 'archive_index_unavailable';
    this.details = details;
  }
}

export function getDefaultDeweyArtIndexPath() {
  return DEFAULT_SOURCE_PATH;
}

export function getDefaultDeweySearchCachePath() {
  return DEFAULT_CACHE_PATH;
}

export function resetDeweySearchCatalogForTests() {
  for (const cached of catalogCache.values()) {
    try {
      cached.db.close();
    } catch (error) {
      // WHY(DEWEY-SEARCH-V2): tests must not fail because an already-closed sqlite handle is being cleaned up.
      if (!String(error?.message || '').includes('closed')) throw error;
    }
  }
  catalogCache.clear();
}

function getConfiguredSourcePath(options = {}) {
  return path.resolve(
    options.sourcePath
      || process.env.DEWEY_SEARCH_ART_INDEX_PATH
      || DEFAULT_SOURCE_PATH,
  );
}

function getConfiguredCachePath(options = {}) {
  return path.resolve(
    options.cachePath
      || process.env.DEWEY_SEARCH_CACHE_PATH
      || DEFAULT_CACHE_PATH,
  );
}

async function loadSqliteModule() {
  if (!sqliteModulePromise) {
    sqliteModulePromise = import('node:sqlite').catch((error) => {
      throw new DeweySearchUnavailableError('Node sqlite runtime is unavailable', {
        runtime: process.version,
        error: error?.message || String(error),
      });
    });
  }
  return sqliteModulePromise;
}

function normalizePathSlashes(value = '') {
  return String(value || '').replace(/\\/g, '/');
}

function stripLibraryRoot(relativePath = '') {
  const normalized = normalizePathSlashes(relativePath);
  for (const root of LIBRARY_ROOTS) {
    if (normalized.startsWith(root)) return normalized.slice(root.length);
  }
  return normalized;
}

function buildLocalMediaUrl(relativePath = '') {
  const stripped = stripLibraryRoot(relativePath);
  if (!stripped) return '';
  const segments = stripped.split('/').filter(Boolean).map(encodeURIComponent).join('/');
  return segments ? `/api/launchbox/image/${segments}` : '';
}

function normalizeText(value = '') {
  return String(value || '')
    .toLowerCase()
    .replace(/&/g, ' and ')
    // WHY(DEWEY-MSX2PLUS-CONTRACT-01): MSX2+ must stay distinct from MSX2
    // when Search V2 builds platform keys and title filters.
    .replace(/\+/g, ' plus ')
    .replace(/[^a-z0-9\s]/g, ' ')
    .replace(/\s+/g, ' ')
    .trim();
}

function compactText(value = '') {
  return normalizeText(value).replace(/\s+/g, '');
}

function getTrailingRomanNumeralAlias(normalizedTitle = '') {
  const match = String(normalizedTitle || '').match(/^(.+?)\s+(i|ii|iii|iv|v|vi|vii|viii|ix|x)$/i);
  if (!match) return '';
  const baseTitle = normalizeText(match[1]);
  const arabicValue = ROMAN_NUMERAL_SUFFIX_ALIASES.get(String(match[2] || '').toLowerCase());
  if (!baseTitle || !arabicValue || !/[a-z]/.test(baseTitle)) return '';
  return `${baseTitle} ${arabicValue}`;
}

function subjectTitleAliases(subject = '') {
  const normalized = normalizeText(subject);
  const romanAlias = getTrailingRomanNumeralAlias(normalized);
  const aliases = [];
  if (romanAlias && romanAlias !== normalized) aliases.push(romanAlias);
  // WHY(DEWEY-MSDOS-CONTRACT-01): archive rows may be keyed as
  // "The 11th Hour" while users say "11th Hour DOS".
  if (normalized && !LEADING_ARTICLE_RE.test(normalized)) aliases.push(`the ${normalized}`);
  if (normalized && !LEADING_ARTICLE_RE.test(normalized)) {
    // WHY(DEWEY-ZX-SPECTRUM-CONTRACT-01): Spanish Spectrum archive titles may
    // preserve leading articles while natural user queries omit them.
    aliases.push(`la ${normalized}`, `el ${normalized}`, `los ${normalized}`, `las ${normalized}`);
  }
  return aliases;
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

function reorderTrailingArticle(value = '') {
  const raw = String(value || '').trim();
  const match = raw.match(/^(.+),\s*(the|a|an|la|el|los|las)$/i);
  if (match) return `${match[2]} ${match[1]}`;
  // WHY(DEWEY-ZX-SPECTRUM-CONTRACT-01): compressed Spectrum stems can land as
  // "Abadia Del Crimen La"; Search V2 should key the readable article form.
  const suffixMatch = raw.match(/^(.+)\s+(the|a|an|la|el|los|las)$/i);
  if (!suffixMatch || raw.split(/\s+/).length < 3) return '';
  return `${suffixMatch[2]} ${suffixMatch[1]}`;
}

function stripLeadingArticle(value = '') {
  return String(value || '').replace(/^(the|a|an|la|el|los|las)\s+/i, '').trim();
}

function humanizeCompressedArchiveTitle(value = '') {
  const raw = stripArchiveVersionSuffix(value);
  if (!raw) return '';
  // WHY(DEWEY-AMIGA-CONTRACT-01): Amiga WHDLoad archive stems are often
  // CamelCase plus version/build suffixes; Search V2 needs natural title keys.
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

function cleanupWonderSwanDisplayTitle(value = '') {
  return String(value || '')
    // WHY(DEWEY-WONDERSWAN-CONTRACT-01): base WonderSwan stems sometimes carry
    // "for WonderSwan"; Search V2 should display the title, not the shelf tag.
    .replace(/\s+for\s+wonder\s*swan\b/i, '')
    .replace(/^gunpey\b/i, 'GunPey')
    .trim();
}

function cleanupWonderSwanColorDisplayTitle(value = '') {
  return String(value || '')
    // WHY(DEWEY-WONDERSWAN-COLOR-CONTRACT-01): Color stems use "Ver.
    // WonderSwan Color" and "Period" variants that users do not say.
    .replace(/\s+-\s+ver\.?\s+wonder\s*swan\s*color\b/i, '')
    .replace(/\s+for\s+wonder\s*swan\s*color\b/i, '')
    .replace(/^dicing knight(?:\.| period)?$/i, 'Dicing Knight')
    .trim();
}

function cleanupMattelIntellivisionDisplayTitle(value = '') {
  const cleaned = String(value || '')
    .normalize('NFKD')
    // WHY(DEWEY-INTELLIVISION-CONTRACT-01): Intellivision archive stems carry
    // region/media indexes and publisher-era punctuation users do not say.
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

function cleanupSegaCdDisplayTitle(value = '') {
  return String(value || '')
    // WHY(DEWEY-SEGA-CD-CONTRACT-01): Sega CD stems can include hardware
    // labels, Redump suffixes, and disc numbers that are not part of the title.
    .replace(/_+/g, ' ')
    .replace(/\bsega\s*cd\s*[- ]?\s*ntsc\b/gi, ' ')
    .replace(/\s*\((?:sega\s*cd|mega\s*cd|u|us|usa|e|eu|europe|j|jp|japan|world|ntsc|pal|redump)\)\s*/gi, ' ')
    .replace(/\s*\[[^\]]*redump[^\]]*\]\s*/gi, ' ')
    .replace(/\s*[- ]\s*redump\b/gi, ' ')
    .replace(/\s*\((?:disc|disk)\s*\d+(?:\s*of\s*\d+)?\)\s*/gi, ' ')
    .replace(/\s+/g, ' ')
    .trim();
}

function cleanupSegaSaturnDisplayTitle(value = '') {
  const cleaned = String(value || '')
    .normalize('NFKD')
    // WHY(DEWEY-SATURN-CONTRACT-01): Saturn archive rows include region,
    // version, disc, and hardware tags that should not display or match.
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

function cleanupAtariJaguarDisplayTitle(value = '') {
  const cleaned = String(value || '')
    .normalize('NFKD')
    // WHY(DEWEY-JAGUAR-CONTRACT-01): Jaguar archive stems carry region tags,
    // punctuation variants, and platform labels that should not affect search.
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

function cleanupPanasonic3doDisplayTitle(value = '') {
  const cleaned = String(value || '')
    .normalize('NFKD')
    // WHY(DEWEY-3DO-CONTRACT-01): 3DO archive rows carry region tags,
    // multi-disc markers, and casing variants that users do not say.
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

function cleanupTandyCocoDisplayTitle(value = '') {
  const cleaned = String(value || '')
    .normalize('NFKD')
    // WHY(DEWEY-TANDY-COCO-CONTRACT-01): CoCo archive rows carry catalog,
    // publisher, Dragon/no-loader/text tags that users omit in questions.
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

function cleanupMicrosoftXboxDisplayTitle(value = '') {
  const cleaned = String(value || '')
    .normalize('NFKD')
    // WHY(DEWEY-XBOX-CONTRACT-01): Xbox archive rows include region/version
    // tags and punctuation variants that users do not say in natural queries.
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

function cleanupMicrosoftXbox360DisplayTitle(value = '') {
  const cleaned = String(value || '')
    .normalize('NFKD')
    // WHY(DEWEY-XBOX360-CONTRACT-01): Xbox 360 stems use underscores for
    // punctuation and region/edition tags that users do not say.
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

function cleanupNintendo64DisplayTitle(value = '') {
  const cleaned = String(value || '')
    // WHY(DEWEY-N64-CONTRACT-01): N64 archive stems mix underscores, region/
    // version suffixes, and "Title, The - Subtitle" forms.
    .replace(/_s\b/g, "'s")
    .replace(/_+/g, ' - ')
    .replace(/\s*\((?:u|us|usa|e|eu|europe|j|jp|japan|world|ntsc|pal|rev\s*[a-z0-9]+|v[\d.]+|en(?:,[a-z]{2})*)\)\s*/gi, ' ')
    .replace(/\s+/g, ' ')
    .trim();
  const articleMatch = cleaned.match(/^(.+),\s*(the|a|an)\s+-\s+(.+)$/i);
  if (articleMatch) return `${articleMatch[2]} ${articleMatch[1]} - ${articleMatch[3]}`;
  return cleaned;
}

function cleanupNintendo64DdDisplayTitle(value = '') {
  const cleaned = cleanupNintendo64DisplayTitle(value)
    // WHY(DEWEY-N64DD-CONTRACT-01): 64DD stems use compact product spellings
    // that users often space out or localize in natural questions.
    .replace(/^simcity\s*64$/i, 'Sim City 64')
    .replace(/^randnet\s*dd\s+disk$/i, 'RandnetDD Disk')
    .trim();
  return cleaned;
}

function cleanupNintendoDsDisplayTitle(value = '') {
  const cleaned = String(value || '')
    // WHY(DEWEY-DS-CONTRACT-01): DS archive stems include region/language tags,
    // underscore punctuation, and Zelda-style trailing articles.
    .replace(/_s\b/g, "'s")
    .replace(/_+/g, ' - ')
    .replace(/\s*\((?:u|us|usa|e|eu|europe|j|jp|japan|world|korea|rev\s*[a-z0-9]+|v[\d.]+|en(?:,[a-z]{2})*)\)\s*/gi, ' ')
    .replace(/\s+/g, ' ')
    .trim();
  const articleMatch = cleaned.match(/^(.+),\s*(the|a|an)\s+-\s+(.+)$/i);
  if (articleMatch) return `${articleMatch[2]} ${articleMatch[1]} - ${articleMatch[3]}`;
  return cleaned.replace(/\bpokemon\b/gi, 'Pokemon');
}

function cleanupNintendoSwitchDisplayTitle(value = '') {
  const cleaned = String(value || '')
    .normalize('NFKD')
    // WHY(DEWEY-SWITCH-CONTRACT-01): Switch archive stems mix region/version
    // tags, underscores, and platform suffixes that users do not say.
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

function cleanupNintendoWiiDisplayTitle(value = '') {
  const cleaned = String(value || '')
    .normalize('NFKD')
    // WHY(DEWEY-WII-CONTRACT-01): Wii stems mix region/language tags, disc
    // marker text, underscores, and trailing articles that should not display.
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

function cleanupNintendoWiiWareDisplayTitle(value = '') {
  const cleaned = String(value || '')
    .normalize('NFKD')
    // WHY(DEWEY-WIIWARE-CONTRACT-01): WiiWare archive stems carry region
    // tags and service suffixes; users ask for the downloadable title.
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

function cleanupNintendoWiiUWareDisplayTitle(value = '') {
  const cleaned = String(value || '')
    .normalize('NFKD')
    // WHY(DEWEY-WII-U-WARE-CONTRACT-01): Wii U Ware is logo-only and its
    // archive stems are the title evidence, with no box/video metadata to fix it later.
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

function cleanupNintendoWiiUVcDisplayTitle(value = '') {
  const cleaned = String(value || '')
    .normalize('NFKD')
    // WHY(DEWEY-WII-U-VC-CONTRACT-01): Wii U VC filenames carry source-console
    // tags like VC-SNES/VC-GBA; users ask for the game title, not the source tag.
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

function cleanupNintendoGameBoyColorDisplayTitle(value = '') {
  const cleaned = String(value || '')
    .normalize('NFKD')
    // WHY(DEWEY-GBC-CONTRACT-01): GBC stems mix Pokemon/Pokemon accent forms,
    // underscore punctuation, and region/version tags across the same titles.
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

function displayTitleForRawRecord(title = '', platform = '') {
  const platformKey = normalizeText(platform);
  const isReadyArchivePlatform = READY_ARCHIVE_PLATFORM_KEY_SET.has(normalizeReadyArchiveText(platformKey));
  if (isReadyArchivePlatform || platformKey === 'commodore amiga cd32' || platformKey === 'microsoft ms dos' || platformKey === 'atari st' || platformKey === 'apple ii' || platformKey === 'amstrad cpc' || platformKey === 'sharp x68000' || platformKey === 'microsoft windows 3 x' || platformKey === 'microsoft msx' || platformKey === 'microsoft msx2' || platformKey === 'microsoft msx2 plus' || platformKey === 'nec turbografx cd' || platformKey === 'sega cd' || platformKey === 'sega saturn' || platformKey === 'atari jaguar' || platformKey === 'panasonic 3do' || platformKey === 'tandy trs 80 color computer' || platformKey === 'microsoft xbox 360' || platformKey === 'microsoft xbox' || platformKey === 'sega master system' || platformKey === 'sega game gear' || platformKey === 'colecovision' || platformKey === 'mattel intellivision' || platformKey === 'wonderswan color' || platformKey === 'wonderswan' || platformKey === 'nintendo 64 dd' || platformKey === 'nintendo 64' || platformKey === 'nintendo ds' || platformKey === 'nintendo switch' || platformKey === 'nintendo wii' || platformKey === 'nintendo wiiware' || platformKey === 'nintendo wii u ware' || platformKey === 'nintendo wii u vc' || platformKey === 'nintendo game boy color') {
    // WHY(DEWEY-ARCHIVE-TITLE-02): CD32/DOS/ST/Apple II/CPC/X68000/Windows 3.x/MSX/MSX2/MSX2+/TG-CD/Sega CD/Saturn/Jaguar/Xbox/Xbox 360/Master System/Game Gear/ColecoVision/Intellivision/WonderSwan/N64/64DD/Switch/Wii/WiiWare/Wii U Ware/Wii U VC archive names carry
    // region/year/disk tags; users ask for the title, not dump suffixes.
    const stripped = stripTrailingParentheticalVariant(title) || title;
    const cleaned = isReadyArchivePlatform
      ? cleanupReadyArchiveTitle(stripped)
      : platformKey === 'wonderswan color'
      ? cleanupWonderSwanColorDisplayTitle(stripped)
      : platformKey === 'wonderswan' ? cleanupWonderSwanDisplayTitle(stripped)
        : platformKey === 'mattel intellivision' ? cleanupMattelIntellivisionDisplayTitle(stripped)
          : platformKey === 'sega cd' ? cleanupSegaCdDisplayTitle(stripped)
            : platformKey === 'sega saturn' ? cleanupSegaSaturnDisplayTitle(stripped)
              : platformKey === 'atari jaguar' ? cleanupAtariJaguarDisplayTitle(stripped)
                : platformKey === 'panasonic 3do' ? cleanupPanasonic3doDisplayTitle(stripped)
                  : platformKey === 'tandy trs 80 color computer' ? cleanupTandyCocoDisplayTitle(stripped)
                    : platformKey === 'microsoft xbox 360' ? cleanupMicrosoftXbox360DisplayTitle(stripped)
                      : platformKey === 'microsoft xbox' ? cleanupMicrosoftXboxDisplayTitle(stripped)
                        : platformKey === 'nintendo 64 dd' ? cleanupNintendo64DdDisplayTitle(stripped)
                          : platformKey === 'nintendo 64' ? cleanupNintendo64DisplayTitle(stripped)
                            : platformKey === 'nintendo ds' ? cleanupNintendoDsDisplayTitle(stripped)
                              : platformKey === 'nintendo switch' ? cleanupNintendoSwitchDisplayTitle(stripped)
                                : platformKey === 'nintendo wii' ? cleanupNintendoWiiDisplayTitle(stripped)
                                  : platformKey === 'nintendo wiiware' ? cleanupNintendoWiiWareDisplayTitle(stripped)
                                    : platformKey === 'nintendo wii u ware' ? cleanupNintendoWiiUWareDisplayTitle(stripped)
                                      : platformKey === 'nintendo wii u vc' ? cleanupNintendoWiiUVcDisplayTitle(stripped)
                                        : platformKey === 'nintendo game boy color' ? cleanupNintendoGameBoyColorDisplayTitle(stripped)
                                          : stripped;
    return reorderTrailingArticle(cleaned) || cleaned;
  }
  if (platformKey === 'sinclair zx spectrum') {
    // WHY(DEWEY-ZX-SPECTRUM-CONTRACT-01): Spectrum archives mix region-tagged
    // names and compressed CamelCase stems; both must become natural titles.
    const stripped = stripTrailingParentheticalVariant(title) || title;
    const humanized = humanizeCompressedArchiveTitle(stripped) || stripped;
    return reorderTrailingArticle(humanized) || humanized;
  }
  if (platformKey !== 'commodore amiga') return title;
  return humanizeCompressedArchiveTitle(title) || title;
}

function normalizeMediaType(value = '') {
  const key = normalizeText(value);
  return MEDIA_TYPE_DISPLAY.has(key) ? key : key;
}

function displayMediaType(mediaTypeKey = '', platformKey = '') {
  const normalizedPlatformKey = normalizeText(platformKey);
  if ((READY_ARCHIVE_PLATFORM_KEY_SET.has(normalizeReadyArchiveText(normalizedPlatformKey)) || normalizedPlatformKey === 'microsoft msx2' || normalizedPlatformKey === 'microsoft msx2 plus' || normalizedPlatformKey === 'nec turbografx cd' || normalizedPlatformKey === 'sega cd' || normalizedPlatformKey === 'sega saturn' || normalizedPlatformKey === 'atari jaguar' || normalizedPlatformKey === 'panasonic 3do' || normalizedPlatformKey === 'tandy trs 80 color computer' || normalizedPlatformKey === 'microsoft xbox' || normalizedPlatformKey === 'sega master system' || normalizedPlatformKey === 'sega game gear' || normalizedPlatformKey === 'colecovision' || normalizedPlatformKey === 'mattel intellivision' || normalizedPlatformKey === 'wonderswan color' || normalizedPlatformKey === 'wonderswan' || normalizedPlatformKey === 'nintendo 64 dd' || normalizedPlatformKey === 'nintendo 64' || normalizedPlatformKey === 'nintendo ds' || normalizedPlatformKey === 'nintendo wii' || normalizedPlatformKey === 'nintendo wiiware' || normalizedPlatformKey === 'nintendo wii u vc' || normalizedPlatformKey === 'nintendo game boy color') && mediaTypeKey === 'video snap') {
    // WHY(DEWEY-ARCHIVE-VIDEO-CONTRACT-01): these archive-only contracts name
    // video assets by Dewey folder so Search V2 matches resolver terminology.
    return 'Video - Snap';
  }
  return MEDIA_TYPE_DISPLAY.get(mediaTypeKey) || toTitleCase(mediaTypeKey);
}

function toTitleCase(value = '') {
  return String(value || '')
    .split(/\s+/)
    .filter(Boolean)
    .map((part) => part.charAt(0).toUpperCase() + part.slice(1))
    .join(' ');
}

function sourcePriority(value = '') {
  if (value === 'dewey_artwork') return 0;
  if (value === 'launchbox_images') return 1;
  if (value === 'launchbox_videos') return 2;
  return 9;
}

function mediaPriority(mediaTypeKey = '', platformKey = '') {
  const readyArchivePriority = readyArchiveMediaPriority(mediaTypeKey, platformKey);
  if (readyArchivePriority !== null) {
    return readyArchivePriority;
  }
  if (normalizeText(platformKey) === 'microsoft msx2') {
    // WHY(DEWEY-MSX2-CONTRACT-01): MSX2 is video/logo-only; broad archive
    // search should keep video snaps ahead of clear logos for visual evidence.
    if (mediaTypeKey === 'video snap') return 0;
    if (mediaTypeKey === 'clear logo') return 1;
  }
  if (normalizeText(platformKey) === 'microsoft msx2 plus') {
    // WHY(DEWEY-MSX2PLUS-CONTRACT-01): MSX2+ is video-led, then sparse boxes,
    // then logos; title/gameplay stills are not part of this shelf.
    if (mediaTypeKey === 'video snap') return 0;
    if (mediaTypeKey === 'box front') return 1;
    if (mediaTypeKey === 'clear logo') return 2;
  }
  if (normalizeText(platformKey) === 'nec turbografx cd') {
    // WHY(DEWEY-TURBOGRAFX-CD-CONTRACT-01): TG-CD broad search should follow
    // the archive evidence order: box, video, title screen, disc, logo.
    if (mediaTypeKey === 'box front') return 0;
    if (mediaTypeKey === 'video snap') return 1;
    if (mediaTypeKey === 'screenshot game title') return 2;
    if (mediaTypeKey === 'disc') return 3;
    if (mediaTypeKey === 'clear logo') return 4;
  }
  if (normalizeText(platformKey) === 'sega cd') {
    // WHY(DEWEY-SEGA-CD-CONTRACT-01): Sega CD broad search should follow the
    // archive evidence order: box, video, title screen, sparse disc art, logo.
    if (mediaTypeKey === 'box front') return 0;
    if (mediaTypeKey === 'video snap') return 1;
    if (mediaTypeKey === 'screenshot game title') return 2;
    if (mediaTypeKey === 'disc') return 3;
    if (mediaTypeKey === 'clear logo') return 4;
  }
  if (normalizeText(platformKey) === 'sega saturn') {
    // WHY(DEWEY-SATURN-CONTRACT-01): Saturn broad search should follow the
    // archive evidence order: box, video, title screen, then logo.
    if (mediaTypeKey === 'box front') return 0;
    if (mediaTypeKey === 'video snap') return 1;
    if (mediaTypeKey === 'screenshot game title') return 2;
    if (mediaTypeKey === 'clear logo') return 3;
  }
  if (normalizeText(platformKey) === 'atari jaguar') {
    // WHY(DEWEY-JAGUAR-CONTRACT-01): Jaguar broad search should follow the
    // archive evidence order: box, video, title screen, then logo.
    if (mediaTypeKey === 'box front') return 0;
    if (mediaTypeKey === 'video snap') return 1;
    if (mediaTypeKey === 'screenshot game title') return 2;
    if (mediaTypeKey === 'clear logo') return 3;
  }
  if (normalizeText(platformKey) === 'panasonic 3do') {
    // WHY(DEWEY-3DO-CONTRACT-01): 3DO broad search should follow the archive
    // evidence order: box, video, then logo; title screens are absent.
    if (mediaTypeKey === 'box front') return 0;
    if (mediaTypeKey === 'video snap') return 1;
    if (mediaTypeKey === 'clear logo') return 2;
  }
  if (normalizeText(platformKey) === 'tandy trs 80 color computer') {
    // WHY(DEWEY-TANDY-COCO-CONTRACT-01): CoCo broad search should follow
    // video, title screen, then logo; boxes/manuals/discs are absent.
    if (mediaTypeKey === 'video snap') return 0;
    if (mediaTypeKey === 'screenshot game title') return 1;
    if (mediaTypeKey === 'clear logo') return 2;
  }
  if (normalizeText(platformKey) === 'microsoft xbox') {
    // WHY(DEWEY-XBOX-CONTRACT-01): base Xbox broad search should follow the
    // archive evidence order: box, video, title screen, then logo.
    if (mediaTypeKey === 'box front') return 0;
    if (mediaTypeKey === 'video snap') return 1;
    if (mediaTypeKey === 'screenshot game title') return 2;
    if (mediaTypeKey === 'clear logo') return 3;
  }
  if (normalizeText(platformKey) === 'microsoft xbox 360') {
    // WHY(DEWEY-XBOX360-CONTRACT-01): Xbox 360 has no video snaps; broad cards
    // should follow the archive evidence order: box, title screen, disc, logo.
    if (mediaTypeKey === 'box front') return 0;
    if (mediaTypeKey === 'screenshot game title') return 1;
    if (mediaTypeKey === 'disc') return 2;
    if (mediaTypeKey === 'clear logo') return 3;
  }
  if (normalizeText(platformKey) === 'sega master system') {
    // WHY(DEWEY-MASTER-SYSTEM-CONTRACT-01): Master System broad search should
    // follow box, video, title screen, then logo evidence.
    if (mediaTypeKey === 'box front') return 0;
    if (mediaTypeKey === 'video snap') return 1;
    if (mediaTypeKey === 'screenshot game title') return 2;
    if (mediaTypeKey === 'clear logo') return 3;
  }
  if (normalizeText(platformKey) === 'sega game gear') {
    // WHY(DEWEY-GAME-GEAR-CONTRACT-01): Game Gear broad search should follow
    // box, video, then logo evidence; title screens are not part of this shelf.
    if (mediaTypeKey === 'box front') return 0;
    if (mediaTypeKey === 'video snap') return 1;
    if (mediaTypeKey === 'clear logo') return 2;
  }
  if (normalizeText(platformKey) === 'colecovision') {
    // WHY(DEWEY-COLECOVISION-CONTRACT-01): broad ColecoVision results should
    // follow the archive evidence order: box, video, title screen, logo.
    if (mediaTypeKey === 'box front') return 0;
    if (mediaTypeKey === 'video snap') return 1;
    if (mediaTypeKey === 'screenshot game title') return 2;
    if (mediaTypeKey === 'clear logo') return 3;
  }
  if (normalizeText(platformKey) === 'mattel intellivision') {
    // WHY(DEWEY-INTELLIVISION-CONTRACT-01): Intellivision broad results should
    // follow the archive evidence order: box, video, then logo.
    if (mediaTypeKey === 'box front') return 0;
    if (mediaTypeKey === 'video snap') return 1;
    if (mediaTypeKey === 'clear logo') return 2;
  }
  if (normalizeText(platformKey) === 'wonderswan') {
    // WHY(DEWEY-WONDERSWAN-CONTRACT-01): broad WonderSwan results should
    // follow the archive evidence order: box, video, title screen, logo.
    if (mediaTypeKey === 'box front') return 0;
    if (mediaTypeKey === 'video snap') return 1;
    if (mediaTypeKey === 'screenshot game title') return 2;
    if (mediaTypeKey === 'clear logo') return 3;
  }
  if (normalizeText(platformKey) === 'wonderswan color') {
    // WHY(DEWEY-WONDERSWAN-COLOR-CONTRACT-01): broad Color results should
    // follow the archive evidence order: box, video, title screen, logo.
    if (mediaTypeKey === 'box front') return 0;
    if (mediaTypeKey === 'video snap') return 1;
    if (mediaTypeKey === 'screenshot game title') return 2;
    if (mediaTypeKey === 'clear logo') return 3;
  }
  if (normalizeText(platformKey) === 'nintendo 64') {
    // WHY(DEWEY-N64-CONTRACT-01): broad N64 results should follow the archive
    // evidence order: box, video, title screen, logo.
    if (mediaTypeKey === 'box front') return 0;
    if (mediaTypeKey === 'video snap') return 1;
    if (mediaTypeKey === 'screenshot game title') return 2;
    if (mediaTypeKey === 'clear logo') return 3;
  }
  if (normalizeText(platformKey) === 'nintendo 64 dd') {
    // WHY(DEWEY-N64DD-CONTRACT-01): 64DD has only box, video, and logo
    // coverage; title screens/carts/discs are not expected for this shelf.
    if (mediaTypeKey === 'box front') return 0;
    if (mediaTypeKey === 'video snap') return 1;
    if (mediaTypeKey === 'clear logo') return 2;
  }
  if (normalizeText(platformKey) === 'nintendo ds') {
    // WHY(DEWEY-DS-CONTRACT-01): broad DS results should follow the archive
    // evidence order: box, video, title screen, logo.
    if (mediaTypeKey === 'box front') return 0;
    if (mediaTypeKey === 'video snap') return 1;
    if (mediaTypeKey === 'screenshot game title') return 2;
    if (mediaTypeKey === 'clear logo') return 3;
  }
  if (normalizeText(platformKey) === 'nintendo switch') {
    // WHY(DEWEY-SWITCH-CONTRACT-01): Switch broad cards should use box art,
    // then title/gameplay stills, cart art, and logos; fanart stays support.
    if (mediaTypeKey === 'box front') return 0;
    if (mediaTypeKey === 'screenshot game title') return 1;
    if (mediaTypeKey === 'screenshot gameplay') return 2;
    if (mediaTypeKey === 'cart front') return 3;
    if (mediaTypeKey === 'clear logo') return 4;
  }
  if (normalizeText(platformKey) === 'nintendo wii') {
    // WHY(DEWEY-WII-CONTRACT-01): Wii broad search should follow the archive
    // evidence order: box, video, title screen, sparse disc art, then logo.
    if (mediaTypeKey === 'box front') return 0;
    if (mediaTypeKey === 'video snap') return 1;
    if (mediaTypeKey === 'screenshot game title') return 2;
    if (mediaTypeKey === 'disc') return 3;
    if (mediaTypeKey === 'clear logo') return 4;
  }
  if (normalizeText(platformKey) === 'nintendo wiiware') {
    // WHY(DEWEY-WIIWARE-CONTRACT-01): WiiWare has box/video/logo coverage
    // only; title screens and discs are not expected for broad cards.
    if (mediaTypeKey === 'box front') return 0;
    if (mediaTypeKey === 'video snap') return 1;
    if (mediaTypeKey === 'clear logo') return 2;
  }
  if (normalizeText(platformKey) === 'nintendo wii u ware') {
    // WHY(DEWEY-WII-U-WARE-CONTRACT-01): Wii U Ware is intentionally
    // logo-only; fanart support files must not outrank title evidence.
    if (mediaTypeKey === 'clear logo') return 0;
  }
  if (normalizeText(platformKey) === 'nintendo wii u vc') {
    // WHY(DEWEY-WII-U-VC-CONTRACT-01): Wii U VC has video/logo coverage only;
    // broad cards should lead with motion when a snap exists.
    if (mediaTypeKey === 'video snap') return 0;
    if (mediaTypeKey === 'clear logo') return 1;
  }
  if (normalizeText(platformKey) === 'nintendo game boy color') {
    // WHY(DEWEY-GBC-CONTRACT-01): broad GBC results should follow the archive
    // evidence order: box, video, title screen, logo; carts/gameplay are explicit.
    if (mediaTypeKey === 'box front') return 0;
    if (mediaTypeKey === 'video snap') return 1;
    if (mediaTypeKey === 'screenshot game title') return 2;
    if (mediaTypeKey === 'clear logo') return 3;
  }
  return VISUAL_OVERVIEW_PRIORITY.get(mediaTypeKey) ?? 99;
}

function bestMediaSort(left, right) {
  return (
    sourcePriority(left.source_tree) - sourcePriority(right.source_tree)
    || mediaPriority(left.media_type_key, left.platform_key || left.platform) - mediaPriority(right.media_type_key, right.platform_key || right.platform)
    || String(left.relative_path || '').localeCompare(String(right.relative_path || ''))
  );
}

function readSourceJson(sourcePath) {
  let stats;
  try {
    stats = fs.statSync(sourcePath);
  } catch (error) {
    if (error?.code === 'ENOENT') {
      throw new DeweySearchUnavailableError('Dewey art index source is missing', { sourcePath });
    }
    throw new DeweySearchUnavailableError('Dewey art index source could not be statted', {
      sourcePath,
      error: error?.message || String(error),
    });
  }

  try {
    const raw = fs.readFileSync(sourcePath, 'utf8');
    return { stats, parsed: JSON.parse(raw) };
  } catch (error) {
    throw new DeweySearchUnavailableError('Dewey art index source is malformed', {
      sourcePath,
      error: error?.message || String(error),
    });
  }
}

function sourceMeta(stats) {
  return {
    size: String(stats.size),
    mtimeMs: String(Math.trunc(stats.mtimeMs)),
    schemaVersion: SCHEMA_VERSION,
  };
}

function cacheMetaMatches(db, expected) {
  try {
    const rows = db.prepare('SELECT key, value FROM meta').all();
    const actual = Object.fromEntries(rows.map((row) => [row.key, row.value]));
    return Object.entries(expected).every(([key, value]) => actual[key] === value);
  } catch (error) {
    return false;
  }
}

function writeCacheMeta(db, expected, rowCount) {
  const insert = db.prepare('INSERT INTO meta(key, value) VALUES (?, ?)');
  for (const [key, value] of Object.entries(expected)) insert.run(key, value);
  insert.run('rowCount', String(rowCount));
  insert.run('builtAt', new Date().toISOString());
}

function createSchema(db) {
  db.exec(`
    CREATE TABLE meta (
      key TEXT PRIMARY KEY,
      value TEXT NOT NULL
    );
    CREATE TABLE games (
      id INTEGER PRIMARY KEY,
      title TEXT NOT NULL,
      title_key TEXT NOT NULL,
      compact_title_key TEXT NOT NULL,
      platform TEXT NOT NULL,
      platform_key TEXT NOT NULL,
      publisher TEXT NOT NULL,
      developer TEXT NOT NULL,
      year TEXT NOT NULL,
      genre TEXT NOT NULL,
      cpu TEXT NOT NULL,
      resolution TEXT NOT NULL,
      description TEXT NOT NULL,
      tags_json TEXT NOT NULL,
      tags_text TEXT NOT NULL,
      era TEXT NOT NULL,
      era_description TEXT NOT NULL,
      series TEXT NOT NULL,
      max_players TEXT NOT NULL,
      image TEXT NOT NULL,
      media_type_displayed TEXT NOT NULL,
      resolved_image_type_key TEXT NOT NULL,
      source TEXT NOT NULL,
      source_type TEXT NOT NULL,
      is_local_artwork INTEGER NOT NULL,
      source_path TEXT NOT NULL,
      media_options_json TEXT NOT NULL
    );
    CREATE INDEX games_title_key_idx ON games(title_key);
    CREATE INDEX games_compact_title_key_idx ON games(compact_title_key);
    CREATE INDEX games_platform_key_idx ON games(platform_key);
    CREATE VIRTUAL TABLE game_fts USING fts5(
      title,
      title_key,
      platform,
      tags_text,
      tokenize='trigram'
    );
  `);
}

function recordsFromSource(parsed) {
  if (Array.isArray(parsed)) return parsed;
  if (Array.isArray(parsed?.entries)) return parsed.entries;
  if (Array.isArray(parsed?.games)) return parsed.games;
  if (parsed?.items && typeof parsed.items === 'object') {
    return Object.entries(parsed.items).map(([sourcePath, entry]) => ({ sourcePath, ...entry }));
  }
  if (parsed?.games && typeof parsed.games === 'object') {
    return Object.values(parsed.games);
  }
  throw new DeweySearchUnavailableError('Dewey art index source has an unsupported shape');
}

function firstString(...values) {
  for (const value of values) {
    const cleaned = String(value ?? '').trim();
    if (cleaned) return cleaned;
  }
  return '';
}

function bestImageFromBuckets(images = {}) {
  if (!images || typeof images !== 'object' || Array.isArray(images)) return null;
  const candidates = [];
  for (const [bucketKey, bucketValue] of Object.entries(images)) {
    const entries = Array.isArray(bucketValue) ? bucketValue : [bucketValue];
    for (const entry of entries) {
      if (!entry) continue;
      const image = typeof entry === 'string' ? { path: entry } : entry;
      const relativePath = normalizePathSlashes(firstString(image.path, image.relative_path, image.url));
      if (!relativePath) continue;
      const mediaTypeKey = normalizeMediaType(firstString(
        image.media_type_key,
        image.media_type,
        image.image_type,
        image.folder,
        bucketKey,
      ));
      candidates.push({
        relativePath,
        mediaTypeKey,
        sourceTree: firstString(image.source_tree, image.sourceTree, 'dewey_artwork'),
      });
    }
  }
  return candidates.sort((left, right) => bestMediaSort({
    source_tree: left.sourceTree,
    media_type_key: left.mediaTypeKey,
    relative_path: left.relativePath,
  }, {
    source_tree: right.sourceTree,
    media_type_key: right.mediaTypeKey,
    relative_path: right.relativePath,
  }))[0] || null;
}

function normalizeRawRecord(raw = {}) {
  const rawTitle = firstString(raw.title, raw.game_title, raw.gameTitle, raw.name, raw.raw_title);
  const rawPlatform = firstString(raw.platform, raw.platform_name, raw.platformName);
  const platform = canonicalReadyArchivePlatform(rawPlatform);
  const title = displayTitleForRawRecord(rawTitle, platform);
  const bucketImage = bestImageFromBuckets(raw.images);
  const relativePath = normalizePathSlashes(firstString(
    raw.relative_path,
    raw.path,
    raw.image,
    raw.image_path,
    raw.sourcePath,
    bucketImage?.relativePath,
  ));
  const mediaTypeKey = normalizeMediaType(firstString(
    raw.media_type_key,
    raw.image_type_key,
    raw.mediaTypeKey,
    raw.media_type,
    raw.image_type,
    raw.mediaTypeDisplayed,
    bucketImage?.mediaTypeKey,
  ));
  const rawTitleKey = firstString(raw.title_key, raw.titleKey, rawTitle);
  const titleKeySource = ['commodore amiga cd32', 'microsoft ms dos', 'atari st', 'apple ii', 'sinclair zx spectrum', 'amstrad cpc', 'sharp x68000', 'microsoft windows 3 x', 'microsoft msx', 'microsoft msx2', 'microsoft msx2 plus', 'nec turbografx cd', 'sega cd', 'sega saturn', 'atari jaguar', 'panasonic 3do', 'tandy trs 80 color computer', 'microsoft xbox 360', 'microsoft xbox', 'sega master system', 'sega game gear', 'colecovision', 'mattel intellivision', 'wonderswan color', 'wonderswan', 'nintendo 64 dd', 'nintendo 64', 'nintendo ds', 'nintendo switch', 'nintendo wii', 'nintendo wiiware', 'nintendo wii u ware', 'nintendo wii u vc', 'nintendo game boy color'].includes(normalizeText(platform))
    ? title
    : displayTitleForRawRecord(rawTitleKey, platform) || title;
  const titleKey = normalizeText(titleKeySource);

  if (!title || !titleKey || !platform) return null;

  const tags = Array.isArray(raw.tags) ? raw.tags.map((tag) => String(tag || '').trim()).filter(Boolean) : [];
  for (const tag of [rawTitle, rawTitleKey]) {
    const cleanTag = String(tag || '').trim();
    if (cleanTag && !tags.includes(cleanTag)) tags.push(cleanTag);
  }
  const mediaKind = firstString(raw.media_kind, raw.kind);
  const sourceTree = firstString(raw.source_tree, raw.sourceTree, raw.source, relativePath.startsWith('LaunchBox/') ? 'launchbox_images' : 'dewey_artwork');

  return {
    title,
    title_key: titleKey,
    compact_title_key: compactText(titleKey),
    platform,
    platform_key: normalizeText(platform),
    publisher: firstString(raw.publisher),
    developer: firstString(raw.developer),
    year: firstString(raw.year, raw.releaseYear, raw.release_year),
    genre: firstString(raw.genre),
    cpu: firstString(raw.cpu),
    resolution: firstString(raw.resolution),
    description: firstString(raw.description, raw.notes, raw.overview),
    tags,
    tags_text: tags.join(' '),
    era: firstString(raw.era),
    era_description: firstString(raw.eraDescription, raw.era_description),
    series: firstString(raw.series),
    max_players: firstString(raw.max_players, raw.maxPlayers),
    image: mediaKind === 'video' ? '' : buildLocalMediaUrl(relativePath),
    media_type_key: mediaTypeKey,
    media_type_displayed: displayMediaType(mediaTypeKey, platform),
    source: sourceTree || 'dewey_artwork',
    source_type: 'local',
    is_local_artwork: 1,
    relative_path: relativePath,
  };
}

function titleKeyAliasRowsForRawRecord(row = {}) {
  const isReadyArchivePlatform = READY_ARCHIVE_PLATFORM_KEY_SET.has(normalizeReadyArchiveText(row.platform_key));
  if (!isReadyArchivePlatform && row.platform_key !== 'nec turbografx cd' && row.platform_key !== 'sega cd' && row.platform_key !== 'sega saturn' && row.platform_key !== 'atari jaguar' && row.platform_key !== 'panasonic 3do' && row.platform_key !== 'tandy trs 80 color computer' && row.platform_key !== 'microsoft xbox 360' && row.platform_key !== 'microsoft xbox' && row.platform_key !== 'sega master system' && row.platform_key !== 'sega game gear' && row.platform_key !== 'colecovision' && row.platform_key !== 'mattel intellivision' && row.platform_key !== 'wonderswan color' && row.platform_key !== 'wonderswan' && row.platform_key !== 'sony psp minis' && row.platform_key !== 'sony psp' && row.platform_key !== 'nintendo 64 dd' && row.platform_key !== 'nintendo 64' && row.platform_key !== 'nintendo ds' && row.platform_key !== 'nintendo switch' && row.platform_key !== 'nintendo wii' && row.platform_key !== 'nintendo wiiware' && row.platform_key !== 'nintendo wii u ware' && row.platform_key !== 'nintendo wii u vc' && row.platform_key !== 'nintendo game boy color') return [];

  const aliases = new Set();
  const addAlias = (value = '') => {
    const alias = normalizeText(value);
    if (alias && alias.length >= 3 && alias !== row.title_key) aliases.add(alias);
  };

  if (isReadyArchivePlatform) {
    // WHY(DEWEY-READY-ARCHIVE-BATCH-01): the remaining ready shelves share
    // region/version suffix cleanup but do not need bespoke title exceptions.
    const cleaned = cleanupReadyArchiveTitle(row.title || '');
    addAlias(cleaned);
    addAlias(stripLeadingArticle(cleaned));
    addAlias(cleaned.split(/\s+-\s+/)[0]);
    addAlias(String(row.title || '').split(/\s+-\s+/)[0]);
    if (row.platform_key === 'gog com') {
      // WHY(DEWEY-GOG-CONTRACT-01): Search V2 drops filler articles from
      // user text; GOG titles like "Beneath a Steel Sky" still need a match.
      addAlias(normalizeText(cleaned).split(/\s+/).filter(token => !['a', 'an', 'the'].includes(token)).join(' '));
    }
  }

  if (row.platform_key === 'nec turbografx cd') {
    // WHY(DEWEY-TURBOGRAFX-CD-CONTRACT-01): TG-CD filenames often include
    // subtitles/CD suffixes, while natural questions use the lead title.
    addAlias(String(row.title || '').split(/\s+-\s+/)[0]);
    addAlias(String(row.title || '').replace(/\s+(?:cd|cd\s*rom\s*2|super\s+cd\s*rom\s*2)$/i, ''));
  }

  if (row.platform_key === 'sega cd') {
    // WHY(DEWEY-SEGA-CD-CONTRACT-01): Sega CD archive rows can include dump
    // tags and disc variants; natural asks normally use the clean lead title.
    const cleaned = cleanupSegaCdDisplayTitle(row.title || '');
    addAlias(cleaned);
    addAlias(stripLeadingArticle(cleaned));
    addAlias(cleaned.split(/\s+-\s+/)[0]);
    addAlias(String(row.title || '').split(/\s+-\s+/)[0]);
  }

  if (row.platform_key === 'sega saturn') {
    // WHY(DEWEY-SATURN-CONTRACT-01): Saturn rows can include disc/region tags
    // and stylized titles; natural asks usually use the clean lead title.
    const cleaned = cleanupSegaSaturnDisplayTitle(row.title || '');
    addAlias(cleaned);
    addAlias(stripLeadingArticle(cleaned));
    addAlias(cleaned.split(/\s+-\s+/)[0]);
    addAlias(String(row.title || '').split(/\s+-\s+/)[0]);
    if (/^nights\s+into\s+dreams\b/i.test(cleaned)) addAlias('NiGHTS into Dreams');
  }

  if (row.platform_key === 'atari jaguar') {
    // WHY(DEWEY-JAGUAR-CONTRACT-01): Jaguar rows need region-free aliases and
    // Alien vs./vs punctuation tolerance without broadening into Jaguar CD.
    const cleaned = cleanupAtariJaguarDisplayTitle(row.title || '');
    addAlias(cleaned);
    addAlias(stripLeadingArticle(cleaned));
    addAlias(cleaned.split(/\s+-\s+/)[0]);
    addAlias(String(row.title || '').split(/\s+-\s+/)[0]);
    if (/^alien\s+vs\s+predator\b/i.test(cleaned)) addAlias('Alien vs. Predator');
  }

  if (row.platform_key === 'panasonic 3do') {
    // WHY(DEWEY-3DO-CONTRACT-01): 3DO rows need region/disc-free aliases and
    // BladeForce/Blade Force tolerance without broadening into M2 hardware.
    const cleaned = cleanupPanasonic3doDisplayTitle(row.title || '');
    addAlias(cleaned);
    addAlias(stripLeadingArticle(cleaned));
    addAlias(cleaned.split(/\s+-\s+/)[0]);
    addAlias(String(row.title || '').split(/\s+-\s+/)[0]);
    if (/^blade force\b/i.test(cleaned)) addAlias('BladeForce');
    if (/^brain dead 13\b/i.test(cleaned)) addAlias('Brain Dead 13');
  }

  if (row.platform_key === 'tandy trs 80 color computer') {
    // WHY(DEWEY-TANDY-COCO-CONTRACT-01): CoCo rows need catalog/publisher-free
    // aliases and Mega-Bug/Megabug tolerance without accepting bare CoCo.
    const cleaned = cleanupTandyCocoDisplayTitle(row.title || '');
    addAlias(cleaned);
    addAlias(stripLeadingArticle(cleaned));
    addAlias(cleaned.split(/\s+-\s+/)[0]);
    addAlias(String(row.title || '').split(/\s+-\s+/)[0]);
    if (/^mega-bug\b/i.test(cleaned)) addAlias('Megabug');
  }

  if (row.platform_key === 'microsoft xbox') {
    // WHY(DEWEY-XBOX-CONTRACT-01): Xbox rows carry region suffixes and common
    // punctuation variants; natural asks often use clean lead/subtitle text.
    const cleaned = cleanupMicrosoftXboxDisplayTitle(row.title || '');
    addAlias(cleaned);
    addAlias(stripLeadingArticle(cleaned));
    // WHY(DEWEY-XBOX-CONTRACT-01): broad lead-title aliases are unsafe for
    // sequel-heavy Xbox franchises; keep full cleaned aliases instead.
    if (/^halo\s+-\s+combat\s+evolved\b/i.test(cleaned)) addAlias('Halo Combat Evolved');
  }

  if (row.platform_key === 'microsoft xbox 360') {
    // WHY(DEWEY-XBOX360-CONTRACT-01): Xbox 360 rows use region folders and
    // underscore punctuation; aliases should help exact titles without
    // collapsing sequel-heavy franchises to a broad lead word.
    const cleaned = cleanupMicrosoftXbox360DisplayTitle(row.title || '');
    addAlias(cleaned);
    addAlias(stripLeadingArticle(cleaned));
    if (/^halo\s+reach\b/i.test(cleaned)) addAlias('Halo Reach');
    if (/^dante'?s\s+inferno\b/i.test(cleaned)) addAlias("Dante's Inferno");
    if (/^fable\s+ii\b/i.test(cleaned)) addAlias('Fable II');
  }

  if (row.platform_key === 'sega master system') {
    // WHY(DEWEY-MASTER-SYSTEM-CONTRACT-01): common SMS questions use short
    // lead names such as "Alex Kidd" or "Wonder Boy III" for longer shelf titles.
    addAlias(String(row.title || '').split(/\s+-\s+/)[0]);
    if (/^alex kidd in miracle world\b/i.test(row.title || '')) addAlias('Alex Kidd');
  }

  if (row.platform_key === 'sega game gear') {
    // WHY(DEWEY-GAME-GEAR-CONTRACT-01): Game Gear filenames carry region and
    // version suffixes; natural questions usually use the lead title.
    addAlias(String(row.title || '').split(/\s+-\s+/)[0]);
  }

  if (row.platform_key === 'colecovision') {
    // WHY(DEWEY-COLECOVISION-CONTRACT-01): arcade-port punctuation and
    // subtitles should not stop natural lead-title queries from matching.
    addAlias(String(row.title || '').split(/\s+-\s+/)[0]);
  }

  if (row.platform_key === 'mattel intellivision') {
    // WHY(DEWEY-INTELLIVISION-CONTRACT-01): Intellivision rows include
    // punctuation/casing variants that natural title queries often omit.
    const cleaned = cleanupMattelIntellivisionDisplayTitle(row.title || '');
    addAlias(cleaned);
    addAlias(stripLeadingArticle(cleaned));
    addAlias(cleaned.replace(/\s+-\s+/g, ' '));
    addAlias(cleaned.split(/\s+-\s+/)[0]);
    addAlias(String(row.title || '').split(/\s+-\s+/)[0]);
    addAlias(cleaned.replace(/\bD&D\b/gi, 'Dungeons & Dragons'));
    addAlias(cleaned.replace(/\bD&D\b/gi, 'D and D'));
    addAlias(cleaned.replace(/\bDungeons\s+&\s+Dragons\b/gi, 'D&D'));
    addAlias(cleaned.replace(/\bBurgerTime\b/gi, 'Burger Time'));
    addAlias(cleaned.replace(/\bQ\*bert\b/gi, 'Q-bert'));
  }

  if (row.platform_key === 'wonderswan') {
    // WHY(DEWEY-WONDERSWAN-CONTRACT-01): base WonderSwan stems include
    // Japanese subtitles and platform suffixes; natural asks use short names.
    const withoutPlatformSuffix = String(row.title || '').replace(/\s+for\s+wonder\s*swan\b/i, '').trim();
    addAlias(withoutPlatformSuffix);
    addAlias(withoutPlatformSuffix.split(/\s+-\s+/)[0]);
    addAlias(String(row.title || '').split(/\s+-\s+/)[0]);
    if (/^kaze no klonoa\b/i.test(row.title || '')) addAlias('Klonoa Moonlight Museum');
    if (/^chocobo no fushigi na dungeon\b/i.test(row.title || '')) addAlias('Chocobo');
    if (/^gun\s*pey\b/i.test(row.title || '')) addAlias('GunPey');
  }

  if (row.platform_key === 'wonderswan color') {
    // WHY(DEWEY-WONDERSWAN-COLOR-CONTRACT-01): Color stems include
    // platform-version labels and punctuation variants absent from user asks.
    const withoutVersionSuffix = String(row.title || '')
      .replace(/\s+-\s+ver\.?\s+wonder\s*swan\s*color\b/i, '')
      .replace(/\s+for\s+wonder\s*swan\s*color\b/i, '')
      .trim();
    addAlias(withoutVersionSuffix);
    addAlias(withoutVersionSuffix.split(/\s+-\s+/)[0]);
    addAlias(String(row.title || '').split(/\s+-\s+/)[0]);
    if (/^dicing knight(?:\.| period)?\b/i.test(row.title || '')) addAlias('Dicing Knight');
  }

  if (row.platform_key === 'sony psp minis') {
    // WHY(DEWEY-PSP-MINIS-CONTRACT-01): Minis runtime rows can carry subtitle
    // punctuation; natural asks commonly omit colons while naming the platform.
    addAlias(String(row.title || '').replace(/\s*:\s*/g, ' '));
    addAlias(String(row.title || '').split(/\s+-\s+/)[0]);
  }

  if (row.platform_key === 'sony psp') {
    // WHY(DEWEY-PSP-CONTRACT-01): PSP has sequel-heavy installed metadata, so
    // only known natural series contractions are added instead of broad prefixes.
    addAlias(String(row.title || '').replace(/\s*:\s*/g, ' '));
    if (/^god\s+of\s+war\s*:/i.test(row.title || '')) addAlias('God of War');
  }

  if (row.platform_key === 'nintendo 64') {
    // WHY(DEWEY-N64-CONTRACT-01): N64 stems include numeric prefixes,
    // underscore separators, and article/subtitle forms users often simplify.
    const cleaned = cleanupNintendo64DisplayTitle(row.title || '');
    addAlias(cleaned);
    addAlias(stripLeadingArticle(cleaned));
    addAlias(cleaned.split(/\s+-\s+/)[0]);
    addAlias(String(row.title || '').split(/\s+-\s+/)[0]);
    if (/^007\s+-\s+goldeneye\b/i.test(cleaned)) addAlias('GoldenEye');
  }

  if (row.platform_key === 'nintendo 64 dd') {
    // WHY(DEWEY-N64DD-CONTRACT-01): the tiny 64DD archive needs explicit
    // natural aliases for spaced product spellings and localized Doshin names.
    const cleaned = cleanupNintendo64DdDisplayTitle(row.title || '');
    addAlias(cleaned);
    addAlias(cleaned.split(/\s+-\s+/)[0]);
    if (/^sim\s*city\s*64\b/i.test(cleaned)) addAlias('SimCity 64');
    if (/^randnet\s*dd\s+disk\b/i.test(cleaned)) addAlias('Randnet DD Disk');
    if (/^kyojin no doshin$/i.test(cleaned)) addAlias('Doshin the Giant');
  }

  if (row.platform_key === 'nintendo ds') {
    // WHY(DEWEY-DS-CONTRACT-01): DS archive rows can end with DS, carry
    // region punctuation, or use Pokemon/Pokémon variants users mix freely.
    const cleaned = cleanupNintendoDsDisplayTitle(row.title || '');
    addAlias(cleaned);
    addAlias(stripLeadingArticle(cleaned));
    addAlias(cleaned.split(/\s+-\s+/)[0]);
    addAlias(String(row.title || '').split(/\s+-\s+/)[0]);
    addAlias(cleaned.replace(/\bds\b$/i, '').trim());
    addAlias(cleaned.replace(/\bPokemon\b/gi, 'Pokémon'));
    addAlias(cleaned.replace(/\bPokémon\b/gi, 'Pokemon'));
  }

  if (row.platform_key === 'nintendo switch') {
    // WHY(DEWEY-SWITCH-CONTRACT-01): Switch rows can include platform suffixes
    // and punctuation-heavy subtitles; natural asks usually use clean names.
    const cleaned = cleanupNintendoSwitchDisplayTitle(row.title || '');
    addAlias(cleaned);
    addAlias(stripLeadingArticle(cleaned));
    addAlias(cleaned.split(/\s+-\s+/)[0]);
    addAlias(cleaned.replace(/\b(?:nintendo\s+)?switch\b$/i, '').trim());
  const zeldaMatch = cleaned.match(/^the\s+legend\s+of\s+zelda\s+-\s+(.+)$/i);
  if (zeldaMatch) {
    addAlias(`The Legend of Zelda ${zeldaMatch[1]}`);
    addAlias(`Legend of Zelda ${zeldaMatch[1]}`);
    addAlias(`Zelda ${zeldaMatch[1]}`);
    addAlias(zeldaMatch[1]);
  }
}

  if (row.platform_key === 'nintendo wii') {
    // WHY(DEWEY-WII-CONTRACT-01): Wii filenames carry subtitle separators and
    // disc-marker suffixes; natural questions often omit punctuation/articles.
    const cleaned = cleanupNintendoWiiDisplayTitle(row.title || '');
    addAlias(cleaned);
    addAlias(stripLeadingArticle(cleaned));
    addAlias(cleaned.split(/\s+-\s+/)[0]);
    addAlias(cleaned.replace(/\bwii\b$/i, '').trim());
    const zeldaMatch = cleaned.match(/^the\s+legend\s+of\s+zelda\s+-\s+(.+)$/i);
    if (zeldaMatch) {
      addAlias(`The Legend of Zelda ${zeldaMatch[1]}`);
      addAlias(`Legend of Zelda ${zeldaMatch[1]}`);
      addAlias(`Zelda ${zeldaMatch[1]}`);
    }
  }

  if (row.platform_key === 'nintendo wiiware') {
    // WHY(DEWEY-WIIWARE-CONTRACT-01): WiiWare rows are region-tagged
    // downloadable titles; natural asks often omit suffixes and punctuation.
    const cleaned = cleanupNintendoWiiWareDisplayTitle(row.title || '');
    addAlias(cleaned);
    addAlias(stripLeadingArticle(cleaned));
    addAlias(cleaned.split(/\s+-\s+/)[0]);
    addAlias(cleaned.replace(/\b(?:nintendo\s+)?wii\s*ware\b$/i, '').trim());
    addAlias(cleaned.replace(/\brebirth\b/gi, 'Re Birth'));
    addAlias(cleaned.replace(/\bre\s+birth\b/gi, 'ReBirth'));
  }

  if (row.platform_key === 'nintendo wii u ware') {
    // WHY(DEWEY-WII-U-WARE-CONTRACT-01): logo-only Wii U Ware rows need
    // title aliases from stems because there is no richer per-title media set.
    const cleaned = cleanupNintendoWiiUWareDisplayTitle(row.title || '');
    addAlias(cleaned);
    addAlias(stripLeadingArticle(cleaned));
    addAlias(cleaned.split(/\s+-\s+/)[0]);
    addAlias(cleaned.replace(/\b(?:nintendo\s+)?wii\s*u\s*ware\b$/i, '').trim());
  }

  if (row.platform_key === 'nintendo wii u vc') {
    // WHY(DEWEY-WII-U-VC-CONTRACT-01): VC stems include source-console tags,
    // while users ask for the title plus Wii U VC platform wording.
    const cleaned = cleanupNintendoWiiUVcDisplayTitle(row.title || '');
    addAlias(cleaned);
    addAlias(stripLeadingArticle(cleaned));
    addAlias(cleaned.split(/\s+-\s+/)[0]);
    addAlias(cleaned.replace(/\b(?:nintendo\s+)?wii\s*u\s*(?:vc|virtual\s+console)\b$/i, '').trim());
    const zeldaMatch = cleaned.match(/^the\s+legend\s+of\s+zelda\s+-\s+(.+)$/i);
    if (zeldaMatch) {
      addAlias(`The Legend of Zelda ${zeldaMatch[1]}`);
      addAlias(`Legend of Zelda ${zeldaMatch[1]}`);
      addAlias(`Zelda ${zeldaMatch[1]}`);
    }
  }

  if (row.platform_key === 'nintendo game boy color') {
    // WHY(DEWEY-GBC-CONTRACT-01): GBC rows mix Pokemon accent forms, DX
    // suffixes, and Zelda subtitles that users often ask for without punctuation.
    const cleaned = cleanupNintendoGameBoyColorDisplayTitle(row.title || '');
    addAlias(cleaned);
    addAlias(stripLeadingArticle(cleaned));
    addAlias(cleaned.split(/\s+-\s+/)[0]);
    if (/^pokemon\s+(.+?)\s+version$/i.test(cleaned)) {
      addAlias(cleaned.replace(/\s+version$/i, ''));
    }
    const zeldaMatch = cleaned.match(/^the\s+legend\s+of\s+zelda\s+-\s+(.+)$/i);
    if (zeldaMatch) {
      const compactSubtitle = zeldaMatch[1].replace(/\bof\b/gi, '').replace(/\s+/g, ' ').trim();
      addAlias(`The Legend of Zelda ${zeldaMatch[1]}`);
      addAlias(`Legend of Zelda ${zeldaMatch[1]}`);
      addAlias(`Zelda ${zeldaMatch[1]}`);
      addAlias(`Zelda ${compactSubtitle}`);
    }
  }

  return Array.from(aliases).map(alias => ({
    ...row,
    title_key: alias,
    compact_title_key: compactText(alias),
  }));
}

function mergeRecord(existing, candidate) {
  if (!existing) return { ...candidate, media_options: [candidate] };

  const mediaOptions = [...existing.media_options, candidate].sort(bestMediaSort);
  const best = mediaOptions[0];

  return {
    ...existing,
    publisher: existing.publisher || candidate.publisher,
    developer: existing.developer || candidate.developer,
    year: existing.year || candidate.year,
    genre: existing.genre || candidate.genre,
    cpu: existing.cpu || candidate.cpu,
    resolution: existing.resolution || candidate.resolution,
    description: existing.description || candidate.description,
    tags: Array.from(new Set([...existing.tags, ...candidate.tags])),
    tags_text: Array.from(new Set([...existing.tags, ...candidate.tags])).join(' '),
    era: existing.era || candidate.era,
    era_description: existing.era_description || candidate.era_description,
    series: existing.series || candidate.series,
    max_players: existing.max_players || candidate.max_players,
    image: best.image || existing.image,
    media_type_key: best.media_type_key || existing.media_type_key,
    media_type_displayed: best.media_type_displayed || existing.media_type_displayed,
    source: best.source || existing.source,
    source_type: best.source_type || existing.source_type,
    is_local_artwork: best.is_local_artwork ?? existing.is_local_artwork,
    relative_path: best.relative_path || existing.relative_path,
    media_options: mediaOptions,
  };
}

function canonicalRows(parsed) {
  const grouped = new Map();
  for (const raw of recordsFromSource(parsed)) {
    const normalized = normalizeRawRecord(raw);
    if (!normalized) continue;
    for (const row of [normalized, ...titleKeyAliasRowsForRawRecord(normalized)]) {
      const key = `${row.platform_key}|${row.title_key}`;
      grouped.set(key, mergeRecord(grouped.get(key), row));
    }
  }
  return Array.from(grouped.values());
}

function insertRows(db, rows) {
  const insertGame = db.prepare(`
    INSERT INTO games (
      title, title_key, compact_title_key, platform, platform_key, publisher, developer,
      year, genre, cpu, resolution, description, tags_json, tags_text, era, era_description,
      series, max_players, image, media_type_displayed, resolved_image_type_key, source,
      source_type, is_local_artwork, source_path, media_options_json
    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
  `);
  const insertFts = db.prepare(`
    INSERT INTO game_fts(rowid, title, title_key, platform, tags_text)
    VALUES (?, ?, ?, ?, ?)
  `);

  db.exec('BEGIN');
  try {
    for (const row of rows) {
      const result = insertGame.run(
        row.title,
        row.title_key,
        row.compact_title_key,
        row.platform,
        row.platform_key,
        row.publisher,
        row.developer,
        row.year,
        row.genre,
        row.cpu,
        row.resolution,
        row.description,
        JSON.stringify(row.tags),
        row.tags_text,
        row.era,
        row.era_description,
        row.series,
        row.max_players,
        row.image,
        row.media_type_displayed,
        row.media_type_key,
        row.source,
        row.source_type,
        row.is_local_artwork,
        row.relative_path,
        JSON.stringify(row.media_options || []),
      );
      insertFts.run(Number(result.lastInsertRowid), row.title, row.title_key, row.platform, row.tags_text);
    }
    db.exec('COMMIT');
  } catch (error) {
    db.exec('ROLLBACK');
    throw error;
  }
}

async function buildCatalog(sourcePath, cachePath) {
  const { DatabaseSync } = await loadSqliteModule();
  const { stats, parsed } = readSourceJson(sourcePath);
  const rows = canonicalRows(parsed);
  if (!rows.length) {
    throw new DeweySearchUnavailableError('Dewey art index source produced no searchable rows', { sourcePath });
  }

  fs.mkdirSync(path.dirname(cachePath), { recursive: true });
  const tempPath = `${cachePath}.tmp-${process.pid}-${Date.now()}`;
  if (fs.existsSync(tempPath)) fs.rmSync(tempPath, { force: true });

  const db = new DatabaseSync(tempPath);
  try {
    createSchema(db);
    insertRows(db, rows);
    writeCacheMeta(db, sourceMeta(stats), rows.length);
    db.close();
    fs.renameSync(tempPath, cachePath);
  } catch (error) {
    try {
      db.close();
    } catch {
      // Best-effort cleanup below removes the temporary cache even when sqlite is already closed.
    }
    if (fs.existsSync(tempPath)) fs.rmSync(tempPath, { force: true });
    throw error;
  }
}

async function openCatalog(options = {}) {
  const sourcePath = getConfiguredSourcePath(options);
  const cachePath = getConfiguredCachePath(options);
  const cacheKey = `${sourcePath}|${cachePath}`;
  const existing = catalogCache.get(cacheKey);
  if (existing) return existing;

  const { DatabaseSync } = await loadSqliteModule();
  const sourceStats = fs.existsSync(sourcePath) ? fs.statSync(sourcePath) : null;
  if (!sourceStats) {
    throw new DeweySearchUnavailableError('Dewey art index source is missing', { sourcePath });
  }

  const expectedMeta = sourceMeta(sourceStats);
  let db = null;
  if (fs.existsSync(cachePath)) {
    db = new DatabaseSync(cachePath);
    if (!cacheMetaMatches(db, expectedMeta)) {
      db.close();
      db = null;
    }
  }

  if (!db) {
    await buildCatalog(sourcePath, cachePath);
    db = new DatabaseSync(cachePath);
  }

  const cached = { db, sourcePath, cachePath };
  catalogCache.set(cacheKey, cached);
  return cached;
}

function stripMediaWords(query = '', protectedPlatformAlias = '') {
  const normalized = stripQueryWrapper(query);
  const protectedAlias = normalizeText(protectedPlatformAlias);
  const placeholder = 'deweyplatformaliasplaceholder';
  const mediaWordSource = protectedAlias
    ? normalized.replace(new RegExp(`(^|\\s)${escapeRegExp(protectedAlias)}(?=\\s|$)`, 'g'), `$1${placeholder}`)
    : normalized;
  const withoutMediaWords = mediaWordSource
    .split(/\s+/)
    .filter((token) => token && !MEDIA_REQUEST_WORDS.has(token))
    .join(' ')
    .trim();
  return withoutMediaWords
    // WHY(DEWEY-MSX2PLUS-CONTRACT-01): media-type suffixes like "logo" should
    // choose the card type, not become part of the archive title key.
    .replace(/\s+(?:clear\s+logo|logos?|box\s+front|box(?:\s+art)?|video(?:\s+snap)?|gameplay(?:\s+(?:video|screenshots?|screen\s+shot))?|title\s+screen|screenshots?|screen\s+shot|disc|disk|cart(?:ridge)?(?:\s+front)?|arcade\s+marquee|marquee)$/i, '')
    // WHY(DEWEY-PS2-KB-02): "box art for God of War PS2" should drop the
    // media connector, but "God of War" and "Need for Speed" must keep it.
    .replace(/^(?:of|for|from)\s+/i, '')
    .replace(/\s+(?:of|for|from)$/i, '')
    // WHY(DEWEY-DOSBOX-CONTRACT-01): DOS Box contains the "box" media word;
    // protect the platform alias so suffix cleanup does not leave a fake DOS title.
    .replace(new RegExp(`\\b${placeholder}\\b`, 'g'), protectedAlias)
    .trim();
}

function stripQueryWrapper(query = '') {
  // WHY(DEWEY-HANDOFF): cloud fallback queries arrive as "tell me about X"; V2 needs the archive title, not the conversation wrapper.
  return normalizeText(query).replace(QUERY_WRAPPER_RE, '').trim();
}

function iconicAliasForSubject(subject = '') {
  const normalized = normalizeText(subject);
  const withoutArticle = normalized.replace(LEADING_ARTICLE_RE, '');
  const candidates = [
    normalized,
    compactText(normalized),
    withoutArticle,
    compactText(withoutArticle),
  ].filter(Boolean);
  for (const candidate of candidates) {
    const iconic = ICONIC_TITLE_ALIASES.get(candidate);
    if (iconic) return iconic;
  }
  return null;
}

function isFillerOnlySubject(subject = '') {
  const tokens = normalizeText(subject).split(/\s+/).filter(Boolean);
  return tokens.length === 0 || tokens.every((token) => FILLER_SUBJECT_WORDS.has(token));
}

function extractPlatformHint(query = '') {
  const rawQuery = String(query || '');
  const normalized = normalizeText(query);
  for (const entry of PLATFORM_ALIASES) {
    const aliases = entry.aliases
      .map((alias) => normalizeText(alias))
      // WHY(DEWEY-SEARCH-V2): longer aliases such as "Bandai WonderSwan" must
      // win before their shorter suffix aliases so subject cleanup is exact.
      .sort((left, right) => right.length - left.length);
    for (const aliasKey of aliases) {
      if (entry.platform === 'Sony Playstation' && PS1_EXCLUDED_PLATFORM_HINT_RE.test(normalized)) {
        // WHY(DEWEY-PS1-KB-03): PS2/PS3/PSP/Minis/Vita are separate libraries; the
        // generic PlayStation alias must not collapse their requests into PS1.
        continue;
      }
      if (entry.platform === 'Sony PSP' && PSP_EXCLUDED_PLATFORM_HINT_RE.test(normalized)) {
        // WHY(DEWEY-PSP-CONTRACT-01): base PSP shares the PSP token with
        // Minis; only the explicit Minis contract should own those turns.
        continue;
      }
      if (entry.platform === 'NEC TurboGrafx-16' && TURBOGRAFX_EXCLUDED_PLATFORM_HINT_RE.test(normalized)) {
        // WHY(DEWEY-TURBOGRAFX-CONTRACT-02): CD/Duo NEC-family terms are
        // future libraries, not aliases for the installed TG-16 set.
        continue;
      }
      if (entry.platform === 'Commodore Amiga' && AMIGA_EXCLUDED_PLATFORM_HINT_RE.test(normalized)) {
        // WHY(DEWEY-AMIGA-CONTRACT-01): CD32/CDTV names are not aliases for
        // the base Amiga archive shelf.
        continue;
      }
      if (entry.platform === 'Sinclair ZX Spectrum' && ZX_SPECTRUM_EXCLUDED_PLATFORM_HINT_RE.test(normalized)) {
        // WHY(DEWEY-ZX-SPECTRUM-CONTRACT-01): ZX81/QL/Timex/Next are adjacent
        // Sinclair-family platforms, not aliases for the base Spectrum shelf.
        continue;
      }
      if (entry.platform === 'Amstrad CPC' && AMSTRAD_CPC_EXCLUDED_PLATFORM_HINT_RE.test(normalized)) {
        // WHY(DEWEY-AMSTRAD-CPC-CONTRACT-01): GX4000 is adjacent Amstrad
        // hardware and must not be treated as the CPC computer shelf.
        continue;
      }
      if (entry.platform === 'Sharp X68000' && SHARP_X68000_EXCLUDED_PLATFORM_HINT_RE.test(normalized)) {
        // WHY(DEWEY-SHARP-X68000-CONTRACT-01): X68/X68030 are adjacent
        // Sharp-family terms, not safe aliases for the base X68000 shelf.
        continue;
      }
      if (entry.platform === 'Microsoft Windows 3.x' && WINDOWS3X_EXCLUDED_PLATFORM_HINT_RE.test(normalized)) {
        // WHY(DEWEY-WINDOWS3X-CONTRACT-01): later/generic Windows and PC/DOS
        // family terms must not hard-lock to the Windows 3.x archive shelf.
        continue;
      }
      if (entry.platform === 'Windows' && WINDOWS_EXCLUDED_PLATFORM_HINT_RE.test(normalized)) {
        // WHY(DEWEY-WINDOWS-CONTRACT-01): broad Windows must not absorb
        // Windows 3.x, bare PC/Win, or adjacent runtime/store buckets.
        continue;
      }
      if (entry.platform === 'ScummVM' && SCUMMVM_EXCLUDED_PLATFORM_HINT_RE.test(normalized)) {
        // WHY(DEWEY-SCUMMVM-CONTRACT-01): ScummVM requires the explicit
        // runtime shelf name; genre, DOS/Windows, and launcher terms stay out.
        continue;
      }
      if (entry.platform === 'OpenBOR' && OPENBOR_EXCLUDED_PLATFORM_HINT_RE.test(normalized)) {
        // WHY(DEWEY-OPENBOR-CONTRACT-01): OpenBOR requires the explicit runtime
        // shelf name; bare BOR, brawler genre, launcher, and adjacent terms stay out.
        continue;
      }
      if (entry.platform === 'Big Fish Games' && BIG_FISH_GAMES_EXCLUDED_PLATFORM_HINT_RE.test(normalized)) {
        // WHY(DEWEY-BIG-FISH-CONTRACT-01): only full Big Fish Games shelf
        // wording locks; fish/fishing, genre, launcher, and store terms stay out.
        continue;
      }
      if (entry.platform === 'GOG.com' && GOG_EXCLUDED_PLATFORM_HINT_RE.test(normalized)) {
        // WHY(DEWEY-GOG-CONTRACT-01): GOG Galaxy/launcher/store and adjacent
        // PC runtime buckets are not aliases for the GOG.com archive shelf.
        continue;
      }
      if (entry.platform === 'DOS Box' && DOSBOX_EXCLUDED_PLATFORM_HINT_RE.test(normalized)) {
        // WHY(DEWEY-DOSBOX-CONTRACT-01): DOS Box is explicit archive media;
        // bare DOS, PC/Windows, and launcher words stay in adjacent buckets.
        continue;
      }
      if (entry.platform === 'Microsoft MS-DOS' && MSDOS_EXCLUDED_PLATFORM_HINT_RE.test(normalized)) {
        // WHY(DEWEY-DOSBOX-CONTRACT-01): DOS Box is separate from MS-DOS even
        // though the phrase contains the shorter DOS alias.
        continue;
      }
      if (entry.platform === 'PC GAMES' && PCGAMES_EXCLUDED_PLATFORM_HINT_RE.test(normalized)) {
        // WHY(DEWEY-PC-GAMES-CONTRACT-01): PC GAMES is explicit archive media;
        // Windows, DOS, Steam, PC Gun Games, and launcher words stay separate.
        continue;
      }
      if (entry.platform === 'TeknoParrot' && TEKNOPARROT_EXCLUDED_PLATFORM_HINT_RE.test(normalized)) {
        // WHY(DEWEY-TEKNOPARROT-CONTRACT-01): TeknoParrot is explicit archive
        // media; adjacent PC/runtime words must not become shelf aliases.
        continue;
      }
      if (entry.platform === 'Microsoft MSX' && MSX_EXCLUDED_PLATFORM_HINT_RE.test(normalized)) {
        // WHY(DEWEY-MSX-CONTRACT-01): MSX2/MSX2+/Turbo R are separate shelves,
        // not aliases for the base MSX archive shelf.
        continue;
      }
      if (entry.platform === 'Microsoft MSX2' && MSX2_EXCLUDED_PLATFORM_HINT_RE.test(rawQuery)) {
        // WHY(DEWEY-MSX2-CONTRACT-01): plus-bearing MSX2+ wording must be
        // guarded against the raw query string before plain MSX2 can match.
        continue;
      }
      if (entry.platform === 'Sega CD' && SEGA_CD_EXCLUDED_PLATFORM_HINT_RE.test(normalized)) {
        // WHY(DEWEY-SEGA-CD-CONTRACT-01): adjacent Sega platform words are not
        // aliases for the Sega CD/Mega CD archive shelf.
        continue;
      }
      if (entry.platform === 'Sega Saturn' && SEGA_SATURN_EXCLUDED_PLATFORM_HINT_RE.test(normalized)) {
        // WHY(DEWEY-SATURN-CONTRACT-01): adjacent Sega platforms, SS, ST-V,
        // and Saturn Gun Games are not base Saturn archive aliases.
        continue;
      }
      if (entry.platform === 'Atari Jaguar' && ATARI_JAGUAR_EXCLUDED_PLATFORM_HINT_RE.test(normalized)) {
        // WHY(DEWEY-JAGUAR-CONTRACT-01): Jaguar CD, Jaguar XJ220, bare Atari,
        // and animal/car wording are not base Jaguar archive aliases.
        continue;
      }
      if (entry.platform === 'Panasonic 3DO' && PANASONIC_3DO_EXCLUDED_PLATFORM_HINT_RE.test(normalized)) {
        // WHY(DEWEY-3DO-CONTRACT-01): M2/FZ/Panasonic/company wording is
        // adjacent hardware/company context, not the base 3DO archive shelf.
        continue;
      }
      if (entry.platform === 'Tandy TRS-80 Color Computer' && TANDY_COCO_EXCLUDED_PLATFORM_HINT_RE.test(normalized)) {
        // WHY(DEWEY-TANDY-COCO-CONTRACT-01): bare CoCo/TRS-80/Tandy and
        // Dragon-family terms are not aliases for this Color Computer shelf.
        continue;
      }
      if (entry.platform === 'Microsoft Xbox 360' && XBOX360_EXCLUDED_PLATFORM_HINT_RE.test(normalized)) {
        // WHY(DEWEY-XBOX360-CONTRACT-01): base Xbox, One/Series/XBLA, bare
        // Microsoft, and bare 360 are not aliases for the Xbox 360 shelf.
        continue;
      }
      if (entry.platform === 'Microsoft Xbox' && XBOX_EXCLUDED_PLATFORM_HINT_RE.test(normalized)) {
        // WHY(DEWEY-XBOX-CONTRACT-01): Xbox 360/One/Series/XBLA and bare
        // Microsoft are not aliases for the base Xbox archive shelf.
        continue;
      }
      if (entry.platform === 'Sega Master System' && MASTER_SYSTEM_EXCLUDED_PLATFORM_HINT_RE.test(normalized)) {
        // WHY(DEWEY-MASTER-SYSTEM-CONTRACT-01): Master System Gun Games has
        // its own archive shelf, so the base SMS contract must not consume it.
        continue;
      }
      if (entry.platform === 'ColecoVision' && COLECOVISION_EXCLUDED_PLATFORM_HINT_RE.test(normalized)) {
        // WHY(DEWEY-COLECOVISION-CONTRACT-01): ADAM and Telstar are adjacent
        // Coleco-family shelves, not aliases for the ColecoVision console.
        continue;
      }
      if (entry.platform === 'Mattel Intellivision' && MATTEL_INTELLIVISION_EXCLUDED_PLATFORM_HINT_RE.test(normalized)) {
        // WHY(DEWEY-INTELLIVISION-CONTRACT-01): Mattel/INTV/M Network/Amico
        // are family or publisher terms, not aliases for this archive shelf.
        continue;
      }
      if (entry.platform === 'WonderSwan' && WONDERSWAN_EXCLUDED_PLATFORM_HINT_RE.test(normalized)) {
        // WHY(DEWEY-WONDERSWAN-CONTRACT-01): Color/SwanCrystal/WS are adjacent
        // or unsafe terms, not aliases for the base WonderSwan archive shelf.
        continue;
      }
      if (entry.platform === 'WonderSwan Color' && WONDERSWAN_COLOR_EXCLUDED_PLATFORM_HINT_RE.test(normalized)) {
        // WHY(DEWEY-WONDERSWAN-COLOR-CONTRACT-01): WSC is safe for Color, but
        // WS/SwanCrystal must remain outside this contract.
        continue;
      }
      if (entry.platform === 'Nintendo 64' && N64_EXCLUDED_PLATFORM_HINT_RE.test(normalized)) {
        // WHY(DEWEY-N64-CONTRACT-01): 64DD and bare Nintendo wording must not
        // hard-lock to the base N64 archive shelf.
        continue;
      }
      if (entry.platform === 'Nintendo DS' && NINTENDO_DS_EXCLUDED_PLATFORM_HINT_RE.test(normalized)) {
        // WHY(DEWEY-DS-CONTRACT-01): 3DS/DSi/DSiWare/generic handheld words
        // are not aliases for the base DS archive shelf.
        continue;
      }
      if (entry.platform === 'Nintendo Switch' && NINTENDO_SWITCH_EXCLUDED_PLATFORM_HINT_RE.test(normalized)) {
        // WHY(DEWEY-SWITCH-CONTRACT-01): Switch 2/eShop/Online, bare Nintendo,
        // handheld, and UI action wording are not base Switch archive aliases.
        continue;
      }
      if (entry.platform === 'Nintendo Wii' && NINTENDO_WII_EXCLUDED_PLATFORM_HINT_RE.test(normalized)) {
        // WHY(DEWEY-WII-CONTRACT-01): Wii U/WiiWare/bare Nintendo and generic
        // motion-control wording are not aliases for the base Wii archive shelf.
        continue;
      }
      if (entry.platform === 'Nintendo WiiWare' && NINTENDO_WIIWARE_EXCLUDED_PLATFORM_HINT_RE.test(normalized)) {
        // WHY(DEWEY-WIIWARE-CONTRACT-01): base Wii, Wii U, Wii U Ware/VC,
        // bare Nintendo, and generic Wii wording are not WiiWare aliases.
        continue;
      }
      if (entry.platform === 'Nintendo Wii U Ware' && NINTENDO_WII_U_WARE_EXCLUDED_PLATFORM_HINT_RE.test(normalized)) {
        // WHY(DEWEY-WII-U-WARE-CONTRACT-01): base Wii, WiiWare, Wii U/VC,
        // bare Nintendo, and generic Wii wording are not Wii U Ware aliases.
        continue;
      }
      if (entry.platform === 'Nintendo Wii U VC' && NINTENDO_WII_U_VC_EXCLUDED_PLATFORM_HINT_RE.test(normalized)) {
        // WHY(DEWEY-WII-U-VC-CONTRACT-01): base Wii, WiiWare, Wii U Ware,
        // bare Nintendo, and base Wii U wording are not Wii U VC aliases.
        continue;
      }
      if (entry.platform === 'Nintendo Wii U' && NINTENDO_WII_U_EXCLUDED_PLATFORM_HINT_RE.test(normalized)) {
        // WHY(DEWEY-WII-U-CONTRACT-01): WiiWare, Wii U Ware/VC, base Wii,
        // and bare Nintendo are adjacent lanes, not base Wii U aliases.
        continue;
      }
      if (entry.platform === 'Nintendo Game Boy Color' && NINTENDO_GBC_EXCLUDED_PLATFORM_HINT_RE.test(normalized)) {
        // WHY(DEWEY-GBC-CONTRACT-01): GB/GBA/bare Nintendo/handheld wording
        // must not be treated as the Game Boy Color archive shelf.
        continue;
      }
      if (platformAliasMatches(normalized, aliasKey)) {
        return { platform: entry.platform, alias: aliasKey };
      }
    }
  }
  return { platform: '', alias: '' };
}

function platformAliasMatches(normalizedQuery = '', aliasKey = '') {
  if (!normalizedQuery || !aliasKey) return false;
  // WHY(DEWEY-AUDIT): compact substring checks made "business" look like "NES"; aliases must match whole normalized tokens.
  return new RegExp(`(^|\\s)${escapeRegExp(aliasKey)}(?=\\s|$)`).test(normalizedQuery);
}

function removePlatformAlias(subject = '', alias = '') {
  if (!alias) return subject;
  return normalizeText(subject)
    .replace(new RegExp(`(^|\\s)${escapeRegExp(alias)}(\\s|$)`, 'g'), ' ')
    // WHY(DEWEY-CONSOLE-CONTRACT-09): "Super Mario World on SNES" becomes a
    // title miss if the platform alias is removed but the connector remains.
    .replace(/\s+(?:on|for|from|of|in|the|a|an)\s*$/i, '')
    .replace(/\s+/g, ' ')
    .trim();
}

function escapeRegExp(value = '') {
  return String(value).replace(/[.*+?^${}()|[\]\\]/g, '\\$&');
}

function isMultiSubjectRequest(subject = '') {
  const normalized = normalizeText(subject);
  if (!normalized) return false;
  if (KNOWN_AND_TITLE_KEYS.has(normalized)) return false;
  const parts = normalized.split(/\s+(?:and|or)\s+/).map((part) => part.trim()).filter(Boolean);
  return parts.length > 1 && parts.every((part) => part.length >= 2);
}

function extractQueryIntent(query = '') {
  const trimmed = String(query || '').trim();
  if (!trimmed || NO_SEARCH_RE.test(trimmed)) {
    return { type: 'empty', reason: 'no_media_intent', subject: '' };
  }

  const platformHint = extractPlatformHint(trimmed);
  const withoutMediaWords = stripMediaWords(trimmed, platformHint.alias);
  const subject = removePlatformAlias(withoutMediaWords, platformHint.alias);

  if (!subject || isFillerOnlySubject(subject)) {
    return { type: 'empty', reason: 'titleless_media_request', subject: '', platform: platformHint.platform };
  }

  if (isMultiSubjectRequest(subject)) {
    return { type: 'ambiguous', reason: 'multi_subject', subject, platform: platformHint.platform };
  }

  const iconic = iconicAliasForSubject(subject);
  if (iconic) {
    const hasConsolePlatformLock = isConsoleContractPlatform(platformHint.platform);
    const platform = hasConsolePlatformLock ? platformHint.platform : iconic.platform;
    return {
      type: 'title',
      // WHY(DEWEY-CONSOLE-CONTRACT-03): "Pacman NES/SNES" is natural speech;
      // iconic arcade aliases must not override an explicit console lock.
      reason: hasConsolePlatformLock ? 'platform_title_request' : 'iconic_alias',
      subject: iconic.title,
      titleKey: iconic.titleKey,
      alternateTitleKeys: iconic.alternateTitleKeys || [],
      platform,
    };
  }

  return {
    type: 'title',
    reason: platformHint.platform ? 'platform_title_request' : 'title_request',
    subject,
    titleKey: normalizeText(subject),
    alternateTitleKeys: subjectTitleAliases(subject),
    platform: platformHint.platform,
  };
}

function diagnostic(reason, extra = {}) {
  return {
    items: [],
    diagnostic: {
      reason,
      ...extra,
    },
  };
}

function requestedMediaTypeKeyForQuery(query = '') {
  const normalized = normalizeText(query);
  if (!normalized) return '';
  if (/\b(?:video|videos|video snap|snap)\b/i.test(normalized)) return 'video snap';
  if (/\btitle screen\b/i.test(normalized)) return 'screenshot game title';
  if (/\bgameplay(?: screenshot| screen shot| still| image| picture| pic| photo)?\b/i.test(normalized)) return 'screenshot gameplay';
  if (/\b(?:cart|cartridge)(?: front)?\b/i.test(normalized)) return 'cart front';
  if (/\bmarquee\b/i.test(normalized)) return 'arcade marquee';
  if (/\b(?:clear logo|logo|logos)\b/i.test(normalized)) return 'clear logo';
  if (/\b(?:box art|box front|cover art|cover)\b/i.test(normalized)) return 'box front';
  if (/\b(?:disc|disk)\b/i.test(normalized)) return 'disc';
  return '';
}

function mediaOptionsForRow(row = {}) {
  try {
    const parsed = JSON.parse(row.media_options_json || '[]');
    return Array.isArray(parsed) ? parsed : [];
  } catch {
    return [];
  }
}

function selectedMediaForRow(row = {}, requestedMediaTypeKey = '') {
  if (!requestedMediaTypeKey) return null;
  const requestedKey = normalizeMediaType(requestedMediaTypeKey);
  return mediaOptionsForRow(row).find(option => normalizeMediaType(option?.media_type_key || option?.media_type_displayed) === requestedKey) || null;
}

function rowValueFromSelected(row = {}, selected = null, key = '', fallback = '') {
  if (selected && selected[key] !== undefined && selected[key] !== null && String(selected[key]).trim() !== '') return selected[key];
  return row[key] || fallback;
}

function dbRowsToItems(rows = [], query = '') {
  const requestedMediaTypeKey = requestedMediaTypeKeyForQuery(query);
  return rows.map((row) => {
    const selectedMedia = selectedMediaForRow(row, requestedMediaTypeKey);
    const isReadyArchivePlatform = READY_ARCHIVE_PLATFORM_KEY_SET.has(normalizeReadyArchiveText(row.platform_key));
    const platform = canonicalReadyArchivePlatform(row.platform || '');
    return {
      title: row.title,
      publisher: row.publisher || row.developer || '',
      year: row.year || '',
      genre: row.genre || '',
      cpu: row.cpu || '',
      resolution: row.resolution || '',
      description: row.description || '',
      tags: safeJsonArray(row.tags_json),
      era: row.era || '',
      eraDescription: row.era_description || '',
      image: rowValueFromSelected(row, selectedMedia, 'image'),
      source: rowValueFromSelected(row, selectedMedia, 'source', 'dewey_artwork'),
      series: row.series || '',
      max_players: row.max_players || '',
      mediaTypeDisplayed: rowValueFromSelected(row, selectedMedia, 'media_type_displayed'),
      isLocalArtwork: Boolean(selectedMedia?.is_local_artwork ?? row.is_local_artwork),
      resolvedImageTypeKey: selectedMedia?.media_type_key || row.resolved_image_type_key || '',
      sourceType: rowValueFromSelected(row, selectedMedia, 'source_type', 'local'),
      platform,
      mediaOnlyArchiveMatch: isReadyArchivePlatform ? true : undefined,
      playableMetadata: isReadyArchivePlatform ? false : undefined,
      knowledgeStatus: isReadyArchivePlatform ? 'archive_only' : undefined,
      playableStatus: isReadyArchivePlatform ? 'not_installed' : undefined,
      disambiguation_needed: false,
      platforms_available: [],
    };
  });
}

function safeJsonArray(value = '') {
  try {
    const parsed = JSON.parse(value || '[]');
    return Array.isArray(parsed) ? parsed : [];
  } catch {
    return [];
  }
}

function fetchExactRows(db, intent) {
  const titleKeys = [intent.titleKey, ...(intent.alternateTitleKeys || [])]
    .map(normalizeText)
    .filter(Boolean);
  const compactTitleKeys = titleKeys.map(compactText);
  if (!titleKeys.length) return [];
  const platformFilter = buildPlatformFilter(intent.platform, 'platform_key');

  const rows = [];
  const exact = db.prepare(`
    SELECT * FROM games
    WHERE (title_key = ? OR compact_title_key = ?)
      ${platformFilter.clause}
    ORDER BY source_type, title
    LIMIT 10
  `);

  for (let index = 0; index < titleKeys.length; index += 1) {
    rows.push(...exact.all(
      titleKeys[index],
      compactTitleKeys[index],
      ...platformFilter.args,
    ));
  }

  return dedupeRows(rows);
}

function buildPlatformFilter(platform = '', column = 'platform_key') {
  const platformKey = normalizeText(platform);
  if (!platformKey) return { clause: '', args: [] };
  if (isStrictArchivePlatformFilter(platform)) {
    // WHY(DEWEY-CONSOLE-CONTRACT-11): contracted console names can be nested
    // inside sibling platforms; after alias detection, the platform key is exact.
    return { clause: `AND ${column} = ?`, args: [platformKey] };
  }
  return {
    clause: `AND (${column} = ? OR ${column} LIKE ? OR ? LIKE '%' || ${column} || '%')`,
    args: [platformKey, `%${platformKey}%`, platformKey],
  };
}

function isStrictArchivePlatformFilter(platform = '') {
  const platformKey = normalizeText(platform);
  return isConsoleContractPlatform(platform) || STRICT_FUTURE_PLAYSTATION_PLATFORM_KEYS.has(platformKey);
}

function fetchFtsRows(db, subject, platform = '') {
  const query = normalizeText(subject);
  if (!query) return [];
  const platformFilter = buildPlatformFilter(platform, 'games.platform_key');
  const ftsQuery = query.length >= 3 ? query : `${query}*`;
  const rows = db.prepare(`
    SELECT games.*
    FROM game_fts
    JOIN games ON games.id = game_fts.rowid
    WHERE game_fts MATCH ?
      ${platformFilter.clause}
    LIMIT ${MAX_CANDIDATES}
  `).all(ftsQuery, ...platformFilter.args);
  return rows;
}

function fetchPlatformMissRows(db, subject) {
  const titleKey = normalizeText(subject);
  const compact = compactText(subject);
  const exact = db.prepare(`
    SELECT DISTINCT platform
    FROM games
    WHERE title_key = ? OR compact_title_key = ?
    ORDER BY platform
    LIMIT 20
  `).all(titleKey, compact);
  if (exact.length) return exact.map((row) => row.platform);

  const fts = fetchFtsRows(db, subject, '').slice(0, 20);
  return Array.from(new Set(fts.map((row) => row.platform).filter(Boolean))).sort();
}

function uniqueSortedPlatforms(rows = []) {
  return Array.from(new Set(rows.map((row) => row.platform).filter(Boolean))).sort();
}

function dedupeRows(rows = []) {
  const seen = new Set();
  const deduped = [];
  for (const row of rows) {
    const key = `${row.id}`;
    if (seen.has(key)) continue;
    seen.add(key);
    deduped.push(row);
  }
  return deduped;
}

function levenshtein(left = '', right = '') {
  const a = normalizeText(left);
  const b = normalizeText(right);
  if (a === b) return 0;
  if (!a.length) return b.length;
  if (!b.length) return a.length;

  const previous = Array.from({ length: b.length + 1 }, (_, index) => index);
  const current = Array.from({ length: b.length + 1 }, () => 0);
  for (let i = 1; i <= a.length; i += 1) {
    current[0] = i;
    for (let j = 1; j <= b.length; j += 1) {
      const cost = a[i - 1] === b[j - 1] ? 0 : 1;
      current[j] = Math.min(current[j - 1] + 1, previous[j] + 1, previous[j - 1] + cost);
    }
    for (let j = 0; j <= b.length; j += 1) previous[j] = current[j];
  }
  return previous[b.length];
}

function similarity(left = '', right = '') {
  const a = normalizeText(left);
  const b = normalizeText(right);
  if (!a || !b) return 0;
  if (a === b) return 1;
  if (compactText(a) === compactText(b)) return 0.98;
  if (a.includes(b) || b.includes(a)) return 0.9;
  const distance = levenshtein(a, b);
  return Math.max(0, 1 - distance / Math.max(a.length, b.length));
}

function scoreCandidate(intent, row) {
  let score = similarity(intent.subject, row.title_key || row.title);
  const acceptedTitleKeys = [intent.titleKey, ...(intent.alternateTitleKeys || [])]
    .map(normalizeText)
    .filter(Boolean);
  if (acceptedTitleKeys.some(key => key === row.title_key || compactText(key) === row.compact_title_key)) {
    // WHY(DEWEY-AMIGA-CONTRACT-01): "Turrican II" can exactly target an
    // archive row keyed as "Turrican 2"; alternate title keys are deliberate.
    score = Math.max(score, 0.98);
  }
  if (normalizeText(intent.platform) && normalizeText(intent.platform) === row.platform_key) {
    score = Math.min(1, score + 0.03);
  }
  return score;
}

async function judgeBorderlineCandidate() {
  // WHY(DEWEY-SEARCH-V2): until a strict JSON judge contract is approved, borderline rows fail closed.
  return { accepted: false, reason: 'llm_judge_unavailable' };
}

async function selectAcceptedRows(intent, rows) {
  const scored = rows
    .map((row) => ({ row, score: scoreCandidate(intent, row) }))
    .sort((left, right) => right.score - left.score);

  const accepted = [];
  for (const candidate of scored) {
    if (candidate.score >= AUTO_ACCEPT_SCORE) {
      accepted.push(candidate.row);
      continue;
    }
    if (candidate.score >= BORDERLINE_SCORE) {
      const verdict = await judgeBorderlineCandidate(intent, candidate.row);
      if (verdict.accepted) accepted.push(candidate.row);
    }
  }

  return accepted.slice(0, 3);
}

function shouldExcludeTeknoParrotForAdjacentIntent(query = '', intent = {}) {
  return intent.platform !== 'TeknoParrot' && TEKNOPARROT_UNSAFE_FAMILY_HINT_RE.test(normalizeText(query));
}

function shouldExcludePcGamesForAdjacentIntent(query = '', intent = {}) {
  return intent.platform !== 'PC GAMES' && PCGAMES_UNSAFE_FAMILY_HINT_RE.test(normalizeText(query));
}

function shouldExcludeDosBoxForAdjacentIntent(query = '', intent = {}) {
  return intent.platform !== 'DOS Box' && DOSBOX_UNSAFE_FAMILY_HINT_RE.test(normalizeText(query));
}

function shouldExcludeWindowsForAdjacentIntent(query = '', intent = {}) {
  return intent.platform !== 'Windows' && WINDOWS_UNSAFE_FAMILY_HINT_RE.test(normalizeText(query));
}

function shouldExcludeScummVmForAdjacentIntent(query = '', intent = {}) {
  return intent.platform !== 'ScummVM' && SCUMMVM_UNSAFE_FAMILY_HINT_RE.test(normalizeText(query));
}

function shouldExcludeOpenBorForAdjacentIntent(query = '', intent = {}) {
  return intent.platform !== 'OpenBOR' && OPENBOR_UNSAFE_FAMILY_HINT_RE.test(normalizeText(query));
}

function shouldExcludeBigFishGamesForAdjacentIntent(query = '', intent = {}) {
  return intent.platform !== 'Big Fish Games' && BIG_FISH_GAMES_UNSAFE_FAMILY_HINT_RE.test(normalizeText(query));
}

export async function getDeweySearchCatalogStats(options = {}) {
  const catalog = await openCatalog(options);
  const metaRows = catalog.db.prepare('SELECT key, value FROM meta').all();
  const meta = Object.fromEntries(metaRows.map((row) => [row.key, row.value]));
  return {
    ready: true,
    sourcePath: catalog.sourcePath,
    cachePath: catalog.cachePath,
    rowCount: Number(meta.rowCount || 0),
    builtAt: meta.builtAt || '',
  };
}

export async function searchDeweyArchive(query, options = {}) {
  const catalog = await openCatalog(options);
  const intent = extractQueryIntent(query);
  const excludeDosBoxForAdjacentIntent = shouldExcludeDosBoxForAdjacentIntent(query, intent);
  const excludePcGamesForAdjacentIntent = shouldExcludePcGamesForAdjacentIntent(query, intent);
  const excludeTeknoParrotForAdjacentIntent = shouldExcludeTeknoParrotForAdjacentIntent(query, intent);
  const excludeWindowsForAdjacentIntent = shouldExcludeWindowsForAdjacentIntent(query, intent);
  const excludeScummVmForAdjacentIntent = shouldExcludeScummVmForAdjacentIntent(query, intent);
  const excludeOpenBorForAdjacentIntent = shouldExcludeOpenBorForAdjacentIntent(query, intent);
  const excludeBigFishGamesForAdjacentIntent = shouldExcludeBigFishGamesForAdjacentIntent(query, intent);

  if (intent.type === 'empty') {
    return diagnostic(intent.reason, { query: String(query || '') });
  }
  if (intent.type === 'ambiguous') {
    return diagnostic(intent.reason, {
      query: String(query || ''),
      disambiguation_needed: true,
      subject: intent.subject,
    });
  }

  const exactRows = fetchExactRows(catalog.db, intent);
  if (!intent.platform && exactRows.length) {
    const platforms = uniqueSortedPlatforms(exactRows);
    if (platforms.length > 1) {
      return {
        items: [],
        diagnostic: {
          reason: 'platform_disambiguation',
          query: String(query || ''),
          disambiguation_needed: true,
          subject: intent.subject,
          platforms_available: platforms,
        },
        platforms_available: platforms,
      };
    }
  }

  let rows = exactRows;
  if (!rows.length) rows = fetchFtsRows(catalog.db, intent.subject, intent.platform);
  if (!intent.platform && NINTENDO_SWITCH_UNSAFE_FAMILY_HINT_RE.test(normalizeText(query))) {
    // WHY(DEWEY-SWITCH-CONTRACT-01): Switch 2/eShop/Online, bare Nintendo,
    // handheld, and UI action wording are not Switch locks without its exact alias.
    rows = rows.filter(row => row.platform_key !== 'nintendo switch');
  }
  if (!intent.platform && NINTENDO_WII_UNSAFE_FAMILY_HINT_RE.test(normalizeText(query))) {
    // WHY(DEWEY-WII-CONTRACT-01): Wii U/WiiWare/bare Nintendo/motion-control
    // wording is not a base Wii platform lock when no explicit Wii alias matched.
    rows = rows.filter(row => row.platform_key !== 'nintendo wii');
  }
  if (!intent.platform && NINTENDO_WIIWARE_UNSAFE_FAMILY_HINT_RE.test(normalizeText(query))) {
    // WHY(DEWEY-WIIWARE-CONTRACT-01): base Wii, Wii U/Ware/VC, bare Nintendo,
    // and generic Wii wording are not a WiiWare lock without its exact alias.
    rows = rows.filter(row => row.platform_key !== 'nintendo wiiware');
  }
  if (!intent.platform && NINTENDO_WII_U_WARE_UNSAFE_FAMILY_HINT_RE.test(normalizeText(query))) {
    // WHY(DEWEY-WII-U-WARE-CONTRACT-01): base Wii/WiiWare/Wii U/VC, bare
    // Nintendo, and bare Ware are not a Wii U Ware lock without its exact alias.
    rows = rows.filter(row => row.platform_key !== 'nintendo wii u ware');
  }
  if (!intent.platform && NINTENDO_WII_U_VC_UNSAFE_FAMILY_HINT_RE.test(normalizeText(query))) {
    // WHY(DEWEY-WII-U-VC-CONTRACT-01): base Wii/WiiWare/Wii U Ware/Wii U,
    // bare Nintendo, bare VC, and bare Virtual Console are not Wii U VC locks.
    rows = rows.filter(row => row.platform_key !== 'nintendo wii u vc');
  }
  if (!intent.platform && NINTENDO_WII_U_UNSAFE_FAMILY_HINT_RE.test(normalizeText(query))) {
    // WHY(DEWEY-WII-U-CONTRACT-01): adjacent Wii-family wording is not a base
    // Wii U lock unless the exact Wii U alias was extracted above.
    rows = rows.filter(row => row.platform_key !== 'nintendo wii u');
  }
  if (!intent.platform && NINTENDO_GBC_UNSAFE_FAMILY_HINT_RE.test(normalizeText(query))) {
    // WHY(DEWEY-GBC-CONTRACT-01): bare Nintendo/Color/handheld words are not
    // a GBC platform lock, even when the title exists only in the GBC archive.
    rows = rows.filter(row => row.platform_key !== 'nintendo game boy color');
  }
  if (!intent.platform && GOG_EXCLUDED_PLATFORM_HINT_RE.test(normalizeText(query))) {
    // WHY(DEWEY-GOG-CONTRACT-01): PC/Windows/DOS/launcher/store wording is
    // an adjacent runtime request, not a title-only fallback to GOG.com.
    rows = rows.filter(row => row.platform_key !== 'gog com');
  }
  if (excludeDosBoxForAdjacentIntent) {
    // WHY(DEWEY-DOSBOX-CONTRACT-01): bare DOS, PC, Windows, and adjacent
    // runtime terms are not title-only fallbacks to the DOS Box shelf.
    rows = rows.filter(row => row.platform_key !== 'dos box');
  }
  if (excludePcGamesForAdjacentIntent) {
    // WHY(DEWEY-PC-GAMES-CONTRACT-01): bare PC/games and adjacent runtime
    // wording are not title-only fallbacks to the PC GAMES archive shelf.
    rows = rows.filter(row => row.platform_key !== 'pc games');
  }
  if (excludeTeknoParrotForAdjacentIntent) {
    // WHY(DEWEY-TEKNOPARROT-CONTRACT-01): generic arcade/MAME/PC/runtime
    // wording is not a title-only fallback to the TeknoParrot archive shelf.
    rows = rows.filter(row => row.platform_key !== 'teknoparrot');
  }
  if (excludeWindowsForAdjacentIntent) {
    // WHY(DEWEY-WINDOWS-CONTRACT-01): Windows 3.x, PC/DOS/GOG/runtime, and
    // launcher/store wording are not title-only fallbacks to broad Windows.
    rows = rows.filter(row => row.platform_key !== 'windows');
  }
  if (excludeScummVmForAdjacentIntent) {
    // WHY(DEWEY-SCUMMVM-CONTRACT-01): genre, DOS/Windows, launcher, and
    // adjacent runtime words are not title-only fallbacks to ScummVM.
    rows = rows.filter(row => row.platform_key !== 'scummvm');
  }
  if (excludeOpenBorForAdjacentIntent) {
    // WHY(DEWEY-OPENBOR-CONTRACT-01): bare BOR, brawler genre, launcher, and
    // adjacent runtime wording are not title-only fallbacks to OpenBOR.
    rows = rows.filter(row => row.platform_key !== 'openbor');
  }
  if (excludeBigFishGamesForAdjacentIntent) {
    // WHY(DEWEY-BIG-FISH-CONTRACT-01): bare fish/fishing, genre, launcher,
    // store, and adjacent runtime wording are not Big Fish Games locks.
    rows = rows.filter(row => row.platform_key !== 'big fish games');
  }
  if (!intent.platform && SEGA_SATURN_UNSAFE_FAMILY_HINT_RE.test(normalizeText(query))) {
    // WHY(DEWEY-SATURN-CONTRACT-01): bare Sega/SS/ST-V/Gun Games wording is
    // not a base Saturn platform lock without an explicit Saturn alias.
    rows = rows.filter(row => row.platform_key !== 'sega saturn');
  }
  if (!intent.platform && ATARI_JAGUAR_UNSAFE_FAMILY_HINT_RE.test(normalizeText(query))) {
    // WHY(DEWEY-JAGUAR-CONTRACT-01): Jaguar CD/XJ220, bare Atari, and car/
    // animal wording are not base Jaguar locks without an exact Jaguar alias.
    rows = rows.filter(row => row.platform_key !== 'atari jaguar');
  }
  if (!intent.platform && PANASONIC_3DO_UNSAFE_FAMILY_HINT_RE.test(normalizeText(query))) {
    // WHY(DEWEY-3DO-CONTRACT-01): bare Panasonic/M2/FZ/company wording is not
    // a base 3DO platform lock unless an exact 3DO alias matched.
    rows = rows.filter(row => row.platform_key !== 'panasonic 3do');
  }
  if (!intent.platform && TANDY_COCO_UNSAFE_FAMILY_HINT_RE.test(normalizeText(query))) {
    // WHY(DEWEY-TANDY-COCO-CONTRACT-01): bare CoCo/TRS-80/Tandy and Dragon
    // terms are not Color Computer locks unless a qualified alias matched.
    rows = rows.filter(row => row.platform_key !== 'tandy trs 80 color computer');
  }
  if (!intent.platform && XBOX360_UNSAFE_FAMILY_HINT_RE.test(normalizeText(query))) {
    // WHY(DEWEY-XBOX360-CONTRACT-01): base Xbox, One/Series/XBLA, bare
    // Microsoft, and bare 360 are not Xbox 360 locks without its exact alias.
    rows = rows.filter(row => row.platform_key !== 'microsoft xbox 360');
  }
  if (!intent.platform && XBOX_UNSAFE_FAMILY_HINT_RE.test(normalizeText(query))) {
    // WHY(DEWEY-XBOX-CONTRACT-01): Xbox 360/One/Series/XBLA and bare
    // Microsoft are not base Xbox locks without an exact base Xbox alias.
    rows = rows.filter(row => row.platform_key !== 'microsoft xbox');
  }
  if (!intent.platform && MATTEL_INTELLIVISION_UNSAFE_FAMILY_HINT_RE.test(normalizeText(query))) {
    // WHY(DEWEY-INTELLIVISION-CONTRACT-01): bare Mattel/INTV/M Network/Amico
    // wording is not an Intellivision lock without its exact alias.
    rows = rows.filter(row => row.platform_key !== 'mattel intellivision');
  }

  if (!rows.length && intent.platform) {
    const platforms = fetchPlatformMissRows(catalog.db, intent.subject);
    const wouldAutoSelectExcludedDosBox =
      excludeDosBoxForAdjacentIntent && canonicalReadyArchivePlatform(platforms[0] || '') === 'DOS Box';
    const wouldAutoSelectExcludedPcGames =
      excludePcGamesForAdjacentIntent && canonicalReadyArchivePlatform(platforms[0] || '') === 'PC GAMES';
    const wouldAutoSelectExcludedTeknoParrot =
      excludeTeknoParrotForAdjacentIntent && canonicalReadyArchivePlatform(platforms[0] || '') === 'TeknoParrot';
    const wouldAutoSelectExcludedWindows =
      excludeWindowsForAdjacentIntent && canonicalReadyArchivePlatform(platforms[0] || '') === 'Windows';
    const wouldAutoSelectExcludedScummVm =
      excludeScummVmForAdjacentIntent && canonicalReadyArchivePlatform(platforms[0] || '') === 'ScummVM';
    const wouldAutoSelectExcludedOpenBor =
      excludeOpenBorForAdjacentIntent && canonicalReadyArchivePlatform(platforms[0] || '') === 'OpenBOR';
    const wouldAutoSelectExcludedBigFishGames =
      excludeBigFishGamesForAdjacentIntent && canonicalReadyArchivePlatform(platforms[0] || '') === 'Big Fish Games';
    if (platforms.length === 1 && !isStrictArchivePlatformFilter(intent.platform) && !wouldAutoSelectExcludedDosBox && !wouldAutoSelectExcludedPcGames && !wouldAutoSelectExcludedTeknoParrot && !wouldAutoSelectExcludedWindows && !wouldAutoSelectExcludedScummVm && !wouldAutoSelectExcludedOpenBor && !wouldAutoSelectExcludedBigFishGames) {
      // WHY(DEWEY-AUDIT): kids often name the wrong platform; if the archive has only one option, show it instead of making them repair the query.
      // Ceiling: upgrade to explicit disambiguation UI if multi-platform support expands beyond current archive.
      const selectedPlatform = platforms[0];
      console.warn('[Dewey Search V2] Auto-selecting sole archive platform after platform mismatch:', {
        query: String(query || ''),
        requestedPlatform: intent.platform,
        selectedPlatform,
        subject: intent.subject,
      });
      const fallbackIntent = { ...intent, platform: selectedPlatform };
      const fallbackRows = fetchExactRows(catalog.db, fallbackIntent);
      const acceptedFallback = await selectAcceptedRows(fallbackIntent, fallbackRows);
      if (acceptedFallback.length) {
        return {
          items: dbRowsToItems(acceptedFallback, query),
          diagnostic: {
            reason: 'single_platform_auto_select',
            query: String(query || ''),
            requested_platform: intent.platform,
            selected_platform: selectedPlatform,
            platforms_available: platforms,
          },
          platforms_available: platforms,
        };
      }
    }
    return {
      items: [],
      diagnostic: {
        reason: platforms.length ? 'platform_mismatch' : 'miss',
        query: String(query || ''),
        requested_platform: intent.platform,
        platforms_available: platforms,
      },
      platforms_available: platforms,
    };
  }

  const accepted = await selectAcceptedRows(intent, rows);
  if (!accepted.length) {
    return diagnostic('miss', { query: String(query || ''), subject: intent.subject });
  }

  return {
    items: dbRowsToItems(accepted, query),
    diagnostic: {
      reason: intent.reason,
      query: String(query || ''),
    },
  };
}
