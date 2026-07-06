import React, { useMemo, useState } from 'react'

/**
 * VisualDiffTab - unified config diff viewer.
 * Shows backend unified diffs without inventing empty before/after panes.
 * Reuses previewResult state from the parent.
 */
const looksLikeUnifiedDiff = (value = '') => {
    const text = String(value || '')
    return text.startsWith('@@') || text.includes('\n@@') || text.startsWith('--- ') || text.includes('\n+++ ')
}

const getUnifiedDiff = (file = {}) => {
    if (file.unifiedDiff) return file.unifiedDiff
    if (file.diff) return file.diff
    if (looksLikeUnifiedDiff(file.after)) return file.after
    return ''
}

const getSplitContent = (file = {}) => {
    const localContent = file.localContent || file.before || ''
    const afterIsUnified = looksLikeUnifiedDiff(file.after)
    const remoteContent = file.remoteContent || (afterIsUnified ? '' : file.after || '')
    if (!localContent || !remoteContent) return null
    return { localContent, remoteContent }
}

export default function VisualDiffTab({
    previewResult,
    previewLoading,
    emulatorMap,
    handlePreviewAll,
    onApply,
    applyInFlight,
    previewReadOnly = false,
    readOnlyLabel = '',
    readOnlyReason = '',
}) {
    const [expandedId, setExpandedId] = useState(null)
    const [viewMode, setViewMode] = useState('unified')

    const diffEntries = useMemo(() => {
        if (!previewResult?.emulators) return []
        return previewResult.emulators.filter(entry =>
            entry.files?.some(f => f.additions > 0 || f.removals > 0 || getUnifiedDiff(f))
        )
    }, [previewResult])

    const hasSplitContent = useMemo(
        () => diffEntries.some(entry => entry.files?.some(file => getSplitContent(file))),
        [diffEntries],
    )

    const totalStats = useMemo(() => {
        let additions = 0, removals = 0
        diffEntries.forEach(entry => {
            entry.files?.forEach(f => {
                additions += f.additions || 0
                removals += f.removals || 0
            })
        })
        return { additions, removals }
    }, [diffEntries])
    const hasDiffs = diffEntries.length > 0

    if (!previewResult) {
        return (
            <div className="wiz-tab-diff" role="tabpanel" aria-label="Visual Diff">
                <div className="wiz-diff-empty">
                    <span className="material-symbols-outlined" style={{ fontSize: 48, color: 'rgba(34,197,94,0.3)' }}>
                        difference
                    </span>
                    <h3>No Config Diff Available</h3>
                    <p>Run "Preview from Chuck Mapping" from the Dashboard tab to inspect downstream Wizard snapshot changes.</p>
                    <button
                        className="wiz-btn wiz-btn--primary"
                        onClick={handlePreviewAll}
                        disabled={previewLoading}
                    >
                        <span className="material-symbols-outlined">preview</span>
                        {previewLoading ? 'Generating...' : 'Preview from Chuck Mapping'}
                    </button>
                </div>
            </div>
        )
    }

    return (
        <div className="wiz-tab-diff" role="tabpanel" aria-label="Visual Diff">
            <div className="wiz-diff-header">
                <div className="wiz-diff-header__title">
                    <span className="material-symbols-outlined" style={{ color: '#22C55E' }}>difference</span>
                    <h2>Unified Diff Viewer</h2>
                    <span className="wiz-badge wiz-badge--info">{diffEntries.length} file(s)</span>
                    {previewReadOnly && <span className="wiz-badge wiz-badge--info">{readOnlyLabel}</span>}
                </div>
                <div className="wiz-diff-header__stats">
                    <span className="wiz-diff-stat wiz-diff-stat--add">+ {totalStats.additions} Additions</span>
                    <span className="wiz-diff-stat wiz-diff-stat--rem">- {totalStats.removals} Removals</span>
                </div>
                {hasSplitContent && (
                    <div className="wiz-diff-header__actions">
                        <div className="wiz-toggle-group">
                            <button
                                className={`wiz-toggle ${viewMode === 'split' ? 'wiz-toggle--active' : ''}`}
                                onClick={() => setViewMode('split')}
                            >
                                Split
                            </button>
                            <button
                                className={`wiz-toggle ${viewMode === 'unified' ? 'wiz-toggle--active' : ''}`}
                                onClick={() => setViewMode('unified')}
                            >
                                Unified
                            </button>
                        </div>
                    </div>
                )}
            </div>

            {previewReadOnly && (
                <div className="wiz-alert wiz-alert--warning">
                    <span className="material-symbols-outlined">lock</span>
                    <span>{readOnlyReason}</span>
                </div>
            )}

            <div className="wiz-diff-list">
                {diffEntries.map(entry => {
                    const emu = emulatorMap.get(entry.id)
                    const isExpanded = expandedId === entry.id
                    return (
                        <div key={entry.id} className={`wiz-diff-entry ${isExpanded ? 'wiz-diff-entry--expanded' : ''}`}>
                            <button
                                className="wiz-diff-entry__header"
                                onClick={() => setExpandedId(isExpanded ? null : entry.id)}
                            >
                                <span className="material-symbols-outlined">
                                    {isExpanded ? 'expand_more' : 'chevron_right'}
                                </span>
                                <span className="wiz-diff-entry__name">
                                    {emu?.displayName || entry.displayName || entry.id}
                                </span>
                                <span className="wiz-diff-entry__badge">
                                    {entry.files?.length || 0} file(s)
                                </span>
                            </button>

                            {isExpanded && entry.files?.map((file, idx) => {
                                const splitContent = getSplitContent(file)
                                return (
                                    <div key={idx} className="wiz-diff-file">
                                        <div className="wiz-diff-file__path">
                                            <span className="material-symbols-outlined">description</span>
                                            {file.path || file.displayName || file.relativePath || `File ${idx + 1}`}
                                            <span className="wiz-diff-stat wiz-diff-stat--add">+{file.additions || 0}</span>
                                            <span className="wiz-diff-stat wiz-diff-stat--rem">-{file.removals || 0}</span>
                                        </div>

                                        {viewMode === 'split' && splitContent ? (
                                            <div className="wiz-diff-split">
                                                <div className="wiz-diff-pane wiz-diff-pane--local">
                                                    <div className="wiz-diff-pane__label">CURRENT SNAPSHOT</div>
                                                    <pre className="wiz-diff-code">{splitContent.localContent}</pre>
                                                </div>
                                                <div className="wiz-diff-pane wiz-diff-pane--remote">
                                                    <div className="wiz-diff-pane__label">PROPOSED SNAPSHOT</div>
                                                    <pre className="wiz-diff-code">{splitContent.remoteContent}</pre>
                                                </div>
                                            </div>
                                        ) : (
                                            <div className="wiz-diff-unified">
                                                <pre className="wiz-diff-code">
                                                    {getUnifiedDiff(file) || '(no diff available)'}
                                                </pre>
                                            </div>
                                        )}
                                    </div>
                                )
                            })}
                        </div>
                    )
                })}
            </div>

            <div className="wiz-diff-footer">
                <button
                    className="wiz-btn wiz-btn--ghost"
                    onClick={handlePreviewAll}
                    disabled={previewLoading}
                >
                    <span className="material-symbols-outlined">refresh</span>
                    Refresh
                </button>
                {previewReadOnly && hasDiffs && (
                    <span className="wiz-diff-readonly-note">{readOnlyReason}</span>
                )}
                {!previewReadOnly && hasDiffs && (
                    <button
                        className="wiz-btn wiz-btn--primary"
                        onClick={onApply}
                        disabled={applyInFlight}
                    >
                        <span className="material-symbols-outlined">bolt</span>
                        {applyInFlight ? 'Applying...' : 'Apply Changes'}
                    </button>
                )}
            </div>
        </div>
    )
}
