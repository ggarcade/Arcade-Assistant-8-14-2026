// Shared LaunchBox platform resolver.
// The resolver reads live platform metadata instead of maintaining per-path alias maps.

const PLATFORM_METADATA_CACHE_TTL_MS = 60 * 60 * 1000;
const EMPTY_PLATFORM_METADATA = Object.freeze({ platforms: [], aliases: {} });
const EMPTY_PLATFORM_TEXT_MATCH = Object.freeze({ canonical: null, matchedText: null });
const PLATFORM_TEXT_STOPWORDS = new Set([
  'a', 'an', 'and', 'for', 'from', 'game', 'games', 'in', 'know', 'load', 'of', 'on',
  'ones', 'open', 'or', 'play', 'please', 'run', 'start', 'the', 'to', 'version', 'you'
]);
// WHY(DEWEY-GAMECUBE-CONTRACT-01): bare "GC" should not become a generated
// GameCube platform candidate; use GameCube/Game Cube/GCN for that lock.
const SHORT_PLATFORM_TERMS = new Set(['32x', 'ds', 'gb', 'n64', 'nes', 'ps1', 'ps2', 'ps3', 'ps4', 'ps5', 'psp', 'snes', 'wii']);
const BROWSE_ONLY_PLATFORM_TERMS = new Set(['pinball']);
let platformMetadataCache = null;
let platformMetadataCacheAt = 0;
let platformMetadataCacheUrl = null;

function cachedMetadataForUrl(fastapiUrl) {
  return platformMetadataCache && platformMetadataCacheUrl === fastapiUrl
    ? platformMetadataCache
    : EMPTY_PLATFORM_METADATA;
}

export function getCachedPlatformMetadata(fastapiUrl = platformMetadataCacheUrl) {
  if (!platformMetadataCache) return EMPTY_PLATFORM_METADATA;
  if (fastapiUrl && platformMetadataCacheUrl !== fastapiUrl) return EMPTY_PLATFORM_METADATA;
  return platformMetadataCache;
}

export function normalizePlatformKey(value) {
  return String(value || '').trim().toLowerCase().replace(/[^a-z0-9]+/g, '');
}

function platformTokens(value) {
  return String(value || '').trim().toLowerCase().match(/[a-z0-9]+/g) || [];
}

function escapeRegexLiteral(value) {
  return String(value || '').replace(/[.*+?^${}()|[\]\\]/g, '\\$&');
}

function platformTermPattern(term) {
  const escaped = String(term || '')
    .trim()
    .split(/\s+/)
    .filter(Boolean)
    .map(escapeRegexLiteral)
    .join('\\s+');
  return escaped ? new RegExp(`(^|[^a-z0-9])(${escaped})(?=$|[^a-z0-9])`, 'i') : null;
}

function metadataPlatformList(metadata) {
  return Array.isArray(metadata?.platforms)
    ? metadata.platforms.filter((platform) => typeof platform === 'string' && platform.trim())
    : [];
}

function metadataAliasMap(metadata) {
  return metadata?.aliases && typeof metadata.aliases === 'object' ? metadata.aliases : {};
}

function hasPlatformMetadata(metadata) {
  return metadataPlatformList(metadata).length > 0 || Object.keys(metadataAliasMap(metadata)).length > 0;
}

function platformExtractionTerms(metadata) {
  const aliases = metadataAliasMap(metadata);
  const platforms = metadataPlatformList(metadata);
  const termsByKey = new Map();

  for (const term of [...Object.keys(aliases), ...platforms]) {
    const trimmed = typeof term === 'string' ? term.trim() : '';
    if (!trimmed) continue;
    const key = trimmed.toLowerCase().replace(/\s+/g, ' ');
    if (!termsByKey.has(key)) {
      termsByKey.set(key, trimmed);
    }
  }

  return [...termsByKey.values()].sort((left, right) => {
    const leftTokens = platformTokens(left).length;
    const rightTokens = platformTokens(right).length;
    if (rightTokens !== leftTokens) return rightTokens - leftTokens;
    if (right.length !== left.length) return right.length - left.length;
    return left.localeCompare(right);
  });
}

function resolveTextPlatformMatch(matchText, metadata) {
  const resolved = resolvePlatform(matchText, metadata);
  return resolved.canonical && !resolved.ambiguous ? resolved.canonical : null;
}

function shouldSkipGeneratedTextCandidate(phrase) {
  const words = platformTokens(phrase);
  if (words.length <= 0) return true;
  if (!/[a-z]/i.test(phrase)) return true;
  if (words.every((word) => PLATFORM_TEXT_STOPWORDS.has(word))) return true;

  const key = normalizePlatformKey(phrase);
  if (/^\d+$/.test(key)) return true;
  if (words.length === 1 && words[0].length < 3 && !SHORT_PLATFORM_TERMS.has(words[0])) {
    return true;
  }
  return false;
}

function textPlatformCandidates(text) {
  const tokens = [...String(text || '').matchAll(/[a-z0-9]+/gi)].map((match) => ({
    text: match[0],
    start: match.index,
    end: match.index + match[0].length
  }));
  const candidates = [];
  const seen = new Set();
  const maxTokens = 5;

  for (let startIndex = 0; startIndex < tokens.length; startIndex += 1) {
    for (let tokenCount = Math.min(maxTokens, tokens.length - startIndex); tokenCount >= 1; tokenCount -= 1) {
      const slice = tokens.slice(startIndex, startIndex + tokenCount);
      const phrase = slice.map((token) => token.text).join(' ');
      const key = `${startIndex}:${tokenCount}:${normalizePlatformKey(phrase)}`;
      if (seen.has(key) || shouldSkipGeneratedTextCandidate(phrase)) continue;
      seen.add(key);
      candidates.push({
        phrase,
        matchedText: String(text || '').slice(slice[0].start, slice[slice.length - 1].end),
        tokenCount,
        length: phrase.length
      });
    }
  }

  return candidates.sort((left, right) => {
    if (right.tokenCount !== left.tokenCount) return right.tokenCount - left.tokenCount;
    if (right.length !== left.length) return right.length - left.length;
    return left.phrase.localeCompare(right.phrase);
  });
}

export function platformCandidateKeys(platform) {
  const tokens = platformTokens(platform);
  const keys = [normalizePlatformKey(platform)];

  if (tokens.length > 1) {
    // Derive shortcuts like SNES from live canonical names instead of pinning another target map.
    keys.push(tokens.map((token) => token[0]).join(''));
  }

  const playstationMatch = String(platform || '').match(/\bplaystation\s*(\d+)\b/i);
  if (playstationMatch) {
    // Spoken PlayStation shorthand is PS2/PS3, while the library stores full Sony Playstation names.
    keys.push(`ps${playstationMatch[1]}`);
    keys.push(`playstation${playstationMatch[1]}`);
  }

  return [...new Set(keys.filter(Boolean))];
}

function rankPlatformCandidate(inputKey, platform) {
  const platformKey = normalizePlatformKey(platform);
  const exactGeneratedKey = platformCandidateKeys(platform).includes(inputKey) ? 0 : 1;
  // Prefer the main library over specialized gun-game collections when a spoken term is ambiguous.
  const gunPenalty = /\bgun games\b/i.test(platform) ? 1 : 0;
  // "Pinball FX" is spoken without the numeric suffix; choose the newest live suffix instead of FX2.
  const trailingNumber = Number.parseInt((platformKey.match(/(\d+)$/) || [])[1] || '0', 10);
  return [exactGeneratedKey, gunPenalty, -trailingNumber, platform.length, platform.toLowerCase()];
}

function isGunGamePlatform(platform) {
  return /\bgun games\b/i.test(platform);
}

export function comparePlatformCandidates(inputKey, left, right) {
  const leftRank = rankPlatformCandidate(inputKey, left);
  const rightRank = rankPlatformCandidate(inputKey, right);
  for (let index = 0; index < leftRank.length; index += 1) {
    if (leftRank[index] < rightRank[index]) return -1;
    if (leftRank[index] > rightRank[index]) return 1;
  }
  return 0;
}

function canonicalFromPlatformList(candidate, platforms) {
  const candidateKey = normalizePlatformKey(candidate);
  if (!candidateKey) return null;
  return platforms.find((platform) => normalizePlatformKey(platform) === candidateKey) || null;
}

function distinctRankedCandidates(inputKey, candidates = [], platforms = []) {
  const seen = new Set();
  const canonicalCandidates = [];

  for (const candidate of candidates) {
    const canonical = canonicalFromPlatformList(candidate, platforms);
    const candidateKey = normalizePlatformKey(canonical);
    if (!canonical || seen.has(candidateKey)) continue;
    seen.add(candidateKey);
    canonicalCandidates.push(canonical);
  }

  return canonicalCandidates.sort((left, right) => comparePlatformCandidates(inputKey, left, right));
}

function preferPrimaryLibraryCandidates(candidates = []) {
  const primaryCandidates = candidates.filter((candidate) => !isGunGamePlatform(candidate));
  // A spoken short name like "Genesis" should mean Sega Genesis when the only other hit is a specialized gun-game collection.
  return primaryCandidates.length > 0 ? primaryCandidates : candidates;
}

export async function getPlatformMetadata(fastapiUrl) {
  const now = Date.now();
  if (
    platformMetadataCache &&
    platformMetadataCacheUrl === fastapiUrl &&
    (now - platformMetadataCacheAt) < PLATFORM_METADATA_CACHE_TTL_MS
  ) {
    return platformMetadataCache;
  }

  if (!fastapiUrl) {
    console.warn('[Platform Resolver] Cannot refresh platform metadata before FastAPI URL is configured');
    return cachedMetadataForUrl(fastapiUrl);
  }

  try {
    const platformsResponse = await fetch(`${fastapiUrl}/api/launchbox/platforms`);
    if (!platformsResponse.ok) {
      throw new Error(`platforms_status=${platformsResponse.status}`);
    }

    const platformsPayload = await platformsResponse.json();
    if (!Array.isArray(platformsPayload)) {
      throw new Error('platforms_payload_not_array');
    }

    let aliases = {};
    try {
      // Backend /platform-aliases is the live alias contract shared by count and launch paths.
      const aliasesResponse = await fetch(`${fastapiUrl}/api/launchbox/platform-aliases`);
      if (aliasesResponse.ok) {
        const aliasesPayload = await aliasesResponse.json();
        aliases = aliasesPayload && typeof aliasesPayload === 'object' ? aliasesPayload : {};
      } else {
        console.warn('[Platform Resolver] Platform alias metadata refresh failed:', `status=${aliasesResponse.status}`);
      }
    } catch (error) {
      console.warn('[Platform Resolver] Platform alias metadata refresh failed:', error.message);
    }

    platformMetadataCache = {
      platforms: platformsPayload.filter((platform) => typeof platform === 'string' && platform.trim()),
      aliases
    };
    platformMetadataCacheAt = now;
    // Cache is tied to the backend URL so tests and cabinet profile switches cannot reuse stale metadata.
    platformMetadataCacheUrl = fastapiUrl;
    return platformMetadataCache;
  } catch (error) {
    console.warn('[Platform Resolver] Platform metadata refresh failed:', error.message);
    return cachedMetadataForUrl(fastapiUrl);
  }
}

export function extractPlatformFromText(text, metadata = getCachedPlatformMetadata()) {
  const source = String(text || '');
  if (!source.trim()) return EMPTY_PLATFORM_TEXT_MATCH;

  if (!hasPlatformMetadata(metadata)) {
    // Synchronous launch parsing cannot fetch. Cold starts degrade to "no platform hint".
    console.debug('[Platform Resolver] Platform text extraction skipped because no platform metadata is cached');
    return EMPTY_PLATFORM_TEXT_MATCH;
  }

  for (const term of platformExtractionTerms(metadata)) {
    const pattern = platformTermPattern(term);
    const match = pattern ? source.match(pattern) : null;
    if (!match?.[2]) continue;

    const canonical = resolveTextPlatformMatch(match[2], metadata);
    if (canonical) {
      return { canonical, matchedText: match[2] };
    }
  }

  for (const candidate of textPlatformCandidates(source)) {
    const canonical = resolveTextPlatformMatch(candidate.phrase, metadata);
    if (canonical) {
      return { canonical, matchedText: candidate.matchedText };
    }
  }

  return EMPTY_PLATFORM_TEXT_MATCH;
}

export function resolvePlatform(requestedPlatform, metadata) {
  const requested = String(requestedPlatform || '').trim();
  const requestedKey = normalizePlatformKey(requested);
  const platforms = Array.isArray(metadata?.platforms)
    ? metadata.platforms.filter((platform) => typeof platform === 'string' && platform.trim())
    : [];
  const aliases = metadata?.aliases && typeof metadata.aliases === 'object' ? metadata.aliases : {};

  if (!requestedKey || requestedKey === 'all') {
    return { canonical: null, candidates: [], ambiguous: false };
  }
  if (BROWSE_ONLY_PLATFORM_TERMS.has(requestedKey)) {
    // WHY(LORA-PINBALL-FX): bare "pinball" means browse/search tables, not
    // a platform lock to Pinball FX2/FX3 or another pinball implementation.
    return { canonical: null, candidates: [], ambiguous: false };
  }

  const exactPlatform = platforms.find((platform) => normalizePlatformKey(platform) === requestedKey);
  if (exactPlatform) {
    return { canonical: exactPlatform, candidates: [exactPlatform], ambiguous: false };
  }

  const aliasGroupMatches = Object.entries(aliases)
    .filter(([alias]) => normalizePlatformKey(alias) === requestedKey)
    .flatMap(([, candidates]) => Array.isArray(candidates) ? candidates : []);
  const aliasCandidates = distinctRankedCandidates(requestedKey, aliasGroupMatches, platforms);
  if (aliasCandidates.length > 0) {
    return {
      canonical: aliasCandidates[0],
      candidates: aliasCandidates,
      ambiguous: aliasCandidates.length > 1
    };
  }

  const generatedCandidates = distinctRankedCandidates(
    requestedKey,
    platforms.filter((platform) => platformCandidateKeys(platform).includes(requestedKey)),
    platforms
  );
  if (generatedCandidates.length > 0) {
    return {
      canonical: generatedCandidates[0],
      candidates: generatedCandidates,
      ambiguous: generatedCandidates.length > 1
    };
  }

  const partialCandidates = preferPrimaryLibraryCandidates(distinctRankedCandidates(
    requestedKey,
    platforms.filter((platform) => {
      const platformKey = normalizePlatformKey(platform);
      return platformKey.startsWith(requestedKey) || platformKey.endsWith(requestedKey);
    }),
    platforms
  ));
  if (partialCandidates.length > 0) {
    return {
      canonical: partialCandidates[0],
      candidates: partialCandidates,
      ambiguous: partialCandidates.length > 1
    };
  }

  return { canonical: null, candidates: [], ambiguous: false };
}

export function resolveCanonicalPlatformFromLiveData(requestedPlatform, metadata) {
  return resolvePlatform(requestedPlatform, metadata).canonical || undefined;
}

export async function resolvePlatformLive(requestedPlatform, fastapiUrl) {
  const metadata = await getPlatformMetadata(fastapiUrl);
  return resolvePlatform(requestedPlatform, metadata);
}

export async function normalizePlatformName(platform, fastapiUrl) {
  if (!platform) return undefined;
  const requested = String(platform).trim();
  if (!requested) return undefined;

  const metadata = await getPlatformMetadata(fastapiUrl);
  const resolved = resolvePlatform(requested, metadata);
  if (resolved.canonical) {
    if (resolved.canonical !== requested) {
      console.debug('[Platform Resolver] Normalized platform filter:', { requested, canonical: resolved.canonical });
    }
    return resolved.canonical;
  }

  if (metadata.platforms.length > 0) {
    console.info('[Platform Resolver] Unknown platform filter left raw so backend returns an empty set:', { requested });
  }
  return requested;
}
