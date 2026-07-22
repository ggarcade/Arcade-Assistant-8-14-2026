import assert from 'node:assert/strict';
import test from 'node:test';

import {
  buildChuckTeachReview,
  chuckSetupWorkflowReducer,
  CHUCK_SETUP_STATES,
  createInitialChuckSetupWorkflowState,
  getChuckTeachTarget,
  getChuckSetupTargets,
  mappingKeyForTarget,
} from '../chuckSetupWorkflow.js';

test('guided setup reducer follows board proof to teach, review, save, and verified states', () => {
  let state = createInitialChuckSetupWorkflowState();
  state = chuckSetupWorkflowReducer(state, { type: 'START_SETUP', boardDetected: true });
  assert.equal(state.state, CHUCK_SETUP_STATES.BOARD_DETECTED);

  state = chuckSetupWorkflowReducer(state, { type: 'INPUT_PROVEN' });
  assert.equal(state.state, CHUCK_SETUP_STATES.INPUT_PROVEN);

  const target = getChuckTeachTarget('p1.up');
  state = chuckSetupWorkflowReducer(state, { type: 'SELECT_TARGET', target });
  assert.equal(state.state, CHUCK_SETUP_STATES.TEACHING);
  assert.equal(state.activeTarget.id, 'p1.up');
  assert.match(state.lastMessage, /Arming the input listener for P1 Up/);

  state = chuckSetupWorkflowReducer(state, { type: 'CAPTURE_ACCEPTED', target });
  assert.equal(state.state, CHUCK_SETUP_STATES.INPUT_PROVEN);
  assert.deepEqual(state.completedTargetIds, ['p1.up']);
  assert.match(state.lastMessage, /Input received\. P1 Up is set\./);

  state = chuckSetupWorkflowReducer(state, { type: 'ENTER_REVIEW' });
  assert.equal(state.state, CHUCK_SETUP_STATES.REVIEW);

  state = chuckSetupWorkflowReducer(state, { type: 'SAVE_PREVIEWED' });
  assert.equal(state.state, CHUCK_SETUP_STATES.SAVE_PREVIEWED);

  state = chuckSetupWorkflowReducer(state, { type: 'SAVED', timestamp: '2026-07-02T01:00:00.000Z' });
  assert.equal(state.state, CHUCK_SETUP_STATES.SAVED);
  assert.equal(state.lastSavedAt, '2026-07-02T01:00:00.000Z');

  state = chuckSetupWorkflowReducer(state, { type: 'VERIFIED', timestamp: '2026-07-02T01:00:01.000Z' });
  assert.equal(state.state, CHUCK_SETUP_STATES.VERIFIED);
  assert.equal(state.lastVerifiedAt, '2026-07-02T01:00:01.000Z');
});

test('capture rejection keeps Chuck waiting on the selected target', () => {
  const target = getChuckTeachTarget('p1.button1');
  let state = chuckSetupWorkflowReducer(
    createInitialChuckSetupWorkflowState(),
    { type: 'INPUT_PROVEN' },
  );
  state = chuckSetupWorkflowReducer(state, { type: 'SELECT_TARGET', target });
  state = chuckSetupWorkflowReducer(state, {
    type: 'CAPTURE_REJECTED',
    message: 'That input came from another device.',
  });

  assert.equal(state.state, CHUCK_SETUP_STATES.TEACHING);
  assert.equal(state.activeTarget.id, 'p1.button1');
  assert.equal(state.rejectedCapture, 'That input came from another device.');
});

test('SEL target writes coin mapping while keeping the GUI label human-readable', () => {
  const target = getChuckTeachTarget('p1.select');
  assert.equal(target.label, 'P1 Select / Coin');
  assert.equal(mappingKeyForTarget(target), 'p1.coin');
});

test('teach review reports required missing targets, duplicate raw inputs, and wrong-source captures', () => {
  const review = buildChuckTeachReview({
    mapping: {
      'p1.up': {
        raw_input: { keycode: 'JOYCODE_1_HAT1UP' },
        source_matches_cabinet: true,
      },
      'p1.down': {
        raw_input: { keycode: 'JOYCODE_1_HAT1UP' },
        source_matches_cabinet: true,
      },
      'p1.left': {
        raw_input: { keycode: 'JOYCODE_1_HAT1LEFT' },
        source_matches_cabinet: false,
      },
    },
    pendingMappings: {
      'p1.coin': {
        raw_input: { keycode: 'JOYCODE_1_SELECT' },
        source_matches_cabinet: true,
      },
    },
  });

  assert.ok(review.requiredMissing.some((entry) => entry.mappingKey === 'p1.right'));
  assert.equal(review.duplicates.length, 1);
  assert.deepEqual(
    review.duplicates[0].map((entry) => entry.mappingKey),
    ['p1.up', 'p1.down'],
  );
  assert.deepEqual(review.mismatches.map((entry) => entry.mappingKey), ['p1.left']);
  assert.equal(review.ready, false);
});

test('guided setup derives the required control set from the authoritative cabinet topology', () => {
  const twoPlayer = getChuckSetupTargets('2p');
  const fourPlayer = getChuckSetupTargets('4p');

  assert.equal(twoPlayer.length, 28);
  assert.equal(fourPlayer.length, 48);
  assert.ok(fourPlayer.some((entry) => entry.id === 'p3.button3'));
  assert.ok(fourPlayer.some((entry) => entry.id === 'p4.button4'));
  assert.ok(!fourPlayer.some((entry) => entry.id === 'p3.button5'));
  assert.ok(!fourPlayer.some((entry) => entry.id === 'p4.button5'));
});

test('two-player review does not invent player-three or player-four requirements', () => {
  const mapping = Object.fromEntries(
    getChuckSetupTargets('2p').map((entry, index) => [
      mappingKeyForTarget(entry),
      {
        raw_input: { keycode: `XINPUT_${index < 14 ? 0 : 1}_CONTROL_${index}` },
        source_matches_cabinet: true,
      },
    ]),
  );

  const review = buildChuckTeachReview({ mapping, pendingMappings: {}, playerMode: '2p' });

  assert.equal(review.requiredMissing.length, 0);
  assert.equal(review.duplicates.length, 0);
  assert.equal(review.ready, true);
});
