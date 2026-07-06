const STARTUP_PANEL_CHUNKS = [
  ['assistants-shell', () => import('./components/Assistants')],
  ['led-blinky', () => import('./components/led-blinky/LEDBlinkyPanelWrapper')],
  ['gunner', () => import('./components/gunner/GunnerPanel')],
  ['controller-panel', () => import('./panels/controller/ControllerPanel')],
  ['controller-chuck-legacy', () => import('./components/ControllerChuckPanel')],
  ['controller-chuck', () => import('./panels/controller/ControllerChuckPanel')],
  ['console-wizard', () => import('./panels/console-wizard/ConsoleWizardPanel')],
  ['voice', () => import('./panels/voice/VoicePanel')],
  ['system-health', () => import('./panels/system-health/SystemHealthPanel')],
  ['launchbox-lora', () => import('./panels/launchbox/LaunchBoxPanel')],
  ['content-display-manager', () => import('./panels/launchbox/ContentDisplayManager')],
  ['diagnostics', () => import('./panels/diagnostics/DiagnosticsPanel')],
  ['dewey', () => import('./panels/dewey/DeweyPanel')],
  ['scorekeeper', () => import('./panels/scorekeeper/ScoreKeeperPanel')],
  ['cabinet-high-scores', () => import('./panels/scorekeeper/CabinetHighScoresPanel')],
]

let startupPanelPrefetchPromise = null

export function prefetchStartupPanelChunks() {
  if (startupPanelPrefetchPromise) return startupPanelPrefetchPromise

  startupPanelPrefetchPromise = Promise.allSettled(
    STARTUP_PANEL_CHUNKS.map(([, loadChunk]) => loadChunk()),
  ).then((results) => {
    const failures = results
      .map((result, index) => ({ result, name: STARTUP_PANEL_CHUNKS[index][0] }))
      .filter(({ result }) => result.status === 'rejected')

    if (failures.length > 0) {
      // WHY(PLUGIN-BRIDGE-01): the gate must fail loud when a lazy panel chunk
      // cannot load; otherwise the user reaches a panel that appears blank.
      const error = new Error(`Panel chunk prefetch failed: ${failures.map(({ name }) => name).join(', ')}`)
      error.failures = failures
      throw error
    }

    return {
      ready: true,
      count: STARTUP_PANEL_CHUNKS.length,
    }
  })

  return startupPanelPrefetchPromise
}
