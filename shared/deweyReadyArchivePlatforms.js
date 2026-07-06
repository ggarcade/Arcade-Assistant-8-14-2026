const READY_ARCHIVE_PLATFORM_DEFINITIONS = [
  {
    platform: 'Philips CD-i',
    label: 'CD-i',
    aliases: ['philips cd i', 'philips cdi', 'cd i', 'cdi'],
    mediaOrder: ['Box - Front', 'Video - Snap', 'Screenshot - Game Title', 'Clear Logo'],
    sampleTitles: ['The 7th Guest', '3rd Degree', 'Alien Gate', 'Alice in Wonderland'],
  },
  {
    platform: 'Atari 8-Bit',
    label: 'Atari 8-Bit',
    aliases: ['atari 8 bit', 'atari 8-bit', 'atari 400', 'atari 800', 'atari xl', 'atari xe'],
    mediaOrder: ['Box - Front', 'Video - Snap', 'Clear Logo'],
    sampleTitles: ['3-D Tic-Tac-Toe', 'Ace of Aces', 'Airball', 'Alien Ambush'],
  },
  {
    platform: 'Atari 5200',
    label: 'Atari 5200',
    aliases: ['atari 5200', '5200'],
    mediaOrder: ['Box - Front', 'Video - Snap', 'Screenshot - Game Title', 'Clear Logo'],
    sampleTitles: ['The Activision Decathlon', 'Astro Chase', 'Ballblazer', 'Beamrider'],
  },
  {
    platform: 'Magnavox Odyssey 2',
    label: 'Odyssey 2',
    aliases: ['magnavox odyssey 2', 'odyssey 2', 'odyssey2', 'philips videopac', 'videopac'],
    mediaOrder: ['Box - Front', 'Video - Snap', 'Clear Logo'],
    sampleTitles: ['4 in 1 Row', 'Alien Invaders - Plus', 'Alpine Skiing', 'Armored Encounter + Sub Chase'],
  },
  {
    platform: 'Nintendo Famicom Disk System',
    label: 'Famicom Disk System',
    aliases: ['nintendo famicom disk system', 'famicom disk system', 'fds', 'famicom disk'],
    mediaOrder: ['Box - Front', 'Video - Snap', 'Clear Logo'],
    sampleTitles: ['Akumajou Dracula', 'Ai Senshi Nicol', '19 Neunzehn', 'Akuu Senki Raijin'],
  },
  {
    platform: 'GCE Vectrex',
    label: 'Vectrex',
    aliases: ['gce vectrex', 'vectrex'],
    mediaOrder: ['Box - Front', 'Screenshot - Game Title', 'Clear Logo'],
    sampleTitles: ['Armor Attack', 'Bedlam', 'Berzerk', 'Cosmic Chasm'],
  },
  {
    platform: 'SNK Neo Geo CD',
    label: 'Neo Geo CD',
    aliases: ['snk neo geo cd', 'neo geo cd', 'neogeo cd', 'neo geo cdz'],
    mediaOrder: ['Box - Front', 'Video - Snap', 'Clear Logo'],
    sampleTitles: ['2020 Super Baseball', '3 Count Bout', 'ADK World', 'Aero Fighters 2'],
  },
  {
    platform: 'Sega SG-1000',
    label: 'SG-1000',
    aliases: ['sega sg 1000', 'sega sg-1000', 'sg 1000', 'sg-1000', 'sg1000'],
    mediaOrder: ['Video - Snap', 'Box - Front', 'Clear Logo'],
    sampleTitles: ['Bank Panic', 'The Black Onyx', 'Bomb Jack', 'Borderline'],
  },
  {
    platform: 'Nintendo Virtual Boy',
    label: 'Virtual Boy',
    aliases: ['nintendo virtual boy', 'virtual boy'],
    mediaOrder: ['Box - Front', 'Video - Snap', 'Screenshot - Game Title', 'Clear Logo'],
    sampleTitles: ['3-D Tetris', 'Galactic Pinball', 'Jack Bros.', "Mario's Tennis"],
  },
  {
    platform: 'Sony Playstation 3 Ware',
    label: 'PS3 Ware',
    aliases: ['sony playstation 3 ware', 'playstation 3 ware', 'ps3 ware', 'ps3ware'],
    mediaOrder: ['Clear Logo'],
    sampleTitles: ['CPS289926', 'NPEA00068', 'NPEA00092', 'NPEA00103'],
  },
  {
    platform: 'Nintendo Super Game Boy',
    label: 'Super Game Boy',
    aliases: ['nintendo super game boy', 'super game boy', 'sgb'],
    mediaOrder: ['Video - Snap', 'Clear Logo'],
    sampleTitles: ['Adventures of Lolo', 'Aladdin', 'Alleyway', 'Animaniacs'],
  },
  {
    platform: 'Nintendo Game & Watch',
    label: 'Game & Watch',
    aliases: ['nintendo game and watch', 'nintendo game watch', 'game and watch', 'game watch', 'game & watch'],
    mediaOrder: ['Video - Snap', 'Clear Logo'],
    sampleTitles: ['Ball', 'Airport Panic', 'Armor Battle', 'Auto Race'],
  },
  {
    platform: 'NEC PC-FX',
    label: 'PC-FX',
    aliases: ['nec pc fx', 'nec pc-fx', 'pc fx', 'pc-fx', 'pcfx'],
    mediaOrder: ['Box - Front', 'Video - Snap', 'Clear Logo'],
    sampleTitles: ['Aa! Megami Sama', 'Akazukin Cha Cha', 'Angelique Special', 'All Japan Female Pro Wrestle - Queen Of Queens'],
  },
  {
    platform: 'SNK Neo Geo Pocket Color',
    label: 'Neo Geo Pocket Color',
    aliases: ['snk neo geo pocket color', 'neo geo pocket color', 'neogeo pocket color', 'ngpc'],
    mediaOrder: ['Box - Front', 'Video - Snap', 'Screenshot - Game Title', 'Clear Logo'],
    sampleTitles: ['Baseball Stars Color', 'Biomotor Unitron', 'Bust-A-Move Pocket', 'Cool Boarders Pocket'],
  },
  {
    platform: 'Taito Type X',
    label: 'Taito Type X',
    aliases: ['taito type x', 'type x arcade', 'type x'],
    mediaOrder: ['Video - Snap', 'Clear Logo', 'Box - Front', 'Screenshot - Gameplay'],
    sampleTitles: ['Battle Fantasia', 'BlazBlue Calamity Trigger', 'Chaos Breaker', 'GigaWing Generations'],
  },
  {
    platform: 'Sega ST-V',
    label: 'ST-V',
    aliases: ['sega st v', 'sega st-v', 'saturn st v', 'saturn st-v'],
    mediaOrder: ['Video - Snap', 'Clear Logo'],
    sampleTitles: ['astrass', 'bakubaku', 'cotton2', 'cottonbm'],
  },
  {
    platform: 'SNK Neo Geo Pocket',
    label: 'Neo Geo Pocket',
    aliases: ['snk neo geo pocket', 'neo geo pocket', 'neogeo pocket', 'ngp'],
    mediaOrder: ['Box - Front', 'Video - Snap', 'Clear Logo'],
    sampleTitles: ['Baseball Stars', 'Biomotor Unitron', 'Bust-A-Move Pocket', 'Cool Boarders Pocket'],
  },
  {
    platform: 'SNES CD',
    label: 'SNES CD',
    aliases: ['snes cd', 'super nintendo cd', 'nintendo playstation', 'msu 1', 'msu-1'],
    mediaOrder: ['Video - Snap', 'Screenshot - Game Title', 'Clear Logo'],
    sampleTitles: ['Chrono Trigger', 'BS F-Zero Grand Prix 2', 'BS Zelda Map 1', 'BS Zelda Ancient Stone Tablets - Week 1'],
  },
  {
    platform: 'Commodore CDTV',
    label: 'Commodore CDTV',
    aliases: ['commodore cdtv', 'cdtv'],
    mediaOrder: ['Video - Snap', 'Clear Logo'],
    sampleTitles: ['Air Warrior', 'Battle Chess', 'The Case of the Cautious Condor', 'Casino Games'],
  },
  {
    platform: 'Watara Supervision',
    label: 'Supervision',
    aliases: ['watara supervision', 'supervision'],
    mediaOrder: ['Video - Snap', 'Clear Logo'],
    sampleTitles: ['Alien', 'Balloon Fight', 'Block Buster', 'Brain Power'],
  },
  {
    platform: 'Nintendo Pokemon Mini',
    label: 'Pokemon Mini',
    aliases: ['nintendo pokemon mini', 'pokemon mini', 'pokemonmini'],
    mediaOrder: ['Box - Front', 'Video - Snap', 'Clear Logo'],
    sampleTitles: ['Pichu Bros. Mini', 'Pokemon Party Mini', 'Pokemon Anime Card Daisakusen', 'Lunch Time'],
  },
  {
    platform: 'Taito Type X2',
    label: 'Taito Type X2',
    aliases: ['taito type x2', 'taito type x 2', 'type x2', 'type x 2'],
    mediaOrder: ['Video - Snap', 'Clear Logo'],
    sampleTitles: ['Arcana Heart 3', 'Battle Fantasia', 'BlazBlue Continuum Shift II', 'Homura'],
  },
  {
    platform: 'GamePark 32',
    label: 'GP32',
    aliases: ['gamepark 32', 'game park 32', 'gp32', 'gamepark gp32'],
    mediaOrder: ['Screenshot - Gameplay', 'Clear Logo'],
    sampleTitles: ['Astonishia Story R', 'Blue Angelo - Angels from the Shrine', 'Dooly Soccer 2002', 'Her Knights - All for the Princess'],
  },
  {
    platform: 'Sega SC-3000',
    label: 'SC-3000',
    aliases: ['sega sc 3000', 'sega sc-3000', 'sc 3000', 'sc-3000', 'sc3000'],
    mediaOrder: ['Video - Snap', 'Screenshot - Gameplay', 'Clear Logo'],
    sampleTitles: ['Bombjack', "Chack'n Pop", 'Drol', 'Ninja Princess'],
  },
  {
    platform: 'Gamate',
    label: 'Gamate',
    aliases: ['gamate', 'bit corporation gamate'],
    mediaOrder: ['Clear Logo'],
    sampleTitles: ['4in1', 'baseball', 'bomblast', 'cosmicfg'],
  },
  {
    platform: 'NEC SuperGrafx',
    label: 'SuperGrafx',
    aliases: ['nec supergrafx', 'supergrafx', 'super grafx'],
    mediaOrder: ['Box - Front', 'Video - Snap', 'Screenshot - Game Title', 'Clear Logo'],
    sampleTitles: ['1941 - Counter Attack', 'Aldynes', 'Battle Ace', 'Dai Makaimura'],
  },
  {
    platform: 'Future Pinball',
    label: 'Future Pinball',
    // WHY(DEWEY-FUTURE-PINBALL-CONTRACT-01): only the explicit simulator name
    // is a hard lock; bare pinball and FP can mean genre, FX, Windows, or arcade.
    aliases: ['future pinball', 'futurepinball'],
    mediaOrder: ['Box - Front', 'Video - Snap', 'Clear Logo'],
    sampleTitles: ['Black Pyramid', 'Bad Cats', 'Bubble Bobble', '2001'],
  },
  {
    platform: 'GOG.com',
    label: 'GOG.com',
    // WHY(DEWEY-GOG-CONTRACT-01): only explicit GOG store/shelf wording is a
    // platform lock; generic PC/Windows/GOG Galaxy launcher turns stay separate.
    aliases: ['gog.com', 'gog', 'good old games'],
    mediaOrder: ['Box - Front', 'Screenshot - Gameplay', 'Clear Logo'],
    sampleTitles: ['Baldurs Gate', 'Arcanum', 'Beneath a Steel Sky', 'Another World'],
  },
  {
    platform: 'DOS Box',
    label: 'DOS Box',
    // WHY(DEWEY-DOSBOX-CONTRACT-01): DOS Box is a runtime archive shelf; bare
    // DOS stays on Microsoft MS-DOS, and PC/Windows buckets remain separate.
    aliases: ['dos box', 'dosbox'],
    mediaOrder: ['Video - Snap', 'Clear Logo'],
    sampleTitles: ['Abuse', 'Aladdin', '10th Frame', 'Aces Of The Pacific'],
  },
  {
    platform: 'PC GAMES',
    label: 'PC GAMES',
    // WHY(DEWEY-PC-GAMES-CONTRACT-01): this shelf is archive-only; bare PC,
    // Windows, Steam, generic games, and PC Gun Games stay separate runtimes.
    aliases: ['pc games', 'pcgames'],
    mediaOrder: ['Box - Front', 'Video - Snap', 'Screenshot - Gameplay', 'Screenshot - Game Title', 'Clear Logo'],
    sampleTitles: ['Devil May Cry 4', 'GRID', 'Abobos Big Adventure', "Assassin's Creed"],
  },
  {
    platform: 'TeknoParrot',
    label: 'TeknoParrot',
    // WHY(DEWEY-TEKNOPARROT-CONTRACT-01): the local shelf is archive-only and
    // lower-case on disk; only explicit TeknoParrot wording should canonicalize it.
    aliases: ['teknoparrot', 'tekno parrot', 'teknoparrot arcade', 'teknoparrot gun games'],
    mediaOrder: [
      'Box - Front',
      'Box - 3D',
      'Video - Snap',
      'Screenshot - Gameplay',
      'Screenshot - Game Title',
      'Clear Logo',
      'Arcade - Cabinet',
      'Arcade - Marquee',
      'Advertisement Flyer - Front',
      'Arcade - Control Panel',
      'Arcade - Controls Information',
    ],
    sampleTitles: ['Blade Arcus from Shining', 'Battle Fantasia', 'Aliens Armageddon', 'Alpine Racer'],
  },
  {
    platform: 'Windows',
    label: 'Windows',
    // WHY(DEWEY-WINDOWS-CONTRACT-01): this is a broad archive-only Windows
    // shelf; Windows 3.x, PC, DOS, GOG, launcher, and store terms stay separate.
    aliases: ['microsoft windows', 'windows', 'windows 95', 'windows 98', 'windows me', 'windows xp', 'windows vista', 'windows 7', 'windows 8', 'windows 10', 'windows 11', 'windows 2000', 'windows nt', 'windows ce'],
    mediaOrder: ['Box - Front', 'Screenshot - Gameplay', 'Screenshot - Game Title', 'Clear Logo', 'Disc'],
    sampleTitles: ['Ben10', 'Batman Arkham Asylum GOTY Edition', 'Batman Arkham Knight', 'Akimbot'],
  },
  {
    platform: 'ScummVM',
    label: 'ScummVM',
    // WHY(DEWEY-SCUMMVM-CONTRACT-01): ScummVM is an archive-only runtime
    // shelf; bare SCUMM/VM, adventure genre, DOS, and Windows terms stay out.
    aliases: ['scummvm', 'scumm vm'],
    mediaOrder: ['Box - Front', 'Video - Snap', 'Clear Logo'],
    sampleTitles: ['tentacle', 'samnmax', 'monkey', 'sky'],
  },
  {
    platform: 'OpenBOR',
    label: 'OpenBOR',
    // WHY(DEWEY-OPENBOR-CONTRACT-01): OpenBOR is archive-only video/logo media;
    // bare BOR, Beats of Rage, brawler genre, and launcher words stay unclaimed.
    aliases: ['openbor', 'open bor'],
    mediaOrder: ['Video - Snap', 'Clear Logo'],
    sampleTitles: ['A Tale of Vengeance', 'Avengers - United Battle Force', 'Battle Toads', 'X-Men'],
  },
  {
    platform: 'Big Fish Games',
    label: 'Big Fish Games',
    // WHY(DEWEY-BIG-FISH-CONTRACT-01): the shelf is logo-only archive media;
    // bare fish/fishing, hidden-object genre, launcher, and store words stay unclaimed.
    aliases: ['big fish games', 'bigfish games', 'bigfishgames'],
    mediaOrder: ['Clear Logo'],
    sampleTitles: ['9 - The Dark Side of Notre Dame', 'Abyss - The Wraiths of Eden', 'Aloha Solitaire', 'Awakening - The Dreamless Castle'],
  },
];

export const READY_ARCHIVE_PLATFORM_CONTRACTS = READY_ARCHIVE_PLATFORM_DEFINITIONS.map(contract => ({
  ...contract,
  aliases: [...contract.aliases],
  mediaOrder: [...contract.mediaOrder],
  sampleTitles: [...contract.sampleTitles],
}));

export function normalizeReadyArchiveText(value = '') {
  return String(value || '')
    .toLowerCase()
    .replace(/&/g, ' and ')
    .replace(/\+/g, ' plus ')
    .replace(/[^a-z0-9\s]/g, ' ')
    .replace(/\s+/g, ' ')
    .trim();
}

function escapeRegExp(value = '') {
  return String(value).replace(/[.*+?^${}()|[\]\\]/g, '\\$&');
}

function aliasMatches(normalizedText = '', alias = '') {
  const aliasKey = normalizeReadyArchiveText(alias);
  if (!normalizedText || !aliasKey) return false;
  return new RegExp(`(^|\\s)${escapeRegExp(aliasKey)}(?=\\s|$)`).test(normalizedText);
}

export const READY_ARCHIVE_PLATFORM_KEY_SET = new Set(
  READY_ARCHIVE_PLATFORM_CONTRACTS.map(contract => normalizeReadyArchiveText(contract.platform)),
);

export const READY_ARCHIVE_PLATFORM_ALIAS_KEYS = new Set(
  READY_ARCHIVE_PLATFORM_CONTRACTS.flatMap(contract => [
    contract.platform,
    contract.label,
    ...contract.aliases,
  ].map(normalizeReadyArchiveText).filter(Boolean)),
);

export const READY_ARCHIVE_PLATFORM_ALIAS_GROUPS = READY_ARCHIVE_PLATFORM_CONTRACTS.map(contract => [
  contract.platform,
  contract.label,
  ...contract.aliases,
]);

export const READY_ARCHIVE_PLATFORM_ALIAS_ENTRIES = READY_ARCHIVE_PLATFORM_CONTRACTS.map(contract => ({
  platform: contract.platform,
  aliases: [contract.platform, contract.label, ...contract.aliases],
}));

export function readyArchivePlatformContractForValue(value = '') {
  const normalized = normalizeReadyArchiveText(value);
  if (!normalized) return null;
  return READY_ARCHIVE_PLATFORM_CONTRACTS.find(contract =>
    normalizeReadyArchiveText(contract.platform) === normalized ||
    normalizeReadyArchiveText(contract.label) === normalized ||
    contract.aliases.some(alias => normalizeReadyArchiveText(alias) === normalized)
  ) || null;
}

export function readyArchivePlatformContractForText(text = '') {
  const normalized = normalizeReadyArchiveText(text);
  if (!normalized) return null;
  return READY_ARCHIVE_PLATFORM_CONTRACTS.find(contract =>
    aliasMatches(normalized, contract.platform) ||
    aliasMatches(normalized, contract.label) ||
    contract.aliases.some(alias => aliasMatches(normalized, alias))
  ) || null;
}

export function canonicalReadyArchivePlatform(value = '') {
  const contract = readyArchivePlatformContractForValue(value);
  return contract?.platform || value;
}

export function readyArchiveMediaPriority(mediaType = '', platform = '', mediaKind = '') {
  const contract = readyArchivePlatformContractForValue(platform);
  if (!contract) return null;
  const mediaKey = normalizeReadyArchiveText(mediaType);
  const normalizedOrder = contract.mediaOrder.map(normalizeReadyArchiveText);
  let index = normalizedOrder.indexOf(mediaKey);
  if (index < 0 && normalizeReadyArchiveText(mediaKind) === 'video') {
    index = normalizedOrder.indexOf('video snap');
  }
  return index < 0 ? null : index;
}

export function readyArchiveMediaRank(asset = {}, platform = '') {
  const mediaType = asset.folder || asset.mediaFolder || asset.media_type_displayed || asset.media_type_key || asset.image_type || '';
  const rank = readyArchiveMediaPriority(mediaType, platform || asset.platform || '', asset.kind || asset.media_kind || '');
  return rank === null ? 0 : -1.5 + (rank * 0.25);
}

export function cleanupReadyArchiveTitle(value = '') {
  const cleaned = String(value || '')
    .normalize('NFKD')
    .replace(/[\u0300-\u036f]/g, '')
    .replace(/_s\b/g, "'s")
    .replace(/_/g, ' ')
    .replace(/\s*\([^)]*\)\s*/g, ' ')
    .replace(/\s*-\s*0\d+$/i, '')
    .replace(/\s*-\s*disc\s+[a-z0-9]+$/i, '')
    .replace(/\s+/g, ' ')
    .trim();
  const articleMatch = cleaned.match(/^(.+),\s*(the|a|an)(?:\s+-\s+(.+))?$/i);
  if (articleMatch) {
    return `${articleMatch[2]} ${articleMatch[1]}${articleMatch[3] ? ` - ${articleMatch[3]}` : ''}`.trim();
  }
  return cleaned;
}

export const READY_ARCHIVE_AUDIT_SAMPLE_TITLES = new Map(
  READY_ARCHIVE_PLATFORM_CONTRACTS.map(contract => [contract.platform, [...contract.sampleTitles]]),
);
