import { afterAll, beforeAll, describe, expect, it, jest } from '@jest/globals'
import express from 'express'
import request from 'supertest'

const jsonResponse = (body, status = 200) => new Response(JSON.stringify(body), {
  status,
  headers: { 'content-type': 'application/json' }
})

describe('Blinky commercial runtime callbacks', () => {
  let app
  let originalFetch
  let blinkyRoutes

  beforeAll(async () => {
    originalFetch = global.fetch
    ;({ default: blinkyRoutes } = await import(
      `../routes/blinky.js?runtime=${Date.now()}`
    ))
    app = express()
    app.use(express.json())
    app.locals.fastapiUrl = 'http://fastapi.test'
    app.use('/api/local/blinky', blinkyRoutes)
  })

  afterAll(() => {
    global.fetch = originalFetch
    jest.restoreAllMocks()
  })

  it('forwards the authenticated vendor GET callback without renderer headers', async () => {
    global.fetch = jest.fn(async () => jsonResponse({ status: 'started' }))

    const response = await request(app)
      .get('/api/local/blinky/runtime/game-start')
      .query({ token: 'opaque-test-token', game: 'mslug', system: 'MAME' })

    expect(response.status).toBe(200)
    expect(global.fetch).toHaveBeenCalledTimes(1)
    expect(global.fetch.mock.calls[0][0]).toBe(
      'http://fastapi.test/api/local/led/blinky/runtime/game-start'
      + '?token=opaque-test-token&game=mslug&system=MAME'
    )
    expect(global.fetch.mock.calls[0][1].headers).not.toHaveProperty('x-device-id')
    expect(global.fetch.mock.calls[0][1].headers).not.toHaveProperty('x-scope')
  })

  it('keeps ordinary Blinky reads behind the renderer device boundary', async () => {
    global.fetch = jest.fn()

    const response = await request(app)
      .get('/api/local/blinky/design/preferences')

    expect(response.status).toBe(400)
    expect(response.body.error).toBe('missing_device_id')
    expect(global.fetch).not.toHaveBeenCalled()
  })

  it('forwards the reviewed-preview safety header on commercial writes', async () => {
    global.fetch = jest.fn(async () => jsonResponse({ status: 'applied' }))

    const response = await request(app)
      .post('/api/local/blinky/design/publication/apply')
      .set('x-device-id', 'cabinet-test')
      .set('x-scope', 'config')
      .set('x-panel', 'led-blinky')
      .set('x-turn-mode', 'chat')
      .set('x-aa-preview-required', 'true')
      .send({ preview_id: 'reviewed-preview' })

    expect(response.status).toBe(200)
    expect(global.fetch).toHaveBeenCalledTimes(1)
    expect(global.fetch.mock.calls[0][1].headers['x-aa-preview-required']).toBe('true')
    expect(global.fetch.mock.calls[0][1].headers['x-turn-mode']).toBe('chat')
  })

  it('rejects a runtime callback that did not originate on loopback', async () => {
    global.fetch = jest.fn()
    const externalApp = express()
    externalApp.use((req, _res, next) => {
      Object.defineProperty(req.socket, 'remoteAddress', {
        configurable: true,
        value: '192.0.2.44'
      })
      next()
    })
    externalApp.locals.fastapiUrl = 'http://fastapi.test'
    externalApp.use('/api/local/blinky', blinkyRoutes)

    const response = await request(externalApp)
      .get('/api/local/blinky/runtime/game-quit')
      .query({ token: 'opaque-test-token' })

    expect(response.status).toBe(403)
    expect(response.body.error).toBe('runtime_callback_forbidden')
    expect(global.fetch).not.toHaveBeenCalled()
  })
})
