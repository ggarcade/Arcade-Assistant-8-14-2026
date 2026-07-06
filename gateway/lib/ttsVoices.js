export const DEFAULT_TTS_VOICE_ID = 'pNInz6obpgDQGcFmaJgB';

export const TTS_VOICE_PROFILES = {
  dewey: { env: 'DEWEY_VOICE_ID', fallback: 't0A4EWIngExKpUqW6AWI' },
  lora: { env: 'LORA_VOICE_ID', fallback: 'EXAVITQu4vr4xnSDxMaL' },
  blinky: { env: 'BLINKY_VOICE_ID', fallback: 'DTKMou8ccj1ZaWGBiotd' },
  chuck: { env: 'CHUCK_VOICE_ID', fallback: 'OBLxU3DhFiBOh33EeRvi' },
  wiz: { env: 'WIZ_VOICE_ID', fallback: 'JBFqnCBsd6RMkjVDRZzb' },
  vicky: { env: 'VICKY_VOICE_ID', fallback: '21m00Tcm4TlvDq8ikWAM' },
  gunner: { env: 'GUNNER_VOICE_ID', fallback: 'BaM0BNY0ovEPFiJpeus8' },
  doc: { env: 'DOC_VOICE_ID', fallback: 'onwK4e9ZLuTAKqWW03F9' },
  sam: { env: 'SAM_VOICE_ID', fallback: 'nPczCjzI2devNBz1zQrb' },
  adam: { fallback: DEFAULT_TTS_VOICE_ID }
};

function configuredOrFallback(envName, fallback) {
  const value = envName ? process.env[envName] : '';
  const normalized = String(value || '').trim();
  if (normalized && normalized.toLowerCase() !== 'placeholder-boot-only') {
    return normalized;
  }
  return fallback;
}

export function getVoiceProfiles() {
  return Object.fromEntries(
    Object.entries(TTS_VOICE_PROFILES).map(([profile, config]) => [
      profile,
      configuredOrFallback(config.env, config.fallback)
    ])
  );
}

export function resolveVoiceId({ voiceId, voiceProfile } = {}) {
  const explicit = String(voiceId || '').trim();
  if (explicit) return explicit;

  const profile = String(voiceProfile || '').trim().toLowerCase();
  if (profile) {
    const profiles = getVoiceProfiles();
    if (profiles[profile]) return profiles[profile];
  }

  return DEFAULT_TTS_VOICE_ID;
}
