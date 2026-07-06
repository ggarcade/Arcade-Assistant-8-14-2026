/**
 * Arcade Assistant Human Index
 * Owner: Gunner
 * Panel: gunner
 * Purpose: Canonical live Gunner/light-gun panel mounted by Assistants for
 * agent=gunner, agent=lightguns, and agent=light-guns.
 * Owns: Light-gun device scan UI, calibration/profile/retro-mode surfaces,
 * Dewey handoff display, and Gunner Engineering Bay sidebar context wiring.
 * Does not own: LaunchBox/emulator portability, external Gun Build folders,
 * emulator launch behavior, Controller Chuck mappings, Controller Wizard
 * console controls, LED hardware output, or backend persistence.
 * Primary routes called: Gunner client routes for device/profile/calibration
 * work, plus read-only Engineering Bay context from gunnerContextAssembler.
 * Safety: READ_ONLY for context assembly; HARDWARE_ACTION/STATE_WRITE behavior
 * must remain behind existing Gunner client/backend contracts and explicit UI
 * actions. No direct file writes or external drive mutation here.
 * Legacy boundary: The old lightguns panel is retired; this file is the
 * canonical live Gunner/light-gun panel.
 * Related files: frontend/src/components/gunner/gunnerContextAssembler.js,
 * frontend/src/panels/index.json, frontend/src/components/Assistants.jsx.
 */
import React, { useState, useCallback, useEffect, useMemo, useRef } from 'react'
import { useLocation } from 'react-router-dom'
import { getReadiness, listDevices } from '../../services/gunnerClient'
import useGemSpeech from '../../hooks/useGemSpeech'
import { stopSpeaking as stopGunnerSpeaking } from '../../services/ttsClient'
import GunnerHeader from './GunnerHeader'
import GunnerNav from './GunnerNav'
import GunnerAlertBar from './GunnerAlertBar'
import DevicesTab from './DevicesTab'
import CalibrationTab from './CalibrationTab'
import ProfilesTab from './ProfilesTab'
import RetroModesTab from './RetroModesTab'
import { EngineeringBaySidebar, ENGINEERING_BAY_EMPTY_CHAT_PLACEHOLDER, deriveMicHandlersPhase } from '../../panels/_kit/EngineeringBaySidebar'
import '../../panels/_kit/EngineeringBaySidebar.css'
import './GunnerPanel.css'
import { assembleGunnerContext, buildGunnerGreeting } from './gunnerContextAssembler'

const MOCK_HARDWARE_ENABLED = ['1', 'true', 'yes', 'on'].includes(
    String(import.meta.env.VITE_MOCK_HARDWARE ?? '').toLowerCase()
)

/** Gunner persona config for EngineeringBaySidebar */
const GUNNER_PERSONA = {
    id: 'gunner',
    name: 'GUNNER',
    icon: '🎯',
    icon2: '🔫',
    accentColor: '#EF4444',
    accentGlow: 'rgba(239, 68, 68, 0.35)',
    scannerLabel: 'Targeting.',
    voiceProfile: 'gunner',
    chatEndpoint: '/api/local/gunner/chat',
    buildGreeting: buildGunnerGreeting,
    exitMessage: 'Gunner diagnosis mode is closed.',
    emptyHint: ENGINEERING_BAY_EMPTY_CHAT_PLACEHOLDER,
    chips: [
        { id: 'scan', label: 'Scan devices', prompt: 'Scan for all connected light gun devices.' },
        { id: 'cal1', label: 'Calibrate P1', prompt: 'Help me run a guided 9-point Retro Shooter calibration for player one.' },
        { id: 'retro', label: 'Retro Shooter setup', prompt: 'Show me the Retro Shooter setup status.' },
        { id: 'diag', label: 'What is wrong?', prompt: 'Diagnose Gunner light gun readiness.' },
    ],
};

/**
 * GunnerPanel — Main Retro Shooter Control Center
 *
 * Layout: Full-width tabs + overlay chat drawer from right.
 * The chat sidebar slides in/out without affecting the tab content layout.
 */
export default function GunnerPanel() {
    const [activeTab, setActiveTab] = useState('devices')
    const [alertMessage, setAlertMessage] = useState(null)
    const [chatOpen, setChatOpen] = useState(false)
    const [devices, setDevices] = useState([])
    const [hasScanned, setHasScanned] = useState(false)
    const [lastSync, setLastSync] = useState(null)
    const [scanning, setScanning] = useState(false)
    const [readiness, setReadiness] = useState(null)
    const [gunnerVoiceWarningMessage, setGunnerVoiceWarningMessage] = useState('')
    const gunnerSendRef = useRef(null)

    // AA_HANDOFF: read Dewey handoff context from URL param.
    // When a context is present, auto-open the chat drawer so the user
    // can see their problem statement was carried from Dewey.
    const location = useLocation()
    const deweyContext = useMemo(() => {
      const params = new URLSearchParams(location.search)
      const raw = params.get('context') || ''
      return raw.trim() ? decodeURIComponent(raw) : null
    }, [location.search])

    useEffect(() => {
      if (deweyContext) {
        setChatOpen(true)
      }
    }, [deweyContext])

    const handleGunnerVoiceTranscript = useCallback((text) => {
        const transcript = String(text || '').trim()
        if (!transcript) return

        setGunnerVoiceWarningMessage('')
        setChatOpen(true)
        if (typeof gunnerSendRef.current === 'function') {
            gunnerSendRef.current(transcript, { turnMode: 'voice' })
            return
        }

        const warning = 'Gunner chat bridge was not ready for transcript delivery.'
        console.warn('[Gunner] Voice transcript bridge failed:', warning)
        setGunnerVoiceWarningMessage(warning)
    }, [])

    const handleGunnerVoiceError = useCallback((message) => {
        const warning = String(message || 'Gunner voice transcription failed.').trim()
        console.warn('[Gunner] Voice transcription failed:', warning)
        setGunnerVoiceWarningMessage(warning)
    }, [])

    const handleGunnerVoiceNoAudio = useCallback(() => {
        const warning = 'Gunner did not hear speech. Try again closer to the mic.'
        console.warn('[Gunner] Voice transcription returned no audio.')
        setGunnerVoiceWarningMessage(warning)
    }, [])

    const {
        isRecording: gunnerVoiceRecording,
        wsConnected: gunnerVoiceWsConnected,
        transcript: gunnerVoiceTranscript,
        lastTranscript: gunnerLastVoiceTranscript,
        warning: gunnerVoiceHookWarning,
        startRecording: startGunnerVoiceListening,
        stopRecording: stopGunnerVoiceListening,
        toggleMic: toggleGunnerVoiceMic
    } = useGemSpeech({
        panelName: 'gunner',
        autoStopEnabled: true,
        silenceDurationMs: 1200,
        minSpeechMs: 350,
        maxRecordingMs: 28000,
        onRecordingStart: () => setGunnerVoiceWarningMessage(''),
        onTranscript: handleGunnerVoiceTranscript,
        onError: handleGunnerVoiceError,
        onNoAudio: handleGunnerVoiceNoAudio
    })

    const gunnerMicHandlers = useMemo(() => {
        const handlers = {
            isListening: gunnerVoiceRecording,
            isRecording: gunnerVoiceRecording,
            wsConnected: gunnerVoiceWsConnected,
            startListening: startGunnerVoiceListening,
            stopListening: stopGunnerVoiceListening,
            startRecording: startGunnerVoiceListening,
            stopRecording: stopGunnerVoiceListening,
            toggleMic: toggleGunnerVoiceMic,
            onToggle: toggleGunnerVoiceMic,
            stopSpeaking: stopGunnerSpeaking,
            transcript: gunnerVoiceTranscript,
            lastTranscript: gunnerLastVoiceTranscript,
            warning: gunnerVoiceHookWarning || gunnerVoiceWarningMessage
        }
        return {
            ...handlers,
            phase: deriveMicHandlersPhase(handlers)
        }
    }, [
        gunnerLastVoiceTranscript,
        gunnerVoiceHookWarning,
        gunnerVoiceRecording,
        gunnerVoiceTranscript,
        gunnerVoiceWarningMessage,
        gunnerVoiceWsConnected,
        startGunnerVoiceListening,
        stopGunnerVoiceListening,
        toggleGunnerVoiceMic
    ])

    const normalizeDeviceType = useCallback((type) => {
        if (!type || type === 'mock') {
            return null
        }

        switch (String(type).toLowerCase()) {
            case 'retro_shooter':
                return 'Retro Shooter'
            case 'aimtrak':
                return 'AimTrak'
            case 'gun4ir':
                return 'Gun4IR'
            case 'sinden':
                return 'Sinden'
            default:
                return String(type)
        }
    }, [])

    const normalizeDeviceForCard = useCallback((device, index) => ({
        id: device?.id ?? null,
        player: device?.player || (index === 0 ? 'P1' : index === 1 ? 'P2' : `P${index + 1}`),
        name: String(device?.name ?? 'Light Gun Device').replace(/\s*\(mock\)\s*$/i, ''),
        model: normalizeDeviceType(device?.device_family || device?.type),
        vendor: device?.vendor ?? null,
        connected: Boolean(device?.connected),
        battery: typeof device?.battery === 'number' ? device.battery : null,
        firmware: device?.firmware ?? null,
        vid: device?.vid ?? null,
        pid: device?.pid ?? null,
        features: device?.features || {},
        retroShooterMatch: Boolean(device?.retro_shooter_match),
        recommended: Boolean(device?.recommended),
        mock: Boolean(device?.mock || device?.type === 'mock'),
    }), [normalizeDeviceType])

    const refreshReadiness = useCallback(async () => {
        try {
            const result = await getReadiness()
            setReadiness(result)
            return result
        } catch {
            setReadiness({
                status: 'blocked',
                summary: 'Gunner readiness is unavailable.',
            })
            return null
        }
    }, [])

    const handleScan = useCallback(async () => {
        setScanning(true)
        setAlertMessage(null)
        try {
            const result = await listDevices()
            const devicesFromApi = Array.isArray(result?.devices)
                ? result.devices
                : Array.isArray(result)
                    ? result
                    : []
            const filteredDevices = MOCK_HARDWARE_ENABLED
                ? devicesFromApi
                : devicesFromApi.filter((device) => device?.type !== 'mock')
            const normalizedDevices = filteredDevices.map((device, index) => normalizeDeviceForCard(device, index))
            setDevices(normalizedDevices)
            setLastSync(new Date())
            setReadiness(prev => ({
                ...(prev || {}),
                status: result?.retro_shooter_detected ? (result?.mock_mode ? 'degraded' : 'ready') : 'blocked',
                summary: result?.retro_shooter_detected
                    ? 'Retro Shooter hardware is visible to Gunner.'
                    : 'No Retro Shooter light gun detected.',
                detector_status: result?.detector_status,
                last_scan: result?.last_scan,
            }))

            if (normalizedDevices.length === 0) {
                setAlertMessage('No Retro Shooter light gun hardware detected')
            }
        } catch (err) {
            setDevices([])
            setAlertMessage('Scan failed — check USB connection')
        } finally {
            setHasScanned(true)
            setScanning(false)
        }
    }, [normalizeDeviceForCard])

    // Auto-scan on mount
    useEffect(() => { handleScan() }, [handleScan])
    useEffect(() => { refreshReadiness() }, [refreshReadiness])

    const gunnerContextAssembler = useCallback(() => assembleGunnerContext({
        activeTab,
        alertMessage,
        devices,
        hasScanned,
        lastSync,
        scanning,
        mockHardwareEnabled: MOCK_HARDWARE_ENABLED,
        readiness,
    }), [activeTab, alertMessage, devices, hasScanned, lastSync, scanning, readiness])

    const renderTabContent = () => {
        switch (activeTab) {
            case 'devices':
                return <DevicesTab devices={devices} hasScanned={hasScanned} scanning={scanning} onScan={handleScan} />
            case 'calibration':
                return <CalibrationTab devices={devices} readiness={readiness} onSaved={refreshReadiness} />
            case 'profiles':
                return <ProfilesTab />
            case 'retro-modes':
                return <RetroModesTab />
            default:
                return null
        }
    }

    return (
        <div className="gunner-panel">
            {/* Scanline overlay */}
            <div className="gunner-scanlines" />

            {/* Header */}
            <GunnerHeader readiness={readiness} />

            {/* Alert Bar */}
            <GunnerAlertBar message={alertMessage} />

            {/* Tab Navigation + Chat button */}
            <div className="gunner-nav-row">
                <GunnerNav activeTab={activeTab} onTabChange={setActiveTab} />
                <button
                    className={`gunner-chat-btn${chatOpen ? ' gunner-chat-btn--active' : ''}`}
                    onClick={() => setChatOpen(prev => !prev)}
                >
                    {chatOpen ? 'Close Chat' : 'Chat'}
                </button>
            </div>

            {/* Full-width tab content */}
            <div className="gunner-content">
                <main className="gunner-main">
                    {renderTabContent()}
                </main>
            </div>

            {/* Chat Drawer Overlay */}
            <div
                className={`gunner-drawer-backdrop${chatOpen ? ' gunner-drawer-backdrop--visible' : ''}`}
                onClick={() => setChatOpen(false)}
            />
            <aside className={`gunner-drawer${chatOpen ? ' gunner-drawer--open' : ''}`}>
                <button
                    className="gunner-drawer__close"
                    onClick={() => setChatOpen(false)}
                    aria-label="Close chat"
                >
                    X
                </button>
                {/* AA_HANDOFF: show Dewey context at top of drawer */}
                {deweyContext && (
                    <div style={{
                        margin: '0 0 10px 0',
                        padding: '8px 12px',
                        background: 'rgba(239,68,68,0.12)',
                        border: '1px solid rgba(239,68,68,0.35)',
                        borderRadius: 6,
                        fontSize: 12,
                        color: '#fca5a5',
                        lineHeight: 1.5
                    }}>
                        <strong style={{ display: 'block', color: '#ef4444', marginBottom: 3 }}>
                            From Dewey:
                        </strong>
                        {deweyContext}
                    </div>
                )}
                {/*
                  Gunner capability-action dispatch (V1): the shared
                  onCapabilityAction prop is intentionally N/A here (the same
                  decision documented for ScoreKeeper Sam). EngineeringBaySidebar
                  only invokes onCapabilityAction for action blocks typed
                  'wizard_capability_action' or 'chuck_capability_action'. Gunner's
                  prompt (prompts/gunner.prompt) emits endpoint-style action blocks
                  ({"type":"gun_config_fix","endpoint":...}), which the sidebar
                  executes through its built-in validateActionEndpoint allowlist
                  (the /api/local/gunner/* writes are listed in
                  ACTION_ENDPOINT_RULES). The backend stays authoritative: those
                  writes are hard-guarded by reject_voice_write in
                  backend/routers/gunner.py and backend/routers/lightguns.py.
                  TODO(panel-v2): if Gunner's prompt is upgraded to emit
                  gunner_capability_action blocks, wire onCapabilityAction here to
                  a gunnerClient dispatcher following the Chuck/Wiz/Blinky pattern.
                */}
                <EngineeringBaySidebar
                    persona={GUNNER_PERSONA}
                    contextAssembler={gunnerContextAssembler}
                    micHandlers={gunnerMicHandlers}
                    onSendRef={gunnerSendRef}
                />
            </aside>

            {/* Footer Status Bar */}
            <footer className="gunner-footer">
                <span className="gunner-footer__sync">
                    {scanning ? 'Scanning...' : lastSync ? `Last sync: ${lastSync.toLocaleTimeString()}` : 'Last sync: Never'}
                </span>
                <span className="gunner-footer__golden">
                    Readiness: {String(readiness?.status || 'unknown').toUpperCase()}
                </span>
            </footer>
        </div>
    )
}
