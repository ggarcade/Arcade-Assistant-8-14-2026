/**
 * MameGamepadControllerConfigLane.jsx
 * Read-only MAME Gamepad arcade controller config preview lane for Controller Chuck.
 *
 * WHAT THIS LANE DOES:
 *   - Displays a read-only preview of MAME Gamepad arcade controller config entries
 *   - Shows config scope, format, read strategy, and preview strategy
 *   - Uses shared path-redaction utilities from previewLaneSafety.jsx
 *
 * WHAT THIS LANE DOES NOT DO:
 *   - When write_support is enabled: shows Apply Patch and Restore controls
 *   - No direct fetch calls — all network is handled by the parent panel
  *   - No Controller Wizard references or imports
 *
 * OWNER: Controller Chuck (arcade cabinet controls)
 * ENDPOINT: GET /api/local/chuck/controller-config-preview/mame_gamepad
 * SCOPE: state (read-only)
 *
 * NOTE: MAME Gamepad shares the same cfg/ctrlr files as MAME but represents
 * the gamepad-specific arcade control entries (as opposed to keyboard/encoder).
 */

import React, { useState } from 'react'
import {
  relativeText,
  safeDisplayText,
  readRendererMetadata,
  Fact,
} from '../console-wizard/previewLaneSafety.jsx'

export default function MameGamepadControllerConfigLane({
  result,
  loading,
  onApply,
  onRestore,
  applyLoading,
  restoreLoading,
  lastApplyResult,
}) {
  if (loading) return <div className="preview-lane-loading">Loading MAME Gamepad preview…</div>
  if (!result) return null

  const renderer = readRendererMetadata(result)
  const writeEnabled = Boolean(result?.write_support)

  const [patchKey, setPatchKey] = useState('')
  const [patchValue, setPatchValue] = useState('')

  const handleApply = () => {
    if (!patchKey.trim() || !patchValue.trim()) return
    onApply?.('mame_gamepad', { [patchKey.trim()]: patchValue.trim() })
    setPatchKey('')
    setPatchValue('')
  }

  return (
    <section className="chuck-config-lane" data-emulator="mame_gamepad">
      <h4>🎮 MAME Gamepad Arcade Controls</h4>
      <div className="chuck-lane-facts">
        <Fact label="Status" value={safeDisplayText(result?.status)} />
        <Fact label="Config" value={relativeText(result?.path)} />
        <Fact label="Format" value={safeDisplayText(result?.config_format, 'INI')} />
        <Fact label="Scope" value={safeDisplayText(result?.config_scope)} />
        <Fact label="Read Strategy" value={safeDisplayText(result?.read_strategy)} />
        <Fact label="Preview Strategy" value={safeDisplayText(result?.preview_strategy)} />
        <Fact label="Entries" value={safeDisplayText(result?.entry_count)} />
        <Fact label="Write Support" value={result?.write_support ? 'Enabled' : 'Not enabled'} />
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

      {/* Write controls (only when backend reports write_support) */}
      {writeEnabled && onApply && (
        <div className="chuck-lane-write-controls">
          <h5>✏️ Apply Config Patch</h5>
          <div className="chuck-patch-form">
            <input type="text" placeholder="Key" value={patchKey} onChange={(e) => setPatchKey(e.target.value)} className="chuck-patch-input" />
            <input type="text" placeholder="Value" value={patchValue} onChange={(e) => setPatchValue(e.target.value)} className="chuck-patch-input" />
            <button type="button" className="chuck-apply-btn" onClick={handleApply} disabled={applyLoading || !patchKey.trim() || !patchValue.trim()}>
              {applyLoading ? 'Applying…' : 'Apply'}
            </button>
          </div>
          {lastApplyResult && (
            <div className={`chuck-apply-result chuck-apply-${lastApplyResult.status}`}>
              <strong>{lastApplyResult.status}</strong>
              {lastApplyResult.keys_changed && <span> — Changed: {lastApplyResult.keys_changed.join(', ')}</span>}
              {lastApplyResult.backup_path && <span> — Backup: {safeDisplayText(lastApplyResult.backup_path)}</span>}
              {lastApplyResult.reason && <span> — {lastApplyResult.reason}</span>}
            </div>
          )}
          {onRestore && (
            <button type="button" className="chuck-restore-btn" onClick={() => onRestore?.('mame_gamepad')} disabled={restoreLoading}>
              {restoreLoading ? 'Restoring…' : '↩ Restore Last Backup'}
            </button>
          )}
        </div>
      )}

      {!writeEnabled && (
        <p className="chuck-lane-note">
        <em>
          This is a read-only preview. Chuck does not have live-write authority
          for MAME Gamepad config files in this phase. No Apply, Restore, or
          backup controls are available.
        </em>
      </p>
      )}
    </section>
  )
}
