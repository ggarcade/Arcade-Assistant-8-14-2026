const normalizeTitle = (rawText = '') => {
  return (rawText || '')
    .toString()
    .trim()
    .toLowerCase()
    .replace(/[\u2018\u2019]/g, '')
    .replace(/[^a-z0-9]+/g, ' ')
    .replace(/\s+/g, ' ')
    .trim()
}

const isArcadePlatform = (platform = '') => {
  const key = normalizeTitle(platform)
  return key.includes('arcade') || key.includes('mame')
}

const isOriginalPacManTitle = (title = '') => {
  const key = normalizeTitle(title)
    .replace(/\b(?:arcade mame|arcade|mame)\b/g, ' ')
    .replace(/\s+/g, ' ')
    .trim()
  return key === 'pac man' || key === 'pacman'
}

export const shouldPreferCanonicalPacManArcade = (title = '', platform = '', options = {}) => {
  return options.requireConfirmation !== true &&
    isOriginalPacManTitle(title) &&
    isArcadePlatform(platform)
}

export const selectCanonicalPacManArcadeCandidate = (candidates = []) => {
  const canonical = (Array.isArray(candidates) ? candidates : [])
    .filter(game => game?.id && isOriginalPacManTitle(game.title) && isArcadePlatform(game.platform))
    .sort((a, b) => {
      const aYear = Number(a?.year)
      const bYear = Number(b?.year)
      if (aYear === 1980 && bYear !== 1980) return -1
      if (bYear === 1980 && aYear !== 1980) return 1
      if (Number.isFinite(aYear) && Number.isFinite(bYear)) return aYear - bYear
      if (Number.isFinite(aYear)) return -1
      if (Number.isFinite(bYear)) return 1
      return 0
    })

  return canonical[0] || null
}
