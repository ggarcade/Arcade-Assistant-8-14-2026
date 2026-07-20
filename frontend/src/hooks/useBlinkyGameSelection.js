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

export function useBlinkyGameSelection({ onToast = () => { } } = {}) {
    const [isLoading, setIsLoading] = useState(false)
    const [lastSelectedGame, setLastSelectedGame] = useState(null)
    const debounceTimerRef = useRef(null)
    const frontendSessionRef = useRef(null)
    const blinkyBaseUrl = `${getApiBase()}/api/local/blinky`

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

    useEffect(() => {
        ensureFrontendSession().catch((error) => {
            console.warn('[Blinky] Frontend lighting session failed to start', error)
        })
        return () => {
            if (debounceTimerRef.current) {
                clearTimeout(debounceTimerRef.current)
                debounceTimerRef.current = null
            }
        }
    }, [ensureFrontendSession])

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
                setLastSelectedGame(payload.title || payload.rom || payload.gameId)
            } catch (err) {
                warnBlinkyError('game-selected', payload, err)
                onToast(`LED preview failed: ${err.message}`, 'warning')
            } finally {
                setIsLoading(false)
            }
        }, FRONTEND_DEBOUNCE_MS)
    }, [onToast, postBlinkyEvent])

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
                setLastSelectedGame(label)
            } catch (previewErr) {
                warnBlinkyError('game-selected', payload, previewErr)
            }

            const data = await postBlinkyEvent('game-launch', payload)
            if (data?.success === false) {
                warnBlinkyResult('game-launch', payload, data)
                onToast(`LED launch warning for ${label}: ${data.message || data.status || 'unsuccessful response'}`, 'warning')
                return data
            }
            onToast(`LED lighting activated for ${label}`, 'success')
            return data
        } catch (err) {
            warnBlinkyError('game-launch', payload, err)
            onToast(`LED launch failed: ${err.message}`, 'error')
            throw err
        } finally {
            setIsLoading(false)
        }
    }, [onToast, postBlinkyEvent])

    const gameStop = useCallback(async () => {
        setIsLoading(true)
        try {
            const response = await fetch(`${blinkyBaseUrl}/game-stop`, {
                method: 'POST',
                headers: buildStandardHeaders({
                    panel: 'led-blinky',
                    scope: 'config',
                    extraHeaders: { 'Content-Type': 'application/json' }
                })
            })

            if (response.ok) {
                setLastSelectedGame(null)
            }
        } catch (err) {
            console.warn('[Blinky] Game stop failed:', err)
        } finally {
            setIsLoading(false)
        }
    }, [blinkyBaseUrl])

    const cleanup = useCallback(() => {
        if (debounceTimerRef.current) {
            clearTimeout(debounceTimerRef.current)
            debounceTimerRef.current = null
        }
    }, [])

    return {
        gameSelected,
        gameLaunch,
        gameStop,
        cleanup,
        isLoading,
        lastSelectedGame,
        FRONTEND_DEBOUNCE_MS
    }
}

export default useBlinkyGameSelection
