import { READY_ARCHIVE_PLATFORM_CONTRACTS } from '../../shared/deweyReadyArchivePlatforms.js';

const CONSOLE_PLATFORM_CONTRACTS = [
  // WHY(DEWEY-READY-ARCHIVE-BATCH-01): specific no-XML shelves such as FDS,
  // SNES CD, PS3 Ware, and Super Game Boy must win before broader families.
  ...READY_ARCHIVE_PLATFORM_CONTRACTS,
  {
    platform: 'Super Nintendo Entertainment System',
    label: 'SNES',
    aliases: ['super nintendo entertainment system', 'super nintendo', 'snes', 'super famicom'],
  },
  {
    platform: 'Nintendo Entertainment System',
    label: 'NES',
    aliases: ['nintendo entertainment system', 'nes', 'famicom'],
  },
  {
    platform: 'Nintendo 64 DD',
    label: 'Nintendo 64 DD',
    // WHY(DEWEY-N64DD-CONTRACT-01): the 64DD add-on has its own archive-only
    // shelf; it must win before base N64 aliases without claiming bare DD.
    aliases: ['nintendo 64 dd', 'nintendo 64dd', 'nintendo 64 disk drive', 'n64dd', 'n64 dd', 'n64 disk drive', '64dd', '64 dd'],
  },
  {
    platform: 'Nintendo 64',
    label: 'N64',
    // WHY(DEWEY-N64-CONTRACT-01): base N64 is archive-only here; 64DD and
    // bare Nintendo are separate/unsafe family terms.
    aliases: ['nintendo 64', 'n64', 'n 64'],
  },
  {
    platform: 'Nintendo DS',
    label: 'Nintendo DS',
    // WHY(DEWEY-DS-CONTRACT-01): DS is archive-only here; short DS/NDS locks
    // need exact-token matching without absorbing 3DS, DSi, or bare Nintendo.
    aliases: ['nintendo ds', 'nds', 'ds', 'nintendo dual screen'],
  },
  {
    platform: 'Nintendo Switch',
    label: 'Switch',
    // WHY(DEWEY-SWITCH-CONTRACT-01): Switch is archive-only here; exact
    // Switch wording must not absorb Switch 2/eShop/Online or UI action text.
    aliases: ['nintendo switch', 'switch'],
  },
  {
    platform: 'Nintendo WiiWare',
    label: 'WiiWare',
    // WHY(DEWEY-WIIWARE-CONTRACT-01): WiiWare has its own artwork-only shelf;
    // it must win without treating base Wii or Wii U Ware as the same platform.
    aliases: ['nintendo wiiware', 'nintendo wii ware', 'wiiware', 'wii ware'],
  },
  {
    platform: 'Nintendo Wii U Ware',
    label: 'Wii U Ware',
    // WHY(DEWEY-WII-U-WARE-CONTRACT-01): Wii U Ware is a separate logo-only
    // shelf and must not be collapsed into base Wii, WiiWare, or Wii U VC.
    aliases: ['nintendo wii u ware', 'nintendo wiiu ware', 'wii u ware', 'wiiu ware', 'wii uware', 'wiiuware'],
  },
  {
    platform: 'Nintendo Wii U VC',
    label: 'Wii U VC',
    // WHY(DEWEY-WII-U-VC-CONTRACT-01): Wii U Virtual Console is a separate
    // video/logo shelf and must not be collapsed into base Wii U or Wii U Ware.
    aliases: ['nintendo wii u vc', 'nintendo wiiu vc', 'wii u vc', 'wiiu vc', 'nintendo wii u virtual console', 'nintendo wiiu virtual console', 'wii u virtual console', 'wiiu virtual console'],
  },
  {
    platform: 'Nintendo Wii U',
    label: 'Wii U',
    // WHY(DEWEY-WII-U-CONTRACT-01): Wii U has playable LaunchBox XML here;
    // Ware/VC shelves must win first and base Wii must not absorb this family.
    aliases: ['nintendo wii u', 'nintendo wiiu', 'wii u', 'wiiu'],
  },
  {
    platform: 'Nintendo Wii',
    label: 'Wii',
    // WHY(DEWEY-WII-CONTRACT-01): Wii is archive-only here; explicit Wii
    // wording must not absorb Wii U, WiiWare, bare Nintendo, or motion-control talk.
    aliases: ['nintendo wii', 'wii'],
  },
  {
    platform: 'Nintendo GameCube',
    label: 'GameCube',
    // WHY(DEWEY-GAMECUBE-CONTRACT-01): bare "GC" is too ambiguous for a hard
    // library lock; GCN is the safe shorthand used for this contract.
    aliases: ['nintendo gamecube', 'gamecube', 'game cube', 'gcn'],
  },
  {
    platform: 'NEC TurboGrafx-CD',
    label: 'TurboGrafx-CD',
    // WHY(DEWEY-TURBOGRAFX-CD-CONTRACT-01): CD/Duo aliases name the archive
    // CD-ROM shelf and must win before plain HuCard TurboGrafx-16 aliases.
    aliases: [
      'nec turbografx cd',
      'nec turbo grafx cd',
      'turbografx cd',
      'turbografxcd',
      'turbo grafx cd',
      'turbocd',
      'turbo cd',
      'turboduo',
      'turbo duo',
      'pc engine cd',
      'pc engine cd rom2',
      'pc engine super cd rom2',
      'pce cd',
      'pcecd',
      'super cd rom2',
    ],
  },
  {
    platform: 'NEC TurboGrafx-16',
    label: 'TurboGrafx-16',
    // WHY(DEWEY-TURBOGRAFX-CONTRACT-01): PCE/NEC are family shorthand, while
    // these terms specifically name the installed TG-16 platform contract.
    aliases: ['nec turbografx 16', 'turbografx 16', 'turbo grafx 16', 'turbografx', 'turbo grafx', 'tg16', 'tg 16', 'pc engine'],
  },
  {
    platform: 'Sega Genesis',
    label: 'Genesis',
    aliases: ['sega genesis', 'genesis', 'mega drive', 'megadrive', 'sega mega drive'],
  },
  {
    platform: 'Sega Dreamcast',
    label: 'Dreamcast',
    aliases: ['sega dreamcast', 'dreamcast', 'dc'],
  },
  {
    platform: 'Sega CD',
    label: 'Sega CD',
    // WHY(DEWEY-SEGA-CD-CONTRACT-01): Sega CD/Mega CD is a separate archive
    // shelf; Genesis/Mega Drive, bare Sega, and bare CD stay out.
    aliases: ['sega cd', 'sega-cd', 'segacd', 'mega cd', 'mega-cd', 'megacd', 'sega mega cd', 'sega mega-cd', 'sega megacd'],
  },
  {
    platform: 'Sega Saturn',
    label: 'Saturn',
    // WHY(DEWEY-SATURN-CONTRACT-01): base Saturn is archive-only here; bare
    // Sega, SS, Saturn ST-V, and Saturn Gun Games are adjacent/unsafe shelves.
    aliases: ['sega saturn', 'saturn'],
  },
  {
    platform: 'Microsoft Xbox 360',
    label: 'Xbox 360',
    // WHY(DEWEY-XBOX360-CONTRACT-01): Xbox 360 is a separate archive-only
    // shelf; base Xbox/One/Series/XBLA and bare Microsoft stay out.
    aliases: ['microsoft xbox 360', 'xbox 360', 'xbox360', 'x360'],
  },
  {
    platform: 'Microsoft Xbox',
    label: 'Xbox',
    // WHY(DEWEY-XBOX-CONTRACT-01): base Xbox is archive-only here; Xbox 360,
    // Xbox One/Series, XBLA, and bare Microsoft are adjacent/unsafe terms.
    aliases: ['microsoft xbox', 'xbox', 'original xbox', 'xbox classic'],
  },
  {
    platform: 'Sega Master System',
    label: 'Master System',
    // WHY(DEWEY-MASTER-SYSTEM-CONTRACT-01): qualified Mark III aliases name
    // the same archive shelf; bare Sega/Mark III stay too broad for hard locks.
    aliases: ['sega master system', 'master system', 'sms', 'sega mark iii', 'sega mark 3'],
  },
  {
    platform: 'Sega Game Gear',
    label: 'Game Gear',
    // WHY(DEWEY-GAME-GEAR-CONTRACT-01): Game Gear is archive-only here; bare
    // Sega and GG remain too broad for safe platform hard locks.
    aliases: ['sega game gear', 'game gear'],
  },
  {
    platform: 'ColecoVision',
    label: 'ColecoVision',
    // WHY(DEWEY-COLECOVISION-CONTRACT-01): ColecoVision is archive-only here;
    // bare Coleco can mean ADAM, Telstar, manufacturer, or publisher context.
    aliases: ['colecovision', 'coleco vision'],
  },
  {
    platform: 'Mattel Intellivision',
    label: 'Intellivision',
    // WHY(DEWEY-INTELLIVISION-CONTRACT-01): Intellivision is archive-only here;
    // bare Mattel/INTV/M Network can mean publisher metadata, ports, or Amico.
    aliases: ['mattel intellivision', 'intellivision'],
  },
  {
    platform: 'WonderSwan Color',
    label: 'WonderSwan Color',
    // WHY(DEWEY-WONDERSWAN-COLOR-CONTRACT-01): Color/WSC names a separate
    // archive shelf and must win before base WonderSwan aliases.
    aliases: ['wonderswan color', 'wonder swan color', 'bandai wonderswan color', 'bandai wonder swan color', 'wsc'],
  },
  {
    platform: 'WonderSwan',
    label: 'WonderSwan',
    // WHY(DEWEY-WONDERSWAN-CONTRACT-01): base WonderSwan is archive-only here;
    // Color/SwanCrystal/WS/bare Bandai stay separate or unsafe family terms.
    aliases: ['wonderswan', 'wonder swan', 'bandai wonderswan', 'bandai wonder swan'],
  },
  {
    platform: 'Sony Playstation 2',
    label: 'PlayStation 2',
    aliases: ['sony playstation 2', 'sony playstation2', 'playstation 2', 'playstation2', 'ps2'],
  },
  {
    platform: 'Sony Playstation 3',
    label: 'PlayStation 3',
    aliases: ['sony playstation 3', 'sony playstation3', 'playstation 3', 'playstation3', 'ps3'],
  },
  {
    platform: 'Sony PSP Minis',
    label: 'PSP Minis',
    // WHY(DEWEY-PSP-MINIS-CONTRACT-01): PlayStation Minis is playable PSP
    // Minis metadata, while the Dewey artwork folder keeps the older name.
    aliases: ['sony psp minis', 'psp minis', 'sony playstation minis', 'playstation minis', 'sony playstation mini', 'playstation mini', 'sony minis', 'ps minis'],
  },
  {
    platform: 'Sony PSP',
    label: 'PSP',
    // WHY(DEWEY-PSP-CONTRACT-01): PSP/PlayStation Portable is a playable
    // LaunchBox platform and must win before generic PlayStation/PS1 wording.
    aliases: ['sony psp', 'psp', 'sony playstation portable', 'playstation portable'],
  },
  {
    platform: 'Sony Playstation',
    label: 'PlayStation',
    aliases: ['sony playstation', 'playstation', 'playstation 1', 'ps1', 'psx', 'ps one', 'psone'],
  },
  {
    platform: 'Atari 2600',
    label: 'Atari 2600',
    aliases: ['atari 2600', '2600', 'atari vcs'],
  },
  {
    platform: 'Atari 7800',
    label: 'Atari 7800',
    aliases: ['atari 7800', '7800'],
  },
  {
    platform: 'Atari Jaguar',
    label: 'Atari Jaguar',
    // WHY(DEWEY-JAGUAR-CONTRACT-01): Jaguar is archive-only here; Jaguar CD,
    // Jaguar XJ220, and bare Atari are adjacent/unsafe terms.
    aliases: ['atari jaguar', 'jaguar'],
  },
  {
    platform: 'Panasonic 3DO',
    label: '3DO',
    // WHY(DEWEY-3DO-CONTRACT-01): base 3DO is archive-only here; bare
    // Panasonic, M2, FZ hardware, and company-history wording are unsafe.
    aliases: ['panasonic 3do', '3do', '3do interactive multiplayer'],
  },
  {
    platform: 'Atari Lynx',
    label: 'Atari Lynx',
    aliases: ['atari lynx', 'lynx'],
  },
  {
    platform: 'Atari ST',
    label: 'Atari ST',
    // WHY(DEWEY-ATARI-ST-CONTRACT-01): Atari ST is archive-only here; safe
    // model aliases must lock without treating bare "ST" or bare Atari as ST.
    aliases: ['atari st', 'atarist', 'atari 520st', 'atari 520 st', 'atari 1040st', 'atari 1040 st', 'atari ste', 'atari mega st'],
  },
  {
    platform: 'Apple II',
    label: 'Apple II',
    // WHY(DEWEY-APPLE2-CONTRACT-01): Apple II is archive-only here; IIGS is
    // historically distinct and stays out until a separate shelf is approved.
    aliases: ['apple ii', 'apple 2', 'apple ii plus', 'apple 2 plus', 'apple iie', 'apple 2e', 'apple iic', 'apple 2c'],
  },
  {
    platform: 'Sinclair ZX Spectrum',
    label: 'ZX Spectrum',
    // WHY(DEWEY-ZX-SPECTRUM-CONTRACT-01): Spectrum is archive-only here;
    // bare ZX/Sinclair and ZX Spectrum Next are separate unsafe family terms.
    aliases: ['sinclair zx spectrum', 'zx spectrum 48k', 'zx spectrum 128k', 'zx spectrum', 'spectrum 48k', 'spectrum 128k', 'spectrum'],
  },
  {
    platform: 'Amstrad CPC',
    label: 'Amstrad CPC',
    // WHY(DEWEY-AMSTRAD-CPC-CONTRACT-01): CPC is archive-only here; bare
    // Amstrad and GX4000 stay out because they can name adjacent hardware.
    aliases: ['amstrad cpc 464', 'amstrad cpc 664', 'amstrad cpc 6128', 'amstrad cpc', 'cpc 464', 'cpc464', 'cpc 664', 'cpc664', 'cpc 6128', 'cpc6128', 'cpc'],
  },
  {
    platform: 'Sharp X68000',
    label: 'Sharp X68000',
    // WHY(DEWEY-SHARP-X68000-CONTRACT-01): X68000 is archive-only here; bare
    // Sharp/X68 and X68030 stay out because they can name adjacent hardware.
    aliases: ['sharp x68000', 'x68000', 'x 68000', 'x68k'],
  },
  {
    platform: 'Microsoft Windows 3.x',
    label: 'Windows 3.x',
    // WHY(DEWEY-WINDOWS3X-CONTRACT-01): Windows 3.x is archive-only here;
    // bare Windows/Win/PC/DOS and later Windows versions stay unclaimed.
    aliases: [
      'microsoft windows 3.x',
      'microsoft windows 3x',
      'windows 3.x',
      'windows 3 x',
      'windows 3x',
      'win 3.x',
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
  },
  {
    platform: 'Microsoft MSX2+',
    label: 'Microsoft MSX2+',
    // WHY(DEWEY-MSX2PLUS-CONTRACT-01): MSX2+ is a distinct archive shelf from
    // MSX2; Turbo R remains unclaimed because no Dewey folder exists.
    aliases: ['microsoft msx2+', 'microsoft msx 2+', 'msx2+', 'msx 2+', 'microsoft msx2 plus', 'microsoft msx 2 plus', 'msx2 plus', 'msx 2 plus'],
  },
  {
    platform: 'Microsoft MSX2',
    label: 'Microsoft MSX2',
    // WHY(DEWEY-MSX2-CONTRACT-01): MSX2 is a separate archive shelf from
    // base MSX; MSX2+ and Turbo R stay separate from this contract.
    aliases: ['microsoft msx2', 'microsoft msx 2', 'msx2', 'msx 2'],
  },
  {
    platform: 'Microsoft MSX',
    label: 'Microsoft MSX',
    // WHY(DEWEY-MSX-CONTRACT-01): base MSX is archive-only here; MSX2,
    // MSX2+, Turbo R, and bare Microsoft stay separate/unclaimed.
    aliases: ['microsoft msx', 'msx', 'msx1', 'msx 1'],
  },
  {
    platform: 'Nintendo Game Boy Advance',
    label: 'GBA',
    aliases: ['nintendo game boy advance', 'game boy advance', 'gameboy advance', 'gba'],
  },
  {
    platform: 'Nintendo Game Boy Color',
    label: 'Game Boy Color',
    // WHY(DEWEY-GBC-CONTRACT-01): GBC is archive-only here; it must sit
    // between GBA and original Game Boy without accepting bare Nintendo/handheld.
    aliases: ['nintendo game boy color', 'game boy color', 'gameboy color', 'gameboycolor', 'gbc'],
  },
  {
    platform: 'Nintendo Game Boy',
    label: 'Game Boy',
    aliases: ['nintendo game boy', 'game boy', 'gameboy', 'gb'],
  },
  {
    platform: 'Commodore 64',
    label: 'Commodore 64',
    // WHY(DEWEY-C64-CONTRACT-01): C64 is archive-only, but it needs the same
    // hard platform lock so titles like The Last Ninja do not clarify against Atari ST.
    aliases: ['commodore 64', 'commodore64', 'c64'],
  },
  {
    platform: 'Microsoft MS-DOS',
    label: 'Microsoft MS-DOS',
    // WHY(DEWEY-MSDOS-CONTRACT-01): DOS is archive-only here; safe explicit
    // DOS aliases must lock to that shelf without treating bare PC as DOS.
    aliases: ['microsoft ms dos', 'microsoft msdos', 'ms dos', 'msdos', 'dos'],
  },
  {
    platform: 'Commodore Amiga CD32',
    label: 'Commodore Amiga CD32',
    // WHY(DEWEY-AMIGA-CD32-CONTRACT-01): CD32 is a separate archive shelf;
    // it must win before bare Amiga aliases so base Amiga stays distinct.
    aliases: ['commodore amiga cd32', 'amiga cd32', 'commodore cd32', 'cd32', 'cd 32'],
  },
  {
    platform: 'Commodore Amiga',
    label: 'Commodore Amiga',
    // WHY(DEWEY-AMIGA-CONTRACT-01): base Amiga is archive-only here; model
    // family aliases must lock to that shelf without absorbing CD32/CDTV.
    aliases: ['commodore amiga', 'amiga', 'amiga 500', 'a500', 'amiga 600', 'a600', 'amiga 1200', 'a1200'],
  },
  {
    platform: 'Tandy TRS-80 Color Computer',
    label: 'TRS-80 CoCo',
    // WHY(DEWEY-TANDY-COCO-CONTRACT-01): qualified Color Computer/CoCo
    // wording names this archive shelf; bare CoCo/TRS-80/Tandy collide.
    aliases: [
      'tandy trs 80 color computer',
      'tandy trs-80 color computer',
      'trs 80 color computer',
      'trs-80 color computer',
      'tandy color computer',
      'radio shack color computer',
      'tandy coco',
      'trs 80 coco',
      'trs-80 coco',
      'tandy color computer 2',
      'tandy color computer 3',
      'trs 80 color computer 2',
      'trs 80 color computer 3',
      'trs-80 color computer 2',
      'trs-80 color computer 3',
      'radio shack color computer 2',
      'radio shack color computer 3',
    ],
  },
];

const ARCADE_MEDIA_CONTEXT_RE = /\b(?:arcade|mame|cabinet|machine|upright|coin\s*op|coin-op|marquee|control\s*panel|controls?\s*panel|side\s*art|bezel|flyers?)\b/i;
const PSP_EXCLUDED_FAMILY_RE = /\b(?:psp\s*minis?|playstation\s*(?:1|2|3|4|5|vita|mini|minis)|ps\s*(?:1|2|3|4|5|minis?)|psx|vita)\b/i;
const PS1_EXCLUDED_FAMILY_RE = /\b(?:playstation\s*(?:2|3|4|5|portable|mini|minis)|ps\s*(?:2|3|4|5|p|minis?)|psp|vita)\b/i;
const PS2_EXCLUDED_FAMILY_RE = /\b(?:playstation\s*(?:1|3|4|5|portable)|ps\s*(?:1|3|4|5|p)|psx|psp|vita)\b/i;
const PS3_EXCLUDED_FAMILY_RE = /\b(?:playstation\s*(?:1|2|4|5|portable)|ps\s*(?:1|2|4|5|p)|psx|psp|vita)\b/i;
const TURBOGRAFX_EXCLUDED_FAMILY_RE = /\b(?:turbografx\s*cd|turbografxcd|turbo\s*grafx\s*cd|turbocd|turbo\s*cd|pc\s*engine\s*(?:super\s*)?cd(?:\s*rom\s*2)?|pce\s*cd|pcecd|super\s*cd\s*rom\s*2|turbo\s*duo|turboduo)\b/i;
const AMIGA_EXCLUDED_FAMILY_RE = /\b(?:(?:commodore\s+)?amiga\s*cd\s*32|cd\s*32|amiga\s*cdtv|cdtv)\b/i;
const ZX_SPECTRUM_EXCLUDED_FAMILY_RE = /\b(?:zx\s*81|zx81|sinclair\s+ql|timex\s+sinclair|zx\s+spectrum\s+next)\b/i;
const AMSTRAD_CPC_EXCLUDED_FAMILY_RE = /\b(?:amstrad\s+gx\s*4000|gx\s*4000|gx4000)\b/i;
const SHARP_X68000_EXCLUDED_FAMILY_RE = /\b(?:x\s*68\b|x68\b|x\s*68030|x68030)\b/i;
const WINDOWS3X_EXCLUDED_FAMILY_RE = /\b(?:windows\s*(?:95|98|me|xp|vista|7|8|10|11|2000|nt|ce)|win\s*32|win32|pc\s+games|dos\s+box)\b/i;
const WINDOWS_EXCLUDED_FAMILY_RE = /\b(?:windows\s*3\s*(?:\.?\s*x|x|\.?\s*0|\.?\s*1|\.?\s*11)|win\s*3\s*(?:\.?\s*x|x|\.?\s*0|\.?\s*1|\.?\s*11)|win3x|win\b|pc\b|pc\s+games|dos\s+box|microsoft\s+ms\s*[-]?\s*dos|ms\s*[-]?\s*dos|msdos|dos\b|gog(?:\.com|\s+com)?|gog\s+galaxy|steam|scummvm|openbor|big\s+fish\s+games|future\s+pinball|visual\s+pinball|pinball\s*fx(?:\s*[123])?|teknoparrot|tekno\s+parrot|arcade|mame|store|launcher)\b/i;
const WINDOWS_ACTIVE_BREAK_RE = WINDOWS_EXCLUDED_FAMILY_RE;
const SCUMMVM_EXCLUDED_FAMILY_RE = /\b(?:(?<!scumm\s)vm\b|scumm\b(?!\s*vm)|adventure\s+games?|point\s+(?:and|&)\s+click|lucas\s*arts?|launcher|dos\s+box|microsoft\s+ms\s*[-]?\s*dos|ms\s*[-]?\s*dos|msdos|dos\b|windows(?:\s*(?:3\s*(?:\.?\s*x|x|\.?\s*0|\.?\s*1|\.?\s*11)|95|98|me|xp|vista|7|8|10|11|2000|nt|ce))?|win\s*32|pc\b|pc\s+games|gog(?:\.com|\s+com)?|gog\s+galaxy|steam|openbor|big\s+fish\s+games|future\s+pinball|visual\s+pinball|pinball\s*fx(?:\s*[123])?|teknoparrot|tekno\s+parrot|arcade|mame)\b/i;
const SCUMMVM_ACTIVE_BREAK_RE = SCUMMVM_EXCLUDED_FAMILY_RE;
const OPENBOR_EXCLUDED_FAMILY_RE = /\b(?:(?<!open\s)bor\b|beat\s+(?:em|them)\s+up|brawlers?|launcher|dos\s+box|microsoft\s+ms\s*[-]?\s*dos|ms\s*[-]?\s*dos|msdos|dos\b|windows(?:\s*(?:3\s*(?:\.?\s*x|x|\.?\s*0|\.?\s*1|\.?\s*11)|95|98|me|xp|vista|7|8|10|11|2000|nt|ce))?|win\s*32|pc\b|pc\s+games|gog(?:\.com|\s+com)?|gog\s+galaxy|steam|scummvm|big\s+fish\s+games|future\s+pinball|visual\s+pinball|pinball\s*fx(?:\s*[123])?|teknoparrot|tekno\s+parrot|arcade|mame)\b/i;
const OPENBOR_ACTIVE_BREAK_RE = OPENBOR_EXCLUDED_FAMILY_RE;
// WHY(DEWEY-BIG-FISH-CONTRACT-01): the explicit shelf is "Big Fish Games";
// bare fish/fishing, genre, launcher, and adjacent runtime words stay out.
const BIG_FISH_GAMES_EXCLUDED_FAMILY_RE = /\b(?:big\s+fish\b(?!\s+games\b)|bigfish\b(?!\s*games\b)|bfg|(?<!big\s)fish(?:ing)?|hidden\s+objects?|casual\s+games?|launcher|store|pc\b|pc\s+games|windows(?:\s*(?:3\s*(?:\.?\s*x|x|\.?\s*0|\.?\s*1|\.?\s*11)|95|98|me|xp|vista|7|8|10|11|2000|nt|ce))?|win\s*32|dos\s+box|microsoft\s+ms\s*[-]?\s*dos|ms\s*[-]?\s*dos|msdos|dos\b|gog(?:\.com|\s+com)?|gog\s+galaxy|steam|scummvm|openbor|future\s+pinball|visual\s+pinball|pinball\s*fx(?:\s*[123])?|teknoparrot|tekno\s+parrot|arcade|mame)\b/i;
const BIG_FISH_GAMES_ACTIVE_BREAK_RE = BIG_FISH_GAMES_EXCLUDED_FAMILY_RE;
const FUTURE_PINBALL_EXCLUDED_FAMILY_RE = /\b(?:visual\s+pinball|pinball\s*fx(?:\s*[123])?|zen\s+pinball|pc\s+games|gog(?:\.com)?|dos\s+box|windows\s*(?:3\s*(?:\.?\s*x|x|\.?\s*0|\.?\s*1|\.?\s*11)|95|98|me|xp|vista|7|8|10|11|2000|nt|ce)|arcade|mame)\b/i;
const GOG_EXCLUDED_FAMILY_RE = /\b(?:gog\s+galaxy|pc\s+games|windows(?:\s*(?:3\s*(?:\.?\s*x|x|\.?\s*0|\.?\s*1|\.?\s*11)|95|98|me|xp|vista|7|8|10|11|2000|nt|ce))?|win\s*32|dos\s+box|ms\s*dos|msdos|steam|scummvm|openbor|big\s+fish\s+games|future\s+pinball|visual\s+pinball|pinball\s*fx(?:\s*[123])?|teknoparrot|tekno\s+parrot|arcade|mame|store|launcher)\b/i;
const DOSBOX_EXCLUDED_FAMILY_RE = /\b(?:dos\s*box\s*(?:art|front|cover)|dos\b(?!\s*box)|microsoft\s+ms\s*[-]?\s*dos|ms\s*[-]?\s*dos|msdos|pc|windows(?:\s*(?:3\s*(?:\.?\s*x|x|\.?\s*0|\.?\s*1|\.?\s*11)|95|98|me|xp|vista|7|8|10|11|2000|nt|ce))?|win\s*32|pc\s+games|gog(?:\.com|\s+com)?|gog\s+galaxy|scummvm|openbor|big\s+fish\s+games|arcade|mame|store|launcher)\b/i;
const DOSBOX_ACTIVE_BREAK_RE = /\b(?:dos\b(?!\s*box)|microsoft\s+ms\s*[-]?\s*dos|ms\s*[-]?\s*dos|msdos|pc|windows(?:\s*(?:3\s*(?:\.?\s*x|x|\.?\s*0|\.?\s*1|\.?\s*11)|95|98|me|xp|vista|7|8|10|11|2000|nt|ce))?|win\s*32|pc\s+games|gog(?:\.com|\s+com)?|gog\s+galaxy|scummvm|openbor|big\s+fish\s+games|arcade|mame|store|launcher)\b/i;
const MSDOS_EXCLUDED_FAMILY_RE = /(?:\bdosbox\b|(?<!ms\s)\bdos\s*box\b(?!\s*(?:art|front|cover)\b))/i;
const PCGAMES_EXCLUDED_FAMILY_RE = /\b(?:pc\s+gun\s+games|gun\s+games|windows(?:\s*(?:3\s*(?:\.?\s*x|x|\.?\s*0|\.?\s*1|\.?\s*11)|95|98|me|xp|vista|7|8|10|11|2000|nt|ce))?|win\s*32|dos\s+box|ms\s*dos|msdos|steam|gog(?:\.com|\s+com)?|gog\s+galaxy|scummvm|openbor|big\s+fish\s+games|future\s+pinball|visual\s+pinball|pinball\s*fx(?:\s*[123])?|teknoparrot|tekno\s+parrot|arcade|mame|store|launcher)\b/i;
const PCGAMES_ACTIVE_BREAK_RE = /\b(?:pc|games?|pc\s+gun\s+games|gun\s+games|windows(?:\s*(?:3\s*(?:\.?\s*x|x|\.?\s*0|\.?\s*1|\.?\s*11)|95|98|me|xp|vista|7|8|10|11|2000|nt|ce))?|win\s*32|dos\s+box|ms\s*dos|msdos|steam|gog(?:\.com|\s+com)?|gog\s+galaxy|scummvm|openbor|big\s+fish\s+games|future\s+pinball|visual\s+pinball|pinball\s*fx(?:\s*[123])?|teknoparrot|tekno\s+parrot|arcade|mame|store|launcher)\b/i;
const TEKNOPARROT_EXCLUDED_FAMILY_RE = /\b(?:pc\s+games|windows(?:\s*(?:3\s*(?:\.?\s*x|x|\.?\s*0|\.?\s*1|\.?\s*11)|95|98|me|xp|vista|7|8|10|11|2000|nt|ce))?|win\s*32|dos\s+box|ms\s*dos|msdos|steam|gog(?:\s+com)?|gog\s+galaxy|scummvm|openbor|big\s+fish\s+games|future\s+pinball|visual\s+pinball|pinball\s*fx(?:\s*[123])?|mame|launcher)\b/i;
const TEKNOPARROT_ACTIVE_BREAK_RE = /\b(?:arcade|mame|gun\s+games|pc\s+games|windows(?:\s*(?:3\s*(?:\.?\s*x|x|\.?\s*0|\.?\s*1|\.?\s*11)|95|98|me|xp|vista|7|8|10|11|2000|nt|ce))?|win\s*32|dos\s+box|ms\s*dos|msdos|steam|gog(?:\s+com)?|gog\s+galaxy|scummvm|openbor|big\s+fish\s+games|future\s+pinball|visual\s+pinball|pinball\s*fx(?:\s*[123])?|launcher)\b/i;
const MSX_EXCLUDED_FAMILY_RE = /\b(?:microsoft\s+msx\s*2|msx\s*2|msx2|msx\s*turbo\s*r)\b/i;
const MSX2_EXCLUDED_FAMILY_RE = /(?:^|\s)(?:microsoft\s+msx\s*2\s*(?:\+|plus)|msx\s*2\s*(?:\+|plus)|msx2\s*(?:\+|plus)|msx\s*turbo\s*r)(?=\s|$)/i;
const SEGA_CD_EXCLUDED_FAMILY_RE = /\b(?:sega\s+genesis|genesis|mega\s*drive|megadrive|sega\s+mega\s*drive|sega\s+master\s+system|master\s+system|sms|sega\s+game\s+gear|game\s+gear|sega\s+32x|32x|cdx|sega\s+cdx|sega\s+32x\s+cd|32x\s+cd)\b/i;
const SEGA_SATURN_EXCLUDED_FAMILY_RE = /\b(?:sega(?!\s+saturn\b)|ss|sega\s+cd|genesis|mega\s*drive|dreamcast|sega\s*32x|32x|saturn\s+st\s*[- ]?\s*v|st\s*[- ]?\s*v|saturn\s+gun\s+games)\b/i;
const XBOX360_EXCLUDED_FAMILY_RE = /\b(?:microsoft(?!\s+xbox\s*360\b)|microsoft\s+xbox(?!\s*360\b)|original\s+xbox|xbox\s+classic|xbox\s+one|xbox\s+series|xbox\s+live\s+arcade|xbla)\b/i;
const XBOX_EXCLUDED_FAMILY_RE = /\b(?:microsoft(?!\s+xbox\b)|microsoft\s+xbox\s*360|xbox\s*360|x360|xbox\s+one|xbox\s+series|xbox\s+live\s+arcade|xbla)\b/i;
const MASTER_SYSTEM_EXCLUDED_FAMILY_RE = /\bmaster\s+system\s+gun\s+games\b/i;
const COLECOVISION_EXCLUDED_FAMILY_RE = /\b(?:coleco\s+adam|adam|coleco\s+telstar|telstar)\b/i;
const MATTEL_INTELLIVISION_EXCLUDED_FAMILY_RE = /\b(?:mattel(?!\s+intellivision\b)|intv|m\s+network|intellivision\s+(?:amico|flashback|lives)|amico)\b/i;
const WONDERSWAN_EXCLUDED_FAMILY_RE = /\b(?:bandai\s+wonder\s*swan\s*color|wonder\s*swan\s*color|wonderswan\s*color|wsc|swan\s*crystal|swancrystal|ws)\b/i;
const WONDERSWAN_COLOR_EXCLUDED_FAMILY_RE = /\b(?:swan\s*crystal|swancrystal|ws)\b/i;
const N64_EXCLUDED_FAMILY_RE = /\b(?:nintendo\s*64\s*dd|nintendo\s*64\s*disk\s*drive|n64\s*disk\s*drive|n64\s*dd|n64dd|64\s*dd|64dd|dd)\b/i;
const NINTENDO_DS_EXCLUDED_FAMILY_RE = /\b(?:new\s+nintendo\s*3\s*ds|nintendo\s*3\s*ds|3\s*ds|3ds|nintendo\s*dsi\s*ware|dsi\s*ware|dsiware|dsi|handheld)\b/i;
const NINTENDO_SWITCH_EXCLUDED_FAMILY_RE = /\b(?:nintendo(?!\s+switch\b)|nintendo\s+switch\s*2|switch\s*2|nintendo\s+e\s*shop|e\s*shop|eshop|nintendo\s+switch\s+online|switch\s+online|handheld|switch\s+(?:to|between|view|panel|mode|regular|chat)|(?:mode|view)\s+switch(?:er)?)\b/i;
const NINTENDO_WII_EXCLUDED_FAMILY_RE = /\b(?:nintendo(?!\s+wii\b)|nintendo\s+wii\s*u\s*ware|wii\s*u\s*ware|wiiu\s*ware|nintendo\s+wii\s*u|wii\s*u|wiiu|nintendo\s+wii\s*ware|wii\s*ware|wiiware|motion\s+controls?)\b/i;
const NINTENDO_WIIWARE_EXCLUDED_FAMILY_RE = /\b(?:nintendo(?!\s+wii\s*ware\b)|nintendo\s+wii\s*u(?:\s*ware|\s+vc)?|wii\s*u(?:\s*ware|\s+vc)?|wiiu(?:\s*ware)?|wii\b(?!\s*ware)|motion\s+controls?)\b/i;
const NINTENDO_WII_U_WARE_EXCLUDED_FAMILY_RE = /\b(?:nintendo(?!\s+wii\s*u\s*ware\b)|nintendo\s+wii\s*ware|wii\s*ware|wiiware|nintendo\s+wii\s*u\s*vc|wii\s*u\s*vc|wiiu\s*vc|wii\b(?!\s*u\s*ware)|wii\s*u\b(?!\s*ware)|wiiu\b(?!\s*ware)|motion\s+controls?)\b/i;
const NINTENDO_WII_U_VC_EXCLUDED_FAMILY_RE = /\b(?:nintendo(?!\s+wii\s*u\s*(?:vc|virtual\s+console)\b)|nintendo\s+wii\s*ware|wii\s*ware|wiiware|nintendo\s+wii\s*u\s*ware|wii\s*u\s*ware|wiiu\s*ware|wii\b(?!\s*u\s*(?:vc|virtual\s+console)\b)|wii\s*u\b(?!\s*(?:vc|virtual\s+console)\b)|wiiu\b(?!\s*(?:vc|virtual\s+console)\b)|motion\s+controls?)\b/i;
const NINTENDO_WII_U_EXCLUDED_FAMILY_RE = /\b(?:nintendo(?!\s+wii\s*u\b|\s+wiiu\b)|nintendo\s+wii\s*ware|wii\s*ware|wiiware|nintendo\s+wii\s*u\s*(?:ware|vc|virtual\s+console)|nintendo\s+wiiu\s*(?:ware|vc|virtual\s+console)|wii\s*u\s*(?:ware|vc|virtual\s+console)|wiiu\s*(?:ware|vc|virtual\s+console)|wii\b(?!\s*u\b)|motion\s+controls?)\b/i;
const NINTENDO_GBC_EXCLUDED_FAMILY_RE = /\b(?:nintendo(?!\s+game\s*boy\s*color)|nintendo\s+game\s*boy\s+advance|game\s*boy\s+advance|gameboy\s+advance|gba|nintendo\s+game\s*boy(?!\s*color)|game\s*boy(?!\s*color)|gameboy(?!\s*color)|gb|handheld)\b/i;
const ATARI_JAGUAR_EXCLUDED_FAMILY_RE = /\b(?:atari(?!\s+jaguar\b)|atari\s+jaguar\s+cd|jaguar\s+cd|jaguar\s+xj\s*220|xj\s*220|automotive|automobile|vehicle|cars?|animal|big\s+cat)\b/i;
const PANASONIC_3DO_EXCLUDED_FAMILY_RE = /\b(?:panasonic(?!\s+3do\b)|3do\s+m2|panasonic\s+m2|m2|fz\s*[- ]?\s*(?:1|10)|the\s+3do\s+company|3do\s+company|company\s+history|hardware\s+company)\b/i;
const TANDY_COCO_EXCLUDED_FAMILY_RE = /\b(?:tandy(?!\s+(?:trs\s*80\s+color\s+computer|color\s+computer|coco)\b)|radio\s+shack(?!\s+color\s+computer\b)|trs\s*80(?!\s+(?:color\s+computer|coco)\b)|(?<!tandy\s)(?<!trs\s80\s)(?<!trs80\s)(?<!trs-80\s)coco\s*[23]?\b|trs\s*80\s+model\s*(?:i|ii|iii|iv|1|2|3|4)|trs\s*80\s+mc\s*10|dragon\s*(?:32|64)?\b)\b/i;

export function normalizeContractText(value = '') {
  return String(value || '')
    .toLowerCase()
    .replace(/&/g, ' and ')
    // WHY(DEWEY-MSX2PLUS-CONTRACT-01): punctuation stripping made MSX2+ look
    // identical to MSX2; keep plus-bearing platform aliases distinct.
    .replace(/\+/g, ' plus ')
    .replace(/[^a-z0-9\s]/g, ' ')
    .replace(/\s+/g, ' ')
    .trim();
}

function aliasMatches(normalizedText = '', alias = '') {
  const aliasKey = normalizeContractText(alias);
  if (!normalizedText || !aliasKey) return false;
  return new RegExp(`(^|\\s)${escapeRegExp(aliasKey)}(?=\\s|$)`).test(normalizedText);
}

function escapeRegExp(value = '') {
  return String(value).replace(/[.*+?^${}()|[\]\\]/g, '\\$&');
}

export function consolePlatformContracts() {
  return CONSOLE_PLATFORM_CONTRACTS.map(contract => ({
    ...contract,
    aliases: [...contract.aliases],
  }));
}

export function consolePlatformContractForValue(value = '') {
  const normalized = normalizeContractText(value);
  if (!normalized) return null;
  return CONSOLE_PLATFORM_CONTRACTS.find(contract =>
    normalizeContractText(contract.platform) === normalized ||
    normalizeContractText(contract.label) === normalized ||
    contract.aliases.some(alias => normalizeContractText(alias) === normalized)
  ) || null;
}

export function consolePlatformContractForText(text = '') {
  const rawText = String(text || '');
  const normalized = normalizeContractText(text);
  if (!normalized) return null;
  return CONSOLE_PLATFORM_CONTRACTS.find(contract =>
    !(contract.platform === 'Sony Playstation' && PS1_EXCLUDED_FAMILY_RE.test(normalized)) &&
    !(contract.platform === 'Sony Playstation 2' && PS2_EXCLUDED_FAMILY_RE.test(normalized)) &&
    !(contract.platform === 'Sony Playstation 3' && PS3_EXCLUDED_FAMILY_RE.test(normalized)) &&
    !(contract.platform === 'Sony PSP' && PSP_EXCLUDED_FAMILY_RE.test(normalized)) &&
    !(contract.platform === 'NEC TurboGrafx-16' && TURBOGRAFX_EXCLUDED_FAMILY_RE.test(normalized)) &&
    !(contract.platform === 'Commodore Amiga' && AMIGA_EXCLUDED_FAMILY_RE.test(normalized)) &&
    !(contract.platform === 'Sinclair ZX Spectrum' && ZX_SPECTRUM_EXCLUDED_FAMILY_RE.test(normalized)) &&
    !(contract.platform === 'Amstrad CPC' && AMSTRAD_CPC_EXCLUDED_FAMILY_RE.test(normalized)) &&
    !(contract.platform === 'Sharp X68000' && SHARP_X68000_EXCLUDED_FAMILY_RE.test(normalized)) &&
    !(contract.platform === 'Microsoft Windows 3.x' && WINDOWS3X_EXCLUDED_FAMILY_RE.test(normalized)) &&
    !(contract.platform === 'Windows' && WINDOWS_EXCLUDED_FAMILY_RE.test(normalized)) &&
    !(contract.platform === 'ScummVM' && SCUMMVM_EXCLUDED_FAMILY_RE.test(normalized)) &&
    !(contract.platform === 'OpenBOR' && OPENBOR_EXCLUDED_FAMILY_RE.test(normalized)) &&
    !(contract.platform === 'Big Fish Games' && BIG_FISH_GAMES_EXCLUDED_FAMILY_RE.test(normalized)) &&
    !(contract.platform === 'Microsoft MSX' && MSX_EXCLUDED_FAMILY_RE.test(normalized)) &&
    !(contract.platform === 'Microsoft MSX2' && MSX2_EXCLUDED_FAMILY_RE.test(rawText)) &&
    !(contract.platform === 'Sega CD' && SEGA_CD_EXCLUDED_FAMILY_RE.test(normalized)) &&
    !(contract.platform === 'Sega Saturn' && SEGA_SATURN_EXCLUDED_FAMILY_RE.test(normalized)) &&
    !(contract.platform === 'Microsoft Xbox 360' && XBOX360_EXCLUDED_FAMILY_RE.test(normalized)) &&
    !(contract.platform === 'Microsoft Xbox' && XBOX_EXCLUDED_FAMILY_RE.test(normalized)) &&
    !(contract.platform === 'Sega Master System' && MASTER_SYSTEM_EXCLUDED_FAMILY_RE.test(normalized)) &&
    !(contract.platform === 'ColecoVision' && COLECOVISION_EXCLUDED_FAMILY_RE.test(normalized)) &&
    !(contract.platform === 'Mattel Intellivision' && MATTEL_INTELLIVISION_EXCLUDED_FAMILY_RE.test(normalized)) &&
    !(contract.platform === 'WonderSwan Color' && WONDERSWAN_COLOR_EXCLUDED_FAMILY_RE.test(normalized)) &&
    !(contract.platform === 'WonderSwan' && WONDERSWAN_EXCLUDED_FAMILY_RE.test(normalized)) &&
    !(contract.platform === 'Nintendo 64' && N64_EXCLUDED_FAMILY_RE.test(normalized)) &&
    !(contract.platform === 'Nintendo DS' && NINTENDO_DS_EXCLUDED_FAMILY_RE.test(normalized)) &&
    !(contract.platform === 'Nintendo Switch' && NINTENDO_SWITCH_EXCLUDED_FAMILY_RE.test(normalized)) &&
    !(contract.platform === 'Nintendo Wii' && NINTENDO_WII_EXCLUDED_FAMILY_RE.test(normalized)) &&
    !(contract.platform === 'Nintendo WiiWare' && NINTENDO_WIIWARE_EXCLUDED_FAMILY_RE.test(normalized)) &&
    !(contract.platform === 'Nintendo Wii U Ware' && NINTENDO_WII_U_WARE_EXCLUDED_FAMILY_RE.test(normalized)) &&
    !(contract.platform === 'Nintendo Wii U VC' && NINTENDO_WII_U_VC_EXCLUDED_FAMILY_RE.test(normalized)) &&
    !(contract.platform === 'Nintendo Wii U' && NINTENDO_WII_U_EXCLUDED_FAMILY_RE.test(normalized)) &&
    !(contract.platform === 'Nintendo Game Boy Color' && NINTENDO_GBC_EXCLUDED_FAMILY_RE.test(normalized)) &&
    !(contract.platform === 'Future Pinball' && FUTURE_PINBALL_EXCLUDED_FAMILY_RE.test(normalized)) &&
    !(contract.platform === 'GOG.com' && GOG_EXCLUDED_FAMILY_RE.test(normalized)) &&
    !(contract.platform === 'DOS Box' && DOSBOX_EXCLUDED_FAMILY_RE.test(normalized)) &&
    !(contract.platform === 'Microsoft MS-DOS' && MSDOS_EXCLUDED_FAMILY_RE.test(normalized)) &&
    !(contract.platform === 'PC GAMES' && PCGAMES_EXCLUDED_FAMILY_RE.test(normalized)) &&
    !(contract.platform === 'TeknoParrot' && TEKNOPARROT_EXCLUDED_FAMILY_RE.test(normalized)) &&
    !(contract.platform === 'Atari Jaguar' && ATARI_JAGUAR_EXCLUDED_FAMILY_RE.test(normalized)) &&
    !(contract.platform === 'Panasonic 3DO' && PANASONIC_3DO_EXCLUDED_FAMILY_RE.test(normalized)) &&
    !(contract.platform === 'Tandy TRS-80 Color Computer' && TANDY_COCO_EXCLUDED_FAMILY_RE.test(normalized)) &&
    (
      aliasMatches(normalized, contract.platform) ||
      aliasMatches(normalized, contract.label) ||
      contract.aliases.some(alias => aliasMatches(normalized, alias))
    )
  ) || null;
}

export function isConsoleContractPlatform(value = '') {
  return Boolean(consolePlatformContractForValue(value));
}

export function platformMatchesConsoleContract(value = '', contract = null) {
  if (!contract) return false;
  const valueContract = consolePlatformContractForValue(value);
  return valueContract?.platform === contract.platform;
}

export function shouldBypassArcadeGalleryForConsoleContract(query = '') {
  const text = String(query || '');
  const contract = consolePlatformContractForText(text);
  if (contract?.platform === 'TeknoParrot') {
    // WHY(DEWEY-TEKNOPARROT-CONTRACT-01): TeknoParrot uses cabinet/marquee
    // archive media terms; explicit TeknoParrot wording must stay off the
    // generic arcade gallery path even when those media words are present.
    return true;
  }
  // WHY(DEWEY-CONSOLE-CONTRACT-01): explicit contracted console wording is a
  // hard local-platform request; arcade gallery may still run for cabinet words.
  return Boolean(contract && !ARCADE_MEDIA_CONTEXT_RE.test(text));
}

export function shouldCarryActiveConsolePlatform(message = '', activePlatform = '') {
  const text = String(message || '').trim();
  const activeContract = consolePlatformContractForValue(activePlatform);
  if (!text || !activeContract) return null;
  if (consolePlatformContractForText(text)) return null;
  if (activeContract.platform === 'Nintendo DS' && NINTENDO_DS_EXCLUDED_FAMILY_RE.test(text)) return null;
  if (activeContract.platform === 'Nintendo Switch' && NINTENDO_SWITCH_EXCLUDED_FAMILY_RE.test(normalizeContractText(text))) return null;
  if (activeContract.platform === 'Nintendo Wii' && NINTENDO_WII_EXCLUDED_FAMILY_RE.test(text)) return null;
  if (activeContract.platform === 'Nintendo WiiWare' && NINTENDO_WIIWARE_EXCLUDED_FAMILY_RE.test(text)) return null;
  if (activeContract.platform === 'Nintendo Wii U Ware' && NINTENDO_WII_U_WARE_EXCLUDED_FAMILY_RE.test(text)) return null;
  if (activeContract.platform === 'Nintendo Wii U VC' && NINTENDO_WII_U_VC_EXCLUDED_FAMILY_RE.test(text)) return null;
  if (activeContract.platform === 'Nintendo Wii U' && NINTENDO_WII_U_EXCLUDED_FAMILY_RE.test(text)) return null;
  if (activeContract.platform === 'Nintendo Game Boy Color' && NINTENDO_GBC_EXCLUDED_FAMILY_RE.test(text)) return null;
  if (activeContract.platform === 'Future Pinball' && FUTURE_PINBALL_EXCLUDED_FAMILY_RE.test(normalizeContractText(text))) return null;
  if (activeContract.platform === 'GOG.com' && GOG_EXCLUDED_FAMILY_RE.test(normalizeContractText(text))) return null;
  if (activeContract.platform === 'Windows' && WINDOWS_ACTIVE_BREAK_RE.test(normalizeContractText(text))) return null;
  if (activeContract.platform === 'ScummVM' && SCUMMVM_ACTIVE_BREAK_RE.test(normalizeContractText(text))) return null;
  if (activeContract.platform === 'OpenBOR' && OPENBOR_ACTIVE_BREAK_RE.test(normalizeContractText(text))) return null;
  if (activeContract.platform === 'Big Fish Games' && BIG_FISH_GAMES_ACTIVE_BREAK_RE.test(normalizeContractText(text))) return null;
  if (activeContract.platform === 'DOS Box' && DOSBOX_ACTIVE_BREAK_RE.test(normalizeContractText(text))) return null;
  if (activeContract.platform === 'PC GAMES' && PCGAMES_ACTIVE_BREAK_RE.test(normalizeContractText(text))) return null;
  if (activeContract.platform === 'TeknoParrot' && TEKNOPARROT_ACTIVE_BREAK_RE.test(normalizeContractText(text))) return null;
  if (activeContract.platform === 'Sega Saturn' && SEGA_SATURN_EXCLUDED_FAMILY_RE.test(normalizeContractText(text))) return null;
  if (activeContract.platform === 'Microsoft Xbox 360' && XBOX360_EXCLUDED_FAMILY_RE.test(normalizeContractText(text))) return null;
  if (activeContract.platform === 'Microsoft Xbox' && XBOX_EXCLUDED_FAMILY_RE.test(normalizeContractText(text))) return null;
  if (activeContract.platform === 'Mattel Intellivision' && MATTEL_INTELLIVISION_EXCLUDED_FAMILY_RE.test(normalizeContractText(text))) return null;
  if (activeContract.platform === 'Atari Jaguar' && ATARI_JAGUAR_EXCLUDED_FAMILY_RE.test(normalizeContractText(text))) return null;
  if (activeContract.platform === 'Panasonic 3DO' && PANASONIC_3DO_EXCLUDED_FAMILY_RE.test(normalizeContractText(text))) return null;
  if (activeContract.platform === 'Tandy TRS-80 Color Computer' && TANDY_COCO_EXCLUDED_FAMILY_RE.test(normalizeContractText(text))) return null;
  // WHY(DEWEY-CONSOLE-CONTRACT-02): after a console card, bare new-title turns
  // should keep the active console unless the user asks for arcade media.
  return ARCADE_MEDIA_CONTEXT_RE.test(text) ? null : activeContract;
}
