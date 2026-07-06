/**
 * vickyContextAssembler.js
 *
 * Read-only diagnosis context for Vicky Voice. This keeps Vicky focused on
 * voice, TTS, speech recognition, profile consent, and vocabulary state.
 */

import { buildStandardHeaders } from '../../utils/identity';

const PANEL_HEADERS = buildStandardHeaders({
  panel: 'voice',
  scope: 'state',
  extraHeaders: { 'Content-Type': 'application/json' },
});

async function safeFetch(url) {
  try {
    const res = await fetch(url, { headers: PANEL_HEADERS });
    if (!res.ok) return null;
    return await res.json();
  } catch {
    return null;
  }
}

async function safePost(url, payload) {
  try {
    const res = await fetch(url, {
      method: 'POST',
      headers: PANEL_HEADERS,
      body: JSON.stringify(payload || {}),
    });
    if (!res.ok) return null;
    return await res.json();
  } catch {
    return null;
  }
}

function compactProfile(profile = {}) {
  const preferences = profile.preferences || {};
  return {
    displayName: profile.displayName || 'Guest',
    userId: profile.userId || 'guest',
    initials: profile.initials || '',
    consent: Boolean(profile.consent),
    playerPosition: preferences.playerPosition || null,
    vocabularyLength: typeof preferences.vocabulary === 'string' ? preferences.vocabulary.length : 0,
    assignedVoiceCount: preferences.voiceAssignments
      ? Object.keys(preferences.voiceAssignments).length
      : 0,
  };
}

function buildRuntimeContext(snapshot = {}) {
  return {
    microphone: {
      permission: snapshot.microphonePermission || 'unknown',
    },
    speech: {
      recording: Boolean(snapshot.isRecording),
      websocketConnected: Boolean(snapshot.wsConnected),
      lastTranscript: snapshot.lastTranscript || null,
      warning: snapshot.speechWarning || null,
      autoStopEnabled: Boolean(snapshot.autoStopEnabled),
    },
    vad: {
      autoStopEnabled: Boolean(snapshot.autoStopEnabled),
      silenceDurationMs: snapshot.silenceDurationMs || 1500,
      minSpeechMs: snapshot.minSpeechMs || 500,
      chunkIntervalMs: snapshot.chunkIntervalMs || 250,
    },
    tts: {
      voiceProfile: 'vicky',
    },
    profile: compactProfile(snapshot.profile),
    consent: {
      accepted: Boolean(snapshot.consent?.accepted),
      version: snapshot.consent?.consentVersion || null,
      scopes: Array.isArray(snapshot.consent?.scopes) ? snapshot.consent.scopes : [],
      error: snapshot.consentError || null,
    },
    recentVoiceErrors: [snapshot.speechWarning, snapshot.warn, snapshot.consentError].filter(Boolean),
  };
}

export async function assembleVickyContext(snapshot = {}) {
  const runtimeContext = buildRuntimeContext(snapshot);
  const [gatewayHealth, pipelineStats, commandHistory, activeActor, readiness, diagnosis] = await Promise.all([
    safeFetch('/api/health'),
    safeFetch('/api/voice/pipeline-stats'),
    safeFetch('/api/voice/command-history'),
    safeFetch('/api/local/profile/active-actor'),
    safeFetch('/api/local/vicky/readiness'),
    safePost('/api/local/vicky/diagnose', { context: runtimeContext }),
  ]);

  const recentCommands = Array.isArray(commandHistory?.history)
    ? commandHistory.history.slice(-5)
    : Array.isArray(commandHistory?.commands)
      ? commandHistory.commands.slice(-5)
      : [];

  return {
    tier1: {
      diagMode: true,
      timestamp: new Date().toISOString(),
      panel: 'voice',
      scope: 'voice, microphone, speech recognition, TTS, user voice profile, and consent',
      tts: {
        voiceProfile: 'vicky',
        endpoint: '/api/voice/tts',
        available: gatewayHealth?.services?.tts?.available ?? null,
      },
      speech: {
        recording: Boolean(snapshot.isRecording),
        websocketConnected: Boolean(snapshot.wsConnected),
        lastTranscript: snapshot.lastTranscript || null,
        warning: snapshot.speechWarning || null,
        autoStopEnabled: Boolean(snapshot.autoStopEnabled),
      },
      profile: compactProfile(snapshot.profile),
      activeActor: activeActor?.active_actor || snapshot.profile?.activeActor || null,
      readiness: diagnosis?.readiness || readiness || null,
      diagnosis: diagnosis || null,
      consent: {
        ready: Boolean(snapshot.consentReady),
        accepted: Boolean(snapshot.consent?.accepted),
        version: snapshot.consent?.consentVersion || null,
        scopes: Array.isArray(snapshot.consent?.scopes) ? snapshot.consent.scopes : [],
        error: snapshot.consentError || null,
      },
    },
    tier2: {
      vocabulary: {
        length: typeof snapshot.vocabText === 'string' ? snapshot.vocabText.length : 0,
        customLines: typeof snapshot.vocabText === 'string'
          ? snapshot.vocabText.split('\n').filter(Boolean).length
          : 0,
      },
      voiceAssignments: snapshot.voiceAssignments || {},
      currentPlayers: Array.isArray(snapshot.players) ? snapshot.players : [],
      recentCommands,
      pipelineStats,
      readinessEvidence: Array.isArray((diagnosis?.readiness || readiness)?.evidence)
        ? (diagnosis?.readiness || readiness).evidence
        : [],
      warning: snapshot.warn || null,
    },
    tier3: {
      ownership: 'Vicky owns voice input, TTS output, active actor identity, profile voice preferences, consent visibility, and profile broadcast.',
      safety: 'Voice may inspect and explain. Persistent profile, consent, vocabulary, tendency, and config writes require chat/UI confirmation.',
      handoffRules: [
        'Cabinet arcade controls belong to Controller Chuck.',
        'Handheld/gamepad emulator controls belong to Controller Wizard.',
        'LED lighting belongs to LED Blinky.',
      ],
    },
  };
}

export function buildVickyGreeting(ctx) {
  const speech = ctx?.tier1?.speech || {};
  const profileName = ctx?.tier1?.profile?.displayName || 'Guest';
  const voiceState = speech.websocketConnected ? 'speech socket is connected' : 'speech socket is not connected';
  const readiness = ctx?.tier1?.readiness;
  if (readiness?.status) {
    return `Vicky diagnosis is live for ${profileName}. Readiness is ${readiness.status}; ${readiness.next_action || `the ${voiceState}`}`;
  }
  return `Vicky diagnosis is live for ${profileName}. The ${voiceState}; tell me what voice issue you want checked.`;
}
