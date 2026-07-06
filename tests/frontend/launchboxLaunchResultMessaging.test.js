import { describe, expect, it } from '@jest/globals'
import {
  buildLaunchStartMessage,
  buildPlayerLaunchSuccess,
} from '../../frontend/src/panels/launchbox/launchResultMessaging.js'

describe('LoRa player launch result messaging', () => {
  const pacManArcade = {
    id: 'mame-pacman',
    title: 'Pac Man',
    platform: 'Arcade MAME',
  }

  it('starts launches with player-relevant game and platform context', () => {
    expect(buildLaunchStartMessage(pacManArcade, 'fergdaddy')).toBe(
      'Launching Pac Man from Arcade MAME for fergdaddy...'
    )
  })

  it('keeps soft-confirmed launches truthful without exposing process verifier internals', () => {
    const result = buildPlayerLaunchSuccess(pacManArcade, {
      success: true,
      method_used: 'direct_unconfirmed',
    })

    expect(result.message).toBe(
      '\u2705 Pac Man launch command sent. If it is still loading, give it a few seconds.'
    )
    expect(result.message).not.toMatch(/plugin|fallback|process confirmation|timed out/i)
  })

  it('uses a short success message when the backend confirms launch', () => {
    expect(buildPlayerLaunchSuccess(pacManArcade, {
      success: true,
      method_used: 'plugin_bridge',
    })).toEqual({
      message: '\u2705 Pac Man launched.',
      toast: 'Game launched',
    })
  })
})
