import React, { useCallback, useEffect, useRef, useState } from 'react'
import { shouldBypassStartupGate } from './StartupGate'

// Cabinet-side "Not enrolled" gate. Renders full-screen when the cabinet has no
// valid scoped identity/vault, offering a single field for the short one-time
// enrollment code. Everything else (publishable key, redeem, vault write,
// heartbeats) happens server-side. Never asks for a key, token, or URL.

const STATUS_ENDPOINT = '/api/enrollment/status'
const REDEEM_ENDPOINT = '/api/enrollment/redeem'
const POLL_INTERVAL_MS = 5000

const styles = {
  shell: {
    minHeight: '100vh',
    display: 'flex',
    alignItems: 'center',
    justifyContent: 'center',
    padding: '24px',
    background: '#0a0e1a',
    color: '#f5ffe0',
    fontFamily: "'Orbitron', 'Segoe UI', sans-serif",
  },
  panel: {
    width: 'min(560px, 100%)',
    border: '1px solid rgba(200, 255, 0, 0.34)',
    borderRadius: 8,
    padding: '28px',
    background: 'rgba(6, 13, 24, 0.92)',
    boxShadow: '0 0 34px rgba(80, 255, 210, 0.16)',
  },
  eyebrow: {
    marginBottom: 12,
    color: '#8fffea',
    fontSize: 12,
    letterSpacing: 0,
    textTransform: 'uppercase',
  },
  title: {
    margin: '0 0 16px',
    color: '#c8ff00',
    fontSize: 30,
    lineHeight: 1.15,
  },
  body: {
    margin: '0 0 20px',
    color: '#d9e7d0',
    fontFamily: "'Segoe UI', sans-serif",
    fontSize: 16,
    lineHeight: 1.45,
  },
  label: {
    display: 'block',
    margin: '0 0 8px',
    color: '#a6fff5',
    fontFamily: "'Segoe UI', sans-serif",
    fontSize: 13,
    textTransform: 'uppercase',
    letterSpacing: 1,
  },
  inputRow: {
    display: 'flex',
    gap: 12,
    alignItems: 'stretch',
    flexWrap: 'wrap',
  },
  input: {
    flex: '1 1 240px',
    minWidth: 0,
    border: '1px solid rgba(143, 255, 234, 0.4)',
    borderRadius: 6,
    background: 'rgba(3, 8, 16, 0.9)',
    color: '#f5ffe0',
    fontFamily: "'Orbitron', 'Segoe UI', monospace",
    fontSize: 20,
    letterSpacing: 2,
    padding: '12px 14px',
    textTransform: 'uppercase',
  },
  button: {
    border: '1px solid rgba(200, 255, 0, 0.72)',
    borderRadius: 6,
    background: '#c8ff00',
    color: '#07111f',
    cursor: 'pointer',
    fontFamily: "'Orbitron', 'Segoe UI', sans-serif",
    fontSize: 14,
    fontWeight: 700,
    padding: '12px 22px',
    textTransform: 'uppercase',
  },
  buttonDisabled: {
    opacity: 0.5,
    cursor: 'not-allowed',
  },
  statusRow: {
    display: 'flex',
    alignItems: 'center',
    gap: 14,
    marginBottom: 6,
  },
  spinner: {
    width: 28,
    height: 28,
    borderRadius: '50%',
    border: '3px solid rgba(200, 255, 0, 0.18)',
    borderTopColor: '#c8ff00',
    animation: 'aa-enroll-spin 1.1s linear infinite',
    flex: '0 0 auto',
  },
  notice: {
    margin: '16px 0 0',
    color: '#8fffea',
    fontFamily: "'Segoe UI', sans-serif",
    fontSize: 14,
  },
  error: {
    margin: '16px 0 0',
    border: '1px solid rgba(255, 80, 132, 0.5)',
    borderRadius: 6,
    padding: '10px 12px',
    color: '#ffc2d5',
    background: 'rgba(255, 80, 132, 0.1)',
    fontFamily: "'Segoe UI', sans-serif",
    fontSize: 14,
    lineHeight: 1.4,
  },
  footer: {
    marginTop: 22,
    color: '#7f8ca0',
    fontFamily: "'Segoe UI', sans-serif",
    fontSize: 12,
  },
  retryButton: {
    marginTop: 20,
    border: '1px solid rgba(143, 255, 234, 0.6)',
    borderRadius: 6,
    background: 'transparent',
    color: '#8fffea',
    cursor: 'pointer',
    fontFamily: "'Orbitron', 'Segoe UI', sans-serif",
    fontSize: 13,
    fontWeight: 700,
    padding: '9px 16px',
    textTransform: 'uppercase',
  },
}

function GateShell({ children }) {
  return (
    <div style={styles.shell} role="status" aria-live="polite">
      <style>
        {'@keyframes aa-enroll-spin { from { transform: rotate(0deg); } to { transform: rotate(360deg); } }'}
      </style>
      <section style={styles.panel} aria-label="Cabinet enrollment">
        {children}
      </section>
    </div>
  )
}

function EnrollmentGate({ children }) {
  const bypass = shouldBypassStartupGate()
  const [phase, setPhase] = useState('resolving') // resolving | not_enrolled | enrolled
  const [deviceName, setDeviceName] = useState('')
  const [code, setCode] = useState('')
  const [submitting, setSubmitting] = useState(false)
  const [error, setError] = useState(null)
  const [notice, setNotice] = useState(null)
  const [probeError, setProbeError] = useState(false)
  const mountedRef = useRef(false)

  const checkStatus = useCallback(async () => {
    try {
      const res = await fetch(STATUS_ENDPOINT, { cache: 'no-store', headers: { Accept: 'application/json' } })
      if (!res.ok) throw new Error(`status ${res.status}`)
      const data = await res.json()
      if (!mountedRef.current) return true
      setProbeError(false)
      setDeviceName(data?.device_name || '')
      setPhase(data?.enrolled ? 'enrolled' : 'not_enrolled')
      return true
    } catch (err) {
      if (!mountedRef.current) return false
      // Keep resolving/polling rather than false-blocking or false-opening.
      setProbeError(true)
      return false
    }
  }, [])

  useEffect(() => {
    if (bypass) return undefined
    mountedRef.current = true
    checkStatus()
    return () => {
      mountedRef.current = false
    }
  }, [bypass, checkStatus])

  // Keep polling while unresolved or waiting at the gate, so an enroll (here or
  // out-of-band) advances the cabinet without a manual reload.
  useEffect(() => {
    if (bypass || phase === 'enrolled') return undefined
    const id = window.setInterval(checkStatus, POLL_INTERVAL_MS)
    return () => window.clearInterval(id)
  }, [bypass, phase, checkStatus])

  const onEnroll = useCallback(async () => {
    const trimmed = code.trim()
    if (!trimmed || submitting) return
    setSubmitting(true)
    setError(null)
    setNotice('Enrolling…')
    try {
      const res = await fetch(REDEEM_ENDPOINT, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json', 'x-scope': 'config' },
        body: JSON.stringify({ code: trimmed }),
      })
      const data = await res.json().catch(() => ({}))
      if (res.ok && data?.enrolled) {
        setNotice('Enrolled ✓ — starting cabinet…')
        setCode('')
        await checkStatus()
        setPhase('enrolled')
        return
      }
      const detail = (data && data.detail) || data
      setError((detail && detail.message) || 'Enrollment could not be completed. Try again.')
      setNotice(null)
    } catch (err) {
      setError("Couldn't reach G&G. Check the connection and try again.")
      setNotice(null)
    } finally {
      if (mountedRef.current) setSubmitting(false)
    }
  }, [code, submitting, checkStatus])

  if (bypass || phase === 'enrolled') return children

  if (phase === 'resolving') {
    return (
      <GateShell>
        <div style={styles.eyebrow}>G&amp;G Arcade</div>
        <div style={styles.statusRow}>
          <div style={styles.spinner} aria-hidden="true" />
          <p style={styles.body}>Checking enrollment&hellip;</p>
        </div>
        {probeError && (
          <button type="button" style={styles.retryButton} onClick={checkStatus}>
            Retry
          </button>
        )}
      </GateShell>
    )
  }

  const enrollDisabled = submitting || !code.trim()
  return (
    <GateShell>
      <div style={styles.eyebrow}>G&amp;G Arcade &mdash; Cabinet Setup</div>
      <h1 style={styles.title}>Not enrolled</h1>
      <p style={styles.body}>
        This cabinet isn&rsquo;t linked to G&amp;G Arcade yet. Enter the one-time enrollment code from the desk.
      </p>
      <label style={styles.label} htmlFor="aa-enrollment-code">Enrollment code</label>
      <div style={styles.inputRow}>
        <input
          id="aa-enrollment-code"
          style={styles.input}
          value={code}
          onChange={(e) => setCode(e.target.value)}
          onKeyDown={(e) => { if (e.key === 'Enter') onEnroll() }}
          placeholder="XXXX-XXXX"
          autoFocus
          maxLength={64}
          autoComplete="off"
          spellCheck={false}
          disabled={submitting}
          aria-label="Enrollment code"
        />
        <button
          type="button"
          style={enrollDisabled ? { ...styles.button, ...styles.buttonDisabled } : styles.button}
          onClick={onEnroll}
          disabled={enrollDisabled}
        >
          {submitting ? 'Enrolling…' : 'Enroll'}
        </button>
      </div>
      {notice && <p style={styles.notice}>{notice}</p>}
      {error && <p style={styles.error} role="alert">{error}</p>}
      <div style={styles.footer}>Cabinet: {deviceName || 'this cabinet'}</div>
    </GateShell>
  )
}

export default EnrollmentGate
