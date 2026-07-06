import { describe, expect, it } from '@jest/globals'
import {
  isPendingLaunchAffirmation,
  resolvePendingLaunchAffirmation,
} from '../../frontend/src/panels/launchbox/launchSelectionIntent.js'

describe('LoRa pending launch affirmation', () => {
  const pacManArcade = {
    id: 'mame-pacman',
    title: 'Pac Man',
    platform: 'Arcade MAME',
    year: 1980,
  }

  it('recognizes natural follow-ups after LoRa shows a launch candidate', () => {
    expect(isPendingLaunchAffirmation('Just launch it')).toBe(true)
    expect(isPendingLaunchAffirmation('go ahead and launch that')).toBe(true)
    expect(isPendingLaunchAffirmation('Microphone')).toBe(false)
  })

  it('launches the only pending candidate instead of treating "it" as a new search', () => {
    const result = resolvePendingLaunchAffirmation({
      requestedTitle: 'Pac-Man straight from the (Arcade MAME)',
      candidates: [pacManArcade],
    }, 'Just launch it')

    expect(result).toEqual({
      action: 'launch',
      candidate: pacManArcade,
    })
  })

  it('keeps generic confirmation safe when several candidates are still pending', () => {
    const result = resolvePendingLaunchAffirmation({
      requestedTitle: 'Pac-Man',
      candidates: [
        pacManArcade,
        { id: 'a2600-pacman', title: 'Pac-Man', platform: 'Atari 2600', year: 1982 },
      ],
    }, 'launch it')

    expect(result).toEqual({ action: 'needs_selection' })
  })
})
