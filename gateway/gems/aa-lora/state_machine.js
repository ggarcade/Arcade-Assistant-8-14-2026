import {
  DEFAULT_CANDIDATE_ENVELOPE_TTL_MS,
  isCandidateEnvelopeFresh
} from './conversation_engine.js';
import { LORA_INTENTS } from './intent_classifier.js';
import { normalizeTitleForMatch } from './parsers.js';

export const LORA_MACHINE_STATES = Object.freeze({
  IDLE: 'IDLE',
  PENDING_SELECTION: 'PENDING_SELECTION',
  PENDING_BROWSE: 'PENDING_BROWSE',
  POST_LAUNCH_UNDO: 'POST_LAUNCH_UNDO'
});

export const LORA_MACHINE_ACTIONS = Object.freeze({
  RESET: 'reset',
  GREETING: 'greeting',
  HANDLE_COUNT: 'handle_count',
  HANDLE_BROWSE: 'handle_browse',
  HANDLE_POSSESSION: 'handle_possession',
  HANDLE_LAUNCH: 'handle_launch',
  HANDLE_REFINEMENT: 'handle_refinement',
  HANDLE_BROWSE_FOLLOWUP: 'handle_browse_followup',
  HANDLE_UNDO: 'handle_undo',
  HANDLE_CHAT: 'handle_chat'
});

export const LORA_STATE_POLICY = Object.freeze({
  // Mirrors LoRa's user-approved launch floor: above 81% confidence launches with undo available.
  autoLaunchConfidence: 0.81,
  lastOfferedBoost: 0.72,
  voiceConfirmRules: Object.freeze({
    requireExplicitTitleOrPlatform: true,
    allowTrustedResolverSources: true
  }),
  arcadeWinsTies: false
});

export function deriveLoRaMachineState(sessionSnapshot = {}, options = {}) {
  const now = Number.isFinite(Number(options.now)) ? Number(options.now) : Date.now();
  const pendingTtlMs = Number.isFinite(Number(options.pendingTtlMs))
    ? Number(options.pendingTtlMs)
    : DEFAULT_CANDIDATE_ENVELOPE_TTL_MS;
  const undoTtlMs = Number.isFinite(Number(options.undoTtlMs))
    ? Number(options.undoTtlMs)
    : 60 * 1000;

  if (sessionSnapshot.pendingLaunch && isCandidateEnvelopeFresh(sessionSnapshot.pendingLaunch, now, pendingTtlMs)) {
    return LORA_MACHINE_STATES.PENDING_SELECTION;
  }

  if (sessionSnapshot.pendingLibraryBrowse && isCandidateEnvelopeFresh(sessionSnapshot.pendingLibraryBrowse, now, pendingTtlMs)) {
    return LORA_MACHINE_STATES.PENDING_BROWSE;
  }

  if (sessionSnapshot.lastLaunchedAt && now - Number(sessionSnapshot.lastLaunchedAt) < undoTtlMs) {
    return LORA_MACHINE_STATES.POST_LAUNCH_UNDO;
  }

  return LORA_MACHINE_STATES.IDLE;
}

function collectPendingLaunchTitles(sessionSnapshot = {}) {
  const titles = [
    sessionSnapshot.pendingLaunch?.requestedTitle,
    sessionSnapshot.pendingLibraryBrowse?.subject,
    sessionSnapshot.lastTitle,
    ...(Array.isArray(sessionSnapshot.pendingLaunch?.candidates)
      ? sessionSnapshot.pendingLaunch.candidates.map(candidate => candidate?.title)
      : []),
    ...(Array.isArray(sessionSnapshot.pendingLaunch?.originalCandidates)
      ? sessionSnapshot.pendingLaunch.originalCandidates.map(candidate => candidate?.title)
      : []),
    ...(Array.isArray(sessionSnapshot.pendingLibraryBrowse?.candidates)
      ? sessionSnapshot.pendingLibraryBrowse.candidates.map(candidate => candidate?.title)
      : []),
    ...(Array.isArray(sessionSnapshot.pendingLibraryBrowse?.originalCandidates)
      ? sessionSnapshot.pendingLibraryBrowse.originalCandidates.map(candidate => candidate?.title)
      : []),
    ...(Array.isArray(sessionSnapshot.lastCandidates)
      ? sessionSnapshot.lastCandidates.map(candidate => candidate?.title)
      : [])
  ];

  return new Set(
    titles
      .map(title => normalizeTitleForMatch(title || ''))
      .filter(Boolean)
  );
}

function launchVerdictMatchesPending(verdict = {}, sessionSnapshot = {}) {
  if (verdict?.payload?.supersedesPending) return false;
  const requestedTitle = normalizeTitleForMatch(verdict?.payload?.title || verdict?.payload?.requestedTitle || '');
  if (!requestedTitle) return false;
  const pendingTitles = collectPendingLaunchTitles(sessionSnapshot);
  if (pendingTitles.has(requestedTitle)) return true;
  for (const pendingTitle of pendingTitles) {
    if (pendingTitle.includes(requestedTitle) || requestedTitle.includes(pendingTitle)) {
      return true;
    }
  }
  return false;
}

export function selectLoRaTransition(verdict = {}, state = LORA_MACHINE_STATES.IDLE, sessionSnapshot = {}) {
  const intent = verdict?.intent || LORA_INTENTS.CHAT;

  if (intent === LORA_INTENTS.GREETING) {
    return {
      action: LORA_MACHINE_ACTIONS.GREETING,
      nextState: LORA_MACHINE_STATES.IDLE,
      claim: true
    };
  }

  if (intent === LORA_INTENTS.RESET) {
    return {
      action: LORA_MACHINE_ACTIONS.RESET,
      nextState: LORA_MACHINE_STATES.IDLE,
      claim: true
    };
  }

  if (intent === LORA_INTENTS.REFINEMENT_ANSWER) {
    return {
      action: state === LORA_MACHINE_STATES.PENDING_BROWSE
        ? LORA_MACHINE_ACTIONS.HANDLE_BROWSE_FOLLOWUP
        : LORA_MACHINE_ACTIONS.HANDLE_REFINEMENT,
      nextState: state,
      claim: state === LORA_MACHINE_STATES.PENDING_SELECTION || state === LORA_MACHINE_STATES.PENDING_BROWSE
    };
  }

  if (intent === LORA_INTENTS.UNDO) {
    return {
      action: LORA_MACHINE_ACTIONS.HANDLE_UNDO,
      nextState: LORA_MACHINE_STATES.PENDING_SELECTION,
      claim: true
    };
  }

  if (intent === LORA_INTENTS.COUNT) {
    return {
      action: LORA_MACHINE_ACTIONS.HANDLE_COUNT,
      nextState: LORA_MACHINE_STATES.PENDING_BROWSE,
      claim: true
    };
  }

  if (intent === LORA_INTENTS.BROWSE) {
    return {
      action: LORA_MACHINE_ACTIONS.HANDLE_BROWSE,
      nextState: LORA_MACHINE_STATES.PENDING_BROWSE,
      claim: true
    };
  }

  if (intent === LORA_INTENTS.POSSESSION) {
    return {
      action: LORA_MACHINE_ACTIONS.HANDLE_POSSESSION,
      nextState: LORA_MACHINE_STATES.PENDING_SELECTION,
      claim: true
    };
  }

  if (intent === LORA_INTENTS.LAUNCH) {
    if (state === LORA_MACHINE_STATES.PENDING_BROWSE && launchVerdictMatchesPending(verdict, sessionSnapshot)) {
      return {
        action: LORA_MACHINE_ACTIONS.HANDLE_BROWSE_FOLLOWUP,
        nextState: state,
        claim: true
      };
    }

    if (state === LORA_MACHINE_STATES.PENDING_SELECTION && launchVerdictMatchesPending(verdict, sessionSnapshot)) {
      return {
        action: LORA_MACHINE_ACTIONS.HANDLE_REFINEMENT,
        nextState: state,
        claim: true
      };
    }

    return {
      action: LORA_MACHINE_ACTIONS.HANDLE_LAUNCH,
      nextState: LORA_MACHINE_STATES.PENDING_SELECTION,
      claim: true
    };
  }

  if (intent === LORA_INTENTS.CHAT && state === LORA_MACHINE_STATES.PENDING_SELECTION) {
    return {
      action: LORA_MACHINE_ACTIONS.HANDLE_REFINEMENT,
      nextState: state,
      claim: true
    };
  }

  if (intent === LORA_INTENTS.CHAT && state === LORA_MACHINE_STATES.PENDING_BROWSE) {
    return {
      action: LORA_MACHINE_ACTIONS.HANDLE_BROWSE_FOLLOWUP,
      nextState: state,
      claim: true
    };
  }

  if (intent === LORA_INTENTS.CHAT && state === LORA_MACHINE_STATES.POST_LAUNCH_UNDO) {
    return {
      action: LORA_MACHINE_ACTIONS.HANDLE_LAUNCH,
      nextState: state,
      claim: true
    };
  }

  return {
    action: LORA_MACHINE_ACTIONS.HANDLE_CHAT,
    nextState: state,
    claim: false
  };
}

export function routeLoRaTurn(verdict = {}, sessionSnapshot = {}, options = {}) {
  const state = options.state || deriveLoRaMachineState(sessionSnapshot, options);
  const transition = selectLoRaTransition(verdict, state, sessionSnapshot);
  return {
    state,
    ...transition,
    policy: options.policy || LORA_STATE_POLICY
  };
}
