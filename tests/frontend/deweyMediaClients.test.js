import { afterEach, beforeEach, describe, expect, it, jest } from '@jest/globals';

import { resolveGameMedia } from '../../frontend/src/services/deweyResolveClient.js';
import { searchArcadeLore } from '../../frontend/src/services/deweySearchClient.js';

let originalFetch;

const response = (body, options = {}) => ({
  ok: options.ok ?? true,
  status: options.status ?? 200,
  statusText: options.statusText || '',
  json: async () => body,
});

beforeEach(() => {
  originalFetch = global.fetch;
  global.fetch = jest.fn();
});

afterEach(() => {
  global.fetch = originalFetch;
  jest.restoreAllMocks();
});

describe('Dewey media/search clients', () => {
  it('returns unavailable when lore search rejects', async () => {
    global.fetch.mockRejectedValue(new Error('socket closed'));

    const result = await searchArcadeLore('Robotron history');

    expect(result).toMatchObject({
      status: 'unavailable',
      items: [],
      error: { type: 'network' },
    });
  });

  it('returns unavailable when lore search gets a 503', async () => {
    global.fetch.mockResolvedValue(response({ message: 'warming' }, {
      ok: false,
      status: 503,
      statusText: 'Service Unavailable',
    }));

    const result = await searchArcadeLore('Robotron history');

    expect(result).toMatchObject({
      status: 'unavailable',
      items: [],
      error: { type: 'http', status: 503 },
    });
  });

  it('returns miss for an empty lore-search 200', async () => {
    global.fetch.mockResolvedValue(response({ items: [] }));

    const result = await searchArcadeLore('unknown arcade cabinet');

    expect(result).toMatchObject({
      status: 'miss',
      items: [],
    });
  });

  it('returns ok for a lore-search 200 with items', async () => {
    global.fetch.mockResolvedValue(response({ items: [{ title: 'Robotron: 2084' }] }));

    const result = await searchArcadeLore('Robotron history');

    expect(result).toMatchObject({
      status: 'ok',
      items: [{ title: 'Robotron: 2084' }],
    });
  });

  it('returns unavailable when media resolve rejects', async () => {
    global.fetch.mockRejectedValue(new Error('gateway down'));

    const result = await resolveGameMedia('show me Robotron cabinet art');

    expect(result).toMatchObject({
      status: 'unavailable',
      found: false,
      images: [],
      source: 'unavailable',
      error: { type: 'network' },
    });
  });

  it('returns unavailable when media resolve gets a 503', async () => {
    global.fetch.mockResolvedValue(response({ message: 'warming' }, {
      ok: false,
      status: 503,
      statusText: 'Service Unavailable',
    }));

    const result = await resolveGameMedia('show me Robotron cabinet art');

    expect(result).toMatchObject({
      status: 'unavailable',
      found: false,
      images: [],
      source: 'unavailable',
      error: { type: 'http', status: 503 },
    });
  });

  it('returns miss for a clean media-resolve 200 with no match', async () => {
    global.fetch.mockResolvedValue(response({ found: false, game: null, images: [], source: 'resolver' }));

    const result = await resolveGameMedia('show me Banana Wizard cabinet art');

    expect(result).toMatchObject({
      status: 'miss',
      found: false,
      images: [],
      source: 'resolver',
    });
  });

  it('returns ok for a clean media-resolve 200 with a matched game', async () => {
    global.fetch.mockResolvedValue(response({
      found: true,
      game: { title: 'Robotron: 2084' },
      images: [],
      source: 'resolver',
    }));

    const result = await resolveGameMedia('show me Robotron cabinet art');

    expect(result).toMatchObject({
      status: 'ok',
      found: true,
      game: { title: 'Robotron: 2084' },
      images: [],
      source: 'resolver',
    });
  });
});
