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

import React, { useState, memo } from 'react';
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
    loading = false,
}) {
    const [confirming, setConfirming] = useState(false);
    const [error, setError] = useState(null);

    const explain = normalizeExplain(proposal?.explain);
    const labels = execCardLabels(proposal?.action);
    const isExpert = proposal?.sessionAudience === 'master_prep';

    const handleExecute = async () => {
        if (confirming) return;
        setConfirming(true);
        setError(null);
        try {
            await onExecute?.(proposal.payload);
        } catch (err) {
            setError(err?.message ?? 'Execution failed. Check logs.');
            setConfirming(false);
        }
    };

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
