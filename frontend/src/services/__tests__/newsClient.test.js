import { afterEach, beforeEach, describe, expect, it, jest } from '@jest/globals'

import {
  getCacheStats,
  getHeadlines,
  refreshHeadlines
} from '../newsClient.js'

let originalFetch

function jsonResponse(body, status = 200) {
  return new Response(JSON.stringify(body), {
    status,
    headers: { 'content-type': 'application/json' }
  })
}

describe('newsClient', () => {
  beforeEach(() => {
    originalFetch = global.fetch
  })

  afterEach(() => {
    global.fetch = originalFetch
    jest.restoreAllMocks()
  })

  it('fetches headlines with Dewey News state headers', async () => {
    global.fetch = jest.fn(async (url, init = {}) => {
      expect(url).toBe('/api/local/news/headlines?limit=10&source=ign&search=robotron')
      expect(init.method).toBe('GET')
      expect(init.headers['x-panel']).toBe('dewey-news')
      expect(init.headers['x-scope']).toBe('state')
      return jsonResponse({ headlines: [] })
    })

    await expect(getHeadlines({ limit: 10, source: 'ign', search: 'robotron' })).resolves.toEqual({
      headlines: []
    })
  })

  it('refreshes headlines with state-scope mutation headers', async () => {
    global.fetch = jest.fn(async (url, init = {}) => {
      expect(url).toBe('/api/local/news/refresh')
      expect(init.method).toBe('POST')
      expect(init.headers['x-panel']).toBe('dewey-news')
      expect(init.headers['x-scope']).toBe('state')
      return jsonResponse({ success: true })
    })

    await expect(refreshHeadlines()).resolves.toEqual({ success: true })
  })

  it('fetches cache stats with state headers', async () => {
    global.fetch = jest.fn(async (url, init = {}) => {
      expect(url).toBe('/api/local/news/stats')
      expect(init.headers['x-panel']).toBe('dewey-news')
      return jsonResponse({ cache_valid: true })
    })

    await expect(getCacheStats()).resolves.toEqual({ cache_valid: true })
  })
})
