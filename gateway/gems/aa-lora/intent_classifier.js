import { normalizeTitleForMatch, parseRequestedGame } from './parsers.js';
import {
  extractLibraryBrowseSubject,
  extractLibraryQuestionSubject,
  extractPlatformHintFromText,
  hasLoRaBrowseIntent,
  isAffirmativeLaunchConfirmation,
  isAlternativeLaunchRejection,
  isCandidateEnvelopeFresh,
  isConversationResetUtterance,
  isExplicitLaunchRequest,
  looksLikeLibraryBrowseQuestion,
  looksLikeLibraryCountQuestion,
  normalizeBrowseTitleAlias
} from './conversation_engine.js';

export const LORA_INTENTS = Object.freeze({
  GREETING: 'greeting',
  RESET: 'reset',
  COUNT: 'count',
  BROWSE: 'browse',
  POSSESSION: 'possession',
  LAUNCH: 'launch',
  REFINEMENT_ANSWER: 'refinement_answer',
  UNDO: 'undo',
  CHAT: 'chat'
});

const GREETING_TEXT = new Set([
  'hello',
  'hi',
  'hey',
  'hey lora',
  'hi lora',
  'good morning',
  'good afternoon',
  'good evening'
]);

function stripLeadingRequestFiller(rawText = '') {
  const original = String(rawText || '').trim();
  let text = original;
  let changed = true;

  while (changed && text) {
    changed = false;
    const next = text
      .replace(/^(?:that\s+was\s+(?:awesome|great|cool|fun|nice|good)|thanks|thank\s+you|ok(?:ay)?\s+cool|ok(?:ay)?|cool|awesome|great|uh+|um+|hey\s+lora|lora|so)[,!\.\s]+/i, '')
      .replace(/^(?:and\s+)?now\s+/i, '');
    if (next !== text) {
      text = next.trim();
      changed = true;
    }
  }

  return text || original;
}

function stripFreshLaunchPrefix(rawText = '') {
  return stripLeadingRequestFiller(rawText)
    .replace(/[?.!]+$/g, '')
    .replace(/^(?:hey\s+lora[, ]*\s*)?(?:please\s+)?(?:(?:can|could|would)\s+you\s+)?(?:launch|play|start|open|run|load)\s+/i, '')
    .replace(/^(?:i\s+(?:want|wanna|would\s+like|would\s+love)|i'd\s+like|let's|lets)\s+(?:to\s+)?(?:launch|play|start|open|run|load)\s+/i, '')
    .trim();
}

function extractPossessionQuestionTitle(rawText = '') {
  const stripped = stripLeadingRequestFiller(rawText)
    .replace(/[?.!]+$/g, '')
    .trim();
  const match = stripped.match(/^(?:do|dont|don't|did|does|can|could)\s+(?:you|we|this|the cabinet)\s+(?:have|got|carry|own)\s+(.+)$/i) ||
    stripped.match(/^(?:got|have)\s+(?:any\s+)?(.+)$/i);
  if (!match?.[1]) return null;
  return normalizeBrowseTitleAlias(match[1].replace(/\s+(?:please|thanks|thank you)$/i, '').trim());
}

function isLikelyLeadingTitleWordPlatformMatch(rawTitle = '', parsed = {}) {
  return parsed?.platform === 'Super Nintendo Entertainment System' &&
    /^super\s+\S+/i.test(String(rawTitle || '').trim()) &&
    !/\b(?:super\s+nintendo|super\s+nes|snes)\b/i.test(rawTitle);
}

function cleanupLaunchTitle(rawTitle = '') {
  return String(rawTitle || '')
    .replace(/[?.!]+$/g, '')
    .replace(/^(?:the|a|an|some)\s+/i, '')
    .replace(/\s+(?:game|please|thanks|thank you|again)$/i, ' ')
    .replace(/\s+/g, ' ')
    .trim();
}

function isGenericLaunchTarget(rawTitle = '', cleanedTitle = rawTitle) {
  const raw = normalizeTitleForMatch(rawTitle);
  const title = normalizeTitleForMatch(cleanedTitle);
  if (!title) return true;

  const genericTitles = new Set([
    'any',
    'anything',
    'arcade game',
    'arcade games',
    'classic game',
    'classic games',
    'collection',
    'game',
    'games',
    'library',
    'mame game',
    'mame games',
    'old school game',
    'old school games',
    'one',
    'ones',
    'retro game',
    'retro games',
    'something',
    'stuff',
    'title',
    'titles'
  ]);
  if (genericTitles.has(raw) || genericTitles.has(title)) return true;

  if (/^(?:a|an|any|some|the)?\s*(?:baseball|basketball|football|pinball|racing|race|fighting|fighter|shooter|shooting|soccer|puzzle)\s+games?$/i.test(rawTitle)) {
    return true;
  }

  if (/^(?:baseball|basketball|football|pinball|racing|race|fighting|fighter|shooter|shooting|soccer|puzzle)$/.test(title) &&
    /\b(?:a|an|any|some|the|game|games)\b/i.test(rawTitle)) {
    return true;
  }

  return false;
}

function buildLaunchPayload(rawTitle = '') {
  const cleaned = cleanupLaunchTitle(rawTitle);
  if (isGenericLaunchTarget(rawTitle, cleaned)) return null;

  const aliased = normalizeBrowseTitleAlias(cleaned);
  const parsed = parseRequestedGame(aliased);
  const leadingTitleWordPlatformMatch = isLikelyLeadingTitleWordPlatformMatch(aliased, parsed);
  const title = normalizeBrowseTitleAlias(
    leadingTitleWordPlatformMatch ? aliased : (parsed.title || aliased)
  );
  if (isGenericLaunchTarget(rawTitle, title)) return null;

  return {
    title,
    platform: leadingTitleWordPlatformMatch
      ? null
      : (parsed.platform || extractPlatformHintFromText(aliased) || null),
    year: parsed.year || null
  };
}

function extractLaunchRequestPayload(rawText = '') {
  const text = stripLeadingRequestFiller(rawText)
    .replace(/[?.!]+$/g, '')
    .trim();
  if (!text) return null;

  const patterns = [
    /^(?:hey\s+lora[, ]*\s*)?(?:please\s+)?(?:(?:can|could|would)\s+you\s+)?(?:launch|play|start|run|open|load|boot)\s+(.+?)(?:\s+please)?$/i,
    /^(?:i\s+(?:want|wanna|would\s+like|would\s+love)|i'd\s+like|want|wanna|let's|lets)\s+(?:to\s+)?(?:play|launch|start|run|open|load|boot)?\s*(.+?)(?:\s+please)?$/i,
    /^(?:i'?m|i am|we'?re|we are)\s+(?:in\s+the\s+)?mood\s+for\s+(?:some\s+)?(.+?)(?:\s+please)?$/i,
    /^(?:how about|what about)\s+(.+?)(?:\s+please)?$/i,
    /^(.+?)\s+(?:can you help|please|thanks)$/i
  ];

  for (const pattern of patterns) {
    const match = text.match(pattern);
    const rawTitle = match?.[1]?.trim();
    if (!rawTitle) continue;
    if (/^(?:show|find|list|tell)\b/i.test(rawTitle)) continue;
    const payload = buildLaunchPayload(rawTitle);
    if (payload) return payload;
  }

  const bareParsed = parseRequestedGame(text);
  const bareTitle = normalizeBrowseTitleAlias(bareParsed.title || '');
  if (bareParsed.platform && bareTitle && !hasLoRaBrowseIntent(text) && !looksLikeLibraryBrowseQuestion(text)) {
    return buildLaunchPayload(text);
  }

  return null;
}

function isPendingControlUtterance(rawText = '') {
  const text = normalizeTitleForMatch(rawText);
  return !text ||
    /^\d{1,2}$/.test(text) ||
    isAffirmativeLaunchConfirmation(rawText) ||
    isAlternativeLaunchRejection(rawText) ||
    /^(?:cancel|never mind|nevermind|stop|new search)$/.test(text);
}

function getPendingCandidates(sessionSnapshot = {}) {
  return [
    ...(Array.isArray(sessionSnapshot.pendingLaunch?.candidates) ? sessionSnapshot.pendingLaunch.candidates : []),
    ...(Array.isArray(sessionSnapshot.pendingLibraryBrowse?.candidates) ? sessionSnapshot.pendingLibraryBrowse.candidates : []),
    ...(Array.isArray(sessionSnapshot.lastCandidates) ? sessionSnapshot.lastCandidates : [])
  ].filter(candidate => candidate?.id);
}

function candidateBelongsToPending(candidate = null, pendingCandidates = []) {
  if (!candidate?.id) return false;
  const candidateKey = String(candidate.id);
  return pendingCandidates.some(pending => String(pending?.id || '') === candidateKey);
}

function getPendingState(sessionSnapshot = {}, now = Date.now()) {
  const pendingSelectionFresh = sessionSnapshot.pendingLaunch &&
    isCandidateEnvelopeFresh(sessionSnapshot.pendingLaunch, now);
  if (pendingSelectionFresh) return 'PENDING_SELECTION';

  const pendingBrowseFresh = sessionSnapshot.pendingLibraryBrowse &&
    isCandidateEnvelopeFresh(sessionSnapshot.pendingLibraryBrowse, now);
  if (pendingBrowseFresh) return 'PENDING_BROWSE';

  if (sessionSnapshot.lastLaunchedAt && now - Number(sessionSnapshot.lastLaunchedAt) < 60 * 1000) {
    return 'POST_LAUNCH_UNDO';
  }

  return 'IDLE';
}

async function classifyPendingSupersession(stripped, sessionSnapshot, resolverApi, now) {
  const pendingState = getPendingState(sessionSnapshot, now);
  if (pendingState === 'IDLE' || isPendingControlUtterance(stripped)) return null;

  const possessionTitle = extractPossessionQuestionTitle(stripped);
  const explicitLaunch = isExplicitLaunchRequest(stripped);
  const requestedText = possessionTitle || stripFreshLaunchPrefix(stripped);
  if (!possessionTitle && !explicitLaunch && normalizeTitleForMatch(requestedText).split(/\s+/).length > 8) {
    return null;
  }

  const resolver = resolverApi?.resolveFreshTitle || resolverApi?.resolveTitle;
  if (typeof resolver !== 'function') return null;

  const resolved = await resolver(requestedText, {
    sessionSnapshot,
    pendingCandidates: getPendingCandidates(sessionSnapshot)
  });
  const dominant = resolved?.dominant || resolved?.strongCandidates?.[0] || resolved?.candidate || null;
  if (!dominant?.id) return null;

  const pendingCandidates = getPendingCandidates(sessionSnapshot);
  if (candidateBelongsToPending(dominant, pendingCandidates) && !possessionTitle) return null;

  return {
    intent: explicitLaunch ? LORA_INTENTS.LAUNCH : (possessionTitle ? LORA_INTENTS.POSSESSION : LORA_INTENTS.BROWSE),
    payload: {
      title: resolved?.requestedTitle || possessionTitle || requestedText,
      platform: resolved?.platformHint || dominant.platform || null,
      candidate: dominant,
      supersedesPending: true
    },
    confidence: Number(resolved?.confidence || 1),
    source: 'pending_supersession'
  };
}

export async function classifyTurn(rawText = '', sessionSnapshot = {}, resolverApi = {}) {
  const originalText = String(rawText || '');
  const stripped = stripLeadingRequestFiller(originalText);
  const normalized = normalizeTitleForMatch(stripped);
  const now = Number.isFinite(Number(resolverApi?.now)) ? Number(resolverApi.now) : Date.now();

  if (!normalized) {
    return { intent: LORA_INTENTS.CHAT, payload: {}, confidence: 0, source: 'empty' };
  }

  if (isConversationResetUtterance(stripped)) {
    return {
      intent: GREETING_TEXT.has(normalized) ? LORA_INTENTS.GREETING : LORA_INTENTS.RESET,
      payload: {},
      confidence: 1,
      source: 'conversation_reset'
    };
  }

  const supersession = await classifyPendingSupersession(stripped, sessionSnapshot, resolverApi, now);
  if (supersession) return supersession;

  const pendingState = getPendingState(sessionSnapshot, now);
  if ((pendingState === 'PENDING_SELECTION' || pendingState === 'PENDING_BROWSE') && isPendingControlUtterance(stripped)) {
    const numeric = normalized.match(/^\d{1,2}$/);
    return {
      intent: LORA_INTENTS.REFINEMENT_ANSWER,
      payload: {
        choice: numeric ? Number(numeric[0]) : null,
        answer: stripped
      },
      confidence: 1,
      source: `pending_${pendingState.toLowerCase()}`
    };
  }

  if (isAlternativeLaunchRejection(stripped)) {
    return { intent: LORA_INTENTS.UNDO, payload: {}, confidence: 1, source: 'undo_phrase' };
  }

  const possessionTitle = extractPossessionQuestionTitle(stripped);
  if (possessionTitle) {
    const parsed = parseRequestedGame(possessionTitle);
    const leadingTitleWordPlatformMatch = isLikelyLeadingTitleWordPlatformMatch(possessionTitle, parsed);
    return {
      intent: LORA_INTENTS.POSSESSION,
      payload: {
        title: normalizeBrowseTitleAlias(leadingTitleWordPlatformMatch ? possessionTitle : (parsed.title || possessionTitle)),
        platform: leadingTitleWordPlatformMatch
          ? null
          : (parsed.platform || extractPlatformHintFromText(possessionTitle) || null)
      },
      confidence: 1,
      source: 'possession_phrase'
    };
  }

  if (looksLikeLibraryCountQuestion(stripped)) {
    return {
      intent: LORA_INTENTS.COUNT,
      payload: { subject: extractLibraryQuestionSubject(stripped) },
      confidence: 1,
      source: 'library_count'
    };
  }

  const launchPayload = extractLaunchRequestPayload(stripped);
  if (launchPayload) {
    return {
      intent: LORA_INTENTS.LAUNCH,
      payload: launchPayload,
      confidence: 0.9,
      source: isExplicitLaunchRequest(stripped) ? 'explicit_launch' : 'corridor_launch_parity'
    };
  }

  if (looksLikeLibraryBrowseQuestion(stripped) || hasLoRaBrowseIntent(stripped)) {
    return {
      intent: LORA_INTENTS.BROWSE,
      payload: { subject: extractLibraryBrowseSubject(stripped) || null },
      confidence: 0.9,
      source: 'library_browse'
    };
  }

  return { intent: LORA_INTENTS.CHAT, payload: {}, confidence: 0.5, source: 'fallback' };
}
