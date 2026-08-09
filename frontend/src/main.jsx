import React from 'react'
import ReactDOM from 'react-dom/client'
import { BrowserRouter } from 'react-router-dom'
import App from './App.jsx'
import ErrorBoundary from './components/ErrorBoundary'
import StartupGate from './components/StartupGate'
import EnrollmentGate from './components/EnrollmentGate'
import './index.css'
import { ProfileProvider } from './context/ProfileContext.jsx'

const STALE_ASSET_RELOAD_PREFIX = 'aa:stale-asset-reload'

/**
 * Detects lazy chunk failures caused by a browser holding an old Vite asset map.
 */
function isStaleFrontendAssetError(value) {
  const message = String(value?.message || value?.reason?.message || value?.error?.message || value || '')
  return message.includes('Failed to fetch dynamically imported module')
    || message.includes('Importing a module script failed')
    || message.includes('Expected a JavaScript-or-Wasm module script')
    || message.includes('Failed to load module script')
}

/**
 * Reloads the app once per build/path so a stale lazy-loaded chunk can recover.
 */
function reloadAfterStaleFrontendAsset(source) {
  if (typeof window === 'undefined') return false
  const buildId = window.__AA_SPA_BUILD__ || 'unknown'
  const reloadKey = `${STALE_ASSET_RELOAD_PREFIX}:${buildId}:${window.location.pathname}${window.location.search}`
  try {
    if (window.sessionStorage?.getItem(reloadKey)) {
      return false
    }
    window.sessionStorage?.setItem(reloadKey, '1')
  } catch {
    // Storage can be disabled; a single reload is still the best recovery path.
  }
  console.warn('[App] Stale frontend asset detected; reloading current build.', { source, buildId })
  window.location.reload()
  return true
}

window.addEventListener('vite:preloadError', (event) => {
  event.preventDefault()
  reloadAfterStaleFrontendAsset('vite:preloadError')
})

window.addEventListener('unhandledrejection', (event) => {
  if (!isStaleFrontendAssetError(event.reason)) return
  if (reloadAfterStaleFrontendAsset('unhandledrejection')) {
    event.preventDefault()
  }
})

window.addEventListener('error', (event) => {
  if (!isStaleFrontendAssetError(event)) return
  if (reloadAfterStaleFrontendAsset('error')) {
    event.preventDefault()
  }
}, true)

ReactDOM.createRoot(document.getElementById('root')).render(
  <React.StrictMode>
    <BrowserRouter>
      <ErrorBoundary>
        <ProfileProvider>
          <StartupGate>
            <EnrollmentGate>
              <App />
            </EnrollmentGate>
          </StartupGate>
        </ProfileProvider>
      </ErrorBoundary>
    </BrowserRouter>
  </React.StrictMode>,
)
