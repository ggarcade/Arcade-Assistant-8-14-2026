/**
 * Arcade Assistant Human Index
 * Owner: ScoreKeeper Sam
 * Panel: sam
 * Purpose: Regression test for scorekeeperClient getByGame normalization.
 * Gateway path: /api/local/scorekeeper/by-game
 * Backend router: backend/routers/scorekeeper.py
 * Safety: READ_ONLY test coverage; no runtime writes.
 * Route status: LIVE via gateway compatibility proxy.
 */
import { jest } from '@jest/globals'
import { applyWinnerCandidate, archiveTournament, getActiveArcadeSession, getByGame, getLeaderboard, getMameCaptureStatus, listTournaments, listWinnerCandidates, normalizeScoreSubmitPayload, rejectWinnerCandidate } from '../../frontend/src/services/scorekeeperClient.js'

describe('scorekeeperClient live contract', () => {
  const originalFetch = global.fetch

  beforeEach(() => {
    global.fetch = jest.fn()
  })

  afterEach(() => {
    global.fetch = originalFetch
  })

  test('normalizes backend by-game games response into frontend scores shape', async () => {
    global.fetch.mockResolvedValueOnce({
      ok: true,
      status: 200,
      json: async () => ({
        status: 'ok',
        count: 1,
        games: [
          {
            game_id: 'galaga',
            game_title: 'Galaga',
            top_scores: [
              { player: 'AAA', score: 12345, timestamp: '2026-04-27T10:00:00' }
            ]
          }
        ]
      })
    })

    const result = await getByGame({ gameId: 'galaga' })

    expect(global.fetch).toHaveBeenCalledWith(
      expect.stringContaining('/api/local/scorekeeper/by-game?gameId=galaga'),
      expect.objectContaining({
        method: 'GET',
        headers: expect.objectContaining({ 'x-panel': 'scorekeeper' })
      })
    )
    expect(result).toEqual({
      gameId: 'galaga',
      gameTitle: 'Galaga',
      scores: [
        { player: 'AAA', score: 12345, timestamp: '2026-04-27T10:00:00' }
      ],
      cached: false,
      sourceShape: 'games'
    })
  })

  test('reads Sam leaderboard through the local scorekeeper route', async () => {
    global.fetch.mockResolvedValueOnce({
      ok: true,
      status: 200,
      json: async () => ({
        game: 'all',
        count: 1,
        scores: [{ player: 'AAA', score: 50000 }]
      })
    })

    const result = await getLeaderboard({ limit: 10 })

    expect(global.fetch).toHaveBeenCalledWith(
      expect.stringContaining('/api/local/scorekeeper/leaderboard?limit=10'),
      expect.objectContaining({
        method: 'GET',
        headers: expect.objectContaining({ 'x-panel': 'scorekeeper' })
      })
    )
    expect(result).toEqual({
      scores: [{ player: 'AAA', score: 50000 }],
      cached: false
    })
  })

  test('reads matrix-backed MAME capture status through the local scorekeeper route', async () => {
    global.fetch.mockResolvedValueOnce({
      ok: true,
      status: 200,
      json: async () => ({
        rom_name: '1942',
        manual_scoring: true,
        v1_status: 'partial',
        ui_label: 'Post-game capture pending proof',
      })
    })

    const result = await getMameCaptureStatus({ romName: '1942' })

    expect(global.fetch).toHaveBeenCalledWith(
      expect.stringContaining('/api/local/scorekeeper/mame/status?rom_name=1942'),
      expect.objectContaining({ method: 'GET' })
    )
    expect(result).toMatchObject({
      rom_name: '1942',
      manual_scoring: true,
      v1_status: 'partial',
    })
  })

  test('preserves LaunchBox GUID as authoritative score game_id', () => {
    const result = normalizeScoreSubmitPayload({
      game: '1942',
      gameId: 'e384d6a9-5d03-4074-be52-e189359ef2cd',
      game_rom: '1942',
      player: 'Dad',
      score: 41000
    })

    expect(result.game_id).toBe('e384d6a9-5d03-4074-be52-e189359ef2cd')
    expect(result.game_rom).toBe('1942')
    expect(result.rom_name).toBe('1942')
    expect(result.game_id).not.toBe('mame_1942')
  })

  test('keeps MAME alias as score metadata instead of authoritative game_id', () => {
    const result = normalizeScoreSubmitPayload({
      game: '1942',
      game_id: 'mame_1942',
      player: 'Dad',
      score: 41000
    })

    expect(result.game_id).toBeUndefined()
    expect(result.game_rom).toBe('1942')
    expect(result.rom_name).toBe('1942')
  })

  test('drops placeholder score submit values before request serialization', () => {
    const result = normalizeScoreSubmitPayload({
      game: '--',
      player: '--',
      score: '--',
      gameId: 'mame_1942'
    })

    expect(result.game).toBeUndefined()
    expect(result.score).toBeUndefined()
    expect(result.game_id).toBeUndefined()
    expect(result.game_rom).toBe('1942')
  })

  test('lists archived tournaments through the local JSON status filter', async () => {
    global.fetch.mockResolvedValueOnce({
      ok: true,
      status: 200,
      json: async () => ({ count: 1, tournaments: [{ id: 'abc123', status: 'archived' }] })
    })

    const result = await listTournaments({ status: 'archived' })

    expect(global.fetch).toHaveBeenCalledWith(
      expect.stringContaining('/tournaments?status=archived'),
      expect.objectContaining({ method: 'GET' })
    )
    expect(result.tournaments[0]).toMatchObject({ id: 'abc123', status: 'archived' })
  })

  test('archives tournaments through the local JSON archive endpoint', async () => {
    global.fetch.mockResolvedValueOnce({
      ok: true,
      status: 200,
      json: async () => ({ status: 'archived', tournament: { id: 'abc123', status: 'archived' } })
    })

    const result = await archiveTournament('abc123')

    expect(global.fetch).toHaveBeenCalledWith(
      expect.stringContaining('/tournaments/abc123/archive'),
      expect.objectContaining({
        method: 'POST',
        headers: expect.objectContaining({ 'x-scope': 'state' })
      })
    )
    expect(result.tournament.status).toBe('archived')
  })

  test('reads active arcade session and pending winner candidates', async () => {
    global.fetch
      .mockResolvedValueOnce({
        ok: true,
        status: 200,
        json: async () => ({ active_arcade_session: { game_title: 'Pac-Man' } })
      })
      .mockResolvedValueOnce({
        ok: true,
        status: 200,
        json: async () => ({ count: 1, items: [{ candidate_id: 'c1' }] })
      })

    await expect(getActiveArcadeSession()).resolves.toMatchObject({
      active_arcade_session: { game_title: 'Pac-Man' }
    })
    await expect(listWinnerCandidates(5)).resolves.toMatchObject({
      count: 1,
      items: [{ candidate_id: 'c1' }]
    })

    expect(global.fetch).toHaveBeenNthCalledWith(
      1,
      expect.stringContaining('/api/local/scorekeeper/active-arcade-session'),
      expect.objectContaining({ method: 'GET' })
    )
    expect(global.fetch).toHaveBeenNthCalledWith(
      2,
      expect.stringContaining('/api/local/scorekeeper/tournaments/winner-candidates?limit=5'),
      expect.objectContaining({ method: 'GET' })
    )
  })

  test('applies and rejects winner candidates through guarded routes', async () => {
    global.fetch
      .mockResolvedValueOnce({ ok: true, status: 200, json: async () => ({ status: 'applied' }) })
      .mockResolvedValueOnce({ ok: true, status: 200, json: async () => ({ status: 'rejected' }) })

    await expect(applyWinnerCandidate('c1')).resolves.toEqual({ status: 'applied' })
    await expect(rejectWinnerCandidate('c1', { reason: 'wrong initials' })).resolves.toEqual({ status: 'rejected' })

    expect(global.fetch).toHaveBeenNthCalledWith(
      1,
      expect.stringContaining('/api/local/scorekeeper/tournaments/winner-candidates/c1/apply'),
      expect.objectContaining({ method: 'POST' })
    )
    expect(global.fetch).toHaveBeenNthCalledWith(
      2,
      expect.stringContaining('/api/local/scorekeeper/tournaments/winner-candidates/c1/reject'),
      expect.objectContaining({
        method: 'POST',
        body: JSON.stringify({ reason: 'wrong initials' })
      })
    )
  })
})
