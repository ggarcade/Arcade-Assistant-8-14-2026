import assert from 'node:assert/strict';
import test from 'node:test';

import {
  PLAYER_LABELS,
  buildFixPulseMap,
  describeWrites,
  execCardLabels,
  gridKeyFromControlKey,
  normalizeExplain,
  playerFromControlKey,
  playersInChanges,
} from '../chuckProposedFix.js';

test('playerFromControlKey reads the player prefix and rejects junk', () => {
  assert.equal(playerFromControlKey('p1.coin'), 'p1');
  assert.equal(playerFromControlKey('P2.BUTTON8'), 'p2');
  assert.equal(playerFromControlKey('p5.button1'), null);
  assert.equal(playerFromControlKey('p1.button9'), null);
  assert.equal(playerFromControlKey('joystick'), null);
  assert.equal(playerFromControlKey(null), null);
});

test('gridKeyFromControlKey maps coin onto the SEL utility button', () => {
  assert.equal(gridKeyFromControlKey('p1.coin'), 'select');
  assert.equal(gridKeyFromControlKey('p1.select'), 'select');
  assert.equal(gridKeyFromControlKey('p3.button2'), 'button2');
  assert.equal(gridKeyFromControlKey('p2.up'), 'up');
  assert.equal(gridKeyFromControlKey('bogus'), null);
});

test('normalizeExplain keeps valid changes and drops unrecognized control keys', () => {
  const explain = normalizeExplain({
    summary: 'Player 1 coin moves to Button 8.',
    why: 'Select is not wired on this stick.',
    writes: ['config/mappings/controls.json', '', 42],
    changes: [
      {
        control_key: 'p1.coin',
        label: 'P1 Coin',
        from: 'Select (not wired)',
        to: 'Button 8',
        from_control_key: 'p1.select',
        to_control_key: 'p1.button8',
      },
      { control_key: 'p9.hyperdrive', label: 'nope' },
      'not-an-object',
    ],
  });

  assert.ok(explain);
  assert.equal(explain.summary, 'Player 1 coin moves to Button 8.');
  assert.deepEqual(explain.writes, ['config/mappings/controls.json']);
  assert.equal(explain.changes.length, 1);
  assert.equal(explain.changes[0].player, 'p1');
  assert.equal(explain.changes[0].to_control_key, 'p1.button8');
});

test('normalizeExplain returns null when nothing is renderable', () => {
  assert.equal(normalizeExplain(null), null);
  assert.equal(normalizeExplain('text'), null);
  assert.equal(normalizeExplain({}), null);
  assert.equal(normalizeExplain({ changes: [{ control_key: 'garbage' }] }), null);
});

test('buildFixPulseMap lights from/to on the right player card', () => {
  const map = buildFixPulseMap([
    {
      control_key: 'p2.coin',
      from_control_key: 'p2.select',
      to_control_key: 'p2.button8',
    },
  ]);

  assert.deepEqual(map, { p2: { select: 'from', button8: 'to' } });
});

test('buildFixPulseMap falls back to the named control and lets to win collisions', () => {
  const map = buildFixPulseMap([
    { control_key: 'p1.button3' },
    { control_key: 'p1.up', from_control_key: 'p1.button3' },
  ]);

  assert.equal(map.p1.button3, 'to');
  assert.equal(map.p1.up, 'to');
});

test('buildFixPulseMap never lights junk keys', () => {
  const map = buildFixPulseMap([
    { control_key: 'p1.warp', from_control_key: 'p6.button1', to_control_key: 'p1.button99' },
  ]);
  assert.deepEqual(map, {});
});

test('playersInChanges groups and sorts the players being worked on', () => {
  const players = playersInChanges([
    { control_key: 'p2.button1', player: 'p2' },
    { control_key: 'p1.coin' },
    { control_key: 'p2.start' },
  ]);
  assert.deepEqual(players, ['p1', 'p2']);
  assert.equal(PLAYER_LABELS.p2, 'Player 2');
});

test('execCardLabels uses outcome verbs, not EXECUTE', () => {
  assert.deepEqual(execCardLabels('preview'), { confirm: 'Show me first', cancel: 'Not now' });
  assert.deepEqual(execCardLabels('apply'), { confirm: 'Yes, change it', cancel: 'Not now' });
  assert.deepEqual(execCardLabels(undefined), { confirm: 'Yes, change it', cancel: 'Not now' });
});

test('describeWrites states the has-anything-happened truth', () => {
  assert.match(describeWrites({ writes: [] }, 'preview'), /Nothing has changed yet/);
  assert.match(describeWrites({ writes: ['a'] }, 'preview'), /Nothing has changed yet/);
  assert.match(
    describeWrites({ writes: ['config/mappings/controls.json'] }, 'apply'),
    /Writes: config\/mappings\/controls\.json — a backup is made first/,
  );
});
