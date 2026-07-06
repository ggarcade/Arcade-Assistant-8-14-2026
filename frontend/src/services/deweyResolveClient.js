/**
 * deweyResolveClient: Calls the gateway's deterministic media resolver.
 * 
 * This is called IN PARALLEL with Dewey's chat — it extracts the game
 * subject from the user's raw message using the LaunchBox index (no AI),
 * and returns local media assets.
 * 
 * This replaces the fragile searchArcadeLore-based image pipeline.
 */

import { getGatewayUrl } from './gateway'
import { buildStandardHeaders } from '../utils/identity'

const GATEWAY = getGatewayUrl()

function buildMissResolveResult(extra = {}) {
  return {
    status: 'miss',
    found: false,
    game: null,
    images: [],
    source: 'none',
    ...extra
  }
}

function buildUnavailableResolveResult(type, detail) {
  return {
    status: 'unavailable',
    found: false,
    game: null,
    images: [],
    source: 'unavailable',
    error: {
      type,
      ...(detail || {})
    }
  }
}

function normalizeResolveResult(payload) {
  const result = payload && typeof payload === 'object' ? payload : {}
  const found = Boolean(result.found)
  return {
    ...result,
    status: found ? 'ok' : 'miss',
    found,
    game: result.game || null,
    images: Array.isArray(result.images) ? result.images : [],
    videos: Array.isArray(result.videos) ? result.videos : [],
    contextMedia: Array.isArray(result.contextMedia) ? result.contextMedia : [],
    manuals: Array.isArray(result.manuals) ? result.manuals : []
  }
}

function buildResolvePayload(input) {
  if (typeof input === 'string') {
    const message = input.trim()
    return message ? { message } : null
  }

  if (!input || typeof input !== 'object') {
    return null
  }

  const message = typeof input.message === 'string' ? input.message.trim() : ''
  if (!message) return null

  const payload = { message }
  const activeTitle = typeof input.active_title === 'string' ? input.active_title.trim() : ''
  const activePlatform = typeof input.active_platform === 'string' ? input.active_platform.trim() : ''
  const activeVisualIntent = typeof input.active_visual_intent === 'string' ? input.active_visual_intent.trim() : ''
  const llmTitle = typeof input.llm_title === 'string' ? input.llm_title.trim() : ''
  const llmPlatform = typeof input.llm_platform === 'string' ? input.llm_platform.trim() : ''
  const llmMediaType = typeof input.llm_media_type === 'string' ? input.llm_media_type.trim() : ''

  if (activeTitle) payload.active_title = activeTitle
  if (activePlatform) payload.active_platform = activePlatform
  if (activeVisualIntent) payload.active_visual_intent = activeVisualIntent
  if (llmTitle) payload.llm_title = llmTitle
  if (llmPlatform) payload.llm_platform = llmPlatform
  if (llmMediaType) payload.llm_media_type = llmMediaType

  return payload
}

export async function resolveGameMedia(input) {
  const payload = buildResolvePayload(input)
  if (!payload) {
    return buildMissResolveResult()
  }

  try {
    const res = await fetch(`${GATEWAY}/api/dewey/resolve`, {
      method: 'POST',
      headers: buildStandardHeaders({
        panel: 'dewey',
        scope: 'state',
        extraHeaders: { 'content-type': 'application/json' }
      }),
      body: JSON.stringify(payload)
    })

    if (!res.ok) {
      console.warn('[Dewey Resolve] Request failed:', res.status)
      // WHY: outage must not masquerade as a miss - CODE_STANDARD Rule 1.
      return buildUnavailableResolveResult('http', {
        status: res.status,
        message: res.statusText || `HTTP ${res.status}`
      })
    }

    return normalizeResolveResult(await res.json())
  } catch (err) {
    console.warn('[Dewey Resolve] Network error:', err?.message || err)
    // WHY: outage must not masquerade as a miss - CODE_STANDARD Rule 1.
    return buildUnavailableResolveResult('network', {
      message: err?.message || String(err)
    })
  }
}
