import express from 'express';
import { errors } from '../lib/errors.js';
import { Readable } from 'stream';
import { DEFAULT_TTS_VOICE_ID, resolveVoiceId } from '../lib/ttsVoices.js';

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

function getSupabaseServiceKey() {
  return process.env.SUPABASE_SERVICE_ROLE_KEY || process.env.SUPABASE_SERVICE_KEY || '';
}

function isJwtLikeKey(value) {
  const token = String(value || '').trim();
  return token.startsWith('eyJ') && token.split('.').length === 3;
}

function getSupabaseAnonJwt() {
  const anonKey = process.env.SUPABASE_ANON_KEY || '';
  return isJwtLikeKey(anonKey) ? anonKey : '';
}

function getSupabaseProxyAuth() {
  const serviceKey = getSupabaseServiceKey();
  if (!hasConfiguredValue(process.env.SUPABASE_URL) || !hasConfiguredValue(serviceKey)) {
    return null;
  }

  if (isJwtLikeKey(serviceKey)) {
    return {
      mode: 'bearer_jwt',
      headers: {
        'Authorization': `Bearer ${serviceKey}`
      }
    };
  }

  const anonJwt = getSupabaseAnonJwt();
  if (!anonJwt) return null;

  return {
    mode: 'apikey_with_anon_bearer',
    headers: {
      'apikey': serviceKey,
      'Authorization': `Bearer ${anonJwt}`
    }
  };
}

function hasSupabaseTtsProxy() {
  return !!getSupabaseProxyAuth();
}

// ElevenLabs configuration
const ELEVENLABS_CONFIG = {
  baseUrl: 'https://api.elevenlabs.io/v1',
  defaultVoiceId: DEFAULT_TTS_VOICE_ID,
  maxTextLength: 2500,
  timeoutMs: 30000
};

function ttsProviderLabel(apiUrl = '') {
  const url = String(apiUrl || '');
  if (url.includes('/functions/v1/elevenlabs-proxy')) return 'supabase-elevenlabs-proxy';
  if (url.includes('api.elevenlabs.io')) return 'elevenlabs-direct';
  return 'unknown-tts-provider';
}

function safeProviderDetail(text = '') {
  return String(text || '')
    .replace(/\s+/g, ' ')
    .slice(0, 500);
}

router.post('/lighting-command', async (req, res) => {
  try {
    const backendUrl = req.app.locals.fastapiUrl || process.env.FASTAPI_URL || 'http://127.0.0.1:8000';
    const response = await fetch(`${backendUrl}/api/voice/lighting-command`, {
      method: 'POST',
      headers: {
        'Content-Type': 'application/json',
        ...(req.headers['x-device-id'] ? { 'x-device-id': req.headers['x-device-id'] } : {}),
        ...(req.headers['x-panel'] ? { 'x-panel': req.headers['x-panel'] } : {}),
        ...(req.headers['x-scope'] ? { 'x-scope': req.headers['x-scope'] } : {}),
        ...(req.headers['x-turn-mode'] ? { 'x-turn-mode': req.headers['x-turn-mode'] } : {}),
        ...(req.headers['x-corr-id'] ? { 'x-corr-id': req.headers['x-corr-id'] } : {})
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
  } catch (err) {
    console.error('[Voice Route] lighting-command proxy failed:', err);
    return res.status(503).json({
      error: 'Voice lighting command unavailable',
      message: err?.message || 'Failed to reach local voice service'
    });
  }
});

router.post('/tts', async (req, res) => {
  console.log('[TTS Route] Request received:', {
    body: req.body,
    headers: req.headers['x-device-id']
  })

  // Guard: Return 501 if neither ELEVENLABS_API_KEY nor Supabase is configured
  if (!hasElevenLabsApiKey() && !hasSupabaseTtsProxy()) {
    console.log('[TTS Route] Not configured - missing API key or Supabase credentials')
    return res.status(501).json({ code: 'NOT_CONFIGURED', service: 'tts' });
  }

  try {
    // Use turbo_v2_5 for lowest latency (faster response time)
    const { text, voice_id, voice_profile, model_id = 'eleven_turbo_v2_5' } = req.body;

    if (!text || typeof text !== 'string') {
      return res.status(400).json({
        error: 'Invalid request',
        message: 'text is required and must be a string'
      });
    }

    // Resolve voice ID: support named profiles (e.g., 'lora') or direct IDs
    const resolvedVoiceId = resolveVoiceId({
      voiceId: voice_id,
      voiceProfile: voice_profile
    });

    if (text.length > ELEVENLABS_CONFIG.maxTextLength) {
      return res.status(400).json({
        error: 'Text too long',
        message: `Text must be less than ${ELEVENLABS_CONFIG.maxTextLength} characters`
      });
    }

    // Soft in-memory quota gate keyed by device
    const deviceId = req.headers['x-device-id'] || 'unknown';
    const projected = bump(deviceId, 0) + text.length;
    if (projected > DAILY_LIMIT) {
      return res.status(429).json({ code: 'TTS_QUOTA_EXCEEDED', deviceId, used: projected, limit: DAILY_LIMIT });
    }

    // Determine API endpoint and headers
    let apiUrl, headers, body;

    // Optional override to force direct ElevenLabs (skip Supabase proxy)
    const forceDirect = ['1', 'true', 'yes', 'on'].includes(String(process.env.TTS_FORCE_DIRECT || '').trim().toLowerCase())

    if (!forceDirect && hasSupabaseTtsProxy()) {
      const supabaseAuth = getSupabaseProxyAuth();
      // Use Supabase Edge Function
      apiUrl = `${process.env.SUPABASE_URL}/functions/v1/elevenlabs-proxy`;
      headers = {
        'Content-Type': 'application/json',
        ...supabaseAuth.headers,
        'x-device-id': String(deviceId || process.env.AA_DEVICE_ID || 'unknown-cabinet')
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
      if (!hasElevenLabsApiKey()) {
        console.log('[TTS Route] Direct ElevenLabs disabled - API key missing or placeholder')
        return res.status(501).json({ code: 'NOT_CONFIGURED', service: 'tts' });
      }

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
    const provider = ttsProviderLabel(apiUrl);

    // Call API
    const elevenLabsResponse = await Promise.race([
      fetch(apiUrl, {
        method: 'POST',
        headers,
        body: JSON.stringify(body)
      }),
      new Promise((_, reject) =>
        setTimeout(() => reject(new Error('Request timeout')), ELEVENLABS_CONFIG.timeoutMs)
      )
    ]);

    if (!elevenLabsResponse.ok) {
      const error = await elevenLabsResponse.text();
      const detail = safeProviderDetail(error);
      console.error('TTS provider error:', {
        provider,
        status: elevenLabsResponse.status,
        voice_profile: voice_profile || null,
        voice_id: resolvedVoiceId,
        detail
      });

      return res.status(elevenLabsResponse.status).json({
        error: 'TTS API error',
        code: 'TTS_PROVIDER_ERROR',
        message: `${provider} failed to generate speech`,
        provider,
        provider_status: elevenLabsResponse.status,
        voice_profile: voice_profile || null,
        voice_id: resolvedVoiceId,
        detail
      });
    }

    // Pipe the audio stream directly to response
    const audioBuffer = await elevenLabsResponse.arrayBuffer();
    if (!audioBuffer || audioBuffer.byteLength === 0) {
      console.error('TTS provider returned empty audio:', {
        provider,
        voice_profile: voice_profile || null,
        voice_id: resolvedVoiceId
      });
      return res.status(502).json({
        error: 'TTS API error',
        code: 'TTS_EMPTY_AUDIO',
        message: `${provider} returned empty audio`,
        provider,
        voice_profile: voice_profile || null,
        voice_id: resolvedVoiceId
      });
    }

    // Stream audio response back to client
    res.setHeader('Content-Type', 'audio/mpeg');
    res.setHeader('Content-Disposition', 'attachment; filename="speech.mp3"');
    // Update usage after success; warn at 80%
    const used = bump(deviceId, text.length);
    if (used / DAILY_LIMIT >= 0.8) res.setHeader('X-TTS-Quota-Warn', '80%');
    res.send(Buffer.from(audioBuffer));

  } catch (err) {
    console.error('TTS error:', err);

    if (err.message === 'Request timeout') {
      res.status(408).json({
        error: 'Request timeout',
        code: 'TTS_REQUEST_TIMEOUT',
        message: 'TTS request timed out'
      });
    } else {
      res.status(500).json({
        error: 'Internal error',
        code: 'TTS_PROXY_ERROR',
        message: err?.message || 'Failed to process TTS request'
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

