import React, { useCallback, useEffect, useRef, useState } from 'react'

// Permanent, operator-facing enrollment surface.
//
// Unlike the full-screen EnrollmentGate (which only appears when the cabinet has
// no valid vault), this modal is reachable AT ANY TIME so an operator can paste
// a re-issued / recovery enrollment code without wiping the vault. It calls the
// exact same server-side path (/api/enrollment/redeem: publishable key + code
// only). It never asks for, shows, or stores a key, token, or URL.

const STATUS_ENDPOINT = '/api/enrollment/status'
const REDEEM_ENDPOINT = '/api/enrollment/redeem'

const styles = {
  overlay: {
    position: 'fixed',
    inset: 0,
    zIndex: 12000,
    display: 'flex',
    alignItems: 'center',
    justifyContent: 'center',
    padding: 24,
    background: 'rgba(4, 8, 14, 0.74)',
    backdropFilter: 'blur(2px)',
  },
  panel: {
    width: 'min(520px, 100%)',
    border: '1px solid rgba(200, 255, 0, 0.34)',
    borderRadius: 8,
    padding: 26,
    background: 'rgba(6, 13, 24, 0.98)',
    boxShadow: '0 0 34px rgba(80, 255, 210, 0.16)',
    color: '#f5ffe0',
    fontFamily: "'Orbitron', 'Segoe UI', sans-serif",
  },
  headerRow: {
    display: 'flex',
    alignItems: 'flex-start',
    justifyContent: 'space-between',
    gap: 12,
  },
  eyebrow: {
    marginBottom: 6,
    color: '#8fffea',
    fontSize: 12,
    textTransform: 'uppercase',
  },
  title: {
    margin: '0 0 12px',
    color: '#c8ff00',
    fontSize: 24,
    lineHeight: 1.15,
  },
  close: {
    flex: '0 0 auto',
    width: 34,
    height: 34,
    borderRadius: 999,
    border: '1px solid rgba(143, 255, 234, 0.5)',
    background: 'transparent',
    color: '#a6fff5',
    fontSize: 22,
    lineHeight: '30px',
    cursor: 'pointer',
  },
  body: {
    margin: '0 0 12px',
    color: '#d9e7d0',
    fontFamily: "'Segoe UI', sans-serif",
    fontSize: 15,
    lineHeight: 1.45,
  },
  context: {
    margin: '0 0 16px',
    padding: '8px 10px',
    border: '1px solid rgba(143, 255, 234, 0.25)',
    borderRadius: 6,
    background: 'rgba(143, 255, 234, 0.06)',
    color: '#a6fff5',
    fontFamily: "'Segoe UI', sans-serif",
    fontSize: 13,
    lineHeight: 1.4,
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
    flex: '1 1 220px',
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
    marginTop: 20,
    color: '#7f8ca0',
    fontFamily: "'Segoe UI', sans-serif",
    fontSize: 12,
  },
}

export default function EnrollmentCodeModal({ open, onClose, onEnrolled }) {
  const [code, setCode] = useState('')
  const [submitting, setSubmitting] = useState(false)
  const [error, setError] = useState(null)
  const [notice, setNotice] = useState(null)
  const [status, setStatus] = useState(null)
  const inputRef = useRef(null)
  const mountedRef = useRef(false)

  useEffect(() => {
    mountedRef.current = true
    return () => { mountedRef.current = false }
  }, [])

  // Load current (non-secret) enrollment context each time the modal opens.
  useEffect(() => {
    if (!open) return undefined
    setError(null)
    setNotice(null)
    setCode('')
    setStatus(null)
    let active = true
    ;(async () => {
      try {
        const res = await fetch(STATUS_ENDPOINT, { cache: 'no-store', headers: { Accept: 'application/json' } })
        if (!res.ok) return
        const data = await res.json()
        if (active) setStatus(data)
      } catch {
        // Context is optional; never block the operator from entering a code.
      }
    })()
    const focusTimer = window.setTimeout(() => { try { inputRef.current?.focus() } catch { /* noop */ } }, 40)
    return () => { active = false; window.clearTimeout(focusTimer) }
  }, [open])

  // Escape closes the modal (unless a redeem is in flight).
  useEffect(() => {
    if (!open) return undefined
    const onKey = (e) => { if (e.key === 'Escape' && !submitting) onClose?.() }
    window.addEventListener('keydown', onKey)
    return () => window.removeEventListener('keydown', onKey)
  }, [open, submitting, onClose])

  const onRedeem = useCallback(async () => {
    const trimmed = code.trim()
    if (!trimmed || submitting) return
    setSubmitting(true)
    setError(null)
    setNotice('Redeeming…')
    try {
      const res = await fetch(REDEEM_ENDPOINT, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json', 'x-scope': 'config' },
        body: JSON.stringify({ code: trimmed }),
      })
      const data = await res.json().catch(() => ({}))
      if (res.ok && data?.enrolled) {
        setNotice('Enrolled ✓ — this cabinet is now linked.')
        setCode('')
        if (onEnrolled) onEnrolled(data)
        return
      }
      const detail = (data && data.detail) || data
      setError((detail && detail.message) || 'Enrollment could not be completed. Try again.')
      setNotice(null)
    } catch {
      setError("Couldn't reach G&G. Check the connection and try again.")
      setNotice(null)
    } finally {
      if (mountedRef.current) setSubmitting(false)
    }
  }, [code, submitting, onEnrolled])

  if (!open) return null

  const disabled = submitting || !code.trim()
  const enrolledName = status?.device_name || ''
  const isEnrolled = !!status?.enrolled

  return (
    <div
      style={styles.overlay}
      role="dialog"
      aria-modal="true"
      aria-label="Cabinet enrollment"
      onMouseDown={(e) => { if (e.target === e.currentTarget && !submitting) onClose?.() }}
    >
      <section style={styles.panel}>
        <div style={styles.headerRow}>
          <div>
            <div style={styles.eyebrow}>G&amp;G Arcade &mdash; Cabinet</div>
            <h2 style={styles.title}>Cabinet Enrollment</h2>
          </div>
          <button type="button" style={styles.close} onClick={() => onClose?.()} aria-label="Close" disabled={submitting}>
            &times;
          </button>
        </div>
        <p style={styles.body}>
          Paste the one-time enrollment code issued at the desk to link (or re-link) this cabinet to G&amp;G Arcade.
        </p>
        {status && (
          <p style={styles.context}>
            {isEnrolled
              ? <>Currently enrolled{enrolledName ? <> as <strong>{enrolledName}</strong></> : null}. Entering a new code re-links this cabinet without wiping anything first.</>
              : <>This cabinet is <strong>not enrolled</strong> yet.</>}
          </p>
        )}
        <label style={styles.label} htmlFor="aa-reenroll-code">Enrollment code</label>
        <div style={styles.inputRow}>
          <input
            id="aa-reenroll-code"
            ref={inputRef}
            style={styles.input}
            value={code}
            onChange={(e) => setCode(e.target.value)}
            onKeyDown={(e) => { if (e.key === 'Enter') onRedeem() }}
            placeholder="XXXX-XXXX"
            maxLength={64}
            autoComplete="off"
            spellCheck={false}
            disabled={submitting}
            aria-label="Enrollment code"
          />
          <button
            type="button"
            style={disabled ? { ...styles.button, ...styles.buttonDisabled } : styles.button}
            onClick={onRedeem}
            disabled={disabled}
          >
            {submitting ? 'Redeeming…' : 'Redeem'}
          </button>
        </div>
        {notice && <p style={styles.notice}>{notice}</p>}
        {error && <p style={styles.error} role="alert">{error}</p>}
        <div style={styles.footer}>The code is entered by a person. No keys or tokens are shown or stored here.</div>
      </section>
    </div>
  )
}
