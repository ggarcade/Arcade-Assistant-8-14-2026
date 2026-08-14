import { buildStandardHeaders, resolveDeviceId } from '../utils/identity'
import { buildGatewayWsIdentityUrl, generateCorrelationId } from '../utils/network'
/**
 * ledBlinkyClient: API client for LED Blinky operations
 * Routes: /led/*
 */

const BASE = '/api/local/led'
const BLINKY_BASE = '/api/local/blinky'
const PANEL_KEY = 'led-blinky'

const commonHeaders = ({
  panel = PANEL_KEY,
  scope,
  json = true,
  corrId,
  turnMode,
  voiceConfirmed,
  previewRequired,
} = {}) => {
  const headers = buildStandardHeaders({
    panel,
    scope,
    extraHeaders: {
      'x-corr-id': corrId || generateCorrelationId()
    }
  })

  if (json) {
    headers['Content-Type'] = 'application/json'
  }
  if (turnMode) {
    headers['x-turn-mode'] = String(turnMode)
  }
  if (voiceConfirmed) {
    headers['x-aa-voice-confirmed'] = 'true'
  }
  if (previewRequired) {
    headers['x-aa-preview-required'] = 'true'
  }

  return headers
}

export const buildGatewayWebSocketUrl = (path = `${BASE}/ws`) => {
  return buildGatewayWsIdentityUrl(path, {
    deviceId: resolveDeviceId(),
    panel: PANEL_KEY,
    corrId: generateCorrelationId(PANEL_KEY)
  })
}

export async function testLED({ effect, durationMs = 1000, color = '#00E5FF' }) {
  const res = await fetch(`${BASE}/test`, {
    method: 'POST',
    headers: commonHeaders({ scope: 'state' }),
    body: JSON.stringify({ effect, durationMs, color })
  })

  if (!res.ok) throw await res.json().catch(() => ({ error: 'Test failed' }))
  return await res.json()
}

/**
 * Test all LEDs - runs a brief pulse pattern across all channels.
 * Used for camera demos and clone validation.
 * @param {Object} options
 * @param {number} [options.durationMs=2000] - Duration of test in milliseconds
 * @returns {Promise<Object>} Test result with status
 */
export async function testAllLEDs({ durationMs = 2000 } = {}) {
  const res = await fetch(`${BASE}/test/all`, {
    method: 'POST',
    headers: commonHeaders({ scope: 'state' }),
    body: JSON.stringify({ duration_ms: durationMs })
  })

  if (!res.ok) {
    const err = await res.json().catch(() => ({ error: 'Test all LEDs failed' }))
    throw err
  }
  return await res.json()
}

export async function previewLEDProfile(profile) {
  const res = await fetch(`${BASE}/profile/preview`, {
    method: 'POST',
    headers: commonHeaders({ scope: 'config' }),
    body: JSON.stringify(profile)
  })

  if (!res.ok) throw await res.json().catch(() => ({ error: 'Preview failed' }))
  return await res.json()
}

export async function applyLEDProfile(profile, options = {}) {
  const res = await fetch(`${BASE}/profile/apply`, {
    method: 'POST',
    headers: commonHeaders({
      scope: 'config',
      turnMode: options.turnMode,
      voiceConfirmed: options.voiceConfirmed,
      previewRequired: options.previewRequired,
    }),
    body: JSON.stringify(profile)
  })

  if (!res.ok) throw await res.json().catch(() => ({ error: 'Apply failed' }))
  return await res.json()
}

export async function listLEDProfiles() {
  const res = await fetch(`${BASE}/profiles`, {
    method: 'GET',
    headers: commonHeaders({ scope: 'state', json: false })
  })

  if (!res.ok) throw await res.json().catch(() => ({ error: 'Failed to list profiles' }))
  return await res.json()
}

export async function getLEDProfile(profileName) {
  const res = await fetch(`${BASE}/profiles/${profileName}`, {
    method: 'GET',
    headers: commonHeaders({ scope: 'state', json: false })
  })

  if (!res.ok) throw await res.json().catch(() => ({ error: 'Profile not found' }))
  return await res.json()
}

export async function getLEDStatus() {
  const res = await fetch(`${BASE}/status`, {
    method: 'GET',
    headers: commonHeaders({ scope: 'state', json: false })
  })

  if (!res.ok) throw await res.json().catch(() => ({ error: 'Failed to load LED status' }))
  return await res.json()
}

export async function getRuntimeState() {
  const res = await fetch('/api/local/runtime/state', {
    method: 'GET',
    headers: commonHeaders({ scope: 'state', json: false })
  })

  if (!res.ok) throw await res.json().catch(() => ({ error: 'Failed to load runtime state' }))
  return await res.json()
}

export async function refreshLEDHardware() {
  const res = await fetch(`${BASE}/refresh`, {
    method: 'POST',
    headers: commonHeaders({ scope: 'state' })
  })

  if (!res.ok) throw await res.json().catch(() => ({ error: 'Hardware refresh failed' }))
  return await res.json()
}

export async function listLEDDevices() {
  const res = await fetch(`${BASE}/devices`, {
    method: 'GET',
    headers: commonHeaders({ scope: 'state', json: false })
  })

  if (!res.ok) throw await res.json().catch(() => ({ error: 'Failed to list LED devices' }))
  return await res.json()
}

export async function closeLEDConnection(connectionId) {
  const res = await fetch(`${BASE}/ws`, {
    method: 'POST',
    headers: commonHeaders({ scope: 'state' }),
    body: JSON.stringify({
      action: 'disconnect',
      connectionId
    })
  })

  if (!res.ok) throw await res.json().catch(() => ({ error: 'Failed to close LED connection' }))
  return await res.json()
}

export async function runLEDPattern(pattern, params = {}) {
  const res = await fetch(`${BASE}/pattern/run`, {
    method: 'POST',
    headers: commonHeaders({ scope: 'state' }),
    body: JSON.stringify({ pattern, params })
  })

  if (!res.ok) throw await res.json().catch(() => ({ error: 'Failed to run pattern' }))
  return await res.json()
}

export async function stopLEDEffects() {
  const res = await fetch(`${BLINKY_BASE}/effects/stop`, {
    method: 'POST',
    headers: commonHeaders({ scope: 'config' }),
    body: JSON.stringify({})
  })
  const payload = await res.json().catch(() => ({}))

  if (!res.ok || payload?.success === false) {
    if (payload?.detail && !payload.error) {
      throw { ...payload, error: payload.detail }
    }
    throw payload?.error || payload?.message
      ? payload
      : { error: 'Failed to stop LED effects' }
  }

  return payload
}

export async function setLEDBrightness(level) {
  const res = await fetch(`${BASE}/brightness`, {
    method: 'POST',
    headers: commonHeaders({ scope: 'state' }),
    body: JSON.stringify({ level })
  })

  if (!res.ok) throw await res.json().catch(() => ({ error: 'Failed to update brightness' }))
  return await res.json()
}

const LAUNCHBOX_BASE = '/api/launchbox'

export async function searchLaunchBoxGames({ query = '', platform = 'All', limit = 40 } = {}) {
  const params = new URLSearchParams()
  if (query) params.set('search', query)
  if (platform && platform.toLowerCase() !== 'all') params.set('platform', platform)
  if (limit) params.set('limit', String(limit))

  const res = await fetch(`${LAUNCHBOX_BASE}/games?${params.toString()}`, {
    method: 'GET',
    headers: commonHeaders({ scope: 'state', json: false })
  })

  if (!res.ok) throw await res.json().catch(() => ({ error: 'Failed to load LaunchBox games' }))
  return await res.json()
}

export async function fetchGameProfile(gameId, userProfileId) {
  const params = new URLSearchParams({ game_id: gameId })
  if (userProfileId) params.set('user_profile_id', userProfileId)
  const res = await fetch(`${BASE}/game-profile?${params.toString()}`, {
    method: 'GET',
    headers: commonHeaders({ scope: 'state', json: false })
  })

  if (!res.ok) throw await res.json().catch(() => ({ error: 'Failed to load game profile' }))
  return await res.json()
}

export async function fetchAllGameProfiles(userProfileId) {
  const params = new URLSearchParams()
  if (userProfileId) params.set('user_profile_id', userProfileId)
  const query = params.toString()
  const res = await fetch(`${BASE}/game-profiles${query ? `?${query}` : ''}`, {
    method: 'GET',
    headers: commonHeaders({ scope: 'state', json: false })
  })

  if (!res.ok) throw await res.json().catch(() => ({ error: 'Failed to load LED game profiles' }))
  return await res.json()
}

export async function previewGameProfileBinding({ gameId, profileName, userProfileId, userProfileName }) {
  const res = await fetch(`${BASE}/game-profile/preview`, {
    method: 'POST',
    headers: commonHeaders({ scope: 'config' }),
    body: JSON.stringify({
      game_id: gameId,
      profile_name: profileName,
      user_profile_id: userProfileId,
      user_profile_name: userProfileName,
    })
  })

  if (!res.ok) throw await res.json().catch(() => ({ error: 'Failed to preview game binding' }))
  return await res.json()
}

export async function applyGameProfileBinding({ gameId, profileName, userProfileId, userProfileName, previewId }, options = {}) {
  const res = await fetch(`${BASE}/game-profile/apply`, {
    method: 'POST',
    headers: commonHeaders({ scope: 'config', turnMode: options.turnMode, voiceConfirmed: options.voiceConfirmed }),
    body: JSON.stringify({
      game_id: gameId,
      profile_name: profileName,
      user_profile_id: userProfileId,
      user_profile_name: userProfileName,
      preview_id: previewId,
      confirmed: true,
    })
  })

  if (!res.ok) throw await res.json().catch(() => ({ error: 'Failed to bind LED profile' }))
  return await res.json()
}

export async function rememberLEDDesignForGame({ gameId, profile }, options = {}) {
  const res = await fetch(`${BASE}/design/remember-game`, {
    method: 'POST',
    headers: commonHeaders({ scope: 'config', turnMode: options.turnMode, voiceConfirmed: options.voiceConfirmed }),
    body: JSON.stringify({
      game_id: gameId,
      profile,
      user_profile_id: options.userProfileId,
      user_profile_name: options.userProfileName,
      preview_id: options.previewId,
      confirmed: Boolean(options.previewId && options.confirmed !== false),
    })
  })

  if (!res.ok) throw await res.json().catch(() => ({ error: 'Failed to remember LED design for game' }))
  return await res.json()
}

export async function deleteGameProfileBinding(gameId, options = {}) {
  const params = new URLSearchParams({ game_id: gameId })
  if (options.userProfileId) params.set('user_profile_id', options.userProfileId)
  if (options.userProfileName) params.set('user_profile_name', options.userProfileName)
  if (options.previewId) params.set('preview_id', options.previewId)
  if (options.previewId) params.set('confirmed', 'true')
  const res = await fetch(`${BASE}/game-profile?${params.toString()}`, {
    method: 'DELETE',
    headers: commonHeaders({ scope: 'config', json: false, turnMode: options.turnMode, voiceConfirmed: options.voiceConfirmed })
  })

  if (!res.ok) throw await res.json().catch(() => ({ error: 'Failed to remove LED binding' }))
  return await res.json()
}

export async function listLEDChannelMappings() {
  const res = await fetch(`${BASE}/channels`, {
    method: 'GET',
    headers: commonHeaders({ scope: 'state', json: false })
  })

  if (!res.ok) throw await res.json().catch(() => ({ error: 'Failed to load LED channels' }))
  return await res.json()
}

export async function previewLEDChannels(payload) {
  const res = await fetch(`${BASE}/channels/preview`, {
    method: 'POST',
    headers: commonHeaders({ scope: 'config' }),
    body: JSON.stringify(payload)
  })

  if (!res.ok) throw await res.json().catch(() => ({ error: 'LED channel preview failed' }))
  return await res.json()
}

export async function applyLEDChannels(payload, options = {}) {
  const res = await fetch(`${BASE}/channels/apply`, {
    method: 'POST',
    headers: commonHeaders({
      scope: 'config',
      turnMode: options.turnMode,
      voiceConfirmed: options.voiceConfirmed,
      previewRequired: options.previewRequired,
    }),
    body: JSON.stringify(payload)
  })

  if (!res.ok) throw await res.json().catch(() => ({ error: 'LED channel apply failed' }))
  return await res.json()
}

export async function deleteLEDChannelMapping(logicalButton, { dryRun, turnMode, voiceConfirmed } = {}) {
  const params = new URLSearchParams()
  if (typeof dryRun === 'boolean') {
    params.set('dry_run', String(dryRun))
  }
  const query = params.toString()
  const url = query ? `${BASE}/channels/${encodeURIComponent(logicalButton)}?${query}` : `${BASE}/channels/${encodeURIComponent(logicalButton)}`
  const res = await fetch(url, {
    method: 'DELETE',
    headers: commonHeaders({ scope: 'config', json: false, turnMode, voiceConfirmed })
  })

  if (!res.ok) throw await res.json().catch(() => ({ error: 'Failed to delete LED channel' }))
  return await res.json()
}

export const fetchLEDChannelMapping = listLEDChannelMappings
export const previewLEDChannelMapping = previewLEDChannels
export const applyLEDChannelMapping = applyLEDChannels
export const flashLEDChannel = flashLEDCalibration

export async function startLEDCalibration() {
  const res = await fetch(`${BASE}/calibrate/start`, {
    method: 'POST',
    headers: commonHeaders({ scope: 'config' }),
    body: JSON.stringify({})
  })

  if (!res.ok) throw await res.json().catch(() => ({ error: 'Failed to start calibration' }))
  return await res.json()
}

export async function launchLEDBlinkyInputMap() {
  const res = await fetch(`${BLINKY_BASE}/tools/input-map`, {
    method: 'POST',
    headers: commonHeaders({ scope: 'config' }),
    body: JSON.stringify({})
  })

  if (!res.ok) {
    throw await res.json().catch(() => ({ error: 'Failed to launch native LEDBlinky input-map tool' }))
  }
  return await res.json()
}

export async function getBlinkyDesignEffectsCatalog() {
  const res = await fetch(`${BLINKY_BASE}/effects/catalog`, {
    method: 'GET',
    headers: commonHeaders({ scope: 'state', json: false })
  })
  if (!res.ok) {
    throw await res.json().catch(() => ({ error: 'Failed to load Blinky design effects' }))
  }
  return await res.json()
}

export async function getBlinkyDesignPreferences() {
  const res = await fetch(`${BLINKY_BASE}/design/preferences`, {
    method: 'GET',
    headers: commonHeaders({ scope: 'state', json: false })
  })
  if (!res.ok) {
    throw await res.json().catch(() => ({ error: 'Failed to load Blinky design preferences' }))
  }
  return await res.json()
}

export const getBlinkyDesignPhysicalTryStatus = () => requestCabinetWorkflow(
  `${BLINKY_BASE}/design/physical-try/status`
)

export const startBlinkyDesignPhysicalTry = ({ draft, durationSeconds = 15 } = {}) => (
  requestCabinetWorkflow(`${BLINKY_BASE}/design/physical-try/start`, {
    method: 'POST',
    scope: 'config',
    body: {
      draft,
      duration_seconds: durationSeconds,
    },
  })
)

export const stopBlinkyDesignPhysicalTry = (tryId) => requestCabinetWorkflow(
  `${BLINKY_BASE}/design/physical-try/stop`,
  {
    method: 'POST',
    scope: 'config',
    body: { try_id: tryId },
  }
)

export async function previewBlinkyDesignPublication(payload) {
  const res = await fetch(`${BLINKY_BASE}/design/publication/preview`, {
    method: 'POST',
    headers: commonHeaders({ scope: 'config' }),
    body: JSON.stringify(payload)
  })
  if (!res.ok) {
    throw await res.json().catch(() => ({ error: 'Blinky design publication preview failed' }))
  }
  return await res.json()
}

export async function applyBlinkyDesignPublication(payload, options = {}) {
  const res = await fetch(`${BLINKY_BASE}/design/publication/apply`, {
    method: 'POST',
    headers: commonHeaders({
      scope: 'config',
      turnMode: options.turnMode,
      voiceConfirmed: options.voiceConfirmed,
      previewRequired: true,
    }),
    body: JSON.stringify(payload)
  })
  if (!res.ok) {
    throw await res.json().catch(() => ({ error: 'Blinky design publication apply failed' }))
  }
  return await res.json()
}

export async function assignLEDCalibration(payload) {
  const res = await fetch(`${BASE}/calibrate/assign`, {
    method: 'POST',
    headers: commonHeaders({ scope: 'config' }),
    body: JSON.stringify(payload)
  })

  if (!res.ok) throw await res.json().catch(() => ({ error: 'Failed to assign calibration' }))
  return await res.json()
}

export async function flashLEDCalibration(payload) {
  const res = await fetch(`${BASE}/calibrate/flash`, {
    method: 'POST',
    headers: commonHeaders({ scope: 'config' }),
    body: JSON.stringify(payload)
  })

  if (!res.ok) throw await res.json().catch(() => ({ error: 'Failed to flash LED' }))
  return await res.json()
}

export async function stopLEDCalibration(payload) {
  const res = await fetch(`${BASE}/calibrate/stop`, {
    method: 'POST',
    headers: commonHeaders({ scope: 'config' }),
    body: JSON.stringify(payload)
  })

  if (!res.ok) throw await res.json().catch(() => ({ error: 'Failed to stop calibration' }))
  return await res.json()
}

export async function escapeLEDCalibration(payload) {
  const res = await fetch(`${BASE}/calibrate/escape`, {
    method: 'POST',
    headers: commonHeaders({ scope: 'config' }),
    body: JSON.stringify(payload)
  })

  if (!res.ok) throw await res.json().catch(() => ({ error: 'Escape hatch failed' }))
  return await res.json()
}

export async function getLEDEngineHealth() {
  const res = await fetch(`${BASE}/engine-health`, {
    method: 'GET',
    headers: commonHeaders({ scope: 'state', json: false })
  })

  if (!res.ok) throw await res.json().catch(() => ({ error: 'Failed to load engine health' }))
  return await res.json()
}

export async function getLEDOwnershipStatus() {
  const res = await fetch(`${BASE}/ownership-status`, {
    method: 'GET',
    headers: commonHeaders({ scope: 'state', json: false })
  })

  if (!res.ok) throw await res.json().catch(() => ({ error: 'Failed to load LED ownership status' }))
  return await res.json()
}

export async function getLEDDeviceDoctorStatus() {
  const res = await fetch(`${BASE}/device-doctor/status`, {
    method: 'GET',
    headers: commonHeaders({ scope: 'state', json: false })
  })

  if (!res.ok) throw await res.json().catch(() => ({ error: 'Failed to load LED Device Doctor status' }))
  return await res.json()
}

export async function repairLEDDeviceDoctor(options = {}) {
  const res = await fetch(`${BASE}/device-doctor/repair`, {
    method: 'POST',
    headers: commonHeaders({ scope: 'config', turnMode: options.turnMode, voiceConfirmed: options.voiceConfirmed }),
    body: JSON.stringify({})
  })

  if (!res.ok) throw await res.json().catch(() => ({ error: 'LED Device Doctor repair failed' }))
  return await res.json()
}

export async function getLEDApplianceReadiness() {
  const res = await fetch(`${BASE}/appliance-readiness`, {
    method: 'GET',
    headers: commonHeaders({ scope: 'state', json: false })
  })

  if (!res.ok) throw await res.json().catch(() => ({ error: 'Failed to load LED appliance readiness' }))
  return await res.json()
}

export async function getLEDBlinkyExportStatus() {
  const res = await fetch(`${BLINKY_BASE}/translator-status`, {
    method: 'GET',
    headers: commonHeaders({ scope: 'state', json: false })
  })

  if (!res.ok) throw await res.json().catch(() => ({ error: 'Failed to load LEDBlinky export status' }))
  return await res.json()
}

export async function validateLEDBlinkyExport() {
  const res = await fetch(`${BLINKY_BASE}/validate-xml`, {
    method: 'GET',
    headers: commonHeaders({ scope: 'state', json: false })
  })

  if (!res.ok) throw await res.json().catch(() => ({ error: 'Failed to validate LEDBlinky export' }))
  return await res.json()
}

export async function syncLEDBlinkyExport(options = {}) {
  const res = await fetch(`${BLINKY_BASE}/translate`, {
    method: 'POST',
    headers: commonHeaders({ scope: 'config', turnMode: options.turnMode, voiceConfirmed: options.voiceConfirmed }),
    body: JSON.stringify({})
  })

  if (!res.ok) throw await res.json().catch(() => ({ error: 'Failed to sync LEDBlinky export' }))
  return await res.json()
}

export async function runLEDChannelTest({ deviceId, channel, durationMs = 300 }) {
  const payload = {
    device_id: deviceId,
    channel: Number(channel),
    duration_ms: durationMs
  }

  const res = await fetch(`${BASE}/diagnostics/channel-test`, {
    method: 'POST',
    headers: commonHeaders({ scope: 'state' }),
    body: JSON.stringify(payload)
  })

  if (!res.ok) throw await res.json().catch(() => ({ error: 'Channel test failed' }))
  return await res.json()
}

export async function runLEDRollCall({ maxChannels = 32, dwellMs = 250, intensity = 48 } = {}) {
  const res = await fetch(`${BASE}/diagnostics/roll-call`, {
    method: 'POST',
    headers: commonHeaders({ scope: 'state' }),
    body: JSON.stringify({
      max_channels: Number(maxChannels),
      dwell_ms: Number(dwellMs),
      intensity: Number(intensity)
    })
  })

  if (!res.ok) throw await res.json().catch(() => ({ error: 'Roll call failed' }))
  return await res.json()
}

export async function pulseLEDDiagnosticProof({ logicalButton, durationMs = 700, intensity = 48 } = {}) {
  const res = await fetch(`${BASE}/diagnostics/proof/pulse`, {
    method: 'POST',
    headers: commonHeaders({ scope: 'state' }),
    body: JSON.stringify({
      logical_button: logicalButton,
      duration_ms: Number(durationMs),
      intensity: Number(intensity)
    })
  })

  if (!res.ok) throw await res.json().catch(() => ({ error: 'LED proof pulse failed' }))
  return await res.json()
}

export async function recordLEDDiagnosticProofResult(payload = {}) {
  const res = await fetch(`${BASE}/diagnostics/proof/result`, {
    method: 'POST',
    headers: commonHeaders({ scope: 'state' }),
    body: JSON.stringify({
      proof_id: payload.proofId || payload.proof_id,
      logical_button: payload.logicalButton || payload.logical_button,
      expected_label: payload.expectedLabel || payload.expected_label,
      device_id: payload.deviceId || payload.device_id,
      channel: payload.channel,
      command_success: payload.commandSuccess ?? payload.command_success,
      observed_result: payload.observedResult || payload.observed_result,
      observed_label: payload.observedLabel || payload.observed_label || '',
      spoken_phrase: payload.spokenPhrase || payload.spoken_phrase || '',
      note: payload.note || ''
    })
  })

  if (!res.ok) throw await res.json().catch(() => ({ error: 'LED proof result failed' }))
  return await res.json()
}

export async function getLEDDiagnosticProofHistory({ logicalButton, limit = 10 } = {}) {
  const params = new URLSearchParams()
  if (logicalButton) params.set('logical_button', logicalButton)
  if (limit) params.set('limit', String(limit))
  const query = params.toString()
  const res = await fetch(`${BASE}/diagnostics/proof/history${query ? `?${query}` : ''}`, {
    method: 'GET',
    headers: commonHeaders({ scope: 'state', json: false })
  })

  if (!res.ok) throw await res.json().catch(() => ({ error: 'LED proof history failed' }))
  return await res.json()
}

export async function getLEDTechnicianPlaybook() {
  const res = await fetch(`${BASE}/diagnostics/playbook`, {
    method: 'GET',
    headers: commonHeaders({ scope: 'state', json: false })
  })
  if (!res.ok) throw await res.json().catch(() => ({ error: 'Technician playbook failed' }))
  return await res.json()
}

export async function getLEDPlatformSchemes(userProfileId) {
  const params = new URLSearchParams()
  if (userProfileId) params.set('user_profile_id', userProfileId)
  const query = params.toString()
  const res = await fetch(`${BASE}/platform-schemes${query ? `?${query}` : ''}`, {
    method: 'GET',
    headers: commonHeaders({ scope: 'state', json: false })
  })
  if (!res.ok) throw await res.json().catch(() => ({ error: 'Failed to load platform lighting schemes' }))
  return await res.json()
}

export async function previewLEDPlatformScheme(payload) {
  const res = await fetch(`${BASE}/platform-scheme/preview`, {
    method: 'POST',
    headers: commonHeaders({ scope: 'config' }),
    body: JSON.stringify(payload)
  })
  if (!res.ok) throw await res.json().catch(() => ({ error: 'Platform lighting preview failed' }))
  return await res.json()
}

export async function applyLEDPlatformScheme(payload, options = {}) {
  const res = await fetch(`${BASE}/platform-scheme/apply`, {
    method: 'POST',
    headers: commonHeaders({ scope: 'config', turnMode: options.turnMode, voiceConfirmed: options.voiceConfirmed }),
    body: JSON.stringify({ ...payload, confirmed: true })
  })
  if (!res.ok) throw await res.json().catch(() => ({ error: 'Platform lighting apply failed' }))
  return await res.json()
}

export async function launchLEDBlinkyControlsEditor(options = {}) {
  const res = await fetch(`${BLINKY_BASE}/tools/controls-editor`, {
    method: 'POST',
    headers: commonHeaders({ scope: 'config', turnMode: options.turnMode, voiceConfirmed: options.voiceConfirmed }),
    body: JSON.stringify({})
  })
  if (!res.ok) throw await res.json().catch(() => ({ error: 'Failed to launch LEDBlinky Controls Editor' }))
  return await res.json()
}

export async function getLEDCalibrationProof() {
  const res = await fetch(`${BASE}/calibration-proof`, {
    method: 'GET',
    headers: commonHeaders({ scope: 'state', json: false })
  })
  if (!res.ok) throw await res.json().catch(() => ({ error: 'Failed to load LED calibration proof' }))
  return await res.json()
}

export async function confirmLEDCalibrationProof({ observedVisibleOutput, operatorNote = '' } = {}) {
  const res = await fetch(`${BASE}/calibration-proof/confirm`, {
    method: 'POST',
    headers: commonHeaders({ scope: 'config' }),
    body: JSON.stringify({
      observed_visible_output: Boolean(observedVisibleOutput),
      operator_note: operatorNote
    })
  })
  if (!res.ok) throw await res.json().catch(() => ({ error: 'Failed to confirm LED calibration proof' }))
  return await res.json()
}

export async function getDeweyHandoff(target = 'led-blinky', { signal } = {}) {
  const safeTarget = encodeURIComponent(String(target || 'led-blinky'))
  const res = await fetch(`/api/local/dewey/handoff/${safeTarget}`, {
    method: 'GET',
    headers: commonHeaders({ scope: 'state', json: false }),
    signal
  })

  if (!res.ok) {
    const detail = await res.json().catch(() => ({}))
    throw new Error(detail?.detail || detail?.error || `Dewey handoff failed (${res.status})`)
  }
  return await res.json()
}

async function requestCabinetWorkflow(path, {
  method = 'GET',
  body,
  scope = 'state',
  turnMode,
  voiceConfirmed,
  previewRequired,
} = {}) {
  const res = await fetch(path, {
    method,
    headers: commonHeaders({
      scope,
      json: body !== undefined,
      turnMode,
      voiceConfirmed,
      previewRequired,
    }),
    ...(body !== undefined ? { body: JSON.stringify(body) } : {}),
  })
  const payload = await res.json().catch(() => ({}))
  if (!res.ok) {
    const detail = payload?.detail
    const message = typeof detail === 'string'
      ? detail
      : detail?.message || payload?.error || payload?.message || `Request failed (${res.status})`
    throw Object.assign(new Error(message), { status: res.status, payload })
  }
  return payload
}

export const getLEDCabinetMarryStatus = () => requestCabinetWorkflow(`${BASE}/marry/status`)

export const startLEDCabinetMarry = ({ cabinetId, targetedRepair = false } = {}) => requestCabinetWorkflow(`${BASE}/marry/start`, {
  method: 'POST',
  scope: 'config',
  body: {
    cabinet_id: cabinetId || null,
    targeted_repair: Boolean(targetedRepair),
  },
})

export const confirmLEDCabinetMarryInput = () => requestCabinetWorkflow(`${BASE}/marry/confirm`, {
  method: 'POST',
  scope: 'config',
  body: {},
})

export const skipLEDCabinetMarryInput = () => requestCabinetWorkflow(`${BASE}/marry/skip`, {
  method: 'POST',
  scope: 'config',
  body: {},
})

export const previewLEDCabinetMarry = () => requestCabinetWorkflow(`${BASE}/marry/preview`, {
  method: 'POST',
  scope: 'config',
  body: {},
})

export const finishLEDCabinetMarry = () => requestCabinetWorkflow(`${BASE}/marry/finish`, {
  method: 'POST',
  scope: 'config',
  body: { confirm: true },
})

export const cancelLEDCabinetMarry = () => requestCabinetWorkflow(`${BASE}/marry/cancel`, {
  method: 'POST',
  scope: 'config',
  body: {},
})

export const getSharedLegendStatus = () => requestCabinetWorkflow(`${BLINKY_BASE}/shared-legend/status`)

export const previewSharedLegend = () => requestCabinetWorkflow(`${BLINKY_BASE}/shared-legend/preview`, {
  method: 'POST',
  scope: 'config',
  body: {},
})

export const applySharedLegend = (previewId) => requestCabinetWorkflow(`${BLINKY_BASE}/shared-legend/apply`, {
  method: 'POST',
  scope: 'config',
  body: { preview_id: previewId, confirmed: true },
})

const CONTROLLER_BASE = '/api/local/controller'
const COORDINATION_BASE = '/api/local/cabinet-coordination'

export const getCabinetCoordinationStatus = () => requestCabinetWorkflow(`${COORDINATION_BASE}/status`)

export const previewCabinetLayoutIntent = (intent) => requestCabinetWorkflow(`${COORDINATION_BASE}/layout/preview`, {
  method: 'POST',
  scope: 'config',
  body: { intent },
})

export const applyCabinetLayoutIntent = ({
  previewId,
  previewDigest,
  idempotencyKey,
} = {}, options = {}) => requestCabinetWorkflow(`${COORDINATION_BASE}/layout/apply`, {
  method: 'POST',
  scope: 'config',
  turnMode: options.turnMode,
  voiceConfirmed: options.voiceConfirmed,
  body: {
    preview_id: previewId,
    preview_digest: previewDigest,
    idempotency_key: idempotencyKey,
    confirmed: true,
  },
})

export const revertCabinetLayoutReceipt = (receiptId) => requestCabinetWorkflow(`${COORDINATION_BASE}/layout/revert`, {
  method: 'POST',
  scope: 'config',
  body: { receipt_id: receiptId, confirmed: true },
})

export const getNaturalFitStatus = () => requestCabinetWorkflow(`${CONTROLLER_BASE}/natural-fit/status`)

export const previewNaturalFit = ({ roms = [], overrides = {}, presetId, preset_id } = {}) => requestCabinetWorkflow(`${CONTROLLER_BASE}/natural-fit/preview`, {
  method: 'POST',
  scope: 'config',
  body: {
    ...(presetId || preset_id
      ? { preset_id: presetId || preset_id }
      : { roms, overrides }),
  },
})

export const applyNaturalFit = (previewId, options = {}) => requestCabinetWorkflow(`${CONTROLLER_BASE}/natural-fit/apply`, {
  method: 'POST',
  scope: 'config',
  turnMode: options.turnMode,
  voiceConfirmed: options.voiceConfirmed,
  previewRequired: true,
  body: { preview_id: previewId, confirmed: true },
})

export const revertNaturalFit = ({ scope = 'all', rom = null } = {}) => requestCabinetWorkflow(`${CONTROLLER_BASE}/natural-fit/revert`, {
  method: 'POST',
  scope: 'config',
  body: { scope, rom, confirmed: true },
})
