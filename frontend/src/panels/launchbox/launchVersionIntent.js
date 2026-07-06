const normalizeKey = (value = '') => {
  return String(value || '')
    .trim()
    .toLowerCase()
    .replace(/[\u2018\u2019]/g, '')
    .replace(/[^a-z0-9]+/g, ' ')
    .replace(/\s+/g, ' ')
    .trim()
}

const cleanTitle = (value = '') => {
  const cleaned = String(value || '')
    .trim()
    .replace(/^["']+|["']+$/g, '')
    .replace(/^(?:the\s+)?game\s+/i, '')
    .replace(/\s+(?:please|for me|again|right now|now)$/i, '')
    .replace(/\s+/g, ' ')
    .trim()

  const key = normalizeKey(cleaned)
  if (key === 'pac man' || key === 'pacman') return 'Pac-Man'
  if (key === 'ms pac man' || key === 'ms pacman' || key === 'miss pac man' || key === 'miss pacman') return 'Ms. Pac-Man'
  return cleaned
}

const stripLaunchPrefix = (value = '') => {
  return String(value || '')
    .trim()
    .replace(/[?!.]+$/g, '')
    .replace(/^(?:hey\s+lora[, ]*\s*)?(?:please\s+)?(?:(?:can|could|would)\s+you\s+)?(?:launch|play|start|open|run|load)\s+/i, '')
    .replace(/^(?:i\s+(?:want|wanna|would\s+like|would\s+love)|i'd\s+like|let's|lets)\s+(?:to\s+)?(?:launch|play|start|open|run|load)\s+/i, '')
    .trim()
}

const resolveKnownPlatformPhrase = (value = '') => {
  const key = normalizeKey(value)
    .replace(/^(?:the|a|an)\s+/, '')
    .replace(/\s+version$/, '')
    .trim()
  if (!key) return null

  if (key === 'arcade' || key === 'mame' || key === 'arcade mame') return 'Arcade MAME'
  if (key === 'game boy' || key === 'nintendo game boy') return 'Nintendo Game Boy'
  if (key === 'snes' || key === 'super nintendo' || key === 'super nintendo entertainment system') return 'Super Nintendo Entertainment System'
  if (key === 'nes' || key === 'nintendo entertainment system') return 'Nintendo Entertainment System'
  if (key === 'atari 2600' || key === '2600' || key === 'vcs' || key === 'atari vcs') return 'Atari 2600'
  if (key === 'atari 7800' || key === '7800') return 'Atari 7800'
  if (key === 'gamecube' || key === 'game cube' || key === 'gcn' || key === 'nintendo gamecube') return 'Nintendo GameCube'
  if (key === 'dreamcast' || key === 'sega dreamcast' || key === 'dc') return 'Sega Dreamcast'
  if (key === 'genesis' || key === 'sega genesis' || key === 'mega drive' || key === 'sega mega drive') return 'Sega Genesis'
  if (key === 'psp minis' || key === 'sony psp minis' || key === 'playstation minis') return 'Sony PSP Minis'
  if (key === 'psp' || key === 'sony psp' || key === 'playstation portable') return 'Sony PSP'
  if (key === 'nintendo wii u' || key === 'wii u' || key === 'cemu') return 'Nintendo Wii U'

  return null
}

const platformPhrasePattern = '(?:arcade\\s+mame|arcade|mame|game\\s+boy|nintendo\\s+game\\s+boy|snes|super\\s+nintendo(?:\\s+entertainment\\s+system)?|nes|nintendo\\s+entertainment\\s+system|atari\\s+2600|2600|atari\\s+vcs|vcs|atari\\s+7800|7800|nintendo\\s+gamecube|game\\s+cube|gamecube|gcn|sega\\s+dreamcast|dreamcast|dc|sega\\s+genesis|genesis|mega\\s+drive|sega\\s+mega\\s+drive|sony\\s+psp\\s+minis|psp\\s+minis|playstation\\s+minis|sony\\s+psp|playstation\\s+portable|psp|nintendo\\s+wii\\s+u|wii\\s+u|cemu)'

export const extractLaunchPlatformSuffix = (rawTitle) => {
  let title = String(rawTitle || '').trim()
  const suffixes = [
    { pattern: /\s+(?:straight\s+)?from\s+(?:the\s+)?arcade(?:\s+version)?$/i, platform: 'Arcade MAME' },
    { pattern: /\s+(?:straight\s+)?from\s+(?:the\s+)?mame$/i, platform: 'Arcade MAME' },
    { pattern: /\s+(?:on|for)\s+(?:the\s+)?arcade(?:\s+version)?$/i, platform: 'Arcade MAME' },
    { pattern: /\s+arcade\s+mame$/i, platform: 'Arcade MAME' },
    { pattern: /\s+mame$/i, platform: 'Arcade MAME' },
    { pattern: /\s+arcade(?:\s+version)?$/i, platform: 'Arcade MAME' },
    { pattern: /\s+(?:on|for|from)\s+(?:the\s+)?(?:sega\s+)?genesis$/i, platform: 'Sega Genesis' },
    { pattern: /\s+(?:sega\s+)?genesis(?:\s+version)?$/i, platform: 'Sega Genesis' },
    { pattern: /\s+(?:on|for|from)\s+(?:the\s+)?(?:sega\s+)?mega\s+drive$/i, platform: 'Sega Genesis' },
    { pattern: /\s+(?:sega\s+)?mega\s+drive(?:\s+version)?$/i, platform: 'Sega Genesis' },
    { pattern: /\s+game\s+boy$/i, platform: 'Nintendo Game Boy' },
    { pattern: /\s+snes$/i, platform: 'Super Nintendo Entertainment System' },
    { pattern: /\s+super\s+nintendo$/i, platform: 'Super Nintendo Entertainment System' },
    { pattern: /\s+nes$/i, platform: 'Nintendo Entertainment System' },
    { pattern: /\s+nintendo\s+entertainment\s+system$/i, platform: 'Nintendo Entertainment System' },
    // WHY(LORA-FRONTEND-PLATFORM-FIRST): voice fast-path bypasses the AI prompt, so aliases must be stripped before /resolve.
    { pattern: /\s+(?:on|for|from)\s+(?:the\s+)?(?:atari\s+)?(?:2600|vcs)$/i, platform: 'Atari 2600' },
    { pattern: /\s+atari\s+2600$/i, platform: 'Atari 2600' },
    { pattern: /\s+(?:2600|vcs)$/i, platform: 'Atari 2600' },
    { pattern: /\s+(?:on|for|from)\s+(?:the\s+)?(?:atari\s+)?7800$/i, platform: 'Atari 7800' },
    { pattern: /\s+atari\s+7800$/i, platform: 'Atari 7800' },
    { pattern: /\s+7800$/i, platform: 'Atari 7800' },
    { pattern: /\s+(?:on|for|from)\s+(?:the\s+)?(?:nintendo\s+)?(?:gamecube|game\s+cube|gcn)$/i, platform: 'Nintendo GameCube' },
    { pattern: /\s+(?:nintendo\s+)?(?:gamecube|game\s+cube|gcn)(?:\s+version)?$/i, platform: 'Nintendo GameCube' },
    { pattern: /\s+(?:on|for|from)\s+(?:the\s+)?(?:sega\s+)?(?:dreamcast|dc)$/i, platform: 'Sega Dreamcast' },
    { pattern: /\s+(?:sega\s+)?(?:dreamcast|dc)(?:\s+version)?$/i, platform: 'Sega Dreamcast' },
    { pattern: /\s+(?:on|for|from)\s+(?:the\s+)?(?:sony\s+)?psp\s+minis$/i, platform: 'Sony PSP Minis' },
    { pattern: /\s+(?:sony\s+)?psp\s+minis(?:\s+version)?$/i, platform: 'Sony PSP Minis' },
    { pattern: /\s+(?:on|for|from)\s+(?:the\s+)?playstation\s+minis$/i, platform: 'Sony PSP Minis' },
    { pattern: /\s+playstation\s+minis(?:\s+version)?$/i, platform: 'Sony PSP Minis' },
    { pattern: /\s+(?:on|for|from)\s+(?:the\s+)?(?:sony\s+)?psp$/i, platform: 'Sony PSP' },
    { pattern: /\s+(?:sony\s+)?psp(?:\s+version)?$/i, platform: 'Sony PSP' },
    { pattern: /\s+(?:on|for|from)\s+(?:the\s+)?playstation\s+portable$/i, platform: 'Sony PSP' },
    { pattern: /\s+playstation\s+portable(?:\s+version)?$/i, platform: 'Sony PSP' },
    { pattern: /\s+nintendo\s+wii\s+u$/i, platform: 'Nintendo Wii U' },
    { pattern: /\s+wii\s+u$/i, platform: 'Nintendo Wii U' },
    { pattern: /\s+cemu$/i, platform: 'Nintendo Wii U' },
  ]

  for (const suffix of suffixes) {
    if (suffix.pattern.test(title)) {
      title = title.replace(suffix.pattern, '').trim()
      return { title, platform: suffix.platform }
    }
  }
  return { title, platform: null }
}

export const parseVersionedLaunchIntent = (rawText = '') => {
  const text = stripLaunchPrefix(rawText)
  if (!text) return null

  const versionOfPattern = new RegExp(`^(?:the\\s+)?(?<platform>${platformPhrasePattern})\\s+version\\s+of\\s+(?<title>.+)$`, 'i')
  const versionOfMatch = text.match(versionOfPattern)
  if (versionOfMatch?.groups?.platform && versionOfMatch.groups.title) {
    const platform = resolveKnownPlatformPhrase(versionOfMatch.groups.platform)
    const title = cleanTitle(versionOfMatch.groups.title)
    return platform && title ? { title, platform } : null
  }

  const titleOnPattern = new RegExp(`^(?<title>.+?)\\s+(?:on|for|from)\\s+(?:the\\s+)?(?<platform>${platformPhrasePattern})(?:\\s+version)?$`, 'i')
  const titleOnMatch = text.match(titleOnPattern)
  if (titleOnMatch?.groups?.platform && titleOnMatch.groups.title) {
    const platform = resolveKnownPlatformPhrase(titleOnMatch.groups.platform)
    const title = cleanTitle(titleOnMatch.groups.title)
    return platform && title ? { title, platform } : null
  }

  const suffix = extractLaunchPlatformSuffix(text)
  if (suffix.platform && !isIncompletePlatformOnlyLaunchTitle(suffix.title, suffix.platform)) {
    return {
      title: cleanTitle(suffix.title),
      platform: suffix.platform,
    }
  }

  return null
}

export const isIncompletePlatformOnlyLaunchTitle = (title = '', platform = null) => {
  if (!platform) return false
  const key = normalizeKey(title)
  return !key || key === 'the' || key === 'a' || key === 'an' || key === 'version' || key === 'the version'
}
