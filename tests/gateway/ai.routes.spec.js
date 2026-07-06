import request from 'supertest'
import express from 'express'
import registerAIRoutes from '../../gateway/routes/ai.js'

const app = express()
app.use(express.json())
registerAIRoutes(app)

beforeEach(() => {
  delete process.env.AA_LEGACY_AI_CHAT_ENABLED
})

test('410 when legacy AI chat route is disabled by default', async () => {
  const r = await request(app)
    .post('/api/ai/chat')
    .set('x-scope', 'state')
    .send({})

  expect(r.status).toBe(410)
  expect(r.body.code).toBe('LEGACY_AI_CHAT_DISABLED')
  expect(r.body.guidance.dewey).toBe('/api/local/dewey/chat')
})

test('410 when legacy AI chat stream route is disabled by default', async () => {
  const r = await request(app)
    .get('/api/ai/chat/stream')

  expect(r.status).toBe(410)
  expect(r.body.code).toBe('LEGACY_AI_CHAT_DISABLED')
  expect(r.body.guidance.chuck).toBe('/api/local/chuck/chat')
})

test('400 when messages missing and legacy AI chat route is enabled', async () => {
  process.env.AA_LEGACY_AI_CHAT_ENABLED = 'true'

  const r = await request(app)
    .post('/api/ai/chat')
    .set('x-scope', 'state')
    .send({})

  expect(r.status).toBe(400)
  expect(r.body.code).toBe('BAD_REQUEST')
})

// Note: Tool passthrough tests require real API keys or more complex mocking setup
// For now, we verify the route accepts tools parameter without error
test('accepts tools parameter without error when legacy AI chat route is enabled (requires API key for full test)', async () => {
  process.env.AA_LEGACY_AI_CHAT_ENABLED = 'true'

  const tools = [
    {
      name: 'launch_game',
      description: 'Launch a game from LaunchBox',
      input_schema: {
        type: 'object',
        properties: {
          game_id: { type: 'string', description: 'The game ID to launch' }
        },
        required: ['game_id']
      }
    }
  ]

  const r = await request(app)
    .post('/api/ai/chat')
    .set('x-scope', 'state')
    .send({
      provider: 'claude',
      messages: [{ role: 'user', content: 'Launch MAME game 12345' }],
      tools
    })

  // Will fail with NOT_CONFIGURED (501) if no API key is set, which is expected
  // The important part is that it doesn't fail with a parsing error
  expect([200, 501]).toContain(r.status)
  if (r.status === 501) {
    expect(r.body.code).toBe('NOT_CONFIGURED')
  }
  // If 200, tools were accepted and processed successfully
})

