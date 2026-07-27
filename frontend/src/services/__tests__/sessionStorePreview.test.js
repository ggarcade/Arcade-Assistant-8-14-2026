import assert from 'node:assert/strict'
import test from 'node:test'

class MemoryStorage {
  constructor() {
    this.values = new Map()
  }

  get length() {
    return this.values.size
  }

  getItem(key) {
    return this.values.has(key) ? this.values.get(key) : null
  }

  setItem(key, value) {
    this.values.set(key, String(value))
  }

  removeItem(key) {
    this.values.delete(key)
  }

  key(index) {
    return [...this.values.keys()][index] ?? null
  }
}

test('active Blinky preview persists with the conversation and can be cleared', async () => {
  const localStorage = new MemoryStorage()
  const sessionStorage = new MemoryStorage()
  globalThis.window = { localStorage, sessionStorage, __AA_DEVICE_ID__: 'cabinet-test' }

  try {
    const store = await import(`../sessionStore.js?preview-test=${Date.now()}`)
    const preview = {
      type: 'blinky_capability_action',
      capabilityId: 'led.profile.apply',
      action: 'apply',
      payload: { previewId: 'preview-1' },
      preview: {
        status: 'ready',
        requestId: 'request-1',
        previewId: 'preview-1',
        refreshAction: {
          type: 'blinky_capability_action',
          capabilityId: 'led.profile.apply',
          action: 'preview',
          requestId: 'request-1',
          payload: { profile: { profile_name: 'night' } },
        },
        recoveryAction: {
          type: 'open_natural_fit',
          label: 'OPEN NATURAL FIT',
        },
      },
    }

    store.saveConversation('blinky', 'operator', [
      { role: 'user', text: 'Make it blue', ts: '2026-07-24T12:00:00.000Z' },
    ])
    store.saveActivePreview('blinky', 'operator', preview)
    assert.deepEqual(store.loadActivePreview('blinky', 'operator'), preview)
    assert.equal(store.loadActivePreview('blinky', 'operator').preview.recoveryAction.type, 'open_natural_fit')
    assert.equal(store.loadActivePreview('blinky', 'guest'), null)

    const guestPreview = {
      ...preview,
      payload: { previewId: 'guest-preview' },
      preview: {
        ...preview.preview,
        requestId: 'guest-request',
        previewId: 'guest-preview',
      },
    }
    store.saveActivePreview('blinky', 'guest', guestPreview)
    assert.deepEqual(store.loadActivePreview('blinky', 'guest'), guestPreview)
    assert.deepEqual(store.loadActivePreview('blinky', 'operator'), preview)

    store.saveConversation('blinky', 'operator', [
      { role: 'assistant', text: 'Preview ready.', ts: '2026-07-24T12:00:01.000Z' },
    ])
    assert.deepEqual(store.loadActivePreview('blinky', 'operator'), preview)

    store.saveActivePreview('blinky', 'operator', null)
    assert.equal(store.loadActivePreview('blinky', 'operator'), null)
  } finally {
    delete globalThis.window
  }
})
