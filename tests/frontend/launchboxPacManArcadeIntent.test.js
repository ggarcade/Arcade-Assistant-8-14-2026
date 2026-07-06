import { describe, expect, it } from '@jest/globals'
import {
  selectCanonicalPacManArcadeCandidate,
  shouldPreferCanonicalPacManArcade,
} from '../../frontend/src/panels/launchbox/pacManArcadeIntent.js'

describe('LoRa Pac-Man arcade intent', () => {
  it('treats explicit Pac-Man arcade wording as the original arcade game', () => {
    expect(shouldPreferCanonicalPacManArcade('Pac-Man', 'Arcade MAME')).toBe(true)
    expect(shouldPreferCanonicalPacManArcade('Pac Man arcade', 'Arcade MAME')).toBe(true)
  })

  it('keeps bare Pac-Man confirmation flows available when LoRa intentionally asks first', () => {
    expect(shouldPreferCanonicalPacManArcade('Pac-Man', 'Arcade MAME', {
      requireConfirmation: true,
    })).toBe(false)
  })

  it('selects original Arcade MAME Pac-Man from the arcade family', () => {
    const original = { id: 'pac', title: 'Pac Man', platform: 'Arcade MAME', year: 1980 }
    const selected = selectCanonicalPacManArcadeCandidate([
      { id: 'ms', title: 'Ms. Pac-Man', platform: 'Arcade MAME', year: 1981 },
      { id: 'jr', title: 'Jr. Pac-Man', platform: 'Arcade MAME', year: 1983 },
      original,
      { id: 'plus', title: 'Pac-Man Plus', platform: 'Arcade MAME', year: 1982 },
    ])

    expect(selected).toBe(original)
  })

  it('does not collapse explicit variant titles into original Pac-Man', () => {
    expect(selectCanonicalPacManArcadeCandidate([
      { id: 'ms', title: 'Ms. Pac-Man', platform: 'Arcade MAME', year: 1981 },
      { id: 'jr', title: 'Jr. Pac-Man', platform: 'Arcade MAME', year: 1983 },
    ])).toBeNull()
  })
})
