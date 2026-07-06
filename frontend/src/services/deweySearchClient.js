/**
 * deweySearchClient: Calls Dewey's gateway search endpoint for verified
 * local arcade galleries and grounded Wright search fallbacks.
 */

import { getGatewayUrl } from './gateway'
import { buildStandardHeaders } from '../utils/identity'
const GATEWAY = getGatewayUrl()
const VERIFIED_ARCADE_GALLERY_REASON = 'arcade_media_gallery'

function cleanSearchText(value) {
  return String(value || '').trim()
}

export function isVerifiedLocalArcadeGalleryResult(result = {}) {
  const diagnostic = result && typeof result === 'object' ? result.diagnostic : null
  const items = Array.isArray(result?.items) ? result.items : []
  const status = cleanSearchText(result?.status)

  return Boolean(
    items.length > 0 &&
    status !== 'unavailable' &&
    diagnostic?.persona === 'dewey' &&
    diagnostic?.reason === VERIFIED_ARCADE_GALLERY_REASON
  )
}

export function buildVerifiedGalleryMediaEvidence(result = {}) {
  if (!isVerifiedLocalArcadeGalleryResult(result)) return null

  const items = Array.isArray(result.items) ? result.items : []
  const primary = items[0] || {}
  const title = cleanSearchText(
    result.resolvedTitle ||
    primary.gameTitle ||
    primary.canonicalTitle ||
    primary.baseTitle ||
    primary.title
  )
  if (!title) return null

  const platform = cleanSearchText(primary.platform || 'Arcade')
  const primaryMediaType = cleanSearchText(
    primary.mediaTypeDisplayed ||
    primary.mediaFolder ||
    primary.folder ||
    primary.genre
  )
  const galleryInventory = items
    .map(item => ({
      title: cleanSearchText(item.gameTitle || item.canonicalTitle || item.baseTitle || item.title || title),
      kind: cleanSearchText(item.kind || (item.videoUrl ? 'video' : 'image')),
      media_type: cleanSearchText(item.mediaTypeDisplayed || item.mediaFolder || item.folder || item.genre),
      folder: cleanSearchText(item.folder || item.mediaFolder),
      source: cleanSearchText(item.sourceType || item.source),
      local: item.isLocalArtwork !== false
    }))
    .filter(item => item.title || item.media_type || item.folder)

  return {
    found: true,
    status: result.status || 'ok',
    source: VERIFIED_ARCADE_GALLERY_REASON,
    source_tree: 'local',
    media_only_archive_match: false,
    playable_metadata: true,
    game: {
      title,
      platform,
      year: cleanSearchText(primary.year),
      developer: cleanSearchText(primary.developer),
      publisher: cleanSearchText(primary.publisher)
    },
    requested_media_type: primaryMediaType,
    requested_media_found: true,
    local_alternate_used: false,
    primary_media: {
      kind: cleanSearchText(primary.kind || (primary.videoUrl ? 'video' : 'image')),
      type: primaryMediaType,
      folder: cleanSearchText(primary.folder || primary.mediaFolder),
      source: cleanSearchText(primary.sourceType || primary.source || 'local'),
      source_tree: 'local',
      platform
    },
    gallery_inventory: galleryInventory
  }
}

function buildUnavailableSearchResult(type, detail) {
  return {
    status: 'unavailable',
    items: [],
    error: {
      type,
      ...(detail || {})
    }
  }
}

function normalizeSearchResult(payload) {
  const result = payload && typeof payload === 'object' ? payload : {}
  const items = Array.isArray(result.items) ? result.items : []
  const explicitStatus = cleanSearchText(result.status)
  return {
    ...result,
    status: explicitStatus || (items.length > 0 ? 'ok' : 'miss'),
    items
  }
}

function normalizeRelatedTitleScanResult(payload) {
  const result = payload && typeof payload === 'object' ? payload : {}
  const relatedTitles = Array.isArray(result.relatedTitles)
    ? result.relatedTitles.map(cleanSearchText).filter(Boolean).slice(0, 2)
    : []
  const explicitStatus = cleanSearchText(result.status)
  return {
    ...result,
    status: explicitStatus || (relatedTitles.length > 0 ? 'ok' : 'miss'),
    items: Array.isArray(result.items) ? result.items : [],
    relatedTitles
  }
}

async function searchDeweyGateway(query, options = {}) {
  if (!query || typeof query !== 'string' || query.trim().length === 0) {
    return { status: 'miss', items: [], source: 'empty_query' }
  }

  try {
    const body = { query: query.trim() }
    const route = cleanSearchText(options.route)
    if (route) body.route = route

    const res = await fetch(`${GATEWAY}/api/local/dewey/search`, {
      method: 'POST',
      headers: buildStandardHeaders({
        panel: 'dewey',
        scope: 'state',
        extraHeaders: { 'content-type': 'application/json' }
      }),
      body: JSON.stringify(body)
    })

    if (!res.ok) {
      console.warn('[Dewey Search] Request failed:', res.status)
      // WHY: outage must not masquerade as a miss - CODE_STANDARD Rule 1.
      return buildUnavailableSearchResult('http', {
        status: res.status,
        message: res.statusText || `HTTP ${res.status}`
      })
    }

    return normalizeSearchResult(await res.json())
  } catch (err) {
    console.warn('[Dewey Search] Network error:', err?.message || err)
    // WHY: outage must not masquerade as a miss - CODE_STANDARD Rule 1.
    return buildUnavailableSearchResult('network', {
      message: err?.message || String(err)
    })
  }
}

export async function searchArcadeLore(query) {
  return searchDeweyGateway(query)
}

export async function searchWrightGrounded(query) {
  return searchDeweyGateway(query, { route: 'wright' })
}

export async function scanForRelatedArcadeTitles(text, excludeTitle = '', limit = 2) {
  const cleanedText = cleanSearchText(text)
  if (!cleanedText) {
    return { status: 'miss', items: [], relatedTitles: [], source: 'empty_text' }
  }

  try {
    const res = await fetch(`${GATEWAY}/api/local/dewey/search`, {
      method: 'POST',
      headers: buildStandardHeaders({
        panel: 'dewey',
        scope: 'state',
        extraHeaders: { 'content-type': 'application/json' }
      }),
      body: JSON.stringify({
        mode: 'related_arcade_titles',
        text: cleanedText,
        excludeTitle: cleanSearchText(excludeTitle),
        limit
      })
    })

    if (!res.ok) {
      console.warn('[Dewey Search] Related title scan failed:', res.status)
      // WHY: related cards are optional, but an outage still must be visible in logs.
      return {
        ...buildUnavailableSearchResult('http', {
          status: res.status,
          message: res.statusText || `HTTP ${res.status}`
        }),
        relatedTitles: []
      }
    }

    return normalizeRelatedTitleScanResult(await res.json())
  } catch (err) {
    console.warn('[Dewey Search] Related title scan network error:', err?.message || err)
    // WHY: related cards are optional, but network failure must not look like a clean miss.
    return {
      ...buildUnavailableSearchResult('network', {
        message: err?.message || String(err)
      }),
      relatedTitles: []
    }
  }
}
