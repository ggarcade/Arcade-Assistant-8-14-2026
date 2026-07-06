import { buildGatewayWsIdentityUrl, generateCorrelationId } from '../utils/network'
// Frontend Hotkey WebSocket client (singleton)
// Connects via gateway to backend hotkey stream and notifies listeners

class HotkeyWebSocketClient {
  constructor() {
    this.ws = null
    this.listeners = new Set()
    this._reconnectTimer = null
    this._backoff = 2000
    this._maxBackoff = 30000
    this._pingInterval = null
  }

  /**
   * Build the gateway WebSocket URL for configured summon-key events.
   * @returns {string} Gateway WebSocket URL.
   */
  _buildUrl() {
    return buildGatewayWsIdentityUrl('/ws/hotkey', {
      panel: 'hotkey',
      corrId: generateCorrelationId('hotkey')
    })
  }

  /**
   * Whether the hotkey WebSocket is currently open.
   * @returns {boolean} True when the socket is connected.
   */
  get isConnected() {
    return Boolean(this.ws && this.ws.readyState === WebSocket.OPEN)
  }

  /**
   * Connect to the hotkey WebSocket, preserving existing reconnect backoff.
   * @returns {void}
   */
  connect() {
    if (this.ws && (this.ws.readyState === WebSocket.OPEN || this.ws.readyState === WebSocket.CONNECTING)) {
      return
    }
    try {
      this.ws = new WebSocket(this._buildUrl())
    } catch (err) {
      console.warn('[Hotkey WS] Connection failed, retrying...')
      this._scheduleReconnect()
      return
    }

    this.ws.onopen = () => {
      // console.log('[Hotkey WS] Connected')
      this._backoff = 2000
      this._notify({ type: 'connected' })
      this._startPing()
    }
    this.ws.onmessage = (event) => {
      if (event.data === 'pong') {
        return
      }
      try {
        const data = JSON.parse(event.data)
        this._notify(data)
      } catch (e) {
        console.warn('[Hotkey WS] Message parse error:', e)
      }
    }
    this.ws.onerror = () => {
      // Silently handled — onclose triggers reconnect
    }
    this.ws.onclose = () => {
      this._clearPing()
      this._notify({ type: 'disconnected' })
      this._scheduleReconnect()
    }
  }

  /**
   * Schedule the next reconnect attempt using exponential backoff.
   * @returns {void}
   */
  _scheduleReconnect() {
    if (this._reconnectTimer) return
    this._reconnectTimer = setTimeout(() => {
      this._reconnectTimer = null
      this.connect()
    }, this._backoff)
    this._backoff = Math.min(this._backoff * 2, this._maxBackoff)
  }

  /**
   * Start a heartbeat ping interval that detects dead sockets quickly.
   * @returns {void}
   */
  _startPing() {
    this._clearPing()
    this._pingInterval = setInterval(() => {
      if (this.ws && this.ws.readyState === WebSocket.OPEN) {
        try {
          this.ws.send('ping')
        } catch (err) {
          console.warn('[Hotkey WS] Ping failed, closing for reconnect')
          this.ws.close()
        }
      }
    }, 25000)
  }

  /**
   * Clear any active heartbeat ping interval.
   * @returns {void}
   */
  _clearPing() {
    if (this._pingInterval) {
      clearInterval(this._pingInterval)
      this._pingInterval = null
    }
  }

  /**
   * Cleanly close the WebSocket and suppress reconnect for intentional teardown.
   * @returns {void}
   */
  disconnect() {
    this._clearPing()
    if (this._reconnectTimer) {
      clearTimeout(this._reconnectTimer)
      this._reconnectTimer = null
    }
    if (this.ws) {
      this.ws.onclose = null
      this.ws.close()
      this.ws = null
    }
  }

  /**
   * Notify registered listeners about a hotkey WebSocket event.
   * @param {Object} payload - Hotkey WebSocket event payload.
   * @returns {void}
   */
  _notify(payload) {
    this.listeners.forEach((cb) => {
      try { cb(payload) } catch (e) { console.error('[Hotkey WS] listener error:', e) }
    })
  }

  /**
   * Register a hotkey WebSocket event listener.
   * @param {Function} cb - Listener callback.
   * @returns {void}
   */
  addListener(cb) { this.listeners.add(cb) }

  /**
   * Remove a hotkey WebSocket event listener.
   * @param {Function} cb - Listener callback.
   * @returns {void}
   */
  removeListener(cb) { this.listeners.delete(cb) }
}

export const hotkeyClient = new HotkeyWebSocketClient()
