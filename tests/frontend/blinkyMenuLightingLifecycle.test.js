import fs from 'node:fs'
import path from 'node:path'
import { fileURLToPath } from 'node:url'
import { describe, expect, it } from '@jest/globals'

const __filename = fileURLToPath(import.meta.url)
const repoRoot = path.resolve(path.dirname(__filename), '..', '..')
const hookSource = fs.readFileSync(
  path.join(repoRoot, 'frontend', 'src', 'hooks', 'useBlinkyGameSelection.js'),
  'utf8',
)
const panelSource = fs.readFileSync(
  path.join(repoRoot, 'frontend', 'src', 'panels', 'launchbox', 'LaunchBoxPanel.jsx'),
  'utf8',
)

describe('LED Blinky menu lighting lifecycle', () => {
  it('tracks DEFAULT, PREVIEW, RUNNING, and RESTORE FAILED explicitly', () => {
    expect(hookSource).toContain(
      "new Set(['default', 'preview', 'running', 'restore_failed'])",
    )
    expect(hookSource).toContain("updateLightingMode('preview')")
    expect(hookSource).toContain("updateLightingMode('running')")
    expect(hookSource).toContain("authoritativeMode === 'default'")
    expect(hookSource).toContain("authoritativeMode === 'restore_failed'")
  })

  it('clears only preview lighting when the library unmounts', () => {
    const cleanupSource = hookSource.match(
      /const cleanup = useCallback\(\(\) => \{[\s\S]*?\n    \}, \[cancelFocusPolling\]\)/,
    )?.[0] || ''

    expect(hookSource).toContain(
      'game-stop?reason=${encodeURIComponent(reason)}',
    )
    expect(cleanupSource).toContain("lightingModeRef.current === 'preview'")
    expect(cleanupSource).toContain("'selection_clear'")
    expect(cleanupSource).not.toContain("lightingModeRef.current === 'running'")
  })

  it('uses focus only to read authoritative status with bounded cancellation', () => {
    const focusPollingSource = hookSource.match(
      /const startFocusStatusPolling = useCallback\(\(\) => \{[\s\S]*?\n    \}, \[applyAuthoritativeMode,[\s\S]*?\]\)/,
    )?.[0] || ''

    expect(hookSource).toContain('FOCUS_STATUS_MAX_POLLS = 10')
    expect(hookSource).toContain('FOCUS_STATUS_POLL_MS = 500')
    expect(focusPollingSource).toContain('/manager-status')
    expect(focusPollingSource).toContain("method: 'GET'")
    expect(focusPollingSource).toContain('cancelFocusPolling()')
    expect(focusPollingSource).toContain('focusObserverArmedRef.current')
    expect(focusPollingSource).not.toMatch(/game-stop|requestGameStop/)
  })

  it('makes confirmed restoration visible and audible without speaking previews', () => {
    expect(panelSource).toContain('onAnnounce: announceBlinkyLighting')
    expect(panelSource).toContain("context: 'LED Blinky lighting status'")
    expect(panelSource).toContain('speak: true')
    expect(panelSource).toContain(
      "LED {blinkySelection.lightingMode.replace('_', ' ').toUpperCase()}",
    )
    expect(panelSource).toContain('role="status"')
    expect(panelSource).toContain('aria-live="polite"')
    expect(panelSource).toContain('aria-atomic="true"')

    const selectionSource = hookSource.match(
      /const gameSelected = useCallback\([\s\S]*?\n    \}, \[onToast, postBlinkyEvent, updateLightingMode\]\)/,
    )?.[0] || ''
    expect(selectionSource).not.toContain('onAnnounce')
  })
})
