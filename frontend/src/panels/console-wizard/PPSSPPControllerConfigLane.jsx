import React, { useState } from 'react'
import {
    containsAbsolutePathText,
    relativeText,
    safeDisplayText,
    readRendererMetadata,
    Fact,
} from './previewLaneSafety.jsx'

// ---------------------------------------------------------------------------
// PPSSPP-Specific Status Labels
// ---------------------------------------------------------------------------
// These stay per-lane so they can diverge if PPSSPP needs custom statuses.
// ---------------------------------------------------------------------------

const ppssppPreviewStatusLabel = (status) => {
    switch (String(status || '').toLowerCase()) {
        case 'previewing':
            return 'Reading preview'
        case 'previewed':
        case 'ready':
            return 'Ready'
        case 'missing':
            return 'Config missing'
        case 'not_found':
            return 'Config not found'
        case 'unresolved':
            return 'Config unresolved'
        case 'unsupported':
            return 'Unsupported'
        case 'blocked':
            return 'Blocked'
        case 'failed':
        case 'error':
            return 'Error'
        case 'idle':
        default:
            return 'Not loaded'
    }
}


// ---------------------------------------------------------------------------
// PPSSPPControllerConfigLane — Main Component
// ---------------------------------------------------------------------------
// This is a READ-ONLY preview lane for PPSSPP controller configuration.
//
// What it does:
//   - Shows backend-discovered controller config facts (button mappings, etc.)
//   - Lets the operator click "Refresh" to fetch the latest preview from the backend
//   - Displays entry-level details (which key is mapped to which button)
//
// What it does NOT do:
//   - No Apply button (cannot write config changes)
//   - No Restore button (cannot roll back config changes)
//   - No file inputs or text areas (operator cannot type paths or config text)
//   - No POST/PUT/PATCH/DELETE requests (read-only GET only)
//
// This matches the same read-only pattern used by Redream and DuckStation lanes.
// PPSSPP stores controller config in memstick/PSP/SYSTEM/controls.ini (INI format).
// The backend reads this file and returns extracted key=value entries.
// ---------------------------------------------------------------------------

export default function PPSSPPControllerConfigLane({
    previewState = null,
    previewLoading = false,
    onPreview,
    onApply,
    onRestore,
    applyLoading,
    restoreLoading,
    lastApplyResult,
}) {
    // Extract data from the preview state passed down by ConsoleWizardPanel
    const result = previewState?.result || null
    const entries = Array.isArray(result?.entries) ? result.entries : []
    const renderer = readRendererMetadata(result || {})
    const status = result?.status || previewState?.status || 'idle'
    const blockerText = previewState?.error || result?.reason || null

    const writeEnabled = Boolean(result?.write_support)
    const [patchKey, setPatchKey] = useState('')
    const [patchValue, setPatchValue] = useState('')
    const handleApply = () => {
        if (!patchKey.trim() || !patchValue.trim()) return
        onApply?.('ppsspp', { [patchKey.trim()]: patchValue.trim() })
        setPatchKey('')
        setPatchValue('')
    }
    const entryCount = Number.isFinite(result?.entry_count) ? result.entry_count : entries.length

    // PPSSPP has backend read-preview support only.
    // This lane must not imply live write authority.
    return (
        <div className="wiz-domain-detail wiz-ppsspp-lane" aria-label="PPSSPP controller config config lane">
            {/* ── Header ────────────────────────────────────── */}
            <div className="wiz-domain-detail__header">
                <div>
                    <h3>PPSSPP controller config preview</h3>
                    <p>Preview-only controller config facts from the backend.</p>
                </div>
                {writeEnabled ? <span className="wiz-domain-pill wiz-domain-pill--write">Write-enabled</span> : <span className="wiz-domain-pill">Read-only</span>}
            </div>

            {/* ── Read-Only Explanation ──────────────────────── */}
            {writeEnabled && onApply && (
                <div className="wiz-write-controls">
                    <div className="wiz-patch-form">
                        <input type="text" placeholder="Key" value={patchKey} onChange={(e) => setPatchKey(e.target.value)} className="wiz-patch-input" />
                        <input type="text" placeholder="Value" value={patchValue} onChange={(e) => setPatchValue(e.target.value)} className="wiz-patch-input" />
                        <button type="button" className="wiz-btn wiz-btn--primary" onClick={handleApply} disabled={applyLoading || !patchKey.trim() || !patchValue.trim()}>
                            {applyLoading ? 'Applying…' : '✏️ Apply Patch'}
                        </button>
                    </div>
                    {lastApplyResult && (
                        <div className={`wiz-apply-result wiz-apply-${lastApplyResult.status}`}>
                            <strong>{lastApplyResult.status}</strong>
                            {lastApplyResult.keys_changed && <span> — Changed: {lastApplyResult.keys_changed.join(', ')}</span>}
                            {lastApplyResult.reason && <span> — {lastApplyResult.reason}</span>}
                        </div>
                    )}
                    {onRestore && (
                        <button type="button" className="wiz-btn wiz-btn--ghost" onClick={() => onRestore?.('ppsspp')} disabled={restoreLoading}>
                            {restoreLoading ? 'Restoring…' : '↩ Restore Last Backup'}
                        </button>
                    )}
                </div>
            )}

            {!writeEnabled && (
                <div className="wiz-alert wiz-alert--info">
                    Write support is not currently enabled for this emulator. Config preview is read-only.
                </div>
            )}

            {/* ── Refresh Button (GET only, no write action) ── */}
            <div className="wiz-section__actions">
                <button
                    type="button"
                    className="wiz-btn wiz-btn--ghost"
                    onClick={() => onPreview?.()}
                    disabled={previewLoading}
                >
                    <span className="material-symbols-outlined">visibility</span>
                    {previewLoading ? 'Reading PPSSPP preview...' : 'Refresh PPSSPP preview'}
                </button>
            </div>

            {/* ── Preview Facts Grid ────────────────────────── */}
            <div className="wiz-domain-detail__grid">
                <Fact label="Status" value={ppssppPreviewStatusLabel(status)} />
                <Fact label="Config reference" value={relativeText(result?.path)} />
                <Fact label="Config scope" value={safeDisplayText(result?.config_scope)} />
                <Fact label="Entry count" value={safeDisplayText(entryCount)} />
                <Fact label="Preview strategy" value={safeDisplayText(result?.preview_strategy)} />
                <Fact label="Renderer" value={safeDisplayText(renderer.emulatorShape)} />
                <Fact label="Renderer shaped" value={renderer.hasEmulatorShapedRenderer ? 'Yes' : 'No'} />
                <Fact label="Live config syntax" value={safeDisplayText(renderer.liveConfigSyntax)} />
                <Fact label="Write authority" value={safeDisplayText(renderer.liveWriteAuthority)} />
            </div>

            {/* ── Error / Blocker Display ───────────────────── */}
            {blockerText && (
                <div className="wiz-alert wiz-alert--warning">
                    {safeDisplayText(blockerText)}
                </div>
            )}

            {/* ── Empty State: No preview fetched yet ───────── */}
            {!result && !previewState?.error && (
                <p className="wiz-domain-detail__reason">
                    Refresh to read backend-discovered PPSSPP controller config facts.
                </p>
            )}

            {/* ── Empty State: Preview returned no entries ──── */}
            {result && entries.length === 0 && (
                <p className="wiz-domain-detail__reason">
                    Backend returned no extracted controller entries.
                </p>
            )}

            {/* ── Controller Entry List ─────────────────────── */}
            {entries.length > 0 && (
                <div className="wiz-config-summary" aria-label="PPSSPP extracted controller entries">
                    {entries.map((entry, index) => {
                        const location = `Line ${safeDisplayText(entry.line, String(index + 1))}${entry.section ? ` / ${safeDisplayText(entry.section)}` : ''}`
                        return (
                            <div className="wiz-config-summary__row" key={`${entry.line || 'line'}-${entry.key || index}`}>
                                <strong>{location}</strong>
                                <span>
                                    {safeDisplayText(entry.key)} = {safeDisplayText(entry.value, 'empty')}
                                </span>
                            </div>
                        )
                    })}
                </div>
            )}
        </div>
    )
}
