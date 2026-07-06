/**
 * AutoConfigureSection - Console Wizard auto-configure UI
 *
 * Shows connected gamepad-class devices and provides guarded batch configuration
 * for certified Wizard lanes.
 */
import { useState, useEffect, useCallback } from 'react';
import './auto-configure.css';

const API_BASE = '/api/local/console_wizard';
const APPLY_ALL_CONFIRMATION = 'APPLY AUTO-CONFIGURE ALL';
const PARKED_WIZARD_TARGET_IDS = new Set(['xenia', 'vita3k']);

const ARCADE_ENCODER_PATTERN = /(?:arcade[_\s-]?encoder|keyboard[_\s-]?encoder|pactotech|ipac|i-pac|ultimarc|encoder board)/i;
const LED_CONTROLLER_PATTERN = /(?:led[_\s-]?controller|led[_\s-]?blinky|led-wiz|ledwiz|fafa[:_ -]?00f[0-7])/i;

const isLightingDevice = (device = {}) => {
  const role = String(device.suggested_role || device.role || device.type || '').toLowerCase();
  const domain = String(device.controller_domain || '').toLowerCase();
  const deviceClass = String(device.device_class || device.deviceClass || '').toLowerCase();
  const vidPid = String(device.vid_pid || `${device.vid || ''}:${device.pid || ''}`).toLowerCase();
  const text = [
    role,
    domain,
    deviceClass,
    device.product,
    device.name,
    device.manufacturer,
    device.interface,
    vidPid,
  ].filter(Boolean).join(' ');
  return role === 'led_controller'
    || domain === 'led_blinky'
    || deviceClass === 'led_controller'
    || LED_CONTROLLER_PATTERN.test(text);
};

const isArcadeEncoderDevice = (device = {}) => {
  if (isLightingDevice(device)) return false;
  const role = String(device.suggested_role || device.role || device.type || '').trim();
  const text = [
    role,
    device.product,
    device.name,
    device.manufacturer,
    device.interface,
    device.device_class,
  ].filter(Boolean).join(' ');
  return role.toLowerCase() === 'arcade_encoder' || ARCADE_ENCODER_PATTERN.test(text);
};

const isWizardGamepadDevice = (device = {}) => {
  if (isLightingDevice(device) || isArcadeEncoderDevice(device)) return false;
  if (device.selectable_by_wizard === false) return false;
  const role = String(device.suggested_role || device.role || '').toLowerCase();
  const domain = String(device.controller_domain || '').toLowerCase();
  if (domain && domain !== 'controller_wizard') return false;
  const text = [device.product, device.name, device.manufacturer, device.interface]
    .filter(Boolean)
    .join(' ');
  return (
    role.includes('gamepad')
    || role.includes('controller')
    || device.xinput
    || /(?:gamepad|controller|xinput|dualshock|8bitdo|switch pro)/i.test(text)
  );
};

const isSavedPreferenceDevice = (device) => {
  const value = device || {};
  return value.scan_fallback === 'saved_gamepad_preferences'
    || value.source === 'saved_gamepad_preferences'
    || value.device_class === 'saved_gamepad_preferences';
};

const selectPrimaryDevice = (devices) =>
  devices.find(device => isWizardGamepadDevice(device) && !isSavedPreferenceDevice(device))
  || devices.find(isWizardGamepadDevice)
  || null;

const describeEncoderDevice = (device = {}) =>
  device.product || device.name || device.board_type || 'Arcade encoder board';

const describeLightingDevice = (device = {}) =>
  device.product || device.name || 'LED controller';

const resultTone = (status) => {
  if (status === 'applied' || status === 'ready' || status === 'unchanged') return 'ok';
  if (status === 'preview_only' || status === 'snapshot_only' || status === 'missing') return 'info';
  if (status === 'blocked') return 'warn';
  return 'fail';
};

const isNotInstalledResult = (result = {}) => {
  const reason = String(result.reason || '').toLowerCase();
  return result.status === 'missing'
    && (
      reason.includes('emulator config folder is missing')
      || reason.includes('will not create emulator installs')
    );
};

const resultLabel = (status) => ({
  ready: 'READY',
  applied: 'APPLIED',
  unchanged: 'UNCHANGED',
  preview_only: 'PREVIEW',
  snapshot_only: 'SNAPSHOT',
  missing: 'MISSING',
  blocked: 'BLOCKED',
  failed: 'FAILED',
  unsupported: 'UNSUPPORTED',
}[status] || String(status || 'UNKNOWN').toUpperCase());

const isVerifiedAppliedResult = (result = {}) => {
  const status = String(result.status || '').toLowerCase();
  const serviceStatus = String(result.service_status || '').toLowerCase();
  return status === 'applied'
    || status === 'unchanged'
    || (status === 'ready' && serviceStatus.startsWith('no_changes'));
};

const displayResultLabel = (result = {}) =>
  isNotInstalledResult(result)
    ? 'NOT INSTALLED'
    : isVerifiedAppliedResult(result)
      ? 'APPLIED'
      : resultLabel(result.status);

export default function AutoConfigureSection({
  fetchJSON,
  controllerNameOverride = '',
  userProfileId = 'guest',
  userDisplayName = 'Guest',
}) {
  const [devices, setDevices] = useState([]);
  const [deviceError, setDeviceError] = useState(null);
  const [scanLoading, setScanLoading] = useState(false);

  // Auto-configure state
  const [configuring, setConfiguring] = useState(false);
  const [applying, setApplying] = useState(false);
  const [savingProfileMapping, setSavingProfileMapping] = useState(false);
  const [configResult, setConfigResult] = useState(null);

  // Scan for connected devices
  const scanDevices = useCallback(async () => {
    setScanLoading(true);
    setDeviceError(null);
    try {
      const query = userProfileId ? `?user_profile_id=${encodeURIComponent(userProfileId)}` : '';
      const resp = await fetchJSON(`${API_BASE}/devices${query}`);
      setDevices(resp.devices || []);
    } catch (err) {
      setDeviceError(err.message || 'Device scan failed');
      setDevices([]);
    } finally {
      setScanLoading(false);
    }
  }, [fetchJSON, userProfileId]);

  // Scan on mount
  useEffect(() => {
    scanDevices();
  }, [scanDevices]);

  const scannedPrimaryDevice = selectPrimaryDevice(devices);
  const encoderDevices = devices.filter(isArcadeEncoderDevice);
  const lightingDevices = devices.filter(isLightingDevice);
  const liveWizardGamepadDevice = devices.find(device =>
    isWizardGamepadDevice(device) && !isSavedPreferenceDevice(device)
  );
  const savedPreferenceDevice = (!scannedPrimaryDevice && devices.length === 0 && controllerNameOverride)
    ? {
        product: controllerNameOverride,
        suggested_role: 'gamepad',
        source: 'saved_gamepad_preferences',
      }
    : null;
  const primaryDevice = scannedPrimaryDevice || savedPreferenceDevice;
  const selectedDeviceId = scannedPrimaryDevice?.device_id || null;
  const hasDisplayDevice = Boolean(primaryDevice);

  const deviceLabel = primaryDevice
    ? `${primaryDevice.product || primaryDevice.name || 'Unknown Device'}`
    : 'No handheld gamepad';

  const deviceMeta = primaryDevice
    ? [
        primaryDevice.num_buttons != null && `${primaryDevice.num_buttons} btn`,
        primaryDevice.num_axes != null && `${primaryDevice.num_axes} axes`,
        primaryDevice.num_hats != null && `${primaryDevice.num_hats} hat`,
        primaryDevice.xinput && 'XInput',
      ].filter(Boolean).join(' - ')
    : '';

  const canApplyPreview = Boolean(
    configResult?.dry_run
    && configResult?.safe_to_apply
    && configResult?.plan_fingerprint
  );

  // Preview all Wizard-owned lanes. The backend decides which lanes are safe.
  const handleConfigureAllPreview = async () => {
    setConfiguring(true);
    setConfigResult(null);
    try {
      const resp = await fetchJSON(`${API_BASE}/auto-configure-all`, {
        method: 'POST',
        scope: 'state',
        body: {
          dry_run: true,
          device_id: selectedDeviceId,
          user_profile_id: userProfileId,
        },
      });
      setConfigResult(resp);
    } catch (err) {
      setConfigResult({ status: 'error', message: err.message });
    } finally {
      setConfiguring(false);
    }
  };

  // Apply the exact previewed batch plan. Stale fingerprints are rejected by the backend.
  const handleApplyReadyLanes = async () => {
    if (!configResult?.plan_fingerprint) return;
    setApplying(true);
    try {
      const resp = await fetchJSON(`${API_BASE}/auto-configure-all`, {
        method: 'POST',
        scope: 'config',
        body: {
          dry_run: false,
          confirmation: APPLY_ALL_CONFIRMATION,
          plan_fingerprint: configResult.plan_fingerprint,
          device_id: selectedDeviceId,
          user_profile_id: userProfileId,
        },
      });
      setConfigResult(resp);
    } catch (err) {
      setConfigResult({ status: 'error', message: err.message });
    } finally {
      setApplying(false);
    }
  };

  const handleSaveFallbackForProfile = async () => {
    setSavingProfileMapping(true);
    try {
      const query = userProfileId ? `?user_profile_id=${encodeURIComponent(userProfileId)}` : '';
      const preferenceResult = await fetchJSON(`/api/local/console/gamepad/preferences${query}`);
      const preferences = preferenceResult?.preferences || {};
      if (preferenceResult?.status !== 'ok' || !preferences.profile_id || !preferences.mappings) {
        throw new Error('No complete fallback Controller Wizard mapping is available to save.');
      }
      await fetchJSON('/api/local/console/gamepad/preferences', {
        method: 'POST',
        scope: 'config',
        body: {
          ...preferences,
          user_profile_id: userProfileId,
        },
      });
      await scanDevices();
      if (configResult) {
        await handleConfigureAllPreview();
      }
    } catch (err) {
      setConfigResult({
        status: 'error',
        message: err.message || 'Failed to save profile-specific Controller Wizard mapping.',
      });
    } finally {
      setSavingProfileMapping(false);
    }
  };

  const configResultEntries = Object.entries(configResult?.results || {})
    .filter(([emu]) => !PARKED_WIZARD_TARGET_IDS.has(String(emu || '').toLowerCase()));
  const configResultFailed = ['error', 'failed', 'scanner_error', 'no_devices', 'no_suitable_device'].includes(configResult?.status);
  const configStatusClass = configResultFailed ? 'error' : 'info';
  const notInstalledCount = configResultEntries.filter(([, result]) => isNotInstalledResult(result)).length;
  const visibleSummary = configResultEntries.reduce((summary, [, result]) => {
    const status = String(result?.status || '').toLowerCase();
    if (Object.prototype.hasOwnProperty.call(summary, status)) {
      summary[status] += 1;
    }
    return summary;
  }, {
    ready: 0,
    applied: 0,
    unchanged: 0,
    preview_only: 0,
    snapshot_only: 0,
  });
  const verifiedAppliedCount = configResultEntries.filter(([, result]) =>
    isVerifiedAppliedResult(result)
  ).length;
  const actionableReadyCount = configResultEntries.filter(([, result]) =>
    String(result?.status || '').toLowerCase() === 'ready' && !isVerifiedAppliedResult(result)
  ).length;
  const savedMappingNotice = isSavedPreferenceDevice(primaryDevice);
  const showEncoderWarning = encoderDevices.length > 0 && !liveWizardGamepadDevice;
  const showLightingWarning = lightingDevices.length > 0 && !liveWizardGamepadDevice;
  const preferenceSource = configResult?.gamepad_preferences_source || primaryDevice?.preference_source || null;
  const preferenceLabel = preferenceSource === 'user_tendency'
    ? `Using ${userDisplayName}'s saved Controller Wizard mapping.`
    : preferenceSource === 'global_fallback'
      ? `No saved Controller Wizard mapping for ${userDisplayName}; using the machine fallback mapping. Save a mapping to make this profile-specific.`
      : null;
  const canSaveFallbackForProfile = preferenceSource === 'global_fallback' && userProfileId;
  const savedMappingStatusClass = preferenceSource === 'user_tendency' ? 'info' : 'warning';

  return (
    <section className="auto-configure-section">
      <div className="auto-configure-header">
        <div className="auto-configure-device-info">
          <span className={`device-pill ${hasDisplayDevice ? 'connected' : 'none'}`}>
            <span className="material-symbols-outlined">
              {hasDisplayDevice ? 'sports_esports' : 'warning'}
            </span>
            {deviceLabel}
          </span>
          {deviceMeta && <span className="device-meta">{deviceMeta}</span>}
          <button
            className="scan-btn"
            onClick={scanDevices}
            disabled={scanLoading}
            title="Rescan connected devices"
          >
            <span className="material-symbols-outlined">
              {scanLoading ? 'hourglass_empty' : 'search'}
            </span>
            Scan
          </button>
        </div>

        <div className="auto-configure-actions">
          <button
            className="auto-config-btn primary"
            onClick={handleConfigureAllPreview}
            disabled={configuring || !primaryDevice}
            title="Preview auto-configure plan for all Wizard-owned emulator lanes"
          >
            <span className="material-symbols-outlined">
              {configuring ? 'hourglass_empty' : 'bolt'}
            </span>
            {configuring ? 'PREVIEWING...' : 'CONFIGURE ALL WIZARD TARGETS'}
          </button>
          {canApplyPreview && (
            <button
              className="auto-config-btn apply"
              onClick={handleApplyReadyLanes}
              disabled={applying}
              title="Apply only lanes marked ready in this preview"
            >
              <span className="material-symbols-outlined">
                {applying ? 'hourglass_empty' : 'check_circle'}
              </span>
              {applying ? 'APPLYING...' : 'APPLY READY LANES'}
            </button>
          )}
        </div>
      </div>

      {/* Device error */}
      {deviceError && (
        <div className="auto-configure-status error">
          <strong>Device scan error:</strong> {deviceError}
        </div>
      )}

      {showEncoderWarning && (
        <div className="auto-configure-status warning">
          <strong>Controller Chuck device detected:</strong>{' '}
          {encoderDevices.map(describeEncoderDevice).join(', ')} is an arcade/cabinet encoder, not a handheld gamepad.
        </div>
      )}

      {showLightingWarning && (
        <div className="auto-configure-status warning">
          <strong>LEDBlinky lighting hardware detected:</strong>{' '}
          {lightingDevices.map(describeLightingDevice).join(', ')} belongs to LED/Blinky, not Controller Wizard.
        </div>
      )}

      {(savedMappingNotice || preferenceLabel) && (
        <div className={`auto-configure-status ${savedMappingStatusClass}`}>
          <strong>{savedMappingNotice ? 'No live controller detected:' : 'Saved mapping:'}</strong>{' '}
          {preferenceLabel || 'Using saved Controller Wizard mapping.'}
          {canSaveFallbackForProfile && (
            <button
              className="auto-config-btn apply"
              onClick={handleSaveFallbackForProfile}
              disabled={savingProfileMapping}
              title={`Save the current fallback Controller Wizard mapping for ${userDisplayName}`}
            >
              <span className="material-symbols-outlined">
                {savingProfileMapping ? 'hourglass_empty' : 'save'}
              </span>
              {savingProfileMapping ? 'SAVING...' : `SAVE FOR ${userDisplayName.toUpperCase()}`}
            </button>
          )}
        </div>
      )}

      {/* Bulk result */}
      {configResult && (
        <div className={`auto-configure-status ${configResult.status === 'completed' ? 'success' : configStatusClass}`}>
          {!configResultFailed ? (
            <>
              <strong>
                {configResult.dry_run ? 'Preview ready' : 'Batch apply complete'}
              </strong>
              {configResult.summary && (
                <span className="batch-summary">
                  {verifiedAppliedCount} applied - {actionableReadyCount} ready - {notInstalledCount} not installed - {visibleSummary.preview_only + visibleSummary.snapshot_only} reported only
                </span>
              )}
              <span className="device-tag">
                {configResult.device?.product || 'Device'} ({configResult.device?.device_class})
              </span>
              {configResult.warning && (
                <span className="batch-summary">{configResult.warning}</span>
              )}
              {configResultEntries.length > 0 && (
                <div className="result-grid">
                  {configResultEntries.map(([emu, r]) => (
                    <span
                      key={emu}
                      className={`result-chip ${resultTone(r.status)}`}
                      title={r.reason || r.status}
                    >
                      [{displayResultLabel(r)}] {emu}
                    </span>
                  ))}
                </div>
              )}
            </>
          ) : (
            <strong>[X] {configResult.message || configResult.status}</strong>
          )}
        </div>
      )}

    </section>
  );
}
