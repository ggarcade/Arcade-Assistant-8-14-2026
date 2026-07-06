import { buildLiveScoreState } from '../../frontend/src/panels/scorekeeper/liveScoreState.js'

describe('ScoreKeeper live score display state', () => {
  test('keeps fresh live positive scores displayable', () => {
    const result = buildLiveScoreState({
      status: 'live',
      rom: 'galaga',
      score: 12345,
      player: 1,
      timestamp: '2026-05-14T10:00:00Z',
      source: 'arcade_assistant_scores',
    })

    expect(result.blockTopScoreFallback).toBe(true)
    expect(result.data).toMatchObject({
      kind: 'live',
      rom: 'galaga',
      score: 12345,
      player: 1,
      source: 'arcade_assistant_scores',
    })
  })

  test('does not expose stale positive MAME score values as displayable scores', () => {
    const result = buildLiveScoreState({
      status: 'stale',
      rom: 'galaga',
      score: 12345,
      player: 1,
      timestamp: '2026-05-14T09:59:00Z',
      source: 'arcade_assistant_scores',
    })

    expect(result.blockTopScoreFallback).toBe(true)
    expect(result.data).toMatchObject({
      kind: 'stale-live',
      rom: 'galaga',
      score: null,
      player: null,
    })
  })

  test('allows local top-score fallback when no usable live score exists', () => {
    const result = buildLiveScoreState({
      status: 'waiting_for_score',
      rom: 'galaga',
      score: null,
    })

    expect(result.blockTopScoreFallback).toBe(false)
    expect(result.data).toBeNull()
  })
})
