import React from 'react'
import { Fact, relativeText, safeDisplayText } from './previewLaneSafety.jsx'

const PCSX2_TARGET = 'LaunchBox/Emulators/PCSX2/inis/PCSX2.ini'

const statusLabel = (status) => {
    switch (String(status || '').toLowerCase()) {
        case 'previewing':
            return 'Reading preview'
        case 'proposed':
            return 'Changes ready'
        case 'no_changes':
            return 'Already matches'
        case 'invalid':
            return 'Invalid INI'
        case 'blocked_unsanctioned':
            return 'Not sanctioned'
        case 'missing':
            return 'Config missing'
        case 'blocked_process_running':
            return 'PCSX2 is open'
        case 'applied':
            return 'Applied'
        case 'restored':
            return 'Restored'
        case 'validation_failed':
            return 'Validation failed'
        case 'fingerprint_mismatch':
        case 'conflict':
            return 'Refresh required'
        case 'error':
            return 'Error'
        case 'idle':
        default:
            return 'Not loaded'
    }
}

const previewPayload = (routeResult = null) => routeResult?.preview || routeResult || null

const getPreviewHashes = (routeResult = null) => ({
    previewHash: routeResult?.preview_hash || routeResult?.fingerprints?.preview_hash || routeResult?.preview?.fingerprints?.preview_hash || null,
    targetHash: routeResult?.target_hash || routeResult?.fingerprints?.target_hash || routeResult?.preview?.fingerprints?.target_hash || null,
    proposedHash: routeResult?.proposed_hash || routeResult?.fingerprints?.proposed_hash || routeResult?.preview?.fingerprints?.proposed_hash || null,
    diffHash: routeResult?.diff_hash || routeResult?.fingerprints?.diff_hash || routeResult?.preview?.fingerprints?.diff_hash || null,
})

const hasPreviewHashes = (routeResult = null) => {
    const hashes = getPreviewHashes(routeResult)
    return Boolean(hashes.previewHash && hashes.targetHash && hashes.proposedHash && hashes.diffHash)
}

const getApplyBackupReference = (applyRouteResult = null) => {
    const backup = applyRouteResult?.backup || applyRouteResult?.apply?.backup || null
    if (!backup?.backup_path || !backup?.backup_metadata_path) return null
    return {
        targetPath: backup.target_relative_path || applyRouteResult?.target_relative_path || PCSX2_TARGET,
        backupPath: backup.backup_path,
        backupMetadataPath: backup.backup_metadata_path,
    }
}

const getWarnings = (...sources) => (
    sources.flatMap((source) => (Array.isArray(source?.warnings) ? source.warnings : []))
)

export default function PCSX2ControllerConfigLane({
    diagnosticModeActive = false,
    previewState = null,
    previewLoading = false,
    applyState = null,
    applyLoading = false,
    restoreState = null,
    restoreLoading = false,
    onPreview,
    onApply,
    onRestore,
}) {
    const routeResult = previewState?.result || null
    const preview = previewPayload(routeResult)
    const serviceStatus = routeResult?.service_status || preview?.status || previewState?.status || 'idle'
    const processRunning = Boolean(preview?.process?.pcsx2_running)
    const applyRestoreBlocked = Boolean(preview?.apply_restore_blocked || processRunning)
    const targetPath = routeResult?.target_relative_path || preview?.target_relative_path || preview?.path || PCSX2_TARGET
    const proposal = preview?.proposal || {}
    const diff = preview?.diff || {}
    const applyResult = applyState?.result || null
    const restoreResult = restoreState?.result || null
    const backupReference = getApplyBackupReference(applyResult)
    const canPreview = Boolean(!diagnosticModeActive && !previewLoading)
    const canApply = Boolean(
        !diagnosticModeActive
        && hasPreviewHashes(routeResult)
        && !applyRestoreBlocked
        && ['proposed', 'no_changes'].includes(String(serviceStatus).toLowerCase())
        && !applyLoading
    )
    const canRestore = Boolean(
        !diagnosticModeActive
        && backupReference
        && !applyRestoreBlocked
        && !restoreLoading
    )
    const warnings = getWarnings(routeResult, preview, applyResult, restoreResult)
    const applyStatus = applyResult?.service_status || applyResult?.apply?.status || applyState?.status
    const restoreStatus = restoreResult?.service_status || restoreResult?.restore?.status || restoreState?.status
    const backupStatus = applyResult?.backup?.status || applyResult?.apply?.backup?.status || 'not created'
    const validationStatus =
        restoreResult?.validation?.status
        || restoreResult?.restore?.validation?.status
        || applyResult?.validation?.status
        || applyResult?.apply?.validation?.status
        || (preview?.parse ? 'preview parsed' : 'not run')
    const applyRestoreBlockReason = applyRestoreBlocked
        ? safeDisplayText(preview?.apply_restore_block_reason, 'Apply and restore are blocked until preview is valid.')
        : 'None'
    const previewBlockText = diagnosticModeActive
        ? 'Switch to regular chat before previewing PCSX2 Keyboard INI.'
        : null
    const applyBlockText = diagnosticModeActive
        ? 'Switch to regular chat before applying PCSX2 Keyboard INI.'
        : processRunning
            ? 'Close PCSX2 before applying.'
            : !hasPreviewHashes(routeResult)
                ? 'Refresh PCSX2 preview before applying.'
                : applyRestoreBlocked
                    ? safeDisplayText(preview?.apply_restore_block_reason, 'Apply is blocked.')
                    : null
    const restoreBlockText = diagnosticModeActive
        ? 'Switch to regular chat before restoring PCSX2 Keyboard INI.'
        : processRunning
            ? 'Close PCSX2 before restoring.'
            : !backupReference
                ? 'Apply must return a backup before restore is available.'
                : applyRestoreBlocked
                    ? safeDisplayText(preview?.apply_restore_block_reason, 'Restore is blocked.')
                    : null

    return (
        <div className="wiz-domain-detail wiz-pcsx2-lane" aria-label="PCSX2 controller config lane">
            <div className="wiz-domain-detail__header">
                <div>
                    <h3>PCSX2 Keyboard INI</h3>
                    <p>Pad1 only</p>
                </div>
                <span className={`wiz-domain-pill wiz-domain-pill--${processRunning ? 'blocked' : 'live'}`}>
                    {processRunning ? 'PCSX2 open' : 'Dedicated route'}
                </span>
            </div>

            <div className="wiz-section__actions">
                <button
                    type="button"
                    className="wiz-btn wiz-btn--ghost"
                    onClick={() => onPreview?.()}
                    disabled={!canPreview}
                    title={previewBlockText || undefined}
                >
                    <span className="material-symbols-outlined">visibility</span>
                    {previewLoading ? 'Reading PCSX2 preview...' : 'Refresh PCSX2 preview'}
                </button>
                <button
                    type="button"
                    className="wiz-btn wiz-btn--primary"
                    onClick={() => onApply?.()}
                    disabled={!canApply}
                    title={applyBlockText || undefined}
                >
                    <span className="material-symbols-outlined">save</span>
                    {applyLoading ? 'Applying...' : 'Apply Keyboard Map'}
                </button>
                <button
                    type="button"
                    className="wiz-btn wiz-btn--ghost"
                    onClick={() => backupReference && onRestore?.(backupReference)}
                    disabled={!canRestore}
                    title={restoreBlockText || undefined}
                >
                    <span className="material-symbols-outlined">restore</span>
                    {restoreLoading ? 'Restoring...' : 'Restore Backup'}
                </button>
            </div>

            <div className="wiz-domain-detail__grid">
                <Fact label="Preview status" value={statusLabel(serviceStatus)} />
                <Fact label="Target" value={relativeText(targetPath)} />
                <Fact label="Binding authority" value={safeDisplayText(proposal.binding_authority, 'keyboard_ini')} />
                <Fact label="Player scope" value={safeDisplayText(proposal.player_scope, 'Pad1')} />
                <Fact label="Map source" value={safeDisplayText(proposal.map_source, 'current_portable_pcsx2_ini')} />
                <Fact label="PCSX2 process" value={processRunning ? 'Running' : 'Closed'} />
                <Fact label="Apply/restore block" value={applyRestoreBlockReason} />
                <Fact label="Backup status" value={safeDisplayText(backupStatus)} />
                <Fact label="Validation" value={safeDisplayText(validationStatus)} />
                <Fact label="Apply status" value={statusLabel(applyStatus)} />
                <Fact label="Restore status" value={statusLabel(restoreStatus)} />
            </div>

            {previewState?.error && (
                <div className="wiz-alert wiz-alert--warning">
                    {safeDisplayText(previewState.error)}
                </div>
            )}
            {applyState?.error && (
                <div className="wiz-alert wiz-alert--warning">
                    {safeDisplayText(applyState.error)}
                </div>
            )}
            {restoreState?.error && (
                <div className="wiz-alert wiz-alert--warning">
                    {safeDisplayText(restoreState.error)}
                </div>
            )}
            {processRunning && (
                <div className="wiz-alert wiz-alert--warning">
                    {safeDisplayText(preview?.process?.reason, 'Close PCSX2 before apply or restore.')}
                </div>
            )}

            {warnings.length > 0 && (
                <div className="wiz-config-summary" aria-label="PCSX2 warnings">
                    {warnings.map((warning, index) => (
                        <div className="wiz-config-summary__row" key={`pcsx2-warning-${index}`}>
                            <strong>Warning</strong>
                            <span>{safeDisplayText(warning.reason || warning.message || String(warning))}</span>
                        </div>
                    ))}
                </div>
            )}

            {proposal?.pad1_bindings && (
                <div className="wiz-config-summary" aria-label="PCSX2 Pad1 keyboard bindings">
                    {Object.entries(proposal.pad1_bindings).map(([key, value]) => (
                        <div className="wiz-config-summary__row" key={`pcsx2-pad1-${key}`}>
                            <strong>Pad1/{safeDisplayText(key)}</strong>
                            <span>{safeDisplayText(value)}</span>
                        </div>
                    ))}
                </div>
            )}

            {diff?.text && (
                <div className="wiz-preview-diff" aria-label="PCSX2 preview diff">
                    <h4>Preview Diff</h4>
                    <pre>{safeDisplayText(diff.text, 'No diff text returned.')}</pre>
                </div>
            )}

            {backupReference && (
                <div className="wiz-config-summary" aria-label="PCSX2 restore reference">
                    <div className="wiz-config-summary__row">
                        <strong>Backup</strong>
                        <span>{relativeText(backupReference.backupPath)}</span>
                    </div>
                    <div className="wiz-config-summary__row">
                        <strong>Metadata</strong>
                        <span>{relativeText(backupReference.backupMetadataPath)}</span>
                    </div>
                </div>
            )}
        </div>
    )
}
