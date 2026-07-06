/**
 * PersonaDock — Slide-in sidebar for switching between Arcade Assistant panels
 *
 * WHY: the Electron window has no browser back button. This dock gives
 * direct one-click access to all 9 panels from any active panel view.
 * Slides in from the left edge when the mouse hovers near the left side.
 *
 * BEHAVIOR:
 * - Only renders when a panel is active (not on the chooser grid)
 * - Mouse near left edge (12px trigger zone) → dock slides in
 * - Mouse leaves dock → dock slides out
 * - Click avatar → navigate to that panel
 * - Home button → back to chooser grid
 * - Active panel has cyan glow ring
 */

import React, { useState, useRef, useCallback } from 'react'
import { useLocation, useNavigate } from 'react-router-dom'
import { dockPersonas } from '../data/personas'
import './PersonaDock.css'

// The dock list is derived from ../data/personas, which also documents the
// Engineering Bay persona contract used by sidebar-backed panels.

export default function PersonaDock({ activeAgent }) {
  const navigate = useNavigate()
  const location = useLocation()
  const [isVisible, setIsVisible] = useState(false)
  const [isRefreshing, setIsRefreshing] = useState(false)
  const hideTimeoutRef = useRef(null)

  const showDock = useCallback(() => {
    if (hideTimeoutRef.current) {
      clearTimeout(hideTimeoutRef.current)
      hideTimeoutRef.current = null
    }
    setIsVisible(true)
  }, [])

  const hideDock = useCallback(() => {
    // Small delay so the dock doesn't flicker when moving between trigger and dock
    hideTimeoutRef.current = setTimeout(() => {
      setIsVisible(false)
    }, 300)
  }, [])

  const handleNavigate = useCallback((agentId) => {
    navigate(`/assistants?agent=${agentId}`)
  }, [navigate])

  const handleGoHome = useCallback(() => {
    navigate('/assistants')
  }, [navigate])

  const handleRefresh = useCallback(() => {
    if (isRefreshing) return
    setIsRefreshing(true)
    // Let the coin-insert animation play (800ms) before reloading
    setTimeout(() => {
      const current = location.pathname + location.search
      navigate(current, { replace: true })
      window.location.reload()
    }, 800)
  }, [isRefreshing, location, navigate])

  return (
    <>
      {/* Invisible trigger strip along the left edge */}
      <div
        className="persona-dock-trigger"
        onMouseEnter={showDock}
        onMouseLeave={hideDock}
        aria-hidden="true"
      />

      {/* The dock itself */}
      <nav
        className={`persona-dock ${isVisible ? 'visible' : ''}`}
        onMouseEnter={showDock}
        onMouseLeave={hideDock}
        aria-label="Persona panel switcher"
      >
        {/* Home button — back to chooser grid */}
        <button
          className="persona-dock-home"
          onClick={handleGoHome}
          aria-label="Back to all panels"
          title="All Panels"
          style={{ position: 'relative' }}
        >
          ⌂
          <span className="persona-dock-tooltip">All Panels</span>
        </button>

        {/* Refresh button — coin-insert animation like an arcade machine */}
        <button
          className={`persona-dock-refresh ${isRefreshing ? 'coin-dropping' : ''}`}
          onClick={handleRefresh}
          aria-label="Refresh current panel"
          title="Insert Coin to Refresh"
          style={{ position: 'relative' }}
        >
          <span className="persona-dock-refresh__icon">{isRefreshing ? '🪙' : '⟳'}</span>
          {isRefreshing && <span className="persona-dock-coin-slot" />}
          <span className="persona-dock-tooltip">{isRefreshing ? 'Refreshing...' : 'Refresh'}</span>
        </button>

        <div className="persona-dock-separator" />

        {/* Scrollable persona list */}
        <div className="persona-dock-list">
          {dockPersonas.map((p) => (
            <button
              key={p.id}
              className={`persona-dock-item ${activeAgent === p.id ? 'active' : ''}`}
              onClick={() => handleNavigate(p.id)}
              aria-label={`Switch to ${p.name}`}
              aria-current={activeAgent === p.id ? 'page' : undefined}
            >
              <img src={p.avatar} alt={p.name} loading="lazy" />
              <span className="persona-dock-tooltip">{p.name}</span>
            </button>
          ))}
        </div>
      </nav>
    </>
  )
}
