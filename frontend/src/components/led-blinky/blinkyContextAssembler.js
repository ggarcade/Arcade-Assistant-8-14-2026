/**
 * blinkyContextAssembler.js
 *
 * Read-only diagnosis context for LED Blinky. It summarizes LED hardware,
 * runtime engine state, profile/channel mapping state, and current panel mode.
 */

import { buildStandardHeaders } from '../../utils/identity.js';

const PANEL_HEADERS = buildStandardHeaders({
  panel: 'led-blinky',
  scope: 'state',
  extraHeaders: { 'Content-Type': 'application/json' },
});

const compactSelectedGame = (selectedGame, fallbackSource = 'panel_selection') => selectedGame ? {
  gameId: selectedGame.id || selectedGame.game_id || null,
  rom: selectedGame.rom || selectedGame.rom_name || null,
  title: selectedGame.title || selectedGame.game_title || null,
  platform: selectedGame.platform || selectedGame.system_id || null,
  emulatorLane: selectedGame.emulator_lane || selectedGame.emulator || null,
  source: selectedGame.source || fallbackSource,
  timestamp: selectedGame.timestamp || null,
} : null;

async function safeFetch(url) {
  try {
    const res = await fetch(url, { headers: PANEL_HEADERS });
    if (!res.ok) return null;
    return await res.json();
  } catch {
    return null;
  }
}

function compactDevice(device = {}, index) {
  return {
    id: device.id || device.device_id || device.path || `led-device-${index + 1}`,
    name: device.name || device.product || device.label || 'LED device',
    connected: device.connected ?? device.status === 'connected' ?? null,
    status: device.status || null,
    vid: device.vid || device.vendor_id || null,
    pid: device.pid || device.product_id || null,
    channelCount: device.channel_count || device.channels || null,
  };
}

function compactChannels(channelState = {}) {
  const channels = channelState.channels || {};
  const entries = Object.entries(channels);
  return {
    targetFile: channelState.target_file || '',
    totalChannels: channelState.total_channels ?? entries.length,
    unmapped: channelState.unmapped ?? null,
    unknown: channelState.unknown ?? null,
    mappedButtons: entries.slice(0, 16).map(([logicalButton, value]) => ({
      logicalButton,
      deviceId: typeof value === 'object' ? value.device_id || value.deviceId || null : null,
      channel: typeof value === 'object' ? value.channel ?? null : value,
    })),
  };
}

function mergeDevices(...deviceLists) {
  const merged = new Map();
  deviceLists.flat().forEach((device, index) => {
    if (!device || typeof device !== 'object') return;
    const id = device.device_id || device.id || device.path || `led-device-${index + 1}`;
    if (!merged.has(id)) merged.set(id, device);
  });
  return Array.from(merged.values());
}

function deriveHardwareStatus({ commercialPhysicalReady, connectedDeviceCount, logicalDeviceCount, simulationMode, engineRunning, engineMode }) {
  if (commercialPhysicalReady) return 'commercial_ledblinky_ready';
  if (logicalDeviceCount > 0 && !simulationMode) return 'logical_ledwiz_ready';
  if (connectedDeviceCount > 0 && !simulationMode) return 'connected';
  if (connectedDeviceCount > 0) return 'detected';
  if (simulationMode) return 'simulation';
  if (engineRunning && engineMode === 'hardware') return 'detected';
  return 'not_detected';
}

/**
 * Assemble the visual-authoring handoff without reading any LED, controller,
 * USB, or speaking-light endpoint. The frozen draft is the only cabinet detail
 * Blinky needs until the user has reviewed and confirmed a commercial
 * LEDBlinky publication.
 */
export function assembleBlinkyDesignContext(snapshot = {}) {
  const selectedGame = snapshot.selectedGame || null;
  const activeUserProfile = snapshot.activeUserProfile || {
    id: snapshot.activeProfileId || 'default',
    name: snapshot.activeProfileName || snapshot.activeProfileId || 'Default',
  };
  const visualizerState = snapshot.visualizerState?.schema_version === 1
    ? snapshot.visualizerState
    : null;
  const visibleDraft = visualizerState?.visible_draft || null;
  const visiblePlayerCount = visibleDraft?.player_count ?? snapshot.playerCount ?? null;

  return {
    tier1: {
      diagMode: false,
      timestamp: new Date().toISOString(),
      panel: 'led-blinky',
      game: compactSelectedGame(selectedGame, 'panel_selection'),
      activeUserProfile,
      cabinet: { playerCount: visiblePlayerCount },
      scope: 'Grounded visual design and reviewed commercial LEDBlinky publication',
      connection: {
        gatewayConnectionStatus: snapshot.connectionStatus || 'not_queried',
        simulationMode: Boolean(snapshot.simulationMode),
        source: 'cached_panel_state',
      },
    },
    tier2: {
      panelState: {
        activeTab: 'design',
        mode: visualizerState?.mode || 'design',
        playerCount: visiblePlayerCount,
        designDraft: snapshot.designDraft || null,
        visualizerState,
      },
      warning: snapshot.panelMessage || null,
    },
    tier3: {
      ownership: 'Blinky owns visual LED design publication; controller mappings remain separate.',
      safety: 'Design and Try are visual-only. Only the reviewed commercial publish confirmation may write LEDBlinky files; do not request speaking light, controller discovery, USB, or preview hardware output.',
      handoffRules: [
        'Copy the frozen design draft exactly; never reconstruct colors or cabinet controls.',
        'Resolve only the requested game, family, platform, or cabinet-default scope.',
        'Treat effect assignments and PREVIEW, PROPOSED, or SAVED state as part of the visible design.',
        'Explicit controller remapping remains a separate grounded layout proposal.',
      ],
    },
  };
}

export async function assembleBlinkyContext(snapshot = {}) {
  const [status, devices, engineHealth, channelState, blinkyStatus, managerStatus, ownershipStatus, deviceDoctorStatus, applianceReadiness, proofHistory, naturalFit] = await Promise.all([
    safeFetch('/api/local/led/status'),
    safeFetch('/api/local/led/devices'),
    safeFetch('/api/local/led/engine-health'),
    safeFetch('/api/local/led/channels'),
    safeFetch('/api/local/blinky/status'),
    safeFetch('/api/local/blinky/manager-status'),
    safeFetch('/api/local/led/ownership-status'),
    safeFetch('/api/local/led/device-doctor/status'),
    safeFetch('/api/local/led/appliance-readiness'),
    safeFetch('/api/local/led/diagnostics/proof/history?limit=8'),
    safeFetch('/api/local/controller/natural-fit/status'),
  ]);

  const runtimeStatus = status?.runtime || status || {};

  const liveDevices = mergeDevices(
    Array.isArray(snapshot.connectedDevices) ? snapshot.connectedDevices : [],
    Array.isArray(devices?.devices) ? devices.devices : [],
    Array.isArray(runtimeStatus?.devices) ? runtimeStatus.devices : []
  );

  const registryDevices = mergeDevices(
    Array.isArray(snapshot.registryDevices) ? snapshot.registryDevices : [],
    Array.isArray(devices?.registry) ? devices.registry : [],
    Array.isArray(runtimeStatus?.registry?.all_devices) ? runtimeStatus.registry.all_devices : []
  );

  const effectiveEngineHealth = snapshot.engineHealth || engineHealth || status?.engine || runtimeStatus?.engine || null;
  const effectiveDeviceDoctor = snapshot.deviceDoctorStatus || deviceDoctorStatus || null;
  const effectiveApplianceReadiness = snapshot.applianceReadiness || applianceReadiness || null;
  const effectiveExportStatus = snapshot.exportStatus || effectiveApplianceReadiness?.ledblinky_export?.status || null;
  const effectiveChannelState = snapshot.channelState || channelState || {};
  const gatewayConnectionStatus = snapshot.connectionStatus || 'unknown';
  const commercialStatus = runtimeStatus?.commercial_ledblinky || status?.commercial_ledblinky || {};
  const commercialRunning = Boolean(commercialStatus.process_running || commercialStatus.is_running);
  const runtimePhysicalBoardCount = runtimeStatus?.registry?.physical_board_count ?? effectiveEngineHealth?.physical_board_count ?? 0;
  const runtimeDiscoveryCount = Array.isArray(runtimeStatus?.registry?.discovery)
    ? runtimeStatus.registry.discovery.length
    : Array.isArray(effectiveEngineHealth?.discovered_devices)
      ? effectiveEngineHealth.discovered_devices.length
      : 0;
  const commercialPhysicalReady = Boolean(
    (commercialStatus.available || commercialRunning) &&
    (runtimePhysicalBoardCount > 0 || runtimeDiscoveryCount > 0)
  );
  const simulationMode = Boolean(
    !commercialPhysicalReady && (
      snapshot.simulationMode ||
      runtimeStatus?.registry?.simulation_mode ||
      effectiveEngineHealth?.simulation_mode
    )
  );
  const engineMode = effectiveEngineHealth?.mode || runtimeStatus?.engine?.mode || 'unknown';
  const engineRunning = Boolean(effectiveEngineHealth?.running || runtimeStatus?.engine?.running);
  const connectedDeviceCount = liveDevices.length;
  const logicalDeviceCount = runtimeStatus?.registry?.logical_device_count ?? effectiveEngineHealth?.logical_device_count ?? connectedDeviceCount;
  const channelsPerLogicalDevice = runtimeStatus?.registry?.channels_per_logical_device ?? effectiveEngineHealth?.channels_per_logical_device ?? null;
  const logicalChannelCapacity = runtimeStatus?.registry?.logical_channel_capacity ?? effectiveEngineHealth?.logical_channel_capacity ?? null;
  const physicalBoardCount = runtimeStatus?.registry?.physical_board_count ?? effectiveEngineHealth?.physical_board_count ?? null;
  const physicalBoardCountSource = runtimeStatus?.registry?.physical_board_count_source ?? effectiveEngineHealth?.physical_board_count_source ?? 'unknown';
  const shimStatus = runtimeStatus?.registry?.shim_status ?? effectiveEngineHealth?.shim_status ?? 'unknown';
  const shimAvailable = runtimeStatus?.registry?.shim_available ?? effectiveEngineHealth?.shim_available ?? null;
  const hardwareStatus = deriveHardwareStatus({
    commercialPhysicalReady,
    connectedDeviceCount,
    logicalDeviceCount,
    simulationMode,
    engineRunning,
    engineMode,
  });
  const logicalSummary = `${logicalDeviceCount} logical LED-Wiz address${logicalDeviceCount === 1 ? '' : 'es'}${channelsPerLogicalDevice ? ` at ${channelsPerLogicalDevice} channels each` : ''}`;
  const controlSummary = logicalDeviceCount > 0 && gatewayConnectionStatus !== 'connected'
    ? `Gateway/WebSocket status is ${gatewayConnectionStatus}; LED runtime reports ${logicalSummary}. Physical board count is ${physicalBoardCount ?? 'unknown'}.`
    : `Gateway/WebSocket status is ${gatewayConnectionStatus}; hardware status is ${hardwareStatus}.`;
  const managerGame = managerStatus?.current_selection
    || managerStatus?.pending_selection_record
    || managerStatus?.last_selection
    || null;
  const selectedGame = snapshot.selectedGame || managerGame;
  const activeUserProfile = snapshot.activeUserProfile || {
    id: snapshot.activeProfileId || 'default',
    name: snapshot.activeProfileName || snapshot.activeProfileId || 'Default',
  };

  return {
    tier1: {
      diagMode: true,
      timestamp: new Date().toISOString(),
      panel: 'led-blinky',
      game: compactSelectedGame(
        selectedGame,
        snapshot.selectedGame ? 'panel_selection' : 'blinky_manager'
      ),
      activeUserProfile,
      cabinet: { playerCount: snapshot.playerCount ?? null },
      scope: 'LED lighting hardware, LED engine, LED profiles, game bindings, channel mapping, and lighting tests',
      connection: {
        gatewayConnectionStatus,
        websocketStatus: gatewayConnectionStatus,
        controlSummary,
        panelStatus: snapshot.currentStatus || gatewayConnectionStatus,
        simulationMode,
        commercialPhysicalReady,
        commercialRunning,
        wsClientCount: snapshot.wsConnectionCount ?? effectiveEngineHealth?.ws_client_count ?? null,
      },
      hardware: {
        hardwareStatus,
        connectedDeviceCount,
        connectedCount: connectedDeviceCount,
        deviceSemantics: runtimeStatus?.registry?.device_semantics || effectiveEngineHealth?.device_semantics || null,
        logicalDeviceCount,
        logicalCount: logicalDeviceCount,
        channelsPerLogicalDevice,
        logicalChannelCapacity,
        physicalBoardCount,
        physicalBoardCountSource,
        shimStatus,
        shimAvailable,
        deviceDoctorStatus: effectiveDeviceDoctor?.status || null,
        deviceDoctorSummary: effectiveDeviceDoctor?.summary || null,
        deviceDoctorNextAction: effectiveDeviceDoctor?.next_action || null,
        deviceDoctorRepairAvailable: effectiveDeviceDoctor?.repair_available ?? null,
        applianceReadinessStatus: effectiveApplianceReadiness?.status || null,
        applianceReadinessSummary: effectiveApplianceReadiness?.summary || null,
        applianceReadinessNextAction: effectiveApplianceReadiness?.next_action || null,
        softwareReady: effectiveApplianceReadiness?.software_ready ?? null,
        physicalValidationStatus: effectiveApplianceReadiness?.physical_validation_status || null,
        ledWizBoards: Array.isArray(effectiveDeviceDoctor?.detected_boards)
          ? effectiveDeviceDoctor.detected_boards.slice(0, 4)
          : [],
        ledBlinkyNoControllerLog: effectiveDeviceDoctor?.commercial_ledblinky?.recent_log_no_controller ?? null,
        ledBlinkyExport: effectiveApplianceReadiness?.ledblinky_export || effectiveExportStatus || null,
        channelSource: effectiveApplianceReadiness?.channel_source || null,
        registryCount: registryDevices.length,
        devices: liveDevices.slice(0, 8).map(compactDevice),
        registryMessage: snapshot.registryMessage || runtimeStatus?.registry?.message || null,
        commercialStatus: {
          available: commercialStatus.available ?? null,
          running: commercialRunning,
          gameLightingActive: commercialStatus.game_lighting_active ?? null,
          currentGame: commercialStatus.current_game || null,
          lastCommand: commercialStatus.last_command || null,
        },
      },
      engine: {
        running: engineRunning,
        mode: engineMode,
        status: effectiveEngineHealth?.status || runtimeStatus?.engine?.status || (engineRunning ? 'running' : 'unknown'),
        activePattern: snapshot.activePatternName || effectiveEngineHealth?.active_pattern || null,
        queueDepth: snapshot.queueDepth ?? effectiveEngineHealth?.queue_depth ?? null,
        pendingCommands: snapshot.pendingCommands ?? effectiveEngineHealth?.pending_commands ?? null,
      },
    },
    tier2: {
      panelState: {
        activeTab: snapshot.activeTab || null,
        mode: snapshot.visualizerState?.mode || 'idle',
        playerCount: snapshot.playerCount ?? null,
        brightness: snapshot.brightness ?? null,
        testEffect: snapshot.testEffect || null,
        currentProfileName: snapshot.profileName || null,
        selectedStoredProfile: snapshot.selectedStoredProfile || null,
        selectedGame: snapshot.selectedGame || null,
        selectedGameProfileName: snapshot.selectedGameProfileName || null,
        designDraft: snapshot.designDraft || null,
        visualizerState: snapshot.visualizerState || null,
      },
      naturalFit: snapshot.naturalFit || naturalFit || null,
      channels: compactChannels(effectiveChannelState),
      profilePreview: snapshot.currentProfileSummary || null,
      recentEngineEvents: Array.isArray(snapshot.engineEvents)
        ? snapshot.engineEvents.slice(-5)
        : Array.isArray(effectiveEngineHealth?.events)
          ? effectiveEngineHealth.events.slice(-5)
          : [],
      blinkyNative: {
        status: blinkyStatus?.status || null,
        managerStatus: managerStatus?.status || null,
        available: blinkyStatus?.available ?? managerStatus?.available ?? null,
        running: blinkyStatus?.is_running ?? managerStatus?.is_running ?? null,
        managerRunning: managerStatus?.running ?? managerStatus?.is_running ?? null,
      },
      diagnosticProof: {
        recent: Array.isArray(proofHistory?.records) ? proofHistory.records : [],
        logPath: proofHistory?.log_path || null,
      },
      ownership: {
        conflictRisk: ownershipStatus?.conflict_risk?.level || null,
        customEngineMode: ownershipStatus?.custom_engine?.mode || null,
        customEngineRunning: ownershipStatus?.custom_engine?.running ?? null,
        commercialBlinkyAvailable: ownershipStatus?.commercial_blinky?.available ?? null,
      },
      warning: snapshot.panelMessage || null,
    },
    tier3: {
      ownership: 'Blinky owns cabinet LED output, LED hardware identity, LED channel mapping, lighting profiles, and game lighting bindings.',
      safety: 'Read-only context only. Distinguish gateway/WebSocket control connection from physical hardware presence. Any LED write must stay behind an ExecutionCard-confirmed /api/local/led route with an allowlisted endpoint.',
      handoffRules: [
        'Arcade encoder/control truth is separate from LED output mapping.',
        'Handheld/gamepad emulator mappings belong outside LED Blinky.',
        'Voice input and TTS behavior belong to Vicky.',
      ],
    },
  };
}

export function buildBlinkyGreeting(ctx) {
  const gatewayStatus = ctx?.tier1?.connection?.gatewayConnectionStatus || ctx?.tier1?.connection?.websocketStatus || 'unknown';
  const hardwareStatus = ctx?.tier1?.hardware?.hardwareStatus || 'unknown';
  const logicalCount = ctx?.tier1?.hardware?.logicalDeviceCount ?? ctx?.tier1?.hardware?.connectedDeviceCount ?? 0;
  const channelsPerAddress = ctx?.tier1?.hardware?.channelsPerLogicalDevice;
  const capacity = ctx?.tier1?.hardware?.logicalChannelCapacity;
  const physicalBoardCount = ctx?.tier1?.hardware?.physicalBoardCount;
  const shimStatus = ctx?.tier1?.hardware?.shimStatus || 'unknown';
  const applianceReadinessStatus = ctx?.tier1?.hardware?.applianceReadinessStatus;
  const applianceReadinessSummary = ctx?.tier1?.hardware?.applianceReadinessSummary;
  const applianceReadinessNextAction = ctx?.tier1?.hardware?.applianceReadinessNextAction;
  const physicalValidationStatus = ctx?.tier1?.hardware?.physicalValidationStatus;
  const deviceDoctorStatus = ctx?.tier1?.hardware?.deviceDoctorStatus;
  const deviceDoctorSummary = ctx?.tier1?.hardware?.deviceDoctorSummary;
  const ledWizBoards = ctx?.tier1?.hardware?.ledWizBoards || [];
  const ledBlinkyNoControllerLog = ctx?.tier1?.hardware?.ledBlinkyNoControllerLog;
  if (applianceReadinessStatus) {
    return `Blinky appliance readiness is ${applianceReadinessStatus}. ${applianceReadinessSummary || 'Readiness summary loaded.'} Physical validation is ${physicalValidationStatus || 'unknown'}. Next action: ${applianceReadinessNextAction || 'review Device Doctor status.'}`;
  }
  if (ledWizBoards.length > 0 && ledBlinkyNoControllerLog) {
    const board = ledWizBoards[0];
    return `Blinky diagnosis is live. Windows sees LED-Wiz Unit ${board.unit || '?'} (${board.vid_pid || 'FAFA:unknown'}), but LEDBlinky recently logged no LED controllers detected. Device Doctor status is ${deviceDoctorStatus || 'needs_repair'}: ${deviceDoctorSummary || 'repair is available from the Hardware tab.'}`;
  }
  if (logicalCount > 0) {
    return `Blinky diagnosis is live. Gateway/WebSocket status is ${gatewayStatus}; LED runtime reports ${logicalCount} logical LED-Wiz address${logicalCount === 1 ? '' : 'es'}${channelsPerAddress ? ` at ${channelsPerAddress} channels each` : ''}${capacity ? ` (${capacity} logical channel capacity)` : ''}. Physical board count is ${physicalBoardCount ?? 'unknown'}; shim pipe is ${shimStatus}.`;
  }
  return `Blinky diagnosis is live. Gateway/WebSocket status is ${gatewayStatus}; hardware status is ${hardwareStatus}.`;
}
