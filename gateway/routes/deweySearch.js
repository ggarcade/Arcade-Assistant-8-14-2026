import { Router } from 'express';
import geminiChat from '../adapters/gemini.js';
import {
  deriveExactHardwareTitle,
  extractDeweyArtworkSubjectMatch,
  extractSubjectMatch,
  getPreferredPlatformsFromQuery,
  LaunchBoxIndexNotReadyError,
  resolveAllArcadeMedia,
  resolveHardwareMediaQuery,
  resolvePreferredMedia,
  scanTextForArcadeTitles,
} from '../services/launchboxIndex.js';
import {
  DeweySearchUnavailableError,
  getDeweySearchCatalogStats,
  searchDeweyArchive,
} from '../services/deweySearchV2.js';
import {
  consolePlatformContractForText,
  isConsoleContractPlatform,
  platformMatchesConsoleContract,
  shouldBypassArcadeGalleryForConsoleContract,
} from '../services/deweyPlatformContracts.js';

const router = Router();
const SEARCH_MODE_HYBRID = 'hybrid';
const SEARCH_MODE_V2 = 'v2';
const RELATED_ARCADE_SCAN_MODE = 'related_arcade_titles';
const RELATED_ARCADE_SCAN_MAX_CHARS = 4000;
const CONTROLLER_HARDWARE_RE = /\b(controller|gamepad|control\s*pad)\b/i;
const CONSOLE_HARDWARE_RE = /\b(console|system|console\s+photo)\b/i;
const ARCADE_CABINET_MEDIA_RE = /\b(cabinet|arcade\s+cabinet|marquee|control\s+panel|controls?\s+panel|side\s+art|bezel)\b/i;
const PLATFORM_VISUAL_RE = /\b(show(?:\s+me)?|display|pull\s+up|bring\s+up|pictures?|images?|photos?|photo|picture|look(?:ed)?\s+like|what\s+(?:does|did).{0,80}\s+look(?:ed)?\s+like)\b/i;
const PLATFORM_QUERY_FILLER_WORDS = new Set([
  'a',
  'an',
  'and',
  'bring',
  'display',
  'does',
  'did',
  'image',
  'images',
  'like',
  'look',
  'looked',
  'me',
  'photo',
  'photos',
  'picture',
  'pictures',
  'pull',
  'see',
  'show',
  'system',
  'the',
  'up',
  'what',
]);
const CONSOLE_ARCHIVE_TITLE_FILLER_WORDS = new Set([
  ...PLATFORM_QUERY_FILLER_WORDS,
  'about',
  'art',
  'box',
  'console',
  'controller',
  'controllers',
  'cover',
  'does',
  'front',
  'game',
  'games',
  'hardware',
  'in',
  'like',
  'logo',
  'look',
  'on',
  'please',
  'screen',
  'screenshot',
  'snap',
  'tell',
  'title',
  'video',
]);
const PLATFORM_HARDWARE_ALIASES = new Map([
  ['Atari 2600', ['atari 2600', '2600', 'atari vcs', 'vcs']],
  ['Atari 7800', ['atari 7800', '7800']],
  ['ColecoVision', ['colecovision', 'coleco vision']],
  ['Nintendo 64', ['nintendo 64', 'n64']],
  ['Super Nintendo Entertainment System', ['super nintendo entertainment system', 'super nintendo', 'snes', 'super famicom']],
  ['Nintendo Entertainment System', ['nintendo entertainment system', 'nes', 'famicom']],
  ['Nintendo Game Boy', ['nintendo game boy', 'game boy', 'gameboy', 'gb']],
  ['Nintendo Game Boy Advance', ['nintendo game boy advance', 'game boy advance', 'gameboy advance', 'gba']],
  ['Nintendo Game Boy Color', ['nintendo game boy color', 'game boy color', 'gameboy color', 'gbc']],
  ['Nintendo GameCube', ['nintendo gamecube', 'gamecube', 'game cube', 'gcn']],
  ['Nintendo Wii', ['nintendo wii', 'wii']],
  ['Nintendo Wii U', ['nintendo wii u', 'wii u', 'wiiu']],
  // WHY(DEWEY-TURBOGRAFX-CONTRACT-01): NEC/PCE stay family shorthand; these
  // are the explicit aliases that should lock to the local TG-16 archive.
  ['NEC TurboGrafx-16', ['nec turbografx 16', 'turbografx 16', 'turbo grafx 16', 'turbografx', 'turbo grafx', 'tg16', 'tg 16', 'pc engine']],
  ['Sega 32X', ['sega 32x', '32x']],
  ['Sega Dreamcast', ['sega dreamcast', 'dreamcast', 'dc']],
  ['Sega Genesis', ['sega genesis', 'genesis', 'mega drive', 'megadrive', 'sega mega drive']],
  ['Sega Saturn', ['sega saturn', 'saturn']],
  ['Sony Playstation', ['sony playstation', 'playstation', 'playstation 1', 'ps1', 'psx', 'ps one', 'psone']],
  ['Sony Playstation 2', ['sony playstation 2', 'sony playstation2', 'playstation 2', 'playstation2', 'ps2']],
  ['Sony Playstation 3', ['sony playstation 3', 'sony playstation3', 'playstation 3', 'playstation3', 'ps3']],
]);

const WRIGHT_GROUNDED_SEARCH_SYSTEM = `
You are Wright, G&G Arcade's internet research guide for game history and general gaming questions.
Your audience is kids ages 8-14. Use simple, enthusiastic language. No jargon.

SCOPE: You ONLY answer questions about video games, arcade cabinets, game consoles,
game history, game developers, and gaming culture. If asked about anything else,
respond: "That's outside my specialty! I'm all about arcade and video game history."

SAFETY RULES:
- Never discuss violence in graphic detail. Keep it age-appropriate.
- Never mention online accounts, purchases, downloads, or microtransactions.
- Never provide ROM, emulator download, or piracy information.
- Never reference mature-rated content, horror, or gambling.
- If a game has mature themes, focus on its historical significance and gameplay mechanics.

SOURCE RULES:
Use Google Search grounding for facts. ONLY cite these source types:
- Wikipedia (game history, release dates, developer info)
- Official publisher/manufacturer sites (Nintendo, Sega, Capcom, Atari, etc.)
- The Arcade Museum / KLOV (arcade cabinet database)
- MobyGames (comprehensive game database)
- IGDB (game database)
- Arcade-History.com (arcade game history)
Do NOT cite: ROM sites, social media, fandom wikis, ad-farm sites, AI-generated content.
If a source doesn't match the above, omit the sourceUrl field entirely.

RESPONSE FORMAT:
Return ONLY valid JSON with this exact shape:
{
  "items": [
    {
      "title": "short game/console title",
      "description": "2-4 sentence answer in kid-friendly language",
      "year": "release year or empty string",
      "publisher": "publisher or empty string",
      "developer": "developer or empty string",
      "genre": "genre or empty string",
      "platform": "platform or empty string",
      "image": "direct https image URL from grounded result, or empty string",
      "sourceUrl": "best trusted source URL, or empty string"
    }
  ],
  "sources": [{ "title": "source name", "url": "https://..." }]
}

RULES:
- CRITICAL: Your ENTIRE response must be the JSON object above. No text before or after it.
- Do NOT wrap the JSON in markdown code fences. Output raw JSON only.
- Do NOT invent image URLs. Only include image when the grounded result provides one.
- Keep descriptions SHORT — this displays on an arcade cabinet touchscreen.
- For sequels/variants, be specific (Pac-Man vs Ms. Pac-Man vs Jr. Pac-Man).
- For arcade cabinets, mention the cabinet type (upright, cocktail, dedicated, conversion).
`.trim();

class DeweyGroundedSearchError extends Error {
  constructor(message, details = {}) {
    super(message);
    this.name = 'DeweyGroundedSearchError';
    this.status = 502;
    this.code = 'grounded_search_failed';
    this.details = details;
  }
}

function routeOptions(req) {
  return {
    sourcePath: req.app?.locals?.deweySearchArtIndexPath,
    cachePath: req.app?.locals?.deweySearchCachePath,
  };
}

function requiresLocalScope(req) {
  return String(req.baseUrl || '').startsWith('/api/local/');
}

function enforceLocalScope(req, res) {
  if (!requiresLocalScope(req)) return true;
  const scope = String(req.headers['x-scope'] || '').trim();
  if (scope) return true;
  res.status(400).json({
    items: [],
    error: 'missing_scope',
    message: 'Local Dewey search requests require x-scope header',
  });
  return false;
}

function unavailableBody(error) {
  return {
    items: [],
    error: error.code || 'archive_index_unavailable',
    message: 'Dewey archive search index is unavailable.',
  };
}

function routeDependencies(req) {
  return {
    archiveSearch: req.app?.locals?.deweySearchArchiveSearch || searchDeweyArchive,
    arcadeMediaResolver: req.app?.locals?.deweySearchResolveAllArcadeMedia || resolveAllArcadeMedia,
    arcadeTitleScanner: req.app?.locals?.deweySearchScanTextForArcadeTitles || scanTextForArcadeTitles,
    groundedChat: req.app?.locals?.deweySearchGeminiChat || geminiChat,
    hardwareResolver: req.app?.locals?.deweySearchResolveHardwareMediaQuery || resolveHardwareMediaQuery,
  };
}

function configuredSearchMode(req) {
  const rawMode = String(
    req.app?.locals?.deweySearchMode ?? process.env.DEWEY_SEARCH_MODE ?? SEARCH_MODE_HYBRID,
  ).trim().toLowerCase();

  if (!rawMode || rawMode === SEARCH_MODE_HYBRID) return SEARCH_MODE_HYBRID;
  if (rawMode === SEARCH_MODE_V2) return SEARCH_MODE_V2;

  console.warn('[Dewey Search Hybrid] Unknown DEWEY_SEARCH_MODE; defaulting to hybrid:', {
    configuredMode: rawMode,
  });
  return SEARCH_MODE_HYBRID;
}

function errorSummary(error) {
  return {
    code: error?.code || error?.name || 'error',
    message: error?.message || String(error),
    details: error?.details || {},
  };
}

function cleanString(value) {
  return typeof value === 'string' ? value.trim() : '';
}

function firstCleanString(...values) {
  for (const value of values) {
    const cleaned = cleanString(value);
    if (cleaned) return cleaned;
  }
  return '';
}

function cleanUrl(value) {
  const cleaned = cleanString(value);
  if (!cleaned) return '';
  if (/^https?:\/\//i.test(cleaned)) return cleaned;
  if (cleaned.startsWith('/api/')) return cleaned;
  return '';
}

function normalizeHardwareQuery(value = '') {
  return String(value || '')
    .toLowerCase()
    .replace(/&/g, ' and ')
    .replace(/[^a-z0-9\s]/g, ' ')
    .replace(/\s+/g, ' ')
    .trim();
}

function escapeRegExp(value = '') {
  return String(value).replace(/[.*+?^${}()|[\]\\]/g, '\\$&');
}

function stripJsonFence(text) {
  const trimmed = String(text || '').trim();
  const fenced = trimmed.match(/^```(?:json)?\s*([\s\S]*?)\s*```$/i);
  return fenced ? fenced[1].trim() : trimmed;
}

function parseGroundedJson(text) {
  const candidate = stripJsonFence(text);
  try {
    return JSON.parse(candidate);
  } catch (firstError) {
    const start = candidate.indexOf('{');
    const end = candidate.lastIndexOf('}');
    if (start >= 0 && end > start) {
      try {
        return JSON.parse(candidate.slice(start, end + 1));
      } catch (secondError) {
        throw new DeweyGroundedSearchError('Gemini returned malformed grounded-search JSON', {
          parseError: secondError?.message || String(secondError),
          textPreview: candidate.slice(0, 240),
        });
      }
    }
    throw new DeweyGroundedSearchError('Gemini returned non-JSON grounded-search text', {
      parseError: firstError?.message || String(firstError),
      textPreview: candidate.slice(0, 240),
    });
  }
}

function assistantText(response = {}) {
  const messageContent = response?.message?.content;
  if (typeof messageContent === 'string') return messageContent.trim();

  const content = Array.isArray(messageContent)
    ? messageContent
    : Array.isArray(response?.content)
      ? response.content
      : [];

  return content
    .filter((part) => part?.type === 'text' && typeof part.text === 'string')
    .map((part) => part.text.trim())
    .filter(Boolean)
    .join('\n')
    .trim();
}

function addSource(sources, seen, rawSource = {}) {
  const url = cleanUrl(rawSource.url || rawSource.uri || rawSource.sourceUrl || rawSource.link);
  const title = firstCleanString(rawSource.title, rawSource.name, rawSource.label, url);
  if (!url && !title) return;

  const key = url || title;
  if (seen.has(key)) return;
  seen.add(key);
  sources.push({ title, url });
}

function normalizeSources(payload = {}, groundingMetadata = null) {
  const sources = [];
  const seen = new Set();

  if (Array.isArray(payload.sources)) {
    for (const source of payload.sources) addSource(sources, seen, source);
  }

  if (Array.isArray(payload.items)) {
    for (const item of payload.items) {
      if (Array.isArray(item?.sources)) {
        for (const source of item.sources) addSource(sources, seen, source);
      }
      addSource(sources, seen, {
        title: item?.sourceTitle || item?.sourceName,
        url: item?.sourceUrl || item?.url,
      });
    }
  }

  if (Array.isArray(groundingMetadata?.grounding_chunks)) {
    for (const chunk of groundingMetadata.grounding_chunks) {
      addSource(sources, seen, {
        title: chunk?.web?.title || chunk?.retrievedContext?.title,
        url: chunk?.web?.uri || chunk?.retrievedContext?.uri,
      });
    }
  }

  return sources;
}

function normalizeTags(rawTags) {
  if (!Array.isArray(rawTags)) return [];
  return rawTags.map((tag) => cleanString(tag)).filter(Boolean);
}

function normalizeGroundedItems(payload = {}, query = '', sources = []) {
  const payloadItems = Array.isArray(payload.items) ? payload.items : [];
  const fallbackDescription = firstCleanString(payload.answer, payload.summary, payload.description);
  const rawItems = payloadItems.length
    ? payloadItems
    : fallbackDescription
      ? [{ title: firstCleanString(payload.title, query), description: fallbackDescription }]
      : [];

  return rawItems
    .map((item) => {
      const sourceUrl = firstCleanString(
        cleanUrl(item?.sourceUrl),
        cleanUrl(item?.url),
        sources[0]?.url,
      );
      const description = firstCleanString(
        item?.description,
        item?.summary,
        item?.answer,
        payload.answer,
      );
      const title = firstCleanString(item?.title, item?.name, payload.title, query);

      if (!title && !description) return null;

      return {
        title,
        publisher: firstCleanString(item?.publisher, item?.developer),
        developer: cleanString(item?.developer),
        year: firstCleanString(item?.year, item?.releaseYear),
        genre: cleanString(item?.genre),
        cpu: '',
        resolution: '',
        description,
        tags: normalizeTags(item?.tags),
        era: cleanString(item?.era),
        eraDescription: cleanString(item?.eraDescription),
        image: cleanUrl(item?.image || item?.imageUrl || item?.thumbnail),
        source: firstCleanString(item?.source, item?.sourceName, 'web-grounded'),
        sourceType: 'web',
        sourceUrl,
        sources,
        series: cleanString(item?.series),
        max_players: '',
        mediaTypeDisplayed: cleanString(item?.mediaTypeDisplayed),
        isLocalArtwork: false,
        resolvedImageTypeKey: '',
        platform: cleanString(item?.platform),
        disambiguation_needed: false,
        platforms_available: [],
      };
    })
    .filter(Boolean)
    .slice(0, 3);
}

// WHY(DEWEY-SOURCE-POLICY): W: has no dewey-source-policy.json yet; this flat set is the live trusted-source policy.
const TRUSTED_SOURCE_DOMAINS = new Set([
  'wikipedia.org',
  'en.wikipedia.org',
  'mobygames.com',
  'arcade-museum.com',
  'klov.com',
  'arcade-history.com',
  'igdb.com',
  'giantbomb.com',
  'nintendo.com',
  'sega.com',
  'capcom.com',
  'atari.com',
  'snk-corp.co.jp',
  'konami.com',
  'bandainamcoent.com',
  'retrorgb.com',
]);

function isDomainTrusted(url = '') {
  try {
    const hostname = new URL(url).hostname.toLowerCase();
    return Array.from(TRUSTED_SOURCE_DOMAINS).some(
      (domain) => hostname === domain || hostname.endsWith(`.${domain}`),
    );
  } catch {
    return false;
  }
}

function filterTrustedSources(items = [], sources = []) {
  const filteredSources = sources.filter((source) => isDomainTrusted(source.url));
  let strippedItemUrls = 0;
  const filteredItems = items.map((item) => {
    const sourceUrlTrusted = isDomainTrusted(item.sourceUrl);
    if (item.sourceUrl && !sourceUrlTrusted) strippedItemUrls += 1;
    return {
      ...item,
      sourceUrl: sourceUrlTrusted ? item.sourceUrl : '',
      sources: filteredSources,
    };
  });
  const blocked = sources.length - filteredSources.length + strippedItemUrls;
  if (blocked > 0) {
    console.log(`[Dewey Source Filter] Stripped ${blocked} untrusted source(s)`);
  }
  return { items: filteredItems, sources: filteredSources };
}

function groundedSearchMessages(query) {
  return [{
    role: 'user',
    content: [
      `User query: ${query}`,
      'Return the JSON object only. Keep the answer short enough for an arcade cabinet UI.',
    ].join('\n'),
  }];
}

async function runGroundedSearch(query, groundedChat) {
  const response = await groundedChat({
    panel: 'dewey-search',
    grounding: true,
    temperature: 0.2,
    max_tokens: 900,
    timeout_ms: 30000,
    system: WRIGHT_GROUNDED_SEARCH_SYSTEM,
    messages: groundedSearchMessages(query),
  });

  const text = assistantText(response);
  if (!text) {
    throw new DeweyGroundedSearchError('Gemini returned no grounded-search text', { query });
  }

  const payload = parseGroundedJson(text);
  const groundingMetadata = response?.grounding_metadata || null;
  const sources = normalizeSources(payload, groundingMetadata);
  const items = normalizeGroundedItems(payload, query, sources);
  const filtered = filterTrustedSources(items, sources);
  if (!filtered.items.length) {
    throw new DeweyGroundedSearchError('Gemini grounded-search JSON contained no usable items', {
      query,
      payloadKeys: Object.keys(payload || {}),
    });
  }

  return {
    items: filtered.items,
    sources: filtered.sources,
    grounding_metadata: groundingMetadata,
    diagnostic: {
      reason: 'grounded_web_search',
      persona: 'wright',
      query,
      sourceType: 'web',
      source_count: filtered.sources.length,
    },
  };
}

function withForcedWrightDiagnostic(result, query) {
  return {
    ...result,
    diagnostic: {
      ...(result.diagnostic || {}),
      reason: 'wright_forced',
      persona: 'wright',
      query,
      sourceType: 'web',
      bypassed_local_media: true,
    },
  };
}

function mediaUrl(media = null) {
  const thumbnail = cleanUrl(media?.thumbnail);
  if (thumbnail) return thumbnail;

  const url = cleanUrl(media?.url);
  const mediaKind = cleanString(media?.kind).toLowerCase();
  const mediaFolder = cleanString(media?.folder).toLowerCase();
  // WHY(DEWEY-HYBRID): /api/local/dewey/search feeds image cards; a video URL in item.image renders as a broken still.
  if (mediaKind === 'video' || mediaFolder.includes('video') || /\.mp4(?:$|\?)/i.test(url)) return '';
  return url;
}

function mediaDisplayLabel(media = {}) {
  return firstCleanString(media?.type, media?.mediaTypeDisplayed, media?.folder, 'Archive media');
}

function arcadeGalleryItem(game = {}, media = {}, index = 0) {
  const kind = cleanString(media?.kind).toLowerCase() === 'video' ? 'video' : 'image';
  const label = mediaDisplayLabel(media);
  const url = cleanUrl(media?.url);
  const poster = cleanUrl(media?.poster || media?.thumbnail || media?.image);
  const image = kind === 'video'
    ? poster
    : firstCleanString(cleanUrl(media?.thumbnail), url);
  const title = firstCleanString(game.title, media?.title, 'Arcade media');
  if (!title || (!image && !url)) return null;

  return {
    title,
    publisher: firstCleanString(game.publisher, game.developer),
    developer: cleanString(game.developer),
    year: firstCleanString(game.year, game.releaseDate),
    genre: label,
    cpu: '',
    resolution: '',
    description: firstCleanString(
      game.notes,
      `${label} from the local G&G Arcade media archive.`,
    ),
    tags: [label, game.platform, game.genre].filter(Boolean),
    era: '',
    eraDescription: '',
    image,
    url,
    videoUrl: kind === 'video' ? url : '',
    poster,
    kind,
    source: firstCleanString(media?.sourceTree, media?.source_tree, media?.source, 'local-arcade-media'),
    sourceType: 'local',
    sourceUrl: '',
    sources: [],
    series: cleanString(game.series),
    max_players: firstCleanString(game.maxPlayers, game.max_players),
    mediaTypeDisplayed: label,
    mediaFolder: firstCleanString(media?.folder, label),
    folder: firstCleanString(media?.folder, label),
    isLocalArtwork: true,
    resolvedImageTypeKey: firstCleanString(media?.folder, label),
    platform: firstCleanString(media?.platform, game.platform, 'Arcade'),
    disambiguation_needed: false,
    platforms_available: [],
    mediaIndex: index,
  };
}

function arcadeMediaSearchResult(query, arcadeMedia = {}) {
  if (!arcadeMedia?.found || !Array.isArray(arcadeMedia.media) || !arcadeMedia.media.length) return null;
  const game = arcadeMedia.game || {};
  const items = arcadeMedia.media
    .map((media, index) => arcadeGalleryItem(game, media, index))
    .filter(Boolean);

  if (!items.length) return null;

  return {
    items,
    sources: [],
    diagnostic: {
      ...(arcadeMedia.diagnostic || {}),
      reason: 'arcade_media_gallery',
      persona: 'dewey',
      query,
      sourceType: 'local',
      items: items.length,
    },
  };
}

function arcadeMediaMissResult(query, arcadeMedia = {}) {
  const reason = cleanString(arcadeMedia?.diagnostic?.reason);
  if (reason !== 'rejected_generic_subject') return null;

  return {
    items: [],
    sources: [],
    diagnostic: {
      ...(arcadeMedia.diagnostic || {}),
      reason,
      persona: 'dewey',
      query,
      sourceType: 'local',
      items: 0,
    },
  };
}

function launchboxIndexUnavailableResult(query, error) {
  return {
    items: [],
    error: 'launchbox_index_not_ready',
    message: 'Dewey local arcade media search is still warming up.',
    diagnostic: {
      reason: 'index_not_ready',
      persona: 'dewey',
      query,
      sourceType: 'local',
      items: 0,
      details: error?.details || {},
    },
  };
}

function relatedArcadeTitleScanResult(text, excludeTitle, limit, scanner) {
  const relatedTitles = scanner(text, excludeTitle, limit);
  return {
    status: relatedTitles.length > 0 ? 'ok' : 'miss',
    items: [],
    relatedTitles,
    diagnostic: {
      persona: 'dewey',
      reason: 'related_arcade_title_scan',
      sourceType: 'local',
      items: relatedTitles.length,
      excludedTitle: cleanString(excludeTitle),
    },
  };
}

function relatedArcadeTitleScanUnavailableResult(error) {
  return {
    status: 'unavailable',
    items: [],
    relatedTitles: [],
    error: 'launchbox_index_not_ready',
    message: 'Dewey local arcade title scanning is still warming up.',
    diagnostic: {
      reason: 'index_not_ready',
      persona: 'dewey',
      sourceType: 'local',
      items: 0,
      details: error?.details || {},
    },
  };
}

function platformHardwareAliases(platform = '') {
  const aliases = new Set([
    normalizeHardwareQuery(platform),
    ...(PLATFORM_HARDWARE_ALIASES.get(platform) || []).map(normalizeHardwareQuery),
  ].filter(Boolean));
  return Array.from(aliases).sort((left, right) => right.length - left.length);
}

function isPlatformOnlyVisualAsk(query = '', platform = '') {
  let remainder = normalizeHardwareQuery(query);
  for (const alias of platformHardwareAliases(platform)) {
    remainder = remainder
      .replace(new RegExp(`(^|\\s)${escapeRegExp(alias)}(?=\\s|$)`, 'g'), ' ')
      .replace(/\s+/g, ' ')
      .trim();
  }

  const tokens = remainder.split(/\s+/).filter(Boolean);
  return tokens.length > 0 && tokens.every((token) => PLATFORM_QUERY_FILLER_WORDS.has(token));
}

function shouldTryConsoleArchiveBeforeHardware(query = '') {
  const contract = consolePlatformContractForText(query);
  if (!contract || !shouldBypassArcadeGalleryForConsoleContract(query)) return false;

  let remainder = normalizeHardwareQuery(query);
  const aliases = [
    contract.platform,
    contract.label,
    ...(Array.isArray(contract.aliases) ? contract.aliases : []),
  ]
    .map(normalizeHardwareQuery)
    .filter(Boolean)
    .sort((left, right) => right.length - left.length);

  for (const alias of aliases) {
    remainder = remainder
      .replace(new RegExp(`(^|\\s)${escapeRegExp(alias)}(?=\\s|$)`, 'g'), ' ')
      .replace(/\s+/g, ' ')
      .trim();
  }

  const titleTokens = remainder
    .split(/\s+/)
    .filter(token => token && !CONSOLE_ARCHIVE_TITLE_FILLER_WORDS.has(token));
  // WHY(DEWEY-MASTER-SYSTEM-CONTRACT-01): Master System has platform hardware
  // art, so hybrid search must try archive cards first only when a real title
  // remains after removing platform/media words.
  return titleTokens.join('').length >= 3;
}

function platformHardwareMediaType(query = '', platform = '') {
  if (ARCADE_CABINET_MEDIA_RE.test(query)) return '';
  if (CONTROLLER_HARDWARE_RE.test(query)) return 'controller';
  if (CONSOLE_HARDWARE_RE.test(query)) return 'console photo';
  if (PLATFORM_VISUAL_RE.test(query) && isPlatformOnlyVisualAsk(query, platform)) return 'console photo';
  return '';
}

function buildPlatformHardwareMedia(platform = '', mediaTypeLabel = '', displayTitle = '') {
  const folder = mediaTypeLabel || 'Console Photo';
  const filename = `${displayTitle || platform}-01.png`;
  const url = `/api/launchbox/image/${[platform, folder, filename].map(encodeURIComponent).join('/')}`;
  return {
    url,
    thumbnail: url,
    source: 'local',
    sourceTree: 'launchbox_images',
    source_tree: 'launchbox_images',
    type: folder,
    folder,
    platform,
    kind: 'image',
  };
}

function resolvePlatformHardwareMediaQuery(query = '') {
  const platforms = getPreferredPlatformsFromQuery(query);
  if (platforms.length !== 1) return null;

  const platform = platforms[0];
  const mediaType = platformHardwareMediaType(query, platform);
  if (!mediaType) return null;

  const exactHardware = deriveExactHardwareTitle(platform, platform, mediaType);
  const mediaTypeLabel = firstCleanString(exactHardware.media_type, mediaType);
  const displayTitle = `${platform} ${mediaTypeLabel === 'Console Photo' ? 'Console' : mediaTypeLabel}`;
  const primaryMedia = buildPlatformHardwareMedia(platform, mediaTypeLabel, displayTitle);
  const game = {
    title: displayTitle,
    platform,
    genre: 'Arcade hardware',
    notes: 'Local console hardware media entry.',
  };

  return {
    entity: {
      title: displayTitle,
      platform,
      publisher: game.publisher || '',
      developer: game.developer || '',
      notes: game.notes || '',
    },
    game,
    primaryMedia,
    images: [primaryMedia],
    video: null,
    diagnostics: {
      matchStrategy: 'platform_hardware_media',
      requestedMediaType: mediaTypeLabel,
    },
  };
}

const CONSOLE_ARCHIVE_MISS_WEB_SAFE_SUBJECTS = new Set([
  'console',
  'controller',
  'controllers',
  'game',
  'games',
  'hardware',
  'history',
  'library',
  'manual',
  'manuals',
  'system',
]);

function consoleContractForSearchQuery(query = '') {
  const preferredPlatformContract = getPreferredPlatformsFromQuery(query)
    .map(platform => isConsoleContractPlatform(platform) ? platform : '')
    .filter(Boolean)
    .map(platform => ({ platform }))[0];
  return preferredPlatformContract || consolePlatformContractForText(query);
}

function hasLocalConsoleContractArchiveItem(result = {}, contract = null) {
  const items = Array.isArray(result.items) ? result.items : [];
  return items.some(item => {
    const sourceType = String(item?.sourceType || item?.source_type || '').toLowerCase();
    return sourceType === 'local' && platformMatchesConsoleContract(item?.platform || '', contract);
  });
}

function isExplicitConsolePlatformStop(result = {}) {
  const diagnostic = result.diagnostic || {};
  const reason = String(diagnostic.reason || '').trim();
  const requestedPlatform = String(
    diagnostic.requested_platform || diagnostic.requestedPlatform || '',
  );
  return reason === 'platform_mismatch' && isConsoleContractPlatform(requestedPlatform);
}

function isConcreteConsoleArchiveMiss(result = {}) {
  const diagnostic = result.diagnostic || {};
  const reason = String(diagnostic.reason || '').trim();
  const subject = String(diagnostic.subject || diagnostic.requestedTitle || '')
    .toLowerCase()
    .replace(/[^a-z0-9\s]/g, ' ')
    .replace(/\s+/g, ' ')
    .trim();
  return Boolean(reason === 'miss' && subject && !CONSOLE_ARCHIVE_MISS_WEB_SAFE_SUBJECTS.has(subject));
}

function consoleContractLaunchBoxArchiveResult(query = '', contract = null) {
  if (!contract) return null;
  const match = extractSubjectMatch(query);
  const game = match?.game || null;
  if (!game || !platformMatchesConsoleContract(game.platform || '', contract)) return null;

  const media = resolvePreferredMedia(game, query);
  const primaryMedia = media.primaryMedia || media.primaryImage || media.images?.[0] || null;
  const image = mediaUrl(primaryMedia);
  if (!image) return null;

  // WHY(DEWEY-TURBOGRAFX-CONTRACT-04): Search V2 can lag behind the live
  // LaunchBox media set; explicit console turns should still get verified
  // local evidence before Wright/web fallback when the resolver proves it.
  return {
    items: [{
      title: firstCleanString(game.title),
      publisher: firstCleanString(game.publisher, game.developer),
      developer: firstCleanString(game.developer),
      year: firstCleanString(game.year, game.releaseDate),
      genre: firstCleanString(game.genre),
      cpu: '',
      resolution: '',
      description: firstCleanString(game.notes),
      tags: [game.title, game.platform, primaryMedia?.folder].filter(Boolean),
      era: '',
      eraDescription: '',
      image,
      source: firstCleanString(primaryMedia?.sourceTree, primaryMedia?.source, 'launchbox_resolver'),
      sourceType: 'local',
      sourceUrl: '',
      sources: [],
      series: firstCleanString(game.series),
      max_players: firstCleanString(game.maxPlayers),
      mediaTypeDisplayed: mediaDisplayLabel(primaryMedia),
      isLocalArtwork: true,
      resolvedImageTypeKey: firstCleanString(primaryMedia?.folder, primaryMedia?.type),
      platform: firstCleanString(game.platform),
      disambiguation_needed: false,
      platforms_available: [],
    }],
    diagnostic: {
      reason: 'launchbox_console_contract_fallback',
      persona: 'dewey',
      query,
      sourceType: 'local',
      matchStrategy: match.matchStrategy || '',
      requested_platform: contract.platform,
    },
  };
}

function consoleContractDeweyArtworkArchiveResult(query = '', contract = null) {
  if (!contract) return null;
  // WHY(DEWEY-PS3-KB-07): existing installed-set contracts still treat the
  // generated search index as their truth source; this KB/artwork-first fallback
  // is intentionally scoped to PS3 until each platform is promoted deliberately.
  if (!platformMatchesConsoleContract(contract.platform, { platform: 'Sony Playstation 3' })) return null;
  const match = extractDeweyArtworkSubjectMatch(query);
  const game = match?.game || null;
  if (!game || !platformMatchesConsoleContract(game.platform || '', contract)) return null;

  const media = resolvePreferredMedia(game, query);
  const primaryMedia = media.primaryMedia || media.primaryImage || media.images?.[0] || null;
  const image = mediaUrl(primaryMedia);
  if (!image) return null;

  // WHY(DEWEY-PS3-KB-06): PS3 public-library titles often exist only in the
  // Dewey artwork base; search must still return verified local evidence before
  // Wright/web so Dewey does not call a real local archive card "missing".
  return {
    items: [{
      title: firstCleanString(game.title),
      publisher: firstCleanString(game.publisher, game.developer),
      developer: firstCleanString(game.developer),
      year: firstCleanString(game.year, game.releaseDate),
      genre: firstCleanString(game.genre),
      cpu: '',
      resolution: '',
      description: firstCleanString(game.notes),
      tags: [game.title, game.platform, primaryMedia?.folder].filter(Boolean),
      era: '',
      eraDescription: '',
      image,
      source: firstCleanString(primaryMedia?.sourceTree, primaryMedia?.source, 'dewey_artwork'),
      sourceType: 'local',
      sourceUrl: '',
      sources: [],
      series: firstCleanString(game.series),
      max_players: firstCleanString(game.maxPlayers),
      mediaTypeDisplayed: mediaDisplayLabel(primaryMedia),
      isLocalArtwork: true,
      resolvedImageTypeKey: firstCleanString(primaryMedia?.folder, primaryMedia?.type),
      platform: firstCleanString(game.platform),
      disambiguation_needed: false,
      platforms_available: [],
      videoUrl: cleanUrl(media.video?.url),
    }],
    diagnostic: {
      reason: 'dewey_artwork_console_contract_fallback',
      persona: 'dewey',
      query,
      sourceType: 'local',
      matchStrategy: match.matchStrategy || '',
      requested_platform: contract.platform,
      playableStatus: game.playableMetadata === true ? 'installed' : 'not_installed',
    },
  };
}

async function explicitConsoleArchiveFirstResult(query, req, deps) {
  const contract = consoleContractForSearchQuery(query);
  if (!contract || !shouldBypassArcadeGalleryForConsoleContract(query)) return null;

  const result = await archiveSearchResponse(query, req, deps);
  // WHY(DEWEY-CONSOLE-CONTRACT-04): explicit console game turns need a local
  // console card or truthful miss before Wright can produce a generic web card.
  if (!hasLocalConsoleContractArchiveItem(result, contract) && !isExplicitConsolePlatformStop(result)) {
    const launchBoxFallback = consoleContractLaunchBoxArchiveResult(query, contract);
    if (launchBoxFallback) return launchBoxFallback;
    const deweyArtworkFallback = consoleContractDeweyArtworkArchiveResult(query, contract);
    if (deweyArtworkFallback) return deweyArtworkFallback;
  }
  if (hasLocalConsoleContractArchiveItem(result, contract) || isExplicitConsolePlatformStop(result) || isConcreteConsoleArchiveMiss(result)) {
    return result;
  }
  return null;
}

function hardwareSearchResult(query, hardwareResult = {}) {
  const entity = hardwareResult.entity || {};
  const game = hardwareResult.game || {};
  const images = Array.isArray(hardwareResult.images) ? hardwareResult.images : [];
  const primaryMedia = hardwareResult.primaryMedia || images[0] || hardwareResult.video || null;
  const image = mediaUrl(primaryMedia);
  const title = firstCleanString(game.title, entity.title);

  if (!title || !image) {
    return {
      items: [],
      diagnostic: {
        reason: 'hardware_media_missing',
        persona: 'dewey',
        query,
        sourceType: 'local',
        requestedTitle: title,
      },
    };
  }

  return {
    items: [{
      title,
      publisher: firstCleanString(game.publisher, entity.publisher, game.developer, entity.developer),
      developer: firstCleanString(game.developer, entity.developer),
      year: firstCleanString(game.year, game.releaseDate),
      genre: firstCleanString(game.genre, 'Arcade hardware'),
      cpu: '',
      resolution: '',
      description: firstCleanString(game.notes, entity.notes),
      tags: [title, game.platform || entity.platform, 'hardware'].filter(Boolean),
      era: '',
      eraDescription: '',
      image,
      source: firstCleanString(primaryMedia?.sourceTree, primaryMedia?.source_tree, 'hardware-entity'),
      sourceType: 'local',
      sourceUrl: '',
      sources: [],
      series: firstCleanString(game.series, entity.title),
      max_players: firstCleanString(game.maxPlayers),
      mediaTypeDisplayed: firstCleanString(primaryMedia?.type, primaryMedia?.folder, 'Console Photo'),
      isLocalArtwork: true,
      resolvedImageTypeKey: firstCleanString(primaryMedia?.folder, primaryMedia?.type),
      platform: firstCleanString(game.platform, entity.platform),
      disambiguation_needed: false,
      platforms_available: [],
    }],
    diagnostic: {
      reason: 'hardware_entity',
      persona: 'dewey',
      query,
      sourceType: 'local',
      image_count: images.length,
    },
  };
}

function withCloudFallbackDiagnostic(result = {}, cloudError) {
  return {
    ...result,
    diagnostic: {
      ...(result.diagnostic || {}),
      cloud_fallback: true,
      cloud_error: errorSummary(cloudError),
    },
  };
}

async function archiveSearchResponse(trimmedQuery, req, deps) {
  const result = await deps.archiveSearch(trimmedQuery, routeOptions(req));
  console.log('[Dewey Search V2] Query resolved:', {
    query: trimmedQuery,
    items: result.items?.length || 0,
    reason: result.diagnostic?.reason || '',
  });
  return result;
}

function archiveUnavailableResponse(res, error, cloudError = null) {
  console.error('[Dewey Search V2] archive index unavailable:', {
    error: error.message,
    details: error.details || {},
    cloudError: cloudError ? errorSummary(cloudError) : undefined,
  });

  if (!cloudError) {
    return res.status(error.status).json(unavailableBody(error));
  }

  return res.status(error.status).json({
    items: [],
    error: 'dewey_search_unavailable',
    message: 'Dewey grounded search and archive fallback are unavailable.',
    diagnostic: {
      cloud_error: errorSummary(cloudError),
      archive_error: errorSummary(error),
    },
  });
}

router.get('/health', async (req, res) => {
  try {
    const stats = await getDeweySearchCatalogStats(routeOptions(req));
    res.status(200).json(stats);
  } catch (error) {
    const status = error instanceof DeweySearchUnavailableError ? error.status : 500;
    console.error('[Dewey Search V2] health check failed:', {
      error: error?.message || String(error),
      details: error?.details || {},
    });
    res.status(status).json({
      ready: false,
      error: error?.code || 'dewey_search_health_failed',
      message: error?.message || String(error),
    });
  }
});

router.post('/', async (req, res) => {
  if (!enforceLocalScope(req, res)) return;

  const { query, route, forceWright, mode: requestMode, text, excludeTitle, limit } = req.body || {};
  const scanMode = cleanString(requestMode).toLowerCase();
  if (scanMode === RELATED_ARCADE_SCAN_MODE) {
    if (!text || typeof text !== 'string' || text.trim().length === 0) {
      return res.status(400).json({ items: [], relatedTitles: [], error: 'text string required' });
    }
    if (text.length > RELATED_ARCADE_SCAN_MAX_CHARS) {
      return res.status(400).json({
        items: [],
        relatedTitles: [],
        error: `text too long (max ${RELATED_ARCADE_SCAN_MAX_CHARS} characters)`,
      });
    }

    const deps = routeDependencies(req);
    try {
      const result = relatedArcadeTitleScanResult(text, excludeTitle, limit, deps.arcadeTitleScanner);
      console.log('[Dewey Search Hybrid] Related arcade title scan completed:', {
        matches: result.relatedTitles.length,
        excludedTitle: cleanString(excludeTitle),
      });
      return res.status(200).json(result);
    } catch (error) {
      if (error instanceof LaunchBoxIndexNotReadyError || error?.code === 'launchbox_index_not_ready') {
        console.error('[Dewey Search Hybrid] Related arcade title scanner unavailable:', {
          error: error?.message || String(error),
          details: error?.details || {},
        });
        return res.status(error?.status || 503).json(relatedArcadeTitleScanUnavailableResult(error));
      }
      console.error('[Dewey Search Hybrid] Related arcade title scan failed:', errorSummary(error));
      return res.status(500).json({
        status: 'unavailable',
        items: [],
        relatedTitles: [],
        error: 'related_arcade_title_scan_failed',
        message: 'Dewey related arcade title scanning failed.',
      });
    }
  }

  if (!query || typeof query !== 'string' || query.trim().length === 0) {
    return res.status(400).json({ items: [], error: 'query string required' });
  }
  const trimmedQuery = query.trim();
  const wrightOnly = String(route || '').trim().toLowerCase() === 'wright' || forceWright === true;
  // WHY(DEWEY-SEARCH-V2): cabinet voice input should be short; reject pasted or stuck-mic payloads before opening the catalog.
  if (trimmedQuery.length > 500) {
    return res.status(400).json({ items: [], error: 'query too long (max 500 characters)' });
  }

  try {
    const deps = routeDependencies(req);
    const mode = configuredSearchMode(req);
    if (wrightOnly) {
      try {
        const result = withForcedWrightDiagnostic(
          await runGroundedSearch(trimmedQuery, deps.groundedChat),
          trimmedQuery,
        );
        console.log('[Dewey Search Hybrid] Forced Wright query resolved:', {
          query: trimmedQuery,
          items: result.items?.length || 0,
          sources: result.sources?.length || 0,
        });
        return res.status(200).json(result);
      } catch (cloudError) {
        console.error('[Dewey Search Hybrid] forced Wright search failed:', errorSummary(cloudError));
        return res.status(cloudError?.status || 503).json({
          status: 'unavailable',
          items: [],
          error: 'wright_search_unavailable',
          message: 'Wright grounded search is unavailable.',
          diagnostic: {
            reason: 'wright_forced',
            persona: 'wright',
            query: trimmedQuery,
            sourceType: 'web',
            bypassed_local_media: true,
            cloud_error: errorSummary(cloudError),
          },
        });
      }
    }

    if (mode === SEARCH_MODE_V2) {
      const result = await archiveSearchResponse(trimmedQuery, req, deps);
      return res.status(200).json(result);
    }

    const injectedHardwareResult = deps.hardwareResolver(trimmedQuery);

    if (shouldTryConsoleArchiveBeforeHardware(trimmedQuery)) {
      const explicitConsoleArchiveResult = await explicitConsoleArchiveFirstResult(trimmedQuery, req, deps);
      if (explicitConsoleArchiveResult) {
        console.log('[Dewey Search Hybrid] Explicit console query resolved from archive before hardware/Wright:', {
          query: trimmedQuery,
          items: explicitConsoleArchiveResult.items?.length || 0,
          reason: explicitConsoleArchiveResult.diagnostic?.reason || '',
        });
        return res.status(200).json(explicitConsoleArchiveResult);
      }
    }

    const hardwareResult = injectedHardwareResult || resolvePlatformHardwareMediaQuery(trimmedQuery);
    if (hardwareResult) {
      const result = hardwareSearchResult(trimmedQuery, hardwareResult);
      console.log('[Dewey Search Hybrid] Hardware query resolved locally:', {
        query: trimmedQuery,
        items: result.items?.length || 0,
        reason: result.diagnostic?.reason || '',
      });
      return res.status(200).json(result);
    }

    let arcadeMedia = null;
    if (!shouldBypassArcadeGalleryForConsoleContract(trimmedQuery)) {
      try {
        arcadeMedia = deps.arcadeMediaResolver(trimmedQuery);
      } catch (error) {
        if (error instanceof LaunchBoxIndexNotReadyError || error?.code === 'launchbox_index_not_ready') {
          console.error('[Dewey Search Hybrid] Arcade media resolver unavailable:', {
            query: trimmedQuery,
            error: error?.message || String(error),
            details: error?.details || {},
          });
          return res.status(error?.status || 503).json(launchboxIndexUnavailableResult(trimmedQuery, error));
        }
        throw error;
      }
    }

    const arcadeMediaMiss = arcadeMediaMissResult(trimmedQuery, arcadeMedia);
    if (arcadeMediaMiss) {
      console.log('[Dewey Search Hybrid] Arcade media query rejected locally:', {
        query: trimmedQuery,
        reason: arcadeMediaMiss.diagnostic?.reason || '',
      });
      return res.status(200).json(arcadeMediaMiss);
    }

    const arcadeMediaResult = arcadeMediaSearchResult(
      trimmedQuery,
      arcadeMedia,
    );
    if (arcadeMediaResult) {
      console.log('[Dewey Search Hybrid] Arcade media query resolved locally:', {
        query: trimmedQuery,
        items: arcadeMediaResult.items?.length || 0,
        reason: arcadeMediaResult.diagnostic?.reason || '',
      });
      return res.status(200).json(arcadeMediaResult);
    }

    try {
      const result = await runGroundedSearch(trimmedQuery, deps.groundedChat);
      console.log('[Dewey Search Hybrid] Grounded query resolved:', {
        query: trimmedQuery,
        items: result.items?.length || 0,
        sources: result.sources?.length || 0,
      });
      return res.status(200).json(result);
    } catch (cloudError) {
      console.error('[Dewey Search Hybrid] grounded search failed; trying V2 fallback:', errorSummary(cloudError));
      try {
        const fallback = await archiveSearchResponse(trimmedQuery, req, deps);
        return res.status(200).json(withCloudFallbackDiagnostic(fallback, cloudError));
      } catch (archiveError) {
        if (archiveError instanceof DeweySearchUnavailableError) {
          return archiveUnavailableResponse(res, archiveError, cloudError);
        }
        console.error('[Dewey Search Hybrid] archive fallback failed after cloud failure:', {
          archiveError: errorSummary(archiveError),
          cloudError: errorSummary(cloudError),
        });
        return res.status(503).json({
          items: [],
          error: 'dewey_search_unavailable',
          message: 'Dewey grounded search and archive fallback are unavailable.',
          diagnostic: {
            cloud_error: errorSummary(cloudError),
            archive_error: errorSummary(archiveError),
          },
        });
      }
    }
  } catch (error) {
    if (error instanceof DeweySearchUnavailableError) {
      return archiveUnavailableResponse(res, error);
    }

    console.error('[Dewey Search V2] unexpected failure:', error);
    return res.status(500).json({
      items: [],
      error: 'dewey_search_failed',
      message: 'Dewey archive search failed.',
    });
  }
});

export default router;
