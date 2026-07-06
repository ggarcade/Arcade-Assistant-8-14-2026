import React, { useMemo, useState } from 'react'
import { submitCalibration } from '../../services/gunnerClient'
import { useProfileContext } from '../../context/ProfileContext'

const CALIBRATION_POINTS = [
    { label: 'Top Left', x: 0.1, y: 0.1 },
    { label: 'Top Center', x: 0.5, y: 0.1 },
    { label: 'Top Right', x: 0.9, y: 0.1 },
    { label: 'Middle Left', x: 0.1, y: 0.5 },
    { label: 'Center', x: 0.5, y: 0.5 },
    { label: 'Middle Right', x: 0.9, y: 0.5 },
    { label: 'Bottom Left', x: 0.1, y: 0.9 },
    { label: 'Bottom Center', x: 0.5, y: 0.9 },
    { label: 'Bottom Right', x: 0.9, y: 0.9 },
]

export default function CalibrationTab({ devices = [], readiness = null, onSaved }) {
    const { profile } = useProfileContext()
    const usableDevices = useMemo(
        () => devices.filter((device) => device?.connected && !device?.mock),
        [devices]
    )
    const [deviceId, setDeviceId] = useState('')
    const [step, setStep] = useState(0)
    const [capturedPoints, setCapturedPoints] = useState([])
    const [saving, setSaving] = useState(false)
    const [result, setResult] = useState(null)
    const [error, setError] = useState(null)
    const selectedDevice = usableDevices.find((device) => device.id === deviceId) || usableDevices[0] || null
    const activePoint = CALIBRATION_POINTS[step] || null
    const complete = capturedPoints.length === CALIBRATION_POINTS.length
    const actor = profile?.activeActor || {}
    const userId = profile?.userId || actor.profile_id || 'guest'
    const seat = actor.seat || profile?.preferences?.playerPosition || selectedDevice?.player || 'P1'

    const startCalibration = () => {
        setCapturedPoints([])
        setStep(0)
        setResult(null)
        setError(null)
        if (selectedDevice?.id) {
            setDeviceId(selectedDevice.id)
        }
    }

    const confirmPoint = () => {
        if (!activePoint || !selectedDevice) return
        setCapturedPoints((current) => [
            ...current,
            { x: activePoint.x, y: activePoint.y, confidence: 1.0, label: activePoint.label },
        ])
        setStep((current) => Math.min(current + 1, CALIBRATION_POINTS.length))
    }

    const reset = () => {
        setCapturedPoints([])
        setStep(0)
        setResult(null)
        setError(null)
    }

    const saveLocalProfile = async () => {
        if (!selectedDevice || !complete || saving) return
        setSaving(true)
        setError(null)
        try {
            const response = await submitCalibration({
                device_id: selectedDevice.id,
                user_id: userId,
                game_type: 'standard',
                points: capturedPoints.map(({ x, y, confidence }) => ({ x, y, confidence })),
                metadata: {
                    game: 'default',
                    seat,
                    profile_id: userId,
                    capture_source: 'guided_ui_no_raw_trigger_telemetry',
                    hardware_synced: false,
                },
            })
            setResult(response)
            await onSaved?.()
        } catch (err) {
            setError(err?.message || 'Calibration save failed')
        } finally {
            setSaving(false)
        }
    }

    return (
        <div className="gunner-calibration">
            <div className="gunner-calibration__gun-select">
                {usableDevices.length ? usableDevices.slice(0, 2).map((device) => (
                    <button
                        key={device.id}
                        className={`gunner-calibration__gun-btn${selectedDevice?.id === device.id ? ' gunner-calibration__gun-btn--active' : ''}`}
                        onClick={() => setDeviceId(device.id)}
                    >
                        {device.player || 'P?'} Gun
                    </button>
                )) : (
                    <span className="gunner-calibration__empty">No live Retro Shooter device selected</span>
                )}
            </div>

            <div className="gunner-calibration__grid" onClick={!complete && selectedDevice ? confirmPoint : undefined}>
                <div className="gunner-calibration__corner gunner-calibration__corner--tl" />
                <div className="gunner-calibration__corner gunner-calibration__corner--tr" />
                <div className="gunner-calibration__corner gunner-calibration__corner--bl" />
                <div className="gunner-calibration__corner gunner-calibration__corner--br" />

                <svg className="gunner-calibration__crosshair" viewBox="0 0 100 100" width="80" height="80">
                    <circle cx="50" cy="50" r="20" fill="none" stroke="var(--cyber-cyan)" strokeWidth="1.5" opacity="0.6" />
                    <circle cx="50" cy="50" r="3" fill="var(--cyber-cyan)" />
                    <line x1="50" y1="0" x2="50" y2="40" stroke="var(--cyber-cyan)" strokeWidth="1" opacity="0.5" />
                    <line x1="50" y1="60" x2="50" y2="100" stroke="var(--cyber-cyan)" strokeWidth="1" opacity="0.5" />
                    <line x1="0" y1="50" x2="40" y2="50" stroke="var(--cyber-cyan)" strokeWidth="1" opacity="0.5" />
                    <line x1="60" y1="50" x2="100" y2="50" stroke="var(--cyber-cyan)" strokeWidth="1" opacity="0.5" />
                </svg>

                {activePoint && selectedDevice && (
                    <div className="gunner-calibration__step-text">
                        <span className="gunner-calibration__step-num">Step {step + 1}/9</span>
                        <span className="gunner-calibration__step-instruction">Confirm {activePoint.label}</span>
                    </div>
                )}

                {complete && (
                    <div className="gunner-calibration__step-text">
                        <span className="gunner-calibration__step-num">Review</span>
                        <span className="gunner-calibration__step-instruction">9 points ready for local save</span>
                    </div>
                )}

                {!selectedDevice && (
                    <div className="gunner-calibration__idle-text">
                        Scan and select a live Retro Shooter device
                    </div>
                )}
            </div>

            <div className="gunner-calibration__status">
                <span>Active Gun: <strong style={{ color: 'var(--cyber-cyan)' }}>{selectedDevice?.player || 'None'}</strong></span>
                <span>Status: <strong style={{ color: complete ? 'var(--cyber-green)' : 'var(--cyber-yellow)' }}>
                    {complete ? 'READY TO SAVE' : readiness?.status ? readiness.status.toUpperCase() : 'READY'}
                </strong></span>
            </div>

            <div className="gunner-calibration__actions">
                <button className="gunner-btn-action" onClick={startCalibration} disabled={!selectedDevice || saving}>
                    Start 9-Point Guide
                </button>
                <button className="gunner-btn-action gunner-btn-action--secondary" onClick={reset} disabled={saving}>
                    Reset
                </button>
                <button className="gunner-btn-action gunner-btn-action--green" onClick={saveLocalProfile} disabled={!complete || saving}>
                    {saving ? 'Saving...' : 'Save Local Profile'}
                </button>
            </div>

            {result && (
                <div className="gunner-tab-placeholder">
                    Local calibration saved for {selectedDevice?.player || 'selected gun'}; hardware sync was not attempted.
                </div>
            )}
            {error && <div className="gunner-tab-placeholder">{error}</div>}
        </div>
    )
}
