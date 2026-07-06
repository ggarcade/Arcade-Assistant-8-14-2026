/**
 * gateway.js — Centralized gateway URL resolution
 *
 * Single source of truth for backend gateway URLs (HTTP + WebSocket).
 * Every service client and panel should import from here instead of
 * hardcoding localhost:8787.
 */

const DEFAULT_GATEWAY_PORT = '8787'
const DEV_FRONTEND_PORTS = new Set(['5173', '4173'])

function getConfiguredGatewayUrl() {
    const value = typeof import.meta.env?.VITE_GATEWAY_URL === 'string'
        ? import.meta.env.VITE_GATEWAY_URL.trim()
        : ''
    return value.replace(/\/+$/, '')
}

function getConfiguredGatewayPort() {
    const value = typeof import.meta.env?.VITE_GATEWAY_PORT === 'string'
        ? import.meta.env.VITE_GATEWAY_PORT.trim()
        : ''
    return value || DEFAULT_GATEWAY_PORT
}

function formatHostForUrl(hostname) {
    const value = String(hostname || '').trim()
    if (!value) return 'localhost'
    return value.includes(':') && !value.startsWith('[') ? `[${value}]` : value
}

function isLocalHostname(hostname) {
    const value = String(hostname || '').trim().toLowerCase()
    return value === 'localhost' || value === '127.0.0.1' || value === '::1' || value === '[::1]'
}

function shouldUseLocalGateway(location, gatewayPort) {
    if (!location) return true
    if (DEV_FRONTEND_PORTS.has(String(location.port || ''))) return true
    return isLocalHostname(location.hostname) && String(location.port || '') !== String(gatewayPort)
}

/**
 * Get the HTTP base URL for the gateway.
 * In dev (Vite port 5173) → http://localhost:8787
 * In production → same origin as the frontend
 */
export function getGatewayUrl() {
    const configuredUrl = getConfiguredGatewayUrl()
    if (configuredUrl) return configuredUrl

    const gatewayPort = getConfiguredGatewayPort()
    if (typeof window === 'undefined') return `http://localhost:${gatewayPort}`
    if (shouldUseLocalGateway(window.location, gatewayPort)) {
        return `http://${formatHostForUrl(window.location.hostname)}:${gatewayPort}`
    }
    return window.location.origin
}

/**
 * Get the gateway host (without protocol) for WebSocket connections.
 * In dev → localhost:8787
 * In production → window.location.host
 */
export function getGatewayHost() {
    const configuredUrl = getConfiguredGatewayUrl()
    if (configuredUrl) return new URL(configuredUrl).host

    const gatewayPort = getConfiguredGatewayPort()
    if (typeof window === 'undefined') return `localhost:${gatewayPort}`
    if (shouldUseLocalGateway(window.location, gatewayPort)) {
        return `${formatHostForUrl(window.location.hostname)}:${gatewayPort}`
    }
    return window.location.host
}

/**
 * Get a WebSocket URL for a given path.
 * @param {string} path - WebSocket endpoint path (e.g. '/ws/audio', '/scorekeeper/ws')
 * @returns {string} Full ws:// URL
 */
export function getGatewayWsUrl(path = '') {
    const gatewayUrl = new URL(getGatewayUrl())
    const protocol = gatewayUrl.protocol === 'https:' ? 'wss' : 'ws'
    return `${protocol}://${gatewayUrl.host}${path}`
}
