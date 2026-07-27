/**
 * ExecutionCard.jsx
 * ═══════════════════════════════════════════════════════════════════
 * V1 Safety Gate — renders whenever Diagnosis Mode AI proposes a
 * write action. User must physically click the confirm button.
 *
 * Constitution rule: "The AI NEVER writes autonomously.
 * Every write requires a physical EXECUTE tap."
 *
 * CHUCK-FIXCARD-01: when the proposal carries a validated `explain`
 * payload, the card renders the mom-test tiers — plain-English change
 * lines grouped by player, a fixed "has anything happened yet" line,
 * and outcome-verb buttons. Without `explain` the card renders exactly
 * the legacy EXECUTE/CANCEL chip, so other Gems are unaffected until
 * their prompts adopt the payload.
 *
 * Props:
 *   proposal  — { display, action, payload, explain?, sessionAudience? }
 *   onExecute — async fn(payload) → void
 *   onCancel  — fn() → void
 *   loading   — bool (show spinner during commit)
 */

import React, { useEffect, useState, memo } from 'react';
import {
  PLAYER_LABELS,
  describeWrites,
  execCardLabels,
  normalizeExplain,
  playersInChanges,
} from './chuckProposedFix';
import './ExecutionCard.css';

export const ExecutionCard = memo(function ExecutionCard({
    proposal,
    onExecute,
    onCancel,
    onRetry,
    onRecovery,
    loading = false,
}) {
    const [confirming, setConfirming] = useState(false);
    const [error, setError] = useState(null);

    const explain = normalizeExplain(proposal?.explain);
    const labels = execCardLabels(proposal?.action);
    const isExpert = proposal?.sessionAudience === 'master_prep';
    const preview = proposal?.preview;
    const previewStatus = preview?.status;

    useEffect(() => {
        setConfirming(false);
        setError(null);
    }, [previewStatus]);

    const handleExecute = async () => {
        if (confirming) return;
        if (preview && (previewStatus !== 'ready' || !preview.previewId)) {
            setError('Refresh and review a successful preview before applying.');
            return;
        }
        setConfirming(true);
        setError(null);
        try {
            await onExecute?.(proposal.payload);
        } catch (err) {
            setError(err?.message ?? 'Execution failed. Check logs.');
        } finally {
            setConfirming(false);
        }
    };

    const handleRetry = async () => {
        if (confirming || typeof onRetry !== 'function') return;
        setConfirming(true);
        setError(null);
        try {
            await onRetry();
        } catch (err) {
            setError(err?.message ?? 'Preview refresh failed.');
        } finally {
            setConfirming(false);
        }
    };

    const handleRecovery = async () => {
        if (confirming || typeof onRecovery !== 'function' || !preview?.recoveryAction) return;
        setError(null);
        try {
            await onRecovery(preview.recoveryAction);
        } catch (err) {
            setError(err?.message ?? 'Recovery action failed.');
        }
    };

    if (preview) {
        const blockers = Array.isArray(preview.blockers) ? preview.blockers : [];
        const warnings = Array.isArray(preview.warnings) ? preview.warnings : [];
        const targets = Array.isArray(preview.affectedTargets) ? preview.affectedTargets : [];
        const writes = Array.isArray(preview.writes) ? preview.writes : [];
        const diff = String(preview.diff || '').trim();
        const canApply = previewStatus === 'ready' && Boolean(preview.previewId);
        const canRetry = ['error', 'expired'].includes(previewStatus) && Boolean(preview.refreshAction);
        const canRecover = previewStatus === 'blocked'
            && Boolean(preview.recoveryAction)
            && typeof onRecovery === 'function';
        const isWorking = ['previewing', 'applying'].includes(previewStatus) || confirming || loading;
        const statusLabel = {
            previewing: 'Preparing Preview',
            ready: 'Preview Ready',
            blocked: 'Preview Blocked',
            error: 'Preview Error',
            expired: 'Preview Expired',
            applying: 'Applying Preview',
            applied: 'Applied',
        }[previewStatus] || 'Preview';

        return (
            <div
                className={`exec-card exec-card--preview exec-card--${previewStatus || 'unknown'} ${isWorking ? 'exec-card--running' : ''}`}
                role="region"
                aria-label={statusLabel}
                aria-live={['blocked', 'error', 'expired'].includes(previewStatus) ? 'assertive' : 'polite'}
            >
                <div className="exec-card__header">
                    <span className="exec-card__icon" aria-hidden="true">[LED]</span>
                    <span className="exec-card__label">{statusLabel}</span>
                </div>

                <p className="exec-card__display">{proposal?.display ?? preview.summary}</p>
                {preview.summary && preview.summary !== proposal?.display && (
                    <p className="exec-card__summary">{preview.summary}</p>
                )}

                {targets.length > 0 && (
                    <ul className="exec-card__targets" aria-label="Affected targets">
                        {targets.map(target => <li key={target}>{target}</li>)}
                    </ul>
                )}

                {blockers.length > 0 && (
                    <ul className="exec-card__blockers" aria-label="Preview blockers">
                        {blockers.map(blocker => <li key={blocker}>{blocker}</li>)}
                    </ul>
                )}

                {warnings.length > 0 && (
                    <ul className="exec-card__warnings" aria-label="Preview warnings">
                        {warnings.map(warning => <li key={warning}>{warning}</li>)}
                    </ul>
                )}

                {(writes.length > 0 || diff) && (
                    <details className="exec-card__review">
                        <summary>Review details</summary>
                        {writes.length > 0 && (
                            <ul className="exec-card__writes-list" aria-label="Planned writes">
                                {writes.map((write, index) => (
                                    <li key={`${write?.target || 'write'}-${index}`}>
                                        {write?.target || write?.summary || `Write ${index + 1}`}
                                    </li>
                                ))}
                            </ul>
                        )}
                        {diff && <pre className="exec-card__diff">{diff}</pre>}
                    </details>
                )}

                {previewStatus === 'ready' && preview.expiresAt && (
                    <p className="exec-card__expiry">
                        Expires {new Date(preview.expiresAt).toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' })}
                    </p>
                )}

                {(error || preview.error) && (
                    <p className="exec-card__error" role="alert">{error || preview.error}</p>
                )}

                <div className="exec-card__actions">
                    {canApply && (
                        <button
                            type="button"
                            className="exec-card__btn exec-card__btn--execute"
                            onClick={handleExecute}
                            disabled={isWorking}
                            aria-label="Apply reviewed preview"
                        >
                            {isWorking ? 'APPLYING...' : 'APPLY'}
                        </button>
                    )}
                    {canRetry && (
                        <button
                            type="button"
                            className="exec-card__btn exec-card__btn--execute"
                            onClick={handleRetry}
                            disabled={isWorking}
                            aria-label="Refresh preview"
                        >
                            {isWorking ? 'REFRESHING...' : 'REFRESH PREVIEW'}
                        </button>
                    )}
                    {canRecover && (
                        <button
                            type="button"
                            className="exec-card__btn exec-card__btn--execute"
                            onClick={handleRecovery}
                            disabled={isWorking}
                            aria-label={preview.recoveryAction.label || 'Open recovery workflow'}
                        >
                            {preview.recoveryAction.label || 'OPEN RECOVERY'}
                        </button>
                    )}
                    {isWorking && !canApply && !canRetry && (
                        <button type="button" className="exec-card__btn" disabled>
                            {previewStatus === 'applying' ? 'APPLYING...' : 'PREVIEWING...'}
                        </button>
                    )}
                    <button
                        type="button"
                        className="exec-card__btn exec-card__btn--cancel"
                        onClick={onCancel}
                        disabled={confirming || previewStatus === 'applying' || loading}
                        aria-label="Cancel preview"
                    >
                        CANCEL
                    </button>
                </div>
            </div>
        );
    }

    if (!explain) {
        return (
            <div className={`exec-card ${confirming ? 'exec-card--running' : ''}`} role="region" aria-label="Proposed fix">
                <div className="exec-card__header">
                    <span className="exec-card__icon">🔧</span>
                    <span className="exec-card__label">Proposed Fix</span>
                </div>

                <p className="exec-card__display">{proposal?.display ?? 'Unknown action'}</p>

                {error && (
                    <p className="exec-card__error" role="alert">⚠️ {error}</p>
                )}

                <div className="exec-card__actions">
                    <button
                        type="button"
                        className="exec-card__btn exec-card__btn--execute"
                        onClick={handleExecute}
                        disabled={confirming || loading}
                        aria-label="Execute proposed fix"
                    >
                        {confirming ? '⏳ Applying…' : '✅ EXECUTE'}
                    </button>
                    <button
                        type="button"
                        className="exec-card__btn exec-card__btn--cancel"
                        onClick={onCancel}
                        disabled={confirming || loading}
                        aria-label="Cancel proposed fix"
                    >
                        ✕ CANCEL
                    </button>
                </div>
            </div>
        );
    }

    const players = playersInChanges(explain.changes);
    const playerHeadline = players.map((p) => PLAYER_LABELS[p]).join(' and ');

    return (
        <div className={`exec-card exec-card--explain ${confirming ? 'exec-card--running' : ''}`} role="region" aria-label="Chuck wants to make a change">
            <div className="exec-card__header">
                <span className="exec-card__icon">🔧</span>
                <span className="exec-card__label">
                    Chuck wants to make a change{playerHeadline ? ` — ${playerHeadline}` : ''}
                </span>
            </div>

            <p className="exec-card__display">{proposal?.display ?? explain.summary}</p>

            {explain.summary && explain.summary !== proposal?.display && (
                <p className="exec-card__summary">{explain.summary}</p>
            )}

            {explain.changes.length > 0 && (
                <ul className="exec-card__changes">
                    {explain.changes.map((change) => (
                        <li key={`${change.control_key}-${change.to_control_key || change.to}`}>
                            <strong>{PLAYER_LABELS[change.player] || change.player}</strong>
                            {' — '}
                            {change.label}
                            {change.from ? `: ${change.from}` : ''}
                            {change.to ? ` → ${change.to}` : ''}
                        </li>
                    ))}
                </ul>
            )}

            <p className="exec-card__writes">{describeWrites(explain, proposal?.action)}</p>

            {explain.why && (
                <p className="exec-card__why">Why: {explain.why}</p>
            )}

            {error && (
                <p className="exec-card__error" role="alert">⚠️ {error}</p>
            )}

            <div className="exec-card__actions">
                <button
                    type="button"
                    className="exec-card__btn exec-card__btn--execute"
                    onClick={handleExecute}
                    disabled={confirming || loading}
                    aria-label={labels.confirm}
                >
                    {confirming ? '⏳ Working…' : labels.confirm}
                </button>
                <button
                    type="button"
                    className="exec-card__btn exec-card__btn--cancel"
                    onClick={onCancel}
                    disabled={confirming || loading}
                    aria-label={labels.cancel}
                >
                    {labels.cancel}
                </button>
            </div>

            {isExpert && (
                <details className="exec-card__raw">
                    <summary>Technical details</summary>
                    <pre>{JSON.stringify({
                        capabilityId: proposal?.capabilityId,
                        action: proposal?.action,
                        payload: proposal?.payload,
                        explain: proposal?.explain,
                    }, null, 2)}</pre>
                </details>
            )}
        </div>
    );
});

ExecutionCard.displayName = 'ExecutionCard';
