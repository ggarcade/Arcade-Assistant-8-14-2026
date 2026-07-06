import { describe, expect, it, jest } from '@jest/globals'
import {
  DEWEY_OVERLAY_RUNTIME_STATE_ENDPOINT,
  DEWEY_RUNTIME_FRESHNESS_MS,
  fetchOverlayRuntimeState,
  runtimeStateToOverlaySubject,
  seedOverlaySubjectFromRuntimeState,
} from '../../frontend/src/panels/dewey/deweyOverlayRuntimeSubject.js'

const freshTimestamp = () => new Date(Date.now() - 60 * 1000).toISOString()

describe('Dewey overlay runtime subject seeding', () => {
  it('seeds the active subject when runtime state is fresh in_game with a title', async () => {
    const rememberActiveSubject = jest.fn(subject => ({ ...subject, remembered: true }))

    const result = await seedOverlaySubjectFromRuntimeState({
      loadRuntimeState: jest.fn(async () => ({
        mode: 'in_game',
        game_title: 'Galaga',
        system_id: 'Arcade MAME',
        last_updated: freshTimestamp()
      })),
      rememberActiveSubject
    })

    expect(rememberActiveSubject).toHaveBeenCalledWith({
      title: 'Galaga',
      platform: 'Arcade MAME',
      visual_intent: ''
    })
    expect(result).toEqual({
      title: 'Galaga',
      platform: 'Arcade MAME',
      visual_intent: '',
      remembered: true
    })
  })

  it('fetches runtime state through the existing local proxy endpoint', async () => {
    const fetchMock = jest.fn(async () => ({
      ok: true,
      json: async () => ({ mode: 'idle' })
    }))

    await expect(fetchOverlayRuntimeState(fetchMock, { 'x-scope': 'state' })).resolves.toEqual({ mode: 'idle' })
    expect(fetchMock).toHaveBeenCalledWith(DEWEY_OVERLAY_RUNTIME_STATE_ENDPOINT, {
      headers: { 'x-scope': 'state' }
    })
  })

  it('does not seed a subject while the cabinet is idle', async () => {
    const rememberActiveSubject = jest.fn()

    const result = await seedOverlaySubjectFromRuntimeState({
      loadRuntimeState: jest.fn(async () => ({
        mode: 'idle',
        game_title: 'Galaga',
        system_id: 'Arcade MAME',
        last_updated: freshTimestamp()
      })),
      rememberActiveSubject
    })

    expect(result).toBeNull()
    expect(rememberActiveSubject).not.toHaveBeenCalled()
  })

  it('does not invent a subject when the runtime title is missing', () => {
    expect(runtimeStateToOverlaySubject({
      mode: 'in_game',
      game_title: '',
      system_id: 'Arcade MAME',
      last_updated: freshTimestamp()
    })).toBeNull()
  })

  it('does not seed a subject from 25-hour-old runtime state', () => {
    const nowMs = Date.parse('2026-06-12T16:00:00.000Z')
    const staleTimestamp = new Date(nowMs - 25 * 60 * 60 * 1000).toISOString()

    expect(runtimeStateToOverlaySubject({
      mode: 'in_game',
      game_title: 'Galaga',
      system_id: 'Arcade MAME',
      last_updated: staleTimestamp
    }, nowMs)).toBeNull()
  })

  it('does not seed a subject when last_updated is missing', () => {
    expect(runtimeStateToOverlaySubject({
      mode: 'in_game',
      game_title: 'Galaga',
      system_id: 'Arcade MAME'
    })).toBeNull()
  })

  it('uses only runtime contract fields when stale legacy fields are present', () => {
    const subject = runtimeStateToOverlaySubject({
      mode: 'in_game',
      game_title: 'Galaga',
      system_id: 'Arcade MAME',
      last_updated: freshTimestamp(),
      launched_at: '2026-06-10T10:00:00.000Z',
      game_rom: 'Spider-Man',
      platform: 'Legacy Platform'
    })

    expect(subject).toEqual({
      title: 'Galaga',
      platform: 'Arcade MAME',
      visual_intent: ''
    })
  })

  it('documents the 24-hour RUNTIME-1 freshness window', () => {
    expect(DEWEY_RUNTIME_FRESHNESS_MS).toBe(24 * 60 * 60 * 1000)
  })
})
