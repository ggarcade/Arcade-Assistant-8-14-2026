export function shouldArmOverlayVoiceOnReveal({
  isOverlayMode,
  voiceEnabled,
  speechSupported,
  wsConnected,
  isRecording,
  voiceInputState,
  isDeweyResponding,
} = {}) {
  return Boolean(
    isOverlayMode &&
    voiceEnabled &&
    speechSupported &&
    wsConnected &&
    !isRecording &&
    voiceInputState !== 'transcribing' &&
    !isDeweyResponding
  )
}

export function shouldDisarmOverlayVoiceOnHide({
  isOverlayMode,
  isRecording,
  voiceInputState,
  autoArmActive,
} = {}) {
  return Boolean(
    isOverlayMode &&
    (
      isRecording ||
      autoArmActive ||
      voiceInputState === 'listening'
    )
  )
}
