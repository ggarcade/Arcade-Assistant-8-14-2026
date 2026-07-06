import React, { useCallback, useEffect, useMemo, useRef, useState } from 'react'
import { prefetchStartupPanelChunks } from '../panelPrefetch'

const HEALTH_ENDPOINT = '/api/health'
const POLL_INTERVAL_MS = 2000
const HEALTH_REQUEST_TIMEOUT_MS = 5000

const initialGateState = {
  phase: 'warming',
  message: 'Waiting for the local backend to finish startup.',
  backendElapsedSeconds: null,
  backendStatus: 'warming_up',
  library: {
    loaded: false,
    gameCount: 0,
    platformCount: 0,
    source: 'unknown',
    cacheSource: 'unknown',
  },
  gatewayIndex: {
    present: false,
    ready: true,
    source: 'unknown',
    totalEntries: 0,
    platformCount: 0,
  },
  startupWarnings: [],
}

export function shouldBypassStartupGate(search = typeof window !== 'undefined' ? window.location.search : '') {
  try {
    const params = new URLSearchParams(search)
    return params.get('mode') === 'overlay'
  } catch (error) {
    console.warn('[StartupGate] Could not inspect startup gate bypass mode.', error)
    return false
  }
}

function normalizeElapsedSeconds(value) {
  const seconds = Number(value)
  if (!Number.isFinite(seconds) || seconds < 0) return null
  return Math.floor(seconds)
}

function getStartupError(details) {
  if (!details) return null
  return details.startup_error || details.error || null
}

function normalizeStartupWarnings(value) {
  if (!Array.isArray(value)) return []
  return value
    .map((warning) => {
      if (typeof warning === 'string') return warning.trim()
      if (typeof warning?.message === 'string') return warning.message.trim()
      return ''
    })
    .filter(Boolean)
}

function normalizeLibraryStatus(value) {
  const gameCount = Number(value?.game_count)
  const platformCount = Number(value?.platform_count)
  return {
    loaded: value?.loaded === true,
    gameCount: Number.isFinite(gameCount) && gameCount > 0 ? Math.floor(gameCount) : 0,
    platformCount: Number.isFinite(platformCount) && platformCount > 0 ? Math.floor(platformCount) : 0,
    source: typeof value?.source === 'string' && value.source.trim()
      ? value.source.trim()
      : 'unknown',
    cacheSource: typeof value?.cache_source === 'string' && value.cache_source.trim()
      ? value.cache_source.trim()
      : 'unknown',
  }
}

function normalizeGatewayLaunchboxIndex(value) {
  if (!value || typeof value !== 'object') {
    return {
      present: false,
      ready: true,
      source: 'unknown',
      totalEntries: 0,
      platformCount: 0,
    }
  }

  const totalEntries = Number(value.total_entries)
  const platformCount = Number(value.platform_count)
  return {
    present: true,
    ready: value.ready === true,
    source: typeof value.source === 'string' && value.source.trim() ? value.source.trim() : 'unknown',
    totalEntries: Number.isFinite(totalEntries) && totalEntries > 0 ? Math.floor(totalEntries) : 0,
    platformCount: Number.isFinite(platformCount) && platformCount > 0 ? Math.floor(platformCount) : 0,
  }
}

function normalizeWarmupProgress(value) {
  return typeof value === 'string' && value.trim() ? value.trim() : ''
}

function getWaitingMessage(details, library, gatewayIndex) {
  const warmupProgress = normalizeWarmupProgress(details?.warmup_progress)
  if (warmupProgress && details?.ready !== true) return warmupProgress
  if (details?.ready === true && library.loaded !== true) {
    return 'Loading game library. This may take a few minutes on first boot.'
  }
  if (gatewayIndex.present && gatewayIndex.ready !== true) {
    return 'Building local game search index.'
  }
  if (warmupProgress) return warmupProgress
  if (details?.status && details.status !== 'warming_up') {
    return `Backend status: ${details.status}`
  }
  return initialGateState.message
}

export function getStartupGateState(data) {
  const details = data?.fastapi?.details
  const library = normalizeLibraryStatus(details?.library)
  const gatewayIndex = normalizeGatewayLaunchboxIndex(data?.services?.launchbox_index)
  const fastapiReady = details?.ready === true
  const libraryReady = library.loaded === true
  const backendElapsedSeconds = normalizeElapsedSeconds(details?.startup_elapsed_s)
  const startupWarnings = normalizeStartupWarnings(details?.startup_warnings)

  // WHY: the gateway LaunchBox index currently backs Dewey media lookup. It
  // must fail loud on Dewey routes, but it cannot block LoRa once FastAPI has
  // loaded the real LaunchBox library.
  if (fastapiReady && libraryReady) {
    return {
      phase: 'ready',
      message: 'Startup checks complete.',
      backendElapsedSeconds,
      backendStatus: details?.status || 'ready',
      library,
      gatewayIndex,
      startupWarnings,
    }
  }

  // WHY: connected !== ready. The backend serves health immediately at startup
  // (ready=false, status=warming_up). The gate must wait for details.ready===true,
  // and details.library.loaded===true. Otherwise LoRa can open onto an empty
  // first screen.

  const startupError = getStartupError(details)

  if (details?.status === 'error' || startupError) {
    return {
      phase: 'error',
      message: startupError || 'The backend reported a startup error.',
      backendElapsedSeconds,
      backendStatus: details?.status || 'error',
      library,
      gatewayIndex,
      startupWarnings,
    }
  }

  if (!details && data?.fastapi?.connected === false) {
    return {
      phase: 'error',
      message: 'The gateway is online, but FastAPI is not answering the readiness check.',
      backendElapsedSeconds: null,
      backendStatus: 'disconnected',
      library,
      gatewayIndex,
      startupWarnings: [],
    }
  }

  return {
    phase: 'warming',
    message: getWaitingMessage(details, library, gatewayIndex),
    backendElapsedSeconds,
    backendStatus: details?.status || 'warming_up',
    library,
    gatewayIndex,
    startupWarnings,
  }
}

function formatElapsed(seconds) {
  const safeSeconds = Math.max(0, Math.floor(seconds || 0))
  const minutes = Math.floor(safeSeconds / 60)
  const remainder = safeSeconds % 60
  if (minutes === 0) return `${remainder}s`
  return `${minutes}m ${String(remainder).padStart(2, '0')}s`
}

function getDisplayedElapsedSeconds(localElapsedSeconds, gateState, effectiveGateState) {
  const safeLocal = Math.max(0, Math.floor(localElapsedSeconds || 0))
  if (gateState.phase === 'ready' && effectiveGateState.phase !== 'ready') {
    // WHY: after the backend is ready, startup is waiting on frontend-only
    // panel imports. Showing backend process lifetime here creates fake
    // multi-minute holds for a browser that just loaded the page.
    return safeLocal
  }
  return Math.max(safeLocal, effectiveGateState.backendElapsedSeconds || 0)
}

function getVisibleMessage(gateState) {
  if (gateState.phase === 'error') return gateState.message
  return gateState.message
}

function formatCount(value) {
  return Number(value || 0).toLocaleString('en-US')
}

function formatLibraryStatus(library) {
  if (!library?.loaded) return 'Library: loading'
  const source = library.source && library.source !== 'unknown' ? ` (${library.source})` : ''
  return `Library: ${formatCount(library.gameCount)} games / ${formatCount(library.platformCount)} platforms${source}`
}

function formatGatewayIndexStatus(gatewayIndex) {
  if (!gatewayIndex?.present) return null
  if (!gatewayIndex.ready) return 'Gateway index: building'
  const source = gatewayIndex.source && gatewayIndex.source !== 'unknown' ? ` (${gatewayIndex.source})` : ''
  return `Gateway index: ${formatCount(gatewayIndex.totalEntries)} entries${source}`
}

function formatPanelChunkStatus(panelChunksReady) {
  return panelChunksReady ? 'Panel chunks: ready' : 'Panel chunks: preloading'
}

const styles = {
  shell: {
    minHeight: '100vh',
    display: 'flex',
    alignItems: 'center',
    justifyContent: 'center',
    padding: '24px',
    background: '#0a0e1a',
    color: '#f5ffe0',
    fontFamily: "'Orbitron', 'Segoe UI', sans-serif",
  },
  panel: {
    width: 'min(560px, 100%)',
    border: '1px solid rgba(200, 255, 0, 0.34)',
    borderRadius: 8,
    padding: '28px',
    background: 'rgba(6, 13, 24, 0.92)',
    boxShadow: '0 0 34px rgba(80, 255, 210, 0.16)',
  },
  eyebrow: {
    marginBottom: 12,
    color: '#8fffea',
    fontSize: 12,
    letterSpacing: 0,
    textTransform: 'uppercase',
  },
  title: {
    margin: '0 0 16px',
    color: '#c8ff00',
    fontSize: 30,
    lineHeight: 1.15,
    letterSpacing: 0,
  },
  body: {
    margin: '0 0 20px',
    color: '#d9e7d0',
    fontFamily: "'Segoe UI', sans-serif",
    fontSize: 16,
    lineHeight: 1.45,
  },
  statusRow: {
    display: 'flex',
    alignItems: 'center',
    gap: 14,
    marginBottom: 18,
  },
  spinner: {
    width: 34,
    height: 34,
    borderRadius: '50%',
    border: '3px solid rgba(200, 255, 0, 0.18)',
    borderTopColor: '#c8ff00',
    animation: 'aa-startup-spin 1.1s linear infinite',
    flex: '0 0 auto',
  },
  errorDot: {
    width: 34,
    height: 34,
    borderRadius: '50%',
    background: 'rgba(255, 80, 132, 0.16)',
    border: '2px solid #ff5084',
    boxShadow: '0 0 18px rgba(255, 80, 132, 0.35)',
    flex: '0 0 auto',
  },
  metaGrid: {
    display: 'grid',
    gridTemplateColumns: 'repeat(auto-fit, minmax(180px, 1fr))',
    gap: 10,
    marginTop: 20,
  },
  metaItem: {
    border: '1px solid rgba(143, 255, 234, 0.2)',
    borderRadius: 6,
    padding: '10px 12px',
    color: '#a6fff5',
    fontFamily: "'Segoe UI', sans-serif",
    fontSize: 13,
  },
  warningList: {
    display: 'grid',
    gap: 8,
    margin: '0 0 18px',
  },
  warningItem: {
    margin: 0,
    border: '1px solid rgba(255, 210, 92, 0.42)',
    borderRadius: 6,
    padding: '9px 11px',
    color: '#ffe7a6',
    background: 'rgba(255, 210, 92, 0.08)',
    fontFamily: "'Segoe UI', sans-serif",
    fontSize: 14,
    lineHeight: 1.35,
  },
  retryButton: {
    marginTop: 22,
    border: '1px solid rgba(200, 255, 0, 0.72)',
    borderRadius: 6,
    background: '#c8ff00',
    color: '#07111f',
    cursor: 'pointer',
    fontFamily: "'Orbitron', 'Segoe UI', sans-serif",
    fontSize: 13,
    fontWeight: 700,
    padding: '10px 16px',
    textTransform: 'uppercase',
  },
}

function StartupGate({ children }) {
  const bypassGate = useMemo(() => shouldBypassStartupGate(), [])
  const [gateState, setGateState] = useState(initialGateState)
  const [panelChunksReady, setPanelChunksReady] = useState(false)
  const [panelChunkError, setPanelChunkError] = useState(null)
  const [now, setNow] = useState(() => Date.now())
  const startedAtRef = useRef(Date.now())
  const abortRef = useRef(null)
  const inFlightRef = useRef(false)
  const mountedRef = useRef(false)
  const requestIdRef = useRef(0)
  const intervalRef = useRef(null)
  const loggedErrorRef = useRef(null)

  const effectiveGateState = useMemo(() => {
    if (gateState.phase !== 'ready') return gateState
    if (panelChunkError) {
      return {
        ...gateState,
        phase: 'error',
        message: 'Assistant panel chunks failed to preload. Reload the frontend to retry.',
        backendStatus: 'panel_prefetch_failed',
      }
    }
    if (!panelChunksReady) {
      return {
        ...gateState,
        phase: 'warming',
        message: 'Preloading assistant panels.',
        backendStatus: 'prefetching_panels',
      }
    }
    return gateState
  }, [gateState, panelChunkError, panelChunksReady])

  const clearHealthInterval = useCallback(() => {
    if (intervalRef.current) {
      window.clearInterval(intervalRef.current)
      intervalRef.current = null
    }
  }, [])

  const logGateError = useCallback((message, error) => {
    const key = `${message}:${error?.message || ''}`
    if (loggedErrorRef.current === key) return
    loggedErrorRef.current = key
    console.warn('[StartupGate] Startup readiness check failed.', { message, error })
  }, [])

  useEffect(() => {
    if (bypassGate) return undefined
    let cancelled = false

    prefetchStartupPanelChunks()
      .then(() => {
        if (cancelled) return
        setPanelChunksReady(true)
        setPanelChunkError(null)
      })
      .catch((error) => {
        if (cancelled) return
        logGateError('Assistant panel chunks failed to preload.', error)
        setPanelChunksReady(false)
        setPanelChunkError(error)
      })

    return () => {
      cancelled = true
    }
  }, [bypassGate, logGateError])

  const runHealthCheck = useCallback(async () => {
    // WHY: the 5-second timeout only works if a 2-second poll does not abort the prior probe.
    if (inFlightRef.current) return

    const requestId = requestIdRef.current + 1
    requestIdRef.current = requestId

    const controller = new AbortController()
    abortRef.current = controller
    inFlightRef.current = true

    // WHY: startup drift walks can take time, but a hung health request should surface quickly.
    const timeoutId = window.setTimeout(() => controller.abort(), HEALTH_REQUEST_TIMEOUT_MS)

    try {
      const response = await fetch(HEALTH_ENDPOINT, {
        cache: 'no-store',
        headers: { Accept: 'application/json' },
        signal: controller.signal,
      })

      if (!response.ok) {
        throw new Error(`Gateway health endpoint returned HTTP ${response.status}`)
      }

      const payload = await response.json()
      const nextState = getStartupGateState(payload)

      if (!mountedRef.current || requestId !== requestIdRef.current) return

      if (nextState.phase === 'ready') {
        clearHealthInterval()
      }

      if (nextState.phase === 'error') {
        logGateError(nextState.message, null)
      } else {
        loggedErrorRef.current = null
      }

      setGateState(nextState)
    } catch (error) {
      if (!mountedRef.current || requestId !== requestIdRef.current) return

      const message = error?.name === 'AbortError'
        ? 'The backend readiness check timed out after 5 seconds.'
        : 'The backend readiness check is unavailable.'

      logGateError(message, error)
      setGateState({
        phase: 'error',
        message,
        backendElapsedSeconds: null,
        backendStatus: 'unavailable',
        library: initialGateState.library,
        gatewayIndex: initialGateState.gatewayIndex,
        startupWarnings: [],
      })
    } finally {
      window.clearTimeout(timeoutId)
      inFlightRef.current = false
      if (abortRef.current === controller) {
        abortRef.current = null
      }
    }
  }, [clearHealthInterval, logGateError])

  useEffect(() => {
    if (bypassGate) return undefined

    mountedRef.current = true
    runHealthCheck()

    // WHY: 2 seconds keeps the handoff responsive without spamming a warming backend.
    intervalRef.current = window.setInterval(runHealthCheck, POLL_INTERVAL_MS)

    return () => {
      mountedRef.current = false
      requestIdRef.current += 1
      clearHealthInterval()
      if (abortRef.current) {
        abortRef.current.abort()
        abortRef.current = null
      }
    }
  }, [bypassGate, clearHealthInterval, runHealthCheck])

  useEffect(() => {
    if (bypassGate || (gateState.phase === 'ready' && panelChunksReady)) return undefined
    const tickId = window.setInterval(() => setNow(Date.now()), 1000)
    return () => window.clearInterval(tickId)
  }, [bypassGate, gateState.phase, panelChunksReady])

  if (bypassGate || (gateState.phase === 'ready' && panelChunksReady && !panelChunkError)) {
    return children
  }

  const localElapsedSeconds = Math.floor((now - startedAtRef.current) / 1000)
  const elapsedSeconds = getDisplayedElapsedSeconds(localElapsedSeconds, gateState, effectiveGateState)
  const isError = effectiveGateState.phase === 'error'
  const startupWarnings = effectiveGateState.startupWarnings || []
  const gatewayIndexStatus = formatGatewayIndexStatus(effectiveGateState.gatewayIndex)

  return (
    <div style={styles.shell} role={isError ? 'alert' : 'status'} aria-live="polite">
      <style>
        {'@keyframes aa-startup-spin { from { transform: rotate(0deg); } to { transform: rotate(360deg); } }'}
      </style>
      <section style={styles.panel} aria-label="Arcade Assistant startup status">
        <div style={styles.eyebrow}>Arcade Assistant</div>
        <h1 style={styles.title}>
          {isError ? 'Backend startup needs attention' : 'Starting local services'}
        </h1>
        <div style={styles.statusRow}>
          <div style={isError ? styles.errorDot : styles.spinner} aria-hidden="true" />
          <p style={styles.body}>{getVisibleMessage(effectiveGateState)}</p>
        </div>
        {startupWarnings.length > 0 && (
          <div style={styles.warningList} aria-label="Startup warnings">
            {startupWarnings.map((warning, index) => (
              <p key={`${warning}-${index}`} style={styles.warningItem}>
                Note: {warning}
              </p>
            ))}
          </div>
        )}
        <div style={styles.metaGrid}>
          <div style={styles.metaItem}>Elapsed: {formatElapsed(elapsedSeconds)}</div>
          <div style={styles.metaItem}>Health: {HEALTH_ENDPOINT}</div>
          <div style={styles.metaItem}>Status: {effectiveGateState.backendStatus || 'warming_up'}</div>
          <div style={styles.metaItem}>{formatLibraryStatus(effectiveGateState.library)}</div>
          <div style={styles.metaItem}>{formatPanelChunkStatus(panelChunksReady)}</div>
          {gatewayIndexStatus && (
            <div style={styles.metaItem}>{gatewayIndexStatus}</div>
          )}
        </div>
        {isError && (
          <button type="button" style={styles.retryButton} onClick={runHealthCheck}>
            Retry
          </button>
        )}
      </section>
    </div>
  )
}

export default StartupGate
