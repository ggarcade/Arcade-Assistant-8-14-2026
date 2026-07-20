/**
 * useLEDCalibrationWizard - output-first LED calibration.
 *
 * Flow:
 * 1. Backend blinks LED output N.
 * 2. Operator clicks the matching control on the GUI panel map.
 * 3. LED wizard records logical control -> output N.
 * 4. Finish writes configs/ledblinky/led_channels.json and exports LEDBlinkyInputMap.xml.
 *
 * LED calibration intentionally does not capture controller input. LED-Wiz is
 * output-only here, keeping LED mapping isolated from Controller Chuck.
 */
import { useState, useCallback, useEffect, useRef } from 'react'
import { getGatewayUrl } from '../services/gateway'
import { buildStandardHeaders } from '../utils/identity'

const UNCONFIRMED_OUTPUT_AUTO_SKIP_SECONDS = 15

const getApiBase = () => {
    if (typeof window === 'undefined' || !window.location) return getGatewayUrl()
    if (window.location.port === '5173') return getGatewayUrl()
    return window.location.origin
}

export const CABINET_BUTTONS = {
    p1: {
        buttons: ['1', '2', '3', '4', '5', '6', '7', '8'],
        controls: ['start', 'coin'],
        total: 10
    },
    p2: {
        buttons: ['1', '2', '3', '4', '5', '6', '7', '8'],
        controls: ['start', 'coin'],
        total: 10
    },
    p3: {
        buttons: ['1', '2', '3', '4'],
        controls: ['start', 'coin'],
        total: 6
    },
    p4: {
        buttons: ['1', '2', '3', '4'],
        controls: ['start', 'coin'],
        total: 6
    }
}

export const TOP_PANEL_CONTROLS = [
    { id: 'mouse.left', label: 'Mouse Left' },
    { id: 'mouse.right', label: 'Mouse Right' },
    { id: 'aux.1', label: 'Aux 1' },
    { id: 'aux.2', label: 'Aux 2' },
]

export const TOTAL_CABINET_BUTTONS = Object.values(CABINET_BUTTONS).reduce((sum, p) => sum + p.total, 0) + TOP_PANEL_CONTROLS.length

export const toLogicalId = (player, button) => {
    const btn = String(button || '').trim().toLowerCase()
    return `p${player}.${btn}`
}

export const isTopPanelLogicalId = (logicalId) => (
    TOP_PANEL_CONTROLS.some(control => control.id === String(logicalId || '').trim().toLowerCase())
)

export function useLEDCalibrationWizard({ onToast = () => { } } = {}) {
    const [isActive, setIsActive] = useState(false)
    const [currentPort, setCurrentPort] = useState(1)
    const [totalPorts, setTotalPorts] = useState(TOTAL_CABINET_BUTTONS)
    const [currentDeviceId, setCurrentDeviceId] = useState('ledwiz_0')
    const [currentLocalPort, setCurrentLocalPort] = useState(1)
    const [currentBoardIndex, setCurrentBoardIndex] = useState(1)
    const [boardCount, setBoardCount] = useState(1)
    const [mappedCount, setMappedCount] = useState(0)
    const [skippedCount, setSkippedCount] = useState(0)
    const [isLoading, setIsLoading] = useState(false)
    const [error, setError] = useState(null)
    const [token, setToken] = useState(null)
    const [lastPreview, setLastPreview] = useState(null)
    const [lastFinish, setLastFinish] = useState(null)
    const [autoSkipSeconds, setAutoSkipSeconds] = useState(UNCONFIRMED_OUTPUT_AUTO_SKIP_SECONDS)
    const confirmingRef = useRef(false)

    const requestJson = useCallback(async (path, { method = 'POST', scope = 'config', body } = {}) => {
        const response = await fetch(`${getApiBase()}${path}`, {
            method,
            headers: buildStandardHeaders({
                panel: 'led-blinky',
                scope,
                extraHeaders: method === 'GET' ? {} : { 'Content-Type': 'application/json' }
            }),
            ...(body === undefined ? {} : { body: JSON.stringify(body) })
        })
        if (!response.ok) {
            const payload = await response.json().catch(() => null)
            const detail = payload?.detail
            const message = typeof detail === 'string'
                ? detail
                : detail?.message || payload?.error || `${path} failed: ${response.status}`
            throw new Error(message)
        }
        return await response.json()
    }, [])

    const confirmLogicalId = useCallback(async (logicalId, description) => {
        if (confirmingRef.current || !isActive || !logicalId) return null

        confirmingRef.current = true
        setIsLoading(true)
        setError(null)

        try {
            const data = await requestJson('/api/local/led/calibrate/wizard/confirm', {
                body: {
                    logical_id: logicalId,
                    description: description || `Output ${currentPort} mapped by LED wizard`
                }
            })

            setCurrentPort(data.current_port || currentPort + 1)
            setCurrentDeviceId(data.current_device_id || currentDeviceId)
            setCurrentLocalPort(data.current_local_port || currentLocalPort)
            setCurrentBoardIndex(data.current_board_index || currentBoardIndex)
            setBoardCount(data.board_count || boardCount)
            setMappedCount(data.mapped_count || mappedCount + 1)

            if (data.status === 'complete') {
                setIsActive(false)
                onToast(`Calibration complete. Mapped ${data.mapped_count} controls.`, 'success')
            } else {
                const component = data.color_component
                    ? `${data.color_component.charAt(0).toUpperCase()}${data.color_component.slice(1)}`
                    : 'Color'
                onToast(`${component} channel: ${logicalId} mapped to output ${currentPort}`, 'success')
            }

            return data
        } catch (err) {
            setError(err.message)
            onToast(`Failed to confirm mapping: ${err.message}`, 'error')
            throw err
        } finally {
            setIsLoading(false)
            setTimeout(() => {
                confirmingRef.current = false
            }, 300)
        }
    }, [boardCount, currentBoardIndex, currentDeviceId, currentLocalPort, currentPort, isActive, mappedCount, onToast, requestJson])

    const startWizard = useCallback(async (config = {}) => {
        setIsLoading(true)
        setError(null)
        setLastPreview(null)
        setLastFinish(null)

        try {
            const data = await requestJson('/api/local/led/calibrate/wizard/start', {
                body: {
                    player_count: config.playerCount || 4,
                    auto_detect: config.autoDetect !== false,
                    ...(config.totalPorts ? { total_ports: config.totalPorts } : {}),
                    ...(config.deviceId ? { device_id: config.deviceId } : {})
                }
            })

            setIsActive(true)
            setCurrentPort(data.current_port || 1)
            setTotalPorts(data.total_ports || TOTAL_CABINET_BUTTONS)
            setCurrentDeviceId(data.current_device_id || 'ledwiz_0')
            setCurrentLocalPort(data.current_local_port || 1)
            setCurrentBoardIndex(data.current_board_index || 1)
            setBoardCount(data.board_count || 1)
            setMappedCount(0)
            setSkippedCount(0)
            setToken(data.token)
            onToast('Calibration started. Click the matching control on the GUI panel map.', 'success')
            return data
        } catch (err) {
            setError(err.message)
            onToast(`Failed to start calibration: ${err.message}`, 'error')
            throw err
        } finally {
            setIsLoading(false)
        }
    }, [onToast, requestJson])

    const confirmButton = useCallback(async (player, button) => {
        const logicalId = toLogicalId(player, button)
        return confirmLogicalId(logicalId, `Output ${currentPort} mapped by GUI selection ${logicalId}`)
    }, [confirmLogicalId, currentPort])

    const confirmTrackball = useCallback(async () => (
        confirmLogicalId('trackball', `Output ${currentPort} mapped by GUI selection trackball`)
    ), [confirmLogicalId, currentPort])

    const skipPort = useCallback(async () => {
        setIsLoading(true)
        setError(null)
        try {
            const data = await requestJson('/api/local/led/calibrate/wizard/skip')
            setCurrentPort(data.current_port || currentPort + 1)
            setCurrentDeviceId(data.current_device_id || currentDeviceId)
            setCurrentLocalPort(data.current_local_port || currentLocalPort)
            setCurrentBoardIndex(data.current_board_index || currentBoardIndex)
            setBoardCount(data.board_count || boardCount)
            setSkippedCount(data.skipped_count || skippedCount + 1)

            if (data.status === 'complete') {
                setIsActive(false)
                onToast('Calibration complete.', 'success')
            } else {
                onToast(`Skipped output ${currentPort}`, 'warning')
            }

            return data
        } catch (err) {
            setError(err.message)
            onToast(`Failed to skip output: ${err.message}`, 'error')
            throw err
        } finally {
            setIsLoading(false)
        }
    }, [boardCount, currentBoardIndex, currentDeviceId, currentLocalPort, currentPort, onToast, requestJson, skippedCount])

    useEffect(() => {
        if (!isActive || isLoading) return undefined

        setAutoSkipSeconds(UNCONFIRMED_OUTPUT_AUTO_SKIP_SECONDS)
        const startedAt = Date.now()
        const interval = setInterval(() => {
            const elapsedSeconds = Math.floor((Date.now() - startedAt) / 1000)
            setAutoSkipSeconds(Math.max(0, UNCONFIRMED_OUTPUT_AUTO_SKIP_SECONDS - elapsedSeconds))
        }, 250)
        const timer = setTimeout(() => {
            if (confirmingRef.current) return
            onToast(`No GUI control selected for output ${currentPort}; advancing automatically.`, 'warning')
            skipPort().catch(() => {})
        }, UNCONFIRMED_OUTPUT_AUTO_SKIP_SECONDS * 1000)

        return () => {
            clearInterval(interval)
            clearTimeout(timer)
        }
    }, [currentPort, isActive, isLoading, onToast, skipPort])

    const previewWizard = useCallback(async () => {
        setIsLoading(true)
        setError(null)

        try {
            const data = await requestJson('/api/local/led/calibrate/wizard/preview')
            setLastPreview(data)
            return data
        } catch (err) {
            setError(err.message)
            onToast(`Failed to preview mappings: ${err.message}`, 'error')
            throw err
        } finally {
            setIsLoading(false)
        }
    }, [onToast, requestJson])

    const finishWizard = useCallback(async () => {
        setIsLoading(true)
        setError(null)

        try {
            const data = await requestJson('/api/local/led/calibrate/wizard/finish')
            setIsActive(false)
            setLastFinish(data)
            setLastPreview(data.preview ? { preview: data.preview } : null)

            if (data.export?.success && data.native_integration?.ready) {
                onToast(`Mapped ${data.mapped_count} controls and updated LEDBlinkyInputMap.xml.`, 'success')
            } else if (data.export?.error) {
                onToast(`Saved ${data.mapped_count} mappings but LEDBlinky export failed: ${data.export.error}`, 'warning')
            } else if (data.native_integration?.error || data.native_integration?.ready === false) {
                onToast(
                    `Saved the LED mapping, but LaunchBox LEDBlinky integration failed: ${data.native_integration?.error || 'native integration is not ready'}`,
                    'error'
                )
            } else {
                onToast(`Saved ${data.mapped_count} mappings, but native game-lighting readiness was not proven.`, 'warning')
            }

            return data
        } catch (err) {
            setError(err.message)
            onToast(`Failed to save mappings: ${err.message}`, 'error')
            throw err
        } finally {
            setIsLoading(false)
        }
    }, [onToast, requestJson])

    const cancelWizard = useCallback(async () => {
        setIsLoading(true)
        setError(null)

        try {
            await requestJson('/api/local/led/calibrate/wizard/cancel')
            setIsActive(false)
            setCurrentPort(1)
            setMappedCount(0)
            setSkippedCount(0)
            setLastPreview(null)
            setLastFinish(null)
            onToast('Calibration cancelled', 'info')
            return { status: 'cancelled' }
        } catch (err) {
            setError(err.message)
            setIsActive(false)
            onToast(`Failed to cancel: ${err.message}`, 'error')
            throw err
        } finally {
            setIsLoading(false)
        }
    }, [onToast, requestJson])

    const refreshStatus = useCallback(async () => {
        try {
            const data = await requestJson('/api/local/led/calibrate/wizard/status', {
                method: 'GET',
                scope: 'state'
            })
            setIsActive(data.is_active)
            setCurrentPort(data.current_port)
            setTotalPorts(data.total_ports)
            setCurrentDeviceId(data.current_device_id)
            setCurrentLocalPort(data.current_local_port)
            setCurrentBoardIndex(data.current_board_index)
            setBoardCount(data.board_count)
            setMappedCount(data.mapped_count)
            setSkippedCount(data.skipped_count)
            return data
        } catch (err) {
            console.warn('Failed to refresh calibration status:', err)
            return null
        }
    }, [requestJson])

    const progressPercent = totalPorts > 0
        ? Math.round((currentPort - 1) / totalPorts * 100)
        : 0

    return {
        isActive,
        currentPort,
        totalPorts,
        currentDeviceId,
        currentLocalPort,
        currentBoardIndex,
        boardCount,
        mappedCount,
        skippedCount,
        progressPercent,
        autoSkipSeconds,
        isLoading,
        error,
        token,
        lastPreview,
        lastFinish,
        lastDetectedInput: null,
        inputListenerActive: false,
        inputListenerMessage: 'GUI selection mode; controller input is intentionally not captured.',
        inputSourceWarning: '',
        startWizard,
        confirmLogicalId,
        confirmButton,
        confirmTrackball,
        skipPort,
        previewWizard,
        finishWizard,
        cancelWizard,
        refreshStatus,
        CABINET_BUTTONS,
        TOP_PANEL_CONTROLS,
        TOTAL_CABINET_BUTTONS
    }
}

export default useLEDCalibrationWizard
