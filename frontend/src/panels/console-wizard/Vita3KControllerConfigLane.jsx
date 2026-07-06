import React, { useState } from 'react'
import {
    containsAbsolutePathText,
    relativeText,
    safeDisplayText,
    readRendererMetadata,
    Fact,
} from './previewLaneSafety.jsx'

// ---------------------------------------------------------------------------
// Vita3K-Specific Status Labels
// ---------------------------------------------------------------------------

const vita3kPreviewStatusLabel = (status) => {
    switch (String(status || '').toLowerCase()) {
        case 'previewing': return 'Reading preview'
        case 'previewed': case 'ready': return 'Ready'
        case 'missing': return 'Config missing'
        case 'not_found': return 'Config not found'
        case 'unresolved': return 'Config unresolved'
        case 'unsupported': return 'Unsupported'
        case 'blocked': return 'Blocked'
        case 'failed': case 'error': return 'Error'
        case 'idle': default: return 'Not loaded'
    }
}

// ---------------------------------------------------------------------------
// Vita3KControllerConfigLane — Main Component
// ---------------------------------------------------------------------------
// READ-ONLY preview lane for Vita3K (PS Vita emulator) controller config.
//
// What it does:
//   - Shows backend-discovered controller config facts from config.yml
//   - Lets the operator click "Refresh" to fetch the latest preview
//   - Displays raw text entries (YAML format, raw_text_preview strategy)
//
// What it does NOT do:
//   - No Apply/Restore buttons (no write authority)
//   - No file inputs or text areas
//   - No POST/PUT/PATCH/DELETE requests (read-only GET only)
//
// Agent: Controller Wizard (handheld domain)
// Config: config.yml (YAML format)
// Strategy: raw_text_preview (raw text lines, no parsed key=value)
// Note: Vita3K uses YAML; no semantic YAML renderer or writer is enabled.
// ---------------------------------------------------------------------------

export default function Vita3KControllerConfigLane({
    previewState = null,
    previewLoading = false,
    onPreview,
    onApply,
    onRestore,
    applyLoading,
    restoreLoading,
    lastApplyResult,
}) {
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
        onApply?.('vita3k', { [patchKey.trim()]: patchValue.trim() })
        setPatchKey('')
        setPatchValue('')
    }
    const entryCount = Number.isFinite(result?.entry_count) ? result.entry_count : entries.length

    return (
        <div className="wiz-domain-detail wiz-vita3k-lane" aria-label="Vita3K controller config config lane">
            <div className="wiz-domain-detail__header">
                <div>
                    <h3>Vita3K controller config preview</h3>
                    <p>Preview-only controller config facts from the backend.</p>
                </div>
                {writeEnabled ? <span className="wiz-domain-pill wiz-domain-pill--write">Write-enabled</span> : <span className="wiz-domain-pill">Read-only</span>}
            </div>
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
                        <button type="button" className="wiz-btn wiz-btn--ghost" onClick={() => onRestore?.('vita3k')} disabled={restoreLoading}>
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

            <div className="wiz-section__actions">
                <button type="button" className="wiz-btn wiz-btn--ghost" onClick={() => onPreview?.()} disabled={previewLoading}>
                    <span className="material-symbols-outlined">visibility</span>
                    {previewLoading ? 'Reading Vita3K preview...' : 'Refresh Vita3K preview'}
                </button>
            </div>

            <div className="wiz-domain-detail__grid">
                <Fact label="Status" value={vita3kPreviewStatusLabel(status)} />
                <Fact label="Config reference" value={relativeText(result?.path)} />
                <Fact label="Config scope" value={safeDisplayText(result?.config_scope)} />
                <Fact label="Entry count" value={safeDisplayText(entryCount)} />
                <Fact label="Preview strategy" value={safeDisplayText(result?.preview_strategy)} />
                <Fact label="Renderer" value={safeDisplayText(renderer.emulatorShape)} />
                <Fact label="Renderer shaped" value={renderer.hasEmulatorShapedRenderer ? 'Yes' : 'No'} />
                <Fact label="Live config syntax" value={safeDisplayText(renderer.liveConfigSyntax)} />
                <Fact label="Write authority" value={safeDisplayText(renderer.liveWriteAuthority)} />
            </div>

            {blockerText && (<div className="wiz-alert wiz-alert--warning">{safeDisplayText(blockerText)}</div>)}

            {!result && !previewState?.error && (
                <p className="wiz-domain-detail__reason">Refresh to read backend-discovered Vita3K controller config facts.</p>
            )}

            {result && entries.length === 0 && (
                <p className="wiz-domain-detail__reason">Backend returned no extracted controller entries.</p>
            )}

            {entries.length > 0 && (
                <div className="wiz-config-summary" aria-label="Vita3K extracted controller entries">
                    {entries.map((entry, index) => {
                        const location = `Line ${safeDisplayText(entry.line, String(index + 1))}${entry.section ? ` / ${safeDisplayText(entry.section)}` : ''}`
                        return (
                            <div className="wiz-config-summary__row" key={`${entry.line || 'line'}-${entry.key || index}`}>
                                <strong>{location}</strong>
                                <span>{safeDisplayText(entry.key)} = {safeDisplayText(entry.value, 'empty')}</span>
                            </div>
                        )
                    })}
                </div>
            )}
        </div>
    )
}
