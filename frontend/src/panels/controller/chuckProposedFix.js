/**
 * chuckProposedFix.js
 * ═══════════════════════════════════════════════════════════════════
 * Pure helpers for the Proposed-Fix Interpreter Card (CHUCK-FIXCARD-01).
 *
 * Chuck's chat action blocks may carry an optional `explain` payload that
 * describes a proposed change in plain English plus grid control keys.
 * The GUI — never the LLM — performs the button light-up sequence, so
 * everything here validates hard and drops anything it does not
 * recognize: the failure mode must be "no animation", never "wrong
 * animation".
 */

// Strict control-key grammar. Anything outside this never reaches the grid.
const CONTROL_KEY_RE = /^p([1-4])\.(button[1-8]|up|down|left|right|coin|start|select)$/;

export const PLAYER_LABELS = {
  p1: 'Player 1',
  p2: 'Player 2',
  p3: 'Player 3',
  p4: 'Player 4',
};

export function playerFromControlKey(controlKey) {
  const match = CONTROL_KEY_RE.exec(String(controlKey || '').trim().toLowerCase());
  return match ? `p${match[1]}` : null;
}

/** Grid lookup key for a control: the SEL utility button renders `coin`. */
export function gridKeyFromControlKey(controlKey) {
  const match = CONTROL_KEY_RE.exec(String(controlKey || '').trim().toLowerCase());
  if (!match) return null;
  return match[2] === 'coin' ? 'select' : match[2];
}

function cleanControlKey(value) {
  const text = String(value || '').trim().toLowerCase();
  return CONTROL_KEY_RE.test(text) ? text : null;
}

function cleanText(value, maxLength = 220) {
  if (typeof value !== 'string') return '';
  return value.trim().slice(0, maxLength);
}

/**
 * Validate and normalize an action block's `explain` payload.
 * Returns null when there is nothing renderable — callers then fall back
 * to the legacy display-only card, so a sloppy LLM payload degrades to
 * exactly today's behavior.
 */
export function normalizeExplain(rawExplain) {
  if (!rawExplain || typeof rawExplain !== 'object' || Array.isArray(rawExplain)) {
    return null;
  }

  const summary = cleanText(rawExplain.summary);
  const why = cleanText(rawExplain.why);
  const writes = Array.isArray(rawExplain.writes)
    ? rawExplain.writes.map((entry) => cleanText(entry, 160)).filter(Boolean).slice(0, 6)
    : [];

  const changes = (Array.isArray(rawExplain.changes) ? rawExplain.changes : [])
    .map((change) => {
      if (!change || typeof change !== 'object') return null;
      const controlKey = cleanControlKey(change.control_key);
      if (!controlKey) return null;
      return {
        control_key: controlKey,
        player: playerFromControlKey(controlKey),
        label: cleanText(change.label, 60) || controlKey,
        from: cleanText(change.from, 80),
        to: cleanText(change.to, 80),
        from_control_key: cleanControlKey(change.from_control_key),
        to_control_key: cleanControlKey(change.to_control_key),
      };
    })
    .filter(Boolean)
    .slice(0, 8);

  if (!summary && !changes.length) return null;

  return { summary, why, writes, changes };
}

/**
 * Build the per-player pulse map the grid consumes:
 *   { p1: { select: 'from', button8: 'to' }, ... }
 * `to` wins collisions so the destination button always reads as the
 * destination even when a change lists the same control twice.
 */
export function buildFixPulseMap(changes) {
  const map = {};
  const put = (controlKey, phase) => {
    const player = playerFromControlKey(controlKey);
    const gridKey = gridKeyFromControlKey(controlKey);
    if (!player || !gridKey) return;
    if (!map[player]) map[player] = {};
    if (map[player][gridKey] === 'to') return;
    map[player][gridKey] = phase;
  };

  (Array.isArray(changes) ? changes : []).forEach((change) => {
    if (!change || typeof change !== 'object') return;
    if (change.from_control_key) put(change.from_control_key, 'from');
    if (change.to_control_key) {
      put(change.to_control_key, 'to');
    } else if (change.control_key) {
      // No explicit destination: the named control itself is what changes.
      put(change.control_key, 'to');
    }
  });

  return map;
}

/** Sorted players referenced by a change set, for card grouping. */
export function playersInChanges(changes) {
  const seen = new Set();
  (Array.isArray(changes) ? changes : []).forEach((change) => {
    const player = change?.player || playerFromControlKey(change?.control_key);
    if (player) seen.add(player);
  });
  return [...seen].sort();
}

/** Outcome-verb button labels: nobody's mom clicks EXECUTE. */
export function execCardLabels(action) {
  if (String(action || '').toLowerCase() === 'preview') {
    return { confirm: 'Show me first', cancel: 'Not now' };
  }
  return { confirm: 'Yes, change it', cancel: 'Not now' };
}

/** The fixed "has anything happened yet" line of the card rhythm. */
export function describeWrites(explain, action) {
  const isPreview = String(action || '').toLowerCase() === 'preview';
  const writes = explain?.writes || [];
  if (isPreview || !writes.length) {
    return 'Nothing has changed yet. This step only shows you the plan.';
  }
  return `Writes: ${writes.join(', ')} — a backup is made first, so you can undo this.`;
}
