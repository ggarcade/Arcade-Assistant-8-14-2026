import React, { useCallback, useEffect, useMemo, useState } from 'react'
import {
  applyCabinetLayoutIntent,
  applyNaturalFit,
  applySharedLegend,
  cancelLEDCabinetMarry,
  confirmLEDCabinetMarryInput,
  finishLEDCabinetMarry,
  getCabinetCoordinationStatus,
  getLEDCabinetMarryStatus,
  getNaturalFitStatus,
  getSharedLegendStatus,
  previewCabinetLayoutIntent,
  previewLEDCabinetMarry,
  previewNaturalFit,
  previewSharedLegend,
  revertCabinetLayoutReceipt,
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
const inputStyle = {
  padding: '9px 11px',
  color: '#e5e7eb',
  background: '#111827',
  border: '1px solid #374151',
  borderRadius: 8,
}

const errorText = (error) => {
  const detail = error?.payload?.detail
  if (typeof detail === 'string') return detail
  if (detail?.message) return detail.message
  return error?.message || error?.error || 'Operation failed'
}

const prettyControl = (value) => String(value || '')
  .replace(/^p(\d+)\./i, 'Player $1 ')
  .replace('button', 'button ')

const logicalAction = (control) => {
  const match = /^p([1-4])\.(button([1-8])|start|coin)$/i.exec(control)
  if (!match) return null
  const player = Number(match[1])
  if (match[2].startsWith('button')) return `P${player}_BUTTON${match[3]}`
  return `${match[2].toUpperCase()}${player}`
}

const actionPlayer = (action) => Number(
  /^P([1-4])_/.exec(action)?.[1]
  || /([1-4])$/.exec(action)?.[1]
  || 1
)

const defaultAssignments = (players) => {
  const rows = []
  for (let player = 1; player <= players; player += 1) {
    for (let button = 1; button <= 4; button += 1) {
      rows.push({
        action: `P${player}_BUTTON${button}`,
        control: `p${player}.button${button}`,
        color: '',
        voice: `Player ${player} button ${button}`,
      })
    }
  }
  return rows
}

const safeIntentId = (value) => String(value || 'layout')
  .toLowerCase()
  .replace(/[^a-z0-9._-]+/g, '-')
  .replace(/^-+|-+$/g, '')
  .slice(0, 80) || 'layout'

export default function NaturalFitTab({
  showToast,
  onOpenCalibration,
  onClose,
  onSpeak,
  designerButtons = {},
  cabinetPlayerCount = 2,
  resolveTargetGame,
}) {
  const initialPlayerCount = cabinetPlayerCount >= 4 ? 4 : 2
  const [naturalStatus, setNaturalStatus] = useState(null)
  const [marryStatus, setMarryStatus] = useState(null)
  const [marryPreview, setMarryPreview] = useState(null)
  const [sharedLegendStatus, setSharedLegendStatus] = useState(null)
  const [sharedLegendPreview, setSharedLegendPreview] = useState(null)
  const [coordinationStatus, setCoordinationStatus] = useState(null)
  const [coordinationPreview, setCoordinationPreview] = useState(null)
  const [lastReceiptId, setLastReceiptId] = useState('')
  const [rom, setRom] = useState('')
  const [mode, setMode] = useState('lighting_only')
  const [playerCount, setPlayerCount] = useState(initialPlayerCount)
  const [assignments, setAssignments] = useState(
    () => defaultAssignments(initialPlayerCount)
  )
  const [busy, setBusy] = useState('')
  const [lastError, setLastError] = useState('')
  const [announcement, setAnnouncement] = useState('')

  const announce = useCallback((message, spokenMessage = message) => {
    setAnnouncement(message)
    if (spokenMessage && onSpeak) {
      Promise.resolve(onSpeak(spokenMessage)).catch((error) => {
        showToast?.(`Voice guidance unavailable: ${error.message}`, 'warning')
      })
    }
  }, [onSpeak, showToast])

  const refresh = useCallback(async ({ quiet = false } = {}) => {
    try {
      const [natural, marry, sharedLegend, coordination] = await Promise.all([
        getNaturalFitStatus(),
        getLEDCabinetMarryStatus(),
        getSharedLegendStatus(),
        getCabinetCoordinationStatus(),
      ])
      setNaturalStatus(natural)
      setMarryStatus(marry)
      setSharedLegendStatus(sharedLegend)
      setCoordinationStatus(coordination)
      setLastError('')
    } catch (error) {
      const message = errorText(error)
      setLastError(message)
      if (!quiet) showToast?.(`Cabinet coordination status failed: ${message}`, 'error')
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
      const readable = result?.display_text || successMessage
      const audible = result?.spoken_text || readable
      if (readable) {
        showToast?.(readable, 'success')
        announce(readable, audible)
      }
      return result
    } catch (error) {
      const message = errorText(error)
      setLastError(message)
      showToast?.(`${label} failed: ${message}`, 'error')
      announce(`${label} failed. ${message}`)
      return null
    } finally {
      setBusy('')
    }
  }, [announce, showToast])

  const saved = marryStatus?.saved || naturalStatus?.cabinet_bindings
  const calibrationReady = Boolean(saved?.calibration_proof?.ready)
  const capture = marryStatus?.captured_input
  const isSessionActive = ['waiting', 'complete'].includes(marryStatus?.status)
  const targetedRepairReady = (
    saved?.repair_scope === 'targeted'
    && Array.isArray(saved?.changed_controls)
    && saved.changed_controls.length > 0
  )

  const startMarry = async (targetedRepair = false) => {
    const result = await operate(
      targetedRepair ? 'Start targeted cabinet repair' : 'Start full cabinet marry pass',
      () => startLEDCabinetMarry({ targetedRepair }),
      targetedRepair
        ? 'Targeted repair started. Press only the listed physical controls.'
        : 'Cabinet marry pass started. Press the prompted physical control.'
    )
    if (result) {
      setMarryStatus(result)
      setMarryPreview(null)
    }
  }

  const inspectMarry = async () => {
    const result = await operate(
      'Preview cabinet evidence',
      previewLEDCabinetMarry,
      'Cabinet evidence previewed.'
    )
    if (result) setMarryPreview(result)
  }

  const finishMarry = async () => {
    if (!window.confirm('Save this cabinet evidence? Controller Chuck and LED Blinky calibration remain unchanged.')) return
    const result = await operate('Save cabinet evidence', finishLEDCabinetMarry, 'Cabinet evidence saved.')
    if (result) {
      setMarryPreview(null)
      await refresh({ quiet: true })
    }
  }

  const inspectSharedLegend = async () => {
    const result = await operate(
      'Preview shared legend repair',
      previewSharedLegend,
      'Shared legend preview complete.'
    )
    if (result) setSharedLegendPreview(result)
  }

  const commitSharedLegend = async () => {
    if (!window.confirm('Apply this reviewed shared-legend repair and restart only the verified LEDBlinky resident?')) return
    const result = await operate(
      'Apply shared legend repair',
      () => applySharedLegend(sharedLegendPreview.preview_id),
      'Shared legend repaired and verified.'
    )
    if (result) {
      setSharedLegendPreview(null)
      await refresh({ quiet: true })
    }
  }

  const updateAssignment = (index, field, value) => {
    setAssignments((current) => current.map((row, rowIndex) => (
      rowIndex === index ? { ...row, [field]: value } : row
    )))
    setCoordinationPreview(null)
  }

  const changePlayerCount = (value) => {
    const next = Number(value)
    setPlayerCount(next)
    setAssignments(defaultAssignments(next))
    setCoordinationPreview(null)
  }

  const usableAssignments = useMemo(
    () => assignments.filter((row) => row.action && row.control),
    [assignments]
  )

  const buildIntent = () => {
    const normalizedRom = String(rom || '').trim().toLowerCase()
    if (!normalizedRom) throw new Error('Choose a ROM before previewing the layout.')
    return {
      schema_version: 'cabinet_layout_intent.v1',
      intent_id: safeIntentId(`${normalizedRom}-${mode}`),
      mode,
      player_count: playerCount,
      scope: { platform: 'Arcade', roms: [normalizedRom] },
      assignments: usableAssignments,
    }
  }

  const useCurrentDesigner = async () => {
    await operate('Read current designer layout', async () => {
      const game = await resolveTargetGame?.()
      const targetRom = game?.rom_name || game?.rom
      if (!targetRom) throw new Error('The selected game has no ROM name.')
      const rows = Object.entries(designerButtons)
        .map(([control, value]) => ({
          action: logicalAction(control),
          control: String(control).toLowerCase(),
          color: typeof value === 'string' ? value : value?.color || '',
          voice: prettyControl(control),
        }))
        .filter((row) => row.action)
        .filter((row) => actionPlayer(row.action) <= playerCount)
        .filter((row) => !/^P[34]_BUTTON([5-8])$/.test(row.action))
      if (!rows.length) throw new Error('The designer has no portable player controls.')
      setRom(String(targetRom).toLowerCase())
      setMode('lighting_only')
      setAssignments(rows)
      setCoordinationPreview(null)
      return {
        display_text: `Loaded ${rows.length} logical controls from the current designer for ${targetRom}.`,
        spoken_text: `Designer layout loaded for ${game?.title || targetRom}.`,
      }
    })
  }

  const previewCoordination = async () => {
    let intent
    try {
      intent = buildIntent()
    } catch (error) {
      setLastError(error.message)
      announce(error.message)
      return
    }
    const result = await operate(
      'Preview cabinet layout',
      () => previewCabinetLayoutIntent(intent)
    )
    if (result) setCoordinationPreview(result)
  }

  const applyCoordination = async () => {
    if (!coordinationPreview?.ready) return
    if (!window.confirm('Apply this exact reviewed layout to the owner-separated Chuck and Blinky files?')) return
    const result = await operate(
      'Apply cabinet layout',
      () => applyCabinetLayoutIntent({
        previewId: coordinationPreview.preview_id,
        previewDigest: coordinationPreview.preview_digest,
        idempotencyKey: `ui-${coordinationPreview.preview_digest}`,
      })
    )
    if (result) {
      setLastReceiptId(result.receipt_id || '')
      setCoordinationPreview(null)
      await refresh({ quiet: true })
    }
  }

  const revertCoordination = async () => {
    if (!lastReceiptId || !window.confirm('Revert the exact last layout receipt?')) return
    const result = await operate(
      'Revert cabinet layout',
      () => revertCabinetLayoutReceipt(lastReceiptId)
    )
    if (result) {
      setLastReceiptId('')
      await refresh({ quiet: true })
    }
  }

  const previewPreset = async (presetId, label) => {
    const result = await operate(`Preview ${label}`, () => previewNaturalFit({ presetId }))
    if (!result?.ready || !window.confirm(`Apply the reviewed ${label} preset?`)) return
    await operate(`Apply ${label}`, () => applyNaturalFit(result.preview_id), `${label} applied transactionally.`)
    await refresh({ quiet: true })
  }

  return (
    <div style={{ padding: 24, display: 'flex', flexDirection: 'column', gap: 18 }}>
      <div aria-live="polite" aria-atomic="true" style={{ ...muted, minHeight: 20 }}>{announcement}</div>
      {lastError && (
        <div role="alert" style={{ padding: 12, borderRadius: 8, color: '#fecaca', background: 'rgba(127, 29, 29, .35)', border: '1px solid #ef4444' }}>{lastError}</div>
      )}

      <section style={card}>
        <div style={{ display: 'flex', justifyContent: 'space-between', gap: 12 }}>
          <div>
            <h2 style={{ color: '#c4b5fd', fontSize: 19, margin: '0 0 8px' }}>Cabinet Coordination</h2>
            <p style={muted}>
              Controller Chuck remains the input authority. LED Blinky remains the lighting authority.
              This layer carries only portable logical game intent between them.
            </p>
          </div>
          <button className="led-panel__preset-btn" onClick={onClose}>Close</button>
        </div>
        <div role="status" style={{ ...muted, color: coordinationStatus?.ready ? '#86efac' : '#fbbf24' }}>
          {coordinationStatus?.display_text || 'Checking cabinet coordination...'}
          {' '}Topology: {coordinationStatus?.player_mode?.toUpperCase() || 'unproven'}.
          {coordinationStatus?.recovery_required ? ' Interrupted transaction recovery is required.' : ''}
        </div>
        {coordinationStatus?.chuck_lane_capabilities && (
          <div style={{ ...muted, marginTop: 10 }}>
            <strong style={{ color: '#ddd6fe' }}>End-to-end lanes:</strong>
            {' '}MAME supported;
            {' '}MAME Gamepad and Supermodel deferred until their neutral per-game adapters are proven;
            {' '}Model 2 blocked until its native binary control format has hardware proof.
          </div>
        )}
      </section>

      <section style={card}>
        <h2 style={{ color: '#c4b5fd', fontSize: 17, margin: '0 0 10px' }}>1. Prove this cabinet</h2>
        <p style={muted}>
          Calibration proves the LED board. The marry pass attests those lights to Controller Chuck&apos;s
          already-working inputs. Neither pass rewrites the other board&apos;s calibration.
        </p>
        <div style={{ ...muted, marginBottom: 10 }}>
          LED calibration: {calibrationReady ? 'confirmed' : 'required'}.
          {' '}Cabinet evidence: {saved?.ready ? 'ready' : saved?.repair_scope || 'not created'}.
        </div>
        {targetedRepairReady && (
          <div style={{ ...muted, color: '#fbbf24', marginBottom: 10 }}>
            Targeted repair available: {saved.changed_controls.map(prettyControl).join(', ')}.
          </div>
        )}
        {!isSessionActive ? (
          <div style={{ display: 'flex', flexWrap: 'wrap', gap: 8 }}>
            <button className="led-panel__preset-btn" onClick={onOpenCalibration}>Open LED Calibration</button>
            {targetedRepairReady && (
              <button className="led-panel__preset-btn led-panel__preset-btn--active" disabled={Boolean(busy)} onClick={() => startMarry(true)}>Repair Only Changed Controls</button>
            )}
            <button className="led-panel__preset-btn" disabled={!calibrationReady || Boolean(busy)} onClick={() => startMarry(false)}>Start Full Cabinet Marry</button>
          </div>
        ) : (
          <div style={{ display: 'flex', flexDirection: 'column', gap: 10 }}>
            <strong style={{ color: '#f5f3ff' }}>
              {marryStatus.status === 'complete' ? 'All required controls captured. Preview before saving.' : `Now press: ${prettyControl(marryStatus.current_control)}`}
            </strong>
            <span style={muted}>{marryStatus.prompt}</span>
            <span style={muted}>
              {marryStatus.repair_mode === 'targeted' ? `${marryStatus.total_controls} changed control(s) in this repair.` : `${marryStatus.total_controls} controls in the full pass.`}
            </span>
            {capture && (
              <div style={{ ...muted, color: capture.source_matches_cabinet === false ? '#fca5a5' : '#86efac' }}>
                Heard {capture.keycode} from {capture.device_identity?.name || capture.device_id || 'the proven cabinet encoder'}.
              </div>
            )}
            <div style={{ display: 'flex', flexWrap: 'wrap', gap: 8 }}>
              {marryStatus.status === 'waiting' && (
                <>
                  <button className="led-panel__preset-btn led-panel__preset-btn--active" disabled={!capture || Boolean(busy)} onClick={async () => {
                    const result = await operate('Confirm physical input', confirmLEDCabinetMarryInput, 'Physical input confirmed.')
                    if (result) setMarryStatus(result)
                  }}>Confirm Heard Input</button>
                  <button className="led-panel__preset-btn" disabled={Boolean(busy)} onClick={async () => {
                    const result = await operate('Skip physical input', skipLEDCabinetMarryInput, 'Control skipped.')
                    if (result) setMarryStatus(result)
                  }}>Skip</button>
                </>
              )}
              <button className="led-panel__preset-btn" disabled={Boolean(busy)} onClick={inspectMarry}>Preview Evidence</button>
              <button className="led-panel__preset-btn" disabled={Boolean(busy)} onClick={async () => {
                const result = await operate('Cancel cabinet marry', cancelLEDCabinetMarry, 'Cabinet marry cancelled without saving.')
                if (result) setMarryStatus(result)
              }}>Cancel</button>
              {marryPreview?.ready_to_finish && (
                <button className="led-panel__preset-btn led-panel__preset-btn--active" disabled={Boolean(busy)} onClick={finishMarry}>Confirm and Save Evidence</button>
              )}
            </div>
          </div>
        )}
      </section>

      <section style={card}>
        <h2 style={{ color: '#c4b5fd', fontSize: 17, margin: '0 0 10px' }}>2. Verify the shared legend</h2>
        <p style={muted}>
          This compares LEDBlinky&apos;s physical port names with Chuck&apos;s active controller profile.
          It never writes Controller Chuck&apos;s controls.json.
        </p>
        <div style={{ ...muted, color: sharedLegendStatus?.ready ? '#86efac' : '#fbbf24', marginBottom: 10 }}>
          {sharedLegendStatus?.ready ? 'Shared legend synchronized.' : sharedLegendStatus?.status || 'Not checked.'}
        </div>
        <button className="led-panel__preset-btn" disabled={Boolean(busy)} onClick={inspectSharedLegend}>Preview Shared Legend</button>
        {sharedLegendPreview?.has_changes && (
          <button style={{ marginLeft: 8 }} className="led-panel__preset-btn led-panel__preset-btn--active" disabled={Boolean(busy)} onClick={commitSharedLegend}>Confirm Shared Legend Repair</button>
        )}
      </section>

      <section style={card}>
        <h2 style={{ color: '#c4b5fd', fontSize: 17, margin: '0 0 10px' }}>3. Build one portable game layout</h2>
        <p style={muted}>
          Lighting Only changes LEDBlinky&apos;s game lighting. Gameplay + Lighting also compiles a per-game
          MAME override from Chuck&apos;s current inputs. Base calibration files never change.
        </p>
        <div style={{ display: 'flex', flexWrap: 'wrap', gap: 8, marginBottom: 12 }}>
          <button className="led-panel__preset-btn" disabled={Boolean(busy)} onClick={useCurrentDesigner}>Use Current Designer</button>
          <input aria-label="ROM name" style={{ ...inputStyle, minWidth: 180 }} value={rom} onChange={(event) => {
            setRom(event.target.value)
            setCoordinationPreview(null)
          }} placeholder="ROM name, for example galaga" />
          <select aria-label="Coordination mode" style={inputStyle} value={mode} onChange={(event) => {
            setMode(event.target.value)
            setCoordinationPreview(null)
          }}>
            <option value="lighting_only">Lighting Only</option>
            <option value="gameplay_and_lighting">Gameplay + Lighting</option>
          </select>
          <select aria-label="Player count" style={inputStyle} value={playerCount} onChange={(event) => changePlayerCount(event.target.value)}>
            <option value={1}>1 Player</option>
            <option value={2}>2 Players</option>
            {cabinetPlayerCount >= 4 && <option value={3}>3 Players</option>}
            {cabinetPlayerCount >= 4 && <option value={4}>4 Players</option>}
          </select>
        </div>
        <div style={{ display: 'grid', gap: 8, maxHeight: 330, overflow: 'auto' }}>
          {usableAssignments.map((row, index) => {
            const player = actionPlayer(row.action)
            const maxButton = player <= 2 ? 8 : 4
            return (
              <div key={row.action} style={{ display: 'grid', gridTemplateColumns: 'minmax(140px, 1fr) minmax(170px, 1fr) 90px', gap: 8, alignItems: 'center' }}>
                <span style={muted}>{row.action.replaceAll('_', ' ')}</span>
                <select aria-label={`${row.action} physical control`} style={inputStyle} value={row.control} onChange={(event) => updateAssignment(index, 'control', event.target.value)}>
                  {Array.from({ length: maxButton }, (_, buttonIndex) => {
                    const control = `p${player}.button${buttonIndex + 1}`
                    return <option key={control} value={control}>{prettyControl(control)}</option>
                  })}
                </select>
                <input aria-label={`${row.action} color`} style={{ ...inputStyle, width: 90 }} value={row.color} onChange={(event) => updateAssignment(index, 'color', event.target.value)} placeholder="Color" />
              </div>
            )
          })}
        </div>
        <div style={{ display: 'flex', flexWrap: 'wrap', gap: 8, marginTop: 12 }}>
          <button className="led-panel__preset-btn" disabled={Boolean(busy)} onClick={previewCoordination}>Preview Owner-Separated Changes</button>
          {coordinationPreview?.ready && (
            <button className="led-panel__preset-btn led-panel__preset-btn--active" disabled={Boolean(busy)} onClick={applyCoordination}>Confirm Exact Apply</button>
          )}
          {lastReceiptId && (
            <button className="led-panel__preset-btn" disabled={Boolean(busy)} onClick={revertCoordination}>Revert Last Receipt</button>
          )}
        </div>
        {coordinationPreview && (
          <div role="status" style={{ ...muted, marginTop: 10, color: coordinationPreview.ready ? '#86efac' : '#fca5a5' }}>
            {coordinationPreview.display_text}
            {' '}Chuck files: {coordinationPreview.changes_by_owner?.controller_chuck?.length || 0}.
            {' '}Blinky files: {coordinationPreview.changes_by_owner?.led_blinky?.length || 0}.
            {coordinationPreview.blockers?.length ? ` Blockers: ${coordinationPreview.blockers.join('; ')}` : ''}
          </div>
        )}
      </section>

      <section style={card}>
        <h2 style={{ color: '#c4b5fd', fontSize: 17, margin: '0 0 10px' }}>Proven appliance presets</h2>
        <p style={muted}>
          These server-owned layouts use the same evidence gates and transactional activation.
          {' '}Neo Geo MVS places A/B/C/D four-across on the lower row — buttons 4, 5, 6, and 8
          with the red, yellow, green, and blue legend, for both players.
        </p>
        <div style={{ display: 'flex', flexWrap: 'wrap', gap: 8 }}>
          <button className="led-panel__preset-btn" disabled={Boolean(busy)} onClick={() => previewPreset('neo_geo_mvs_4568', 'Neo Geo 4/5/6/8')}>Preview Neo Geo 4/5/6/8</button>
          <button className="led-panel__preset-btn" disabled={Boolean(busy)} onClick={() => previewPreset('missile_command_568', 'Missile Command 5/6/8')}>Preview Missile Command 5/6/8</button>
        </div>
      </section>
    </div>
  )
}
