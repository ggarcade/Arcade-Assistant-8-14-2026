/**
 * useLEDCalibrationWizard - output-first LED calibration.
 *
 * Flow:
 * 1. Backend blinks LED output N.
 * 2. Operator presses the lit cabinet control.
 * 3. Backend Chuck input detection reports the logical control.
 * 4. LED wizard records logical control -> output N.
 * 5. Finish writes configs/ledblinky/led_channels.json and exports LEDBlinkyInputMap.xml.
 *
 * Screen-click fallback remains available when live cabinet input is unavailable.
 */
import { useState, useCallback, useEffect, useRef } from 'react'
import { getGatewayUrl } from '../services/gateway'
import { buildStandardHeaders } from '../utils/identity'

const INPUT_OWNER = 'led-blinky-calibration'
const INPUT_POLL_INTERVAL_MS = 180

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

export const TOTAL_CABINET_BUTTONS = Object.values(CABINET_BUTTONS).reduce((sum, p) => sum + p.total, 0)

export const toLogicalId = (player, button) => {
    const btn = String(button || '').trim().toLowerCase()
    return `p${player}.${btn}`
}

export function useLEDCalibrationWizard({ onToast = () => { } } = {}) {
    const [isActive, setIsActive] = useState(false)
    const [currentPort, setCurrentPort] = useState(1)
    const [totalPorts, setTotalPorts] = useState(TOTAL_CABINET_BUTTONS)
    const [mappedCount, setMappedCount] = useState(0)
    const [skippedCount, setSkippedCount] = useState(0)
    const [isLoading, setIsLoading] = useState(false)
    const [error, setError] = useState(null)
    const [token, setToken] = useState(null)
    const [lastPreview, setLastPreview] = useState(null)
    const [lastFinish, setLastFinish] = useState(null)
    const [lastDetectedInput, setLastDetectedInput] = useState(null)
    const [inputListenerActive, setInputListenerActive] = useState(false)
    const [inputListenerMessage, setInputListenerMessage] = useState('')
    const [inputSourceWarning, setInputSourceWarning] = useState('')

    const confirmingRef = useRef(false)
    const lastInputSignatureRef = useRef('')
    const pollTimerRef = useRef(null)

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

    const stopInputPolling = useCallback(() => {
        if (pollTimerRef.current) {
            clearInterval(pollTimerRef.current)
            pollTimerRef.current = null
        }
    }, [])

    const stopInputListener = useCallback(async ({ silent = false } = {}) => {
        stopInputPolling()
        try {
            await requestJson('/api/local/controller/input/stop', {
                scope: 'state',
                body: { owner: INPUT_OWNER }
            })
        } catch (err) {
            if (!silent) {
                console.warn('[LEDBlinky] Failed to stop cabinet input listener:', err)
            }
        } finally {
            setInputListenerActive(false)
        }
    }, [requestJson, stopInputPolling])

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
            setMappedCount(data.mapped_count || mappedCount + 1)
            setInputSourceWarning('')

            if (data.status === 'complete') {
                setIsActive(false)
                await stopInputListener({ silent: true })
                onToast(`Calibration complete. Mapped ${data.mapped_count} controls.`, 'success')
            } else {
                onToast(`Mapped ${logicalId} to output ${currentPort}`, 'info')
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
    }, [currentPort, isActive, mappedCount, onToast, requestJson, stopInputListener])

    const pollLatestInput = useCallback(async () => {
        if (!isActive || confirmingRef.current) return

        try {
            const data = await requestJson('/api/local/controller/input/latest', {
                method: 'GET',
                scope: 'state'
            })

            const event = data?.event
            if (data?.status !== 'detected' || !event) return

            const signature = `${event.timestamp || ''}:${event.keycode || ''}:${event.control_key || ''}`
            if (!signature || signature === lastInputSignatureRef.current) return
            lastInputSignatureRef.current = signature
            setLastDetectedInput(event)

            if (event.source_matches_cabinet === false) {
                const warning = event.source_warning || 'Input came from a different source than the cabinet encoder.'
                setInputSourceWarning(warning)
                onToast(warning, 'warning')
                return
            }

            const logicalId = String(event.control_key || '').trim().toLowerCase()
            if (!logicalId || logicalId === 'unmapped') {
                const warning = 'Input detected, but Controller Chuck does not have a logical control name for it yet.'
                setInputSourceWarning(warning)
                onToast(warning, 'warning')
                return
            }

            const label = logicalId.replace(/^p(\d+)\./i, 'P$1 ').replace(/button/ig, 'Button ')
            onToast(`Cabinet input detected: ${label}`, 'success')
            await confirmLogicalId(logicalId, `Output ${currentPort} mapped by cabinet input ${logicalId}`)
        } catch (err) {
            console.debug('[LEDBlinky] Cabinet input poll failed:', err)
        }
    }, [confirmLogicalId, currentPort, isActive, onToast, requestJson])

    const startInputListener = useCallback(async () => {
        lastInputSignatureRef.current = ''
        setLastDetectedInput(null)
        setInputSourceWarning('')

        const data = await requestJson('/api/local/controller/input/start', {
            scope: 'state',
            body: {
                owner: INPUT_OWNER,
                learn_mode: true
            }
        })

        setInputListenerActive(data?.status === 'listening')
        setInputListenerMessage(data?.message || 'Cabinet input listener active.')
        stopInputPolling()
        pollTimerRef.current = setInterval(() => {
            pollLatestInput().catch(() => {})
        }, INPUT_POLL_INTERVAL_MS)
        return data
    }, [pollLatestInput, requestJson, stopInputPolling])

    const startWizard = useCallback(async (config = {}) => {
        setIsLoading(true)
        setError(null)
        setLastPreview(null)
        setLastFinish(null)
        setLastDetectedInput(null)
        setInputSourceWarning('')

        try {
            const data = await requestJson('/api/local/led/calibrate/wizard/start', {
                body: {
                    total_ports: config.totalPorts || TOTAL_CABINET_BUTTONS,
                    player_count: config.playerCount || 4,
                    device_id: config.deviceId || 'ledwiz_0'
                }
            })

            setIsActive(true)
            setCurrentPort(data.current_port || 1)
            setTotalPorts(data.total_ports || TOTAL_CABINET_BUTTONS)
            setMappedCount(0)
            setSkippedCount(0)
            setToken(data.token)
            try {
                await startInputListener()
                onToast('Calibration started. Press the lit cabinet control. Screen-click fallback is still available.', 'success')
            } catch (listenerErr) {
                setInputListenerActive(false)
                setInputListenerMessage(listenerErr.message)
                onToast(`Calibration started, but live cabinet input is unavailable: ${listenerErr.message}`, 'warning')
                onToast('Use the on-screen control fallback if needed.', 'info')
            }
            return data
        } catch (err) {
            setError(err.message)
            onToast(`Failed to start calibration: ${err.message}`, 'error')
            throw err
        } finally {
            setIsLoading(false)
        }
    }, [onToast, requestJson, startInputListener])

    const confirmButton = useCallback(async (player, button) => {
        const logicalId = toLogicalId(player, button)
        return confirmLogicalId(logicalId, `Output ${currentPort} mapped by screen fallback ${logicalId}`)
    }, [confirmLogicalId, currentPort])

    const skipPort = useCallback(async () => {
        setIsLoading(true)
        setError(null)
        setInputSourceWarning('')

        try {
            const data = await requestJson('/api/local/led/calibrate/wizard/skip')
            setCurrentPort(data.current_port || currentPort + 1)
            setSkippedCount(data.skipped_count || skippedCount + 1)

            if (data.status === 'complete') {
                setIsActive(false)
                await stopInputListener({ silent: true })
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
    }, [currentPort, onToast, requestJson, skippedCount, stopInputListener])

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
            await stopInputListener({ silent: true })

            if (data.export?.success) {
                onToast(`Mapped ${data.mapped_count} controls and updated LEDBlinkyInputMap.xml.`, 'success')
            } else if (data.export?.error) {
                onToast(`Saved ${data.mapped_count} mappings but LEDBlinky export failed: ${data.export.error}`, 'warning')
            } else {
                onToast(`Saved ${data.mapped_count} mappings to ${data.file_path}`, 'success')
            }

            return data
        } catch (err) {
            setError(err.message)
            onToast(`Failed to save mappings: ${err.message}`, 'error')
            throw err
        } finally {
            setIsLoading(false)
        }
    }, [onToast, requestJson, stopInputListener])

    const cancelWizard = useCallback(async () => {
        setIsLoading(true)
        setError(null)

        try {
            await requestJson('/api/local/led/calibrate/wizard/cancel')
            await stopInputListener({ silent: true })
            setIsActive(false)
            setCurrentPort(1)
            setMappedCount(0)
            setSkippedCount(0)
            setLastPreview(null)
            setLastFinish(null)
            setLastDetectedInput(null)
            setInputSourceWarning('')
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
    }, [onToast, requestJson, stopInputListener])

    const refreshStatus = useCallback(async () => {
        try {
            const data = await requestJson('/api/local/led/calibrate/wizard/status', {
                method: 'GET',
                scope: 'state'
            })
            setIsActive(data.is_active)
            setCurrentPort(data.current_port)
            setTotalPorts(data.total_ports)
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

    useEffect(() => () => {
        stopInputListener({ silent: true }).catch(() => {})
    }, [stopInputListener])

    return {
        isActive,
        currentPort,
        totalPorts,
        mappedCount,
        skippedCount,
        progressPercent,
        isLoading,
        error,
        token,
        lastPreview,
        lastFinish,
        lastDetectedInput,
        inputListenerActive,
        inputListenerMessage,
        inputSourceWarning,
        startWizard,
        confirmButton,
        skipPort,
        previewWizard,
        finishWizard,
        cancelWizard,
        refreshStatus,
        CABINET_BUTTONS,
        TOTAL_CABINET_BUTTONS
    }
}

export default useLEDCalibrationWizard
