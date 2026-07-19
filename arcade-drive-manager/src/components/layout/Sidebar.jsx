import { useApp } from '../../App'

export default function Sidebar({ isDark }) {
  const { currentScreen } = useApp()

  const bg = isDark ? 'var(--bg-dark)' : 'var(--bg-light)'
  const borderColor = isDark ? 'rgba(255,255,255,0.15)' : 'var(--primary)'
  const textColor = isDark ? 'rgba(255,255,255,0.5)' : 'rgba(26,26,26,0.5)'

  const steps = [
    { num: 1, label: '1. SELECT', icon: 'drive_file_rename_outline' },
    { num: 2, label: '2. CONFIRM', icon: 'check_circle' },
    { num: 3, label: '3. CLONE', icon: 'settings_backup_restore' },
  ]

  return (
    <aside className="sidebar" style={{ backgroundColor: bg, borderColor }}>
      <div style={{ padding: '0 1.5rem', marginBottom: '2rem' }}>
        <h2 className="font-headline uppercase" style={{
          fontSize: '1.25rem',
          fontWeight: 900,
          color: isDark ? '#fff' : 'var(--primary)',
        }}>SYSTEM_CLONE</h2>
        <p className="font-mono" style={{
          fontSize: '0.75rem',
          opacity: 0.5,
          color: isDark ? '#fff' : 'var(--primary)',
        }}>V.01_SOURCE_TARGET</p>
      </div>

      <nav style={{ display: 'flex', flexDirection: 'column' }}>
        {steps.map((step) => {
          const isActive = currentScreen === step.num
          const isCompleted = currentScreen > step.num

          return (
            <div
              key={step.num}
              className="font-headline uppercase"
              style={{
                display: 'flex',
                alignItems: 'center',
                gap: '0.75rem',
                padding: '1rem',
                fontWeight: isActive ? 900 : 700,
                fontSize: '0.875rem',
                backgroundColor: isActive ? 'var(--yellow)' : 'transparent',
                color: isActive ? 'var(--primary)' : textColor,
                borderBottom: `2px solid ${borderColor}`,
                borderTop: step.num === 1 ? `2px solid ${borderColor}` : 'none',
                cursor: 'default',
              }}
            >
              <span className="material-symbols-outlined" style={{ fontSize: '1.25rem' }}>
                {isCompleted ? 'check_circle' : step.icon}
              </span>
              <span>{step.label}</span>
            </div>
          )
        })}
      </nav>
    </aside>
  )
}
