import { useApp } from '../App'
import { useEffect } from 'react'

function formatBytes(bytes) {
  if (bytes >= 1024 ** 4) return `${(bytes / 1024 ** 4).toFixed(1)} TB`
  if (bytes >= 1024 ** 3) return `${(bytes / 1024 ** 3).toFixed(1)} GB`
  return `${bytes} B`
}

export default function Confirm() {
  const { drives, selectedTarget, healthCheck, setHealthCheck, goToScreen, setCurrentScreen } = useApp()
  const source = drives.source

  // Simulate health check running on mount
  useEffect(() => {
    setHealthCheck({ smart: null, sectors: null, temperature: null })
    const timers = [
      setTimeout(() => setHealthCheck(h => ({ ...h, smart: 'pass' })), 1200),
      setTimeout(() => setHealthCheck(h => ({ ...h, sectors: 'pass' })), 2200),
      setTimeout(() => setHealthCheck(h => ({ ...h, temperature: 'pass' })), 3000),
    ]
    return () => timers.forEach(clearTimeout)
  }, [setHealthCheck])

  const allPassed = healthCheck.smart === 'pass' &&
                    healthCheck.sectors === 'pass' &&
                    healthCheck.temperature === 'pass'

  const isUsb2 = selectedTarget?.busType === 'USB2'

  function renderStatus(value) {
    if (value === null) return <span className="font-mono" style={{ color: 'var(--yellow)', fontWeight: 900, fontSize: '0.875rem' }}>[ ··· ]</span>
    if (value === 'pass') return <span className="font-mono" style={{ color: 'var(--teal-bright, #00ffd9)', fontWeight: 900, fontSize: '0.875rem' }}>[ PASS ]</span>
    return <span className="font-mono" style={{ color: 'var(--red)', fontWeight: 900, fontSize: '0.875rem' }}>[ FAIL ]</span>
  }

  return (
    <div style={{ maxWidth: '56rem', margin: '0 auto' }}>
      {/* Header */}
      <div style={{ textAlign: 'center', marginBottom: '2.5rem' }}>
        <h1 className="font-headline uppercase tracking-tighter" style={{
          fontWeight: 900, fontSize: '5rem', lineHeight: 1,
          color: '#fff', marginBottom: '1rem',
        }}>VERIFY_TARGET</h1>
        <p className="font-mono uppercase" style={{
          fontSize: '0.75rem', letterSpacing: '0.1em',
          color: 'var(--yellow)',
        }}>System ready for clone initiation</p>
      </div>

      <div style={{ display: 'flex', flexDirection: 'column', gap: '2rem' }}>
        {/* Source → Destination Card */}
        <div className="neo-card" style={{
          backgroundColor: 'var(--cream)', color: 'var(--primary)', padding: '2rem',
        }}>
          <div style={{
            display: 'flex', justifyContent: 'space-between', alignItems: 'center',
          }}>
            {/* Source */}
            <div style={{ flex: 1 }}>
              <div className="font-mono uppercase" style={{
                fontSize: '0.625rem', opacity: 0.6, letterSpacing: '0.1em', marginBottom: '0.25rem',
              }}>SOURCE_PATH</div>
              <div className="font-headline" style={{ fontWeight: 900, fontSize: '1.75rem', textTransform: 'uppercase' }}>
                Golden Master ({source.driveLetter})
              </div>
              <div style={{ display: 'flex', alignItems: 'center', gap: '0.5rem', marginTop: '0.75rem' }}>
                <span className="badge badge--connection font-mono">SATA_SSD</span>
                <span className="font-mono" style={{
                  fontSize: '0.75rem', fontWeight: 700,
                  borderLeft: '2px solid rgba(26,26,26,0.2)', paddingLeft: '0.5rem',
                }}>READY</span>
              </div>
            </div>

            {/* Arrow */}
            <span className="material-symbols-outlined" style={{
              fontSize: '3rem', color: 'var(--red)',
            }}>double_arrow</span>

            {/* Destination */}
            <div style={{ flex: 1, textAlign: 'right' }}>
              <div className="font-mono uppercase" style={{
                fontSize: '0.625rem', opacity: 0.6, letterSpacing: '0.1em', marginBottom: '0.25rem',
              }}>DESTINATION_HARDWARE</div>
              <div className="font-headline" style={{ fontWeight: 900, fontSize: '1.75rem', textTransform: 'uppercase' }}>
                {selectedTarget?.model || selectedTarget?.label}
              </div>
              <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'flex-end', gap: '0.5rem', marginTop: '0.75rem' }}>
                <span className="font-mono" style={{
                  fontSize: '0.75rem', fontWeight: 700,
                  borderRight: '2px solid rgba(26,26,26,0.2)', paddingRight: '0.5rem',
                }}>{selectedTarget?.busDetail}</span>
                <span className="badge badge--speed font-mono">{selectedTarget?.speed}</span>
              </div>
            </div>
          </div>
        </div>

        <div style={{ display: 'grid', gridTemplateColumns: '7fr 5fr', gap: '2rem' }}>
          {/* Health Check Card */}
          <div className="neo-card" style={{
            backgroundColor: 'var(--primary)', padding: '2rem',
            borderColor: 'var(--yellow)',
          }}>
            <div style={{ display: 'flex', alignItems: 'center', gap: '0.75rem', marginBottom: '2rem' }}>
              <span className="material-symbols-outlined" style={{ color: 'var(--yellow)', fontSize: '2rem' }}>health_and_safety</span>
              <h2 className="font-headline uppercase" style={{ color: '#fff', fontWeight: 900, fontSize: '1.125rem', letterSpacing: '-0.03em' }}>
                PRE-CLONE_HEALTH_CHECK
              </h2>
            </div>

            <div className="font-mono" style={{ color: '#fff' }}>
              <div style={{
                display: 'flex', justifyContent: 'space-between', alignItems: 'center',
                padding: '0.75rem 0', borderBottom: '2px solid rgba(255,255,255,0.1)',
              }}>
                <span style={{ fontSize: '0.875rem' }}>SMART Status</span>
                {renderStatus(healthCheck.smart)}
              </div>
              <div style={{
                display: 'flex', justifyContent: 'space-between', alignItems: 'center',
                padding: '0.75rem 0', borderBottom: '2px solid rgba(255,255,255,0.1)',
              }}>
                <span style={{ fontSize: '0.875rem' }}>Reallocated Sectors</span>
                <span style={{ display: 'flex', alignItems: 'center', gap: '0.5rem' }}>
                  {healthCheck.sectors === 'pass' && <span className="font-mono" style={{ color: '#00ffd9', fontWeight: 900, fontSize: '0.875rem' }}>[ 000 ]</span>}
                  {renderStatus(healthCheck.sectors)}
                </span>
              </div>
              <div style={{
                display: 'flex', justifyContent: 'space-between', alignItems: 'center',
                padding: '0.75rem 0',
              }}>
                <span style={{ fontSize: '0.875rem' }}>Drive Temperature</span>
                <span style={{ display: 'flex', alignItems: 'center', gap: '0.5rem' }}>
                  {healthCheck.temperature === 'pass' && <span className="font-mono" style={{ color: '#00ffd9', fontWeight: 900, fontSize: '0.875rem' }}>[ 32°C ]</span>}
                  {renderStatus(healthCheck.temperature)}
                </span>
              </div>
            </div>
          </div>

          {/* Execution Params Card */}
          <div className="neo-card" style={{
            backgroundColor: 'var(--blue)', padding: '2rem', color: '#fff',
          }}>
            <h2 className="font-headline uppercase" style={{
              fontWeight: 900, fontSize: '0.75rem', letterSpacing: '0.1em',
              opacity: 0.8, marginBottom: '1.5rem',
            }}>EXECUTION_PARAMS</h2>

            <div className="font-mono" style={{
              backgroundColor: 'rgba(0,0,0,0.4)',
              padding: '1.25rem', fontSize: '0.75rem', lineHeight: 2,
              border: '2px solid rgba(255,255,255,0.2)',
            }}>
              <p style={{ fontWeight: 700, color: 'rgba(255,255,255,0.9)' }}>&gt; robocopy /MIR /MT:16</p>
              <p>&gt; threads: 16_max</p>
              <p>&gt; retry: 3_wait: 5s</p>
              <p>&gt; log: fleet_cloner.txt</p>
            </div>
          </div>
        </div>

        {/* USB 2.0 Warning (conditional) */}
        {isUsb2 && (
          <div className="neo-card" style={{
            backgroundColor: '#f0a030', padding: '1.5rem',
            borderColor: 'var(--primary)',
          }}>
            <p className="font-mono uppercase" style={{
              fontSize: '0.75rem', fontWeight: 700, textAlign: 'center',
              color: 'var(--primary)',
            }}>
              ⚠ WARNING: DESTINATION DRIVE CONNECTED VIA USB 2.0 — EXPECTED TRANSFER SPEED ~30 MB/s. ESTIMATED TIME: 7+ HOURS. CONSIDER USING A USB 3.0 ENCLOSURE OR DIRECT SATA CONNECTION.
            </p>
          </div>
        )}

        {/* Critical Warning */}
        <div style={{
          padding: '1.5rem', border: '4px solid var(--red)',
          backgroundColor: 'rgba(230, 59, 46, 0.1)',
        }}>
          <p className="font-mono uppercase" style={{
            fontSize: '0.6875rem', fontWeight: 700, textAlign: 'center',
            color: 'var(--red)', letterSpacing: '-0.02em', lineHeight: 1.4,
          }}>
            CRITICAL: This operation will mirror all files from source to destination using robocopy /MIR /MT:16. All existing data on the destination drive will be overwritten. Proceed with extreme caution.
          </p>
        </div>
      </div>

      {/* Footer Bar */}
      <div className="footer-bar" style={{
        backgroundColor: 'var(--primary)',
        borderColor: 'rgba(255,255,255,0.15)',
        left: '16rem',
      }}>
        <span className="font-mono" style={{
          fontSize: '0.625rem', fontWeight: 900, letterSpacing: '0.1em',
          color: 'var(--yellow)', textTransform: 'uppercase',
        }}>
          SYSTEM_STATUS: {allPassed ? 'READY_FOR_DEPLOYMENT' : 'CHECKING...'}
        </span>

        <div style={{ display: 'flex', gap: '1rem' }}>
          <button
            className="neo-button neo-button--secondary"
            onClick={() => setCurrentScreen(1)}
            style={{ padding: '0.75rem 2.5rem' }}
          >← BACK</button>
          <button
            className="neo-button neo-button--primary"
            onClick={() => allPassed && goToScreen(3)}
            style={{
              padding: '0.75rem 4rem',
              opacity: allPassed ? 1 : 0.4,
              cursor: allPassed ? 'pointer' : 'not-allowed',
            }}
          >
            BEGIN CLONE
          </button>
        </div>
      </div>
    </div>
  )
}
