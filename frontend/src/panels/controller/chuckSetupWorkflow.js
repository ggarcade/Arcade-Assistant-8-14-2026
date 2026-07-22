export const CHUCK_SETUP_STATES = Object.freeze({
  IDLE: 'idle',
  BOARD_DETECTED: 'board_detected',
  INPUT_PROVEN: 'input_proven',
  TEACHING: 'teaching',
  REVIEW: 'review',
  SAVE_PREVIEWED: 'save_previewed',
  SAVED: 'saved',
  VERIFIED: 'verified',
});

export const CHUCK_SETUP_TARGETS = Object.freeze([
  { id: 'p1.up', playerId: 'p1', controlKey: 'up', label: 'P1 Up', required: true },
  { id: 'p1.down', playerId: 'p1', controlKey: 'down', label: 'P1 Down', required: true },
  { id: 'p1.left', playerId: 'p1', controlKey: 'left', label: 'P1 Left', required: true },
  { id: 'p1.right', playerId: 'p1', controlKey: 'right', label: 'P1 Right', required: true },
  { id: 'p1.select', playerId: 'p1', controlKey: 'select', mappingKey: 'p1.coin', label: 'P1 Select / Coin', required: true },
  { id: 'p1.start', playerId: 'p1', controlKey: 'start', label: 'P1 Start', required: true },
  ...[1, 2, 3, 4, 5, 6, 7, 8].map((num) => ({
    id: `p1.button${num}`,
    playerId: 'p1',
    controlKey: `button${num}`,
    label: `P1 Button ${num}`,
    required: false,
  })),
  ...[1, 2, 3, 4, 5, 6, 7, 8].map((num) => ({
    id: `p2.button${num}`,
    playerId: 'p2',
    controlKey: `button${num}`,
    label: `P2 Button ${num}`,
    required: false,
  })),
  ...['up', 'down', 'left', 'right', 'select', 'start'].map((controlKey) => ({
    id: `p2.${controlKey}`,
    playerId: 'p2',
    controlKey,
    mappingKey: controlKey === 'select' ? 'p2.coin' : undefined,
    label: `P2 ${controlKey === 'select' ? 'Select / Coin' : titleCase(controlKey)}`,
    required: false,
  })),
  ...['p3', 'p4'].flatMap((playerId) => [
    ...['up', 'down', 'left', 'right', 'select', 'start'].map((controlKey) => ({
      id: `${playerId}.${controlKey}`,
      playerId,
      controlKey,
      mappingKey: controlKey === 'select' ? `${playerId}.coin` : undefined,
      label: `${playerId.toUpperCase()} ${controlKey === 'select' ? 'Select / Coin' : titleCase(controlKey)}`,
      required: false,
    })),
    ...[1, 2, 3, 4].map((num) => ({
      id: `${playerId}.button${num}`,
      playerId,
      controlKey: `button${num}`,
      label: `${playerId.toUpperCase()} Button ${num}`,
      required: false,
    })),
  ]),
]);

export function createInitialChuckSetupWorkflowState() {
  return {
    state: CHUCK_SETUP_STATES.IDLE,
    activeTarget: null,
    lastMessage: 'Start Control Setup when you are ready.',
    lastReason: 'initial',
    completedTargetIds: [],
    rejectedCapture: null,
    lastSavedAt: null,
    lastVerifiedAt: null,
  };
}

export function chuckSetupWorkflowReducer(state, action) {
  const current = state || createInitialChuckSetupWorkflowState();
  switch (action?.type) {
    case 'START_SETUP':
      return {
        ...current,
        state: action.boardDetected ? CHUCK_SETUP_STATES.BOARD_DETECTED : CHUCK_SETUP_STATES.IDLE,
        activeTarget: null,
        rejectedCapture: null,
        lastReason: 'start_setup',
        lastMessage: action.boardDetected
          ? 'Board detected. Prove input before teaching controls.'
          : 'No board is ready yet. Scan or connect the cabinet board.',
      };

    case 'BOARD_DETECTED':
      if (current.state !== CHUCK_SETUP_STATES.IDLE) return current;
      return {
        ...current,
        state: CHUCK_SETUP_STATES.BOARD_DETECTED,
        lastReason: 'board_detected',
        lastMessage: 'Board detected. Prove input before teaching controls.',
      };

    case 'INPUT_PROVEN':
      return {
        ...current,
        state: CHUCK_SETUP_STATES.INPUT_PROVEN,
        activeTarget: null,
        rejectedCapture: null,
        lastReason: 'input_proven',
        lastMessage: 'Input received. This board is live.',
      };

    case 'INPUT_NOT_READABLE':
      return {
        ...current,
        state: CHUCK_SETUP_STATES.BOARD_DETECTED,
        activeTarget: null,
        rejectedCapture: null,
        lastReason: 'input_not_readable',
        lastMessage: action.message || 'Board detected, but input is not readable yet.',
      };

    case 'SELECT_TARGET':
      if (!action.target) return current;
      return {
        ...current,
        state: CHUCK_SETUP_STATES.TEACHING,
        activeTarget: action.target,
        rejectedCapture: null,
        lastReason: 'target_selected',
        lastMessage: `Arming the input listener for ${action.target.label}.`,
      };

    case 'CAPTURE_ACCEPTED': {
      const targetId = action.target?.id || current.activeTarget?.id;
      const completedTargetIds = targetId
        ? Array.from(new Set([...(current.completedTargetIds || []), targetId]))
        : current.completedTargetIds || [];
      const label = action.target?.label || current.activeTarget?.label || 'control';
      return {
        ...current,
        state: CHUCK_SETUP_STATES.INPUT_PROVEN,
        activeTarget: null,
        completedTargetIds,
        rejectedCapture: null,
        lastReason: 'capture_accepted',
        lastMessage: `Input received. ${label} is set.`,
      };
    }

    case 'CAPTURE_REJECTED':
      return {
        ...current,
        state: CHUCK_SETUP_STATES.TEACHING,
        rejectedCapture: action.message || 'That input was rejected.',
        lastReason: 'capture_rejected',
        lastMessage: action.message || 'That input was rejected. Try the same target again.',
      };

    case 'ENTER_REVIEW':
      return {
        ...current,
        state: CHUCK_SETUP_STATES.REVIEW,
        activeTarget: null,
        rejectedCapture: null,
        lastReason: 'enter_review',
        lastMessage: 'Review the controls before saving.',
      };

    case 'SAVE_PREVIEWED':
      return {
        ...current,
        state: CHUCK_SETUP_STATES.SAVE_PREVIEWED,
        lastReason: 'save_previewed',
        lastMessage: 'Save preview is ready. Review the lane results before applying.',
      };

    case 'SAVED':
      return {
        ...current,
        state: CHUCK_SETUP_STATES.SAVED,
        lastSavedAt: action.timestamp || new Date().toISOString(),
        lastReason: 'saved',
        lastMessage: 'Save All Controls completed. Verify the written lanes.',
      };

    case 'VERIFIED':
      return {
        ...current,
        state: CHUCK_SETUP_STATES.VERIFIED,
        lastVerifiedAt: action.timestamp || new Date().toISOString(),
        lastReason: 'verified',
        lastMessage: 'Controls are saved and verified.',
      };

    case 'RESET_SETUP':
      return createInitialChuckSetupWorkflowState();

    default:
      return current;
  }
}

export function getChuckTeachTarget(targetId) {
  return CHUCK_SETUP_TARGETS.find((target) => target.id === targetId) || null;
}

export function getChuckSetupTargets(playerMode = '2p') {
  const activePlayers = String(playerMode).toLowerCase() === '4p'
    ? new Set(['p1', 'p2', 'p3', 'p4'])
    : new Set(['p1', 'p2']);
  return CHUCK_SETUP_TARGETS
    .filter((target) => activePlayers.has(target.playerId))
    .map((target) => ({ ...target, required: true }));
}

export function mappingKeyForTarget(target) {
  if (!target) return null;
  return target.mappingKey || `${target.playerId}.${target.controlKey}`;
}

export function formatWorkflowStateLabel(state) {
  return String(state || CHUCK_SETUP_STATES.IDLE)
    .replace(/_/g, ' ')
    .replace(/\b\w/g, (letter) => letter.toUpperCase());
}

export function buildChuckTeachReview({ mapping = {}, pendingMappings = {}, playerMode = '2p' } = {}) {
  const merged = { ...mapping, ...pendingMappings };
  const completed = [];
  const missing = [];
  const mismatches = [];
  const rawToTargets = new Map();

  for (const target of getChuckSetupTargets(playerMode)) {
    const mappingKey = mappingKeyForTarget(target);
    const entry = merged[mappingKey];
    if (entry && rawKeyForEntry(entry)) {
      completed.push({ target, mappingKey, entry });
      if (entry.source_matches_cabinet === false) {
        mismatches.push({ target, mappingKey, entry });
      }
      const rawKey = rawKeyForEntry(entry);
      if (rawKey) {
        const list = rawToTargets.get(rawKey) || [];
        list.push({ target, mappingKey, entry });
        rawToTargets.set(rawKey, list);
      }
    } else {
      missing.push({ target, mappingKey, required: Boolean(target.required) });
    }
  }

  const duplicates = Array.from(rawToTargets.values()).filter((list) => list.length > 1);
  const requiredMissing = missing.filter((item) => item.required);
  return {
    completed,
    missing,
    requiredMissing,
    duplicates,
    mismatches,
    ready: requiredMissing.length === 0 && mismatches.length === 0 && duplicates.length === 0,
  };
}

export function titleCase(value) {
  return String(value || '')
    .replace(/_/g, ' ')
    .replace(/\b\w/g, (letter) => letter.toUpperCase());
}

function rawKeyForEntry(entry) {
  const raw = entry?.raw_input || {};
  return raw.keycode || entry?.keycode || null;
}
