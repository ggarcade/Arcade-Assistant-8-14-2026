import { normalizeScoreEvent } from '../../frontend/src/services/scorekeeperEvents.js'

describe('ScoreKeeper live score event normalization', () => {
  test('normalizes score_updated entry payloads', () => {
    const result = normalizeScoreEvent({
      type: 'score_updated',
      game: 'Pac-Man',
      source: 'scorekeeper_submit',
      entry: {
        player: 'Alice',
        score: 12345,
        timestamp: '2026-04-28T10:00:00',
        game_id: 'pacman-id',
      },
    })

    expect(result.kind).toBe('score')
    expect(result.score).toMatchObject({
      game: 'Pac-Man',
      game_id: 'pacman-id',
      player: 'Alice',
      score: 12345,
      timestamp: '2026-04-28T10:00:00',
      source: 'scorekeeper_submit',
      event_type: 'score_updated',
    })
  })

  test('normalizes score_record records without requiring score_updated', () => {
    const result = normalizeScoreEvent({
      type: 'score_record',
      source: 'watcher',
      records: [{
        rom: 'dkong',
        player: 'BOB',
        score: 54321,
        previous_top: 50000,
        timestamp: '2026-04-28T10:05:00',
      }],
    })

    expect(result.kind).toBe('score')
    expect(result.score).toMatchObject({
      game: 'dkong',
      player: 'BOB',
      score: 54321,
      previous_top: 50000,
      timestamp: '2026-04-28T10:05:00',
      source: 'watcher',
      event_type: 'score_record',
    })
    expect(result.score.game_id).toBeUndefined()
  })

  test('preserves LaunchBox GUID on score_record when watcher provides one', () => {
    const result = normalizeScoreEvent({
      type: 'score_record',
      source: 'watcher',
      records: [{
        game: '1942',
        game_id: 'e384d6a9-5d03-4074-be52-e189359ef2cd',
        game_rom: '1942',
        player: 'COD',
        score: 50000,
      }],
    })

    expect(result.kind).toBe('score')
    expect(result.score).toMatchObject({
      game: '1942',
      game_id: 'e384d6a9-5d03-4074-be52-e189359ef2cd',
      player: 'COD',
      score: 50000,
      source: 'watcher',
      event_type: 'score_record',
    })
  })

  test('returns refresh for games-only score_updated events instead of fake scores', () => {
    const result = normalizeScoreEvent({
      type: 'score_updated',
      games: ['galaga'],
      source: 'watcher',
      game_title: 'Galaga',
      game_id: 'galaga-id',
    })

    expect(result.kind).toBe('refresh')
    expect(result.score).toBeUndefined()
  })

  test('ignores gateway control events', () => {
    expect(normalizeScoreEvent({ type: 'connected' })).toBeNull()
    expect(normalizeScoreEvent({ type: 'subscribed' })).toBeNull()
    expect(normalizeScoreEvent({ type: 'pong' })).toBeNull()
  })
})
