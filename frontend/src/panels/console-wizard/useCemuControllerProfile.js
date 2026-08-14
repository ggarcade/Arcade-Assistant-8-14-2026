import { useCallback, useRef, useState } from 'react';
import { getGatewayUrl } from '../../services/gateway';
import { buildStandardHeaders } from '../../utils/identity';
import { generateCorrelationId } from '../../utils/network';

const API_BASE = getGatewayUrl();

const CEMU_UNSAFE_REQUEST_TEXT_PATTERN = /(?:[A-Za-z]:[\\/]|\\\\|<\s*\/?\s*[A-Za-z]|(?:apply|restore|backup)\s+(?:cemu|dolphin))/i;
const CEMU_METADATA_RELATIVE_PATH_PATTERN = /^\.aa\/backups\/cemu\/.+\.metadata\.json$/;
const CEMU_BACKUP_CREATE_ROUTE_ACKNOWLEDGEMENT = 'BACKUP CEMU CONTROLLER PROFILE';
const CEMU_APPLY_ROUTE_ACKNOWLEDGEMENT = 'APPLY CEMU CONTROLLER PROFILE';
const CEMU_RESTORE_ROUTE_ACKNOWLEDGEMENT = 'RESTORE CEMU CONTROLLER PROFILE';
const CEMU_DEVICE_REDETECT_MESSAGE =
  'The selected controller is no longer the reviewed live device. Re-detect it and rerun Cemu preview.';

export const isCurrentWizardCemuDevice = (device = null) => {
  if (!device || typeof device !== 'object') return false;
  const deviceId = typeof device.device_id === 'string' ? device.device_id.trim() : '';
  const domain = typeof device.controller_domain === 'string'
    ? device.controller_domain.trim().toLowerCase()
    : '';
  const source = [device.source, device.scan_fallback]
    .filter((value) => typeof value === 'string')
    .join(' ')
    .toLowerCase();
  return Boolean(
    deviceId
    && device.connected === true
    && device.selectable_by_wizard === true
    && domain === 'controller_wizard'
    && deviceId !== 'saved-gamepad-preferences'
    && !/(?:saved|preference|offline)/.test(source)
  );
};

export const cemuDeviceRequestMatchesCurrent = (
  requestIdentity,
  currentGeneration,
  currentDeviceId,
) => Boolean(
  requestIdentity
  && requestIdentity.generation === currentGeneration
  && requestIdentity.deviceId === currentDeviceId
);

const cemuBindingFailureMessage = (result = null) => {
  const detail = result?.detail && typeof result.detail === 'object' ? result.detail : null;
  const code = String(
    detail?.error
    || detail?.code
    || detail?.status
    || result?.error
    || result?.code
    || result?.status
    || result?.route_status
    || result?.service_status
    || '',
  ).toLowerCase();
  if (
    code.includes('controller_binding')
    || code.includes('controller_device')
    || code.includes('device_selection')
    || code.includes('live_rebind')
    || code.includes('device_excluded')
    || code.includes('device_ownership')
    || code.includes('device_scan')
    || code.includes('rebind_required')
    || code.includes('live_binding_incomplete')
    || code.includes('controller_chuck_owned')
    || code.includes('led_blinky_owned')
  ) {
    return CEMU_DEVICE_REDETECT_MESSAGE;
  }
  return null;
};

const cemuPreviewFingerprint = (previewResult = null) => {
  const fingerprint = previewResult?.fingerprints?.preview_fingerprint;
  return typeof fingerprint === 'string' && fingerprint.trim()
    ? fingerprint.trim()
    : null;
};

const cemuTargetIdentityHash = (previewResult = null) => {
  const targetIdentityHash = previewResult?.fingerprints?.target_identity_hash;
  return typeof targetIdentityHash === 'string' && targetIdentityHash.trim()
    ? targetIdentityHash.trim()
    : null;
};

const buildCemuProposedConfigIntent = (previewResult = null, userProfileId = null) => {
  const normalizedProfileId = typeof userProfileId === 'string' ? userProfileId.trim() : '';
  const deviceId = previewResult?.device_id;
  const bindingFingerprint = previewResult?.controller_binding_fingerprint;
  if (!normalizedProfileId || previewResult?.safe_to_apply !== true) return null;
  if (typeof deviceId !== 'string' || !deviceId.trim()) return null;
  if (typeof bindingFingerprint !== 'string' || !bindingFingerprint.trim()) return null;

  return {
    user_profile_id: normalizedProfileId,
    device_id: deviceId.trim(),
    controller_binding_fingerprint: bindingFingerprint.trim(),
  };
};

const cemuBackupMetadataRelativePath = (backup = null) => {
  const value = backup?.metadata_relative_path || backup?.backup_metadata_relative_path;
  if (typeof value !== 'string') return null;
  const trimmed = value.trim();
  if (!trimmed) return null;
  if (trimmed.includes('\\')) return null;
  if (!CEMU_METADATA_RELATIVE_PATH_PATTERN.test(trimmed)) return null;
  if (/(^|\/)(?:\.|\.\.)(?:\/|$)/.test(trimmed)) return null;
  if (CEMU_UNSAFE_REQUEST_TEXT_PATTERN.test(trimmed)) return null;
  return trimmed;
};

const cemuSelectedBackupMetadataRelativePathFromList = (
  backupsResult = null,
  selectedMetadataRelativePath = null,
) => {
  if (typeof selectedMetadataRelativePath !== 'string' || !selectedMetadataRelativePath.trim()) {
    return null;
  }
  const backups = Array.isArray(backupsResult?.backups) ? backupsResult.backups : [];
  const selected = backups.find((backup) =>
    cemuBackupMetadataRelativePath(backup) === selectedMetadataRelativePath.trim(),
  );
  return cemuBackupMetadataRelativePath(selected);
};

const cemuSelectedRestoreEligibleBackupMetadataRelativePathFromList = (
  backupsResult = null,
  selectedMetadataRelativePath = null,
) => {
  if (typeof selectedMetadataRelativePath !== 'string' || !selectedMetadataRelativePath.trim()) {
    return null;
  }
  const backups = Array.isArray(backupsResult?.backups) ? backupsResult.backups : [];
  const selected = backups.find((backup) =>
    cemuBackupMetadataRelativePath(backup) === selectedMetadataRelativePath.trim(),
  );
  if (selected?.restore_eligible !== true) return null;
  return cemuBackupMetadataRelativePath(selected);
};

const cemuApplyPlanHashFromResult = (result = null) =>
  result?.apply_plan_hash || result?.fingerprints?.apply_plan_hash || null;

const cemuApplyPlanPreviewFingerprintFromResult = (result = null) =>
  result?.preview_fingerprint || result?.fingerprints?.preview_fingerprint || null;

const cemuApplyPlanProposedHashFromResult = (result = null) =>
  result?.proposed_hash || result?.fingerprints?.proposed_hash || null;

const cemuApplyPlanBackupMetadataRelativePathFromResult = (result = null) =>
  cemuBackupMetadataRelativePath({
    metadata_relative_path: result?.backup_metadata_relative_path,
  });

const cemuApplyPlanReadyWithoutConsent = (result = null) =>
  result?.apply_plan?.ready_to_apply_without_consent_synthetic === true;

const cemuBackupCreateArtifactMetadataRelativePath = (backupCreateResult = null) =>
  cemuBackupMetadataRelativePath(backupCreateResult?.backup_artifact);

const cemuBackupCreateErrorMessage = (result = null, fallback = 'Cemu rollback backup preparation failed.') => {
  const routeStatus = typeof result?.route_status === 'string' ? result.route_status : '';
  const serviceStatus = typeof result?.service_status === 'string' ? result.service_status : '';

  if (routeStatus === 'preview_fingerprint_mismatch_backup') {
    return 'Cemu profile changed since preview. Rerun preview before preparing a rollback backup.';
  }
  if (routeStatus === 'target_identity_hash_mismatch_backup') {
    return 'Cemu target profile changed since preview. Rerun preview before preparing a rollback backup.';
  }
  if (routeStatus === 'cemu_running_backup_refused' || serviceStatus === 'cemu_process_running') {
    return 'Close Cemu before preparing a rollback backup.';
  }
  if (routeStatus === 'cemu_process_unknown_backup_refused' || serviceStatus === 'cemu_process_unknown') {
    return 'Cemu process state could not be verified. Confirm Cemu is closed, then retry.';
  }
  if (routeStatus === 'operator_confirmation_phrase_mismatch_backup') {
    return 'Rollback backup preparation was refused by the backend route gate.';
  }
  if (typeof result?.detail === 'string' && result.detail) return result.detail;
  if (routeStatus) return routeStatus.replaceAll('_', ' ');
  if (serviceStatus) return serviceStatus.replaceAll('_', ' ');
  return fallback;
};

const cemuApplyErrorMessage = (result = null, fallback = 'Cemu controller profile Apply failed.') => {
  const routeStatus = typeof result?.route_status === 'string' ? result.route_status : '';
  const serviceStatus = typeof result?.service_status === 'string' ? result.service_status : '';
  const combinedStatus = routeStatus || serviceStatus;
  const bindingFailure = cemuBindingFailureMessage(result);

  if (bindingFailure) return bindingFailure;

  if (
    routeStatus === 'operator_confirmation_phrase_mismatch'
    || routeStatus === 'route_internal_inconsistency'
    || serviceStatus === 'operator_confirmation_phrase_mismatch'
  ) {
    return 'Internal Apply confirmation failed. Rerun pre-flight before trying again.';
  }
  if (
    routeStatus === 'preview_fingerprint_mismatch'
    || routeStatus === 'expected_proposed_hash_mismatch'
    || routeStatus === 'apply_plan_hash_mismatch'
  ) {
    return 'Cemu state changed since pre-flight. Rerun preview, regenerate the proposed diff, then rerun pre-flight.';
  }
  if (routeStatus === 'cemu_running_apply_refused' || serviceStatus === 'cemu_running_apply_refused') {
    return 'Close Cemu first, then rerun pre-flight before applying.';
  }
  if (routeStatus === 'backup_metadata_missing' || serviceStatus === 'backup_metadata_missing') {
    return 'The selected rollback backup is no longer available. Refresh backups or prepare a new rollback backup.';
  }
  if (combinedStatus.includes('rolled_back')) {
    return 'Cemu Apply did not complete; the backend restored the original profile bytes.';
  }
  if (serviceStatus === 'temp_written_replace_failed' || routeStatus === 'temp_written_replace_failed') {
    return 'Cemu Apply could not replace the live profile after writing a temp file. Inspect the live profile and temp file before retrying.';
  }
  if (routeStatus === 'plan_not_ready') {
    return 'The pre-flight plan is no longer ready. Rerun pre-flight before applying.';
  }
  if (
    routeStatus === 'target_drifted_between_plan_and_apply'
    || routeStatus === 'environmental_proof_drifted_between_plan_and_apply'
    || routeStatus === 'cemu_process_no_longer_dead'
  ) {
    return 'Cemu state changed between pre-flight and Apply. Rerun preview, proposed diff, and pre-flight.';
  }
  if (combinedStatus) return combinedStatus.replaceAll('_', ' ');
  return fallback;
};

const cemuRestoreErrorMessage = (result = null, fallback = 'Cemu controller profile Restore failed.') => {
  const routeStatus = typeof result?.route_status === 'string' ? result.route_status : '';
  const serviceStatus = typeof result?.service_status === 'string' ? result.service_status : '';
  const combinedStatus = routeStatus || serviceStatus;

  if (
    routeStatus === 'operator_confirmation_phrase_mismatch'
    || routeStatus === 'route_internal_inconsistency'
    || serviceStatus === 'operator_confirmation_phrase_mismatch'
  ) {
    return 'Internal Restore confirmation failed. Refresh backups before trying again.';
  }
  if (
    routeStatus === 'cemu_process_not_dead'
    || routeStatus === 'cemu_exe_started_during_restore'
    || serviceStatus === 'cemu_process_not_dead'
    || serviceStatus === 'cemu_exe_started_during_restore'
  ) {
    return 'Close Cemu, then retry Restore.';
  }
  if (routeStatus === 'environmental_proof_drifted' || serviceStatus === 'environmental_proof_drifted') {
    return 'The Cemu environment changed. Drift override is not available in this Restore lane.';
  }
  if (routeStatus === 'temp_path_already_exists' || serviceStatus === 'temp_path_already_exists') {
    return 'Temporary restore path already exists. Inspection is required before retrying.';
  }
  if (
    routeStatus === 'backup_metadata_missing'
    || routeStatus === 'metadata_outside_drive_root'
    || routeStatus === 'metadata_missing'
    || routeStatus === 'metadata_not_file'
    || routeStatus === 'metadata_json_error'
    || routeStatus === 'metadata_read_error'
    || routeStatus === 'metadata_not_object'
    || routeStatus === 'backup_schema_mismatch'
    || routeStatus === 'unsupported_config_kind'
    || routeStatus === 'backup_bak_missing_or_corrupt'
    || routeStatus === 'missing_original_path'
    || routeStatus === 'target_outside_drive_root'
    || routeStatus === 'target_not_cemu_controller_profile'
    || serviceStatus === 'backup_metadata_missing'
    || serviceStatus === 'metadata_missing'
    || serviceStatus === 'metadata_not_file'
    || serviceStatus === 'backup_bak_missing_or_corrupt'
  ) {
    return 'The selected rollback backup is unavailable or failed integrity checks. Refresh backups or select another eligible backup.';
  }
  if (combinedStatus.includes('rolled_back')) {
    return 'Cemu Restore did not complete; the backend restored the pre-restore state.';
  }
  if (routeStatus === 'service_error' || serviceStatus === 'service_error') {
    return 'Cemu Restore service failed. Inspect backup references before retrying.';
  }
  if (combinedStatus) return combinedStatus.replaceAll('_', ' ');
  return fallback;
};

export function useCemuControllerProfile({
  userProfileId,
  wizDiagnosticModeActive,
  setPanelError,
  setToast,
  logEvent,
  showErrorToast,
  ENDPOINTS,
}) {
  const [cemuPreviewLoading, setCemuPreviewLoading] = useState(false);
  const [cemuPreviewState, setCemuPreviewState] = useState({
    status: 'idle',
    result: null,
    error: null,
    correlationId: null,
    lastRefreshedAt: null,
  });
  const [cemuBackupsLoading, setCemuBackupsLoading] = useState(false);
  const [cemuBackupsState, setCemuBackupsState] = useState({
    status: 'idle',
    result: null,
    error: null,
    correlationId: null,
    lastRefreshedAt: null,
  });
  const [cemuBackupCreateLoading, setCemuBackupCreateLoading] = useState(false);
  const [cemuBackupCreateState, setCemuBackupCreateState] = useState({
    status: 'idle',
    result: null,
    error: null,
    correlationId: null,
    lastCreatedAt: null,
    backupListRefreshed: false,
    selectedMetadataRelativePath: null,
  });
  const [cemuProposedConfigLoading, setCemuProposedConfigLoading] = useState(false);
  const [cemuProposedConfigState, setCemuProposedConfigState] = useState({
    status: 'idle',
    result: null,
    error: null,
    correlationId: null,
    lastRefreshedAt: null,
  });
  const [
    cemuSelectedBackupMetadataRelativePath,
    setCemuSelectedBackupMetadataRelativePath,
  ] = useState(null);
  const [cemuApplyPlanLoading, setCemuApplyPlanLoading] = useState(false);
  const [cemuApplyPlanState, setCemuApplyPlanState] = useState({
    status: 'idle',
    result: null,
    error: null,
    correlationId: null,
  });
  const [cemuApplyLoading, setCemuApplyLoading] = useState(false);
  const [cemuApplyArmed, setCemuApplyArmed] = useState(false);
  const [cemuApplyState, setCemuApplyState] = useState({
    status: 'idle',
    result: null,
    error: null,
    correlationId: null,
    lastAppliedAt: null,
  });
  const [cemuRestoreLoading, setCemuRestoreLoading] = useState(false);
  const [cemuRestoreArmed, setCemuRestoreArmed] = useState(false);
  const [cemuRestoreState, setCemuRestoreState] = useState({
    status: 'idle',
    result: null,
    error: null,
    correlationId: null,
    lastRestoredAt: null,
  });
  const [cemuSelectedDeviceId, setCemuSelectedDeviceId] = useState('');
  const [cemuDeviceScanLoading, setCemuDeviceScanLoading] = useState(false);
  const [cemuDeviceScanState, setCemuDeviceScanState] = useState({
    status: 'idle',
    devices: [],
    error: null,
    lastRefreshedAt: null,
  });
  const cemuSelectedDeviceIdRef = useRef('');
  const cemuDeviceSelectionGenerationRef = useRef(0);

  const invalidateCemuDeviceBoundState = useCallback(() => {
    setCemuPreviewLoading(false);
    setCemuProposedConfigLoading(false);
    setCemuApplyPlanLoading(false);
    setCemuApplyLoading(false);
    setCemuPreviewState({
      status: 'idle',
      result: null,
      error: null,
      correlationId: null,
      lastRefreshedAt: null,
    });
    setCemuBackupCreateState({
      status: 'idle',
      result: null,
      error: null,
      correlationId: null,
      lastCreatedAt: null,
      backupListRefreshed: false,
      selectedMetadataRelativePath: null,
    });
    setCemuProposedConfigState({
      status: 'idle',
      result: null,
      error: null,
      correlationId: null,
      lastRefreshedAt: null,
    });
    setCemuApplyPlanState({
      status: 'idle',
      result: null,
      error: null,
      correlationId: null,
    });
    setCemuApplyArmed(false);
    setCemuApplyState({
      status: 'idle',
      result: null,
      error: null,
      correlationId: null,
      lastAppliedAt: null,
    });
  }, []);

  const replaceCemuSelectedDevice = useCallback((deviceId = '') => {
    const normalizedDeviceId = typeof deviceId === 'string' ? deviceId.trim() : '';
    const generation = cemuDeviceSelectionGenerationRef.current + 1;
    cemuDeviceSelectionGenerationRef.current = generation;
    cemuSelectedDeviceIdRef.current = normalizedDeviceId;
    setCemuDeviceScanLoading(false);
    setCemuSelectedDeviceId(normalizedDeviceId);
    invalidateCemuDeviceBoundState();
    return generation;
  }, [invalidateCemuDeviceBoundState]);

  const captureCemuDeviceRequest = useCallback((expectedDeviceId = null) => {
    const selectedDeviceId = cemuSelectedDeviceIdRef.current;
    if (!selectedDeviceId) return null;
    if (expectedDeviceId && expectedDeviceId !== selectedDeviceId) return null;
    return {
      generation: cemuDeviceSelectionGenerationRef.current,
      deviceId: selectedDeviceId,
    };
  }, []);

  const cemuDeviceRequestIsCurrent = useCallback((requestIdentity) => Boolean(
    cemuDeviceRequestMatchesCurrent(
      requestIdentity,
      cemuDeviceSelectionGenerationRef.current,
      cemuSelectedDeviceIdRef.current,
    )
  ), []);

  const handleCemuControllerDeviceScan = useCallback(async () => {
    const correlationId = generateCorrelationId('cemu-controller-device-scan');
    const scanGeneration = replaceCemuSelectedDevice('');
    setCemuDeviceScanLoading(true);
    setCemuDeviceScanState({
      status: 'loading',
      devices: [],
      error: null,
      lastRefreshedAt: null,
    });
    logEvent('Cemu live controller scan requested', { correlationId });

    try {
      const profileQuery = typeof userProfileId === 'string' && userProfileId.trim()
        ? `?user_profile_id=${encodeURIComponent(userProfileId.trim())}`
        : '';
      const response = await fetch(`${API_BASE}${ENDPOINTS.devices}${profileQuery}`, {
        method: 'GET',
        headers: buildStandardHeaders({
          panel: 'console-wizard',
          scope: 'state',
          extraHeaders: {
            'x-diagnostic-mode': 'false',
            'x-wiz-mode': 'chat',
            'x-corr-id': correlationId,
          },
        }),
      });
      const data = await response.json().catch(() => ({}));
      if (!response.ok || (typeof data?.error === 'string' && data.error.trim())) {
        const error = new Error('The current controller roster could not be scanned.');
        error.status = response.status;
        error.body = data;
        throw error;
      }
      if (scanGeneration !== cemuDeviceSelectionGenerationRef.current) return;
      const eligibleDevices = (Array.isArray(data?.devices) ? data.devices : [])
        .filter(isCurrentWizardCemuDevice);
      const deviceIdCounts = eligibleDevices.reduce((counts, device) => {
        const deviceId = device.device_id.trim();
        counts.set(deviceId, (counts.get(deviceId) || 0) + 1);
        return counts;
      }, new Map());
      const devices = eligibleDevices.filter(
        (device) => deviceIdCounts.get(device.device_id.trim()) === 1,
      );
      setCemuDeviceScanState({
        status: 'ready',
        devices,
        error: null,
        lastRefreshedAt: new Date().toISOString(),
      });
      logEvent('Cemu live controller scan received', {
        correlationId,
        eligibleDeviceCount: devices.length,
      });
    } catch (err) {
      if (scanGeneration !== cemuDeviceSelectionGenerationRef.current) return;
      const detail = 'The current controller roster could not be scanned. Re-detect controllers before previewing Cemu.';
      setCemuDeviceScanState({
        status: 'error',
        devices: [],
        error: detail,
        lastRefreshedAt: null,
      });
      setPanelError(detail);
      showErrorToast('Cemu controller scan failed', { ...err, message: detail });
      logEvent('Cemu live controller scan failed', { correlationId, error: detail });
    } finally {
      if (scanGeneration === cemuDeviceSelectionGenerationRef.current) {
        setCemuDeviceScanLoading(false);
      }
    }
  }, [ENDPOINTS.devices, logEvent, replaceCemuSelectedDevice, showErrorToast, userProfileId]);

  const handleCemuControllerDeviceSelection = useCallback((deviceId) => {
    const normalizedDeviceId = typeof deviceId === 'string' ? deviceId.trim() : '';
    const selectedDeviceId = cemuDeviceScanState.devices.some(
      (device) => device.device_id === normalizedDeviceId,
    ) ? normalizedDeviceId : '';
    replaceCemuSelectedDevice(selectedDeviceId);
    setPanelError(selectedDeviceId ? null : 'Select a current local controller before previewing Cemu.');
  }, [cemuDeviceScanState.devices, replaceCemuSelectedDevice]);

  const handleCemuControllerProfilePreview = useCallback(
    async (request = null) => {
      if (request?.action === 'rescan_devices') {
        await handleCemuControllerDeviceScan();
        return;
      }
      if (request?.action === 'select_device') {
        handleCemuControllerDeviceSelection(request.deviceId);
        return;
      }
      const correlationId = generateCorrelationId('cemu-controller-profile-preview');
      const requestIdentity = captureCemuDeviceRequest();
      if (!requestIdentity) {
        const detail = 'Select a current local controller before previewing Cemu.';
        setCemuPreviewState({
          status: 'blocked',
          result: null,
          error: detail,
          correlationId,
          lastRefreshedAt: null,
        });
        setPanelError(detail);
        return;
      }
      if (wizDiagnosticModeActive) {
        const detail = 'Switch to regular chat before previewing Cemu controller profile changes.';
        setCemuPreviewState({
          status: 'blocked',
          result: null,
          error: detail,
          correlationId,
          lastRefreshedAt: null,
        });
        setPanelError(detail);
        return;
      }
      setCemuPreviewLoading(true);
      setCemuPreviewState({
        status: 'previewing',
        result: null,
        error: null,
        correlationId,
        lastRefreshedAt: null,
      });
      setCemuProposedConfigState({
        status: 'idle',
        result: null,
        error: null,
        correlationId: null,
        lastRefreshedAt: null,
      });
      setCemuSelectedBackupMetadataRelativePath(null);
      setCemuBackupCreateState({
        status: 'idle',
        result: null,
        error: null,
        correlationId: null,
        lastCreatedAt: null,
        backupListRefreshed: false,
        selectedMetadataRelativePath: null,
      });
      setCemuApplyPlanState({
        status: 'idle',
        result: null,
        error: null,
        correlationId: null,
      });
      setCemuApplyArmed(false);
      setCemuApplyState({
        status: 'idle',
        result: null,
        error: null,
        correlationId: null,
        lastAppliedAt: null,
      });
      setCemuRestoreArmed(false);
      setCemuRestoreState({
        status: 'idle',
        result: null,
        error: null,
        correlationId: null,
        lastRestoredAt: null,
      });
      setPanelError(null);
      logEvent('Cemu controller profile preview requested', { correlationId });

      try {
        const response = await fetch(`${API_BASE}${ENDPOINTS.cemuControllerProfilePreview}`, {
          method: 'POST',
          headers: buildStandardHeaders({
            panel: 'console-wizard',
            scope: 'state',
            extraHeaders: {
              'Content-Type': 'application/json',
              'x-diagnostic-mode': 'false',
              'x-wiz-mode': 'chat',
              'x-corr-id': correlationId,
            },
          }),
          body: JSON.stringify({
            correlation_id: correlationId,
            user_profile_id: userProfileId,
            device_id: requestIdentity.deviceId,
          }),
        });

        const text = await response.text();
        let data = null;
        if (text) {
          try {
            data = JSON.parse(text);
          } catch (_err) {
            data = text;
          }
        }
        if (!cemuDeviceRequestIsCurrent(requestIdentity)) return;

        if (!response.ok) {
          const detail =
            cemuBindingFailureMessage(data) ||
            (data &&
              typeof data === 'object' &&
              data !== null &&
              typeof data.detail === 'string' &&
              data.detail) ||
            (typeof data === 'string' && data) ||
            response.statusText ||
            'Cemu controller profile preview failed.';
          const error = new Error(detail);
          error.status = response.status;
          error.statusText = response.statusText;
          error.body = data;
          throw error;
        }

        const result = data ?? {};
        if (result.device_id !== requestIdentity.deviceId) {
          const error = new Error(CEMU_DEVICE_REDETECT_MESSAGE);
          error.status = 409;
          error.body = result;
          throw error;
        }
        const resultCorrelationId = result.correlation_id || correlationId;
        setCemuPreviewState({
          status: 'previewed',
          result,
          error: null,
          correlationId: resultCorrelationId,
          lastRefreshedAt: new Date().toISOString(),
        });
        setToast({
          type: 'success',
          text: 'Cemu controller profile preview loaded (read-only). No files were changed.',
        });
        logEvent('Cemu controller profile preview received', {
          correlationId: resultCorrelationId,
          serviceStatus: result.service_status,
          routeStatus: result.route_status,
        });
      } catch (err) {
        if (!cemuDeviceRequestIsCurrent(requestIdentity)) return;
        const detail = err.message ?? 'Cemu controller profile preview failed.';
        setCemuPreviewState({
          status: 'error',
          result: null,
          error: detail,
          correlationId,
          lastRefreshedAt: null,
        });
        setPanelError(detail);
        showErrorToast('Cemu preview failed', err);
        logEvent('Cemu controller profile preview failed', {
          correlationId,
          error: detail,
        });
      } finally {
        if (cemuDeviceRequestIsCurrent(requestIdentity)) {
          setCemuPreviewLoading(false);
        }
      }
    },
    [
      captureCemuDeviceRequest,
      cemuDeviceRequestIsCurrent,
      handleCemuControllerDeviceScan,
      handleCemuControllerDeviceSelection,
      logEvent,
      showErrorToast,
      userProfileId,
      wizDiagnosticModeActive,
    ],
  );

  const handleCemuControllerProfileBackupsList = useCallback(
    async () => {
      const correlationId = generateCorrelationId('cemu-controller-profile-backups-list');
      setCemuBackupsLoading(true);
      setCemuBackupsState({
        status: 'loading',
        result: null,
        error: null,
        correlationId,
        lastRefreshedAt: null,
      });
      setPanelError(null);
      logEvent('Cemu controller profile backup list requested', { correlationId });

      try {
        const response = await fetch(`${API_BASE}${ENDPOINTS.cemuControllerProfileBackupsList}`, {
          method: 'POST',
          headers: buildStandardHeaders({
            panel: 'console-wizard',
            scope: 'state',
            extraHeaders: {
              'Content-Type': 'application/json',
              'x-diagnostic-mode': 'false',
              'x-corr-id': correlationId,
            },
          }),
          body: JSON.stringify({
            correlation_id: correlationId,
            include_pre_restore: true,
            limit: 50,
          }),
        });

        const text = await response.text();
        let data = null;
        if (text) {
          try {
            data = JSON.parse(text);
          } catch (_err) {
            data = text;
          }
        }

        if (!response.ok) {
          const detail =
            (data &&
              typeof data === 'object' &&
              data !== null &&
              typeof data.detail === 'string' &&
              data.detail) ||
            (typeof data === 'string' && data) ||
            response.statusText ||
            'Cemu controller profile backup list failed.';
          const error = new Error(detail);
          error.status = response.status;
          error.statusText = response.statusText;
          error.body = data;
          throw error;
        }

        const result = data ?? {};
        const resultCorrelationId = result.correlation_id || correlationId;
        setCemuBackupsState({
          status: 'loaded',
          result,
          error: null,
          correlationId: resultCorrelationId,
          lastRefreshedAt: new Date().toISOString(),
        });
        setCemuSelectedBackupMetadataRelativePath((currentSelection) =>
          cemuSelectedBackupMetadataRelativePathFromList(result, currentSelection),
        );
        setCemuApplyPlanState({
          status: 'idle',
          result: null,
          error: null,
          correlationId: null,
        });
        setCemuApplyArmed(false);
        setCemuApplyState({
          status: 'idle',
          result: null,
          error: null,
          correlationId: null,
          lastAppliedAt: null,
        });
        setCemuRestoreArmed(false);
        setCemuRestoreState({
          status: 'idle',
          result: null,
          error: null,
          correlationId: null,
          lastRestoredAt: null,
        });
        setToast({
          type: 'success',
          text: 'Cemu backup list loaded (read-only).',
        });
        logEvent('Cemu controller profile backup list received', {
          correlationId: resultCorrelationId,
          serviceStatus: result.service_status,
          routeStatus: result.route_status,
          returnedCount: result.returned_count,
        });
      } catch (err) {
        const detail = err.message ?? 'Cemu controller profile backup list failed.';
        setCemuBackupsState({
          status: 'error',
          result: null,
          error: detail,
          correlationId,
          lastRefreshedAt: null,
        });
        setPanelError(detail);
        showErrorToast('Cemu backup list failed', err);
        logEvent('Cemu controller profile backup list failed', {
          correlationId,
          error: detail,
        });
      } finally {
        setCemuBackupsLoading(false);
      }
    },
    [logEvent, showErrorToast],
  );

  const handleCemuControllerProfileBackupCreate = useCallback(
    async () => {
      const previewResult = cemuPreviewState.result;
      const previewFingerprint = cemuPreviewFingerprint(previewResult);
      const targetIdentityHash = cemuTargetIdentityHash(previewResult);
      const correlationId = generateCorrelationId('cemu-controller-profile-backup-create');

      if (!previewFingerprint) {
        const error = 'Run preview first.';
        setCemuBackupCreateState({
          status: 'blocked',
          result: null,
          error,
          correlationId,
          lastCreatedAt: null,
          backupListRefreshed: false,
          selectedMetadataRelativePath: null,
        });
        return;
      }

      if (!targetIdentityHash) {
        const error = 'Preview did not return a target identity hash. Rerun preview before preparing a rollback backup.';
        setCemuBackupCreateState({
          status: 'blocked',
          result: null,
          error,
          correlationId,
          lastCreatedAt: null,
          backupListRefreshed: false,
          selectedMetadataRelativePath: null,
        });
        return;
      }

      setCemuBackupCreateLoading(true);
      setCemuBackupCreateState({
        status: 'loading',
        result: null,
        error: null,
        correlationId,
        lastCreatedAt: null,
        backupListRefreshed: false,
        selectedMetadataRelativePath: null,
      });
      setCemuApplyPlanState({
        status: 'idle',
        result: null,
        error: null,
        correlationId: null,
      });
      setCemuApplyArmed(false);
      setCemuApplyState({
        status: 'idle',
        result: null,
        error: null,
        correlationId: null,
        lastAppliedAt: null,
      });
      setCemuRestoreArmed(false);
      setCemuRestoreState({
        status: 'idle',
        result: null,
        error: null,
        correlationId: null,
        lastRestoredAt: null,
      });
      setPanelError(null);
      logEvent('Cemu rollback backup preparation requested', {
        correlationId,
        previewFingerprint,
        targetIdentityHash,
      });

      try {
        const response = await fetch(`${API_BASE}${ENDPOINTS.cemuControllerProfileBackupsCreate}`, {
          method: 'POST',
          headers: buildStandardHeaders({
            panel: 'console-wizard',
            scope: 'config',
            extraHeaders: {
              'Content-Type': 'application/json',
              'x-diagnostic-mode': 'false',
              'x-corr-id': correlationId,
            },
          }),
          body: JSON.stringify({
            preview_fingerprint: previewFingerprint,
            target_identity_hash: targetIdentityHash,
            operator_confirmation_phrase: CEMU_BACKUP_CREATE_ROUTE_ACKNOWLEDGEMENT,
            correlation_id: correlationId,
          }),
        });

        const text = await response.text();
        let data = null;
        if (text) {
          try {
            data = JSON.parse(text);
          } catch (_err) {
            data = text;
          }
        }
        const result = data && typeof data === 'object' ? data : {};

        if (!response.ok) {
          const detail = cemuBackupCreateErrorMessage(
            result,
            typeof data === 'string' && data ? data : response.statusText,
          );
          const error = new Error(detail);
          error.status = response.status;
          error.statusText = response.statusText;
          error.body = data;
          throw error;
        }

        const resultCorrelationId = result.correlation_id || correlationId;
        const createdMetadataRelativePath = cemuBackupCreateArtifactMetadataRelativePath(result);
        setCemuBackupCreateState({
          status: 'created',
          result,
          error: null,
          correlationId: resultCorrelationId,
          lastCreatedAt: new Date().toISOString(),
          backupListRefreshed: false,
          selectedMetadataRelativePath: null,
        });
        logEvent('Cemu rollback backup prepared', {
          correlationId: resultCorrelationId,
          routeStatus: result.route_status,
          serviceStatus: result.service_status,
          metadataRelativePath: createdMetadataRelativePath,
        });

        const refreshCorrelationId = generateCorrelationId('cemu-controller-profile-backups-list-after-create');
        setCemuBackupsLoading(true);
        try {
          const refreshResponse = await fetch(`${API_BASE}${ENDPOINTS.cemuControllerProfileBackupsList}`, {
            method: 'POST',
            headers: buildStandardHeaders({
              panel: 'console-wizard',
              scope: 'state',
              extraHeaders: {
                'Content-Type': 'application/json',
                'x-diagnostic-mode': 'false',
                'x-corr-id': refreshCorrelationId,
              },
            }),
            body: JSON.stringify({
              correlation_id: refreshCorrelationId,
              include_pre_restore: true,
              limit: 50,
            }),
          });

          const refreshText = await refreshResponse.text();
          let refreshData = null;
          if (refreshText) {
            try {
              refreshData = JSON.parse(refreshText);
            } catch (_err) {
              refreshData = refreshText;
            }
          }
          const refreshResult = refreshData && typeof refreshData === 'object' ? refreshData : {};

          if (!refreshResponse.ok) {
            const detail =
              (refreshResult && typeof refreshResult.detail === 'string' && refreshResult.detail) ||
              (typeof refreshData === 'string' && refreshData) ||
              refreshResponse.statusText ||
              'Cemu backup list refresh failed after rollback backup preparation.';
            const error = new Error(detail);
            error.status = refreshResponse.status;
            error.statusText = refreshResponse.statusText;
            error.body = refreshData;
            throw error;
          }

          const refreshedCorrelationId = refreshResult.correlation_id || refreshCorrelationId;
          const selectedMetadataRelativePath = createdMetadataRelativePath
            ? cemuSelectedBackupMetadataRelativePathFromList(refreshResult, createdMetadataRelativePath)
            : null;
          const selectionError = selectedMetadataRelativePath
            ? null
            : createdMetadataRelativePath
              ? 'Rollback backup was prepared, but the refreshed backup list did not mark it eligible for selection.'
              : 'Rollback backup was prepared, but the backend did not return a safe metadata reference.';

          setCemuBackupsState({
            status: 'loaded',
            result: refreshResult,
            error: null,
            correlationId: refreshedCorrelationId,
            lastRefreshedAt: new Date().toISOString(),
          });
          setCemuSelectedBackupMetadataRelativePath(selectedMetadataRelativePath);
          setCemuBackupCreateState((current) => ({
            ...current,
            backupListRefreshed: true,
            selectedMetadataRelativePath,
            error: selectionError,
          }));
          setToast({
            type: selectedMetadataRelativePath ? 'success' : 'error',
            text: selectedMetadataRelativePath
              ? 'Cemu rollback backup prepared and selected. No live Cemu profile files were changed.'
              : 'Cemu rollback backup prepared, but it was not selected from the refreshed backup list.',
          });
          logEvent('Cemu backup list refreshed after rollback backup preparation', {
            correlationId: refreshedCorrelationId,
            returnedCount: refreshResult.returned_count,
            selectedMetadataRelativePath,
          });
        } catch (refreshErr) {
          const detail = refreshErr.message ?? 'Cemu backup list refresh failed after rollback backup preparation.';
          setCemuBackupsState({
            status: 'error',
            result: null,
            error: detail,
            correlationId: refreshCorrelationId,
            lastRefreshedAt: null,
          });
          setCemuBackupCreateState((current) => ({
            ...current,
            status: 'created_refresh_failed',
            error: 'Rollback backup was prepared, but refreshing the backup list failed. Refresh the backup list manually before pre-flight.',
            backupListRefreshed: false,
            selectedMetadataRelativePath: null,
          }));
          showErrorToast('Cemu backup list refresh failed', refreshErr);
          logEvent('Cemu backup list refresh failed after rollback backup preparation', {
            correlationId: refreshCorrelationId,
            error: detail,
          });
        } finally {
          setCemuBackupsLoading(false);
        }
      } catch (err) {
        const detail = err.message ?? 'Cemu rollback backup preparation failed.';
        setCemuBackupCreateState({
          status: 'error',
          result: null,
          error: detail,
          correlationId,
          lastCreatedAt: null,
          backupListRefreshed: false,
          selectedMetadataRelativePath: null,
        });
        setPanelError(detail);
        showErrorToast('Cemu rollback backup preparation failed', err);
        logEvent('Cemu rollback backup preparation failed', {
          correlationId,
          error: detail,
        });
      } finally {
        setCemuBackupCreateLoading(false);
      }
    },
    [cemuPreviewState.result, logEvent, showErrorToast],
  );

  const handleCemuControllerProfileProposedConfig = useCallback(
    async () => {
      const previewResult = cemuPreviewState.result;
      const previewFingerprint = cemuPreviewFingerprint(previewResult);
      const correlationId = generateCorrelationId('cemu-controller-profile-proposed-config');

      if (!previewFingerprint) {
        const error = 'Run preview first.';
        setCemuProposedConfigState({
          status: 'blocked',
          result: null,
          error,
          correlationId,
          lastRefreshedAt: null,
        });
        return;
      }

      const intent = buildCemuProposedConfigIntent(previewResult, userProfileId);
      if (!intent) {
        const error = 'Current Cemu preview has no known structured control mapping for a safe proposed diff request.';
        setCemuProposedConfigState({
          status: 'blocked',
          result: null,
          error,
          correlationId,
          lastRefreshedAt: null,
        });
        setPanelError(error);
        return { status: 'blocked', result: null, writeCompleted: false };
      }
      const requestIdentity = captureCemuDeviceRequest(intent.device_id);
      if (!requestIdentity) {
        setCemuProposedConfigState({
          status: 'blocked',
          result: null,
          error: CEMU_DEVICE_REDETECT_MESSAGE,
          correlationId,
          lastRefreshedAt: null,
        });
        return { status: 'blocked', result: null, writeCompleted: false };
      }

      setCemuProposedConfigLoading(true);
      setCemuProposedConfigState({
        status: 'loading',
        result: null,
        error: null,
        correlationId,
        lastRefreshedAt: null,
      });
      setCemuApplyPlanState({
        status: 'idle',
        result: null,
        error: null,
        correlationId: null,
      });
      setCemuApplyArmed(false);
      setCemuApplyState({
        status: 'idle',
        result: null,
        error: null,
        correlationId: null,
        lastAppliedAt: null,
      });
      setPanelError(null);
      logEvent('Cemu controller profile proposed diff requested', {
        correlationId,
        previewFingerprint,
      });

      try {
        const response = await fetch(`${API_BASE}${ENDPOINTS.cemuControllerProfileProposedConfig}`, {
          method: 'POST',
          headers: buildStandardHeaders({
            panel: 'console-wizard',
            scope: 'state',
            extraHeaders: {
              'Content-Type': 'application/json',
              'x-diagnostic-mode': 'false',
              'x-corr-id': correlationId,
            },
          }),
          body: JSON.stringify({
            preview_fingerprint: previewFingerprint,
            intent,
            correlation_id: correlationId,
          }),
        });

        const text = await response.text();
        let data = null;
        if (text) {
          try {
            data = JSON.parse(text);
          } catch (_err) {
            data = text;
          }
        }
        if (!cemuDeviceRequestIsCurrent(requestIdentity)) return;

        if (response.status === 409) {
          const error = cemuBindingFailureMessage(data) || 'Preview changed; rerun preview.';
          setCemuProposedConfigState({
            status: 'stale_preview',
            result: data && typeof data === 'object' ? data : null,
            error,
            correlationId,
            lastRefreshedAt: null,
          });
          setPanelError(error);
          showErrorToast('Cemu proposed diff blocked by stale preview', { message: error, status: 409 });
          logEvent('Cemu controller profile proposed diff stale preview', { correlationId });
          return;
        }

        const result = data && typeof data === 'object' ? data : {};
        if (!response.ok) {
          const detail =
            cemuBindingFailureMessage(result) ||
            (result && typeof result.detail === 'string' && result.detail) ||
            (result && typeof result.status === 'string' && result.status) ||
            (typeof data === 'string' && data) ||
            response.statusText ||
            'Cemu proposed diff request failed.';
          const error = new Error(detail);
          error.status = response.status;
          error.statusText = response.statusText;
          error.body = data;
          throw error;
        }

        const resultCorrelationId = result.correlation_id || correlationId;
        setCemuProposedConfigState({
          status: 'loaded',
          result,
          error: null,
          correlationId: resultCorrelationId,
          lastRefreshedAt: new Date().toISOString(),
        });
        setToast({
          type: 'success',
          text: 'Read-only proposed Cemu diff loaded. No Cemu files were changed.',
        });
        logEvent('Cemu controller profile proposed diff received', {
          correlationId: resultCorrelationId,
          routeStatus: result.route_status,
          rendererStatus: result.renderer_status,
          unifiedDiffLines: result.unified_diff_lines,
        });
      } catch (err) {
        if (!cemuDeviceRequestIsCurrent(requestIdentity)) return;
        const detail = cemuBindingFailureMessage(err.body) || err.message || 'Cemu proposed diff request failed.';
        setCemuProposedConfigState({
          status: 'error',
          result: null,
          error: detail,
          correlationId,
          lastRefreshedAt: null,
        });
        setPanelError(detail);
        showErrorToast('Cemu proposed diff failed', err);
        logEvent('Cemu controller profile proposed diff failed', {
          correlationId,
          error: detail,
        });
      } finally {
        if (cemuDeviceRequestIsCurrent(requestIdentity)) {
          setCemuProposedConfigLoading(false);
        }
      }
    },
    [
      captureCemuDeviceRequest,
      cemuDeviceRequestIsCurrent,
      cemuPreviewState.result,
      logEvent,
      showErrorToast,
      userProfileId,
    ],
  );

  const handleCemuControllerProfileSelectBackup = useCallback(
    (metadataRelativePath) => {
      const selectedPath = cemuSelectedBackupMetadataRelativePathFromList(
        cemuBackupsState.result,
        metadataRelativePath,
      );
      setCemuSelectedBackupMetadataRelativePath(selectedPath);
      setCemuApplyPlanState({
        status: 'idle',
        result: null,
        error: selectedPath ? null : 'Select a saved backup first.',
        correlationId: null,
      });
      setCemuApplyArmed(false);
      setCemuApplyState({
        status: 'idle',
        result: null,
        error: null,
        correlationId: null,
        lastAppliedAt: null,
      });
      setCemuRestoreArmed(false);
      setCemuRestoreState({
        status: 'idle',
        result: null,
        error: null,
        correlationId: null,
        lastRestoredAt: null,
      });
    },
    [cemuBackupsState.result],
  );

  const handleCemuControllerProfileApplyPlan = useCallback(
    async () => {
      const previewResult = cemuPreviewState.result;
      const previewFingerprint = cemuPreviewFingerprint(previewResult);
      const proposedResult = cemuProposedConfigState.result;
      const proposedHash = typeof proposedResult?.proposed_hash === 'string'
        && proposedResult.proposed_hash.trim()
        ? proposedResult.proposed_hash.trim()
        : null;
      const backupMetadataRelativePath = cemuSelectedBackupMetadataRelativePathFromList(
        cemuBackupsState.result,
        cemuSelectedBackupMetadataRelativePath,
      );
      const intent = buildCemuProposedConfigIntent(previewResult, userProfileId);
      const correlationId = generateCorrelationId('cemu-controller-profile-apply-plan');

      if (!previewFingerprint) {
        setCemuApplyPlanState({
          status: 'blocked',
          result: null,
          error: 'Run preview first.',
          correlationId,
        });
        return;
      }

      if (!proposedHash) {
        setCemuApplyPlanState({
          status: 'blocked',
          result: null,
          error: 'Generate the proposed diff first.',
          correlationId,
        });
        return;
      }

      if (!intent) {
        setCemuApplyPlanState({
          status: 'blocked',
          result: null,
          error: 'Regenerate the proposed diff from a current Cemu preview first.',
          correlationId,
        });
        return;
      }

      if (!backupMetadataRelativePath) {
        setCemuApplyPlanState({
          status: 'blocked',
          result: null,
          error: 'Select a saved backup first.',
          correlationId,
        });
        return;
      }
      const requestIdentity = captureCemuDeviceRequest(intent.device_id);
      if (!requestIdentity) {
        setCemuApplyPlanState({
          status: 'blocked',
          result: null,
          error: CEMU_DEVICE_REDETECT_MESSAGE,
          correlationId,
        });
        return;
      }

      setCemuApplyPlanLoading(true);
      setCemuApplyPlanState({
        status: 'loading',
        result: null,
        error: null,
        correlationId,
      });
      setCemuApplyArmed(false);
      setCemuApplyState({
        status: 'idle',
        result: null,
        error: null,
        correlationId: null,
        lastAppliedAt: null,
      });
      setPanelError(null);
      logEvent('Cemu controller profile pre-flight check requested', {
        correlationId,
        previewFingerprint,
        backupMetadataRelativePath,
      });

      try {
        const response = await fetch(`${API_BASE}${ENDPOINTS.cemuControllerProfileApplyPlan}`, {
          method: 'POST',
          headers: buildStandardHeaders({
            panel: 'console-wizard',
            scope: 'state',
            extraHeaders: {
              'Content-Type': 'application/json',
              'x-diagnostic-mode': 'false',
              'x-corr-id': correlationId,
            },
          }),
          body: JSON.stringify({
            preview_fingerprint: previewFingerprint,
            backup_metadata_relative_path: backupMetadataRelativePath,
            intent,
            expected_proposed_hash: proposedHash,
            correlation_id: correlationId,
          }),
        });

        const text = await response.text();
        let data = null;
        if (text) {
          try {
            data = JSON.parse(text);
          } catch (_err) {
            data = text;
          }
        }
        const result = data && typeof data === 'object' ? data : {};
        if (!cemuDeviceRequestIsCurrent(requestIdentity)) return;

        if (response.status === 409) {
          const hashMismatch = result.route_status === 'expected_proposed_hash_mismatch';
          const error = cemuBindingFailureMessage(result) || (hashMismatch
            ? 'The proposed change is out of date. Regenerate the proposed diff and try again.'
            : 'Your Cemu profile changed since preview. Rerun preview, then regenerate the diff.');
          setCemuApplyPlanState({
            status: hashMismatch ? 'hash_mismatch' : 'stale_preview',
            result,
            error,
            correlationId: result.correlation_id || correlationId,
          });
          setPanelError(error);
          showErrorToast('Cemu pre-flight check blocked', { message: error, status: 409 });
          logEvent('Cemu controller profile pre-flight check stale', {
            correlationId,
            routeStatus: result.route_status,
          });
          return;
        }

        if (!response.ok) {
          const detail =
            cemuBindingFailureMessage(result) ||
            (result && typeof result.detail === 'string' && result.detail) ||
            (result && typeof result.route_status === 'string' && result.route_status) ||
            (typeof data === 'string' && data) ||
            response.statusText ||
            'Cemu pre-flight check failed.';
          const error = new Error(detail);
          error.status = response.status;
          error.statusText = response.statusText;
          error.body = data;
          throw error;
        }

        const resultCorrelationId = result.correlation_id || correlationId;
        setCemuApplyPlanState({
          status: 'loaded',
          result,
          error: null,
          correlationId: resultCorrelationId,
        });
        setToast({
          type: 'success',
          text: 'Cemu pre-flight check loaded. Nothing was written.',
        });
        logEvent('Cemu controller profile pre-flight check received', {
          correlationId: resultCorrelationId,
          routeStatus: result.route_status,
          serviceStatus: result.service_status,
          planHash: result.apply_plan_hash,
        });
      } catch (err) {
        if (!cemuDeviceRequestIsCurrent(requestIdentity)) return;
        const detail = cemuBindingFailureMessage(err.body) || err.message || 'Cemu pre-flight check failed.';
        setCemuApplyPlanState({
          status: 'error',
          result: null,
          error: detail,
          correlationId,
        });
        setPanelError(detail);
        showErrorToast('Cemu pre-flight check failed', err);
        logEvent('Cemu controller profile pre-flight check failed', {
          correlationId,
          error: detail,
        });
      } finally {
        if (cemuDeviceRequestIsCurrent(requestIdentity)) {
          setCemuApplyPlanLoading(false);
        }
      }
    },
    [
      captureCemuDeviceRequest,
      cemuBackupsState.result,
      cemuDeviceRequestIsCurrent,
      cemuPreviewState.result,
      cemuProposedConfigState.result,
      cemuSelectedBackupMetadataRelativePath,
      logEvent,
      showErrorToast,
      userProfileId,
    ],
  );

  const handleCemuControllerProfileApply = useCallback(
    async () => {
      const previewResult = cemuPreviewState.result;
      const previewFingerprint = cemuPreviewFingerprint(previewResult);
      const proposedResult = cemuProposedConfigState.result;
      const proposedHash = typeof proposedResult?.proposed_hash === 'string'
        && proposedResult.proposed_hash.trim()
        ? proposedResult.proposed_hash.trim()
        : null;
      const applyPlanResult = cemuApplyPlanState.result;
      const applyPlanHash = cemuApplyPlanHashFromResult(applyPlanResult);
      const preflightPreviewFingerprint = cemuApplyPlanPreviewFingerprintFromResult(applyPlanResult);
      const preflightProposedHash = cemuApplyPlanProposedHashFromResult(applyPlanResult);
      const preflightBackupMetadataRelativePath =
        cemuApplyPlanBackupMetadataRelativePathFromResult(applyPlanResult);
      const backupMetadataRelativePath = cemuSelectedRestoreEligibleBackupMetadataRelativePathFromList(
        cemuBackupsState.result,
        cemuSelectedBackupMetadataRelativePath,
      );
      const intent = buildCemuProposedConfigIntent(previewResult, userProfileId);
      const correlationId = generateCorrelationId('cemu-controller-profile-apply');

      if (wizDiagnosticModeActive) {
        const detail = 'Switch to regular chat before applying Cemu controller profile changes.';
        setCemuApplyState({
          status: 'blocked',
          result: null,
          error: detail,
          correlationId,
          lastAppliedAt: null,
        });
        setPanelError(detail);
        return;
      }

      if (cemuApplyLoading || cemuApplyPlanLoading || cemuRestoreLoading) {
        setCemuApplyState({
          status: 'blocked',
          result: null,
          error: 'Wait for the current Cemu request to finish before applying.',
          correlationId,
          lastAppliedAt: null,
        });
        return;
      }

      if (cemuApplyState.status === 'success') {
        setCemuApplyState((current) => ({
          ...current,
          status: 'blocked',
          error: 'Run a fresh pre-flight check before applying again.',
          correlationId,
        }));
        setCemuApplyArmed(false);
        return;
      }

      if (!previewFingerprint) {
        setCemuApplyState({
          status: 'blocked',
          result: null,
          error: 'Run preview first.',
          correlationId,
          lastAppliedAt: null,
        });
        return;
      }

      if (!proposedHash) {
        setCemuApplyState({
          status: 'blocked',
          result: null,
          error: 'Generate the proposed diff first.',
          correlationId,
          lastAppliedAt: null,
        });
        return;
      }

      if (!intent) {
        setCemuApplyState({
          status: 'blocked',
          result: null,
          error: 'Regenerate the proposed diff from a current Cemu preview first.',
          correlationId,
          lastAppliedAt: null,
        });
        return;
      }

      if (!backupMetadataRelativePath) {
        setCemuApplyState({
          status: 'blocked',
          result: null,
          error: 'Select a backend-eligible rollback backup first.',
          correlationId,
          lastAppliedAt: null,
        });
        return;
      }

      if (!applyPlanHash || !cemuApplyPlanReadyWithoutConsent(applyPlanResult)) {
        setCemuApplyState({
          status: 'blocked',
          result: null,
          error: 'Run a successful pre-flight check before applying.',
          correlationId,
          lastAppliedAt: null,
        });
        return;
      }

      if (
        preflightPreviewFingerprint !== previewFingerprint
        || preflightProposedHash !== proposedHash
        || preflightBackupMetadataRelativePath !== backupMetadataRelativePath
      ) {
        setCemuApplyState({
          status: 'blocked',
          result: null,
          error: 'Cemu state changed since pre-flight. Rerun preview, regenerate the proposed diff, then rerun pre-flight.',
          correlationId,
          lastAppliedAt: null,
        });
        setCemuApplyArmed(false);
        return;
      }

      if (!cemuApplyArmed) {
        setCemuApplyState({
          status: 'blocked',
          result: null,
          error: 'Arm the Apply checkbox before writing the live Cemu controller profile.',
          correlationId,
          lastAppliedAt: null,
        });
        return;
      }
      const requestIdentity = captureCemuDeviceRequest(intent.device_id);
      if (!requestIdentity) {
        setCemuApplyState({
          status: 'blocked',
          result: null,
          error: CEMU_DEVICE_REDETECT_MESSAGE,
          correlationId,
          lastAppliedAt: null,
        });
        setCemuApplyArmed(false);
        return;
      }

      setCemuApplyLoading(true);
      setCemuApplyState({
        status: 'loading',
        result: null,
        error: null,
        correlationId,
        lastAppliedAt: null,
      });
      setPanelError(null);
      logEvent('Cemu controller profile Apply requested', {
        correlationId,
        previewFingerprint,
        applyPlanHash,
        backupMetadataRelativePath,
      });

      try {
        const applyRequestBody = {
          preview_fingerprint: previewFingerprint,
          apply_plan_hash: applyPlanHash,
          backup_metadata_relative_path: backupMetadataRelativePath,
          intent: intent,
          expected_proposed_hash: proposedHash,
          operator_confirmation_phrase: CEMU_APPLY_ROUTE_ACKNOWLEDGEMENT,
          correlation_id: correlationId,
        };
        const response = await fetch(`${API_BASE}${ENDPOINTS.cemuControllerProfileApply}`, {
          method: 'POST',
          headers: buildStandardHeaders({
            panel: 'console-wizard',
            scope: 'config',
            extraHeaders: {
              'Content-Type': 'application/json',
              'x-diagnostic-mode': 'false',
              'x-wiz-mode': 'chat',
              'x-corr-id': correlationId,
            },
          }),
          body: JSON.stringify(applyRequestBody),
        });

        const text = await response.text();
        let data = null;
        if (text) {
          try {
            data = JSON.parse(text);
          } catch (_err) {
            data = text;
          }
        }
        const result = data && typeof data === 'object' ? data : {};
        if (!cemuDeviceRequestIsCurrent(requestIdentity)) return;

        if (!response.ok) {
          const warningStatus =
            result?.service_status === 'post_apply_hash_mismatch'
            || result?.route_status === 'post_apply_hash_mismatch'
            || result?.service_status === 'temp_written_replace_failed'
            || result?.route_status === 'temp_written_replace_failed';
          const detail = cemuApplyErrorMessage(
            result,
            'Cemu controller profile Apply failed.',
          );
          if (warningStatus) {
            setCemuApplyState({
              status: 'warning',
              result,
              error: detail,
              correlationId: result.correlation_id || correlationId,
              lastAppliedAt: null,
            });
            setCemuApplyArmed(false);
            setToast({
              type: 'error',
              text: detail,
            });
            logEvent('Cemu controller profile Apply requires inspection', {
              correlationId: result.correlation_id || correlationId,
              routeStatus: result.route_status,
              serviceStatus: result.service_status,
            });
            return;
          }
          const error = new Error(detail);
          error.status = response.status;
          error.statusText = response.statusText;
          error.body = data;
          throw error;
        }

        const resultCorrelationId = result.correlation_id || correlationId;
        setCemuApplyState({
          status: 'success',
          result,
          error: null,
          correlationId: resultCorrelationId,
          lastAppliedAt: new Date().toISOString(),
        });
        setCemuApplyPlanState((current) => ({
          ...current,
          status: 'applied',
        }));
        setCemuApplyArmed(false);
        setToast({
          type: 'success',
          text: 'Cemu controller profile applied. Keep the rollback backup reference.',
        });
        logEvent('Cemu controller profile Apply received', {
          correlationId: resultCorrelationId,
          routeStatus: result.route_status,
          serviceStatus: result.service_status,
          recomputedApplyPlanHash: result.recomputed_apply_plan_hash,
        });

        const refreshCorrelationId = generateCorrelationId('cemu-controller-profile-backups-list-after-apply');
        setCemuBackupsLoading(true);
        try {
          const refreshResponse = await fetch(`${API_BASE}${ENDPOINTS.cemuControllerProfileBackupsList}`, {
            method: 'POST',
            headers: buildStandardHeaders({
              panel: 'console-wizard',
              scope: 'state',
              extraHeaders: {
                'Content-Type': 'application/json',
                'x-diagnostic-mode': 'false',
                'x-corr-id': refreshCorrelationId,
              },
            }),
            body: JSON.stringify({
              correlation_id: refreshCorrelationId,
              include_pre_restore: true,
              limit: 50,
            }),
          });

          const refreshText = await refreshResponse.text();
          let refreshData = null;
          if (refreshText) {
            try {
              refreshData = JSON.parse(refreshText);
            } catch (_err) {
              refreshData = refreshText;
            }
          }
          const refreshResult = refreshData && typeof refreshData === 'object' ? refreshData : {};

          if (!refreshResponse.ok) {
            const detail =
              (refreshResult && typeof refreshResult.detail === 'string' && refreshResult.detail) ||
              (typeof refreshData === 'string' && refreshData) ||
              refreshResponse.statusText ||
              'Cemu backup list refresh failed after Apply.';
            const error = new Error(detail);
            error.status = refreshResponse.status;
            error.statusText = refreshResponse.statusText;
            error.body = refreshData;
            throw error;
          }

          const refreshedCorrelationId = refreshResult.correlation_id || refreshCorrelationId;
          setCemuBackupsState({
            status: 'loaded',
            result: refreshResult,
            error: null,
            correlationId: refreshedCorrelationId,
            lastRefreshedAt: new Date().toISOString(),
          });
          setCemuSelectedBackupMetadataRelativePath((currentSelection) =>
            cemuSelectedBackupMetadataRelativePathFromList(refreshResult, currentSelection),
          );
          logEvent('Cemu backup list refreshed after Apply', {
            correlationId: refreshedCorrelationId,
            returnedCount: refreshResult.returned_count,
          });
        } catch (refreshErr) {
          const detail = refreshErr.message ?? 'Cemu backup list refresh failed after Apply.';
          setCemuBackupsState({
            status: 'error',
            result: null,
            error: detail,
            correlationId: refreshCorrelationId,
            lastRefreshedAt: null,
          });
          showErrorToast('Cemu backup list refresh failed after Apply', refreshErr);
          logEvent('Cemu backup list refresh failed after Apply', {
            correlationId: refreshCorrelationId,
            error: detail,
          });
        } finally {
          setCemuBackupsLoading(false);
        }
      } catch (err) {
        if (!cemuDeviceRequestIsCurrent(requestIdentity)) return;
        const detail = err.message ?? 'Cemu controller profile Apply failed.';
        setCemuApplyState({
          status: 'error',
          result: err.body && typeof err.body === 'object' ? err.body : null,
          error: detail,
          correlationId,
          lastAppliedAt: null,
        });
        setCemuApplyArmed(false);
        setPanelError(detail);
        showErrorToast('Cemu Apply failed', err);
        logEvent('Cemu controller profile Apply failed', {
          correlationId,
          error: detail,
        });
      } finally {
        if (cemuDeviceRequestIsCurrent(requestIdentity)) {
          setCemuApplyLoading(false);
        }
      }
    },
    [
      captureCemuDeviceRequest,
      cemuApplyArmed,
      cemuApplyLoading,
      cemuApplyPlanLoading,
      cemuApplyPlanState.result,
      cemuApplyState.status,
      cemuBackupsState.result,
      cemuDeviceRequestIsCurrent,
      cemuPreviewState.result,
      cemuProposedConfigState.result,
      cemuRestoreLoading,
      cemuSelectedBackupMetadataRelativePath,
      logEvent,
      showErrorToast,
      userProfileId,
      wizDiagnosticModeActive,
    ],
  );

  const handleCemuControllerProfileRestore = useCallback(
    async () => {
      const backupMetadataRelativePath = cemuSelectedRestoreEligibleBackupMetadataRelativePathFromList(
        cemuBackupsState.result,
        cemuSelectedBackupMetadataRelativePath,
      );
      const correlationId = generateCorrelationId('cemu-controller-profile-restore');

      if (wizDiagnosticModeActive) {
        const detail = 'Switch to regular chat before restoring Cemu controller profile changes.';
        setCemuRestoreState({
          status: 'blocked',
          result: null,
          error: detail,
          correlationId,
          lastRestoredAt: null,
        });
        setPanelError(detail);
        return;
      }

      if (cemuRestoreLoading || cemuApplyLoading || cemuApplyPlanLoading || cemuBackupsLoading) {
        setCemuRestoreState({
          status: 'blocked',
          result: null,
          error: 'Wait for the current Cemu request to finish before restoring.',
          correlationId,
          lastRestoredAt: null,
        });
        return;
      }

      if (cemuRestoreState.status === 'success') {
        setCemuRestoreState((current) => ({
          ...current,
          status: 'blocked',
          error: 'Select a rollback backup and arm Restore before restoring again.',
          correlationId,
        }));
        setCemuRestoreArmed(false);
        return;
      }

      if (!backupMetadataRelativePath) {
        setCemuRestoreState({
          status: 'blocked',
          result: null,
          error: 'Select a backend-eligible rollback backup first.',
          correlationId,
          lastRestoredAt: null,
        });
        return;
      }

      if (!cemuRestoreArmed) {
        setCemuRestoreState({
          status: 'blocked',
          result: null,
          error: 'Arm the Restore checkbox before restoring the live Cemu controller profile.',
          correlationId,
          lastRestoredAt: null,
        });
        return;
      }

      setCemuRestoreLoading(true);
      setCemuRestoreState({
        status: 'loading',
        result: null,
        error: null,
        correlationId,
        lastRestoredAt: null,
      });
      setPanelError(null);
      logEvent('Cemu controller profile Restore requested', {
        correlationId,
        backupMetadataRelativePath,
      });

      try {
        const restoreRequestBody = {
          backup_metadata_relative_path: backupMetadataRelativePath,
          operator_confirmation_phrase: CEMU_RESTORE_ROUTE_ACKNOWLEDGEMENT,
          correlation_id: correlationId,
        };
        const response = await fetch(`${API_BASE}${ENDPOINTS.cemuControllerProfileRestore}`, {
          method: 'POST',
          headers: buildStandardHeaders({
            panel: 'console-wizard',
            scope: 'config',
            extraHeaders: {
              'Content-Type': 'application/json',
              'x-diagnostic-mode': 'false',
              'x-wiz-mode': 'chat',
              'x-corr-id': correlationId,
            },
          }),
          body: JSON.stringify(restoreRequestBody),
        });

        const text = await response.text();
        let data = null;
        if (text) {
          try {
            data = JSON.parse(text);
          } catch (_err) {
            data = text;
          }
        }
        const result = data && typeof data === 'object' ? data : {};

        if (!response.ok) {
          const warningStatus =
            result?.service_status === 'post_restore_hash_mismatch'
            || result?.route_status === 'post_restore_hash_mismatch';
          const detail = cemuRestoreErrorMessage(
            result,
            'Cemu controller profile Restore failed.',
          );
          if (warningStatus) {
            setCemuRestoreState({
              status: 'warning',
              result,
              error: detail,
              correlationId: result.correlation_id || correlationId,
              lastRestoredAt: null,
            });
            setCemuRestoreArmed(false);
            setToast({
              type: 'error',
              text: detail,
            });
            logEvent('Cemu controller profile Restore requires inspection', {
              correlationId: result.correlation_id || correlationId,
              routeStatus: result.route_status,
              serviceStatus: result.service_status,
            });
            return;
          }
          const error = new Error(detail);
          error.status = response.status;
          error.statusText = response.statusText;
          error.body = data;
          throw error;
        }

        const resultCorrelationId = result.correlation_id || correlationId;
        setCemuRestoreState({
          status: 'success',
          result,
          error: null,
          correlationId: resultCorrelationId,
          lastRestoredAt: new Date().toISOString(),
        });
        setCemuPreviewState({
          status: 'idle',
          result: null,
          error: null,
          correlationId: null,
          lastRefreshedAt: null,
        });
        setCemuProposedConfigState({
          status: 'idle',
          result: null,
          error: null,
          correlationId: null,
          lastRefreshedAt: null,
        });
        setCemuApplyPlanState({
          status: 'idle',
          result: null,
          error: null,
          correlationId: null,
        });
        setCemuApplyState({
          status: 'idle',
          result: null,
          error: null,
          correlationId: null,
          lastAppliedAt: null,
        });
        setCemuApplyArmed(false);
        setCemuRestoreArmed(false);
        setToast({
          type: 'success',
          text: 'Cemu controller profile restored. A pre-restore rollback backup was retained.',
        });
        logEvent('Cemu controller profile Restore received', {
          correlationId: resultCorrelationId,
          routeStatus: result.route_status,
          serviceStatus: result.service_status,
        });

        const refreshCorrelationId = generateCorrelationId('cemu-controller-profile-backups-list-after-restore');
        setCemuBackupsLoading(true);
        try {
          const refreshResponse = await fetch(`${API_BASE}${ENDPOINTS.cemuControllerProfileBackupsList}`, {
            method: 'POST',
            headers: buildStandardHeaders({
              panel: 'console-wizard',
              scope: 'state',
              extraHeaders: {
                'Content-Type': 'application/json',
                'x-diagnostic-mode': 'false',
                'x-wiz-mode': 'chat',
                'x-corr-id': refreshCorrelationId,
              },
            }),
            body: JSON.stringify({
              correlation_id: refreshCorrelationId,
              include_pre_restore: true,
              limit: 50,
            }),
          });

          const refreshText = await refreshResponse.text();
          let refreshData = null;
          if (refreshText) {
            try {
              refreshData = JSON.parse(refreshText);
            } catch (_err) {
              refreshData = refreshText;
            }
          }
          const refreshResult = refreshData && typeof refreshData === 'object' ? refreshData : {};

          if (!refreshResponse.ok) {
            const error = new Error('Cemu backup list refresh failed after Restore.');
            error.status = refreshResponse.status;
            error.statusText = refreshResponse.statusText;
            error.body = refreshData;
            throw error;
          }

          const refreshedCorrelationId = refreshResult.correlation_id || refreshCorrelationId;
          setCemuBackupsState({
            status: 'loaded',
            result: refreshResult,
            error: null,
            correlationId: refreshedCorrelationId,
            lastRefreshedAt: new Date().toISOString(),
          });
          setCemuSelectedBackupMetadataRelativePath((currentSelection) =>
            cemuSelectedRestoreEligibleBackupMetadataRelativePathFromList(refreshResult, currentSelection),
          );
          logEvent('Cemu backup list refreshed after Restore', {
            correlationId: refreshedCorrelationId,
            returnedCount: refreshResult.returned_count,
          });
        } catch (refreshErr) {
          const detail = 'Cemu backup list refresh failed after Restore.';
          setCemuBackupsState({
            status: 'error',
            result: null,
            error: detail,
            correlationId: refreshCorrelationId,
            lastRefreshedAt: null,
          });
          showErrorToast('Cemu backup list refresh failed after Restore', refreshErr);
          logEvent('Cemu backup list refresh failed after Restore', {
            correlationId: refreshCorrelationId,
            error: detail,
          });
        } finally {
          setCemuBackupsLoading(false);
        }
      } catch (err) {
        const result = err.body && typeof err.body === 'object' ? err.body : null;
        const detail = cemuRestoreErrorMessage(
          result,
          err.message || 'Cemu controller profile Restore failed.',
        );
        setCemuRestoreState({
          status: 'error',
          result,
          error: detail,
          correlationId,
          lastRestoredAt: null,
        });
        setCemuRestoreArmed(false);
        setPanelError(detail);
        showErrorToast('Cemu Restore failed', err);
        logEvent('Cemu controller profile Restore failed', {
          correlationId,
          error: detail,
        });
      } finally {
        setCemuRestoreLoading(false);
      }
    },
    [
      cemuApplyLoading,
      cemuApplyPlanLoading,
      cemuBackupsLoading,
      cemuBackupsState.result,
      cemuRestoreArmed,
      cemuRestoreLoading,
      cemuRestoreState.status,
      cemuSelectedBackupMetadataRelativePath,
      logEvent,
      showErrorToast,
      wizDiagnosticModeActive,
    ],
  );

  const cemuIntentAvailable = Boolean(
    buildCemuProposedConfigIntent(cemuPreviewState.result, userProfileId),
  );
  const cemuPreviewEnvelope = {
    ...cemuPreviewState,
    deviceScan: {
      ...cemuDeviceScanState,
      loading: cemuDeviceScanLoading,
      selectedDeviceId: cemuSelectedDeviceId,
      requestLocked: Boolean(
        cemuPreviewLoading
        || cemuProposedConfigLoading
        || cemuApplyPlanLoading
        || cemuApplyLoading
      ),
    },
  };

  return {
    cemuPreviewLoading,
    cemuPreviewState: cemuPreviewEnvelope,
    cemuBackupsLoading,
    cemuBackupsState,
    cemuBackupCreateLoading,
    cemuBackupCreateState,
    cemuProposedConfigLoading,
    cemuProposedConfigState,
    cemuSelectedBackupMetadataRelativePath,
    cemuApplyPlanLoading,
    cemuApplyPlanState,
    cemuApplyLoading,
    cemuApplyArmed,
    setCemuApplyArmed,
    cemuApplyState,
    cemuRestoreLoading,
    cemuRestoreArmed,
    setCemuRestoreArmed,
    cemuRestoreState,
    cemuIntentAvailable,
    handleCemuControllerProfilePreview,
    handleCemuControllerProfileBackupsList,
    handleCemuControllerProfileBackupCreate,
    handleCemuControllerProfileProposedConfig,
    handleCemuControllerProfileSelectBackup,
    handleCemuControllerProfileApplyPlan,
    handleCemuControllerProfileApply,
    handleCemuControllerProfileRestore,
  };
}
