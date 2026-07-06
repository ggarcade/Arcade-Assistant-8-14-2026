export function ensureQuietBeforeListen(micHandlers = {}, fallbackStopSpeaking = null, label = 'voice input') {
  const stopSpeaking = typeof micHandlers?.stopSpeaking === 'function'
    ? micHandlers.stopSpeaking
    : fallbackStopSpeaking

  if (typeof stopSpeaking !== 'function') {
    return
  }

  try {
    stopSpeaking()
  } catch (err) {
    console.warn(`[VoiceGuard] Failed to stop speech before ${label}:`, err)
  }
}
