/**
 * MameControllerConfigLane.jsx
 * MAME arcade controller config preview lane for Controller Chuck.
 *
 * WHAT THIS LANE DOES:
 *   - Displays a preview of MAME arcade controller config entries
 *   - Shows config scope, format, read strategy, and preview strategy
 *   - Uses shared path-redaction utilities from previewLaneSafety.jsx
 *   - When write_support is enabled: shows Apply Patch and Restore controls
 *
 * WHAT THIS LANE DOES NOT DO:
 *   - No direct fetch calls — all network is handled by the parent panel
 *   - No Controller Wizard references or imports
 *   - Lane is presentational: parent provides {result, loading, onApply, onRestore}
 *
 * OWNER: Controller Chuck (arcade cabinet controls)
 * ENDPOINT (read):  GET  /api/local/chuck/controller-config-preview/mame
 * ENDPOINT (write): POST /api/local/chuck/controller-config-apply/mame
 * SCOPE (read): state | SCOPE (write): config
 */

import React, { useState } from 'react'
import {
  relativeText,
  safeDisplayText,
  readRendererMetadata,
  Fact,
} from '../console-wizard/previewLaneSafety.jsx'

export default function MameControllerConfigLane({
  result,
  loading,
  onApply,
  onRestore,
  applyLoading,
  restoreLoading,
  lastApplyResult,
}) {
  if (loading) return <div className="preview-lane-loading">Loading MAME preview…</div>
  if (!result) return null

  const renderer = readRendererMetadata(result)
  const writeEnabled = Boolean(result?.write_support)

  // Local state for the patch editor
  const [patchKey, setPatchKey] = useState('')
  const [patchValue, setPatchValue] = useState('')

  const handleApply = () => {
    if (!patchKey.trim() || !patchValue.trim()) return
    onApply?.('mame', { [patchKey.trim()]: patchValue.trim() })
    setPatchKey('')
    setPatchValue('')
  }

  return (
    <section className="chuck-config-lane" data-emulator="mame">
      <h4>🕹️ MAME Arcade Controls</h4>
      <div className="chuck-lane-facts">
        <Fact label="Status" value={safeDisplayText(result?.status)} />
        <Fact label="Config" value={relativeText(result?.path)} />
        <Fact label="Format" value={safeDisplayText(result?.config_format, 'INI')} />
        <Fact label="Scope" value={safeDisplayText(result?.config_scope)} />
        <Fact label="Read Strategy" value={safeDisplayText(result?.read_strategy)} />
        <Fact label="Preview Strategy" value={safeDisplayText(result?.preview_strategy)} />
        <Fact label="Entries" value={safeDisplayText(result?.entry_count)} />
        <Fact label="Write Support" value={writeEnabled ? 'Enabled' : 'Not enabled'} />
      </div>

      {result?.entries?.length > 0 && (
        <details className="chuck-lane-entries">
          <summary>{result.entry_count} config entries</summary>
          <table>
            <thead>
              <tr><th>Line</th><th>Section</th><th>Key</th><th>Value</th></tr>
            </thead>
            <tbody>
              {result.entries.map((entry, i) => (
                <tr key={i}>
                  <td>{safeDisplayText(entry.line)}</td>
                  <td>{safeDisplayText(entry.section, '—')}</td>
                  <td>{safeDisplayText(entry.key)}</td>
                  <td>{safeDisplayText(entry.value)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </details>
      )}

      {/* ── Write controls (only shown when backend reports write_support) ── */}
      {writeEnabled && onApply && (
        <div className="chuck-lane-write-controls">
          <h5>✏️ Apply Config Patch</h5>
          <div className="chuck-patch-form">
            <input
              type="text"
              placeholder="Key (e.g., P1_BUTTON1)"
              value={patchKey}
              onChange={(e) => setPatchKey(e.target.value)}
              className="chuck-patch-input"
            />
            <input
              type="text"
              placeholder="Value (e.g., KEYCODE_A)"
              value={patchValue}
              onChange={(e) => setPatchValue(e.target.value)}
              className="chuck-patch-input"
            />
            <button
              type="button"
              className="chuck-apply-btn"
              onClick={handleApply}
              disabled={applyLoading || !patchKey.trim() || !patchValue.trim()}
            >
              {applyLoading ? 'Applying…' : 'Apply'}
            </button>
          </div>

          {lastApplyResult && (
            <div className={`chuck-apply-result chuck-apply-${lastApplyResult.status}`}>
              <strong>{lastApplyResult.status}</strong>
              {lastApplyResult.keys_changed && (
                <span> — Changed: {lastApplyResult.keys_changed.join(', ')}</span>
              )}
              {lastApplyResult.backup_path && (
                <span> — Backup: {safeDisplayText(lastApplyResult.backup_path)}</span>
              )}
              {lastApplyResult.reason && (
                <span> — {lastApplyResult.reason}</span>
              )}
            </div>
          )}

          {onRestore && (
            <button
              type="button"
              className="chuck-restore-btn"
              onClick={() => onRestore?.('mame')}
              disabled={restoreLoading}
            >
              {restoreLoading ? 'Restoring…' : '↩ Restore Last Backup'}
            </button>
          )}
        </div>
      )}

      {!writeEnabled && (
        <p className="chuck-lane-note">
          <em>
            This is a read-only preview. Chuck does not have live-write authority
            for MAME config files in this phase. No Apply, Restore, or backup
            controls are available.
          </em>
        </p>
      )}
    </section>
  )
}
