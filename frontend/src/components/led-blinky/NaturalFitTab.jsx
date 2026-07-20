import React, { useCallback, useEffect, useMemo, useState } from 'react'
import {
  applyCabinetBindingReconciliation,
  applyNaturalFit,
  cancelLEDCabinetMarry,
  confirmLEDCabinetMarryInput,
  finishLEDCabinetMarry,
  getLEDCabinetMarryStatus,
  getNaturalFitStatus,
  previewCabinetBindingReconciliation,
  previewLEDCabinetMarry,
  previewNaturalFit,
  revertNaturalFit,
  skipLEDCabinetMarryInput,
  startLEDCabinetMarry,
} from '../../services/ledBlinkyClient'

const card = {
  padding: 20,
  background: '#0f0f0f',
  borderRadius: 12,
  border: '1px solid rgba(147, 51, 234, 0.45)',
}

const muted = { color: '#9ca3af', fontSize: 13, lineHeight: 1.55 }
const input = {
  width: '100%',
  boxSizing: 'border-box',
  padding: '9px 11px',
  color: '#e5e7eb',
  background: '#111827',
  border: '1px solid #374151',
  borderRadius: 8,
}

const errorText = (error) => {
  const detail = error?.payload?.detail
  if (typeof detail === 'string') return detail
  if (detail?.message) {
    const missing = Array.isArray(detail.missing_controls) ? ` Missing: ${detail.missing_controls.join(', ')}` : ''
    return `${detail.message}${missing}`
  }
  return error?.message || error?.error || 'Operation failed'
}

const prettyControl = (value) => String(value || '').replace('.', ' ').replace('button', 'button ')

export default function NaturalFitTab({ showToast }) {
  const [naturalStatus, setNaturalStatus] = useState(null)
  const [marryStatus, setMarryStatus] = useState(null)
  const [marryPreview, setMarryPreview] = useState(null)
  const [reconcilePreview, setReconcilePreview] = useState(null)
  const [naturalPreview, setNaturalPreview] = useState(null)
  const [romText, setRomText] = useState('')
  const [overrideText, setOverrideText] = useState('{}')
  const [revertRom, setRevertRom] = useState('')
  const [busy, setBusy] = useState('')
  const [lastError, setLastError] = useState('')

  const refresh = useCallback(async ({ quiet = false } = {}) => {
    try {
      const [natural, marry] = await Promise.all([
        getNaturalFitStatus(),
        getLEDCabinetMarryStatus(),
      ])
      setNaturalStatus(natural)
      setMarryStatus(marry)
      setLastError('')
    } catch (error) {
      const message = errorText(error)
      setLastError(message)
      if (!quiet) showToast?.(`Natural Fit status failed: ${message}`, 'error')
    }
  }, [showToast])

  useEffect(() => {
    refresh()
  }, [refresh])

  useEffect(() => {
    if (!['waiting', 'complete'].includes(marryStatus?.status)) return undefined
    const timer = window.setInterval(async () => {
      try {
        setMarryStatus(await getLEDCabinetMarryStatus())
      } catch (error) {
        setLastError(errorText(error))
      }
    }, 700)
    return () => window.clearInterval(timer)
  }, [marryStatus?.status])

  const operate = useCallback(async (label, work, successMessage) => {
    setBusy(label)
    setLastError('')
    try {
      const result = await work()
      if (successMessage) showToast?.(successMessage, 'success')
      return result
    } catch (error) {
      const message = errorText(error)
      setLastError(message)
      showToast?.(`${label} failed: ${message}`, 'error')
      return null
    } finally {
      setBusy('')
    }
  }, [showToast])

  const startMarry = async () => {
    const result = await operate('Start cabinet marry pass', startLEDCabinetMarry, 'Cabinet marry pass started. Press the prompted physical control.')
    if (result) {
      setMarryStatus(result)
      setMarryPreview(null)
      setReconcilePreview(null)
    }
  }

  const confirmCapture = async () => {
    const result = await operate('Confirm physical input', confirmLEDCabinetMarryInput, 'Physical input confirmed.')
    if (result) setMarryStatus(result)
  }

  const skipCapture = async () => {
    const result = await operate('Skip physical input', skipLEDCabinetMarryInput, 'Control skipped; the pass cannot finish until it is captured.')
    if (result) setMarryStatus(result)
  }

  const inspectMarry = async () => {
    const result = await operate('Preview cabinet marry pass', previewLEDCabinetMarry)
    if (result) {
      setMarryPreview(result)
      showToast?.(
        result.ready_to_finish ? 'Cabinet marry proof is complete and ready to save.' : `Cabinet marry proof is incomplete: ${result.missing_controls?.join(', ') || 'unknown controls'}`,
        result.ready_to_finish ? 'success' : 'error',
      )
    }
  }

  const finishMarry = async () => {
    if (!window.confirm('Save this cabinet marry proof? This does not change emulator configs.')) return
    const result = await operate('Save cabinet marry proof', finishLEDCabinetMarry, 'Cabinet marry proof saved. Preview Chuck reconciliation next.')
    if (result) {
      setMarryPreview(null)
      await refresh({ quiet: true })
    }
  }

  const cancelMarry = async () => {
    const result = await operate('Cancel cabinet marry pass', cancelLEDCabinetMarry, 'Cabinet marry pass cancelled without saving.')
    if (result) {
      setMarryStatus(result)
      setMarryPreview(null)
    }
  }

  const inspectReconciliation = async () => {
    const result = await operate('Preview Chuck reconciliation', previewCabinetBindingReconciliation)
    if (result) {
      setReconcilePreview(result)
      showToast?.(
        result.blockers?.length ? `Reconciliation is blocked: ${result.blockers.join('; ')}` : 'Chuck reconciliation preview is ready.',
        result.blockers?.length ? 'error' : 'success',
      )
    }
  }

  const applyReconciliation = async () => {
    if (!window.confirm('Apply this captured input proof to Chuck controls.json? Emulator configs remain unchanged.')) return
    const result = await operate(
      'Apply Chuck reconciliation',
      () => applyCabinetBindingReconciliation(reconcilePreview.preview_id),
      'Chuck controls.json reconciled. Emulator configs were not changed.',
    )
    if (result) {
      setReconcilePreview(null)
      await refresh({ quiet: true })
    }
  }

  const requestedRoms = useMemo(() => romText
    .split(/[\s,]+/)
    .map((value) => value.trim().toLowerCase())
    .filter(Boolean), [romText])

  const inspectNaturalFit = async () => {
    let overrides
    try {
      overrides = JSON.parse(overrideText || '{}')
    } catch (error) {
      setLastError(`Operator overrides are not valid JSON: ${error.message}`)
      showToast?.('Natural Fit preview failed: operator overrides are not valid JSON.', 'error')
      return
    }
    const result = await operate(
      'Preview Natural Fit',
      () => previewNaturalFit({ roms: requestedRoms, overrides }),
    )
    if (result) {
      setNaturalPreview(result)
      showToast?.(
        result.ready ? `Natural Fit preview is ready for ${result.summary?.planned || 0} game(s).` : `Natural Fit preview is blocked: ${result.blockers?.join('; ') || 'no eligible games'}`,
        result.ready ? 'success' : 'error',
      )
    }
  }

  const commitNaturalFit = async () => {
    if (!window.confirm(`Apply Natural Fit to ${naturalPreview?.summary?.planned || 0} game(s)? Backups, readback, and strict audit are required.`)) return
    const result = await operate(
      'Apply Natural Fit',
      () => applyNaturalFit(naturalPreview.preview_id),
      'Natural Fit applied transactionally and LEDBlinky reload was requested.',
    )
    if (result) {
      setNaturalPreview(null)
      await refresh({ quiet: true })
    }
  }

  const revertFit = async (scope) => {
    const rom = String(revertRom || '').trim().toLowerCase()
    if (scope === 'game' && !rom) {
      showToast?.('Enter a ROM name before reverting one game.', 'error')
      return
    }
    if (!window.confirm(`Revert Natural Fit ${scope === 'all' ? 'for every managed game' : `for ${rom}`}? External edits are protected and will cause a fail-loud refusal.`)) return
    const result = await operate(
      'Revert Natural Fit',
      () => revertNaturalFit({ scope, rom: scope === 'game' ? rom : null }),
      'Natural Fit-managed changes were reverted transactionally.',
    )
    if (result) {
      setNaturalPreview(null)
      await refresh({ quiet: true })
    }
  }

  const saved = marryStatus?.saved || naturalStatus?.cabinet_bindings
  const capture = marryStatus?.captured_input
  const isSessionActive = ['waiting', 'complete'].includes(marryStatus?.status)

  return (
    <div style={{ padding: 24, display: 'flex', flexDirection: 'column', gap: 18 }}>
      {lastError && (
        <div role="alert" style={{ padding: 12, borderRadius: 8, color: '#fecaca', background: 'rgba(127, 29, 29, .35)', border: '1px solid #ef4444' }}>
          {lastError}
        </div>
      )}

      <section style={card}>
        <h2 style={{ color: '#c4b5fd', fontSize: 17, margin: '0 0 10px' }}>1. Marry this cabinet</h2>
        <p style={muted}>
          Run the existing LED calibration first. This pass then pairs each proven RGB control with the physical input on this cabinet. It never writes emulator configs.
        </p>
        <div style={{ ...muted, color: saved?.ready ? '#86efac' : '#fbbf24', marginBottom: 12 }}>
          Saved proof: {saved?.exists ? `${saved.binding_count || 0} controls; ${saved.ready ? 'ready' : 'reconciliation required'}` : 'not created'}
        </div>
        {!isSessionActive ? (
          <button className="led-panel__preset-btn led-panel__preset-btn--active" disabled={Boolean(busy)} onClick={startMarry}>
            {busy === 'Start cabinet marry pass' ? 'Starting...' : 'Start Cabinet Marry Pass'}
          </button>
        ) : (
          <div style={{ display: 'flex', flexDirection: 'column', gap: 10 }}>
            <strong style={{ color: '#f5f3ff' }}>
              {marryStatus.status === 'complete'
                ? 'All prompts visited. Preview before saving.'
                : `Now press: ${prettyControl(marryStatus.current_control)}`}
            </strong>
            <span style={muted}>{marryStatus.prompt}</span>
            {marryStatus.requires_led && (
              <span style={{ ...muted, color: '#93c5fd' }}>The calibrated RGB channels flash when this prompt appears. Confirm only the physical input whose light you saw.</span>
            )}
            {capture && (
              <div style={{ padding: 10, borderRadius: 8, background: '#111827', color: capture.source_matches_cabinet === false ? '#fca5a5' : '#86efac', fontSize: 12 }}>
                Captured {capture.keycode} from {capture.device_identity?.name || capture.device_id || 'unknown device'}
                {capture.source_warning ? ` - ${capture.source_warning}` : ''}
              </div>
            )}
            <div style={{ display: 'flex', flexWrap: 'wrap', gap: 8 }}>
              {marryStatus.status === 'waiting' && (
                <>
                  <button className="led-panel__preset-btn led-panel__preset-btn--active" disabled={!capture || Boolean(busy)} onClick={confirmCapture}>Confirm Captured Input</button>
                  <button className="led-panel__preset-btn" disabled={Boolean(busy)} onClick={skipCapture}>Skip</button>
                </>
              )}
              <button className="led-panel__preset-btn" disabled={Boolean(busy)} onClick={inspectMarry}>Preview Proof</button>
              <button className="led-panel__preset-btn" disabled={Boolean(busy)} onClick={cancelMarry}>Cancel</button>
            </div>
            {marryPreview && (
              <div style={muted}>
                Captured: {marryPreview.binding_count || 0}. Missing: {marryPreview.missing_controls?.join(', ') || 'none'}.
                {marryPreview.ready_to_finish && (
                  <button style={{ marginLeft: 10 }} className="led-panel__preset-btn led-panel__preset-btn--active" disabled={Boolean(busy)} onClick={finishMarry}>Confirm & Save Proof</button>
                )}
              </div>
            )}
          </div>
        )}
      </section>

      <section style={card}>
        <h2 style={{ color: '#c4b5fd', fontSize: 17, margin: '0 0 10px' }}>2. Reconcile with Chuck</h2>
        <p style={muted}>Preview the exact controls.json changes, then confirm them. Configure All remains a separate explicit step.</p>
        <div style={{ display: 'flex', flexWrap: 'wrap', gap: 8 }}>
          <button className="led-panel__preset-btn" disabled={!saved?.exists || Boolean(busy)} onClick={inspectReconciliation}>Preview Reconciliation</button>
          {reconcilePreview && !reconcilePreview.blockers?.length && (
            <button className="led-panel__preset-btn led-panel__preset-btn--active" disabled={Boolean(busy)} onClick={applyReconciliation}>Confirm controls.json Update</button>
          )}
        </div>
        {reconcilePreview && (
          <pre style={{ marginTop: 12, padding: 10, maxHeight: 220, overflow: 'auto', color: reconcilePreview.blockers?.length ? '#fca5a5' : '#d1d5db', background: '#050505', borderRadius: 8, fontSize: 11 }}>
            {reconcilePreview.blockers?.length ? reconcilePreview.blockers.join('\n') : reconcilePreview.diff || JSON.stringify(reconcilePreview, null, 2)}
          </pre>
        )}
      </section>

      <section style={card}>
        <h2 style={{ color: '#c4b5fd', fontSize: 17, margin: '0 0 10px' }}>3. Natural Fit preview and apply</h2>
        <p style={muted}>
          Phase A covers installed one- and two-button MAME games only. Fighting and Neo Geo layouts stay locked. LaunchBox and LoRa both resolve from the same ROM truth; commercial LEDBlinky remains the lighting authority.
        </p>
        <div style={{ ...muted, marginBottom: 12 }}>
          Managed games: {naturalStatus?.applied_count ?? 0}. Cabinet proof: {naturalStatus?.cabinet_bindings?.ready ? 'ready' : 'not ready'}.
        </div>
        <label style={{ ...muted, display: 'block', marginBottom: 5 }}>ROMs (comma/space separated; blank previews all eligible installed games)</label>
        <input style={input} value={romText} onChange={(event) => setRomText(event.target.value)} placeholder="galaga, digdug" />
        <label style={{ ...muted, display: 'block', margin: '12px 0 5px' }}>Optional per-game overrides (JSON)</label>
        <textarea
          style={{ ...input, minHeight: 80, fontFamily: 'monospace' }}
          value={overrideText}
          onChange={(event) => setOverrideText(event.target.value)}
          spellCheck={false}
          placeholder={'{"galaga":{"P1_BUTTON1":"p1.button6"}}'}
        />
        <div style={{ display: 'flex', flexWrap: 'wrap', gap: 8, marginTop: 12 }}>
          <button className="led-panel__preset-btn" disabled={Boolean(busy)} onClick={inspectNaturalFit}>Preview Natural Fit</button>
          {naturalPreview?.ready && (
            <button className="led-panel__preset-btn led-panel__preset-btn--active" disabled={Boolean(busy)} onClick={commitNaturalFit}>Confirm Transactional Apply</button>
          )}
          <button className="led-panel__preset-btn" disabled={Boolean(busy)} onClick={() => refresh()}>Refresh Status</button>
        </div>
        {naturalPreview && (
          <div style={{ marginTop: 12 }}>
            <div style={{ ...muted, color: naturalPreview.ready ? '#86efac' : '#fca5a5' }}>
              Planned {naturalPreview.summary?.planned || 0}; locked {naturalPreview.summary?.locked || 0}; files {naturalPreview.summary?.files || 0}.
              {naturalPreview.blockers?.length ? ` Blockers: ${naturalPreview.blockers.join('; ')}` : ''}
            </div>
            <pre style={{ padding: 10, maxHeight: 260, overflow: 'auto', color: '#d1d5db', background: '#050505', borderRadius: 8, fontSize: 11 }}>
              {JSON.stringify({ plans: naturalPreview.plans, locked: naturalPreview.locked, targets: naturalPreview.targets }, null, 2)}
            </pre>
          </div>
        )}
      </section>

      <section style={{ ...card, borderColor: 'rgba(239, 68, 68, .45)' }}>
        <h2 style={{ color: '#fca5a5', fontSize: 17, margin: '0 0 10px' }}>Selective revert</h2>
        <p style={muted}>Only exact Natural Fit-managed XML subtrees are removed. Any external edit causes a fail-loud refusal.</p>
        <input style={input} value={revertRom} onChange={(event) => setRevertRom(event.target.value)} placeholder="ROM for one-game revert" />
        <div style={{ display: 'flex', flexWrap: 'wrap', gap: 8, marginTop: 10 }}>
          <button className="led-panel__preset-btn" disabled={Boolean(busy)} onClick={() => revertFit('game')}>Revert One Game</button>
          <button className="led-panel__preset-btn" disabled={Boolean(busy)} onClick={() => revertFit('all')}>Revert All Managed Games</button>
        </div>
      </section>
    </div>
  )
}
