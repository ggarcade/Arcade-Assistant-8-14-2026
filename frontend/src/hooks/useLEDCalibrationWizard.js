/**
 * useLEDCalibrationWizard - output-first LED calibration.
 *
 * Flow:
 * 1. Backend blinks LED output N.
 * 2. Operator clicks the matching logical control on the screen map.
 * 3. Backend records logical control -> output N.
 * 4. Finish writes configs/ledblinky/led_channels.json and exports LEDBlinkyInputMap.xml.
 */
import { useState, useCallback, useRef } from 'react'
import { getGatewayUrl } from '../services/gateway'
import { buildStandardHeaders } from '../utils/identity'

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
            throw new Error(`${path} failed: ${response.status}`)
        }
        return await response.json()
    }, [])

    const startWizard = useCallback(async (config = {}) => {
        setIsLoading(true)
        setError(null)
        setLastPreview(null)
        setLastFinish(null)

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

            onToast('Calibration started. Click the screen control that matches the blinking LED.', 'success')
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
        if (confirmingRef.current || !isActive) return null

        confirmingRef.current = true
        setIsLoading(true)
        setError(null)

        const logicalId = toLogicalId(player, button)
        try {
            const data = await requestJson('/api/local/led/calibrate/wizard/confirm', {
                body: {
                    logical_id: logicalId,
                    description: `Output ${currentPort} mapped by LED wizard`
                }
            })

            setCurrentPort(data.current_port || currentPort + 1)
            setMappedCount(data.mapped_count || mappedCount + 1)

            if (data.status === 'complete') {
                setIsActive(false)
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
    }, [currentPort, isActive, mappedCount, onToast, requestJson])

    const skipPort = useCallback(async () => {
        setIsLoading(true)
        setError(null)

        try {
            const data = await requestJson('/api/local/led/calibrate/wizard/skip')
            setCurrentPort(data.current_port || currentPort + 1)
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
    }, [currentPort, onToast, requestJson, skippedCount])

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
        mappedCount,
        skippedCount,
        progressPercent,
        isLoading,
        error,
        token,
        lastPreview,
        lastFinish,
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
