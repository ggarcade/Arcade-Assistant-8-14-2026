export const classifyCommercialInstallState = ({
  commercialReady = false,
  commercialRunning = false,
  gameLightingActive = false,
  foreignProcessRunning = false,
} = {}) => {
  if (foreignProcessRunning) {
    return {
      kind: 'conflict',
      label: 'LEDBlinky Install Conflict',
      color: '#ef4444',
    }
  }

  if (!commercialReady) return null

  return {
    kind: 'ready',
    label: gameLightingActive
      ? 'LEDBlinky Active'
      : commercialRunning
        ? 'LEDBlinky Live'
        : 'LEDBlinky Ready',
    color: '#22c55e',
  }
}
