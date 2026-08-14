import express from 'express';
import { Readable } from 'node:stream';
import { errors } from '../lib/errors.js';

const router = express.Router();

// In-memory, non-persistent quota tracker (keyed by x-device-id)
const ttsUsage = new Map(); // deviceId -> { day: 'YYYY-MM-DD', chars: number }
const DAILY_LIMIT = Number(process.env.TTS_DAILY_LIMIT || 250000);
function today() { return new Date().toISOString().slice(0, 10); }
function bump(deviceId, chars) {
  const d = today();
  const cur = ttsUsage.get(deviceId) || { day: d, chars: 0 };
  if (cur.day !== d) { cur.day = d; cur.chars = 0; }
  cur.chars += chars;
  ttsUsage.set(deviceId, cur);
  return cur.chars;
}
function hasConfiguredValue(value) {
  const normalized = String(value ?? '').trim();
  return normalized !== '' && normalized.toLowerCase() !== 'placeholder-boot-only';
}

function hasElevenLabsApiKey() {
  return hasConfiguredValue(process.env.ELEVENLABS_API_KEY);
}

function getSupabaseTtsProxyAuth() {
  const publishableKey = process.env.SUPABASE_PUBLISHABLE_KEY || process.env.SUPABASE_ANON_KEY;
  const deviceId = process.env.AA_DEVICE_ID || process.env.AA_CABINET_ID;
  const deviceToken = process.env.AA_DEVICE_TOKEN || process.env.AA_SERVICE_TOKEN;
  if (
    !hasConfiguredValue(process.env.SUPABASE_URL)
    || !hasConfiguredValue(publishableKey)
    || !hasConfiguredValue(deviceId)
    || !hasConfiguredValue(deviceToken)
  ) {
    return null;
  }
  return {
    apikey: publishableKey,
    'x-device-id': deviceId,
    'x-device-token': deviceToken
  };
}

function hasSupabaseTtsProxy() {
  return Boolean(getSupabaseTtsProxyAuth());
}

export function getEffectiveTtsConfiguration({ fastapiUrl = null } = {}) {
  const directConfigured = hasElevenLabsApiKey();
  const proxyConfigured = hasSupabaseTtsProxy();
  const forceDirect = ['1', 'true', 'yes', 'on'].includes(
    String(process.env.TTS_FORCE_DIRECT || '').trim().toLowerCase()
  );

  if (!directConfigured && !proxyConfigured) {
    return hasConfiguredValue(fastapiUrl)
      ? { configured: true, provider: 'fastapi-local' }
      : { configured: false, provider: 'unconfigured' };
  }
  if (forceDirect) {
    return directConfigured
      ? { configured: true, provider: 'elevenlabs-direct' }
      : { configured: false, provider: 'unconfigured' };
  }
  if (proxyConfigured) return { configured: true, provider: 'supabase-elevenlabs-proxy' };
  if (directConfigured) return { configured: true, provider: 'elevenlabs-direct' };
  return { configured: false, provider: 'unconfigured' };
}

const TTS_LOG_MAX_LATENCY_MS = 60000;
const TTS_ERROR_CODE_HEADER = 'x-aa-tts-error-code';
const SAFE_PROXY_TTS_ERROR_CODES = new Set([
  'TTS_EDGE_AUTH_FAILED',
  'TTS_EDGE_SCOPE_DENIED',
  'TTS_EDGE_RATE_LIMITED',
  'TTS_EDGE_AUTH_UNAVAILABLE',
  'TTS_UPSTREAM_NOT_CONFIGURED',
  'TTS_UPSTREAM_AUTH_FAILED',
  'TTS_UPSTREAM_QUOTA_EXCEEDED',
  'TTS_UPSTREAM_RATE_LIMITED',
  'TTS_UPSTREAM_PROVIDER_ERROR',
  'TTS_PROXY_INTERNAL_ERROR'
]);

function isUpstreamQuotaFailure(bodyText) {
  // WHY(TTS-QUOTA-401): ElevenLabs reports credit exhaustion as HTTP 401 with a
  // quota_exceeded code, NOT 429. Classified on status alone it looks identical to
  // an auth rejection, so an exhausted account was reported as a generic provider
  // error and sent operators hunting for a bad key. Read the upstream code instead.
  if (!bodyText) return false;
  return /quota_exceeded|exceeds your quota/i.test(bodyText);
}

function classifyTtsProviderFailure(provider, response, bodyText = '') {
  if (isUpstreamQuotaFailure(bodyText)) {
    return { errorCode: 'TTS_QUOTA_EXCEEDED', status: 429 };
  }
  if (provider === 'supabase-elevenlabs-proxy') {
    const proxyCode = response.headers.get(TTS_ERROR_CODE_HEADER);
    if (proxyCode === 'TTS_UPSTREAM_QUOTA_EXCEEDED') {
      // The proxy already recognised an exhausted voice account. Surface it as a
      // quota outcome so the panel says "quota" rather than a generic provider error.
      return { errorCode: 'TTS_QUOTA_EXCEEDED', status: 429 };
    }
    if (SAFE_PROXY_TTS_ERROR_CODES.has(proxyCode)) {
      const status = proxyCode === 'TTS_UPSTREAM_NOT_CONFIGURED'
        ? 501
        : proxyCode.startsWith('TTS_UPSTREAM_') || proxyCode === 'TTS_PROXY_INTERNAL_ERROR'
          ? 502
          : response.status;
      return { errorCode: proxyCode, status };
    }
    if ([401, 403, 429].includes(response.status)) {
      return { errorCode: 'TTS_PROVIDER_HTTP_ERROR', status: 502 };
    }
  }
  if (
    provider === 'elevenlabs-direct'
    && (response.status === 401 || response.status === 403)
  ) {
    return { errorCode: 'TTS_UPSTREAM_AUTH_FAILED', status: 502 };
  }
  if (provider === 'elevenlabs-direct' && response.status === 429) {
    return { errorCode: 'TTS_UPSTREAM_RATE_LIMITED', status: 502 };
  }
  return { errorCode: 'TTS_PROVIDER_HTTP_ERROR', status: response.status };
}

function normalizeDeviceIdentifier(value) {
  const raw = Array.isArray(value) ? value[0] : value;
  const normalized = String(raw ?? '')
    .trim()
    .replace(/[^a-zA-Z0-9._:-]/g, '_')
    .slice(0, 80);
  return normalized || 'unknown';
}

function resolveVoiceSelection(payload) {
  const requestedProfile = typeof payload.voice_profile === 'string'
    ? payload.voice_profile
    : '';
  if (
    requestedProfile
    && Object.prototype.hasOwnProperty.call(ELEVENLABS_CONFIG.voiceProfiles, requestedProfile)
  ) {
    return {
      persona: requestedProfile,
      voiceId: ELEVENLABS_CONFIG.voiceProfiles[requestedProfile]
    };
  }
  return {
    persona: payload.voice_id ? 'custom' : 'adam',
    voiceId: payload.voice_id || ELEVENLABS_CONFIG.defaultVoiceId
  };
}

function createTtsOutcomeLogger(req, payload, startedAt) {
  const textLength = typeof payload.text === 'string' ? payload.text.length : 0;
  const { persona } = resolveVoiceSelection(payload);
  let logged = false;

  return ({ provider = null, providerStatus = null, result, errorCode = null }) => {
    if (logged) return;
    logged = true;
    const elapsed = Math.round(Date.now() - startedAt);
    console.log('[TTS]', {
      device_id: normalizeDeviceIdentifier(req.headers['x-device-id']),
      persona,
      text_length: textLength,
      provider,
      provider_status: Number.isInteger(providerStatus) ? providerStatus : null,
      result,
      latency_ms: Math.max(0, Math.min(TTS_LOG_MAX_LATENCY_MS, elapsed)),
      error_code: errorCode
    });
  };
}

router.post('/lighting-command', async (req, res) => {
  try {
    if (req.headers['x-scope'] !== 'state') {
      return res.status(400).json({
        error: 'Invalid scope',
        message: 'Voice lighting commands require x-scope: state'
      });
    }
    const backendUrl = req.app.locals.fastapiUrl;
    if (!backendUrl) {
      return res.status(503).json({
        error: 'FastAPI unavailable',
        message: 'Voice lighting service is not configured'
      });
    }
    const response = await fetch(`${backendUrl}/api/voice/lighting-command`, {
      method: 'POST',
      headers: {
        'Content-Type': 'application/json',
        ...(req.headers['x-scope'] ? { 'x-scope': req.headers['x-scope'] } : {}),
        ...(req.headers['x-turn-mode'] ? { 'x-turn-mode': req.headers['x-turn-mode'] } : {}),
        ...(req.headers['x-device-id'] ? { 'x-device-id': req.headers['x-device-id'] } : {}),
        ...(req.headers['x-panel'] ? { 'x-panel': req.headers['x-panel'] } : {}),
        ...(req.headers['x-corr-id'] ? { 'x-corr-id': req.headers['x-corr-id'] } : {}),
        ...(req.headers['x-user-profile'] ? { 'x-user-profile': req.headers['x-user-profile'] } : {})
      },
      body: JSON.stringify(req.body || {})
    });

    res.status(response.status);
    response.headers.forEach((value, key) => {
      res.setHeader(key, value);
    });
    if (!response.body) {
      return res.end();
    }
    return Readable.fromWeb(response.body).pipe(res);
  } catch (error) {
    console.error('[Voice Lighting Proxy] FastAPI unavailable:', error);
    return res.status(503).json({
      error: 'FastAPI unavailable',
      message: 'Voice lighting service is unavailable'
    });
  }
});

// ElevenLabs configuration
const ELEVENLABS_CONFIG = {
  baseUrl: 'https://api.elevenlabs.io/v1',
  defaultVoiceId: 'pNInz6obpgDQGcFmaJgB', // Adam voice
  maxTextLength: 2500,
  timeoutMs: 30000,
  // WHY(TTS-VOICE-PARITY): there are THREE persona->voice maps and they must be
  // edited together, never one alone:
  //   1. this object                      - used when the Supabase proxy is active
  //   2. backend/routers/tts.py           - used when the gateway falls to fastapi-local
  //   3. gateway/lib/ttsVoices.js         - what /health advertises as services.tts.voices
  // Which one governs depends on the LAUNCHER: start-aa.bat loads the credential vault
  // so this map wins, while `npm start`, `npm run dev:gateway` and
  // Start-Arcade-Assistant-8787.bat run node directly with no vault, so TTS degrades to
  // fastapi-local and the backend map wins instead - same request, different voice.
  // These fallbacks previously disagreed with the other two for six of nine personas,
  // and two collided: gunner reused chuck's id and doc reused adam's. A clone or
  // re-provision that regenerates .env without the *_VOICE_ID block silently swapped
  // six voices and merged two pairs, indistinguishable from "the voice ids are mixed up".
  // Note: `adam` and `godot` below are NOT env-backed, so no .env edit can steer them.
  voiceProfiles: {
    dewey: process.env.DEWEY_VOICE_ID || 't0A4EWIngExKpUqW6AWI',
    vicky: process.env.VICKY_VOICE_ID || '21m00Tcm4TlvDq8ikWAM',
    lora: process.env.LORA_VOICE_ID || 'EXAVITQu4vr4xnSDxMaL',
    sam: process.env.SAM_VOICE_ID || 'nPczCjzI2devNBz1zQrb', // Scorekeeper Sam - enthusiastic referee voice
    doc: process.env.DOC_VOICE_ID || 'onwK4e9ZLuTAKqWW03F9', // Doc health assistant voice
    adam: 'pNInz6obpgDQGcFmaJgB',
    blinky: process.env.BLINKY_VOICE_ID || 'DTKMou8ccj1ZaWGBiotd',
    godot: process.env.GODOT_VOICE_ID || 'OYWwCdDHouzDwiZJWOOu', // Godot voice
    chuck: process.env.CHUCK_VOICE_ID || 'OBLxU3DhFiBOh33EeRvi',
    gunner: process.env.GUNNER_VOICE_ID || 'BaM0BNY0ovEPFiJpeus8',
    wiz: process.env.WIZ_VOICE_ID || 'JBFqnCBsd6RMkjVDRZzb' // Console Wizard voice
  }
};

async function proxyTtsToFastApi(req, res, logOutcome) {
  const backendUrl = req.app.locals.fastapiUrl;
  const response = await fetch(`${backendUrl}/api/voice/tts`, {
    method: 'POST',
    headers: {
      'Content-Type': 'application/json',
      ...(req.headers['x-device-id'] ? { 'x-device-id': req.headers['x-device-id'] } : {})
    },
    body: JSON.stringify(req.body || {})
  });

  logOutcome({
    provider: 'fastapi-local',
    providerStatus: response.status,
    result: response.ok ? 'success' : 'provider_error',
    errorCode: response.ok ? null : 'TTS_BACKEND_HTTP_ERROR'
  });

  res.status(response.status);
  response.headers.forEach((value, key) => {
    res.setHeader(key, value);
  });
  if (!response.body) {
    return res.end();
  }
  return Readable.fromWeb(response.body).pipe(res);
}

async function readProviderFailureBody(response) {
  // Reading drains the upstream socket AND lets classifyTtsProviderFailure see the
  // provider's own error code. Capped so a misbehaving provider cannot buffer an
  // unbounded payload into the gateway. This text is never returned to the client.
  try {
    const text = await response.text();
    return typeof text === 'string' ? text.slice(0, 2000) : '';
  } catch {
    // The client receives the provider status even if private response cleanup fails.
    return '';
  }
}

router.post('/tts', async (req, res) => {
  const startedAt = Date.now();
  const payload = req.body && typeof req.body === 'object' ? req.body : {};
  const logOutcome = createTtsOutcomeLogger(req, payload, startedAt);
  const ttsConfiguration = getEffectiveTtsConfiguration({
    fastapiUrl: req.app.locals.fastapiUrl
  });
  const selectedProvider = ttsConfiguration.configured ? ttsConfiguration.provider : null;
  const deferForcedDirectRejection = !ttsConfiguration.configured && hasSupabaseTtsProxy();

  if (!ttsConfiguration.configured && !deferForcedDirectRejection) {
    logOutcome({ result: 'unconfigured', errorCode: 'TTS_NOT_CONFIGURED' });
    return res.status(501).json({ code: 'NOT_CONFIGURED', service: 'tts' });
  }

  if (ttsConfiguration.provider === 'fastapi-local') {
    try {
      return await proxyTtsToFastApi(req, res, logOutcome);
    } catch {
      logOutcome({
        provider: 'fastapi-local',
        result: 'backend_unavailable',
        errorCode: 'TTS_BACKEND_UNAVAILABLE'
      });
      return res.status(503).json({
        code: 'TTS_BACKEND_UNAVAILABLE',
        service: 'tts',
        message: 'Local TTS service is unavailable'
      });
    }
  }

  try {
    // Use turbo_v2_5 for lowest latency (faster response time)
    const { text, model_id = 'eleven_turbo_v2_5' } = payload;
    const { voiceId: resolvedVoiceId } = resolveVoiceSelection(payload);

    if (!text || typeof text !== 'string') {
      logOutcome({
        provider: selectedProvider,
        result: 'invalid_request',
        errorCode: 'TTS_INVALID_TEXT'
      });
      return res.status(400).json({
        error: 'Invalid request',
        message: 'text is required and must be a string'
      });
    }

    if (text.length > ELEVENLABS_CONFIG.maxTextLength) {
      logOutcome({
        provider: selectedProvider,
        result: 'invalid_request',
        errorCode: 'TTS_TEXT_TOO_LONG'
      });
      return res.status(400).json({
        error: 'Text too long',
        message: `Text must be less than ${ELEVENLABS_CONFIG.maxTextLength} characters`
      });
    }

    // Soft in-memory quota gate keyed by device
    const deviceId = req.headers['x-device-id'] || 'unknown';
    const projected = bump(deviceId, 0) + text.length;
    if (projected > DAILY_LIMIT) {
      logOutcome({
        provider: selectedProvider,
        result: 'quota_exceeded',
        errorCode: 'TTS_QUOTA_EXCEEDED'
      });
      return res.status(429).json({ code: 'TTS_QUOTA_EXCEEDED', deviceId, used: projected, limit: DAILY_LIMIT });
    }

    if (!ttsConfiguration.configured) {
      logOutcome({ result: 'unconfigured', errorCode: 'TTS_NOT_CONFIGURED' });
      return res.status(501).json({ code: 'NOT_CONFIGURED', service: 'tts' });
    }

    // Determine API endpoint and headers
    let apiUrl, headers, body;

    if (ttsConfiguration.provider === 'supabase-elevenlabs-proxy') {
      const supabaseAuth = getSupabaseTtsProxyAuth();
      // Use Supabase Edge Function
      apiUrl = `${process.env.SUPABASE_URL}/functions/v1/elevenlabs-proxy`;
      headers = {
        'Content-Type': 'application/json',
        ...supabaseAuth
      };
      body = {
        text,
        voice_id: resolvedVoiceId, // Pass voice_id in body for proxy
        model_id,
        voice_settings: {
          stability: 0.4,
          similarity_boost: 0.7,
          style: 0,
          use_speaker_boost: true
        },
        optimize_streaming_latency: 4
      };
    } else {
      // Use Direct ElevenLabs API (Legacy)
      apiUrl = `${ELEVENLABS_CONFIG.baseUrl}/text-to-speech/${resolvedVoiceId}`;
      headers = {
        'Content-Type': 'application/json',
        'xi-api-key': process.env.ELEVENLABS_API_KEY
      };
      body = {
        text,
        model_id,
        voice_settings: {
          stability: 0.4,
          similarity_boost: 0.7,
          style: 0,
          use_speaker_boost: true
        },
        optimize_streaming_latency: 4
      };
    }

    // Call API
    let timeoutId;
    let elevenLabsResponse;
    try {
      elevenLabsResponse = await Promise.race([
        fetch(apiUrl, {
          method: 'POST',
          headers,
          body: JSON.stringify(body)
        }),
        new Promise((_, reject) => {
          timeoutId = setTimeout(
            () => reject(new Error('Request timeout')),
            ELEVENLABS_CONFIG.timeoutMs
          );
        })
      ]);
    } finally {
      clearTimeout(timeoutId);
    }

    if (!elevenLabsResponse.ok) {
      const failureBody = await readProviderFailureBody(elevenLabsResponse);
      const { errorCode, status } = classifyTtsProviderFailure(
        selectedProvider,
        elevenLabsResponse,
        failureBody
      );
      logOutcome({
        provider: selectedProvider,
        providerStatus: elevenLabsResponse.status,
        result: 'provider_error',
        errorCode
      });

      return res.status(status).json({
        error: 'TTS API error',
        message: 'Failed to generate speech',
        code: errorCode,
        service: 'tts'
      });
    }

    // Stream audio response back to client
    res.setHeader('Content-Type', 'audio/mpeg');
    res.setHeader('Content-Disposition', 'attachment; filename="speech.mp3"');

    // Pipe the audio stream directly to response
    const audioBuffer = await elevenLabsResponse.arrayBuffer();
    // Update usage after success; warn at 80%
    const used = bump(deviceId, text.length);
    if (used / DAILY_LIMIT >= 0.8) res.setHeader('X-TTS-Quota-Warn', '80%');
    res.send(Buffer.from(audioBuffer));
    logOutcome({
      provider: selectedProvider,
      providerStatus: elevenLabsResponse.status,
      result: 'success'
    });

  } catch (err) {
    if (err?.message === 'Request timeout') {
      logOutcome({
        provider: selectedProvider,
        result: 'timeout',
        errorCode: 'TTS_TIMEOUT'
      });
      res.status(408).json({
        error: 'Request timeout',
        message: 'TTS request timed out'
      });
    } else {
      logOutcome({
        provider: selectedProvider,
        result: 'internal_error',
        errorCode: 'TTS_INTERNAL_ERROR'
      });
      res.status(500).json({
        error: 'Internal error',
        message: 'Failed to process TTS request'
      });
    }
  }
});

// List available voices
router.get('/voices', async (req, res) => {
  // Guard: Return 501 if ELEVENLABS_API_KEY is not configured
  if (!hasElevenLabsApiKey()) {
    return res.status(501).json({ code: 'NOT_CONFIGURED', service: 'tts' });
  }

  try {
    const voicesResponse = await fetch(`${ELEVENLABS_CONFIG.baseUrl}/voices`, {
      headers: {
        'xi-api-key': process.env.ELEVENLABS_API_KEY
      }
    });

    if (!voicesResponse.ok) {
      return res.status(voicesResponse.status).json({
        error: 'Failed to fetch voices'
      });
    }

    const voices = await voicesResponse.json();
    res.json(voices);

  } catch (err) {
    console.error('Voices fetch error:', err);
    res.status(500).json({
      error: 'Failed to fetch voices',
      message: err.message
    });
  }
});

export default router;
