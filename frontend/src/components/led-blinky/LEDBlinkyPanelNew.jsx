import React, { useCallback, useEffect, useMemo, useRef, useState } from 'react'
import { useLocation } from 'react-router-dom'
import { speakAsBlinky, stopSpeaking as stopBlinkySpeaking } from '../../services/ttsClient'
import useLEDPanelState from '../../hooks/useLEDPanelState'
import { useLEDConnection } from '../../hooks/useLEDConnection'
import { useLEDGameBindings } from '../../hooks/useLEDGameBindings'
import useGemSpeech from '../../hooks/useGemSpeech'
// Visual components
import ButtonVisualizer from './ButtonVisualizer'
import UserProfileSelector, { getLEDUserProfile } from './UserProfileSelector'
import ColorPalette from './ColorPalette'
import ArcadePanelPreview from './ArcadePanelPreview'
// Tab components (restored)
import GameProfilesTab from './GameProfilesTab'
import RealtimeControlTab from './RealtimeControlTab'
import HardwareTab from './HardwareTab'
import LEDLayoutTab from './LEDLayoutTab'
import CalibrationTab from './CalibrationTab'
import NaturalFitTab from './NaturalFitTab'
// Chat sidebar
import { EngineeringBaySidebar, ENGINEERING_BAY_EMPTY_CHAT_PLACEHOLDER, deriveMicHandlersPhase } from '../../panels/_kit/EngineeringBaySidebar'
import '../../panels/_kit/EngineeringBaySidebar.css'
import { assembleBlinkyContext, buildBlinkyGreeting } from './blinkyContextAssembler'
// Service functions
import {
  applyLEDProfile,
  getLEDProfile,
  listLEDProfiles,
  previewLEDProfile,
  setLEDBrightness,
  testLED,
  testAllLEDs,
  runLEDChannelTest,
  runLEDRollCall,
  flashLEDCalibration,
  applyGameProfileBinding,
  rememberLEDDesignForGame,
  previewGameProfileBinding,
  applyLEDChannels,
  previewLEDChannels,
  deleteLEDChannelMapping,
  runLEDPattern,
  stopLEDEffects,
  refreshLEDHardware,
  getLEDStatus,
  getRuntimeState,
  getLEDEngineHealth,
  getLEDOwnershipStatus,
  getLEDDeviceDoctorStatus,
  repairLEDDeviceDoctor,
  getLEDApplianceReadiness,
  getLEDBlinkyExportStatus,
  syncLEDBlinkyExport,
  fetchAllGameProfiles,
  listLEDDevices,
  listLEDChannelMappings,
  pulseLEDDiagnosticProof,
  recordLEDDiagnosticProofResult,
  getLEDDiagnosticProofHistory,
  launchLEDBlinkyInputMap,
  launchLEDBlinkyControlsEditor,
  confirmLEDCalibrationProof,
  getDeweyHandoff,
  getLEDTechnicianPlaybook,
  getLEDPlatformSchemes,
  previewLEDPlatformScheme,
  applyLEDPlatformScheme,
} from '../../services/ledBlinkyClient'
import { extractButtonsFromPayload } from '../../utils/buttonMapping'
import './LEDBlinkyPanel.css'

/** Blinky persona config for EngineeringBaySidebar */
const BLINKY_PERSONA = {
  id: 'blinky',
  name: 'BLINKY',
  icon: '💡',
  icon2: '🎮',
  accentColor: '#9333ea',
  accentGlow: 'rgba(147, 51, 234, 0.35)',
  scannerLabel: 'Scanning Ports.',
  voiceProfile: 'blinky',
  chatEndpoint: '/api/local/blinky/chat',
  buildGreeting: buildBlinkyGreeting,
  exitMessage: 'Blinky diagnosis mode is closed.',
  emptyHint: ENGINEERING_BAY_EMPTY_CHAT_PLACEHOLDER,
  chips: [
    { id: 'galaga', label: 'Light Galaga my way', prompt: 'Light Galaga my way.' },
    { id: 'sunset', label: 'Sunset mode', prompt: 'Use Sunset mode for this game.' },
    { id: 'dark-button', label: 'Why is button 5 dark?', prompt: 'Why is button 5 dark?' },
    { id: 'playbook', label: 'Run technician playbook', prompt: 'Run the technician playbook.' },
    { id: 'remember', label: 'Remember this game', prompt: 'Remember this lighting for the current game.' },
    { id: 'natural-fit', label: 'Natural Fit status', prompt: 'Show me Natural Fit status.' },
  ],
}

// ═══════════════════════════════════════════════════════════════════════
//  Utility functions (preserved from stability pass)
// ═══════════════════════════════════════════════════════════════════════

const HARDWARE_SOLID_COLOR_OPTIONS = [
  { id: 'red', hex: '#FF0000', label: 'Red' },
  { id: 'orange', hex: '#FF7F00', label: 'Orange' },
  { id: 'amber', hex: '#FFC000', label: 'Amber' },
  { id: 'yellow', hex: '#FFFF00', label: 'Yellow' },
  { id: 'green', hex: '#00FF00', label: 'Green' },
  { id: 'cyan', hex: '#00FFFF', label: 'Cyan' },
  { id: 'blue', hex: '#0000FF', label: 'Blue' },
  { id: 'purple', hex: '#8000FF', label: 'Purple' },
  { id: 'magenta', hex: '#FF00FF', label: 'Magenta' },
  { id: 'white', hex: '#FFFFFF', label: 'White' },
]

const SOFT_PALETTE_TO_HARDWARE_SOLID = {
  '#ef4444': '#FF0000',
  '#f97316': '#FF7F00',
  '#f59e0b': '#FFC000',
  '#eab308': '#FFFF00',
  '#84cc16': '#80FF00',
  '#22c55e': '#00FF00',
  '#06b6d4': '#00FFFF',
  '#3b82f6': '#0000FF',
  '#9333ea': '#8000FF',
  '#ec4899': '#FF00FF',
  '#ffffff': '#FFFFFF',
}

const normalizeHardwareSolidColor = (color) => {
  const value = String(color || '#00FFFF').trim()
  return SOFT_PALETTE_TO_HARDWARE_SOLID[value.toLowerCase()] || value
}

const RUNTIME_GAME_BINDING_MAX_AGE_MS = 2 * 60 * 60 * 1000
const GENERIC_DESIGN_PROFILE_NAMES = new Set(['operator-layout', 'operator_layout', 'profile', 'default'])

const sanitizeProfileSegment = (value, fallback = 'game') => {
  const cleaned = String(value || '')
    .trim()
    .toLowerCase()
    .replace(/[^a-z0-9]+/g, '_')
    .replace(/^_+|_+$/g, '')
  return cleaned || fallback
}

const buildGameDesignProfileName = (game, requestedName, userProfileId) => {
  const title = sanitizeProfileSegment(game?.title || game?.game_title || 'game')
  const platform = sanitizeProfileSegment(game?.platform || game?.system_id || '', '')
  const id = sanitizeProfileSegment(game?.id || game?.game_id || '', '').slice(0, 8)
  const explicit = String(requestedName || '').trim()
  const explicitSegment = sanitizeProfileSegment(explicit, '')
  if (
    explicit &&
    !GENERIC_DESIGN_PROFILE_NAMES.has(explicit.toLowerCase()) &&
    (explicitSegment.includes(title) || (id && explicitSegment.includes(id)))
  ) {
    return explicit
  }
  const owner = sanitizeProfileSegment(userProfileId || 'default')
  return ['led', owner, platform, title, id, 'design'].filter(Boolean).join('_')
}

const runtimeStateToGame = (runtimeState = {}) => {
  const gameId = runtimeState.game_id || runtimeState.launchbox_game_id
  const title = runtimeState.game_title || runtimeState.title
  if (runtimeState.mode !== 'in_game' || !gameId || !title) {
    return { game: null, reason: 'No current LaunchBox game is active. Select a game first.' }
  }

  const updatedAt = Date.parse(runtimeState.last_updated || '')
  if (Number.isFinite(updatedAt) && Date.now() - updatedAt > RUNTIME_GAME_BINDING_MAX_AGE_MS) {
    return { game: null, reason: 'Current LaunchBox game state is stale. Select the game before remembering this design.' }
  }

  return {
    game: {
      id: String(gameId),
      title: String(title),
      platform: runtimeState.platform || runtimeState.system_id || 'Unknown',
      rom_name: runtimeState.rom_name || runtimeState.game_rom || null,
    },
    reason: null,
  }
}

const TOP_PANEL_LOGICAL_IDS = new Set(['mouse.left', 'mouse.right', 'aux.1', 'aux.2'])

const buildButtons = (colors, playerCount) => {
  const buttons = {}
  Object.entries(colors || {}).forEach(([key, value]) => {
    const normalizedKey = key.toLowerCase()
    if (TOP_PANEL_LOGICAL_IDS.has(normalizedKey) && typeof value === 'string' && value) {
      buttons[normalizedKey] = { color: value }
      return
    }
    const match = /^p(\d+)\./i.exec(key)
    if (!match || typeof value !== 'string' || !value) return
    if (playerCount <= 2 && Number(match[1]) > 2) return
    buttons[key] = { color: value }
  })
  return buttons
}

const colorsFromButtons = (buttons = {}) => {
  const colors = {}
  Object.entries(buttons).forEach(([key, value]) => {
    const color = typeof value === 'string' ? value : value?.color
    if (color) colors[key] = color
  })
  return colors
}

const playerCountFromButtons = (buttons = {}) => (
  Object.keys(buttons).some((key) => /^p[34]\./i.test(key)) ? 4 : 2
)

const profileFileStem = (profile = {}) => {
  if (typeof profile?.filename === 'string' && profile.filename.trim()) {
    return profile.filename.replace(/\.json$/i, '')
  }
  if (typeof profile?.profile_name === 'string' && profile.profile_name.trim()) {
    return profile.profile_name.trim()
  }
  return ''
}

const timeLabel = (value) => {
  if (!value) return 'Unknown'
  const stamp = typeof value === 'number' ? value : Date.parse(value)
  if (Number.isFinite(stamp)) {
    const date = new Date(stamp)
    if (!Number.isNaN(date.getTime())) return date.toLocaleTimeString()
  }
  return String(value)
}

const formatTimestampValue = timeLabel

const deviceName = (device = {}) => (
  device.device_id || device.id || device.name || device.board_name || 'unknown-device'
)

const deviceChannels = (device = {}) => {
  if (typeof device.channel_count === 'number') return device.channel_count
  if (typeof device.channels === 'number') return device.channels
  if (Array.isArray(device.channels)) return device.channels.length
  if (typeof device.total_channels === 'number') return device.total_channels
  return null
}

const describeHardware = (connection, production = {}) => {
  const connectedCount = connection.connectedDevices.length
  const discoveredCount = connection.registryDevices.length
  const registry = connection.runtimeStatus?.registry || {}
  const logicalDeviceCount = registry.logical_device_count ?? connectedCount
  const channelsPerLogicalDevice = registry.channels_per_logical_device ?? connection.connectedDevices[0]?.channels ?? null
  const logicalChannelCapacity = registry.logical_channel_capacity ?? null
  const physicalBoardCount = registry.physical_board_count ?? null
  const shimStatus = registry.shim_status || 'unknown'
  const commercialStatus = connection.commercialStatus || connection.runtimeStatus?.commercial_ledblinky || connection.hardwareStatus?.commercial_ledblinky || {}
  const commercialReady = Boolean(
    connection.commercialPhysicalReady ||
    ((commercialStatus.available || commercialStatus.process_running || commercialStatus.is_running) && physicalBoardCount > 0)
  )
  const commercialRunning = Boolean(connection.commercialProcessRunning || commercialStatus.process_running || commercialStatus.is_running)
  const exportReady = Boolean(
    production.exportStatus?.ready ||
    production.applianceReadiness?.ledblinky_export?.status?.ready ||
    production.applianceReadiness?.ledblinky_export?.validation?.valid
  )
  const lastError =
    connection.hardwareStatus?.backend_error ||
    connection.engineDiagnostics?.last_error ||
    null

  if (lastError) {
    return {
      label: 'Service Error',
      color: '#ef4444',
      detail: typeof lastError === 'string' ? lastError : 'The LED service reported an error.'
    }
  }

  if (production.productionOperational || commercialReady) {
    const boardCount = production.applianceReadiness?.ledwiz?.board_count ?? 'known'
    const activeGame = commercialStatus.current_game ? ` Current game lighting: ${commercialStatus.current_game}.` : ''
    const lastCommand = commercialStatus.last_command ? ` Last LEDBlinky command: ${commercialStatus.last_command}.` : ''
    return {
      label: commercialStatus.game_lighting_active ? 'LEDBlinky Active' : 'LEDBlinky Live',
      color: '#22c55e',
      detail: `Commercial LEDBlinky is ${commercialRunning ? 'running' : 'available'} with ${boardCount} detected LED-Wiz board${boardCount === 1 ? '' : 's'}${exportReady ? ' and a valid LEDBlinkyInputMap.xml' : ''}. Arcade Assistant direct HID output may still report simulation, but normal game lighting is using commercial LEDBlinky.${activeGame}${lastCommand} Physical roll-call remains the final output proof.`
    }
  }

  if (physicalBoardCount > 0 && logicalDeviceCount <= 0 && connection.simulationMode) {
    return {
      label: 'LED-Wiz Detected',
      color: '#f59e0b',
      detail: `Windows sees ${physicalBoardCount} LED-Wiz board${physicalBoardCount === 1 ? '' : 's'}, but Arcade Assistant direct output is still in simulation. Physical output proof remains pending downstairs.`
    }
  }

  if (logicalDeviceCount > 0) {
    return {
      label: 'Output Address Ready',
      color: '#22c55e',
      detail: `${logicalDeviceCount} logical LED-Wiz address${logicalDeviceCount === 1 ? '' : 'es'}${channelsPerLogicalDevice ? ` at ${channelsPerLogicalDevice} channels each` : ''}${logicalChannelCapacity ? ` (${logicalChannelCapacity} logical channel capacity)` : ''}. Physical board count: ${physicalBoardCount ?? 'unknown'}. Shim pipe: ${shimStatus}. Physical roll-call is still required before cloning.`
    }
  }

  if (connection.simulationMode) {
    return {
      label: 'Simulation',
      color: '#f59e0b',
      detail: connection.registryMessage || 'No logical LED output is active. Preview and tests stay honest unless Device Doctor reports a physical board.'
    }
  }

  if (discoveredCount > 0) {
    return {
      label: 'Discovered',
      color: '#38bdf8',
      detail: `${discoveredCount} device${discoveredCount === 1 ? '' : 's'} discovered, but none are reporting as active LED boards yet.`
    }
  }

  if (connection.connectionStatus === 'connected') {
    return {
      label: 'Gateway Only',
      color: '#94a3b8',
      detail: 'The gateway is connected, but the backend has not reported a usable LED board.'
    }
  }

  if (connection.connectionStatus === 'connecting') {
    return {
      label: 'Connecting',
      color: '#38bdf8',
      detail: 'Connecting to the LED gateway and refreshing cabinet status.'
    }
  }

  return {
    label: 'Offline',
    color: '#94a3b8',
    detail: 'The LED gateway is disconnected. Refresh to pull the latest backend state.'
  }
}

const summarizePreview = (preview) => ({
  targetFile: preview?.target_file || 'Unknown',
  totalChannels: typeof preview?.total_channels === 'number' ? preview.total_channels : 0,
  hasChanges: Boolean(preview?.has_changes),
  missingButtons: Array.isArray(preview?.missing_buttons) ? preview.missing_buttons : [],
  diff: preview?.diff || 'No diff available.'
})

// ═══════════════════════════════════════════════════════════════════════
//  Tab configuration
// ═══════════════════════════════════════════════════════════════════════

// Clone-prep needs the full Blinky surface visible, but runtime truth still
// comes from the backend connection state so simulation cannot be hidden.
const BLINKY_ADVANCED_TABS_ENABLED = import.meta.env.VITE_BLINKY_ADVANCED_TABS !== '0'
const BLINKY_HARDWARE_VALIDATION_ENABLED = true

const TABS = [
  { id: 'natural-fit', label: 'Natural Fit' },
  { id: 'profiles',    label: '🎮 Game Profiles' },
  { id: 'realtime',    label: '⚡ Real-time' },
  { id: 'hardware',    label: '🔧 Hardware' },
  { id: 'layout',      label: '📐 LED Layout' },
  { id: 'calibration', label: '🎯 Calibration' },
  { id: 'design',      label: '🖌️ Design' },
]

// ═══════════════════════════════════════════════════════════════════════
//  WiringWizard bridge component for the V1 output-first calibration flow.
// ═══════════════════════════════════════════════════════════════════════

function WiringWizardBridge({ wizardState, numPlayers, onMapButton, onComplete, onCancel }) {
  if (!wizardState?.isActive) {
    return (
      <div style={{ padding: '20px', background: '#0f0f0f', borderRadius: '12px', border: '1px solid #7c3aed' }}>
        <div style={{ fontSize: '16px', fontWeight: '700', color: '#9333ea', marginBottom: '12px', display: 'flex', alignItems: 'center', gap: '8px' }}>
          <span>🎯</span><span>Wiring Wizard</span>
        </div>
        <p style={{ color: '#9ca3af', fontSize: '13px', margin: 0, lineHeight: 1.6 }}>
          Start calibration from the controls above to begin the guided LED orientation wizard.
          The wizard blinks each LED output in sequence. Click the matching control on the GUI panel map to record it.
          For an RGB button, click that same GUI control three times as its red, green, and blue channels flash.
          When the trackball lights, click the Trackball target three times in the same RGB order.
        </p>
      </div>
    )
  }

  return (
    <div style={{ padding: '20px', background: '#0f0f0f', borderRadius: '12px', border: '1px solid rgba(234, 179, 8, 0.3)' }}>
      <div style={{ fontSize: '16px', fontWeight: '700', color: '#fde047', marginBottom: '16px', display: 'flex', alignItems: 'center', gap: '8px' }}>
        <span>🎯</span><span>Wiring Wizard Active</span>
      </div>
      <div style={{ color: '#d1d5db', fontSize: '14px', marginBottom: '12px' }}>
        Board {wizardState.currentBoardIndex || '?'} port {wizardState.currentLocalPort || '?'} is flashing.
        Click its matching control on the GUI panel map.
      </div>
      <div style={{ color: '#9ca3af', fontSize: '12px', marginBottom: '10px' }}>
        GUI selection mode is active. Controller input is intentionally kept separate from LED calibration.
        RGB buttons are recorded in red, green, then blue order by clicking the same GUI control three times.
      </div>
      <div style={{ color: '#fbbf24', fontSize: '12px', marginBottom: '12px', fontWeight: 600 }}>
        No light? This output will auto-skip in {wizardState.autoSkipSeconds ?? 15} seconds.
      </div>
      {wizardState.inputSourceWarning && (
        <div style={{ marginBottom: '12px', color: '#fca5a5', fontSize: '12px' }}>
          {wizardState.inputSourceWarning}
        </div>
      )}
      {wizardState.lastDetectedInput?.control_key && (
        <div style={{ color: '#86efac', fontSize: '12px', marginBottom: '12px' }}>
          Last detected cabinet input: {wizardState.lastDetectedInput.control_key}
        </div>
      )}
      <div style={{ height: '6px', background: '#1f2937', borderRadius: '3px', overflow: 'hidden', marginBottom: '12px' }}>
        <div style={{
          width: `${wizardState.progressPercent || 0}%`,
          height: '100%',
          background: 'linear-gradient(90deg, #eab308, #f59e0b)',
          borderRadius: '3px',
          transition: 'width 0.3s'
        }} />
      </div>
      <div style={{ color: '#9ca3af', fontSize: '12px', marginBottom: '16px' }}>
        {wizardState.mappedCount || 0} mapped · {wizardState.skippedCount || 0} skipped
      </div>
      <div style={{ display: 'flex', gap: '8px' }}>
        <button className="led-panel__preset-btn" onClick={() => onMapButton?.('skip')}>Skip Port</button>
        <button className="led-panel__preset-btn" onClick={onCancel}>Cancel</button>
        {(wizardState.mappedCount || 0) > 0 && (
          <button className="led-panel__preset-btn led-panel__preset-btn--active" onClick={onComplete}>Finish & Save</button>
        )}
      </div>
    </div>
  )
}

// ═══════════════════════════════════════════════════════════════════════
//  Main LED Blinky Panel Orchestrator
// ═══════════════════════════════════════════════════════════════════════

export default function LEDBlinkyPanel() {
  const location = useLocation()
  const expectsDeweyHandoff = useMemo(() => {
    const params = new URLSearchParams(location.search)
    return params.has('handoff') || params.has('context')
  }, [location.search])

  // ─── Core State (kept from stability pass) ──────────────────────────
  // WHY(LED-2P-1): this cabinet line is 2-player by default (see the shipped
  // configs/ledblinky/led_channels.json template). Waking up on the 4-player
  // grid put phantom P3/P4 buttons in front of the operator (Greg,
  // 2026-07-20). The wired channel map upgrades this to 4 when it loads, and
  // the Layout dropdown remains a manual override.
  const [playerCount, setPlayerCount] = useState(2)
  const [brightness, setBrightness] = useState(75)
  const [testEffect, setTestEffect] = useState('rainbow')
  const [activeProfileId, setActiveProfileId] = useState('bobby')
  const [storedProfiles, setStoredProfiles] = useState([])
  const [selectedStoredProfile, setSelectedStoredProfile] = useState('')
  const [profileName, setProfileName] = useState('operator-layout')
  const [profilePreview, setProfilePreview] = useState(null)
  const [previewSignature, setPreviewSignature] = useState(null)
  const [backupPath, setBackupPath] = useState(null)
  const [panelMessage, setPanelMessage] = useState(null)
  const [isLoadingProfiles, setIsLoadingProfiles] = useState(false)
  const [isPreviewing, setIsPreviewing] = useState(false)
  const [isApplying, setIsApplying] = useState(false)
  const [isRunningEffect, setIsRunningEffect] = useState(false)
  const [isApplyingSolidColor, setIsApplyingSolidColor] = useState(false)
  const [isStoppingEffects, setIsStoppingEffects] = useState(false)
  const [isRememberingGameDesign, setIsRememberingGameDesign] = useState(false)
  const [rememberGamePreview, setRememberGamePreview] = useState(null)
  const [isTesting, setIsTesting] = useState(false)
  const lastSpokenPort = useRef(0)

  // ─── Tab State ──────────────────────────────────────────────────────
  const [activeTab, setActiveTab] = useState(
    BLINKY_ADVANCED_TABS_ENABLED ? 'profiles' : (BLINKY_HARDWARE_VALIDATION_ENABLED ? 'hardware' : null)
  )

  // ─── Chat Drawer State ──────────────────────────────────────────────
  const [chatOpen, setChatOpen] = useState(false)
  const [blinkyVoiceWarningMessage, setBlinkyVoiceWarningMessage] = useState('')
  const [handoffMessages, setHandoffMessages] = useState([])
  const [handoffResolved, setHandoffResolved] = useState(!expectsDeweyHandoff)
  const blinkySendRef = useRef(null)

  useEffect(() => {
    if (!expectsDeweyHandoff) {
      setHandoffMessages([])
      setHandoffResolved(true)
      return undefined
    }

    const controller = new AbortController()
    setHandoffResolved(false)
    getDeweyHandoff('led-blinky', { signal: controller.signal })
      .then((payload) => {
        const record = payload?.handoff
        const summary = typeof record?.summary === 'string' ? record.summary : ''
        if (!record || !summary.trim()) {
          throw new Error('Dewey handoff did not contain a non-empty summary.')
        }
        const structuredContext = record.handoff ?? {
          target: record.target ?? 'led-blinky',
          topic: record.topic ?? null,
          active_subject: record.active_subject ?? null,
          timestamp: record.timestamp ?? null
        }
        setHandoffMessages([{
          id: `blinky-dewey-handoff-${record.timestamp || 'latest'}`,
          role: 'system',
          content: `Dewey handoff\nSummary: ${summary}\nStructured context:\n${JSON.stringify(structuredContext, null, 2)}`,
          timestamp: record.timestamp || new Date().toISOString()
        }])
        setChatOpen(true)
      })
      .catch((error) => {
        if (controller.signal.aborted) return
        setHandoffMessages([{
          id: 'blinky-dewey-handoff-error',
          role: 'system',
          content: `Dewey handoff could not be loaded: ${error?.message || 'unknown error'}`,
          timestamp: new Date().toISOString()
        }])
        setChatOpen(true)
      })
      .finally(() => {
        if (!controller.signal.aborted) setHandoffResolved(true)
      })

    return () => controller.abort()
  }, [expectsDeweyHandoff])

  // ─── Bridge State: HardwareTab ──────────────────────────────────────
  const [channelTestDevice, setChannelTestDevice] = useState('')
  const [channelTestChannel, setChannelTestChannel] = useState('')
  const [isTestingChannel, setIsTestingChannel] = useState(false)
  const [channelTestResult, setChannelTestResult] = useState(null)
  const [isRunningRollCall, setIsRunningRollCall] = useState(false)
  const [rollCallResult, setRollCallResult] = useState(null)
  const [deviceDoctorStatus, setDeviceDoctorStatus] = useState(null)
  const [deviceDoctorRepairResult, setDeviceDoctorRepairResult] = useState(null)
  const [isLoadingDeviceDoctor, setIsLoadingDeviceDoctor] = useState(false)
  const [isRepairingDeviceDoctor, setIsRepairingDeviceDoctor] = useState(false)
  const [applianceReadiness, setApplianceReadiness] = useState(null)
  const [exportStatus, setExportStatus] = useState(null)

  // ─── Bridge State: RealtimeControlTab ───────────────────────────────
  const [demoLastError, setDemoLastError] = useState(null)
  const [demoTestDuration, setDemoTestDuration] = useState(1500)
  const [isTestingAllLEDs, setIsTestingAllLEDs] = useState(false)
  const [demoFlashPlayer, setDemoFlashPlayer] = useState(1)
  const [demoFlashButton, setDemoFlashButton] = useState(1)
  const [demoFlashColor, setDemoFlashColor] = useState('#ff0000')
  const [isFlashingDemo, setIsFlashingDemo] = useState(false)
  const [mappingForm, setMappingForm] = useState({})

  // ─── Bridge State: LEDLayoutTab ─────────────────────────────────────
  const [channelState, setChannelState] = useState({ channels: {}, target_file: '', total_channels: 0, unmapped: 0, unknown: 0 })

  // WHY(LED-2P-1): the wired channel map is cabinet truth for player count —
  // follow it whenever it loads (layout/calibration tabs populate it).
  const cabinetPlayerCount = useMemo(() => {
    const keys = Object.keys(channelState.channels || {})
    if (!keys.length) return null
    return keys.some((key) => /^p[34]\./i.test(key)) ? 4 : 2
  }, [channelState.channels])

  useEffect(() => {
    if (cabinetPlayerCount) setPlayerCount(cabinetPlayerCount)
  }, [cabinetPlayerCount])
  const [isLoadingChannels, setIsLoadingChannels] = useState(false)
  const [channelSelection, setChannelSelection] = useState({ logicalButton: '', deviceId: '', channel: '' })
  const [channelPreview, setChannelPreview] = useState(null)
  const [isChannelPreviewing, setIsChannelPreviewing] = useState(false)
  const [isChannelApplying, setIsChannelApplying] = useState(false)
  const [isDeletingChannel, setIsDeletingChannel] = useState(false)
  const [isLaunchingInputMap, setIsLaunchingInputMap] = useState(false)
  const [isLaunchingControlsEditor, setIsLaunchingControlsEditor] = useState(false)

  // ─── Bridge State: GameProfilesTab profile library ──────────────────
  const [profileSearchTerm, setProfileSearchTerm] = useState('')

  // ─── Toast ──────────────────────────────────────────────────────────
  const showToast = useCallback((message, type = 'success') => {
    setPanelMessage({ message, type })
    console.log(`Toast [${type}]: ${message}`)
  }, [])

  // ─── Hooks (stability layer — unchanged) ────────────────────────────
  const handleBlinkyVoiceTranscript = useCallback((text) => {
    const transcript = String(text || '').trim()
    if (!transcript) return

    setBlinkyVoiceWarningMessage('')
    setChatOpen(true)
    if (typeof blinkySendRef.current === 'function') {
      blinkySendRef.current(transcript, { turnMode: 'voice' })
      return
    }

    const warning = 'Blinky chat bridge was not ready for transcript delivery.'
    console.warn('[Blinky] Voice transcript bridge failed:', warning)
    setBlinkyVoiceWarningMessage(warning)
  }, [])

  const handleBlinkyVoiceError = useCallback((message) => {
    const warning = String(message || 'Blinky voice transcription failed.').trim()
    console.warn('[Blinky] Voice transcription failed:', warning)
    setBlinkyVoiceWarningMessage(warning)
    showToast(warning, 'error')
  }, [showToast])

  const handleBlinkyVoiceNoAudio = useCallback(() => {
    const warning = 'Blinky did not hear speech. Try again closer to the mic.'
    console.warn('[Blinky] Voice transcription returned no audio.')
    setBlinkyVoiceWarningMessage(warning)
    showToast(warning, 'error')
  }, [showToast])

  const {
    isRecording: blinkyVoiceRecording,
    wsConnected: blinkyVoiceWsConnected,
    transcript: blinkyVoiceTranscript,
    lastTranscript: blinkyLastVoiceTranscript,
    warning: blinkyVoiceHookWarning,
    startRecording: startBlinkyVoiceListening,
    stopRecording: stopBlinkyVoiceListening,
    toggleMic: toggleBlinkyVoiceMic
  } = useGemSpeech({
    panelName: 'blinky',
    autoStopEnabled: true,
    silenceDurationMs: 1200,
    minSpeechMs: 350,
    maxRecordingMs: 28000,
    onRecordingStart: () => setBlinkyVoiceWarningMessage(''),
    onTranscript: handleBlinkyVoiceTranscript,
    onError: handleBlinkyVoiceError,
    onNoAudio: handleBlinkyVoiceNoAudio
  })

  const blinkyMicHandlers = useMemo(() => {
    const handlers = {
      isListening: blinkyVoiceRecording,
      isRecording: blinkyVoiceRecording,
      wsConnected: blinkyVoiceWsConnected,
      startListening: startBlinkyVoiceListening,
      stopListening: stopBlinkyVoiceListening,
      startRecording: startBlinkyVoiceListening,
      stopRecording: stopBlinkyVoiceListening,
      toggleMic: toggleBlinkyVoiceMic,
      onToggle: toggleBlinkyVoiceMic,
      stopSpeaking: stopBlinkySpeaking,
      transcript: blinkyVoiceTranscript,
      lastTranscript: blinkyLastVoiceTranscript,
      warning: blinkyVoiceHookWarning || blinkyVoiceWarningMessage
    }
    return {
      ...handlers,
      phase: deriveMicHandlersPhase(handlers)
    }
  }, [
    blinkyLastVoiceTranscript,
    blinkyVoiceHookWarning,
    blinkyVoiceRecording,
    blinkyVoiceTranscript,
    blinkyVoiceWarningMessage,
    blinkyVoiceWsConnected,
    startBlinkyVoiceListening,
    stopBlinkyVoiceListening,
    toggleBlinkyVoiceMic
  ])

  const panel = useLEDPanelState({ showToast })
  const connection = useLEDConnection({ showToast })
  const activeUserProfile = useMemo(() => getLEDUserProfile(activeProfileId), [activeProfileId])
  const advancedActiveTab = BLINKY_ADVANCED_TABS_ENABLED ? activeTab : null
  const gameBindings = useLEDGameBindings({
    showToast,
    activeProfile: activeUserProfile,
    activeMode: advancedActiveTab === 'profiles' ? 'profiles' : null,
    enabled: BLINKY_ADVANCED_TABS_ENABLED
  })

  useEffect(() => {
    setRememberGamePreview(null)
  }, [activeProfileId, gameBindings.selectedGame?.id])

  // ─── Derived Colors & Buttons ───────────────────────────────────────
  const editorColors = useMemo(() => {
    if (!panel.design.hasChanges) return panel.resolvedColors
    return { ...panel.IDLE_COLORS, ...panel.design.customColors }
  }, [panel.IDLE_COLORS, panel.design.customColors, panel.design.hasChanges, panel.resolvedColors])

  const currentButtons = useMemo(
    () => buildButtons(editorColors, playerCount),
    [editorColors, playerCount]
  )
  const solidColorOptions = useMemo(
    () => HARDWARE_SOLID_COLOR_OPTIONS,
    []
  )

  // ─── Derived Status ─────────────────────────────────────────────────
  const productionOperational = Boolean(
    applianceReadiness?.production_operational
    || (
      applianceReadiness?.software_ready
      && applianceReadiness?.ledwiz?.detected
      && applianceReadiness?.commercial_process?.running
      && (exportStatus?.ready || applianceReadiness?.ledblinky_export?.status?.ready)
    )
  )
  const commercialOperational = Boolean(
    connection.commercialPhysicalReady
    && (
      connection.commercialProcessRunning
      || connection.commercialLightingActive
      || exportStatus?.ready
      || applianceReadiness?.ledblinky_export?.status?.ready
    )
  )

  const currentStatus = productionOperational || commercialOperational
    ? 'commercial'
    : connection.connectionStatus === 'connected'
      ? 'connected'
    : connection.hardwareStatus?.backend_error
      ? 'error'
      : connection.simulationMode
        ? 'simulated'
        : connection.connectionStatus || 'disconnected'

  const badge = panel.getStatusBadge(currentStatus)
  const hardwareSummary = useMemo(() => describeHardware(connection, {
    applianceReadiness,
    productionOperational,
    exportStatus,
  }), [applianceReadiness, connection, exportStatus, productionOperational])
  const currentProfileSummary = useMemo(() => summarizePreview(profilePreview), [profilePreview])

  const blinkyContextAssembler = useCallback(() => assembleBlinkyContext({
    activeTab,
    playerCount,
    brightness,
    testEffect,
    currentStatus,
    connectionStatus: connection.connectionStatus,
    simulationMode: connection.simulationMode,
    wsConnectionCount: connection.wsConnectionCount,
    queueDepth: connection.queueDepth,
    pendingCommands: connection.pendingCommands,
    activePatternName: connection.activePatternName,
    registryMessage: connection.registryMessage,
    connectedDevices: connection.connectedDevices,
    registryDevices: connection.registryDevices,
    engineHealth: connection.engineHealth,
    engineEvents: connection.engineEvents,
    deviceDoctorStatus,
    applianceReadiness,
    exportStatus,
    channelState,
    profileName,
    selectedStoredProfile,
    selectedGame: gameBindings.selectedGame,
    selectedGameProfileName: gameBindings.selectedGameProfileName,
    activeUserProfile,
    currentProfileSummary,
    panelMessage,
  }), [
    activeTab,
    playerCount,
    brightness,
    testEffect,
    currentStatus,
    connection.connectionStatus,
    connection.simulationMode,
    connection.wsConnectionCount,
    connection.queueDepth,
    connection.pendingCommands,
    connection.activePatternName,
    connection.registryMessage,
    connection.connectedDevices,
    connection.registryDevices,
    connection.engineHealth,
    connection.engineEvents,
    deviceDoctorStatus,
    applianceReadiness,
    exportStatus,
    channelState,
    profileName,
    selectedStoredProfile,
    gameBindings.selectedGame,
    gameBindings.selectedGameProfileName,
    activeUserProfile,
    currentProfileSummary,
    panelMessage,
  ])

  const visibleProfiles = useMemo(
    () => storedProfiles.map((profile) => {
      const value = profileFileStem(profile)
      const scope = profile.scope || 'profile'
      const mappingCount = Array.isArray(profile.mapping_keys) ? profile.mapping_keys.length : 0
      const labelName = profile.profile_name || value
      return {
        value,
        label: `${labelName} (${scope}${mappingCount ? `, ${mappingCount} buttons` : ''})`
      }
    }).filter((profile) => profile.value),
    [storedProfiles]
  )

  // ─── Derived: Profile Library (GameProfilesTab) ─────────────────────
  const filteredProfiles = useMemo(() => {
    if (!profileSearchTerm.trim()) return storedProfiles
    const term = profileSearchTerm.toLowerCase()
    return storedProfiles.filter(p =>
      (p.profile_name || p.filename || '').toLowerCase().includes(term)
    )
  }, [storedProfiles, profileSearchTerm])

  const selectedProfileMeta = useMemo(() =>
    storedProfiles.find(p => profileFileStem(p) === selectedStoredProfile) || null,
    [storedProfiles, selectedStoredProfile]
  )

  const selectedProfileDisplayName = selectedProfileMeta?.profile_name || selectedStoredProfile || ''
  const libraryPreviewReady = Boolean(profilePreview)
  const canApplyLibraryProfile = Boolean(selectedStoredProfile && profilePreview)

  // ─── Derived: Channel Entries (LEDLayoutTab) ────────────────────────
  const channelEntries = useMemo(() =>
    Object.entries(channelState.channels || {}).map(([key, value]) => ({
      logicalButton: key,
      ...(typeof value === 'object' ? value : { device_id: '', channel: '' })
    })),
    [channelState]
  )

  const channelOptions = useMemo(() => {
    const options = []
    for (let p = 1; p <= 4; p++) {
      const btnCount = p <= 2 ? 8 : 4
      for (let i = 1; i <= btnCount; i++) options.push(`p${p}.button${i}`)
      options.push(`p${p}.start`, `p${p}.coin`)
    }
    return options
  }, [])

  // ─── Derived: Wizard Bridge State (CalibrationTab) ──────────────────
  const wizardBridgeState = useMemo(() => ({
    isActive: panel.mode === 'calibration',
    currentPort: panel.wizard.currentPort,
    totalPorts: panel.wizard.totalPorts,
    currentDeviceId: panel.wizard.currentDeviceId,
    currentLocalPort: panel.wizard.currentLocalPort,
    currentBoardIndex: panel.wizard.currentBoardIndex,
    boardCount: panel.wizard.boardCount,
    mappedCount: panel.wizard.mappedCount,
    skippedCount: panel.wizard.skippedCount,
    progressPercent: panel.wizard.progressPercent,
    autoSkipSeconds: panel.wizard.autoSkipSeconds,
    isLoading: panel.wizard.isLoading,
    inputListenerActive: panel.wizard.inputListenerActive,
    inputListenerMessage: panel.wizard.inputListenerMessage,
    inputSourceWarning: panel.wizard.inputSourceWarning,
    lastDetectedInput: panel.wizard.lastDetectedInput,
  }), [panel.mode, panel.wizard])

  // ═════════════════════════════════════════════════════════════════════
  //  Core Handlers (kept from stability pass)
  // ═════════════════════════════════════════════════════════════════════

  const loadProfiles = useCallback(async () => {
    setIsLoadingProfiles(true)
    try {
      const response = await listLEDProfiles()
      const profiles = Array.isArray(response?.profiles) ? response.profiles : []
      setStoredProfiles(profiles)
      setSelectedStoredProfile((current) => current || profileFileStem(profiles[0]) || '')
    } catch (err) {
      showToast(err?.error || err?.detail || err?.message || 'Failed to load stored LED profiles', 'error')
    } finally {
      setIsLoadingProfiles(false)
    }
  }, [showToast])

  const handleVisibleCalibrationAction = useCallback(async () => {
    if (panel.mode === 'calibration') {
      await panel.toggleCalibration()
      return
    }
    setActiveTab('calibration')
    await panel.toggleCalibration()
  }, [panel])

  const launchNativeInputMapTool = useCallback(async () => {
    setIsLaunchingInputMap(true)
    showToast('Opening native LEDBlinky calibration tool...', 'info')
    try {
      await launchLEDBlinkyInputMap()
      showToast('Native LEDBlinky calibration tool launched.', 'success')
    } catch (err) {
      showToast(
        err?.error || err?.detail || err?.message || 'Failed to launch native LEDBlinky calibration tool',
        'error'
      )
    } finally {
      setIsLaunchingInputMap(false)
    }
  }, [showToast])

  const launchNativeControlsEditor = useCallback(async () => {
    setIsLaunchingControlsEditor(true)
    showToast('Opening native per-game LEDBlinky Controls Editor...', 'info')
    try {
      const result = await launchLEDBlinkyControlsEditor()
      showToast(result?.message || 'Native per-game Controls Editor launched.', 'success')
    } catch (err) {
      showToast(err?.detail || err?.error || err?.message || 'Failed to launch LEDBlinky Controls Editor', 'error')
    } finally {
      setIsLaunchingControlsEditor(false)
    }
  }, [showToast])

  const loadStoredProfile = useCallback(async () => {
    if (!selectedStoredProfile) {
      showToast('Select a stored profile first', 'error')
      return
    }
    try {
      const response = await getLEDProfile(selectedStoredProfile)
      const buttons = extractButtonsFromPayload(response?.mapping || {})
      const colors = colorsFromButtons(buttons)
      if (Object.keys(colors).length === 0) {
        showToast('Stored profile has no LED colors', 'error')
        return
      }
      panel.design.replaceCustomColors(colors, response?.profile_name || selectedStoredProfile)
      if (panel.mode !== 'design') {
        panel.toggleDesign()
      }
      setProfileName(response?.profile_name || selectedStoredProfile)
      setPlayerCount(playerCountFromButtons(buttons))
      setProfilePreview(null)
      setPreviewSignature(null)
      setBackupPath(null)
    } catch (err) {
      showToast(err?.error || err?.detail || err?.message || 'Failed to load LED profile', 'error')
    }
  }, [panel.design, panel.mode, panel.toggleDesign, selectedStoredProfile, showToast])

  const buildPayload = useCallback(() => {
    if (Object.keys(currentButtons).length === 0) {
      throw new Error('No LED colors are available to preview.')
    }
    return {
      profile_name: (profileName || '').trim() || 'operator-layout',
      scope: 'profile',
      metadata: { source: 'led-blinky-panel', layout_players: playerCount },
      buttons: currentButtons
    }
  }, [currentButtons, playerCount, profileName])

  const previewCurrent = useCallback(async () => {
    let payload
    try {
      payload = buildPayload()
    } catch (err) {
      showToast(err.message, 'error')
      return
    }
    setIsPreviewing(true)
    try {
      const preview = await previewLEDProfile(payload)
      setProfilePreview(preview)
      setPreviewSignature(JSON.stringify(payload))
      setBackupPath(null)
      showToast('LED profile preview ready', 'success')
    } catch (err) {
      showToast(err?.error || err?.detail || err?.message || 'Failed to preview LED profile', 'error')
    } finally {
      setIsPreviewing(false)
    }
  }, [buildPayload, showToast])

  const applyCurrent = useCallback(async () => {
    let payload
    try {
      payload = buildPayload()
    } catch (err) {
      showToast(err.message, 'error')
      return
    }
    const signature = JSON.stringify(payload)
    if (previewSignature !== signature) {
      showToast('Preview the current layout before applying it', 'error')
      return
    }
    setIsApplying(true)
    try {
      const result = await applyLEDProfile({ ...payload, dry_run: false })
      setProfilePreview(result.preview)
      setBackupPath(result.backup_path || null)
      setPreviewSignature(signature)
      await loadProfiles()
      showToast(
        result.status === 'applied'
          ? 'LED profile applied with backup'
          : 'No LED profile changes detected',
        'success'
      )
    } catch (err) {
      showToast(err?.error || err?.detail || err?.message || 'Failed to apply LED profile', 'error')
    } finally {
      setIsApplying(false)
    }
  }, [buildPayload, loadProfiles, previewSignature, showToast])

  const resolveDesignTargetGame = useCallback(async () => {
    if (gameBindings.selectedGame?.id) {
      return {
        id: gameBindings.selectedGame.id,
        title: gameBindings.selectedGame.title || 'Unknown',
        platform: gameBindings.selectedGame.platform || 'Unknown',
        rom_name: gameBindings.selectedGame.rom_name || gameBindings.selectedGame.rom || null,
      }
    }

    const runtimeState = await getRuntimeState()
    const { game, reason } = runtimeStateToGame(runtimeState)
    if (!game) {
      throw new Error(reason || 'No game target is available for this LED design.')
    }
    return game
  }, [gameBindings.selectedGame])

  const buildRememberGameDesignRequest = useCallback((targetGame, { dryRun = false } = {}) => {
    if (Object.keys(currentButtons).length === 0) {
      throw new Error('No LED colors are available to remember for a game.')
    }
    const resolvedProfileName = buildGameDesignProfileName(targetGame, profileName, activeUserProfile.id)
    return {
      gameId: targetGame.id,
      profile: {
        profile_name: resolvedProfileName,
        scope: 'game',
        game: targetGame.title,
        dry_run: dryRun,
        metadata: {
          source: 'led-blinky-designer',
          layout_players: playerCount,
          target_game_id: targetGame.id,
          target_game_title: targetGame.title,
          target_platform: targetGame.platform || 'Unknown',
          target_rom: targetGame.rom_name || null,
        },
        buttons: currentButtons,
      },
      userProfileId: activeUserProfile.id,
      userProfileName: activeUserProfile.name,
    }
  }, [activeUserProfile, currentButtons, playerCount, profileName])

  const rememberCurrentDesignForGame = useCallback(async ({ dryRun = !rememberGamePreview, options = {}, quiet = false, throwOnError = false } = {}) => {
    setIsRememberingGameDesign(true)
    try {
      const targetGame = await resolveDesignTargetGame()
      const request = buildRememberGameDesignRequest(targetGame, { dryRun })
      const confirming = !dryRun && rememberGamePreview?.preview_id
      const result = await rememberLEDDesignForGame(request, {
        ...options,
        userProfileId: activeUserProfile.id,
        userProfileName: activeUserProfile.name,
        previewId: confirming ? rememberGamePreview.preview_id : undefined,
        confirmed: Boolean(confirming),
      })
      setProfileName(result?.profile_name || request.profile.profile_name)
      setSelectedStoredProfile(result?.profile_name || request.profile.profile_name)
      setProfilePreview(result?.preview || null)
      setPreviewSignature(null)
      setBackupPath(result?.backups || null)
      setRememberGamePreview(dryRun ? result : null)
      if (!dryRun) {
        await Promise.all([
          loadProfiles(),
          gameBindings.loadGameBindings?.(),
        ])
        gameBindings.setSelectedGameProfileName?.(result?.profile_name || request.profile.profile_name)
      }
      if (!quiet) {
        showToast(
          result?.message || (dryRun ? `Previewed LED design for ${targetGame.title}` : `Remembered LED design for ${targetGame.title}`),
          'success'
        )
      }
      return { result, targetGame, request }
    } catch (err) {
      const missingButtons = err?.detail?.missing_buttons
      const message = Array.isArray(missingButtons) && missingButtons.length > 0
        ? `Cannot remember this design yet. Missing LED mappings: ${missingButtons.join(', ')}`
        : err?.error || err?.detail || err?.message || 'Failed to remember LED design for game'
      if (!quiet) {
        showToast(message, 'error')
      }
      if (throwOnError) {
        throw new Error(typeof message === 'string' ? message : 'Failed to remember LED design for game')
      }
      return null
    } finally {
      setIsRememberingGameDesign(false)
    }
  }, [
    activeUserProfile,
    buildRememberGameDesignRequest,
    gameBindings,
    loadProfiles,
    rememberGamePreview,
    resolveDesignTargetGame,
    showToast,
  ])

  const runSafeTest = useCallback(async () => {
    setIsTesting(true)
    try {
      const result = await testAllLEDs({ durationMs: 1500 })
      showToast(result?.message || 'LED test queued', connection.simulationMode ? 'warning' : 'success')
    } catch (err) {
      showToast(err?.error || err?.detail || err?.message || 'Failed to run LED test', 'error')
    } finally {
      setIsTesting(false)
    }
  }, [connection.simulationMode, showToast])

  const applySolidColor = useCallback(async (color, { selectEffect = true } = {}) => {
    const nextColor = normalizeHardwareSolidColor(color)
    panel.design.setSelectedColor(nextColor)
    if (selectEffect) {
      setTestEffect('solid')
    }
    setIsApplyingSolidColor(true)
    try {
      const result = await testLED({
        effect: 'solid',
        durationMs: 1500,
        color: nextColor,
      })
      if (result?.effect === 'solid' && result?.animation) {
        showToast(
          'Solid color is still using the old animation route. Restart Arcade Assistant/backend.',
          'error'
        )
        return result
      }
      showToast(
        result?.message || `Solid color applied: ${nextColor}`,
        connection.simulationMode ? 'warning' : 'success'
      )
      return result
    } catch (err) {
      showToast(err?.error || err?.detail || err?.message || 'Failed to apply solid color', 'error')
      return null
    } finally {
      setIsApplyingSolidColor(false)
    }
  }, [connection.simulationMode, panel.design, showToast])

  const runSelectedEffect = useCallback(async () => {
    if (testEffect === 'solid') {
      await applySolidColor(panel.design.selectedColor || '#00E5FF', { selectEffect: false })
      return
    }
    setIsRunningEffect(true)
    try {
      const result = await testLED({
        effect: testEffect,
        durationMs: 1500,
        color: panel.design.selectedColor || '#00E5FF',
      })
      showToast(result?.message || `Effect queued: ${testEffect}`, connection.simulationMode ? 'warning' : 'success')
    } catch (err) {
      showToast(err?.error || err?.detail || err?.message || 'Failed to run LED effect', 'error')
    } finally {
      setIsRunningEffect(false)
    }
  }, [applySolidColor, connection.simulationMode, panel.design.selectedColor, showToast, testEffect])

  const handlePaletteColorSelect = useCallback((color) => {
    if (panel.mode === 'design') {
      panel.design.setSelectedColor(normalizeHardwareSolidColor(color))
      return
    }
    if (testEffect === 'solid') {
      applySolidColor(color, { selectEffect: false })
      return
    }
    panel.design.setSelectedColor(normalizeHardwareSolidColor(color))
  }, [applySolidColor, panel.design, panel.mode, testEffect])

  const stopAllEffects = useCallback(async () => {
    setIsStoppingEffects(true)
    try {
      const result = await stopLEDEffects()
      showToast(
        result?.warning || result?.message || 'Effects stopped and all LED outputs cleared.',
        result?.warning ? 'warning' : 'success'
      )
    } catch (err) {
      showToast(err?.error || err?.detail || err?.message || 'Failed to stop LED effects', 'error')
    } finally {
      setIsStoppingEffects(false)
    }
  }, [showToast])

  // Dispatch capability_action calls from the EngineeringBaySidebar (Blinky's prompt
  // emits {capabilityId, action, payload}). Turn mode is forwarded so the backend
  // voice-write guard stays the authoritative boundary; the client only routes.
  const handleCapabilityAction = useCallback(async (action, context = {}) => {
    const capabilityId = String(action?.capabilityId || '').trim()
    const actionName = String(action?.action || 'preview').trim().toLowerCase()
    const payload = action?.payload || {}
    const mode = String(context?.mode || 'chat').trim().toLowerCase()
    const voiceConfirmed = Boolean(context?.confirmed || context?.voiceConfirmed || action?.voiceConfirmed)
    const confirmedWriteOptions = {
      turnMode: mode,
      voiceConfirmed: mode === 'voice' && voiceConfirmed,
    }

    // ── Readable lane ─────────────────────────────────────────────────
    if (capabilityId === 'led.appliance_readiness') {
      const data = await getLEDApplianceReadiness()
      setApplianceReadiness(data)
      return { role: 'system', message: data?.summary || 'LED appliance readiness fetched.' }
    }
    if (capabilityId === 'led.status') {
      const data = await getLEDStatus()
      return { role: 'system', message: `LED status: ${data?.summary || 'fetched.'}` }
    }
    if (capabilityId === 'led.devices') {
      const data = await listLEDDevices()
      const count = Array.isArray(data?.devices) ? data.devices.length : 0
      return { role: 'system', message: `${count} LED device(s) reported.` }
    }
    if (capabilityId === 'led.device_doctor') {
      const data = await getLEDDeviceDoctorStatus()
      setDeviceDoctorStatus(data)
      return { role: 'system', message: data?.summary || 'Device Doctor status fetched.' }
    }
    if (capabilityId === 'led.engine_health') {
      const data = await getLEDEngineHealth()
      return { role: 'system', message: `Engine health: ${data?.state || data?.status || 'fetched.'}` }
    }
    if (capabilityId === 'led.ownership_status') {
      const data = await getLEDOwnershipStatus()
      return { role: 'system', message: `Ownership: ${data?.owner || 'fetched.'}` }
    }
    if (capabilityId === 'led.profiles') {
      const data = await listLEDProfiles()
      const count = Array.isArray(data?.profiles) ? data.profiles.length : 0
      return { role: 'system', message: `${count} LED profile(s) on disk.` }
    }
    if (capabilityId === 'led.game_profile.read') {
      const data = await fetchAllGameProfiles()
      const bindings = data?.bindings || data?.profiles || data?.game_profiles || []
      const count = Array.isArray(bindings) ? bindings.length : Object.keys(bindings || {}).length
      return { role: 'system', message: `${count} game-to-LED profile binding(s) loaded.` }
    }
    if (capabilityId === 'led.channels.read') {
      const data = await listLEDChannelMappings()
      const count = Array.isArray(data?.channels) ? data.channels.length : Object.keys(data?.channels || {}).length
      return { role: 'system', message: `${count} channel mapping(s) loaded.` }
    }
    if (capabilityId === 'led.blinky_export.status') {
      const data = await getLEDBlinkyExportStatus()
      setExportStatus(data)
      const validation = data?.validation
      return {
        role: 'system',
        message: `LEDBlinky export: source JSON ${data?.json_exists ? 'present' : 'missing'}, XML ${data?.xml_exists ? 'present' : 'missing'}, validation ${validation?.valid ? 'valid' : 'not valid or unavailable'}.`,
      }
    }
    if (capabilityId === 'led.diagnostic_proof.history') {
      const data = await getLEDDiagnosticProofHistory({
        logicalButton: payload?.logicalButton || payload?.logical_button,
        limit: Number(payload?.limit) || 10,
      })
      const count = Array.isArray(data?.records) ? data.records.length : 0
      return { role: 'system', message: `${count} LED proof result(s) loaded.` }
    }
    if (capabilityId === 'led.technician_playbook') {
      const data = await getLEDTechnicianPlaybook()
      const count = Array.isArray(data?.faults) ? data.faults.length : 0
      return { role: 'system', message: data?.summary || `Technician playbook found ${count} fault(s).` }
    }
    if (capabilityId === 'led.platform_scheme.read') {
      const data = await getLEDPlatformSchemes(activeUserProfile.id)
      return { role: 'system', message: `${data?.count || 0} console platform lighting scheme(s) are saved for ${activeUserProfile.name}.` }
    }

    // ── Ephemeral lane (voice allowed; nothing writes to config) ─────
    if (capabilityId === 'led.test_pattern') {
      if (payload?.all) {
        const result = await testAllLEDs({ durationMs: Number(payload?.durationMs) || 1500 })
        return { role: 'system', message: result?.message || 'All-LED test queued.' }
      }
      const result = await testLED({
        effect: payload?.effect || 'pulse',
        durationMs: Number(payload?.durationMs) || 1500,
        color: payload?.color || '#00E5FF',
      })
      return { role: 'system', message: result?.message || 'LED test queued.' }
    }
    if (capabilityId === 'led.pattern_run') {
      const result = await runLEDPattern(payload?.pattern || 'rainbow', payload?.params || {})
      return { role: 'system', message: result?.message || `Pattern '${payload?.pattern || 'rainbow'}' queued.` }
    }
    if (capabilityId === 'led.brightness') {
      const level = Number(payload?.level)
      const result = await setLEDBrightness(Number.isFinite(level) ? level : 0.8)
      return { role: 'system', message: result?.message || 'Brightness updated (runtime only).' }
    }
    if (capabilityId === 'led.voice_amplitude') {
      const amp = Number(payload?.amplitude)
      const result = await runLEDPattern('voice_amplitude', { amplitude: Number.isFinite(amp) ? amp : 0.5 })
      return { role: 'system', message: result?.message || 'Voice amplitude updated (runtime only).' }
    }
    if (capabilityId === 'led.refresh') {
      const result = await refreshLEDHardware()
      return { role: 'system', message: result?.message || 'Hardware refresh requested.' }
    }
    if (capabilityId === 'led.roll_call') {
      const result = await runLEDRollCall({
        maxChannels: Number(payload?.maxChannels || payload?.max_channels) || 32,
        dwellMs: Number(payload?.dwellMs || payload?.dwell_ms) || 250,
        intensity: Number(payload?.intensity) || 48,
      })
      return { role: 'system', message: `Roll Call complete: ${result?.channels_tested || 0} output(s) tested.` }
    }
    if (capabilityId === 'led.diagnostic_proof.start') {
      const logicalButton = payload?.logicalButton || payload?.logical_button
      const result = await pulseLEDDiagnosticProof({
        logicalButton,
        durationMs: Number(payload?.durationMs || payload?.duration_ms) || 700,
        intensity: Number(payload?.intensity) || 48,
      })
      const proofPayload = {
        proofId: result?.proof_id,
        logicalButton: result?.logical_button,
        expectedLabel: result?.expected_label,
        deviceId: result?.device_id,
        channel: result?.channel,
        commandSuccess: result?.command_success,
      }
      return {
        role: 'system',
        message: result?.prompt || `Pulsing ${result?.expected_label || logicalButton}. Did it light?`,
        pendingAction: {
          type: 'blinky_capability_action',
          capabilityId: 'led.diagnostic_proof.record',
          action: 'record',
          display: `Record proof result for ${result?.expected_label || logicalButton}`,
          payload: proofPayload,
        },
      }
    }
    if (capabilityId === 'led.diagnostic_proof.record') {
      const result = await recordLEDDiagnosticProofResult({
        ...payload,
        proofId: payload?.proofId || payload?.proof_id,
        logicalButton: payload?.logicalButton || payload?.logical_button,
        expectedLabel: payload?.expectedLabel || payload?.expected_label,
        deviceId: payload?.deviceId || payload?.device_id,
        commandSuccess: payload?.commandSuccess ?? payload?.command_success,
        observedResult: payload?.observedResult || payload?.observed_result,
        observedLabel: payload?.observedLabel || payload?.observed_label,
        spokenPhrase: payload?.spokenPhrase || payload?.spoken_phrase,
      })
      return { role: 'assistant', message: result?.message || 'LED proof result recorded.' }
    }

    // ── Writable lane (preview unguarded; apply/delete forwards mode) ─
    if (capabilityId === 'led.profile.apply') {
      if (actionName === 'preview') {
        const data = await previewLEDProfile(payload?.profile || buildPayload())
        return { role: 'system', message: data?.summary || 'Profile preview ready. Review before applying.' }
      }
      if (actionName === 'apply') {
        if (mode === 'voice' && !voiceConfirmed) {
          return { role: 'system', message: 'Voice mode needs a second confirmation before saving that lighting change.' }
        }
        const data = await applyLEDProfile(payload?.profile || buildPayload(), confirmedWriteOptions)
        return { role: 'system', message: data?.message || 'LED profile applied.' }
      }
    }
    if (capabilityId === 'led.channel.apply') {
      if (actionName === 'preview') {
        const data = await previewLEDChannels(payload?.channels || payload)
        return { role: 'system', message: data?.summary || 'Channel preview ready. Review before applying.' }
      }
      if (actionName === 'apply') {
        if (mode === 'voice' && !voiceConfirmed) {
          return { role: 'system', message: 'Voice mode needs a second confirmation before saving that lighting change.' }
        }
        const data = await applyLEDChannels(payload?.channels || payload, confirmedWriteOptions)
        return { role: 'system', message: data?.message || 'Channel mapping applied.' }
      }
      if (actionName === 'delete') {
        if (mode === 'voice' && !voiceConfirmed) {
          return { role: 'system', message: 'Voice mode needs a second confirmation before deleting a channel mapping.' }
        }
        const data = await deleteLEDChannelMapping(payload?.logicalButton || payload?.button, confirmedWriteOptions)
        return { role: 'system', message: data?.message || 'Channel mapping removed.' }
      }
    }
    if (capabilityId === 'led.game_profile.apply') {
      const targetGame = gameBindings.selectedGame
      const gameId = payload?.gameId || payload?.game_id || targetGame?.id
      const selectedProfileName = payload?.profileName || payload?.profile_name || selectedStoredProfile
      if (actionName === 'preview') {
        const data = await previewGameProfileBinding({
          gameId,
          profileName: selectedProfileName,
          userProfileId: activeUserProfile.id,
          userProfileName: activeUserProfile.name,
        })
        return {
          role: 'system',
          message: data?.message || 'Game lighting preview ready. Review before publishing.',
          pendingAction: {
            ...action,
            action: 'apply',
            payload: { ...payload, gameId, profileName: selectedProfileName, previewId: data?.preview_id },
          },
        }
      }
      if (actionName === 'apply') {
        if (mode === 'voice' && !voiceConfirmed) {
          return { role: 'system', message: 'Voice mode needs a second confirmation before saving a game-profile binding.' }
        }
        const data = await applyGameProfileBinding({
          gameId,
          profileName: selectedProfileName,
          userProfileId: activeUserProfile.id,
          userProfileName: activeUserProfile.name,
          previewId: payload?.previewId || payload?.preview_id,
        }, confirmedWriteOptions)
        return { role: 'system', message: data?.message || 'Game lighting was published to commercial LEDBlinky.' }
      }
    }
    if (capabilityId === 'led.design.remember_game') {
      if (actionName === 'preview') {
        const { result, targetGame } = await rememberCurrentDesignForGame({
          dryRun: true,
          options: confirmedWriteOptions,
          quiet: true,
          throwOnError: true,
        })
        return {
          role: 'system',
          message: result?.message || `LED design preview ready for ${targetGame.title}. Review before applying.`,
          pendingAction: {
            ...action,
            action: 'apply',
            payload: { ...payload, previewId: result?.preview_id },
          },
        }
      }
      if (actionName === 'apply') {
        if (mode === 'voice' && !voiceConfirmed) {
          return { role: 'system', message: 'Voice mode needs a second confirmation before remembering this game lighting.' }
        }
        const { result, targetGame } = await rememberCurrentDesignForGame({
          dryRun: false,
          options: confirmedWriteOptions,
          quiet: true,
          throwOnError: true,
        })
        return {
          role: 'system',
          message: result?.message || `Remembered LED design for ${targetGame.title}.`,
        }
      }
    }
    if (capabilityId === 'led.platform_scheme.apply') {
      const platformPayload = {
        platform: payload?.platform || gameBindings.selectedGame?.platform,
        profile_name: payload?.profileName || payload?.profile_name || selectedStoredProfile,
        user_profile_id: activeUserProfile.id,
        user_profile_name: activeUserProfile.name,
        operation: payload?.operation || 'apply',
      }
      if (actionName === 'preview') {
        const data = await previewLEDPlatformScheme(platformPayload)
        return {
          role: 'system',
          message: data?.message || 'Platform lighting preview ready. Review every ROM before publishing.',
          pendingAction: {
            ...action,
            action: 'apply',
            payload: { ...platformPayload, preview_id: data?.preview_id },
          },
        }
      }
      if (actionName === 'apply') {
        if (mode === 'voice' && !voiceConfirmed) {
          return { role: 'system', message: 'Voice mode needs a second confirmation before publishing platform lighting.' }
        }
        const data = await applyLEDPlatformScheme({
          ...platformPayload,
          preview_id: payload?.previewId || payload?.preview_id,
        }, confirmedWriteOptions)
        return { role: 'system', message: data?.message || 'Platform lighting was published to commercial LEDBlinky.' }
      }
    }
    if (capabilityId === 'led.blinky_export.sync') {
      if (actionName === 'read' || actionName === 'preview') {
        const data = await getLEDBlinkyExportStatus()
        setExportStatus(data)
        return { role: 'system', message: `Export preview: JSON ${data?.json_exists ? 'present' : 'missing'}, XML ${data?.xml_exists ? 'present' : 'missing'}. Confirm before syncing.` }
      }
      if (actionName === 'sync') {
        if (mode === 'voice' && !voiceConfirmed) {
          return { role: 'system', message: 'Voice mode needs a second confirmation before syncing LEDBlinky export files.' }
        }
        const data = await syncLEDBlinkyExport(confirmedWriteOptions)
        const refreshed = await getLEDBlinkyExportStatus().catch(() => null)
        if (refreshed) setExportStatus(refreshed)
        return { role: 'system', message: data?.success ? `LEDBlinky export synced: ${data?.mappings_count || 0} mapping(s).` : data?.error || 'LEDBlinky export sync completed with warnings.' }
      }
    }
    if (capabilityId === 'led.device_doctor.repair') {
      if (actionName === 'preview') {
        const data = await getLEDDeviceDoctorStatus()
        setDeviceDoctorStatus(data)
        return { role: 'system', message: data?.repair_available ? `${data.summary || 'Device Doctor repair is available.'} Confirm before repair runs.` : data?.next_action || 'Device Doctor repair is not available.' }
      }
      if (actionName === 'repair') {
        if (mode === 'voice' && !voiceConfirmed) {
          return { role: 'system', message: 'Voice mode needs a second confirmation before running Device Doctor repair.' }
        }
        const data = await repairLEDDeviceDoctor(confirmedWriteOptions)
        setDeviceDoctorRepairResult(data)
        const refreshed = await getLEDDeviceDoctorStatus()
        setDeviceDoctorStatus(refreshed)
        return { role: 'system', message: data?.success ? 'Device Doctor repair completed and validation ran.' : data?.status || 'Device Doctor repair finished with warnings.' }
      }
    }

    throw new Error(`Unsupported Blinky capability action: ${capabilityId || 'missing capability'}`)
  }, [activeUserProfile, buildPayload, gameBindings.selectedGame, rememberCurrentDesignForGame, selectedStoredProfile])

  const shouldAutoExecuteBlinkyCapability = useCallback((action) => {
    if (action?.type !== 'blinky_capability_action') return false
    const capabilityId = String(action?.capabilityId || '').trim()
    const actionName = String(action?.action || '').trim().toLowerCase()
    const autoSafe = new Set([
      'led.appliance_readiness',
      'led.status',
      'led.devices',
      'led.device_doctor',
      'led.engine_health',
      'led.ownership_status',
      'led.profiles',
      'led.channels.read',
      'led.game_profile.read',
      'led.blinky_export.status',
      'led.diagnostic_proof.history',
      'led.technician_playbook',
      'led.platform_scheme.read',
      'led.test_pattern',
      'led.pattern_run',
      'led.brightness',
      'led.voice_amplitude',
      'led.refresh',
      'led.roll_call',
      'led.diagnostic_proof.start',
    ])
    if (!autoSafe.has(capabilityId)) return false
    return !['apply', 'delete', 'restore', 'reset', 'repair', 'sync'].includes(actionName)
  }, [])

  // ═════════════════════════════════════════════════════════════════════
  //  Bridge Handlers
  // ═════════════════════════════════════════════════════════════════════

  // ─── HardwareTab: Channel test ──────────────────────────────────────
  const handleChannelTest = useCallback(async () => {
    if (!channelTestDevice || !channelTestChannel) {
      showToast('Select a device and channel number', 'error')
      return
    }
    setIsTestingChannel(true)
    try {
      const result = await runLEDChannelTest({
        deviceId: channelTestDevice,
        channel: parseInt(channelTestChannel, 10),
        durationMs: 300
      })
      setChannelTestResult(result)
      showToast(result?.message || 'Channel test sent', 'success')
    } catch (err) {
      showToast(err?.error || err?.message || 'Channel test failed', 'error')
    } finally {
      setIsTestingChannel(false)
    }
  }, [channelTestDevice, channelTestChannel, showToast])

  const triggerHardwareTest = useCallback(async ({ durationMs = 1000 } = {}) => {
    try {
      const safeDurationMs = Math.max(100, Math.min(Number(durationMs) || 1000, 1500))
      const result = await testAllLEDs({ durationMs: safeDurationMs })
      showToast(result?.message || `Short LED hardware test queued (${safeDurationMs} ms)`, 'success')
    } catch (err) {
      showToast(err?.error || err?.message || 'Hardware test failed', 'error')
    }
  }, [showToast])

  const runRollCall = useCallback(async () => {
    setIsRunningRollCall(true)
    try {
      const result = await runLEDRollCall({ maxChannels: 32, dwellMs: 250, intensity: 48 })
      setRollCallResult(result)
      showToast(`Roll Call complete: ${result?.channels_tested || 0} outputs pulsed.`, 'success')
      const observed = window.confirm('Did the intended cabinet LEDs visibly pulse during the roll call?')
      if (!observed) {
        showToast('Visible output was not confirmed. This cabinet remains calibration-required.', 'warning')
        return
      }
      await confirmLEDCalibrationProof({
        observedVisibleOutput: true,
        operatorNote: `Confirmed after ${result?.channels_tested || 0}-output commercial LEDBlinky roll call.`
      })
      showToast('Cabinet LED calibration proof recorded.', 'success')
      setApplianceReadiness(await getLEDApplianceReadiness())
    } catch (err) {
      showToast(err?.error || err?.detail || err?.message || 'Roll Call failed', 'error')
    } finally {
      setIsRunningRollCall(false)
    }
  }, [showToast])

  const refreshDeviceDoctor = useCallback(async () => {
    setIsLoadingDeviceDoctor(true)
    try {
      const result = await getLEDDeviceDoctorStatus()
      setDeviceDoctorStatus(result)
      return result
    } catch (err) {
      showToast(err?.error || err?.detail || err?.message || 'Device Doctor status failed', 'error')
      return null
    } finally {
      setIsLoadingDeviceDoctor(false)
    }
  }, [showToast])

  const refreshBlinkyReadiness = useCallback(async () => {
    try {
      const [readiness, exportData] = await Promise.all([
        getLEDApplianceReadiness(),
        getLEDBlinkyExportStatus(),
      ])
      setApplianceReadiness(readiness)
      setExportStatus(exportData)
      return { readiness, exportData }
    } catch (err) {
      showToast(err?.error || err?.detail || err?.message || 'LED readiness status failed', 'error')
      return null
    }
  }, [showToast])

  const repairDeviceDoctor = useCallback(async () => {
    setIsRepairingDeviceDoctor(true)
    setDeviceDoctorRepairResult(null)
    try {
      const result = await repairLEDDeviceDoctor()
      setDeviceDoctorRepairResult(result)
      setDeviceDoctorStatus(result?.after || null)
      showToast(
        result?.success ? 'LEDBlinky detection repair complete.' : 'LEDBlinky repair finished with warnings.',
        result?.success ? 'success' : 'error'
      )
      await connection.refreshHardwareStatus?.()
      return result
    } catch (err) {
      const detail = err?.detail || err
      showToast(detail?.message || err?.error || err?.message || 'Device Doctor repair failed', 'error')
      return null
    } finally {
      setIsRepairingDeviceDoctor(false)
    }
  }, [connection, showToast])

  useEffect(() => {
    refreshBlinkyReadiness()
  }, [refreshBlinkyReadiness])

  useEffect(() => {
    if (activeTab !== 'hardware') return
    refreshDeviceDoctor()
    refreshBlinkyReadiness()
  }, [activeTab, refreshBlinkyReadiness, refreshDeviceDoctor])

  // ─── LEDLayoutTab: Channel CRUD ─────────────────────────────────────
  const loadChannelData = useCallback(async () => {
    setIsLoadingChannels(true)
    try {
      const result = await panel.loadChannelMappings()
      if (result) setChannelState(result)
    } catch (err) {
      console.error('[LEDBlinky] Failed to load channel mappings:', err)
    } finally {
      setIsLoadingChannels(false)
    }
  }, [panel.loadChannelMappings])

  const handleSelectChannel = useCallback((entry) => {
    setChannelSelection({
      logicalButton: entry?.logicalButton || '',
      deviceId: entry?.device_id || '',
      channel: entry?.channel ?? ''
    })
  }, [])

  const handleChannelFieldChange = useCallback((field, value) => {
    setChannelSelection(prev => ({ ...prev, [field]: value }))
  }, [])

  const previewChannelUpdate = useCallback(async () => {
    if (!channelSelection.logicalButton) { showToast('Select a logical button first', 'error'); return }
    setIsChannelPreviewing(true)
    try {
      if (panel.calibration.calibrationToken) {
        const result = await panel.calibration.flashCalibrationHelper({ logicalButton: channelSelection.logicalButton })
        setChannelPreview(result)
        showToast('Channel flash sent', 'success')
      } else {
        showToast('Start a calibration session to preview channels', 'info')
      }
    } catch (err) {
      showToast(err?.error || err?.message || 'Channel preview failed', 'error')
    } finally {
      setIsChannelPreviewing(false)
    }
  }, [channelSelection, panel.calibration, showToast])

  const applyChannelUpdate = useCallback(async () => {
    if (!channelSelection.logicalButton || !channelSelection.deviceId || !channelSelection.channel) {
      showToast('Fill all channel fields before applying', 'error')
      return
    }
    setIsChannelApplying(true)
    try {
      await panel.calibration.assignCalibrationMapping({
        logicalButton: channelSelection.logicalButton,
        deviceId: channelSelection.deviceId,
        channel: parseInt(channelSelection.channel, 10)
      })
      await loadChannelData()
      setChannelPreview(null)
      showToast('Channel mapping saved', 'success')
    } catch (err) {
      showToast(err?.error || err?.message || 'Failed to save channel mapping', 'error')
    } finally {
      setIsChannelApplying(false)
    }
  }, [channelSelection, panel.calibration, loadChannelData, showToast])

  const removeChannelMapping = useCallback(async () => {
    if (!channelSelection.logicalButton) { showToast('Select a channel to remove', 'error'); return }
    setIsDeletingChannel(true)
    try {
      showToast('Channel removal: re-map to override the existing assignment', 'info')
    } finally {
      setIsDeletingChannel(false)
    }
  }, [channelSelection, showToast])

  // ─── CalibrationTab: Wizard bridge ──────────────────────────────────
  const handleWizardMapButton = useCallback((buttonKey) => {
    if (buttonKey === 'skip') {
      panel.skipPort()
      return
    }
    if (buttonKey === 'trackball') {
      panel.handleTrackballClick()
      return
    }
    if (/^(mouse\.(left|right)|aux\.[12])$/i.test(buttonKey)) {
      panel.handleLogicalButtonClick(buttonKey.toLowerCase())
      return
    }
    const match = /^p(\d+)\.(.+)$/i.exec(buttonKey)
    if (match) {
      panel.handleButtonClick(parseInt(match[1], 10), match[2])
    }
  }, [panel])

  const toggleLED = useCallback((player, button) => {
    testLED({ logical_button: `p${player}.${button}`, durationMs: 500 }).catch(() => {})
  }, [])

  // ─── GameProfilesTab: Profile Library ───────────────────────────────
  const previewProfileFromLibrary = useCallback(async (profileName) => {
    const target = profileName || selectedStoredProfile
    if (!target) { showToast('Select a profile first', 'error'); return }
    setIsPreviewing(true)
    try {
      const response = await getLEDProfile(target)
      const buttons = extractButtonsFromPayload(response?.mapping || {})
      if (Object.keys(buttons).length === 0) {
        showToast('Profile has no LED mappings', 'error')
        setIsPreviewing(false)
        return
      }
      const payload = {
        profile_name: response?.profile_name || target,
        scope: 'profile',
        metadata: { source: 'led-blinky-panel', layout_players: playerCount },
        buttons
      }
      const preview = await previewLEDProfile(payload)
      setProfilePreview(preview)
      setPreviewSignature(JSON.stringify(payload))
      showToast('Profile preview ready', 'success')
    } catch (err) {
      showToast(err?.error || err?.message || 'Failed to preview profile', 'error')
    } finally {
      setIsPreviewing(false)
    }
  }, [selectedStoredProfile, playerCount, showToast])

  const applyProfileFromLibrary = useCallback(async (profileName) => {
    const target = profileName || selectedStoredProfile
    if (!target) { showToast('Select a profile first', 'error'); return }
    setIsApplying(true)
    try {
      const response = await getLEDProfile(target)
      const buttons = extractButtonsFromPayload(response?.mapping || {})
      const payload = {
        profile_name: response?.profile_name || target,
        scope: 'profile',
        metadata: { source: 'led-blinky-panel', layout_players: playerCount },
        buttons
      }
      const result = await applyLEDProfile({ ...payload, dry_run: false })
      setProfilePreview(result.preview)
      setBackupPath(result.backup_path || null)
      await loadProfiles()
      showToast('Profile applied with backup', 'success')
    } catch (err) {
      showToast(err?.error || err?.message || 'Failed to apply profile', 'error')
    } finally {
      setIsApplying(false)
    }
  }, [selectedStoredProfile, playerCount, loadProfiles, showToast])

  const editProfileInDesigner = useCallback((profileName) => {
    if (profileName) setSelectedStoredProfile(profileName)
    setActiveTab('design')
  }, [])

  // ─── RealtimeControlTab: Utilities ──────────────────────────────────
  const buildButtonsFromForm = useCallback((form) => {
    const buttons = {}
    Object.entries(form || {}).forEach(([key, value]) => {
      if (typeof value === 'string') buttons[key] = { color: value }
      else if (value?.color) buttons[key] = value
    })
    return buttons
  }, [])

  const buildFormFromButtons = useCallback((buttons) => {
    const form = {}
    Object.entries(buttons || {}).forEach(([key, value]) => {
      form[key] = typeof value === 'string' ? { color: value, label: key } : { ...value, label: key }
    })
    return form
  }, [])

  // ═════════════════════════════════════════════════════════════════════
  //  Effects
  // ═════════════════════════════════════════════════════════════════════

  useEffect(() => {
    if (BLINKY_ADVANCED_TABS_ENABLED) {
      loadProfiles()
    }
  }, [loadProfiles])

  useEffect(() => {
    if (BLINKY_ADVANCED_TABS_ENABLED && selectedStoredProfile) {
      gameBindings.setSelectedGameProfileName(selectedStoredProfile)
    }
  }, [gameBindings, selectedStoredProfile])

  useEffect(() => {
    const timer = setTimeout(() => {
      setLEDBrightness(brightness).catch(() => {})
    }, 200)
    return () => clearTimeout(timer)
  }, [brightness])

  useEffect(() => {
    if (panel.mode !== 'calibration') {
      lastSpokenPort.current = 0
      return
    }
    const port = panel.wizard.currentPort
    if (port && port !== lastSpokenPort.current) {
      lastSpokenPort.current = port
      const boardPhrase = panel.wizard.boardCount > 1
        ? ` LED-Wiz board ${panel.wizard.currentBoardIndex}, port ${panel.wizard.currentLocalPort}.`
        : ''
      speakAsBlinky(
        port === 1
          ? `Calibration started. Output 1. Total outputs: ${panel.wizard.totalPorts}.${boardPhrase} Find the flashing cabinet control, then click that control on the GUI panel map. If the trackball lights, click Trackball. If no light appears, I will advance automatically after fifteen seconds.`
          : `Output ${port}. Total outputs: ${panel.wizard.totalPorts}.${boardPhrase} Find the flashing cabinet control, then click that control on the GUI panel map. If the trackball lights, click Trackball. If no light appears, I will advance automatically after fifteen seconds.`,
        { allowRapidRepeat: true }
      ).catch((error) => {
        panel.wizard.setVoiceWarning?.(`Voice guidance unavailable: ${error.message}`)
        showToast(`Voice guidance unavailable: ${error.message}`, 'warning')
      })
    }
  }, [panel.mode, panel.wizard.boardCount, panel.wizard.currentBoardIndex, panel.wizard.currentLocalPort, panel.wizard.currentPort, panel.wizard.totalPorts, showToast])

  // Hidden advanced tabs stay inert by default; channel data only loads when
  // the deferred tab surface is explicitly enabled and active.
  useEffect(() => {
    if (BLINKY_ADVANCED_TABS_ENABLED && (activeTab === 'layout' || activeTab === 'calibration')) {
      loadChannelData()
    }
  }, [activeTab, loadChannelData])

  useEffect(() => {
    if (!BLINKY_HARDWARE_VALIDATION_ENABLED || channelTestDevice || connection.registryDevices.length === 0) {
      return
    }
    const firstDevice = connection.registryDevices[0]?.device_id
    if (firstDevice) setChannelTestDevice(firstDevice)
  }, [channelTestDevice, connection.registryDevices])

  useEffect(() => {
    if (BLINKY_HARDWARE_VALIDATION_ENABLED && !channelTestChannel) {
      setChannelTestChannel('0')
    }
  }, [channelTestChannel])

  // Sync mapping form from current button state
  useEffect(() => {
    setMappingForm(buildFormFromButtons(currentButtons))
  }, [currentButtons, buildFormFromButtons])

  // ═════════════════════════════════════════════════════════════════════
  //  Render
  // ═════════════════════════════════════════════════════════════════════

  return (
    <div className="led-panel">

          {/* ─── Header ───────────────────────────────────── */}
          <div className="led-panel__header">
            <div className="led-panel__title-group">
              <h1 className="led-panel__title">LED Blinky</h1>
              <div className={`led-panel__status-badge ${badge.className}`}>
                <span className={`led-panel__status-dot ${badge.dotClass}`} />
                {badge.text}
              </div>
            </div>
            <UserProfileSelector activeProfileId={activeProfileId} onProfileChange={setActiveProfileId} />
          </div>

          {/* ─── Toast Banner ──────────────────────────────── */}
          {panelMessage && (
            <div className={`led-panel__ops-banner led-panel__ops-banner--${panelMessage.type || 'info'}`}>
              {panelMessage.message}
            </div>
          )}

          <div className="led-panel__ops-banner led-panel__ops-banner--info" style={{ borderColor: hardwareSummary.color }}>
            <strong>{hardwareSummary.label}:</strong> {hardwareSummary.detail}
          </div>

          {/* ─── Controls Row ─────────────────────────────── */}
          <div className="led-panel__controls">
            <div className="led-panel__control-group">
              <span className="led-panel__control-label">Layout:</span>
              <select
                className="led-panel__select"
                value={playerCount}
                onChange={(event) => setPlayerCount(Number(event.target.value))}
              >
                <option value={4}>4-Player</option>
                <option value={2}>2-Player</option>
              </select>
            </div>
            <div className="led-panel__control-group">
              <button
                className={`led-panel__preset-btn ${panel.mode === 'calibration' ? 'led-panel__preset-btn--active' : ''}`}
                onClick={handleVisibleCalibrationAction}
                disabled={panel.wizard.isLoading || isLaunchingInputMap}
              >
                {panel.wizard.isLoading || isLaunchingInputMap ? 'Working...' : panel.mode === 'calibration' ? 'Stop Calibration' : 'Calibrate'}
              </button>
            </div>
            <div className="led-panel__control-group">
              <button
                className="led-panel__preset-btn"
                onClick={launchNativeControlsEditor}
                disabled={isLaunchingControlsEditor}
                title="Define per-game button colors in LEDBlinkyControls.xml"
              >
                {isLaunchingControlsEditor ? 'Opening Editor...' : 'Per-Game Lighting'}
              </button>
            </div>
            <div className="led-panel__control-group">
              <button
                className="led-panel__preset-btn"
                onClick={launchNativeInputMapTool}
                disabled={panel.wizard.isLoading || isLaunchingInputMap}
              >
                {isLaunchingInputMap ? 'Opening Tool...' : 'Vendor Input Map'}
              </button>
            </div>
            <div className="led-panel__control-group">
              <button
                className={`led-panel__preset-btn ${panel.mode === 'design' ? 'led-panel__preset-btn--active' : ''}`}
                onClick={panel.toggleDesign}
              >
                {panel.mode === 'design' ? 'Exit Design' : 'Design'}
              </button>
            </div>
            <div className="led-panel__control-group">
              <span className="led-panel__control-label">Effect:</span>
              <select
                className="led-panel__select"
                value={testEffect}
                onChange={(event) => setTestEffect(event.target.value)}
              >
                <option value="rainbow">Rainbow</option>
                <option value="pulse">Pulse</option>
                <option value="chase">Chase</option>
                <option value="solid">Solid</option>
              </select>
            </div>
            <div className="led-panel__control-group led-panel__solid-colors" aria-label="Solid color live output">
              <span className="led-panel__control-label">Solid Color:</span>
              <div className="led-panel__solid-swatches">
                {solidColorOptions.map((color) => {
                  const active = testEffect === 'solid'
                    && (panel.design.selectedColor || '').toLowerCase() === color.hex.toLowerCase()
                  return (
                    <button
                      key={color.id}
                      type="button"
                      className={`led-panel__solid-swatch ${active ? 'led-panel__solid-swatch--active' : ''}`}
                      style={{ backgroundColor: color.hex }}
                      title={`Apply ${color.label || color.hex}`}
                      aria-label={`Apply solid color ${color.label || color.hex}`}
                      onClick={() => applySolidColor(color.hex)}
                      disabled={isApplyingSolidColor}
                    />
                  )
                })}
              </div>
              <span className="led-panel__solid-status">
                {isApplyingSolidColor ? 'Applying...' : testEffect === 'solid' ? 'Live' : 'Click to apply'}
              </span>
            </div>
            <div className="led-panel__control-group">
              <button
                className="led-panel__preset-btn"
                onClick={runSelectedEffect}
                disabled={isRunningEffect || isApplyingSolidColor}
              >
                {isRunningEffect || isApplyingSolidColor ? testEffect === 'solid' ? 'Applying...' : 'Running...' : 'Run Effect'}
              </button>
              <button
                className="led-panel__preset-btn"
                onClick={stopAllEffects}
                disabled={isStoppingEffects}
                style={{ borderColor: '#ef4444', color: '#fecaca' }}
              >
                {isStoppingEffects ? 'Stopping...' : 'Stop Effects'}
              </button>
            </div>
            <div className="led-panel__control-group">
              <button className="led-panel__preset-btn" onClick={runSafeTest} disabled={isTesting}>
                {isTesting ? 'Testing...' : 'All Channels'}
              </button>
            </div>
            <div className="led-panel__control-group led-panel__brightness">
              <span className="led-panel__control-label">Brightness</span>
              <input
                type="range"
                className="led-panel__slider"
                min={10}
                max={100}
                value={brightness}
                onChange={(event) => setBrightness(Number(event.target.value))}
              />
              <span className="led-panel__brightness-value">{brightness}%</span>
            </div>

          </div>

          {/* ─── Calibration Bar (visible during calibration) ─ */}
          {panel.mode === 'calibration' && (
            <div className="led-panel__calibration-bar">
              <div style={{ display: 'flex', alignItems: 'center', gap: 12, width: '100%' }}>
                <span className="led-panel__calibration-text">
                  Output {panel.wizard.currentPort} of {panel.wizard.totalPorts}
                  {panel.wizard.boardCount > 1 && ` | Board ${panel.wizard.currentBoardIndex}, port ${panel.wizard.currentLocalPort}`}
                </span>
                <div className="led-panel__calibration-progress" style={{ flex: 1 }}>
                  <div
                    className="led-panel__calibration-fill"
                    style={{ width: `${panel.wizard.progressPercent}%` }}
                  />
                </div>
                <span className="led-panel__calibration-text" style={{ fontSize: 11, opacity: 0.7, whiteSpace: 'nowrap' }}>
                  {panel.wizard.mappedCount} mapped · {panel.wizard.skippedCount} skipped
                </span>
              </div>
              <div style={{ marginTop: 8, fontSize: 11, opacity: 0.82 }}>
                GUI selection mode: find the flashing cabinet control, then click its matching control below.
                {' '}No selection advances automatically in {panel.wizard.autoSkipSeconds ?? 15}s.
              </div>
            </div>
          )}

          {/* ─── ButtonVisualizer (always visible) ─────────── */}
          <ButtonVisualizer
            playerCount={playerCount}
            buttonColors={editorColors}
            mode={panel.mode}
            blinkingButton={null}
            onButtonClick={panel.handleButtonClick}
            onTrackballClick={panel.handleTrackballClick}
            onAuxiliaryControlClick={panel.handleLogicalButtonClick}
          />

          {/* ─── ColorPalette (visible in design mode) ────── */}
          {panel.mode === 'design' && (
            <ColorPalette
              colors={panel.design.PALETTE_COLORS}
              selectedColor={panel.design.selectedColor}
              onColorSelect={handlePaletteColorSelect}
              onFillAll={() => panel.design.fillAll(playerCount)}
              onClearAll={panel.design.clearAll}
              onSaveProfile={panel.design.saveProfile}
              onLoadProfile={panel.design.loadProfile}
              onDeleteProfile={panel.design.deleteProfile}
              onRememberGameDesign={() => rememberCurrentDesignForGame()}
              rememberGameDesignLabel={rememberGamePreview ? 'Confirm Remember Game' : 'Remember Game'}
              profileNames={panel.design.profileNames}
              activeProfileName={panel.design.activeProfileName}
              hasChanges={panel.design.hasChanges}
              isRememberingGameDesign={isRememberingGameDesign}
            />
          )}

          {/* ─── Tab Bar ──────────────────────────────────── */}
          <div className="led-panel__tab-bar">
            {BLINKY_ADVANCED_TABS_ENABLED && TABS.map(tab => (
              <button
                key={tab.id}
                className={`led-panel__tab led-panel__tab--advanced ${activeTab === tab.id ? 'led-panel__tab--active' : ''}`}
                onClick={() => setActiveTab(tab.id)}
              >
                {tab.label}
              </button>
            ))}
            {!BLINKY_ADVANCED_TABS_ENABLED && BLINKY_HARDWARE_VALIDATION_ENABLED && (
              <button
                className={`led-panel__tab led-panel__tab--hardware-validation ${activeTab === 'hardware' ? 'led-panel__tab--active' : ''}`}
                onClick={() => setActiveTab('hardware')}
                title="Office hardware validation: status, devices, engine health, and short LED tests"
              >
                Hardware Validation
              </button>
            )}
            <button
              className={`led-panel__chat-toggle${chatOpen ? ' led-panel__chat-toggle--open' : ''}`}
              onClick={() => setChatOpen(prev => !prev)}
              aria-label={chatOpen ? 'Close Blinky chat' : 'Open Blinky chat'}
            >
              💬 {chatOpen ? 'Close' : 'Chat'}
            </button>
          </div>

          {/* ─── Tab Content ──────────────────────────────── */}
          <div className={`led-panel__tab-content ${!BLINKY_ADVANCED_TABS_ENABLED && BLINKY_HARDWARE_VALIDATION_ENABLED && activeTab === 'hardware' ? 'led-panel__tab-content--hardware-validation' : 'led-panel__tab-content--advanced'}`}>

            {/* Game Profiles Tab */}
            {BLINKY_ADVANCED_TABS_ENABLED && activeTab === 'profiles' && (
              <GameProfilesTab
                ArcadePanelPreview={ArcadePanelPreview}
                mappingForm={mappingForm}
                currentActiveButtons={currentButtons}
                cabinetPlayerCount={playerCount}
                wizardState={wizardBridgeState}
                toggleLED={toggleLED}
                handleWizardMapButton={handleWizardMapButton}
                gameSearchTerm={gameBindings.gameSearchTerm}
                setGameSearchTerm={gameBindings.setGameSearchTerm}
                handleGameSearchKeyDown={gameBindings.handleGameSearchKeyDown}
                handleSearchGames={gameBindings.handleSearchGames}
                isLoadingGames={gameBindings.isLoadingGames}
                loadGameResults={gameBindings.loadGameResults}
                gameResults={gameBindings.gameResults}
                selectedGame={gameBindings.selectedGame}
                handleSelectGame={gameBindings.handleSelectGame}
                selectedGameBinding={gameBindings.selectedGameBinding}
                selectedGameProfileName={gameBindings.selectedGameProfileName}
                setSelectedGameProfileName={gameBindings.setSelectedGameProfileName}
                isLoadingBinding={gameBindings.isLoadingBinding}
                availableProfiles={visibleProfiles}
                canPreviewBinding={gameBindings.canPreviewBinding}
                canApplyBinding={gameBindings.canApplyBinding}
                canClearBinding={gameBindings.canClearBinding}
                isPreviewingBinding={gameBindings.isPreviewingBinding}
                isApplyingBinding={gameBindings.isApplyingBinding}
                isClearingBinding={gameBindings.isClearingBinding}
                handlePreviewGameProfile={gameBindings.handlePreviewGameProfile}
                handleApplyGameProfile={gameBindings.handleApplyGameProfile}
                handleClearGameProfile={gameBindings.handleClearGameProfile}
                bindingPreview={gameBindings.bindingPreview}
                profileSearchTerm={profileSearchTerm}
                setProfileSearchTerm={setProfileSearchTerm}
                filteredProfiles={filteredProfiles}
                isLoadingProfiles={isLoadingProfiles}
                refreshProfiles={loadProfiles}
                selectedProfile={selectedProfileMeta}
                canApplyLibraryProfile={canApplyLibraryProfile}
                previewProfileFromLibrary={previewProfileFromLibrary}
                applyProfileFromLibrary={applyProfileFromLibrary}
                editProfileInDesigner={editProfileInDesigner}
                libraryPreviewReady={libraryPreviewReady}
                profilePreview={profilePreview}
                selectedProfileDisplayName={selectedProfileDisplayName}
              />
            )}

            {/* Real-time Control Tab */}
            {BLINKY_ADVANCED_TABS_ENABLED && activeTab === 'realtime' && (
              <RealtimeControlTab
                connectedDevices={connection.connectedDevices}
                simulationMode={connection.simulationMode}
                connectionStatus={connection.connectionStatus}
                channelState={channelState}
                demoLastError={demoLastError}
                setDemoLastError={setDemoLastError}
                refreshHardwareStatus={connection.refreshHardwareStatus}
                isRefreshingStatus={connection.isRefreshingStatus}
                demoTestDuration={demoTestDuration}
                setDemoTestDuration={setDemoTestDuration}
                isTestingAllLEDs={isTestingAllLEDs}
                setIsTestingAllLEDs={setIsTestingAllLEDs}
                testAllLEDs={testAllLEDs}
                showToast={showToast}
                demoFlashPlayer={demoFlashPlayer}
                setDemoFlashPlayer={setDemoFlashPlayer}
                demoFlashButton={demoFlashButton}
                setDemoFlashButton={setDemoFlashButton}
                demoFlashColor={demoFlashColor}
                setDemoFlashColor={setDemoFlashColor}
                isFlashingDemo={isFlashingDemo}
                setIsFlashingDemo={setIsFlashingDemo}
                flashLEDCalibration={flashLEDCalibration}
                calibrationToken={panel.calibration.calibrationToken}
                testLED={testLED}
                mappingForm={mappingForm}
                setMappingForm={setMappingForm}
                buildButtonsFromForm={buildButtonsFromForm}
                applyLEDProfile={applyLEDProfile}
                selectedGame={gameBindings.selectedGame}
                selectedProfile={selectedStoredProfile}
                selectedGameProfileName={gameBindings.selectedGameProfileName}
                selectedProfileMeta={selectedProfileMeta}
                availableProfiles={storedProfiles}
                setAvailableProfiles={setStoredProfiles}
                listLEDProfiles={listLEDProfiles}
                applyGameProfileBinding={applyGameProfileBinding}
                buildFormFromButtons={buildFormFromButtons}
                getLEDProfile={getLEDProfile}
              />
            )}

            {/* Hardware Tab */}
            {(BLINKY_ADVANCED_TABS_ENABLED || BLINKY_HARDWARE_VALIDATION_ENABLED) && activeTab === 'hardware' && (
              <HardwareTab
                connectionStatus={connection.connectionStatus}
                toggleWebSocketConnection={connection.toggleWebSocketConnection}
                isRefreshingStatus={connection.isRefreshingStatus}
                gatewaySocketUrl={connection.gatewaySocketUrl}
                hardwareStatus={connection.hardwareStatus}
                ownershipStatus={connection.ownershipStatus}
                refreshHardwareStatus={connection.refreshHardwareStatus}
                connectionLog={connection.connectionLog}
                engineDiagnostics={connection.engineDiagnostics}
                simulationMode={connection.simulationMode}
                queueDepth={connection.queueDepth}
                pendingCommands={connection.pendingCommands}
                wsConnectionCount={connection.wsConnectionCount}
                activePatternName={connection.activePatternName}
                registryMessage={connection.registryMessage}
                engineEvents={connection.engineEvents}
                formatTimestampValue={formatTimestampValue}
                connectedDevices={connection.connectedDevices}
                registryDevices={connection.registryDevices}
                channelTestDevice={channelTestDevice}
                setChannelTestDevice={setChannelTestDevice}
                channelTestChannel={channelTestChannel}
                setChannelTestChannel={setChannelTestChannel}
                handleChannelTest={handleChannelTest}
                isTestingChannel={isTestingChannel}
                channelTestResult={channelTestResult}
                triggerHardwareTest={triggerHardwareTest}
                runRollCall={runRollCall}
                isRunningRollCall={isRunningRollCall}
                rollCallResult={rollCallResult}
                applianceReadiness={applianceReadiness}
                exportStatus={exportStatus}
                deviceDoctorStatus={deviceDoctorStatus}
                isLoadingDeviceDoctor={isLoadingDeviceDoctor}
                refreshDeviceDoctor={refreshDeviceDoctor}
                repairDeviceDoctor={repairDeviceDoctor}
                isRepairingDeviceDoctor={isRepairingDeviceDoctor}
                deviceDoctorRepairResult={deviceDoctorRepairResult}
              />
            )}

            {/* LED Layout Tab */}
            {BLINKY_ADVANCED_TABS_ENABLED && activeTab === 'layout' && (
              <LEDLayoutTab
                channelState={channelState}
                isLoadingChannels={isLoadingChannels}
                channelEntries={channelEntries}
                calibrationToken={panel.calibration.calibrationToken}
                isStartingCalibration={panel.calibration.isStartingCalibration}
                isFlashingChannel={panel.calibration.isFlashingChannel}
                isStoppingCalibration={panel.calibration.isStoppingCalibration}
                startCalibrationSession={panel.calibration.startCalibrationSession}
                flashSelectedChannel={panel.calibration.flashSelectedChannel}
                stopCalibrationSession={panel.calibration.stopCalibrationSession}
                channelSelection={channelSelection}
                channelOptions={channelOptions}
                handleSelectChannel={handleSelectChannel}
                handleChannelFieldChange={handleChannelFieldChange}
                isChannelPreviewing={isChannelPreviewing}
                isChannelApplying={isChannelApplying}
                isDeletingChannel={isDeletingChannel}
                previewChannelUpdate={previewChannelUpdate}
                applyChannelUpdate={applyChannelUpdate}
                removeChannelMapping={removeChannelMapping}
                channelPreview={channelPreview}
              />
            )}

            {/* Calibration Tab */}
            {BLINKY_ADVANCED_TABS_ENABLED && activeTab === 'calibration' && (
              <CalibrationTab
                WiringWizard={WiringWizardBridge}
                wizardState={wizardBridgeState}
                setWizardState={() => {}}
                cabinetPlayerCount={playerCount}
                handleWizardMapButton={handleWizardMapButton}
                showToast={showToast}
                channelState={channelState}
                ArcadePanelPreview={ArcadePanelPreview}
                mappingForm={mappingForm}
                currentActiveButtons={currentButtons}
                toggleLED={toggleLED}
                finishCalibration={panel.toggleCalibration}
                cancelCalibration={async () => {
                  await panel.wizard.cancelWizard()
                  panel.enterIdle()
                }}
              />
            )}

            {/* Design Tab (inline) */}
            {BLINKY_ADVANCED_TABS_ENABLED && activeTab === 'natural-fit' && (
              <NaturalFitTab showToast={showToast} />
            )}

            {BLINKY_ADVANCED_TABS_ENABLED && activeTab === 'design' && (
              <div style={{ padding: '24px', display: 'flex', flexDirection: 'column', gap: '20px' }}>
                {/* Design mode instructions */}
                <div style={{ padding: '20px', background: '#0f0f0f', borderRadius: '12px', border: '1px solid #10b98140' }}>
                  <div style={{ fontSize: '16px', fontWeight: '700', color: '#10b981', marginBottom: '12px', display: 'flex', alignItems: 'center', gap: '8px' }}>
                    <span>🖌️</span><span>Design Mode</span>
                  </div>
                  <p style={{ color: '#9ca3af', fontSize: '13px', margin: '0 0 12px 0', lineHeight: 1.6 }}>
                    {panel.mode === 'design'
                      ? 'Design mode is active. Click any button on the panel above to paint it with the selected color from the palette.'
                      : 'Enter design mode to paint individual button colors. Click "Design" in the controls bar above or button below.'}
                  </p>
                  {panel.mode !== 'design' && (
                    <button className="led-panel__preset-btn led-panel__preset-btn--active" onClick={panel.toggleDesign}>
                      Enter Design Mode
                    </button>
                  )}
                </div>

                {/* Profile Preview & Apply */}
                <div style={{ padding: '20px', background: '#0f0f0f', borderRadius: '12px', border: '1px solid #7c3aed' }}>
                  <div style={{ fontSize: '16px', fontWeight: '700', color: '#9333ea', marginBottom: '16px', display: 'flex', alignItems: 'center', gap: '8px' }}>
                    <span>💾</span><span>Profile Preview & Apply</span>
                  </div>
                  <p style={{ color: '#9ca3af', fontSize: '13px', margin: '0 0 16px 0' }}>
                    Stored profiles come from the backend profile directory. Design-mode drafts remain browser-local unless you preview and apply them here.
                  </p>
                  <div style={{ display: 'flex', flexDirection: 'column', gap: '12px' }}>
                    <div>
                      <label style={{ color: '#9ca3af', fontSize: '12px', fontWeight: '600', display: 'block', marginBottom: '6px' }}>Stored profile</label>
                      <div style={{ display: 'flex', gap: '8px', flexWrap: 'wrap' }}>
                        <select
                          className="led-panel__select"
                          value={selectedStoredProfile}
                          onChange={(event) => setSelectedStoredProfile(event.target.value)}
                          style={{ flex: 1, minWidth: '180px' }}
                        >
                          <option value="">Select a stored profile</option>
                          {visibleProfiles.map((profile) => (
                            <option key={profile.value} value={profile.value}>{profile.label}</option>
                          ))}
                        </select>
                        <button className="led-panel__preset-btn" onClick={loadProfiles} disabled={isLoadingProfiles}>
                          {isLoadingProfiles ? 'Loading...' : 'Reload'}
                        </button>
                        <button className="led-panel__preset-btn" onClick={loadStoredProfile} disabled={!selectedStoredProfile}>
                          Load to Designer
                        </button>
                      </div>
                    </div>
                    <div>
                      <label style={{ color: '#9ca3af', fontSize: '12px', fontWeight: '600', display: 'block', marginBottom: '6px' }}>Current profile name</label>
                      <input
                        className="led-panel__ops-input"
                        value={profileName}
                        onChange={(event) => setProfileName(event.target.value)}
                        placeholder="operator-layout"
                        style={{ width: '100%', background: '#111827', border: '1px solid #374151', borderRadius: '8px', color: '#e5e7eb', fontSize: '13px', padding: '8px 12px', outline: 'none' }}
                      />
                    </div>
                  </div>
                  <div style={{ display: 'flex', gap: '8px', marginTop: '16px' }}>
                    <button className="led-panel__preset-btn" onClick={previewCurrent} disabled={isPreviewing}>
                      {isPreviewing ? 'Previewing...' : 'Preview Current Layout'}
                    </button>
                    <button
                      className="led-panel__preset-btn led-panel__preset-btn--active"
                      onClick={applyCurrent}
                      disabled={isApplying || !profilePreview || currentProfileSummary.missingButtons.length > 0}
                    >
                      {isApplying ? 'Applying...' : 'Apply and Save'}
                    </button>
                  </div>

                  {/* Preview Diff */}
                  {profilePreview ? (
                    <div style={{ marginTop: '16px', padding: '14px', background: '#0a0b14', borderRadius: '10px', border: '1px solid #1f2937' }}>
                      <div style={{ display: 'flex', flexWrap: 'wrap', gap: '12px', fontSize: '12px', color: '#9ca3af', marginBottom: '8px' }}>
                        <span>Target: {currentProfileSummary.targetFile}</span>
                        <span>Resolved channels: {currentProfileSummary.totalChannels}</span>
                        <span>{currentProfileSummary.hasChanges ? 'Changes detected' : 'No diff'}</span>
                      </div>
                      <div style={{ fontSize: '12px', color: currentProfileSummary.missingButtons.length > 0 ? '#f59e0b' : '#6ee7b7', marginBottom: '8px' }}>
                        {currentProfileSummary.missingButtons.length > 0
                          ? `Missing hardware mappings: ${currentProfileSummary.missingButtons.join(', ')}`
                          : 'All logical buttons in this preview resolve to a hardware channel.'}
                      </div>
                      {backupPath && <div style={{ fontSize: '12px', color: '#9ca3af' }}>Backup created: {backupPath}</div>}
                      <pre style={{ margin: '8px 0 0', padding: '10px', background: '#000', borderRadius: '6px', color: '#d1d5db', fontSize: '11px', overflow: 'auto', maxHeight: '200px', whiteSpace: 'pre-wrap' }}>
                        {currentProfileSummary.diff}
                      </pre>
                    </div>
                  ) : (
                    <div style={{ marginTop: '16px', padding: '14px', background: '#0a0b14', borderRadius: '10px', border: '1px solid #1f2937', color: '#6b7280', fontSize: '13px' }}>
                      Preview the current layout to see the exact file target, diff, and missing wiring before applying it.
                    </div>
                  )}
                </div>
              </div>
            )}

          </div>

          {/* ─── Chat Drawer Overlay ─────────────────────── */}
          <div
            className={`blinky-sidebar-backdrop${chatOpen ? ' blinky-sidebar-backdrop--visible' : ''}`}
            onClick={() => setChatOpen(false)}
          />
          <div className={`blinky-drawer${chatOpen ? ' blinky-drawer--open' : ''}`}>
            <button
              className="blinky-drawer__close"
              onClick={() => setChatOpen(false)}
              aria-label="Close Blinky chat"
            >
              ✕
            </button>
            {handoffResolved ? (
              <EngineeringBaySidebar
                persona={BLINKY_PERSONA}
                contextAssembler={blinkyContextAssembler}
                micHandlers={blinkyMicHandlers}
                onSendRef={blinkySendRef}
                onCapabilityAction={handleCapabilityAction}
                autoExecuteCapabilityAction={shouldAutoExecuteBlinkyCapability}
                initialMessages={handoffMessages}
              />
            ) : (
              <div className="eb-empty" role="status">Loading Dewey handoff...</div>
            )}
          </div>

    </div>
  )
}
