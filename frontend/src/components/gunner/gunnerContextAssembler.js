/**
 * Arcade Assistant Human Index
 * Owner: Gunner
 * Panel: gunner
 * Purpose: Read-only Engineering Bay / Diagnostic Mode context source for the
 * canonical GunnerPanel.
 * Owns: Compacting Gunner panel state and local Gunner API reads into tiered
 * sidebar context for light-gun identity, scan state, calibration visibility,
 * profiles, registry, modes, and advice.
 * Does not own: File writes, emulator launch behavior, LaunchBox/emulator
 * portability, external Gun Build folders, hardware activation, profile apply,
 * calibration writes, or AI transport.
 * Routes called: GET /api/local/gunner/devices,
 * GET /api/local/gunner/profiles?user_id=guest,
 * GET /api/local/gunner/registry, GET /api/local/gunner/modes,
 * GET /api/local/gunner/advice, GET /api/local/gunner/readiness,
 * POST /api/local/gunner/diagnose.
 * Safety: READ_ONLY. Failed context reads degrade to null context fragments.
 * Legacy boundary: Replaces no live route by itself; supports GunnerPanel after
 * the old lightguns panel was retired as legacy.
 * Related files: frontend/src/components/gunner/GunnerPanel.jsx,
 * frontend/src/panels/index.json, frontend/src/components/Assistants.jsx.
 */

import { buildStandardHeaders } from '../../utils/identity';

const PANEL_HEADERS = buildStandardHeaders({
  panel: 'gunner',
  scope: 'state',
  extraHeaders: { 'Content-Type': 'application/json' },
});

async function safeFetch(url) {
  try {
    const res = await fetch(url, { headers: PANEL_HEADERS });
    if (!res.ok) return null;
    return await res.json();
  } catch {
    return null;
  }
}

async function safePost(url, body) {
  try {
    const res = await fetch(url, {
      method: 'POST',
      headers: PANEL_HEADERS,
      body: JSON.stringify(body || {}),
    });
    if (!res.ok) return null;
    return await res.json();
  } catch {
    return null;
  }
}

function compactDevice(device = {}, index) {
  return {
    id: device.id || null,
    player: device.player || (index === 0 ? '1P' : index === 1 ? '2P' : `P${index + 1}`),
    name: device.name || 'Light Gun Device',
    model: device.model || device.type || null,
    connected: Boolean(device.connected),
    vid: device.vid || null,
    pid: device.pid || null,
    firmware: device.firmware || null,
    battery: typeof device.battery === 'number' ? device.battery : null,
  };
}

export async function assembleGunnerContext(snapshot = {}) {
  const runtimeContext = {
    panelState: {
      activeTab: snapshot.activeTab || null,
      hasScanned: Boolean(snapshot.hasScanned),
      alert: snapshot.alertMessage || null,
    },
  };

  const [deviceData, profileData, registryData, modesData, adviceData, readinessData, diagnosisData] = await Promise.all([
    safeFetch('/api/local/gunner/devices'),
    safeFetch('/api/local/gunner/profiles?user_id=guest'),
    safeFetch('/api/local/gunner/registry'),
    safeFetch('/api/local/gunner/modes'),
    safeFetch('/api/local/gunner/advice'),
    safeFetch('/api/local/gunner/readiness'),
    safePost('/api/local/gunner/diagnose', { context: runtimeContext }),
  ]);

  const apiDevices = Array.isArray(deviceData?.devices)
    ? deviceData.devices
    : Array.isArray(deviceData)
      ? deviceData
      : [];

  const panelDevices = Array.isArray(snapshot.devices) ? snapshot.devices : [];
  const devices = panelDevices.length ? panelDevices : apiDevices;

  return {
    tier1: {
      diagMode: true,
      timestamp: new Date().toISOString(),
      panel: 'gunner',
      scope: 'light gun hardware, Sinden/Gun4IR/AimTrak identity, calibration, profiles, and shooter modes',
      scan: {
        active: Boolean(snapshot.scanning),
        hasScanned: Boolean(snapshot.hasScanned),
        lastSync: snapshot.lastSync ? snapshot.lastSync.toISOString?.() || String(snapshot.lastSync) : null,
        alert: snapshot.alertMessage || null,
        mockHardwareEnabled: Boolean(snapshot.mockHardwareEnabled),
      },
      hardware: {
        detectedCount: devices.length,
        connectedCount: devices.filter((device) => device?.connected).length,
        devices: devices.slice(0, 8).map(compactDevice),
      },
      readiness: diagnosisData?.readiness || readinessData || snapshot.readiness || null,
      diagnosis: diagnosisData || null,
    },
    tier2: {
      panelState: {
        activeTab: snapshot.activeTab || null,
        calibrationVisible: snapshot.activeTab === 'calibration',
        profilesVisible: snapshot.activeTab === 'profiles',
      },
      profiles: {
        count: Array.isArray(profileData?.profiles) ? profileData.profiles.length : null,
        items: Array.isArray(profileData?.profiles) ? profileData.profiles.slice(0, 8) : [],
      },
      registry: {
        models: Array.isArray(registryData?.models) ? registryData.models.slice(0, 8) : registryData,
      },
      modes: Array.isArray(modesData?.modes) ? modesData.modes.slice(0, 8) : modesData,
      advice: adviceData || null,
    },
    tier3: {
      ownership: 'Gunner owns Retro Shooter light gun detection, guided calibration, local calibration profiles, and retro shooter mode guidance.',
      safety: 'Voice may read and diagnose. Calibration/profile/tendency writes require chat or UI confirmation. Gunner does not own vendor hardware sync in V1.',
      handoffRules: [
        'Cabinet arcade buttons and joysticks belong to Controller Chuck.',
        'Handheld/gamepad emulator controls belong to Controller Wizard.',
        'LED output belongs to LED Blinky.',
      ],
    },
  };
}

export function buildGunnerGreeting(ctx) {
  const count = ctx?.tier1?.hardware?.detectedCount ?? 0;
  const alert = ctx?.tier1?.scan?.alert;
  if (alert) return `Gunner diagnosis is live. I see ${count} light gun device${count === 1 ? '' : 's'} and the current alert is: ${alert}.`;
  return `Gunner diagnosis is live. I see ${count} light gun device${count === 1 ? '' : 's'} from the latest scan.`;
}
