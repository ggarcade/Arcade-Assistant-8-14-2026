import { useApp } from '../App'

function formatBytes(bytes) {
  if (bytes >= 1024 ** 4) return `${(bytes / 1024 ** 4).toFixed(1)} TB`
  if (bytes >= 1024 ** 3) return `${(bytes / 1024 ** 3).toFixed(1)} GB`
  if (bytes >= 1024 ** 2) return `${(bytes / 1024 ** 2).toFixed(0)} MB`
  return `${bytes} B`
}

function getBusColor(busType) {
  switch (busType) {
    case 'SATA': case 'NVMe': return 'var(--teal)'
    case 'USB3': return 'var(--teal)'
    case 'USB2': return '#f0a030'
    default: return 'var(--primary)'
  }
}

function getBusLabel(busType) {
  switch (busType) {
    case 'SATA': return 'SATA_SSD'
    case 'NVMe': return 'NVMe'
    case 'USB3': return 'USB_3.x'
    case 'USB2': return 'USB_2.0 ⚠'
    default: return busType
  }
}

function getBusIcon(busType) {
  switch (busType) {
    case 'USB2': case 'USB3': return 'usb'
    case 'SATA': case 'NVMe': return 'hard_drive_2'
    default: return 'hard_drive'
  }
}

export default function DriveSelect() {
  const { drives, selectedTarget, setSelectedTarget, goToScreen, refreshDrives } = useApp()
  if (!drives) return null
  const { source, targets } = drives

  if (!source) {
    return (
      <div style={{ maxWidth: '80rem', margin: '0 auto', color: '#fff', textAlign: 'center', paddingTop: '4rem' }}>
        <h1 className="font-headline" style={{ fontSize: '2rem', marginBottom: '1rem' }}>NO SOURCE DRIVE DETECTED</h1>
        <p className="font-mono" style={{ opacity: 0.6, marginBottom: '2rem' }}>Connect W: drive (Golden Master) and click Refresh</p>
        <button className="neo-button neo-button--primary" onClick={refreshDrives} style={{ padding: '0.75rem 2rem' }}>
          <span className="material-symbols-outlined" style={{ fontSize: '1.25rem' }}>refresh</span>
          REFRESH DRIVES
        </button>
      </div>
    )
  }

  const usedPercent = ((source.used / source.capacity) * 100).toFixed(0)

  return (
    <div style={{ maxWidth: '80rem', margin: '0 auto' }}>
      {/* Header */}
      <h1 className="font-headline uppercase tracking-tighter" style={{
        fontWeight: 900, fontSize: '4rem', lineHeight: 1, marginBottom: '0.5rem',
      }}>DRIVE SELECTION</h1>
      <p className="font-mono uppercase" style={{
        fontSize: '0.75rem', opacity: 0.6, letterSpacing: '0.05em', marginBottom: '3rem',
      }}>Initialize cloning sequence: identify source and designate destination.</p>

      <div style={{ display: 'grid', gridTemplateColumns: '1fr 40px 1fr', gap: '2rem', alignItems: 'start' }}>
        {/* === LEFT: Source Master === */}
        <div>
          <div style={{ display: 'flex', alignItems: 'center', gap: '0.5rem', marginBottom: '1.5rem' }}>
            <span className="material-symbols-outlined" style={{ color: 'var(--red)', fontSize: '1.25rem' }}>lock</span>
            <h2 className="font-headline uppercase" style={{ fontWeight: 900, fontSize: '1.125rem' }}>Source Master</h2>
          </div>

          {/* Golden Master Card */}
          <div className="neo-card source-gradient" style={{ padding: '2rem', color: '#fff', position: 'relative' }}>
            {/* LOCKED Badge */}
            <div style={{
              position: 'absolute', top: '1rem', right: '1rem',
              backgroundColor: 'var(--red)', color: '#fff',
              fontFamily: 'var(--font-mono)', fontWeight: 700, fontSize: '0.625rem',
              padding: '0.25rem 0.5rem', textTransform: 'uppercase',
            }}>LOCKED</div>

            {/* Drive icon */}
            <div style={{
              position: 'absolute', top: '1.5rem', right: '4rem',
              opacity: 0.5,
            }}>
              <span className="material-symbols-outlined" style={{ fontSize: '2.5rem' }}>hard_drive_2</span>
            </div>

            {/* Title */}
            <h3 className="font-headline" style={{
              fontWeight: 900, fontSize: '1.75rem', textTransform: 'uppercase',
              letterSpacing: '-0.03em', marginBottom: '0.25rem',
            }}>GOLDEN MASTER</h3>
            <p className="font-mono" style={{ fontSize: '0.75rem', opacity: 0.6, marginBottom: '1.5rem' }}>
              VOLUME_ID: {source.volumeId}
            </p>

            {/* Drive Path + Size */}
            <div style={{
              display: 'flex', justifyContent: 'space-between', marginBottom: '0.75rem',
            }}>
              <span className="font-mono" style={{ fontSize: '0.875rem', fontWeight: 700 }}>
                DRIVE PATH: {source.path}
              </span>
              <span className="font-mono" style={{ fontSize: '0.875rem', fontWeight: 700 }}>
                {formatBytes(source.used)} / {formatBytes(source.capacity)}
              </span>
            </div>

            {/* Capacity Bar */}
            <div style={{
              width: '100%', height: '1.5rem',
              background: 'rgba(255,255,255,0.1)',
              overflow: 'hidden',
              position: 'relative',
            }}>
              <div style={{
                width: `${usedPercent}%`,
                height: '100%',
                background: 'linear-gradient(90deg, #0055ff 0%, #00aaff 100%)',
              }} />
              {/* Grid lines */}
              <div style={{
                position: 'absolute', inset: 0,
                display: 'grid', gridTemplateColumns: 'repeat(8, 1fr)',
                pointerEvents: 'none',
              }}>
                {[...Array(7)].map((_, i) => (
                  <div key={i} style={{ borderRight: '2px solid rgba(255,255,255,0.1)' }} />
                ))}
              </div>
            </div>

            {/* Legend */}
            <div style={{
              display: 'flex', gap: '1.5rem', marginTop: '0.75rem',
            }}>
              <span className="font-mono" style={{ fontSize: '0.625rem', display: 'flex', alignItems: 'center', gap: '0.3rem' }}>
                <span style={{ width: 8, height: 8, backgroundColor: '#0055ff', display: 'inline-block' }}></span>
                SYSTEM_FILES
              </span>
              <span className="font-mono" style={{ fontSize: '0.625rem', display: 'flex', alignItems: 'center', gap: '0.3rem' }}>
                <span style={{ width: 8, height: 8, backgroundColor: '#f0a030', display: 'inline-block' }}></span>
                MEDIA_ASSETS
              </span>
            </div>
          </div>

          {/* Source Status Info */}
          <div className="neo-card-sm" style={{
            backgroundColor: 'var(--cream)',
            padding: '1rem 1.5rem', marginTop: '1rem',
          }}>
            <div className="font-mono" style={{ fontSize: '0.75rem' }}>
              <div style={{ display: 'flex', justifyContent: 'space-between', marginBottom: '0.25rem' }}>
                <span>STATUS:</span>
                <span style={{ color: 'var(--teal)', fontWeight: 700 }}>{source.status}</span>
              </div>
              <div style={{ display: 'flex', justifyContent: 'space-between', marginBottom: '0.25rem' }}>
                <span>FILESYSTEM:</span>
                <span style={{ fontWeight: 700 }}>{source.filesystem}</span>
              </div>
              <div style={{ display: 'flex', justifyContent: 'space-between' }}>
                <span>INTEGRITY:</span>
                <span style={{ fontWeight: 700 }}>{source.integrity}%</span>
              </div>
            </div>
          </div>
        </div>

        {/* Arrow */}
        <div style={{
          display: 'flex', alignItems: 'center', justifyContent: 'center',
          paddingTop: '8rem',
        }}>
          <span className="material-symbols-outlined" style={{
            fontSize: '2rem', opacity: 0.3,
          }}>chevron_right</span>
        </div>

        {/* === RIGHT: Target Drives === */}
        <div>
          <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', marginBottom: '1.5rem' }}>
            <div style={{ display: 'flex', alignItems: 'center', gap: '0.5rem' }}>
              <span className="material-symbols-outlined" style={{ color: 'var(--teal)', fontSize: '1.25rem' }}>adjust</span>
              <h2 className="font-headline uppercase" style={{ fontWeight: 900, fontSize: '1.125rem' }}>Target Drives</h2>
            </div>
            <span className="badge badge--drives font-mono">{targets.length} DRIVES FOUND</span>
          </div>

          <div style={{ display: 'flex', flexDirection: 'column', gap: '1rem' }}>
            {targets.map((drive) => {
              const isSelected = selectedTarget?.id === drive.id
              const available = drive.capacity - drive.used
              const capacityPercent = (drive.used / drive.capacity) * 100
              const canSelect = drive.sufficient

              return (
                <div
                  key={drive.id}
                  className="neo-card"
                  onClick={() => canSelect && setSelectedTarget(drive)}
                  style={{
                    padding: '1.25rem 1.5rem',
                    cursor: canSelect ? 'pointer' : 'not-allowed',
                    backgroundColor: isSelected ? 'var(--yellow)' : 'var(--white)',
                    opacity: canSelect ? 1 : 0.7,
                    transition: 'all 0.15s ease',
                  }}
                >
                  <div style={{ display: 'flex', alignItems: 'center', gap: '1rem' }}>
                    {/* Drive icon */}
                    <span className="material-symbols-outlined" style={{
                      fontSize: '2rem',
                      backgroundColor: 'var(--primary)',
                      color: isSelected ? 'var(--yellow)' : '#fff',
                      padding: '0.5rem',
                    }}>{getBusIcon(drive.busType)}</span>

                    {/* Drive info */}
                    <div style={{ flex: 1 }}>
                      <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'baseline' }}>
                        <span className="font-headline" style={{
                          fontWeight: 900, fontSize: '1.125rem', textTransform: 'uppercase',
                        }}>{drive.label}</span>
                        <span className="font-mono" style={{
                          fontWeight: 700, fontSize: '1.25rem', opacity: 0.5,
                        }}>{drive.driveLetter}</span>
                      </div>

                      {/* Capacity bar */}
                      <div className="capacity-bar" style={{ marginTop: '0.5rem' }}>
                        <div
                          className={`capacity-bar__fill ${drive.sufficient ? 'capacity-bar__fill--muted' : 'capacity-bar__fill--red'}`}
                          style={{ width: `${capacityPercent}%` }}
                        />
                      </div>

                      <div style={{
                        display: 'flex', justifyContent: 'space-between', marginTop: '0.25rem',
                      }}>
                        <span className="font-mono" style={{ fontSize: '0.625rem', textTransform: 'uppercase' }}>
                          CAPACITY: {formatBytes(drive.capacity)}
                        </span>
                        <span className="font-mono" style={{
                          fontSize: '0.625rem', textTransform: 'uppercase',
                          color: drive.sufficient ? 'inherit' : 'var(--red)',
                          fontWeight: drive.sufficient ? 400 : 700,
                        }}>
                          {drive.sufficient ? `AVAILABLE: ${formatBytes(available)}` : 'INSUFFICIENT SPACE'}
                        </span>
                      </div>
                    </div>

                    {/* Connection quality badge */}
                    {isSelected && (
                      <span className="material-symbols-outlined" style={{
                        color: 'var(--teal)', fontSize: '1.5rem',
                      }}>check_circle</span>
                    )}
                  </div>
                </div>
              )
            })}
          </div>
        </div>
      </div>

      {/* Footer Bar */}
      <div className="footer-bar" style={{
        backgroundColor: 'var(--cream)',
        borderColor: 'var(--primary)',
      }}>
        <div className="font-mono" style={{ fontSize: '0.75rem' }}>
          {selectedTarget ? (
            <>
              <span style={{ display: 'inline-flex', alignItems: 'center', gap: '0.5rem' }}>
                <span style={{
                  width: 10, height: 10, backgroundColor: 'var(--yellow)', display: 'inline-block',
                }}></span>
                SELECTED: {selectedTarget.driveLetter} ({formatBytes(selectedTarget.capacity)})
              </span>
              <span style={{ margin: '0 1rem', opacity: 0.3 }}>|</span>
              <span>ESTIMATED TIME: 42 MIN</span>
            </>
          ) : (
            <span style={{ opacity: 0.5 }}>SELECT A TARGET DRIVE TO PROCEED</span>
          )}
        </div>

        <div style={{ display: 'flex', gap: '1rem' }}>
          <button className="neo-button neo-button--secondary" onClick={refreshDrives} style={{ padding: '0.75rem 2rem' }}>
            <span className="material-symbols-outlined" style={{ fontSize: '1.25rem' }}>refresh</span>
            REFRESH
          </button>
          <button
            className="neo-button neo-button--primary"
            onClick={() => goToScreen(2)}
            style={{
              padding: '0.75rem 3rem',
              opacity: selectedTarget ? 1 : 0.4,
              cursor: selectedTarget ? 'pointer' : 'not-allowed',
            }}
          >
            PROCEED
            <span className="material-symbols-outlined" style={{ fontSize: '1.25rem' }}>arrow_forward</span>
          </button>
        </div>
      </div>
    </div>
  )
}
