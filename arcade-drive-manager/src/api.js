/**
 * API Client — Connects the React frontend to the Python FastAPI backend.
 */
const API_BASE = 'http://localhost:8420'

export async function fetchDrives() {
  const res = await fetch(`${API_BASE}/api/drives`)
  if (!res.ok) throw new Error('Failed to fetch drives')
  return res.json()
}

export async function fetchHealth(driveLetter) {
  const letter = driveLetter.replace(':', '')
  const res = await fetch(`${API_BASE}/api/health/${letter}`)
  if (!res.ok) throw new Error('Failed to fetch health data')
  return res.json()
}

export async function startClone(sourcePath, targetPath) {
  const res = await fetch(`${API_BASE}/api/clone/start`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ sourcePath, targetPath }),
  })
  if (!res.ok) {
    const err = await res.json()
    throw new Error(err.detail || 'Failed to start clone')
  }
  return res.json()
}

export async function fetchCloneStatus() {
  const res = await fetch(`${API_BASE}/api/clone/status`)
  if (!res.ok) throw new Error('Failed to fetch clone status')
  return res.json()
}

export async function abortClone() {
  const res = await fetch(`${API_BASE}/api/clone/abort`, { method: 'POST' })
  if (!res.ok) throw new Error('Failed to abort clone')
  return res.json()
}

export async function fetchSession() {
  const res = await fetch(`${API_BASE}/api/session`)
  if (!res.ok) return { session: null }
  return res.json()
}

export async function clearSession() {
  const res = await fetch(`${API_BASE}/api/session`, { method: 'DELETE' })
  return res.json()
}

export async function verifyClone(sourcePath, targetPath) {
  const res = await fetch(`${API_BASE}/api/verify`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ sourcePath, targetPath }),
  })
  if (!res.ok) throw new Error('Failed to verify clone')
  return res.json()
}

/**
 * Connect to WebSocket for real-time clone progress.
 * Returns a cleanup function to close the connection.
 */
export function connectCloneSocket(onProgress) {
  const ws = new WebSocket('ws://localhost:8420/ws/clone')

  ws.onmessage = (event) => {
    try {
      const data = JSON.parse(event.data)
      onProgress(data)
    } catch (e) {
      console.error('WebSocket parse error:', e)
    }
  }

  ws.onerror = (err) => {
    console.error('WebSocket error:', err)
  }

  return () => {
    if (ws.readyState === WebSocket.OPEN) {
      ws.close()
    }
  }
}
