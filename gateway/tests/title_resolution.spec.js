import { afterEach, describe, expect, it, jest } from '@jest/globals';

import {
  candidateBelongsToPending,
  dedupeCandidatesById,
  findDominantLastOfferedCandidate,
  resolveTitle,
  resolveTitleOnPlatform,
  strongTitleCandidates,
  titleSimilarity
} from '../services/titleResolution.js';
import { __clearTitleAliasCacheForTests, applyTitleAlias } from '../services/titleAliasResolver.js';

const originalFetch = global.fetch;

function jsonResponse(body, status = 200) {
  return new Response(JSON.stringify(body), {
    status,
    headers: { 'content-type': 'application/json' }
  });
}

describe('titleResolution foundation module', () => {
  afterEach(() => {
    jest.restoreAllMocks();
    global.fetch = originalFetch;
    __clearTitleAliasCacheForTests();
  });

  it('keeps title matching helpers behind one module', () => {
    expect(titleSimilarity('10-Year fight', '10-Yard Fight')).toBeGreaterThan(0.75);
    expect(dedupeCandidatesById([{ id: 10 }, { id: '10' }, { id: '11' }])).toHaveLength(2);
    expect(candidateBelongsToPending({ id: 10 }, [{ id: '10' }])).toBe(true);
  });

  it('normalizes speech aliases before last-offered matching', () => {
    const match = findDominantLastOfferedCandidate('Technoble', [
      { id: '10-yard', title: '10-Yard Fight', platform: 'Arcade MAME' },
      { id: 'tecmo', title: 'Tecmo Bowl', platform: 'Nintendo Entertainment System' }
    ]);

    expect(match).toMatchObject({
      candidate: { id: 'tecmo', title: 'Tecmo Bowl' },
      requestedTitle: 'Tecmo Bowl'
    });
  });

  it('resolves Greg packmate STT alias through the shared title ledger', () => {
    expect(applyTitleAlias('packmate')).toBe('Pac-Man');
  });

  it('resolves Ms. Packman STT spelling through the shared title ledger', () => {
    expect(applyTitleAlias('Ms. Packman')).toBe('Ms. Pac-Man');
  });

  it('resolves through an in-memory candidate pool without backend access', async () => {
    const result = await resolveTitle('Technoble', {
      candidatePool: [
        { id: 'tecmo', title: 'Tecmo Bowl', platform: 'Nintendo Entertainment System' },
        { id: 'nfl', title: 'NFL Blitz', platform: 'Arcade MAME' }
      ]
    });

    expect(result).toMatchObject({
      dominant: { id: 'tecmo' },
      source: 'last_offered'
    });
  });

  it('keeps platform-specific backend resolution filtered to the requested platform', async () => {
    const arcadeCandidate = { id: 'arcade-galaga', title: 'Galaga', platform: 'Arcade MAME' };
    const nesCandidate = { id: 'nes-galaga', title: 'Galaga', platform: 'Nintendo Entertainment System' };

    global.fetch = jest.fn(async (url, init = {}) => {
      const parsed = new URL(String(url));
      if (parsed.pathname === '/api/launchbox/resolve') {
        return jsonResponse({
          status: 'resolved',
          game: nesCandidate,
          candidates: [nesCandidate]
        });
      }
      if (parsed.pathname === '/api/launchbox/games') {
        expect(parsed.searchParams.get('platform')).toBe('Arcade MAME');
        return jsonResponse({ games: [arcadeCandidate], total: 1 });
      }
      return jsonResponse({}, 404);
    });

    const resolved = await resolveTitleOnPlatform('http://backend.test', {}, 'Galaga', 'Arcade MAME', 10);

    expect(resolved).toMatchObject({
      candidate: arcadeCandidate,
      source: 'backend_games_platform_exact'
    });
  });

  it('preserves exact-or-contained supersession matching', () => {
    const matches = strongTitleCandidates([
      { id: 'super', title: 'Super Mario Bros.' },
      { id: 'mario', title: 'Mario Bros.' },
      { id: 'zelda', title: 'The Legend of Zelda' }
    ], 'Mario Bros');

    expect(matches.map(candidate => candidate.id)).toEqual(['mario', 'super']);
  });
});
