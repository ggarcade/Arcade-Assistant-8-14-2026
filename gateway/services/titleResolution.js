import { fetchWithRetry } from '../lib/http.js';
import { applyTitleAlias } from './titleAliasResolver.js';
import { normalizeTitleForMatch, parseRequestedGame } from '../gems/aa-lora/parsers.js';
import {
  extractPlatformHintFromText,
  filterCandidatesByPlatform,
  findExactTitleCandidate,
  normalizeBrowseTitleAlias,
  pickExactRequestedTitleCandidate,
  stripOriginalTitleQualifiers
} from '../gems/aa-lora/conversation_engine.js';
import {
  flattenResolveSuggestions,
  getPrimaryResolvedCandidate,
  getResolveCandidatePool
} from '../gems/aa-lora/reliable_routing.js';

export { applyTitleAlias };

export function normalizeTitleForSimilarity(title = '') {
  return normalizeTitleForMatch(stripOriginalTitleQualifiers(title)).replace(/\s+/g, '');
}

export function titleEditDistance(left = '', right = '') {
  const a = normalizeTitleForSimilarity(left);
  const b = normalizeTitleForSimilarity(right);
  if (!a) return b.length;
  if (!b) return a.length;
  const previous = Array.from({ length: b.length + 1 }, (_, index) => index);
  const current = Array.from({ length: b.length + 1 }, () => 0);

  for (let row = 1; row <= a.length; row += 1) {
    current[0] = row;
    for (let col = 1; col <= b.length; col += 1) {
      const cost = a[row - 1] === b[col - 1] ? 0 : 1;
      current[col] = Math.min(
        previous[col] + 1,
        current[col - 1] + 1,
        previous[col - 1] + cost
      );
    }
    previous.splice(0, previous.length, ...current);
  }

  return previous[b.length];
}

export function titleSimilarity(left = '', right = '') {
  const a = normalizeTitleForSimilarity(left);
  const b = normalizeTitleForSimilarity(right);
  const longest = Math.max(a.length, b.length);
  if (longest <= 0) return 0;
  if (a === b) return 1;
  if (a.includes(b) || b.includes(a)) return 0.94;
  return Math.max(0, 1 - (titleEditDistance(a, b) / longest));
}

export function dedupeCandidatesById(candidates = []) {
  const seen = new Set();
  const deduped = [];
  for (const candidate of Array.isArray(candidates) ? candidates : []) {
    if (!candidate?.id) continue;
    const key = String(candidate.id);
    if (seen.has(key)) continue;
    seen.add(key);
    deduped.push(candidate);
  }
  return deduped;
}

export function candidateBelongsToPending(candidate = null, pendingCandidates = []) {
  if (!candidate?.id || !Array.isArray(pendingCandidates)) return false;
  const candidateKey = String(candidate.id);
  return pendingCandidates.some(pending => String(pending?.id || '') === candidateKey);
}

export function strongTitleCandidates(candidates = [], requestedTitle = '') {
  const wanted = normalizeTitleForMatch(stripOriginalTitleQualifiers(requestedTitle));
  if (!wanted) return [];
  const pool = Array.isArray(candidates) ? candidates.filter(candidate => candidate?.id) : [];
  const exact = pool.filter(candidate => normalizeTitleForMatch(candidate?.title) === wanted);
  const contains = pool.filter(candidate => {
    const title = normalizeTitleForMatch(candidate?.title);
    return title && title !== wanted && title.includes(wanted);
  });
  return dedupeCandidatesById([...exact, ...contains]);
}

export function exactTitleCandidates(candidates = [], requestedTitle = '') {
  const wanted = normalizeTitleForMatch(stripOriginalTitleQualifiers(requestedTitle));
  if (!wanted || !Array.isArray(candidates)) return [];
  return candidates.filter(candidate => normalizeTitleForMatch(candidate?.title) === wanted && candidate?.id);
}

export function findDominantLastOfferedCandidate(rawText = '', candidates = [], platformHint = null) {
  const parsed = parseRequestedGame(rawText);
  const requestedTitle = normalizeBrowseTitleAlias(parsed.title || rawText);
  const requestedNorm = normalizeTitleForSimilarity(requestedTitle);
  if (requestedNorm.length < 4 || !Array.isArray(candidates)) return null;

  let pool = candidates.filter(candidate => candidate?.id);
  if (platformHint) {
    const platformPool = filterCandidatesByPlatform(pool, platformHint);
    if (platformPool.length > 0) pool = platformPool;
  }
  if (pool.length <= 0) return null;

  const ranked = pool
    .map(candidate => ({
      candidate,
      score: titleSimilarity(requestedTitle, candidate?.title),
      requestedTitle
    }))
    .sort((a, b) => b.score - a.score);
  const best = ranked[0];
  const secondScore = ranked[1]?.score || 0;
  const threshold = 0.72;
  const dominant = best?.score >= 0.94 || (best?.score >= threshold && best.score - secondScore >= 0.04);
  return dominant ? best : null;
}

export async function resolveTitleOnPlatform(backendUrl, headers = {}, title, platform, limit = 10) {
  const requestedTitle = stripOriginalTitleQualifiers(title);
  if (!requestedTitle || !platform) return null;

  const resolveResp = await fetchWithRetry(`${backendUrl}/api/launchbox/resolve`, {
    method: 'POST',
    headers,
    body: JSON.stringify({
      title: requestedTitle,
      platform,
      limit
    })
  });
  const resolveData = await resolveResp.json().catch(() => ({}));
  const resolvedOutcome = getPrimaryResolvedCandidate(resolveData);
  const resolvePool = getResolveCandidatePool(resolveData);
  const outcomePool = dedupeCandidatesById([
    ...(resolvedOutcome?.candidate ? [resolvedOutcome.candidate] : []),
    ...resolvePool
  ].filter(candidate => candidate?.id));
  const platformPool = dedupeCandidatesById(filterCandidatesByPlatform(outcomePool, platform));
  const exactResolved = findExactTitleCandidate(platformPool, requestedTitle, platform) ||
    pickExactRequestedTitleCandidate(platformPool, requestedTitle);

  if (!exactResolved && platformPool.length > 1) {
    // WHY(LORA-PS2): Explicit platform ambiguity must stay inside that platform;
    // returning null lets generic fallback offer unrelated NES/RetroArch matches.
    return {
      candidates: platformPool,
      source: resolvedOutcome?.source || 'backend_resolve_platform_pool_ambiguous',
      confidence: 0,
      cameFromSingleCandidate: false
    };
  }

  if (exactResolved) {
    return {
      candidate: exactResolved,
      candidates: outcomePool,
      source: resolvedOutcome?.source || 'backend_resolve_platform_exact',
      confidence: Number(exactResolved.confidence || resolvedOutcome?.confidence || 1),
      cameFromSingleCandidate: platformPool.length === 1
    };
  }

  if (resolvedOutcome?.candidate && filterCandidatesByPlatform([resolvedOutcome.candidate], platform).length === 1) {
    return {
      candidate: resolvedOutcome.candidate,
      candidates: outcomePool,
      source: resolvedOutcome.source,
      confidence: resolvedOutcome.confidence,
      cameFromSingleCandidate: resolvedOutcome.cameFromSingleCandidate
    };
  }

  const params = new URLSearchParams({
    search: requestedTitle,
    platform,
    limit: String(limit),
    exclude_lora_specialized: '1'
  });
  const gamesResp = await fetchWithRetry(`${backendUrl}/api/launchbox/games?${params.toString()}`, {
    method: 'GET',
    headers
  });
  const payload = await gamesResp.json().catch(() => null);
  const games = Array.isArray(payload)
    ? payload
    : (Array.isArray(payload?.games) ? payload.games : []);
  const platformGames = dedupeCandidatesById(filterCandidatesByPlatform(games, platform));
  const exactGame = findExactTitleCandidate(platformGames, requestedTitle, platform) ||
    pickExactRequestedTitleCandidate(platformGames, requestedTitle) ||
    (platformGames.length === 1 ? platformGames[0] : null);
  if (!exactGame && platformGames.length > 1) {
    // WHY(LORA-PS2): The games endpoint is the backup resolver, but it still
    // must preserve platform-scoped ambiguity instead of enabling fallback.
    return {
      candidates: platformGames,
      source: 'backend_games_platform_pool_ambiguous',
      confidence: 0,
      cameFromSingleCandidate: false
    };
  }
  return exactGame?.id
    ? {
      candidate: exactGame,
      candidates: platformGames,
      source: 'backend_games_platform_exact',
      confidence: titleSimilarity(requestedTitle, exactGame.title),
      cameFromSingleCandidate: platformGames.length === 1
    }
    : null;
}

export async function resolveTitleAcrossPlatforms(backendUrl, headers = {}, title, limit = 10) {
  const requestedTitle = stripOriginalTitleQualifiers(title);
  if (!requestedTitle) return null;

  const resolveResp = await fetchWithRetry(`${backendUrl}/api/launchbox/resolve`, {
    method: 'POST',
    headers,
    body: JSON.stringify({
      title: requestedTitle,
      limit
    })
  });
  const resolveData = await resolveResp.json().catch(() => ({}));
  const resolvedOutcome = getPrimaryResolvedCandidate(resolveData);
  const resolvePool = getResolveCandidatePool(resolveData);
  const outcomePool = [
    ...(resolvedOutcome?.candidate ? [resolvedOutcome.candidate] : []),
    ...resolvePool
  ].filter(candidate => candidate?.id);
  const exactResolved = findExactTitleCandidate(outcomePool, requestedTitle) ||
    pickExactRequestedTitleCandidate(outcomePool, requestedTitle);

  if (exactResolved) {
    return {
      candidate: exactResolved,
      candidates: outcomePool,
      source: resolvedOutcome?.source || 'backend_resolve_cross_platform_exact',
      confidence: Number(exactResolved.confidence || resolvedOutcome?.confidence || 1),
      cameFromSingleCandidate: outcomePool.length === 1
    };
  }

  const params = new URLSearchParams({
    search: requestedTitle,
    limit: String(limit),
    exclude_lora_specialized: '1'
  });
  const gamesResp = await fetchWithRetry(`${backendUrl}/api/launchbox/games?${params.toString()}`, {
    method: 'GET',
    headers
  });
  const payload = await gamesResp.json().catch(() => null);
  const games = Array.isArray(payload)
    ? payload
    : (Array.isArray(payload?.games) ? payload.games : []);
  const exactGame = findExactTitleCandidate(games, requestedTitle) ||
    pickExactRequestedTitleCandidate(games, requestedTitle) ||
    (games.length === 1 ? games[0] : null);

  return exactGame?.id
    ? {
      candidate: exactGame,
      candidates: games,
      source: 'backend_games_cross_platform_exact',
      confidence: titleSimilarity(requestedTitle, exactGame.title),
      cameFromSingleCandidate: games.length === 1
    }
    : null;
}

export async function resolveFreshTitleCandidates(backendUrl, headers = {}, rawTitle = '', contextPlatform = null) {
  const aliasedTitle = normalizeBrowseTitleAlias(rawTitle);
  const preserveKnownTitle = normalizeTitleForMatch(aliasedTitle) === 'super mario bros';
  const parsed = preserveKnownTitle
    ? { title: aliasedTitle, platform: extractPlatformHintFromText(rawTitle) }
    : parseRequestedGame(rawTitle);
  const requestedTitle = normalizeBrowseTitleAlias(parsed.title || rawTitle);
  if (!normalizeTitleForMatch(requestedTitle)) return null;
  const platformHint = parsed.platform || contextPlatform || null;

  const resolveResp = await fetchWithRetry(`${backendUrl}/api/launchbox/resolve`, {
    method: 'POST',
    headers,
    body: JSON.stringify({
      title: requestedTitle,
      platform: platformHint || undefined,
      limit: 25
    })
  });
  const resolveData = await resolveResp.json().catch(() => ({}));
  const resolvedOutcome = getPrimaryResolvedCandidate(resolveData);
  let pool = dedupeCandidatesById([
    ...(resolvedOutcome?.candidate ? [resolvedOutcome.candidate] : []),
    ...getResolveCandidatePool(resolveData),
    ...flattenResolveSuggestions(resolveData?.suggestions)
  ]);

  if (platformHint) {
    const platformPool = filterCandidatesByPlatform(pool, platformHint);
    if (platformPool.length > 0) pool = platformPool;
  }

  if (pool.length <= 0) {
    const params = new URLSearchParams({
      search: requestedTitle,
      limit: '100',
      exclude_lora_specialized: '1'
    });
    if (platformHint) params.set('platform', platformHint);
    const gamesResp = await fetchWithRetry(`${backendUrl}/api/launchbox/games?${params.toString()}`, {
      method: 'GET',
      headers
    }, { attempts: 0, timeoutMs: 8000 });
    const payload = await gamesResp.json().catch(() => null);
    const games = Array.isArray(payload)
      ? payload
      : (Array.isArray(payload?.games) ? payload.games : []);
    pool = dedupeCandidatesById(platformHint ? filterCandidatesByPlatform(games, platformHint) : games);
  }

  const strong = strongTitleCandidates(pool, requestedTitle);
  return {
    requestedTitle,
    platformHint,
    candidates: pool,
    strongCandidates: strong,
    resolvedOutcome
  };
}

export async function resolveTitle(fragment = '', options = {}) {
  const rawText = String(fragment || '');
  const parsed = parseRequestedGame(rawText);
  const requestedTitle = normalizeBrowseTitleAlias(parsed.title || rawText);
  const platformHint = parsed.platform || options.platformHint || options.contextPlatform || null;

  const lastOffered = Array.isArray(options.lastOffered) ? options.lastOffered : [];
  const candidatePool = Array.isArray(options.candidatePool) ? options.candidatePool : [];
  const offeredMatch = findDominantLastOfferedCandidate(rawText, [...lastOffered, ...candidatePool], platformHint);
  if (offeredMatch?.candidate) {
    return {
      requestedTitle: offeredMatch.requestedTitle || requestedTitle,
      platformHint,
      candidates: dedupeCandidatesById([...lastOffered, ...candidatePool]),
      dominant: offeredMatch.candidate,
      confidence: offeredMatch.score,
      source: 'last_offered'
    };
  }

  if (!options.backendUrl) {
    const strong = strongTitleCandidates(candidatePool, requestedTitle);
    return {
      requestedTitle,
      platformHint,
      candidates: candidatePool,
      dominant: strong[0] || null,
      confidence: strong[0] ? titleSimilarity(requestedTitle, strong[0].title) : 0,
      source: 'candidate_pool'
    };
  }

  const resolved = platformHint
    ? await resolveTitleOnPlatform(options.backendUrl, options.headers || {}, requestedTitle, platformHint, options.limit || 10)
    : await resolveTitleAcrossPlatforms(options.backendUrl, options.headers || {}, requestedTitle, options.limit || 10);

  return {
    requestedTitle,
    platformHint,
    candidates: resolved?.candidates || [],
    dominant: resolved?.candidate || null,
    confidence: Number(resolved?.confidence || 0),
    source: resolved?.source || 'not_found'
  };
}
