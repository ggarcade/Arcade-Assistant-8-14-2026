import {
  normalize,
  normalizeGameTitleAliases,
  normalizeTitleForMatch
} from './parsers.js';
import { extractPlatformFromText, getCachedPlatformMetadata, resolvePlatform } from '../../services/platformResolver.js';
import { applyTitleAlias } from '../../services/titleAliasResolver.js';

export const LORA_CONVERSATION_STATES = Object.freeze({
  IDLE: 'IDLE',
  BROWSING: 'BROWSING',
  ASKING_PLATFORM: 'ASKING_PLATFORM',
  ASKING_TITLE_VARIANT: 'ASKING_TITLE_VARIANT',
  AWAITING_CONFIRMATION: 'AWAITING_CONFIRMATION',
  CANCELLED: 'CANCELLED'
});

export const DEFAULT_CANDIDATE_ENVELOPE_TTL_MS = 3 * 60 * 1000;

// Browse words were smeared across 5+ lists that each missed phrasings; this is the single source (diagnosis 2026-06-10).
export const LORA_BROWSE_INTENT_PHRASES = Object.freeze([
  'all',
  'available',
  'best',
  'browse',
  'do you have',
  'do we have',
  "don't you have",
  "don't we have",
  'dont you have',
  'dont we have',
  'everything you have',
  'favorite',
  'feel like',
  'find',
  'give',
  'give me',
  'good',
  'got any',
  'have',
  'how many',
  'list',
  'mood for',
  'pick',
  'play a few',
  'play some',
  'recommend',
  'show',
  'suggest',
  'tell me',
  'tell me all',
  'top',
  'want',
  'wanna',
  'what',
  'which'
]);

function escapeRegExp(value = '') {
  return value.replace(/[.*+?^${}()|[\]\\]/g, '\\$&');
}

const BROWSE_INTENT_PHRASE_PATTERNS = LORA_BROWSE_INTENT_PHRASES.map((phrase) => {
  if (phrase === 'all') {
    return /\ball\b(?=.*\b(?:game|games|title|titles|library|have)\b)/i;
  }
  return new RegExp(`\\b${escapeRegExp(phrase).replace(/\\ /g, '\\s+')}\\b`, 'i');
});

export function hasLoRaBrowseIntent(rawText = '') {
  const text = normalize(rawText).toLowerCase();
  if (!text) return false;
  return BROWSE_INTENT_PHRASE_PATTERNS.some(pattern => pattern.test(text));
}

function hasBackendSourcedId(candidate) {
  return Boolean(candidate && candidate.id);
}

function launchableCandidates(candidates = []) {
  return Array.isArray(candidates)
    ? candidates.filter(hasBackendSourcedId)
    : [];
}

export function deriveCandidateEnvelopeState(candidates = [], options = {}) {
  if (options.state && Object.values(LORA_CONVERSATION_STATES).includes(options.state)) {
    return options.state;
  }
  if (hasBackendSourcedId(options.selectedCandidate)) {
    return LORA_CONVERSATION_STATES.AWAITING_CONFIRMATION;
  }

  const pool = launchableCandidates(candidates);
  if (pool.length <= 0) return LORA_CONVERSATION_STATES.IDLE;
  if (pool.length === 1 || options.requiresConfirmation === true) {
    return LORA_CONVERSATION_STATES.AWAITING_CONFIRMATION;
  }

  const platformCount = new Set(
    pool.map(candidate => normalizeTitleForMatch(candidate?.platform)).filter(Boolean)
  ).size;
  return platformCount > 1
    ? LORA_CONVERSATION_STATES.ASKING_PLATFORM
    : LORA_CONVERSATION_STATES.ASKING_TITLE_VARIANT;
}

export function createCandidateEnvelope(options = {}) {
  const now = Number.isFinite(Number(options.createdAt)) ? Number(options.createdAt) : Date.now();
  const candidates = launchableCandidates(options.candidates);
  const originalCandidates = launchableCandidates(options.originalCandidates || options.candidates);
  const selectedCandidate = hasBackendSourcedId(options.selectedCandidate)
    ? options.selectedCandidate
    : null;
  const state = deriveCandidateEnvelopeState(candidates, {
    state: options.state,
    selectedCandidate,
    requiresConfirmation: options.requiresConfirmation
  });

  return {
    candidates,
    originalCandidates,
    createdAt: now,
    updatedAt: Number.isFinite(Number(options.updatedAt)) ? Number(options.updatedAt) : now,
    source: options.source || 'unknown',
    state,
    originalUserText: options.originalUserText || '',
    platformHint: options.platformHint || null,
    selectedCandidate
  };
}

export function isCandidateEnvelopeFresh(
  envelope,
  now = Date.now(),
  ttlMs = DEFAULT_CANDIDATE_ENVELOPE_TTL_MS
) {
  if (!envelope || envelope.state === LORA_CONVERSATION_STATES.CANCELLED) return false;
  const timestamp = Number(envelope.updatedAt || envelope.createdAt || 0);
  if (!timestamp) return false;
  return now - timestamp < ttlMs;
}

export function expireCandidateEnvelope(envelope = {}, now = Date.now()) {
  return {
    ...envelope,
    state: LORA_CONVERSATION_STATES.CANCELLED,
    expired: true,
    selectedCandidate: null,
    updatedAt: now
  };
}

export function cancelCandidateEnvelope(envelope = {}, now = Date.now()) {
  return {
    ...envelope,
    candidates: [],
    originalCandidates: [],
    state: LORA_CONVERSATION_STATES.CANCELLED,
    selectedCandidate: null,
    updatedAt: now
  };
}

export function isExplicitLaunchRequest(message = '') {
  const text = String(message || '').trim();
  if (!text) return false;

  if (/\bwhat\s+(?:should|can|could)\s+i\s+play\b/i.test(text)) {
    return false;
  }
  if (hasLoRaBrowseIntent(text)) {
    return false;
  }

  return /^(?:hey\s+lora[, ]*\s*)?(?:please\s+)?(?:(?:can|could|would)\s+you\s+)?(?:launch|play|start|run|open|load|boot)\s+\S/i.test(text)
    || /\b(?:launch|start|run|open|load|boot)\s+(?:it|that|this|\d+|number\s+\d+)\b/i.test(text);
}

export function getLoRaInputSource(req, context = {}) {
  const candidates = [
    req?.headers?.['x-input-source'],
    req?.body?.input_source,
    req?.body?.inputSource,
    context?.input?.source,
    context?.inputSource,
    context?.source
  ];

  const normalized = candidates
    .map(value => (value || '').toString().trim().toLowerCase())
    .find(Boolean);

  if (['voice', 'speech', 'stt', 'microphone'].includes(normalized)) {
    return 'voice';
  }
  return 'typed';
}

export function isVoiceInputSource(inputSource = '') {
  return getLoRaInputSource({ headers: { 'x-input-source': inputSource } }, {}) === 'voice';
}

export function isAffirmativeLaunchConfirmation(message = '') {
  const normalized = normalizeTitleForMatch(message);
  if (!normalized) return false;
  // WHY(LORA-PRONOUN-CONFIRM): voice users naturally say "yes, launch it, please";
  // that must confirm an already launch-safe candidate, not become a search for "it".
  return /^(?:yes|yeah|yep|correct|confirm|confirmed|thats right|that one|do it|please do|sure)$/.test(normalized) ||
    /^(?:(?:just|please)\s+)?(?:launch|start|play)\s+(?:it|that|that one)(?:\s+please)?$/.test(normalized) ||
    /^(?:yes|yeah|yep|sure)\s+(?:(?:please|just)\s+)?(?:launch|start|play)\s+(?:it|that|that one)(?:\s+please)?$/.test(normalized) ||
    /^go ahead(?:\s+and)?(?:\s+(?:launch|start|play)\s+(?:it|that|that one))?$/.test(normalized);
}

export function isAlternativeLaunchRejection(message = '') {
  const text = normalizeTitleForMatch(message);
  // Voice users say "something else" to reject a proposed launch; treating it as refinement launched NES Pinball.
  return /^(?:no(?: thanks| thank you)?|nope|nah|wrong game|undo|go back|not that(?: one)?|not this(?: one)?|something else|something different|different one|another one|another game|other one|show me something else|show something else|give me something else|dont launch (?:that|it)|do not launch (?:that|it))$/.test(text);
}

export function isConversationResetUtterance(message = '') {
  const text = normalizeTitleForMatch(message);
  if (!text) return false;
  return /^(?:hello|hi|hey|hey lora|hi lora|good morning|good afternoon|good evening|start over|new session|reset session|clear session|refresh session)$/.test(text);
}

export function buildSingleLaunchConfirmationResponse(gameName, game) {
  const title = game?.title || gameName || 'that game';
  const platform = game?.platform ? ` on ${game.platform}` : '';
  return `I heard "${gameName}" and found "${title}"${platform}. Say yes to launch it, or say cancel.`;
}

export function looksLikeSelectionPrompt(text) {
  const normalized = normalize(text).toLowerCase();
  if (!normalized) return false;
  return (
    /reply with (?:the )?number/.test(normalized) ||
    /pick (?:a|the) number/.test(normalized) ||
    /choose (?:a|the) number/.test(normalized) ||
    /reply with the one/.test(normalized) ||
    /number you want/.test(normalized) ||
    /which one/.test(normalized) ||
    /which game/.test(normalized) ||
    /which version/.test(normalized) ||
    /what version/.test(normalized) ||
    /which .*version/.test(normalized) ||
    /what sounds/.test(normalized) ||
    /pick one/.test(normalized) ||
    /choose one/.test(normalized)
  );
}

export function looksLikeLaunchConfirmationPrompt(text) {
  const normalized = normalize(text).toLowerCase();
  if (!normalized) return false;
  return (
    /want me to (?:launch|fire|start|play)/.test(normalized) ||
    /want to (?:blast|play|launch|fire)/.test(normalized) ||
    /should i (?:launch|start|fire)/.test(normalized) ||
    /ready to (?:launch|play)/.test(normalized) ||
    /let'?s do this/.test(normalized) ||
    /want to .*?\?/.test(normalized)
  );
}

export function selectCandidateByNumericChoice(candidates = [], rawText = '') {
  if (!Array.isArray(candidates)) return null;
  const match = String(rawText || '').match(/^\s*(\d{1,2})\s*$/);
  if (!match) return null;
  const candidate = candidates[Number(match[1]) - 1] || null;
  return hasBackendSourcedId(candidate) ? candidate : null;
}

export function selectCandidateEnvelopeByNumericChoice(
  envelope,
  rawText = '',
  now = Date.now(),
  ttlMs = DEFAULT_CANDIDATE_ENVELOPE_TTL_MS
) {
  if (!isCandidateEnvelopeFresh(envelope, now, ttlMs)) {
    return {
      candidate: null,
      envelope: expireCandidateEnvelope(envelope || {}, now),
      expired: true
    };
  }

  const candidate = selectCandidateByNumericChoice(envelope?.candidates, rawText);
  if (!candidate) {
    return {
      candidate: null,
      envelope,
      expired: false
    };
  }

  return {
    candidate,
    envelope: {
      ...envelope,
      selectedCandidate: candidate,
      state: LORA_CONVERSATION_STATES.AWAITING_CONFIRMATION,
      updatedAt: now
    },
    expired: false
  };
}

export function getLaunchSafeCandidateFromEnvelope(
  envelope,
  confirmationText = '',
  now = Date.now(),
  ttlMs = DEFAULT_CANDIDATE_ENVELOPE_TTL_MS
) {
  if (!isAffirmativeLaunchConfirmation(confirmationText)) return null;
  if (!isCandidateEnvelopeFresh(envelope, now, ttlMs)) return null;

  const candidates = launchableCandidates(envelope?.candidates);
  const state = envelope?.state || (
    candidates.length === 1
      ? LORA_CONVERSATION_STATES.AWAITING_CONFIRMATION
      : null
  );
  if (state !== LORA_CONVERSATION_STATES.AWAITING_CONFIRMATION) return null;
  if (hasBackendSourcedId(envelope?.selectedCandidate)) return envelope.selectedCandidate;
  return candidates.length === 1 ? candidates[0] : null;
}

export function isCandidateEnvelopeLaunchSafe(
  envelope,
  confirmationText = '',
  now = Date.now(),
  ttlMs = DEFAULT_CANDIDATE_ENVELOPE_TTL_MS
) {
  return Boolean(getLaunchSafeCandidateFromEnvelope(envelope, confirmationText, now, ttlMs));
}

export function looksLikeLibraryDiscoveryTurn(rawText = '') {
  return looksLikeLibraryCountQuestion(rawText) ||
    looksLikeLibraryBrowseQuestion(rawText) ||
    looksLikeFreshLibraryQuery(rawText);
}

export function friendlyPlatformLabel(platform = '') {
  const normalized = normalizeTitleForMatch(platform);
  if (!normalized) return '';
  if (normalized.includes('arcade') || normalized.includes('mame')) return 'arcade';
  if (normalized.includes('nintendo entertainment system') || normalized === 'nes') return 'NES';
  if (normalized.includes('super nintendo')) return 'Super Nintendo';
  if (normalized.includes('game boy advance')) return 'Game Boy Advance';
  if (normalized.includes('game boy')) return 'Game Boy';
  if (normalized.includes('atari 2600')) return 'Atari 2600';
  if (normalized.includes('atari 7800')) return 'Atari 7800';
  return platform;
}

export function friendlyTitleLabel(title = '') {
  const normalized = normalizeTitleForMatch(title);
  if (!normalized) return '';
  if (normalized === 'pac man' || normalized === 'classic nes series pac man') return 'the original Pac-Man';
  if (/\bms\s+pac\s+man\b/.test(normalized)) return 'Ms. Pac-Man';
  if (/\bjr\s+pac\s+man\b/.test(normalized)) return 'Jr. Pac-Man';
  if (/\bpac\s+man\s+plus\b/.test(normalized)) return 'Pac-Man Plus';
  if (/\bpac\s+mania\b/.test(normalized)) return 'Pac-Mania';
  if (/\bsuper\s+pac\s+man\b/.test(normalized)) return 'Super Pac-Man';
  return title;
}

export function formatChoiceSeries(items) {
  const clean = items.map(item => (item || '').toString().trim()).filter(Boolean);
  if (clean.length <= 1) return clean.join('');
  if (clean.length === 2) return `${clean[0]} or ${clean[1]}`;
  return `${clean.slice(0, -1).join(', ')}, or ${clean[clean.length - 1]}`;
}

function asSentence(text = '') {
  const clean = normalize(text);
  if (!clean) return '';
  return /[.!?]$/.test(clean) ? clean : `${clean}.`;
}

function isPacManRequest(title = '') {
  const normalized = normalizeTitleForMatch(title)
    .replace(/^(?:the\s+)?(?:original|classic)\s+/, '')
    .trim();
  return normalized === 'pac man' || normalized === 'pacman';
}

function getPacManVariantKey(text = '') {
  const normalized = normalizeTitleForMatch(text);
  if (!normalized) return null;
  if (/\bms\s+pac\s+man\b/.test(normalized)) return 'ms';
  if (/\bjr\s+pac\s+man\b/.test(normalized) || /\bjunior\s+pac\s+man\b/.test(normalized)) return 'jr';
  if (/\bpac\s+man\s+plus\b/.test(normalized)) return 'plus';
  if (/\bpac\s+mania\b/.test(normalized)) return 'mania';
  if (/\bsuper\s+pac\s+man\b/.test(normalized)) return 'super';
  if (/\bebivision\b/.test(normalized)) return 'ebivision';
  if (normalized === 'pac man' || normalized === 'pacman' || /\b(?:classic|original|first)\b/.test(normalized)) return 'original';
  return null;
}

function isPacManRelatedText(text = '') {
  const normalized = normalizeTitleForMatch(text);
  return normalized === 'pac man' ||
    normalized === 'pacman' ||
    /\bpac\s*man\b/.test(normalized) ||
    /\bpacman\b/.test(normalized);
}

function hasSpecificPacManVariant(text = '') {
  const variant = getPacManVariantKey(text);
  return Boolean(variant && variant !== 'original');
}

function isArcadeRefinement(rawText = '', refinement = null) {
  const tokenText = refinement?.tokenText || '';
  return /\b(?:arcade|mame|cabinet)\b/i.test(`${rawText} ${tokenText}`);
}

function isClassicPacManArcadeQualifier(rawText = '', refinement = null) {
  const text = `${rawText || ''} ${refinement?.tokenText || ''}`;
  const normalized = normalizeTitleForMatch(text);
  return isArcadeRefinement(rawText, refinement) ||
    /\b(?:classic|original|first)\b/.test(normalized) ||
    /\b1980\b/.test(normalized) ||
    refinement?.original === true ||
    Number(refinement?.year) === 1980;
}

export function shouldResolveCanonicalPacManArcade(rawText = '', refinement = null, pendingLaunch = null, fallbackTitle = null, fallbackCandidates = []) {
  const pendingCandidates = [
    ...(Array.isArray(pendingLaunch?.originalCandidates) ? pendingLaunch.originalCandidates : []),
    ...(Array.isArray(pendingLaunch?.candidates) ? pendingLaunch.candidates : [])
  ];
  const candidates = pendingCandidates.length > 0
    ? pendingCandidates
    : (Array.isArray(fallbackCandidates) ? fallbackCandidates : []);
  const contextText = [
    pendingLaunch?.requestedTitle,
    fallbackTitle,
    rawText
  ].filter(Boolean).join(' ');
  const hasPacManContext = isPacManRelatedText(contextText) ||
    candidates.some(game => isPacManRelatedText(game?.title));

  if (!hasPacManContext) return false;
  if (hasSpecificPacManVariant(rawText) || hasSpecificPacManVariant(pendingLaunch?.requestedTitle)) {
    return false;
  }
  return isClassicPacManArcadeQualifier(rawText, refinement);
}

export function getCanonicalPacManArcadeTitle(variant = 'original') {
  if (variant === 'ms') return 'Ms. Pac-Man';
  if (variant === 'jr') return 'Jr. Pac-Man';
  if (variant === 'plus') return 'Pac-Man Plus';
  if (variant === 'mania') return 'Pac-Mania';
  if (variant === 'super') return 'Super Pac-Man';
  return 'Pac Man';
}

export function getCanonicalPacManVariantArcade(rawText = '', refinement = null, pendingLaunch = null, fallbackTitle = null, fallbackCandidates = []) {
  const pendingCandidates = [
    ...(Array.isArray(pendingLaunch?.originalCandidates) ? pendingLaunch.originalCandidates : []),
    ...(Array.isArray(pendingLaunch?.candidates) ? pendingLaunch.candidates : [])
  ];
  const candidates = pendingCandidates.length > 0
    ? pendingCandidates
    : (Array.isArray(fallbackCandidates) ? fallbackCandidates : []);
  const variant =
    getPacManVariantKey(rawText) ||
    getPacManVariantKey(pendingLaunch?.requestedTitle) ||
    getPacManVariantKey(fallbackTitle) ||
    candidates.map(game => getPacManVariantKey(game?.title)).find(Boolean);

  if (!variant || variant === 'original' || variant === 'ebivision') return null;

  const contextText = [
    rawText,
    pendingLaunch?.requestedTitle,
    fallbackTitle
  ].filter(Boolean).join(' ');
  const hasVariantContext = getPacManVariantKey(contextText) === variant ||
    candidates.some(game => getPacManVariantKey(game?.title) === variant);

  if (!hasVariantContext) return null;
  return isArcadeRefinement(rawText, refinement) || Number(refinement?.year) > 0
    ? variant
    : null;
}

export function buildSelectionReply(candidates, requestedTitle = null) {
  const pool = Array.isArray(candidates) ? candidates : [];
  const count = pool.length;
  const requested = friendlyTitleLabel(requestedTitle) || requestedTitle || 'that game';
  if (count <= 0) {
    return `I could not find a confident match for "${requested}". Try the exact title, platform, or year.`;
  }

  const platforms = Array.from(new Set(pool.map(game => friendlyPlatformLabel(game?.platform)).filter(Boolean))).slice(0, 5);
  const titles = Array.from(new Set(pool.map(game => friendlyTitleLabel(game?.title)).filter(Boolean))).slice(0, 5);

  if (isPacManRequest(requested)) {
    if (platforms.length > 1) {
      return `Which Pac-Man version did you want to play? You can say ${platforms.join(', ')}, or the exact title.`;
    }
    if (titles.length > 1) {
      return `Which Pac-Man did you mean: ${formatChoiceSeries(titles)}, or another one?`;
    }
    return 'Which Pac-Man version did you want to play? You can say the platform, year, or exact title.';
  }

  const requestedVariant = getPacManVariantKey(requestedTitle);
  if (requestedVariant === 'ms') {
    if (platforms.length > 1) {
      return `Which Ms. Pac-Man version did you want to play? You can say ${platforms.join(', ')}, or the exact title.`;
    }
    return 'Which Ms. Pac-Man version did you want to play? You can say the platform, year, or exact title.';
  }

  if (platforms.length > 1) {
    return `I found a few versions of "${requested}". Which platform did you want: ${formatChoiceSeries(platforms)}?`;
  }

  if (titles.length > 1) {
    return `I found a few close matches for "${requested}". Which one did you mean: ${formatChoiceSeries(titles)}?`;
  }

  return `I found a few possible matches for "${requested}". Tell me the platform, year, or exact title and I will narrow it down.`;
}

export function pickExactRequestedTitleCandidate(candidates, requestedTitle) {
  const target = normalizeTitleForMatch(requestedTitle);
  if (!target || !Array.isArray(candidates) || candidates.length <= 1) return null;
  const matches = candidates.filter(candidate => normalizeTitleForMatch(candidate?.title) === target);
  return matches.length === 1 ? matches[0] : null;
}

export function looksLikeFreshLibraryQuery(rawText) {
  const text = normalize(rawText).toLowerCase();
  if (!text) return false;
  const hasDiscoveryIntent = hasLoRaBrowseIntent(text);
  const hasQuestionShape = hasLoRaBrowseIntent(text);
  const hasLibraryScope = /\b(?:library|title|titles|game|games|nes|nintendo|snes|genesis|playstation|ps2|ps3|arcade|atari|game boy|gba|wii|dreamcast|xbox|platform)\b/.test(text);
  return looksLikeLibraryCountQuestion(rawText) || ((hasDiscoveryIntent || hasQuestionShape) && hasLibraryScope);
}

export function looksLikeLibraryCountQuestion(rawText) {
  const text = normalize(rawText).toLowerCase().replace(/[?.!]+$/g, '');
  if (!text || isExplicitLaunchRequest(text)) return false;

  return /^how many\b.+\b(?:do\s+(?:we|you)\s+have|(?:we|you)\s+have|are there|are in|are on|in the library|on launchbox)\b/i.test(text)
    || /^how many\s+.+\s+(?:games|titles|versions)$/i.test(text)
    || /^do we have\s+(?:any\s+)?\S+/i.test(text)
    || /^what\s+.+\s+(?:games|titles|versions)\s+do we have\b/i.test(text);
}

export function extractLibraryQuestionSubject(rawText) {
  const text = normalize(rawText)
    .replace(/[?.!]+$/g, '')
    .replace(/\s+/g, ' ')
    .trim();
  if (!text) return '';

  const patterns = [
    /^how many\s+(.+?)\s+(?:do\s+(?:we|you)\s+have|(?:we|you)\s+have|are\s+there)(?:\s+(?:in|on)\s+(?:(?:this|the|our)\s+)?(?:uh\s+)?(?:game\s+)?(?:library|launchbox))?$/i,
    /^how many\s+(.+?)\s+(?:do\s+(?:we|you)\s+have|(?:we|you)\s+have|are\s+there|are\s+(?:in|on)\s+(?:the\s+)?(?:library|launchbox)|in\s+(?:the\s+)?library)$/i,
    /^how many\s+(.+?)\s+(?:games|titles|versions)$/i,
    /^do\s+we\s+have\s+(?:any\s+)?(.+?)$/i,
    /^what\s+(.+?)\s+(?:games|titles|versions)\s+do\s+we\s+have$/i
  ];

  for (const pattern of patterns) {
    const match = text.match(pattern);
    if (match?.[1]) {
      return cleanupLibraryQuestionSubject(match[1]);
    }
  }

  return '';
}

function cleanupLibraryQuestionSubject(subject) {
  return normalize(subject)
    .replace(/^["']|["']$/g, '')
    .replace(/\b(?:do\s+(?:we|you)\s+have|what\s+(?:games?|titles?|versions?)\s+do\s+(?:we|you)\s+have)\b.*$/gi, ' ')
    .replace(/\b(?:games?|titles?|versions?|entries|copies)\b/gi, ' ')
    .replace(/\b(?:in|on)\s+(?:(?:this|the|our)\s+)?(?:uh\s+)?(?:game\s+)?(?:library|launchbox)\b/gi, ' ')
    .replace(/\b(?:in|on)\s+(?:the\s+)?(?:library|launchbox)\b/gi, ' ')
    .replace(/\b(?:for|from)\s+(?:the\s+)?(?:system|platform)\b/gi, ' ')
    .replace(/^(?:of|for)\s+/i, '')
    .replace(/\s+/g, ' ')
    .trim();
}

function getAtariPlatformCandidates(platformMetadata = null) {
  const platforms = Array.isArray(platformMetadata?.platforms)
    ? platformMetadata.platforms.filter(platform => typeof platform === 'string' && /^Atari\b/i.test(platform.trim()))
    : [];
  const aliasCandidates = Array.isArray(platformMetadata?.aliases?.atari)
    ? platformMetadata.aliases.atari.filter(platform => typeof platform === 'string' && /^Atari\b/i.test(platform.trim()))
    : [];
  return Array.from(new Set([...aliasCandidates, ...platforms]));
}

export function resolveLikelyLibrarySubject(subject = '', platformMetadata = null) {
  const cleaned = cleanupLibraryQuestionSubject(subject);
  const normalized = normalizeTitleForMatch(cleaned);
  if (!normalized) return null;

  const titleAliases = [
    {
      aliases: ['simple minds', 'simple mind'],
      canonical: 'The Simpsons',
      requiresClarification: true
    },
    {
      aliases: ['simpsons', 'the simpsons'],
      canonical: 'The Simpsons',
      requiresClarification: false
    },
    {
      aliases: ['super mario brothers', 'super mario bros'],
      canonical: 'Super Mario Bros.',
      requiresClarification: false
    },
    {
      aliases: ['miss pac man', 'miss pacman', 'miz pac man', 'miz pacman', 'ms pacman', 'ms pac man'],
      canonical: 'Ms. Pac-Man',
      requiresClarification: false
    },
    {
      aliases: ['pack man', 'pac man', 'pacman'],
      canonical: 'Pac-Man',
      requiresClarification: false
    },
    {
      aliases: ['mortal combat'],
      canonical: 'Mortal Kombat',
      requiresClarification: true
    }
  ];

  for (const entry of titleAliases) {
    if (entry.aliases.includes(normalized)) {
      return {
        type: 'title',
        raw: cleaned,
        canonical: entry.canonical,
        requiresClarification: entry.requiresClarification
      };
    }
  }

  if (['atari', 'tar', 'tari'].includes(normalized)) {
    const candidates = getAtariPlatformCandidates(platformMetadata);
    if (candidates.length > 1) {
      return {
        type: 'platform_family',
        raw: cleaned,
        canonical: 'Atari',
        candidates,
        requiresClarification: false,
        heardAs: normalized === 'atari' ? null : 'Atari'
      };
    }
  }

  // Count classification uses the same live resolver contract as launch platform extraction.
  const platformResult = resolvePlatform(cleaned, platformMetadata);
  if (platformResult.ambiguous) {
    return {
      type: 'platform',
      raw: cleaned,
      canonical: platformResult.canonical,
      candidates: platformResult.candidates,
      requiresClarification: true,
      clarificationKind: 'platform'
    };
  }
  if (platformResult.canonical) {
    return {
      type: 'platform',
      raw: cleaned,
      canonical: platformResult.canonical,
      requiresClarification: false
    };
  }

  return {
    type: 'title',
    raw: cleaned,
    canonical: cleaned,
    requiresClarification: false
  };
}

function getLibraryQuestionLabel(resolved) {
  if (!resolved) return 'that';
  if (resolved.type === 'platform') return resolved.canonical;
  return resolved.canonical || resolved.raw || 'that title';
}

function summarizePlatformsForReply(games = []) {
  const platforms = Array.from(new Set(
    games.map(game => game?.platform).filter(Boolean)
  )).slice(0, 4);
  if (platforms.length <= 0) return '';
  return ` I see ${platforms.length === 1 ? 'it' : 'them'} on ${formatChoiceSeries(platforms)}.`;
}

export function buildLibraryCountReply(resolved, payload = {}) {
  const games = Array.isArray(payload?.games) ? payload.games : [];
  const count = Number.isFinite(Number(payload?.total)) ? Number(payload.total) : games.length;
  const label = getLibraryQuestionLabel(resolved);
  const noun = count === 1 ? 'game' : 'games';
  const labelNorm = normalizeTitleForMatch(label);
  const highlights = Array.from(new Set(
    games
      .map(game => friendlyTitleLabel(game?.title))
      .filter(Boolean)
      .filter(title => normalizeTitleForMatch(title) !== labelNorm)
  )).slice(0, 4);
  const highlightText = highlights.length > 0 ? ` ${asSentence(`A few I see are ${formatChoiceSeries(highlights)}`)}` : '';

  if (count <= 0) {
    return resolved?.type === 'platform'
      ? `I could not find any ${label} games in the library.`
      : `I could not find any games matching ${label}. What exact game or series should I check?`;
  }

  if (resolved?.type === 'platform') {
    return `We have ${count} ${label} ${noun} in the library.${highlightText} What kind of ${label} game are you in the mood for?`;
  }

  if (resolved?.type === 'platform_family') {
    const platformTotals = Array.isArray(payload?.platform_totals) ? payload.platform_totals : [];
    const checkedPlatforms = platformTotals
      .filter(item => item?.platform)
      .map(item => item.total ? `${item.platform} (${item.total})` : item.platform)
      .slice(0, 5);
    const platformText = checkedPlatforms.length > 0
      ? ` across ${formatChoiceSeries(checkedPlatforms)}`
      : '';
    const heardPrefix = resolved.heardAs ? `I heard that as ${resolved.heardAs}. ` : '';
    return `${heardPrefix}We have ${count} ${label} ${noun} in the library${platformText}.${highlightText} What kind of ${label} game are you in the mood for?`;
  }

  const matchNoun = count === 1 ? 'match' : 'matches';
  return `We have ${count} ${label} ${matchNoun} in the library.${highlightText}${summarizePlatformsForReply(games)}`;
}

export function looksLikeLibraryBrowseQuestion(rawText) {
  const text = normalize(rawText).toLowerCase();
  if (!text || isExplicitLaunchRequest(text) || looksLikeLibraryCountQuestion(text)) return false;
  return /^(?:uh\s+)?what\s+games\s+do\s+(?:we|you)\s+have\s+with\s+.+?\s+(?:in\s+(?:it|them)|on\s+(?:it|them))\b/i.test(text)
    || /^(?:what|which)\s+.+?\s+games\s+do\s+(?:we|you)\s+have\b/i.test(text)
    || /^(?:show|list|give)\s+(?:me\s+)?(?:the\s+)?.+?\s+games\b/i.test(text)
    || (hasLoRaBrowseIntent(text) && /\bgames?\b/.test(text) && /\b(?:have|library)\b/.test(text));
}

export function extractLibraryBrowseSubject(rawText) {
  const text = normalize(rawText)
    .replace(/[?.!]+$/g, '')
    .replace(/\s+/g, ' ')
    .trim();
  if (!text) return '';

  const patterns = [
    /^(?:uh\s+)?what\s+games\s+do\s+(?:we|you)\s+have\s+with\s+(.+?)\s+(?:in\s+(?:it|them)|on\s+(?:it|them))$/i,
    /^(?:what|which)\s+(.+?)\s+games\s+do\s+(?:we|you)\s+have$/i,
    /^(?:show|list|give)\s+(?:me\s+)?(?:the\s+)?(.+?)\s+games$/i,
    /^(?:tell\s+me(?:\s+all)?|list|show|give\s+me)\s+(?:all\s+)?(?:the\s+)?(.+?)\s+games(?:\s+(?:that\s+)?(?:we|you)\s+have)?$/i
  ];

  for (const pattern of patterns) {
    const match = text.match(pattern);
    if (match?.[1]) {
      return cleanupLibraryQuestionSubject(match[1]);
    }
  }

  return '';
}

export function normalizeBrowseTitleAlias(rawText = '') {
  const text = normalizeGameTitleAliases(rawText)
    .replace(/\bwould be good\b/gi, ' ')
    .replace(/\bthat would be good\b/gi, ' ')
    .replace(/\bthe one with\b/gi, ' ')
    .replace(/\bthe ones with\b/gi, ' ')
    .replace(/\s+/g, ' ')
    .trim();
  const normalized = normalizeTitleForMatch(text);
  if (!normalized) return '';
  if (/\bms\s+pac\s+man\b/.test(normalized)) return 'Ms. Pac-Man';

  const configuredAlias = applyTitleAlias(text, { allowEmbedded: true });
  if (normalizeTitleForMatch(configuredAlias) !== normalized) {
    return configuredAlias;
  }

  return text;
}

export function extractPlatformHintFromText(rawText = '') {
  let text = normalizeGameTitleAliases(rawText);
  const launchContext = /\b(?:play|launch|start|open|run|load|arcade|pac\s+man|pacman|ms\s+pac\s+man|jr\s+pac\s+man|super\s+pac\s+man|pac\s+man\s+plus|pac\s+mania|pacmania)\b/i.test(
    normalizeTitleForMatch(text)
  );
  if (launchContext) {
    text = text.replace(/\b(?:maim|main|mane)\b/gi, 'mame');
  }
  return extractPlatformFromText(text, getCachedPlatformMetadata()).canonical;
}

export function filterCandidatesByPlatform(candidates = [], platform = '') {
  const wanted = normalizeTitleForMatch(platform);
  if (!wanted || !Array.isArray(candidates)) return [];
  return candidates.filter(candidate => {
    const actual = normalizeTitleForMatch(candidate?.platform);
    return actual === wanted ||
      (wanted.includes('arcade') && actual.includes('arcade')) ||
      (wanted.includes('mame') && actual.includes('mame'));
  });
}

export function stripOriginalTitleQualifiers(rawTitle = '') {
  return normalize(rawTitle)
    .replace(/\b(?:the\s+)?(?:very\s+)?first\s+(?:game|one|version)\b/gi, ' ')
    .replace(/\b(?:the\s+)?(?:original|classic)\s+(?:game|one|version)\b/gi, ' ')
    .replace(/\b(?:the\s+)?(?:very\s+)?first\s*$/gi, ' ')
    .replace(/\b(?:the\s+)?(?:original|classic)\s*$/gi, ' ')
    .replace(/\s+/g, ' ')
    .trim();
}

export function findExactTitleCandidate(candidates = [], requestedTitle = '', platform = null) {
  let pool = Array.isArray(candidates) ? candidates.filter(candidate => candidate?.id) : [];
  if (platform) {
    const platformPool = filterCandidatesByPlatform(pool, platform);
    if (platformPool.length > 0) pool = platformPool;
  }
  const wanted = normalizeTitleForMatch(stripOriginalTitleQualifiers(requestedTitle));
  if (!wanted) return null;
  return pool.find(candidate => normalizeTitleForMatch(candidate?.title) === wanted) || null;
}

export function filterBrowseGamesForSubject(subject = '', games = []) {
  const pool = Array.isArray(games) ? games.filter(Boolean) : [];
  const normalizedSubject = normalizeTitleForMatch(subject);
  if (!normalizedSubject || pool.length <= 0) return pool;

  if (normalizedSubject === 'sonic') {
    const sonicGames = pool.filter(game => {
      const title = normalizeTitleForMatch(game?.title);
      return /^sonic\b/.test(title) ||
        /\bsonic\s+(?:the\s+hedgehog|and|knuckles|advance|adventure|cd|spinball|blast|chaos|heroes|riders|generations|mania|rush|colors|unleashed)\b/.test(title) ||
        /\bmario\s+sonic\b/.test(title);
    });
    return sonicGames.length > 0 ? sonicGames : pool;
  }

  const words = normalizedSubject.split(/\s+/).filter(word => word.length > 1);
  if (words.length <= 0) return pool;
  const exactSubjectGames = pool.filter(game => {
    const title = normalizeTitleForMatch(game?.title);
    return words.every(word => new RegExp(`(^|\\s)${word.replace(/[.*+?^${}()|[\]\\]/g, '\\$&')}(\\s|$)`).test(title));
  });
  return exactSubjectGames.length > 0 ? exactSubjectGames : pool;
}

export function buildLibraryBrowseReply(subject = '', games = []) {
  const pool = Array.isArray(games) ? games : [];
  const label = friendlyTitleLabel(subject) || subject || 'those';
  if (pool.length <= 0) {
    return `I could not find any ${label} games. What exact title or platform should I check?`;
  }

  const platforms = Array.from(new Set(pool.map(game => friendlyPlatformLabel(game?.platform)).filter(Boolean))).slice(0, 5);
  const highlights = Array.from(new Set(pool.map(game => friendlyTitleLabel(game?.title)).filter(Boolean))).slice(0, 4);
  const platformPrompt = platforms.length > 0
    ? ` Do you want ${formatChoiceSeries(platforms)}, or a specific title?`
    : ' Which platform or exact title are you thinking of?';
  const highlightText = highlights.length > 0 ? ` ${asSentence(`A few I see are ${formatChoiceSeries(highlights)}`)}` : '';
  return `I found ${pool.length} ${label} ${pool.length === 1 ? 'game' : 'games'}.${highlightText}${platformPrompt}`;
}

export function buildLibraryBrowseNarrowingReply(subject = '', platform = '', games = []) {
  const pool = Array.isArray(games) ? games : [];
  const label = friendlyTitleLabel(subject) || subject || 'those';
  const platformLabel = friendlyPlatformLabel(platform) || platform || 'that platform';
  if (pool.length <= 0) {
    return `I could not find ${label} on ${platformLabel}. Want to try another platform or exact title?`;
  }
  const titles = Array.from(new Set(pool.map(game => friendlyTitleLabel(game?.title)).filter(Boolean))).slice(0, 6);
  if (normalizeTitleForMatch(label) === normalizeTitleForMatch(platformLabel)) {
    return `Which ${platformLabel} title sounds right: ${formatChoiceSeries(titles)}?`;
  }
  return `I narrowed ${label} to ${platformLabel}. Which one sounds right: ${formatChoiceSeries(titles)}?`;
}

export function findBrowseCandidateByTitle(candidates = [], rawText = '') {
  const wanted = normalizeTitleForMatch(normalizeBrowseTitleAlias(rawText));
  if (!wanted || !Array.isArray(candidates)) return null;
  return candidates.find(game => normalizeTitleForMatch(game?.title) === wanted && game?.id) ||
    candidates.find(game => {
      const title = normalizeTitleForMatch(game?.title);
      return title && (wanted.includes(title) || title.includes(wanted)) && game?.id;
    }) ||
    null;
}

export function isOriginalBrowseSelection(rawText = '') {
  const normalized = normalizeTitleForMatch(rawText);
  return /^(?:the\s+)?(?:first|very\s+first|original|classic)(?:\s+one|\s+version|\s+game)?$/.test(normalized) ||
    /\b(?:first|original|classic)\s+(?:sonic|mario|pac\s+man|game|version)\b/.test(normalized);
}

export function selectOriginalBrowseCandidate(candidates = [], subject = '', platform = null) {
  let pool = Array.isArray(candidates) ? candidates.filter(candidate => candidate?.id) : [];
  if (platform) {
    const platformPool = filterCandidatesByPlatform(pool, platform);
    if (platformPool.length > 0) pool = platformPool;
  }
  if (pool.length <= 0) return null;

  const subjectNorm = normalizeTitleForMatch(subject);
  const exactTitlePool = subjectNorm
    ? pool.filter(candidate => normalizeTitleForMatch(candidate?.title) === subjectNorm)
    : [];
  const candidatePool = exactTitlePool.length > 0 ? exactTitlePool : pool;
  return [...candidatePool].sort((a, b) => {
    const yearA = Number.isFinite(Number(a?.year)) ? Number(a.year) : 9999;
    const yearB = Number.isFinite(Number(b?.year)) ? Number(b.year) : 9999;
    if (yearA !== yearB) return yearA - yearB;
    return (a?.title || '').length - (b?.title || '').length;
  })[0] || null;
}

export function buildLibraryClarificationReply(resolved) {
  if (resolved?.type === 'platform' && Array.isArray(resolved.candidates) && resolved.candidates.length > 1) {
    return `Which system did you mean: ${formatChoiceSeries(resolved.candidates)}?`;
  }

  const label = getLibraryQuestionLabel(resolved);
  return `Did you mean ${label}? I can check how many ${label} games are in the library.`;
}

export function looksLikeRefinementOnly(rawText) {
  const text = normalize(rawText).toLowerCase();
  if (!text) return false;
  if (/^\s*(\d{1,2})\s*$/.test(text)) return true;
  if (/(?:play|launch|start|run)\s+(?:the\s+)?(?:nes|snes|genesis|mega drive|arcade|mame|gamecube|wii|dreamcast|saturn|ps1|ps2|ps3|playstation|xbox|teknoparrot|daphne|hypseus|nintendo entertainment system)\b/.test(text)) {
    return true;
  }
  if (/^(?:the\s+)?(?:nes|snes|genesis|mega drive|arcade|mame|gamecube|wii|dreamcast|saturn|ps1|ps2|ps3|playstation|xbox|teknoparrot|daphne|hypseus)\b/.test(text)) {
    return true;
  }
  if (/\b(?:nes|snes|genesis|mega drive|arcade|mame|gamecube|wii|dreamcast|saturn|ps1|ps2|ps3|playstation|xbox|teknoparrot|daphne|hypseus|nintendo entertainment system)\s+version\b/.test(text)) {
    return true;
  }
  if (/^(?:the\s+)?(?:arcade|original|first|classic)\b/.test(text)) return true;
  if (/\b(?:original|first|classic)\s+(?:arcade\s+)?version\b/.test(text)) return true;
  if (/\b(19\d{2}|20\d{2})\b/.test(text)) return true;
  if (/^(?:how about|what about)\s+the\s+/.test(text)) return true;
  return false;
}
