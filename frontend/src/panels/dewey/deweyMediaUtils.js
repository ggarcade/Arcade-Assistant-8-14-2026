import {
  READY_ARCHIVE_PLATFORM_ALIAS_GROUPS,
  readyArchivePlatformContractForText,
  readyArchivePlatformContractForValue,
  readyArchiveMediaRank,
} from '../../../../shared/deweyReadyArchivePlatforms.js'

const SHOW_MEDIA_RE = /\b(show(?:\s+me)?|need\s+to\s+see|can\s+(?:you|i)\s+(?:show|see)|(?:i\s+)?(?:would\s+like|want|wanna|like)\s+to\s+see|i'?d\s+like\s+to\s+see|let\s+me\s+see|display|pull\s+up|bring\s+up|pictures?|images?|photos?|screenshots?|visuals?|gallery|look(?:ed)?\s+like|what\s+(?:did|does)|play\b.{0,60}\bvideo|show(?:\s+me)?\s+(?:it|the\s+game)?\s*moving)\b/i
const STT_SHOW_MEDIA_RE = /\b(?:(?:he|it|she|they)\s+)?showed\s+me\b/i
const MEDIA_TARGET_RE = /\b(cabinet|machine|upright|cocktail|red\s+tent|console|system|controller|gamepad|control\s+pad|accessor(?:y|ies)|zapper|light\s*gun|lightgun|r\.?\s*o\.?\s*b\.?|power\s+pad|box|packaging|came\s+in|marquee|signage|arcade\s+panel|control\s+panel|controls?\s+panel|side\s+art|sideart|side\s+panel|bezel|flyers?|advertisements?|promo(?:tional)?\s+art|clear\s+logo|logo|title\s+screen|gameplay|video(?:\s*snap)?|snap|clip|footage|playing|game\s+playing|moving|look(?:ed)?\s+like|screenshots?|pictures?|images?|photos?)\b/i
const HARDWARE_TARGET_RE = /\b(playchoice(?:-|\s*)10|playchoice|nintendo\s+vs\.?\s+system|nintendo\s+vs|vs\.?\s+system|vs\.?\s+duck\s+hunt|red\s+tent)\b/i
const PLATFORM_LIST_ALIAS_PATTERN = String.raw`(?:sega\s+genesis|genesis|sega\s+mega\s+drive|mega\s*drive|sega\s+dreamcast|dreamcast|dc|sega\s+saturn|saturn|microsoft\s+xbox\s*360|xbox\s*360|xbox360|x360|microsoft\s+xbox|original\s+xbox|xbox\s+classic|xbox|sega\s*[-]?\s*cd|segacd|mega\s*[-]?\s*cd|megacd|sega\s+mega\s*[-]?\s*cd|sega\s+megacd|sega\s+game\s+gear|game\s+gear|sega\s+master\s+system|master\s+system|sms|sega\s+mark\s+(?:iii|3)|bandai\s+wonderswan\s+color|bandai\s+wonder\s+swan\s+color|wonderswan\s+color|wonder\s+swan\s+color|wsc|bandai\s+wonderswan|bandai\s+wonder\s+swan|wonderswan|wonder\s+swan|mattel\s+intellivision|intellivision|colecovision|coleco\s+vision|sony\s+playstation\s+3|sony\s+playstation3|playstation\s+3|playstation3|ps3|sony\s+playstation\s+2|sony\s+playstation2|playstation\s+2|playstation2|ps2|sony\s+psp\s+minis?|psp\s+minis?|sony\s+playstation\s+minis?|playstation\s+minis?|sony\s+minis?|ps\s+minis?|sony\s+playstation\s+portable|playstation\s+portable|sony\s+psp|psp|sony\s+playstation|playstation\s+1|playstation|ps1|psx|ps\s+one|psone|atari\s+2600|2600|atari\s+vcs|atari\s+7800|7800|atari\s+jaguar|jaguar|atari\s+lynx|lynx|atari\s+st|atarist|atari\s+520\s*st|atari\s+1040\s*st|atari\s+ste|atari\s+mega\s+st|apple\s+ii(?:\s*plus|\+|e|c)?|apple\s+2(?:\s*plus|e|c)?|sinclair\s+zx\s+spectrum|zx\s+spectrum(?:\s*(?:48k|128k))?|spectrum(?:\s*(?:48k|128k))?|amstrad\s+cpc(?:\s*(?:464|664|6128))?|cpc\s*(?:464|664|6128)?|sharp\s+x\s*68000|x\s*68000|x68k|microsoft\s+windows\s+3\s*(?:\.?\s*x|x|\.?\s*0|\.?\s*1|\.?\s*11)|windows\s+3\s*(?:\.?\s*x|x|\.?\s*0|\.?\s*1|\.?\s*11)|win\s*3\s*(?:\.?\s*x|x|\.?\s*0|\.?\s*1|\.?\s*11)|win3x|microsoft\s+msx\s*2\s*(?:\+|plus)|msx\s*2\s*(?:\+|plus)|msx2\s*(?:\+|plus)|microsoft\s+msx\s*2|msx\s*2|msx2|microsoft\s+msx(?:\s*1)?|msx\s*1|msx1|msx|nes|nintendo\s+entertainment\s+system|snes|super\s+nintendo|nintendo\s*64\s*(?:dd|disk\s*drive)|n64\s*(?:dd|disk\s*drive)|64\s*dd|nintendo\s*64|n\s*64|nintendo\s+ds|nintendo\s+dual\s+screen|nds|ds|nintendo\s+switch|switch|nintendo\s+game\s*cube|game\s*cube|gamecube|gcn|nec\s+turbografx\s*[-]?\s*cd|nec\s+turbo\s*grafx\s*[-]?\s*cd|turbografx\s*[-]?\s*cd|turbografxcd|turbo\s*grafx\s*[-]?\s*cd|turbo\s*cd|turbocd|turbo\s*duo|turboduo|pc\s*-?\s*engine\s+cd(?:\s*[-]?\s*rom\s*2)?|pc\s+engine\s+super\s+cd(?:\s*[-]?\s*rom\s*2)?|pce\s*[-]?\s*cd|pcecd|super\s+cd(?:\s*[-]?\s*rom\s*2)?|nec\s+turbografx\s*[-]?\s*16|turbografx\s*[-]?\s*16|turbo\s*grafx\s*[-]?\s*16|turbografx|turbo\s*grafx|tg\s*[-]?\s*16|pc\s+engine|nintendo\s+game\s+boy\s+advance|game\s*boy\s+advance|gba|nintendo\s+game\s+boy\s+color|game\s+boy\s+color|gameboy\s+color|gameboycolor|gbc|nintendo\s+game\s+boy|game\s+boy|gameboy|gb|nintendo\s+wii\s+u\s*ware|nintendo\s+wiiu\s+ware|wii\s+u\s*ware|wiiu\s+ware|wiiuware|nintendo\s+wii\s+u\s*(?:vc|virtual\s+console)|nintendo\s+wiiu\s+(?:vc|virtual\s+console)|wii\s+u\s*(?:vc|virtual\s+console)|wiiu\s+(?:vc|virtual\s+console)|nintendo\s+wii\s+u|wii\s+u|wiiu|nintendo\s+wii\s*ware|wii\s*ware|wiiware|nintendo\s+wii|wii|commodore\s*64|commodore64|c64|microsoft\s+ms\s*[-]?\s*dos|ms\s*[-]?\s*dos|msdos|dos|commodore\s+amiga\s+cd\s*32|amiga\s+cd\s*32|commodore\s+cd\s*32|cd\s*[-]?\s*32|commodore\s+amiga|amiga\s+500|a500|amiga\s+600|a600|amiga\s+1200|a1200|amiga|arcade|mame)`
const PLATFORM_GAME_LIST_RE = new RegExp(
  // WHY(DEWEY-MSX2PLUS-CONTRACT-01): literal-plus aliases do not end on a word
  // boundary, so platform-list detection needs non-alphanumeric boundaries.
  String.raw`(?:^|[^a-z0-9])${PLATFORM_LIST_ALIAS_PATTERN}(?=$|[^a-z0-9]).{0,40}\b(?:games|titles|library|collection)\b|\b(?:games|titles|library|collection)\b.{0,40}(?:^|[^a-z0-9])${PLATFORM_LIST_ALIAS_PATTERN}(?=$|[^a-z0-9])`,
  'i'
)
const UNSAFE_TEXT_ARTWORK_RE = /\b(?:tinkletink|tinkle\s+tale|twinkle\s+tail|claire\s+wars)\b/i
const INCOMPLETE_PLATFORM_PHRASE_RE = /\b(?:from|on|for)(?:\s+(?:the\s+)?)?$/i
const BARE_SONIC_ONE_RE = /\bsonic\s+(?:1|one)\b(?![^.?!]*\b(?:sega\s+genesis|genesis|sega\s+mega\s+drive|mega\s*drive)\b)/i
const SONY_PSP_EXCLUDED_PLATFORM_RE = /(?:^|\s)(?:psp\s*minis?|playstation\s*(?:1|2|3|4|5|vita|mini|minis)|ps\s*(?:1|2|3|4|5|minis?)|psx|vita)(?=\s|$)/i
const SONY_PSP_MINIS_CONTEXT_RE = /(?:^|\s)(?:sony\s+psp\s+minis?|psp\s+minis?|sony\s+playstation\s+minis?|playstation\s+minis?|sony\s+minis?|ps\s+minis?)(?=\s|$)/i
const SONY_PSP_CONTEXT_RE = /(?:^|\s)(?:sony\s+playstation\s+portable|playstation\s+portable|sony\s+psp|psp)(?=\s|$)/i
const ZX_SPECTRUM_EXCLUDED_PLATFORM_RE = /\b(?:zx\s*81|zx81|sinclair\s+ql|timex\s+sinclair|zx\s+spectrum\s+next)\b/i
const AMSTRAD_CPC_EXCLUDED_PLATFORM_RE = /\b(?:amstrad\s+gx\s*4000|gx\s*4000|gx4000)\b/i
const SHARP_X68000_EXCLUDED_PLATFORM_RE = /\b(?:x\s*68\b|x68\b|x\s*68030|x68030)\b/i
const WINDOWS3X_EXCLUDED_PLATFORM_RE = /\b(?:windows\s*(?:95|98|me|xp|vista|7|8|10|11|2000|nt|ce)|win\s*32|win32|pc\s+games|dos\s+box)\b/i
const WINDOWS3X_CONTEXT_RE = /(?:^|\s)(?:microsoft\s+windows\s+3\s*(?:\.?\s*x|x|\.?\s*0|\.?\s*1|\.?\s*11)|windows\s+3\s*(?:\.?\s*x|x|\.?\s*0|\.?\s*1|\.?\s*11)|win\s*3\s*(?:\.?\s*x|x|\.?\s*0|\.?\s*1|\.?\s*11)|win3x)(?=\s|$)/i
const WINDOWS_EXCLUDED_PLATFORM_RE = /(?:^|\s)(?:windows\s*3\s*(?:\.?\s*x|x|\.?\s*0|\.?\s*1|\.?\s*11)|win\s*3\s*(?:\.?\s*x|x|\.?\s*0|\.?\s*1|\.?\s*11)|win3x|win\b|pc\b|pc\s+games|dos\s+box|microsoft\s+ms\s*[-]?\s*dos|ms\s*[-]?\s*dos|msdos|dos\b|gog(?:\s+com)?|gog\s+galaxy|steam|scummvm|openbor|big\s+fish\s+games|future\s+pinball|visual\s+pinball|pinball\s*fx(?:\s*[123])?|teknoparrot|tekno\s+parrot|arcade|mame|store|launcher)(?=\s|$)/i
const SCUMMVM_EXCLUDED_PLATFORM_RE = /(?:^|\s)(?:(?<!scumm\s)vm\b|scumm\b(?!\s*vm)|adventure\s+games?|point\s+(?:and|&)\s+click|lucas\s*arts?|launcher|dos\s+box|microsoft\s+ms\s*[-]?\s*dos|ms\s*[-]?\s*dos|msdos|dos\b|windows(?:\s*(?:3\s*(?:\.?\s*x|x|\.?\s*0|\.?\s*1|\.?\s*11)|95|98|me|xp|vista|7|8|10|11|2000|nt|ce))?|win\s*32|pc\b|pc\s+games|gog(?:\s+com)?|gog\s+galaxy|steam|openbor|big\s+fish\s+games|future\s+pinball|visual\s+pinball|pinball\s*fx(?:\s*[123])?|teknoparrot|tekno\s+parrot|arcade|mame)(?=\s|$)/i
const OPENBOR_EXCLUDED_PLATFORM_RE = /(?:^|\s)(?:(?<!open\s)bor\b|beat\s+(?:em|them)\s+up|brawlers?|launcher|dos\s+box|microsoft\s+ms\s*[-]?\s*dos|ms\s*[-]?\s*dos|msdos|dos\b|windows(?:\s*(?:3\s*(?:\.?\s*x|x|\.?\s*0|\.?\s*1|\.?\s*11)|95|98|me|xp|vista|7|8|10|11|2000|nt|ce))?|win\s*32|pc\b|pc\s+games|gog(?:\s+com)?|gog\s+galaxy|steam|scummvm|big\s+fish\s+games|future\s+pinball|visual\s+pinball|pinball\s*fx(?:\s*[123])?|teknoparrot|tekno\s+parrot|arcade|mame)(?=\s|$)/i
const BIG_FISH_GAMES_EXCLUDED_PLATFORM_RE = /(?:^|\s)(?:big\s+fish\b(?!\s+games\b)|bigfish\b(?!\s*games\b)|bfg|(?<!big\s)fish(?:ing)?|hidden\s+objects?|casual\s+games?|launcher|store|pc\b|pc\s+games|windows(?:\s*(?:3\s*(?:\.?\s*x|x|\.?\s*0|\.?\s*1|\.?\s*11)|95|98|me|xp|vista|7|8|10|11|2000|nt|ce))?|win\s*32|dos\s+box|microsoft\s+ms\s*[-]?\s*dos|ms\s*[-]?\s*dos|msdos|dos\b|gog(?:\s+com)?|gog\s+galaxy|steam|scummvm|openbor|future\s+pinball|visual\s+pinball|pinball\s*fx(?:\s*[123])?|teknoparrot|tekno\s+parrot|arcade|mame)(?=\s|$)/i
const GOG_EXCLUDED_PLATFORM_RE = /(?:^|\s)(?:gog\s+galaxy|pc\s+games|windows(?:\s*(?:3\s*(?:\.?\s*x|x|\.?\s*0|\.?\s*1|\.?\s*11)|95|98|me|xp|vista|7|8|10|11|2000|nt|ce))?|win\s*32|dos\s+box|ms\s*dos|msdos|steam|scummvm|openbor|big\s+fish\s+games|future\s+pinball|visual\s+pinball|pinball\s*fx(?:\s*[123])?|teknoparrot|tekno\s+parrot|arcade|mame|store|launcher)(?=\s|$)/i
const DOSBOX_EXCLUDED_PLATFORM_RE = /(?:^|\s)(?:dos\b(?!\s*box)|microsoft\s+ms\s*[-]?\s*dos|ms\s*[-]?\s*dos|msdos|pc|windows(?:\s*(?:3\s*(?:\.?\s*x|x|\.?\s*0|\.?\s*1|\.?\s*11)|95|98|me|xp|vista|7|8|10|11|2000|nt|ce))?|win\s*32|pc\s+games|gog(?:\s+com)?|gog\s+galaxy|scummvm|openbor|big\s+fish\s+games|arcade|mame|store|launcher)(?=\s|$)/i
const PCGAMES_EXCLUDED_PLATFORM_RE = /(?:^|\s)(?:pc\s+gun\s+games|gun\s+games|windows(?:\s*(?:3\s*(?:\.?\s*x|x|\.?\s*0|\.?\s*1|\.?\s*11)|95|98|me|xp|vista|7|8|10|11|2000|nt|ce))?|win\s*32|dos\s+box|ms\s*dos|msdos|steam|gog(?:\s+com)?|gog\s+galaxy|scummvm|openbor|big\s+fish\s+games|future\s+pinball|visual\s+pinball|pinball\s*fx(?:\s*[123])?|teknoparrot|tekno\s+parrot|arcade|mame|store|launcher)(?=\s|$)/i
const TEKNOPARROT_EXCLUDED_PLATFORM_RE = /(?:^|\s)(?:pc\s+games|windows(?:\s*(?:3\s*(?:\.?\s*x|x|\.?\s*0|\.?\s*1|\.?\s*11)|95|98|me|xp|vista|7|8|10|11|2000|nt|ce))?|win\s*32|dos\s+box|ms\s*dos|msdos|steam|gog(?:\s+com)?|gog\s+galaxy|scummvm|openbor|big\s+fish\s+games|future\s+pinball|visual\s+pinball|pinball\s*fx(?:\s*[123])?|mame|launcher)(?=\s|$)/i
function hasBlockedGogArchiveContext(text = '') {
  const contract = readyArchivePlatformContractForText(text)
  return contract?.platform === 'GOG.com' && GOG_EXCLUDED_PLATFORM_RE.test(text)
}
function hasBlockedTeknoParrotArchiveContext(text = '') {
  const contract = readyArchivePlatformContractForText(text)
  // WHY(DEWEY-TEKNOPARROT-CONTRACT-01): explicit TeknoParrot Arcade/Gun Games
  // is valid, but adjacent PC/runtime words should not pre-route as media.
  return contract?.platform === 'TeknoParrot' && TEKNOPARROT_EXCLUDED_PLATFORM_RE.test(text)
}
function hasPcGamesArchiveContext(text = '') {
  return readyArchivePlatformContractForText(text)?.platform === 'PC GAMES'
}
function hasDosBoxArchiveContext(text = '') {
  return readyArchivePlatformContractForText(text)?.platform === 'DOS Box'
}
function hasWindowsArchiveContext(text = '') {
  return readyArchivePlatformContractForText(text)?.platform === 'Windows' && !WINDOWS3X_CONTEXT_RE.test(text)
}
function hasBlockedWindowsArchiveContext(text = '') {
  const contract = readyArchivePlatformContractForText(text)
  // WHY(DEWEY-WINDOWS-CONTRACT-01): broad Windows is valid, but Windows 3.x
  // and adjacent PC/DOS/store/runtime words must not pre-route to it.
  return contract?.platform === 'Windows' && !WINDOWS3X_CONTEXT_RE.test(text) && WINDOWS_EXCLUDED_PLATFORM_RE.test(text)
}
function hasScummVmArchiveContext(text = '') {
  return readyArchivePlatformContractForText(text)?.platform === 'ScummVM'
}
function hasBlockedScummVmArchiveContext(text = '') {
  const contract = readyArchivePlatformContractForText(text)
  // WHY(DEWEY-SCUMMVM-CONTRACT-01): ScummVM requires the explicit shelf name;
  // genre, DOS/Windows, launcher, and adjacent runtime words stay unclaimed.
  return contract?.platform === 'ScummVM' && SCUMMVM_EXCLUDED_PLATFORM_RE.test(text)
}
function hasOpenBorArchiveContext(text = '') {
  return readyArchivePlatformContractForText(text)?.platform === 'OpenBOR'
}
function hasBlockedOpenBorArchiveContext(text = '') {
  const contract = readyArchivePlatformContractForText(text)
  // WHY(DEWEY-OPENBOR-CONTRACT-01): OpenBOR requires explicit shelf wording;
  // bare BOR, brawler genre, launcher, and adjacent runtime words stay unclaimed.
  return contract?.platform === 'OpenBOR' && OPENBOR_EXCLUDED_PLATFORM_RE.test(text)
}
function hasBigFishGamesArchiveContext(text = '') {
  return readyArchivePlatformContractForText(text)?.platform === 'Big Fish Games'
}
function hasBlockedBigFishGamesArchiveContext(text = '') {
  const contract = readyArchivePlatformContractForText(text)
  // WHY(DEWEY-BIG-FISH-CONTRACT-01): Big Fish Games requires explicit shelf
  // wording; bare fish/fishing, genre, launcher, and store words stay unclaimed.
  return contract?.platform === 'Big Fish Games' && BIG_FISH_GAMES_EXCLUDED_PLATFORM_RE.test(text)
}
function hasBlockedDosBoxArchiveContext(text = '') {
  const contract = readyArchivePlatformContractForText(text)
  // WHY(DEWEY-DOSBOX-CONTRACT-01): DOS Box is explicit archive media; bare DOS,
  // PC, Windows, and adjacent runtime words must not pre-route to this shelf.
  return contract?.platform === 'DOS Box' && DOSBOX_EXCLUDED_PLATFORM_RE.test(text)
}
function hasBlockedPcGamesArchiveContext(text = '') {
  const contract = readyArchivePlatformContractForText(text)
  // WHY(DEWEY-PC-GAMES-CONTRACT-01): explicit PC GAMES is valid, but adjacent
  // Windows/DOS/Steam/PC Gun Games wording should not pre-route as media.
  return contract?.platform === 'PC GAMES' && PCGAMES_EXCLUDED_PLATFORM_RE.test(text)
}
const MSX_UNCLAIMED_PLATFORM_RE = /(?:^|\s)(?:microsoft\s+msx\s*turbo\s*r|msx\s*turbo\s*r)(?=\s|$)/i
const MASTER_SYSTEM_EXCLUDED_PLATFORM_RE = /(?:^|\s)(?:master\s+system\s+gun\s+games)(?=\s|$)/i
const COLECOVISION_EXCLUDED_PLATFORM_RE = /(?:^|\s)(?:coleco\s+adam|adam|coleco\s+telstar|telstar)(?=\s|$)/i
const MATTEL_INTELLIVISION_EXCLUDED_PLATFORM_RE = /(?:^|\s)(?:mattel(?!\s+intellivision\b)|intv|m\s+network|intellivision\s+(?:amico|flashback|lives)|amico)(?=\s|$)/i
const MATTEL_INTELLIVISION_CONTEXT_RE = /(?:^|\s)(?:mattel\s+intellivision|intellivision)(?=\s|$)/i
const WONDERSWAN_EXCLUDED_PLATFORM_RE = /(?:^|\s)(?:swan\s*crystal|swancrystal|ws)(?=\s|$)/i
const NINTENDO_DS_EXCLUDED_PLATFORM_RE = /(?:^|\s)(?:new\s+nintendo\s*3\s*ds|nintendo\s*3\s*ds|3\s*ds|3ds|nintendo\s*dsi\s*ware|dsi\s*ware|dsiware|dsi|handheld)(?=\s|$)/i
const NINTENDO_SWITCH_EXCLUDED_PLATFORM_RE = /(?:^|\s)(?:nintendo(?!\s+switch\b)|nintendo\s+switch\s*2|switch\s*2|nintendo\s+e\s*shop|e\s*shop|eshop|nintendo\s+switch\s+online|switch\s+online|handheld|switch\s+(?:to|between|view|panel|mode|regular|chat)|(?:mode|view)\s+switch(?:er)?)(?=\s|$)/i
const NINTENDO_SWITCH_CONTEXT_RE = /(?:^|\s)(?:nintendo\s+switch|switch)(?=\s|$)/i
const NINTENDO_WII_UNCLAIMED_PLATFORM_RE = /(?:^|\s)(?:motion\s+controls?)(?=\s|$)/i
const SEGA_STV_BARE_CONTEXT_RE = /(?:^|\s)st\s*v(?=\s|$)/i
const SEGA_STV_QUALIFIED_CONTEXT_RE = /(?:^|\s)(?:sega|saturn)\s+st\s*v(?=\s|$)/i
const SEGA_SATURN_EXCLUDED_PLATFORM_RE = /(?:^|\s)(?:sega(?!\s+saturn\b)|ss|sega\s*cd|genesis|mega\s*drive|dreamcast|sega\s*32x|32x|saturn\s*st\s*[- ]?\s*v|st\s*[- ]?\s*v|saturn\s+gun\s+games)(?=\s|$)/i
const SEGA_SATURN_CONTEXT_RE = /(?:^|\s)(?:sega\s+saturn|saturn)(?=\s|$)/i
const ATARI_JAGUAR_EXCLUDED_PLATFORM_RE = /(?:^|\s)(?:atari(?!\s+jaguar\b)|atari\s+jaguar\s+cd|jaguar\s+cd|jaguar\s+xj\s*220|xj\s*220|automotive|automobile|vehicle|cars?|animal|big\s+cat)(?=\s|$)/i
const ATARI_JAGUAR_CONTEXT_RE = /(?:^|\s)(?:atari\s+jaguar|jaguar)(?=\s|$)/i
const PANASONIC_3DO_EXCLUDED_PLATFORM_RE = /(?:^|\s)(?:panasonic(?!\s+3do\b)|3do\s+m2|panasonic\s+m2|m2|fz\s*(?:1|10)|the\s+3do\s+company|3do\s+company|company\s+history|hardware\s+company)(?=\s|$)/i
const PANASONIC_3DO_CONTEXT_RE = /(?:^|\s)(?:panasonic\s+3do|3do\s+interactive\s+multiplayer|3do)(?=\s|$)/i
const TANDY_COCO_EXCLUDED_PLATFORM_RE = /(?:^|\s)(?:tandy(?!\s+(?:trs[-\s]*80\s+color\s+computer|color\s+computer|coco)\b)|radio\s+shack(?!\s+color\s+computer\b)|trs[-\s]*80(?!\s+(?:color\s+computer|coco)\b)|(?<!tandy\s)(?<!trs\s80\s)(?<!trs80\s)(?<!trs-80\s)coco\s*[23]?\b|trs[-\s]*80\s+model\s*(?:i|ii|iii|iv|1|2|3|4)|trs[-\s]*80\s+mc\s*10|dragon\s*(?:32|64)?)(?=\s|$)/i
const TANDY_COCO_CONTEXT_RE = /(?:^|\s)(?:tandy\s+trs[-\s]*80\s+color\s+computer|trs[-\s]*80\s+color\s+computer|tandy\s+color\s+computer|radio\s+shack\s+color\s+computer|tandy\s+coco|trs[-\s]*80\s+coco|tandy\s+color\s+computer\s*[23]|trs[-\s]*80\s+color\s+computer\s*[23]|radio\s+shack\s+color\s+computer\s*[23])(?=\s|$)/i
const XBOX360_EXCLUDED_PLATFORM_RE = /(?:^|\s)(?:microsoft(?!\s+xbox\s*360\b)|microsoft\s+xbox(?!\s*360\b)|original\s+xbox|xbox\s+classic|xbox\s+one|xbox\s+series|xbox\s+live\s+arcade|xbla)(?=\s|$)/i
const XBOX360_CONTEXT_RE = /(?:^|\s)(?:microsoft\s+xbox\s*360|xbox\s*360|xbox360|x360)(?=\s|$)/i
const XBOX_EXCLUDED_PLATFORM_RE = /(?:^|\s)(?:microsoft(?!\s+xbox\b)|microsoft\s+xbox\s*360|xbox\s*360|x360|xbox\s+one|xbox\s+series|xbox\s+live\s+arcade|xbla)(?=\s|$)/i
const XBOX_CONTEXT_RE = /(?:^|\s)(?:microsoft\s+xbox|original\s+xbox|xbox\s+classic|xbox)(?=\s|$)/i
const PLATFORM_TITLE_ALIASES = [
  // WHY(DEWEY-READY-ARCHIVE-BATCH-01): remaining clean no-XML shelves share a
  // generated alias contract so frontend routing stays aligned with gateway.
  ...READY_ARCHIVE_PLATFORM_ALIAS_GROUPS,
  ['sega genesis', 'genesis', 'mega drive', 'megadrive', 'sega mega drive'],
  ['sega dreamcast', 'dreamcast', 'dc'],
  // WHY(DEWEY-SEGA-CD-CONTRACT-01): Sega CD/Mega CD are safe archive locks;
  // bare Sega, bare CD, bare Mega, and Genesis/Mega Drive stay separate.
  ['sega cd', 'sega-cd', 'segacd', 'mega cd', 'mega-cd', 'megacd', 'sega mega cd', 'sega mega-cd', 'sega megacd'],
  // WHY(DEWEY-SATURN-CONTRACT-01): Saturn is an archive-only shelf; bare Sega,
  // SS, ST-V, and Saturn Gun Games stay outside this contract.
  ['sega saturn', 'saturn'],
  // WHY(DEWEY-XBOX360-CONTRACT-01): Xbox 360 is a separate archive shelf; base
  // Xbox, One/Series, XBLA, and bare Microsoft stay outside this contract.
  ['microsoft xbox 360', 'xbox 360', 'xbox360', 'x360'],
  // WHY(DEWEY-XBOX-CONTRACT-01): Xbox is an archive-only shelf here; 360,
  // One/Series, XBLA, and bare Microsoft stay outside this base contract.
  ['microsoft xbox', 'xbox', 'original xbox', 'xbox classic'],
  // WHY(DEWEY-GAME-GEAR-CONTRACT-01): safe aliases route only the handheld
  // archive shelf; bare Sega/GG stay out.
  ['sega game gear', 'game gear'],
  // WHY(DEWEY-MASTER-SYSTEM-CONTRACT-01): SMS and qualified Mark III wording
  // are safe archive locks; bare Sega/Mark III and Game Gear/Sega CD are not.
  ['sega master system', 'master system', 'sms', 'sega mark iii', 'sega mark 3'],
  // WHY(DEWEY-COLECOVISION-CONTRACT-01): safe aliases route only the
  // ColecoVision archive shelf; bare Coleco stays outside this contract.
  ['colecovision', 'coleco vision'],
  // WHY(DEWEY-INTELLIVISION-CONTRACT-01): Intellivision is archive-only here;
  // bare Mattel, INTV, M Network, Amico, Flashback, and Lives stay unclaimed.
  ['mattel intellivision', 'intellivision'],
  // WHY(DEWEY-WONDERSWAN-COLOR-CONTRACT-01): safe Color/WSC aliases route the
  // separate WonderSwan Color archive shelf before base WonderSwan aliases.
  ['bandai wonderswan color', 'bandai wonder swan color', 'wonderswan color', 'wonder swan color', 'wsc'],
  // WHY(DEWEY-WONDERSWAN-CONTRACT-01): safe aliases route only the base
  // WonderSwan archive shelf; Color is separate and WS/SwanCrystal/Bandai stay out.
  ['bandai wonderswan', 'bandai wonder swan', 'wonderswan', 'wonder swan'],
  ['sony playstation 3', 'sony playstation3', 'playstation 3', 'playstation3', 'ps3'],
  ['sony playstation 2', 'sony playstation2', 'playstation 2', 'playstation2', 'ps2'],
  // WHY(DEWEY-PSP-MINIS-CONTRACT-01): strip Minis as a single platform phrase
  // before the shorter PSP or generic PlayStation aliases are considered.
  ['sony psp minis', 'psp minis', 'sony playstation minis', 'playstation minis', 'sony playstation mini', 'playstation mini', 'sony minis', 'ps minis'],
  // WHY(DEWEY-PSP-CONTRACT-01): PSP/PlayStation Portable is a playable
  // platform; it must not be routed as original PlayStation.
  ['sony playstation portable', 'playstation portable', 'sony psp', 'psp'],
  ['sony playstation', 'playstation', 'playstation 1', 'ps1', 'psx', 'ps one', 'psone'],
  ['sega'],
  ['atari 2600', '2600', 'atari vcs'],
  ['atari 7800', '7800'],
  // WHY(DEWEY-JAGUAR-CONTRACT-01): Jaguar is accepted only as the base
  // archive platform alias; unsafe Jaguar CD/XJ220 contexts are guarded above.
  ['atari jaguar', 'jaguar'],
  // WHY(DEWEY-3DO-CONTRACT-01): 3DO aliases route only the base archive shelf;
  // bare Panasonic, M2, FZ hardware, and company wording stay unclaimed.
  ['panasonic 3do', '3do', '3do interactive multiplayer'],
  // WHY(DEWEY-TANDY-COCO-CONTRACT-01): only qualified CoCo/Color Computer
  // aliases route this archive shelf; bare CoCo/TRS-80/Tandy stay unclaimed.
  ['tandy trs 80 color computer', 'tandy trs-80 color computer', 'trs 80 color computer', 'trs-80 color computer', 'tandy color computer', 'radio shack color computer', 'tandy coco', 'trs 80 coco', 'trs-80 coco', 'tandy color computer 2', 'tandy color computer 3', 'trs 80 color computer 2', 'trs 80 color computer 3', 'trs-80 color computer 2', 'trs-80 color computer 3', 'radio shack color computer 2', 'radio shack color computer 3'],
  ['atari lynx', 'lynx'],
  // WHY(DEWEY-ATARI-ST-CONTRACT-01): bare ST is too ambiguous for frontend
  // pre-chat archive routing; only explicit Atari ST/model wording is safe.
  ['atari st', 'atarist', 'atari 520st', 'atari 520 st', 'atari 1040st', 'atari 1040 st', 'atari ste', 'atari mega st'],
  // WHY(DEWEY-APPLE2-CONTRACT-01): Apple II aliases are explicit computer
  // family/model names; bare Apple, bare II, and IIGS remain unclaimed.
  ['apple ii', 'apple 2', 'apple ii plus', 'apple 2 plus', 'apple iie', 'apple 2e', 'apple iic', 'apple 2c'],
  // WHY(DEWEY-ZX-SPECTRUM-CONTRACT-01): Spectrum archive routing needs safe
  // model aliases while bare ZX/Sinclair and ZX Spectrum Next stay unclaimed.
  ['sinclair zx spectrum', 'zx spectrum 48k', 'zx spectrum 128k', 'zx spectrum', 'spectrum 48k', 'spectrum 128k', 'spectrum'],
  // WHY(DEWEY-AMSTRAD-CPC-CONTRACT-01): CPC archive routing accepts exact
  // model aliases while bare Amstrad/GX4000 stay unclaimed.
  ['amstrad cpc 464', 'amstrad cpc 664', 'amstrad cpc 6128', 'amstrad cpc', 'cpc 464', 'cpc464', 'cpc 664', 'cpc664', 'cpc 6128', 'cpc6128', 'cpc'],
  // WHY(DEWEY-SHARP-X68000-CONTRACT-01): X68000 archive routing accepts safe
  // aliases while bare Sharp, X68, and X68030 stay unclaimed.
  ['sharp x68000', 'x68000', 'x 68000', 'x68k'],
  // WHY(DEWEY-WINDOWS3X-CONTRACT-01): Windows 3.x archive routing accepts
  // precise version aliases while generic Windows/PC/DOS stay unclaimed.
  [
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
    'win 3.11'
  ],
  // WHY(DEWEY-MSX2PLUS-CONTRACT-01): MSX2+ is its own archive shelf and must
  // be stripped before plain MSX2 aliases are considered.
  ['microsoft msx2+', 'microsoft msx 2+', 'msx2+', 'msx 2+', 'microsoft msx2 plus', 'microsoft msx 2 plus', 'msx2 plus', 'msx 2 plus'],
  // WHY(DEWEY-MSX2-CONTRACT-01): MSX2 routes to its own archive shelf; MSX2+
  // and Turbo R remain separate from this base second-generation contract.
  ['microsoft msx2', 'microsoft msx 2', 'msx2', 'msx 2'],
  // WHY(DEWEY-MSX-CONTRACT-01): base MSX routing must not absorb MSX2,
  // MSX2+, or Turbo R, which are distinct archive shelves.
  ['microsoft msx', 'msx', 'msx1', 'msx 1'],
  // WHY(DEWEY-N64-CONTRACT-01): base N64 accepts explicit N64 wording only;
  // Nintendo 64DD/64DD and bare Nintendo stay outside this contract.
  ['nintendo 64 dd', 'nintendo 64dd', 'nintendo 64 disk drive', 'n64dd', 'n64 dd', 'n64 disk drive', '64dd', '64 dd'],
  ['nintendo 64', 'n64', 'n 64'],
  // WHY(DEWEY-DS-CONTRACT-01): DS/NDS are exact platform-title tokens; 3DS,
  // DSiWare, DSi, bare Nintendo, and generic handheld stay unclaimed.
  ['nintendo ds', 'nds', 'ds', 'nintendo dual screen'],
  // WHY(DEWEY-SWITCH-CONTRACT-01): Switch is archive-only here; Switch 2,
  // eShop/Online, and UI action wording are guarded before this alias wins.
  ['nintendo switch', 'switch'],
  ['nes', 'nintendo entertainment system'],
  ['snes', 'super nintendo'],
  // WHY(DEWEY-GAMECUBE-CONTRACT-01): "GC" is intentionally excluded; GCN is
  // the unambiguous short form for GameCube platform-title asks.
  ['nintendo gamecube', 'gamecube', 'game cube', 'gcn'],
  // WHY(DEWEY-TURBOGRAFX-CD-CONTRACT-01): TG-CD/Duo aliases are a separate
  // archive shelf and must strip before shorter PC Engine/TG-16 aliases.
  [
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
    'pce cd',
    'pcecd',
    'super cd rom2'
  ],
  // WHY(DEWEY-TURBOGRAFX-CONTRACT-01): NEC/PCE are family shorthand; these
  // aliases identify the installed HuCard TurboGrafx-16 platform.
  ['nec turbografx 16', 'turbografx 16', 'turbo grafx 16', 'turbografx', 'turbo grafx', 'tg16', 'tg 16', 'pc engine'],
  ['nintendo game boy advance', 'game boy advance', 'gameboy advance', 'gba'],
  ['nintendo game boy color', 'game boy color', 'gameboy color', 'gameboycolor', 'gbc'],
  ['nintendo game boy', 'game boy', 'gameboy', 'gb'],
  // WHY(DEWEY-WIIWARE-CONTRACT-01): WiiWare is a separate archive shelf and
  // must strip before the shorter base-Wii aliases.
  ['nintendo wiiware', 'nintendo wii ware', 'wiiware', 'wii ware'],
  // WHY(DEWEY-WII-U-WARE-CONTRACT-01): Wii U Ware is a separate logo-only
  // shelf and its longer aliases must strip before base Wii U/Wii tokens.
  ['nintendo wii u ware', 'nintendo wiiu ware', 'wii u ware', 'wiiu ware', 'wii uware', 'wiiuware'],
  // WHY(DEWEY-WII-U-VC-CONTRACT-01): Wii U VC is a separate video/logo shelf
  // and its aliases must strip before base Wii U/Wii tokens.
  ['nintendo wii u vc', 'nintendo wiiu vc', 'wii u vc', 'wiiu vc', 'nintendo wii u virtual console', 'nintendo wiiu virtual console', 'wii u virtual console', 'wiiu virtual console'],
  // WHY(DEWEY-WII-CONTRACT-01): Wii and Wii U title asks are strict platform
  // lookups; motion-control wording is excluded before routing.
  ['nintendo wii u', 'wii u', 'wiiu'],
  ['nintendo wii', 'wii'],
  // WHY(DEWEY-C64-CONTRACT-01): C64 is archive-only, but explicit platform
  // title asks must strip C64 words before title matching.
  ['commodore 64', 'commodore64', 'c64'],
  // WHY(DEWEY-MSDOS-CONTRACT-01): safe DOS aliases are archive locks; bare
  // PC/IBM PC are intentionally absent.
  ['microsoft ms dos', 'microsoft msdos', 'ms dos', 'msdos', 'dos'],
  // WHY(DEWEY-AMIGA-CD32-CONTRACT-01): CD32 is a distinct archive platform;
  // list it before base Amiga so "Amiga CD32" is not treated as base Amiga.
  ['commodore amiga cd32', 'amiga cd32', 'commodore cd32', 'cd32', 'cd 32'],
  // WHY(DEWEY-AMIGA-CONTRACT-01): base Amiga remains separate from CD32;
  // CD32 aliases above consume console wording before this broad family alias.
  ['commodore amiga', 'amiga 500', 'a500', 'amiga 600', 'a600', 'amiga 1200', 'a1200', 'amiga'],
  ['arcade', 'mame'],
]
// WHY(DEWEY-GBA-CONTRACT-01): "Game Boy Advance" contains the shorter
// "Game Boy" alias; bare "advance" left after stripping is platform text.
const PLATFORM_TITLE_VENDOR_ONLY_RE = /^(sega|atari|vcs|nintendo|nintendo 64 dd|nintendo 64dd|nintendo 64 disk drive|n64dd|n64 dd|n64 disk drive|64dd|64 dd|nintendo 64|n64|n 64|nintendo ds|nintendo dual screen|nds|ds|nintendo switch|switch|nec|super|mega|drive|mega drive|megadrive|sega mega drive|atari vcs|atari jaguar|jaguar|panasonic|panasonic 3do|3do|3do interactive multiplayer|tandy trs 80 color computer|trs 80 color computer|tandy color computer|radio shack color computer|tandy coco|trs 80 coco|entertainment|system|arcade|mame|genesis|dreamcast|dc|sega cd|segacd|mega cd|megacd|sega mega cd|sega megacd|sega saturn|saturn|microsoft xbox 360|xbox 360|xbox360|x360|microsoft xbox|xbox|original xbox|xbox classic|sega game gear|game gear|sega master system|master system|sms|sega mark iii|sega mark 3|colecovision|coleco vision|mattel intellivision|intellivision|bandai wonderswan color|bandai wonder swan color|wonderswan color|wonder swan color|wsc|bandai wonderswan|bandai wonder swan|wonderswan|wonder swan|lynx|atari st|atarist|atari 520st|atari 520 st|atari 1040st|atari 1040 st|atari ste|atari mega st|apple ii|apple 2|apple ii plus|apple 2 plus|apple iie|apple 2e|apple iic|apple 2c|sinclair|sinclair zx spectrum|zx spectrum|spectrum|zx spectrum 48k|zx spectrum 128k|spectrum 48k|spectrum 128k|amstrad|amstrad cpc|amstrad cpc 464|amstrad cpc 664|amstrad cpc 6128|cpc|cpc 464|cpc464|cpc 664|cpc664|cpc 6128|cpc6128|sharp|sharp x68000|x68000|x 68000|x68k|microsoft windows 3 x|microsoft windows 3x|windows 3 x|windows 3x|win 3 x|win3x|windows 3 0|windows 3 1|windows 3 11|win 3 0|win 3 1|win 3 11|microsoft msx2 plus|microsoft msx 2 plus|msx2 plus|msx 2 plus|microsoft msx2|microsoft msx 2|msx2|msx 2|microsoft msx|msx|msx1|msx 1|advance|color|nes|snes|gamecube|game cube|gcn|nec turbografx cd|nec turbo grafx cd|turbografx cd|turbografxcd|turbo grafx cd|turbo cd|turbocd|turboduo|turbo duo|pc engine cd|pc engine cd rom2|pc engine super cd rom2|pce cd|pcecd|super cd rom2|turbografx|turbo grafx|tg16|tg 16|pc engine|gba|gbc|gameboy|gb|nintendo wii u vc|nintendo wiiu vc|wii u vc|wiiu vc|nintendo wii u virtual console|nintendo wiiu virtual console|wii u virtual console|wiiu virtual console|vc|virtual console|nintendo wii u ware|nintendo wiiu ware|wii u ware|wiiu ware|wii uware|wiiuware|nintendo wiiware|nintendo wii ware|wiiware|wii ware|wii|wiiu|commodore|commodore64|c64|microsoft ms dos|microsoft msdos|ms dos|msdos|dos|commodore amiga|amiga|a500|a600|a1200|commodore amiga cd32|amiga cd32|commodore cd32|cd32|cd 32)$/
const PLATFORM_TITLE_GENERIC_FRAGMENT_RE = /^(games|titles|library|collection|catalog|list|controller|gamepad|console|system|accessory|accessories)$/
const PLATFORM_TITLE_LIST_QUESTION_RE = /\b(?:what|which|list|show|give|tell|many|were|are|available)\b.*\b(?:games|titles|library|collection|catalog|list)\b/i

const CONTROL_PANEL_RE = /\b(arcade\s+panel|control\s+panel|controls?\s+panel)\b/i
const CONTROLS_RE = /\b(controls?\s+information|controls?|buttons?|joysticks?|how\s+to\s+play)\b/i
const MARQUEE_RE = /\b(marquee|signage|top\s+sign(?:age)?)\b/i
const CABINET_RE = /\b(cabinet|machine|upright|cocktail|red\s+tent|side\s+art|sideart|side\s+panel|side\s+artwork)\b/i
const TITLE_SCREEN_RE = /\b(title\s+screen|attract\s+screen|start\s+screen)\b/i
const GAMEPLAY_RE = /\b(gameplay|screen\s*shot|screenshots?|video(?:\s*snap)?|snap|clip|footage|playing|game\s+playing|show(?:\s+me)?\s+(?:it|the\s+game)?\s*moving|how\s+(?:it|the\s+game)\s+plays?|look(?:ed)?\s+like|what\s+(?:does|did).{0,80}\s+look\s+like)\b/i
const VISUAL_OVERVIEW_RE = /\b(pictures?|images?|photos?|look(?:ed)?\s+like|what\s+(?:does|did).{0,80}\s+look\s+like)\b/i
const EXPLICIT_GAMEPLAY_RE = /\b(gameplay|screen\s*shot|screenshots?|video(?:\s*snap)?|snap|clip|footage|playing|game\s+playing|show(?:\s+me)?\s+(?:it|the\s+game)?\s*moving|how\s+(?:it|the\s+game)\s+plays?)\b/i
const EXPLICIT_PRIMARY_SUPPORT_MEDIA_RE = /\b(?:gameplay|screen\s*shot|screenshots?|video(?:\s*snap)?|snap|clip|footage|playing|game\s+playing|disc|disk|dvd|cartridge|cart|marquee)\b/i
const LOGO_RE = /\b(clear\s+logo|logo|title\s+logo)\b/i
const FLYER_RE = /\b(flyers?|advertisements?|promo(?:tional)?\s+art)\b/i
const CONSOLE_RE = /\b(console|system|console\s+photo)\b/i
const CONTROLLER_RE = /\b(controller|gamepad|control\s+pad)\b/i
const ACCESSORIES_RE = /\b(accessor(?:y|ies)|zapper|light\s*gun|lightgun|r\.?\s*o\.?\s*b\.?|power\s+pad)\b/i
const BOX_RE = /\b(box|box\s*art|packaging|came\s+in|cover)\b/i

const stripHtml = (value = '') => String(value || '')
  .replace(/<br\s*\/?>/gi, '\n')
  .replace(/<\/?[^>]+(>|$)/g, '')
  .replace(/\s+/g, ' ')
  .trim()

const truncate = (value = '', maxLength = 240) => {
  const text = stripHtml(value)
  if (text.length <= maxLength) return text
  const slice = text.slice(0, maxLength)
  const lastSpace = slice.lastIndexOf(' ')
  return `${lastSpace > 80 ? slice.slice(0, lastSpace) : slice}...`
}

const HARDWARE_ENTITIES = [
  {
    title: 'PlayChoice-10',
    aliases: ['playchoice', 'playchoice 10', 'playchoice10', 'nintendo playchoice', 'nintendo playchoice 10'],
    description: 'PlayChoice-10 is a Nintendo arcade cabinet/system that let operators run selectable NES-based games in an arcade cabinet.',
    suggestions: 'PlayChoice-10, Nintendo VS. System, or Vs. Duck Hunt'
  },
  {
    title: 'Nintendo VS. System',
    aliases: ['nintendo vs', 'nintendo vs system', 'nintendo versus system', 'vs system', 'vs. system', 'red tent', 'nintendo red tent'],
    description: 'Nintendo VS. System was Nintendo arcade hardware, including upright and cocktail/red-tent cabinet families.',
    suggestions: 'Nintendo VS. System, red tent, or Vs. Duck Hunt'
  },
  {
    title: 'Vs. Duck Hunt',
    aliases: ['vs duck hunt', 'vs. duck hunt', 'duck hunt arcade', 'arcade duck hunt', 'nintendo arcade duck hunt', 'nintendo duck hunt arcade'],
    description: 'Duck Hunt is famous as an NES Zapper title, but Vs. Duck Hunt existed as a Nintendo VS. System arcade release and Duck Hunt was also associated with PlayChoice-10.',
    suggestions: 'Vs. Duck Hunt, Nintendo VS. System, or PlayChoice-10'
  }
]

const normalizeEntityText = (value = '') => String(value || '')
  .toLowerCase()
  // WHY(DEWEY-MSX2PLUS-CONTRACT-01): MSX2+ must remain distinct from MSX2 in
  // frontend platform-title and platform-list gates.
  .replace(/\+/g, ' plus ')
  .replace(/[^a-z0-9\s]/g, ' ')
  .replace(/\s+/g, ' ')
  .trim()

function readyArchiveListTextWithoutAlias(text = '') {
  const contract = readyArchivePlatformContractForText(text)
  if (!contract) return null
  if (contract.platform === 'Windows' && WINDOWS3X_CONTEXT_RE.test(text)) return null
  if (contract.platform === 'Windows' && hasBlockedWindowsArchiveContext(text)) return null
  if (contract.platform === 'ScummVM' && hasBlockedScummVmArchiveContext(text)) return null
  if (contract.platform === 'OpenBOR' && hasBlockedOpenBorArchiveContext(text)) return null
  if (contract.platform === 'Big Fish Games' && hasBlockedBigFishGamesArchiveContext(text)) return null
  let normalized = normalizeEntityText(text)
  for (const alias of [...contract.aliases].map(normalizeEntityText).sort((left, right) => right.length - left.length)) {
    normalized = normalized
      .replace(new RegExp(`(?:^|\\b)${alias.replace(/[.*+?^${}()|[\]\\]/g, '\\$&')}(?:\\b|$)`, 'g'), ' ')
      .replace(/\s+/g, ' ')
      .trim()
  }
  return normalized
}

function isBarePcGamesBrowseRequest(text = '', remainingText = '') {
  const contract = readyArchivePlatformContractForText(text)
  if (contract?.platform !== 'PC GAMES') return false
  // WHY(DEWEY-PC-GAMES-CONTRACT-01): "PC Games" contains the browse word
  // itself; accept bare command turns without treating real title words as lists.
  return /^(?:show(?:\s+me)?|browse|list|pull\s+up|bring\s+up)?$/.test(normalizeEntityText(remainingText))
}

function isBareDosBoxBrowseRequest(text = '', remainingText = '') {
  const contract = readyArchivePlatformContractForText(text)
  if (contract?.platform !== 'DOS Box') return false
  // WHY(DEWEY-DOSBOX-CONTRACT-01): "DOS Box" contains the media word "box";
  // bare platform turns must browse/list instead of requesting package art.
  return /^(?:show(?:\s+me)?|browse|list|pull\s+up|bring\s+up)?$/.test(normalizeEntityText(remainingText))
}

function isBareWindowsBrowseRequest(text = '', remainingText = '') {
  const contract = readyArchivePlatformContractForText(text)
  if (contract?.platform !== 'Windows' || WINDOWS3X_CONTEXT_RE.test(text)) return false
  // WHY(DEWEY-WINDOWS-CONTRACT-01): bare "show me Windows" is a platform
  // browse/list turn, not evidence that Windows is playable LaunchBox metadata.
  return /^(?:show(?:\s+me)?|browse|list|pull\s+up|bring\s+up)?$/.test(normalizeEntityText(remainingText))
}

function isBareScummVmBrowseRequest(text = '', remainingText = '') {
  const contract = readyArchivePlatformContractForText(text)
  if (contract?.platform !== 'ScummVM' || hasBlockedScummVmArchiveContext(text)) return false
  // WHY(DEWEY-SCUMMVM-CONTRACT-01): bare "show me ScummVM" should browse the
  // archive shelf without inventing playable LaunchBox metadata.
  return /^(?:show(?:\s+me)?|browse|list|pull\s+up|bring\s+up)?$/.test(normalizeEntityText(remainingText))
}

function isBareOpenBorBrowseRequest(text = '', remainingText = '') {
  const contract = readyArchivePlatformContractForText(text)
  if (contract?.platform !== 'OpenBOR' || hasBlockedOpenBorArchiveContext(text)) return false
  // WHY(DEWEY-OPENBOR-CONTRACT-01): bare "show me OpenBOR" should browse the
  // archive shelf without inventing playable LaunchBox metadata.
  return /^(?:show(?:\s+me)?|browse|list|pull\s+up|bring\s+up)?$/.test(normalizeEntityText(remainingText))
}

function isBareBigFishGamesBrowseRequest(text = '', remainingText = '') {
  const contract = readyArchivePlatformContractForText(text)
  if (contract?.platform !== 'Big Fish Games' || hasBlockedBigFishGamesArchiveContext(text)) return false
  // WHY(DEWEY-BIG-FISH-CONTRACT-01): bare "show me Big Fish Games" should
  // browse the archive shelf without inventing playable LaunchBox metadata.
  return /^(?:show(?:\s+me)?|browse|list|pull\s+up|bring\s+up)?$/.test(normalizeEntityText(remainingText))
}

// WHY(DEWEY-PLATFORM-TITLE-02): exact platform-only turns like
// "Microsoft MS-DOS" can contain shorter aliases such as "MS-DOS"; guard
// before stripping aliases so the remaining vendor word is not treated as a title.
const PLATFORM_TITLE_ONLY_ALIASES = new Set(
  PLATFORM_TITLE_ALIASES.flatMap(aliases => aliases.map(alias => normalizeEntityText(alias)))
)

function hasUnsafeSegaSaturnContext(text = '') {
  const normalized = normalizeEntityText(text)
  // WHY(DEWEY-SATURN-CONTRACT-01): Saturn exclusions should only suppress
  // base Saturn context, not unrelated Sega Genesis/CD/Dreamcast requests.
  return SEGA_SATURN_CONTEXT_RE.test(normalized) && SEGA_SATURN_EXCLUDED_PLATFORM_RE.test(normalized)
}

function hasBareSegaStvContext(text = '') {
  const normalized = normalizeEntityText(text)
  // WHY(DEWEY-STV-CONTRACT-01): bare ST-V is too terse for pre-chat frontend
  // routing; require Sega/Saturn-qualified wording before archive routing.
  return SEGA_STV_BARE_CONTEXT_RE.test(normalized) && !SEGA_STV_QUALIFIED_CONTEXT_RE.test(normalized)
}

function hasUnsafeAtariJaguarContext(text = '') {
  const normalized = normalizeEntityText(text)
  // WHY(DEWEY-JAGUAR-CONTRACT-01): suppress only unsafe Jaguar-family turns;
  // valid base Jaguar aliases stay routeable to the archive shelf.
  return ATARI_JAGUAR_CONTEXT_RE.test(normalized) && ATARI_JAGUAR_EXCLUDED_PLATFORM_RE.test(normalized)
}

function hasUnsafePanasonic3doContext(text = '') {
  const normalized = normalizeEntityText(text)
  // WHY(DEWEY-3DO-CONTRACT-01): suppress only unsafe 3DO-family contexts; bare
  // Panasonic/M2/FZ/company phrases must not become base 3DO route locks.
  return PANASONIC_3DO_CONTEXT_RE.test(normalized) && PANASONIC_3DO_EXCLUDED_PLATFORM_RE.test(normalized)
}

function hasUnsafeTandyCocoContext(text = '') {
  const normalized = normalizeEntityText(text)
  // WHY(DEWEY-TANDY-COCO-CONTRACT-01): suppress only unsafe Tandy/CoCo family
  // contexts; qualified Color Computer aliases remain routeable.
  return TANDY_COCO_CONTEXT_RE.test(normalized) && TANDY_COCO_EXCLUDED_PLATFORM_RE.test(normalized)
}

function hasUnsafeXboxContext(text = '') {
  const normalized = normalizeEntityText(text)
  if (XBOX360_CONTEXT_RE.test(normalized)) return false
  // WHY(DEWEY-XBOX-CONTRACT-01): Xbox exclusions should only suppress base
  // Xbox context, not unrelated Microsoft platform wording.
  return XBOX_CONTEXT_RE.test(normalized) && XBOX_EXCLUDED_PLATFORM_RE.test(normalized)
}

function hasUnsafeXbox360Context(text = '') {
  const normalized = normalizeEntityText(text)
  // WHY(DEWEY-XBOX360-CONTRACT-01): Xbox 360 exclusions should only suppress
  // the 360 shelf when adjacent Xbox-family words are explicitly present.
  return XBOX360_CONTEXT_RE.test(normalized) && XBOX360_EXCLUDED_PLATFORM_RE.test(normalized)
}

function hasUnsafeNintendoSwitchContext(text = '') {
  const normalized = normalizeEntityText(text)
  // WHY(DEWEY-SWITCH-CONTRACT-01): Switch exclusions suppress only explicit
  // Switch context, protecting Switch 2/eShop/Online and UI action text.
  return NINTENDO_SWITCH_CONTEXT_RE.test(normalized) && NINTENDO_SWITCH_EXCLUDED_PLATFORM_RE.test(normalized)
}

function hasUnsafeMattelIntellivisionContext(text = '') {
  const normalized = normalizeEntityText(text)
  // WHY(DEWEY-INTELLIVISION-CONTRACT-01): suppress only unsafe Intellivision
  // family phrases; bare Mattel/INTV/M Network are not platform locks.
  return MATTEL_INTELLIVISION_CONTEXT_RE.test(normalized) && MATTEL_INTELLIVISION_EXCLUDED_PLATFORM_RE.test(normalized)
}

function hasUnsafeSonyPspContext(text = '') {
  const normalized = normalizeEntityText(text)
  if (SONY_PSP_MINIS_CONTEXT_RE.test(normalized)) return false
  // WHY(DEWEY-PSP-CONTRACT-01): base PSP should not claim PS1/2/3/4/5,
  // Vita, or Minis wording just because those turns also contain "ps".
  return SONY_PSP_CONTEXT_RE.test(normalized) && SONY_PSP_EXCLUDED_PLATFORM_RE.test(normalized)
}

const hasEntityAlias = (normalizedText, alias) => {
  const normalizedAlias = normalizeEntityText(alias)
  if (!normalizedText || !normalizedAlias) return false
  const pattern = new RegExp(`(?:^|\\b)${normalizedAlias.replace(/[.*+?^${}()|[\]\\]/g, '\\$&')}(?:\\b|$)`)
  return pattern.test(normalizedText)
}

export function resolveDeweyHardwareEntity(message = '') {
  const normalized = normalizeEntityText(message)
  if (!normalized) return null

  const duckHuntArcadeContext = normalized.includes('duck hunt') &&
    ['arcade', 'cabinet', 'playchoice', 'playchoice 10', 'vs', 'nintendo vs'].some(term => normalized.includes(term))
  if (duckHuntArcadeContext) {
    return HARDWARE_ENTITIES.find(entity => entity.title === 'Vs. Duck Hunt') || null
  }

  return HARDWARE_ENTITIES.find(entity =>
    entity.aliases.some(alias => hasEntityAlias(normalized, alias))
  ) || null
}

export function inferDeweyVisualIntent(message = '') {
  const text = String(message || '')
  if (CONSOLE_RE.test(text)) return 'console photo'
  if (CONTROLLER_RE.test(text)) return 'controller'
  if (ACCESSORIES_RE.test(text)) return 'accessories'
  if (BOX_RE.test(text)) return 'box art'
  if (CONTROL_PANEL_RE.test(text)) return 'control panel'
  if (MARQUEE_RE.test(text)) return 'marquee'
  if (CABINET_RE.test(text)) return 'cabinet'
  if (TITLE_SCREEN_RE.test(text)) return 'title screen'
  if (VISUAL_OVERVIEW_RE.test(text) && !EXPLICIT_GAMEPLAY_RE.test(text)) return 'visual overview'
  if (GAMEPLAY_RE.test(text)) return 'gameplay'
  if (LOGO_RE.test(text)) return 'logo'
  if (FLYER_RE.test(text)) return 'flyer'
  if (CONTROLS_RE.test(text)) return 'controls'
  if (SHOW_MEDIA_RE.test(text)) return 'visual'
  return ''
}

export function isDeweyMediaIntent(message = '') {
  const text = String(message || '').trim()
  if (!text) return false
  if (isPlatformGameListRequest(text)) return false
  const hasShowIntent = SHOW_MEDIA_RE.test(text) || STT_SHOW_MEDIA_RE.test(text)
  return hasShowIntent && (MEDIA_TARGET_RE.test(text) || HARDWARE_TARGET_RE.test(text))
}

export function isPlatformGameListRequest(message = '') {
  const text = String(message || '').trim()
  // WHY(DEWEY-LIST-INTENT-01): platform browse/list wording must not trigger
  // a local artwork card for the platform hardware itself.
  if (ZX_SPECTRUM_EXCLUDED_PLATFORM_RE.test(text)) return false
  if (AMSTRAD_CPC_EXCLUDED_PLATFORM_RE.test(text)) return false
  if (SHARP_X68000_EXCLUDED_PLATFORM_RE.test(text)) return false
  // WHY(DEWEY-PC-GAMES-CONTRACT-02): Windows 3.x excludes PC GAMES generally,
  // but explicit PC GAMES is its own archive shelf and must route before Win3x.
  if (!hasPcGamesArchiveContext(text) && !hasDosBoxArchiveContext(text) && !hasWindowsArchiveContext(text) && !hasScummVmArchiveContext(text) && !hasOpenBorArchiveContext(text) && !hasBigFishGamesArchiveContext(text) && WINDOWS3X_EXCLUDED_PLATFORM_RE.test(text)) return false
  if (hasBlockedGogArchiveContext(text)) return false
  if (hasBlockedWindowsArchiveContext(text)) return false
  if (hasBlockedScummVmArchiveContext(text)) return false
  if (hasBlockedOpenBorArchiveContext(text)) return false
  if (hasBlockedBigFishGamesArchiveContext(text)) return false
  if (hasBlockedDosBoxArchiveContext(text)) return false
  if (hasBlockedPcGamesArchiveContext(text)) return false
  if (hasBlockedTeknoParrotArchiveContext(text)) return false
  if (MSX_UNCLAIMED_PLATFORM_RE.test(text)) return false
  if (MASTER_SYSTEM_EXCLUDED_PLATFORM_RE.test(text)) return false
  if (COLECOVISION_EXCLUDED_PLATFORM_RE.test(text)) return false
  if (MATTEL_INTELLIVISION_EXCLUDED_PLATFORM_RE.test(text)) return false
  if (WONDERSWAN_EXCLUDED_PLATFORM_RE.test(text)) return false
  if (NINTENDO_DS_EXCLUDED_PLATFORM_RE.test(text)) return false
  if (hasUnsafeNintendoSwitchContext(text)) return false
  if (NINTENDO_WII_UNCLAIMED_PLATFORM_RE.test(text)) return false
  if (hasBareSegaStvContext(text)) return false
  if (hasUnsafeSegaSaturnContext(text)) return false
  if (hasUnsafeAtariJaguarContext(text)) return false
  if (hasUnsafePanasonic3doContext(text)) return false
  if (hasUnsafeTandyCocoContext(text)) return false
  if (hasUnsafeXbox360Context(text)) return false
  if (hasUnsafeXboxContext(text)) return false
  if (hasUnsafeSonyPspContext(text)) return false
  const readyArchiveListText = readyArchiveListTextWithoutAlias(text)
  if (isBarePcGamesBrowseRequest(text, readyArchiveListText)) return true
  if (isBareDosBoxBrowseRequest(text, readyArchiveListText)) return true
  if (isBareWindowsBrowseRequest(text, readyArchiveListText)) return true
  if (isBareScummVmBrowseRequest(text, readyArchiveListText)) return true
  if (isBareOpenBorBrowseRequest(text, readyArchiveListText)) return true
  if (isBareBigFishGamesBrowseRequest(text, readyArchiveListText)) return true
  if (readyArchiveListText !== null && /\b(?:games|titles|library|collection)\b/i.test(readyArchiveListText)) return true
  if (PANASONIC_3DO_CONTEXT_RE.test(normalizeEntityText(text)) && /\b(?:games|titles|library|collection)\b/i.test(text)) return true
  if (TANDY_COCO_CONTEXT_RE.test(normalizeEntityText(text)) && /\b(?:games|titles|library|collection)\b/i.test(text)) return true
  return Boolean(text && PLATFORM_GAME_LIST_RE.test(text))
}

export function isExplicitPlatformTitleRequest(message = '') {
  const text = String(message || '').trim()
  if (!text) return false
  const normalized = normalizeEntityText(text)
  if (!normalized) return false
  if (PLATFORM_TITLE_ONLY_ALIASES.has(normalized)) return false
  if (ZX_SPECTRUM_EXCLUDED_PLATFORM_RE.test(normalized)) return false
  if (AMSTRAD_CPC_EXCLUDED_PLATFORM_RE.test(normalized)) return false
  if (SHARP_X68000_EXCLUDED_PLATFORM_RE.test(normalized)) return false
  // WHY(DEWEY-PC-GAMES-CONTRACT-02): Windows 3.x excludes PC GAMES generally,
  // but explicit PC GAMES is its own archive shelf and must route before Win3x.
  if (!hasPcGamesArchiveContext(normalized) && !hasDosBoxArchiveContext(normalized) && !hasWindowsArchiveContext(normalized) && !hasScummVmArchiveContext(normalized) && !hasOpenBorArchiveContext(normalized) && !hasBigFishGamesArchiveContext(normalized) && WINDOWS3X_EXCLUDED_PLATFORM_RE.test(normalized)) return false
  if (hasBlockedGogArchiveContext(normalized)) return false
  if (hasBlockedWindowsArchiveContext(normalized)) return false
  if (hasBlockedScummVmArchiveContext(normalized)) return false
  if (hasBlockedOpenBorArchiveContext(normalized)) return false
  if (hasBlockedBigFishGamesArchiveContext(normalized)) return false
  if (hasBlockedDosBoxArchiveContext(normalized)) return false
  if (hasBlockedPcGamesArchiveContext(normalized)) return false
  if (hasBlockedTeknoParrotArchiveContext(normalized)) return false
  if (MSX_UNCLAIMED_PLATFORM_RE.test(text)) return false
  if (MASTER_SYSTEM_EXCLUDED_PLATFORM_RE.test(text)) return false
  if (COLECOVISION_EXCLUDED_PLATFORM_RE.test(text)) return false
  if (hasUnsafeMattelIntellivisionContext(text)) return false
  if (WONDERSWAN_EXCLUDED_PLATFORM_RE.test(text)) return false
  if (NINTENDO_DS_EXCLUDED_PLATFORM_RE.test(text)) return false
  if (hasUnsafeNintendoSwitchContext(text)) return false
  if (NINTENDO_WII_UNCLAIMED_PLATFORM_RE.test(text)) return false
  if (hasBareSegaStvContext(normalized)) return false
  if (hasUnsafeSegaSaturnContext(normalized)) return false
  if (hasUnsafeAtariJaguarContext(normalized)) return false
  if (hasUnsafePanasonic3doContext(normalized)) return false
  if (hasUnsafeTandyCocoContext(normalized)) return false
  if (hasUnsafeXbox360Context(normalized)) return false
  if (hasUnsafeXboxContext(normalized)) return false
  if (hasUnsafeSonyPspContext(normalized)) return false
  const platformListRequest = isPlatformGameListRequest(text)

  for (const aliases of PLATFORM_TITLE_ALIASES) {
    for (const alias of aliases) {
      if (!hasEntityAlias(normalized, alias)) continue
      const titleFragment = normalized
        .replace(new RegExp(`(?:^|\\b)${normalizeEntityText(alias).replace(/[.*+?^${}()|[\]\\]/g, '\\$&')}(?:\\b|$)`, 'g'), ' ')
        .replace(/\b(show|me|please|for|from|on|the|a|an|of|about|tell)\b/g, ' ')
        .replace(/\s+/g, ' ')
        .trim()
      const genericPlatformFragment = PLATFORM_TITLE_GENERIC_FRAGMENT_RE.test(titleFragment) ||
        (platformListRequest && PLATFORM_TITLE_LIST_QUESTION_RE.test(normalized))
      if (genericPlatformFragment) continue
      // WHY(DEWEY-PLATFORM-TITLE-01): "Sega Genesis Sonic the Hedgehog" and
      // "Ready to Rumble Sega" are concrete library lookups even without a
      // show/tell verb; bare platform names are still context, not titles.
      if (/[a-z0-9]/.test(titleFragment) && titleFragment.length >= 3 && !PLATFORM_TITLE_VENDOR_ONLY_RE.test(titleFragment)) return true
    }
  }

  return false
}

export function isUnsafeDeweyTextArtworkRequest(message = '') {
  const text = String(message || '').trim()
  if (!text || isPlatformGameListRequest(text)) return false
  // WHY(DEWEY-ARTWORK-HARD-GATE-01): fuzzy speech and incomplete platform
  // turns must let backend verification/quarantine decide before any card renders.
  return UNSAFE_TEXT_ARTWORK_RE.test(text) ||
    INCOMPLETE_PLATFORM_PHRASE_RE.test(text) ||
    BARE_SONIC_ONE_RE.test(text)
}

export function isWebMediaSource(item = {}) {
  const source = String(item?.source || item?.assetSource || '').toLowerCase()
  const provider = String(item?.sourceProvider || item?.provider || '').toLowerCase()
  return source === 'web' || source.startsWith('web-') || provider === 'wikimedia'
}

const PRONOUN_ONLY_TITLE_RE = /^(that|it|this|those|the game|that (?:image|screenshot|video|media|card)|this (?:image|screenshot|video|media|card))$/i

function cleanResolvedTitle(value = '') {
  const title = String(value || '').replace(/\s+/g, ' ').trim()
  if (!title || PRONOUN_ONLY_TITLE_RE.test(title)) return ''
  return title
}

function mediaProvenanceDescription(asset = {}, mediaLabel = 'Image') {
  const isWeb = isWebMediaSource(asset)
  const kind = String(asset.kind || asset.mediaKind || (asset.videoUrl ? 'video' : 'image')).toLowerCase()
  if (isWeb) return `${mediaLabel} resolved from the controlled web fallback.`
  if (kind === 'manual') return `${mediaLabel} resolved from local LaunchBox manuals.`
  return `${mediaLabel} resolved from local Dewey/LaunchBox ${kind === 'video' ? 'video snaps' : 'artwork'}.`
}

export function normalizeResolvedAsset(asset) {
  if (!asset) return null
  if (typeof asset === 'string') {
    const url = asset.trim()
    return url ? { url, type: 'Image', folder: '', source: 'dewey_chat_gallery_images', kind: 'image' } : null
  }

  if (typeof asset !== 'object') return null
  const rawKind = String(asset.kind || asset.mediaKind || (asset.videoUrl ? 'video' : 'image')).toLowerCase()
  const isManual = rawKind === 'manual' || /\.pdf(?:$|\?)/i.test(String(asset.url || asset.manualUrl || ''))
  const isVideo = !isManual && rawKind === 'video'
  const kind = isManual ? 'manual' : (isVideo ? 'video' : 'image')
  const url = asset.url || asset.manualUrl || asset.videoUrl || (!isVideo ? (asset.imageUrl || asset.image) : '') || asset.thumbnail || asset.poster || ''
  const videoUrl = isVideo ? (asset.videoUrl || asset.url || '') : ''
  if (!url || (isVideo && !videoUrl)) return null

  return {
    url,
    videoUrl,
    manualUrl: isManual ? url : '',
    thumbnail: asset.thumbnail || asset.poster || asset.imageUrl || asset.image || (!isVideo ? url : ''),
    poster: asset.poster || asset.thumbnail || asset.imageUrl || asset.image || '',
    type: asset.type || asset.mediaType || asset.folder || 'Image',
    folder: asset.folder || '',
    platform: asset.platform || '',
    source: asset.source || 'local',
    sourceTree: asset.sourceTree || asset.source_tree || '',
    sourceProvider: asset.sourceProvider || asset.provider || '',
    sourceLabel: asset.sourceLabel || (isWebMediaSource(asset) ? 'from the web' : ''),
    sourceUrl: asset.sourceUrl || asset.source_url || asset.descriptionUrl || '',
    credit: asset.credit || asset.artist || '',
    kind
  }
}

export function buildDisplayedMediaEvidence(resolveResult = null) {
  if (!resolveResult?.found) return null

  const game = resolveResult.game || {}
  const primaryAsset = normalizeResolvedAsset(
    resolveResult.primaryMedia ||
    resolveResult.primaryImage ||
    resolveResult.primaryVideo ||
    (resolveResult.images || [])[0] ||
    (resolveResult.videos || [])[0]
  )
  const title = cleanResolvedTitle(game.title)
  if (!title) return null

  return {
    found: true,
    status: resolveResult.status || 'ok',
    source: resolveResult.sourceTree || resolveResult.mediaSourceTree || resolveResult.source || primaryAsset?.sourceTree || primaryAsset?.source || '',
    source_tree: resolveResult.sourceTree || resolveResult.mediaSourceTree || primaryAsset?.sourceTree || '',
    media_only_archive_match: Boolean(resolveResult.mediaOnlyArchiveMatch),
    playable_metadata: resolveResult.playableMetadata !== false,
    game: {
      title,
      platform: String(game.platform || primaryAsset?.platform || '').trim(),
      year: String(game.year || (game.releaseDate ? String(game.releaseDate).slice(0, 4) : '')).trim(),
      developer: String(game.developer || '').trim(),
      publisher: String(game.publisher || '').trim()
    },
    requested_media_type: String(resolveResult.requestedMediaType || '').trim(),
    requested_media_found: typeof resolveResult.requestedMediaFound === 'boolean'
      ? resolveResult.requestedMediaFound
      : null,
    local_alternate_used: Boolean(resolveResult.localAlternateUsed),
    primary_media: primaryAsset
      ? {
          kind: String(primaryAsset.kind || '').trim(),
          type: String(primaryAsset.type || '').trim(),
          folder: String(primaryAsset.folder || '').trim(),
          source: String(primaryAsset.source || '').trim(),
          source_tree: String(primaryAsset.sourceTree || '').trim(),
          platform: String(primaryAsset.platform || game.platform || '').trim()
        }
      : null
  }
}

function isContractConsoleLibraryPlatform(value = '') {
  if (readyArchivePlatformContractForValue(value)) return true
  const normalized = String(value || '')
    .toLowerCase()
    .replace(/[^a-z0-9\s]/g, ' ')
    .replace(/\s+/g, ' ')
    .trim()
  return [
    'nes',
    'nintendo entertainment system',
    'snes',
    'super nintendo',
    'super nintendo entertainment system',
    'super famicom',
    // WHY(DEWEY-N64DD-CONTRACT-01): 64DD archive cards need their own
    // box/video/logo ordering before base N64 aliases are considered.
    'nintendo 64 dd',
    'nintendo 64dd',
    'nintendo 64 disk drive',
    'n64dd',
    'n64 dd',
    'n64 disk drive',
    '64dd',
    '64 dd',
    // WHY(DEWEY-N64-CONTRACT-01): N64 archive cards need contracted gallery
    // ordering, while 64DD and bare Nintendo remain excluded by route guards.
    'nintendo 64',
    'n64',
    'n 64',
    // WHY(DEWEY-DS-CONTRACT-01): DS archive cards need contracted gallery
    // ordering after resolver returns local media; 3DS/DSi are route guards.
    'nintendo ds',
    'nintendo dual screen',
    'nds',
    'ds',
    // WHY(DEWEY-SWITCH-CONTRACT-01): Switch archive cards need contracted
    // gallery ordering while Switch 2/eShop/Online remain route guards.
    'nintendo switch',
    'switch',
    // WHY(DEWEY-WIIWARE-CONTRACT-01): WiiWare gets its own archive card
    // ordering and must not inherit base-Wii media expectations.
    'nintendo wiiware',
    'nintendo wii ware',
    'wiiware',
    'wii ware',
    // WHY(DEWEY-WII-U-WARE-CONTRACT-01): Wii U Ware gets logo-only archive
    // ordering and must not inherit base Wii U or WiiWare expectations.
    'nintendo wii u ware',
    'nintendo wiiu ware',
    'wii u ware',
    'wiiu ware',
    'wii uware',
    'wiiuware',
    // WHY(DEWEY-WII-U-VC-CONTRACT-01): Wii U VC gets video/logo archive
    // ordering and must not inherit base Wii U/WiiWare expectations.
    'nintendo wii u vc',
    'nintendo wiiu vc',
    'wii u vc',
    'wiiu vc',
    'nintendo wii u virtual console',
    'nintendo wiiu virtual console',
    'wii u virtual console',
    'wiiu virtual console',
    // WHY(DEWEY-WII-CONTRACT-01): Wii archive cards need contracted gallery
    // ordering while Wii U/WiiWare remain separate route guards.
    'nintendo wii',
    'wii',
    'nintendo gamecube',
    'gamecube',
    'game cube',
    'gcn',
    'nec turbografx 16',
    'turbografx 16',
    'turbo grafx 16',
    'turbografx',
    'turbo grafx',
    'tg16',
    'tg 16',
    'pc engine',
    'sega genesis',
    'genesis',
    'mega drive',
    'megadrive',
    'sega mega drive',
    'sega dreamcast',
    'dreamcast',
    'dc',
    // WHY(DEWEY-SEGA-CD-CONTRACT-01): gallery cards for Sega CD should use
    // archive ordering without treating bare CD/Mega as platform proof.
    'sega cd',
    'segacd',
    'mega cd',
    'megacd',
    'sega mega cd',
    'sega megacd',
    // WHY(DEWEY-SATURN-CONTRACT-01): gallery cards for Saturn should use the
    // base archive shelf ordering after resolver/search confirms the platform.
    'sega saturn',
    'saturn',
    // WHY(DEWEY-JAGUAR-CONTRACT-01): gallery cards for base Jaguar should use
    // the archive ordering after resolver/search confirms this exact shelf.
    'atari jaguar',
    'jaguar',
    // WHY(DEWEY-3DO-CONTRACT-01): gallery cards for base 3DO should use box,
    // video, then logo after resolver/search confirms the exact shelf.
    'panasonic 3do',
    '3do',
    '3do interactive multiplayer',
    // WHY(DEWEY-TANDY-COCO-CONTRACT-01): gallery cards for Tandy CoCo should
    // use video/title/logo ordering after resolver/search confirms this shelf.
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
    // WHY(DEWEY-XBOX360-CONTRACT-01): gallery cards for Xbox 360 should use
    // its archive-only ordering after resolver/search confirms this shelf.
    'microsoft xbox 360',
    'xbox 360',
    'xbox360',
    'x360',
    // WHY(DEWEY-XBOX-CONTRACT-01): gallery cards for base Xbox should use the
    // archive ordering after resolver/search confirms this exact shelf.
    'microsoft xbox',
    'xbox',
    'original xbox',
    'xbox classic',
    // WHY(DEWEY-GAME-GEAR-CONTRACT-01): gallery cards for Game Gear should
    // use archive ordering once resolver returns local media.
    'sega game gear',
    'game gear',
    // WHY(DEWEY-MASTER-SYSTEM-CONTRACT-01): Master System is archive-only,
    // but contracted gallery ordering still applies once resolver returns media.
    'sega master system',
    'master system',
    'sms',
    'sega mark iii',
    'sega mark 3',
    // WHY(DEWEY-COLECOVISION-CONTRACT-01): gallery cards for ColecoVision
    // should use the archive ordering once resolver returns local media.
    'colecovision',
    'coleco vision',
    // WHY(DEWEY-INTELLIVISION-CONTRACT-01): Intellivision gallery cards use
    // box, video, then logo; console/controller images are support art.
    'mattel intellivision',
    'intellivision',
    // WHY(DEWEY-WONDERSWAN-COLOR-CONTRACT-01): gallery cards for Color use
    // the separate archive shelf ordering, not base WonderSwan fallback.
    'bandai wonderswan color',
    'bandai wonder swan color',
    'wonderswan color',
    'wonder swan color',
    'wsc',
    // WHY(DEWEY-WONDERSWAN-CONTRACT-01): gallery cards for base WonderSwan
    // should use archive ordering once resolver returns local media.
    'bandai wonderswan',
    'bandai wonder swan',
    'wonderswan',
    'wonder swan',
    // WHY(DEWEY-PSP-MINIS-CONTRACT-01): PSP Minis cards use the playable
    // platform name even when media comes from Sony Playstation Minis.
    'sony psp minis',
    'psp minis',
    'sony playstation minis',
    'playstation minis',
    'sony playstation mini',
    'playstation mini',
    'sony minis',
    'ps minis',
    // WHY(DEWEY-PSP-CONTRACT-01): PSP is playable LaunchBox metadata, so its
    // media cards should receive console gallery ordering.
    'sony psp',
    'psp',
    'sony playstation portable',
    'playstation portable',
    'sony playstation',
    'playstation',
    'playstation 1',
    'ps1',
    'psx',
    'ps one',
    'psone',
    'sony playstation 2',
    'sony playstation2',
    'playstation 2',
    'playstation2',
    'ps2',
    'sony playstation 3',
    'sony playstation3',
    'playstation 3',
    'playstation3',
    'ps3',
    'atari 2600',
    '2600',
    'atari vcs',
    'atari 7800',
    '7800',
    'atari lynx',
    'lynx',
    'atari st',
    'atarist',
    'atari 520st',
    'atari 520 st',
    'atari 1040st',
    'atari 1040 st',
    'atari ste',
    'atari mega st',
    'apple ii',
    'apple 2',
    'apple ii plus',
    'apple 2 plus',
    'apple iie',
    'apple 2e',
    'apple iic',
    'apple 2c',
    'sinclair zx spectrum',
    'zx spectrum',
    'spectrum',
    'zx spectrum 48k',
    'zx spectrum 128k',
    'spectrum 48k',
    'spectrum 128k',
    'amstrad cpc',
    'amstrad cpc 464',
    'amstrad cpc 664',
    'amstrad cpc 6128',
    'cpc',
    'cpc 464',
    'cpc464',
    'cpc 664',
    'cpc664',
    'cpc 6128',
    'cpc6128',
    'sharp x68000',
    'x68000',
    'x 68000',
    'x68k',
    'microsoft windows 3 x',
    'microsoft windows 3x',
    'windows 3 x',
    'windows 3x',
    'win 3 x',
    'win3x',
    'windows 3 0',
    'windows 3 1',
    'windows 3 11',
    'win 3 0',
    'win 3 1',
    'win 3 11',
    'microsoft msx2 plus',
    'microsoft msx 2 plus',
    'msx2 plus',
    'msx 2 plus',
    'microsoft msx2',
    'microsoft msx 2',
    'msx2',
    'msx 2',
    'microsoft msx',
    'msx',
    'msx1',
    'msx 1',
    // WHY(DEWEY-TURBOGRAFX-CD-CONTRACT-01): gallery cards for TG-CD should
    // use the CD archive ordering rather than the installed TG-16 sequence.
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
    'pce cd',
    'pcecd',
    'super cd rom2',
    'nintendo game boy advance',
    'game boy advance',
    'gameboy advance',
    'gba',
    // WHY(DEWEY-GBC-CONTRACT-01): gallery cards for GBC use archive ordering
    // without treating original Game Boy or GBA as the same shelf.
    'nintendo game boy color',
    'game boy color',
    'gameboy color',
    'gameboycolor',
    'gbc',
    'nintendo game boy',
    'game boy',
    'gameboy',
    'gb',
    // WHY(DEWEY-C64-CONTRACT-01): C64 is archive-only, but gallery cards
    // still need contracted platform ordering once resolver returns media.
    'commodore 64',
    'commodore64',
    'c64',
    'microsoft ms dos',
    'microsoft msdos',
    'ms dos',
    'msdos',
    'dos',
    'commodore amiga cd32',
    'amiga cd32',
    'commodore cd32',
    'cd32',
    'cd 32',
    // WHY(DEWEY-AMIGA-CONTRACT-01): gallery cards for base Amiga should use
    // the archive contract ordering once resolver returns media.
    'commodore amiga',
    'amiga',
    'amiga 500',
    'a500',
    'amiga 600',
    'a600',
    'amiga 1200',
    'a1200'
  ].includes(normalized)
}

function contractConsoleLibraryCardRank(asset = {}, game = {}, requestedMessage = '') {
  if (!isContractConsoleLibraryPlatform(game.platform || asset.platform) || EXPLICIT_PRIMARY_SUPPORT_MEDIA_RE.test(String(requestedMessage || ''))) {
    return 0
  }
  const platformKey = String(game.platform || asset.platform || '')
    .toLowerCase()
    // WHY(DEWEY-MSX2PLUS-CONTRACT-01): gallery contract ranking must not let
    // punctuation stripping collapse Microsoft MSX2+ into Microsoft MSX2.
    .replace(/\+/g, ' plus ')
    .replace(/[^a-z0-9\s]/g, ' ')
    .replace(/\s+/g, ' ')
    .trim()
  const readyArchiveContract = readyArchivePlatformContractForValue(game.platform || asset.platform || '')
  if (readyArchiveContract) {
    // WHY(DEWEY-READY-ARCHIVE-BATCH-01): these archive-only shelves use their
    // observed media order; support folders stay unrated unless explicitly asked.
    return readyArchiveMediaRank(asset, readyArchiveContract.platform)
  }
  if (platformKey === 'sharp x68000') {
    // WHY(DEWEY-SHARP-X68000-CONTRACT-01): broad X68000 cards should lead
    // with motion because this archive has video as its deepest evidence set.
    if (asset.kind === 'video' && asset.folder === 'Video - Snap') return -1.25
    if (asset.kind === 'image' && asset.folder === 'Box - Front') return -1
    if (asset.kind === 'image' && asset.folder === 'Screenshot - Game Title') return -0.75
    if (asset.kind === 'image' && asset.folder === 'Clear Logo') return -0.5
  }
  if (platformKey === 'microsoft windows 3 x') {
    // WHY(DEWEY-WINDOWS3X-CONTRACT-01): Windows 3.x cards are intentionally
    // logo-only, so missing videos/screenshots should not create placeholders.
    if (asset.kind === 'image' && asset.folder === 'Clear Logo') return -1
  }
  if (platformKey === 'microsoft msx') {
    // WHY(DEWEY-MSX-CONTRACT-01): broad MSX cards should lead with the video
    // snaps that dominate this archive, then box fronts and logos.
    if (asset.kind === 'video' && asset.folder === 'Video - Snap') return -1.25
    if (asset.kind === 'image' && asset.folder === 'Box - Front') return -1
    if (asset.kind === 'image' && asset.folder === 'Clear Logo') return -0.5
  }
  if (platformKey === 'microsoft msx2') {
    // WHY(DEWEY-MSX2-CONTRACT-01): MSX2 cards are video/logo-only, so broad
    // visual answers should lead with motion and then the logo evidence.
    if (asset.kind === 'video' && asset.folder === 'Video - Snap') return -1.25
    if (asset.kind === 'image' && asset.folder === 'Clear Logo') return -0.5
  }
  if (platformKey === 'microsoft msx2 plus') {
    // WHY(DEWEY-MSX2PLUS-CONTRACT-01): MSX2+ cards are video-led, then sparse
    // box art, then logos, with no title/gameplay stills expected.
    if (asset.kind === 'video' && asset.folder === 'Video - Snap') return -1.25
    if (asset.kind === 'image' && asset.folder === 'Box - Front') return -1
    if (asset.kind === 'image' && asset.folder === 'Clear Logo') return -0.5
  }
  if (platformKey === 'nec turbografx cd') {
    // WHY(DEWEY-TURBOGRAFX-CD-CONTRACT-01): TG-CD has box/video/title/disc/
    // logo coverage, and the CD platform word alone must not force disc-first.
    if (asset.kind === 'image' && asset.folder === 'Box - Front') return -1.5
    if (asset.kind === 'video' && asset.folder === 'Video - Snap') return -1.25
    if (asset.kind === 'image' && asset.folder === 'Screenshot - Game Title') return -1
    if (asset.kind === 'image' && asset.folder === 'Disc') return -0.75
    if (asset.kind === 'image' && asset.folder === 'Clear Logo') return -0.5
  }
  if (platformKey === 'nintendo 64') {
    // WHY(DEWEY-N64-CONTRACT-01): broad N64 cards should show the box face,
    // video, title screen, then logo; cart/marquee stay explicit media asks.
    if (asset.kind === 'image' && asset.folder === 'Box - Front') return -1.5
    if (asset.kind === 'video' && asset.folder === 'Video - Snap') return -1.25
    if (asset.kind === 'image' && asset.folder === 'Screenshot - Game Title') return -1
    if (asset.kind === 'image' && asset.folder === 'Clear Logo') return -0.5
  }
  if (platformKey === 'nintendo 64 dd') {
    // WHY(DEWEY-N64DD-CONTRACT-01): 64DD has only box, video, and logo media;
    // absent title-screen/cart/disc art should not create placeholder gaps.
    if (asset.kind === 'image' && asset.folder === 'Box - Front') return -1.5
    if (asset.kind === 'video' && asset.folder === 'Video - Snap') return -1.25
    if (asset.kind === 'image' && asset.folder === 'Clear Logo') return -0.5
  }
  if (platformKey === 'nintendo ds') {
    // WHY(DEWEY-DS-CONTRACT-01): broad DS cards should show box, video, title
    // screen, then logo; carts/marquees/support art stay explicit.
    if (asset.kind === 'image' && asset.folder === 'Box - Front') return -1.5
    if (asset.kind === 'video' && asset.folder === 'Video - Snap') return -1.25
    if (asset.kind === 'image' && asset.folder === 'Screenshot - Game Title') return -1
    if (asset.kind === 'image' && asset.folder === 'Clear Logo') return -0.5
  }
  if (platformKey === 'nintendo switch') {
    // WHY(DEWEY-SWITCH-CONTRACT-01): broad Switch cards should show box,
    // title screen, gameplay still, cart art, then logo; fanart is support.
    if (asset.kind === 'image' && asset.folder === 'Box - Front') return -1.5
    if (asset.kind === 'image' && asset.folder === 'Screenshot - Game Title') return -1.25
    if (asset.kind === 'image' && asset.folder === 'Screenshot - Gameplay') return -1
    if (asset.kind === 'image' && asset.folder === 'Cart - Front') return -0.75
    if (asset.kind === 'image' && asset.folder === 'Clear Logo') return -0.5
  }
  if (platformKey === 'nintendo wii') {
    // WHY(DEWEY-WII-CONTRACT-01): broad Wii cards should show box, video,
    // title screen, sparse disc art, then logo.
    if (asset.kind === 'image' && asset.folder === 'Box - Front') return -1.5
    if (asset.kind === 'video' && asset.folder === 'Video - Snap') return -1.25
    if (asset.kind === 'image' && asset.folder === 'Screenshot - Game Title') return -1
    if (asset.kind === 'image' && asset.folder === 'Disc') return -0.75
    if (asset.kind === 'image' && asset.folder === 'Clear Logo') return -0.5
  }
  if (platformKey === 'nintendo wiiware') {
    // WHY(DEWEY-WIIWARE-CONTRACT-01): broad WiiWare cards should show box,
    // video, then logo; absent title screens/discs are intentional non-gaps.
    if (asset.kind === 'image' && asset.folder === 'Box - Front') return -1.5
    if (asset.kind === 'video' && asset.folder === 'Video - Snap') return -1.25
    if (asset.kind === 'image' && asset.folder === 'Clear Logo') return -0.5
  }
  if (platformKey === 'nintendo wii u ware') {
    // WHY(DEWEY-WII-U-WARE-CONTRACT-01): Wii U Ware cards are intentionally
    // logo-only; fanart support files should not appear as title evidence.
    if (asset.kind === 'image' && asset.folder === 'Clear Logo') return -1.5
  }
  if (platformKey === 'nintendo wii u vc') {
    // WHY(DEWEY-WII-U-VC-CONTRACT-01): Wii U VC cards should show video, then
    // logo; boxes/title screens are intentional non-gaps for this shelf.
    if (asset.kind === 'video' && asset.folder === 'Video - Snap') return -1.5
    if (asset.kind === 'image' && asset.folder === 'Clear Logo') return -0.5
  }
  if (platformKey === 'nintendo game boy color') {
    // WHY(DEWEY-GBC-CONTRACT-01): broad GBC cards should show box, video,
    // title screen, then logo; carts/gameplay/support art stay explicit.
    if (asset.kind === 'image' && asset.folder === 'Box - Front') return -1.5
    if (asset.kind === 'video' && asset.folder === 'Video - Snap') return -1.25
    if (asset.kind === 'image' && asset.folder === 'Screenshot - Game Title') return -1
    if (asset.kind === 'image' && asset.folder === 'Clear Logo') return -0.5
  }
  if (platformKey === 'sega cd') {
    // WHY(DEWEY-SEGA-CD-CONTRACT-01): Sega CD broad cards should show box,
    // video, title screen, sparse disc art, then logo.
    if (asset.kind === 'image' && asset.folder === 'Box - Front') return -1.5
    if (asset.kind === 'video' && asset.folder === 'Video - Snap') return -1.25
    if (asset.kind === 'image' && asset.folder === 'Screenshot - Game Title') return -1
    if (asset.kind === 'image' && asset.folder === 'Disc') return -0.75
    if (asset.kind === 'image' && asset.folder === 'Clear Logo') return -0.5
  }
  if (platformKey === 'sega saturn') {
    // WHY(DEWEY-SATURN-CONTRACT-01): Saturn broad cards should show box,
    // video, title screen, then logo; support hardware art stays explicit.
    if (asset.kind === 'image' && asset.folder === 'Box - Front') return -1.5
    if (asset.kind === 'video' && asset.folder === 'Video - Snap') return -1.25
    if (asset.kind === 'image' && asset.folder === 'Screenshot - Game Title') return -1
    if (asset.kind === 'image' && asset.folder === 'Clear Logo') return -0.5
  }
  if (platformKey === 'atari jaguar') {
    // WHY(DEWEY-JAGUAR-CONTRACT-01): Jaguar broad cards should show box,
    // video, title screen, then logo; cart/support art stays explicit.
    if (asset.kind === 'image' && asset.folder === 'Box - Front') return -1.5
    if (asset.kind === 'video' && asset.folder === 'Video - Snap') return -1.25
    if (asset.kind === 'image' && asset.folder === 'Screenshot - Game Title') return -1
    if (asset.kind === 'image' && asset.folder === 'Clear Logo') return -0.5
  }
  if (platformKey === 'panasonic 3do') {
    // WHY(DEWEY-3DO-CONTRACT-01): 3DO has box/video/logo title coverage only;
    // title screens, discs, carts, and support art are intentional non-gaps.
    if (asset.kind === 'image' && asset.folder === 'Box - Front') return -1.5
    if (asset.kind === 'video' && asset.folder === 'Video - Snap') return -1.25
    if (asset.kind === 'image' && asset.folder === 'Clear Logo') return -0.5
  }
  if (platformKey === 'tandy trs 80 color computer') {
    // WHY(DEWEY-TANDY-COCO-CONTRACT-01): CoCo is video/title/logo-only; broad
    // cards should not show missing box/manual placeholders.
    if (asset.kind === 'video' && asset.folder === 'Video - Snap') return -1.5
    if (asset.kind === 'image' && asset.folder === 'Screenshot - Game Title') return -1
    if (asset.kind === 'image' && asset.folder === 'Clear Logo') return -0.5
  }
  if (platformKey === 'microsoft xbox 360') {
    // WHY(DEWEY-XBOX360-CONTRACT-01): Xbox 360 has no video snaps in the
    // archive; broad cards should use box, title screen, disc, then logo.
    if (asset.kind === 'image' && asset.folder === 'Box - Front') return -1.5
    if (asset.kind === 'image' && asset.folder === 'Screenshot - Game Title') return -1
    if (asset.kind === 'image' && asset.folder === 'Disc') return -0.75
    if (asset.kind === 'image' && asset.folder === 'Clear Logo') return -0.5
  }
  if (platformKey === 'microsoft xbox') {
    // WHY(DEWEY-XBOX-CONTRACT-01): Xbox broad cards should show box, video,
    // title screen, then logo; hardware/support art stays explicit.
    if (asset.kind === 'image' && asset.folder === 'Box - Front') return -1.5
    if (asset.kind === 'video' && asset.folder === 'Video - Snap') return -1.25
    if (asset.kind === 'image' && asset.folder === 'Screenshot - Game Title') return -1
    if (asset.kind === 'image' && asset.folder === 'Clear Logo') return -0.5
  }
  if (platformKey === 'sega master system') {
    // WHY(DEWEY-MASTER-SYSTEM-CONTRACT-01): Master System broad cards should
    // show box, video, title screen, then logo.
    if (asset.kind === 'image' && asset.folder === 'Box - Front') return -1.5
    if (asset.kind === 'video' && asset.folder === 'Video - Snap') return -1.25
    if (asset.kind === 'image' && asset.folder === 'Screenshot - Game Title') return -1
    if (asset.kind === 'image' && asset.folder === 'Clear Logo') return -0.5
  }
  if (platformKey === 'sega game gear') {
    // WHY(DEWEY-GAME-GEAR-CONTRACT-01): Game Gear broad cards should show
    // box, video, then logo; console photos are not per-title replacements.
    if (asset.kind === 'image' && asset.folder === 'Box - Front') return -1.5
    if (asset.kind === 'video' && asset.folder === 'Video - Snap') return -1.25
    if (asset.kind === 'image' && asset.folder === 'Clear Logo') return -0.5
  }
  if (platformKey === 'colecovision') {
    // WHY(DEWEY-COLECOVISION-CONTRACT-01): ColecoVision broad cards should
    // show box, video, title screen, then logo.
    if (asset.kind === 'image' && asset.folder === 'Box - Front') return -1.5
    if (asset.kind === 'video' && asset.folder === 'Video - Snap') return -1.25
    if (asset.kind === 'image' && asset.folder === 'Screenshot - Game Title') return -1
    if (asset.kind === 'image' && asset.folder === 'Clear Logo') return -0.5
  }
  if (platformKey === 'mattel intellivision') {
    // WHY(DEWEY-INTELLIVISION-CONTRACT-01): Intellivision broad cards show
    // box, video, then logo; missing title/gameplay media are non-gaps.
    if (asset.kind === 'image' && asset.folder === 'Box - Front') return -1.5
    if (asset.kind === 'video' && asset.folder === 'Video - Snap') return -1.25
    if (asset.kind === 'image' && asset.folder === 'Clear Logo') return -0.5
  }
  if (platformKey === 'wonderswan') {
    // WHY(DEWEY-WONDERSWAN-CONTRACT-01): WonderSwan broad cards should show
    // box, video, title screen, then logo; cart/marquee stay explicit media.
    if (asset.kind === 'image' && asset.folder === 'Box - Front') return -1.5
    if (asset.kind === 'video' && asset.folder === 'Video - Snap') return -1.25
    if (asset.kind === 'image' && asset.folder === 'Screenshot - Game Title') return -1
    if (asset.kind === 'image' && asset.folder === 'Clear Logo') return -0.5
  }
  if (platformKey === 'wonderswan color') {
    // WHY(DEWEY-WONDERSWAN-COLOR-CONTRACT-01): Color broad cards should show
    // box, video, title screen, then logo; cart/marquee stay explicit media.
    if (asset.kind === 'image' && asset.folder === 'Box - Front') return -1.5
    if (asset.kind === 'video' && asset.folder === 'Video - Snap') return -1.25
    if (asset.kind === 'image' && asset.folder === 'Screenshot - Game Title') return -1
    if (asset.kind === 'image' && asset.folder === 'Clear Logo') return -0.5
  }
  if (platformKey === 'sony psp' || platformKey === 'sony psp minis') {
    // WHY(DEWEY-PSP-CONTRACT-01): PSP and Minis cards use box, video, then
    // logo; manuals are sparse and Minis artwork may come from the old folder.
    if (asset.kind === 'image' && asset.folder === 'Box - Front') return -1.5
    if (asset.kind === 'video' && asset.folder === 'Video - Snap') return -1.25
    if (asset.kind === 'image' && asset.folder === 'Clear Logo') return -0.5
  }
  // WHY(DEWEY-CONSOLE-CONTRACT-08): ordinary contracted-console cards should
  // read like library entries first; video/manual assets are support affordances.
  if (asset.kind === 'image' && asset.folder === 'Box - Front') return -1
  if (platformKey === 'commodore 64' || platformKey === 'commodore amiga cd32') {
    // WHY(DEWEY-AMIGA-CD32-CONTRACT-01): archive-only computer galleries have
    // no manual/disc contract, so broad cards use the historical media sequence.
    if (asset.kind === 'video' && asset.folder === 'Video - Snap') return -0.75
    if (asset.kind === 'image' && asset.folder === 'Screenshot - Game Title') return -0.5
    if (asset.kind === 'image' && asset.folder === 'Clear Logo') return -0.25
  }
  if (platformKey === 'commodore amiga') {
    // WHY(DEWEY-AMIGA-CONTRACT-01): base Amiga archive has no title screens in
    // the current source; broad cards should not rank missing media ahead.
    if (asset.kind === 'video' && asset.folder === 'Video - Snap') return -0.75
    if (asset.kind === 'image' && asset.folder === 'Clear Logo') return -0.5
  }
  if (platformKey === 'microsoft ms dos') {
    // WHY(DEWEY-MSDOS-CONTRACT-01): MS-DOS archive cards have video/logo
    // coverage only, so broad cards should lead with gameplay footage.
    if (asset.kind === 'video' && asset.folder === 'Video - Snap') return -0.75
    if (asset.kind === 'image' && asset.folder === 'Clear Logo') return -0.5
  }
  if (platformKey === 'atari st') {
    // WHY(DEWEY-ATARI-ST-CONTRACT-01): Atari ST has screenshot-heavy archive
    // coverage and only sparse videos, so gameplay stills should lead support.
    if (asset.kind === 'image' && asset.folder === 'Screenshot - Gameplay') return -0.75
    if (asset.kind === 'video' && asset.folder === 'Video - Snap') return -0.5
    if (asset.kind === 'image' && asset.folder === 'Screenshot - Game Title') return -0.25
    if (asset.kind === 'image' && asset.folder === 'Clear Logo') return -0.1
  }
  if (platformKey === 'apple ii') {
    // WHY(DEWEY-APPLE2-CONTRACT-01): Apple II archive cards have box/logo
    // coverage only, so logo is the only support asset after the box face.
    if (asset.kind === 'image' && asset.folder === 'Clear Logo') return -0.5
  }
  if (platformKey === 'sinclair zx spectrum') {
    // WHY(DEWEY-ZX-SPECTRUM-CONTRACT-01): Spectrum broad cards should show
    // box, video, title screen, sparse gameplay stills, then logo.
    if (asset.kind === 'video' && asset.folder === 'Video - Snap') return -0.75
    if (asset.kind === 'image' && asset.folder === 'Screenshot - Game Title') return -0.5
    if (asset.kind === 'image' && asset.folder === 'Screenshot - Gameplay') return -0.25
    if (asset.kind === 'image' && asset.folder === 'Clear Logo') return -0.1
  }
  if (platformKey === 'amstrad cpc') {
    // WHY(DEWEY-AMSTRAD-CPC-CONTRACT-01): CPC archive cards have box/video/logo
    // coverage only, so broad cards should not rank missing screenshot types.
    if (asset.kind === 'video' && asset.folder === 'Video - Snap') return -0.75
    if (asset.kind === 'image' && asset.folder === 'Clear Logo') return -0.5
  }
  if (
    platformKey === 'sony playstation 2' &&
    asset.kind === 'image' &&
    asset.folder === 'Disc'
  ) {
    // WHY(DEWEY-PS2-KB-01): PS2 has broad disc art but sparse video/manual
    // coverage, so disc evidence should stay near the card face.
    return -0.5
  }
  return 0
}

export function buildGalleryItemsFromResolveResult(resolveResult, requestedMessage = '') {
  if (!resolveResult?.found) return []

  const game = resolveResult.game || {}
  const resolvedTitle = cleanResolvedTitle(game.title)
  const title = resolvedTitle || 'Dewey archive media'
  const primaryImageAsset = normalizeResolvedAsset(resolveResult.primaryImage)
  const posterAsset = primaryImageAsset ||
    (resolveResult.images || [])
      .map(normalizeResolvedAsset)
      .find(asset => asset?.kind === 'image' && asset.url) ||
    null
  const assets = []
  const seen = new Set()

  const pushAsset = (asset) => {
    const normalized = normalizeResolvedAsset(asset)
    if (!normalized?.url) return
    const isVideo = normalized.kind === 'video'
    const dedupeKey = isVideo ? `video:${normalized.videoUrl}` : `image:${normalized.url}`
    if (seen.has(dedupeKey)) return
    seen.add(dedupeKey)
    assets.push({
      ...normalized,
      thumbnail: normalized.thumbnail || (isVideo ? posterAsset?.url || '' : normalized.url),
      poster: normalized.poster || (isVideo ? posterAsset?.url || '' : '')
    })
  }

  pushAsset(resolveResult.primaryMedia || resolveResult.primaryImage)
  pushAsset(resolveResult.primaryVideo)
  ;(resolveResult.videos || []).forEach(pushAsset)
  ;(resolveResult.contextMedia || []).forEach(pushAsset)
  pushAsset(resolveResult.primaryManual)
  ;(resolveResult.manuals || []).forEach(pushAsset)
  pushAsset(resolveResult.primaryImage)
  ;(resolveResult.images || []).forEach(pushAsset)

  const description = truncate(game.notes || '')
  const localAlternateNote = resolveResult?.localAlternateUsed
    ? truncate(resolveResult.localAlternateNote || '', 180)
    : ''
  const visualIntent = inferDeweyVisualIntent(requestedMessage)
  const orderedAssets = assets
    .map((asset, index) => ({ asset, index }))
    .sort((left, right) =>
      Number(isWebMediaSource(left.asset)) - Number(isWebMediaSource(right.asset)) ||
      contractConsoleLibraryCardRank(left.asset, game, requestedMessage) - contractConsoleLibraryCardRank(right.asset, game, requestedMessage) ||
      left.index - right.index
    )
    .map(entry => entry.asset)

  return orderedAssets.map((asset, index) => {
    const mediaLabel = asset.type || visualIntent || 'Image'
    const isVideo = asset.kind === 'video'
    const isManual = asset.kind === 'manual'
    const isWeb = isWebMediaSource(asset)
    const poster = asset.poster || asset.thumbnail || ''
    const fallbackDescription = mediaProvenanceDescription(asset, mediaLabel)
    return {
      title: orderedAssets.length > 1 && resolvedTitle ? `${title} ${mediaLabel}` : title,
      gameTitle: title,
      publisher: game.publisher || game.developer || asset.platform || '',
      year: String(game.year || (game.releaseDate ? String(game.releaseDate).slice(0, 4) : '')),
      genre: mediaLabel,
      platform: game.platform || asset.platform || '',
      description: localAlternateNote || description || fallbackDescription,
      tags: [mediaLabel, game.platform].filter(Boolean).slice(0, 2),
      kind: isManual ? 'manual' : (isVideo ? 'video' : 'image'),
      videoUrl: isVideo ? asset.videoUrl : '',
      manualUrl: isManual ? asset.manualUrl || asset.url : '',
      url: asset.url || '',
      poster,
      image: isVideo ? poster : (isManual ? '' : asset.url),
      era: `${title} media`,
      eraDescription: mediaProvenanceDescription(asset, mediaLabel),
      source: asset.source || 'local',
      sourceProvider: asset.sourceProvider || '',
      sourceLabel: asset.sourceLabel || (isWeb ? 'from the web' : ''),
      sourceUrl: asset.sourceUrl || '',
      credit: asset.credit || '',
      mediaFolder: asset.folder || '',
      mediaIndex: index
    }
  })
}

export function buildGalleryItemsFromImageUrls(images = [], fallbackTitle = 'Dewey archive image') {
  return (images || [])
    .map(normalizeResolvedAsset)
    .filter(Boolean)
    .map((asset, index) => {
      const assetTitle = cleanResolvedTitle(asset.gameTitle || asset.title)
      const baseTitle = assetTitle || cleanResolvedTitle(fallbackTitle) || 'Dewey archive media'
      const mediaLabel = asset.type || 'Image'
      const provenance = mediaProvenanceDescription(asset, mediaLabel)
      return {
        title: index === 0 ? baseTitle : `${baseTitle} ${index + 1}`,
        gameTitle: baseTitle,
        publisher: '',
        year: '',
        genre: mediaLabel,
        platform: asset.platform || '',
        description: provenance,
        tags: [mediaLabel],
        kind: asset.kind || 'image',
        videoUrl: asset.kind === 'video' ? asset.videoUrl : '',
        poster: asset.poster || asset.thumbnail || '',
        image: asset.kind === 'video' ? (asset.poster || asset.thumbnail || '') : asset.url,
        era: 'Dewey media',
        eraDescription: provenance,
        source: asset.source || 'dewey_chat_gallery_images',
        sourceProvider: asset.sourceProvider || '',
        sourceLabel: asset.sourceLabel || (isWebMediaSource(asset) ? 'from the web' : ''),
        sourceUrl: asset.sourceUrl || '',
        credit: asset.credit || '',
        mediaFolder: asset.folder || '',
        mediaIndex: index
      }
    })
}

export function buildArchiveClarificationReply(resolveResult = {}) {
  if (!resolveResult?.needsClarification) return ''
  const candidates = Array.isArray(resolveResult.ambiguityCandidates) ? resolveResult.ambiguityCandidates : []
  if (resolveResult.clarificationType === 'multi_subject_media_request') {
    const titles = candidates
      .map(candidate => String(candidate?.title || '').trim())
      .filter(Boolean)
    const titleList = titles.length ? titles.join(' and ') : 'more than one title'
    return `I heard more than one title: ${titleList}. Ask for one title at a time so I do not show the wrong archive media.`
  }
  const arcade = candidates.find(candidate => candidate?.context === 'arcade')
  const consoleGame = candidates.find(candidate => candidate?.context === 'console')
  if (!arcade || !consoleGame) return ''

  const consoleLabel = `${consoleGame.platform} game`
  const arcadeLabel = `${arcade.title}${arcade.platform ? ` on ${arcade.platform}` : ''}`
  return `I can take that two ways: the ${consoleLabel}, or the arcade/cabinet version like ${arcadeLabel}. Which one do you mean?`
}

function resolveClarificationVisualIntent(candidate = {}, pending = {}) {
  const existing = String(pending.visualIntent || '').trim()
  if (existing) return existing
  // WHY(DEWEY-PERSONA-01): "show me Super Mario Bros" needs a useful default once the user chooses arcade vs console.
  return candidate.context === 'arcade' ? 'cabinet' : 'box art'
}

export function resolveArchiveClarificationChoice(message = '', pending = null) {
  const candidates = Array.isArray(pending?.ambiguityCandidates) ? pending.ambiguityCandidates : []
  if (!candidates.length) return null

  const text = normalizeEntityText(message)
  if (!text) return null

  let targetContext = ''
  if (/\b(arcade|cabinet|machine|coin op|coinop|mame|vs|playchoice)\b/.test(text)) {
    targetContext = 'arcade'
  } else if (/\b(console|home|game itself|nes|nintendo entertainment system|snes|super nintendo|genesis|playstation|playstation portable|playstation minis|psp|psp minis)\b/.test(text)) {
    targetContext = 'console'
  }
  if (!targetContext) return null

  const candidate = candidates.find(item => item?.context === targetContext)
  if (!candidate?.title) return null

  const visualIntent = resolveClarificationVisualIntent(candidate, pending)
  return {
    ...candidate,
    visualIntent,
    resolveMessage: [candidate.title, candidate.platform, visualIntent].filter(Boolean).join(' ')
  }
}

export function buildMediaFallbackReply(message = '', resolveResult = null) {
  const hardwareEntity = resolveDeweyHardwareEntity(resolveResult?.game?.title || message)
  const title = resolveResult?.game?.title || hardwareEntity?.title || 'that game'
  const platform = resolveResult?.game?.platform ? ` on ${resolveResult.game.platform}` : ''
  const visualIntent = inferDeweyVisualIntent(message) || 'artwork'

  if (hardwareEntity) {
    return `${hardwareEntity.description} I do not have local ${visualIntent} images for ${hardwareEntity.title} yet, but I can still talk through what makes it interesting. You can also ask about ${hardwareEntity.suggestions}.`
  }

  if (resolveResult?.found) {
    if (resolveResult?.webFallbackAttempted && !resolveResult?.images?.length) {
      return `I found ${title}${platform} in my records. I do not have the ${visualIntent} yet, and the controlled web image fallback did not return a usable picture, but here is what I can tell you about it.`
    }

    const robotronContext = /robotron/i.test(title)
      ? ' Robotron: 2084 is best recognized by its Williams upright cabinet, bold side art, marquee, and twin-joystick control panel.'
      : ''
    return `I found ${title}${platform} in my records. I do not have the ${visualIntent} yet, but let me tell you about it.${robotronContext} You can add cabinet, marquee, control panel, flyer, or screenshot assets in LaunchBox when they turn up.`
  }

  if (resolveResult?.webFallbackAttempted) {
    return `I do not have local pictures of that one yet. I also tried the controlled web image fallback, but it did not return a usable ${visualIntent} image. Give me the exact arcade title and I can try cabinet, marquee, control panel, flyer, or screenshot media again.`
  }

  return `I do not have local pictures of that one yet. Give me the exact arcade title and I can try cabinet, marquee, control panel, flyer, or screenshot media again.`
}

export function buildDeweyUnavailableReply(kind = 'media') {
  if (kind === 'search') {
    return "My archive search connection is down for a moment, so I can't check the lore shelves cleanly right now. Give me a moment and ask again."
  }

  return "My library connection is down for a moment, so I can't check the artwork shelf cleanly right now. Give me a moment and ask again."
}
