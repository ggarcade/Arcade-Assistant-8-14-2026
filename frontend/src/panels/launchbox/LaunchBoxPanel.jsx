/**
 * Owner: LaunchBox LoRa / lora
 * Purpose: Canonical LaunchBox game library, filtering, chat, voice, and launch panel.
 * Owns: Game browsing UI, Play button launches, LoRa chat drawer, voice transcript handling,
 * and chat/voice launch-intent interception that routes through the existing resolve -> launch flow.
 * Does not own: Emulator portability, backend launch adapters, plugin implementation,
 * LaunchBox XML edits, external hard-drive configuration, controller mapping, LED hardware, or scoring.
 * Play button route: POST /api/launchbox/launch/{game_id} via gateway/routes/launchboxProxy.js
 * Chat route: POST /api/local/lora/chat for text-only AI conversation.
 * Resolve route: POST /api/launchbox/resolve before PROCESS_LAUNCH requests.
 * Safety: READ_ONLY for browsing/resolve, AI_CALL for LoRa chat, PROCESS_LAUNCH for actual launches.
 * Related files: backend/routers/launchbox.py, backend/routers/lora.py,
 * backend/services/launcher.py, gateway/routes/launchboxProxy.js.
 */

import React, { useCallback, useEffect, useRef, useState, useMemo, memo } from 'react'
import { PanelShell, DiffPreview } from '../_kit'
import { getMicButtonState } from '../_kit/EngineeringBaySidebar'
import { API_ENDPOINTS } from '../../constants/a_drive_paths'
import { getTtsDiagnostics, speakAsLora, stopSpeaking } from '../../services/ttsClient'
import './launchbox.css'
import { useProfileContext } from '../../context/ProfileContext'
import { useBlinkyGameSelection } from '../../hooks/useBlinkyGameSelection'
import useVoiceRecording from './hooks/useVoiceRecording'
import useLaunchLock from './hooks/useLaunchLock'
import usePluginHealth from './hooks/usePluginHealth'
import useShaderPreview from './hooks/useShaderPreview'
import { resolvePendingLaunchAffirmation } from './launchSelectionIntent'
import { buildLaunchStartMessage, buildPlayerLaunchSuccess } from './launchResultMessaging'
import { selectCanonicalPacManArcadeCandidate, shouldPreferCanonicalPacManArcade } from './pacManArcadeIntent'
import {
  extractLaunchPlatformSuffix,
  isIncompletePlatformOnlyLaunchTitle,
  parseVersionedLaunchIntent,
} from './launchVersionIntent'
import {
  buildBigBoxLaunchFailureToast,
  buildBigBoxLaunchResponseToast,
  buildBigBoxLaunchStartToast,
} from './bigBoxLaunchFeedback'

// Inline useDebounce hook since it's not available in the hooks folder
function useDebounce(value, delay) {
  const [debouncedValue, setDebouncedValue] = useState(value)
  useEffect(() => {
    const timer = setTimeout(() => setDebouncedValue(value), delay)
    return () => clearTimeout(timer)
  }, [value, delay])
  return debouncedValue
}

const DEVICE_ID_STORAGE_KEY = 'launchbox:device-id'
const LOCAL_LAUNCHBOX_API = '/api/launchbox'
const LORA_EXCLUDE_SPECIALIZED_PARAM = 'exclude_lora_specialized=1'
const PROFILE_STORAGE_KEY = 'launchbox:active-profile'
const RETROARCH_ALLOWED_STORAGE_KEY = 'launchbox:allow-retroarch'
const CHAT_ENDPOINT = '/api/launchbox/chat'
const LORA_VOICE_WARNING_SUPPRESS_MS = 15000
const DEFAULT_LORA_GREETING = 'Hey! I\'m LoRa, your LaunchBox assistant. Ask me anything about your games!'
const LORA_GENERIC_ERROR = 'Sorry, LoRa could not finish that request right now. Please try again in a moment.'
// Library reads should be cache-fast; ten seconds catches a hung gateway without punishing a slow disk.
const LORA_LIBRARY_TIMEOUT_MS = 10000
const LORA_STARTUP_COUNTDOWN_SECONDS = 30
const LORA_STARTUP_RETRY_MS = 2500
const LORA_LIBRARY_PAGE_CACHE_STORAGE_KEY = 'launchbox:lora:library-page-cache:v1'
const LORA_LIBRARY_PAGE_CACHE_MAX_ENTRIES = 8
// LoRa should act on strong spoken title recovery instead of narrating fuzzy-match internals.
const LORA_AUTO_LAUNCH_CONFIDENCE_FLOOR = 0.81
const DEFAULT_LIBRARY_FILTERS = Object.freeze({
  platform: 'All',
  genre: 'All',
  year: 'All',
  sortBy: 'title',
  sortOrder: 'asc',
  searchQuery: '',
})
// Launches can wait on external emulator handoff, so they get a longer but still bounded window.
const LORA_LAUNCH_TIMEOUT_MS = 15000
// Ensure API calls hit the gateway when running under Vite (5173)
const GATEWAY = (typeof window !== 'undefined' && window.location && window.location.port === '5173')
  ? 'http://localhost:8787'
  : ''

// WHY(LORA-12 R1): R0 narrowed dead TTS to runtime/proxy/playback states; the user needs the actionable class, not a generic shrug.
const buildLoraVoiceFailureCopy = (err, diagnostics = null) => {
  const code = String(err?.code || diagnostics?.lastOutcome?.code || '').toUpperCase()
  const message = String(err?.message || diagnostics?.lastOutcome?.message || '').toLowerCase()

  if (message.includes('browser speech fallback unavailable') || message.includes('browser speech fallback failed')) {
    return {
      assistant: 'LoRa voice could not play audio. The TTS provider failed and the browser voice fallback is unavailable, but launch/chat can continue.',
      toast: 'LoRa voice playback failed.'
    }
  }
  if (code === 'TTS_CIRCUIT_OPEN') {
    return {
      assistant: 'LoRa voice is temporarily paused because recent TTS attempts failed. Chat and launches can continue while the voice service cools down.',
      toast: 'LoRa voice is cooling down.'
    }
  }
  if (code === 'NOT_CONFIGURED' || code === 'TTS_NOT_CONFIGURED') {
    return {
      assistant: 'LoRa voice is not configured on the TTS service. Ask an operator to check the voice proxy; launch/chat can continue.',
      toast: 'LoRa voice is not configured.'
    }
  }
  if (code === 'TTS_QUOTA_EXCEEDED') {
    return {
      assistant: 'LoRa voice hit a TTS quota or rate limit. Chat and launches can continue while an operator checks the voice account.',
      toast: 'LoRa voice quota reached.'
    }
  }
  if (code === 'TTS_PROVIDER_ERROR') {
    return {
      assistant: 'LoRa voice provider failed before audio was ready. Chat and launches can continue while an operator checks the TTS proxy/provider.',
      toast: 'LoRa voice provider failed.'
    }
  }
  if (code === 'TTS_PLAYBACK_FAILED') {
    return {
      assistant: 'LoRa received TTS audio but could not play it. Check the cabinet audio output; chat and launches can continue.',
      toast: 'LoRa voice playback failed.'
    }
  }
  if (code === 'TTS_REQUEST_FAILED') {
    return {
      assistant: 'LoRa could not reach the TTS service. Chat and launches can continue while an operator checks the gateway voice route.',
      toast: 'LoRa voice service unreachable.'
    }
  }
  return {
    assistant: 'LoRa voice is unavailable, but launch/chat can continue. Ask an operator to check TTS diagnostics.',
    toast: 'LoRa voice is unavailable.'
  }
}

// LoRa's persona is the single source of truth for her display name, accent
// color, and voice profile, mirroring the *_PERSONA objects the other panels
// define. The accent matches launchbox.css (--nm-primary, an orchid/magenta),
// and voice playback runs through speakAsLora() in ttsClient.
const LORA_PERSONA = {
  id: 'lora',
  name: 'LaunchBox LoRa',
  agentName: 'LoRa',
  icon: '🎮',
  accentColor: '#ea88ff',
  accentGlow: 'rgba(234, 136, 255, 0.35)',
  voiceProfile: 'lora',
}

// LoRa's permanent-write action verbs — the client mirror of the backend
// constitution's WRITE_ACTIONS (lora_constitution.py). The BACKEND
// reject_voice_write guards in launchbox.py remain the authoritative boundary;
// this set lets the UI block a voice-mode write immediately with a clear message.
const LORA_WRITABLE_ACTIONS = new Set(['apply', 'revert', 'delete', 'remove', 'autofix', 'redetect', 'refresh'])

// Raw backend errors stay in console.*; UI and TTS get the safe generic LoRa line.
const sanitizeUiErrorMessage = () => LORA_GENERIC_ERROR

const getWarmupElapsedSeconds = (warmup) => {
  if (!warmup) return 0
  const baseElapsed = Number.isFinite(Number(warmup.elapsedSeconds)) ? Number(warmup.elapsedSeconds) : 0
  const checkedAt = Number.isFinite(Number(warmup.checkedAt)) ? Number(warmup.checkedAt) : Date.now()
  const localDelta = Math.max(0, Math.floor((Date.now() - checkedAt) / 1000))
  return Math.max(0, Math.round(baseElapsed + localDelta))
}

const getWarmupCountdownSeconds = (warmup) => {
  return Math.max(0, LORA_STARTUP_COUNTDOWN_SECONDS - getWarmupElapsedSeconds(warmup))
}

const makeLocalWarmupState = (previousWarmup = null, status = 'starting') => {
  const localStartedAt = previousWarmup?.localStartedAt || Date.now()
  const elapsedSeconds = Math.max(0, Math.floor((Date.now() - localStartedAt) / 1000))
  return {
    status,
    reachable: false,
    elapsedSeconds,
    checkedAt: Date.now(),
    localStartedAt,
    source: 'local'
  }
}

const normalizeWarmupHealth = (payload, previousWarmup = null) => {
  if (!payload || typeof payload !== 'object') return null
  const backend = payload.backend && typeof payload.backend === 'object' ? payload.backend : {}
  const rawStatus = String(backend.status || payload.status || '').trim().toLowerCase()
  const backendReady = backend.ready === true || payload.ready === true
  const startupError = backend.startup_error || backend.startupError || payload.startup_error || (rawStatus === 'error' ? payload.error : null)
  const isStartupError = rawStatus === 'error' || Boolean(startupError)
  const isWarming =
    payload.warming_up === true ||
    backend.ready === false ||
    (!backendReady && ['starting', 'warming_up', 'unreachable', 'initializing'].includes(rawStatus))

  if (!isWarming && !isStartupError) return null

  const elapsedSeconds = Number.isFinite(Number(backend.elapsed_seconds))
    ? Number(backend.elapsed_seconds)
    : getWarmupElapsedSeconds(previousWarmup)

  return {
    status: rawStatus || (isStartupError ? 'error' : 'warming_up'),
    reachable: backend.reachable === true,
    startupError: startupError ? String(startupError) : null,
    elapsedSeconds,
    checkedAt: Date.now(),
    localStartedAt: previousWarmup?.localStartedAt || Date.now(),
    source: 'health'
  }
}

const parseJsonParam = (rawValue) => {
  if (!rawValue) return null
  try {
    return JSON.parse(rawValue)
  } catch (error) {
    console.warn('[LaunchBox] Handoff JSON parameter was invalid:', error.message)
    return null
  }
}

const normalizeLoraHandoff = (raw = {}) => {
  if (!raw || typeof raw !== 'object') return null
  const nested = raw.handoff && typeof raw.handoff === 'object' ? raw.handoff : {}
  const activeSubject = raw.active_subject && typeof raw.active_subject === 'object'
    ? raw.active_subject
    : (nested.active_subject && typeof nested.active_subject === 'object' ? nested.active_subject : {})
  const title = String(raw.title || nested.title || activeSubject.title || '').trim()
  const platform = String(raw.platform || nested.platform || activeSubject.platform || '').trim()
  const topic = String(raw.topic || nested.topic || raw.summary || nested.summary || title || '').trim()
  const summary = String(raw.summary || nested.summary || topic || '').trim()

  if (!title && !topic && !summary) return null
  return {
    source: raw.source || nested.source || raw.from || nested.from || 'dewey',
    title,
    platform,
    topic,
    summary,
    active_subject: activeSubject && Object.keys(activeSubject).length > 0 ? activeSubject : (title ? { title, platform } : null),
    libraryEntry: raw.libraryEntry || nested.libraryEntry || null
  }
}

const buildHandoffKey = (handoff) => {
  if (!handoff) return ''
  return [
    handoff.source || '',
    handoff.title || '',
    handoff.platform || '',
    handoff.topic || handoff.summary || ''
  ].join('|').toLowerCase()
}

const buildHandoffGreeting = (handoff) => {
  const entry = handoff?.libraryEntry
  const title = handoff?.title || handoff?.topic || 'that Dewey topic'
  if (entry?.id) {
    const platform = entry.platform ? ` on ${entry.platform}` : ''
    const year = entry.year ? ` (${entry.year})` : ''
    return `Dewey handed me ${title}. I found ${entry.title || title}${year}${platform} in LaunchBox. I can launch it, show nearby versions, or help you browse from here.`
  }
  return `Dewey handed me ${title}. I will check the LaunchBox library from here. What would you like to play?`
}

const findBestHandoffLibraryEntry = (games = [], handoff = {}) => {
  const titleNorm = normalizeTitleForMatch(handoff.title)
  const platformNorm = normalizeTitleForMatch(handoff.platform)
  return games.find(game =>
    normalizeTitleForMatch(game?.title) === titleNorm &&
    (!platformNorm || normalizeTitleForMatch(game?.platform) === platformNorm)
  ) ||
    games.find(game => normalizeTitleForMatch(game?.title) === titleNorm) ||
    games[0] ||
    null
}

const lookupHandoffLibraryEntry = async (handoff, deviceId) => {
  if (!handoff?.title) return handoff
  const params = new URLSearchParams({
    search: handoff.title,
    limit: '10',
    exclude_lora_specialized: '1'
  })
  if (handoff.platform) params.set('platform', handoff.platform)

  const lookupController = new AbortController()
  let lookupTimedOut = false
  const lookupTimeoutId = setTimeout(() => {
    lookupTimedOut = true
    lookupController.abort()
  }, LORA_LIBRARY_TIMEOUT_MS)
  let response
  try {
    response = await fetch(`${GATEWAY}${LOCAL_LAUNCHBOX_API}/games?${params.toString()}`, {
      headers: {
        'x-panel': 'launchbox',
        'x-device-id': deviceId
      },
      signal: lookupController.signal
    })
  } catch (error) {
    if (lookupTimedOut) {
      console.warn('[LaunchBox] Handoff library lookup timed out:', error)
    }
    throw error
  } finally {
    clearTimeout(lookupTimeoutId)
  }
  if (!response.ok) throw new Error(`LaunchBox library lookup failed: ${response.status}`)
  const payload = await response.json().catch(() => null)
  let games = Array.isArray(payload) ? payload : (Array.isArray(payload?.games) ? payload.games : [])
  if (games.length === 0 && handoff.platform) {
    params.delete('platform')
    const retryController = new AbortController()
    let retryTimedOut = false
    const retryTimeoutId = setTimeout(() => {
      retryTimedOut = true
      retryController.abort()
    }, LORA_LIBRARY_TIMEOUT_MS)
    let retry
    try {
      retry = await fetch(`${GATEWAY}${LOCAL_LAUNCHBOX_API}/games?${params.toString()}`, {
        headers: {
          'x-panel': 'launchbox',
          'x-device-id': deviceId
        },
        signal: retryController.signal
      })
    } catch (error) {
      if (retryTimedOut) {
        console.warn('[LaunchBox] Handoff library retry timed out:', error)
      }
      throw error
    } finally {
      clearTimeout(retryTimeoutId)
    }
    if (retry.ok) {
      const retryPayload = await retry.json().catch(() => null)
      games = Array.isArray(retryPayload) ? retryPayload : (Array.isArray(retryPayload?.games) ? retryPayload.games : [])
    }
  }
  return {
    ...handoff,
    libraryEntry: findBestHandoffLibraryEntry(games, handoff),
    libraryEntryFound: games.length > 0
  }
}

function isLoRaExcludedPlatform(platformName) {
  const normalized = (platformName || '').trim().toLowerCase()
  if (!normalized) return false
  return normalized === 'american laser games'
    || normalized === 'daphne'
    || normalized === 'teknoparrot arcade'
    || normalized === 'taito type x'
    || normalized.includes('gun games')
}

const formatProfileLabel = (profile) => {
  if (!profile) return 'Guest'
  return profile.charAt(0).toUpperCase() + profile.slice(1)
}

const normalizeTitleForMatch = (str) => {
  return (str || '')
    .toString()
    .trim()
    .toLowerCase()
    .replace(/[\u2018\u2019]/g, '')
    .replace(/[^a-z0-9]+/g, ' ')
    .replace(/\s+/g, ' ')
    .trim()
}

const MS_PAC_MAN_ALIAS_KEYS = new Set([
  'ms pac man',
  'ms pacman',
  'miss pac man',
  'miss pacman',
  'miz pac man',
  'miz pacman',
  'mrs pac man',
  'mrs pacman',
])

const isMsPacManAliasKey = (rawText = '') => {
  return MS_PAC_MAN_ALIAS_KEYS.has(normalizeTitleForMatch(rawText))
}

const normalizePacManTitleAliases = (rawText = '') => {
  return (rawText || '')
    .toString()
    .replace(/\b(?:ms|miss|miz|mrs)\.?\s*pac[-\s]*man\b/gi, 'Ms. Pac-Man')
    .replace(/\b(?:ms|miss|miz|mrs)\.?\s*pacman\b/gi, 'Ms. Pac-Man')
}

const hasLaunchContextForSpokenMameAlias = (rawText = '') => {
  const normalized = normalizeTitleForMatch(normalizePacManTitleAliases(rawText))
  if (!normalized) return false

  return /\b(?:play|launch|start|open|run|load)\b/.test(normalized) ||
    /\b(?:pac\s+man|pacman|ms\s+pac\s+man|jr\s+pac\s+man|super\s+pac\s+man|pac\s+man\s+plus|pac\s+mania|pacmania)\b/.test(normalized) ||
    /\barcade\b/.test(normalized)
}

const normalizeSpokenLaunchText = (rawText = '') => {
  let text = (rawText || '')
    .toString()
    .trim()
  if (!text) return ''

  text = text
    .replace(/^(?:(?:uh|um|erm|er|ah|hmm|okay|ok)[, ]+)+/i, '')
    .trim()

  text = normalizePacManTitleAliases(text)

  if (hasLaunchContextForSpokenMameAlias(text)) {
    text = text.replace(/\b(?:maim|main|mane)\b/gi, 'mame')
  }

  return text.replace(/\s+/g, ' ').trim()
}

const parseLaunchIntent = (rawText) => {
  const text = (rawText || '').toString().trim()
  if (!text) return null

  const versionedIntent = parseVersionedLaunchIntent(text)
  if (versionedIntent) return versionedIntent

  const match = text.match(/^(?:hey\s+lora[, ]*\s*)?(?:please\s+)?(?:(?:can|could|would)\s+you\s+)?(?:launch|play|start|open|run|lawrence|lorence|laurence)\s+(.+?)\s*[\?!.]*$/i)
  if (!match) return null

  const commandWord = (match[0].match(/^(?:hey\s+lora[, ]*\s*)?(?:please\s+)?(?:(?:can|could|would)\s+you\s+)?(\w+)/i)?.[1] || '').toLowerCase()
  let title = (match[1] || '')
    .replace(/^(?:the\s+)?game\s+/i, '')
    .replace(/\s+(?:please|for me|again|right now|now)$/i, '')
    .trim()

  title = title.replace(/^["']+|["']+$/g, '').trim()
  const platformHint = extractLaunchPlatformSuffix(title)
  title = platformHint.title
  if (isIncompletePlatformOnlyLaunchTitle(title, platformHint.platform)) {
    return null
  }
  if (['lawrence', 'lorence', 'laurence'].includes(commandWord) && !platformHint.platform) {
    return null
  }
  const normalized = normalizeTitleForMatch(title)
  const genericRequests = new Set([
    'a game',
    'any game',
    'some game',
    'something',
    'anything',
    'a random game',
    'random game',
    'games',
    'the game',
    'this game',
    'that game',
    'it',
  ])

  if (!normalized || genericRequests.has(normalized) || normalized.length < 2) {
    return null
  }

  return { title, platform: platformHint.platform }
}

const isLibraryDiscoveryQuestion = (rawText) => {
  const normalized = normalizeTitleForMatch(rawText)
  if (!normalized) return false

  return /\b(?:what|which|show|list|recommend|suggest|available|have|should|kids|children|family|two player|2 player|co op|multiplayer|tell|about|history|story)\b/.test(normalized)
}

const isSafeBareResolveTitle = (rawTitle) => {
  const normalized = normalizeTitleForMatch(rawTitle)
  if (!normalized || normalized.length < 2) return false
  if (normalized.length > 48 || normalized.split(' ').length > 6) return false
  if (/\b(?:game|games|something|anything|random|recommendation|recommendations|version|versions)\b/.test(normalized)) return false
  return true
}

const KNOWN_BARE_TITLE_RESOLVE_KEYS = new Set([
  'pac man',
  'pacman',
  'ms pac man',
  'ms pacman',
  'miss pac man',
  'miss pacman',
  'miz pac man',
  'miz pacman',
  'mrs pac man',
  'mrs pacman',
  'jr pac man',
  'junior pac man',
  'super pac man',
  'pac man plus',
  'pac mania',
  'pacmania',
])

const isKnownBareTitleResolveRequest = (rawTitle) => {
  const normalized = normalizeTitleForMatch(rawTitle)
  return KNOWN_BARE_TITLE_RESOLVE_KEYS.has(normalized)
}

const cleanConversationalResolveTitle = (rawTitle) => {
  return (rawTitle || '')
    .toString()
    .trim()
    .replace(/^(?:i\s+would\s+like|i'd\s+like|i\s+want|i\s+wanna|i\s+would\s+love|i\s+feel\s+like)\s+to\s+(?:play|launch|start|open)\s+/i, '')
    .replace(/^(?:let's|lets)\s+(?:play|launch|start|open)\s+/i, '')
    .replace(/^(?:play|launch|start|open)\s+/i, '')
    .replace(/^(?:some|the|a|an)\s+/i, '')
    .replace(/\s+/g, ' ')
    .trim()
}

const parseBareConversationalResolveIntent = (rawText) => {
  let text = (rawText || '').toString().trim()
  if (!text) return null

  text = text
    .replace(/^(?:hey\s+lora|lora)[, ]+/i, '')
    .replace(/^["']+|["']+$/g, '')
    .replace(/\s*[\?!.]+\s*$/g, '')
    .trim()
  if (!text || isLibraryDiscoveryQuestion(text)) return null

  text = cleanConversationalResolveTitle(text)
  if (!text) return null

  const platformHint = extractLaunchPlatformSuffix(text)
  if (
    platformHint.platform === 'Arcade MAME' &&
    !isIncompletePlatformOnlyLaunchTitle(platformHint.title, platformHint.platform) &&
    isSafeBareResolveTitle(platformHint.title)
  ) {
    return {
      title: platformHint.title,
      platform: platformHint.platform,
      requireConfirmation: false,
    }
  }

  if (!platformHint.platform && isSafeBareResolveTitle(text) && isKnownBareTitleResolveRequest(text)) {
    return {
      title: text,
      platform: null,
      requireConfirmation: true,
    }
  }

  return null
}

const formatCandidateLabel = (game) => {
  const title = game?.title || 'Unknown title'
  const platform = game?.platform || 'Unknown platform'
  const year = game?.year ? `, ${game.year}` : ''
  const source = [game?.version, game?.region, game?.source].find(value => (
    typeof value === 'string' || typeof value === 'number'
  ))
  const sourceSuffix = source ? ` - ${source}` : ''
  return `${title} (${platform}${year})${sourceSuffix}`
}

const formatCandidateList = (candidates) => {
  return candidates.map((game, index) => `${index + 1}) ${formatCandidateLabel(game)}`).join('\n')
}

const formatChoiceSeries = (items) => {
  if (items.length <= 1) return items.join('')
  if (items.length === 2) return `${items[0]} or ${items[1]}`
  return `${items.slice(0, -1).join(', ')}, or ${items[items.length - 1]}`
}

const platformChoiceLabel = (platformName) => {
  const normalized = normalizeTitleForMatch(platformName)
  if (!normalized) return ''
  if (normalized.includes('arcade') || normalized.includes('mame')) return 'the arcade version'
  if (normalized === 'nintendo game boy' || normalized.includes('game boy')) return 'Game Boy'
  if (normalized.includes('super nintendo entertainment system')) return 'Super Nintendo'
  if (normalized.includes('nintendo entertainment system') || normalized === 'nes') return 'NES'
  if (normalized.includes('atari 2600')) return 'Atari 2600'
  if (normalized.includes('atari 7800')) return 'Atari 7800'
  if (normalized.includes('atari lynx')) return 'Atari Lynx'
  return platformName || ''
}

const buildHumanPlatformClarification = (candidates) => {
  let launchableCandidates = Array.isArray(candidates) ? candidates : []
  if (launchableCandidates.length < 2 || launchableCandidates.length > 7) {
    return null
  }

  const canonicalTitle = launchableCandidates[0]?.title || ''
  const titleKey = normalizeTitleForMatch(canonicalTitle)
  if (!titleKey) return null

  const exactTitleCandidates = []
  const seenPlatforms = new Set()
  for (const game of launchableCandidates) {
    if (normalizeTitleForMatch(game?.title) !== titleKey) continue
    const platformKey = normalizeTitleForMatch(game?.platform)
    if (!platformKey || seenPlatforms.has(platformKey)) continue
    seenPlatforms.add(platformKey)
    exactTitleCandidates.push(game)
  }
  if (exactTitleCandidates.length >= 2) {
    launchableCandidates = exactTitleCandidates
  }

  const allSameTitle = launchableCandidates.every((game) => (
    normalizeTitleForMatch(game?.title) === titleKey
  ))
  if (!allSameTitle) return null

  const labels = launchableCandidates.map((game) => platformChoiceLabel(game?.platform))
  if (labels.some(label => !label)) return null
  if (new Set(labels.map(label => normalizeTitleForMatch(label))).size !== labels.length) {
    return null
  }

  return `I found a few versions of ${canonicalTitle}. Did you want ${formatChoiceSeries(labels)}? You can also reply 1-${launchableCandidates.length} in that order.`
}

const buildUnavailablePlatformReply = (title, requestedPlatform, candidates = []) => {
  const displayTitle = displayRequestedChoiceTitle(title)
  const titleKey = normalizeTitleForMatch(displayTitle)
  const pool = Array.isArray(candidates) ? candidates.filter(game => game?.id) : []
  const exactTitleCandidates = titleKey
    ? pool.filter(game => normalizeTitleForMatch(game?.title) === titleKey)
    : []
  const sourceCandidates = exactTitleCandidates.length > 0 ? exactTitleCandidates : pool
  const platformLabels = Array.from(new Set(
    sourceCandidates
      .map(game => platformChoiceLabel(game?.platform))
      .filter(Boolean)
  )).slice(0, 5)

  const requested = requestedPlatform || 'that platform'
  if (platformLabels.length > 0) {
    return `I don't see ${displayTitle} on ${requested}. I can launch ${formatChoiceSeries(platformLabels)}. Which version do you want?`
  }

  return `I don't see ${displayTitle} on ${requested}. Try another platform or exact title.`
}

const titleChoiceLabel = (game, requestedTitle = '') => {
  const title = game?.title || ''
  const titleKey = normalizeTitleForMatch(title)
  const requestedKey = normalizeTitleForMatch(displayRequestedChoiceTitle(requestedTitle))
  if (!titleKey) return ''
  if (requestedKey && (titleKey === requestedKey || requestedKey.startsWith(`${titleKey} `))) {
    return titleKey === 'pac man' ? 'the original Pac-Man' : `the original ${title}`
  }
  if (/\bms\s+pac\s+man\b/.test(titleKey)) return 'Ms. Pac-Man'
  if (/\bjr\s+pac\s+man\b/.test(titleKey)) return 'Jr. Pac-Man'
  if (/\bpac\s+man\s+plus\b/.test(titleKey)) return 'Pac-Man Plus'
  if (/\bsuper\s+pac\s+man\b/.test(titleKey)) return 'Super Pac-Man'
  if (/\bpac\s+mania\b/.test(titleKey)) return 'Pac-Mania'
  if (/\b25th\s+anniversary\b/.test(titleKey)) return 'the 25th Anniversary Edition'
  return title
}

const displayRequestedChoiceTitle = (requestedTitle = '') => {
  const cleaned = (requestedTitle || 'that game')
    .replace(/\s*\([^)]*\)\s*$/g, '')
    .replace(/\b(?:arcade mame|arcade|mame|game boy|super nintendo|snes|nes|atari 2600|2600|atari vcs|vcs|atari 7800|7800|nintendo gamecube|gamecube|game cube|gcn|sega dreamcast|dreamcast|dc|sony psp minis|psp minis|playstation minis|sony psp|playstation portable|psp)\b/gi, ' ')
    .replace(/^(?:some|the|a|an)\s+/i, '')
    .replace(/\s+/g, ' ')
    .trim() || 'that game'
  const key = normalizeTitleForMatch(cleaned)
  if (key === 'pac man') return 'Pac-Man'
  if (isMsPacManAliasKey(key)) return 'Ms. Pac-Man'
  return cleaned
}

const pacManArcadeVariantRank = (title = '') => {
  const key = normalizeTitleForMatch(title)
  if (key === 'pac man') return 0
  if (/\bms\s+pac\s+man\b/.test(key)) return 1
  if (/\bjr\s+pac\s+man\b/.test(key)) return 2
  if (/\bpac\s+man\s+plus\b/.test(key)) return 3
  if (/\bsuper\s+pac\s+man\b/.test(key)) return 4
  if (/\bpac\s+mania\b/.test(key)) return 5
  if (/\b25th\s+anniversary\b/.test(key)) return 6
  return 99
}

const isPacManArcadeFamilyRequest = (title = '', platform = '') => {
  const titleKey = normalizeTitleForMatch(displayRequestedChoiceTitle(title))
  const platformKey = normalizeTitleForMatch(platform)
  return titleKey === 'pac man' && (platformKey.includes('arcade') || platformKey.includes('mame'))
}

const isBarePacManLaunchIntent = (intent) => {
  const titleKey = normalizeTitleForMatch(displayRequestedChoiceTitle(intent?.title))
  return titleKey === 'pac man' && !intent?.platform
}

const normalizeBrowsePlatform = (platform = '') => {
  const key = normalizeTitleForMatch(platform)
  if (key === 'arcade' || key.includes('mame')) return 'Arcade MAME'
  return platform
}

const filterPacManArcadeFamilyCandidates = (candidates) => {
  const seen = new Set()
  return (Array.isArray(candidates) ? candidates : [])
    .filter((game) => {
      if (!game?.id) return false
      const rank = pacManArcadeVariantRank(game.title)
      if (rank >= 99) return false
      if (seen.has(game.id)) return false
      seen.add(game.id)
      return true
    })
    .sort((a, b) => pacManArcadeVariantRank(a.title) - pacManArcadeVariantRank(b.title))
}

const buildHumanTitleClarification = (candidates, requestedTitle = '') => {
  const launchableCandidates = Array.isArray(candidates) ? candidates : []
  if (launchableCandidates.length < 2 || launchableCandidates.length > 7) {
    return null
  }

  const platformKey = normalizeTitleForMatch(launchableCandidates[0]?.platform)
  if (!platformKey) return null
  const allSamePlatform = launchableCandidates.every((game) => (
    normalizeTitleForMatch(game?.platform) === platformKey
  ))
  if (!allSamePlatform) return null

  const labels = launchableCandidates.map((game) => titleChoiceLabel(game, requestedTitle))
  if (labels.some(label => !label)) return null
  if (new Set(labels.map(label => normalizeTitleForMatch(label))).size !== labels.length) {
    return null
  }

  const displayTitle = displayRequestedChoiceTitle(requestedTitle)
  const requestedKey = normalizeTitleForMatch(displayTitle)
  const familyMatches = requestedKey && launchableCandidates.every((game) => (
    normalizeTitleForMatch(game?.title).includes(requestedKey.split(' ')[0])
  ))
  if (!familyMatches) return null

  const platformLabel = platformChoiceLabel(launchableCandidates[0]?.platform)
  const intro = platformLabel === 'the arcade version'
    ? `I found several arcade ${displayTitle} games.`
    : `I found several ${platformLabel || launchableCandidates[0]?.platform || ''} choices.`
  return `${intro} Did you want ${formatChoiceSeries(labels)}? You can also reply 1-${launchableCandidates.length} in that order.`
}

const isPendingLaunchCancel = (rawText) => {
  const normalized = normalizeTitleForMatch(rawText)
  return normalized === 'cancel' || normalized === 'nevermind' || normalized === 'never mind'
}

const PENDING_PLATFORM_HINTS = [
  {
    aliases: ['arcade', 'mame', 'cabinet'],
    platform: 'Arcade MAME',
    matches: (platform) => platform.includes('arcade') || platform.includes('mame'),
  },
  {
    aliases: ['game boy', 'gb', 'nintendo game boy'],
    platform: 'Nintendo Game Boy',
    matches: (platform) => platform === 'nintendo game boy' || platform.includes('game boy'),
  },
  {
    aliases: ['atari 2600', '2600'],
    platform: 'Atari 2600',
    matches: (platform) => platform.includes('atari 2600'),
  },
  {
    aliases: ['atari 7800', '7800'],
    platform: 'Atari 7800',
    matches: (platform) => platform.includes('atari 7800'),
  },
  {
    aliases: ['gamecube', 'game cube', 'gcn', 'nintendo gamecube'],
    platform: 'Nintendo GameCube',
    matches: (platform) => platform.includes('nintendo gamecube') || platform === 'gamecube',
  },
  {
    aliases: ['dreamcast', 'sega dreamcast', 'dc'],
    platform: 'Sega Dreamcast',
    matches: (platform) => platform.includes('sega dreamcast') || platform === 'dreamcast',
  },
  {
    aliases: ['psp minis', 'sony psp minis', 'playstation minis'],
    platform: 'Sony PSP Minis',
    matches: (platform) => platform.includes('sony psp minis') || platform.includes('psp minis'),
  },
  {
    aliases: ['psp', 'sony psp', 'playstation portable'],
    platform: 'Sony PSP',
    matches: (platform) => platform === 'sony psp' || platform === 'psp',
  },
  {
    aliases: ['nes', 'nintendo entertainment system'],
    platform: 'Nintendo Entertainment System',
    matches: (platform) => platform.includes('nintendo entertainment system') || platform === 'nes',
  },
  {
    aliases: ['snes', 'super nintendo', 'super nintendo entertainment system'],
    platform: 'Super Nintendo Entertainment System',
    matches: (platform) => platform.includes('super nintendo entertainment system') || platform === 'snes',
  },
]

const resolvePendingPlatformHint = (rawText, candidates) => {
  const normalized = normalizeTitleForMatch(rawText)
  if (!normalized || !Array.isArray(candidates)) {
    return null
  }

  const hint = PENDING_PLATFORM_HINTS.find(({ aliases }) => (
    aliases.some((alias) => normalized === alias || normalized.includes(alias))
  ))
  if (!hint) {
    return null
  }

  const matches = candidates.filter((game) => {
    const platform = normalizeTitleForMatch(game?.platform)
    return hint.matches(platform)
  })

  return { matches, platform: hint.platform }
}

const extractRequestedYearFromText = (rawText = '') => {
  const yearMatch = normalizeTitleForMatch(rawText).match(/\b(19\d{2}|20\d{2})\b/)
  return yearMatch ? Number(yearMatch[1]) : null
}

const filterPendingMatchesByYear = (matches, requestedYear) => {
  const pool = Array.isArray(matches) ? matches : []
  if (!requestedYear) return pool
  return pool.filter((game) => Number(game?.year) === requestedYear)
}

const describePendingHeardTitle = (rawText = '') => {
  const normalized = normalizeTitleForMatch(normalizePacManTitleAliases(rawText))
  if (!normalized) return ''
  if (/\bms\s+pac\s+man\b/.test(normalized)) return 'Ms. Pac-Man'
  if (/\bjr\s+pac\s+man\b/.test(normalized)) return 'Jr. Pac-Man'
  if (/\bpac\s+man\s+plus\b/.test(normalized)) return 'Pac-Man Plus'
  if (/\bsuper\s+pac\s+man\b/.test(normalized)) return 'Super Pac-Man'
  if (/\bpac\s+mania\b/.test(normalized)) return 'Pac-Mania'
  if (/\bpac\s+man\b|\bpacman\b/.test(normalized)) return 'Pac-Man'
  return ''
}

const pendingHasArcadeMameCandidate = (pending) => {
  return (Array.isArray(pending?.candidates) ? pending.candidates : []).some((game) => {
    const platform = normalizeTitleForMatch(game?.platform)
    return platform.includes('arcade') || platform.includes('mame')
  })
}

const buildPendingSafeMatchFailure = (pending, heardTitle) => {
  if (heardTitle && pendingHasArcadeMameCandidate(pending)) {
    return `I heard ${heardTitle}, but I couldn't safely match it to the launch list. Do you want the MAME arcade version?`
  }
  if (heardTitle) {
    return `I heard ${heardTitle}, but I couldn't safely match it to the launch list. Pick a number from 1 to ${pending?.candidates?.length || 1}, or say cancel.`
  }
  return `I couldn't safely match that to the launch list. Pick a number from 1 to ${pending?.candidates?.length || 1}, or say cancel.`
}

const resolvePendingTitleHint = (rawText, candidates, requestedTitle = '') => {
  const normalized = normalizeTitleForMatch(normalizePacManTitleAliases(rawText))
  if (!normalized || !Array.isArray(candidates)) {
    return null
  }

  const requestedKey = normalizeTitleForMatch(displayRequestedChoiceTitle(requestedTitle))
  const requestedYear = extractRequestedYearFromText(rawText)
  const applyRequestedYear = (matches) => {
    if (!requestedYear) return matches
    return filterPendingMatchesByYear(matches, requestedYear)
  }

  const titleMatchers = [
    { label: 'Ms. Pac-Man', pattern: /\bclassic\s+sequel\b|\bsequel\b|\bms\s+pac(?:\s+man)?\b/, test: (title) => /\bms\s+pac\s+man\b/.test(title) },
    { label: 'Jr. Pac-Man', pattern: /\b(jr|junior)\b/, test: (title) => /\bjr\s+pac\s+man\b/.test(title) },
    { label: 'Pac-Man Plus', pattern: /\bplus\b/, test: (title) => /\bpac\s+man\s+plus\b/.test(title) },
    { label: 'Super Pac-Man', pattern: /\bsuper\b|\bsuper\s+pac\s+man\b/, test: (title) => /\bsuper\s+pac\s+man\b/.test(title) },
    { label: 'Pac-Mania', pattern: /\bmania\b|\bpac\s+mania\b|\bpacmania\b/, test: (title) => /\bpac\s+mania\b/.test(title) },
    { label: '25th Anniversary Edition', pattern: /\b25th\b|\banniversary\b/, test: (title) => /\b25th\s+anniversary\b/.test(title) },
  ]

  for (const matcher of titleMatchers) {
    if (!matcher.pattern.test(normalized)) continue
    const baseMatches = candidates.filter((game) => matcher.test(normalizeTitleForMatch(game?.title)))
    return { matches: applyRequestedYear(baseMatches), heardTitle: matcher.label }
  }

  if (/\boriginal\b|\bclassic\b|\bfirst\b/.test(normalized)) {
    const exactRequested = applyRequestedYear(candidates.filter((game) => (
      requestedKey && normalizeTitleForMatch(game?.title) === requestedKey
    )))
    if (exactRequested.length > 0) return { matches: exactRequested }
    const withYear = candidates.filter((game) => Number.isFinite(Number(game?.year)))
    if (withYear.length > 0) {
      const minYear = Math.min(...withYear.map((game) => Number(game.year)))
      return { matches: applyRequestedYear(withYear.filter((game) => Number(game?.year) === minYear)) }
    }
  }

  const directMatches = candidates.filter((game) => {
    const title = normalizeTitleForMatch(game?.title)
    return title && (normalized === title || normalized.includes(title))
  })
  if (directMatches.length > 0) return { matches: applyRequestedYear(directMatches) }

  if (requestedYear) {
    const yearMatches = filterPendingMatchesByYear(candidates, requestedYear)
    if (yearMatches.length > 0) return { matches: yearMatches }
  }

  return null
}

const PENDING_ORDINAL_CHOICES = [
  { aliases: ['first', 'first one', 'the first one', '1st', 'one'], index: 0 },
  { aliases: ['second', 'second one', 'the second one', '2nd', 'two'], index: 1 },
  { aliases: ['third', 'third one', 'the third one', '3rd', 'three'], index: 2 },
  { aliases: ['fourth', 'fourth one', 'the fourth one', '4th', 'four'], index: 3 },
  { aliases: ['fifth', 'fifth one', 'the fifth one', '5th', 'five'], index: 4 },
  { aliases: ['sixth', 'sixth one', 'the sixth one', '6th', 'six'], index: 5 },
  { aliases: ['seventh', 'seventh one', 'the seventh one', '7th', 'seven'], index: 6 },
]

const resolvePendingChoiceIndex = (rawText) => {
  const normalized = normalizeTitleForMatch(rawText)
  if (!normalized) return null

  const numberMatch = normalized.match(/^(?:number|option|choice)?\s*(\d{1,2})$/)
  if (numberMatch) return Number(numberMatch[1]) - 1

  const ordinal = PENDING_ORDINAL_CHOICES.find(({ aliases }) => aliases.includes(normalized))
  return ordinal ? ordinal.index : null
}

const normalizePendingLaunchTitle = (rawTitle = '') => {
  return normalizeTitleForMatch(displayRequestedChoiceTitle(rawTitle))
    .replace(/^(?:original|classic|first)\s+/, '')
    .trim()
}

const parsePendingContinuedLaunchIntent = (rawText) => {
  let text = (rawText || '').toString().trim()
  if (!text) return null

  text = text
    .replace(/^(?:yes|yeah|yep|ok|okay|sure|please)[, ]+/i, '')
    .trim()

  return parseLaunchIntent(text) || parseBareConversationalResolveIntent(text)
}

const pendingTitleMatchesIntent = (pending, intentTitle) => {
  const requestedKey = normalizePendingLaunchTitle(pending?.requestedTitle)
  const intentKey = normalizePendingLaunchTitle(intentTitle)
  if (!requestedKey || !intentKey) return false
  if (requestedKey === intentKey) return true

  const candidateTitles = (Array.isArray(pending?.candidates) ? pending.candidates : [])
    .map(game => normalizePendingLaunchTitle(game?.title))
    .filter(Boolean)
  return candidateTitles.includes(intentKey)
}

const isOriginalPendingDefaultRequest = (rawText) => {
  const normalized = normalizeTitleForMatch(rawText)
  return /\b(?:original|classic|first)\b/.test(normalized)
}

const hasSpecificPendingTitleVariantHint = (rawText) => {
  const normalized = normalizeTitleForMatch(normalizePacManTitleAliases(rawText))
  return /\b(?:ms|miss|miz|mrs|jr|junior|plus|super|mania|anniversary|25th|sequel)\b/.test(normalized)
}

const isPacManFamilyPendingSelection = (pending) => {
  const requestedKey = normalizePendingLaunchTitle(pending?.requestedTitle)
  if (requestedKey !== 'pac man') return false
  const candidateKeys = (Array.isArray(pending?.candidates) ? pending.candidates : [])
    .map(game => normalizeTitleForMatch(game?.title))
    .filter(Boolean)
  return candidateKeys.includes('pac man') && candidateKeys.some(key => key !== 'pac man' && key.includes('pac'))
}

const isBarePacManPendingReply = (rawText, pending) => {
  if (!isPacManFamilyPendingSelection(pending)) return false
  const normalized = normalizeTitleForMatch(normalizePacManTitleAliases(rawText))
  return normalized === 'pac man' || normalized === 'pacman'
}

const isSafePendingDefaultCandidate = (pending, candidate) => {
  if (!pending || !candidate?.id) return false
  const requestedKey = normalizePendingLaunchTitle(pending.requestedTitle)
  const candidateKey = normalizePendingLaunchTitle(candidate.title)
  if (!requestedKey || !candidateKey || candidateKey !== requestedKey) {
    return false
  }

  const platformKey = normalizeTitleForMatch(candidate.platform)
  if (platformKey.includes('arcade') || platformKey.includes('mame')) {
    return true
  }

  return isOriginalPendingDefaultRequest(candidate.title)
}

const getSafePendingDefaultCandidate = (pending) => {
  const candidates = Array.isArray(pending?.candidates) ? pending.candidates : []
  const first = candidates[0]
  return isSafePendingDefaultCandidate(pending, first) ? first : null
}

const buildPendingVersionFollowup = (pending) => {
  const candidates = (Array.isArray(pending?.candidates) ? pending.candidates : [])
    .filter(game => game && game.id)
    .slice(0, 7)
  if (candidates.length === 0) {
    return 'I can do that, but I need a launchable version first.'
  }

  const titleKey = normalizeTitleForMatch(candidates[0]?.title)
  const allSameTitle = titleKey && candidates.every(game => normalizeTitleForMatch(game?.title) === titleKey)
  const platformLabels = allSameTitle ? candidates.map(game => platformChoiceLabel(game?.platform)).filter(Boolean) : []
  if (platformLabels.length === candidates.length && new Set(platformLabels.map(label => normalizeTitleForMatch(label))).size === platformLabels.length) {
    return `I can do that - which version should I launch: ${formatChoiceSeries(platformLabels)}?`
  }

  const titleLabels = candidates.map(game => titleChoiceLabel(game, pending?.requestedTitle)).filter(Boolean)
  if (titleLabels.length === candidates.length && new Set(titleLabels.map(label => normalizeTitleForMatch(label))).size === titleLabels.length) {
    return `I can do that - which version should I launch: ${formatChoiceSeries(titleLabels)}?`
  }

  return `I can do that - which one should I launch?\n${formatCandidateList(candidates)}`
}

const buildPendingDefaultLaunchMessage = (pending, candidate) => {
  const requestedTitle = displayRequestedChoiceTitle(pending?.requestedTitle || candidate?.title)
  const platformLabel = platformChoiceLabel(candidate?.platform)
  if (platformLabel) {
    return `Got it - launching ${platformLabel} of ${requestedTitle}.`
  }
  return `Got it - launching ${candidate?.title || requestedTitle}.`
}

const hasBlinkyIdentityPath = (game) => {
  return Boolean(
    game?.applicationPath ||
    game?.application_path ||
    game?.ApplicationPath ||
    game?.rom_path ||
    game?.romPath ||
    game?.path
  )
}

const mergeLaunchCandidateDetails = (candidate, detail) => {
  if (!detail || typeof detail !== 'object') {
    return candidate
  }

  const merged = {
    ...detail,
    ...candidate
  }

  const applicationPath =
    candidate?.applicationPath ||
    candidate?.application_path ||
    candidate?.ApplicationPath ||
    detail?.applicationPath ||
    detail?.application_path ||
    detail?.ApplicationPath ||
    detail?.rom_path ||
    detail?.romPath ||
    detail?.path

  if (applicationPath) {
    merged.applicationPath = applicationPath
    merged.application_path = applicationPath
  }

  return merged
}

const buildGameImageUrl = (game, variant = 'card') => {
  const keySource = [
    game?.box_front_path || '',
    game?.screenshot_path || '',
    game?.clear_logo_path || '',
  ].join('|')

  const cacheKey = encodeURIComponent(keySource || `${game?.id || 'unknown'}:${variant}:none`)
  return `${GATEWAY}/api/launchbox/image/${game.id}?variant=${encodeURIComponent(variant)}&cache_key=${cacheKey}`
}

const generateDeviceId = () => {
  if (typeof crypto !== 'undefined' && typeof crypto.randomUUID === 'function') {
    return `launchbox-${crypto.randomUUID()}`
  }
  return `launchbox-${Math.random().toString(36).slice(2)}`
}

const resolveLaunchboxDeviceId = () => {
  try {
    if (typeof window === 'undefined' || !window.localStorage) {
      return generateDeviceId()
    }
    const existing = window.localStorage.getItem(DEVICE_ID_STORAGE_KEY)
    if (existing) return existing
    const created = generateDeviceId()
    window.localStorage.setItem(DEVICE_ID_STORAGE_KEY, created)
    return created
  } catch (error) {
    console.debug('[LaunchBox] Device id storage unavailable:', error.message)
    return generateDeviceId()
  }
}

const arrayBufferToBase64 = (buffer) => {
  let binary = ''
  const bytes = new Uint8Array(buffer)
  for (let i = 0; i < bytes.byteLength; i += 1) {
    binary += String.fromCharCode(bytes[i])
  }
  if (typeof window !== 'undefined' && typeof window.btoa === 'function') {
    return window.btoa(binary)
  }
  if (typeof Buffer !== 'undefined') {
    return Buffer.from(binary, 'binary').toString('base64')
  }
  throw new Error('Base64 encoding not supported in this environment.')
}



/**
 * Step 1: Response Normalizer
 * This helper function makes the frontend tolerant to both the old API response (an array)
 * and the new paginated response (an object with a `games` property).
 */
const normalizeApiResponse = (data) => {
  // New API shape: { games: [], total: 0, ... }
  if (data && Array.isArray(data.games)) {
    return {
      games: data.games,
      total: data.total ?? data.games.length,
    }
  }
  // Legacy API shape: [...]
  if (Array.isArray(data)) {
    console.warn('[LaunchBoxPanel] Received legacy array response from /games API. Full client-side filtering is being used.')
    return {
      games: data,
      total: data.length,
    }
  }
  // Fallback for invalid or empty responses
  return { games: [], total: 0 }
}

const buildLibraryPageCacheKey = ({
  currentPage,
  pageSize,
  debouncedSearchQuery,
  platformFilter,
  genreFilter,
  yearFilter,
  sortBy,
  sortOrder,
}) => {
  const serverSortBy = (sortBy === 'title' || sortBy === 'year') ? sortBy : 'title'
  const params = new URLSearchParams({
    page: String(currentPage),
    limit: String(pageSize),
    sort_by: serverSortBy,
    sort_order: sortOrder,
    exclude_lora_specialized: '1',
    client_sort: sortBy,
  })

  if (platformFilter && platformFilter !== 'All') {
    params.set('platform', platformFilter)
  }
  if (genreFilter && genreFilter !== 'All') {
    params.set('genre', genreFilter)
  }
  if (yearFilter && yearFilter !== 'All') {
    params.set('year', yearFilter)
  }
  if (debouncedSearchQuery) {
    params.set('search', debouncedSearchQuery)
  }

  return params.toString()
}

const readLibraryPageCache = (cacheKey) => {
  if (typeof window === 'undefined' || !window.localStorage) return null
  try {
    const raw = window.localStorage.getItem(LORA_LIBRARY_PAGE_CACHE_STORAGE_KEY)
    if (!raw) return null
    const cache = JSON.parse(raw)
    const entry = cache && typeof cache === 'object' ? cache[cacheKey] : null
    if (!entry || !Array.isArray(entry.games) || entry.games.length === 0) return null
    return {
      games: entry.games,
      total: Number.isFinite(Number(entry.total)) ? Number(entry.total) : entry.games.length,
      savedAt: Number.isFinite(Number(entry.savedAt)) ? Number(entry.savedAt) : null,
    }
  } catch (error) {
    console.debug('[LaunchBox] Library boot cache unavailable:', error.message)
    return null
  }
}

const writeLibraryPageCache = (cacheKey, normalized) => {
  if (typeof window === 'undefined' || !window.localStorage) return
  if (!normalized || !Array.isArray(normalized.games) || normalized.games.length === 0) return
  try {
    const raw = window.localStorage.getItem(LORA_LIBRARY_PAGE_CACHE_STORAGE_KEY)
    const existing = raw ? JSON.parse(raw) : {}
    const cache = existing && typeof existing === 'object' && !Array.isArray(existing) ? existing : {}
    cache[cacheKey] = {
      savedAt: Date.now(),
      games: normalized.games,
      total: Number.isFinite(Number(normalized.total)) ? Number(normalized.total) : normalized.games.length,
    }

    const pruned = Object.fromEntries(
      Object.entries(cache)
        .sort(([, left], [, right]) => Number(right?.savedAt || 0) - Number(left?.savedAt || 0))
        .slice(0, LORA_LIBRARY_PAGE_CACHE_MAX_ENTRIES)
    )
    window.localStorage.setItem(LORA_LIBRARY_PAGE_CACHE_STORAGE_KEY, JSON.stringify(pruned))
  } catch (error) {
    console.debug('[LaunchBox] Library boot cache write skipped:', error.message)
  }
}

// Memoized chat message component to prevent unnecessary re-renders
const ChatMessage = memo(({ message, role }) => {
  // Strip markdown formatting (bold, italic, lists) for clean display
  const cleanMessage = message
    .replace(/\*\*([^*]+)\*\*/g, '$1')  // Remove **bold**
    .replace(/\*([^*]+)\*/g, '$1')       // Remove *italic*
    .replace(/^[-\u2022]\s+/gm, '')           // Remove bullet points
    .replace(/^\d+\.\s+/gm, '')          // Remove numbered lists

  return (
    <div className={`chat-message ${role}`}>
      <div className="message-bubble">
        {cleanMessage}
      </div>
    </div>
  )
})

// Memoized game card component to prevent unnecessary re-renders
const GameCard = memo(({ game, onLaunch, onGameHover, formatRelativeTime, pluginAvailable, launchDisabled }) => {
  const handleLaunch = useCallback(() => {
    onLaunch(game)
  }, [game, onLaunch])

  // Trigger LED selection when hovering over the game card
  const handleMouseEnter = useCallback(() => {
    if (onGameHover) {
      onGameHover(game)
    }
  }, [game, onGameHover])

  // Memoize styles used in the component
  const hiddenStyle = useMemo(() => ({ display: 'none' }), [])

  const handleImageError = useCallback((e) => {
    // Fallback to placeholder if image not found
    e.target.style.display = 'none'
    e.target.nextSibling.style.display = 'flex'
  }, [])

  // Disable launch when cross-tab lock or in-flight
  const isDisabled = !!launchDisabled
  const launchTooltip = `Launch ${game.title}`

  return (
    <div className="game-card" onMouseEnter={handleMouseEnter}>
      {/* Game Box Art */}
      <div className="game-image-container">
        <img
          src={buildGameImageUrl(game, 'card')}
          alt={game.title}
          className="game-image"
          loading="lazy"
          decoding="async"
          onError={handleImageError}
        />
        <div className="game-image-placeholder" style={hiddenStyle}>
          <span className="placeholder-icon">🎮</span>
          <span className="placeholder-text">{game.title.substring(0, 1)}</span>
        </div>
      </div>

      <div className="game-info">
        <div className="game-title-row">
          <h3 className="game-title">{game.title}</h3>
          {game.genre && (
            <span className={`genre-badge genre-${game.genre.toLowerCase().replace(/ & /g, '-').replace(/ /g, '-')}`}>
              {game.genre}
            </span>
          )}
          <span className="game-year">{game.year}</span>
        </div>
        <div className="game-meta">
          <span className="meta-item">🎮 {game.platform}</span>
          <span className="meta-item">🕐 {formatRelativeTime(game.lastPlayed)}</span>
          <span className="meta-item">⏱️ {game.sessionTime}</span>
          <span className="meta-item">🔥 {game.playCount} plays</span>
        </div>
      </div>
      <button
        className={`game-play-btn ${isDisabled ? 'disabled' : ''}`}
        onClick={handleLaunch}
        disabled={isDisabled}
        title={launchTooltip}
        aria-label={launchTooltip}
      >
        ▶
      </button>
    </div>
  )
})

export default function LaunchBoxPanel() {
  // Chat sidebar state
  const [chatOpen, setChatOpen] = useState(false)
  const [messages, setMessages] = useState([
    { role: 'assistant', text: DEFAULT_LORA_GREETING }
  ])
  const addMessage = useCallback((text, role) => {
    setMessages(prev => [...prev, { role, text }])
  }, [])
  const [input, setInput] = useState('')


  // Panel state
  const [activeTab, setActiveTab] = useState('recent')
  const [selectedGameIndex, setSelectedGameIndex] = useState(0) // Hero carousel selection
  const [deviceId] = useState(() => resolveLaunchboxDeviceId())
  const [subPanelExpanded, setSubPanelExpanded] = useState(true)
  const [loraState, setLoraState] = useState('idle') // idle, listening, processing, launching

  // API headers for all fetch calls
  const apiHeaders = useMemo(() => ({
    'x-panel': 'launchbox',
    'x-device-id': deviceId
  }), [deviceId])

  // Toast notification (needs to be before blinkySelection to avoid circular dependency)
  const [toastMsg, setToastMsg] = useState("")
  const showToast = useCallback((msg, durationMs = 2000) => {
    setToastMsg(msg)
    window.clearTimeout(showToast._t)
    // WHY(LORA-9): Big Box cold-start expectation toasts must outlive the normal 2s status flash.
    showToast._t = window.setTimeout(() => setToastMsg(""), durationMs)
  }, [])
  const loraVoiceWarningRef = useRef(0)
  const reportLoraVoiceFailure = useCallback((err, context = 'voice') => {
    const now = Date.now()
    if ((now - loraVoiceWarningRef.current) < LORA_VOICE_WARNING_SUPPRESS_MS) {
      return
    }
    loraVoiceWarningRef.current = now
    let diagnostics = null
    try {
      diagnostics = getTtsDiagnostics()
    } catch (diagnosticError) {
      console.debug('[LaunchBox TTS] diagnostics unavailable while reporting voice failure:', diagnosticError?.message || diagnosticError)
    }
    const copy = buildLoraVoiceFailureCopy(err, diagnostics)
    // WHY(LORA-12 R1): toasts vanish; the chat transcript must keep the voice failure visible for the operator.
    addMessage(copy.assistant, 'assistant')
    console.warn(`[LaunchBox TTS] ${context} failed; continuing without voice:`, {
      error: err?.message || err,
      code: err?.code || diagnostics?.lastOutcome?.code || null,
      lastOutcome: diagnostics?.lastOutcome || null,
      circuitBreaker: diagnostics?.circuitBreaker || null
    })
    showToast(copy.toast, 4500)
  }, [addMessage, showToast])

  const speakAssistantText = useCallback((text, context = 'assistant response') => {
    if (!text || typeof speakAsLora !== 'function') return
    Promise.resolve(speakAsLora(text, { allowRapidRepeat: true })).catch(err => {
      reportLoraVoiceFailure(err, context)
    })
  }, [reportLoraVoiceFailure])

  const addAssistantMessage = useCallback((text, options = {}) => {
    addMessage(text, 'assistant')
    if (options.speak) {
      speakAssistantText(text, options.context)
    }
  }, [addMessage, speakAssistantText])

  const announceBlinkyLighting = useCallback((message) => {
    addAssistantMessage(message, {
      speak: true,
      context: 'LED Blinky lighting status'
    })
  }, [addAssistantMessage])

  // LED Blinky integration - lights up cabinet when hovering games
  const blinkySelection = useBlinkyGameSelection({
    onToast: showToast,
    onAnnounce: announceBlinkyLighting
  })
  // Cross-tab launch lock
  const { lockUntil, isLockActive, acquireLock, releaseLock } = useLaunchLock({
    storageKey: 'launchbox:lock',
    lockMs: 5000,
  })

  // Plugin health
  const {
    checkingPlugin,
    pluginStatus,
    pluginAvailable,
    checkPluginHealth,
  } = usePluginHealth({ gateway: GATEWAY, cacheMs: 30000 })

  const [allowRetroArch, setAllowRetroArch] = useState(() => {
    try {
      if (typeof window === 'undefined' || !window.localStorage) return true
      const v = window.localStorage.getItem(RETROARCH_ALLOWED_STORAGE_KEY)
      if (v === null) return true
      return v === 'true'
    } catch (error) {
      console.debug('[LaunchBox] RetroArch preference unavailable:', error.message)
      return true
    }
  })
  const [directRetroArchEnabled, setDirectRetroArchEnabled] = useState(null)

  // Data state (Old and New for safe refactoring)
  const [games, setGames] = useState([]) // NEW: Holds the current page of games
  const [totalGames, setTotalGames] = useState(0) // NEW: Total games from server
  const [gamesReloadToken, setGamesReloadToken] = useState(0) // NEW: Forces paginated refetch
  const [platforms, setPlatforms] = useState([])
  const [genres, setGenres] = useState([])
  const [stats, setStats] = useState(null)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState(null)
  const [startupWarmup, setStartupWarmup] = useState(null)
  const [startupTick, setStartupTick] = useState(0)
  const [perfMetrics, setPerfMetrics] = useState({})
  const [hasLoadedOnce, setHasLoadedOnce] = useState(false)
  const [loadedLibraryPageCacheKey, setLoadedLibraryPageCacheKey] = useState(null)

  // Filter and pagination state
  const [platformFilter, setPlatformFilter] = useState(DEFAULT_LIBRARY_FILTERS.platform)
  const [genreFilter, setGenreFilter] = useState(DEFAULT_LIBRARY_FILTERS.genre)
  const [yearFilter, setYearFilter] = useState(DEFAULT_LIBRARY_FILTERS.year)
  const [sortBy, setSortBy] = useState(DEFAULT_LIBRARY_FILTERS.sortBy)
  const [sortOrder, setSortOrder] = useState(DEFAULT_LIBRARY_FILTERS.sortOrder)
  const [searchQuery, setSearchQuery] = useState(DEFAULT_LIBRARY_FILTERS.searchQuery)
  const debouncedSearchQuery = useDebounce(searchQuery, 300)
  const [currentPage, setCurrentPage] = useState(1)
  const GAMES_PER_PAGE = 50 // Updated to a more reasonable page size
  const libraryPageCacheKey = useMemo(() => buildLibraryPageCacheKey({
    currentPage,
    pageSize: GAMES_PER_PAGE,
    debouncedSearchQuery,
    platformFilter,
    genreFilter,
    yearFilter,
    sortBy,
    sortOrder,
  }), [
    currentPage,
    debouncedSearchQuery,
    platformFilter,
    genreFilter,
    yearFilter,
    sortBy,
    sortOrder,
  ])

  // Chat state
  const [isChatLoading, setIsChatLoading] = useState(false)
  const [pendingLaunchSelection, setPendingLaunchSelection] = useState(null)

  // Shader preview (extracted to hook — Phase 1a)
  const {
    shaderModal,
    shaderPreview,
    pendingShaderApply,
    maybeHandleShaderToolCalls,
    applyShaderChange,
    closeShaderPreview,
    openShaderPreview,
    removeShaderBinding,
    cancelShaderPreview,
  } = useShaderPreview({ addMessage, showToast, setChatOpen, deviceId, gateway: GATEWAY })

  // Profile state (from context or local)
  const { profile: sharedProfile } = useProfileContext() || {}
  const [activeProfile, setActiveProfile] = useState('guest')
  const profileOptions = useMemo(() => {
    let options = [
      { value: 'guest', label: 'Guest' },
      { value: 'dad', label: 'Dad' },
      { value: 'mom', label: 'Mom' },
      { value: 'tim', label: 'Tim' },
      { value: 'sarah', label: 'Sarah' }
    ]
    const sharedId = sharedProfile?.userId
    const sharedName = sharedProfile?.displayName
    if (sharedId && sharedName) {
      const sharedOption = {
        value: sharedId,
        label: sharedName,
        displayName: sharedName,
        source: 'vicky'
      }
      if (options.some(opt => opt.value === sharedId)) {
        options = options.map(opt => opt.value === sharedId ? { ...opt, ...sharedOption } : opt)
      } else {
        options.unshift(sharedOption)
      }
    }
    return options
  }, [sharedProfile])
  const activeProfileDetails = useMemo(() => {
    return profileOptions.find(p => p.value === activeProfile)
  }, [activeProfile, profileOptions])
  const activeProfileLabel = useMemo(() => {
    if (activeProfileDetails?.label) return activeProfileDetails.label
    return activeProfile.charAt(0).toUpperCase() + activeProfile.slice(1)
  }, [activeProfile, activeProfileDetails])
  // Get the actual display name for AI (not the dropdown label which may have suffixes)
  const activeDisplayName = useMemo(() => {
    if (activeProfileDetails?.displayName) return activeProfileDetails.displayName
    return activeProfileLabel
  }, [activeProfileDetails, activeProfileLabel])
  const handleProfileChange = useCallback((e) => {
    profileTouchedRef.current = true
    setActiveProfile(e.target.value)
  }, [])
  const chatProfileId = activeProfile || 'guest'
  // Use clean display name for AI, not the label which may include "(Vicky)" suffix
  const chatProfileName = activeDisplayName || 'Guest'
  const chatProfileSource = activeProfileDetails?.source === 'vicky' ? 'Vicky Voice' : 'LaunchBox'
  const scoreProfileId = sharedProfile?.userId || 'guest'
  const scoreProfileName = sharedProfile?.displayName || 'Guest'


  // Refs
  const chatMessagesRef = useRef(null)
  const searchInputRef = useRef(null)
  const sendMessageWithTextRef = useRef(null)
  const resolveAndLaunchRef = useRef(null)
  const handoffProcessedRef = useRef(null)
  const handoffContextRef = useRef(null)
  const profileTouchedRef = useRef(false)
  const startupWarmupRef = useRef(null)
  const hasLoadedOnceRef = useRef(false)
  // WHY(LORA-11): the fetch closure needs the loaded key to compute stale-for-this-fetch.
  // React state lies inside closures; the ref always holds the committed truth.
  const loadedLibraryPageCacheKeyRef = useRef(null)
  const sidebarRef = useRef(null)

  useEffect(() => {
    startupWarmupRef.current = startupWarmup
  }, [startupWarmup])

  useEffect(() => {
    hasLoadedOnceRef.current = hasLoadedOnce
  }, [hasLoadedOnce])

  useEffect(() => {
    if (loadedLibraryPageCacheKey === libraryPageCacheKey) return
    const cachedPage = readLibraryPageCache(libraryPageCacheKey)
    if (!cachedPage) return
    hasLoadedOnceRef.current = true
    // WHY(LORA-11): ref mirror at cache-hydrate site - the fetch closure's
    // staleForThisFetch reads this ref to decide whether a stale-blanked
    // grid should recover like a first load.
    // WHY(LORA-13): the "fetch-success site" comment was misplaced here
    // in LORA-11; the actual fetch-success ref mirror now lives in the
    // fetchGamesPage success block below. The duplicate assignment is
    // removed; one ref write per site.
    loadedLibraryPageCacheKeyRef.current = libraryPageCacheKey
    setGames(cachedPage.games)
    setTotalGames(cachedPage.total)
    // WHY: filter changes previously showed a selected platform with stale all-games data until /games returned.
    setLoadedLibraryPageCacheKey(libraryPageCacheKey)
    setHasLoadedOnce(true)
    setStartupWarmup(null)
    setError(null)
    setLoading(false)
  }, [libraryPageCacheKey, loadedLibraryPageCacheKey])

  // WHY(LORA-11): hoisted above the warmup effects so both can read it.
  // A stale-blanked grid (loadedLibraryPageCacheKey ≠ libraryPageCacheKey after first load)
  // must be treated like a first load across the warmup tick, auto-retry, and render gates.
  const libraryResultsStale = hasLoadedOnce && loadedLibraryPageCacheKey !== libraryPageCacheKey

  useEffect(() => {
    // WHY(LORA-11): the recovery loop must also serve the stale-blanked world.
    // Without this, a post-first-load warmup state strands a permanent blank
    // because the countdown ticks never arm.
    if (!startupWarmup || (hasLoadedOnce && !libraryResultsStale)) return undefined
    const timer = window.setInterval(() => {
      setStartupTick(tick => tick + 1)
    }, 1000)
    return () => window.clearInterval(timer)
  }, [startupWarmup, hasLoadedOnce, libraryResultsStale])

  useEffect(() => {
    // WHY(LORA-11): same symmetry — the auto-retry must fire for stale-blanked grids,
    // not just first loads. Without this, gamesReloadToken never increments post-first-load
    // and the panel never refetches.
    if (!startupWarmup || (hasLoadedOnce && !libraryResultsStale) || startupWarmup.status === 'error') return undefined
    const timer = window.setInterval(() => {
      setGamesReloadToken(token => token + 1)
    }, LORA_STARTUP_RETRY_MS)
    return () => window.clearInterval(timer)
  }, [startupWarmup, hasLoadedOnce, libraryResultsStale])

  useEffect(() => {
    if (!profileTouchedRef.current && sharedProfile?.userId) {
      setActiveProfile(sharedProfile.userId)
    }
  }, [sharedProfile])

  // Voice recording (replaces inline MediaRecorder + Web Speech logic)
  const {
    isRecording,
    isTranscribing,
    wsConnected: voiceWsConnected,
    warning: voiceWarning,
    startVoiceRecording,
    stopVoiceRecording,
  } = useVoiceRecording({
    addMessage,
    showToast,
    setLoraState,
    onTranscript: (text) => {
      setInput(text)
      sendMessageWithTextRef.current?.(text)
    },
  })

  // Cache status (for stale indicator)
  const [cacheStatus, setCacheStatus] = useState(null)
  const STALE_THRESHOLD_SECS = 6 * 3600 // 6 hours

  const fetchCacheStatus = useCallback(async () => {
    try {
      const res = await fetch(`${GATEWAY}${API_ENDPOINTS.CACHE_STATUS}`, { headers: { 'Cache-Control': 'no-cache' } })
      if (res.ok) {
        const s = await res.json()
        setCacheStatus(s)
      }
    } catch (error) {
      // Non-critical: stale cache badge can stay hidden if the status probe fails.
      console.debug('[LaunchBox] Cache status probe failed:', error.message)
    }
  }, [])

  const fetchLaunchboxWarmupStatus = useCallback(async (signal, timeoutMs = 1200) => {
    const healthController = new AbortController()
    const timeoutId = window.setTimeout(() => healthController.abort(), timeoutMs)
    const abortHealthCheck = () => healthController.abort()
    if (signal) {
      signal.addEventListener('abort', abortHealthCheck, { once: true })
    }
    try {
      const res = await fetch(`${GATEWAY}/api/launchbox/ai/health`, {
        headers: {
          ...apiHeaders,
          'Cache-Control': 'no-cache'
        },
        signal: healthController.signal
      })
      if (!res.ok) return null
      const payload = await res.json().catch(() => null)
      return normalizeWarmupHealth(payload, startupWarmupRef.current)
    } catch (error) {
      if (error?.name !== 'AbortError') {
        console.debug('[LaunchBox] LoRa warmup health probe failed:', error.message)
      }
      return null
    } finally {
      window.clearTimeout(timeoutId)
      if (signal) {
        signal.removeEventListener('abort', abortHealthCheck)
      }
    }
  }, [apiHeaders])



  // Define supported platforms for direct launch in this panel
  const isSupportedPlatform = useCallback((platform) => {
    if (!platform) return false
    if (isLoRaExcludedPlatform(platform)) return false
    // Allow all platforms - backend will handle launch method selection
    // This includes: MAME (Arcade), RetroArch (NES, SNES, Genesis, etc.), PCSX2 (PS2), and more
    return true
  }, [])

  const canLaunchHere = useCallback((game) => {
    return !!game && isSupportedPlatform(game.platform)
  }, [isSupportedPlatform])


  useEffect(() => {
    checkPluginHealth()
  }, [checkPluginHealth])

  // Fetch cache status and initial metadata on mount
  useEffect(() => {
    fetchCacheStatus()

    // Fetch initial metadata
    const fetchMetadata = async () => {
      try {
        const [platformsRes, genresRes, statsRes] = await Promise.all([
          fetch(`${GATEWAY}${API_ENDPOINTS.PLATFORMS}?${LORA_EXCLUDE_SPECIALIZED_PARAM}`),
          fetch(`${GATEWAY}${API_ENDPOINTS.GENRES}?${LORA_EXCLUDE_SPECIALIZED_PARAM}`),
          fetch(`${GATEWAY}${API_ENDPOINTS.STATS}?${LORA_EXCLUDE_SPECIALIZED_PARAM}`)
        ]);
        if (!platformsRes.ok || !genresRes.ok || !statsRes.ok) {
          throw new Error('Failed to load metadata');
        }
        const platformsData = await platformsRes.json();
        const genresData = await genresRes.json();
        const statsData = await statsRes.json();
        setPlatforms(platformsData);
        setGenres(genresData);
        setStats(statsData);
      } catch (err) {
        // Non-critical, the panel can still function
        console.warn("Could not load metadata:", err);
      }
    };
    fetchMetadata();

    const fetchDirectLaunchStatus = async () => {
      try {
        const res = await fetch(`${GATEWAY}${LOCAL_LAUNCHBOX_API}/diagnostics/dry-run`, {
          headers: apiHeaders
        })
        if (!res.ok) return
        const data = await res.json().catch(() => ({}))
        const env = data?.allow_direct_env || {}
        const cfg = data?.allow_direct_config || {}
        const enabled = Boolean(env.AA_ALLOW_DIRECT_RETROARCH || cfg.allow_direct_retroarch)
        setDirectRetroArchEnabled(enabled)
      } catch (error) {
        console.debug('[LaunchBox] Direct-launch status probe failed:', error.message)
        setDirectRetroArchEnabled(null)
      }
    }

    fetchDirectLaunchStatus()
  }, []); // Only run once on mount

  // NEW: Fetch paginated games from the new backend endpoint
  useEffect(() => {
    const controller = new AbortController();
    let cancelled = false
    let timedOut = false
    const timeoutId = setTimeout(() => {
      timedOut = true
      controller.abort()
    }, LORA_LIBRARY_TIMEOUT_MS)
    const fetchGamesPage = async () => {
      setLoading(true);
      setError(null);
      // WHY(LORA-11): compute stale-for-this-fetch from the ref, not React state.
      // React state lies inside closures; the ref always holds the committed truth.
      // Reaching the catch with cancelled===false means this fetch is still the
      // live one, so the closure's libraryPageCacheKey IS the current key.
      const staleForThisFetch = loadedLibraryPageCacheKeyRef.current !== null
        && loadedLibraryPageCacheKeyRef.current !== libraryPageCacheKey

      const serverSortBy = (sortBy === 'title' || sortBy === 'year') ? sortBy : 'title'

      let yearMin
      let yearMax
      if (yearFilter !== 'All') {
        const decadeStart = parseInt(yearFilter.substring(0, 4), 10)
        if (Number.isFinite(decadeStart)) {
          yearMin = decadeStart
          yearMax = decadeStart + 9
        }
      }

      const params = new URLSearchParams({
        page: currentPage,
        limit: GAMES_PER_PAGE,
        sort_by: serverSortBy,
        sort_order: sortOrder,
        exclude_lora_specialized: '1',
      });

      if (platformFilter && platformFilter !== 'All') {
        params.set('platform', platformFilter);
      }
      if (genreFilter && genreFilter !== 'All') {
        params.set('genre', genreFilter);
      }
      if (typeof yearMin === 'number') {
        params.set('year_min', String(yearMin))
      }
      if (typeof yearMax === 'number') {
        params.set('year_max', String(yearMax))
      }
      if (debouncedSearchQuery) {
        params.set('search', debouncedSearchQuery);
      }

      try {
        if (!hasLoadedOnceRef.current) {
          const warmupStatus = await fetchLaunchboxWarmupStatus(controller.signal)
          if (warmupStatus && !cancelled) {
            setStartupWarmup(warmupStatus)
            setError(null)
            return
          }
        }

        const url = `${GATEWAY}${LOCAL_LAUNCHBOX_API}/games?${params.toString()}`;
        const response = await fetch(url, {
          headers: apiHeaders,
          signal: controller.signal,
        });

        if (!response.ok) {
          const errorPayload = await response.json().catch(() => null)
          const warmupStatus = normalizeWarmupHealth(errorPayload, startupWarmupRef.current)
            || await fetchLaunchboxWarmupStatus(undefined, 3000)
          if (warmupStatus && !cancelled) {
            setStartupWarmup(warmupStatus)
            setError(null)
            return
          }
          throw new Error(errorPayload?.detail || errorPayload?.message || `API Error: ${response.status} ${response.statusText}`);
        }

        const data = await response.json();
        const normalized = normalizeApiResponse(data);

        if (!cancelled) {
          writeLibraryPageCache(libraryPageCacheKey, normalized)
          hasLoadedOnceRef.current = true
          // WHY(LORA-13): without this ref mirror, a post-initial timeout-abort
          // computes staleForThisFetch as false and skips every recovery gate,
          // leaving libraryResultsStale to blank the grid with no warmup/error/retry.
          // Cache hydrate also sets this ref, but a live fetch with no prior
          // cache hit must commit the loaded key here.
          loadedLibraryPageCacheKeyRef.current = libraryPageCacheKey
          setGames(normalized.games);
          setTotalGames(normalized.total);
          setLoadedLibraryPageCacheKey(libraryPageCacheKey)
          setHasLoadedOnce(true)
          setStartupWarmup(null)
          setError(null)
        }

      } catch (err) {
        if (cancelled) {
          return
        }

        const warmupStatus = await fetchLaunchboxWarmupStatus(undefined, 3000)
        if (warmupStatus) {
          setStartupWarmup(warmupStatus)
          setError(null)
          return
        }

        // WHY(LORA-11): each gate adds `|| staleForThisFetch` so a stale-blanked grid
        // recovers exactly like a first load — warmup state re-enters the countdown/retry
        // loop instead of stranding a blank panel. Note: reaching the catch with
        // cancelled===false means this fetch is still the live one, so the closure's
        // libraryPageCacheKey IS the current key.
        if ((!hasLoadedOnceRef.current || staleForThisFetch) && (err.name === 'AbortError' && timedOut)) {
          console.error('[LaunchBox] Games page load timed out:', err)
          setStartupWarmup(makeLocalWarmupState(startupWarmupRef.current, 'warming_up'))
          setError(null)
        } else if ((!hasLoadedOnceRef.current || staleForThisFetch) && (err?.message || '').includes('Failed to fetch')) {
          console.debug('[LaunchBox] Games page unavailable during startup:', err.message)
          setStartupWarmup(makeLocalWarmupState(startupWarmupRef.current, 'unreachable'))
          setError(null)
        } else if ((!hasLoadedOnceRef.current || staleForThisFetch) && err.name !== 'AbortError') {
          console.debug('[LaunchBox] Games page still settling during startup:', err.message)
          setStartupWarmup(makeLocalWarmupState(startupWarmupRef.current, 'warming_up'))
          setError(null)
        } else if (err.name !== 'AbortError') {
          console.error('[LaunchBox] Failed to load games:', err)
          setStartupWarmup(null)
          setError(sanitizeUiErrorMessage(err));
        }
      } finally {
        clearTimeout(timeoutId)
        if (!cancelled) {
          setLoading(false);
        }
      }
    };

    fetchGamesPage();

    return () => {
      cancelled = true
      clearTimeout(timeoutId)
      controller.abort();
    };
  }, [
    currentPage,
    debouncedSearchQuery,
    platformFilter,
    genreFilter,
    yearFilter,
    sortBy,
    sortOrder,
    apiHeaders,
    gamesReloadToken,
    fetchLaunchboxWarmupStatus,
    libraryPageCacheKey,
  ]);


  // Refresh library (POST revalidate) + refetch games
  const refreshLibrary = useCallback(async () => {
    try {
      const res = await fetch(`${GATEWAY}${API_ENDPOINTS.CACHE_REVALIDATE}`, { method: 'POST' })
      const data = await res.json()
      // Revalidate returns { parser_rebuild: { total_games }, json_cache: { after: { size } } }.
      const size = data?.parser_rebuild?.total_games ?? data?.json_cache?.after?.size ?? 0
      showToast(`Library refreshed (${size} items)`) // UX: display count
      // Trigger paginated refetch (avoid loading full library into the browser)
      setCurrentPage(1)
      setGamesReloadToken(prev => prev + 1)
      // Update status for stale badge
      fetchCacheStatus()
    } catch (e) {
      showToast('Refresh failed')
    }
  }, [fetchCacheStatus, showToast])

  // Default stats shown while loading
  const defaultStats = {
    totalGames: 0,
    totalGamesChange: 'Loading...',
    platforms: 0,
    platformsDetail: 'Loading...',
    mostPlayed: 'Loading...',
    mostPlayedSessions: '0 sessions',
    totalPlaytime: '0h',
    totalPlaytimeWeek: '0h this week'
  }

  const displayStats = stats || defaultStats

  // Refs for performance optimization
  const lastLaunchRef = useRef({ title: null, timestamp: 0 })

  // Launch game handler (must be before sendMessage to avoid hoisting error)
  const launchGame = useCallback(async (game, options = {}) => {
    const speakLaunchAnnouncement = options.speakLaunchAnnouncement !== false
    // Validation guards to prevent errors
    if (!game || !game.id) {
      addMessage('\u274C No game selected to launch.', 'assistant')
      return
    }

    if (loading) {
      addMessage('\u23F3 Library is still loading. Try again in a moment.', 'assistant')
      return
    }

    // Respect panel scope: only allow supported platforms here
    if (!canLaunchHere(game)) {
      addMessage('\u2139\uFE0F I can show this title here, but this panel cannot launch it directly.', 'assistant')
      showToast('Try LaunchBox for this title')
      return
    }

    // If the optional LaunchBox plugin is offline, keep the chat smooth and let
    // the backend use its normal fallback launch path.
    if (!pluginAvailable) {
      console.info('[LoRa] LaunchBox plugin offline; using backend fallback launch path', {
        gameTitle: game.title,
        platform: game.platform,
        gameId: game.id
      })
    }

    // Debounce: prevent launching same game within 3 seconds
    const now = Date.now()
    if (lastLaunchRef.current.title === game.title &&
      (now - lastLaunchRef.current.timestamp) < 3000) {
      addMessage(`\u23F8\uFE0F Already launching ${game.title}, please wait...`, 'assistant')
      return
    }

    lastLaunchRef.current = { title: game.title, timestamp: now }

    // Cross-tab lock: acquire before starting
    acquireLock()
    setLoraState('launching')
    addMessage(buildLaunchStartMessage(game, scoreProfileName), 'assistant')
    const launchCorrId = `${Date.now()}-${Math.random().toString(36).slice(2)}`

    // Fire LED lighting immediately (no debounce), but keep launch non-fatal.
    try {
      Promise.resolve(blinkySelection.gameLaunch(game, game.platform || 'MAME')).catch(blinkyErr => {
        console.warn('[LoRa] Blinky launch side-effect failed; continuing game launch', {
          gameTitle: game.title,
          platform: game.platform || 'MAME',
          gameId: game.id,
          corrId: launchCorrId,
          error: blinkyErr?.message || blinkyErr
        })
      })
    } catch (blinkySyncErr) {
      console.warn('[LoRa] Blinky launch side-effect failed; continuing game launch', {
        gameTitle: game.title,
        platform: game.platform || 'MAME',
        gameId: game.id,
        corrId: launchCorrId,
        error: blinkySyncErr?.message || blinkySyncErr
      })
    }

    // === NON-BLOCKING VOICE ANNOUNCEMENT ===
    // Fire-and-forget: TTS must never block game launch
    // If voice engine hangs or fails, game still launches
    if (speakLaunchAnnouncement && typeof speakAsLora === 'function') {
      try {
        // Do NOT await - fire and forget immediately
        Promise.resolve(speakAsLora(`Loading ${game.title}`)).catch(voiceErr => {
          reportLoraVoiceFailure(voiceErr, 'launch announcement')
        })
      } catch (voiceSyncErr) {
        // Synchronous error in speakAsLora call itself - log and continue
        reportLoraVoiceFailure(voiceSyncErr, 'launch announcement')
      }
    }

    const launchController = new AbortController()
    let launchTimedOut = false
    const launchTimeoutId = setTimeout(() => {
      launchTimedOut = true
      launchController.abort()
    }, LORA_LAUNCH_TIMEOUT_MS)

    try {
      const response = await fetch(`${GATEWAY}${API_ENDPOINTS.LAUNCH}/${game.id}`, {
        method: 'POST',
        headers: {
          ...apiHeaders,
          'Content-Type': 'application/json',
          'x-panel': 'launchbox',
          'x-corr-id': launchCorrId,
          // Player/session tracking for ScoreKeeper Sam
          // Use Vicky's shared profile for score attribution
          'x-user-profile': scoreProfileId,
          'x-user-name': scoreProfileName,
          'x-session-owner': scoreProfileId
        },
        signal: launchController.signal
      })

      const result = await response.json()

      if (result.success) {
        const launchMessage = buildPlayerLaunchSuccess(game, result)
        addMessage(launchMessage.message, 'assistant')
        showToast(launchMessage.toast)
      } else {
        // Backend returns 'message' field, not 'error' field - check message first
        console.warn('[LoRa] Launch backend returned failure:', result)
        const errorMsg = sanitizeUiErrorMessage(result)
        addMessage(`\u274C Failed to launch ${game.title}: ${errorMsg}`, 'assistant')
        showToast('Launch failed')
      }
    } catch (err) {
      if (launchTimedOut) {
        console.error('[LoRa] Launch request timed out:', err)
      } else {
        console.error('Launch failed:', err)
      }
      // Never show raw exception text; console keeps the operator trail above.
      const errorDetail = sanitizeUiErrorMessage(err)
      addMessage(`\u274C Launch error: ${errorDetail}`, 'assistant')
      showToast('Launch error')
    } finally {
      clearTimeout(launchTimeoutId)
      setLoraState('idle')
      releaseLock()  // Release cross-tab lock after launch completes/fails
    }
  }, [addMessage, loading, pluginAvailable, canLaunchHere, showToast, acquireLock, releaseLock, apiHeaders, blinkySelection, scoreProfileName, scoreProfileId, reportLoraVoiceFailure])

  // --- Launch intent disambiguation helpers ---

  const promptForLaunchSelection = useCallback((candidates, requestedTitle, options = {}) => {
    const speakResponse = Boolean(options.speakResponse)
    const messageOverride = typeof options.messageOverride === 'string'
      ? options.messageOverride.trim()
      : ''
    const launchableCandidates = (Array.isArray(candidates) ? candidates : [])
      .filter(game => game && game.id)
      .slice(0, 7)

    if (launchableCandidates.length === 0) {
      addAssistantMessage('I found multiple matches, but none of them can launch from this panel.', {
        speak: speakResponse,
        context: 'launch disambiguation'
      })
      setPendingLaunchSelection(null)
      return
    }

    setPendingLaunchSelection({
      requestedTitle,
      candidates: launchableCandidates,
      createdAt: Date.now()
    })

    if (messageOverride) {
      addAssistantMessage(messageOverride, {
        speak: speakResponse,
        context: 'launch disambiguation'
      })
      return
    }

    const humanClarification = buildHumanPlatformClarification(launchableCandidates)
    if (humanClarification) {
      addAssistantMessage(humanClarification, {
        speak: speakResponse,
        context: 'launch disambiguation'
      })
      return
    }

    const titleClarification = buildHumanTitleClarification(launchableCandidates, requestedTitle)
    if (titleClarification) {
      addAssistantMessage(titleClarification, {
        speak: speakResponse,
        context: 'launch disambiguation'
      })
      return
    }

    addAssistantMessage(
      `I found ${launchableCandidates.length} match${launchableCandidates.length === 1 ? '' : 'es'} for "${requestedTitle}". Reply with the number to launch, or say cancel.\n${formatCandidateList(launchableCandidates)}`,
      {
        speak: speakResponse,
        context: 'launch disambiguation'
      }
    )
  }, [addAssistantMessage])

  const hydrateLaunchCandidate = useCallback(async (candidate) => {
    if (!candidate || !candidate.id || hasBlinkyIdentityPath(candidate)) {
      return candidate
    }

    const cachedMatch = games.find(game => game?.id === candidate.id)
    if (cachedMatch && hasBlinkyIdentityPath(cachedMatch)) {
      return mergeLaunchCandidateDetails(candidate, cachedMatch)
    }

    const hydrationController = new AbortController()
    let hydrationTimedOut = false
    const hydrationTimeoutId = setTimeout(() => {
      hydrationTimedOut = true
      hydrationController.abort()
    }, LORA_LIBRARY_TIMEOUT_MS)

    try {
      const response = await fetch(`${GATEWAY}${API_ENDPOINTS.GAMES}/${candidate.id}`, {
        headers: apiHeaders,
        signal: hydrationController.signal
      })
      if (!response.ok) {
        throw new Error(`Game detail lookup failed: ${response.status}`)
      }

      const detail = await response.json().catch(() => null)
      const hydrated = mergeLaunchCandidateDetails(candidate, detail)
      if (!hasBlinkyIdentityPath(hydrated)) {
        console.warn('[LoRa] Launch candidate hydration did not find a Blinky identity path; continuing launch', {
          gameTitle: candidate.title,
          platform: candidate.platform,
          gameId: candidate.id
        })
      }
      return hydrated
    } catch (err) {
      console.warn(hydrationTimedOut
        ? '[LoRa] Launch candidate hydration timed out; continuing launch with minimal candidate'
        : '[LoRa] Launch candidate hydration failed; continuing launch with minimal candidate', {
        gameTitle: candidate.title,
        platform: candidate.platform,
        gameId: candidate.id,
        error: err?.message || err
      })
      return candidate
    } finally {
      clearTimeout(hydrationTimeoutId)
    }
  }, [apiHeaders, games])

  const fetchPacManArcadeFamilyCandidates = useCallback(async (title, platformHint) => {
    if (!isPacManArcadeFamilyRequest(title, platformHint)) return []

    const platform = normalizeBrowsePlatform(platformHint)
    const queryVariants = Array.from(new Set([
      title,
      title.replace(/-/g, ' '),
      title.replace(/\s+/g, '-')
    ].map(value => value.trim()).filter(Boolean)))
    const familyCandidates = []
    for (const query of queryVariants) {
      const params = new URLSearchParams({
        search: query,
        platform,
        limit: '25',
        [LORA_EXCLUDE_SPECIALIZED_PARAM.split('=')[0]]: LORA_EXCLUDE_SPECIALIZED_PARAM.split('=')[1]
      })
      const familyController = new AbortController()
      let familyTimedOut = false
      const familyTimeoutId = setTimeout(() => {
        familyTimedOut = true
        familyController.abort()
      }, LORA_LIBRARY_TIMEOUT_MS)
      let familyResponse
      try {
        familyResponse = await fetch(`${GATEWAY}${API_ENDPOINTS.GAMES}?${params.toString()}`, {
          headers: apiHeaders,
          signal: familyController.signal
        })
      } catch (err) {
        if (familyTimedOut) {
          console.error('[LoRa] Pac-Man family lookup timed out:', {
            query,
            platform,
            error: err?.message || err
          })
        }
        throw err
      } finally {
        clearTimeout(familyTimeoutId)
      }
      if (!familyResponse.ok) continue
      const familyPayload = await familyResponse.json().catch(() => null)
      const familyGames = Array.isArray(familyPayload)
        ? familyPayload
        : (Array.isArray(familyPayload?.games) ? familyPayload.games : [])
      familyCandidates.push(...familyGames)
    }

    return filterPacManArcadeFamilyCandidates(familyCandidates)
  }, [apiHeaders])

  const handlePendingLaunchInput = useCallback(async (rawText, options = {}) => {
    const speakResponse = Boolean(options.speakResponse)
    const reply = (text, context = 'launch selection') => {
      addAssistantMessage(text, { speak: speakResponse, context })
    }
    const pending = pendingLaunchSelection
    if (!pending || !Array.isArray(pending.candidates) || pending.candidates.length === 0) {
      return false
    }
    const pendingInputText = normalizeSpokenLaunchText(rawText) || rawText

    if (isPendingLaunchCancel(pendingInputText)) {
      setPendingLaunchSelection(null)
      reply('Okay, cancelled.')
      return true
    }

    if (speakResponse && isBarePacManPendingReply(pendingInputText, pending)) {
      reply(buildPendingVersionFollowup(pending))
      return true
    }

    const pendingAffirmation = resolvePendingLaunchAffirmation(pending, pendingInputText)
    if (pendingAffirmation.action === 'launch') {
      setPendingLaunchSelection(null)
      reply(buildPendingDefaultLaunchMessage(pending, pendingAffirmation.candidate))
      const launchCandidate = await hydrateLaunchCandidate(pendingAffirmation.candidate)
      await launchGame(launchCandidate, { speakLaunchAnnouncement: !speakResponse })
      return true
    }
    if (pendingAffirmation.action === 'needs_selection') {
      reply(buildPendingVersionFollowup(pending))
      return true
    }

    const choiceIndex = resolvePendingChoiceIndex(pendingInputText)
    if (choiceIndex === null) {
      if (isLibraryDiscoveryQuestion(pendingInputText)) {
        return false
      }

      const continuedIntent = parsePendingContinuedLaunchIntent(pendingInputText)
      const repeatedTitleIntent = continuedIntent && pendingTitleMatchesIntent(pending, continuedIntent.title)
      const originalDefaultRequest = isOriginalPendingDefaultRequest(pendingInputText) && !hasSpecificPendingTitleVariantHint(pendingInputText)
      if (repeatedTitleIntent || originalDefaultRequest) {
        const defaultCandidate = getSafePendingDefaultCandidate(pending)
        if (defaultCandidate) {
          setPendingLaunchSelection(null)
          reply(buildPendingDefaultLaunchMessage(pending, defaultCandidate))
          const launchCandidate = await hydrateLaunchCandidate(defaultCandidate)
          await launchGame(launchCandidate, { speakLaunchAnnouncement: !speakResponse })
          return true
        }

        reply(buildPendingVersionFollowup(pending))
        return true
      }

      const pendingPlatformHint = resolvePendingPlatformHint(pendingInputText, pending.candidates)
      if (
        pendingPlatformHint?.platform &&
        pendingPlatformHint.matches.length !== 1 &&
        isPacManArcadeFamilyRequest(pending.requestedTitle, pendingPlatformHint.platform)
      ) {
        const requestedTitle = displayRequestedChoiceTitle(pending.requestedTitle)
        const familyCandidates = await fetchPacManArcadeFamilyCandidates(requestedTitle, pendingPlatformHint.platform)
        if (familyCandidates.length > 0) {
          promptForLaunchSelection(familyCandidates, requestedTitle, { speakResponse })
          return true
        }
      }

      const pendingTitleHint = resolvePendingTitleHint(pendingInputText, pending.candidates, pending.requestedTitle)
      let pendingHint = pendingTitleHint || pendingPlatformHint
      if (pendingTitleHint?.matches?.length && pendingPlatformHint?.matches?.length) {
        const platformIds = new Set(pendingPlatformHint.matches.map(game => game?.id).filter(Boolean))
        const combinedMatches = pendingTitleHint.matches.filter(game => game?.id && platformIds.has(game.id))
        if (combinedMatches.length > 0) {
          pendingHint = {
            ...pendingTitleHint,
            matches: combinedMatches,
            platform: pendingPlatformHint.platform,
          }
        }
      }
      if (!pendingHint) {
        const heardTitle = describePendingHeardTitle(pendingInputText)
        if (heardTitle) {
          reply(buildPendingSafeMatchFailure(pending, heardTitle))
          return true
        }
        return false
      }

      if (pendingHint.matches.length === 0) {
        reply(buildPendingSafeMatchFailure(pending, pendingHint.heardTitle || describePendingHeardTitle(pendingInputText)))
        return true
      }

      if (pendingHint.matches.length === 1) {
        setPendingLaunchSelection(null)
        const launchCandidate = await hydrateLaunchCandidate(pendingHint.matches[0])
        await launchGame(launchCandidate)
        return true
      }

      if (pendingHint.matches.length > 1) {
        setPendingLaunchSelection({
          ...pending,
          candidates: pendingHint.matches,
          createdAt: Date.now()
        })
        const humanClarification =
          buildHumanPlatformClarification(pendingHint.matches) ||
          buildHumanTitleClarification(pendingHint.matches, pending.requestedTitle)
        if (humanClarification) {
          reply(humanClarification)
          return true
        }
        reply(`I narrowed that to ${pendingHint.matches.length} matches. Which one did you want?\n${formatCandidateList(pendingHint.matches)}`)
        return true
      }

      reply(`I do not see that platform in these choices. Pick a number from 1 to ${pending.candidates.length}, or say cancel.`)
      return true
    }

    const selected = pending.candidates[choiceIndex]
    if (!selected) {
      reply(`Pick a number from 1 to ${pending.candidates.length}, or say cancel.`)
      return true
    }

    setPendingLaunchSelection(null)
    const launchCandidate = await hydrateLaunchCandidate(selected)
    await launchGame(launchCandidate)
    return true
  }, [addAssistantMessage, fetchPacManArcadeFamilyCandidates, hydrateLaunchCandidate, launchGame, pendingLaunchSelection, promptForLaunchSelection])

  // Resolve game title via plugin, then launch
  const resolveAndLaunch = useCallback(async (title, filters = {}) => {
    const speakResponse = Boolean(filters.speakResponse)
    const reply = (text, context = 'game resolution') => {
      addAssistantMessage(text, { speak: speakResponse, context })
    }
    const trimmedTitle = (title || '').trim()
    if (!trimmedTitle) {
      reply('Tell me the game title and I will look it up.')
      return
    }

    const requireConfirmation = Boolean(filters.requireConfirmation)
    const searchLabel = filters.platform ? `${trimmedTitle} (${filters.platform})` : trimmedTitle
    setPendingLaunchSelection(null)
    setLoraState('processing')

    try {
      if (isPacManArcadeFamilyRequest(trimmedTitle, filters.platform)) {
        const platform = normalizeBrowsePlatform(filters.platform)
        const queryVariants = Array.from(new Set([
          trimmedTitle,
          trimmedTitle.replace(/-/g, ' '),
          trimmedTitle.replace(/\s+/g, '-')
        ].map(value => value.trim()).filter(Boolean)))
        const familyCandidates = []
        for (const query of queryVariants) {
          const params = new URLSearchParams({
            search: query,
            platform,
            limit: '25',
            [LORA_EXCLUDE_SPECIALIZED_PARAM.split('=')[0]]: LORA_EXCLUDE_SPECIALIZED_PARAM.split('=')[1]
          })
          const familyController = new AbortController()
          let familyTimedOut = false
          const familyTimeoutId = setTimeout(() => {
            familyTimedOut = true
            familyController.abort()
          }, LORA_LIBRARY_TIMEOUT_MS)
          let familyResponse
          try {
            familyResponse = await fetch(`${GATEWAY}${API_ENDPOINTS.GAMES}?${params.toString()}`, {
              headers: apiHeaders,
              signal: familyController.signal
            })
          } catch (err) {
            if (familyTimedOut) {
              console.error('[LoRa] Resolve family lookup timed out:', {
                query,
                platform,
                error: err?.message || err
              })
            }
            throw err
          } finally {
            clearTimeout(familyTimeoutId)
          }
          if (!familyResponse.ok) continue
          const familyPayload = await familyResponse.json().catch(() => null)
          const familyGames = Array.isArray(familyPayload)
            ? familyPayload
            : (Array.isArray(familyPayload?.games) ? familyPayload.games : [])
          familyCandidates.push(...familyGames)
        }
        const cleanFamily = filterPacManArcadeFamilyCandidates(familyCandidates)
        const canonicalPacManArcade = shouldPreferCanonicalPacManArcade(trimmedTitle, filters.platform, { requireConfirmation })
          ? selectCanonicalPacManArcadeCandidate(cleanFamily)
          : null
        if (canonicalPacManArcade) {
          const launchCandidate = await hydrateLaunchCandidate(canonicalPacManArcade)
          await launchGame(launchCandidate)
          return
        }
        if (cleanFamily.length > 1) {
          promptForLaunchSelection(cleanFamily, trimmedTitle, { speakResponse })
          return
        }
        if (cleanFamily.length === 1 && requireConfirmation) {
          promptForLaunchSelection(cleanFamily, trimmedTitle, { speakResponse })
          return
        }
      }

      const resolveController = new AbortController()
      let resolveTimedOut = false
      const resolveTimeoutId = setTimeout(() => {
        resolveTimedOut = true
        resolveController.abort()
      }, LORA_LIBRARY_TIMEOUT_MS)
      let response
      try {
        response = await fetch(`${GATEWAY}${API_ENDPOINTS.RESOLVE}`, {
          method: 'POST',
          headers: {
            ...apiHeaders,
            'Content-Type': 'application/json'
          },
          body: JSON.stringify({
            title: trimmedTitle,
            platform: filters.platform || undefined,
            year: filters.year || undefined,
            limit: 5
          }),
          signal: resolveController.signal
        })
      } catch (err) {
        if (resolveTimedOut) {
          console.error('[LoRa] Resolve request timed out:', err)
        }
        throw err
      } finally {
        clearTimeout(resolveTimeoutId)
      }

      const payload = await response.json().catch(() => ({}))
      if (!response.ok) {
        throw new Error(payload?.message || 'Failed to resolve game')
      }

      const normalizeCandidates = (result) => {
        if (Array.isArray(result)) return result
        if (result?.status === 'resolved' && result.game) return [result.game]
        if (result?.status === 'multiple_matches' && Array.isArray(result.suggestions)) return result.suggestions
        return []
      }

      if (Array.isArray(payload)) {
        if (payload.length === 0) {
          reply(`I could not find "${searchLabel}" in the library.`)
          return
        }
        if (payload.length === 1) {
          const only = payload[0]
          const exact = normalizeTitleForMatch(trimmedTitle) === normalizeTitleForMatch(only?.title)
          if (exact && !requireConfirmation) {
            await launchGame(only)
            return
          }
        }
        promptForLaunchSelection(payload, searchLabel, { speakResponse })
        return
      }

      if (payload.status === 'resolved' && payload.game) {
        const isExact = payload.source === 'cache_exact' ||
          normalizeTitleForMatch(trimmedTitle) === normalizeTitleForMatch(payload.game.title)
        const confidence = Number(payload.game.confidence || payload.confidence || 0)
        const isConfidentMatch = confidence > LORA_AUTO_LAUNCH_CONFIDENCE_FLOOR
        if (requireConfirmation) {
          promptForLaunchSelection([payload.game], searchLabel, { speakResponse })
          return
        }
        if (!isExact && !isConfidentMatch) {
          reply(`I heard "${trimmedTitle}" as ${payload.game.title}. Tell me the platform or year and I will launch the right one.`)
          return
        }
        await launchGame(payload.game)
        return
      }

      if (payload.status === 'multiple_matches') {
        const suggestions = Array.isArray(payload.suggestions) ? payload.suggestions : []
        if (suggestions.length === 0) {
          reply('I found multiple matches, but I could not display them cleanly.')
          return
        }
        promptForLaunchSelection(suggestions, searchLabel, { speakResponse })
        return
      }

      if (payload.status === 'platform_disambiguation') {
        const suggestions = Array.isArray(payload.suggestions) ? payload.suggestions : []
        const platformCandidates = suggestions.flatMap(group => Array.isArray(group?.games) ? group.games : [])
        if (platformCandidates.length) {
          promptForLaunchSelection(platformCandidates, trimmedTitle, {
            speakResponse,
            messageOverride: filters.platform
              ? buildUnavailablePlatformReply(trimmedTitle, filters.platform, platformCandidates)
              : ''
          })
          return
        }
        const platformPreview = suggestions.slice(0, 4).map((group) => {
          const platform = group?.platform || 'Unknown'
          const games = Array.isArray(group?.games) ? group.games : []
          const titles = games.slice(0, 2).map((game) => game?.title).filter(Boolean).join(', ')
          return titles ? `${platform}: ${titles}` : platform
        }).filter(Boolean).join('; ')
        const availableOn = Array.isArray(payload.available_on)
          ? payload.available_on.slice(0, 4).filter(Boolean).join(', ')
          : ''
        const detail = platformPreview || availableOn
        reply(`I found "${searchLabel}" on more than one platform${detail ? ` (${detail})` : ''}. Tell me the platform or year and I will launch the right one.`)
        return
      }

      if (payload.status === 'not_found') {
        reply(payload.message || `I could not find "${searchLabel}" in the library.`)
        return
      }

      const fallbackMatches = normalizeCandidates(payload)
      if (fallbackMatches.length) {
        if (fallbackMatches.length === 1) {
          const only = fallbackMatches[0]
          const exact = normalizeTitleForMatch(trimmedTitle) === normalizeTitleForMatch(only?.title)
          if (exact && !requireConfirmation) {
            await launchGame(only)
            return
          }
        }
        promptForLaunchSelection(fallbackMatches, searchLabel, { speakResponse })
        return
      }

      reply(`I could not find "${searchLabel}" in the library.`)
    } catch (err) {
      console.error('Resolve failed:', err)
      const errorDetail = sanitizeUiErrorMessage(err)
      reply(`I could not resolve that game: ${errorDetail}`)
    } finally {
      setLoraState('idle')
    }
  }, [addMessage, addAssistantMessage, hydrateLaunchCandidate, launchGame, apiHeaders, promptForLaunchSelection])

  // Assign to ref so voice callbacks can use it
  resolveAndLaunchRef.current = resolveAndLaunch

  // Voice recording toggle
  const toggleMic = useCallback(() => {
    if (isRecording) {
      stopVoiceRecording({ userInitiated: true })
    } else {
      // CRITICAL: Stop any TTS audio immediately to prevent echo
      stopSpeaking()
      startVoiceRecording()
    }
  }, [isRecording, startVoiceRecording, stopVoiceRecording])
  const micButtonState = getMicButtonState({
    isRecording,
    isBusy: isChatLoading || isTranscribing,
    isUnavailable: voiceWsConnected === false,
    busyReason: isTranscribing ? 'Transcribing...' : 'LoRa is responding',
    unavailableReason: voiceWarning || 'Voice connecting',
  })

  // Memoized toggle handlers to prevent re-renders
  const toggleChat = useCallback(() => {
    setChatOpen(prev => !prev)
  }, [])

  const toggleSubPanel = useCallback(() => {
    setSubPanelExpanded(prev => !prev)
  }, [])

  const closeChat = useCallback(() => {
    setChatOpen(false)
  }, [])

  const closeSubPanel = useCallback(() => {
    setSubPanelExpanded(false)
  }, [])

  const setTabRecent = useCallback(() => {
    setActiveTab('recent')
  }, [])

  const setTabStats = useCallback(() => {
    setActiveTab('stats')
  }, [])

  // Pagination handlers - memoized to prevent recreation on each render
  const goToPreviousPage = useCallback(() => {
    setCurrentPage(prev => Math.max(1, prev - 1))
  }, [])

  const goToNextPage = useCallback((maxPages) => {
    setCurrentPage(prev => Math.min(maxPages, prev + 1))
  }, [])

  // Reload handler for error state
  const handleReload = useCallback(() => {
    window.location.reload()
  }, [])

  // Memoized retry plugin check handler
  const retryPluginCheck = useCallback(() => {
    checkPluginHealth(true) // Force check, bypass cache
  }, [checkPluginHealth])

  // Memoized filter and input handlers to prevent re-renders
  const handleSearchQueryChange = useCallback((e) => {
    setSearchQuery(e.target.value)
  }, [])

  const handlePlatformFilterChange = useCallback((e) => {
    setPlatformFilter(e.target.value)
  }, [])

  const handleGenreFilterChange = useCallback((e) => {
    setGenreFilter(e.target.value)
  }, [])

  const handleYearFilterChange = useCallback((e) => {
    setYearFilter(e.target.value)
  }, [])

  const handleSortByChange = useCallback((e) => {
    const nextSortBy = e.target.value
    setSortBy(nextSortBy)
    setSortOrder(nextSortBy === 'year' ? 'desc' : 'asc')
  }, [])

  const handleClearAllFilters = useCallback(() => {
    // WHY(LORA-ALLGAMES-CLEAR-01): "All Games" used to leave search/year/sort
    // active while the UI implied an unfiltered library. Reset every filter
    // dimension so the label matches the data.
    setPlatformFilter(DEFAULT_LIBRARY_FILTERS.platform)
    setGenreFilter(DEFAULT_LIBRARY_FILTERS.genre)
    setYearFilter(DEFAULT_LIBRARY_FILTERS.year)
    setSortBy(DEFAULT_LIBRARY_FILTERS.sortBy)
    setSortOrder(DEFAULT_LIBRARY_FILTERS.sortOrder)
    setSearchQuery(DEFAULT_LIBRARY_FILTERS.searchQuery)
  }, [])

  const hasActiveLibraryFilters = (
    platformFilter !== DEFAULT_LIBRARY_FILTERS.platform ||
    genreFilter !== DEFAULT_LIBRARY_FILTERS.genre ||
    yearFilter !== DEFAULT_LIBRARY_FILTERS.year ||
    sortBy !== DEFAULT_LIBRARY_FILTERS.sortBy ||
    sortOrder !== DEFAULT_LIBRARY_FILTERS.sortOrder ||
    searchQuery !== DEFAULT_LIBRARY_FILTERS.searchQuery
  )

  const handleInputChange = useCallback((e) => {
    setInput(e.target.value)
  }, [])

  // Get unique platforms, genres, and decades for filters - memoized to avoid recreating arrays
  const platformsForFilter = useMemo(() => ['All', ...(platforms || [])], [platforms])
  const genresForFilter = useMemo(() => ['All', ...(genres || [])], [genres])
  const decades = useMemo(() => ['All', '1970s', '1980s', '1990s', '2000s', '2010s', '2020s'], [])
  const platformInventoryContext = useMemo(() => ({
    count: Array.isArray(platforms) ? platforms.length : 0,
    platforms: Array.isArray(platforms) ? platforms.slice(0, 80) : [],
    source: 'launchbox-platforms-endpoint',
    excludeLoraSpecialized: true
  }), [platforms])

  // Memoize voice bars array to avoid recreation on each render
  const voiceBars = useMemo(() => [...Array(8)], [])

  // Memoized styles to prevent recreation on each render
  const memoizedStyles = useMemo(() => ({
    hiddenDisplay: { display: 'none' },
    stopIcon: { fontSize: '20px' },
    micIcon: { width: '28px', height: '28px' },
    voiceBarDelays: Array.from({ length: 8 }, (_, i) => ({ animationDelay: `${i * 0.1}s` }))
  }), [])

  // Games visible on the current server page
  // NOTE(LORA-11): libraryResultsStale is declared above the warmup effects (~line 1511)
  // so the tick/retry effects can also read it. Same const, hoisted for scope.
  // WHY(LORA-14): stale no longer blanks the list — the previous page stays
  // visible (dimmed, pointer-locked via lora-carousel--refreshing) while the
  // fresh page loads, so search/filter changes refresh in place instead of
  // flashing an empty grid. Stale selection is still guarded separately, and
  // the LORA-11 restart gates still blank via warmup/error blocking screens.
  const visibleGames = useMemo(
    () => (games || []),
    [games]
  )

  const totalPages = Math.max(1, Math.ceil((totalGames || 0) / GAMES_PER_PAGE))

  // Reset to page 1 when filters change
  useEffect(() => {
    setCurrentPage(1)
    setSelectedGameIndex(0)
  }, [platformFilter, genreFilter, yearFilter, sortBy, sortOrder, debouncedSearchQuery])

  useEffect(() => {
    if (isLoRaExcludedPlatform(platformFilter)) {
      setPlatformFilter('All')
    }
  }, [platformFilter])

  // Ctrl+F keyboard shortcut to focus search
  useEffect(() => {
    const handleKeyDown = (e) => {
      if ((e.ctrlKey || e.metaKey) && e.key === 'f') {
        e.preventDefault()
        // Expand panel if collapsed
        if (!subPanelExpanded) {
          setSubPanelExpanded(true)
        }
        // Focus search after a tick to ensure panel is visible
        setTimeout(() => {
          searchInputRef.current?.focus()
        }, 50)
      }
    }
    window.addEventListener('keydown', handleKeyDown)
    return () => window.removeEventListener('keydown', handleKeyDown)
  }, [subPanelExpanded])

  // Random game selector
  const selectRandomGame = useCallback(async () => {
    const platformScope = platformFilter || 'All'

    try {
      const params = new URLSearchParams()
      params.set('exclude_lora_specialized', '1')
      if (platformScope !== 'All') {
        params.set('platform', platformScope)
      }

      const url = `${GATEWAY}${LOCAL_LAUNCHBOX_API}/random${params.toString() ? `?${params.toString()}` : ''}`
      const randomController = new AbortController()
      let randomTimedOut = false
      const randomTimeoutId = setTimeout(() => {
        randomTimedOut = true
        randomController.abort()
      }, LORA_LIBRARY_TIMEOUT_MS)
      let response
      try {
        response = await fetch(url, {
          headers: apiHeaders,
          signal: randomController.signal
        })
      } catch (error) {
        if (randomTimedOut) {
          console.warn('[LoRa] Random game lookup timed out; falling back to loaded games:', error)
        }
        throw error
      } finally {
        clearTimeout(randomTimeoutId)
      }
      if (!response.ok) {
        throw new Error(`API Error: ${response.status} ${response.statusText}`)
      }

      const randomGame = await response.json()
      if (!randomGame || !randomGame.id) {
        throw new Error('No random game returned')
      }

      addMessage(`\uD83C\uDFB2 Random selection for ${scoreProfileName}: ${randomGame.title} (${randomGame.year || 'Unknown'})`, 'assistant')
      setLoraState('launching')
      setTimeout(() => {
        launchGame(randomGame)
      }, 1000)
      return
    } catch (err) {
      console.warn('[LoRa] Random game lookup failed; falling back to loaded games:', err)
      // Fallback: pick from currently loaded page
      const candidates = visibleGames.length > 0 ? visibleGames : games
      if (!candidates || candidates.length === 0) {
        addMessage('\u274C No games available for random selection.', 'assistant')
        return
      }
      const fallback = candidates[Math.floor(Math.random() * candidates.length)]
      if (!fallback) {
        addMessage('\u274C Failed to select a random game. Please try again.', 'assistant')
        return
      }
      addMessage(`\uD83C\uDFB2 Random selection for ${scoreProfileName}: ${fallback.title} (${fallback.year || 'Unknown'})`, 'assistant')
      setLoraState('launching')
      setTimeout(() => {
        launchGame(fallback)
      }, 1000)
    }
  }, [platformFilter, visibleGames, games, apiHeaders, addMessage, launchGame, scoreProfileName])

  // Launch native LaunchBox/Big Box frontend (fire-and-forget for instant UI response)
  const launchPegasus = useCallback(() => {
    // Immediate UI feedback - don't wait for API
    const startToast = buildBigBoxLaunchStartToast()
    showToast(startToast.message, startToast.durationMs)
    addMessage('Launching Big Box...', 'assistant')

    const pegasusController = new AbortController()
    let pegasusTimedOut = false
    const pegasusTimeoutId = setTimeout(() => {
      pegasusTimedOut = true
      pegasusController.abort()
    }, LORA_LAUNCH_TIMEOUT_MS)

    // Big Box takes over the screen on success; the timeout only surfaces a dead gateway.
    fetch(`${GATEWAY}/api/launchbox/frontend/launchbox/launch`, {
      method: 'POST',
      headers: {
        'Content-Type': 'application/json',
        'x-device-id': deviceId,
        'x-panel': 'launchbox'
      },
      signal: pegasusController.signal
    }).then(response => {
      if (!response.ok) {
        response.json().catch(() => ({})).then(data => {
          const failureToast = buildBigBoxLaunchFailureToast()
          showToast(failureToast.message, failureToast.durationMs)
          console.warn('[LoRa] Big Box launch backend returned failure:', data)
          addMessage(`\u274C Failed to launch Big Box: ${sanitizeUiErrorMessage(data)}`, 'assistant')
        })
        return
      }
      response.json().catch(() => ({})).then(data => {
        const responseToast = buildBigBoxLaunchResponseToast(data)
        if (responseToast) showToast(responseToast.message, responseToast.durationMs)
      })
      // Success case: Big Box is launching, no need for confirmation message
      // (it takes over the screen anyway)
    }).catch(err => {
      const failureToast = buildBigBoxLaunchFailureToast()
      showToast(failureToast.message, failureToast.durationMs)
      if (pegasusTimedOut) {
        console.error('[LoRa] Big Box launch request timed out:', err)
      } else {
        console.error('[LoRa] Big Box launch request failed:', err)
      }
      addMessage(`\u274C Failed to launch Big Box: ${sanitizeUiErrorMessage(err)}`, 'assistant')
    }).finally(() => {
      clearTimeout(pegasusTimeoutId)
    })
  }, [addMessage, deviceId, showToast])

  // Enforce LoRa's voice-write policy for a single capability action. Browsing
  // and launching games are allowed by voice; permanent writes (shader
  // apply/revert/delete, diagnostics autofix/redetect, image refresh) are
  // chat-only. The BACKEND reject_voice_write guard (launchbox.py) is the
  // authoritative boundary; this client check exists so a voice turn gets an
  // immediate, friendly explanation instead of a raw 403.
  const handleLoraCapabilityAction = useCallback(async (action, params = {}) => {
    const actionName = String(action || '').trim().toLowerCase()
    const turnMode = String(params.mode || 'chat').trim().toLowerCase()
    console.log(`[LoRa] Capability action: ${actionName} (mode: ${turnMode})`)

    if (turnMode === 'voice' && LORA_WRITABLE_ACTIONS.has(actionName)) {
      return {
        success: false,
        result: {
          blocked: true,
          message: 'That change is chat-only for safety. Switch to the chat panel to confirm it.',
        },
      }
    }

    return { success: true, result: { blocked: false } }
  }, [])

  // AI chat message handler
  const sendMessage = useCallback(async () => {
    const text = input.trim()
    if (!text) return

    // Cancel any ongoing TTS to prevent overlap
    try {
      stopSpeaking()
    } catch (error) {
      console.debug('[LaunchBox TTS] stopSpeaking failed before chat send:', error.message)
    }

    addMessage(text, 'user')
    setInput('')
    setLoraState('processing')
    setIsChatLoading(true)

    try {
      const launchClassificationText = normalizeSpokenLaunchText(text) || text
      if (await handlePendingLaunchInput(launchClassificationText)) {
        return
      }

      const launchIntent = parseLaunchIntent(launchClassificationText)
      if (launchIntent) {
        setPendingLaunchSelection(null)
        await resolveAndLaunch(launchIntent.title, { platform: launchIntent.platform })
        return
      }

      const bareResolveIntent = parseBareConversationalResolveIntent(launchClassificationText)
      if (bareResolveIntent) {
        setPendingLaunchSelection(null)
        await resolveAndLaunch(bareResolveIntent.title, {
          platform: bareResolveIntent.platform,
          requireConfirmation: bareResolveIntent.requireConfirmation
        })
        return
      }

      // Chat profile is separate from score attribution (defaults to Vicky)
      const profileId = chatProfileId
      const profileName = chatProfileName

      const response = await fetch(`${GATEWAY}${CHAT_ENDPOINT}`, {
        method: 'POST',
        headers: {
          'Content-Type': 'application/json',
          'x-device-id': deviceId,
          'x-panel': 'launchbox',
          'x-scope': 'state',
          'x-user-profile': profileId,
          'x-user-name': profileName
        },
        body: JSON.stringify({
          messages: [{ role: 'user', content: text }],
          cabinet_id: deviceId,
          extraContext: {
            profile: {
              id: profileId,
              name: profileName,
              source: chatProfileSource
            },
            currentFilters: {
              genre: genreFilter,
              platform: platformFilter,
              decade: yearFilter,
              sortBy: sortBy,
              search: searchQuery
            },
            availableGames: totalGames,
            totalGames: totalGames,
            stats: stats,
            platformInventory: platformInventoryContext,
            handoff: handoffContextRef.current,
            directLaunch: {
              allowRetroArch,
              directRetroArchEnabled
            }
          },
        })
      })

      if (!response.ok) {
        throw new Error(`AI chat failed: ${response.status}`)
      }

      const result = await response.json()

      if (result.reply) {
        addMessage(result.reply, 'assistant')
        speakAsLora(result.reply).catch(err => {
          reportLoraVoiceFailure(err, 'chat response')
        })

        // If a game was launched, update UI state
        if (result.game_launched) {
          setLoraState('launching')
          setTimeout(() => setLoraState('idle'), 2000)
        }

        // Handle shader preview/tool results
        maybeHandleShaderToolCalls(result.tool_calls_made, result.reply)
      } else {
        const errorMsg = 'Sorry, I had trouble processing that request.'
        addMessage(errorMsg, 'assistant')
        speakAsLora(errorMsg).catch(err => {
          reportLoraVoiceFailure(err, 'chat error response')
        })
      }
    } catch (error) {
      console.error('[LaunchBox AI] Error:', error)
      const errorMsg = sanitizeUiErrorMessage(error)
      addMessage(errorMsg, 'assistant')
      speakAsLora(errorMsg).catch(err => {
        reportLoraVoiceFailure(err, 'chat error response')
      })
    } finally {
      setLoraState('idle')
      setIsChatLoading(false)
    }
  }, [input, addMessage, resolveAndLaunch, handlePendingLaunchInput, genreFilter, platformFilter, yearFilter, sortBy, searchQuery, totalGames, stats, platformInventoryContext, allowRetroArch, directRetroArchEnabled, chatProfileId, chatProfileName, chatProfileSource, deviceId, reportLoraVoiceFailure])

  // Helper function to send message with custom text (for voice transcription)
  const sendMessageWithText = useCallback(async (text) => {
    if (!text || !text.trim()) return

    // Cancel any ongoing TTS to prevent overlap
    try {
      stopSpeaking()
    } catch (error) {
      console.debug('[LaunchBox TTS] stopSpeaking failed before voice send:', error.message)
    }

    const messageText = text.trim()
    addMessage(messageText, 'user')
    setLoraState('processing')
    setIsChatLoading(true)

    try {
      const launchClassificationText = normalizeSpokenLaunchText(messageText) || messageText
      if (await handlePendingLaunchInput(launchClassificationText, { speakResponse: true })) {
        return
      }

      const launchIntent = parseLaunchIntent(launchClassificationText)
      if (launchIntent) {
        setPendingLaunchSelection(null)
        const requiresPacManFamilyCheck = isBarePacManLaunchIntent(launchIntent)
        await resolveAndLaunch(launchIntent.title, {
          platform: launchIntent.platform || (requiresPacManFamilyCheck ? 'Arcade MAME' : undefined),
          requireConfirmation: requiresPacManFamilyCheck,
          speakResponse: true
        })
        return
      }

      const bareResolveIntent = parseBareConversationalResolveIntent(launchClassificationText)
      if (bareResolveIntent) {
        setPendingLaunchSelection(null)
        await resolveAndLaunch(bareResolveIntent.title, {
          platform: bareResolveIntent.platform,
          requireConfirmation: bareResolveIntent.requireConfirmation,
          speakResponse: true
        })
        return
      }

      // Chat profile is separate from score attribution (defaults to Vicky)
      const profileId = chatProfileId
      const profileName = chatProfileName

      const response = await fetch(`${GATEWAY}${CHAT_ENDPOINT}`, {
        method: 'POST',
        headers: {
          'Content-Type': 'application/json',
          'x-device-id': deviceId,
          'x-panel': 'launchbox',
          'x-scope': 'state',
          'x-input-source': 'voice',
          'x-user-profile': profileId,
          'x-user-name': profileName
        },
        body: JSON.stringify({
          input_source: 'voice',
          messages: [{ role: 'user', content: messageText }],
          cabinet_id: deviceId,
          extraContext: {
            profile: {
              id: profileId,
              name: profileName,
              source: chatProfileSource
            },
            currentFilters: {
              genre: genreFilter,
              platform: platformFilter,
              decade: yearFilter,
              sortBy: sortBy,
              search: searchQuery
            },
            availableGames: totalGames,
            totalGames: totalGames,
            stats: stats,
            platformInventory: platformInventoryContext,
            handoff: handoffContextRef.current,
            directLaunch: {
              allowRetroArch,
              directRetroArchEnabled
            }
          },
        })
      })

      if (!response.ok) {
        throw new Error(`AI chat failed: ${response.status}`)
      }

      const result = await response.json()

      if (result.reply) {
        addMessage(result.reply, 'assistant')

        // Speak the response since user used voice input
        speakAsLora(result.reply, { allowRapidRepeat: true }).catch(err => {
          reportLoraVoiceFailure(err, 'voice chat response')
        })

        if (result.game_launched) {
          setLoraState('launching')
          setTimeout(() => setLoraState('idle'), 2000)
        }

        // Voice turns may browse and launch, but a permanent shader write
        // (apply/remove) is chat-only. Gate the shader tool-call handler through
        // the capability guard so a voice turn can never apply or remove a
        // shader, mirroring the authoritative backend reject_voice_write guard.
        // TODO(lora-v2): extend this gate to the diagnostics autofix/redetect and
        // image refresh capabilities once the gateway tags tool calls with a
        // capability id; today only manage_shader surfaces as a client tool call.
        const writableShaderCall = (result.tool_calls_made || []).find(
          (toolCall) => toolCall?.name === 'manage_shader'
            && (toolCall.input?.action === 'apply' || toolCall.input?.action === 'remove')
        )
        const shaderDecision = writableShaderCall
          ? await handleLoraCapabilityAction(writableShaderCall.input.action, { mode: 'voice', capabilityId: 'lora.shader' })
          : { success: true }
        if (shaderDecision.success) {
          maybeHandleShaderToolCalls(result.tool_calls_made, result.reply)
        } else {
          addMessage(shaderDecision.result.message, 'assistant')
        }
      } else {
        const errorMsg = 'Sorry, I had trouble processing that request.'
        addMessage(errorMsg, 'assistant')
        speakAsLora(errorMsg, { allowRapidRepeat: true }).catch(err => {
          reportLoraVoiceFailure(err, 'voice chat error response')
        })
      }
    } catch (error) {
      console.error('[LaunchBox AI] Error:', error)
      const errorMsg = sanitizeUiErrorMessage(error)
      addMessage(errorMsg, 'assistant')
      speakAsLora(errorMsg, { allowRapidRepeat: true }).catch(err => {
        reportLoraVoiceFailure(err, 'voice chat error response')
      })
    } finally {
      setLoraState('idle')
      setIsChatLoading(false)
      setInput('') // Clear input after sending
    }
  }, [addMessage, resolveAndLaunch, handlePendingLaunchInput, genreFilter, platformFilter, yearFilter, sortBy, searchQuery, totalGames, stats, platformInventoryContext, allowRetroArch, directRetroArchEnabled, chatProfileId, chatProfileName, chatProfileSource, deviceId, reportLoraVoiceFailure, handleLoraCapabilityAction])

  // Assign to ref so it can be called from voice callbacks
  useEffect(() => {
    sendMessageWithTextRef.current = sendMessageWithText
  }, [sendMessageWithText])

  // Stop any ongoing TTS when this panel unmounts
  useEffect(() => () => {
    try {
      stopSpeaking()
    } catch (error) {
      // Best-effort cleanup only; unmount must not block navigation.
      console.debug('[LaunchBox TTS] stopSpeaking failed during unmount:', error.message)
    }
  }, [])

  // Handoff effect (handles Dewey -> LaunchBox context handoff)
  useEffect(() => {
    const urlParams = new URLSearchParams(window.location.search)
    if (urlParams.has('nohandoff')) return undefined

    const parsedHandoff = parseJsonParam(urlParams.get('handoff')) || {}
    const urlHandoff = normalizeLoraHandoff({
      ...parsedHandoff,
      topic: urlParams.get('context') || parsedHandoff.topic || parsedHandoff.summary || '',
      title: urlParams.get('title') || parsedHandoff.title || '',
      platform: urlParams.get('platform') || parsedHandoff.platform || ''
    })
    const handoffKey = buildHandoffKey(urlHandoff)
    if (!handoffKey || handoffProcessedRef.current === handoffKey) return undefined

    handoffProcessedRef.current = handoffKey
    let cancelled = false

    ;(async () => {
      let mergedHandoff = urlHandoff
      try {
        const response = await fetch(`${GATEWAY}/api/local/dewey/handoff/launchbox`, {
          method: 'GET',
          headers: {
            'Content-Type': 'application/json',
            'x-device-id': window?.AA_DEVICE_ID ?? 'cabinet-001',
            'x-panel': 'launchbox',
            'x-scope': 'state'
          }
        })
        const text = await response.text()
        const data = text ? JSON.parse(text) : null
        const persisted = normalizeLoraHandoff(data?.handoff || null)
        if (persisted && buildHandoffKey(persisted) === handoffKey) {
          mergedHandoff = {
            ...urlHandoff,
            ...persisted,
            title: persisted.title || urlHandoff.title,
            platform: persisted.platform || urlHandoff.platform,
            topic: persisted.topic || urlHandoff.topic,
            summary: persisted.summary || urlHandoff.summary
          }
        }
      } catch (error) {
        console.warn('[LaunchBox] Handoff fetch failed; using URL handoff only:', error.message)
      }

      try {
        mergedHandoff = await lookupHandoffLibraryEntry(mergedHandoff, deviceId)
      } catch (error) {
        console.warn('[LaunchBox] Handoff library lookup failed:', error.message)
      }

      if (cancelled) return
      handoffContextRef.current = mergedHandoff
      const welcomeMsg = buildHandoffGreeting(mergedHandoff)
      setMessages(prev => {
        const withoutDefault = prev.filter((msg, index) =>
          !(index === 0 && msg?.role === 'assistant' && msg?.text === DEFAULT_LORA_GREETING)
        )
        if (withoutDefault.some(msg => msg?.handoffKey === handoffKey)) return withoutDefault
        return [...withoutDefault, { role: 'assistant', text: welcomeMsg, handoffKey }]
      })
      setChatOpen(true)
      speakAssistantText(welcomeMsg, 'Dewey handoff')
    })()

    return () => {
      cancelled = true
    }
  }, [deviceId, speakAssistantText])

  // Memoized keypress handler for input fields (must be after sendMessage)
  const handleInputKeyPress = useCallback((e) => {
    if (e.key === 'Enter') {
      sendMessage()
    }
  }, [sendMessage])

  // Format relative time - memoized to avoid recalculating for every game
  const formatRelativeTime = useCallback((date) => {
    // Handle undefined or invalid dates
    if (!date) return 'Never played'

    // Convert to Date object if it's a string
    const dateObj = date instanceof Date ? date : new Date(date)

    // Check if date is valid
    if (isNaN(dateObj.getTime())) return 'Invalid date'

    const now = Date.now()
    const diff = now - dateObj.getTime()
    const hours = Math.floor(diff / (1000 * 60 * 60))
    const days = Math.floor(diff / (1000 * 60 * 60 * 24))

    if (hours < 1) return 'Just now'
    if (hours < 24) return `${hours}h ago`
    return `${days} day${days > 1 ? 's' : ''} ago`
  }, [])

  // Auto-scroll chat to bottom
  useEffect(() => {
    if (chatMessagesRef.current) {
      chatMessagesRef.current.scrollTop = chatMessagesRef.current.scrollHeight
    }
  }, [messages])

  // Status badge text - memoized to avoid recreating objects
  const statusText = useMemo(() => ({
    idle: 'Ready',
    listening: 'Listening...',
    processing: 'Thinking...',
    launching: 'Launching'
  }[loraState]), [loraState])

  const statusColor = useMemo(() => ({
    idle: 'status-ready',
    listening: 'status-listening',
    processing: 'status-processing',
    launching: 'status-launching'
  }[loraState]), [loraState])

  // Selected game for hero display
  const selectedGame = useMemo(() => {
    if (libraryResultsStale || !games || games.length === 0) return null
    return games[selectedGameIndex % games.length] || games[0]
  }, [games, selectedGameIndex, libraryResultsStale])

  // /cache/status returns parser.last_loaded_at as Unix seconds (0 = never loaded).
  const parserLoadedSeconds = Number(cacheStatus?.parser?.last_loaded_at || 0)
  const cacheLastUpdated = parserLoadedSeconds > 0 ? parserLoadedSeconds * 1000 : null
  const cacheIsStale = useMemo(() => {
    if (!cacheLastUpdated) return false
    return ((Date.now() - cacheLastUpdated) / 1000) > STALE_THRESHOLD_SECS
  }, [cacheLastUpdated])

  const directLaunchText = useMemo(() => {
    if (directRetroArchEnabled === null) return 'Direct Launch Unknown'
    return directRetroArchEnabled ? 'Direct Launch Enabled' : 'Direct Launch Disabled'
  }, [directRetroArchEnabled])

  const libraryCards = useMemo(() => visibleGames, [visibleGames])
  // In-place refresh state: previous results stay on screen but locked while
  // the next page/search result is fetching (LORA-14).
  const libraryRefreshing = libraryResultsStale && loading
  const currentRangeStart = totalGames === 0 ? 0 : ((currentPage - 1) * GAMES_PER_PAGE) + 1
  const currentRangeEnd = totalGames === 0 ? 0 : Math.min(totalGames, currentPage * GAMES_PER_PAGE)
  const subpanelModeLabel = activeTab === 'stats' ? 'Quick Stats' : 'Recent'
  const shellStatus = pluginAvailable ? 'online' : 'degraded'
  const warmupElapsedSeconds = useMemo(() => getWarmupElapsedSeconds(startupWarmup), [startupWarmup, startupTick])
  const warmupCountdownSeconds = useMemo(() => getWarmupCountdownSeconds(startupWarmup), [startupWarmup, startupTick])
  const warmupProgressPercent = useMemo(() => {
    if (!startupWarmup) return 0
    const elapsed = Math.min(LORA_STARTUP_COUNTDOWN_SECONDS, warmupElapsedSeconds)
    return Math.max(8, Math.round((elapsed / LORA_STARTUP_COUNTDOWN_SECONDS) * 100))
  }, [startupWarmup, warmupElapsedSeconds])
  const warmupPhaseText = useMemo(() => {
    if (!startupWarmup) return ''
    if (startupWarmup.status === 'unreachable') return 'Waiting for the backend listener...'
    if (warmupCountdownSeconds <= 0) return 'Final checks are running now...'
    if (warmupCountdownSeconds <= 10) return 'Indexing the last library details...'
    if (warmupCountdownSeconds <= 20) return 'Loading LaunchBox games and metadata...'
    return 'Powering up LoRa and checking the cabinet library...'
  }, [startupWarmup, warmupCountdownSeconds])
  const displayStatusText = startupWarmup && !hasLoadedOnce ? 'Getting Ready' : statusText
  const displayStatusColor = startupWarmup && !hasLoadedOnce ? 'status-processing' : statusColor
  const voiceReliabilityText = voiceWarning || (voiceWsConnected ? 'Voice connected' : 'Voice connecting')
  const voiceReliabilityClass = voiceWarning || !voiceWsConnected ? 'is-stale' : 'is-fresh'
  const heroTag = selectedGame?.genre || selectedGame?.platform || 'Featured Game'
  const heroMeta = [
    selectedGame?.platform,
    selectedGame?.year,
    selectedGame?.genre,
  ].filter(Boolean).join(' • ')

  const shellHeaderActions = (
    <div className="lora-shell-actions" aria-hidden="true">
      <span className={`lora-shell-pill ${displayStatusColor}`}>{displayStatusText}</span>
      <span className={`lora-shell-pill ${voiceReliabilityClass}`}>{voiceReliabilityText}</span>
      <span className={`lora-shell-pill ${cacheIsStale ? 'is-stale' : 'is-fresh'}`}>
        {cacheIsStale ? 'Cache Stale' : 'Cache Fresh'}
      </span>
    </div>
  )

  const renderPanelFrame = (content) => (
    <PanelShell
      title={LORA_PERSONA.name}
      subtitle="Cinematic library and launch surface"
      status={shellStatus}
      headerActions={shellHeaderActions}
      className="lora-panel-shell"
      bodyClassName="lora-panel-shell-body"
    >
      {content}
    </PanelShell>
  )

  // WHY(LORA-14, Greg bench 2026-07-03): the full-screen loader may only take
  // over before the FIRST successful load. After that, a stale page key (typing
  // in search, changing filters) refreshes in place — unmounting the panel here
  // destroyed the search input and ate a keystroke's focus every debounce.
  // Backend-restart recovery is untouched: showWarmupLoad / showStartupProblem /
  // showBlockingError below still blank on stale exactly as LORA-11 requires.
  const showBlockingLoad = loading && !hasLoadedOnce
  // WHY(LORA-11): showWarmupLoad and showStartupProblem gain the same
  // stale symmetry a303c83 gave showBlockingLoad and showBlockingError.
  // Without this, a post-first-load backend restart strands a blank panel
  // because the warmup countdown never renders.
  const showWarmupLoad = startupWarmup && (!hasLoadedOnce || libraryResultsStale) && startupWarmup.status !== 'error'
  const showStartupProblem = startupWarmup && (!hasLoadedOnce || libraryResultsStale) && startupWarmup.status === 'error'
  const showBlockingError = error && (!hasLoadedOnce || libraryResultsStale)

  if (showWarmupLoad) {
    return renderPanelFrame(
      <div className="lora-cinematic">
        <div className="lora-startup-state">
          <div className="lora-startup-countdown" aria-label="LoRa startup countdown">
            <span>{warmupCountdownSeconds > 0 ? warmupCountdownSeconds : 'Soon'}</span>
            <small>{warmupCountdownSeconds > 0 ? 'seconds' : 'ready'}</small>
          </div>
          <p className="lora-error-title">LoRa is getting the library ready</p>
          <p className="lora-error-msg">
            Cold start is in progress. The game library will open automatically when the backend is ready.
          </p>
          <div className="lora-startup-progress" aria-hidden="true">
            <span style={{ width: `${warmupProgressPercent}%` }} />
          </div>
          <p className="lora-startup-phase">{warmupPhaseText}</p>
        </div>
      </div>
    )
  }

  if (showStartupProblem) {
    return renderPanelFrame(
      <div className="lora-cinematic">
        <div className="lora-error-state">
          <p className="lora-error-title">LoRa startup needs attention</p>
          <p className="lora-error-msg">{startupWarmup.startupError || 'The backend reported a startup problem.'}</p>
          <button className="lora-retry-btn" onClick={handleReload}>
            Retry
          </button>
        </div>
      </div>
    )
  }

  // Show loading state
  if (showBlockingLoad) {
    return renderPanelFrame(
      <div className="lora-cinematic">
        <div className="lora-loading-state">
          <div className="lora-loading-spinner" />
          <p className="lora-error-title">Loading game library...</p>
          <p className="lora-error-msg">This may take a few seconds if parsing XML files...</p>
        </div>
      </div>
    )
  }

  // Show error state
  if (showBlockingError) {
    return renderPanelFrame(
      <div className="lora-cinematic">
        <div className="lora-error-state">
          {error.includes('ECONNREFUSED') || error.includes('Failed to fetch') ? (
            <>
              <p className="lora-error-title">{'\u23F3'} Arcade Assistant is starting up...</p>
              <p className="lora-error-msg">The backend is still loading. This usually takes 10-30 seconds on startup.</p>
            </>
          ) : error.includes('LaunchBox path not found') ? (
            <>
              <p className="lora-error-title">{'\uD83D\uDCC2'} LaunchBox Not Found</p>
              <p className="lora-error-msg">{error}</p>
            </>
          ) : (
            <>
              <p className="lora-error-title">LoRa could not load the game library yet</p>
              <p className="lora-error-msg">{error}</p>
            </>
          )}
          <button className="lora-retry-btn" onClick={handleReload}>
            Retry
          </button>
        </div>
      </div>
    )
  }

  return renderPanelFrame(
    <div className={`lora-cinematic ${chatOpen ? 'chat-open' : ''}`}>
      {/* Cinematic Background */}
      <div className="lora-bg-cinematic">
        <img src="/lora-hero.png" alt="" />
        <div className="lora-bg-scrim-bottom" />
        <div className="lora-bg-scrim-left" />
      </div>

      {/* Main Canvas */}
      <div className="lora-canvas">
        {/* Header Bar */}
        <div className="lora-header-bar">
          <div className="lora-brand">
            <div>
              <span className="lora-brand-title">{LORA_PERSONA.name}</span>
              <div className="lora-top-nav">
                <button type="button" className="lora-top-link active">Library</button>
              </div>
            </div>
          </div>
          <div className="lora-header-controls">
            <label className="lora-search-bar">
              <span className="lora-search-icon">⌕</span>
              <input
                ref={searchInputRef}
                type="text"
                value={searchQuery}
                onChange={handleSearchQueryChange}
                placeholder="SEARCH DATABASE"
                aria-label="Search LaunchBox library"
              />
            </label>
            <div className={`lora-status-pill ${statusColor}`}>
              <span className={`lora-status-dot ${loraState === 'idle' ? 'ready' : loraState}`} />
              {statusText}
            </div>
            <button
              className="lora-header-btn"
              onClick={refreshLibrary}
              title="Refresh library"
              aria-label="Refresh library"
            >
              {'\u21BB'}
            </button>
            <button
              className="lora-header-btn"
              onClick={selectRandomGame}
              title="Random Game"
              aria-label="Random game"
            >
              {'\uD83C\uDFB2'}
            </button>
            <button
              className="lora-header-btn"
              onClick={launchPegasus}
              title="Launch Big Box"
              aria-label="Launch Big Box"
            >
              <span className="lora-header-btn-glyph">LB</span>
            </button>
            <button
              className={`lora-header-btn ${chatOpen ? 'active' : ''}`}
              onClick={toggleChat}
              title="Chat with LoRa"
              aria-label="Toggle chat"
            >
              {'\uD83D\uDCAC'}
              {!chatOpen && <span className="lora-chat-badge">!</span>}
            </button>
            <div className="lora-brand-logo-wrap">
              <img src="/lora-avatar.jpeg" alt={chatProfileName} className="lora-brand-logo" />
            </div>
          </div>
        </div>

        {/* Content Body: Sidebar + Main */}
        <div className="lora-content-body">
          <div className="lora-icon-rail">
            <button type="button" className="lora-rail-btn" aria-label="Home">⌂</button>
            <button type="button" className="lora-rail-btn active" aria-label="Library">{'\uD83C\uDFAE'}</button>
            <button type="button" className={`lora-rail-btn ${chatOpen ? 'active' : ''}`} onClick={toggleChat} aria-label="Chat with LoRa">{'\uD83D\uDCAC'}</button>
            <div className="lora-rail-spacer" />
            <button type="button" className="lora-rail-btn power" onClick={launchPegasus} aria-label="Launch Big Box">LB</button>
          </div>
          {/* Category Sidebar */}
          <div className="lora-sidebar" ref={sidebarRef} tabIndex={-1}>
            <div className="lora-sidebar-title">Platforms</div>
            <button
              className={`lora-sidebar-item ${!hasActiveLibraryFilters ? 'active' : ''}`}
              onClick={handleClearAllFilters}
            >
              <span className="sidebar-icon">{'\uD83C\uDFAE'}</span>
              All Games
              <span className="sidebar-count">{totalGames}</span>
            </button>
            {(platforms || []).map(plat => (
              <button
                key={plat}
                className={`lora-sidebar-item ${platformFilter === plat ? 'active' : ''}`}
                onClick={() => setPlatformFilter(plat)}
              >
                <span className="sidebar-icon">{'\uD83D\uDCBF'}</span>
                {plat}
              </button>
            ))}
          </div>

          {/* Main Content Area */}
          <div className="lora-main">
            {/* Hero Section */}
            {selectedGame && (
              <div className="lora-hero">
                <div className="lora-hero-tag">
                  {selectedGame.genre || selectedGame.platform || 'Game'}
                </div>
                <h2 className="lora-hero-title">
                  {selectedGame.title.length > 20
                    ? <>{selectedGame.title.substring(0, Math.ceil(selectedGame.title.length / 2))} <span className="accent">{selectedGame.title.substring(Math.ceil(selectedGame.title.length / 2))}</span></>
                    : <>{selectedGame.title}</>
                  }
                </h2>
                <p className="lora-hero-meta">{heroMeta || 'Featured game ready to launch'}</p>
                <div className="lora-hero-actions">
                  <button
                    className="lora-btn-launch"
                    onClick={() => launchGame(selectedGame)}
                    disabled={!canLaunchHere(selectedGame) || isLockActive}
                    aria-label={`Launch ${selectedGame.title}`}
                  >
                    {'\u25B6'} Launch Game
                  </button>
                  <button
                    className="lora-btn-details"
                    onClick={() => {
                      addMessage(`Tell me about ${selectedGame.title}`, 'user')
                      setChatOpen(true)
                      sendMessageWithText(`Tell me about ${selectedGame.title} on ${selectedGame.platform}`)
                    }}
                  >
                    Game Details
                  </button>
                </div>
              </div>
            )}

            {/* Box Art Grid */}
            <div className="lora-carousel-section">
              <div className="lora-carousel-topline">
                <div>
                  <p className="lora-carousel-label">Library Games</p>
                  <p className="lora-carousel-meta">Showing {currentRangeStart}-{currentRangeEnd} of {totalGames} games</p>
                </div>
                <div className="lora-filter-controls">
                  <select value={platformFilter} onChange={handlePlatformFilterChange} aria-label="Filter by platform">
                    {platformsForFilter.map((platform) => (
                      <option key={platform} value={platform}>{platform}</option>
                    ))}
                  </select>
                  <select value={genreFilter} onChange={handleGenreFilterChange} aria-label="Filter by genre">
                    {genresForFilter.map((genre) => (
                      <option key={genre} value={genre}>{genre}</option>
                    ))}
                  </select>
                  <select value={yearFilter} onChange={handleYearFilterChange} aria-label="Filter by decade">
                    {decades.map((decade) => (
                      <option key={decade} value={decade}>{decade}</option>
                    ))}
                  </select>
                  <select value={sortBy} onChange={handleSortByChange} aria-label="Sort games">
                    <option value="title">Title A-Z</option>
                    <option value="year">Year Newest</option>
                  </select>
                  {hasActiveLibraryFilters && (
                    <button
                      type="button"
                      className="lora-clear-filters-btn"
                      onClick={handleClearAllFilters}
                      aria-label="Clear all filters"
                    >
                      Clear Filters
                    </button>
                  )}
                </div>
              </div>
              <div
                className={`lora-carousel${libraryRefreshing ? ' lora-carousel--refreshing' : ''}`}
                aria-busy={libraryRefreshing || undefined}
              >
                {libraryRefreshing && (
                  <div className="lora-carousel-refresh-badge" aria-hidden="true">Updating…</div>
                )}
                {libraryCards.map((game, idx) => (
                  <button
                    type="button"
                    key={game.id}
                    className={`lora-carousel-card ${idx === selectedGameIndex ? 'selected' : ''}`}
                    onClick={() => {
                      setSelectedGameIndex(idx)
                      blinkySelection.gameSelected(game, game.platform || 'MAME')
                    }}
                    onDoubleClick={() => {
                      setSelectedGameIndex(idx)
                      blinkySelection.gameSelected(game, game.platform || 'MAME')
                      launchGame(game)
                    }}
                    onMouseEnter={() => blinkySelection.gameSelected(game, game.platform || 'MAME')}
                    title={`Select ${game.title}. Double-click to launch.`}
                  >
                    <img
                      src={buildGameImageUrl(game, 'card')}
                      alt={game.title}
                      loading="lazy"
                      decoding="async"
                      onError={(e) => { e.target.style.display = 'none' }}
                    />
                    <div className="card-fallback" aria-hidden="true">
                      <span className="card-fallback-initial">{game.title?.charAt(0) || '?'}</span>
                      <span className="card-fallback-label">No artwork</span>
                    </div>
                    <div className="card-overlay" />
                    <div className="card-title">
                      <strong>{game.title}</strong>
                      <span>{[game.platform, game.year].filter(Boolean).join(' • ')}</span>
                    </div>
                  </button>
                ))}
                {libraryCards.length === 0 && !libraryRefreshing && (
                  <div className="lora-carousel-placeholder">
                    <span className="card-icon">{'\uD83C\uDFAE'}</span>
                    No games match your filters
                  </div>
                )}
              </div>
              {totalPages > 1 && (
                <div className="lora-pagination">
                  <button type="button" onClick={goToPreviousPage} disabled={currentPage === 1}>Previous</button>
                  <span>Page {currentPage} of {totalPages}</span>
                  <button type="button" onClick={() => goToNextPage(totalPages)} disabled={currentPage === totalPages}>Next</button>
                </div>
              )}
            </div>

            {/* Stats Strip */}
            <div className={`lora-stats-strip ${subPanelExpanded ? '' : 'collapsed'}`}>
              <div className="lora-subpanel-header">
                <div className="lora-subpanel-tabs">
                  <button type="button" className={activeTab === 'recent' ? 'active' : ''} onClick={setTabRecent}>Recent</button>
                  <button type="button" className={activeTab === 'stats' ? 'active' : ''} onClick={setTabStats}>Quick Stats</button>
                </div>
                <button type="button" className="lora-subpanel-toggle" onClick={toggleSubPanel}>
                  {subPanelExpanded ? 'Collapse' : `Open ${subpanelModeLabel}`}
                </button>
              </div>

              {subPanelExpanded && activeTab === 'stats' && (
                <>
                  <div className="lora-stat-card">
                    <div className="lora-stat-header">
                      <span className="lora-stat-icon">{'\uD83C\uDFAE'}</span>
                      <span className="lora-stat-label">Total Games</span>
                    </div>
                    <div className="lora-stat-value">
                      {displayStats.total_games || displayStats.totalGames || totalGames}
                      <span className="lora-stat-suffix">GAMES</span>
                    </div>
                  </div>
                  <div className="lora-stat-card">
                    <div className="lora-stat-header">
                      <span className="lora-stat-icon">{'\uD83D\uDD79\uFE0F'}</span>
                      <span className="lora-stat-label">Platforms</span>
                    </div>
                    <div className="lora-stat-value">
                      {displayStats.platforms_count || displayStats.platforms || 0}
                      <span className="lora-stat-suffix">SYSTEMS</span>
                    </div>
                  </div>
                  <div className="lora-stat-card">
                    <div className="lora-stat-header">
                      <span className="lora-stat-icon">{'\uD83C\uDFAF'}</span>
                      <span className="lora-stat-label">Genres</span>
                    </div>
                    <div className="lora-stat-value">
                      {displayStats.genres_count || 0}
                      <span className="lora-stat-suffix">TYPES</span>
                    </div>
                  </div>
                </>
              )}

              {subPanelExpanded && activeTab === 'recent' && (
                <>
                  <div className="lora-stat-card recent-card">
                    <div className="lora-stat-header">
                      <span className="lora-stat-icon">{'\u2726'}</span>
                      <span className="lora-stat-label">Selected Game</span>
                    </div>
                    <div className="lora-recent-value">{selectedGame?.title || 'No selection'}</div>
                    <p className="lora-recent-text">{selectedGame ? `${heroMeta} • ${formatRelativeTime(selectedGame.lastPlayed)}` : 'Choose a game from the library shelf to focus it here.'}</p>
                  </div>
                  <div className="lora-stat-card recent-card">
                    <div className="lora-stat-header">
                      <span className="lora-stat-icon">{'\u21BB'}</span>
                      <span className="lora-stat-label">Library State</span>
                    </div>
                    <div className="lora-recent-value">{cacheIsStale ? 'Refresh Recommended' : 'Synced'}</div>
                    <p className="lora-recent-text">{cacheLastUpdated ? `Last updated ${formatRelativeTime(cacheLastUpdated)}` : 'No cache timestamp available.'}</p>
                  </div>
                  <div className="lora-stat-card recent-card">
                    <div className="lora-stat-header">
                      <span className="lora-stat-icon">{'\u2699'}</span>
                      <span className="lora-stat-label">Launch Status</span>
                    </div>
                    <div className="lora-recent-value">{pluginAvailable ? 'Plugin Online' : 'Plugin Offline'}</div>
                    <p className="lora-recent-text">{directLaunchText}</p>
                  </div>
                </>
              )}

              {subPanelExpanded && (
                <div className="lora-subpanel-footer">
                  <label className="lora-toggle-row">
                    <input
                      type="checkbox"
                      checked={allowRetroArch}
                      onChange={(e) => {
                        const next = e.target.checked
                        setAllowRetroArch(next)
                        try {
                          window.localStorage.setItem(RETROARCH_ALLOWED_STORAGE_KEY, String(next))
                        } catch (error) {
                          console.debug('[LaunchBox] RetroArch preference save failed:', error.message)
                        }
                      }}
                    />
                    <span>Allow RetroArch fallback</span>
                  </label>
                  <span className={`lora-status-chip ${cacheIsStale ? 'is-stale' : 'is-fresh'}`}>{cacheIsStale ? 'Cache Stale' : 'Cache Fresh'}</span>
                  <span className="lora-status-chip">{directLaunchText}</span>
                  <span className="lora-status-chip">LED {blinkySelection.lightingMode.replace('_', ' ').toUpperCase()}</span>
                </div>
              )}
            </div>
          </div>
        </div>
      </div>

      {chatOpen && <button type="button" className="lora-chat-scrim" onClick={closeChat} aria-label="Close chat overlay" />}

      {/* LoRa Chat Panel (Fixed Right) */}
      <div className={`lora-chat-panel ${chatOpen ? '' : 'hidden'}`} role="dialog" aria-label="Chat with LoRa">
        <div className="lora-chat-header">
          <div className="lora-chat-title">
            <div className="pulse-dot" />
            <span>{LORA_PERSONA.agentName} AI</span>
          </div>
          <button className="lora-chat-close" onClick={closeChat} aria-label="Close chat">{'\u00D7'}</button>
        </div>
        <div className="lora-chat-profile">
          <label htmlFor="launchbox-lora-profile">Profile</label>
          <select id="launchbox-lora-profile" value={activeProfile} onChange={handleProfileChange}>
            {profileOptions.map((option) => (
              <option key={option.value} value={option.value}>{option.label}</option>
            ))}
          </select>
        </div>
        <div className="lora-chat-messages" ref={chatMessagesRef}>
          {messages.map((msg, idx) => (
            <div key={idx} className={`lora-chat-msg ${msg.role}`}>
              <div className="bubble">{msg.text}</div>
              <span className="msg-meta">
                {msg.role === 'assistant' ? LORA_PERSONA.agentName : chatProfileName}
              </span>
            </div>
          ))}
          {isChatLoading && (
            <div className="lora-chat-msg assistant lora-chat-typing">
              <div className="bubble">
                <div className="typing-dots">
                  <span /><span /><span />
                </div>
              </div>
            </div>
          )}
        </div>
        {isRecording && (
          <div className="lora-voice-viz">
            <div className="lora-voice-bars">
              {voiceBars.map((_, i) => (
                <div key={i} className="lora-voice-bar" style={memoizedStyles.voiceBarDelays[i]} />
              ))}
            </div>
            <p className="lora-voice-status">Listening...</p>
          </div>
        )}
        <div className="lora-chat-input-area">
          <button
            className={[
              'lora-chat-mic-btn',
              isRecording ? 'recording' : '',
              micButtonState.isBusy ? 'is-loading' : '',
              micButtonState.isUnavailable ? 'is-unavailable' : '',
            ].filter(Boolean).join(' ')}
            onClick={toggleMic}
            disabled={micButtonState.disabled}
            aria-busy={micButtonState.ariaBusy}
            title={micButtonState.title}
            aria-label={micButtonState.ariaLabel}
          >
            {isRecording ? (
              <span style={{ fontSize: '18px' }}>{'\u23F9\uFE0F'}</span>
            ) : (
              <img src="/lora-mic.png" alt="" aria-hidden="true" style={{ width: '22px', height: '22px' }} />
            )}
          </button>
          <input
            type="text"
            className="lora-chat-input"
            value={input}
            onChange={handleInputChange}
            onKeyPress={handleInputKeyPress}
            placeholder="Ask LoRa anything..."
            aria-label="Chat with LoRa"
            disabled={isChatLoading}
          />
          <button
            className="lora-chat-send"
            onClick={sendMessage}
            disabled={isChatLoading || !input.trim()}
            aria-label="Send message"
          >
            {'\u27A4'}
          </button>
        </div>
      </div>

      {/* Shader Preview Modal */}
      {shaderModal.open && (
        <div role="dialog" aria-modal="true" aria-label="Shader preview" className="shader-preview-overlay">
          <div className="shader-preview-card">
            <h3 className="shader-preview-title">Shader Configuration for {shaderModal.gameId}</h3>
            <div className="shader-preview-details">
              <div className="shader-detail-item">
                <span className="shader-detail-label">Preset:</span>
                {shaderModal.newConfig?.shader || 'None'}
              </div>
              {shaderModal.newConfig?.params && Object.entries(shaderModal.newConfig.params).map(([k, v]) => (
                <div key={k} className="shader-detail-item">
                  <span className="shader-detail-label">{k}:</span>
                  {String(v)}
                </div>
              ))}
            </div>
            {shaderModal.error && (
              <div style={{ color: 'var(--nm-error)', marginBottom: 8 }}>Error: {shaderModal.error}</div>
            )}
            <div style={{ marginTop: 6 }}>
              <DiffPreview
                oldText={shaderPreview?.oldText || JSON.stringify(shaderModal.oldConfig || { shader: 'none' }, null, 2)}
                newText={shaderPreview?.newText || JSON.stringify(shaderModal.newConfig || {}, null, 2)}
              />
            </div>
            <div className="shader-preview-actions">
              <button
                className="shader-btn-apply"
                onClick={applyShaderChange}
                disabled={pendingShaderApply}
              >
                {pendingShaderApply ? 'Applying...' : 'Apply'}
              </button>
              <button className="shader-btn-cancel" onClick={cancelShaderPreview}>
                Cancel
              </button>
              {shaderModal.oldConfig && shaderModal.oldConfig.shader !== 'none' && (
                <button className="shader-btn-remove" onClick={removeShaderBinding}>
                  Remove Shader
                </button>
              )}
            </div>
          </div>
        </div>
      )}

      {/* Floating Bottom Input */}
      {!chatOpen && (
        <div className="lora-floating-input">
          <div className="lora-floating-input-inner">
            <div className="lora-floating-sparkle">{'\u2728'}</div>
            <input
              type="text"
              className="lora-floating-field"
              value={input}
              onChange={handleInputChange}
              onKeyPress={handleInputKeyPress}
              placeholder="ASK LORA ANYTHING..."
              disabled={isChatLoading}
            />
            <button
              className="lora-floating-send"
              onClick={() => {
                setChatOpen(true)
                sendMessage()
              }}
              disabled={isChatLoading || !input.trim()}
              aria-label="Send message"
            >
              {'\u27A4'}
            </button>
          </div>
        </div>
      )}

      {/* Toast */}
      {toastMsg && (
        <div className="lora-toast" role="status" aria-live="polite" aria-atomic="true">{toastMsg}</div>
      )}
    </div>
  )
}
