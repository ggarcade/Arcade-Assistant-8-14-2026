import React, { useMemo, useState } from 'react'

const DEFAULT_BINDINGS_TEXT = JSON.stringify(
    {
        GCPad1: {
            'Buttons/A': '`Button A`',
        },
    },
    null,
    2,
)

const DOLPHIN_APPLY_CONFIRMATION = 'APPLY DOLPHIN GCPADNEW'
const DOLPHIN_RESTORE_CONFIRMATION = 'RESTORE DOLPHIN GCPADNEW'
const STALE_PREVIEW_MESSAGE =
    'The config or desired bindings changed after preview. No write happened. Refresh preview before applying.'
const PARTIAL_WRITE_WARNING =
    'Live write completed, but final status was not successful. Keep the rollback reference.'
const PARTIAL_RESTORE_WARNING =
    'Live restore write completed, but final status was not successful. Keep rollback references.'

const containsAbsolutePathText = (value) => {
    if (typeof value !== 'string') return false
    return /(?:[A-Za-z]:[\\/]|\\\\|^\/(?!api\/))/m.test(value)
}

const relativeText = (value, fallback = 'not reported') => {
    if (typeof value !== 'string' || !value.trim()) return fallback
    if (containsAbsolutePathText(value)) return 'hidden by safety UI'
    return value
}

const safeDisplayText = (value, fallback = 'not reported') => {
    if (typeof value !== 'string' || !value.trim()) return fallback
    if (containsAbsolutePathText(value)) return 'hidden because it contained an absolute path'
    return value
}

const isPlainObject = (value) =>
    Boolean(value) && typeof value === 'object' && !Array.isArray(value)

const validateDesiredBindings = (value) => {
    if (!isPlainObject(value)) {
        return 'desired_bindings_by_section must be a JSON object.'
    }

    for (const [sectionName, sectionBindings] of Object.entries(value)) {
        if (!sectionName || typeof sectionName !== 'string') {
            return 'Every desired binding section must have a string name.'
        }
        if (!isPlainObject(sectionBindings)) {
            return `Section ${sectionName} must map Dolphin keys to values.`
        }
    }

    return null
}

const getPreviewEnvelope = (routeResult) =>
    routeResult?.preview && typeof routeResult.preview === 'object'
        ? routeResult.preview
        : null

const getTargetPath = (routeResult) => {
    const preview = getPreviewEnvelope(routeResult)
    return (
        preview?.chosen_path ||
        preview?.chosen_relative_path ||
        preview?.source_file?.path ||
        preview?.source_file?.relative_path ||
        null
    )
}

const getDiffText = (routeResult) => {
    const preview = getPreviewEnvelope(routeResult)
    return preview?.diff?.text || ''
}

const getDiffSummary = (routeResult) => {
    const preview = getPreviewEnvelope(routeResult)
    return preview?.diff?.summary || {}
}

const getPreviewStatus = (routeResult) =>
    routeResult?.service_status || routeResult?.preview?.status || null

const getWarnings = (routeResult) => {
    const preview = getPreviewEnvelope(routeResult)
    return [
        ...(Array.isArray(routeResult?.warnings) ? routeResult.warnings : []),
        ...(Array.isArray(preview?.warnings) ? preview.warnings : []),
    ]
}

const getApplyEnvelope = (applyRouteResult) =>
    applyRouteResult?.apply && typeof applyRouteResult.apply === 'object'
        ? applyRouteResult.apply
        : null

const getApplyStatus = (applyRouteResult) =>
    applyRouteResult?.service_status ||
    getApplyEnvelope(applyRouteResult)?.status ||
    applyRouteResult?.route_status ||
    null

const getRollbackReference = (applyRouteResult) =>
    applyRouteResult?.rollback_reference ||
    getApplyEnvelope(applyRouteResult)?.rollback ||
    null

const getApplyWarnings = (applyRouteResult) => {
    const applyEnvelope = getApplyEnvelope(applyRouteResult)
    return [
        ...(Array.isArray(applyRouteResult?.warnings) ? applyRouteResult.warnings : []),
        ...(Array.isArray(applyEnvelope?.warnings) ? applyEnvelope.warnings : []),
    ]
}

const getApplyValidationFailures = (applyRouteResult) => {
    const applyEnvelope = getApplyEnvelope(applyRouteResult)
    return Array.isArray(applyEnvelope?.validation?.failures)
        ? applyEnvelope.validation.failures
        : []
}

const getBackupPath = (applyRouteResult) => {
    const applyEnvelope = getApplyEnvelope(applyRouteResult)
    const rollback = getRollbackReference(applyRouteResult)
    return applyEnvelope?.backup_path || rollback?.backup_path || null
}

const getBackupMetadataPath = (applyRouteResult) => {
    const applyEnvelope = getApplyEnvelope(applyRouteResult)
    const rollback = getRollbackReference(applyRouteResult)
    return applyEnvelope?.backup_metadata_path || rollback?.backup_metadata_path || null
}

const getApplyTargetPath = (applyRouteResult) => {
    const applyEnvelope = getApplyEnvelope(applyRouteResult)
    const rollback = getRollbackReference(applyRouteResult)
    return applyEnvelope?.chosen_path || rollback?.target_path || null
}

const getRestoreReferenceFromApply = (applyRouteResult, storedRollbackReference = null) => {
    const applyEnvelope = getApplyEnvelope(applyRouteResult)
    const topLevelRollback = applyRouteResult?.rollback_reference || null
    const envelopeRollback = applyEnvelope?.rollback || null
    const preferredRollback = storedRollbackReference || topLevelRollback || envelopeRollback || null

    return {
        targetPath:
            preferredRollback?.target_path ||
            topLevelRollback?.target_path ||
            envelopeRollback?.target_path ||
            applyEnvelope?.chosen_path ||
            applyEnvelope?.target_path ||
            null,
        backupPath:
            preferredRollback?.backup_path ||
            topLevelRollback?.backup_path ||
            envelopeRollback?.backup_path ||
            applyEnvelope?.backup_path ||
            null,
        backupMetadataPath:
            preferredRollback?.backup_metadata_path ||
            topLevelRollback?.backup_metadata_path ||
            envelopeRollback?.backup_metadata_path ||
            applyEnvelope?.backup_metadata_path ||
            null,
    }
}

const getRestoreEnvelope = (restoreRouteResult) =>
    restoreRouteResult?.restore && typeof restoreRouteResult.restore === 'object'
        ? restoreRouteResult.restore
        : null

const getRestoreStatus = (restoreRouteResult) =>
    restoreRouteResult?.service_status ||
    getRestoreEnvelope(restoreRouteResult)?.status ||
    restoreRouteResult?.route_status ||
    null

const getRestoreRollbackReference = (restoreRouteResult) =>
    restoreRouteResult?.rollback_reference ||
    getRestoreEnvelope(restoreRouteResult)?.rollback ||
    null

const getRestoreWarnings = (restoreRouteResult) => {
    const restoreEnvelope = getRestoreEnvelope(restoreRouteResult)
    return [
        ...(Array.isArray(restoreRouteResult?.warnings) ? restoreRouteResult.warnings : []),
        ...(Array.isArray(restoreEnvelope?.warnings) ? restoreEnvelope.warnings : []),
    ]
}

const getRestoreValidationFailures = (restoreRouteResult) => {
    const restoreEnvelope = getRestoreEnvelope(restoreRouteResult)
    return Array.isArray(restoreEnvelope?.validation?.failures)
        ? restoreEnvelope.validation.failures
        : []
}

const getRestoreTargetPath = (restoreRouteResult) => {
    const restoreEnvelope = getRestoreEnvelope(restoreRouteResult)
    const rollback = getRestoreRollbackReference(restoreRouteResult)
    return restoreEnvelope?.target_path || rollback?.target_path || null
}

const getRestoredHash = (restoreRouteResult) => {
    const restoreEnvelope = getRestoreEnvelope(restoreRouteResult)
    return restoreEnvelope?.restored_hash || restoreRouteResult?.restored_hash || null
}

const getPreRestoreBackupPath = (restoreRouteResult) => {
    const restoreEnvelope = getRestoreEnvelope(restoreRouteResult)
    const rollback = getRestoreRollbackReference(restoreRouteResult)
    return (
        restoreRouteResult?.pre_restore_backup_path ||
        restoreEnvelope?.pre_restore_backup_path ||
        rollback?.backup_path ||
        null
    )
}

const getPreRestoreBackupMetadataPath = (restoreRouteResult) => {
    const restoreEnvelope = getRestoreEnvelope(restoreRouteResult)
    const rollback = getRestoreRollbackReference(restoreRouteResult)
    return (
        restoreRouteResult?.pre_restore_backup_metadata_path ||
        restoreEnvelope?.pre_restore_backup_metadata_path ||
        rollback?.backup_metadata_path ||
        null
    )
}

const getMismatchDetails = (applyRouteResult) =>
    applyRouteResult?.fingerprint_diagnostic ||
    applyRouteResult?.fingerprint ||
    applyRouteResult?.detail ||
    applyRouteResult ||
    null

function HashRow({ label, value }) {
    return (
        <div className="wiz-dolphin-hash-row">
            <span>{label}</span>
            <code>{value || 'not available'}</code>
        </div>
    )
}

export default function DolphinGcpadNewLane({
    diagnosticModeActive = false,
    previewState,
    previewLoading = false,
    applyState,
    applyLoading = false,
    restoreState,
    restoreLoading = false,
    onPreview,
    onApply,
    onRestore,
}) {
    const [desiredText, setDesiredText] = useState(DEFAULT_BINDINGS_TEXT)
    const [localError, setLocalError] = useState(null)
    const [applyConfirmationText, setApplyConfirmationText] = useState('')
    const [restoreConfirmationText, setRestoreConfirmationText] = useState('')

    const routeResult = previewState?.result || null
    const targetPath = getTargetPath(routeResult)
    const diffText = getDiffText(routeResult)
    const diffSummary = getDiffSummary(routeResult)
    const previewStatus = getPreviewStatus(routeResult)
    const warnings = useMemo(() => getWarnings(routeResult), [routeResult])
    const safety = routeResult?.safety || null
    const applyResult = applyState?.result || null
    const applyStatus = getApplyStatus(applyResult) || applyState?.status || null
    const applyWarnings = useMemo(() => getApplyWarnings(applyResult), [applyResult])
    const validationFailures = useMemo(() => getApplyValidationFailures(applyResult), [applyResult])
    const rollbackReference = applyState?.rollbackReference || getRollbackReference(applyResult)
    const backupPath = getBackupPath(applyResult)
    const backupMetadataPath = getBackupMetadataPath(applyResult)
    const applyTargetPath = getApplyTargetPath(applyResult)
    // Restore echoes backend-returned references to preserve the route contract; display paths stay redacted below.
    const restoreReference = getRestoreReferenceFromApply(applyResult, rollbackReference)
    const restoreResult = restoreState?.result || null
    const restoreStatus = getRestoreStatus(restoreResult) || restoreState?.status || null
    const restoreWarnings = useMemo(() => getRestoreWarnings(restoreResult), [restoreResult])
    const restoreValidationFailures = useMemo(() => getRestoreValidationFailures(restoreResult), [restoreResult])
    const restoreRollbackReference = restoreState?.rollbackReference || getRestoreRollbackReference(restoreResult)
    const restoreTargetPath = getRestoreTargetPath(restoreResult)
    const restoredHash = getRestoredHash(restoreResult)
    const preRestoreBackupPath = restoreState?.preRestoreBackupPath || getPreRestoreBackupPath(restoreResult)
    const preRestoreBackupMetadataPath =
        restoreState?.preRestoreBackupMetadataPath || getPreRestoreBackupMetadataPath(restoreResult)
    const restoreSafety = restoreResult?.safety || getRestoreEnvelope(restoreResult)?.safety || null
    const previewSucceeded = previewState?.status === 'previewed' && Boolean(routeResult)
    const noChanges = previewSucceeded && previewStatus === 'no_changes'
    const hasApplyFingerprints = Boolean(
        routeResult?.preview_hash &&
        routeResult?.target_hash &&
        routeResult?.proposed_hash &&
        routeResult?.diff_hash,
    )
    const editorChangedAfterPreview = Boolean(
        previewState?.desiredBindingsText &&
        desiredText !== previewState.desiredBindingsText,
    )
    const confirmationMatches = applyConfirmationText.trim() === DOLPHIN_APPLY_CONFIRMATION
    const canApply = Boolean(
        !diagnosticModeActive &&
        previewSucceeded &&
        previewStatus === 'proposed' &&
        hasApplyFingerprints &&
        !editorChangedAfterPreview &&
        confirmationMatches &&
        !previewLoading &&
        !applyLoading,
    )
    const partialWrite = Boolean(applyState?.writeCompleted && applyStatus !== 'applied')
    const stalePreview = applyState?.status === 'stale_preview'
    const applyWriteCompleted = Boolean(
        applyState?.writeCompleted ||
        applyResult?.write_completed ||
        getApplyEnvelope(applyResult)?.write_completed,
    )
    const restoreReferenceReady = Boolean(
        (applyStatus === 'applied' || applyWriteCompleted) &&
        restoreReference.targetPath &&
        restoreReference.backupPath &&
        restoreReference.backupMetadataPath,
    )
    const restoreConfirmationMatches = restoreConfirmationText.trim() === DOLPHIN_RESTORE_CONFIRMATION
    const restorePartialWrite = Boolean(restoreState?.writeCompleted && restoreStatus !== 'restored')
    const canRestore = Boolean(
        !diagnosticModeActive &&
        restoreReferenceReady &&
        restoreConfirmationMatches &&
        !restoreLoading,
    )

    const applyBlockReason = (() => {
        if (diagnosticModeActive) return 'Switch to regular chat before applying Dolphin GCPadNew.ini.'
        if (!previewSucceeded) return 'Preview Dolphin GCPadNew.ini before applying.'
        if (noChanges) return 'No Dolphin changes to apply'
        if (previewStatus !== 'proposed') return 'Apply requires a proposed Dolphin diff.'
        if (!hasApplyFingerprints) return 'Apply requires preview_hash, target_hash, proposed_hash, and diff_hash.'
        if (editorChangedAfterPreview) return 'Refresh preview before applying.'
        if (!confirmationMatches) return `Type ${DOLPHIN_APPLY_CONFIRMATION} to apply the latest previewed diff.`
        return ''
    })()

    const restoreBlockReason = (() => {
        if (!restoreReferenceReady) return 'Restore remains hidden until Apply returns explicit rollback references.'
        if (diagnosticModeActive) return 'Switch to regular chat before restoring Dolphin GCPadNew.ini.'
        if (!restoreConfirmationMatches) return `Type ${DOLPHIN_RESTORE_CONFIRMATION} to restore the latest backend-provided backup reference.`
        return ''
    })()

    const handlePreviewClick = () => {
        setLocalError(null)

        if (diagnosticModeActive) {
            setLocalError('Switch to regular chat before previewing Dolphin GCPadNew.ini.')
            return
        }

        let parsed
        try {
            parsed = JSON.parse(desiredText)
        } catch (err) {
            setLocalError(`Desired bindings JSON is invalid: ${err.message}`)
            return
        }

        const validationError = validateDesiredBindings(parsed)
        if (validationError) {
            setLocalError(validationError)
            return
        }

        onPreview?.(parsed, desiredText)
    }

    const handleApplyClick = () => {
        setLocalError(null)
        if (!canApply) {
            setLocalError(applyBlockReason || 'Apply is not available for this preview.')
            return
        }
        onApply?.()
    }

    const handleRestoreClick = () => {
        setLocalError(null)
        if (!canRestore) {
            setLocalError(restoreBlockReason || 'Restore is not available for this apply result.')
            return
        }
        onRestore?.(restoreReference)
    }

    return (
        <section className="wiz-dolphin-lane" aria-label="Dolphin GCPadNew.ini Live Lane">
            <div className="wiz-dolphin-lane__header">
                <div>
                    <h3>Dolphin GCPadNew.ini Live Lane</h3>
                    <p>Dolphin uses the same guarded Preview - Apply - Backup - Restore contract as the first-screen batch workflow.</p>
                </div>
                <span className="wiz-domain-pill wiz-domain-pill--live">Dolphin live lane</span>
            </div>

            <div className="wiz-alert wiz-alert--info">
                <span className="material-symbols-outlined">visibility</span>
                <span>Preview is read-only. It reads the chosen eligible Dolphin User/Config/GCPadNew.ini and computes a proposed diff.</span>
            </div>
            <div className="wiz-alert wiz-alert--neutral">
                <span className="material-symbols-outlined">verified_user</span>
                <span>Filesystem safety is enforced by the backend Dolphin services, not by this screen.</span>
            </div>
            <div className="wiz-alert wiz-alert--warning">
                <span className="material-symbols-outlined">lock</span>
                <span>Apply and Restore are Dolphin-specific and operator-gated. Restore stays hidden until Apply returns explicit rollback references.</span>
            </div>
            <div className="wiz-alert wiz-alert--neutral">
                <span className="material-symbols-outlined">policy</span>
                <span>Backend recomputes preview before writing, creates a backup, writes only Dolphin GCPadNew.ini, validates, and logs.</span>
            </div>

            <label className="wiz-dolphin-editor">
                <span>desired_bindings_by_section JSON</span>
                <textarea
                    value={desiredText}
                    onChange={(event) => setDesiredText(event.target.value)}
                    rows={8}
                    spellCheck={false}
                    aria-label="Dolphin desired bindings JSON"
                />
            </label>

            <div className="wiz-dolphin-lane__actions">
                <button
                    type="button"
                    className="wiz-btn wiz-btn--primary"
                    onClick={handlePreviewClick}
                    disabled={previewLoading}
                >
                    <span className="material-symbols-outlined">preview</span>
                    {previewLoading ? 'Previewing...' : 'Preview Dolphin Diff'}
                </button>
                <span className={diagnosticModeActive ? 'wiz-dolphin-mode wiz-dolphin-mode--on' : 'wiz-dolphin-mode'}>
                    {diagnosticModeActive ? 'WIZ Diagnostic Mode brainstorming only' : 'Regular chat action surface'}
                </span>
            </div>

            {(localError || previewState?.error) && (
                <div className="wiz-alert wiz-alert--error">
                    <span className="material-symbols-outlined">error</span>
                    <span>{safeDisplayText(localError || previewState.error)}</span>
                </div>
            )}

            {routeResult && (
                <div className="wiz-dolphin-result">
                    <div className="wiz-dolphin-result__summary">
                        <div>
                            <label>Service status</label>
                            <span>{safeDisplayText(routeResult.service_status || routeResult.preview?.status, 'unknown')}</span>
                        </div>
                        <div>
                            <label>Correlation ID</label>
                            <span>{routeResult.correlation_id || previewState?.correlationId || 'not available'}</span>
                        </div>
                        <div>
                            <label>Target</label>
                            <span>{relativeText(targetPath, 'No eligible target reported')}</span>
                        </div>
                        <div>
                            <label>Diff lines</label>
                            <span>+{diffSummary.added_lines || 0} / -{diffSummary.removed_lines || 0}</span>
                        </div>
                    </div>

                    <div className="wiz-dolphin-hashes">
                        <HashRow label="preview_hash" value={routeResult.preview_hash} />
                        <HashRow label="target_hash" value={routeResult.target_hash} />
                        <HashRow label="proposed_hash" value={routeResult.proposed_hash} />
                        <HashRow label="diff_hash" value={routeResult.diff_hash} />
                    </div>

                    {warnings.length > 0 && (
                        <div className="wiz-dolphin-warnings">
                            <strong>Warnings</strong>
                            <ul>
                                {warnings.map((warning, index) => (
                                    <li key={`${warning.reason || warning.message || index}`}>
                                        {safeDisplayText(warning.reason || warning.message || String(warning))}
                                    </li>
                                ))}
                            </ul>
                        </div>
                    )}

                    {safety && (
                        <div className="wiz-dolphin-safety">
                            <strong>Backend safety</strong>
                            <span>read_only: {String(safety.route_read_only ?? safety.read_only ?? true)}</span>
                            <span>writes_live_config: {String(safety.writes_live_config ?? false)}</span>
                            <span>expands_live_write_domain_ids: {String(safety.expands_live_write_domain_ids ?? false)}</span>
                        </div>
                    )}

                    <div className="wiz-dolphin-diff">
                        <div className="wiz-dolphin-diff__header">
                            <span className="material-symbols-outlined">difference</span>
                            <strong>Read-only unified diff</strong>
                        </div>
                        <pre aria-label="Read-only Dolphin unified diff">
                            {safeDisplayText(diffText, '(no Dolphin diff text returned)')}
                        </pre>
                    </div>
                </div>
            )}

            <div className="wiz-dolphin-apply" aria-label="Dolphin GCPadNew.ini Apply">
                <div className="wiz-dolphin-apply__header">
                    <div>
                        <h4>Apply latest Dolphin preview</h4>
                        <p>Apply sends the exact fingerprints from the latest successful preview. It is disabled if the editor changes after preview.</p>
                    </div>
                    <span className="wiz-domain-pill wiz-domain-pill--live">Operator gated</span>
                </div>

                <label className="wiz-dolphin-confirmation">
                    <span>Type APPLY DOLPHIN GCPADNEW to apply the latest previewed diff.</span>
                    <input
                        value={applyConfirmationText}
                        onChange={(event) => setApplyConfirmationText(event.target.value)}
                        placeholder={DOLPHIN_APPLY_CONFIRMATION}
                        aria-label="Dolphin apply confirmation"
                    />
                </label>

                {applyBlockReason && (
                    <div className={noChanges ? 'wiz-alert wiz-alert--neutral' : 'wiz-alert wiz-alert--warning'}>
                        <span className="material-symbols-outlined">{noChanges ? 'remove_done' : 'info'}</span>
                        <span>{safeDisplayText(applyBlockReason)}</span>
                    </div>
                )}

                <div className="wiz-dolphin-lane__actions">
                    <button
                        type="button"
                        className="wiz-btn wiz-btn--danger"
                        onClick={handleApplyClick}
                        disabled={!canApply}
                    >
                        <span className="material-symbols-outlined">published_with_changes</span>
                        {applyLoading ? 'Applying...' : 'Apply Dolphin Preview'}
                    </button>
                </div>

                {(applyState?.error || stalePreview) && (
                    <div className="wiz-alert wiz-alert--error">
                        <span className="material-symbols-outlined">error</span>
                        <span>{safeDisplayText(stalePreview ? STALE_PREVIEW_MESSAGE : applyState.error)}</span>
                    </div>
                )}

                {stalePreview && applyResult && typeof getMismatchDetails(applyResult) === 'object' && (
                    <div className="wiz-dolphin-mismatch">
                        <strong>Fingerprint mismatch</strong>
                        {Array.isArray(getMismatchDetails(applyResult).mismatches) && (
                            <span>Mismatches: {safeDisplayText(getMismatchDetails(applyResult).mismatches.join(', '))}</span>
                        )}
                        {getMismatchDetails(applyResult).supplied && (
                            <code>supplied: {safeDisplayText(JSON.stringify(getMismatchDetails(applyResult).supplied))}</code>
                        )}
                        {getMismatchDetails(applyResult).computed && (
                            <code>computed: {safeDisplayText(JSON.stringify(getMismatchDetails(applyResult).computed))}</code>
                        )}
                    </div>
                )}

                {partialWrite && (
                    <div className="wiz-alert wiz-alert--error">
                        <span className="material-symbols-outlined">warning</span>
                        <span>{PARTIAL_WRITE_WARNING}</span>
                    </div>
                )}

                {applyResult && !stalePreview && (
                    <div className={applyStatus === 'applied' ? 'wiz-dolphin-apply-result wiz-dolphin-apply-result--success' : 'wiz-dolphin-apply-result'}>
                        <div className="wiz-dolphin-result__summary">
                            <div>
                                <label>Apply status</label>
                                <span>{safeDisplayText(applyStatus, 'unknown')}</span>
                            </div>
                            <div>
                                <label>Write completed</label>
                                <span>{String(Boolean(applyState?.writeCompleted))}</span>
                            </div>
                            <div>
                                <label>Target</label>
                                <span>{relativeText(applyTargetPath)}</span>
                            </div>
                            <div>
                                <label>Correlation ID</label>
                                <span>{applyResult.correlation_id || applyState?.correlationId || 'not available'}</span>
                            </div>
                        </div>

                        {(backupPath || backupMetadataPath || rollbackReference) && (
                            <div className="wiz-dolphin-rollback">
                                <strong>rollback_reference</strong>
                                <span>backup_path: {relativeText(backupPath || rollbackReference?.backup_path)}</span>
                                <span>backup_metadata_path: {relativeText(backupMetadataPath || rollbackReference?.backup_metadata_path)}</span>
                                <span>target_path: {relativeText(rollbackReference?.target_path || applyTargetPath)}</span>
                                {rollbackReference?.instruction && <span>{safeDisplayText(rollbackReference.instruction)}</span>}
                            </div>
                        )}

                        {validationFailures.length > 0 && (
                            <div className="wiz-dolphin-warnings">
                                <strong>Validation failures</strong>
                                <ul>
                                    {validationFailures.map((failure, index) => (
                                        <li key={`${failure}-${index}`}>{safeDisplayText(String(failure))}</li>
                                    ))}
                                </ul>
                            </div>
                        )}

                        {applyWarnings.length > 0 && (
                            <div className="wiz-dolphin-warnings">
                                <strong>Apply warnings</strong>
                                <ul>
                                    {applyWarnings.map((warning, index) => (
                                        <li key={`${warning.reason || warning.message || index}`}>
                                            {safeDisplayText(warning.reason || warning.message || String(warning))}
                                        </li>
                                    ))}
                                </ul>
                            </div>
                        )}
                    </div>
                )}
            </div>

            {!restoreReferenceReady && (
                <div className="wiz-dolphin-future">
                    Restore remains hidden until Apply returns explicit rollback references.
                </div>
            )}

            {restoreReferenceReady && (
                <div className="wiz-dolphin-restore" aria-label="Dolphin GCPadNew.ini Restore">
                    <div className="wiz-dolphin-restore__header">
                        <div>
                            <h4>Restore from latest Apply backup</h4>
                            <p>Restore uses the exact backend-provided backup and metadata references. The UI does not choose or edit backups.</p>
                        </div>
                        <span className="wiz-domain-pill wiz-domain-pill--live">Dolphin restore</span>
                    </div>

                    <div className="wiz-alert wiz-alert--neutral">
                        <span className="material-symbols-outlined">settings_backup_restore</span>
                        <span>Backend E3B creates a pre-restore backup first, then restores and validates Dolphin GCPadNew.ini.</span>
                    </div>

                    <div className="wiz-dolphin-restore-reference">
                        <strong>backend_returned_restore_reference</strong>
                        <span>target_path: {relativeText(restoreReference.targetPath)}</span>
                        <span>backup_path: {relativeText(restoreReference.backupPath)}</span>
                        <span>backup_metadata_path: {relativeText(restoreReference.backupMetadataPath)}</span>
                    </div>

                    <label className="wiz-dolphin-confirmation wiz-dolphin-confirmation--restore">
                        <span>Type RESTORE DOLPHIN GCPADNEW to restore the latest backend-provided backup reference.</span>
                        <input
                            value={restoreConfirmationText}
                            onChange={(event) => setRestoreConfirmationText(event.target.value)}
                            placeholder={DOLPHIN_RESTORE_CONFIRMATION}
                            aria-label="Dolphin restore confirmation"
                        />
                    </label>

                    {restoreBlockReason && (
                        <div className="wiz-alert wiz-alert--warning">
                            <span className="material-symbols-outlined">info</span>
                            <span>{safeDisplayText(restoreBlockReason)}</span>
                        </div>
                    )}

                    <div className="wiz-dolphin-lane__actions">
                        <button
                            type="button"
                            className="wiz-btn wiz-btn--danger"
                            onClick={handleRestoreClick}
                            disabled={!canRestore}
                        >
                            <span className="material-symbols-outlined">settings_backup_restore</span>
                            {restoreLoading ? 'Restoring...' : 'Restore Dolphin Backup'}
                        </button>
                    </div>

                    {restoreState?.error && (
                        <div className="wiz-alert wiz-alert--error">
                            <span className="material-symbols-outlined">error</span>
                            <span>{safeDisplayText(restoreState.error)}</span>
                        </div>
                    )}

                    {restorePartialWrite && (
                        <div className="wiz-alert wiz-alert--error">
                            <span className="material-symbols-outlined">warning</span>
                            <span>{PARTIAL_RESTORE_WARNING}</span>
                        </div>
                    )}

                    {restoreResult && (
                        <div className={restoreStatus === 'restored' ? 'wiz-dolphin-restore-result wiz-dolphin-restore-result--success' : 'wiz-dolphin-restore-result'}>
                            <div className="wiz-dolphin-result__summary">
                                <div>
                                    <label>Restore status</label>
                                    <span>{safeDisplayText(restoreStatus, 'unknown')}</span>
                                </div>
                                <div>
                                    <label>Write completed</label>
                                    <span>{String(Boolean(restoreState?.writeCompleted))}</span>
                                </div>
                                <div>
                                    <label>Target</label>
                                    <span>{relativeText(restoreTargetPath || restoreReference.targetPath)}</span>
                                </div>
                                <div>
                                    <label>Restored hash</label>
                                    <span>{restoredHash || 'not reported'}</span>
                                </div>
                                <div>
                                    <label>Correlation ID</label>
                                    <span>{restoreResult.correlation_id || restoreState?.correlationId || 'not available'}</span>
                                </div>
                            </div>

                            {(preRestoreBackupPath || preRestoreBackupMetadataPath || restoreRollbackReference) && (
                                <div className="wiz-dolphin-rollback">
                                    <strong>pre_restore_rollback_reference</strong>
                                    <span>pre_restore_backup_path: {relativeText(preRestoreBackupPath || restoreRollbackReference?.backup_path)}</span>
                                    <span>pre_restore_backup_metadata_path: {relativeText(preRestoreBackupMetadataPath || restoreRollbackReference?.backup_metadata_path)}</span>
                                    <span>target_path: {relativeText(restoreRollbackReference?.target_path || restoreTargetPath || restoreReference.targetPath)}</span>
                                    {restoreRollbackReference?.instruction && <span>{safeDisplayText(restoreRollbackReference.instruction)}</span>}
                                </div>
                            )}

                            {restoreValidationFailures.length > 0 && (
                                <div className="wiz-dolphin-warnings">
                                    <strong>Restore validation failures</strong>
                                    <ul>
                                        {restoreValidationFailures.map((failure, index) => (
                                            <li key={`${failure}-${index}`}>{safeDisplayText(String(failure))}</li>
                                        ))}
                                    </ul>
                                </div>
                            )}

                            {restoreWarnings.length > 0 && (
                                <div className="wiz-dolphin-warnings">
                                    <strong>Restore warnings</strong>
                                    <ul>
                                        {restoreWarnings.map((warning, index) => (
                                            <li key={`${warning.reason || warning.message || index}`}>
                                                {safeDisplayText(warning.reason || warning.message || String(warning))}
                                            </li>
                                        ))}
                                    </ul>
                                </div>
                            )}

                            {restoreSafety && (
                                <div className="wiz-dolphin-safety">
                                    <strong>Restore safety</strong>
                                    <span>writes_live_config: {String(restoreSafety.writes_live_config ?? false)}</span>
                                    <span>reads_only_dolphin_backup_root: {String(restoreSafety.reads_only_dolphin_backup_root ?? true)}</span>
                                    <span>expands_live_write_domain_ids: {String(restoreSafety.expands_live_write_domain_ids ?? false)}</span>
                                </div>
                            )}
                        </div>
                    )}
                </div>
            )}
        </section>
    )
}
