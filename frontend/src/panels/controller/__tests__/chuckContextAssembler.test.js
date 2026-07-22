import assert from 'node:assert/strict';
import test from 'node:test';

import { chuckContextAssembler } from '../chuckContextAssembler.js';

test('Chuck context carries canonical topology, mapping blockers, mode, audience, and history count', async () => {
  const originalFetch = globalThis.fetch;
  globalThis.fetch = async () => ({
    ok: true,
    async json() {
      return {
        connected_board: {
          status: 'connected',
          name: 'PactoTech 2000T',
          vid: '0x045e',
          pid: '0x028e',
          players: 2,
        },
        saved_mapping: { name: 'Brook UFB', status: 'stale' },
        warnings: [{ code: 'board_identity_mismatch', severity: 'warning', title: 'Mapping is stale' }],
        cabinet_snapshot: {
          ready: false,
          topology: { player_mode: '2p', player_capacity: 2, required_count: 28 },
          mapping: {
            status: 'stale',
            missing_controls: [],
            empty_controls: ['p1.up'],
            duplicate_controls: [['p1.coin', 'p2.coin']],
          },
          input_proof: { status: 'stale' },
          blockers: [{ code: 'saved_board_mismatch' }],
        },
      };
    },
  });

  try {
    const context = await chuckContextAssembler({
      mode: 'voice',
      sessionAudience: 'customer',
      history: [{ role: 'user', content: 'What is connected?' }],
    });

    assert.equal(context.tier1.contextStatus, 'ready');
    assert.equal(context.tier1.hardware.boardName, 'PactoTech 2000T');
    assert.equal(context.tier1.session.playerMode, '2p');
    assert.equal(context.tier1.session.turnMode, 'voice');
    assert.equal(context.tier1.session.sessionAudience, 'customer');
    assert.equal(context.tier1.session.recentTurnCount, 1);
    assert.equal(context.tier1.mappingReadiness.status, 'stale');
    assert.deepEqual(context.tier1.mappingReadiness.emptyControls, ['p1.up']);
    assert.deepEqual(context.tier3.ownership.chuckOwns, ['mame', 'mame_gamepad', 'model2', 'supermodel']);
  } finally {
    globalThis.fetch = originalFetch;
  }
});

test('Chuck context fails visibly when canonical status cannot be loaded', async () => {
  const originalFetch = globalThis.fetch;
  globalThis.fetch = async () => ({ ok: false, status: 503 });

  try {
    const context = await chuckContextAssembler();
    assert.equal(context.tier1.contextStatus, 'unavailable');
    assert.match(context.tier1.contextError, /503/);
    assert.equal(context.tier1.session.playerMode, 'unknown');
  } finally {
    globalThis.fetch = originalFetch;
  }
});
