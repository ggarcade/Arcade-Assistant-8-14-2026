/**
 * Arcade Assistant Human Index
 * Owner: ScoreKeeper Sam
 * Panel: sam
 * Layer: Frontend service/client
 * Purpose: Browser-side client for Sam/local scorekeeper routes used by the
 * ScoreKeeper panel, live-score widget, high-score views, and tournament UI.
 * Owns: Request construction, response normalization, and frontend error
 * shaping for scorekeeper reads plus preview/apply score and tournament flows.
 * Does not own: Local file writes, Supabase writes, emulator score extraction,
 * LaunchBox game launching, hardware actions, or AI transport.
 * Primary routes called: /api/local/scorekeeper/..., /api/scores/live,
 * /api/scores/mame, /api/scores/reset/:romName,
 * /api/launchbox/scores/by-game, /api/launchbox/scores/leaderboard,
 * /api/launchbox/scores/submit, /api/launchbox/resolve.
 * Gateway mediation: Browser calls must stay gateway-mediated; do not add
 * direct frontend-to-backend :8000 calls or direct Supabase calls here.
 * Safety: READ_ONLY for leaderboard/high-score/live-score fetches; STATE_WRITE
 * for score/tournament preview/apply, restore, review, and reset requests.
 * Persistent writes must remain preview/apply mediated by backend contracts.
 * Related files: frontend/src/panels/scorekeeper/ScoreKeeperPanel.jsx,
 * frontend/src/panels/scorekeeper/LiveScoreWidget.jsx,
 * frontend/src/panels/scorekeeper/CabinetHighScoresPanel.jsx,
 * gateway/routes/launchboxScores.js, backend/routers/scorekeeper.py,
 * tests/frontend/scorekeeperClient.spec.js.
 */

import { getGatewayUrl, getGatewayWsUrl } from './gateway'
import { buildStandardHeaders, resolveDeviceId } from '../utils/identity'
const GATEWAY_URL = getGatewayUrl()

const BASE = '/api/local/scorekeeper'
const commonHeaders = (panel = 'scorekeeper', scope = 'local') =>
  buildStandardHeaders({
    panel,
    scope,
    extraHeaders: { 'Content-Type': 'application/json' }
  })

const EMPTY_SCORE_VALUES = new Set(['', '--', 'n/a', 'na', 'none', 'null', 'unknown'])

function cleanScoreSubmitValue(value) {
  if (value === null || value === undefined) return null
  const text = String(value).trim()
  if (EMPTY_SCORE_VALUES.has(text.toLowerCase())) return null
  return text
}

function mameAliasFromGameId(value) {
  const text = cleanScoreSubmitValue(value)
  if (!text || !text.toLowerCase().startsWith('mame_')) return null
  const alias = text.slice(5).trim()
  return alias || null
}

export function normalizeScoreSubmitPayload(data = {}) {
  const {
    gameId,
    game_id,
    launchbox_game_id,
    gameName,
    gameTitle,
    title,
    romName,
    ...rest
  } = data || {}
  const payload = { ...rest }
  const resolvedGame = cleanScoreSubmitValue(payload.game) || cleanScoreSubmitValue(gameTitle) || cleanScoreSubmitValue(gameName) || cleanScoreSubmitValue(title)
  const rawGameId = cleanScoreSubmitValue(launchbox_game_id) || cleanScoreSubmitValue(game_id) || cleanScoreSubmitValue(gameId)
  const mameAlias = mameAliasFromGameId(rawGameId)
  const romAlias = cleanScoreSubmitValue(payload.game_rom) || cleanScoreSubmitValue(payload.rom_name) || cleanScoreSubmitValue(romName) || mameAlias

  if (resolvedGame) {
    payload.game = resolvedGame
  } else {
    delete payload.game
  }

  if (rawGameId && !mameAlias) {
    payload.game_id = rawGameId
  } else {
    delete payload.game_id
  }

  if (romAlias) {
    payload.game_rom = romAlias
    payload.rom_name = cleanScoreSubmitValue(payload.rom_name) || romAlias
  } else {
    delete payload.game_rom
    delete payload.rom_name
  }

  if (payload.score === '--') delete payload.score
  return payload
}

export async function getLeaderboard({ game = null, limit = 10 } = {}) {
  // Sam owns the local file-backed leaderboard. Keep this on the local
  // scorekeeper route instead of the LaunchBox compatibility bridge.
  const params = new URLSearchParams({ limit: String(limit) })
  if (game) params.append('game', game)

  const res = await fetch(`${GATEWAY_URL}${BASE}/leaderboard?${params.toString()}`, {
    method: 'GET',
    headers: buildStandardHeaders({
      panel: 'scorekeeper',
      scope: 'state',
      extraHeaders: { 'content-type': 'application/json' }
    })
  })

  if (res.status === 503) {
    // Friendly offline signal
    const body = await res.json().catch(() => ({ success: false, error: 'plugin_unavailable' }))
    body.cached = false
    throw body
  }
  if (!res.ok) throw await res.json().catch(() => ({ error: 'Failed to fetch leaderboard' }))

  const json = await res.json()
  // Normalize shape to { scores: [...], cached?: boolean }
  const scores = Array.isArray(json?.scores) ? json.scores : (Array.isArray(json?.leaderboard) ? json.leaderboard : [])
  return { scores, cached: !!json.cached }
}

export async function getTopScore() {
  const res = await fetch(`${BASE}/top-score`, {
    method: 'GET',
    headers: commonHeaders()
  })

  if (!res.ok) throw await res.json().catch(() => ({ error: 'Failed to fetch top score' }))
  return await res.json()
}

export async function getCurrentGameContext() {
  const res = await fetch(`${BASE}/current-game/context`, {
    method: 'GET',
    headers: commonHeaders()
  })

  if (!res.ok) throw await res.json().catch(() => ({ error: 'Failed to fetch current game context' }))
  return await res.json()
}

export async function getMameCaptureStatus({ romName } = {}) {
  const params = new URLSearchParams()
  if (romName) params.set('rom_name', romName)
  const query = params.toString()
  const res = await fetch(`${BASE}/mame/status${query ? `?${query}` : ''}`, {
    method: 'GET',
    headers: commonHeaders()
  })

  if (!res.ok) throw await res.json().catch(() => ({ error: 'Failed to fetch MAME capture status' }))
  return await res.json()
}

export async function getByGame({ gameId }) {
  const params = new URLSearchParams({ gameId })
  const res = await fetch(`${GATEWAY_URL}${BASE}/by-game?${params.toString()}`, {
    method: 'GET',
    headers: buildStandardHeaders({
      panel: 'scorekeeper',
      scope: 'state',
      extraHeaders: { 'content-type': 'application/json' }
    })
  })
  if (res.status === 503) {
    const body = await res.json().catch(() => ({ success: false, error: 'plugin_unavailable' }))
    body.cached = false
    throw body
  }
  if (!res.ok) throw await res.json().catch(() => ({ error: 'Failed to fetch scores' }))
  const json = await res.json()

  if (Array.isArray(json?.scores)) {
    return {
      gameId: json.gameId || json.game_id || gameId,
      gameTitle: json.gameTitle || json.game_title || null,
      scores: json.scores,
      cached: !!json.cached
    }
  }

  const games = Array.isArray(json?.games) ? json.games : []
  const requested = String(gameId || '').trim().toLowerCase()
  const selected = games.find((game) => {
    const candidates = [
      game?.game_id,
      game?.gameId,
      game?.game_title,
      game?.gameTitle
    ].filter(Boolean).map((value) => String(value).trim().toLowerCase())
    return candidates.includes(requested)
  }) || null
  const scores = Array.isArray(selected?.top_scores) ? selected.top_scores : []

  return {
    gameId: selected?.game_id || selected?.gameId || json.gameId || gameId,
    gameTitle: selected?.game_title || selected?.gameTitle || null,
    scores,
    cached: !!json.cached,
    sourceShape: selected ? 'games' : 'empty'
  }
}

export async function previewScoreSubmit(data) {
  const res = await fetch(`${BASE}/submit/preview`, {
    method: 'POST',
    headers: commonHeaders('scorekeeper', 'state'),
    body: JSON.stringify(normalizeScoreSubmitPayload(data))
  })

  if (!res.ok) throw await res.json().catch(() => ({ error: 'Preview failed' }))
  return await res.json()
}

export async function applyScoreSubmit(data) {
  const { deviceId = resolveDeviceId(), panel = 'scorekeeper', ...payload } = data || {}
  const headers = commonHeaders(panel, 'state')
  headers['x-device-id'] = deviceId

  const res = await fetch(`${BASE}/submit/apply`, {
    method: 'POST',
    headers,
    body: JSON.stringify(normalizeScoreSubmitPayload(payload))
  })

  if (!res.ok) throw await res.json().catch(() => ({ error: 'Submit failed' }))
  return await res.json()
}

export async function previewTournamentCreate({
  name,
  game,
  player_count,
  players,
  panel = 'scorekeeper',
  deviceId = resolveDeviceId()
}) {
  const headers = commonHeaders(panel, 'state')
  if (deviceId) headers['x-device-id'] = deviceId

  const res = await fetch(`${BASE}/tournaments/create/preview`, {
    method: 'POST',
    headers,
    body: JSON.stringify({ name, game, player_count, players })
  })

  if (!res.ok) throw await res.json().catch(() => ({ error: 'Preview failed' }))
  return await res.json()
}

export async function applyTournamentCreate({ name, game, player_count, players, deviceId = resolveDeviceId(), panel = 'scorekeeper' }) {
  const headers = commonHeaders(panel, 'state')
  headers['x-device-id'] = deviceId

  const res = await fetch(`${BASE}/tournaments/create/apply`, {
    method: 'POST',
    headers,
    body: JSON.stringify({ name, game, player_count, players })
  })

  if (!res.ok) throw await res.json().catch(() => ({ error: 'Create failed' }))
  return await res.json()
}

export async function getTournament(tournamentId) {
  const res = await fetch(`${BASE}/tournaments/${tournamentId}`, {
    method: 'GET',
    headers: commonHeaders()
  })

  if (!res.ok) throw await res.json().catch(() => ({ error: 'Tournament not found' }))
  return await res.json()
}

export async function listTournaments({ status } = {}) {
  const query = status ? `?status=${encodeURIComponent(status)}` : ''
  const res = await fetch(`${BASE}/tournaments${query}`, {
    method: 'GET',
    headers: commonHeaders()
  })
  if (!res.ok) throw await res.json().catch(() => ({ error: 'List tournaments failed' }))
  return await res.json()
}

export async function getActiveArcadeSession() {
  const res = await fetch(`${BASE}/active-arcade-session`, {
    method: 'GET',
    headers: commonHeaders()
  })
  if (!res.ok) throw await res.json().catch(() => ({ error: 'Active arcade session fetch failed' }))
  return await res.json()
}

export async function listWinnerCandidates(limit = 20) {
  const params = new URLSearchParams({ limit: String(limit) })
  const res = await fetch(`${BASE}/tournaments/winner-candidates?${params.toString()}`, {
    method: 'GET',
    headers: commonHeaders()
  })
  if (!res.ok) throw await res.json().catch(() => ({ error: 'Winner candidate fetch failed' }))
  return await res.json()
}

export async function applyWinnerCandidate(candidateId, { deviceId = resolveDeviceId(), panel = 'scorekeeper' } = {}) {
  if (!candidateId) throw new Error('candidateId is required')
  const headers = commonHeaders(panel, 'state')
  if (deviceId) headers['x-device-id'] = deviceId

  const res = await fetch(`${BASE}/tournaments/winner-candidates/${encodeURIComponent(candidateId)}/apply`, {
    method: 'POST',
    headers
  })

  if (!res.ok) throw await res.json().catch(() => ({ error: 'Winner candidate apply failed' }))
  return await res.json()
}

export async function rejectWinnerCandidate(candidateId, { reason = 'operator_rejected', deviceId = resolveDeviceId(), panel = 'scorekeeper' } = {}) {
  if (!candidateId) throw new Error('candidateId is required')
  const headers = commonHeaders(panel, 'state')
  if (deviceId) headers['x-device-id'] = deviceId

  const res = await fetch(`${BASE}/tournaments/winner-candidates/${encodeURIComponent(candidateId)}/reject`, {
    method: 'POST',
    headers,
    body: JSON.stringify({ reason })
  })

  if (!res.ok) throw await res.json().catch(() => ({ error: 'Winner candidate reject failed' }))
  return await res.json()
}

export async function archiveTournament(tournamentId, { deviceId = resolveDeviceId(), panel = 'scorekeeper' } = {}) {
  if (!tournamentId) throw new Error('tournamentId is required')
  const headers = commonHeaders(panel, 'state')
  if (deviceId) headers['x-device-id'] = deviceId

  const res = await fetch(`${BASE}/tournaments/${encodeURIComponent(tournamentId)}/archive`, {
    method: 'POST',
    headers
  })

  if (!res.ok) throw await res.json().catch(() => ({ error: 'Archive failed' }))
  return await res.json()
}

export async function submitScoreViaLaunchboxScoreProxy({ gameId, game_id, game, gameName, gameTitle, title, player, score, ...rest }) {
  const GATEWAY_URL = getGatewayUrl()
  const resolvedGameId = game_id || gameId
  const resolvedGame = game || gameTitle || gameName || title || resolvedGameId
  const payload = normalizeScoreSubmitPayload({ ...rest, game: resolvedGame, game_id: resolvedGameId, player, score })
  // Compatibility route: gateway /api/launchbox/scores/submit proxies to
  // FastAPI /api/local/scorekeeper/submit/apply. It is not a direct LaunchBox plugin write.
  const res = await fetch(`${GATEWAY_URL}/api/launchbox/scores/submit`, {
    method: 'POST',
    headers: buildStandardHeaders({
      panel: 'scorekeeper',
      scope: 'state',
      extraHeaders: { 'content-type': 'application/json' }
    }),
    body: JSON.stringify(payload)
  })
  if (!res.ok) throw await res.json().catch(() => ({ error: 'local_score_proxy_submit_failed' }))
  return await res.json()
}

// Deprecated compatibility alias. Use submitScoreViaLaunchboxScoreProxy so the
// local ScoreKeeper write path is not mistaken for direct plugin persistence.
export const submitScoreViaPlugin = submitScoreViaLaunchboxScoreProxy

export async function resolveGameByTitle(title) {
  const GATEWAY_URL = getGatewayUrl()
  const res = await fetch(`${GATEWAY_URL}/api/launchbox/resolve`, {
    method: 'POST',
    headers: buildStandardHeaders({
      panel: 'scorekeeper',
      scope: 'state',
      extraHeaders: { 'content-type': 'application/json' }
    }),
    body: JSON.stringify({ game_name: title, limit: 5 })
  })
  const body = await res.json().catch(() => ({}))
  if (!res.ok) throw (body || { error: 'resolve_failed' })
  if (Array.isArray(body)) return body
  if (body?.status === 'resolved' && body.game) return [body.game]
  if (body?.status === 'multiple_matches' && Array.isArray(body.suggestions)) return body.suggestions
  return []
}

export async function previewTournamentReport({ tournament_id, match_index, winner_player, score_text }) {
  const res = await fetch(`${BASE}/tournaments/report/preview`, {
    method: 'POST',
    headers: commonHeaders('scorekeeper', 'state'),
    body: JSON.stringify({ tournament_id, match_index, winner_player, score_text })
  })

  if (!res.ok) throw await res.json().catch(() => ({ error: 'Preview failed' }))
  return await res.json()
}

export async function applyTournamentReport({ tournament_id, match_index, winner_player, score_text, deviceId = resolveDeviceId(), panel = 'scorekeeper' }) {
  const headers = commonHeaders(panel, 'state')
  headers['x-device-id'] = deviceId

  const res = await fetch(`${BASE}/tournaments/report/apply`, {
    method: 'POST',
    headers,
    body: JSON.stringify({ tournament_id, match_index, winner_player, score_text })
  })

  if (!res.ok) throw await res.json().catch(() => ({ error: 'Report failed' }))
  return await res.json()
}

export async function undoScorekeeper({ panel = 'scorekeeper', deviceId = resolveDeviceId() } = {}) {
  const headers = commonHeaders(panel, 'state')
  if (deviceId) headers['x-device-id'] = deviceId

  const res = await fetch(`${BASE}/restore`, {
    method: 'POST',
    headers,
    body: JSON.stringify({ strategy: 'last', dry_run: false })
  })

  if (!res.ok) throw await res.json().catch(() => ({ error: 'Undo failed' }))
  return await res.json()
}

export async function restoreScorekeeper({ backupPath, dryRun = false, panel = 'scorekeeper', deviceId = resolveDeviceId() } = {}) {
  if (!backupPath) {
    throw new Error('backupPath is required for restoreScorekeeper')
  }

  const headers = commonHeaders(panel, 'state')
  if (deviceId) headers['x-device-id'] = deviceId

  const payload = { backup_path: backupPath }
  if (typeof dryRun === 'boolean') {
    payload.dry_run = dryRun
  }

  const res = await fetch(`${BASE}/restore`, {
    method: 'POST',
    headers,
    body: JSON.stringify(payload)
  })

  if (!res.ok) throw await res.json().catch(() => ({ error: 'Restore failed' }))
  return await res.json()
}

/**
 * Get top players for a specific game
 *
 * Calls the existing backend leaderboard endpoint that reads scores.jsonl,
 * filters by game name, and returns ranked players by score.
 *
 * @param {string} gameName - Game name to filter scores (exact match on "game" field in scores.jsonl)
 * @param {number} limit - Max number of top players to return (default 10)
 * @returns {Promise<{game: string, topPlayer: object|null, allScores: array}>}
 */
export async function getGameLeaderboard(gameName, limit = 10) {
  if (!gameName || typeof gameName !== 'string') {
    return { game: null, topPlayer: null, allScores: [] }
  }

  try {
    // Use existing getLeaderboard function that calls GET /api/local/scorekeeper/leaderboard?game={name}
    const result = await getLeaderboard({ game: gameName, limit })

    const scores = result?.scores || []

    return {
      game: gameName,
      topPlayer: scores.length > 0 ? scores[0] : null,
      allScores: scores
    }
  } catch (error) {
    console.error('[scorekeeperClient] Failed to fetch game leaderboard:', error)
    // Return empty result on error instead of throwing
    return { game: gameName, topPlayer: null, allScores: [] }
  }
}

/**
 * Get MAME high scores from the Lua plugin
 * 
 * Reads from mame_scores.json (written by arcade_assistant Lua plugin).
 * This is the real-time data that ScoreKeeper Sam uses for AI awareness.
 * 
 * @returns {Promise<{games: object, leaderboard: array, total_games: number, total_scores: number}>}
 */
export async function getMameScores() {
  try {
    const res = await fetch(`${GATEWAY_URL}/api/scores/mame`, {
      method: 'GET',
      headers: buildStandardHeaders({
        panel: 'scorekeeper',
        scope: 'state',
        extraHeaders: { 'content-type': 'application/json' }
      })
    })

    if (!res.ok) {
      throw await res.json().catch(() => ({ error: 'Failed to fetch MAME scores' }))
    }

    return await res.json()
  } catch (error) {
    console.error('[scorekeeperClient] getMameScores failed:', error)
    return { games: {}, leaderboard: [], total_games: 0, total_scores: 0 }
  }
}

/**
 * Reset a MAME game's high score
 * 
 * Archives current .hi file, deletes it, and clears AI state.
 * 
 * @param {string} romName - MAME ROM name (e.g., 'galaga')
 * @returns {Promise<{game: string, backup_created: boolean, file_deleted: boolean, message: string}>}
 */
export async function resetMameScore(romName) {
  const res = await fetch(`${GATEWAY_URL}/api/scores/reset/${romName}`, {
    method: 'DELETE',
    headers: buildStandardHeaders({
      panel: 'scorekeeper',
      scope: 'state',
      extraHeaders: { 'content-type': 'application/json' }
    })
  })

  if (!res.ok) {
    throw await res.json().catch(() => ({ error: 'Reset failed' }))
  }

  return await res.json()
}


export async function getLiveScore() {
  const res = await fetch(`${GATEWAY_URL}/api/scores/live`, {
    method: 'GET',
    headers: buildStandardHeaders({
      panel: 'scorekeeper',
      scope: 'state',
      extraHeaders: { 'content-type': 'application/json' }
    })
  })

  if (!res.ok) throw await res.json().catch(() => ({ error: 'Live score fetch failed' }))
  return await res.json()
}

export async function getScoreTrackingCoverage() {
  const res = await fetch(`${BASE}/coverage`, {
    method: 'GET',
    headers: commonHeaders()
  })
  if (!res.ok) throw await res.json().catch(() => ({ error: 'Coverage fetch failed' }))
  return await res.json()
}

export async function getScoreReviewQueue(limit = 25) {
  const params = new URLSearchParams({ limit: String(limit) })
  const res = await fetch(`${BASE}/attempts/review-queue?${params.toString()}`, {
    method: 'GET',
    headers: commonHeaders()
  })
  if (!res.ok) throw await res.json().catch(() => ({ error: 'Review queue fetch failed' }))
  return await res.json()
}

export async function reviewScoreAttempt(attemptId, payload) {
  const res = await fetch(`${BASE}/attempts/${attemptId}/review`, {
    method: 'POST',
    headers: commonHeaders('scorekeeper', 'state'),
    body: JSON.stringify(payload)
  })
  if (!res.ok) throw await res.json().catch(() => ({ error: 'Review action failed' }))
  return await res.json()
}
