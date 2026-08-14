import React, { useEffect, useRef } from 'react';

const shortText = (value, fallback = 'not available') => {
  if (typeof value !== 'string' || !value) return fallback;
  if (value.length <= 24) return value;
  return `${value.slice(0, 12)}...${value.slice(-8)}`;
};

const formatBooleanLabel = (value) => (value ? 'yes' : 'no');

const formatBackendBooleanLabel = (value) => {
  if (value === true) return 'yes';
  if (value === false) return 'no';
  return 'not reported';
};

const formatBytes = (value) => {
  if (typeof value !== 'number' || !Number.isFinite(value)) return 'not reported';
  return `${value.toLocaleString()} bytes`;
};

const formatTime = (iso) => {
  if (!iso) return 'not refreshed yet';
  const date = new Date(iso);
  if (Number.isNaN(date.getTime())) return iso;
  return date.toLocaleString();
};

const cemuDeviceLabel = (device = {}) => {
  const product = device.product || device.name || 'Current controller';
  const binding = [
    device.interface,
    Number.isInteger(device.joystick_index) ? `slot ${device.joystick_index}` : null,
  ].filter(Boolean).join(' / ');
  return binding ? `${product} — ${binding}` : product;
};

const humanizeNextAction = (value) => {
  if (typeof value !== 'string' || !value) return 'not reported';
  return value
    .split('_')
    .filter(Boolean)
    .join(' ');
};

const safeCemuNextAction = (value, fallback) => {
  const label = humanizeNextAction(value);
  const lowered = label.toLowerCase();
  if (
    lowered.includes('apply')
    || lowered.includes('restore')
    || lowered.includes('backup create')
  ) {
    return fallback;
  }
  return label;
};

const containsAbsolutePathText = (value) => {
  if (typeof value !== 'string') return false;
  return /(?:[A-Za-z]:[\\/]|\\\\|^\/(?!api\/))/m.test(value);
};

const relativeText = (value, fallback = 'not reported') => {
  if (typeof value !== 'string' || !value.trim()) return fallback;
  if (containsAbsolutePathText(value)) return 'hidden by safety UI';
  return value;
};

const safeDisplayText = (value, fallback = 'not reported') => {
  if (typeof value !== 'string' || !value.trim()) return fallback;
  if (containsAbsolutePathText(value)) return 'hidden because it contained an absolute path';
  return value;
};

const previewWarnings = (result) => {
  const routeWarnings = Array.isArray(result?.warnings) ? result.warnings : [];
  const previewEnvelope = result?.preview;
  const serviceWarnings = Array.isArray(previewEnvelope?.warnings)
    ? previewEnvelope.warnings
    : [];
  return [...routeWarnings, ...serviceWarnings];
};

const backupWarnings = (result) =>
  Array.isArray(result?.warnings) ? result.warnings : [];

const backupCreateWarnings = (result) =>
  Array.isArray(result?.warnings) ? result.warnings : [];

const proposedWarnings = (result) =>
  Array.isArray(result?.warnings) ? result.warnings : [];

const applyPlanWarnings = (result) =>
  Array.isArray(result?.warnings) ? result.warnings : [];

const applyWarnings = (result) =>
  Array.isArray(result?.warnings) ? result.warnings : [];

const restoreWarnings = (result) =>
  Array.isArray(result?.warnings) ? result.warnings : [];

const backupMetadataRelativePath = (backup) => {
  const value = backup?.metadata_relative_path || backup?.backup_metadata_relative_path;
  if (typeof value !== 'string' || !value.trim()) return null;
  if (containsAbsolutePathText(value)) return null;
  if (value.includes('\\')) return null;
  const trimmed = value.trim();
  if (!/^\.aa\/backups\/cemu\/.+\.metadata\.json$/.test(trimmed)) return null;
  if (/(^|\/)(?:\.|\.\.)(?:\/|$)/.test(trimmed)) return null;
  return trimmed;
};

// The backend-owned restore_eligible boolean is the only backup eligibility
// signal this lane trusts for gated pre-flight selection.
const backupIsRestoreEligible = (backup) => backup?.restore_eligible === true;

const backupEligibilityLabel = (backup) =>
  backupIsRestoreEligible(backup)
    ? 'eligible for pre-flight'
    : 'not eligible for pre-flight';

const backupEligibilityDetail = (backup) =>
  backupIsRestoreEligible(backup)
    ? 'Backend marked this backup restore eligible.'
    : 'Backend did not mark this backup restore eligible, so it cannot be selected for the gated pre-flight step.';

const backupSelectionBlocker = (backup, metadataRelativePath) => {
  if (!backupIsRestoreEligible(backup)) {
    return 'This backup is not restore eligible according to the backend.';
  }
  if (!metadataRelativePath) {
    return 'This backup cannot be selected because no safe relative metadata path was returned.';
  }
  return '';
};

const backupSelectButtonLabel = (selected, canSelectBackup, metadataRelativePath) => {
  if (selected && canSelectBackup) return 'Selected';
  if (canSelectBackup) return 'Select';
  if (!metadataRelativePath) return 'Unavailable';
  return 'Not eligible';
};

const applyPlanHash = (result) =>
  result?.apply_plan_hash || result?.fingerprints?.apply_plan_hash || null;

const applyPlanProposedHash = (result) =>
  result?.proposed_hash || result?.fingerprints?.proposed_hash || null;

const applyPlanPreviewFingerprint = (result) =>
  result?.preview_fingerprint || result?.fingerprints?.preview_fingerprint || null;

const applyResultApplyPlanHash = (result) =>
  result?.recomputed_apply_plan_hash || result?.fingerprints?.apply_plan_hash || null;

const applyResultBackupMetadata = (result) =>
  backupMetadataRelativePath({
    metadata_relative_path: result?.backup_reference?.backup_metadata_relative_path,
  });

const restoreResultBackupMetadata = (result) =>
  backupMetadataRelativePath({
    metadata_relative_path: result?.backup_reference?.backup_metadata_relative_path,
  });

const restoreResultPreRestoreMetadata = (result) =>
  backupMetadataRelativePath({
    metadata_relative_path: result?.pre_restore_reference?.pre_restore_metadata_relative_path,
  });

const applyPlanBlockers = (result) =>
  Array.isArray(result?.apply_plan?.blockers) ? result.apply_plan.blockers : [];

const blockerLabel = (blocker) => {
  const blockerId = blocker?.id || '';
  const reason = safeDisplayText(
    blocker?.reason,
    'Pre-flight check did not provide details.',
  );
  switch (blockerId) {
    case 'operator_consent':
      return `Apply arm step: ${reason}`;
    case 'cemu_process_dead':
      return `Cemu is still running: ${reason}`;
    case 'target_unchanged':
      return `File changed since backup: ${reason}`;
    case 'env_proof_unchanged':
      return `Environment changed since backup: ${reason}`;
    case 'backup_metadata_valid':
      return `Backup invalid: ${reason}`;
    default:
      return reason;
  }
};

const readinessLabel = (result) => {
  if (!result?.apply_plan) return 'not checked';
  if (result.apply_plan.ready_to_apply_without_consent_synthetic === true) {
    return 'ready for Apply lane';
  }
  if (result.apply_plan.ready_to_apply === true) {
    return 'ready';
  }
  return 'blocked';
};

const statusLabel = (
  previewState,
  backupsState,
  backupCreateState,
  proposedState,
  applyPlanState,
  applyState,
  restoreState,
) => {
  if (
    previewState?.status === 'error'
    || backupsState?.status === 'error'
    || backupCreateState?.status === 'error'
    || backupCreateState?.status === 'created_refresh_failed'
    || proposedState?.status === 'error'
    || proposedState?.status === 'stale_preview'
    || applyPlanState?.status === 'error'
    || applyPlanState?.status === 'stale_preview'
    || applyPlanState?.status === 'hash_mismatch'
    || applyState?.status === 'error'
    || applyState?.status === 'warning'
    || restoreState?.status === 'error'
    || restoreState?.status === 'warning'
  ) {
    return 'Needs attention';
  }
  if (
    previewState?.status === 'previewing'
    || backupsState?.status === 'loading'
    || backupCreateState?.status === 'loading'
    || proposedState?.status === 'loading'
    || applyPlanState?.status === 'loading'
    || applyState?.status === 'loading'
    || restoreState?.status === 'loading'
  ) {
    return 'Refreshing';
  }
  if (restoreState?.status === 'success') {
    return 'Restored';
  }
  if (applyState?.status === 'success') {
    return 'Applied';
  }
  if (
    previewState?.status === 'previewed'
    || backupsState?.status === 'loaded'
    || backupCreateState?.status === 'created'
    || proposedState?.status === 'loaded'
    || applyPlanState?.status === 'loaded'
  ) {
    return 'Read-only data loaded';
  }
  return 'Read-only idle';
};

function WarningList({ title, warnings }) {
  if (!warnings.length) return null;

  return (
    <div className="wiz-cemu-readonly-warnings">
      <strong>{title}</strong>
      <ul>
        {warnings.map((warning, index) => {
          const warningText = warning?.reason || warning?.message || String(warning);
          return (
            <li key={`${warning?.code || 'warning'}-${index}`}>
              <code>{warning?.code || 'warning'}</code>
              <span>{safeDisplayText(warningText)}</span>
            </li>
          );
        })}
      </ul>
    </div>
  );
}

function BackupTable({
  backups,
  selectedBackupMetadataRelativePath,
  onSelectBackup,
}) {
  if (!backups.length) {
    return (
      <div className="wiz-cemu-readonly-empty">
        No existing Cemu controller profile backups were returned.
      </div>
    );
  }

  return (
    <div className="wiz-cemu-readonly-table-wrap">
      <table className="wiz-cemu-readonly-table">
        <thead>
          <tr>
            <th>Use</th>
            <th>Pre-flight</th>
            <th>Backup file</th>
            <th>Metadata file</th>
            <th>Original profile</th>
            <th>Config type</th>
            <th>Created</th>
            <th>Size</th>
            <th>Backup exists</th>
            <th>Hash matches metadata</th>
            <th>Pre-restore backup</th>
            <th>Backup hash</th>
          </tr>
        </thead>
        <tbody>
          {backups.map((backup, index) => {
            const metadataRelativePath = backupMetadataRelativePath(backup);
            const canSelectBackup = backupIsRestoreEligible(backup) && Boolean(metadataRelativePath);
            const selectBlocker = backupSelectionBlocker(backup, metadataRelativePath);
            const selected = Boolean(
              metadataRelativePath
              && metadataRelativePath === selectedBackupMetadataRelativePath,
            );
            return (
              <tr
                key={`${metadataRelativePath || 'backup'}-${index}`}
                className={selected ? 'wiz-cemu-readonly-table__row--selected' : ''}
              >
                <td>
                  <button
                    type="button"
                    className="wiz-cemu-backup-select"
                    onClick={() => {
                      if (canSelectBackup) {
                        onSelectBackup?.(metadataRelativePath);
                      }
                    }}
                    disabled={!canSelectBackup}
                    title={selectBlocker || undefined}
                  >
                    {backupSelectButtonLabel(selected, canSelectBackup, metadataRelativePath)}
                  </button>
                </td>
                <td>
                  <span>{backupEligibilityLabel(backup)}</span>
                  <small>{backupEligibilityDetail(backup)}</small>
                </td>
                <td>{relativeText(backup?.backup_relative_path)}</td>
                <td>{relativeText(metadataRelativePath)}</td>
                <td>{relativeText(backup?.original_relative_path)}</td>
                <td>{backup?.config_kind || 'not reported'}</td>
                <td>{backup?.created_at || 'not reported'}</td>
                <td>{formatBytes(backup?.bytes_copied)}</td>
                <td>{formatBackendBooleanLabel(backup?.backup_exists)}</td>
                <td>{formatBackendBooleanLabel(backup?.backup_sha256_matches_metadata)}</td>
                <td>{formatBooleanLabel(Boolean(backup?.is_pre_restore_backup))}</td>
                <td>
                  <code>{shortText(backup?.sha256_before)}</code>
                </td>
              </tr>
            );
          })}
        </tbody>
      </table>
    </div>
  );
}

export default function CemuControllerProfileLane({
  cemuPreviewState,
  cemuPreviewLoading = false,
  onRefreshPreview,
  cemuBackupsState,
  cemuBackupsLoading = false,
  onRefreshBackups,
  cemuBackupCreateState,
  cemuBackupCreateLoading = false,
  onRequestBackupCreate,
  cemuProposedConfigState,
  cemuProposedConfigLoading = false,
  onRequestProposedConfig,
  cemuApplyPlanState,
  cemuApplyPlanLoading = false,
  selectedBackupMetadataRelativePath,
  onSelectBackup,
  onRequestApplyPlan,
  cemuApplyState,
  cemuApplyLoading = false,
  cemuApplyArmed = false,
  cemuIntentAvailable = false,
  onApplyArmChange,
  onRequestApply,
  cemuRestoreState,
  cemuRestoreLoading = false,
  cemuRestoreArmed = false,
  onRestoreArmChange,
  onRequestRestore,
}) {
  const previewResult = cemuPreviewState?.result || null;
  const deviceScan = cemuPreviewState?.deviceScan || {};
  const liveDevices = Array.isArray(deviceScan.devices) ? deviceScan.devices : [];
  const selectedDeviceId = typeof deviceScan.selectedDeviceId === 'string'
    ? deviceScan.selectedDeviceId
    : '';
  const deviceScanLoading = deviceScan.loading === true;
  const deviceRequestLocked = deviceScan.requestLocked === true;
  const deviceScanRequestedRef = useRef(false);
  useEffect(() => {
    if (deviceScanRequestedRef.current) return;
    deviceScanRequestedRef.current = true;
    onRefreshPreview?.({ action: 'rescan_devices' });
  }, [onRefreshPreview]);
  const backupsResult = cemuBackupsState?.result || null;
  const backupCreateResult = cemuBackupCreateState?.result || null;
  const backupCreateArtifact = backupCreateResult?.backup_artifact || null;
  const proposedResult = cemuProposedConfigState?.result || null;
  const applyPlanResult = cemuApplyPlanState?.result || null;
  const applyResult = cemuApplyState?.result || null;
  const restoreResult = cemuRestoreState?.result || null;
  const fingerprints = previewResult?.fingerprints || {};
  const backups = Array.isArray(backupsResult?.backups) ? backupsResult.backups : [];
  const selectableBackups = backups.filter(
    (backup) => backupIsRestoreEligible(backup) && backupMetadataRelativePath(backup),
  );
  const selectedBackupFromList = backups.find(
    (backup) => backupMetadataRelativePath(backup) === selectedBackupMetadataRelativePath,
  );
  const selectedBackupPath = backupMetadataRelativePath(selectedBackupFromList);
  const selectedBackupRestoreEligible = backupIsRestoreEligible(selectedBackupFromList);
  const selectedBackupNotInList = Boolean(
    backups.length
    && selectedBackupMetadataRelativePath
    && !selectedBackupFromList,
  );
  const selectedBackupEligibilityBlocker = selectedBackupNotInList
    ? 'The selected backup is no longer present in the backend backup list. Select a backend-eligible saved backup from the table.'
    : selectedBackupFromList && !selectedBackupRestoreEligible
      ? 'The selected backup is not restore eligible according to the backend. Select a backup marked eligible before running this read-only pre-flight check.'
      : '';
  const chosenRelativePath = previewResult?.chosen_candidate_relative_path || null;
  const profileDiscovered = Boolean(chosenRelativePath);
  const previewFingerprint = typeof fingerprints.preview_fingerprint === 'string'
    ? fingerprints.preview_fingerprint
    : '';
  const targetIdentityHash = typeof fingerprints.target_identity_hash === 'string'
    ? fingerprints.target_identity_hash
    : '';
  const proposedHash = typeof proposedResult?.proposed_hash === 'string'
    && proposedResult.proposed_hash
    ? proposedResult.proposed_hash
    : '';
  const proposedDiffText = typeof proposedResult?.unified_diff === 'string'
    && !containsAbsolutePathText(proposedResult.unified_diff)
    ? proposedResult.unified_diff
    : '';
  const proposedDiffHidden = Boolean(proposedResult?.unified_diff) && !proposedDiffText;
  const currentApplyPlanHash = applyPlanHash(applyPlanResult);
  const currentApplyPlanPreviewFingerprint = applyPlanPreviewFingerprint(applyPlanResult);
  const currentApplyPlanProposedHash = applyPlanProposedHash(applyPlanResult);
  const currentApplyPlanBackupMetadataPath = backupMetadataRelativePath({
    metadata_relative_path: applyPlanResult?.backup_metadata_relative_path,
  });
  const applyPlanReadyWithoutConsent =
    applyPlanResult?.apply_plan?.ready_to_apply_without_consent_synthetic === true;
  const applyPreflightMatchesCurrent = Boolean(
    currentApplyPlanPreviewFingerprint
    && currentApplyPlanPreviewFingerprint === previewFingerprint
    && currentApplyPlanProposedHash
    && currentApplyPlanProposedHash === proposedHash
    && currentApplyPlanBackupMetadataPath
    && currentApplyPlanBackupMetadataPath === selectedBackupPath,
  );
  const applyRequiresFreshPreflight = cemuApplyState?.status === 'success';
  const applyHasLiveFailure = cemuApplyState?.status === 'error' || cemuApplyState?.status === 'warning';
  const canArmApply = Boolean(
    previewFingerprint
    && proposedHash
    && cemuIntentAvailable
    && selectedBackupPath
    && selectedBackupRestoreEligible
    && currentApplyPlanHash
    && applyPlanReadyWithoutConsent
    && applyPreflightMatchesCurrent
    && onRequestApply
    && !cemuApplyLoading
    && !cemuApplyPlanLoading
    && !cemuRestoreLoading
    && !applyRequiresFreshPreflight,
  );
  const canRequestApply = Boolean(canArmApply && cemuApplyArmed);
  const applyBlockReason = selectedBackupEligibilityBlocker
    || (
      applyRequiresFreshPreflight
        ? 'Run a fresh pre-flight check before applying again.'
        : !previewFingerprint
          ? 'Run preview first.'
          : !proposedHash
            ? 'Generate the proposed diff first.'
            : !cemuIntentAvailable
              ? 'Regenerate the proposed diff from a current Cemu preview first.'
              : !selectedBackupPath
                ? 'Select a backend-eligible rollback backup first.'
                : !selectedBackupRestoreEligible
                  ? 'The selected rollback backup is not backend-eligible.'
                  : !currentApplyPlanHash
                    ? 'Run pre-flight check first.'
                    : !applyPlanReadyWithoutConsent
                      ? 'Pre-flight is blocked. Resolve the blockers and rerun pre-flight.'
                      : !applyPreflightMatchesCurrent
                        ? 'State changed since pre-flight. Rerun preview, proposed diff, and pre-flight.'
                        : cemuRestoreLoading
                          ? 'Wait for the current Cemu request to finish before applying.'
                          : !cemuApplyArmed
                            ? 'Ready but not armed.'
                            : ''
    );
  const applyLaneStatus = cemuApplyLoading
    ? 'applying'
    : cemuApplyState?.status === 'success'
      ? 'success'
      : applyHasLiveFailure
        ? 'failure'
      : !canArmApply
          ? 'locked'
          : cemuApplyArmed
            ? 'armed'
            : 'ready but not armed';
  const applyIsIdleLocked = applyLaneStatus === 'locked';
  const showApplyActionButton = Boolean(canRequestApply || cemuApplyLoading);
  const applyActionStandbyText = canArmApply
    ? 'Review the checkbox above to arm Apply. The write button appears only after the action is armed.'
    : 'Complete preview, rollback backup, proposed diff, and pre-flight before Apply unlocks.';
  const canRequestApplyPlan = Boolean(
    previewFingerprint
    && proposedHash
    && cemuIntentAvailable
    && selectedBackupPath
    && selectedBackupRestoreEligible
    && onRequestApplyPlan
    && !cemuApplyPlanLoading
    && !cemuApplyLoading
    && !cemuRestoreLoading,
  );
  const applyPlanBlockReason = selectedBackupEligibilityBlocker
    || (
      !previewFingerprint
        ? 'Run preview first.'
          : !proposedHash
            ? 'Generate the proposed diff first.'
            : !cemuIntentAvailable
              ? 'Connect the saved 8BitDo profile in a verified live XInput slot, then refresh preview.'
            : !selectedBackupPath
            ? 'Select a backend-eligible saved backup first.'
            : ''
    );
  const blockers = applyPlanBlockers(applyPlanResult);
  const backupCreateAvailable = typeof onRequestBackupCreate === 'function';
  const canRequestBackupCreate = Boolean(
    backupCreateAvailable
    && previewFingerprint
    && targetIdentityHash
    && !cemuBackupCreateLoading,
  );
  const backupCreateBlockReason = !backupCreateAvailable
    ? 'Rollback backup preparation is not available in this build.'
    : !previewFingerprint
      ? 'Run preview first.'
      : !targetIdentityHash
        ? 'Preview did not return a target identity hash. Rerun preview before preparing a rollback backup.'
        : '';
  const createdBackupMetadataRelativePath = backupMetadataRelativePath(backupCreateArtifact);
  const backupCreateSelectedPath = relativeText(cemuBackupCreateState?.selectedMetadataRelativePath);
  const backupCreateErrorIsPostCreate = Boolean(
    backupCreateResult
    && cemuBackupCreateState?.error
    && cemuBackupCreateState?.status !== 'error',
  );
  const applyBackupReference = applyResult?.backup_reference || null;
  const applyBackupMetadataPath = applyResultBackupMetadata(applyResult);
  const applyTargetPath = applyBackupReference?.target_relative_path || null;
  const restoreAlreadySucceeded = cemuRestoreState?.status === 'success';
  const restoreHasLiveFailure = cemuRestoreState?.status === 'error' || cemuRestoreState?.status === 'warning';
  const canArmRestore = Boolean(
    selectedBackupPath
    && selectedBackupRestoreEligible
    && onRequestRestore
    && !cemuRestoreLoading
    && !cemuApplyLoading
    && !cemuApplyPlanLoading
    && !cemuBackupsLoading
    && !restoreAlreadySucceeded,
  );
  const canRequestRestore = Boolean(canArmRestore && cemuRestoreArmed);
  const restoreBlockReason = selectedBackupEligibilityBlocker
    || (
      restoreAlreadySucceeded
        ? 'Select a rollback backup and arm Restore before restoring again.'
        : !selectedBackupPath
          ? 'Select a backend-eligible rollback backup first.'
          : !selectedBackupRestoreEligible
            ? 'The selected rollback backup is not backend-eligible.'
            : cemuRestoreLoading || cemuApplyLoading || cemuApplyPlanLoading || cemuBackupsLoading
              ? 'Wait for the current Cemu request to finish before restoring.'
              : !cemuRestoreArmed
                ? 'Ready but not armed.'
                : ''
    );
  const restoreLaneStatus = cemuRestoreLoading
    ? 'restoring'
    : cemuRestoreState?.status === 'success'
      ? 'success'
      : restoreHasLiveFailure
        ? 'failure'
      : !canArmRestore
          ? 'locked'
          : cemuRestoreArmed
            ? 'armed'
            : 'ready but not armed';
  const showRestoreActionButton = Boolean(canRequestRestore || cemuRestoreLoading);
  const restoreActionStandbyText = canArmRestore
    ? 'Review the checkbox above to arm Restore. The restore button appears only after the action is armed.'
    : 'Select a backend-eligible rollback backup before Restore unlocks.';
  const restoreBackupReference = restoreResult?.backup_reference || null;
  const restorePreRestoreReference = restoreResult?.pre_restore_reference || null;
  const restoreBackupMetadataPath = restoreResultBackupMetadata(restoreResult);
  const restoreBackupFilePath = restoreBackupReference?.backup_bak_relative_path || null;
  const restoreTargetPath = restoreBackupReference?.target_relative_path || null;
  const restorePreRestoreMetadataPath = restoreResultPreRestoreMetadata(restoreResult);
  const restorePreRestoreBackupPath =
    restorePreRestoreReference?.pre_restore_backup_relative_path || null;

  return (
    <section className="wiz-cemu-readonly-lane" aria-label="Cemu controller profile safety lane">
      <div className="wiz-cemu-readonly-header">
        <div>
          <h3>Cemu Controller Profile</h3>
          <p>
            This reads Cemu&apos;s current controller profile, reviews existing backups, prepares rollback backups, gates Apply through backend pre-flight, and can Restore from a backend-eligible backup.
          </p>
        </div>
        <span className="wiz-cemu-readonly-chip">
          {statusLabel(cemuPreviewState, cemuBackupsState, cemuBackupCreateState, cemuProposedConfigState, cemuApplyPlanState, cemuApplyState, cemuRestoreState)}
        </span>
      </div>

      <div className="wiz-cemu-readonly-actions">
        <label className="wiz-cemu-device-selector" htmlFor="wiz-cemu-live-controller">
          <span>Live controller</span>
          <select
            id="wiz-cemu-live-controller"
            value={selectedDeviceId}
            onChange={(event) => onRefreshPreview?.({
              action: 'select_device',
              deviceId: event.target.value,
            })}
            disabled={deviceScanLoading || deviceRequestLocked}
          >
            <option value="">Select a current controller</option>
            {liveDevices.map((device) => (
              <option key={device.device_id} value={device.device_id}>
                {cemuDeviceLabel(device)}
              </option>
            ))}
          </select>
        </label>
        <button
          type="button"
          className="wiz-btn wiz-btn--ghost"
          onClick={() => onRefreshPreview?.({ action: 'rescan_devices' })}
          disabled={deviceScanLoading || deviceRequestLocked}
        >
          <span className="material-symbols-outlined">refresh</span>
          {deviceScanLoading ? 'Detecting controllers...' : 'Re-detect Controllers'}
        </button>
        <button
          type="button"
          className="wiz-btn wiz-btn--primary"
          onClick={() => onRefreshPreview?.()}
          disabled={cemuPreviewLoading || deviceScanLoading || !selectedDeviceId}
        >
          <span className="material-symbols-outlined">preview</span>
          {cemuPreviewLoading ? 'Refreshing preview...' : 'Refresh preview'}
        </button>
        <button
          type="button"
          className="wiz-btn wiz-btn--ghost"
          onClick={onRefreshBackups}
          disabled={cemuBackupsLoading}
        >
          <span className="material-symbols-outlined">list_alt</span>
          {cemuBackupsLoading ? 'Refreshing backup list...' : 'Refresh backup list'}
        </button>
      </div>

      {deviceScan.status === 'ready' && !liveDevices.length && (
        <div className="wiz-alert wiz-alert--warning">
          <span className="material-symbols-outlined">warning</span>
          <span>No current Controller Wizard gamepad is eligible for Cemu. Connect one, then choose Re-detect Controllers.</span>
        </div>
      )}

      {deviceScan.error && (
        <div className="wiz-alert wiz-alert--error">
          <span className="material-symbols-outlined">error</span>
          <span>{safeDisplayText(deviceScan.error)}</span>
        </div>
      )}

      <p className="wiz-cemu-readonly-note">
        Cemu preview requires an explicitly selected current controller. Restore remains available from an eligible rollback backup even if that controller disconnects.
      </p>

      {(cemuPreviewState?.error || cemuBackupsState?.error) && (
        <div className="wiz-alert wiz-alert--error">
          <span className="material-symbols-outlined">error</span>
          <span>{safeDisplayText(cemuPreviewState?.error || cemuBackupsState?.error)}</span>
        </div>
      )}

      <div className="wiz-cemu-readonly-grid">
        <div>
          <label>Profile discovered</label>
          <span>{formatBooleanLabel(profileDiscovered)}</span>
        </div>
        <div>
          <label>Profile file</label>
          <span>{relativeText(chosenRelativePath)}</span>
        </div>
        <div>
          <label>Config type</label>
          <span>{previewResult?.config_kind || 'not reported'}</span>
        </div>
        <div>
          <label>Active Wizard profile</label>
          <span>{previewResult?.controller_profile_name || previewResult?.controller_profile_id || 'not verified'}</span>
        </div>
        <div>
          <label>Physical controller</label>
          <span>{previewResult?.controller_binding?.product || 'not connected'}</span>
        </div>
        <div>
          <label>Cemu binding</label>
          <span>
            {previewResult?.controller_binding?.api || 'unverified'}
            {' / slot '}
            {previewResult?.controller_binding?.slot ?? 'unverified'}
          </span>
        </div>
        <div>
          <label>Complete mapping safe</label>
          <span>{formatBackendBooleanLabel(previewResult?.safe_to_apply)}</span>
        </div>
        <div>
          <label>Native controls verified</label>
          <span>
            {previewResult?.mapping_coverage?.mapped_count ?? 0}
            {' / '}
            {previewResult?.mapping_coverage?.required_count ?? 24}
          </span>
        </div>
        <div>
          <label>Preview fingerprint</label>
          <code>{shortText(previewFingerprint)}</code>
        </div>
        <div>
          <label>Current file hash</label>
          <code>{shortText(fingerprints.current_hash)}</code>
        </div>
        <div>
          <label>Target identity hash</label>
          <code>{shortText(targetIdentityHash)}</code>
        </div>
        <div>
          <label>Preview refreshed</label>
          <span>{formatTime(cemuPreviewState?.lastRefreshedAt)}</span>
        </div>
      </div>

      {previewResult?.next_recommended_action && (
        <div className="wiz-cemu-readonly-info">
          <strong>Next safe step</strong>
          <span>{safeCemuNextAction(previewResult.next_recommended_action, 'Review read-only Cemu preview data.')}</span>
        </div>
      )}

      <WarningList title="Preview warnings" warnings={previewWarnings(previewResult)} />

      {Array.isArray(previewResult?.game_profile_overrides)
        && previewResult.game_profile_overrides.length > 0 && (
        <WarningList
          title="Per-game Cemu overrides"
          warnings={previewResult.game_profile_overrides.map((override) => ({
            code: override.controller_keys || 'controller override',
            reason: `${override.relative_path}: ${override.reason}`,
          }))}
        />
      )}

      <div className="wiz-cemu-backup-prepare" aria-label="Rollback backup preparation">
        <div className="wiz-cemu-backup-prepare__header">
          <div>
            <h4>Rollback backup preparation</h4>
            <p>
              Safety step only. This prepares a rollback backup under Wizard backup storage before any later pre-flight. It does not change the live Cemu controller profile.
            </p>
          </div>
          <button
            type="button"
            className="wiz-btn wiz-btn--ghost"
            onClick={onRequestBackupCreate}
            disabled={!canRequestBackupCreate}
          >
            <span className="material-symbols-outlined">admin_panel_settings</span>
            {cemuBackupCreateLoading ? 'Preparing rollback backup...' : 'Prepare rollback backup'}
          </button>
        </div>

        {backupCreateBlockReason && (
          <div className="wiz-cemu-readonly-empty">{backupCreateBlockReason}</div>
        )}

        {cemuBackupCreateState?.error && (
          <div className={`wiz-alert ${backupCreateErrorIsPostCreate ? 'wiz-alert--warning' : 'wiz-alert--error'}`}>
            <span className="material-symbols-outlined">
              {backupCreateErrorIsPostCreate ? 'warning' : 'error'}
            </span>
            <span>{cemuBackupCreateState.error}</span>
          </div>
        )}

        {backupCreateResult && (
          <>
            <div className="wiz-cemu-readonly-grid">
              <div>
                <label>Prepared backup metadata</label>
                <span>{relativeText(createdBackupMetadataRelativePath)}</span>
              </div>
              <div>
                <label>Prepared backup file</label>
                <span>{relativeText(backupCreateArtifact?.backup_relative_path)}</span>
              </div>
              <div>
                <label>Original profile</label>
                <span>{relativeText(backupCreateArtifact?.original_relative_path)}</span>
              </div>
              <div>
                <label>Config type</label>
                <span>{backupCreateArtifact?.config_kind || 'not reported'}</span>
              </div>
              <div>
                <label>Bytes copied</label>
                <span>{formatBytes(backupCreateArtifact?.bytes_copied)}</span>
              </div>
              <div>
                <label>Backup artifact hash</label>
                <code>{shortText(backupCreateResult.fingerprints?.backup_artifact_hash)}</code>
              </div>
              <div>
                <label>Target identity hash</label>
                <code>{shortText(backupCreateResult.fingerprints?.target_identity_hash || targetIdentityHash)}</code>
              </div>
              <div>
                <label>Backup list refreshed</label>
                <span>{formatBooleanLabel(Boolean(cemuBackupCreateState?.backupListRefreshed))}</span>
              </div>
              <div>
                <label>Selection after refresh</label>
                <span>{backupCreateSelectedPath}</span>
              </div>
            </div>

            <div className="wiz-cemu-readonly-info">
              <strong>Result</strong>
              <span>This prepared rollback metadata for selection. No Apply or Restore action ran.</span>
            </div>

            <WarningList title="Rollback backup warnings" warnings={backupCreateWarnings(backupCreateResult)} />
          </>
        )}
      </div>

      <div className="wiz-cemu-proposed-readonly" aria-label="Read-only proposed Cemu diff">
        <div className="wiz-cemu-proposed-readonly__header">
          <div>
            <h4>Read-only proposed Cemu diff</h4>
            <p>
              No Cemu files are changed here. Apply stays locked until pre-flight succeeds and the checkbox is armed. The XML is generated by the backend, not edited in the browser.
            </p>
          </div>
          <button
            type="button"
            className="wiz-btn wiz-btn--ghost"
            onClick={onRequestProposedConfig}
            disabled={cemuProposedConfigLoading || !previewFingerprint || !cemuIntentAvailable}
          >
            <span className="material-symbols-outlined">difference</span>
            {cemuProposedConfigLoading ? 'Generating diff...' : 'Generate proposed diff'}
          </button>
        </div>

        {!previewFingerprint && (
          <div className="wiz-cemu-readonly-empty">Run preview first.</div>
        )}
        {previewFingerprint && !cemuIntentAvailable && (
          <div className="wiz-cemu-readonly-empty">
            Proposed diff is locked until the active 8BitDo profile is connected and its live Cemu XInput slot is verified.
          </div>
        )}

        {cemuProposedConfigState?.error && (
          <div className="wiz-alert wiz-alert--error">
            <span className="material-symbols-outlined">error</span>
            <span>{cemuProposedConfigState.error}</span>
          </div>
        )}

        {proposedResult && (
          <>
            <div className="wiz-cemu-readonly-grid">
              <div>
                <label>Proposed hash</label>
                <code>{shortText(proposedResult.proposed_hash)}</code>
              </div>
              <div>
                <label>Preview fingerprint</label>
                <code>{shortText(proposedResult.preview_fingerprint || previewFingerprint)}</code>
              </div>
              <div>
                <label>Target profile</label>
                <span>{relativeText(proposedResult.target_relative_path)}</span>
              </div>
              <div>
                <label>Unified diff lines</label>
                <span>{proposedResult.unified_diff_lines ?? 'not reported'}</span>
              </div>
              <div>
                <label>Live write authority</label>
                <span>{proposedResult.safety?.live_write_authority || 'not reported'}</span>
              </div>
              <div>
                <label>Source</label>
                <span>{proposedResult.provenance?.source || proposedResult.safety?.source || 'backend generated'}</span>
              </div>
            </div>

            <div className="wiz-cemu-proposed-diff">
              <div className="wiz-cemu-proposed-diff__header">
                <span className="material-symbols-outlined">visibility</span>
                <strong>Backend-generated unified diff</strong>
              </div>
              {proposedDiffHidden ? (
                <div className="wiz-cemu-readonly-empty">
                  Diff hidden because it contained an absolute path.
                </div>
              ) : (
                <pre aria-label="Backend-generated Cemu unified diff">
                  <code>{proposedDiffText || 'No diff lines returned by the backend.'}</code>
                </pre>
              )}
            </div>

            <WarningList title="Proposed diff warnings" warnings={proposedWarnings(proposedResult)} />
          </>
        )}
      </div>

      <div className="wiz-cemu-preflight-readonly" aria-label="Pre-flight check">
        <div className="wiz-cemu-preflight-readonly__header">
          <div>
            <h4>Pre-flight check</h4>
            <p>
              This confirms your selected backup matches, the proposed hash is current, and Cemu is closed before the Apply lane can write.
            </p>
          </div>
          <button
            type="button"
            className="wiz-btn wiz-btn--ghost"
            onClick={onRequestApplyPlan}
            disabled={!canRequestApplyPlan}
          >
            <span className="material-symbols-outlined">fact_check</span>
            {cemuApplyPlanLoading ? 'Checking...' : 'Run pre-flight check'}
          </button>
        </div>

        {applyPlanBlockReason && (
          <div className="wiz-cemu-readonly-empty">{applyPlanBlockReason}</div>
        )}

        {!selectableBackups.length && (
          <div className="wiz-cemu-readonly-empty">
            Select or prepare a backend-eligible rollback backup before running the pre-flight check.
          </div>
        )}

        {selectedBackupPath && (
          <div className="wiz-cemu-readonly-info">
            <strong>Selected backup</strong>
            <span>{relativeText(selectedBackupPath)}</span>
          </div>
        )}

        {cemuApplyPlanState?.error && (
          <div className="wiz-alert wiz-alert--error">
            <span className="material-symbols-outlined">error</span>
            <span>{cemuApplyPlanState.error}</span>
          </div>
        )}

        {applyPlanResult && (
          <>
            <div className="wiz-cemu-readonly-grid">
              <div>
                <label>Plan hash</label>
                <code>{shortText(applyPlanHash(applyPlanResult))}</code>
              </div>
              <div>
                <label>Proposed hash</label>
                <code>{shortText(applyPlanProposedHash(applyPlanResult))}</code>
              </div>
              <div>
                <label>Preview fingerprint</label>
                <code>{shortText(applyPlanPreviewFingerprint(applyPlanResult))}</code>
              </div>
              <div>
                <label>Backup metadata</label>
                <span>{relativeText(applyPlanResult.backup_metadata_relative_path || selectedBackupPath)}</span>
              </div>
              <div>
                <label>Target profile</label>
                <span>{relativeText(applyPlanResult.apply_plan?.target_relative_path || applyPlanResult.proposed_change?.target_relative_path)}</span>
              </div>
              <div>
                <label>Readiness</label>
                <span>{readinessLabel(applyPlanResult)}</span>
              </div>
              <div>
                <label>Live write authority</label>
                <span>{applyPlanResult.safety?.live_write_authority || 'none'}</span>
              </div>
              <div>
                <label>Result</label>
                <span>This is a pre-flight check only. Nothing was written.</span>
              </div>
            </div>

            {blockers.length > 0 ? (
              <div className="wiz-cemu-readonly-warnings">
                <strong>Pre-flight blockers</strong>
                <ul>
                  {blockers.map((blocker, index) => (
                    <li key={`${blocker?.id || 'blocker'}-${index}`}>
                      <code>{blocker?.id || 'blocker'}</code>
                      <span>{blockerLabel(blocker)}</span>
                    </li>
                  ))}
                </ul>
              </div>
            ) : (
              <div className="wiz-cemu-readonly-info">
                <strong>Pre-flight blockers</strong>
                <span>No blockers were reported for this read-only check.</span>
              </div>
            )}

            <WarningList title="Pre-flight warnings" warnings={applyPlanWarnings(applyPlanResult)} />
          </>
        )}
      </div>

      <div className={`wiz-cemu-apply-danger ${applyIsIdleLocked ? 'wiz-cemu-apply-danger--locked' : ''}`} aria-label="Apply controller profile">
        <div className="wiz-cemu-apply-danger__header">
          <div>
            <h4>Apply controller profile</h4>
            <p>
              Writes the live Cemu controller profile using backend structured intent and the selected rollback backup. Keep the rollback backup reference after Apply.
            </p>
          </div>
          <span className={`wiz-cemu-apply-danger__state wiz-cemu-apply-danger__state--${applyLaneStatus.replaceAll(' ', '-')}`}>
            {applyLaneStatus}
          </span>
        </div>

        {applyBlockReason && (
          <div className="wiz-cemu-readonly-empty">{applyBlockReason}</div>
        )}

        <label className="wiz-cemu-apply-arm">
          <input
            type="checkbox"
            checked={Boolean(cemuApplyArmed)}
            disabled={!canArmApply}
            onChange={(event) => onApplyArmChange?.(event.target.checked)}
          />
          <span>
            I have reviewed the current pre-flight hashes, Cemu is closed, and the selected rollback backup should be retained.
          </span>
        </label>

        {showApplyActionButton ? (
          <button
            type="button"
            className="wiz-btn wiz-btn--danger"
            onClick={onRequestApply}
            disabled={!canRequestApply}
          >
            <span className="material-symbols-outlined">dangerous</span>
            {cemuApplyLoading ? 'Applying controller profile...' : 'Apply controller profile'}
          </button>
        ) : (
          <div className="wiz-cemu-action-standby" role="status">
            <span className="material-symbols-outlined">lock</span>
            <span>{applyActionStandbyText}</span>
          </div>
        )}

        {cemuApplyState?.error && (
          <div className={`wiz-alert ${cemuApplyState?.status === 'warning' ? 'wiz-alert--warning' : 'wiz-alert--error'}`}>
            <span className="material-symbols-outlined">
              {cemuApplyState?.status === 'warning' ? 'warning' : 'error'}
            </span>
            <span>{safeDisplayText(cemuApplyState.error)}</span>
          </div>
        )}

        {applyResult && cemuApplyState?.status === 'success' && (
          <div className="wiz-alert wiz-alert--success">
            <span className="material-symbols-outlined">check_circle</span>
            <span>Live Cemu controller profile was applied. The rollback backup is retained.</span>
          </div>
        )}

        {applyResult && (
          <>
            <div className="wiz-cemu-readonly-grid">
              <div>
                <label>Route status</label>
                <span>{safeDisplayText(applyResult.route_status)}</span>
              </div>
              <div>
                <label>Service status</label>
                <span>{safeDisplayText(applyResult.service_status)}</span>
              </div>
              <div>
                <label>Recomputed plan hash</label>
                <code>{shortText(applyResultApplyPlanHash(applyResult))}</code>
              </div>
              <div>
                <label>Backup reference</label>
                <span>{relativeText(applyBackupMetadataPath)}</span>
              </div>
              <div>
                <label>Target profile</label>
                <span>{relativeText(applyTargetPath)}</span>
              </div>
              <div>
                <label>Audit log</label>
                <span>{relativeText(applyResult.audit_log_ref)}</span>
              </div>
            </div>

            <WarningList title="Apply warnings" warnings={applyWarnings(applyResult)} />
          </>
        )}
      </div>

      <div className={`wiz-cemu-restore-danger ${restoreLaneStatus === 'locked' ? 'wiz-cemu-restore-danger--locked' : ''}`} aria-label="Restore controller profile">
        <div className="wiz-cemu-restore-danger__header">
          <div>
            <h4>Restore controller profile</h4>
            <p>
              Restores the live Cemu controller profile from the selected backend-eligible rollback backup. A pre-restore backup is retained before the live profile is replaced.
            </p>
          </div>
          <span className={`wiz-cemu-restore-danger__state wiz-cemu-restore-danger__state--${restoreLaneStatus.replaceAll(' ', '-')}`}>
            {restoreLaneStatus}
          </span>
        </div>

        {restoreBlockReason && (
          <div className="wiz-cemu-readonly-empty">{restoreBlockReason}</div>
        )}

        {selectedBackupPath && (
          <div className="wiz-cemu-readonly-info">
            <strong>Selected restore backup</strong>
            <span>{relativeText(selectedBackupPath)}</span>
          </div>
        )}

        <label className="wiz-cemu-restore-arm">
          <input
            type="checkbox"
            checked={Boolean(cemuRestoreArmed)}
            disabled={!canArmRestore}
            onChange={(event) => onRestoreArmChange?.(event.target.checked)}
          />
          <span>
            I have selected the rollback backup to restore, Cemu is closed, and the pre-restore backup should be retained.
          </span>
        </label>

        {showRestoreActionButton ? (
          <button
            type="button"
            className="wiz-btn wiz-btn--danger"
            onClick={onRequestRestore}
            disabled={!canRequestRestore}
          >
            <span className="material-symbols-outlined">restore</span>
            {cemuRestoreLoading ? 'Restoring controller profile...' : 'Restore controller profile'}
          </button>
        ) : (
          <div className="wiz-cemu-action-standby" role="status">
            <span className="material-symbols-outlined">lock</span>
            <span>{restoreActionStandbyText}</span>
          </div>
        )}

        {cemuRestoreState?.error && (
          <div className={`wiz-alert ${cemuRestoreState?.status === 'warning' ? 'wiz-alert--warning' : 'wiz-alert--error'}`}>
            <span className="material-symbols-outlined">
              {cemuRestoreState?.status === 'warning' ? 'warning' : 'error'}
            </span>
            <span>{safeDisplayText(cemuRestoreState.error)}</span>
          </div>
        )}

        {restoreResult && cemuRestoreState?.status === 'success' && (
          <div className="wiz-alert wiz-alert--success">
            <span className="material-symbols-outlined">check_circle</span>
            <span>Live Cemu controller profile was restored from the selected backup. A pre-restore backup was created and retained.</span>
          </div>
        )}

        {restoreResult && (
          <>
            <div className="wiz-cemu-readonly-grid">
              <div>
                <label>Route status</label>
                <span>{safeDisplayText(restoreResult.route_status)}</span>
              </div>
              <div>
                <label>Service status</label>
                <span>{safeDisplayText(restoreResult.service_status)}</span>
              </div>
              <div>
                <label>Backup reference</label>
                <span>{relativeText(restoreBackupMetadataPath)}</span>
              </div>
              <div>
                <label>Backup file</label>
                <span>{relativeText(restoreBackupFilePath)}</span>
              </div>
              <div>
                <label>Restored profile</label>
                <span>{relativeText(restoreTargetPath)}</span>
              </div>
              <div>
                <label>Pre-restore backup</label>
                <span>{relativeText(restorePreRestoreBackupPath)}</span>
              </div>
              <div>
                <label>Pre-restore metadata</label>
                <span>{relativeText(restorePreRestoreMetadataPath)}</span>
              </div>
              <div>
                <label>Audit log</label>
                <span>{relativeText(restoreResult.audit_log_ref)}</span>
              </div>
            </div>

            <WarningList title="Restore warnings" warnings={restoreWarnings(restoreResult)} />
          </>
        )}
      </div>

      <div className="wiz-cemu-readonly-backups">
        <div className="wiz-cemu-readonly-backups__summary">
          <div>
            <label>Backup folder</label>
            <span>{relativeText(backupsResult?.backup_root_relative)}</span>
          </div>
          <div>
            <label>Backups found</label>
            <span>{backupsResult?.total_found ?? 0}</span>
          </div>
          <div>
            <label>Backups shown</label>
            <span>{backupsResult?.returned_count ?? 0}</span>
          </div>
          <div>
            <label>Backup list refreshed</label>
            <span>{formatTime(cemuBackupsState?.lastRefreshedAt)}</span>
          </div>
        </div>

        {backupsResult?.next_recommended_action && (
          <div className="wiz-cemu-readonly-info">
            <strong>Next safe step</strong>
            <span>{safeCemuNextAction(backupsResult.next_recommended_action, 'Review existing Cemu backup inventory read-only.')}</span>
          </div>
        )}

        <WarningList title="Backup list warnings" warnings={backupWarnings(backupsResult)} />
        <BackupTable
          backups={backups}
          selectedBackupMetadataRelativePath={selectedBackupMetadataRelativePath}
          onSelectBackup={onSelectBackup}
        />
      </div>
    </section>
  );
}
