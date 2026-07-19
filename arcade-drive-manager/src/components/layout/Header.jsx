import { useApp } from '../../App'

export default function Header({ isDark }) {
  const { currentScreen } = useApp()

  const bg = isDark ? 'var(--bg-dark)' : 'var(--bg-light)'
  const text = isDark ? 'var(--text-light)' : 'var(--primary)'
  const borderColor = isDark ? 'rgba(255,255,255,0.15)' : 'var(--primary)'

  const steps = [
    { num: '01', label: 'DRIVE SELECT', screen: 1 },
    { num: '02', label: 'CONFIRM', screen: 2 },
    { num: '03', label: 'CLONE', screen: 3 },
  ]

  return (
    <header className="header" style={{ backgroundColor: bg, borderColor }}>
      <div style={{ display: 'flex', alignItems: 'center', gap: '1rem' }}>
        <div className="font-headline" style={{
          fontSize: '1.25rem',
          fontWeight: 900,
          color: isDark ? '#fff' : 'var(--primary)',
          border: `4px solid ${isDark ? '#fff' : 'var(--primary)'}`,
          padding: '0.25rem 0.5rem',
          letterSpacing: '-0.05em',
          textTransform: 'uppercase',
        }}>
          ARCADE_CLONE
        </div>
      </div>

      <nav style={{ display: 'flex', gap: '2rem', alignItems: 'center' }}>
        {steps.map((step) => (
          <span
            key={step.screen}
            className="font-headline uppercase"
            style={{
              fontWeight: 700,
              fontSize: '0.875rem',
              letterSpacing: '-0.03em',
              color: currentScreen === step.screen
                ? 'var(--yellow)'
                : isDark ? 'rgba(255,255,255,0.5)' : 'rgba(26,26,26,0.5)',
              borderBottom: currentScreen === step.screen ? '4px solid var(--yellow)' : 'none',
              paddingBottom: '0.25rem',
              cursor: 'default',
            }}
          >
            {step.num} {step.label}
          </span>
        ))}
      </nav>

      <div style={{ display: 'flex', gap: '1rem', alignItems: 'center' }}>
        <span className="material-symbols-outlined" style={{
          color: isDark ? '#fff' : 'var(--primary)',
          cursor: 'pointer',
          padding: '0.25rem',
          fontSize: '1.5rem',
        }}>terminal</span>
        <span className="material-symbols-outlined" style={{
          color: isDark ? '#fff' : 'var(--primary)',
          cursor: 'pointer',
          padding: '0.25rem',
          fontSize: '1.5rem',
        }}>settings</span>
      </div>
    </header>
  )
}
