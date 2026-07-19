import { useApp } from '../App'
import { useState, useEffect, useRef } from 'react'

function formatBytes(bytes) {
  if (bytes >= 1024 ** 4) return `${(bytes / 1024 ** 4).toFixed(1)} TB`
  if (bytes >= 1024 ** 3) return `${(bytes / 1024 ** 3).toFixed(1)} GB`
  return `${(bytes / 1024 ** 2).toFixed(0)} MB`
}

function formatTime(seconds) {
  const h = Math.floor(seconds / 3600).toString().padStart(2, '0')
  const m = Math.floor((seconds % 3600) / 60).toString().padStart(2, '0')
  const s = Math.floor(seconds % 60).toString().padStart(2, '0')
  return `${h}:${m}:${s}`
}

export default function Clone() {
  const { drives, selectedTarget, cloneStatus, setCloneStatus, cloneProgress, setCloneProgress, setCurrentScreen } = useApp()
  const source = drives.source
  const [logLines, setLogLines] = useState([])
  const [verifyProgress, setVerifyProgress] = useState({ step: 0, total: 3, results: [] })
  const logRef = useRef(null)

  // Simulate clone progress for demo
  useEffect(() => {
    if (cloneStatus !== 'idle') return
    setCloneStatus('running')

    const totalBytes = source.used
    const totalFiles = 187432
    let elapsed = 0

    const interval = setInterval(() => {
      elapsed += 1
      const speed = 380 + Math.random() * 80 // 380-460 MB/s
      const speedBytes = speed * 1024 * 1024
      const transferred = Math.min(speedBytes * elapsed, totalBytes)
      const percent = Math.min((transferred / totalBytes) * 100, 100)
      const remainingBytes = totalBytes - transferred
      const eta = remainingBytes / speedBytes
      const filesTransferred = Math.floor((percent / 100) * totalFiles)

      setCloneProgress({
        percent: Math.floor(percent),
        speed: Math.floor(speed),
        eta: formatTime(Math.max(0, eta)),
        bytesTransferred: transferred,
        totalBytes: totalBytes,
        filesTransferred,
        totalFiles,
      })

      // Simulate log lines
      if (elapsed % 3 === 0) {
        const sampleFiles = [
          '/sys/roms/mame/sf2.zip',
          '/sys/roms/mame/dkong.zip',
          '/sys/emulators/retroarch/cores/mame_libretro.dll',
          '/media/artwork/marquees/pacman.png',
          '/sys/roms/snes/smw.sfc',
          '/sys/config/retroarch.cfg',
        ]
        const file = sampleFiles[Math.floor(Math.random() * sampleFiles.length)]
        setLogLines(prev => [...prev.slice(-50), `> Transferring: ${file} ...`])
      }
      if (elapsed % 7 === 0) {
        setLogLines(prev => [...prev.slice(-50), `> Integrity check: PASS`])
      }

      if (percent >= 100) {
        clearInterval(interval)
        setCloneStatus('complete')
      }
    }, 500)

    setLogLines([
      '# Initializing stream...',
      '# Handshake confirmed.',
      '> Block 442,109 written successfully',
      '> Integrity check: PASS',
      '> Sector mapping active [ID: 8829]',
    ])

    return () => clearInterval(interval)
  }, [cloneStatus, setCloneStatus, setCloneProgress, source.used])

  // Auto-scroll log
  useEffect(() => {
    if (logRef.current) {
      logRef.current.scrollTop = logRef.current.scrollHeight
    }
  }, [logLines])

  // Simulate verification
  function runVerification() {
    setCloneStatus('verifying')
    const steps = [
      { label: 'File Count Match', result: '187,432 / 187,432' },
      { label: 'Total Size Match', result: '842.1 GB / 842.1 GB' },
      { label: 'Hash Spot-Check (500 files)', result: '500 / 500 MATCH' },
    ]

    steps.forEach((step, i) => {
      setTimeout(() => {
        setVerifyProgress(prev => ({
          step: i + 1,
          total: 3,
          results: [...prev.results, { ...step, status: 'pass' }],
        }))
        if (i === steps.length - 1) {
          setTimeout(() => setCloneStatus('verified'), 800)
        }
      }, (i + 1) * 1500)
    })
  }

  const isRunning = cloneStatus === 'running'
  const isComplete = cloneStatus === 'complete'
  const isVerifying = cloneStatus === 'verifying'
  const isVerified = cloneStatus === 'verified'

  return (
    <div style={{ maxWidth: '72rem', margin: '0 auto' }}>
      {/* Header */}
      <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'flex-end', marginBottom: '2rem' }}>
        <div>
          <h1 className="font-headline uppercase tracking-tighter" style={{
            fontWeight: 900, fontSize: '3.5rem', lineHeight: 1,
          }}>
            Status: {isRunning ? 'Cloning' : isComplete ? 'Complete' : isVerifying ? 'Verifying' : 'Verified ✓'}
          </h1>
          <p className="font-headline" style={{
            fontWeight: 700, fontSize: '1.125rem', marginTop: '0.5rem',
            display: 'flex', alignItems: 'center', gap: '0.5rem',
          }}>
            <span style={{
              backgroundColor: 'var(--primary)', color: 'var(--cream)',
              padding: '0.125rem 0.5rem', fontSize: '0.875rem',
            }}>SESSION_092</span>
            <span style={{ opacity: 0.6, fontSize: '0.75rem' }}>ENCRYPTED_STREAM_ACTIVE</span>
          </p>
        </div>
        {isRunning && (
          <button className="neo-button neo-button--danger" style={{ padding: '0.5rem 1.5rem' }}>
            Abort Clone
          </button>
        )}
      </div>

      <div style={{ display: 'grid', gridTemplateColumns: '8fr 4fr', gap: '1.5rem' }}>
        {/* === Progress Panel === */}
        <div className="neo-card" style={{ backgroundColor: 'var(--white)', padding: '2rem' }}>
          <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'flex-start', marginBottom: '3rem' }}>
            <div>
              <span className="font-headline uppercase" style={{ fontWeight: 900, fontSize: '0.75rem', opacity: 0.5 }}>
                Operation Progress
              </span>
              <div className="font-headline" style={{ fontWeight: 900, fontSize: '6rem', lineHeight: 1 }}>
                {cloneProgress.percent}<span style={{ fontSize: '2.5rem', opacity: 0.3 }}>%</span>
              </div>
            </div>
            <div style={{ textAlign: 'right' }}>
              <span className="font-headline uppercase" style={{ fontWeight: 900, fontSize: '0.75rem', opacity: 0.5 }}>
                Time Remaining
              </span>
              <div className="font-headline" style={{
                fontWeight: 900, fontSize: '2.5rem', lineHeight: 1,
                color: 'var(--blue)', marginTop: '0.5rem',
              }}>{cloneProgress.eta}</div>
            </div>
          </div>

          {/* Teal Progress Bar */}
          <div className="progress-bar">
            <div className="progress-bar__fill" style={{ width: `${cloneProgress.percent}%` }} />
            <div className="progress-bar__grid">
              {[...Array(9)].map((_, i) => <div key={i} />)}
            </div>
          </div>

          <div className="font-headline" style={{
            display: 'flex', justifyContent: 'space-between',
            marginTop: '1rem', fontWeight: 900, fontSize: '0.6875rem', textTransform: 'uppercase',
          }}>
            <span>Buffer Health: 98.2%</span>
            <span>Transferring: {formatBytes(cloneProgress.bytesTransferred)} / {formatBytes(cloneProgress.totalBytes)}</span>
          </div>
          <div className="font-mono" style={{
            fontSize: '0.625rem', opacity: 0.5, marginTop: '0.25rem', textAlign: 'right',
          }}>
            Files: {cloneProgress.filesTransferred.toLocaleString()} / {cloneProgress.totalFiles.toLocaleString()}
          </div>
        </div>

        {/* === Speed Gauge === */}
        <div className="neo-card" style={{
          backgroundColor: 'var(--yellow)', padding: '2rem',
          display: 'flex', flexDirection: 'column', justifyContent: 'center', alignItems: 'center',
          textAlign: 'center',
        }}>
          <span className="font-headline uppercase" style={{ fontWeight: 900, fontSize: '0.75rem', marginBottom: '1rem' }}>
            Current Speed
          </span>
          <span className="font-headline" style={{ fontWeight: 900, fontSize: '4.5rem', lineHeight: 1 }}>
            {isRunning ? cloneProgress.speed : '—'}
          </span>
          <span className="font-headline" style={{ fontWeight: 900, fontSize: '1.5rem', opacity: 0.5 }}>MB/S</span>

          {/* Mini bar graph */}
          <div style={{ display: 'flex', gap: '3px', width: '100%', height: '2rem', marginTop: '2rem' }}>
            {[...Array(8)].map((_, i) => {
              const filled = isRunning ? i < Math.floor(cloneProgress.speed / 60) : 0
              return (
                <div key={i} style={{
                  flex: 1,
                  backgroundColor: filled ? 'var(--primary)' : 'rgba(26,26,26,0.15)',
                  transition: 'background-color 0.3s',
                }} />
              )
            })}
          </div>
        </div>

        {/* === Source → Target Link === */}
        <div className="neo-card" style={{
          gridColumn: '1 / -1',
          backgroundColor: 'var(--cream-high)', padding: '1.5rem',
        }}>
          <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', gap: '2rem' }}>
            {/* Source */}
            <div style={{
              flex: 1, backgroundColor: 'var(--cream)',
              border: '4px solid var(--primary)', padding: '1rem',
              display: 'flex', alignItems: 'center', gap: '1rem',
            }}>
              <div style={{
                width: '3rem', height: '3rem', backgroundColor: 'var(--primary)',
                display: 'flex', alignItems: 'center', justifyContent: 'center',
              }}>
                <span className="material-symbols-outlined" style={{ color: 'var(--cream)', fontSize: '1.5rem' }}>database</span>
              </div>
              <div>
                <div className="font-headline uppercase" style={{ fontWeight: 900, fontSize: '0.625rem', opacity: 0.5 }}>Source_Drive</div>
                <div className="font-headline" style={{ fontWeight: 700, fontSize: '1.125rem' }}>GOLDEN_MASTER ({source.driveLetter})</div>
              </div>
            </div>

            {/* Sync Arrow */}
            <div style={{ position: 'relative', display: 'flex', alignItems: 'center' }}>
              <div style={{
                width: '6rem', height: '3px', backgroundColor: 'var(--primary)',
              }} />
              <div style={{
                width: '12px', height: '12px',
                backgroundColor: 'var(--primary)',
                transform: 'rotate(45deg)',
                position: 'absolute', right: '-4px',
              }} />
              <span className="font-headline" style={{
                position: 'absolute', top: '-1rem',
                left: '50%', transform: 'translateX(-50%)',
                fontWeight: 900, fontSize: '0.5rem',
                backgroundColor: 'var(--cream-high)', padding: '0 0.5rem',
              }}>SYNC</span>
            </div>

            {/* Target */}
            <div style={{
              flex: 1, backgroundColor: 'var(--cream)',
              border: '4px solid var(--primary)', padding: '1rem',
              display: 'flex', alignItems: 'center', gap: '1rem',
            }}>
              <div style={{
                width: '3rem', height: '3rem', backgroundColor: 'var(--blue)',
                display: 'flex', alignItems: 'center', justifyContent: 'center',
              }}>
                <span className="material-symbols-outlined" style={{ color: '#fff', fontSize: '1.5rem' }}>settings_backup_restore</span>
              </div>
              <div>
                <div className="font-headline uppercase" style={{ fontWeight: 900, fontSize: '0.625rem', opacity: 0.5 }}>Target_Drive</div>
                <div className="font-headline" style={{ fontWeight: 700, fontSize: '1.125rem' }}>{selectedTarget?.label} ({selectedTarget?.driveLetter})</div>
              </div>
            </div>
          </div>
        </div>

        {/* === Process Log === */}
        <div style={{ gridColumn: '1 / span 1' }}>
          <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: '0.5rem' }}>
            <h3 className="font-headline uppercase" style={{ fontWeight: 900 }}>Process Log</h3>
            <div style={{ display: 'flex', alignItems: 'center', gap: '0.5rem' }}>
              <span className="font-headline uppercase" style={{ fontSize: '0.75rem', fontWeight: 700 }}>Live Output</span>
              <div style={{
                width: '2.5rem', height: '1.5rem',
                backgroundColor: 'var(--cream-highest)', border: '2px solid var(--primary)',
                position: 'relative',
              }}>
                <div style={{
                  width: '1rem', height: '1rem',
                  backgroundColor: 'var(--primary)',
                  position: 'absolute', right: '2px', top: '2px',
                }} />
              </div>
            </div>
          </div>
          <div
            ref={logRef}
            className="terminal-log neo-card"
            style={{ height: '12rem' }}
          >
            {logLines.map((line, i) => (
              <div key={i} className={line.startsWith('#') ? 'line-dim' : ''}>
                {line}
              </div>
            ))}
            {isRunning && (
              <div style={{ display: 'flex', alignItems: 'center', gap: '0.5rem' }}>
                <span className="cursor-blink" />
                <span>&gt; Monitoring IO stream...</span>
              </div>
            )}
          </div>
        </div>

        {/* === Completion / Verification Panel === */}
        <div className="neo-card" style={{
          gridColumn: '2 / span 1',
          padding: '2rem',
          display: 'flex', flexDirection: 'column',
          alignItems: 'center', justifyContent: 'center',
          textAlign: 'center',
          backgroundColor: 'var(--cream)',
          borderStyle: isRunning ? 'dashed' : 'solid',
          opacity: isRunning ? 0.4 : 1,
          filter: isRunning ? 'grayscale(1)' : 'none',
          transition: 'all 0.5s ease',
        }}>
          {/* Clone Complete State */}
          {(isRunning || isComplete) && (
            <>
              <div style={{
                width: '5rem', height: '5rem',
                border: `6px solid ${isComplete ? 'var(--teal)' : 'var(--primary)'}`,
                borderRadius: '50%',
                display: 'flex', alignItems: 'center', justifyContent: 'center',
                marginBottom: '1rem',
              }}>
                <span className="material-symbols-outlined" style={{
                  fontSize: '3rem', fontWeight: 900,
                  color: isComplete ? 'var(--teal)' : 'var(--primary)',
                }}>check</span>
              </div>
              <h3 className="font-headline uppercase" style={{ fontWeight: 900, fontSize: '1.5rem' }}>
                Clone Complete
              </h3>
              <p className="font-body" style={{ fontSize: '0.875rem', marginTop: '0.5rem', opacity: 0.6 }}>
                {isRunning ? 'Verification Pending (Automatic)' : 'Clone finished successfully'}
              </p>
              {isComplete && (
                <div style={{ marginTop: '1.5rem', display: 'flex', flexDirection: 'column', gap: '0.5rem', width: '100%' }}>
                  <button
                    className="neo-button neo-button--primary"
                    onClick={runVerification}
                    style={{ padding: '0.75rem 1.5rem', width: '100%' }}
                  >RUN VERIFICATION</button>
                  <button className="neo-button neo-button--secondary" style={{ padding: '0.5rem 1rem', width: '100%', fontSize: '0.75rem' }}>
                    SAVE REPORT
                  </button>
                </div>
              )}
            </>
          )}

          {/* Verification State */}
          {(isVerifying || isVerified) && (
            <>
              <h3 className="font-headline uppercase" style={{
                fontWeight: 900, fontSize: '1.125rem', marginBottom: '1.5rem',
                color: isVerified ? 'var(--teal)' : 'var(--primary)',
              }}>
                {isVerified ? '✓ VERIFICATION PASSED' : 'VERIFYING...'}
              </h3>
              <div style={{ width: '100%', textAlign: 'left' }}>
                {verifyProgress.results.map((r, i) => (
                  <div key={i} className="font-mono" style={{
                    display: 'flex', justifyContent: 'space-between',
                    padding: '0.5rem 0', borderBottom: '2px solid rgba(26,26,26,0.1)',
                    fontSize: '0.75rem',
                  }}>
                    <span>{r.label}</span>
                    <span style={{ color: 'var(--teal)', fontWeight: 700 }}>{r.result}</span>
                  </div>
                ))}
              </div>
              {isVerified && (
                <div style={{ marginTop: '1.5rem', display: 'flex', flexDirection: 'column', gap: '0.5rem', width: '100%' }}>
                  <button className="neo-button neo-button--secondary" style={{ padding: '0.5rem 1rem', width: '100%', fontSize: '0.75rem' }}>
                    SAVE VERIFICATION REPORT
                  </button>
                  <button
                    className="neo-button neo-button--primary"
                    onClick={() => {
                      setCloneStatus('idle')
                      setCurrentScreen(1)
                    }}
                    style={{ padding: '0.75rem 1.5rem', width: '100%' }}
                  >CLONE ANOTHER DRIVE</button>
                </div>
              )}
            </>
          )}
        </div>
      </div>
    </div>
  )
}
