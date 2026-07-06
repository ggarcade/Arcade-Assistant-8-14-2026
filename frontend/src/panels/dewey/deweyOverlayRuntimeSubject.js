export const DEWEY_OVERLAY_RUNTIME_STATE_ENDPOINT = '/api/local/runtime/state'
export const DEWEY_RUNTIME_FRESHNESS_MS = 24 * 60 * 60 * 1000

/*
 * RUNTIME-1 R2: R1's stop-clear is the primary hygiene; this freshness gate is
 * the crash/orphan backstop for stale runtime_state.json files.
 */

export async function fetchOverlayRuntimeState(fetchImpl, headers = {}) {
  if (typeof fetchImpl !== 'function') {
    throw new Error('Dewey overlay runtime state fetch is unavailable')
  }

  const response = await fetchImpl(DEWEY_OVERLAY_RUNTIME_STATE_ENDPOINT, { headers })
  if (!response.ok) {
    throw new Error(`Dewey runtime state fetch failed: ${response.status}`)
  }
  return response.json()
}

function hasFreshRuntimeStateTimestamp(lastUpdated, nowMs = Date.now()) {
  const updatedMs = Date.parse(String(lastUpdated || ''))
  if (!Number.isFinite(updatedMs)) return false

  // WHY(RUNTIME-1 R2): marathon sessions are real and elapsed time is not updated mid-game,
  // so the gate is deliberately generous - it exists to kill orphaned/stale state (the April
  // "Magical Beat" file lied for two months), not to time out long play sessions
  // (freshness precedent: scorekeeper FRESHNESS_SECONDS).
  return nowMs - updatedMs <= DEWEY_RUNTIME_FRESHNESS_MS
}

export function runtimeStateToOverlaySubject(state = {}, nowMs = Date.now()) {
  if (state?.mode !== 'in_game') return null

  const title = String(state?.game_title || '').trim()
  if (!title) return null
  if (!hasFreshRuntimeStateTimestamp(state?.last_updated, nowMs)) return null

  return {
    title,
    platform: String(state?.system_id || '').trim(),
    visual_intent: ''
  }
}

export async function seedOverlaySubjectFromRuntimeState({
  loadRuntimeState,
  rememberActiveSubject,
  logger = console
} = {}) {
  if (typeof loadRuntimeState !== 'function' || typeof rememberActiveSubject !== 'function') {
    return null
  }

  try {
    const state = await loadRuntimeState()
    const subject = runtimeStateToOverlaySubject(state)
    if (!subject) return null

    // WHY(DEWEY-9 R2): pressing the summon key mid-game should open Dewey with the cabinet's real runtime subject.
    return rememberActiveSubject(subject) || subject
  } catch (error) {
    logger?.warn?.('[Dewey] Runtime state subject seed failed:', error)
    return null
  }
}
