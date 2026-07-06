/**
 * deweyResolve.js — Deterministic Media Resolver
 *
 * This endpoint decouples image/media resolution from Dewey's chat.
 * The frontend calls this IN PARALLEL with the chat request.
 * 
 * Flow:
 *   1. Receives raw user message
 *   2. Extracts game subject using the LaunchBox index (no AI call)
 *   3. Resolves local media assets for that game
 *   4. Returns structured result: game metadata + image URLs
 *
 * This replaces the fragile chain of:
 *   chat AI → historian AI → fuzzy title extraction → filesystem scan
 * With:
 *   user text → deterministic index lookup → local file paths
 */

import { Router } from 'express';
import { performance } from 'node:perf_hooks';
import {
  extractSubject,
  extractSubjectMatch,
  extractDeweyArtworkSubjectMatch,
  resolvePreferredMedia,
  buildConsoleMediaBundle,
  resolveHardwareMediaQuery,
  resolveExactCatalogEntry,
  enrichGameWithDeweyKnowledge,
  deriveExactHardwareTitle,
  canonicalPlatform,
  getIndexStats,
  getPlatformAmbiguityForSubject,
  getPreferredPlatformsFromQuery,
  findMultiSubjectTitleMentions
} from '../services/launchboxIndex.js';
import { resolveControlledWebImages } from '../services/deweyWebImageFallback.js';
import { shouldCarryActiveConsolePlatform } from '../services/deweyPlatformContracts.js';

const router = Router();
const LLM_FIRST_TRUE_VALUES = new Set(['1', 'true', 'yes', 'on']);

function cleanField(value) {
  return typeof value === 'string' ? value.trim() : '';
}

function deweyLlmFirstEnabled() {
  return LLM_FIRST_TRUE_VALUES.has(String(process.env.DEWEY_LLM_FIRST || '').trim().toLowerCase());
}

function normalizeExactKey(value = '') {
  return String(value || '').toLowerCase().replace(/[^a-z0-9\s]/g, ' ').replace(/\s+/g, ' ').trim();
}

function coerceLlmExactTitle(title = '', canonicalPlatformValue = '', mediaType = '') {
  const mediaKey = normalizeExactKey(mediaType);
  const titlePlatform = canonicalPlatform(title);
  const titleNamesPlatform = normalizeExactKey(titlePlatform) === normalizeExactKey(canonicalPlatformValue);
  const consoleVisualMedia = new Set(['console photo', 'console', 'photo', 'image', 'picture', 'visual', 'any', '']);
  if (titleNamesPlatform && consoleVisualMedia.has(mediaKey)) {
    // WHY(DEWEY-DECIMAL-01): console photos are indexed under "<platform> Console";
    // the LLM may naturally say title "NES" while still naming the platform correctly.
    return `${canonicalPlatformValue} Console`;
  }
  return title;
}

function coerceLlmExactHardwareRequest(title = '', platform = '', mediaType = '') {
  const mediaKey = normalizeExactKey(mediaType);
  if (['console photo', 'controller', 'accessories'].includes(mediaKey)) {
    return deriveExactHardwareTitle(title, platform, mediaType);
  }
  const canonicalPlatformValue = canonicalPlatform(platform);
  return {
    title: coerceLlmExactTitle(title, canonicalPlatformValue, mediaType),
    platform: canonicalPlatformValue,
    canonical_platform: canonicalPlatformValue,
    media_type: mediaType,
  };
}

function mediaSourceTreeFromAsset(asset = null) {
  return cleanField(asset?.sourceTree || asset?.source_tree || '');
}

function mediaSourceFromResult({ webFallback = null, primaryMedia = null, defaultSource = 'launchbox-xml', mediaOnlyArchiveMatch = false } = {}) {
  if (webFallback?.images?.length) return 'web';
  if (mediaOnlyArchiveMatch) return mediaSourceTreeFromAsset(primaryMedia) || 'dewey_artwork';
  return defaultSource;
}

const AMBIGUOUS_ARCADE_MEDIA_TYPES = new Set([
  'Arcade - Cabinet',
  'Arcade - Control Panel',
  'Arcade - Marquee',
  'Gameplay Video',
  'Screenshot - Gameplay',
  'visual overview',
  'video',
]);

function canUseResolvedArcadeMediaForAmbiguousSubject({
  game = null,
  primaryMedia = null,
  requestedMediaFound = false,
  requestedMediaType = '',
} = {}) {
  const platform = String(game?.platform || '').toLowerCase();
  const isArcade = platform.includes('arcade') || platform.includes('mame');
  // WHY(DEWEY-MEDIA-TRUTH-02): a concrete arcade media hit is stronger than a
  // generic cross-platform title warning; bare title asks still clarify below.
  return Boolean(
    isArcade &&
    primaryMedia &&
    requestedMediaFound === true &&
    AMBIGUOUS_ARCADE_MEDIA_TYPES.has(String(requestedMediaType || ''))
  );
}

const ACTIVE_TITLE_MEDIA_SUFFIX_RE = /\s+(cabinet|screenshots?|gameplay screenshots?|gameplay screenshot|title screen|arcade panel|control panel|controls information|marquee|logo|box art|advertisement flyer|flyer|fanart)$/i;
const TITLELESS_PRONOUN_MEDIA_WORDS = new Set([
  'a',
  'an',
  'and',
  'can',
  'clip',
  'clips',
  'does',
  'footage',
  'for',
  'game',
  'gameplay',
  'it',
  'like',
  'look',
  'me',
  'media',
  'moving',
  'of',
  'one',
  'ones',
  'play',
  'please',
  'see',
  'show',
  'snap',
  'snaps',
  'that',
  'the',
  'them',
  'this',
  'those',
  'to',
  'video',
  'videos',
  'what',
  'with',
  'would',
  'you',
]);

function stripActiveTitleMediaSuffix(value) {
  const title = cleanField(value).replace(/\s+/g, ' ');
  if (!title) return '';
  return title.replace(ACTIVE_TITLE_MEDIA_SUFFIX_RE, '').trim() || title;
}

function isTitlelessPronounMediaQuery(value = '') {
  const tokens = cleanField(value)
    .toLowerCase()
    .replace(/[^a-z0-9\s]/g, ' ')
    .split(/\s+/)
    .filter(Boolean);
  if (!tokens.length) return false;

  // WHY(DEWEY-10 R2): a pronoun is not a title; fabricating one poisons cards, chips, and handoffs.
  return tokens.every(token => TITLELESS_PRONOUN_MEDIA_WORDS.has(token));
}

function deweyMediaTimingEnabled() {
  return ['1', 'true', 'yes', 'on'].includes(String(process.env.DEWEY_MEDIA_TIMING || '').toLowerCase());
}

function logTiming(turnId, phase, startedAt = null, details = {}) {
  if (!deweyMediaTimingEnabled()) return;
  const elapsedMs = typeof startedAt === 'number' ? Math.round(performance.now() - startedAt) : null;
  console.log('[Dewey media timing]', {
    turnId,
    phase,
    ...(elapsedMs !== null ? { elapsedMs } : {}),
    ...details,
  });
}

function buildWebFallbackState(status = 'not_attempted', images = [], error = null) {
  return {
    status,
    images: Array.isArray(images) ? images : [],
    error,
  };
}

function normalizeWebFallbackResult(result) {
  if (!result || typeof result !== 'object') {
    return buildWebFallbackState('miss');
  }
  return buildWebFallbackState(
    result.status || (Array.isArray(result.images) && result.images.length ? 'ok' : 'miss'),
    result.images,
    result.error || null,
  );
}

async function runWebFallback(turnId, { title = '', mediaType = '', query = '' } = {}) {
  const webStartedAt = performance.now();
  logTiming(turnId, 'web_fallback_start', webStartedAt, { title, mediaType });
  const result = normalizeWebFallbackResult(await resolveControlledWebImages({ title, mediaType, query }));
  logTiming(turnId, 'web_fallback_end', webStartedAt, {
    imageCount: result.images.length,
    status: result.status,
  });
  return result;
}

function webFallbackResponseFields(webFallbackAttempted, webFallback) {
  return {
    webFallbackAttempted,
    webFallbackStatus: webFallback?.status || 'not_attempted',
    webFallbackUnavailable: webFallback?.status === 'unavailable',
    webFallbackError: webFallback?.error || null,
    webFallbackImages: webFallback?.images || [],
  };
}

function describeMediaType(value = '') {
  const normalized = cleanField(value)
    .replace(/^Arcade\s+-\s+/i, '')
    .replace(/^Screenshot\s+-\s+/i, '')
    .replace(/\s+/g, ' ')
    .trim();
  return normalized || 'media';
}

function normalizeTitleTruthKey(value = '') {
  return cleanField(value)
    .toLowerCase()
    .replace(/[^a-z0-9\s]/g, '')
    .replace(/\s+/g, ' ')
    .trim();
}

function buildTitleTruthFields(subjectMatch = {}, activeGame = {}, fallback = {}) {
  const requestedTitle = cleanField(
    subjectMatch.matchedTitle ||
    fallback.requestedTitle ||
    ''
  );
  const resolvedTitle = cleanField(activeGame.title);
  const requestedKey = normalizeTitleTruthKey(requestedTitle);
  const resolvedKey = normalizeTitleTruthKey(resolvedTitle);
  const strategy = cleanField(subjectMatch.matchStrategy || fallback.matchStrategy);
  let titleMatchStatus = 'none';

  if (resolvedTitle) {
    if (!requestedTitle || requestedKey === resolvedKey) {
      titleMatchStatus = 'exact';
    } else if (strategy === 'trigram_fuzzy') {
      titleMatchStatus = 'closest';
    } else {
      titleMatchStatus = 'alias';
    }
  }

  return {
    requestedTitle,
    resolvedTitle,
    titleMatchStatus,
    closestMatchUsed: titleMatchStatus === 'closest',
  };
}

function buildLocalAlternateNote(requestedMediaType = '', alternateMedia = null) {
  const requested = describeMediaType(requestedMediaType || 'requested media');
  const alternate = describeMediaType(alternateMedia?.type || alternateMedia?.folder || alternateMedia?.kind || 'available media');
  return `No local ${requested} was found, so I used local ${alternate} instead.`;
}

function knowledgeStatusForGame(game = {}) {
  if (game?.knowledgeMetadata || game?.knowledgeSource === 'dewey_knowledge') return 'found';
  // WHY(DEWEY-C64-KB-01): archive-only media matches are valid Dewey evidence
  // even when no installed/playable LaunchBox metadata exists.
  if (game?.mediaOnlyArchiveMatch) return 'archive_only';
  return 'not_checked';
}

function playableStatusForGame(mediaOnlyArchiveMatch = false) {
  return mediaOnlyArchiveMatch ? 'not_installed' : 'installed';
}

function knowledgeDiagnosticsForGame(game = {}, mediaOnlyArchiveMatch = false) {
  return {
    knowledgeStatus: knowledgeStatusForGame(game),
    playableStatus: playableStatusForGame(mediaOnlyArchiveMatch),
  };
}

const ARCADE_MEDIA_CONTEXT_RE = /\b(?:arcade|mame|cabinet|machine|upright|coin\s*op|coin-op|marquee|control\s*panel|controls?\s*panel|side\s*art|bezel|flyers?)\b/i;

function activeConsoleContractForResolver(message = '', activePlatform = '') {
  const raw = cleanField(message);
  const contract = shouldCarryActiveConsolePlatform(raw, activePlatform);
  if (!raw || !contract) return null;
  if (getPreferredPlatformsFromQuery(raw).length > 0) return false;
  // WHY(DEWEY-CONSOLE-CONTRACT-05): active console context should guide bare
  // titles like "NBA Jam", but explicit cabinet/arcade wording must stay arcade.
  return ARCADE_MEDIA_CONTEXT_RE.test(raw) ? null : contract;
}

function buildResolveQuery(message, activeTitle, activePlatform, activeVisualIntent) {
  const raw = cleanField(message);
  if (!raw) {
    return { query: '', usedActiveSubject: false };
  }

  const activeConsoleContract = activeConsoleContractForResolver(raw, activePlatform);
  const explicitGame = extractSubject(raw);
  if (explicitGame || !activeTitle) {
    if (activeConsoleContract) {
      return {
        query: [raw, activeConsoleContract.platform].filter(Boolean).join(' '),
        usedActiveSubject: false,
        usedActivePlatform: true,
      };
    }
    return { query: raw, usedActiveSubject: false };
  }

  const sanitizedActiveTitle = stripActiveTitleMediaSuffix(activeTitle);
  const parts = [raw, sanitizedActiveTitle || activeTitle];

  // WHY(DEWEY-WIRE-03b): active platform is metadata, not title text; adding "Daphne" made
  // "yes Dragon's Lair Daphne gameplay" resolve to Dragon's Lair II on follow-up media asks.
  if (activeVisualIntent) {
    parts.push(activeVisualIntent);
  }
  if (activeConsoleContract) {
    parts.push(activeConsoleContract.platform);
  }

  return {
    query: parts.filter(Boolean).join(' '),
    usedActiveSubject: true,
    usedActivePlatform: Boolean(activeConsoleContract),
  };
}

/**
 * POST /api/dewey/resolve
 * Body: { message: "show me what Pac-Man looks like" }
 * Returns: { found: true, game: { title, platform, ... }, images: [...], source: 'launchbox-xml' }
 */
router.post('/', async (req, res) => {
  const turnStartedAt = performance.now();
  const turnId = `dewey-resolve-${Date.now()}`;
  try {
    const {
      message,
      active_title,
      active_platform,
      active_visual_intent,
      llm_title,
      llm_platform,
      llm_media_type,
    } = req.body || {};
    if (!message || typeof message !== 'string' || message.trim().length === 0) {
      return res.status(400).json({ error: 'message string required' });
    }

    const raw = message.trim();
    const activeTitle = cleanField(active_title);
    const activePlatform = cleanField(active_platform);
    const activeVisualIntent = cleanField(active_visual_intent);
    console.log(`[Dewey Resolve] Input: "${raw}"`);
    logTiming(turnId, 'user_message_received', turnStartedAt, {
      activeTitle: activeTitle || '',
      activeVisualIntent: activeVisualIntent || '',
    });

    const localStartedAt = performance.now();
    logTiming(turnId, 'local_resolver_start', localStartedAt);
    const { query: resolveQuery, usedActiveSubject } = buildResolveQuery(
      raw,
      activeTitle,
      activePlatform,
      activeVisualIntent,
    );
    if (usedActiveSubject) {
      console.log(`[Dewey Resolve] Reused active subject -> "${resolveQuery}"`);
    }

    const llmTitle = cleanField(llm_title);
    const llmPlatform = cleanField(llm_platform);
    const llmMediaType = cleanField(llm_media_type);
    if (deweyLlmFirstEnabled() && llmTitle) {
      const exactRequest = coerceLlmExactHardwareRequest(llmTitle, llmPlatform, llmMediaType);
      const canonicalLlmPlatform = exactRequest.canonical_platform || exactRequest.platform || '';
      const exactTitle = exactRequest.title || llmTitle;
      const exactMediaType = exactRequest.media_type || llmMediaType;
      const webFallback = buildWebFallbackState();
      if (!canonicalLlmPlatform) {
        logTiming(turnId, 'local_resolver_end', localStartedAt, {
          found: false,
          source: 'none',
          requestedTitle: exactTitle,
          catalogStatus: 'missing_platform',
        });
        return res.status(200).json({
          found: false,
          game: null,
          images: [],
          videos: [],
          primaryImage: null,
          primaryVideo: null,
          primaryMedia: null,
          source: 'none',
          sourceTree: '',
          mediaSourceTree: '',
          catalogStatus: 'missing_platform',
          requestedTitle: exactTitle,
          requestedMediaType: exactMediaType,
          requestedMediaFound: false,
          localAlternateUsed: false,
          crossPlatformAlternateUsed: false,
          diagnostics: {
            matchStrategy: 'llm_exact_catalog',
            manifestHit: false,
            selectedVideoFilename: '',
          },
          matchStrategy: 'llm_exact_catalog',
          manifestHit: false,
          selectedVideoFilename: '',
          ...webFallbackResponseFields(false, webFallback),
        });
      }
      const exactCatalog = resolveExactCatalogEntry(exactTitle, canonicalLlmPlatform);
      if (exactCatalog.outcome === 'clarify') {
        logTiming(turnId, 'local_resolver_end', localStartedAt, {
          found: false,
          source: 'needs_clarification',
          requestedTitle: exactTitle,
          catalogStatus: exactCatalog.catalogStatus,
        });
        return res.status(200).json({
          found: false,
          game: null,
          images: [],
          videos: [],
          primaryImage: null,
          primaryVideo: null,
          primaryMedia: null,
          source: 'needs_clarification',
          sourceTree: '',
          mediaSourceTree: '',
          needsClarification: true,
          catalogStatus: exactCatalog.catalogStatus,
          platforms_available: exactCatalog.platforms_available || [],
          ambiguityCandidates: (exactCatalog.platforms_available || []).map(platform => ({
            title: exactTitle,
            platform,
            visual_intent: exactMediaType,
          })),
          requestedTitle: exactTitle,
          requestedMediaType: exactMediaType,
          requestedMediaFound: false,
          localAlternateUsed: false,
          crossPlatformAlternateUsed: false,
          diagnostics: {
            matchStrategy: 'llm_exact_catalog',
            manifestHit: false,
            selectedVideoFilename: '',
          },
          matchStrategy: 'llm_exact_catalog',
          manifestHit: false,
          selectedVideoFilename: '',
          ...webFallbackResponseFields(false, webFallback),
        });
      }

      if (exactCatalog.outcome !== 'hit' || !exactCatalog.game) {
        logTiming(turnId, 'local_resolver_end', localStartedAt, {
          found: false,
          source: 'none',
          requestedTitle: exactTitle,
          catalogStatus: exactCatalog.catalogStatus || 'miss',
        });
        return res.status(200).json({
          found: false,
          game: null,
          images: [],
          videos: [],
          primaryImage: null,
          primaryVideo: null,
          primaryMedia: null,
          source: 'none',
          sourceTree: '',
          mediaSourceTree: '',
          catalogStatus: exactCatalog.catalogStatus || 'miss',
          requestedTitle: exactTitle,
          requestedMediaType: exactMediaType,
          requestedMediaFound: false,
          localAlternateUsed: false,
          crossPlatformAlternateUsed: false,
          diagnostics: {
            matchStrategy: 'llm_exact_catalog',
            manifestHit: false,
            selectedVideoFilename: '',
          },
          matchStrategy: 'llm_exact_catalog',
          manifestHit: false,
          selectedVideoFilename: '',
          ...webFallbackResponseFields(false, webFallback),
        });
      }

      const exactQuery = [exactTitle, canonicalLlmPlatform, exactMediaType].filter(Boolean).join(' ');
      const {
        resolvedGame,
        primaryMedia,
        images,
        video,
        requestedMediaFound,
        requestedMediaType,
        diagnostics,
      } = resolvePreferredMedia(exactCatalog.game, exactQuery, { exactOnly: true });
      const activeGame = enrichGameWithDeweyKnowledge(resolvedGame || exactCatalog.game);
      const responsePrimaryMedia = primaryMedia || images[0] || video || null;
      const primaryMediaSourceTree = mediaSourceTreeFromAsset(responsePrimaryMedia);
      const mediaOnlyArchiveMatch = Boolean(activeGame.mediaOnlyArchiveMatch || exactCatalog.mediaOnlyArchiveMatch);
      const playableMetadata = !mediaOnlyArchiveMatch;
      const consoleBundle = buildConsoleMediaBundle(activeGame, exactQuery);
      if (!responsePrimaryMedia) {
        logTiming(turnId, 'local_resolver_end', localStartedAt, {
          found: false,
          source: 'none',
          requestedTitle: exactTitle,
          requestedMediaFound: Boolean(requestedMediaFound),
          catalogStatus: 'media_miss',
        });
        return res.status(200).json({
          found: false,
          game: {
            title: activeGame.title,
            platform: activeGame.platform,
            developer: activeGame.developer || '',
            publisher: activeGame.publisher || '',
            genre: activeGame.genre || '',
            releaseDate: activeGame.releaseDate || '',
            year: activeGame.releaseDate ? activeGame.releaseDate.split('-')[0] : '',
            notes: activeGame.notes || '',
            videoUrl: activeGame.videoUrl || '',
            series: activeGame.series || '',
            maxPlayers: activeGame.maxPlayers || '',
            mediaOnlyArchiveMatch,
            playableMetadata,
            knowledgeMetadata: Boolean(activeGame.knowledgeMetadata),
            knowledgeSource: activeGame.knowledgeSource || '',
          },
          images: [],
          videos: [],
          contextMedia: consoleBundle.contextMedia,
          manuals: consoleBundle.manuals,
          primaryImage: null,
          primaryVideo: null,
          primaryManual: consoleBundle.primaryManual,
          primaryMedia: null,
          source: 'none',
          sourceTree: '',
          mediaSourceTree: '',
          mediaOnlyArchiveMatch,
          playableMetadata,
          ...knowledgeDiagnosticsForGame(activeGame, mediaOnlyArchiveMatch),
          catalogStatus: 'media_miss',
          ...buildTitleTruthFields({}, activeGame, {
            requestedTitle: exactTitle,
            matchStrategy: 'llm_exact_catalog',
          }),
          requestedMediaFound: false,
          requestedMediaType: requestedMediaType || exactMediaType,
          localAlternateUsed: false,
          crossPlatformAlternateUsed: false,
          diagnostics: {
            matchStrategy: 'llm_exact_catalog',
            ...knowledgeDiagnosticsForGame(activeGame, mediaOnlyArchiveMatch),
            manifestHit: Boolean(diagnostics?.manifestHit),
            selectedVideoFilename: diagnostics?.selectedVideoFilename || '',
            manualStatus: consoleBundle.manualStatus,
            videoStatus: consoleBundle.videoStatus,
          },
          matchStrategy: 'llm_exact_catalog',
          manifestHit: Boolean(diagnostics?.manifestHit),
          selectedVideoFilename: diagnostics?.selectedVideoFilename || '',
          ...webFallbackResponseFields(false, webFallback),
        });
      }

      const responseSource = mediaSourceFromResult({
        webFallback,
        primaryMedia: responsePrimaryMedia,
        mediaOnlyArchiveMatch,
        defaultSource: 'launchbox-xml',
      });
      logTiming(turnId, 'local_resolver_end', localStartedAt, {
        found: true,
        imageCount: images.length,
        source: responseSource,
        mediaSourceTree: primaryMediaSourceTree,
        requestedMediaFound: Boolean(requestedMediaFound),
        manifestHit: Boolean(diagnostics?.manifestHit),
        selectedVideoFilename: diagnostics?.selectedVideoFilename || '',
        catalogStatus: 'hit',
      });
      return res.status(200).json({
        found: true,
        game: {
          title: activeGame.title,
          platform: activeGame.platform,
          developer: activeGame.developer || '',
          publisher: activeGame.publisher || '',
          genre: activeGame.genre || '',
          releaseDate: activeGame.releaseDate || '',
          year: activeGame.releaseDate ? activeGame.releaseDate.split('-')[0] : '',
          notes: activeGame.notes || '',
          videoUrl: activeGame.videoUrl || '',
          series: activeGame.series || '',
          maxPlayers: activeGame.maxPlayers || '',
          mediaOnlyArchiveMatch,
          playableMetadata,
          knowledgeMetadata: Boolean(activeGame.knowledgeMetadata),
          knowledgeSource: activeGame.knowledgeSource || '',
        },
        images,
        localAlternates: [],
        videos: video ? [video] : [],
        contextMedia: consoleBundle.contextMedia,
        manuals: consoleBundle.manuals,
        primaryImage: images[0] || null,
        primaryVideo: video || null,
        primaryManual: consoleBundle.primaryManual,
        primaryMedia: responsePrimaryMedia,
        source: responseSource,
        sourceTree: primaryMediaSourceTree,
        mediaSourceTree: primaryMediaSourceTree,
        primaryMediaSourceTree,
        mediaOnlyArchiveMatch,
        playableMetadata,
        ...knowledgeDiagnosticsForGame(activeGame, mediaOnlyArchiveMatch),
        catalogStatus: 'hit',
        ...buildTitleTruthFields({}, activeGame, {
          requestedTitle: exactTitle,
          matchStrategy: 'llm_exact_catalog',
        }),
        requestedMediaFound: Boolean(requestedMediaFound),
        requestedMediaType: requestedMediaType || exactMediaType,
        localAlternateUsed: false,
        crossPlatformAlternateUsed: false,
        localAlternateNote: '',
        diagnostics: {
          matchStrategy: 'llm_exact_catalog',
          ...knowledgeDiagnosticsForGame(activeGame, mediaOnlyArchiveMatch),
          manifestHit: Boolean(diagnostics?.manifestHit),
          selectedVideoFilename: diagnostics?.selectedVideoFilename || '',
          manualStatus: consoleBundle.manualStatus,
          videoStatus: consoleBundle.videoStatus,
        },
        matchStrategy: 'llm_exact_catalog',
        manifestHit: Boolean(diagnostics?.manifestHit),
        selectedVideoFilename: diagnostics?.selectedVideoFilename || '',
        ...webFallbackResponseFields(false, webFallback),
      });
    }

    const hardwareResult = resolveHardwareMediaQuery(resolveQuery);
    if (hardwareResult) {
      const { game, primaryMedia, images, video, entity, diagnostics = {} } = hardwareResult;
      let finalImages = images;
      let finalPrimaryMedia = primaryMedia;
      let webFallbackAttempted = false;
      let webFallback = buildWebFallbackState();
      if (!finalImages.length) {
        webFallbackAttempted = true;
        webFallback = await runWebFallback(turnId, {
          title: game.title,
          mediaType: activeVisualIntent || resolveQuery,
          query: resolveQuery,
        });
        if (webFallback.images.length) {
          finalImages = webFallback.images;
          finalPrimaryMedia = webFallback.images[0];
        }
      }
      const responsePrimaryMedia = finalPrimaryMedia || finalImages[0] || video || null;
      const primaryMediaSourceTree = mediaSourceTreeFromAsset(responsePrimaryMedia);
      const responseSource = mediaSourceFromResult({
        webFallback,
        primaryMedia: responsePrimaryMedia,
        defaultSource: 'hardware-entity',
      });
      logTiming(turnId, 'local_resolver_end', localStartedAt, {
        found: true,
        imageCount: images.length,
        source: responseSource,
        mediaSourceTree: primaryMediaSourceTree,
        manifestHit: Boolean(diagnostics.manifestHit),
        selectedVideoFilename: diagnostics.selectedVideoFilename || '',
        webFallbackAttempted,
        webFallbackStatus: webFallback.status,
      });
      console.log(`[Dewey Resolve] Matched hardware entity: "${entity.title}" with ${images.length} image assets`);
      return res.status(200).json({
        found: true,
        game: {
          title: game.title,
          platform: game.platform,
          developer: game.developer || '',
          publisher: game.publisher || '',
          genre: game.genre || '',
          releaseDate: game.releaseDate || '',
          year: '',
          notes: game.notes || '',
          videoUrl: '',
          series: game.series || '',
          maxPlayers: game.maxPlayers || '',
          entityType: 'hardware',
        },
        images: finalImages,
        videos: video ? [video] : [],
        primaryImage: finalImages[0] || null,
        primaryVideo: video || null,
        primaryMedia: responsePrimaryMedia,
        source: responseSource,
        sourceTree: primaryMediaSourceTree,
        mediaSourceTree: primaryMediaSourceTree,
        primaryMediaSourceTree,
        mediaOnlyArchiveMatch: false,
        playableMetadata: true,
        ...buildTitleTruthFields({}, game, {
          requestedTitle: entity.title,
          matchStrategy: 'hardware_entity',
        }),
        diagnostics: {
          matchStrategy: 'hardware_entity',
          manifestHit: Boolean(diagnostics.manifestHit),
          selectedVideoFilename: diagnostics.selectedVideoFilename || '',
        },
        matchStrategy: 'hardware_entity',
        manifestHit: Boolean(diagnostics.manifestHit),
        selectedVideoFilename: diagnostics.selectedVideoFilename || '',
        ...webFallbackResponseFields(webFallbackAttempted, webFallback),
      });
    }

    const multiSubjectMentions = findMultiSubjectTitleMentions(resolveQuery);
    if (multiSubjectMentions.length > 1) {
      const webFallback = buildWebFallbackState();
      const requestedTitle = multiSubjectMentions.map(mention => mention.title).join(' and ');
      logTiming(turnId, 'local_resolver_end', localStartedAt, {
        found: false,
        source: 'needs_clarification',
        requestedTitle,
        clarificationType: 'multi_subject_media_request',
      });
      console.log(`[Dewey Resolve] Multi-subject clarification needed for "${requestedTitle}"`);
      return res.status(200).json({
        found: false,
        game: null,
        images: [],
        videos: [],
        primaryImage: null,
        primaryVideo: null,
        primaryMedia: null,
        source: 'needs_clarification',
        sourceTree: '',
        mediaSourceTree: '',
        needsClarification: true,
        clarificationType: 'multi_subject_media_request',
        requestedTitle,
        ambiguityCandidates: multiSubjectMentions,
        requestedMediaFound: false,
        localAlternateUsed: false,
        crossPlatformAlternateUsed: false,
        diagnostics: {
          matchStrategy: 'multi_subject_media_request',
          manifestHit: false,
          selectedVideoFilename: '',
        },
        matchStrategy: 'multi_subject_media_request',
        manifestHit: false,
        selectedVideoFilename: '',
        ...webFallbackResponseFields(false, webFallback),
      });
    }

    // Extract game subject from raw user text
    let subjectMatch = extractSubjectMatch(resolveQuery);
    let game = subjectMatch.game;

    if (!game) {
      const artworkSubjectMatch = extractDeweyArtworkSubjectMatch(resolveQuery);
      if (artworkSubjectMatch.needsClarification) {
        const webFallback = buildWebFallbackState();
        logTiming(turnId, 'local_resolver_end', localStartedAt, {
          found: false,
          source: 'needs_clarification',
          requestedTitle: artworkSubjectMatch.requestedTitle,
        });
        console.log(`[Dewey Resolve] Artwork platform clarification needed for "${artworkSubjectMatch.requestedTitle}"`);
        return res.status(200).json({
          found: false,
          game: null,
          images: [],
          primaryImage: null,
          primaryMedia: null,
          source: 'needs_clarification',
          sourceTree: 'dewey_artwork',
          mediaSourceTree: 'dewey_artwork',
          needsClarification: true,
          clarificationType: 'platform_context',
          requestedTitle: artworkSubjectMatch.requestedTitle,
          ambiguityCandidates: artworkSubjectMatch.candidates || [],
          diagnostics: {
            matchStrategy: artworkSubjectMatch.matchStrategy || 'dewey_artwork_platform_ambiguous',
            manifestHit: false,
            selectedVideoFilename: '',
          },
          matchStrategy: artworkSubjectMatch.matchStrategy || 'dewey_artwork_platform_ambiguous',
          manifestHit: false,
          selectedVideoFilename: '',
          ...webFallbackResponseFields(false, webFallback),
        });
      }

      if (artworkSubjectMatch.game) {
        subjectMatch = artworkSubjectMatch;
        game = artworkSubjectMatch.game;
        console.log(`[Dewey Resolve] Matched Dewey artwork-only subject: "${game.title}" (${game.platform})`);
      }
    }

    if (!game) {
      const titlelessPronounQuery = isTitlelessPronounMediaQuery(raw);
      const webFallback = buildWebFallbackState();
      logTiming(turnId, 'local_resolver_end', localStartedAt, {
        found: false,
        imageCount: 0,
        source: 'none',
        titlelessPronounQuery,
        webFallbackAttempted: false,
        webFallbackStatus: webFallback.status,
      });
      console.log('[Dewey Resolve] No game subject found in message');
      return res.status(200).json({
        found: false,
        game: null,
        images: [],
        primaryImage: null,
        primaryMedia: null,
        source: 'none',
        titlelessPronounQuery,
        requestedTitle: subjectMatch.matchedTitle || '',
        requestedTitleText: subjectMatch.originalRequestedTitle || subjectMatch.matchedTitle || '',
        preferredPlatform: subjectMatch.preferredPlatform || '',
        preferredPlatforms: subjectMatch.preferredPlatforms || [],
        catalogStatus: /preferred_platform_miss/.test(subjectMatch.matchStrategy || '') ? 'platform_mismatch' : 'miss',
        diagnostics: {
          matchStrategy: subjectMatch.matchStrategy || 'none',
          preferredPlatform: subjectMatch.preferredPlatform || '',
          manifestHit: false,
          selectedVideoFilename: '',
        },
        matchStrategy: subjectMatch.matchStrategy || 'none',
        manifestHit: false,
        selectedVideoFilename: '',
        ...webFallbackResponseFields(false, webFallback),
      });
    }

    console.log(`[Dewey Resolve] Matched: "${game.title}" (${game.platform})`);
    const platformAmbiguity = getPlatformAmbiguityForSubject(resolveQuery, subjectMatch);
    // Resolve local media assets
    const {
      resolvedGame,
      primaryMedia,
      images,
      video,
      requestedMediaFound,
      requestedMediaType,
      localAlternates,
      diagnostics,
      crossPlatformAlternateUsed,
      originalResolvedGame,
    } = resolvePreferredMedia(game, resolveQuery);
    const activeGame = enrichGameWithDeweyKnowledge(resolvedGame || game);
    if (
      platformAmbiguity.needsClarification &&
      !canUseResolvedArcadeMediaForAmbiguousSubject({
        game: activeGame,
        primaryMedia,
        requestedMediaFound,
        requestedMediaType,
      })
    ) {
      const webFallback = buildWebFallbackState();
      logTiming(turnId, 'local_resolver_end', localStartedAt, {
        found: false,
        source: 'needs_clarification',
        requestedTitle: platformAmbiguity.requestedTitle,
      });
      console.log(`[Dewey Resolve] Platform clarification needed for "${platformAmbiguity.requestedTitle}"`);
      return res.status(200).json({
        found: false,
        game: null,
        images: [],
        primaryImage: null,
        primaryMedia: null,
        source: 'needs_clarification',
        needsClarification: true,
        clarificationType: 'platform_context',
        requestedTitle: platformAmbiguity.requestedTitle,
        ambiguityCandidates: platformAmbiguity.candidates,
        diagnostics: {
          matchStrategy: subjectMatch.matchStrategy || 'unknown',
          manifestHit: false,
          selectedVideoFilename: '',
        },
        matchStrategy: subjectMatch.matchStrategy || 'unknown',
        manifestHit: false,
        selectedVideoFilename: '',
        ...webFallbackResponseFields(false, webFallback),
      });
    }
    let finalImages = images;
    let finalPrimaryMedia = primaryMedia;
    let webFallbackAttempted = false;
    let webFallback = buildWebFallbackState();
    let localAlternateUsed = false;
    let localAlternateNote = '';
    const localAlternateImages = Array.isArray(localAlternates) ? localAlternates : [];
    const hasAnyLocalMedia = Boolean(
      (Array.isArray(images) && images.length > 0) ||
      localAlternateImages.length > 0 ||
      video,
    );

    if (!requestedMediaFound) {
      if (hasAnyLocalMedia) {
        localAlternateUsed = true;
        finalImages = finalImages.length ? finalImages : localAlternateImages;
        finalPrimaryMedia = localAlternateImages[0] || video || finalPrimaryMedia || finalImages[0] || null;
        localAlternateNote = buildLocalAlternateNote(
          requestedMediaType || activeVisualIntent || 'requested media',
          finalPrimaryMedia,
        );
      } else {
        webFallbackAttempted = true;
        webFallback = await runWebFallback(turnId, {
          title: activeGame.title,
          mediaType: requestedMediaType || activeVisualIntent || resolveQuery,
          query: resolveQuery,
        });
        if (webFallback.images.length) {
          finalImages = webFallback.images;
          finalPrimaryMedia = webFallback.images[0];
        }
      }
    }
    const mediaOnlyArchiveMatch = Boolean(activeGame.mediaOnlyArchiveMatch || subjectMatch.mediaOnlyArchiveMatch);
    const playableMetadata = !mediaOnlyArchiveMatch;
    const responsePrimaryMedia = finalPrimaryMedia || finalImages[0] || video || null;
    const bundleImages = localAlternateImages.length ? localAlternateImages : finalImages;
    const consoleBundle = buildConsoleMediaBundle(activeGame, resolveQuery, { images: bundleImages, video });
    const primaryMediaSourceTree = mediaSourceTreeFromAsset(responsePrimaryMedia);
    const responseSource = mediaSourceFromResult({
      webFallback,
      primaryMedia: responsePrimaryMedia,
      mediaOnlyArchiveMatch,
      defaultSource: 'launchbox-xml',
    });
    logTiming(turnId, 'local_resolver_end', localStartedAt, {
      found: true,
      imageCount: images.length,
      source: responseSource,
      mediaSourceTree: primaryMediaSourceTree,
      requestedMediaFound: Boolean(requestedMediaFound),
      manifestHit: Boolean(diagnostics?.manifestHit),
      selectedVideoFilename: diagnostics?.selectedVideoFilename || '',
      webFallbackAttempted,
      webFallbackStatus: webFallback.status,
      localAlternateUsed,
      crossPlatformAlternateUsed: Boolean(crossPlatformAlternateUsed),
    });
    console.log(`[Dewey Resolve] Resolved ${images.length} image assets${video ? ' plus video snap' : ''} for "${activeGame.title}" (${activeGame.platform})`);

    return res.status(200).json({
      found: true,
      game: {
        title: activeGame.title,
        platform: activeGame.platform,
        developer: activeGame.developer || '',
        publisher: activeGame.publisher || '',
        genre: activeGame.genre || '',
        releaseDate: activeGame.releaseDate || '',
        year: activeGame.releaseDate ? activeGame.releaseDate.split('-')[0] : '',
        notes: activeGame.notes || '',
        videoUrl: activeGame.videoUrl || '',
        series: activeGame.series || '',
        maxPlayers: activeGame.maxPlayers || '',
        archivePlatform: activeGame.archivePlatform || '',
        mediaOnlyArchiveMatch,
        playableMetadata,
        knowledgeMetadata: Boolean(activeGame.knowledgeMetadata),
        knowledgeSource: activeGame.knowledgeSource || '',
      },
      images: finalImages,
      localAlternates: localAlternateImages,
      videos: video ? [video] : [],
      contextMedia: consoleBundle.contextMedia,
      manuals: consoleBundle.manuals,
      primaryImage: finalImages[0] || null,
      primaryVideo: video || null,
      primaryManual: consoleBundle.primaryManual,
      primaryMedia: responsePrimaryMedia,
      source: responseSource,
      sourceTree: primaryMediaSourceTree,
      mediaSourceTree: primaryMediaSourceTree,
      primaryMediaSourceTree,
      mediaOnlyArchiveMatch,
      playableMetadata,
      ...knowledgeDiagnosticsForGame(activeGame, mediaOnlyArchiveMatch),
      ...buildTitleTruthFields(subjectMatch, activeGame),
      originalResolvedTitle: originalResolvedGame?.title || '',
      originalResolvedPlatform: originalResolvedGame?.platform || '',
      requestedMediaFound: Boolean(requestedMediaFound),
      requestedMediaType: requestedMediaType || '',
      localAlternateUsed,
      crossPlatformAlternateUsed: Boolean(crossPlatformAlternateUsed),
      localAlternateNote,
      diagnostics: {
        matchStrategy: subjectMatch.matchStrategy || 'unknown',
        ...knowledgeDiagnosticsForGame(activeGame, mediaOnlyArchiveMatch),
        manifestHit: Boolean(diagnostics?.manifestHit),
        selectedVideoFilename: diagnostics?.selectedVideoFilename || '',
        manualStatus: consoleBundle.manualStatus,
        videoStatus: consoleBundle.videoStatus,
      },
      matchStrategy: subjectMatch.matchStrategy || 'unknown',
      manifestHit: Boolean(diagnostics?.manifestHit),
      selectedVideoFilename: diagnostics?.selectedVideoFilename || '',
      ...webFallbackResponseFields(webFallbackAttempted, webFallback),
    });
  } catch (error) {
    const status = Number.isInteger(error?.status) ? error.status : 500;
    const code = error?.code || error?.name || 'resolve_failed';
    const details = error?.details || {};
    const message = error?.message || 'Dewey media resolution failed.';
    console.error('[Dewey Resolve] unexpected failure:', {
      code,
      message,
      details,
    });
    return res.status(status).json({
      error: code,
      message,
      diagnostic: {
        reason: 'resolve_error',
        persona: 'dewey',
        code,
        details,
      },
    });
  }
});

/**
 * GET /api/dewey/resolve/health
 * Returns index health and stats.
 */
router.get('/health', (req, res) => {
  const stats = getIndexStats();
  res.status(200).json({
    status: stats.ready ? 'ok' : 'initializing',
    ...stats
  });
});

export default router;
