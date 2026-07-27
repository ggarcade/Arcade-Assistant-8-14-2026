/**
 * TTS (Text-to-Speech) Client
 * Handles ElevenLabs TTS API calls via gateway
 */
import { buildStandardHeaders } from '../utils/identity'
import { getGatewayUrl } from './gateway'

const TTS_ENDPOINT = '/api/voice/tts'
const SPEAKING_LIGHT_ENDPOINT = '/api/cabinet/lighting/speaking'
const HEALTH_ENDPOINT = '/api/health'
const TTS_DUPLICATE_SUPPRESS_MS = 7000

// Force module inclusion
console.log('[TTS Client] Module loaded')

// Track currently playing audio so we can stop it
let currentAudio = null
let currentAudioCancel = null
let fallbackUtterance = null
let fallbackCancel = null
let activeSpeechStream = null
let lastSpokenText = ''
let lastSpokenAtMs = 0
let speechRequestSeq = 0
let activeSpeechToken = 0
let speakingModeRequested = false
let lastTtsOutcome = {
  status: 'idle',
  code: null,
  message: null,
  voiceProfile: null,
  textLength: 0,
  at: null
}
let speechStreamDiagnostics = {
  active: false,
  streamActive: false,
  turnId: null,
  chunksEnqueued: 0,
  chunksFetched: 0,
  chunksPlayed: 0,
  firstEnqueueAtMs: null,
  firstPlaybackAtMs: null,
  firstAudioLatencyMs: null,
  providerFallback: false,
  cancelled: false
}

/**
 * Circuit breaker for ElevenLabs TTS.
 *
 * When ElevenLabs keeps failing (quota exceeded, server errors, empty audio,
 * playback errors, or the gateway being unreachable), we stop calling it for a
 * cooldown window and let the browser voice take over. This keeps LoRa talking
 * and stops us from hammering a service that is clearly down.
 *
 * States:
 *   CLOSED    - ElevenLabs is healthy; every request tries it first.
 *   OPEN      - ElevenLabs is failing; skip it and use the browser voice.
 *   HALF_OPEN - Cooldown elapsed; let exactly one probe request test recovery.
 */
const ttsCircuitBreaker = {
  state: 'CLOSED',
  consecutiveFailures: 0,

  // Trip the circuit after this many failures in a row, so a single blip does
  // not disable ElevenLabs but a real outage does.
  failureThreshold: 3,

  // The cooldown starts at 60 seconds and doubles on each repeated failure, but
  // never waits longer than 5 minutes before testing recovery again.
  initialCooldownMs: 60 * 1000,
  maxCooldownMs: 5 * 60 * 1000,
  currentCooldownMs: 60 * 1000,
  openedAtMs: 0,

  // True while a single HALF_OPEN probe is being tried, so every other request
  // keeps using the browser voice until that probe tells us whether ElevenLabs
  // has recovered.
  probeInFlight: false,

  /**
   * Decide whether this request should skip ElevenLabs and use the browser
   * voice directly. Also moves the circuit from OPEN to HALF_OPEN once the
   * cooldown window has elapsed.
   * @returns {boolean} true if ElevenLabs should be bypassed
   */
  shouldBypass() {
    if (this.state === 'CLOSED') {
      return false
    }

    if (this.state === 'HALF_OPEN') {
      // A recovery probe is already in flight; everyone else uses the browser
      // voice until that probe resolves.
      return this.probeInFlight
    }

    // state === 'OPEN'
    const cooldownElapsedMs = Date.now() - this.openedAtMs
    if (cooldownElapsedMs < this.currentCooldownMs) {
      return true
    }

    // Cooldown finished: let exactly one probe through to test whether
    // ElevenLabs has recovered.
    this.state = 'HALF_OPEN'
    this.probeInFlight = true
    console.log('[TTS] Circuit breaker HALF_OPEN: sending one probe to ElevenLabs')
    return false
  },

  /**
   * Record a successful ElevenLabs call. This closes the circuit and resets the
   * failure count and cooldown back to their starting values.
   */
  recordSuccess() {
    if (this.state !== 'CLOSED') {
      console.log('[TTS] Circuit breaker CLOSED: ElevenLabs has recovered')
    }
    this.state = 'CLOSED'
    this.consecutiveFailures = 0
    this.currentCooldownMs = this.initialCooldownMs
    this.probeInFlight = false
  },

  /**
   * Record a failed ElevenLabs call. Trips the circuit OPEN once we reach the
   * failure threshold, and lengthens the cooldown if a recovery probe fails.
   */
  recordFailure() {
    this.consecutiveFailures += 1

    if (this.state === 'HALF_OPEN') {
      // The recovery probe failed, so wait longer before trying again (capped).
      this.currentCooldownMs = Math.min(this.currentCooldownMs * 2, this.maxCooldownMs)
      this.state = 'OPEN'
      this.openedAtMs = Date.now()
      this.probeInFlight = false
      console.warn(`[TTS] Circuit breaker re-opened after a failed probe; cooldown is now ${this.currentCooldownMs / 1000}s`)
      return
    }

    if (this.state === 'CLOSED' && this.consecutiveFailures >= this.failureThreshold) {
      // Trip OPEN after repeated failures to avoid hammering a dead API.
      this.state = 'OPEN'
      this.openedAtMs = Date.now()
      console.warn(`[TTS] Circuit breaker OPEN after ${this.consecutiveFailures} consecutive failures; pausing ElevenLabs for ${this.currentCooldownMs / 1000}s`)
    }
  }
}

function gatewayEndpoint(path) {
  try {
    const base = getGatewayUrl()
    if (!base) return path
    return `${base.replace(/\/$/, '')}${path.startsWith('/') ? path : `/${path}`}`
  } catch (error) {
    console.debug('[TTS] Gateway URL resolution failed:', error.message)
    return path
  }
}

function setTtsOutcome(status, { code = null, message = null, voiceProfile = null, textLength = 0 } = {}) {
  lastTtsOutcome = {
    status,
    code,
    message,
    voiceProfile,
    textLength,
    at: new Date().toISOString()
  }
}

function createTTSFailure(code, message, cause) {
  const err = new Error(message)
  err.code = code
  err.ttsFailure = true
  if (cause !== undefined) err.cause = cause
  return err
}

async function readTtsErrorPayload(response) {
  const contentType = response.headers.get('content-type') || ''
  try {
    if (contentType.includes('application/json')) {
      return await response.json()
    }
    const text = await response.text()
    return text ? { message: text } : {}
  } catch (error) {
    console.debug('[TTS] Could not parse TTS error payload:', error.message)
    return {}
  }
}

async function speakWithBrowserFallbackOrThrow(text, options, failureCode, failureMessage, cause) {
  // Blinky calibration must use the configured persona voice. A generic
  // Windows/SAPI fallback sounds like a different operator and caused the
  // owner to follow guidance from an untrusted robotic voice.
  if (options?.voice_profile === 'blinky') {
    throw createTTSFailure(
      failureCode,
      `${failureMessage}; Blinky browser voice fallback is disabled`,
      cause
    )
  }
  const fallback = speakWithBrowserVoice(text, options)
  if (!fallback) {
    throw createTTSFailure(failureCode, `${failureMessage}; browser speech fallback unavailable`, cause)
  }

  try {
    return await fallback
  } catch (fallbackErr) {
    throw createTTSFailure(failureCode, `${failureMessage}; browser speech fallback failed`, fallbackErr)
  }
}

function resetSpeechStreamDiagnostics(overrides = {}) {
  speechStreamDiagnostics = {
    active: false,
    streamActive: false,
    turnId: null,
    chunksEnqueued: 0,
    chunksFetched: 0,
    chunksPlayed: 0,
    firstEnqueueAtMs: null,
    firstPlaybackAtMs: null,
    firstAudioLatencyMs: null,
    providerFallback: false,
    cancelled: false,
    ...overrides
  }
}

function nowMs() {
  return typeof performance !== 'undefined' && typeof performance.now === 'function'
    ? performance.now()
    : Date.now()
}

/**
 * Signal speaking mode to backend (fire-and-forget, non-blocking)
 * @param {boolean} enabled - true when speaking starts, false when done
 */
function signalSpeakingMode(enabled) {
  const requested = Boolean(enabled)
  if (requested === speakingModeRequested) return
  speakingModeRequested = requested

  fetch(gatewayEndpoint(SPEAKING_LIGHT_ENDPOINT), {
    method: 'POST',
    headers: buildStandardHeaders({
      panel: 'voice',
      scope: 'state',
      extraHeaders: { 'Content-Type': 'application/json' }
    }),
    body: JSON.stringify({ enabled: requested })
  })
    .then(async response => {
      const payload = await response.json().catch(() => ({}))
      if (response.ok && payload?.success !== false) return
      const detail = typeof payload?.detail === 'string'
        ? payload.detail
        : payload?.detail?.message || payload?.error || payload?.message
      throw new Error(detail || `Commercial LEDBlinky speaking effect failed (${response.status})`)
    })
    .catch(err => {
      // An ON timeout is ambiguous, so keep cleanup armed. If OFF fails,
      // re-arm it so a later cleanup can retry instead of leaving LEDs active.
      if (!requested && !speakingModeRequested) {
        speakingModeRequested = true
      }
      const message = err?.message || 'Commercial LEDBlinky speaking effect is unavailable'
      console.warn('[TTS] Speaking light unavailable (speech continues):', message)
      if (typeof window !== 'undefined' && typeof window.dispatchEvent === 'function') {
        window.dispatchEvent(new CustomEvent('aa:blinky-effect-error', {
          detail: { message, enabled: requested, authority: 'commercial_ledblinky' }
        }))
      }
    })
}

function dedupeLeadingSentence(text) {
  const normalized = (text || '').trim()
  if (!normalized) return ''
  const repeat = normalized.match(/^([^.!?]{4,180}[.!?])(?:\s+\1)+\s*/i)
  if (!repeat) return normalized
  const tail = normalized.slice(repeat[0].length).trim()
  return [repeat[1], tail].filter(Boolean).join(' ')
}

function trimDeweyFiller(text) {
  let out = (text || '').trim()
  if (!out) return out

  // Remove common over-polite lead-ins that make users feel talked over.
  const fillerPatterns = [
    /^that's a great question[!.:\-\s]*/i,
    /^great question[!.:\-\s]*/i,
    /^excellent question[!.:\-\s]*/i,
    /^good question[!.:\-\s]*/i,
    /^absolutely[!.:\-\s]*/i,
    /^sure[!.:\-\s]*/i,
    /^well[,!\-\s]*/i
  ]

  for (const re of fillerPatterns) {
    out = out.replace(re, '').trim()
  }

  // If we trimmed too aggressively, keep original.
  return out || text.trim()
}

function normalizeSpeechText(text, { trimFiller = false } = {}) {
  let out = String(text || '').replace(/\s+/g, ' ').trim()
  if (!out) return ''
  out = dedupeLeadingSentence(out)
  if (trimFiller) {
    out = trimDeweyFiller(out)
  }
  return out
}

function isRapidDuplicateSpeech(text, windowMs = TTS_DUPLICATE_SUPPRESS_MS) {
  const now = Date.now()
  if (!text) return false
  const duplicate = lastSpokenText === text && (now - lastSpokenAtMs) < windowMs
  lastSpokenText = text
  lastSpokenAtMs = now
  return duplicate
}

/**
 * Stop any currently playing TTS audio.
 */
export function stopSpeaking() {
  if (activeSpeechStream && typeof activeSpeechStream.cancel === 'function') {
    try {
      activeSpeechStream.cancel()
    } catch (err) {
      console.warn('[TTS] Error while cancelling active speech stream:', err)
    }
  }

  try {
    if (typeof currentAudioCancel === 'function') {
      currentAudioCancel()
    }
  } catch (err) {
    console.warn('[TTS] Error while cancelling active audio promise:', err)
  } finally {
    currentAudioCancel = null
  }

  if (currentAudio) {
    console.log('[TTS] Stopping current audio playback')
    signalSpeakingMode(false)
    try {
      const audio = currentAudio
      currentAudio = null
      if (audio.readyState > 0) {
        audio.pause()
        if (audio.currentTime > 0) {
          audio.currentTime = 0
        }
      }
    } catch (err) {
      console.warn('[TTS] Error while stopping audio (non-fatal):', err)
      currentAudio = null
    }
  }

  try {
    if (typeof fallbackCancel === 'function') {
      fallbackCancel()
    }
  } catch (err) {
    console.warn('[TTS] Error while cancelling browser speech promise:', err)
  } finally {
    fallbackCancel = null
  }

  if (fallbackUtterance && typeof window !== 'undefined' && window.speechSynthesis) {
    try {
      window.speechSynthesis.cancel()
    } catch (err) {
      console.warn('[TTS] Error while cancelling browser speech synthesis:', err)
    } finally {
      fallbackUtterance = null
    }
  }
}

/**
 * Check if TTS is currently speaking.
 * @returns {boolean}
 */
export function isSpeaking() {
  const streamSpeaking = activeSpeechStream &&
    typeof activeSpeechStream.isSpeakingActive === 'function' &&
    activeSpeechStream.isSpeakingActive()
  const audioSpeaking = currentAudio !== null && !currentAudio.paused
  const browserSpeaking = typeof window !== 'undefined' &&
    !!fallbackUtterance &&
    !!window.speechSynthesis &&
    window.speechSynthesis.speaking
  return Boolean(streamSpeaking || audioSpeaking || browserSpeaking)
}

export function getTtsDiagnostics() {
  const now = Date.now()
  const openedForMs = ttsCircuitBreaker.openedAtMs > 0
    ? Math.max(0, now - ttsCircuitBreaker.openedAtMs)
    : 0
  return {
    currentAudioActive: currentAudio !== null,
    browserFallbackActive: fallbackUtterance !== null,
    isSpeaking: isSpeaking(),
    activeSpeechToken,
    speechRequestSeq,
    speechStream: { ...speechStreamDiagnostics },
    lastOutcome: { ...lastTtsOutcome },
    circuitBreaker: {
      state: ttsCircuitBreaker.state,
      consecutiveFailures: ttsCircuitBreaker.consecutiveFailures,
      failureThreshold: ttsCircuitBreaker.failureThreshold,
      currentCooldownMs: ttsCircuitBreaker.currentCooldownMs,
      openedForMs,
      remainingCooldownMs: ttsCircuitBreaker.state === 'OPEN'
        ? Math.max(0, ttsCircuitBreaker.currentCooldownMs - openedForMs)
        : 0,
      probeInFlight: ttsCircuitBreaker.probeInFlight
    }
  }
}

export function resetTtsDiagnostics(reason = 'manual') {
  stopSpeaking()
  ttsCircuitBreaker.state = 'CLOSED'
  ttsCircuitBreaker.consecutiveFailures = 0
  ttsCircuitBreaker.currentCooldownMs = ttsCircuitBreaker.initialCooldownMs
  ttsCircuitBreaker.openedAtMs = 0
  ttsCircuitBreaker.probeInFlight = false
  resetSpeechStreamDiagnostics()
  setTtsOutcome('reset', { code: 'TTS_DIAGNOSTICS_RESET', message: reason })
  console.debug('[TTS] Diagnostics reset:', reason)
  return getTtsDiagnostics()
}

function exposeTtsDiagnostics() {
  if (typeof window === 'undefined') return
  window.__AA_TTS_DIAGNOSTICS__ = {
    get: getTtsDiagnostics,
    reset: resetTtsDiagnostics
  }
}

exposeTtsDiagnostics()

function reserveSpeechRequest() {
  const token = ++speechRequestSeq
  activeSpeechToken = token
  let cancelled = false
  const pendingAudio = {
    paused: false,
    readyState: 0,
    currentTime: 0,
    pause: () => {
      cancelled = true
    }
  }

  // Reserve the active slot before network work so a newer TTS request can
  // cancel this one even while ElevenLabs audio is still being fetched.
  currentAudio = pendingAudio
  currentAudioCancel = () => {
    cancelled = true
    if (activeSpeechToken === token) activeSpeechToken = 0
    if (currentAudio === pendingAudio) currentAudio = null
    signalSpeakingMode(false)
  }

  return { token, pendingAudio, isCancelled: () => cancelled }
}

function isCurrentSpeechRequest(token) {
  return token > 0 && activeSpeechToken === token
}

function clearSpeechReservation(token, pendingAudio) {
  if (activeSpeechToken === token) activeSpeechToken = 0
  if (currentAudio === pendingAudio) currentAudio = null
  if (currentAudioCancel && currentAudio === null) {
    currentAudioCancel = null
  }
}

async function fetchProviderAudioForStream(speechText, options, speechReservation, abortSignal) {
  const { voice_profile, voice_id, model_id } = options
  const voiceProfile = voice_profile || voice_id || null

  if (ttsCircuitBreaker.shouldBypass()) {
    console.warn('[TTS] Circuit breaker is open; stream chunk will use browser speech')
    setTtsOutcome('browser_fallback', {
      code: 'TTS_CIRCUIT_OPEN',
      message: 'ElevenLabs temporarily disabled by circuit breaker',
      voiceProfile,
      textLength: speechText.length
    })
    return { mode: 'browser_fallback', code: 'TTS_CIRCUIT_OPEN' }
  }

  try {
    const response = await fetch(gatewayEndpoint(TTS_ENDPOINT), {
      method: 'POST',
      signal: abortSignal,
      headers: buildStandardHeaders({
        panel: 'voice',
        scope: 'state',
        extraHeaders: { 'Content-Type': 'application/json' }
      }),
      body: JSON.stringify({
        text: speechText,
        voice_profile,
        voice_id,
        model_id
      })
    })

    if (!isCurrentSpeechRequest(speechReservation.token) || speechReservation.isCancelled()) {
      return { mode: 'cancelled' }
    }

    if (response.status === 501) {
      const data = await readTtsErrorPayload(response)
      setTtsOutcome('browser_fallback', {
        code: data.code || 'TTS_NOT_CONFIGURED',
        message: 'TTS is not configured',
        voiceProfile,
        textLength: speechText.length
      })
      return { mode: 'browser_fallback', code: data.code || 'TTS_NOT_CONFIGURED' }
    }

    if (response.status === 429) {
      const data = await readTtsErrorPayload(response)
      ttsCircuitBreaker.recordFailure()
      setTtsOutcome('browser_fallback', {
        code: data.code || 'TTS_QUOTA_EXCEEDED',
        message: 'TTS quota exceeded',
        voiceProfile,
        textLength: speechText.length
      })
      return { mode: 'browser_fallback', code: data.code || 'TTS_QUOTA_EXCEEDED' }
    }

    if (!response.ok) {
      const error = await readTtsErrorPayload(response)
      ttsCircuitBreaker.recordFailure()
      setTtsOutcome('browser_fallback', {
        code: error.code || 'TTS_PROVIDER_ERROR',
        message: error.message || `TTS provider returned ${response.status}`,
        voiceProfile,
        textLength: speechText.length
      })
      return { mode: 'browser_fallback', code: error.code || 'TTS_PROVIDER_ERROR' }
    }

    const audioBlob = await response.blob()
    if (!isCurrentSpeechRequest(speechReservation.token) || speechReservation.isCancelled()) {
      return { mode: 'cancelled' }
    }

    if (audioBlob.size === 0) {
      ttsCircuitBreaker.recordFailure()
      setTtsOutcome('browser_fallback', {
        code: 'TTS_EMPTY_AUDIO',
        message: 'TTS provider returned empty audio',
        voiceProfile,
        textLength: speechText.length
      })
      return { mode: 'browser_fallback', code: 'TTS_EMPTY_AUDIO' }
    }

    return { mode: 'provider_audio', audioBlob }
  } catch (error) {
    if (error?.name === 'AbortError' || speechReservation.isCancelled()) {
      return { mode: 'cancelled' }
    }
    ttsCircuitBreaker.recordFailure()
    setTtsOutcome('browser_fallback', {
      code: 'TTS_REQUEST_FAILED',
      message: 'TTS request failed',
      voiceProfile,
      textLength: speechText.length
    })
    return { mode: 'browser_fallback', code: 'TTS_REQUEST_FAILED' }
  }
}

function playStreamProviderAudio(audioBlob, speechText, options, speechReservation, streamState) {
  const { voice_profile, voice_id, maxDurationMs } = options
  const voiceProfile = voice_profile || voice_id || null
  const audioUrl = URL.createObjectURL(audioBlob)
  const audio = new Audio()
  currentAudio = audio
  audio.preload = 'auto'
  audio.loop = false
  audio.src = audioUrl

  return new Promise((resolve) => {
    let settled = false
    let forceStopTimer = null
    let playRequested = false

    const cleanup = () => {
      if (forceStopTimer) {
        clearTimeout(forceStopTimer)
        forceStopTimer = null
      }
      try {
        URL.revokeObjectURL(audioUrl)
      } catch (error) {
        console.debug('[TTS] Stream audio URL revoke failed:', error.message)
      }
      if (currentAudio === audio) {
        currentAudio = speechReservation.pendingAudio
      }
    }

    const settle = (result) => {
      if (settled) return
      settled = true
      streamState.chunkAudioCancel = null
      cleanup()
      resolve(result)
    }

    streamState.chunkAudioCancel = () => {
      try {
        if (audio.readyState > 0) {
          audio.pause()
          if (audio.currentTime > 0) {
            audio.currentTime = 0
          }
        }
      } catch (error) {
        console.debug('[TTS] Stream audio cancellation failed:', error.message)
      }
      settle({ mode: 'cancelled' })
    }

    const fallbackFromPlaybackFailure = (cause) => {
      console.warn('[TTS] Stream chunk playback failed; remaining chunks will use browser speech:', cause)
      ttsCircuitBreaker.recordFailure()
      setTtsOutcome('browser_fallback', {
        code: 'TTS_PLAYBACK_FAILED',
        message: 'Audio playback failed',
        voiceProfile,
        textLength: speechText.length
      })
      settle({ mode: 'browser_fallback', code: 'TTS_PLAYBACK_FAILED' })
    }

    audio.onplaying = () => {
      streamState.markPlaybackStarted()
      setTtsOutcome('provider_audio_playing', {
        voiceProfile,
        textLength: speechText.length
      })
    }

    audio.onended = () => {
      ttsCircuitBreaker.recordSuccess()
      setTtsOutcome('provider_audio_completed', {
        voiceProfile,
        textLength: speechText.length
      })
      settle({ mode: 'completed' })
    }

    audio.onerror = (err) => {
      fallbackFromPlaybackFailure(audio.error || err)
    }

    if (Number.isFinite(maxDurationMs) && maxDurationMs > 0) {
      forceStopTimer = setTimeout(() => {
        console.warn('[TTS] Stream chunk max playback duration reached; stopping speech')
        if (typeof streamState.cancel === 'function') {
          streamState.cancel()
        }
      }, maxDurationMs)
    }

    audio.oncanplay = () => {
      if (playRequested || settled) return
      playRequested = true
      audio.oncanplay = null
      audio.play()
        .catch((playError) => {
          audio.volume = 1.0
          audio.play()
            .catch((retryError) => {
              fallbackFromPlaybackFailure(retryError || playError)
            })
        })
    }
  })
}

async function playStreamBrowserSpeech(speechText, options, streamState) {
  const fallback = speakWithBrowserVoice(speechText, {
    voice_profile: options.voice_profile || options.voice_id,
    maxDurationMs: options.maxDurationMs,
    manageSpeakingSignal: false,
    onPlaybackStart: streamState.markPlaybackStarted
  })
  if (!fallback) {
    throw createTTSFailure(
      'TTS_BROWSER_FALLBACK_UNAVAILABLE',
      'Browser speech fallback unavailable for streamed TTS'
    )
  }
  await fallback
}

/**
 * Create an ordered TTS stream that can receive chunks while a reply is still
 * arriving. WHY(DEWEY-11 R1): Dewey needs first-sentence playback without
 * changing the one-shot speak() contract used by the other panels.
 */
export function createSpeechStream(options = {}) {
  stopSpeaking()

  const speechReservation = reserveSpeechRequest()
  speechReservation.pendingAudio.paused = true

  let resolveDone
  const done = new Promise((resolve) => {
    resolveDone = resolve
  })

  const streamState = {
    chunks: [],
    fetches: new Map(),
    abortControllers: new Set(),
    finished: false,
    cancelled: false,
    pumpRunning: false,
    playIndex: 0,
    providerFallbackMode: false,
    lightOn: false,
    timingLogged: false,
    chunkAudioCancel: null,
    waiters: [],
    cancel: null,
    markPlaybackStarted: null
  }

  const notify = () => {
    const waiters = streamState.waiters.splice(0)
    waiters.forEach(resolve => resolve())
  }

  const waitForWork = () => new Promise(resolve => {
    streamState.waiters.push(resolve)
  })

  const logTiming = (phase) => {
    if (streamState.timingLogged) return
    streamState.timingLogged = true
    if (!options.turnId) return
    console.debug('[Dewey TTS timing]', {
      turnId: options.turnId || null,
      phase,
      streamActive: speechStreamDiagnostics.streamActive,
      chunksEnqueued: speechStreamDiagnostics.chunksEnqueued,
      chunksFetched: speechStreamDiagnostics.chunksFetched,
      chunksPlayed: speechStreamDiagnostics.chunksPlayed,
      firstAudioLatencyMs: speechStreamDiagnostics.firstAudioLatencyMs,
      providerFallback: streamState.providerFallbackMode,
      cancelled: streamState.cancelled
    })
  }

  const complete = () => {
    if (streamState.lightOn) {
      signalSpeakingMode(false)
      streamState.lightOn = false
    }
    logTiming(streamState.cancelled ? 'cancelled' : 'completed')
    if (activeSpeechStream === streamApi) {
      activeSpeechStream = null
    }
    resetSpeechStreamDiagnostics({
      active: false,
      streamActive: false,
      turnId: options.turnId || null,
      chunksEnqueued: speechStreamDiagnostics.chunksEnqueued,
      chunksFetched: speechStreamDiagnostics.chunksFetched,
      chunksPlayed: speechStreamDiagnostics.chunksPlayed,
      firstEnqueueAtMs: speechStreamDiagnostics.firstEnqueueAtMs,
      firstPlaybackAtMs: speechStreamDiagnostics.firstPlaybackAtMs,
      firstAudioLatencyMs: speechStreamDiagnostics.firstAudioLatencyMs,
      providerFallback: streamState.providerFallbackMode,
      cancelled: streamState.cancelled
    })
    clearSpeechReservation(speechReservation.token, speechReservation.pendingAudio)
    resolveDone()
  }

  streamState.markPlaybackStarted = () => {
    if (streamState.cancelled) return
    if (!streamState.lightOn) {
      streamState.lightOn = true
      speechReservation.pendingAudio.paused = false
      if (speechStreamDiagnostics.firstPlaybackAtMs === null) {
        const firstPlaybackAtMs = nowMs()
        const firstEnqueueAtMs = speechStreamDiagnostics.firstEnqueueAtMs
        speechStreamDiagnostics = {
          ...speechStreamDiagnostics,
          firstPlaybackAtMs,
          firstAudioLatencyMs: firstEnqueueAtMs === null
            ? null
            : Math.max(0, Math.round(firstPlaybackAtMs - firstEnqueueAtMs))
        }
      }
      signalSpeakingMode(true)
    }
  }

  const ensureFetch = (index) => {
    if (streamState.cancelled || streamState.providerFallbackMode) return
    const chunk = streamState.chunks[index]
    if (!chunk || streamState.fetches.has(index)) return

    const controller = new AbortController()
    streamState.abortControllers.add(controller)
    const fetchPromise = fetchProviderAudioForStream(
      chunk.text,
      options,
      speechReservation,
      controller.signal
    ).then(result => {
      streamState.abortControllers.delete(controller)
      if (result.mode === 'provider_audio') {
        speechStreamDiagnostics = {
          ...speechStreamDiagnostics,
          chunksFetched: speechStreamDiagnostics.chunksFetched + 1
        }
      } else if (result.mode === 'browser_fallback') {
        streamState.providerFallbackMode = true
        speechStreamDiagnostics = {
          ...speechStreamDiagnostics,
          providerFallback: true
        }
      }
      notify()
      return result
    })
    streamState.fetches.set(index, fetchPromise)
  }

  const pump = async () => {
    if (streamState.pumpRunning) return
    streamState.pumpRunning = true

    try {
      while (!streamState.cancelled) {
        if (streamState.playIndex >= streamState.chunks.length) {
          if (streamState.finished) {
            complete()
            return
          }
          await waitForWork()
          continue
        }

        const chunk = streamState.chunks[streamState.playIndex]
        let providerResult = { mode: 'browser_fallback' }
        if (!streamState.providerFallbackMode) {
          ensureFetch(streamState.playIndex)
          providerResult = await streamState.fetches.get(streamState.playIndex)
        }

        if (streamState.cancelled || providerResult?.mode === 'cancelled') return

        // Pipeline depth 1: while this chunk plays, at most the next chunk may
        // be fetching. This keeps DEWEY-11 auditable and avoids runaway calls.
        ensureFetch(streamState.playIndex + 1)

        if (providerResult?.mode === 'provider_audio') {
          const playback = await playStreamProviderAudio(
            providerResult.audioBlob,
            chunk.text,
            options,
            speechReservation,
            streamState
          )
          if (streamState.cancelled || playback?.mode === 'cancelled') return
          if (playback?.mode === 'browser_fallback') {
            streamState.providerFallbackMode = true
            speechStreamDiagnostics = {
              ...speechStreamDiagnostics,
              providerFallback: true
            }
            await playStreamBrowserSpeech(chunk.text, options, streamState)
          }
        } else {
          streamState.providerFallbackMode = true
          speechStreamDiagnostics = {
            ...speechStreamDiagnostics,
            providerFallback: true
          }
          await playStreamBrowserSpeech(chunk.text, options, streamState)
        }

        if (streamState.cancelled) return
        streamState.playIndex += 1
        speechStreamDiagnostics = {
          ...speechStreamDiagnostics,
          chunksPlayed: speechStreamDiagnostics.chunksPlayed + 1
        }
      }
    } catch (error) {
      console.warn('[TTS] Stream playback failed:', error)
      streamState.cancelled = true
      speechStreamDiagnostics = {
        ...speechStreamDiagnostics,
        cancelled: true
      }
      complete()
    } finally {
      streamState.pumpRunning = false
    }
  }

  const streamApi = {
    enqueue(chunkText) {
      if (streamState.cancelled || streamState.finished) return false
      const speechText = normalizeSpeechText(chunkText, {
        trimFiller: Boolean(options.trimFiller && streamState.chunks.length === 0)
      })
      if (!speechText) return false

      streamState.chunks.push({ text: speechText })
      const firstEnqueueAtMs = speechStreamDiagnostics.firstEnqueueAtMs === null
        ? nowMs()
        : speechStreamDiagnostics.firstEnqueueAtMs
      speechStreamDiagnostics = {
        ...speechStreamDiagnostics,
        active: true,
        streamActive: true,
        turnId: options.turnId || null,
        firstEnqueueAtMs,
        chunksEnqueued: speechStreamDiagnostics.chunksEnqueued + 1
      }
      notify()
      ensureFetch(streamState.playIndex)
      ensureFetch(streamState.playIndex + 1)
      pump()
      return true
    },

    finish() {
      if (streamState.cancelled) return done
      streamState.finished = true
      notify()
      pump()
      return done
    },

    cancel() {
      if (streamState.cancelled) return done
      streamState.cancelled = true
      streamState.abortControllers.forEach(controller => {
        try { controller.abort() } catch { }
      })
      streamState.abortControllers.clear()
      if (typeof streamState.chunkAudioCancel === 'function') {
        streamState.chunkAudioCancel()
      }
      if (typeof fallbackCancel === 'function') {
        try { fallbackCancel() } catch { }
      }
      if (streamState.lightOn) {
        signalSpeakingMode(false)
        streamState.lightOn = false
      }
      logTiming('cancelled')
      speechStreamDiagnostics = {
        ...speechStreamDiagnostics,
        active: false,
        streamActive: false,
        turnId: options.turnId || null,
        cancelled: true,
        providerFallback: streamState.providerFallbackMode
      }
      if (activeSpeechStream === streamApi) {
        activeSpeechStream = null
      }
      clearSpeechReservation(speechReservation.token, speechReservation.pendingAudio)
      notify()
      resolveDone()
      return done
    },

    done,

    isSpeakingActive() {
      return streamState.lightOn && !streamState.cancelled
    }
  }

  streamState.cancel = streamApi.cancel
  activeSpeechStream = streamApi
  currentAudioCancel = streamApi.cancel
  resetSpeechStreamDiagnostics({
    active: true,
    streamActive: true,
    turnId: options.turnId || null
  })
  return streamApi
}

/**
 * Speak text using ElevenLabs TTS
 * @param {string} text - Text to speak
 * @param {Object} options - TTS options
 * @param {string} options.voice_profile - Named voice profile (e.g., 'lora', 'adam')
 * @param {string} options.voice_id - Direct ElevenLabs voice ID (overrides profile)
 * @param {string} options.model_id - ElevenLabs model ID
 * @param {number} options.maxDurationMs - Optional hard timeout for speech playback
 * @param {boolean} options.trimFiller - Optional lead-in trimming for concise delivery
 * @param {boolean} options.allowRapidRepeat - Allow repeated identical speech inside suppression window
 * @returns {Promise<void>} - Resolves when playback completes or is stopped
 */
export async function speak(text, options = {}) {
  stopSpeaking()
  let speechReservation = null

  const {
    voice_profile,
    voice_id,
    model_id,
    maxDurationMs,
    trimFiller = false,
    allowRapidRepeat = false
  } = options

  const speechText = normalizeSpeechText(text, { trimFiller })
  if (!speechText) {
    console.warn('[TTS] No text provided after normalization')
    return
  }

  if (!allowRapidRepeat && isRapidDuplicateSpeech(speechText)) {
    console.warn('[TTS] Suppressing rapid duplicate speech playback')
    return
  }

  console.log('[TTS] Speaking:', {
    text: speechText.substring(0, 50) + (speechText.length > 50 ? '...' : ''),
    voice_profile,
    voice_id,
    model_id,
    textLength: speechText.length,
    maxDurationMs: maxDurationMs || null
  })
  setTtsOutcome('requesting_provider_audio', {
    voiceProfile: voice_profile || voice_id || null,
    textLength: speechText.length
  })

  speechReservation = reserveSpeechRequest()

  // If ElevenLabs has been failing, skip it and let the browser voice handle
  // this request until the cooldown window allows us to probe for recovery.
  if (ttsCircuitBreaker.shouldBypass()) {
    console.warn('[TTS] Circuit breaker is open; using browser speech instead of ElevenLabs')
    setTtsOutcome('browser_fallback', {
      code: 'TTS_CIRCUIT_OPEN',
      message: 'ElevenLabs temporarily disabled by circuit breaker',
      voiceProfile: voice_profile || voice_id || null,
      textLength: speechText.length
    })
    clearSpeechReservation(speechReservation.token, speechReservation.pendingAudio)
    return speakWithBrowserFallbackOrThrow(
      speechText,
      { voice_profile: voice_profile || voice_id, maxDurationMs },
      'TTS_CIRCUIT_OPEN',
      'ElevenLabs temporarily disabled by circuit breaker'
    )
  }

  try {
    const ttsUrl = gatewayEndpoint(TTS_ENDPOINT)
    console.log('[TTS] Sending request to:', ttsUrl)
    const response = await fetch(ttsUrl, {
      method: 'POST',
      headers: buildStandardHeaders({
        panel: 'voice',
        scope: 'state',
        extraHeaders: { 'Content-Type': 'application/json' }
      }),
      body: JSON.stringify({
        text: speechText,
        voice_profile,
        voice_id,
        model_id
      })
    })

    if (!isCurrentSpeechRequest(speechReservation.token) || speechReservation.isCancelled()) {
      console.log('[TTS] Ignoring stale TTS response after a newer speech request')
      return
    }

    console.log('[TTS] Response status:', response.status, 'Content-Type:', response.headers.get('content-type'))

    if (response.status === 501) {
      const data = await readTtsErrorPayload(response)
      console.warn('[TTS] TTS not configured; falling back to browser speech if available', data)
      setTtsOutcome('browser_fallback', {
        code: data.code || 'TTS_NOT_CONFIGURED',
        message: 'TTS is not configured',
        voiceProfile: voice_profile || voice_id || null,
        textLength: speechText.length
      })
      clearSpeechReservation(speechReservation.token, speechReservation.pendingAudio)
      return speakWithBrowserFallbackOrThrow(
        speechText,
        { voice_profile: voice_profile || voice_id, maxDurationMs },
        data.code || 'TTS_NOT_CONFIGURED',
        'TTS is not configured',
        data
      )
    }

    if (response.status === 429) {
      const data = await readTtsErrorPayload(response)
      console.warn('[TTS] Daily quota exceeded; falling back to browser speech if available:', data)
      // A quota error is an ElevenLabs failure; repeated hits should trip the breaker.
      ttsCircuitBreaker.recordFailure()
      setTtsOutcome('browser_fallback', {
        code: data.code || 'TTS_QUOTA_EXCEEDED',
        message: 'TTS quota exceeded',
        voiceProfile: voice_profile || voice_id || null,
        textLength: speechText.length
      })
      clearSpeechReservation(speechReservation.token, speechReservation.pendingAudio)
      return speakWithBrowserFallbackOrThrow(
        speechText,
        { voice_profile: voice_profile || voice_id, maxDurationMs },
        data.code || 'TTS_QUOTA_EXCEEDED',
        'TTS quota exceeded',
        data
      )
    }

    if (!response.ok) {
      const error = await readTtsErrorPayload(response)
      console.error('[TTS] Error:', error)
      // A provider/server error is an ElevenLabs failure; let the breaker see it.
      ttsCircuitBreaker.recordFailure()
      setTtsOutcome('browser_fallback', {
        code: error.code || 'TTS_PROVIDER_ERROR',
        message: error.message || `TTS provider returned ${response.status}`,
        voiceProfile: voice_profile || voice_id || null,
        textLength: speechText.length
      })
      clearSpeechReservation(speechReservation.token, speechReservation.pendingAudio)
      return speakWithBrowserFallbackOrThrow(
        speechText,
        { voice_profile: voice_profile || voice_id, maxDurationMs },
        error.code || 'TTS_PROVIDER_ERROR',
        error.message || `TTS provider returned ${response.status}`,
        error
      )
    }

    const audioBlob = await response.blob()
    if (!isCurrentSpeechRequest(speechReservation.token) || speechReservation.isCancelled()) {
      console.log('[TTS] Dropping stale TTS audio after a newer speech request')
      return
    }
    console.log('[TTS] Audio received:', audioBlob.size, 'bytes, type:', audioBlob.type)

    if (audioBlob.size === 0) {
      console.error('[TTS] Audio blob is empty (0 bytes)')
      // Empty audio means ElevenLabs did not actually produce speech: a failure.
      ttsCircuitBreaker.recordFailure()
      setTtsOutcome('browser_fallback', {
        code: 'TTS_EMPTY_AUDIO',
        message: 'TTS provider returned empty audio',
        voiceProfile: voice_profile || voice_id || null,
        textLength: speechText.length
      })
      clearSpeechReservation(speechReservation.token, speechReservation.pendingAudio)
      return speakWithBrowserFallbackOrThrow(
        speechText,
        { voice_profile: voice_profile || voice_id, maxDurationMs },
        'TTS_EMPTY_AUDIO',
        'TTS provider returned empty audio',
        { status: response.status, contentType: audioBlob.type }
      )
    }

    const audioUrl = URL.createObjectURL(audioBlob)
    const audio = new Audio()
    if (!isCurrentSpeechRequest(speechReservation.token) || speechReservation.isCancelled()) {
      try {
        URL.revokeObjectURL(audioUrl)
      } catch (error) {
        console.debug('[TTS] Audio URL revoke failed for stale request:', error.message)
      }
      return
    }
    currentAudio = audio

    audio.preload = 'auto'
    audio.loop = false
    audio.src = audioUrl

    return new Promise((resolve, reject) => {
      let settled = false
      let forceStopTimer = null
      let playRequested = false

      const cleanup = () => {
        if (forceStopTimer) {
          clearTimeout(forceStopTimer)
          forceStopTimer = null
        }
        try {
          URL.revokeObjectURL(audioUrl)
        } catch (error) {
          console.debug('[TTS] Audio URL revoke failed:', error.message)
        }
        if (currentAudio === audio) {
          currentAudio = null
        }
        if (currentAudioCancel) {
          currentAudioCancel = null
        }
        if (activeSpeechToken === speechReservation.token) {
          activeSpeechToken = 0
        }
      }

      const settle = (type, payload) => {
        if (settled) return
        settled = true
        signalSpeakingMode(false)
        cleanup()
        if (type === 'reject') {
          reject(payload)
        } else {
          resolve(payload)
        }
      }

      currentAudioCancel = () => {
        try {
          if (audio.readyState > 0) {
            audio.pause()
            if (audio.currentTime > 0) {
              audio.currentTime = 0
            }
          }
        } catch (error) {
          console.debug('[TTS] Audio cancellation failed:', error.message)
        }
        if (activeSpeechToken === speechReservation.token) {
          activeSpeechToken = 0
        }
        settle('resolve')
      }

      const fallbackFromPlaybackFailure = (cause) => {
        console.warn('[TTS] Falling back to browser speech after audio playback failure:', cause)
        // Playback failure means the ElevenLabs audio was unusable: a failure.
        ttsCircuitBreaker.recordFailure()
        setTtsOutcome('browser_fallback', {
          code: 'TTS_PLAYBACK_FAILED',
          message: 'Audio playback failed',
          voiceProfile: voice_profile || voice_id || null,
          textLength: speechText.length
        })
        speakWithBrowserFallbackOrThrow(
          speechText,
          { voice_profile: voice_profile || voice_id, maxDurationMs },
          'TTS_PLAYBACK_FAILED',
          'Audio playback failed',
          cause
        )
          .then(() => settle('resolve'))
          .catch(fallbackErr => settle('reject', fallbackErr))
      }

      audio.onplaying = () => {
        console.log('[TTS] Audio playing')
        setTtsOutcome('provider_audio_playing', {
          voiceProfile: voice_profile || voice_id || null,
          textLength: speechText.length
        })
        signalSpeakingMode(true)
      }

      audio.onended = () => {
        console.log('[TTS] Audio playback completed')
        // ElevenLabs audio played all the way through: a clean success.
        ttsCircuitBreaker.recordSuccess()
        setTtsOutcome('provider_audio_completed', {
          voiceProfile: voice_profile || voice_id || null,
          textLength: speechText.length
        })
        settle('resolve')
      }

      audio.onerror = (err) => {
        console.error('[TTS] Audio playback error:', err)
        console.error('[TTS] Audio error details:', {
          code: audio.error?.code,
          message: audio.error?.message,
          MEDIA_ERR_ABORTED: audio.error?.code === 1,
          MEDIA_ERR_NETWORK: audio.error?.code === 2,
          MEDIA_ERR_DECODE: audio.error?.code === 3,
          MEDIA_ERR_SRC_NOT_SUPPORTED: audio.error?.code === 4
        })
        fallbackFromPlaybackFailure(audio.error || err)
      }

      if (Number.isFinite(maxDurationMs) && maxDurationMs > 0) {
        forceStopTimer = setTimeout(() => {
          console.warn('[TTS] Max playback duration reached; stopping speech')
          if (typeof currentAudioCancel === 'function') {
            currentAudioCancel()
          }
        }, maxDurationMs)
      }

      audio.oncanplay = () => {
        if (playRequested || settled) return
        playRequested = true
        audio.oncanplay = null

        audio.play()
          .then(() => {
            console.log('[TTS] Audio.play() started')
          })
          .catch((playError) => {
            console.error('[TTS] Audio.play() failed:', playError)
            audio.volume = 1.0
            audio.play()
              .then(() => {
                console.log('[TTS] Retry with volume=1.0 succeeded')
              })
              .catch((retryError) => {
                fallbackFromPlaybackFailure(retryError)
              })
          })
      }
    })

  } catch (error) {
    if (speechReservation) {
      if (!isCurrentSpeechRequest(speechReservation.token) || speechReservation.isCancelled()) {
        clearSpeechReservation(speechReservation.token, speechReservation.pendingAudio)
        return
      }
      clearSpeechReservation(speechReservation.token, speechReservation.pendingAudio)
    }
    if (error?.ttsFailure) {
      console.error('[TTS] Speech failed after fallback attempt:', error)
      throw error
    }
    console.error('[TTS] Request error:', error)
    // The request never reached a usable ElevenLabs response (network/gateway error): a failure.
    ttsCircuitBreaker.recordFailure()
    setTtsOutcome('browser_fallback', {
      code: 'TTS_REQUEST_FAILED',
      message: 'TTS request failed',
      voiceProfile: options.voice_profile || options.voice_id || null,
      textLength: speechText.length
    })
    return speakWithBrowserFallbackOrThrow(
      speechText,
      { voice_profile: options.voice_profile || options.voice_id, maxDurationMs },
      'TTS_REQUEST_FAILED',
      'TTS request failed',
      error
    )
  }
}

function canUseBrowserSpeech() {
  return typeof window !== 'undefined' &&
    typeof window.speechSynthesis !== 'undefined' &&
    typeof window.SpeechSynthesisUtterance !== 'undefined'
}

function pickBrowserVoice(voices, hint) {
  if (!Array.isArray(voices) || voices.length === 0) return null
  if (!hint) {
    return voices.find(v => /en[-_]?US/i.test(v.lang)) || voices[0]
  }
  const lowerHint = hint.toLowerCase()
  return voices.find(v => v.name.toLowerCase().includes(lowerHint)) ||
    voices.find(v => /en[-_]?US/i.test(v.lang)) ||
    voices[0]
}

function speakWithBrowserVoice(
  text,
  {
    voice_profile,
    maxDurationMs,
    manageSpeakingSignal = true,
    onPlaybackStart = null
  } = {}
) {
  if (!text || !canUseBrowserSpeech()) {
    return null
  }

  try {
    const synth = window.speechSynthesis
    const utterance = new SpeechSynthesisUtterance(text)
    const voices = synth.getVoices()
    const targetVoice = pickBrowserVoice(voices, voice_profile)
    if (targetVoice) {
      utterance.voice = targetVoice
    }
    utterance.rate = 1
    utterance.pitch = 1

    return new Promise((resolve, reject) => {
      let settled = false
      let forceStopTimer = null

      const settle = (type, payload) => {
        if (settled) return
        settled = true
        if (manageSpeakingSignal) {
          signalSpeakingMode(false)
        }
        if (forceStopTimer) {
          clearTimeout(forceStopTimer)
          forceStopTimer = null
        }
        fallbackUtterance = null
        fallbackCancel = null
        if (type === 'reject') {
          reject(payload)
        } else {
          resolve(payload)
        }
      }

      fallbackUtterance = utterance
      fallbackCancel = () => {
        try {
          synth.cancel()
        } catch (error) {
          console.debug('[TTS] Browser speech cancel failed:', error.message)
        }
        settle('resolve')
      }

      utterance.onstart = () => {
        console.log('[TTS] Browser speech started - signaling speaking mode ON')
        if (manageSpeakingSignal) {
          signalSpeakingMode(true)
        }
        if (typeof onPlaybackStart === 'function') {
          onPlaybackStart()
        }
      }

      utterance.onend = () => {
        console.log('[TTS] Browser speech ended - signaling speaking mode OFF')
        settle('resolve')
      }

      utterance.onerror = (err) => {
        console.error('[TTS] Browser speech synthesis failed:', err)
        settle('reject', err.error || err)
      }

      if (Number.isFinite(maxDurationMs) && maxDurationMs > 0) {
        forceStopTimer = setTimeout(() => {
          console.warn('[TTS] Browser speech max duration reached; stopping')
          if (typeof fallbackCancel === 'function') {
            fallbackCancel()
          }
        }, maxDurationMs)
      }

      try {
        synth.cancel()
        synth.speak(utterance)
      } catch (err) {
        fallbackUtterance = null
        fallbackCancel = null
        reject(err)
      }
    })
  } catch (err) {
    console.error('[TTS] Failed to use browser speech synthesis:', err)
    return null
  }
}

/**
 * Speak with Vicky's custom voice
 * @param {string} text - Text to speak
 */
export function speakAsVicky(text) {
  return speak(text, { voice_profile: 'vicky' })
}

/**
 * Speak with LoRa's custom voice
 * @param {string} text - Text to speak
 */
export function speakAsLora(text, options = {}) {
  return speak(text, { ...options, voice_profile: 'lora' })
}

/**
 * Speak with Doc's custom voice
 * @param {string} text - Text to speak
 */
export function speakAsDoc(text) {
  return speak(text, { voice_profile: 'doc' })
}

/**
 * Speak with Dewey's custom voice
 * @param {string} text - Text to speak
 */
export function speakAsDewey(text) {
  return speak(text, {
    voice_profile: 'dewey',
    trimFiller: true
  })
}

/**
 * Speak with Sam's custom voice (Scorekeeper)
 * @param {string} text - Text to speak
 */
export function speakAsSam(text) {
  return speak(text, { voice_profile: 'sam' })
}

/**
 * Speak with LED Blinky's custom voice
 * @param {string} text - Text to speak
 * @param {object} options - Standard speech options
 */
export function speakAsBlinky(text, options = {}) {
  return speak(text, { ...options, voice_profile: 'blinky' })
}

/**
 * Check if TTS is available
 * @returns {Promise<boolean>}
 */
export async function isTTSAvailable() {
  try {
    const response = await fetch(gatewayEndpoint(HEALTH_ENDPOINT), {
      headers: buildStandardHeaders({ panel: 'voice', scope: 'state' })
    })
    if (!response.ok) return false
    const health = await response.json()
    return health.services?.tts?.available || false
  } catch (error) {
    console.debug('[TTS] Health check failed:', error.message)
    return false
  }
}
