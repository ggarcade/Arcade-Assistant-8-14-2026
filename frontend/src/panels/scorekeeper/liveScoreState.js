export function buildLiveScoreState(live) {
  const score = Number(live?.score)

  if (live?.status === 'live' && Number.isFinite(score) && score > 0) {
    return {
      blockTopScoreFallback: true,
      data: {
        kind: 'live',
        score,
        player: live?.player ?? null,
        rom: live?.rom || live?.game || 'MAME',
        timestamp: live?.timestamp || null,
        source: live?.source || 'mame_live_score'
      }
    }
  }

  if (live?.status === 'stale' && Number.isFinite(score) && score > 0) {
    return {
      blockTopScoreFallback: true,
      data: {
        kind: 'stale-live',
        score: null,
        player: null,
        rom: live?.rom || live?.game || 'MAME',
        timestamp: live?.timestamp || null,
        source: live?.source || 'mame_live_score'
      }
    }
  }

  return {
    blockTopScoreFallback: false,
    data: null
  }
}
