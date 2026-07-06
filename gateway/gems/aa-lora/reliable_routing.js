import { resolvePlatform } from '../../services/platformResolver.js';
import { normalize, normalizeTitleForMatch } from './parsers.js';
import {
  extractPlatformHintFromText,
  filterCandidatesByPlatform,
  formatChoiceSeries,
  friendlyPlatformLabel,
  stripOriginalTitleQualifiers
} from './conversation_engine.js';

function addPlatformTerm(terms, term) {
  const normalized = normalizeTitleForMatch(term);
  if (!normalized || /^\d+$/.test(normalized) || normalized.length < 2) return;
  terms.set(normalized, term);
}

function getCandidatePlatformTerms(platform, platformAliases = {}) {
  const terms = new Map();
  const normalizedPlatform = normalizeTitleForMatch(platform);
  if (!normalizedPlatform) return [];

  addPlatformTerm(terms, platform);
  addPlatformTerm(terms, friendlyPlatformLabel(platform));

  for (const [alias, values] of Object.entries(platformAliases || {})) {
    const normalizedAlias = normalizeTitleForMatch(alias);
    const aliasValues = Array.isArray(values) ? values : [values];
    const normalizedValues = aliasValues.map(value => normalizeTitleForMatch(value));

    if (normalizedValues.includes(normalizedPlatform)) {
      addPlatformTerm(terms, alias);
    }

    if (normalizedAlias === normalizedPlatform) {
      for (const value of aliasValues) {
        addPlatformTerm(terms, value);
      }
    }
  }

  return Array.from(terms.values());
}

function normalizedTextIncludesTerm(normalizedText, term) {
  const normalizedTerm = normalizeTitleForMatch(term);
  if (!normalizedText || !normalizedTerm) return false;
  return ` ${normalizedText} `.includes(` ${normalizedTerm} `);
}

export function inferPendingSelectionPlatformHint(rawText = '', candidates = [], platformAliases = {}) {
  const normalizedText = normalizeTitleForMatch(rawText);
  const pool = Array.isArray(candidates)
    ? candidates.filter(candidate => candidate?.id && candidate?.platform)
    : [];
  if (!normalizedText || pool.length <= 0) return null;

  const matchesByPlatform = new Map();
  for (const candidate of pool) {
    const normalizedPlatform = normalizeTitleForMatch(candidate.platform);
    if (!normalizedPlatform || matchesByPlatform.has(normalizedPlatform)) continue;

    const terms = getCandidatePlatformTerms(candidate.platform, platformAliases);
    const matched = terms.some(term => normalizedTextIncludesTerm(normalizedText, term));
    if (!matched) continue;

    matchesByPlatform.set(normalizedPlatform, candidate.platform);
  }

  if (matchesByPlatform.size === 0 && /\batari\b/.test(normalizedText)) {
    const atariPlatforms = new Map();
    for (const candidate of pool) {
      const normalizedPlatform = normalizeTitleForMatch(candidate.platform);
      if (!/\batari\b/.test(normalizedPlatform)) continue;
      atariPlatforms.set(normalizedPlatform, candidate.platform);
    }
    if (atariPlatforms.size === 1) {
      return Array.from(atariPlatforms.values())[0];
    }
  }

  // A live alias such as "arcade" can be globally ambiguous, but still
  // unambiguous inside the pending choices LoRa already showed the user.
  return matchesByPlatform.size === 1
    ? Array.from(matchesByPlatform.values())[0]
    : null;
}

export function inferPendingPlatformHint(rawText = '', candidates = [], platformMetadata = null, platformAliases = {}) {
  const directHint = extractPlatformHintFromText(rawText);
  if (directHint) return directHint;

  const trimmed = normalize(rawText)
    .replace(/^(?:the|that|those|one|ones|version|platform)\s+/i, '')
    .replace(/\s+(?:one|ones|version|platform)$/i, '')
    .trim();
  const resolved = resolvePlatform(trimmed, platformMetadata || {});
  if (resolved?.canonical && !resolved.ambiguous) {
    return resolved.canonical;
  }

  return inferPendingSelectionPlatformHint(rawText, candidates, {
    ...(platformMetadata?.aliases || {}),
    ...(platformAliases || {})
  });
}

export function isGenericBrowseTitle(rawTitle = '') {
  const normalized = normalizeTitleForMatch(rawTitle);
  if (!normalized) return true;
  if (/^(?:retro|classic|old school)\s+games?$/.test(normalized)) return true;
  return new Set([
    'any',
    'anything',
    'collection',
    'game',
    'games',
    'library',
    'one',
    'ones',
    'something',
    'stuff',
    'title',
    'titles'
  ]).has(normalized);
}

function cleanPlatformBrowseSubject(subject = '') {
  return String(subject || '')
    .trim()
    .replace(/^(?:a|an|any|some|the)\s+/i, '')
    .replace(/\s+(?:please|thanks|thank you)$/i, '')
    .trim();
}

export function detectPlatformBrowseIntent(rawText = '', platformMetadata = null) {
  const text = String(rawText || '')
    .trim()
    .replace(/[?!.]+$/g, '')
    .replace(/\s+/g, ' ');
  if (!text) return null;

  const browsePatterns = [
    /^(?:i|we)\s+(?:want|wanna|would like|would love)\s+(?:to\s+)?(?:(?:play|launch|start|browse|see|show)\s+)?(?:a\s+|an\s+|any\s+|some\s+|the\s+)?(.+?)\s+(?:game|games|title|titles)$/i,
    /^(?:i'?m|i am|we'?re|we are)\s+(?:in\s+the\s+)?mood\s+for\s+(?:a\s+|an\s+|any\s+|some\s+|the\s+)?(.+?)\s+(?:game|games|title|titles)$/i,
    /^(?:show|list|give|browse|find|recommend|suggest)\s+(?:me\s+)?(?:a\s+|an\s+|any\s+|some\s+|the\s+)?(.+?)\s+(?:game|games|title|titles)$/i,
    /^(?:play|launch|start)\s+(?:a\s+|an\s+|any\s+|some\s+|the\s+)?(.+?)\s+(?:game|games|title|titles)$/i
  ];

  for (const pattern of browsePatterns) {
    const match = text.match(pattern);
    const subject = cleanPlatformBrowseSubject(match?.[1]);
    if (!subject) continue;

    const resolved = resolvePlatform(subject, platformMetadata || {});
    if (resolved?.canonical && !resolved.ambiguous) {
      return {
        type: 'platform_browse',
        platform: resolved.canonical,
        subject,
        label: friendlyPlatformLabel(resolved.canonical) || resolved.canonical
      };
    }
  }

  return null;
}

export function detectGeneralBrowseIntent(rawText = '') {
  const text = String(rawText || '')
    .trim()
    .replace(/[?!.]+$/g, '')
    .replace(/\s+/g, ' ');
  if (!text) return null;

  const browsePatterns = [
    /^(?:i|we)\s+(?:want|wanna|would like|would love)\s+(?:to\s+)?(?:(?:play|launch|start|browse|see|show)\s+)?(?:a\s+|an\s+|any\s+|some\s+|the\s+)?((?:retro|classic|old\s*school)\s+)?(?:game|games|title|titles)$/i,
    /^(?:show|list|give|browse|find|recommend|suggest)\s+(?:me\s+)?(?:a\s+|an\s+|any\s+|some\s+|the\s+)?((?:retro|classic|old\s*school)\s+)?(?:game|games|title|titles)$/i,
    /^(?:play|launch|start)\s+(?:a\s+|an\s+|any\s+|some\s+|the\s+)?((?:retro|classic|old\s*school)\s+)?(?:game|games|title|titles)$/i
  ];

  for (const pattern of browsePatterns) {
    const match = text.match(pattern);
    if (!match) continue;
    const flavor = normalize(match[1] || '').toLowerCase();
    const label = flavor ? `${flavor} games` : 'games';
    return {
      type: 'general_browse',
      subject: label,
      label
    };
  }

  return null;
}

export function buildPlatformBrowseReply(intent, games = [], total = 0) {
  const label = intent?.label || friendlyPlatformLabel(intent?.platform) || intent?.platform || 'that platform';
  if (!Array.isArray(games) || games.length <= 0) {
    return `I could not find any ${label} games in this library right now. Want to try a title, genre, or another platform?`;
  }

  const highlights = Array.from(new Set(
    games
      .map(game => game?.title)
      .filter(Boolean)
  )).slice(0, 6);
  const count = Number.isFinite(Number(total)) && Number(total) > 0 ? Number(total) : games.length;
  const lead = /\b(?:arcade|mame)\b/i.test(label)
    ? 'Arcade night. Good call.'
    : `${label} shelf is ready.`;

  return `${lead} I found ${count} ${label} games in LaunchBox. Owned picks include ${formatChoiceSeries(highlights)}. Tell me a title and I will tee it up.`;
}

export function buildGeneralBrowseReply(intent, games = [], total = 0) {
  const label = intent?.label || 'games';
  if (!Array.isArray(games) || games.length <= 0) {
    return 'Retro is a big target on this cabinet. Tell me a platform, genre, or title and I will narrow it down.';
  }

  const highlights = Array.from(new Set(
    games
      .map(game => game?.title)
      .filter(Boolean)
  )).slice(0, 6);
  const platforms = Array.from(new Set(
    games
      .slice(0, 12)
      .map(game => friendlyPlatformLabel(game?.platform))
      .filter(Boolean)
  )).slice(0, 4);
  const count = Number.isFinite(Number(total)) && Number(total) > 0 ? Number(total) : games.length;
  const platformText = platforms.length > 0
    ? ` I see options across ${formatChoiceSeries(platforms)}.`
    : '';

  return `Retro is the whole cabinet, so let's narrow it with owned games. I found ${count} ${label}; a few picks are ${formatChoiceSeries(highlights)}.${platformText} Tell me a title, platform, or genre and I will tee it up.`;
}

export function flattenResolveSuggestions(suggestions = []) {
  const flattened = [];
  const seen = new Set();

  for (const item of Array.isArray(suggestions) ? suggestions : []) {
    const nestedGames = Array.isArray(item?.games) ? item.games : null;
    const candidates = nestedGames || [item];

    for (const candidate of candidates) {
      if (!candidate?.id) continue;
      const normalized = {
        ...candidate,
        platform: candidate.platform || item?.platform || candidate.platform
      };
      const key = String(normalized.id || '').trim();
      if (!key || seen.has(key)) continue;
      seen.add(key);
      flattened.push(normalized);
    }
  }

  return flattened;
}

export function getResolveCandidatePool(resolveData) {
  if (Array.isArray(resolveData)) {
    return flattenResolveSuggestions(resolveData);
  }
  if (Array.isArray(resolveData?.candidates)) {
    return flattenResolveSuggestions(resolveData.candidates);
  }
  if (Array.isArray(resolveData?.suggestions)) {
    // WHY(LORA-PS2): FastAPI returns multi-match platform-scoped results as
    // suggestions; dropping them let LoRa fall through to cross-platform NES.
    return flattenResolveSuggestions(resolveData.suggestions);
  }
  return [];
}

export function getPrimaryResolvedCandidate(resolveData) {
  if (resolveData?.status === 'resolved' && resolveData.game?.id) {
    return {
      candidate: resolveData.game,
      source: resolveData.source || 'backend_resolve',
      confidence: Number(resolveData.game.confidence || resolveData.confidence || 0),
      cameFromSingleCandidate: false
    };
  }

  const pool = getResolveCandidatePool(resolveData);
  if (pool.length === 1) {
    return {
      candidate: pool[0],
      source: resolveData?.source || (Array.isArray(resolveData) ? 'backend_resolve_array_single' : 'backend_resolve_single_candidate'),
      confidence: Number(pool[0].confidence || resolveData?.confidence || 0),
      cameFromSingleCandidate: true
    };
  }

  return null;
}

export function candidateMatchesExplicitHints(candidate, platformHint, yearHint) {
  if (!candidate?.id) return false;

  if (platformHint && filterCandidatesByPlatform([candidate], platformHint).length !== 1) {
    return false;
  }

  if (Number.isFinite(yearHint) && Number(candidate.year) !== yearHint) {
    return false;
  }

  return true;
}

const AUTO_LAUNCH_CONFIDENCE_FLOOR = 0.81;

export function shouldAutoLaunchResolvedCandidate({
  candidate,
  requestedTitle,
  source,
  confidence,
  platformHint,
  yearHint,
  isVoiceInput,
  cameFromSingleCandidate
} = {}) {
  if (!candidateMatchesExplicitHints(candidate, platformHint, yearHint)) return false;
  if (isGenericBrowseTitle(requestedTitle)) return false;

  const requestedNorm = normalizeTitleForMatch(stripOriginalTitleQualifiers(requestedTitle));
  const resolvedNorm = normalizeTitleForMatch(candidate?.title);
  const titleMatches = Boolean(requestedNorm && resolvedNorm && requestedNorm === resolvedNorm);
  const hasExplicitDisambiguation = Boolean(platformHint) || Number.isFinite(yearHint);
  const numericConfidence = Number(confidence || 0);
  const trustedResolveSources = new Set([
    'cache_exact',
    'cache_fuzzy_strict_title',
    'cache_fuzzy_score_leader',
    'cache_fuzzy_canonical_default'
  ]);

  const safeByResolver =
    trustedResolveSources.has(source) ||
    titleMatches ||
    // User-approved launch rule: a resolved candidate above 81% confidence should launch,
    // not ask for another confirmation after LoRa already heard a launch command.
    numericConfidence > AUTO_LAUNCH_CONFIDENCE_FLOOR;
  const safeSingleCandidate =
    cameFromSingleCandidate &&
    (titleMatches || hasExplicitDisambiguation || numericConfidence > AUTO_LAUNCH_CONFIDENCE_FLOOR);

  if (!(safeByResolver || safeSingleCandidate)) return false;
  if (!isVoiceInput) return true;

  // Voice launches are allowed only when the title/platform is clear enough
  // that LoRa is not guessing on behalf of a person across the room.
  return titleMatches ||
    hasExplicitDisambiguation ||
    trustedResolveSources.has(source) ||
    numericConfidence > AUTO_LAUNCH_CONFIDENCE_FLOOR;
}
