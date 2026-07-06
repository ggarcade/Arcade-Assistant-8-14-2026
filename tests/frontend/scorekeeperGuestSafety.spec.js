import {
  GUEST_SCORE_WARNING,
  isGuestScoreSubmission,
  scoreGuestConfirmationKey,
} from '../../frontend/src/panels/scorekeeper/scoreSubmitSafety.js'

describe('ScoreKeeper guest score safety', () => {
  test('detects previewed guest submissions that need confirmation', () => {
    const preview = {
      submission: {
        game: 'Galaga',
        player: 'Guest',
        score: 12345,
        player_source: 'guest',
      }
    }

    expect(isGuestScoreSubmission(preview)).toBe(true)
    expect(scoreGuestConfirmationKey(preview)).toBe('|Galaga|Guest|12345|guest')
    expect(GUEST_SCORE_WARNING).toContain('saved as Guest')
  })

  test('does not require guest confirmation for profile-attributed scores', () => {
    const preview = {
      submission: {
        game: 'Galaga',
        player: 'Greg',
        score: 12345,
        player_userId: 'profile-1',
        player_source: 'profile',
      }
    }

    expect(isGuestScoreSubmission(preview)).toBe(false)
  })

  test('treats literal Guest without profile identity as guest attribution', () => {
    expect(isGuestScoreSubmission({
      game: '1942',
      player: 'Guest',
      score: 41000,
    })).toBe(true)
  })
})
