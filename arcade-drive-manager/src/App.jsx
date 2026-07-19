import { useState, useEffect, createContext, useContext } from 'react'
import Header from './components/layout/Header'
import Sidebar from './components/layout/Sidebar'
import DriveSelect from './screens/DriveSelect'
import Confirm from './screens/Confirm'
import Clone from './screens/Clone'
import { fetchDrives, fetchSession } from './api'

// Global app state
export const AppContext = createContext()

export function useApp() {
  return useContext(AppContext)
}

// Fallback mock data in case backend isn't running
const MOCK_DRIVES = {
  source: {
    id: 'golden-master',
    label: 'GOLDEN MASTER',
    volumeId: 'ARCADE_OS_V4',
    driveLetter: 'W:',
    path: 'W:\\\\',
    capacity: 1024 * 1024 * 1024 * 1024,
    used: 842.1 * 1024 * 1024 * 1024,
    filesystem: 'EXFAT',
    busType: 'SATA',
    model: 'Samsung 870 EVO 1TB',
    status: 'VERIFIED',
    integrity: 99.9,
    role: 'source',
  },
  targets: [
    {
      id: 'target-1', label: 'EXT_SSD_01', driveLetter: 'E:', path: 'E:\\\\',
      capacity: 2 * 1024 * 1024 * 1024 * 1024, used: 0.24 * 1024 * 1024 * 1024 * 1024,
      busType: 'USB3', busDetail: 'USB 3.1 GEN 2', speed: '500 MB/s',
      model: 'Samsung T7 2TB', sufficient: true, icon: 'usb',
    },
  ],
}

function App() {
  const [currentScreen, setCurrentScreen] = useState(1)
  const [selectedTarget, setSelectedTarget] = useState(null)
  const [drives, setDrives] = useState(null)
  const [backendOnline, setBackendOnline] = useState(false)
  const [resumeSession, setResumeSession] = useState(null)
  const [loading, setLoading] = useState(true)
  const [cloneStatus, setCloneStatus] = useState('idle')
  const [cloneProgress, setCloneProgress] = useState({
    percent: 0, speed: 0, eta: '00:00:00',
    bytesTransferred: 0, totalBytes: 0,
    filesTransferred: 0, totalFiles: 0,
  })
  const [healthCheck, setHealthCheck] = useState({
    smart: null, sectors: null, temperature: null,
  })

  // Fetch drives from backend on mount
  useEffect(() => {
    async function loadDrives() {
      try {
        const data = await fetchDrives()
        setDrives(data)
        setBackendOnline(true)

        // Check for resume session
        const sessionData = await fetchSession()
        if (sessionData.session) {
          setResumeSession(sessionData.session)
        }
      } catch (err) {
        console.warn('Backend offline, using mock data:', err.message)
        setDrives(MOCK_DRIVES)
        setBackendOnline(false)
      } finally {
        setLoading(false)
      }
    }
    loadDrives()
  }, [])

  const refreshDrives = async () => {
    try {
      const data = await fetchDrives()
      setDrives(data)
      setBackendOnline(true)
    } catch (err) {
      console.warn('Backend offline:', err.message)
      setBackendOnline(false)
    }
  }

  const contextValue = {
    currentScreen, setCurrentScreen,
    selectedTarget, setSelectedTarget,
    drives, setDrives,
    backendOnline, refreshDrives,
    resumeSession, setResumeSession,
    loading,
    cloneStatus, setCloneStatus,
    cloneProgress, setCloneProgress,
    healthCheck, setHealthCheck,
    goToScreen: (screen) => {
      if (screen === 2 && !selectedTarget) return
      setCurrentScreen(screen)
    }
  }

  const isDark = currentScreen === 1 || currentScreen === 2

  if (loading) {
    return (
      <div style={{
        backgroundColor: 'var(--bg-dark)', minHeight: '100vh',
        display: 'flex', alignItems: 'center', justifyContent: 'center',
      }}>
        <div style={{ textAlign: 'center', color: '#fff' }}>
          <h1 className="font-headline" style={{ fontSize: '2rem', marginBottom: '1rem' }}>
            ARCADE_CLONE
          </h1>
          <p className="font-mono" style={{ opacity: 0.6 }}>Detecting drives...</p>
        </div>
      </div>
    )
  }

  return (
    <AppContext.Provider value={contextValue}>
      <div className={isDark ? 'theme-dark' : ''} style={{
        backgroundColor: isDark ? 'var(--bg-dark)' : 'var(--bg-light)',
        minHeight: '100vh',
        transition: 'background-color 0.3s ease',
      }}>
        {/* Backend status indicator */}
        <div style={{
          position: 'fixed', bottom: '0.5rem', right: '0.5rem', zIndex: 999,
          padding: '0.25rem 0.5rem', fontSize: '0.625rem',
          fontFamily: 'var(--font-mono)', color: backendOnline ? 'var(--teal)' : '#f0a030',
          backgroundColor: 'rgba(0,0,0,0.7)', borderRadius: '2px',
        }}>
          {backendOnline ? '● BACKEND ONLINE' : '○ MOCK MODE'}
        </div>

        <Header isDark={isDark} />
        <div className="app-layout">
          <Sidebar isDark={isDark} />
          <main className="main-content">
            {currentScreen === 1 && <DriveSelect />}
            {currentScreen === 2 && <Confirm />}
            {currentScreen === 3 && <Clone />}
          </main>
        </div>
      </div>
    </AppContext.Provider>
  )
}

export default App
