/*
 * Arcade Assistant Human Index
 * Owner: shared STT adapter
 * Purpose: Provides the provider-neutral transcription boundary used by gateway voice transports.
 * Current provider: OpenAI transcription, optionally routed through the existing Supabase proxy function.
 * Does not own: Browser microphone capture, WebSocket session buffering, AI persona chat, TTS playback, or disk writes.
 * Safety: AI_CALL, READ_ONLY. This adapter must not persist audio or transcripts.
 */
import { Blob } from 'buffer'

const DEFAULT_OPENAI_TRANSCRIPTION_URL = 'https://api.openai.com/v1/audio/transcriptions'
const DEFAULT_STT_PROVIDER = 'openai'
const DEFAULT_STT_MODEL = 'whisper-1'
const DEFAULT_STT_PROXY_FUNCTION = 'whisper-proxy'

function truthyEnv(value) {
  return ['1', 'true', 'yes', 'on'].includes(String(value || '').trim().toLowerCase())
}

function hasConfiguredValue(value) {
  const normalized = String(value ?? '').trim()
  return normalized !== '' && normalized.toLowerCase() !== 'placeholder-boot-only'
}

function normalizeProvider(provider) {
  const value = String(provider || DEFAULT_STT_PROVIDER).trim().toLowerCase()
  if (value === 'whisper' || value === 'whisper_openai' || value === 'openai_whisper') {
    return 'openai'
  }
  return value || DEFAULT_STT_PROVIDER
}

function getSupabaseServiceKey() {
  return process.env.SUPABASE_SERVICE_ROLE_KEY || process.env.SUPABASE_SERVICE_KEY || ''
}

function getDirectOpenAiApiKey() {
  const key = process.env.WHISPER_API_KEY || process.env.OPENAI_API_KEY || ''
  return hasConfiguredValue(key) ? key : ''
}

function isJwtLikeKey(value) {
  const token = String(value || '').trim()
  if (!token.startsWith('eyJ')) return false
  return token.split('.').length === 3
}

function getSupabaseAnonJwt() {
  const anonKey = process.env.SUPABASE_ANON_KEY || ''
  return isJwtLikeKey(anonKey) ? anonKey : ''
}

function isSupabaseInvalidJwtError(status, text) {
  return status === 401 && /invalid\s+jwt|jwt\s+invalid|missing\s+authorization/i.test(String(text || ''))
}

function classifyProviderError(status, message, providerCode) {
  if (providerCode) return providerCode
  if (status === 401 || /invalid\s+jwt|not\s+authorized|unauthori[sz]ed/i.test(String(message || ''))) {
    return 'NOT_AUTHORIZED'
  }
  return 'STT_ERROR'
}

export function getSttConfig() {
  const provider = normalizeProvider(process.env.STT_PROVIDER)
  const model = process.env.STT_MODEL || process.env.WHISPER_MODEL || DEFAULT_STT_MODEL
  const proxyFunction =
    process.env.STT_PROXY_FUNCTION || process.env.STT_SUPABASE_FUNCTION || DEFAULT_STT_PROXY_FUNCTION
  const supabaseServiceKey = getSupabaseServiceKey()
  const supabaseAnonJwt = getSupabaseAnonJwt()
  const supabaseAuthMode = isJwtLikeKey(supabaseServiceKey) ? 'bearer_jwt' : 'apikey_with_anon_bearer'
  const hasSupabaseBearer = supabaseAuthMode === 'bearer_jwt' || !!supabaseAnonJwt
  const useSupabaseProxy = (
    provider === 'openai' &&
    !truthyEnv(process.env.STT_FORCE_DIRECT) &&
    !!(process.env.SUPABASE_URL && supabaseServiceKey && hasSupabaseBearer)
  )

  return {
    provider,
    model,
    proxyFunction,
    useSupabaseProxy,
    supabaseAuthMode,
    supabaseUrl: process.env.SUPABASE_URL || '',
    supabaseServiceKey,
    supabaseAnonJwt,
    directApiKey: getDirectOpenAiApiKey(),
    openAiTranscriptionUrl:
      process.env.STT_OPENAI_TRANSCRIPTION_URL ||
      process.env.WHISPER_API_URL ||
      DEFAULT_OPENAI_TRANSCRIPTION_URL
  }
}

export function hasConfiguredSttProvider(config = getSttConfig()) {
  if (config.provider !== 'openai') return false
  return config.useSupabaseProxy || !!config.directApiKey
}

export async function transcribeAudio({
  audioBuffer,
  mimeType = 'audio/webm',
  requestId,
  logger = console
}) {
  const config = getSttConfig()

  if (config.provider !== 'openai') {
    const error = new Error(`STT provider is not implemented: ${config.provider}`)
    error.status = 501
    error.code = 'NOT_CONFIGURED'
    throw error
  }

  if (!hasConfiguredSttProvider(config)) {
    const error = new Error('STT not configured')
    error.status = 501
    error.code = 'NOT_CONFIGURED'
    throw error
  }

  return transcribeWithOpenAi({
    audioBuffer,
    mimeType,
    requestId,
    logger,
    config
  })
}

async function transcribeWithOpenAi({ audioBuffer, mimeType, requestId, logger, config }) {
  const blob = new Blob([audioBuffer], { type: mimeType })
  const fileName = mimeType.includes('wav') ? 'audio.wav' : 'audio.webm'
  const url = config.useSupabaseProxy
    ? `${config.supabaseUrl}/functions/v1/${config.proxyFunction}`
    : config.openAiTranscriptionUrl

  logger.info?.('[STT Adapter] Sending audio to transcription provider', {
    requestId,
    provider: config.provider,
    model: config.model,
    bufferSize: audioBuffer.length,
    blobType: blob.type,
    fileName,
    routeVia: config.useSupabaseProxy ? `Supabase ${config.proxyFunction}` : 'Direct OpenAI',
    url
  })

  let res
  if (config.useSupabaseProxy) {
    const headers = {
      'Content-Type': 'application/json'
    }
    if (config.supabaseAuthMode === 'bearer_jwt') {
      headers.Authorization = `Bearer ${config.supabaseServiceKey}`
    } else {
      // Supabase's newer sb_secret_* keys are opaque API keys. The Edge
      // Functions gateway still requires an Authorization header, so use the
      // public anon JWT there and keep the secret in apikey.
      headers.apikey = config.supabaseServiceKey
      headers.Authorization = `Bearer ${config.supabaseAnonJwt}`
    }

    res = await fetch(url, {
      method: 'POST',
      headers,
      body: JSON.stringify({
        file: audioBuffer.toString('base64'),
        filename: fileName,
        model: config.model,
        language: 'en'
      })
    })
  } else {
    const formData = new FormData()
    formData.append('file', blob, fileName)
    formData.append('model', config.model)
    formData.append('language', 'en')

    res = await fetch(url, {
      method: 'POST',
      headers: {
        'Authorization': `Bearer ${config.directApiKey}`
      },
      body: formData
    })
  }

  if (!res.ok) {
    const errText = await safeText(res)
    if (config.useSupabaseProxy && config.directApiKey && isSupabaseInvalidJwtError(res.status, errText)) {
      logger.warn?.('[STT Adapter] Supabase STT proxy rejected credentials; retrying direct OpenAI transcription', {
        requestId,
        provider: config.provider,
        status: res.status,
        proxyFunction: config.proxyFunction,
        supabaseAuthMode: config.supabaseAuthMode
      })
      return transcribeWithOpenAi({
        audioBuffer,
        mimeType,
        requestId,
        logger,
        config: {
          ...config,
          useSupabaseProxy: false
        }
      })
    }

    const providerError = parseJsonObject(errText)
    const message =
      providerError?.error ||
      providerError?.message ||
      `STT provider ${res.status}: ${errText || 'Unknown error'}`
    logger.error?.('[STT Adapter] Transcription provider error', {
      requestId,
      provider: config.provider,
      status: res.status,
      statusText: res.statusText,
      error: errText
    })
    const error = new Error(message)
    error.status = res.status
    error.code = classifyProviderError(res.status, message, providerError?.code)
    throw error
  }

  const data = await res.json()
  return data?.text?.trim() || ''
}

async function safeText(res) {
  try {
    return await res.text()
  } catch {
    return ''
  }
}

function parseJsonObject(text) {
  if (!text) return null
  try {
    const data = JSON.parse(text)
    return data && typeof data === 'object' ? data : null
  } catch {
    return null
  }
}
