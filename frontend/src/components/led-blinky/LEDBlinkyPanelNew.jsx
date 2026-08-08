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
import NaturalFitTab from './NaturalFitTab'
// Chat sidebar
import { EngineeringBaySidebar, ENGINEERING_BAY_EMPTY_CHAT_PLACEHOLDER, deriveMicHandlersPhase } from '../../panels/_kit/EngineeringBaySidebar'
import '../../panels/_kit/EngineeringBaySidebar.css'
import {
  assembleBlinkyContext,
  assembleBlinkyDesignContext,
  buildBlinkyGreeting,
} from './blinkyContextAssembler'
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
  getNaturalFitStatus,
  previewNaturalFit,
  applyNaturalFit,
  getBlinkyDesignEffectsCatalog,
  getBlinkyDesignPreferences,
  getBlinkyDesignPhysicalTryStatus,
  startBlinkyDesignPhysicalTry,
  stopBlinkyDesignPhysicalTry,
  previewBlinkyDesignPublication,
  applyBlinkyDesignPublication,
} from '../../services/ledBlinkyClient'
import {
  buildButtonsFromForm,
  buildFormFromButtons,
  extractButtonsFromPayload,
} from '../../utils/buttonMapping'
import {
  captureBlinkyDesignDraft,
  normalizeDesignProposal,
  buildBlinkyRenderState,
  buildBlinkyVisualizerState,
  BLINKY_DESIGN_EFFECTS,
  applyBlinkyDesignEffect,
  normalizeBlinkyDesignEffectCatalog,
  reconcileDesignEffectAssignments,
} from './blinkyLayoutPreference'
import {
  BLINKY_TRACKBALL_CONTROL,
  getAvailableBlinkyEffectTargets,
} from './blinkyControlGeometry'
import { classifyCommercialInstallState } from './blinkyHardwareStatus'
import './LEDBlinkyPanel.css'

const BLINKY_ADVANCED_TABS_ENABLED = false
// Deliberately independent of the advanced tabs: flipping this one flag mounts
// the Cabinet Coordination surface (NaturalFitTab) without resurrecting them.
const BLINKY_CABINET_COORDINATION_ENABLED = false
const BLINKY_COORDINATION_ENABLED = BLINKY_CABINET_COORDINATION_ENABLED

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
    ...(BLINKY_COORDINATION_ENABLED
      ? [{ id: 'natural-fit', label: 'Natural Fit status', prompt: 'Show me Natural Fit status.' }]
      : []),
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

// An LED-Wiz output at zero. Drawn as-is, so a cleared cabinet reads as dark
// on screen instead of as whatever design was last published.
const LED_OUTPUT_OFF_COLOR = '#000000'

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

const BLINKY_PREVIEW_TTL_SECONDS = 10 * 60
const BLINKY_DESIGN_PHYSICAL_TRY_SECONDS = 15
const BLINKY_DESIGN_PHYSICAL_TRY_POLL_MS = 1000
const EMPTY_BLINKY_DESIGN_PHYSICAL_TRY = Object.freeze({
  status: 'idle',
  tryId: null,
  expiresAt: null,
  remainingSeconds: 0,
  error: '',
})
const isBlockedArcadePlatform = (platform) => {
  const normalized = String(platform || '').trim().toLowerCase()
  return /\bneo[\s_-]*geo\b/i.test(normalized)
    || new Set(['arcade', 'arcade mame', 'mame']).has(normalized)
}

const blinkyActionError = (error, fallback = 'Blinky action failed.') => {
  const payload = error?.payload
  const detail = error?.detail ?? payload?.detail
  const detailMessage = typeof detail === 'string'
    ? detail
    : detail?.message
  const primaryMessage = detailMessage
    || payload?.error
    || error?.error
    || error?.message
    || payload?.message
    || (detail ? JSON.stringify(detail) : '')
    || fallback
  const restoreMessage = error?.restore_message
    || payload?.restore_message
    || detail?.restore_message
  return new Error(
    restoreMessage && restoreMessage !== primaryMessage
      ? `${primaryMessage} Restore: ${restoreMessage}`
      : primaryMessage
  )
}

const blinkyDesignPhysicalTryState = (payload, previous = EMPTY_BLINKY_DESIGN_PHYSICAL_TRY) => {
  const status = String(payload?.status || '').trim().toLowerCase()
  const tryId = String(payload?.try_id || previous.tryId || '').trim() || null
  const expiresAt = String(payload?.expires_at || previous.expiresAt || '').trim() || null
  const responseRemaining = Number(payload?.remaining_seconds)
  const expiresAtMs = Date.parse(expiresAt || '')
  const remainingSeconds = Number.isFinite(responseRemaining)
    ? Math.max(0, Math.ceil(responseRemaining))
    : Number.isFinite(expiresAtMs)
      ? Math.max(0, Math.ceil((expiresAtMs - Date.now()) / 1000))
      : 0

  if (status === 'running') {
    if (!tryId) {
      return {
        ...EMPTY_BLINKY_DESIGN_PHYSICAL_TRY,
        status: 'error',
        error: 'Cabinet Try started without a try ID; its restore state cannot be controlled.',
      }
    }
    return {
      status: 'running',
      tryId,
      expiresAt,
      remainingSeconds,
      error: '',
    }
  }
  if (status === 'preparing' || status === 'starting') {
    if (!tryId) {
      return {
        ...EMPTY_BLINKY_DESIGN_PHYSICAL_TRY,
        status: 'error',
        error: 'Cabinet Try is preparing without a try ID; recheck its status before continuing.',
      }
    }
    return {
      status: 'starting',
      tryId,
      expiresAt,
      remainingSeconds,
      error: '',
    }
  }
  if (status === 'restoring') {
    if (!tryId) {
      return {
        ...EMPTY_BLINKY_DESIGN_PHYSICAL_TRY,
        status: 'error',
        error: 'Cabinet Try is restoring without a try ID; recheck its status before continuing.',
      }
    }
    return {
      status: 'restoring',
      tryId,
      expiresAt,
      remainingSeconds,
      error: '',
    }
  }
  if (status === 'restored') {
    return {
      ...EMPTY_BLINKY_DESIGN_PHYSICAL_TRY,
      status: 'restored',
    }
  }
  if (status === 'idle') return { ...EMPTY_BLINKY_DESIGN_PHYSICAL_TRY }
  if (status === 'restore_failed') {
    return {
      status: 'error',
      tryId,
      expiresAt,
      remainingSeconds,
      error: blinkyActionError(
        payload,
        'The cabinet did not return to neutral DEFAULT.'
      ).message,
    }
  }
  return {
    ...previous,
    status: 'error',
    tryId,
    expiresAt,
    remainingSeconds,
    error: blinkyActionError(payload, 'Blinky returned an unknown cabinet Try state.').message,
  }
}

const normalizeServerDesignPreference = (value) => normalizeDesignProposal({
  schema_version: 1,
  preference_id: value?.preference_id,
  scope: value?.scope,
  draft: value?.draft,
})

const serverDesignPreferenceProposals = (value) => {
  if (value?.schema_version !== 1 || !Array.isArray(value?.preferences)) return []
  return value.preferences
    .map(normalizeServerDesignPreference)
    .filter(Boolean)
}

const activeServerDesignPreferenceRecord = (value) => {
  if (
    value?.schema_version !== 1
    || !Array.isArray(value?.preferences)
    || typeof value?.active_preference_id !== 'string'
  ) return null
  return value.preferences.find(preference => (
    preference?.preference_id === value.active_preference_id
  )) || null
}

const activeServerDesignPreference = (value) => (
  normalizeServerDesignPreference(activeServerDesignPreferenceRecord(value))
)

// What the commercial engine is really running, so the visualizer can animate
// at the compiled animation's own period and stay still when nothing is live.
const activeServerDesignAnimation = (value) => {
  const animation = activeServerDesignPreferenceRecord(value)?.animation
  if (!animation || typeof animation.duration_ms !== 'number') return null
  return { durationMs: animation.duration_ms, live: animation.live === true }
}

const createBlinkyIdempotencyKey = () => {
  try {
    if (typeof globalThis.crypto?.randomUUID === 'function') {
      return globalThis.crypto.randomUUID()
    }
  } catch {
    // Browser crypto may be unavailable in a test renderer.
  }
  return `blinky-${Date.now().toString(36)}-${Math.random().toString(36).slice(2, 12)}`
}

const previewTargets = (data = {}) => {
  if (Array.isArray(data?.targets)) return data.targets.filter(Boolean)
  if (Array.isArray(data?.writes)) {
    return data.writes.map(item => item?.target).filter(Boolean)
  }
  if (data?.target_file) return [data.target_file]
  if (data?.preview?.target_file) return [data.preview.target_file]
  if (data?.platform) return [data.platform]
  if (data?.game?.title) return [data.game.title]
  return []
}

const buildBlinkyPreviewAction = ({
  action,
  data = {},
  summary,
  applyAction = 'apply',
  applyPayload,
  blockers = data?.blockers,
  warnings = data?.warnings,
  blockerCodes = data?.blocker_codes,
  recoveryAction = null,
  explain = null,
}) => {
  const normalizedBlockers = Array.isArray(blockers) ? blockers.filter(Boolean).map(String) : []
  const normalizedWarnings = Array.isArray(warnings) ? warnings.filter(Boolean).map(String) : []
  const normalizedBlockerCodes = Array.isArray(blockerCodes) ? blockerCodes.filter(Boolean).map(String) : []
  const requestId = String(action?.requestId || action?.request_id || '').trim()
  // ponytail: read-derived previews without a server token use the validated request
  // id as their UI gate; writable profile/channel previews return content-bound ids.
  const previewId = String(data?.preview_id || data?.previewId || requestId).trim()
  const expiresInSeconds = Number(data?.expires_in_seconds) || BLINKY_PREVIEW_TTL_SECONDS
  const status = normalizedBlockers.length > 0 || data?.ready === false ? 'blocked' : 'ready'
  const refreshAction = {
    ...action,
    action: 'preview',
    phase: 'preview',
    requestId,
  }

  return {
    ...action,
    action: applyAction,
    display: action?.title || action?.display || action?.description || summary,
    explain,
    payload: {
      ...(applyPayload || action?.payload || {}),
      previewId,
      preview_id: previewId,
    },
    preview: {
      status,
      requestId,
      capabilityId: action?.capabilityId,
      summary,
      previewId: status === 'ready' ? previewId : null,
      expiresAt: status === 'ready'
        ? new Date(Date.now() + expiresInSeconds * 1000).toISOString()
        : null,
      blockers: normalizedBlockers,
      blockerCodes: normalizedBlockerCodes,
      warnings: normalizedWarnings,
      affectedTargets: previewTargets(data),
      diff: data?.diff || data?.preview?.diff || '',
      writes: Array.isArray(data?.writes) ? data.writes : [],
      refreshAction,
      recoveryAction,
    },
  }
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

const TOP_PANEL_LOGICAL_IDS = new Set([
  'mouse.left',
  'mouse.right',
  'aux.1',
  'aux.2',
  BLINKY_TRACKBALL_CONTROL.id,
])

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
  const deviceDoctor = production.deviceDoctorStatus
    || production.applianceReadiness?.device_doctor
    || {}
  const doctorCommercial = deviceDoctor.commercial_ledblinky || {}
  const alternateInstallations = [
    ...(Array.isArray(doctorCommercial.alternate_installs) ? doctorCommercial.alternate_installs : []),
    ...(Array.isArray(doctorCommercial.alternate_installations) ? doctorCommercial.alternate_installations : []),
    ...(Array.isArray(deviceDoctor.alternate_installations) ? deviceDoctor.alternate_installations : []),
  ]
  const installWarnings = [
    doctorCommercial.install_warning,
    ...(Array.isArray(doctorCommercial.install_warnings) ? doctorCommercial.install_warnings : []),
    ...(Array.isArray(deviceDoctor.install_warnings) ? deviceDoctor.install_warnings : []),
  ].map(value => String(value || '').trim()).filter(Boolean)
  const alternateInstallRoots = [...new Set(
    alternateInstallations
      .map(install => String(install?.root || install?.path || '').trim())
      .filter(Boolean)
  )]
  const hasAlternateInstall = Boolean(
    doctorCommercial.multiple_installs
    || deviceDoctor.multiple_installs
    || alternateInstallations.length
  )
  const alternateInstallWarning = installWarnings[0] || (
    hasAlternateInstall
      ? `Alternate LEDBlinky installation${alternateInstallRoots.length === 1 ? '' : 's'} detected${alternateInstallRoots.length ? ` at ${alternateInstallRoots.join(', ')}` : ''}.`
      : ''
  )
  const alternateInstallDetail = alternateInstallWarning
    ? ` Warning: ${alternateInstallWarning}${/[.!?]$/.test(alternateInstallWarning) ? '' : '.'}`
    : ''
  const foreignProcessRunning = Boolean(
    commercialStatus.foreign_process_running
    || commercialStatus.foreign_running
    || doctorCommercial.foreign_process_running
    || doctorCommercial.foreign_running
    || deviceDoctor.process?.foreign_running
    || deviceDoctor.install_discovery?.foreign_running
  )
  const commercialInstallState = classifyCommercialInstallState({
    commercialReady: production.productionOperational || commercialReady,
    commercialRunning,
    gameLightingActive: commercialStatus.game_lighting_active,
    foreignProcessRunning,
  })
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

  if (commercialInstallState?.kind === 'conflict') {
    return {
      label: commercialInstallState.label,
      color: commercialInstallState.color,
      detail: `A non-canonical LEDBlinky process is running${alternateInstallRoots.length ? ` from ${alternateInstallRoots.join(', ')}` : ''}. Commercial publication is blocked until that process is stopped.${alternateInstallDetail}`
    }
  }

  if (commercialInstallState?.kind === 'ready') {
    const boardCount = production.applianceReadiness?.ledwiz?.board_count ?? 'known'
    const activeGame = commercialStatus.current_game ? ` Current game lighting: ${commercialStatus.current_game}.` : ''
    const lastCommand = commercialStatus.last_command ? ` Last LEDBlinky command: ${commercialStatus.last_command}.` : ''
    const runtimeDetail = commercialRunning
      ? 'Normal game lighting is using commercial LEDBlinky.'
      : 'The commercial engine is installed and ready to start when game lighting is requested.'
    return {
      label: commercialInstallState.label,
      color: commercialInstallState.color,
      detail: `Commercial LEDBlinky is ${commercialRunning ? 'running' : 'available'} with ${boardCount} detected LED-Wiz board${boardCount === 1 ? '' : 's'}${exportReady ? ' and a valid LEDBlinkyInputMap.xml' : ''}. Arcade Assistant direct HID output may still report simulation. ${runtimeDetail}${activeGame}${lastCommand}${alternateInstallDetail} Physical roll-call remains the final output proof.`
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
const BLINKY_HARDWARE_VALIDATION_ENABLED = false
const BLINKY_LEGACY_TABS_MOUNTED = false

const TABS = [
  ...(BLINKY_COORDINATION_ENABLED ? [{ id: 'natural-fit', label: 'Natural Fit' }] : []),
  { id: 'profiles',    label: '🎮 Game Profiles' },
  { id: 'realtime',    label: '⚡ Real-time' },
  { id: 'hardware',    label: '🔧 Hardware' },
  { id: 'layout',      label: '📐 LED Layout' },
  { id: 'calibration', label: '🎯 Calibration' },
]

// One-sentence marry-evidence status for the live ops banner, derived from the
// cabinet binding block of GET /natural-fit/status. Visible even while the
// Cabinet Coordination surface itself is dark.
const CABINET_EVIDENCE_SENTENCES = {
  ready: 'ready',
  missing: 'not created',
  repairable: 'repair available',
  unavailable: 'status unavailable',
}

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
          Look at the illuminated cabinet control, then click the matching on-screen control to record it.
          Do not press a physical cabinet button. For RGB, repeat the same on-screen click as the control
          illuminates red, then green, then blue.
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
        LOOK at the illuminated control on board {wizardState.currentBoardIndex || '?'}, port {wizardState.currentLocalPort || '?'}.
        CLICK its matching on-screen control.
      </div>
      <div style={{ color: '#9ca3af', fontSize: '12px', marginBottom: '10px' }}>
        DO NOT press the physical cabinet button. Cabinet input is intentionally kept separate from LED calibration.
        For RGB, repeat the same on-screen click as the control illuminates red → green → blue.
      </div>
      <div style={{ color: '#fbbf24', fontSize: '12px', marginBottom: '12px', fontWeight: 600 }}>
        This output will wait for your on-screen click. If no light is visible, use Skip Port explicitly.
      </div>
      {wizardState.hardwareError && (
        <div role="alert" aria-live="assertive" style={{ marginBottom: '12px', color: '#fca5a5', fontSize: '12px', fontWeight: 700 }}>
          Hardware error: {wizardState.hardwareError}
        </div>
      )}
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
        <button className="led-panel__preset-btn" onClick={() => onMapButton?.('skip')} disabled={Boolean(wizardState.hardwareError)}>Skip Port</button>
        <button className="led-panel__preset-btn" onClick={onCancel}>Cancel</button>
        {(wizardState.mappedCount || 0) > 0 && (
          <button className="led-panel__preset-btn led-panel__preset-btn--active" onClick={onComplete} disabled={Boolean(wizardState.hardwareError)}>Finish & Save</button>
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
  // Screen layout is a temporary digital-twin view. It stays separate from
  // playerCount so looking at 4P cannot rewrite a draft, profile, or cabinet
  // command. A direct operator choice outranks late startup hydration.
  const [screenPlayerCount, setScreenPlayerCount] = useState(2)
  const screenPlayerCountWasChosenRef = useRef(false)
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
  const calibrationNarrationSessionRef = useRef(0)
  const calibrationNarrationAttemptRef = useRef(0)
  const calibrationNarrationWasActiveRef = useRef(false)
  const activeCalibrationNarrationRef = useRef(null)
  const pendingNarrationKeyRef = useRef('')
  const successfulNarrationKeysRef = useRef(new Set())
  const failedNarrationKeysRef = useRef(new Set())
  const calibrationNarrationPhaseRef = useRef({ hardwareError: '', sequence: 0 })
  const [calibrationNarration, setCalibrationNarration] = useState(null)
  const [calibrationGuidanceMuted, setCalibrationGuidanceMuted] = useState(false)
  const brightnessInitialized = useRef(false)

  // ─── Tab State ──────────────────────────────────────────────────────
  const [activeTab, setActiveTab] = useState(
    BLINKY_ADVANCED_TABS_ENABLED ? 'realtime' : (BLINKY_HARDWARE_VALIDATION_ENABLED ? 'hardware' : null)
  )
  const [coordinationOpen, setCoordinationOpen] = useState(false)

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
  const [capturedDesignDraft, setCapturedDesignDraft] = useState(null)
  const [capturedDesignRevision, setCapturedDesignRevision] = useState(null)
  const [previewDesignDraft, setPreviewDesignDraft] = useState(null)
  const [previewDesignRevision, setPreviewDesignRevision] = useState(null)
  const [focusedDesignProposal, setFocusedDesignProposal] = useState(null)
  const blinkyDesignProposalFocusedRef = useRef(false)
  const blinkyDesignProposalClearTimerRef = useRef(null)
  const [serverSavedDesignProposal, setServerSavedDesignProposal] = useState(null)
  const [serverDesignPreferences, setServerDesignPreferences] = useState([])
  const [serverDesignAnimation, setServerDesignAnimation] = useState(null)
  const [includeTrackball, setIncludeTrackball] = useState(false)
  const [cabinetTry, setCabinetTry] = useState({
    ...EMPTY_BLINKY_DESIGN_PHYSICAL_TRY,
    status: 'checking',
  })
  // What the boards are flatly outputting right now, when that is something
  // other than the design: a solid paint, or dark after a stop. null means the
  // design is what the cabinet is showing, so the design is what we draw.
  const [liveOutputColor, setLiveOutputColor] = useState(null)
  const [designEffectAssignments, setDesignEffectAssignments] = useState([])
  const [designEffectCatalog, setDesignEffectCatalog] = useState(BLINKY_DESIGN_EFFECTS)
  const [designEffectCatalogMessage, setDesignEffectCatalogMessage] = useState(
    'Loading cabinet effect availability…'
  )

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
    if (cabinetPlayerCount && !screenPlayerCountWasChosenRef.current) {
      setScreenPlayerCount(cabinetPlayerCount)
    }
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

  const [cabinetEvidenceState, setCabinetEvidenceState] = useState(null)

  useEffect(() => {
    let cancelled = false

    getNaturalFitStatus()
      .then((payload) => {
        if (cancelled) return
        const binding = payload?.cabinet_bindings
        if (!binding || typeof binding !== 'object') {
          setCabinetEvidenceState('unavailable')
        } else if (binding.ready) {
          setCabinetEvidenceState('ready')
        } else if (binding.exists === false) {
          setCabinetEvidenceState('missing')
        } else {
          setCabinetEvidenceState('repairable')
        }
      })
      .catch(() => {
        if (cancelled) return
        setCabinetEvidenceState('unavailable')
      })

    getBlinkyDesignEffectsCatalog()
      .then((payload) => {
        if (cancelled) return
        const catalog = normalizeBlinkyDesignEffectCatalog(payload)
        if (!catalog) throw new Error('Blinky returned an invalid effect catalog.')
        setDesignEffectCatalog(catalog)
        setDesignEffectCatalogMessage('Installed LEDBlinky effects ready.')
      })
      .catch((error) => {
        if (cancelled) return
        setDesignEffectCatalog(BLINKY_DESIGN_EFFECTS)
        setDesignEffectCatalogMessage(
          error?.message || 'Installed effects could not be verified; publication will remain blocked.'
        )
      })

    getBlinkyDesignPreferences()
      .then((payload) => {
        if (cancelled) return
        setServerDesignPreferences(serverDesignPreferenceProposals(payload))
        setServerSavedDesignProposal(activeServerDesignPreference(payload))
        setServerDesignAnimation(activeServerDesignAnimation(payload))
        setIncludeTrackball(
          Array.isArray(payload?.available_utility_controls)
          && payload.available_utility_controls.includes(BLINKY_TRACKBALL_CONTROL.id)
        )
      })
      .catch(() => {
        if (cancelled) return
        setServerDesignPreferences([])
        setServerSavedDesignProposal(null)
        setServerDesignAnimation(null)
        setIncludeTrackball(false)
      })

    return () => {
      cancelled = true
    }
  }, [])

  // ─── Derived Colors & Buttons ───────────────────────────────────────
  const editorColors = useMemo(() => {
    const colors = panel.design.hasChanges
      ? { ...panel.IDLE_COLORS, ...panel.design.customColors }
      : panel.resolvedColors
    if (includeTrackball) return colors
    return Object.fromEntries(
      Object.entries(colors).filter(([controlId]) => controlId !== BLINKY_TRACKBALL_CONTROL.id)
    )
  }, [
    includeTrackball,
    panel.IDLE_COLORS,
    panel.design.customColors,
    panel.design.hasChanges,
    panel.resolvedColors,
  ])

  const currentButtons = useMemo(
    () => buildButtons(editorColors, playerCount),
    [editorColors, playerCount]
  )

  const runtimeVisibleColors = useMemo(() => {
    if (includeTrackball) return panel.resolvedColors
    return Object.fromEntries(
      Object.entries(panel.resolvedColors).filter(
        ([controlId]) => controlId !== BLINKY_TRACKBALL_CONTROL.id
      )
    )
  }, [includeTrackball, panel.resolvedColors])

  const runtimeVisibleButtons = useMemo(
    () => buildButtons(runtimeVisibleColors, playerCount),
    [playerCount, runtimeVisibleColors]
  )

  const compatibleDesignEffectAssignments = useMemo(
    () => reconcileDesignEffectAssignments(
      designEffectAssignments,
      playerCount,
      { includeTrackball }
    ),
    [designEffectAssignments, includeTrackball, playerCount]
  )

  const designRevision = useMemo(
    () => JSON.stringify({
      playerCount,
      includeTrackball,
      colors: panel.design.customColors,
      effects: compatibleDesignEffectAssignments,
    }),
    [compatibleDesignEffectAssignments, includeTrackball, panel.design.customColors, playerCount]
  )
  const designDraftReady = Boolean(
    capturedDesignDraft
    && capturedDesignRevision === designRevision
  )
  const designPreviewReady = Boolean(
    previewDesignDraft
    && previewDesignRevision === designRevision
  )

  useEffect(() => {
    if (capturedDesignDraft && capturedDesignRevision !== designRevision) {
      setCapturedDesignDraft(null)
      setCapturedDesignRevision(null)
    }
    if (previewDesignDraft && previewDesignRevision !== designRevision) {
      setPreviewDesignDraft(null)
      setPreviewDesignRevision(null)
    }
  }, [
    capturedDesignDraft,
    capturedDesignRevision,
    designRevision,
    previewDesignDraft,
    previewDesignRevision,
  ])

  const handleBlinkyProposalFocus = useCallback((explain) => {
    if (explain?.kind === 'blinky_design_proposal') {
      const proposal = normalizeDesignProposal(explain.designProposal)
      if (!proposal) {
        blinkyDesignProposalFocusedRef.current = false
        setFocusedDesignProposal(null)
        return
      }
      if (blinkyDesignProposalClearTimerRef.current !== null) {
        clearTimeout(blinkyDesignProposalClearTimerRef.current)
        blinkyDesignProposalClearTimerRef.current = null
      }
      blinkyDesignProposalFocusedRef.current = true
      setFocusedDesignProposal(proposal)
      setPreviewDesignDraft(null)
      setPreviewDesignRevision(null)
      return
    }

    const shouldCloseChat = blinkyDesignProposalFocusedRef.current
    blinkyDesignProposalFocusedRef.current = false
    setFocusedDesignProposal(null)
    if (shouldCloseChat) {
      blinkyDesignProposalClearTimerRef.current = setTimeout(() => {
        blinkyDesignProposalClearTimerRef.current = null
        if (!blinkyDesignProposalFocusedRef.current) setChatOpen(false)
      }, 0)
    }
  }, [])

  useEffect(() => () => {
    if (blinkyDesignProposalClearTimerRef.current !== null) {
      clearTimeout(blinkyDesignProposalClearTimerRef.current)
    }
  }, [])

  const editableDesignDraft = useMemo(
    () => captureBlinkyDesignDraft({
      colors: editorColors,
      effectAssignments: compatibleDesignEffectAssignments,
      includeTrackball,
      playerCount,
      draftId: 'visible_design_v1',
    }),
    [compatibleDesignEffectAssignments, editorColors, includeTrackball, playerCount]
  )

  const mappingPreviewColors = useMemo(
    () => colorsFromButtons(runtimeVisibleButtons),
    [runtimeVisibleButtons]
  )

  const idleVisualizerDraft = useMemo(
    () => captureBlinkyDesignDraft({
      colors: mappingPreviewColors,
      effectAssignments: [],
      playerCount,
      draftId: 'visible_idle_v1',
    }),
    [mappingPreviewColors, playerCount]
  )

  const renderState = useMemo(
    () => buildBlinkyRenderState({
      panelMode: panel.mode,
      focusedDesignProposal,
      previewDesignDraft: designPreviewReady ? previewDesignDraft : null,
      savedDesignProposal: serverSavedDesignProposal,
    }),
    [
      designPreviewReady,
      focusedDesignProposal,
      panel.mode,
      previewDesignDraft,
      serverSavedDesignProposal,
    ]
  )
  const layoutIsFrozen = ['preview-design', 'proposed-design'].includes(renderState.mode)
  const layoutEditsAuthoring = ['design', 'calibration'].includes(renderState.mode)
  const layoutIsViewOnly = !layoutIsFrozen && !layoutEditsAuthoring
  const visiblePlayerCount = layoutIsFrozen
    ? (renderState.designDraft?.player_count || playerCount)
    : layoutEditsAuthoring
      ? playerCount
      : screenPlayerCount
  const cabinetTryDraft = renderState.mode === 'preview-design'
    ? (designPreviewReady ? previewDesignDraft : null)
    : renderState.mode === 'design'
      ? editableDesignDraft
      : null
  const cabinetTryReady = Boolean(
    cabinetTryDraft
    && (
      renderState.mode === 'preview-design'
      || panel.design.hasChanges
      || designEffectAssignments.length > 0
    )
  )
  const cabinetTryLocksDesign = Boolean(
    cabinetTry.tryId
    && ['starting', 'running', 'restoring', 'error'].includes(cabinetTry.status)
  )
  const calibrationInputBlocked = (
    panel.mode === 'calibration'
    && (Boolean(panel.wizard.hardwareError) || panel.wizard.readyToFinish)
  )
  const cabinetTryReplacesLiveOutput = Boolean(
    cabinetTry.tryId
    || cabinetTry.status === 'restored'
  )

  useEffect(() => {
    if (cabinetTryReplacesLiveOutput) setLiveOutputColor(null)
  }, [cabinetTryReplacesLiveOutput])

  const visualizerState = useMemo(
    () => buildBlinkyVisualizerState({
      renderState,
      selectedColor: panel.design.selectedColor,
      paintedControlIds: Object.keys(panel.design.customColors),
      visibleDraft: renderState.designDraft
        || (renderState.mode === 'design'
          ? (designDraftReady ? capturedDesignDraft : editableDesignDraft)
          : idleVisualizerDraft),
      savedPreferences: serverDesignPreferences,
    }),
    [
      capturedDesignDraft,
      designDraftReady,
      editableDesignDraft,
      idleVisualizerDraft,
      panel.design.customColors,
      panel.design.selectedColor,
      renderState,
      serverDesignPreferences,
    ]
  )

  const previewButtonColors = useMemo(() => {
    if (renderState.mode === 'design' || renderState.mode === 'preview-design') return editorColors
    return mappingPreviewColors
  }, [editorColors, mappingPreviewColors, renderState.mode])

  useEffect(() => {
    let cancelled = false
    getBlinkyDesignPhysicalTryStatus()
      .then((payload) => {
        if (!cancelled) setCabinetTry(blinkyDesignPhysicalTryState(payload))
      })
      .catch((error) => {
        if (cancelled) return
        setCabinetTry({
          ...EMPTY_BLINKY_DESIGN_PHYSICAL_TRY,
          status: 'error',
          error: blinkyActionError(error, 'Cabinet Try status could not be checked.').message,
        })
      })
    return () => {
      cancelled = true
    }
  }, [])

  useEffect(() => {
    const shouldPoll = Boolean(
      cabinetTry.tryId
      && ['starting', 'running', 'restoring', 'error'].includes(cabinetTry.status)
    )
    if (!shouldPoll) return undefined
    let cancelled = false
    let timerId = null
    const poll = async () => {
      try {
        const payload = await getBlinkyDesignPhysicalTryStatus()
        if (!cancelled) setCabinetTry(current => blinkyDesignPhysicalTryState(payload, current))
      } catch (error) {
        if (!cancelled) {
          setCabinetTry(current => ({
            ...current,
            status: 'error',
            error: blinkyActionError(error, 'Cabinet Try status could not be refreshed.').message,
          }))
        }
      }
      if (!cancelled) {
        timerId = setTimeout(poll, BLINKY_DESIGN_PHYSICAL_TRY_POLL_MS)
      }
    }
    timerId = setTimeout(poll, BLINKY_DESIGN_PHYSICAL_TRY_POLL_MS)
    return () => {
      cancelled = true
      if (timerId !== null) clearTimeout(timerId)
    }
  }, [cabinetTry.status, cabinetTry.tryId])

  const handleStartCabinetTry = useCallback(async () => {
    if (!cabinetTryReady || !cabinetTryDraft) {
      showToast('Finish a current design or freeze its screen preview before trying it on the cabinet.', 'error')
      return
    }

    setCabinetTry({
      ...EMPTY_BLINKY_DESIGN_PHYSICAL_TRY,
      status: 'starting',
    })

    try {
      const statusPayload = await getBlinkyDesignPhysicalTryStatus()
      const currentState = blinkyDesignPhysicalTryState(statusPayload)
      if (
        currentState.tryId
        && ['starting', 'running', 'restoring', 'error'].includes(currentState.status)
      ) {
        setCabinetTry(currentState)
        showToast(
          currentState.status === 'error'
            ? currentState.error
            : 'An existing cabinet Try is still active; its Stop control has been restored.',
          currentState.status === 'error' ? 'error' : 'info'
        )
        return
      }
      if (!['idle', 'restored'].includes(currentState.status)) {
        setCabinetTry(currentState)
        showToast(currentState.error || 'Cabinet Try status must be resolved before starting.', 'error')
        return
      }
    } catch (error) {
      const message = blinkyActionError(
        error,
        'Cabinet Try status could not be confirmed, so no new Try was started.'
      ).message
      setCabinetTry({
        ...EMPTY_BLINKY_DESIGN_PHYSICAL_TRY,
        status: 'error',
        error: message,
      })
      showToast(message, 'error')
      return
    }

    try {
      const payload = await startBlinkyDesignPhysicalTry({
        draft: cabinetTryDraft,
        durationSeconds: BLINKY_DESIGN_PHYSICAL_TRY_SECONDS,
      })
      const nextState = blinkyDesignPhysicalTryState(payload)
      if (
        !nextState.tryId
        || !['starting', 'running', 'restoring'].includes(nextState.status)
      ) {
        const message = nextState.error || 'Cabinet Try did not start.'
        setCabinetTry({
          ...nextState,
          status: 'error',
          error: message,
        })
        showToast(message, 'error')
        return
      }
      setCabinetTry(nextState)
      showToast(
        'Cabinet Try started for 15 seconds. It will return to neutral DEFAULT; nothing was published.',
        'info'
      )
    } catch (startError) {
      const startMessage = blinkyActionError(
        startError,
        'Cabinet Try start did not return a clear result.'
      ).message
      try {
        const statusPayload = await getBlinkyDesignPhysicalTryStatus()
        const recoveredState = blinkyDesignPhysicalTryState(statusPayload)
        if (
          recoveredState.tryId
          && ['starting', 'running', 'restoring'].includes(recoveredState.status)
        ) {
          setCabinetTry(recoveredState)
          showToast(
            'Cabinet Try start response was unclear, but its active Try and Stop control were recovered.',
            'warning'
          )
          return
        }
        if (recoveredState.tryId && recoveredState.status === 'error') {
          setCabinetTry(recoveredState)
          showToast(recoveredState.error, 'error')
          return
        }
        setCabinetTry({
          ...EMPTY_BLINKY_DESIGN_PHYSICAL_TRY,
          status: 'error',
          error: startMessage,
        })
        showToast(startMessage, 'error')
      } catch {
        const returnedState = startError?.payload
          ? blinkyDesignPhysicalTryState(startError.payload)
          : null
        const message = returnedState?.tryId
          ? `${startMessage} Stop remains available for the returned try ID.`
          : `${startMessage} Its outcome is unknown; recheck cabinet Try status before starting again.`
        setCabinetTry({
          ...(returnedState || EMPTY_BLINKY_DESIGN_PHYSICAL_TRY),
          status: 'error',
          error: message,
        })
        showToast(message, 'error')
      }
    }
  }, [cabinetTryDraft, cabinetTryReady, showToast])

  const handleStopCabinetTry = useCallback(async () => {
    if (!cabinetTry.tryId) {
      showToast('Cabinet Try has no active try ID to stop.', 'error')
      return
    }

    const tryId = cabinetTry.tryId
    setCabinetTry(current => ({ ...current, status: 'restoring', error: '' }))
    try {
      const payload = await stopBlinkyDesignPhysicalTry(tryId)
      const nextState = blinkyDesignPhysicalTryState(payload, cabinetTry)
      if (
        nextState.tryId
        && ['starting', 'running', 'restoring'].includes(nextState.status)
      ) {
        setCabinetTry({ ...nextState, status: 'restoring' })
        showToast('Cabinet Try is returning to neutral DEFAULT.', 'info')
        return
      }
      if (nextState.status === 'idle') {
        const message = payload?.restore_message
          || 'No matching cabinet Try was active, so no neutral DEFAULT restore is claimed.'
        setCabinetTry({ ...EMPTY_BLINKY_DESIGN_PHYSICAL_TRY })
        showToast(message, 'warning')
        return
      }
      if (nextState.status !== 'restored') {
        throw new Error(
          nextState.error || 'The cabinet did not confirm its return to neutral DEFAULT.'
        )
      }
      setCabinetTry({
        ...EMPTY_BLINKY_DESIGN_PHYSICAL_TRY,
        status: 'restored',
      })
      showToast('Cabinet returned to neutral DEFAULT. Nothing was published.', 'success')
    } catch (error) {
      const message = blinkyActionError(error, 'Cabinet could not be returned to neutral DEFAULT.').message
      setCabinetTry(current => ({
        ...current,
        status: 'error',
        tryId,
        error: message,
      }))
      showToast(message, 'error')
    }
  }, [cabinetTry, showToast])

  const handleTryDesign = useCallback(() => {
    try {
      const draft = captureBlinkyDesignDraft({
        colors: editorColors,
        effectAssignments: compatibleDesignEffectAssignments,
        includeTrackball,
        playerCount,
      })
      setCapturedDesignDraft(null)
      setCapturedDesignRevision(null)
      setPreviewDesignDraft(draft)
      setPreviewDesignRevision(designRevision)
      showToast(
        'On-screen preview ready. Cabinet lights were not changed; use Try on cabinet for a 15-second demo that returns to neutral DEFAULT.',
        'info'
      )
    } catch (error) {
      showToast(error?.message || 'The current design could not be previewed.', 'error')
    }
  }, [
    compatibleDesignEffectAssignments,
    designRevision,
    editorColors,
    includeTrackball,
    playerCount,
    showToast,
  ])

  const handleBackToEditing = useCallback(() => {
    setPreviewDesignDraft(null)
    setPreviewDesignRevision(null)
    showToast('Preview closed. Your painted design is unchanged.', 'info')
  }, [showToast])

  const handleUseWithBlinky = useCallback(() => {
    if (!designPreviewReady || !previewDesignDraft) {
      showToast('Preview this design before choosing where Blinky should use it.', 'error')
      return
    }
    setCapturedDesignDraft(previewDesignDraft)
    setCapturedDesignRevision(designRevision)
    setPreviewDesignDraft(null)
    setPreviewDesignRevision(null)
    setChatOpen(true)
    showToast('Preview captured. Tell Blinky which game or platform should use it.', 'success')
  }, [designPreviewReady, designRevision, previewDesignDraft, showToast])

  useEffect(() => {
    const saved = normalizeDesignProposal(serverSavedDesignProposal)
    if (saved) setPlayerCount(saved.draft.player_count)
    if (saved && !screenPlayerCountWasChosenRef.current) {
      setScreenPlayerCount(saved.draft.player_count)
    }
  }, [serverSavedDesignProposal])

  const handleDesignToggle = useCallback(() => {
    if (panel.mode !== 'design') {
      const saved = normalizeDesignProposal(serverSavedDesignProposal)
      // Unsaved paint outranks the saved design. Loading the server copy over
      // it silently is how a stale saved effect kept resurrecting into the
      // editor and destroying work in progress; the editor now only starts
      // from the saved design when there is nothing to lose, and says which
      // of the two it did.
      const hasUnsavedWork = panel.design.hasChanges || designEffectAssignments.length > 0
      if (saved && !hasUnsavedWork) {
        const savedColors = Object.fromEntries(
          saved.draft.controls.map(control => [control.control_id, control.color])
        )
        panel.design.replaceCustomColors(savedColors, null, { silent: true })
        setDesignEffectAssignments(saved.draft.effect_assignments)
        setPlayerCount(saved.draft.player_count)
        showToast('Editor loaded from the saved cabinet design.', 'info')
      } else if (saved && hasUnsavedWork) {
        showToast('Keeping your unsaved paint; the saved cabinet design was not loaded over it.', 'info')
      }
    }
    setPreviewDesignDraft(null)
    setPreviewDesignRevision(null)
    panel.toggleDesign()
  }, [
    designEffectAssignments,
    panel.design,
    panel.mode,
    panel.toggleDesign,
    serverSavedDesignProposal,
    showToast,
  ])

  useEffect(() => {
    setDesignEffectAssignments((current) => (
      reconcileDesignEffectAssignments(current, playerCount, { includeTrackball })
    ))
  }, [includeTrackball, playerCount])

  const handleApplyDesignEffect = useCallback((effectId, targetId) => {
    try {
      setDesignEffectAssignments((current) => applyBlinkyDesignEffect(current, {
        effectId,
        targetId,
        playerCount,
        includeTrackball,
      }))
      setCapturedDesignDraft(null)
      setCapturedDesignRevision(null)
      setPreviewDesignDraft(null)
      setPreviewDesignRevision(null)
    } catch (error) {
      showToast(error?.message || 'That effect could not be attached to this design.', 'error')
    }
  }, [includeTrackball, playerCount, showToast])

  const handlePlayerLayoutChange = useCallback((event) => {
    const nextPlayerCount = Number(event.target.value)
    if (layoutIsFrozen) return
    if (!layoutEditsAuthoring) {
      screenPlayerCountWasChosenRef.current = true
      setScreenPlayerCount(nextPlayerCount)
      return
    }
    setDesignEffectAssignments((current) => (
      reconcileDesignEffectAssignments(current, nextPlayerCount, { includeTrackball })
    ))
    setCapturedDesignDraft(null)
    setCapturedDesignRevision(null)
    setPreviewDesignDraft(null)
    setPreviewDesignRevision(null)
    setPlayerCount(nextPlayerCount)
  }, [includeTrackball, layoutEditsAuthoring, layoutIsFrozen])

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
    deviceDoctorStatus,
    productionOperational,
    exportStatus,
  }), [applianceReadiness, connection, deviceDoctorStatus, exportStatus, productionOperational])
  const currentProfileSummary = useMemo(() => summarizePreview(profilePreview), [profilePreview])
  const usesDesignContext = designDraftReady
    || ['design', 'preview-design', 'proposed-design', 'saved-design'].includes(renderState.mode)

  const blinkyContextAssembler = useCallback(() => {
    const snapshot = {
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
      visualizerState,
      designDraft: designDraftReady ? capturedDesignDraft : null,
    }
    if (usesDesignContext) return assembleBlinkyDesignContext(snapshot)
    return assembleBlinkyContext(snapshot)
  }, [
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
    capturedDesignDraft,
    designDraftReady,
    usesDesignContext,
    visualizerState,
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
    isLoading: panel.wizard.isLoading,
    hardwareError: panel.wizard.hardwareError,
    guidance: panel.wizard.guidance,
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
      try {
        await panel.wizard.cancelWizard()
        panel.enterIdle()
      } catch {
        // cancelWizard already reports the clear failure; stay in calibration.
      }
      return
    }
    setActiveTab('calibration')
    await panel.toggleCalibration()
  }, [panel])

  const handleFinishCalibration = useCallback(async () => {
    try {
      const result = await panel.wizard.finishWizard()
      if (result?.status === 'complete') panel.enterIdle()
    } catch {
      // finishWizard keeps the review and reports either rollback or recovery state.
    }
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

  const rememberCurrentDesignForGame = useCallback(async ({
    dryRun = !rememberGamePreview,
    options = {},
    quiet = false,
    throwOnError = false,
    requestOverride = null,
    previewId = null,
  } = {}) => {
    setIsRememberingGameDesign(true)
    try {
      const targetGame = requestOverride
        ? {
            id: requestOverride.gameId,
            title: requestOverride.profile?.metadata?.target_game_title || requestOverride.profile?.game || 'Unknown',
            platform: requestOverride.profile?.metadata?.target_platform || 'Unknown',
            rom_name: requestOverride.profile?.metadata?.target_rom || null,
          }
        : await resolveDesignTargetGame()
      const request = requestOverride || buildRememberGameDesignRequest(targetGame, { dryRun })
      const confirmationPreviewId = previewId || rememberGamePreview?.preview_id
      const confirming = !dryRun && confirmationPreviewId
      const result = await rememberLEDDesignForGame(request, {
        ...options,
        userProfileId: activeUserProfile.id,
        userProfileName: activeUserProfile.name,
        previewId: confirming ? confirmationPreviewId : undefined,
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

  // Whether a published effect is actually running changes every time we touch
  // the hardware. The visualizer animates from this answer, so a stale one
  // leaves the panel sweeping buttons the boards have already stopped.
  const refreshDesignAnimation = useCallback(async () => {
    try {
      setServerDesignAnimation(activeServerDesignAnimation(await getBlinkyDesignPreferences()))
    } catch {
      // If we cannot confirm an effect is live, do not keep claiming it is.
      setServerDesignAnimation(null)
    }
  }, [])

  const runSafeTest = useCallback(async () => {
    setIsTesting(true)
    try {
      const result = await testAllLEDs({ durationMs: 1500 })
      // The channel sweep ends on an all-off, so the cabinet finishes dark.
      setLiveOutputColor(LED_OUTPUT_OFF_COLOR)
      showToast(result?.message || 'LED test queued', connection.simulationMode ? 'warning' : 'success')
    } catch (err) {
      showToast(err?.error || err?.detail || err?.message || 'Failed to run LED test', 'error')
    } finally {
      setIsTesting(false)
      await refreshDesignAnimation()
    }
  }, [connection.simulationMode, refreshDesignAnimation, showToast])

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
      // The boards are now one flat colour. Say that on screen too.
      setLiveOutputColor(nextColor)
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
      await refreshDesignAnimation()
    }
  }, [connection.simulationMode, panel.design, refreshDesignAnimation, showToast])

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
      // An effect is not a flat output; the design underneath is what shows.
      setLiveOutputColor(null)
      showToast(result?.message || `Effect queued: ${testEffect}`, connection.simulationMode ? 'warning' : 'success')
    } catch (err) {
      showToast(err?.error || err?.detail || err?.message || 'Failed to run LED effect', 'error')
    } finally {
      setIsRunningEffect(false)
      await refreshDesignAnimation()
    }
  }, [applySolidColor, connection.simulationMode, panel.design.selectedColor, refreshDesignAnimation, showToast, testEffect])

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
      // Every mapped output is at zero, so the cabinet is dark, not designed.
      setLiveOutputColor(LED_OUTPUT_OFF_COLOR)
      showToast(
        result?.warning || result?.message || 'Effects stopped and all LED outputs cleared.',
        result?.warning ? 'warning' : 'success'
      )
    } catch (err) {
      showToast(err?.error || err?.detail || err?.message || 'Failed to stop LED effects', 'error')
    } finally {
      setIsStoppingEffects(false)
      await refreshDesignAnimation()
    }
  }, [refreshDesignAnimation, showToast])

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
      previewRequired: true,
    }
    const requireReadyPreview = () => {
      const previewId = payload?.previewId || payload?.preview_id
      if (!previewId || action?.preview?.status !== 'ready') {
        throw new Error('Apply blocked: refresh and review a successful preview first.')
      }
    }

    try {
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
        const profilePayload = payload?.profile || buildPayload()
        const data = await previewLEDProfile(profilePayload)
        const summary = data?.summary || `Profile preview ready for ${data?.profile_name || profilePayload.profile_name}.`
        const missingButtons = Array.isArray(data?.missing_buttons) ? data.missing_buttons : []
        const blockers = missingButtons.length > 0
          ? [`Missing LED mappings: ${missingButtons.join(', ')}`]
          : []
        return {
          role: 'system',
          message: summary,
          preview: data,
          pendingAction: buildBlinkyPreviewAction({
            action,
            data,
            summary,
            applyPayload: { ...payload, profile: profilePayload },
            blockers,
          }),
        }
      }
      if (actionName === 'apply') {
        if (mode === 'voice' && !voiceConfirmed) {
          return { role: 'system', message: 'Voice mode needs a second confirmation before saving that lighting change.' }
        }
        requireReadyPreview()
        const data = await applyLEDProfile({
          ...(payload?.profile || buildPayload()),
          preview_id: payload?.previewId || payload?.preview_id,
          dry_run: false,
        }, confirmedWriteOptions)
        if (!['applied', 'no_changes'].includes(data?.status)) {
          throw new Error(
            data?.message || `The backend did not confirm the reviewed profile was applied (${data?.status || 'unknown status'}).`
          )
        }
        return {
          role: 'system',
          message: data?.message || (data?.status === 'no_changes'
            ? 'The reviewed LED profile already matches the saved configuration.'
            : 'LED profile applied.'),
        }
      }
    }
    if (capabilityId === 'led.channel.apply') {
      if (actionName === 'preview') {
        const channelPayload = payload?.channels || payload
        const data = await previewLEDChannels(channelPayload)
        const summary = data?.summary || `Channel preview ready for ${data?.total_channels ?? 'the requested'} mapping(s).`
        const unknownLogical = Array.isArray(data?.unknown_logical) ? data.unknown_logical : []
        const unmapped = Array.isArray(data?.unmapped) ? data.unmapped : []
        const blockers = unknownLogical.length > 0
          ? [`Unknown logical LED mappings: ${unknownLogical.join(', ')}`]
          : []
        const warnings = unmapped.length > 0
          ? [`Unmapped cabinet controls remain: ${unmapped.join(', ')}`]
          : []
        return {
          role: 'system',
          message: summary,
          preview: data,
          pendingAction: buildBlinkyPreviewAction({
            action,
            data,
            summary,
            applyPayload: { ...payload, channels: channelPayload },
            blockers,
            warnings,
          }),
        }
      }
      if (actionName === 'apply') {
        if (mode === 'voice' && !voiceConfirmed) {
          return { role: 'system', message: 'Voice mode needs a second confirmation before saving that lighting change.' }
        }
        requireReadyPreview()
        const channelPayload = payload?.channels || payload
        const data = await applyLEDChannels({
          ...channelPayload,
          preview_id: payload?.previewId || payload?.preview_id,
          dry_run: false,
        }, confirmedWriteOptions)
        if (!['applied', 'no_changes'].includes(data?.status)) {
          throw new Error(
            data?.message || `The backend did not confirm the reviewed channel map was applied (${data?.status || 'unknown status'}).`
          )
        }
        return {
          role: 'system',
          message: data?.message || (data?.status === 'no_changes'
            ? 'The reviewed channel map already matches the saved configuration.'
            : 'Channel mapping applied.'),
        }
      }
      if (actionName === 'delete') {
        if (mode === 'voice' && !voiceConfirmed) {
          return { role: 'system', message: 'Voice mode needs a second confirmation before deleting a channel mapping.' }
        }
        requireReadyPreview()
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
        const summary = data?.message || 'Game lighting preview ready. Review before publishing.'
        return {
          role: 'system',
          message: summary,
          preview: data,
          pendingAction: buildBlinkyPreviewAction({
            action,
            data,
            summary,
            applyPayload: { ...payload, gameId, profileName: selectedProfileName },
          }),
        }
      }
      if (actionName === 'apply') {
        if (mode === 'voice' && !voiceConfirmed) {
          return { role: 'system', message: 'Voice mode needs a second confirmation before saving a game-profile binding.' }
        }
        requireReadyPreview()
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
        const { result, targetGame, request } = await rememberCurrentDesignForGame({
          dryRun: true,
          options: confirmedWriteOptions,
          quiet: true,
          throwOnError: true,
        })
        const summary = result?.message || `LED design preview ready for ${targetGame.title}. Review before applying.`
        return {
          role: 'system',
          message: summary,
          preview: result,
          pendingAction: buildBlinkyPreviewAction({
            action,
            data: result,
            summary,
            applyPayload: { ...payload, rememberRequest: request },
          }),
        }
      }
      if (actionName === 'apply') {
        if (mode === 'voice' && !voiceConfirmed) {
          return { role: 'system', message: 'Voice mode needs a second confirmation before remembering this game lighting.' }
        }
        requireReadyPreview()
        const { result, targetGame } = await rememberCurrentDesignForGame({
          dryRun: false,
          options: confirmedWriteOptions,
          quiet: true,
          throwOnError: true,
          requestOverride: payload?.rememberRequest,
          previewId: payload?.previewId || payload?.preview_id,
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
        if (isBlockedArcadePlatform(platformPayload.platform)) {
          const summary = 'Neo Geo and MAME bulk platform previews are blocked because platform schemes support console games on the OTHER lane only.'
          return {
            role: 'system',
            message: summary,
            pendingAction: buildBlinkyPreviewAction({
              action,
              data: { ready: false },
              summary,
              applyPayload: platformPayload,
              blockers: [summary],
            }),
          }
        }
        const data = await previewLEDPlatformScheme(platformPayload)
        const summary = data?.message || 'Platform lighting preview ready. Review every ROM before publishing.'
        return {
          role: 'system',
          message: summary,
          preview: data,
          pendingAction: buildBlinkyPreviewAction({
            action,
            data,
            summary,
            applyPayload: platformPayload,
          }),
        }
      }
      if (actionName === 'apply') {
        if (mode === 'voice' && !voiceConfirmed) {
          return { role: 'system', message: 'Voice mode needs a second confirmation before publishing platform lighting.' }
        }
        requireReadyPreview()
        const data = await applyLEDPlatformScheme({
          ...platformPayload,
          preview_id: payload?.previewId || payload?.preview_id,
        }, confirmedWriteOptions)
        return { role: 'system', message: data?.message || 'Platform lighting was published to commercial LEDBlinky.' }
      }
    }
    if (capabilityId === 'led.design.commercial.publish') {
      if (payload?.operation !== 'publish_design_commercial') {
        throw new Error('Commercial design preview rejected: unsupported operation.')
      }
      const proposal = normalizeDesignProposal(payload?.design_proposal)
      if (!proposal || proposal.schema_version !== 2) {
        throw new Error('Commercial design preview rejected: malformed proposal.')
      }
      const draft = proposal.draft
      const effectCount = draft.effect_assignments.length
      const summary = `Proposed ${proposal.scope.label} design for ${draft.player_count} players, ${draft.controls.length} cabinet controls, and ${effectCount} effect group${effectCount === 1 ? '' : 's'}.`

      if (actionName === 'preview') {
        const data = await previewBlinkyDesignPublication({
          request_id: action?.requestId || action?.request_id,
          proposal,
        })
        if (
          data?.status !== 'ready'
          || typeof data?.preview_id !== 'string'
          || typeof data?.preview_token !== 'string'
          || typeof data?.preview_digest !== 'string'
          || typeof data?.confirmation_token !== 'string'
        ) {
          throw new Error('Commercial design preview did not return complete review proofs.')
        }
        const changes = Array.isArray(data?.changes) ? data.changes : []
        const diff = [
          ...draft.controls.map(control => `${control.legend_label}: ${control.color}`),
          ...draft.effect_assignments.map(assignment => (
            `${assignment.target_id}: ${assignment.effect_id} (${assignment.control_ids.length} controls)`
          )),
          ...changes.map(change => `WRITE ${change.target}`),
        ].join('\n')
        const previewData = {
          ...data,
          ready: true,
          targets: changes.map(change => change?.target).filter(Boolean),
          diff,
          writes: changes.map(change => ({
            target: change?.target,
            summary: change?.kind || 'commercial LEDBlinky publication',
          })),
        }
        return {
          role: 'system',
          message: `${summary} Review the same visualizer before confirming the commercial write.`,
          preview: previewData,
          suppressAssistantSpeech: true,
          pendingAction: buildBlinkyPreviewAction({
            action,
            data: previewData,
            summary,
            applyPayload: {
              operation: 'publish_design_commercial',
              design_proposal: proposal,
              preview_token: data.preview_token,
              preview_digest: data.preview_digest,
              confirmation_token: data.confirmation_token,
              idempotency_key: createBlinkyIdempotencyKey(),
            },
            explain: {
              kind: 'blinky_design_proposal',
              designProposal: proposal,
            },
          }),
        }
      }

      if (actionName === 'apply') {
        if (mode === 'voice' && !voiceConfirmed) {
          return {
            role: 'system',
            message: 'Voice mode needs a second confirmation before publishing that design.',
            suppressAssistantSpeech: true,
          }
        }
        requireReadyPreview()
        const result = await applyBlinkyDesignPublication({
          preview_id: payload?.previewId || payload?.preview_id,
          preview_token: payload?.preview_token,
          preview_digest: payload?.preview_digest,
          confirmation_token: payload?.confirmation_token,
          idempotency_key: payload?.idempotency_key,
        }, confirmedWriteOptions)
        if (!['applied', 'applied_degraded', 'already_applied'].includes(result?.status)) {
          throw new Error('Commercial LEDBlinky publication did not report a durable result.')
        }

        const savedProposal = normalizeDesignProposal(proposal)
        setServerSavedDesignProposal(savedProposal)
        setServerDesignPreferences((current) => [
          ...current.filter(item => item.preference_id !== savedProposal.preference_id),
          savedProposal,
        ])
        setCapturedDesignDraft(null)
        setCapturedDesignRevision(null)
        setPreviewDesignDraft(null)
        setPreviewDesignRevision(null)
        panel.enterIdle()
        // The published design now owns the boards, so no flat output overrides it.
        setLiveOutputColor(null)
        // A Confirm may have just started an effect; read back whether it did.
        await refreshDesignAnimation()
        const resultMessage = result?.message || `Saved ${proposal.scope.label} to commercial LEDBlinky.`
        const nextAction = String(result?.next_action || '').trim()
        const visibleResultMessage = nextAction
          ? `${resultMessage} Next: ${nextAction}`
          : resultMessage
        showToast(
          visibleResultMessage,
          result?.status === 'applied_degraded' ? 'warning' : 'success'
        )
        return {
          role: 'system',
          message: visibleResultMessage,
          suppressAssistantSpeech: true,
        }
      }
    }
    if (capabilityId === 'led.natural_fit.collection.apply') {
      if (!BLINKY_COORDINATION_ENABLED) {
        throw new Error('Cabinet Coordination is not enabled in this cabinet build.')
      }
      const presetId = payload?.preset_id || payload?.presetId
      if (actionName === 'preview') {
        const data = await previewNaturalFit({ presetId })
        const planned = Number(data?.matching_game_count ?? data?.summary?.planned ?? data?.plans?.length ?? 0)
        const blockerCodes = Array.isArray(data?.blocker_codes) ? data.blocker_codes : []
        const needsCabinetMarry = blockerCodes.some(code => (
          code === 'cabinet_binding_missing' || code === 'cabinet_binding_not_ready'
        ))
        const summary = typeof data?.summary === 'string'
          ? data.summary
          : data?.ready
            ? `Natural Fit preview is ready for ${planned} Neo Geo MVS game(s): both players map A/B/C/D to buttons 4/5/6/8 with red/yellow/green/blue lighting.`
            : `Natural Fit preview is blocked for ${planned} Neo Geo MVS game(s). The proposed both-player layout is A/B/C/D on buttons 4/5/6/8 with red/yellow/green/blue lighting.`
        return {
          role: 'system',
          message: summary,
          preview: data,
          pendingAction: buildBlinkyPreviewAction({
            action,
            data,
            summary,
            applyPayload: { preset_id: presetId },
            blockers: data?.blockers,
            blockerCodes,
            warnings: data?.warnings,
            recoveryAction: needsCabinetMarry
              ? {
                  type: 'open_natural_fit',
                  label: 'OPEN NATURAL FIT',
                  message: 'Opened Natural Fit. Complete cabinet marry proof and Chuck reconciliation, then reopen Blinky and Refresh Preview.',
                }
              : null,
          }),
        }
      }
      if (actionName === 'apply') {
        if (mode === 'voice' && !voiceConfirmed) {
          return { role: 'system', message: 'Voice mode needs a second confirmation before saving the Neo Geo controls and lighting preset.' }
        }
        requireReadyPreview()
        const data = await applyNaturalFit(
          payload?.previewId || payload?.preview_id,
          confirmedWriteOptions
        )
        if (!['applied', 'no_changes'].includes(data?.status)) {
          throw new Error(
            data?.message || `The backend did not confirm the reviewed Natural Fit transaction (${data?.status || 'unknown status'}).`
          )
        }
        return {
          role: 'system',
          message: data?.warning || data?.message || (
            data?.status === 'no_changes'
              ? 'The reviewed Neo Geo controls and lighting already match the saved configuration. Physical verification is still required.'
              : `Applied the reviewed Neo Geo controls-and-lighting transaction to ${data?.plans_applied ?? 'the selected'} game(s). Physical verification is still required.`
          ),
        }
      }
    }
    if (capabilityId === 'led.blinky_export.sync') {
      if (actionName === 'read' || actionName === 'preview') {
        const data = await getLEDBlinkyExportStatus()
        setExportStatus(data)
        const summary = `Export preview: JSON ${data?.json_exists ? 'present' : 'missing'}, XML ${data?.xml_exists ? 'present' : 'missing'}. Confirm before syncing.`
        const blockers = [
          ...(!data?.json_exists ? ['The source LED mapping JSON is missing.'] : []),
          ...(data?.validation && data.validation.valid === false ? ['The current LEDBlinky export is not valid.'] : []),
        ]
        return {
          role: 'system',
          message: summary,
          preview: data,
          pendingAction: actionName === 'preview'
            ? buildBlinkyPreviewAction({
                action,
                data,
                summary,
                applyAction: 'sync',
                applyPayload: payload,
                blockers,
              })
            : undefined,
        }
      }
      if (actionName === 'sync') {
        if (mode === 'voice' && !voiceConfirmed) {
          return { role: 'system', message: 'Voice mode needs a second confirmation before syncing LEDBlinky export files.' }
        }
        requireReadyPreview()
        const data = await syncLEDBlinkyExport(confirmedWriteOptions)
        if (data?.success === false) {
          throw new Error(data?.error || data?.detail || 'LEDBlinky export sync failed.')
        }
        const refreshed = await getLEDBlinkyExportStatus().catch(() => null)
        if (refreshed) setExportStatus(refreshed)
        return { role: 'system', message: `LEDBlinky export synced: ${data?.mappings_count || 0} mapping(s).` }
      }
    }
    if (capabilityId === 'led.device_doctor.repair') {
      if (actionName === 'preview') {
        const data = await getLEDDeviceDoctorStatus()
        setDeviceDoctorStatus(data)
        const summary = data?.repair_available
          ? `${data.summary || 'Device Doctor repair is available.'} Confirm before repair runs.`
          : data?.next_action || 'Device Doctor repair is not available.'
        return {
          role: 'system',
          message: summary,
          preview: data,
          pendingAction: buildBlinkyPreviewAction({
            action,
            data,
            summary,
            applyAction: 'repair',
            applyPayload: payload,
            blockers: data?.repair_available ? [] : [summary],
          }),
        }
      }
      if (actionName === 'repair') {
        if (mode === 'voice' && !voiceConfirmed) {
          return { role: 'system', message: 'Voice mode needs a second confirmation before running Device Doctor repair.' }
        }
        requireReadyPreview()
        const data = await repairLEDDeviceDoctor(confirmedWriteOptions)
        if (data?.success === false) {
          throw new Error(data?.error || data?.detail || data?.status || 'Device Doctor repair failed.')
        }
        setDeviceDoctorRepairResult(data)
        const refreshed = await getLEDDeviceDoctorStatus().catch(() => null)
        if (refreshed) setDeviceDoctorStatus(refreshed)
        return { role: 'system', message: 'Device Doctor repair completed and validation ran.' }
      }
    }

    throw new Error(`Unsupported Blinky capability action: ${capabilityId || 'missing capability'}`)
    } catch (error) {
      throw blinkyActionError(error, `Blinky could not ${actionName} ${capabilityId || 'that action'}.`)
    }
  }, [
    activeUserProfile,
    buildPayload,
    gameBindings.selectedGame,
    panel.enterIdle,
    refreshDesignAnimation,
    rememberCurrentDesignForGame,
    selectedStoredProfile,
    showToast,
  ])

  const handleBlinkyPreviewRecovery = useCallback(async (recoveryAction) => {
    if (recoveryAction?.type !== 'open_natural_fit') {
      throw new Error('Unsupported Blinky recovery workflow.')
    }
    if (!BLINKY_COORDINATION_ENABLED) {
      throw new Error('Cabinet Coordination is not enabled in this cabinet build.')
    }
    setCoordinationOpen(true)
    setChatOpen(false)
  }, [])

  const shouldAutoExecuteBlinkyCapability = useCallback((action) => {
    if (action?.type !== 'blinky_capability_action') return false
    const capabilityId = String(action?.capabilityId || '').trim()
    const actionName = String(action?.action || '').trim().toLowerCase()
    if (capabilityId === 'led.natural_fit.collection.apply' && !BLINKY_COORDINATION_ENABLED) {
      return false
    }
    const previewSafe = new Set([
      'led.profile.apply',
      'led.channel.apply',
      'led.game_profile.apply',
      'led.design.remember_game',
      'led.platform_scheme.apply',
      'led.natural_fit.collection.apply',
      'led.blinky_export.sync',
      'led.device_doctor.repair',
    ])
    if (actionName === 'preview' && previewSafe.has(capabilityId)) return true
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
    if (panel.mode !== 'design') panel.toggleDesign()
  }, [panel.mode, panel.toggleDesign])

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
    if (!brightnessInitialized.current) {
      brightnessInitialized.current = true
      return undefined
    }
    const timer = setTimeout(() => {
      setLEDBrightness(brightness).catch(() => {})
    }, 200)
    return () => clearTimeout(timer)
  }, [brightness])

  const resetCalibrationNarration = useCallback((stopCurrent = false) => {
    calibrationNarrationSessionRef.current += 1
    calibrationNarrationAttemptRef.current += 1
    activeCalibrationNarrationRef.current = null
    pendingNarrationKeyRef.current = ''
    successfulNarrationKeysRef.current.clear()
    failedNarrationKeysRef.current.clear()
    calibrationNarrationPhaseRef.current = { hardwareError: '', sequence: 0 }
    setCalibrationNarration(null)
    setCalibrationGuidanceMuted(false)
    panel.wizard.setVoiceWarning('')
    if (stopCurrent) stopBlinkySpeaking()
  }, [panel.wizard.setVoiceWarning])

  const speakCalibrationNarration = useCallback((narration, { manual = false } = {}) => {
    if (!narration || calibrationGuidanceMuted) return Promise.resolve()

    const { key, text } = narration
    if (!manual && (
      pendingNarrationKeyRef.current === key
      || successfulNarrationKeysRef.current.has(key)
      || failedNarrationKeysRef.current.has(key)
    )) {
      return Promise.resolve()
    }

    const attempt = calibrationNarrationAttemptRef.current + 1
    calibrationNarrationAttemptRef.current = attempt
    pendingNarrationKeyRef.current = key
    if (manual) {
      successfulNarrationKeysRef.current.delete(key)
      failedNarrationKeysRef.current.delete(key)
    }
    panel.wizard.setVoiceWarning('')

    return speakAsBlinky(text, {
      allowRapidRepeat: true,
      manageSpeakingSignal: false,
    })
      .then(() => {
        if (calibrationNarrationAttemptRef.current !== attempt) return
        if (activeCalibrationNarrationRef.current?.key !== key) return
        pendingNarrationKeyRef.current = ''
        successfulNarrationKeysRef.current.add(key)
        failedNarrationKeysRef.current.delete(key)
        panel.wizard.setVoiceWarning('')
      })
      .catch((error) => {
        if (calibrationNarrationAttemptRef.current !== attempt) return
        if (activeCalibrationNarrationRef.current?.key !== key) return
        pendingNarrationKeyRef.current = ''
        failedNarrationKeysRef.current.add(key)
        const warning = `Voice guidance is unavailable. Your controller and lighting state was not affected. ${error?.message || 'Blinky speech playback failed.'}`
        panel.wizard.setVoiceWarning(warning)
        showToast(warning, 'warning')
      })
  }, [calibrationGuidanceMuted, panel.wizard.setVoiceWarning, showToast])

  const stopCalibrationNarrationAttempt = useCallback(() => {
    calibrationNarrationAttemptRef.current += 1
    pendingNarrationKeyRef.current = ''
    stopBlinkySpeaking()
  }, [])

  const handleCalibrationGuidanceMute = useCallback(() => {
    const nextMuted = !calibrationGuidanceMuted
    setCalibrationGuidanceMuted(nextMuted)
    if (nextMuted) stopCalibrationNarrationAttempt()
  }, [calibrationGuidanceMuted, stopCalibrationNarrationAttempt])

  const handleReplayCalibrationVoice = useCallback(() => {
    void speakCalibrationNarration(activeCalibrationNarrationRef.current, { manual: true })
  }, [speakCalibrationNarration])

  const handleStopCalibrationVoice = useCallback(() => {
    stopCalibrationNarrationAttempt()
  }, [stopCalibrationNarrationAttempt])

  useEffect(() => () => {
    calibrationNarrationSessionRef.current += 1
    calibrationNarrationAttemptRef.current += 1
    pendingNarrationKeyRef.current = ''
    stopBlinkySpeaking()
  }, [])

  useEffect(() => {
    if (panel.mode !== 'calibration') {
      if (calibrationNarrationWasActiveRef.current) {
        calibrationNarrationWasActiveRef.current = false
        resetCalibrationNarration(true)
      }
      return
    }

    if (!calibrationNarrationWasActiveRef.current) {
      calibrationNarrationWasActiveRef.current = true
      resetCalibrationNarration()
    }

    if (panel.wizard.readyToFinish) {
      if (activeCalibrationNarrationRef.current) stopCalibrationNarrationAttempt()
      activeCalibrationNarrationRef.current = null
      setCalibrationNarration(null)
      return
    }

    const session = calibrationNarrationSessionRef.current
    const sessionIdentity = panel.wizard.token || `local-${session}`
    const port = panel.wizard.currentPort
    if (!port) return

    const hardwareError = panel.wizard.hardwareError || ''
    if (calibrationNarrationPhaseRef.current.hardwareError !== hardwareError) {
      calibrationNarrationPhaseRef.current.hardwareError = hardwareError
      calibrationNarrationPhaseRef.current.sequence += 1
    }
    const phase = calibrationNarrationPhaseRef.current.sequence

    let narration
    if (hardwareError) {
      narration = {
        key: `${sessionIdentity}:${session}:phase-${phase}:hardware-error:${port}:${hardwareError}`,
        text: `Calibration hardware error on output ${port}. The wizard reported: ${hardwareError}. The output did not advance. Do not press a physical cabinet button. Use Cancel Calibration, inspect the LED hardware, and restart.`
      }
    } else {
      const boardPhrase = panel.wizard.boardCount > 1
        ? ` LED-Wiz board ${panel.wizard.currentBoardIndex}, port ${panel.wizard.currentLocalPort}.`
        : ''
      narration = {
        key: `${sessionIdentity}:${session}:phase-${phase}:revision-${panel.wizard.stepRevision}:output:${port}:${panel.wizard.currentDeviceId}:${panel.wizard.currentLocalPort}`,
        text: port === 1
          ? `Calibration started. Output 1 of ${panel.wizard.totalPorts}.${boardPhrase} Look at the illuminated cabinet control. Do not press the physical cabinet button. Click the matching on-screen control. For RGB, repeat when it illuminates red, then green, then blue. If no light is visible, use Skip Output; this output will not advance on its own.`
          : `Output ${port} of ${panel.wizard.totalPorts}.${boardPhrase} Click the on-screen control that matches the illuminated cabinet control. If no light is visible, use Skip Output.`
      }
    }

    if (activeCalibrationNarrationRef.current?.key !== narration.key) {
      activeCalibrationNarrationRef.current = narration
      setCalibrationNarration(narration)
    }
    void speakCalibrationNarration(narration)
  }, [
    panel.mode,
    panel.wizard.boardCount,
    panel.wizard.currentBoardIndex,
    panel.wizard.currentDeviceId,
    panel.wizard.currentLocalPort,
    panel.wizard.currentPort,
    panel.wizard.hardwareError,
    panel.wizard.readyToFinish,
    panel.wizard.stepRevision,
    panel.wizard.token,
    panel.wizard.totalPorts,
    resetCalibrationNarration,
    speakCalibrationNarration,
    stopCalibrationNarrationAttempt
  ])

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
  }, [currentButtons])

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
          {(panelMessage || panel.mode === 'calibration') && (
            <div
              className={`led-panel__ops-banner led-panel__ops-banner--${panelMessage?.type || 'info'} ${panel.mode === 'calibration' ? 'led-panel__ops-banner--calibration-status' : ''}`}
              aria-live="polite"
              aria-atomic="true"
            >
              {panelMessage?.message || <span aria-hidden="true">&nbsp;</span>}
            </div>
          )}

          <div className="led-panel__ops-banner led-panel__ops-banner--info" style={{ borderColor: hardwareSummary.color }}>
            <strong>{hardwareSummary.label}:</strong> {hardwareSummary.detail}
            {cabinetEvidenceState && (
              <span className="led-panel__cabinet-evidence">
                {' '}Cabinet evidence: {CABINET_EVIDENCE_SENTENCES[cabinetEvidenceState] || 'status unavailable'}.
              </span>
            )}
          </div>

          {/* ─── Controls Row ─────────────────────────────── */}
          <div className="led-panel__controls-row">
          <fieldset
            className="led-panel__controls"
            disabled={renderState.mode === 'proposed-design'}
            aria-label="LED Blinky controls"
          >
            <div className="led-panel__control-group">
              <span className="led-panel__control-label">
                {layoutIsViewOnly ? 'Screen layout (view only):' : 'Layout:'}
              </span>
              <select
                className="led-panel__select"
                aria-label="Player layout"
                value={visiblePlayerCount}
                onChange={handlePlayerLayoutChange}
                disabled={renderState.mode === 'preview-design'}
              >
                <option value={4}>4-Player</option>
                <option value={2}>2-Player</option>
              </select>
            </div>
            <div className="led-panel__control-group">
              <button
                className={`led-panel__preset-btn ${panel.mode === 'design' ? 'led-panel__preset-btn--active' : ''}`}
                onClick={handleDesignToggle}
                disabled={cabinetTryLocksDesign}
                title={cabinetTryLocksDesign
                  ? 'Stop the cabinet Try and confirm neutral DEFAULT before leaving Design.'
                  : undefined}
              >
                {panel.mode === 'design' ? 'Exit Design' : 'Design'}
              </button>
            </div>
            {panel.mode !== 'design' && (
              <>
            <div className="led-panel__control-group">
              <button
                className={`led-panel__preset-btn led-panel__calibration-toggle ${panel.mode === 'calibration' ? 'led-panel__preset-btn--active' : ''}`}
                onClick={handleVisibleCalibrationAction}
                disabled={panel.wizard.isLoading || isLaunchingInputMap}
              >
                {panel.wizard.isLoading || isLaunchingInputMap
                  ? 'Working...'
                  : panel.mode === 'calibration'
                    ? 'Cancel Calibration'
                    : 'Calibrate'}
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
            {BLINKY_COORDINATION_ENABLED && (
              <div className="led-panel__control-group">
                <button
                  className={`led-panel__preset-btn ${coordinationOpen ? 'led-panel__preset-btn--active' : ''}`}
                  onClick={() => setCoordinationOpen((current) => !current)}
                  aria-expanded={coordinationOpen}
                >
                  Cabinet Coordination
                </button>
              </div>
            )}
            <div className="led-panel__control-group">
              <span className="led-panel__control-label">Effect:</span>
              <select
                className="led-panel__select"
                aria-label="Test effect"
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
              </>
            )}
          </fieldset>
          {/* Outside the fieldset, and outside the design-mode gate, on purpose:
              the way back to zero has to stay reachable while a proposal has the
              rest of the row disabled and while Design mode hides it. */}
          <button
            type="button"
            className="led-panel__preset-btn led-panel__preset-btn--stop"
            onClick={stopAllEffects}
            disabled={isStoppingEffects}
            title="Clear every LED-Wiz output on every mapped board"
          >
            {isStoppingEffects ? 'Stopping...' : 'Stop All Effects'}
          </button>
          </div>

          {/* ─── Calibration Bar (visible during calibration) ─ */}
          {panel.mode === 'calibration' && (
            <div className="led-panel__calibration-bar">
              <div style={{ display: 'flex', alignItems: 'center', gap: 12, width: '100%' }}>
                <span className="led-panel__calibration-text">
                  {panel.wizard.readyToFinish
                    ? `Review ready — ${panel.wizard.totalPorts} outputs recorded`
                    : `Output ${panel.wizard.currentPort} of ${panel.wizard.totalPorts}`}
                  {!panel.wizard.readyToFinish && panel.wizard.boardCount > 1 && ` | Board ${panel.wizard.currentBoardIndex}, port ${panel.wizard.currentLocalPort}`}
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
                {panel.wizard.readyToFinish
                  ? 'Review is ready. Nothing has been saved yet; go back to correct an output or finish explicitly.'
                  : 'LOOK at the illuminated cabinet control. CLICK its matching on-screen control below. DO NOT press the physical cabinet button. RGB repeats red → green → blue.'}
              </div>
              <div style={{ marginTop: 6, fontSize: 11, color: '#fbbf24', fontWeight: 600 }}>
                {panel.wizard.readyToFinish
                  ? 'Finish & Save is the only action that writes the wizard legend and generated InputMap.'
                  : 'This output waits for you. If no light is visible, use Skip Output explicitly.'}
              </div>
              <div
                aria-label="Calibration voice guidance"
                style={{ display: 'flex', flexWrap: 'wrap', gap: 8, marginTop: 8 }}
              >
                <button
                  type="button"
                  className="led-panel__preset-btn"
                  onClick={handleCalibrationGuidanceMute}
                >
                  {calibrationGuidanceMuted ? 'Unmute Guidance' : 'Mute Guidance'}
                </button>
                <button
                  type="button"
                  className="led-panel__preset-btn"
                  onClick={handleReplayCalibrationVoice}
                  disabled={!calibrationNarration || calibrationGuidanceMuted}
                >
                  Replay Voice
                </button>
                <button
                  type="button"
                  className="led-panel__preset-btn"
                  onClick={handleStopCalibrationVoice}
                >
                  Stop Speaking
                </button>
              </div>
              <div className="led-panel__calibration-footer">
                <button
                  type="button"
                  className="led-panel__preset-btn"
                  onClick={panel.wizard.backOneOutput}
                  disabled={
                    panel.wizard.isLoading
                    || Boolean(panel.wizard.hardwareError)
                    || (panel.wizard.currentPort <= 1 && !panel.wizard.readyToFinish)
                  }
                >
                  Back One Output
                </button>
                <button
                  type="button"
                  className="led-panel__preset-btn"
                  onClick={panel.skipPort}
                  disabled={
                    panel.wizard.isLoading
                    || Boolean(panel.wizard.hardwareError)
                    || panel.wizard.readyToFinish
                  }
                >
                  Skip Output
                </button>
                <button
                  type="button"
                  className="led-panel__preset-btn led-panel__preset-btn--active"
                  onClick={handleFinishCalibration}
                  disabled={
                    panel.wizard.isLoading
                    || Boolean(panel.wizard.hardwareError)
                    || !panel.wizard.readyToFinish
                  }
                >
                  Finish & Save
                </button>
                <div className="led-panel__calibration-feedback">
                  {panel.wizard.voiceWarning && (
                    <div className="led-panel__calibration-feedback--voice" role="alert" aria-live="polite">
                      {panel.wizard.voiceWarning}
                    </div>
                  )}
                  {panel.wizard.hardwareError && (
                    <div className="led-panel__calibration-feedback--hardware" role="alert" aria-live="assertive">
                      Hardware error — output {panel.wizard.currentPort} did not advance: {panel.wizard.hardwareError}
                    </div>
                  )}
                  {!panel.wizard.hardwareError && panel.wizard.error && (
                    <div className="led-panel__calibration-feedback--hardware" role="alert" aria-live="assertive">
                      {panel.wizard.error}
                    </div>
                  )}
                  {!panel.wizard.voiceWarning && !panel.wizard.hardwareError && !panel.wizard.error && (
                    <span>{panel.wizard.readyToFinish ? 'Review ready — no files have changed.' : ' '}</span>
                  )}
                </div>
              </div>
            </div>
          )}

          {/* ─── ButtonVisualizer (always visible) ─────────── */}
          <div className="led-panel__visualizer-container">
            <div className="led-panel__visualizer-canvas">
              <ButtonVisualizer
                playerCount={playerCount}
                layoutPlayerCount={visiblePlayerCount}
                buttonColors={previewButtonColors}
                mode={renderState.mode}
                designDraft={renderState.designDraft}
                designProposal={renderState.designProposal}
                designAnimation={serverDesignAnimation}
                liveOutputColor={liveOutputColor}
                compact={['design', 'preview-design', 'proposed-design', 'saved-design'].includes(renderState.mode)}
                blinkingButton={null}
                onButtonClick={cabinetTryLocksDesign || calibrationInputBlocked ? undefined : panel.handleButtonClick}
                onTrackballClick={cabinetTryLocksDesign || calibrationInputBlocked ? undefined : panel.handleTrackballClick}
                onAuxiliaryControlClick={
                  cabinetTryLocksDesign || calibrationInputBlocked ? undefined : panel.handleLogicalButtonClick
                }
                includeTrackball={includeTrackball}
              />
            </div>
          </div>

          {/* ─── ColorPalette (visible in design mode) ────── */}
          {panel.mode === 'design' && (
            <fieldset
              className="led-panel__design-tools"
              disabled={renderState.mode === 'proposed-design'}
              aria-label="LED design tools"
            >
              <ColorPalette
                colors={panel.design.PALETTE_COLORS}
                selectedColor={panel.design.selectedColor}
                onColorSelect={handlePaletteColorSelect}
                onFillAll={() => {
                  panel.design.fillAll(playerCount)
                  if (includeTrackball) panel.design.paintLogicalButton(BLINKY_TRACKBALL_CONTROL.id)
                }}
                onClearAll={panel.design.clearAll}
                onSaveProfile={panel.design.saveProfile}
                onLoadProfile={panel.design.loadProfile}
                onDeleteProfile={panel.design.deleteProfile}
                onTryDesign={handleTryDesign}
                onBackToEditing={handleBackToEditing}
                onUseWithBlinky={handleUseWithBlinky}
                onStartCabinetTry={handleStartCabinetTry}
                onStopCabinetTry={handleStopCabinetTry}
                profileNames={panel.design.profileNames}
                activeProfileName={panel.design.activeProfileName}
                hasChanges={panel.design.hasChanges || designEffectAssignments.length > 0}
                draftReady={designDraftReady}
                previewMode={renderState.mode === 'preview-design'}
                cabinetTryReady={cabinetTryReady}
                cabinetTryStatus={cabinetTry.status}
                cabinetTryRemainingSeconds={cabinetTry.remainingSeconds}
                cabinetTryError={cabinetTry.error}
                cabinetTryCanStop={Boolean(cabinetTry.tryId)}
                editingLocked={cabinetTryLocksDesign}
                effectCatalog={designEffectCatalog}
                effectTargets={getAvailableBlinkyEffectTargets(
                  playerCount,
                  { includeTrackball }
                )}
                effectAssignments={designEffectAssignments}
                effectCatalogMessage={designEffectCatalogMessage}
                onApplyEffect={handleApplyDesignEffect}
                physicalPreviewMessage="On-screen preview only — cabinet lights stay unchanged. Arbitrary prior-state rollback remains unavailable; the separate cabinet Try returns to neutral DEFAULT."
              />
            </fieldset>
          )}

          {/* ─── Tab Bar ──────────────────────────────────── */}
          {BLINKY_COORDINATION_ENABLED && coordinationOpen && (
            <div className="led-panel__tab-content led-panel__tab-content--advanced">
              <NaturalFitTab
                showToast={showToast}
                onClose={() => setCoordinationOpen(false)}
                onOpenCalibration={() => {
                  setCoordinationOpen(false)
                  handleVisibleCalibrationAction()
                }}
                onSpeak={(text) => speakAsBlinky(text, { allowRapidRepeat: true })}
                designerButtons={currentButtons}
                cabinetPlayerCount={playerCount}
                resolveTargetGame={resolveDesignTargetGame}
              />
            </div>
          )}

          <div className="led-panel__tab-bar">
            <button
              className={`led-panel__chat-toggle${chatOpen ? ' led-panel__chat-toggle--open' : ''}`}
              onClick={() => setChatOpen(prev => !prev)}
              aria-label={chatOpen ? 'Close Blinky chat' : 'Open Blinky chat'}
            >
              💬 {chatOpen ? 'Close' : 'Chat'}
            </button>
          </div>

          {/* ─── Tab Content ──────────────────────────────── */}
          {BLINKY_LEGACY_TABS_MOUNTED && (
          <div className="led-panel__tab-content led-panel__tab-content--advanced">

            {/* Game Profiles Tab */}
            {BLINKY_ADVANCED_TABS_ENABLED && activeTab === 'profiles' && (
              <GameProfilesTab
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
            {BLINKY_COORDINATION_ENABLED && activeTab === 'natural-fit' && (
              <NaturalFitTab
                showToast={showToast}
                onOpenCalibration={() => setActiveTab('calibration')}
              />
            )}

          </div>
          )}

          {/* ─── Chat Drawer ─────────────────────────────── */}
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
                preferFreshContext={usesDesignContext}
                micHandlers={blinkyMicHandlers}
                onSendRef={blinkySendRef}
                onCapabilityAction={handleCapabilityAction}
                autoExecuteCapabilityAction={shouldAutoExecuteBlinkyCapability}
                onPreviewRecovery={handleBlinkyPreviewRecovery}
                onProposedFixFocus={handleBlinkyProposalFocus}
                allowTypedPreviewCancel
                contextNotice={designDraftReady ? {
                  title: 'Design draft ready',
                  detail: `${capturedDesignDraft.player_count}P · ${capturedDesignDraft.controls.length} cabinet controls. Tell Blinky where to use it.`
                } : null}
                focusComposerSignal={designDraftReady ? capturedDesignDraft.draft_id : null}
                initialMessages={handoffMessages}
              />
            ) : (
              <div className="eb-empty" role="status">Loading Dewey handoff...</div>
            )}
          </div>

    </div>
  )
}
