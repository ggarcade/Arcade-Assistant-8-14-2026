/**
 * useBlinkyGameSelection - Frontend debounce for LED game selection
 *
 * Supports both legacy calls:
 *   gameSelected('sf2', 'MAME')
 * and rich game payloads:
 *   gameSelected({ id, title, platform, rom_path, application_path })
 */
import { useState, useRef, useCallback, useEffect } from 'react'
import { getGatewayUrl } from '../services/gateway'
import { buildStandardHeaders } from '../utils/identity'

const getApiBase = () => {
    if (typeof window === 'undefined' || !window.location) {
        return getGatewayUrl()
    }
    if (window.location.port === '5173') {
        return getGatewayUrl()
    }
    return window.location.origin
}

const FRONTEND_DEBOUNCE_MS = 100
const FOCUS_STATUS_MAX_POLLS = 10
const FOCUS_STATUS_POLL_MS = 500
const LIGHTING_MODES = new Set(['default', 'preview', 'running', 'restore_failed'])

const cleanText = (value) => {
    if (value === null || value === undefined) return ''
    return String(value).trim()
}

const romFromPath = (value) => {
    const text = cleanText(value)
    if (!text) return ''
    const unquoted = text.replace(/^['\"]+|['\"]+$/g, '')
    const normalized = unquoted.replace(/\\/g, '/')
    const fileName = normalized.split('/').pop() || normalized
    const withoutExt = fileName.replace(/\.[^/.]+$/, '')
    return cleanText(withoutExt)
}

const normalizeBlinkyEmulator = (value) => {
    const text = cleanText(value)
    if (!text) return ''
    if (/\bmame\b/i.test(text)) {
        return 'MAME'
    }
    return text
}

const warnBlinkyResult = (eventName, payload, data) => {
    if (!data || data.success !== false) {
        return
    }

    console.warn(`[Blinky] ${eventName} returned unsuccessful status`, {
        title: payload.title,
        rom: payload.rom,
        originalPlatform: payload.originalPlatform,
        emulator: payload.emulator,
        gameId: payload.gameId,
        message: data.message,
        status: data.status,
        result: data
    })
}

const warnBlinkyError = (eventName, payload, err) => {
    console.warn(`[Blinky] ${eventName} failed`, {
        title: payload.title,
        rom: payload.rom,
        originalPlatform: payload.originalPlatform,
        emulator: payload.emulator,
        gameId: payload.gameId,
        error: err?.message || err
    })
}

const toGamePayload = (gameOrRom, emulator = 'MAME') => {
    if (typeof gameOrRom === 'string' || typeof gameOrRom === 'number') {
        const rom = cleanText(gameOrRom)
        const originalPlatform = cleanText(emulator) || 'MAME'
        return {
            rom,
            title: rom,
            originalPlatform,
            emulator: normalizeBlinkyEmulator(originalPlatform)
        }
    }

    const game = (gameOrRom && typeof gameOrRom === 'object') ? gameOrRom : {}
    const platform = cleanText(game.platform)
    const configuredEmulator = cleanText(game.emulator || game.emulator_title || game.emulatorTitle)
    const callerEmulator = cleanText(emulator)
    const explicitEmulator = configuredEmulator || (
        callerEmulator && callerEmulator.toLowerCase() !== platform.toLowerCase()
            ? callerEmulator
            : ''
    )
    const originalPlatform = platform || configuredEmulator || callerEmulator || 'MAME'
    const pathCandidate =
        game.application_path ||
        game.applicationPath ||
        game.ApplicationPath ||
        game.rom_path ||
        game.romPath ||
        game.path
    const fallbackIdentity =
        game.rom ||
        game.romName ||
        game.title
    const rom = romFromPath(pathCandidate) || romFromPath(fallbackIdentity)

    return {
        rom,
        gameId: cleanText(game.gameId || game.id),
        title: cleanText(game.title || rom),
        originalPlatform,
        platform,
        emulatorId: cleanText(game.emulatorId || game.emulator_id),
        ...(explicitEmulator ? { emulator: normalizeBlinkyEmulator(explicitEmulator) } : {})
    }
}

export function useBlinkyGameSelection({
    onToast = () => { },
    onAnnounce = () => { }
} = {}) {
    const [isLoading, setIsLoading] = useState(false)
    const [lastSelectedGame, setLastSelectedGame] = useState(null)
    const [lightingMode, setLightingMode] = useState('default')
    const lightingModeRef = useRef('default')
    const debounceTimerRef = useRef(null)
    const frontendSessionRef = useRef(null)
    const focusPollTimerRef = useRef(null)
    const focusPollAbortRef = useRef(null)
    const focusPollGenerationRef = useRef(0)
    const focusObserverArmedRef = useRef(false)
    const requestGameStopRef = useRef(null)
    const selectionClearPendingRef = useRef(false)
    const mountedRef = useRef(true)
    const blinkyBaseUrl = `${getApiBase()}/api/local/blinky`

    const updateLightingMode = useCallback((mode) => {
        const nextMode = LIGHTING_MODES.has(mode) ? mode : lightingModeRef.current
        lightingModeRef.current = nextMode
        if (mountedRef.current) {
            setLightingMode(nextMode)
        }
        return nextMode
    }, [])

    const announceAuthoritativeMode = useCallback((data) => {
        const mode = cleanText(data?.lighting_mode).toLowerCase()
        if (mode === 'default') {
            const message = data?.restore_message || 'LED lighting restored to cabinet DEFAULT.'
            onToast(message, 4500)
            onAnnounce(message, 'success')
        } else if (mode === 'restore_failed') {
            const detail = data?.last_restore_error || data?.restore_message || data?.message || 'restore failed'
            const message = `LED restore needs attention: ${detail}`
            onToast(message, 6000)
            onAnnounce(message, 'error')
        }
    }, [onAnnounce, onToast])

    const applyAuthoritativeMode = useCallback((data, { announce = false } = {}) => {
        const mode = cleanText(data?.lighting_mode).toLowerCase()
        if (!LIGHTING_MODES.has(mode)) {
            return lightingModeRef.current
        }
        updateLightingMode(mode)
        if (mode === 'default' && mountedRef.current) {
            setLastSelectedGame(null)
        }
        if (announce && (mode === 'default' || mode === 'restore_failed')) {
            announceAuthoritativeMode(data)
        }
        return mode
    }, [announceAuthoritativeMode, updateLightingMode])

    const ensureFrontendSession = useCallback(() => {
        if (!frontendSessionRef.current) {
            frontendSessionRef.current = fetch(`${blinkyBaseUrl}/system-start`, {
                method: 'POST',
                headers: buildStandardHeaders({
                    panel: 'led-blinky',
                    scope: 'config',
                    extraHeaders: { 'Content-Type': 'application/json' }
                })
            }).then(async (response) => {
                const data = await response.json().catch(() => ({}))
                if (!response.ok || data?.success === false) {
                    throw new Error(data?.message || `system-start failed: ${response.status}`)
                }
                return data
            }).catch((error) => {
                frontendSessionRef.current = null
                throw error
            })
        }
        return frontendSessionRef.current
    }, [blinkyBaseUrl])

    const postBlinkyEvent = useCallback(async (eventName, payload) => {
        await ensureFrontendSession()
        const response = await fetch(`${blinkyBaseUrl}/${eventName}`, {
            method: 'POST',
            headers: buildStandardHeaders({
                panel: 'led-blinky',
                scope: 'config',
                extraHeaders: { 'Content-Type': 'application/json' }
            }),
            body: JSON.stringify(payload)
        })

        if (!response.ok) {
            throw new Error(`${eventName} failed: ${response.status}`)
        }

        return await response.json().catch(() => ({}))
    }, [blinkyBaseUrl, ensureFrontendSession])

    const cancelFocusPolling = useCallback(() => {
        focusPollGenerationRef.current += 1
        if (focusPollTimerRef.current) {
            window.clearTimeout(focusPollTimerRef.current)
            focusPollTimerRef.current = null
        }
        if (focusPollAbortRef.current) {
            focusPollAbortRef.current.abort()
            focusPollAbortRef.current = null
        }
    }, [])

    const startFocusStatusPolling = useCallback(() => {
        if (
            typeof window === 'undefined' ||
            !focusObserverArmedRef.current ||
            lightingModeRef.current !== 'running'
        ) {
            return
        }

        cancelFocusPolling()
        const generation = focusPollGenerationRef.current

        const poll = async (attempt) => {
            if (
                generation !== focusPollGenerationRef.current ||
                !focusObserverArmedRef.current
            ) {
                return
            }

            const controller = new AbortController()
            focusPollAbortRef.current = controller
            try {
                const response = await fetch(`${blinkyBaseUrl}/manager-status`, {
                    method: 'GET',
                    headers: buildStandardHeaders({
                        panel: 'led-blinky',
                        scope: 'state'
                    }),
                    signal: controller.signal
                })
                const data = await response.json().catch(() => ({}))
                if (response.ok) {
                    const authoritativeMode = cleanText(data?.lighting_mode).toLowerCase()
                    if (authoritativeMode === 'default' || authoritativeMode === 'restore_failed') {
                        focusObserverArmedRef.current = false
                        applyAuthoritativeMode(data, { announce: true })
                        return
                    }
                }
            } catch (error) {
                if (error?.name !== 'AbortError') {
                    console.debug('[Blinky] Manager status focus check failed:', error?.message || error)
                }
            } finally {
                if (focusPollAbortRef.current === controller) {
                    focusPollAbortRef.current = null
                }
            }

            if (
                generation === focusPollGenerationRef.current &&
                focusObserverArmedRef.current &&
                attempt + 1 < FOCUS_STATUS_MAX_POLLS
            ) {
                focusPollTimerRef.current = window.setTimeout(
                    () => poll(attempt + 1),
                    FOCUS_STATUS_POLL_MS
                )
            }
            // A still-running game stays armed silently for the next focus.
        }

        void poll(0)
    }, [applyAuthoritativeMode, blinkyBaseUrl, cancelFocusPolling])

    useEffect(() => {
        if (typeof window === 'undefined') return undefined
        const handleWindowFocus = () => {
            if (
                focusObserverArmedRef.current &&
                lightingModeRef.current === 'running'
            ) {
                startFocusStatusPolling()
            }
        }
        window.addEventListener('focus', handleWindowFocus)
        return () => {
            window.removeEventListener('focus', handleWindowFocus)
            cancelFocusPolling()
        }
    }, [cancelFocusPolling, startFocusStatusPolling])

    const gameSelected = useCallback((gameOrRom, emulator = 'MAME') => {
        const payload = toGamePayload(gameOrRom, emulator)
        if (!payload.rom && !payload.gameId && !payload.title) {
            return
        }

        if (debounceTimerRef.current) {
            clearTimeout(debounceTimerRef.current)
        }

        debounceTimerRef.current = setTimeout(async () => {
            setIsLoading(true)
            try {
                const data = await postBlinkyEvent('game-selected', payload)
                warnBlinkyResult('game-selected', payload, data)
                if (data?.success !== false) {
                    updateLightingMode('preview')
                    setLastSelectedGame(payload.title || payload.rom || payload.gameId)
                }
            } catch (err) {
                warnBlinkyError('game-selected', payload, err)
                onToast(`LED preview failed: ${err.message}`, 4500)
            } finally {
                setIsLoading(false)
            }
        }, FRONTEND_DEBOUNCE_MS)
    }, [onToast, postBlinkyEvent, updateLightingMode])

    const gameLaunch = useCallback(async (gameOrRom, emulator = 'MAME') => {
        if (debounceTimerRef.current) {
            clearTimeout(debounceTimerRef.current)
            debounceTimerRef.current = null
        }

        const payload = toGamePayload(gameOrRom, emulator)
        const label = payload.title || payload.rom || payload.gameId || 'game'

        setIsLoading(true)
        try {
            // Best-effort preview right before launch so LoRa voice/text launches
            // have the same LED preview path as hover-driven launches.
            try {
                const previewData = await postBlinkyEvent('game-selected', payload)
                warnBlinkyResult('game-selected', payload, previewData)
                if (previewData?.success !== false) {
                    updateLightingMode('preview')
                    setLastSelectedGame(label)
                }
            } catch (previewErr) {
                warnBlinkyError('game-selected', payload, previewErr)
            }

            const data = await postBlinkyEvent('game-launch', payload)
            if (data?.success === false) {
                warnBlinkyResult('game-launch', payload, data)
                onToast(`LED launch warning for ${label}: ${data.message || data.status || 'unsuccessful response'}`, 5000)
                return data
            }
            updateLightingMode('running')
            focusObserverArmedRef.current = true
            setLastSelectedGame(label)
            onToast(`LED lighting activated for ${label}`, 3000)
            return data
        } catch (err) {
            warnBlinkyError('game-launch', payload, err)
            onToast(`LED launch failed: ${err.message}`, 5000)
            throw err
        } finally {
            setIsLoading(false)
        }
    }, [onToast, postBlinkyEvent, updateLightingMode])

    const requestGameStop = useCallback(async (
        reason = 'game_exit',
        { background = false } = {}
    ) => {
        if (!background && mountedRef.current) {
            setIsLoading(true)
        }
        try {
            const response = await fetch(
                `${blinkyBaseUrl}/game-stop?reason=${encodeURIComponent(reason)}`,
                {
                    method: 'POST',
                    headers: buildStandardHeaders({
                        panel: 'led-blinky',
                        scope: 'config',
                        extraHeaders: { 'Content-Type': 'application/json' }
                    })
                }
            )
            const data = await response.json().catch(() => ({}))

            if (!response.ok || data?.success === false) {
                applyAuthoritativeMode(data)
                const message = data?.restore_message || data?.message || `game-stop failed: ${response.status}`
                if (!background) {
                    onToast(`LED restore failed: ${message}`, 6000)
                    onAnnounce(`LED restore failed: ${message}`, 'error')
                }
                return data
            }

            const mode = applyAuthoritativeMode(data, { announce: !background })
            if (mode === 'default') {
                focusObserverArmedRef.current = false
                cancelFocusPolling()
            }
            return data
        } catch (err) {
            console.warn('[Blinky] Game stop failed:', err)
            if (!background) {
                const message = `LED restore request failed: ${err.message}`
                onToast(message, 6000)
                onAnnounce(message, 'error')
            }
            return { success: false, message: err.message }
        } finally {
            if (!background && mountedRef.current) {
                setIsLoading(false)
            }
        }
    }, [
        applyAuthoritativeMode,
        blinkyBaseUrl,
        cancelFocusPolling,
        onAnnounce,
        onToast
    ])

    requestGameStopRef.current = requestGameStop

    const gameStop = useCallback((reason = 'game_exit') => {
        return requestGameStop(reason)
    }, [requestGameStop])

    const cleanup = useCallback(() => {
        if (debounceTimerRef.current) {
            clearTimeout(debounceTimerRef.current)
            debounceTimerRef.current = null
        }
        cancelFocusPolling()
        if (
            lightingModeRef.current === 'preview' &&
            !selectionClearPendingRef.current
        ) {
            selectionClearPendingRef.current = true
            const selectionClearRequest = requestGameStopRef.current?.(
                'selection_clear',
                { background: true }
            )
            if (selectionClearRequest) {
                void selectionClearRequest.finally(() => {
                    selectionClearPendingRef.current = false
                })
            } else {
                selectionClearPendingRef.current = false
            }
        }
    }, [cancelFocusPolling])

    useEffect(() => {
        mountedRef.current = true
        return () => {
            mountedRef.current = false
            cleanup()
        }
    }, [cleanup])

    return {
        gameSelected,
        gameLaunch,
        gameStop,
        cleanup,
        isLoading,
        lightingMode,
        lastSelectedGame,
        FRONTEND_DEBOUNCE_MS
    }
}

export default useBlinkyGameSelection
