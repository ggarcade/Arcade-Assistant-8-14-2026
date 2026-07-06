const cleanTitle = (game = {}, result = {}) => {
  return game?.title || result?.game_title || result?.gameTitle || 'that game'
}

const cleanPlatform = (game = {}, result = {}) => {
  return game?.platform || result?.platform || ''
}

export const buildLaunchStartMessage = (game = {}, profileName = 'Guest') => {
  const title = cleanTitle(game)
  const platform = cleanPlatform(game)
  const platformText = platform ? ` from ${platform}` : ''
  return `Launching ${title}${platformText} for ${profileName || 'Guest'}...`
}

export const buildPlayerLaunchSuccess = (game = {}, result = {}) => {
  const title = cleanTitle(game, result)
  const methodUsed = String(result?.method_used || result?.method || '').trim().toLowerCase()
  const softConfirmed = methodUsed === 'direct_handoff' || methodUsed.includes('unconfirmed')

  if (softConfirmed) {
    return {
      message: `\u2705 ${title} launch command sent. If it is still loading, give it a few seconds.`,
      toast: 'Launch command sent',
    }
  }

  return {
    message: `\u2705 ${title} launched.`,
    toast: 'Game launched',
  }
}
