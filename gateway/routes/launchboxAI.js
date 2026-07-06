/**
 * LaunchBox LoRa AI Chat Route
 * Created: 2025-10-06
 *
 * LoRa normalizes each turn, classifies intent once, routes through an
 * explicit state machine, then dispatches to deterministic handlers or the
 * chat/tool loop.
 */

import express from 'express';
import { fetchWithRetry } from '../lib/http.js';
import { buildSupabaseProxyHeaders, hasSupabaseProxyAuthConfig } from '../lib/supabaseProxyAuth.js';
import { getBackendStartupStatus, isBackendFullyReady, isBackendReachable } from '../startup_manager.js';
import { launchboxToolDefinitions, launchboxTools, setFastapiUrl, setClientContext } from '../tools/launchbox.js';
import { sendTelemetry } from '../services/supabase_client.js';
import { getEnvAnthropicModel, getEnvGeminiModel, getGeminiModelFallback, resolvePanelConfig } from '../services/panel_config_resolver.js';
import { getPlatformMetadata, resolvePlatform } from '../services/platformResolver.js';
import { findIndexedGames } from '../services/launchboxIndex.js';
import {
  dedupeCandidatesById,
  exactTitleCandidates,
  findDominantLastOfferedCandidate,
  resolveFreshTitleCandidates,
  resolveTitleAcrossPlatforms,
  resolveTitleOnPlatform
} from '../services/titleResolution.js';
import { parseRefinementText, applyRefinement } from '../utils/refinementParser.js';
import { sessionStore as supabaseSessionStore, SessionState, SESSION_TTL_MS, PENDING_SELECTION_TTL_MS, invoke as gemInvoke, executeToolCallingLoop } from '../gems/aa-lora/index.js';
// Gem-Agent Refactor: Extracted modules from launchboxAI.js
import { buildSystemPrompt } from '../gems/aa-lora/system_prompt.js';
import {
  extractGameName,
  isRelaunchRequest,
  resolveGame,
  launchGame,
  handleRelaunch
} from '../gems/aa-lora/fast_path.js';
import {
  normalize,
  normalizeGameTitleAliases,
  normalizeTitleForMatch,
  parseRequestedGame,
  stripTrailingVoiceAside,
  stringifyCandidates
} from '../gems/aa-lora/parsers.js';
import {
  buildGeneralBrowseReply,
  buildPlatformBrowseReply,
  detectGeneralBrowseIntent,
  detectPlatformBrowseIntent,
  flattenResolveSuggestions,
  getPrimaryResolvedCandidate,
  getResolveCandidatePool,
  inferPendingPlatformHint,
  isGenericBrowseTitle,
  shouldAutoLaunchResolvedCandidate
} from '../gems/aa-lora/reliable_routing.js';
import {
  buildLibraryBrowseNarrowingReply,
  buildLibraryBrowseReply,
  buildLibraryClarificationReply,
  buildLibraryCountReply,
  buildSelectionReply,
  buildSingleLaunchConfirmationResponse,
  cancelCandidateEnvelope,
  createCandidateEnvelope,
  extractLibraryBrowseSubject,
  extractLibraryQuestionSubject,
  extractPlatformHintFromText,
  expireCandidateEnvelope,
  filterBrowseGamesForSubject,
  filterCandidatesByPlatform,
  findBrowseCandidateByTitle,
  findExactTitleCandidate,
  formatChoiceSeries,
  friendlyPlatformLabel,
  friendlyTitleLabel,
  getCanonicalPacManArcadeTitle,
  getCanonicalPacManVariantArcade,
  getLaunchSafeCandidateFromEnvelope,
  getLoRaInputSource,
  hasLoRaBrowseIntent,
  isCandidateEnvelopeFresh,
  isAlternativeLaunchRejection,
  isAffirmativeLaunchConfirmation,
  isConversationResetUtterance,
  isExplicitLaunchRequest,
  isOriginalBrowseSelection,
  isVoiceInputSource,
  looksLikeFreshLibraryQuery,
  looksLikeLaunchConfirmationPrompt,
  looksLikeLibraryBrowseQuestion,
  looksLikeLibraryCountQuestion,
  looksLikeLibraryDiscoveryTurn,
  looksLikeRefinementOnly,
  looksLikeSelectionPrompt,
  LORA_CONVERSATION_STATES,
  normalizeBrowseTitleAlias,
  pickExactRequestedTitleCandidate,
  resolveLikelyLibrarySubject,
  selectCandidateByNumericChoice,
  selectCandidateEnvelopeByNumericChoice,
  selectOriginalBrowseCandidate,
  shouldResolveCanonicalPacManArcade,
  stripOriginalTitleQualifiers
} from '../gems/aa-lora/conversation_engine.js';
import { classifyTurn, LORA_INTENTS } from '../gems/aa-lora/intent_classifier.js';
import { LORA_MACHINE_ACTIONS, routeLoRaTurn } from '../gems/aa-lora/state_machine.js';

export {
  buildLibraryCountReply,
  buildSelectionReply,
  cancelCandidateEnvelope,
  createCandidateEnvelope,
  extractLibraryBrowseSubject,
  extractLibraryQuestionSubject,
  extractPlatformHintFromText,
  expireCandidateEnvelope,
  filterCandidatesByPlatform,
  findExactTitleCandidate,
  getCanonicalPacManVariantArcade,
  getLaunchSafeCandidateFromEnvelope,
  getLoRaInputSource,
  isCandidateEnvelopeFresh,
  isAlternativeLaunchRejection,
  isAffirmativeLaunchConfirmation,
  isConversationResetUtterance,
  isExplicitLaunchRequest,
  isOriginalBrowseSelection,
  isVoiceInputSource,
  findLaunchConfirmationCandidateFromReply,
  looksLikeLibraryBrowseQuestion,
  looksLikeLibraryCountQuestion,
  looksLikeLibraryDiscoveryTurn,
  LORA_CONVERSATION_STATES,
  normalizeBrowseTitleAlias,
  resolveLikelyLibrarySubject,
  selectCandidateByNumericChoice,
  selectCandidateEnvelopeByNumericChoice,
  selectOriginalBrowseCandidate,
  shouldResolveCanonicalPacManArcade,
  stripOriginalTitleQualifiers
};

const router = express.Router();

const ANTHROPIC_API = 'https://api.anthropic.com/v1/messages';
const DEFAULT_CABINET_ID = 'unknown-cabinet';

export function extractLatestUserMessage(messages = []) {
  if (!Array.isArray(messages)) return '';

  for (let index = messages.length - 1; index >= 0; index--) {
    const turn = messages[index];
    if (!turn || turn.role !== 'user') continue;

    const content = turn.content;
    if (typeof content === 'string' && content.trim()) {
      return content.trim();
    }
    if (Array.isArray(content)) {
      const text = content
        .map((block) => {
          if (!block) return '';
          if (typeof block === 'string') return block;
          if (typeof block.text === 'string') return block.text;
          if (typeof block.content === 'string') return block.content;
          return '';
        })
        .join('\n')
        .trim();
      if (text) return text;
    }
  }

  return '';
}

export function normalizeLoRaChatRequest(body = {}) {
  const explicitMessage = typeof body.message === 'string' ? body.message.trim() : '';
  const message = explicitMessage || extractLatestUserMessage(body.messages);
  const rawContext =
    body.context && typeof body.context === 'object'
      ? body.context
      : (body.extraContext && typeof body.extraContext === 'object' ? body.extraContext : {});
  const context = {
    ...rawContext,
    handoff: normalizeHandoffContext(rawContext?.handoff)
  };

  return { message, context };
}

function normalizeHandoffContext(rawHandoff = null) {
  if (!rawHandoff || typeof rawHandoff !== 'object') return null;
  const activeSubject = rawHandoff.active_subject && typeof rawHandoff.active_subject === 'object'
    ? rawHandoff.active_subject
    : {};
  const title = String(rawHandoff.title || activeSubject.title || '').trim();
  const platform = String(rawHandoff.platform || activeSubject.platform || '').trim();
  const topic = String(rawHandoff.topic || rawHandoff.summary || '').trim();
  const source = String(rawHandoff.source || rawHandoff.from || '').trim();
  if (!title && !topic) return null;
  return {
    title,
    platform,
    topic,
    source,
    summary: String(rawHandoff.summary || '').trim(),
    libraryEntry: rawHandoff.libraryEntry && typeof rawHandoff.libraryEntry === 'object'
      ? rawHandoff.libraryEntry
      : null
  };
}

function sanitizeLoRaSpokenText(value = '') {
  if (typeof value !== 'string') return value;
  return value
    // WHY(LORA-TTS-PLAIN-TEXT): model replies are also spoken aloud; emoji and decorative symbols produce awkward TTS.
    .replace(/[\u{1F1E6}-\u{1FAFF}]/gu, '')
    .replace(/[\u2600-\u27BF]/gu, '')
    .replace(/[\u200D\uFE0E\uFE0F]/g, '')
    .replace(/[–—]/g, '-')
    .replace(/\s{2,}/g, ' ')
    .trim();
}

export function withPanelReply(payload) {
  if (!payload || typeof payload !== 'object') {
    return payload;
  }
  const sanitizedPayload = { ...payload };
  if (typeof sanitizedPayload.response === 'string') {
    sanitizedPayload.response = sanitizeLoRaSpokenText(sanitizedPayload.response);
  }
  if (typeof sanitizedPayload.message === 'string') {
    sanitizedPayload.message = sanitizeLoRaSpokenText(sanitizedPayload.message);
  }
  if (typeof sanitizedPayload.reply === 'string') {
    sanitizedPayload.reply = sanitizeLoRaSpokenText(sanitizedPayload.reply);
    return sanitizedPayload;
  }
  const text = typeof sanitizedPayload.response === 'string'
    ? sanitizedPayload.response
    : (typeof sanitizedPayload.message === 'string' ? sanitizedPayload.message : '');
  return text ? { ...sanitizedPayload, reply: text } : sanitizedPayload;
}

function buildSafeUserFailure(action = 'that request') {
  return `LoRa could not finish ${action} right now. Please try again in a moment.`;
}

export function getCabinetId(req) {
  return (
    req?.headers?.['x-device-id']
    || process.env.AA_DEVICE_ID
    || DEFAULT_CABINET_ID
  );
}

function resetLoRaConversationState(sess) {
  sess.chatState = SessionState.IDLE;
  sess.history = [];
  sess.lastCandidates = [];
  sess.lastTitle = null;
  sess.lastPlatform = null;
  sess.activeGameSubject = null;
  sess.pendingLaunch = null;
  sess.pendingLibraryQuestion = null;
  sess.pendingLibraryBrowse = null;
  sess.pendingShader = null;
  sess.readyToLaunchGameId = null;
  sess.lastLaunchedGameId = null;
  sess.lastLaunchedTitle = null;
  sess.lastLaunchedAt = null;
  sess.loraConversationState = LORA_CONVERSATION_STATES.IDLE;
}

function buildResetGreeting(req) {
  const rawUserName = req?.headers?.['x-user-name'] || '';
  const userName = rawUserName ? rawUserName.replace(/\s*\([^)]*\)\s*$/, '').trim() : '';
  return userName
    ? `Hey ${userName}, what are you in the mood for today?`
    : 'Hey there, what are you in the mood for today?';
}

function canonicalizeActiveGameTitle(title = '') {
  const cleaned = normalizeGameTitleAliases(title)
    .replace(/^["']+|["']+$/g, '')
    .replace(/\s+/g, ' ')
    .trim();
  const normalized = normalizeTitleForMatch(cleaned);
  if (!normalized || normalized.length < 2) return '';
  if (normalized === 'pac man' || normalized === 'pacman') return 'Pac-Man';
  if (normalized === 'ms pac man' || normalized === 'ms pacman') return 'Ms. Pac-Man';
  return cleaned;
}

function setActiveGameSubject(sess, title = '', platform = null) {
  const canonicalTitle = canonicalizeActiveGameTitle(title);
  if (!canonicalTitle) return;
  sess.activeGameSubject = {
    title: canonicalTitle,
    platform: platform || null,
    updatedAt: Date.now()
  };
  sess.lastTitle = canonicalTitle;
  if (platform) {
    sess.lastPlatform = platform;
  }
}

function getActiveGameSubjectTitle(sess) {
  return canonicalizeActiveGameTitle(
    sess?.activeGameSubject?.title ||
    sess?.lastTitle ||
    sess?.lastLaunchedTitle ||
    ''
  );
}

export function selectLaunchboxToolsForMessage(message = '', options = {}) {
  const allowLaunchTool = options.allowLaunchTool !== false;
  const launchIntent = options.launchIntent === true ||
    (options.launchIntent !== false && isExplicitLaunchRequest(message));
  if (allowLaunchTool && launchIntent) {
    return {
      toolDefinitions: launchboxToolDefinitions,
      tools: launchboxTools
    };
  }

  return {
    toolDefinitions: launchboxToolDefinitions.filter((tool) => tool?.name !== 'launch_game'),
    tools: Object.fromEntries(
      Object.entries(launchboxTools).filter(([name]) => name !== 'launch_game')
    )
  };
}

export function buildGeminiProxyPayload(systemPrompt, messages, options = {}) {
  return {
    model: options.model || getEnvGeminiModel('lora'),
    max_tokens: options.maxTokens || 1024,
    system: systemPrompt,
    tools: options.tools || launchboxToolDefinitions,
    panel: options.panel || 'lora',
    cabinet_id: options.cabinetId || DEFAULT_CABINET_ID,
    messages
  };
}

/**
 * GET /api/launchbox/ai/health
 * Aggregated health for LoRa panel: AI provider, backend AI, and plugin status.
 */
router.get('/ai/health', async (req, res) => {
  try {
    setFastapiUrl(req.app.locals.fastapiUrl);
    const fastapi = req.app.locals.fastapiUrl;
    const backendStartup = getBackendStartupStatus();

    // Provider configured at gateway level (direct key OR Supabase proxy)
    const providerConfigured = Boolean(
      process.env.ANTHROPIC_API_KEY ||
      process.env.CLAUDE_API_KEY ||
      hasSupabaseProxyAuthConfig()
    );

    // Backend AI health (tolerant): OK if backend reports OK OR provider configured at gateway
    let backendAi = { ok: false };
    try {
      const aiResp = await fetchWithRetry(`${fastapi}/api/ai/health`, { method: 'GET' });
      if (aiResp.ok) {
        backendAi = await aiResp.json();
        backendAi.ok = true;
      }
    } catch (error) {
      console.debug('[LaunchBox AI] Backend AI health check failed:', error.message);
    }
    // If gateway provider is configured, treat AI as available even if backend lacks /api/ai/health
    if (providerConfigured && !backendAi.ok) backendAi.ok = true;

    // Plugin status (optional)
    let plugin = { available: false };
    try {
      const plugResp = await fetchWithRetry(`${fastapi}/api/launchbox/plugin-status`, { method: 'GET' });
      if (plugResp.ok) plugin = await plugResp.json();
    } catch (error) {
      console.debug('[LaunchBox AI] Plugin status check failed:', error.message);
    }

    res.json({
      success: true,
      warming_up: !isBackendFullyReady(),
      provider: { configured: providerConfigured },
      backend: {
        url: fastapi,
        ai: backendAi,
        ready: backendStartup.ready,
        reachable: backendStartup.reachable,
        status: backendStartup.status,
        startup_error: backendStartup.startupError,
        elapsed_seconds: backendStartup.elapsedSeconds
      },
      plugin
    });
  } catch (error) {
    console.error('[LaunchBox AI] Health route failed:', error);
    res.status(500).json({ success: false, error: 'LaunchBox AI health check failed' });
  }
});

// Session persistence migrated to Supabase via gems/aa-lora/session_store.js
// The sessionStore is now backed by Supabase aa_lora_sessions table.
// See: GEMS_PIVOT_VIGILANCE.md for architecture details.
// SESSION_TTL_MS and PENDING_SELECTION_TTL_MS are imported from gems/aa-lora/index.js

let platformAliasesCache = null;
let platformAliasesCacheAt = 0;
async function getPlatformAliasesCached(backendUrl) {
  const now = Date.now();
  if (platformAliasesCache && (now - platformAliasesCacheAt) < (60 * 60 * 1000)) {
    return platformAliasesCache;
  }
  try {
    const resp = await fetchWithRetry(`${backendUrl}/api/launchbox/platform-aliases`, { method: 'GET' });
    if (resp.ok) {
      const data = await resp.json().catch(() => null);
      if (data && typeof data === 'object') {
        platformAliasesCache = data;
        platformAliasesCacheAt = now;
        return platformAliasesCache;
      }
    }
  } catch (error) {
    console.warn('[LoRa] Platform alias cache refresh failed:', error.message);
  }
  return platformAliasesCache || {};
}

function sessionKey(req) {
  return (req.headers['x-device-id'] || req.ip || 'anon').toString();
}

/**
 * Get session for a request (async, Supabase-backed)
 * Migrated from in-memory Map to Supabase persistence.
 * @param {import('express').Request} req
 * @returns {Promise<object>} Session object
 */
async function getSession(req) {
  const key = sessionKey(req);
  const now = Date.now();

  // Fetch from Supabase-backed SessionStore (with local cache)
  const sess = await supabaseSessionStore.get(key);

  // Check TTL - if session is stale, reset history to prevent echo
  if (sess.lastAccess && (now - sess.lastAccess) > SESSION_TTL_MS) {
    console.log(`[LoRa] Session ${key} expired, clearing history`);
    sess.history = [];
    sess.lastCandidates = [];
    sess.pendingLaunch = null;
    sess.pendingLibraryQuestion = null;
    sess.pendingLibraryBrowse = null;
    sess.activeGameSubject = null;
    sess.lastLaunchedGameId = null;
    sess.lastLaunchedTitle = null;
    sess.lastLaunchedAt = null;
    sess.chatState = SessionState.IDLE;
    sess.loraConversationState = LORA_CONVERSATION_STATES.IDLE;
  }

  sess.lastAccess = now;
  return sess;
}

/**
 * Save session state to Supabase (fire-and-forget for performance)
 * @param {import('express').Request} req
 * @param {object} sess
 */
function saveSession(req, sess) {
  const key = sessionKey(req);
  // Fire-and-forget - don't await to avoid blocking response
  supabaseSessionStore.set(key, sess).catch(err => {
    console.error('[LoRa] Session save error:', err.message);
  });
}

function buildLaunchboxBackendHeaders(req, cabinetId) {
  return {
    'Content-Type': 'application/json',
    'x-panel': 'launchbox',
    'x-device-id': cabinetId,
    'x-user-profile': req.headers['x-user-profile'] || '',
    'x-user-name': req.headers['x-user-name'] || '',
    'x-session-owner': req.headers['x-session-owner'] || ''
  };
}

function isPendingPlatformLibraryClarification(resolved) {
  return resolved?.type === 'platform' &&
    Array.isArray(resolved.candidates) &&
    resolved.candidates.length > 1;
}

function logLibraryCountFailure(resolved, error) {
  console.warn('[LoRa] Library count lookup failed:', {
    type: resolved?.type || 'unknown',
    subject: resolved?.canonical || resolved?.raw || 'unknown',
    error: error?.message || String(error)
  });
}

function extractTextContent(message) {
  if (!message) return '';
  if (typeof message === 'string') return message.trim();
  if (!Array.isArray(message.content)) return '';
  return message.content
    .filter(block => block?.type === 'text' && typeof block.text === 'string')
    .map(block => block.text)
    .join('\n')
    .trim();
}

function getLastAssistantText(sess) {
  const history = Array.isArray(sess?.history) ? sess.history : [];
  for (let i = history.length - 1; i >= 0; i -= 1) {
    if (history[i]?.role === 'assistant') {
      return extractTextContent(history[i]);
    }
  }
  return '';
}

function appendDeterministicChatHistory(sess, userText = '', assistantText = '') {
  // Deterministic replies bypass the model loop, so keep the same text history shape manually.
  const history = Array.isArray(sess.history) ? [...sess.history] : [];
  history.push({ role: 'user', content: [{ type: 'text', text: String(userText || '') }] });
  history.push({ role: 'assistant', content: [{ type: 'text', text: String(assistantText || '') }] });
  while (history.length > 10) history.shift();
  sess.history = history;
}

function hasVisibleNumberedChoices(text) {
  return /^\s*\d+[.)]\s+/m.test(text || '');
}

function buildPendingLaunchEnvelope({
  requestedTitle,
  candidates,
  originalCandidates,
  inputSource = 'typed',
  source = 'unknown',
  originalUserText = '',
  platformHint = null,
  selectedCandidate = null,
  state = null,
  requiresConfirmation = false,
  createdAt = Date.now(),
  updatedAt = null
} = {}) {
  const envelope = createCandidateEnvelope({
    candidates,
    originalCandidates,
    source,
    state,
    originalUserText,
    platformHint,
    selectedCandidate,
    requiresConfirmation,
    createdAt,
    updatedAt: updatedAt || createdAt
  });

  return {
    ...envelope,
    requestedTitle: requestedTitle || envelope.originalUserText || candidates?.[0]?.title || 'previous results',
    inputSource,
    requiresConfirmation
  };
}

function buildPendingBrowseEnvelope({
  subject,
  candidates,
  originalCandidates,
  source = 'unknown',
  originalUserText = '',
  platformHint = null,
  createdAt = Date.now(),
  updatedAt = null
} = {}) {
  const envelope = createCandidateEnvelope({
    candidates,
    originalCandidates,
    source,
    state: LORA_CONVERSATION_STATES.BROWSING,
    originalUserText,
    platformHint,
    createdAt,
    updatedAt: updatedAt || createdAt
  });

  return {
    ...envelope,
    subject,
    platform: platformHint || null
  };
}

function primePendingSelection(sess, candidates, now, requestedTitle = null, inputSource = 'typed') {
  const pool = Array.isArray(candidates)
    ? candidates.filter(candidate => candidate && candidate.id)
    : [];
  if (pool.length < 2) return false;

  sess.chatState = SessionState.PENDING_SELECTION;
  sess.pendingLaunch = buildPendingLaunchEnvelope({
    requestedTitle: requestedTitle || sess.lastTitle || pool[0]?.title || 'previous results',
    candidates: pool.slice(0, 5),
    originalCandidates: pool.slice(0, 10),
    inputSource,
    source: 'session_candidates',
    originalUserText: requestedTitle || sess.lastTitle || '',
    createdAt: now
  });
  sess.loraConversationState = sess.pendingLaunch.state;
  return true;
}

function shouldPromoteSelectionFromReply(replyText, candidates) {
  return Array.isArray(candidates)
    && candidates.length > 1
    && (looksLikeSelectionPrompt(replyText) || hasVisibleNumberedChoices(replyText));
}

function findLaunchConfirmationCandidateFromReply(replyText = '', candidates = []) {
  if (!looksLikeLaunchConfirmationPrompt(replyText) || !Array.isArray(candidates)) return null;
  const replyNorm = normalizeTitleForMatch(replyText);
  if (!replyNorm) return null;

  const matches = dedupeCandidatesById(candidates).filter(candidate => {
    const titleNorm = normalizeTitleForMatch(candidate?.title || '');
    return candidate?.id && titleNorm.length >= 4 && ` ${replyNorm} `.includes(` ${titleNorm} `);
  });

  return matches.length === 1 ? matches[0] : null;
}

async function resolveCanonicalPacManArcade(backendUrl, headers = {}, variant = 'original') {
  const title = getCanonicalPacManArcadeTitle(variant);
  const resolved = await resolveTitleOnPlatform(backendUrl, headers, title, 'Arcade MAME', 10);
  return resolved?.candidate || null;
}

async function launchCandidateFromGateway(backendUrl, candidate, headers = {}) {
  if (!candidate?.id) return null;
  const launchResp = await fetchWithRetry(`${backendUrl}/api/launchbox/launch/${candidate.id}`, {
    method: 'POST',
    headers
  }, { attempts: 0, timeoutMs: 10000 });
  const launchData = await launchResp.json().catch(() => ({}));
  if (!launchResp.ok) {
    console.warn(`[LoRa] Launch backend returned HTTP ${launchResp.status} for ${candidate.title || candidate.id}`);
    return {
      success: false,
      message: launchData?.message || launchData?.detail || `Launch backend returned HTTP ${launchResp.status}`
    };
  }
  return launchData;
}

export function isLaunchUnconfirmed(launchData = {}) {
  const method = String(launchData?.method_used || '').toLowerCase();
  const message = String(launchData?.message || '').toLowerCase();
  return (
    method.includes('unconfirmed') ||
    message.includes('could not be confirmed') ||
    message.includes('confirmation timed out')
  );
}

function buildLaunchIssuedButUnconfirmedReply(candidate = {}, launchData = {}) {
  const title = candidate?.title || launchData?.game_title || 'that game';
  const platform = candidate?.platform ? ` from ${candidate.platform}` : '';
  return `I sent ${title}${platform} to the launcher, but I could not confirm it opened. If nothing appears, try again or restart Arcade Assistant with start-aa.bat.`;
}

const AUTO_LAUNCH_UNDO_WINDOW_MS = 60 * 1000;
const POST_LAUNCH_CONTEXT_WINDOW_MS = 10 * 60 * 1000;
const AUTO_LAUNCH_UNDO_OFFER = "If that's not the one, say 'wrong game'.";

function appendAutoLaunchUndoOffer(reply = '') {
  const clean = String(reply || '').trim();
  return clean ? `${clean} ${AUTO_LAUNCH_UNDO_OFFER}` : AUTO_LAUNCH_UNDO_OFFER;
}

function getLaunchUndoCandidates(candidates = [], launchedId = null) {
  const seen = new Set();
  const launchedKey = launchedId === null || launchedId === undefined ? null : String(launchedId);
  return (Array.isArray(candidates) ? candidates : [])
    .filter(candidate => candidate && candidate.id && String(candidate.id) !== launchedKey)
    .filter(candidate => {
      const key = String(candidate.id);
      if (seen.has(key)) return false;
      seen.add(key);
      return true;
    })
    .slice(0, 10);
}

function hasRecentAutoLaunch(sess, now = Date.now()) {
  const launchedAt = Number(sess?.lastLaunchedAt || 0);
  return Boolean(
    sess?.lastLaunchedGameId &&
    Number.isFinite(launchedAt) &&
    launchedAt > 0 &&
    now - launchedAt <= AUTO_LAUNCH_UNDO_WINDOW_MS
  );
}

function hasRecentLaunchConversationContext(sess, now = Date.now()) {
  const launchedAt = Number(sess?.lastLaunchedAt || 0);
  return Boolean(
    sess?.lastLaunchedGameId &&
    Number.isFinite(launchedAt) &&
    launchedAt > 0 &&
    now - launchedAt <= POST_LAUNCH_CONTEXT_WINDOW_MS
  );
}

function getPostLaunchAcknowledgementRemainder(rawText = '') {
  const text = normalize(rawText).replace(/\s+/g, ' ').trim();
  if (!text) return null;
  // WHY(LORA-POST-LAUNCH): praise after a successful launch is context unless the rest is a new command.
  const acknowledgementPattern = /^(?:that\s+was\s+)?(?:awesome|great|cool|fun|nice|good|perfect|excellent|amazing|sweet|wonderful|that\s+worked|it\s+worked|thanks|thank\s+you|appreciate\s+it|nice\s+one|good\s+stuff)(?:\s+lora)?(?:[\s,.!?;:-]+(?<remainder>.*))?$/i;
  const match = text.match(acknowledgementPattern);
  if (!match) return null;
  return normalize(match.groups?.remainder || '').trim();
}

function buildPostLaunchAcknowledgementReply(sess = {}) {
  const title = sess.lastLaunchedTitle || getActiveGameSubjectTitle(sess) || 'that game';
  const platform = sess.lastPlatform ? ` from ${friendlyPlatformLabel(sess.lastPlatform) || sess.lastPlatform}` : '';
  return `Glad ${title}${platform} worked. Want another game, or should we look through the library?`;
}

function looksLikePostLaunchCommand(remainder = '') {
  const text = normalize(remainder);
  if (!text) return false;
  if (isExplicitLaunchRequest(text) || isAffirmativeLaunchConfirmation(text) || isAlternativeLaunchRejection(text)) return true;
  // WHY(LORA-POST-LAUNCH): users often chain praise into "now I want to play X"; that must stay a launch.
  if (/\b(?:i|we)\s+(?:want|wanna|would\s+like|d\s+like|would\s+love|d\s+love)\s+(?:to\s+)?(?:play|launch|start|run|open|load|boot)\s+\S/i.test(text)) return true;
  if (/\b(?:let'?s|how\s+about)\s+(?:play|launch|start|run|open|load|boot)?\s*\S/i.test(text)) return true;
  if (looksLikeLibraryBrowseQuestion(text) || looksLikeLibraryCountQuestion(text) || extractPossessionQuestionTitle(text)) return true;
  const parsed = parseRequestedGame(text);
  return Boolean(normalizeTitleForMatch(parsed?.title) && parsed?.platform);
}

function buildPostLaunchLocalReply(sess = {}, originalText = '') {
  const acknowledgementRemainder = getPostLaunchAcknowledgementRemainder(originalText);
  if (acknowledgementRemainder === null) return null;
  if (!acknowledgementRemainder) return buildPostLaunchAcknowledgementReply(sess);
  const remainder = acknowledgementRemainder;

  if (looksLikePostLaunchCommand(remainder)) return null;

  const title = sess.lastLaunchedTitle || getActiveGameSubjectTitle(sess) || 'that game';
  const platform = sess.lastPlatform ? ` from ${friendlyPlatformLabel(sess.lastPlatform) || sess.lastPlatform}` : '';
  return `Got it. ${title}${platform} is still my last launch. Tell me the next game or platform when you're ready.`;
}

function buildUndoCandidateLabel(candidate = {}) {
  const title = candidate.title || 'that game';
  const platform = candidate.platform ? ` on ${friendlyPlatformLabel(candidate.platform) || candidate.platform}` : '';
  const year = candidate.year ? ` (${candidate.year})` : '';
  return `${title}${platform}${year}`;
}

function buildAutoLaunchUndoSelectionReply(sess, candidates = []) {
  const launchedTitle = sess?.lastLaunchedTitle || 'that launch';
  const labels = candidates.slice(0, 5).map(buildUndoCandidateLabel).filter(Boolean);
  if (labels.length <= 0) {
    return `I can't roll back ${launchedTitle} from here, and I don't have the alternate matches anymore. Tell me what to launch instead.`;
  }
  return `Okay, I won't treat ${launchedTitle} as the final pick. Which one did you want instead: ${formatChoiceSeries(labels)}?`;
}

function primeAutoLaunchUndoSelection(sess, candidates, now, inputSource = 'typed', originalUserText = '') {
  const pool = getLaunchUndoCandidates(candidates, sess?.lastLaunchedGameId);
  if (pool.length <= 0) return false;

  sess.chatState = SessionState.PENDING_SELECTION;
  sess.pendingLaunch = buildPendingLaunchEnvelope({
    requestedTitle: sess.lastLaunchedTitle || 'the previous launch',
    candidates: pool.slice(0, 5),
    originalCandidates: pool,
    inputSource,
    source: 'auto_launch_undo',
    originalUserText,
    createdAt: now
  });
  sess.loraConversationState = sess.pendingLaunch.state;
  sess.lastCandidates = pool;
  return true;
}

function applyLaunchSuccessToSession(sess, candidate, launchData, options = {}) {
  sess.chatState = 'IDLE';
  sess.pendingLaunch = null;
  sess.pendingLibraryQuestion = null;
  sess.pendingLibraryBrowse = null;
  sess.loraConversationState = LORA_CONVERSATION_STATES.IDLE;
  sess.lastCandidates = getLaunchUndoCandidates(options.candidates, candidate.id);
  sess.lastTitle = candidate.title || launchData?.game_title || sess.lastTitle;
  sess.lastPlatform = candidate.platform || sess.lastPlatform;
  sess.lastLaunchedGameId = candidate.id;
  sess.lastLaunchedTitle = candidate.title || launchData?.game_title || sess.lastLaunchedTitle;
  sess.lastLaunchedAt = Date.now();
  setActiveGameSubject(sess, candidate.title || launchData?.game_title || sess.lastLaunchedTitle, candidate.platform || null);
}

function stripLeadingRequestFiller(rawText = '') {
  const original = normalize(rawText);
  let text = original;
  let changed = true;
  while (changed && text) {
    changed = false;
    // WHY(LORA-POST-LAUNCH): voice follow-ups often say "that was awesome. launch ..." before the next command.
    const next = text
      .replace(/^(?:that\s+was\s+(?:awesome|great|cool|fun|nice|good)|thanks|thank\s+you|ok(?:ay)?\s+cool|ok(?:ay)?|cool|uh+|um+|so|now)[,.!\s]+/i, '')
      .replace(/^(?:and\s+)?now\s+/i, '');
    if (next !== text) {
      text = next.trim();
      changed = true;
    }
  }
  return text || original;
}

function extractPossessionQuestionTitle(rawText = '') {
  const text = stripLeadingRequestFiller(rawText)
    .replace(/[?.!]+$/g, '')
    .trim();
  const patterns = [
    /^(?:do\s+(?:you|we)\s+have)\s+(?:any\s+)?(.+)$/i,
    /^(?:don(?:'|\u2019)?t\s+(?:you|we)\s+have|dont\s+(?:you|we)\s+have)\s+(?:any\s+)?(.+)$/i,
    /^(?:got\s+any|have\s+any)\s+(.+)$/i
  ];

  for (const pattern of patterns) {
    const match = text.match(pattern);
    if (match?.[1]) return normalizeBrowseTitleAlias(match[1]);
  }
  return '';
}

function looksLikeFreshTitleText(rawText = '') {
  const text = stripLeadingRequestFiller(rawText);
  const normalized = normalizeTitleForMatch(text);
  if (!normalized || normalized.split(/\s+/).length > 8) return false;
  if (looksLikeLibraryCountQuestion(text) || looksLikeLibraryBrowseQuestion(text)) return false;
  const parsed = parseRequestedGame(text);
  const platformOnly = extractPlatformHintFromText(text) && !normalizeTitleForMatch(parsed.title);
  if (platformOnly) return false;
  return /[a-z0-9]/i.test(normalized);
}

function buildPossessionReply(candidate = {}) {
  const title = candidate?.title || 'that game';
  const platform = friendlyPlatformLabel(candidate?.platform) || candidate?.platform || 'the library';
  return `Yes - ${title} is on ${platform}. Want me to start it?`;
}

function candidateMatchesPlatform(candidate = null, platform = '') {
  if (!candidate?.id || !platform) return false;
  return filterCandidatesByPlatform([candidate], platform).length === 1;
}

const PENDING_REFINEMENT_TITLE_STOP_WORDS = new Set([
  'a',
  'an',
  'any',
  'arcade',
  'atari',
  'do',
  'does',
  'for',
  'from',
  'game',
  'games',
  'got',
  'have',
  'mame',
  'on',
  'please',
  'the',
  'version',
  'we',
  'with',
  'you'
]);

function getPendingLaunchCandidatePool(pendingLaunch = null) {
  const seen = new Set();
  const pool = [
    ...(Array.isArray(pendingLaunch?.originalCandidates) ? pendingLaunch.originalCandidates : []),
    ...(Array.isArray(pendingLaunch?.candidates) ? pendingLaunch.candidates : []),
    pendingLaunch?.selectedCandidate
  ].filter(candidate => candidate?.id);

  return pool.filter((candidate) => {
    const key = String(candidate.id);
    if (seen.has(key)) return false;
    seen.add(key);
    return true;
  });
}

function getMeaningfulPendingRefinementTokens(text = '') {
  return normalizeTitleForMatch(text)
    .split(/\s+/)
    .filter(token => token.length >= 4 && !PENDING_REFINEMENT_TITLE_STOP_WORDS.has(token));
}

function candidateTitleContainsAnyToken(candidate = null, tokens = []) {
  const title = normalizeTitleForMatch(candidate?.title || '');
  return tokens.some(token => title.includes(token));
}

function looksLikeTargetedPendingLaunchRefinement(rawText = '', pendingLaunch = null) {
  const candidates = getPendingLaunchCandidatePool(pendingLaunch);
  if (candidates.length <= 0) return false;

  const cleaned = stripTrailingVoiceAside(rawText);
  const parsed = parseRequestedGame(cleaned);
  const platformHint = parsed.platform || extractPlatformHintFromText(cleaned);
  const platformMatches = platformHint ? filterCandidatesByPlatform(candidates, platformHint) : [];

  const titleText = normalizeBrowseTitleAlias(parsed.title || cleaned);
  const titleTokens = getMeaningfulPendingRefinementTokens(titleText);
  const titleMatches = titleTokens.length > 0
    ? candidates.filter(candidate => candidateTitleContainsAnyToken(candidate, titleTokens))
    : [];

  if (!platformHint && titleMatches.length > 0 && titleTokens.length >= 2) return true;
  if (platformMatches.length <= 0) return false;
  if (platformMatches.length === 1 && titleTokens.length === 0) return true;
  if (platformMatches.some(platformMatch => titleMatches.some(titleMatch => titleMatch.id === platformMatch.id))) return true;

  const requestedTitle = normalizeTitleForMatch(pendingLaunch?.requestedTitle || '');
  const normalizedTitleText = normalizeTitleForMatch(titleText);
  return Boolean(
    requestedTitle &&
    normalizedTitleText &&
    (normalizedTitleText.includes(requestedTitle) || requestedTitle.includes(normalizedTitleText))
  );
}

function buildPlatformMismatchConfirmationResponse(requestedTitle = '', candidate = {}, requestedPlatform = '') {
  const heardTitle = friendlyTitleLabel(requestedTitle) || requestedTitle || candidate?.title || 'that title';
  const title = friendlyTitleLabel(candidate?.title) || candidate?.title || heardTitle;
  const actualPlatform = friendlyPlatformLabel(candidate?.platform) || candidate?.platform || 'another platform';
  const wantedPlatform = friendlyPlatformLabel(requestedPlatform) || requestedPlatform || 'that platform';
  return `I heard "${heardTitle}" as ${title}. I have ${title} on ${actualPlatform}, not ${wantedPlatform}. Say yes to launch that one, or tell me another title or platform.`;
}

async function launchResolvedCandidateFromRoute({
  req,
  res,
  sess,
  cabinetId,
  candidate,
  candidates = [],
  replyTitle = null
}) {
  const launchHeaders = buildLaunchboxBackendHeaders(req, cabinetId);
  const launchData = await launchCandidateFromGateway(req.app.locals.fastapiUrl, candidate, launchHeaders);
  if (launchData?.success) {
    applyLaunchSuccessToSession(sess, candidate, launchData, { candidates });
    saveSession(req, sess);
    res.json({
      success: true,
      response: appendAutoLaunchUndoOffer(`Launching ${replyTitle || candidate.title}!`),
      rounds: 0,
      game_launched: true
    });
    return true;
  }
  console.warn(`[LoRa] Superseded launch failed for ${candidate?.title || candidate?.id}:`, launchData?.message || 'unknown launch failure');
  return false;
}

async function tryHandleContextualBareTitleResolution({
  req,
  res,
  sess,
  cabinetId,
  inputSource,
  now,
  msgRaw
}) {
  if (isExplicitLaunchRequest(msgRaw) || !looksLikeFreshTitleText(msgRaw)) return false;
  const contextPlatform = sess.lastPlatform || sess.activeGameSubject?.platform || null;
  if (!contextPlatform) return false;

  const headers = buildLaunchboxBackendHeaders(req, cabinetId);
  const resolved = await resolveFreshTitleCandidates(req.app.locals.fastapiUrl, headers, msgRaw, contextPlatform);
  const strongCandidates = dedupeCandidatesById(resolved?.strongCandidates || []);
  if (strongCandidates.length <= 0) return false;

  sess.chatState = SessionState.PENDING_SELECTION;
  sess.pendingLibraryBrowse = null;
  sess.pendingLaunch = buildPendingLaunchEnvelope({
    requestedTitle: resolved.requestedTitle,
    candidates: strongCandidates.slice(0, 5),
    originalCandidates: strongCandidates,
    inputSource,
    source: 'active_platform_title_context',
    state: strongCandidates.length === 1 ? LORA_CONVERSATION_STATES.AWAITING_CONFIRMATION : null,
    originalUserText: msgRaw,
    platformHint: contextPlatform,
    selectedCandidate: strongCandidates.length === 1 ? strongCandidates[0] : null,
    requiresConfirmation: true,
    createdAt: now
  });
  sess.loraConversationState = sess.pendingLaunch.state;
  sess.lastCandidates = strongCandidates.slice(0, 10);
  sess.lastTitle = resolved.requestedTitle;
  saveSession(req, sess);
  res.json({
    success: true,
    response: strongCandidates.length > 1
      ? buildSelectionReply(strongCandidates, resolved.requestedTitle)
      : buildSingleLaunchConfirmationResponse(resolved.requestedTitle, strongCandidates[0]),
    rounds: 0,
    game_launched: false
  });
  return true;
}

async function fetchLibraryBrowseGames(backendUrl, subject, platform = null, headers = {}) {
  const params = new URLSearchParams({
    search: subject || '',
    limit: '100',
    exclude_lora_specialized: '1'
  });
  if (platform) params.set('platform', platform);

  const response = await fetchWithRetry(`${backendUrl}/api/launchbox/games?${params.toString()}`, {
    method: 'GET',
    headers
  }, { attempts: 0, timeoutMs: 8000 });
  if (!response.ok) throw new Error(`Backend error: ${response.status}`);
  const payload = await response.json().catch(() => null);
  const games = Array.isArray(payload)
    ? payload
    : (Array.isArray(payload?.games) ? payload.games : []);
  return filterBrowseGamesForSubject(subject, games);
}

const CONCEPTUAL_GENRE_RULES = [
  {
    key: 'puzzle',
    label: 'puzzle',
    pattern: /\b(?:puzzle|maze|brain|thinking|logic)\b/i,
    genres: ['Puzzle', 'Maze'],
    priorityTitles: ['Pac-Man', 'Ms. Pac-Man', 'Tetris', 'Dr. Mario', 'Puzzle Bobble', 'Columns']
  },
  {
    key: 'racing',
    label: 'racing',
    pattern: /\b(?:racing|race|driving|driver|cars?)\b/i,
    genres: ['Racing', 'Driving'],
    priorityTitles: ['Out Run', 'Daytona USA', 'Ridge Racer', 'F-Zero', 'Mario Kart']
  },
  {
    key: 'fighting',
    label: 'fighting',
    pattern: /\b(?:fighting|fighter|beat em up|beat-em-up|brawler)\b/i,
    genres: ['Fighting', 'Beat Em Up'],
    priorityTitles: ['Street Fighter II', 'Mortal Kombat', 'Tekken 3', 'King of Fighters']
  },
  {
    key: 'shooter',
    label: 'shooter',
    pattern: /\b(?:shooter|shooting|shmup|space shooter|gun games?)\b/i,
    genres: ['Shooter', 'Shooters'],
    priorityTitles: ['Galaga', 'Space Invaders', 'R-Type', 'Gradius', '1942']
  },
  {
    key: 'pinball',
    label: 'pinball',
    pattern: /\bpinball\b/i,
    genres: ['Pinball', 'Arcade / Pinball', 'Compilation; Pinball'],
    // Pinball FX tables have blank genre fields, so match the live platform family before exact-title launch.
    platformPattern: /^Pinball\s+FX/i,
    priorityPlatformPatterns: [/^Pinball\s+FX/i],
    allowExplicitVagueBrowse: /\b(?:a|an|some|any)\s+pinball\s+(?:game|games|table|tables)\b|\bplay\s+some\s+pinball\b/i,
    priorityTitles: []
  },
  {
    key: 'football',
    label: 'football',
    pattern: /\b(?:football|gridiron|pigskin|nfl|college\s+football)\b/i,
    genres: ['Sports / Football'],
    searchTerms: ['football', 'NFL', 'Madden', 'Tecmo Bowl', '10-Yard Fight'],
    excludePatterns: [/\bpinball\b/i, /\bsoccer\b/i],
    allowExplicitVagueBrowse: /\b(?:a|an|some|any)\s+(?:football|gridiron|pigskin|nfl|college\s+football)\s+(?:game|games|title|titles)\b|\bplay\s+some\s+(?:football|gridiron|pigskin)\b|\b(?:want|wanna|would\s+like|would\s+love)\s+(?:to\s+)?play\s+(?:some\s+)?(?:football|gridiron|pigskin)\b|\b(?:pick|choose|recommend|suggest)\s+(?:me\s+)?(?:a\s+|an\s+|some\s+)?(?:football|gridiron|pigskin|nfl|college\s+football)\s*(?:game|games|title|titles)?\b/i,
    priorityTitles: ['Football Frenzy', '10-Yard Fight', 'Tecmo Bowl', 'NFL Blitz', 'Madden NFL', 'John Madden Football', 'ABC Monday Night Football']
  },
  {
    key: 'platform',
    label: 'platformer',
    pattern: /\b(?:platformer|platform|jumping)\b/i,
    genres: ['Platform'],
    priorityTitles: ['Donkey Kong', 'Super Mario Bros.', 'Sonic the Hedgehog', 'Mega Man']
  }
];

export function detectConceptualGenreQuery(rawText = '') {
  const text = normalize(rawText).toLowerCase();
  if (!text || looksLikeLibraryCountQuestion(text)) return null;
  const rule = CONCEPTUAL_GENRE_RULES.find(candidateRule => candidateRule.pattern.test(text)) || null;
  if (!rule) return null;
  const vagueExplicitBrowse = rule.allowExplicitVagueBrowse && rule.allowExplicitVagueBrowse.test(text);
  if (isExplicitLaunchRequest(text) && !vagueExplicitBrowse) return null;
  const browseIntent = hasLoRaBrowseIntent(text);
  // "Play a pinball game" is a category request; exact-title parsing picked NES Pinball and caused a bad launch.
  if (!browseIntent && !vagueExplicitBrowse) return null;
  return rule;
}

async function fetchGamesByGenre(backendUrl, genre, headers = {}) {
  const params = new URLSearchParams({
    genre,
    limit: '100',
    exclude_lora_specialized: '1'
  });
  const response = await fetchWithRetry(`${backendUrl}/api/launchbox/games?${params.toString()}`, {
    method: 'GET',
    headers
  }, { attempts: 0, timeoutMs: 8000 });
  if (!response.ok) throw new Error(`Backend error: ${response.status}`);
  const payload = await response.json().catch(() => null);
  const games = Array.isArray(payload)
    ? payload
    : (Array.isArray(payload?.games) ? payload.games : []);
  const total = Number.isFinite(Number(payload?.total)) ? Number(payload.total) : games.length;
  return { games, total };
}

async function fetchConceptualPlatforms(backendUrl, rule, headers = {}) {
  if (!rule?.platformPattern) return [];
  const response = await fetchWithRetry(`${backendUrl}/api/launchbox/platforms`, {
    method: 'GET',
    headers
  }, { attempts: 0, timeoutMs: 8000 });
  if (!response.ok) throw new Error(`Backend error: ${response.status}`);
  const platforms = await response.json().catch(() => null);
  // Read Pinball FX names from live LaunchBox data so a future FX suffix does not need a hard-coded alias.
  return Array.isArray(platforms)
    ? platforms.filter(platform => typeof platform === 'string' && rule.platformPattern.test(platform))
    : [];
}

async function fetchGamesByPlatform(backendUrl, platform, headers = {}) {
  const params = new URLSearchParams({
    platform,
    limit: '200',
    exclude_lora_specialized: '1'
  });
  const response = await fetchWithRetry(`${backendUrl}/api/launchbox/games?${params.toString()}`, {
    method: 'GET',
    headers
  }, { attempts: 0, timeoutMs: 8000 });
  if (!response.ok) throw new Error(`Backend error: ${response.status}`);
  const payload = await response.json().catch(() => null);
  const games = Array.isArray(payload)
    ? payload
    : (Array.isArray(payload?.games) ? payload.games : []);
  const total = Number.isFinite(Number(payload?.total)) ? Number(payload.total) : games.length;
  return { games, total };
}

async function fetchGeneralBrowseGames(backendUrl, headers = {}) {
  const params = new URLSearchParams({
    limit: '200',
    exclude_lora_specialized: '1'
  });
  const response = await fetchWithRetry(`${backendUrl}/api/launchbox/games?${params.toString()}`, {
    method: 'GET',
    headers
  }, { attempts: 0, timeoutMs: 8000 });
  if (!response.ok) throw new Error(`Backend error: ${response.status}`);
  const payload = await response.json().catch(() => null);
  const games = Array.isArray(payload)
    ? payload
    : (Array.isArray(payload?.games) ? payload.games : []);
  const total = Number.isFinite(Number(payload?.total)) ? Number(payload.total) : games.length;
  return { games, total };
}

async function fetchLibraryTitleSearchGames(backendUrl, title, headers = {}) {
  const payload = await fetchLibraryTitleSearchPayload(backendUrl, title, headers);
  return payload.games;
}

async function fetchLibraryTitleSearchPayload(backendUrl, title, headers = {}) {
  const params = new URLSearchParams({
    search: title,
    limit: '100',
    exclude_lora_specialized: '1'
  });
  const response = await fetchWithRetry(`${backendUrl}/api/launchbox/games?${params.toString()}`, {
    method: 'GET',
    headers
  }, { attempts: 0, timeoutMs: 8000 });
  if (!response.ok) return { games: [], total: 0 };
  const payload = await response.json().catch(() => null);
  const games = Array.isArray(payload)
    ? payload
    : (Array.isArray(payload?.games) ? payload.games : []);
  const total = Number.isFinite(Number(payload?.total)) ? Number(payload.total) : games.length;
  return { games, total };
}

async function hydrateHandoffContext(context, backendUrl, headers = {}) {
  const handoff = normalizeHandoffContext(context?.handoff);
  if (!handoff?.title || handoff.libraryEntry?.id) return context;

  try {
    const games = await fetchLibraryTitleSearchGames(backendUrl, handoff.title, headers);
    const titleNorm = normalizeTitleForMatch(handoff.title);
    const platformNorm = normalizeTitleForMatch(handoff.platform);
    const libraryEntry =
      games.find(game =>
        normalizeTitleForMatch(game?.title) === titleNorm &&
        (!platformNorm || normalizeTitleForMatch(game?.platform) === platformNorm)
      ) ||
      games.find(game => normalizeTitleForMatch(game?.title) === titleNorm) ||
      games[0] ||
      null;

    return {
      ...context,
      handoff: {
        ...handoff,
        libraryEntry,
        libraryEntryFound: Boolean(libraryEntry)
      }
    };
  } catch (error) {
    console.warn('[LoRa] Handoff library lookup failed:', error.message);
    return {
      ...context,
      handoff: {
        ...handoff,
        libraryEntry: null,
        libraryEntryFound: false
      }
    };
  }
}

function mergeUniqueGames(games = []) {
  const seen = new Set();
  const merged = [];
  for (const game of games) {
    if (!game?.id) continue;
    const key = String(game.id);
    if (seen.has(key)) continue;
    seen.add(key);
    merged.push(game);
  }
  return merged;
}

function conceptualPlatformPriority(rule, platform = '') {
  const patterns = Array.isArray(rule?.priorityPlatformPatterns) ? rule.priorityPlatformPatterns : [];
  for (let index = 0; index < patterns.length; index += 1) {
    if (patterns[index].test(String(platform || ''))) return index;
  }
  return 999;
}

function trailingPlatformNumber(platform = '') {
  const match = String(platform || '').match(/(\d+)\s*$/);
  return match ? Number.parseInt(match[1], 10) : 0;
}

function isConceptualGameAllowed(rule, game = {}) {
  const text = [
    game?.title,
    game?.platform,
    game?.genre
  ].filter(Boolean).join(' ');
  const excludePatterns = Array.isArray(rule?.excludePatterns) ? rule.excludePatterns : [];
  return !excludePatterns.some(pattern => pattern.test(text));
}

function rankConceptualGames(rule, games = []) {
  const priority = new Map(
    (rule.priorityTitles || []).map((title, index) => [normalizeTitleForMatch(title), index])
  );
  return mergeUniqueGames(games).filter(game => isConceptualGameAllowed(rule, game)).sort((a, b) => {
    const aPlatformPriority = conceptualPlatformPriority(rule, a?.platform);
    const bPlatformPriority = conceptualPlatformPriority(rule, b?.platform);
    if (aPlatformPriority !== bPlatformPriority) return aPlatformPriority - bPlatformPriority;
    if (aPlatformPriority < 999) {
      // For "pinball" requests, surface the newer Pinball FX library before one-off console Pinball titles.
      const platformNumberDiff = trailingPlatformNumber(b?.platform) - trailingPlatformNumber(a?.platform);
      if (platformNumberDiff !== 0) return platformNumberDiff;
    }
    const aPriority = priority.has(normalizeTitleForMatch(a?.title))
      ? priority.get(normalizeTitleForMatch(a?.title))
      : 999;
    const bPriority = priority.has(normalizeTitleForMatch(b?.title))
      ? priority.get(normalizeTitleForMatch(b?.title))
      : 999;
    if (aPriority !== bPriority) return aPriority - bPriority;
    const aPlays = Number(a?.play_count || a?.playCount || 0);
    const bPlays = Number(b?.play_count || b?.playCount || 0);
    if (aPlays !== bPlays) return bPlays - aPlays;
    const aYear = Number.isFinite(Number(a?.year)) ? Number(a.year) : 9999;
    const bYear = Number.isFinite(Number(b?.year)) ? Number(b.year) : 9999;
    if (aYear !== bYear) return aYear - bYear;
    return String(a?.title || '').localeCompare(String(b?.title || ''));
  });
}

async function fetchConceptualGenreGames(backendUrl, rule, headers = {}) {
  const genrePayloads = [];
  for (const genre of rule.genres || []) {
    try {
      genrePayloads.push(await fetchGamesByGenre(backendUrl, genre, headers));
    } catch (error) {
      console.warn(`[LoRa] Conceptual genre lookup failed for ${genre}:`, error.message);
    }
  }

  const platformPayloads = [];
  try {
    const platforms = await fetchConceptualPlatforms(backendUrl, rule, headers);
    for (const platform of platforms) {
      try {
        platformPayloads.push(await fetchGamesByPlatform(backendUrl, platform, headers));
      } catch (error) {
        console.warn(`[LoRa] Conceptual platform lookup failed for ${platform}:`, error.message);
      }
    }
  } catch (error) {
    console.warn(`[LoRa] Conceptual platform discovery failed for ${rule.key}:`, error.message);
  }

  const searchTermPayloads = [];
  for (const searchTerm of rule.searchTerms || []) {
    try {
      searchTermPayloads.push(await fetchLibraryTitleSearchPayload(backendUrl, searchTerm, headers));
    } catch (error) {
      console.warn(`[LoRa] Conceptual search lookup failed for ${searchTerm}:`, error.message);
    }
  }

  const titlePools = [];
  for (const title of rule.priorityTitles || []) {
    try {
      titlePools.push(...await fetchLibraryTitleSearchGames(backendUrl, title, headers));
    } catch (error) {
      console.warn(`[LoRa] Priority title lookup failed for ${title}:`, error.message);
    }
  }

  const games = rankConceptualGames(rule, [
    ...titlePools,
    ...searchTermPayloads.flatMap(payload => payload.games || []),
    ...platformPayloads.flatMap(payload => payload.games || []),
    ...genrePayloads.flatMap(payload => payload.games || [])
  ]);
  const baseTotal = [...genrePayloads, ...platformPayloads].reduce((sum, payload) => sum + Number(payload?.total || 0), 0);
  const primarySearchTotal = Number(searchTermPayloads[0]?.total || 0);
  const searchTotal = primarySearchTotal > 0
    ? primarySearchTotal
    : Math.max(0, ...searchTermPayloads.map(payload => Number(payload?.total || 0)));
  const total = searchTermPayloads.length > 0
    ? (searchTotal > 0 ? searchTotal : games.length)
    : Math.max(baseTotal, games.length);
  return {
    games,
    total
  };
}

function buildConceptualGenreReply(rule, games = [], total = 0) {
  if (!Array.isArray(games) || games.length <= 0) {
    return `I could not find any ${rule.label} games in this library right now. Want to try a title, platform, or another genre?`;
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
    ? ` I see options on ${formatChoiceSeries(platforms)}.`
    : '';
  return `I found ${count} ${rule.label} games in the LaunchBox library. A few good owned picks are ${formatChoiceSeries(highlights)}.${platformText} Tell me a title and I will tee it up.`;
}

function applyConceptualGenreBrowseToSession(sess, rule, payload, rawText, now, source = `backend_conceptual_genre:${rule.key}`) {
  const games = Array.isArray(payload?.games) ? payload.games : [];
  sess.chatState = 'IDLE';
  sess.pendingLaunch = null;
  sess.pendingLibraryQuestion = null;
  // Keep vague pinball/category requests in browse state; direct-title resolution launched NES Pinball too eagerly.
  sess.pendingLibraryBrowse = buildPendingBrowseEnvelope({
    subject: rule.label,
    candidates: games.slice(0, 10),
    originalCandidates: games,
    source,
    originalUserText: rawText,
    createdAt: now
  });
  sess.loraConversationState = sess.pendingLibraryBrowse.state;
  sess.lastCandidates = games.slice(0, 10);
  sess.lastTitle = rule.label;
  sess.lastPlatform = games[0]?.platform || sess.lastPlatform;
  return buildConceptualGenreReply(rule, games, payload?.total);
}

function applyPlatformBrowseToSession(sess, intent, payload, rawText, now) {
  const games = Array.isArray(payload?.games) ? payload.games : [];
  const label = intent?.label || friendlyPlatformLabel(intent?.platform) || intent?.platform || 'that platform';

  sess.chatState = 'IDLE';
  sess.pendingLaunch = null;
  sess.pendingLibraryQuestion = null;
  sess.pendingLibraryBrowse = buildPendingBrowseEnvelope({
    subject: label,
    candidates: games.slice(0, 10),
    originalCandidates: games,
    source: `backend_platform_browse:${intent.platform}`,
    originalUserText: rawText,
    platformHint: intent.platform,
    createdAt: now
  });
  sess.loraConversationState = sess.pendingLibraryBrowse.state;
  sess.lastCandidates = games.slice(0, 10);
  sess.lastTitle = label;
  sess.lastPlatform = intent.platform || games[0]?.platform || sess.lastPlatform;

  return buildPlatformBrowseReply(intent, games, payload?.total);
}

function applyGeneralBrowseToSession(sess, intent, payload, rawText, now) {
  const games = Array.isArray(payload?.games) ? payload.games : [];
  const label = intent?.label || 'games';

  sess.chatState = 'IDLE';
  sess.pendingLaunch = null;
  sess.pendingLibraryQuestion = null;
  sess.pendingLibraryBrowse = buildPendingBrowseEnvelope({
    subject: label,
    candidates: games.slice(0, 10),
    originalCandidates: games,
    source: 'backend_general_browse',
    originalUserText: rawText,
    createdAt: now
  });
  sess.loraConversationState = sess.pendingLibraryBrowse.state;
  sess.lastCandidates = games.slice(0, 10);
  sess.lastTitle = label;
  sess.lastPlatform = games[0]?.platform || sess.lastPlatform;

  return buildGeneralBrowseReply(intent, games, payload?.total);
}

function extractAiReplyText(payload) {
  if (!payload) return '';
  if (typeof payload === 'string') return payload.trim();

  for (const key of ['finalText', 'text', 'response', 'reply', 'message']) {
    if (typeof payload[key] === 'string' && payload[key].trim()) {
      return payload[key].trim();
    }
  }

  if (Array.isArray(payload.content)) {
    const text = extractTextContent({ content: payload.content });
    if (text) return text;
  }

  const geminiParts = payload.candidates?.[0]?.content?.parts;
  if (Array.isArray(geminiParts)) {
    return geminiParts
      .map(part => typeof part?.text === 'string' ? part.text : '')
      .join('\n')
      .trim();
  }

  return '';
}

function isBrowsePolishConfigured() {
  const enabled = !['0', 'false', 'no', 'off'].includes(
    String(process.env.LORA_BROWSE_POLISH_ENABLED || 'true').trim().toLowerCase()
  );
  return enabled && Boolean(process.env.SUPABASE_URL && process.env.SUPABASE_SERVICE_ROLE_KEY);
}

function isSafePolishedBrowseReply(text = '') {
  const trimmed = String(text || '').trim();
  if (!trimmed || trimmed.length > 700) return false;
  return !/\b(?:launching|launched|starting|started|opening|opened|running)\b/i.test(trimmed);
}

async function maybePolishDeterministicBrowseReply({
  fallbackReply,
  userMessage,
  kind,
  label,
  total,
  games = [],
  cabinetId
} = {}) {
  if (!isBrowsePolishConfigured()) return fallbackReply;

  const highlights = games
    .slice(0, 8)
    .map(game => ({
      title: game?.title || '',
      platform: game?.platform || '',
      year: game?.year || null
    }))
    .filter(game => game.title);

  const polishSystem = [
    'You are LoRa, the LaunchBox assistant. Rewrite deterministic browse replies so they sound warm and natural.',
    'Use only the facts provided. Do not invent titles, counts, platforms, availability, or history.',
    'Do not say you launched, started, opened, or will immediately launch a game.',
    'Keep the reply short and leave the user with a clear browse/selection next step.'
  ].join('\n');

  const userText = JSON.stringify({
    kind,
    userMessage,
    deterministicReply: fallbackReply,
    facts: {
      label,
      total,
      highlights
    }
  }, null, 2);

  let timeoutHandle = null;
  try {
    const resolvedConfig = await resolvePanelConfig('lora', cabinetId).catch(error => {
      console.warn('[LoRa] Browse polish panel_config lookup failed:', error.message);
      return null;
    });

    if (resolvedConfig?.enabled === false) return fallbackReply;

    const polishPromise = callClaudeAPI(
      polishSystem,
      [{ role: 'user', content: [{ type: 'text', text: userText }] }],
      {
        panel: 'lora',
        cabinetId,
        tools: [],
        _resolvedConfig: resolvedConfig || undefined
      }
    );
    const timeoutPromise = new Promise((_, reject) => {
      timeoutHandle = setTimeout(() => reject(new Error('browse_polish_timeout')), 1500);
    });

    const payload = await Promise.race([polishPromise, timeoutPromise]);
    const polished = extractAiReplyText(payload);
    return isSafePolishedBrowseReply(polished) ? polished : fallbackReply;
  } catch (error) {
    console.warn('[LoRa] Browse polish unavailable; using deterministic reply:', error.message);
    return fallbackReply;
  } finally {
    if (timeoutHandle) clearTimeout(timeoutHandle);
  }
}

function getConceptualGenreRuleByKey(key = '') {
  return CONCEPTUAL_GENRE_RULES.find(rule => rule.key === key) || null;
}

function getConceptualGenreCountRule(subject = '', resolved = null) {
  const footballRule = getConceptualGenreRuleByKey('football');
  if (!footballRule) return null;
  const values = [
    subject,
    resolved?.canonical,
    resolved?.raw
  ].filter(value => typeof value === 'string' && value.trim());
  return values.some(value => footballRule.pattern.test(normalize(value)))
    ? footballRule
    : null;
}

function conceptualPriorityTitleMatches(rule, title = '') {
  const normalizedTitle = normalizeTitleForMatch(title);
  if (!normalizedTitle) return false;
  return (rule.priorityTitles || []).some(priorityTitle => {
    const normalizedPriority = normalizeTitleForMatch(priorityTitle);
    return normalizedPriority && (
      normalizedTitle === normalizedPriority ||
      normalizedTitle.includes(normalizedPriority)
    );
  });
}

function isIndexedFootballGame(rule, game = {}) {
  const title = normalizeTitleForMatch(game?.title);
  const platform = normalizeTitleForMatch(game?.platform);
  const genre = normalizeTitleForMatch(game?.genre);
  const text = `${title} ${platform} ${genre}`.trim();
  if (!text || !isConceptualGameAllowed(rule, game)) return false;

  return /\b(?:football|gridiron|pigskin|nfl)\b/.test(text) ||
    genre.includes('sports football') ||
    genre === 'football' ||
    conceptualPriorityTitleMatches(rule, game?.title);
}

function fetchConceptualGenreGamesFromIndex(rule) {
  if (rule?.key !== 'football') return null;
  const payload = findIndexedGames(
    game => isIndexedFootballGame(rule, game),
    { limit: 200 }
  );
  if (!payload.ready || payload.total <= 0) return null;
  return {
    games: rankConceptualGames(rule, payload.games),
    total: payload.total,
    source: 'gateway_index'
  };
}

async function fetchConceptualGenreGamesFromPreferredSource(backendUrl, rule, headers = {}) {
  const indexedPayload = fetchConceptualGenreGamesFromIndex(rule);
  if (indexedPayload) return indexedPayload;
  return fetchConceptualGenreGames(backendUrl, rule, headers);
}

function buildConceptualGenreCountReply(rule, payload = {}) {
  const games = Array.isArray(payload?.games) ? payload.games : [];
  const count = Number.isFinite(Number(payload?.total)) && Number(payload.total) > 0
    ? Number(payload.total)
    : games.length;

  if (count <= 0 || games.length <= 0) {
    return `I could not find any ${rule.label} games in this library right now. Want to try a title, platform, or another genre?`;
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
  const platformText = platforms.length > 0
    ? ` I see options on ${formatChoiceSeries(platforms)}.`
    : '';
  return `We have ${count} ${rule.label} games in the LaunchBox library. A few good owned picks are ${formatChoiceSeries(highlights)}.${platformText} Tell me one of those titles and I will tee it up.`;
}

function applyConceptualGenreCountToSession(sess, rule, payload, rawText, now) {
  const games = Array.isArray(payload?.games) ? payload.games : [];
  const sourcePrefix = payload?.source === 'gateway_index'
    ? 'gateway_index_conceptual_genre_count'
    : 'backend_conceptual_genre_count';
  sess.chatState = 'IDLE';
  sess.pendingLaunch = null;
  sess.pendingLibraryQuestion = null;
  sess.pendingLibraryBrowse = buildPendingBrowseEnvelope({
    subject: rule.label,
    candidates: games.slice(0, 10),
    originalCandidates: games,
    source: `${sourcePrefix}:${rule.key}`,
    originalUserText: rawText,
    createdAt: now
  });
  sess.loraConversationState = sess.pendingLibraryBrowse.state;
  sess.lastCandidates = games.slice(0, 10);
  sess.lastTitle = rule.label;
  sess.lastPlatform = games[0]?.platform || sess.lastPlatform;
  return buildConceptualGenreCountReply(rule, payload);
}

function candidateMentionsPinball(candidate = null) {
  const text = normalizeTitleForMatch([
    candidate?.title,
    candidate?.platform,
    candidate?.genre
  ].filter(Boolean).join(' '));
  return /\bpinball\b/.test(text);
}

function pendingLaunchMentionsPinball(envelope = null) {
  const envelopeText = normalizeTitleForMatch([
    envelope?.requestedTitle,
    envelope?.platformHint,
    envelope?.originalUserText
  ].filter(Boolean).join(' '));
  if (/\bpinball\b/.test(envelopeText)) return true;
  const candidates = [
    ...(Array.isArray(envelope?.originalCandidates) ? envelope.originalCandidates : []),
    ...(Array.isArray(envelope?.candidates) ? envelope.candidates : []),
    envelope?.selectedCandidate
  ];
  // Rejected NES Pinball needs to reopen the broader pinball browse instead of silently launching that title.
  return candidates.some(candidate => candidateMentionsPinball(candidate));
}

async function fetchExactPlatformTitleCandidate(backendUrl, requestedTitle, platform, headers = {}) {
  const title = stripOriginalTitleQualifiers(requestedTitle);
  if (!title || !platform) return null;
  const params = new URLSearchParams({
    search: title,
    platform,
    limit: '100',
    exclude_lora_specialized: '1'
  });

  const response = await fetchWithRetry(`${backendUrl}/api/launchbox/games?${params.toString()}`, {
    method: 'GET',
    headers
  }, { attempts: 0, timeoutMs: 8000 });
  if (!response.ok) return null;
  const payload = await response.json().catch(() => null);
  const games = Array.isArray(payload)
    ? payload
    : (Array.isArray(payload?.games) ? payload.games : []);
  return findExactTitleCandidate(games, title, platform);
}

async function fetchTitleCandidatesForContextualLaunch(backendUrl, requestedTitle, headers = {}) {
  const title = stripOriginalTitleQualifiers(requestedTitle);
  if (!title) return [];
  const params = new URLSearchParams({
    search: title,
    limit: '100',
    exclude_lora_specialized: '1'
  });

  const response = await fetchWithRetry(`${backendUrl}/api/launchbox/games?${params.toString()}`, {
    method: 'GET',
    headers
  }, { attempts: 0, timeoutMs: 8000 });
  if (!response.ok) return [];
  const payload = await response.json().catch(() => null);
  const games = Array.isArray(payload)
    ? payload
    : (Array.isArray(payload?.games) ? payload.games : []);
  return games.filter(game => game?.id);
}

function filterCandidatesByPlatformFamily(candidates = [], family = '') {
  const familyKey = normalizeTitleForMatch(family);
  if (!familyKey || !Array.isArray(candidates)) return [];
  if (familyKey === 'atari') {
    return candidates.filter(candidate => /\batari\b/.test(normalizeTitleForMatch(candidate?.platform)));
  }
  return [];
}

function resolveContextualPlatformPhrase(phrase = '', platformMetadata = null) {
  const cleaned = normalize(phrase)
    .replace(/^(?:the|a|an)\s+/i, '')
    .replace(/\s+version$/i, '')
    .trim();
  const normalized = normalizeTitleForMatch(cleaned);
  if (!normalized) return null;

  if (normalized === 'atari') {
    return { platform: null, family: 'Atari', label: 'Atari' };
  }

  const fallbackMap = new Map([
    ['arcade', 'Arcade MAME'],
    ['mame', 'Arcade MAME'],
    ['arcade mame', 'Arcade MAME'],
    ['genesis', 'Sega Genesis'],
    ['sega genesis', 'Sega Genesis'],
    ['mega drive', 'Sega Genesis'],
    ['sega mega drive', 'Sega Genesis'],
    ['game boy', 'Nintendo Game Boy'],
    ['nintendo game boy', 'Nintendo Game Boy'],
    ['nes', 'Nintendo Entertainment System'],
    ['nintendo entertainment system', 'Nintendo Entertainment System'],
    ['snes', 'Super Nintendo Entertainment System'],
    ['super nintendo', 'Super Nintendo Entertainment System'],
    ['super nintendo entertainment system', 'Super Nintendo Entertainment System'],
    ['2600', 'Atari 2600'],
    ['atari 2600', 'Atari 2600'],
    ['vcs', 'Atari 2600'],
    ['atari vcs', 'Atari 2600'],
    ['7800', 'Atari 7800'],
    ['atari 7800', 'Atari 7800']
  ]);

  const resolved = resolvePlatform(cleaned, platformMetadata || {});
  const platform = resolved?.canonical && !resolved.ambiguous
    ? resolved.canonical
    : fallbackMap.get(normalized);
  return platform ? { platform, family: null, label: platform } : null;
}

function stripContextualLaunchPrefix(rawText = '') {
  return normalizeGameTitleAliases(stripTrailingVoiceAside(rawText))
    .trim()
    .replace(/[?!.]+$/g, '')
    .replace(/^(?:hey\s+lora[, ]*\s*)?(?:please\s+)?(?:(?:can|could|would)\s+you\s+)?(?:launch|play|start|open|run|load)\s+/i, '')
    .replace(/^(?:i\s+(?:want|wanna|would\s+like|would\s+love)|i'd\s+like|let's|lets)\s+(?:to\s+)?(?:launch|play|start|open|run|load)\s+/i, '')
    .trim();
}

function extractContextualPlatformLaunchIntent(rawText = '', sess = {}, platformMetadata = null) {
  const stripped = stripContextualLaunchPrefix(rawText);
  if (!stripped) return null;

  // Bare Atari numbers are common spoken cabinet shortcuts; keep them explicit
  // here so "Demon Attack from 2600" does not become the fuzzy title text.
  const platformPattern = '(?<platform>arcade\\s+mame|arcade|mame|sega\\s+genesis|genesis|mega\\s+drive|sega\\s+mega\\s+drive|game\\s+boy|nintendo\\s+game\\s+boy|nes|nintendo\\s+entertainment\\s+system|snes|super\\s+nintendo(?:\\s+entertainment\\s+system)?|atari\\s+2600|atari\\s+vcs|2600|vcs|atari\\s+7800|7800|atari)';
  const versionOf = stripped.match(new RegExp(`^(?:the\\s+)?${platformPattern}\\s+version\\s+of\\s+(?<title>.+)$`, 'i'));
  const titleOn = stripped.match(new RegExp(`^(?<title>.+?)\\s+(?:on|for|from)\\s+(?:the\\s+)?${platformPattern}(?:\\s+version)?$`, 'i'));
  const platformOnly = stripped.match(new RegExp(`^(?:the\\s+)?${platformPattern}(?:\\s+version)?$`, 'i'));

  const match = versionOf || titleOn || platformOnly;
  const platformPhrase = match?.groups?.platform || '';
  if (!platformPhrase) return null;

  const platformIntent = resolveContextualPlatformPhrase(platformPhrase, platformMetadata);
  if (!platformIntent) return null;

  const title = canonicalizeActiveGameTitle(match.groups?.title || getActiveGameSubjectTitle(sess));
  if (!title) return null;

  return {
    title,
    platform: platformIntent.platform,
    platformFamily: platformIntent.family,
    requestedPlatformLabel: platformIntent.label
  };
}

function buildContextualUnavailableReply(intent, candidates = []) {
  const title = canonicalizeActiveGameTitle(intent?.title) || intent?.title || 'that game';
  const requested = friendlyPlatformLabel(intent?.requestedPlatformLabel) || intent?.requestedPlatformLabel || 'that platform';
  const platforms = Array.from(new Set(
    exactTitleCandidates(candidates, title)
      .map(candidate => friendlyPlatformLabel(candidate?.platform) || candidate?.platform)
      .filter(Boolean)
  )).slice(0, 5);

  if (platforms.length > 0) {
    return `I don't see ${title} on ${requested}. I can launch ${formatChoiceSeries(platforms)}. Which version do you want?`;
  }

  return `I don't see ${title} on ${requested}. Try another platform or exact title.`;
}

function buildContextualFamilyClarificationReply(intent, candidates = []) {
  const title = canonicalizeActiveGameTitle(intent?.title) || intent?.title || 'that game';
  const platforms = Array.from(new Set(
    candidates
      .map(candidate => friendlyPlatformLabel(candidate?.platform) || candidate?.platform)
      .filter(Boolean)
  )).slice(0, 5);
  return `I see ${title} on more than one ${intent.platformFamily} system: ${formatChoiceSeries(platforms)}. Which one do you want?`;
}

async function tryHandleContextualPlatformLaunch({
  req,
  res,
  sess,
  cabinetId,
  inputSource,
  now,
  msgRaw,
  platformMetadata
}) {
  const intent = extractContextualPlatformLaunchIntent(msgRaw, sess, platformMetadata);
  if (!intent) return false;

  const backendUrl = req.app.locals.fastapiUrl;
  const launchHeaders = buildLaunchboxBackendHeaders(req, cabinetId);

  let candidate = null;
  let availableCandidates = [];

  if (intent.platform) {
    candidate = await fetchExactPlatformTitleCandidate(backendUrl, intent.title, intent.platform, launchHeaders);
    if (!candidate) {
      availableCandidates = exactTitleCandidates(
        await fetchTitleCandidatesForContextualLaunch(backendUrl, intent.title, launchHeaders),
        intent.title
      );
    }
  } else if (intent.platformFamily) {
    availableCandidates = exactTitleCandidates(
      await fetchTitleCandidatesForContextualLaunch(backendUrl, intent.title, launchHeaders),
      intent.title
    );
    const familyMatches = filterCandidatesByPlatformFamily(availableCandidates, intent.platformFamily);
    if (familyMatches.length === 1) {
      candidate = familyMatches[0];
    } else if (familyMatches.length > 1) {
      sess.chatState = SessionState.PENDING_SELECTION;
      sess.pendingLaunch = buildPendingLaunchEnvelope({
        requestedTitle: intent.title,
        candidates: familyMatches.slice(0, 5),
        originalCandidates: familyMatches,
        inputSource,
        source: 'contextual_platform_family',
        originalUserText: msgRaw,
        platformHint: intent.platformFamily,
        createdAt: now
      });
      sess.loraConversationState = sess.pendingLaunch.state;
      setActiveGameSubject(sess, intent.title);
      saveSession(req, sess);
      res.json({
        success: true,
        response: buildContextualFamilyClarificationReply(intent, familyMatches),
        rounds: 0,
        game_launched: false
      });
      return true;
    }
  }

  if (candidate?.id) {
    const launchData = await launchCandidateFromGateway(backendUrl, candidate, launchHeaders);
    if (launchData?.success) {
      applyLaunchSuccessToSession(sess, candidate, launchData, { candidates: availableCandidates });
      saveSession(req, sess);
      res.json({
        success: true,
        response: appendAutoLaunchUndoOffer(`Launching ${candidate.title}${candidate.platform ? ` from ${candidate.platform}` : ''}...`),
        rounds: 0,
        game_launched: true
      });
      return true;
    }

    sess.chatState = SessionState.IDLE;
    sess.pendingLaunch = null;
    sess.loraConversationState = LORA_CONVERSATION_STATES.IDLE;
    setActiveGameSubject(sess, intent.title, candidate.platform || intent.platform || null);
    saveSession(req, sess);
    res.json({
      success: true,
      response: `I found ${candidate.title}${candidate.platform ? ` on ${candidate.platform}` : ''}, but the launch did not start${launchData?.message ? `: ${launchData.message}` : '.'}`,
      rounds: 0,
      game_launched: false
    });
    return true;
  }

  const exactAvailable = availableCandidates.length > 0
    ? availableCandidates
    : exactTitleCandidates(
      await fetchTitleCandidatesForContextualLaunch(backendUrl, intent.title, launchHeaders),
      intent.title
    );

  sess.chatState = exactAvailable.length > 0 ? SessionState.PENDING_SELECTION : SessionState.IDLE;
  sess.pendingLaunch = exactAvailable.length > 0
    ? buildPendingLaunchEnvelope({
      requestedTitle: intent.title,
      candidates: exactAvailable.slice(0, 5),
      originalCandidates: exactAvailable,
      inputSource,
      source: 'contextual_platform_unavailable',
      originalUserText: msgRaw,
      platformHint: intent.platform || intent.platformFamily || null,
      createdAt: now
    })
    : null;
  sess.loraConversationState = sess.pendingLaunch?.state || LORA_CONVERSATION_STATES.IDLE;
  sess.lastCandidates = exactAvailable.slice(0, 10);
  setActiveGameSubject(sess, intent.title);
  saveSession(req, sess);
  res.json({
    success: true,
    response: buildContextualUnavailableReply(intent, exactAvailable),
    rounds: 0,
    game_launched: false
  });
  return true;
}

async function fetchLibraryCountForSubject(backendUrl, resolved, headers = {}) {
  if (resolved?.type === 'platform_family') {
    const platforms = Array.isArray(resolved.candidates)
      ? resolved.candidates.filter(Boolean)
      : [];
    const platformTotals = [];
    const mergedGames = [];
    let total = 0;

    for (const platform of platforms) {
      const params = new URLSearchParams({
        platform,
        limit: '20',
        exclude_lora_specialized: '1'
      });
      try {
        const response = await fetchWithRetry(`${backendUrl}/api/launchbox/games?${params.toString()}`, {
          method: 'GET',
          headers
        }, { attempts: 0, timeoutMs: 8000 });
        if (!response.ok) throw new Error(`Backend error: ${response.status}`);
        const payload = await response.json().catch(() => null);
        const games = Array.isArray(payload)
          ? payload
          : (Array.isArray(payload?.games) ? payload.games : []);
        const platformTotal = Number.isFinite(Number(payload?.total)) ? Number(payload.total) : games.length;
        total += platformTotal;
        platformTotals.push({ platform, total: platformTotal });
        mergedGames.push(...games.slice(0, 4));
      } catch (error) {
        console.warn(`[LoRa] Platform family count lookup failed for ${platform}:`, error.message);
        platformTotals.push({ platform, total: 0, error: error.message });
      }
    }

    if (platformTotals.length > 0 && total <= 0 && mergedGames.length <= 0) {
      throw new Error(`No ${resolved.canonical || 'platform family'} platform counts available`);
    }
    return { games: mergedGames, total, platform_totals: platformTotals };
  }

  const params = new URLSearchParams({
    limit: '500',
    exclude_lora_specialized: '1'
  });
  if (resolved?.type === 'platform') {
    params.set('platform', resolved.canonical);
  } else {
    params.set('search', resolved?.canonical || resolved?.raw || '');
  }

  const response = await fetchWithRetry(`${backendUrl}/api/launchbox/games?${params.toString()}`, {
    method: 'GET',
    headers
  }, { attempts: 0, timeoutMs: 8000 });
  if (!response.ok) throw new Error(`Backend error: ${response.status}`);
  const payload = await response.json().catch(() => null);
  const games = Array.isArray(payload)
    ? payload
    : (Array.isArray(payload?.games) ? payload.games : []);
  const total = Number.isFinite(Number(payload?.total)) ? Number(payload.total) : games.length;
  return { games, total };
}

function formatGamePreview(game) {
  if (!game) return 'Unknown';
  const title = game.title || 'Unknown';
  const year = game.year ? ` (${game.year})` : '';
  const platform = game.platform ? ` - ${game.platform}` : '';
  return `${title}${year}${platform}`;
}

function buildToolResultFallback(toolCallsMade, userMessage) {
  const calls = Array.isArray(toolCallsMade) ? [...toolCallsMade].reverse() : [];
  const lower = normalize(userMessage).toLowerCase();
  for (const call of calls) {
    if ((call?.name === 'filter_games' || call?.name === 'search_games') && Array.isArray(call?.result?.games) && call.result.games.length > 0) {
      const games = call.result.games;
      if (/\b(?:top|best|good|recommend|suggest|favorite)\b/.test(lower)) {
        const preview = games.slice(0, 3).map(formatGamePreview).join('; ');
        return `A few strong picks: ${preview}. Want me to launch one?`;
      }
      const requestedTitle = (call?.input?.query || call?.input?.title || userMessage || 'that game').toString().trim();
      return buildSelectionReply(games, requestedTitle);
    }
    if (call?.name === 'get_random_game' && call?.result?.game) {
      return `How about ${formatGamePreview(call.result.game)}? Want me to launch it?`;
    }
  }
  return '';
}

function normalizeConversationalUtterance(rawText) {
  const text = stripTrailingVoiceAside((rawText || '').toString());
  if (!text) return '';

  return text
    .replace(/^(?:lots|large)\s+(?=(?:miss|miz|ms)\b\s*pac)/i, 'launch ')
    .replace(/\bverses of\b/gi, 'versions of')
    .replace(/\bverse of\b/gi, 'version of')
    .replace(/\bhow many verses\b/gi, 'how many versions')
    .replace(/\bwhat versions of\b/gi, 'what versions of')
    .replace(/\bwhich verses\b/gi, 'which versions');
}

function handleClassifiedResetTurn({ req, res, sess }) {
  resetLoRaConversationState(sess);
  saveSession(req, sess);
  res.json({
    success: true,
    response: buildResetGreeting(req),
    rounds: 0,
    game_launched: false
  });
  return true;
}

async function handleClassifiedPossessionTurn({ req, res, sess, cabinetId, inputSource, msgRaw, now, verdict }) {
  const requestedTitle = verdict?.payload?.title || extractPossessionQuestionTitle(msgRaw);
  if (!requestedTitle) return false;

  const requestedPlatform = verdict?.payload?.platform || null;
  const headers = buildLaunchboxBackendHeaders(req, cabinetId);
  const resolved = await resolveFreshTitleCandidates(req.app.locals.fastapiUrl, headers, requestedTitle, requestedPlatform);
  const strongCandidates = dedupeCandidatesById(resolved?.strongCandidates || []);
  if (strongCandidates.length <= 0) return false;

  if (strongCandidates.length > 1) {
    sess.chatState = SessionState.PENDING_SELECTION;
    sess.pendingLaunch = buildPendingLaunchEnvelope({
      requestedTitle: resolved.requestedTitle || requestedTitle,
      candidates: strongCandidates.slice(0, 5),
      originalCandidates: strongCandidates,
      inputSource,
      source: 'possession_question',
      originalUserText: msgRaw,
      platformHint: resolved.platformHint || null,
      createdAt: now
    });
    sess.loraConversationState = sess.pendingLaunch.state;
    sess.lastCandidates = strongCandidates.slice(0, 10);
    sess.lastTitle = resolved.requestedTitle || requestedTitle;
    saveSession(req, sess);
    res.json({
      success: true,
      response: buildSelectionReply(strongCandidates, resolved.requestedTitle || requestedTitle),
      rounds: 0,
      game_launched: false
    });
    return true;
  }

  const candidate = strongCandidates[0];
  sess.chatState = SessionState.PENDING_SELECTION;
  sess.pendingLaunch = buildPendingLaunchEnvelope({
    requestedTitle: resolved.requestedTitle || requestedTitle,
    candidates: [candidate],
    originalCandidates: [candidate],
    inputSource,
    source: 'possession_question',
    state: LORA_CONVERSATION_STATES.AWAITING_CONFIRMATION,
    originalUserText: msgRaw,
    platformHint: candidate.platform || resolved.platformHint || null,
    selectedCandidate: candidate,
    requiresConfirmation: true,
    createdAt: now
  });
  sess.loraConversationState = sess.pendingLaunch.state;
  sess.lastCandidates = [candidate];
  sess.lastTitle = candidate.title || resolved.requestedTitle || requestedTitle;
  sess.lastPlatform = candidate.platform || resolved.platformHint || sess.lastPlatform;
  saveSession(req, sess);
  res.json({
    success: true,
    response: buildPossessionReply(candidate),
    rounds: 0,
    game_launched: false
  });
  return true;
}

async function handleClassifiedLibraryCountTurn({ req, res, sess, cabinetId, msgRaw, now, verdict }) {
  const subject = verdict?.payload?.subject || extractLibraryQuestionSubject(msgRaw);
  if (!subject) return false;

  const backendUrl = req.app.locals.fastapiUrl;
  const platformMetadata = await getPlatformMetadata(backendUrl);
  const resolved = resolveLikelyLibrarySubject(subject, platformMetadata);
  sess.chatState = 'IDLE';
  sess.pendingLaunch = null;
  sess.loraConversationState = LORA_CONVERSATION_STATES.BROWSING;

  const conceptualCountRule = getConceptualGenreCountRule(subject, resolved);
  if (conceptualCountRule) {
    try {
      const payload = await fetchConceptualGenreGamesFromPreferredSource(backendUrl, conceptualCountRule, buildLaunchboxBackendHeaders(req, cabinetId));
      const response = applyConceptualGenreCountToSession(sess, conceptualCountRule, payload, msgRaw, now);
      saveSession(req, sess);
      res.json({
        success: true,
        response,
        rounds: 0,
        game_launched: false
      });
      return true;
    } catch (error) {
      console.warn(`[LoRa] Conceptual count lookup failed for ${conceptualCountRule.key}:`, error.message);
      sess.pendingLibraryQuestion = null;
      saveSession(req, sess);
      res.json({
        success: true,
        response: `I could not check the ${conceptualCountRule.label} library count right now. Try again in a moment.`,
        rounds: 0,
        game_launched: false
      });
      return true;
    }
  }

  if (resolved?.requiresClarification) {
    sess.pendingLibraryQuestion = {
      kind: 'count',
      subject,
      resolved,
      createdAt: now
    };
    saveSession(req, sess);
    res.json({
      success: true,
      response: buildLibraryClarificationReply(resolved),
      rounds: 0,
      game_launched: false
    });
    return true;
  }

  try {
    const payload = await fetchLibraryCountForSubject(backendUrl, resolved, buildLaunchboxBackendHeaders(req, cabinetId));
    sess.pendingLibraryQuestion = null;
    if (resolved?.type === 'title') {
      setActiveGameSubject(sess, resolved.canonical || resolved.raw || subject);
    }
    saveSession(req, sess);
    res.json({
      success: true,
      response: buildLibraryCountReply(resolved, payload),
      rounds: 0,
      game_launched: false
    });
    return true;
  } catch (error) {
    logLibraryCountFailure(resolved, error);
    sess.pendingLibraryQuestion = null;
    saveSession(req, sess);
    res.json({
      success: true,
      response: 'I could not check the library count right now. Try again in a moment.',
      rounds: 0,
      game_launched: false
    });
    return true;
  }
}

async function handleClassifiedBrowseTurn({ req, res, sess, cabinetId, msgRaw, now, platformMetadata, verdict }) {
  const platformBrowseIntent = detectPlatformBrowseIntent(msgRaw, platformMetadata);
  if (platformBrowseIntent) {
    try {
      const browseHeaders = buildLaunchboxBackendHeaders(req, cabinetId);
      const payload = await fetchGamesByPlatform(
        req.app.locals.fastapiUrl,
        platformBrowseIntent.platform,
        browseHeaders
      );
      const fallbackResponse = applyPlatformBrowseToSession(sess, platformBrowseIntent, payload, msgRaw, now);
      const response = await maybePolishDeterministicBrowseReply({
        fallbackReply: fallbackResponse,
        userMessage: msgRaw,
        kind: 'platform_browse',
        label: platformBrowseIntent.label,
        total: payload?.total,
        games: payload?.games || [],
        cabinetId
      });
      saveSession(req, sess);
      res.json({
        success: true,
        response,
        rounds: 0,
        game_launched: false
      });
      return true;
    } catch (error) {
      console.warn('[LoRa] Platform browse failed:', error.message);
      saveSession(req, sess);
      res.json({
        success: true,
        response: `I know you mean ${platformBrowseIntent.label} games, but I could not load that LaunchBox shelf right now. Try again in a moment, or tell me a specific title.`,
        rounds: 0,
        game_launched: false
      });
      return true;
    }
  }

  const generalBrowseIntent = detectGeneralBrowseIntent(msgRaw);
  if (generalBrowseIntent) {
    try {
      const browseHeaders = buildLaunchboxBackendHeaders(req, cabinetId);
      const payload = await fetchGeneralBrowseGames(req.app.locals.fastapiUrl, browseHeaders);
      const fallbackResponse = applyGeneralBrowseToSession(sess, generalBrowseIntent, payload, msgRaw, now);
      const response = await maybePolishDeterministicBrowseReply({
        fallbackReply: fallbackResponse,
        userMessage: msgRaw,
        kind: 'general_browse',
        label: generalBrowseIntent.label,
        total: payload?.total,
        games: payload?.games || [],
        cabinetId
      });
      saveSession(req, sess);
      res.json({
        success: true,
        response,
        rounds: 0,
        game_launched: false
      });
      return true;
    } catch (error) {
      console.warn('[LoRa] General browse failed:', error.message);
      saveSession(req, sess);
      res.json({
        success: true,
        response: 'Retro is a broad cabinet request, not one game title. I could not load browse results right now, so tell me a platform, genre, or exact game and I will narrow it down.',
        rounds: 0,
        game_launched: false
      });
      return true;
    }
  }

  const conceptualGenre = detectConceptualGenreQuery(msgRaw);
  if (conceptualGenre) {
    try {
      const browseHeaders = buildLaunchboxBackendHeaders(req, cabinetId);
      const payload = await fetchConceptualGenreGamesFromPreferredSource(req.app.locals.fastapiUrl, conceptualGenre, browseHeaders);
      const browseSource = payload?.source === 'gateway_index'
        ? `gateway_index_conceptual_genre:${conceptualGenre.key}`
        : `backend_conceptual_genre:${conceptualGenre.key}`;
      const fallbackResponse = applyConceptualGenreBrowseToSession(sess, conceptualGenre, payload, msgRaw, now, browseSource);
      const response = await maybePolishDeterministicBrowseReply({
        fallbackReply: fallbackResponse,
        userMessage: msgRaw,
        kind: 'conceptual_genre_browse',
        label: conceptualGenre.label,
        total: payload?.total,
        games: payload?.games || [],
        cabinetId
      });
      saveSession(req, sess);
      res.json({
        success: true,
        response,
        rounds: 0,
        game_launched: false
      });
      return true;
    } catch (error) {
      console.warn('[LoRa] Conceptual genre browse failed; falling through to AI:', error.message);
    }
  }

  if (!looksLikeLibraryBrowseQuestion(msgRaw) && verdict?.intent !== LORA_INTENTS.BROWSE) {
    return false;
  }

  const subject = verdict?.payload?.subject || extractLibraryBrowseSubject(msgRaw);
  if (!subject) return false;

  try {
    const browseHeaders = buildLaunchboxBackendHeaders(req, cabinetId);
    const games = await fetchLibraryBrowseGames(req.app.locals.fastapiUrl, subject, null, browseHeaders);
    sess.chatState = 'IDLE';
    sess.pendingLaunch = null;
    sess.pendingLibraryQuestion = null;
    sess.pendingLibraryBrowse = buildPendingBrowseEnvelope({
      subject,
      candidates: games.slice(0, 10),
      originalCandidates: games,
      source: 'backend_search',
      originalUserText: msgRaw,
      createdAt: now
    });
    sess.loraConversationState = sess.pendingLibraryBrowse.state;
    sess.lastCandidates = games.slice(0, 10);
    sess.lastTitle = subject;
    sess.lastPlatform = games[0]?.platform || sess.lastPlatform;
    const fallbackResponse = buildLibraryBrowseReply(subject, games);
    const response = await maybePolishDeterministicBrowseReply({
      fallbackReply: fallbackResponse,
      userMessage: msgRaw,
      kind: 'library_browse',
      label: subject,
      total: games.length,
      games,
      cabinetId
    });
    saveSession(req, sess);
    res.json({
      success: true,
      response,
      rounds: 0,
      game_launched: false
    });
    return true;
  } catch (error) {
    console.warn('[LoRa] Deterministic browse failed; falling through to AI:', error.message);
    return false;
  }
}

async function handleClassifiedReadOnlyTurn(options) {
  const { turnRoute, verdict } = options;
  if (turnRoute.action === LORA_MACHINE_ACTIONS.HANDLE_COUNT) {
    return handleClassifiedLibraryCountTurn(options);
  }
  if (turnRoute.action === LORA_MACHINE_ACTIONS.HANDLE_BROWSE) {
    return handleClassifiedBrowseTurn(options);
  }
  if (turnRoute.action === LORA_MACHINE_ACTIONS.HANDLE_POSSESSION) {
    return handleClassifiedPossessionTurn(options);
  }
  if (verdict?.intent === LORA_INTENTS.COUNT) {
    return handleClassifiedLibraryCountTurn(options);
  }
  if (verdict?.intent === LORA_INTENTS.BROWSE) {
    return handleClassifiedBrowseTurn(options);
  }
  if (verdict?.intent === LORA_INTENTS.POSSESSION) {
    return handleClassifiedPossessionTurn(options);
  }
  return false;
}

// NOTE: normalize, normalizeTitleForMatch, parseRequestedGame,
// and stringifyCandidates are imported from '../gems/aa-lora/parsers.js'

/**
 * POST /api/launchbox/ai/clear-session
 * Clear conversation history to stop echo issues
 */
router.post('/ai/clear-session', async (req, res) => {
  const key = sessionKey(req);
  try {
    // Clear session via Supabase-backed SessionStore
    await supabaseSessionStore.clear(key);
    console.log(`[LoRa] Session ${key} manually cleared (Supabase)`);
    res.json({ success: true, message: 'Session cleared' });
  } catch (error) {
    console.error(`[LoRa] Session clear error:`, error.message);
    res.json({ success: true, message: 'Session cleared (local only)' });
  }
});

/**
 * POST /api/launchbox/chat (and /api/launchbox/ai/chat)
 * Chat with LoRa AI assistant about games (chat-only, no speech).
 */
async function handleLoRaChat(req, res) {
  try {
    const originalJson = res.json.bind(res);
    res.json = (payload) => originalJson(withPanelReply(payload));

    let { message, context } = normalizeLoRaChatRequest(req.body || {});
    const normalizedIncomingMessage = normalizeConversationalUtterance(message);
    const inputSource = getLoRaInputSource(req, context);
    const isVoiceInput = inputSource === 'voice';
    const turnMode = String(req.headers['x-turn-mode'] || (isVoiceInput ? 'voice' : 'chat')).trim().toLowerCase() === 'voice'
      ? 'voice'
      : 'chat';

    if (!message || typeof message !== 'string') {
      return res.status(400).json({
        error: 'Invalid request',
        message: 'Message field is required'
      });
    }

    if (!isBackendFullyReady()) {
      const backendStartup = getBackendStartupStatus();
      const reachable = isBackendReachable();
      const elapsed = backendStartup.elapsedSeconds;
      const remaining = Math.max(5, 30 - elapsed);
      let response;

      if (backendStartup.status === 'error') {
        response = "I'm having trouble finishing startup, so the LaunchBox game library is not ready yet. Please check the backend logs and try again.";
      } else if (!reachable && !backendStartup.inGracePeriod) {
        response = "I can't reach the game library service right now. Please check that the backend is running and try again.";
      } else if (reachable) {
        response = `I'm still warming up. Give me about ${remaining} more seconds and try again.`;
      } else {
        response = "I'm starting up right now. Give me about 30 seconds to get ready.";
      }

      console.log(`[LoRa] Backend not ready (status=${backendStartup.status}, reachable=${reachable}, elapsed=${elapsed}s)`);
      return res.json({
        success: true,
        response,
        rounds: 0,
        game_launched: false
      });
    }

    // Set FastAPI URL and client context for tool execution
    setFastapiUrl(req.app.locals.fastapiUrl);
    const cabinetId = getCabinetId(req);
    setClientContext({
      deviceId: cabinetId,
      panel: 'launchbox',
      turnMode,
      userProfile: req.headers['x-user-profile'] || '',
      userName: req.headers['x-user-name'] || '',
      sessionOwner: req.headers['x-session-owner'] || req.headers['x-user-profile'] || ''
    });
    let platformMetadata = null;
    try {
      platformMetadata = await getPlatformMetadata(req.app.locals.fastapiUrl);
    } catch (error) {
      console.warn('[LoRa] Platform metadata warmup failed before sync launch parsing:', error.message);
    }

    // Sticky context for follow-ups (now async, Supabase-backed)
    const sess = await getSession(req);

    const now = Date.now();
    const incomingText = (normalizedIncomingMessage || '').toString();
    const msgRaw = stripLeadingRequestFiller(incomingText);
    const msg = msgRaw.trim().toLowerCase();
    const numericChoice = msg.match(/^\s*(\d{1,2})\s*$/);

    if (hasRecentLaunchConversationContext(sess, now)) {
      const response = buildPostLaunchLocalReply(sess, incomingText);
      if (response) {
        sess.chatState = SessionState.IDLE;
        sess.pendingLaunch = null;
        sess.pendingLibraryQuestion = null;
        sess.pendingLibraryBrowse = null;
        sess.loraConversationState = LORA_CONVERSATION_STATES.IDLE;
        appendDeterministicChatHistory(sess, incomingText, response);
        saveSession(req, sess);
        return res.json({
          success: true,
          response,
          rounds: 0,
          game_launched: false
        });
      }
    }

    const turnVerdict = await classifyTurn(msgRaw, sess, { now });
    const turnRoute = routeLoRaTurn(turnVerdict, sess, { now });

    if (
      turnRoute.action === LORA_MACHINE_ACTIONS.RESET ||
      turnRoute.action === LORA_MACHINE_ACTIONS.GREETING
    ) {
      handleClassifiedResetTurn({ req, res, sess });
      return;
    }

    const pendingBrowseFresh =
      sess.pendingLibraryBrowse &&
      isCandidateEnvelopeFresh(sess.pendingLibraryBrowse, now, PENDING_SELECTION_TTL_MS);
    if (sess.pendingLibraryBrowse && !pendingBrowseFresh) {
      expireCandidateEnvelope(sess.pendingLibraryBrowse, now);
      sess.pendingLibraryBrowse = null;
      sess.loraConversationState = LORA_CONVERSATION_STATES.CANCELLED;
    }

    if (
      sess.chatState !== SessionState.PENDING_SELECTION
      && !pendingBrowseFresh
      && numericChoice
      && Array.isArray(sess.lastCandidates)
      && sess.lastCandidates.length > 1
    ) {
      const lastAssistantText = getLastAssistantText(sess);
      if (looksLikeSelectionPrompt(lastAssistantText) || hasVisibleNumberedChoices(lastAssistantText)) {
          primePendingSelection(sess, sess.lastCandidates, now, sess.lastTitle, inputSource);
      }
    }

    if (
      sess.chatState !== SessionState.PENDING_SELECTION
      && !pendingBrowseFresh
      && !numericChoice
      && Array.isArray(sess.lastCandidates)
      && sess.lastCandidates.length > 1
      && looksLikeRefinementOnly(msgRaw)
    ) {
      primePendingSelection(sess, sess.lastCandidates, now, sess.lastTitle, inputSource);
    }

    const pendingFresh = sess.chatState === 'PENDING_SELECTION' && sess.pendingLaunch && isCandidateEnvelopeFresh(sess.pendingLaunch, now, PENDING_SELECTION_TTL_MS);
    if (sess.chatState === 'PENDING_SELECTION' && !pendingFresh) {
      sess.chatState = 'IDLE';
      expireCandidateEnvelope(sess.pendingLaunch || {}, now);
      sess.pendingLaunch = null;
      sess.loraConversationState = LORA_CONVERSATION_STATES.CANCELLED;
    }
    const targetedPendingLaunchRefinement = pendingFresh &&
      looksLikeTargetedPendingLaunchRefinement(msgRaw, sess.pendingLaunch);

    if (turnRoute.action === LORA_MACHINE_ACTIONS.HANDLE_UNDO && sess.chatState !== SessionState.PENDING_SELECTION) {
      const recentLaunch = hasRecentAutoLaunch(sess, now);
      const undoCandidates = recentLaunch
        ? getLaunchUndoCandidates(sess.lastCandidates, sess.lastLaunchedGameId)
        : [];

      // WHY: spoken undo is a conversational reselection boundary; this route must not kill emulator processes.
      if (recentLaunch && undoCandidates.length > 0) {
        primeAutoLaunchUndoSelection(sess, undoCandidates, now, inputSource, msgRaw);
        saveSession(req, sess);
        return res.json({
          success: true,
          response: buildAutoLaunchUndoSelectionReply(sess, undoCandidates),
          rounds: 0,
          game_launched: false
        });
      }

      saveSession(req, sess);
      return res.json({
        success: true,
        response: recentLaunch
          ? buildAutoLaunchUndoSelectionReply(sess, [])
          : "I don't have a recent launch to revise. Tell me what to launch instead.",
        rounds: 0,
        game_launched: false
      });
    }

    if ((turnRoute.action === LORA_MACHINE_ACTIONS.HANDLE_REFINEMENT || targetedPendingLaunchRefinement) && sess.chatState === 'PENDING_SELECTION' && sess.pendingLaunch && pendingFresh) {
      sess.pendingLaunch.updatedAt = now;
      const refinementText = stripTrailingVoiceAside(msgRaw);
      const refinement = parseRefinementText(refinementText);

      if (refinement && refinement.cancel) {
        sess.chatState = 'IDLE';
        cancelCandidateEnvelope(sess.pendingLaunch, now);
        sess.pendingLaunch = null;
        sess.loraConversationState = LORA_CONVERSATION_STATES.CANCELLED;
        saveSession(req, sess);
        return res.json({
          success: true,
          response: 'Okay, cancelled.',
          rounds: 0,
          game_launched: false
        });
      }

      // "Something else" rejects the pending launch; continuing into refinement auto-launched the lone NES Pinball match.
      if (isAlternativeLaunchRejection(msgRaw)) {
        const rejectedPinballCandidate = pendingLaunchMentionsPinball(sess.pendingLaunch);
        sess.chatState = 'IDLE';
        cancelCandidateEnvelope(sess.pendingLaunch, now);
        sess.pendingLaunch = null;
        sess.loraConversationState = LORA_CONVERSATION_STATES.CANCELLED;

        if (rejectedPinballCandidate) {
          const pinballRule = getConceptualGenreRuleByKey('pinball');
          if (pinballRule) {
            try {
              const browseHeaders = {
                'Content-Type': 'application/json',
                'x-panel': 'launchbox',
                'x-device-id': cabinetId,
                'x-user-profile': req.headers['x-user-profile'] || '',
                'x-user-name': req.headers['x-user-name'] || '',
                'x-session-owner': req.headers['x-session-owner'] || ''
              };
              const payload = await fetchConceptualGenreGames(req.app.locals.fastapiUrl, pinballRule, browseHeaders);
              const response = applyConceptualGenreBrowseToSession(
                sess,
                pinballRule,
                payload,
                msgRaw,
                now,
                `backend_conceptual_genre:${pinballRule.key}:rejected_launch`
              );
              saveSession(req, sess);
              return res.json({
                success: true,
                response,
                rounds: 0,
                game_launched: false
              });
            } catch (error) {
              console.warn('[LoRa] Pinball alternative browse failed after rejected launch:', error.message);
            }
          }
        }

        saveSession(req, sess);
        return res.json({
          success: true,
          response: "Okay, I won't launch that one. Tell me the title, platform, or kind of game you want instead.",
          rounds: 0,
          game_launched: false
        });
      }

      const repeatedSelectedCandidate = sess.pendingLaunch?.selectedCandidate;
      if (
        repeatedSelectedCandidate?.id &&
        normalizeTitleForMatch(msgRaw) === normalizeTitleForMatch(repeatedSelectedCandidate.title)
      ) {
        const launched = await launchResolvedCandidateFromRoute({
          req,
          res,
          sess,
          cabinetId,
          candidate: repeatedSelectedCandidate,
          candidates: sess.pendingLaunch.originalCandidates || sess.pendingLaunch.candidates || [],
          replyTitle: repeatedSelectedCandidate.title
        });
        if (launched) return;
      }

      const choice = msg.match(/^\s*(\d{1,2})\s*$/);
      const confirmedCandidate = getLaunchSafeCandidateFromEnvelope(
        sess.pendingLaunch,
        msgRaw,
        now,
        PENDING_SELECTION_TTL_MS
      );
      const singleLaunchConfirmed = Boolean(confirmedCandidate);
      if ((choice || singleLaunchConfirmed) && Array.isArray(sess.pendingLaunch.candidates)) {
        const selection = singleLaunchConfirmed
          ? { candidate: confirmedCandidate, envelope: sess.pendingLaunch, expired: false }
          : selectCandidateEnvelopeByNumericChoice(sess.pendingLaunch, msgRaw, now, PENDING_SELECTION_TTL_MS);
        if (selection?.expired) {
          sess.chatState = 'IDLE';
          sess.pendingLaunch = null;
          sess.loraConversationState = LORA_CONVERSATION_STATES.CANCELLED;
          saveSession(req, sess);
          return res.json({
            success: true,
            response: 'That selection expired. Tell me the game again and I will look it up.',
            rounds: 0,
            game_launched: false
          });
        }
        sess.pendingLaunch = selection.envelope || sess.pendingLaunch;
        sess.loraConversationState = sess.pendingLaunch.state || sess.loraConversationState;
        const cand = selection.candidate;
        if (cand && cand.id) {
          try {
            const backendUrl = req.app.locals.fastapiUrl;
            const launchData = await launchCandidateFromGateway(backendUrl, cand, {
              'Content-Type': 'application/json',
              'x-panel': 'launchbox',
              'x-device-id': cabinetId
            });
            if (launchData.success) {
              applyLaunchSuccessToSession(sess, cand, launchData, {
                candidates: sess.pendingLaunch.originalCandidates || sess.pendingLaunch.candidates || []
              });
              saveSession(req, sess);
              return res.json({
                success: true,
                response: appendAutoLaunchUndoOffer(`Launching ${cand.title}!`),
                rounds: 0,
                game_launched: true
              });
            }
            console.warn(`[LoRa] Selection launch failed for ${cand.title || cand.id}:`, launchData?.message || 'unknown launch failure');
          } catch (error) {
            console.warn(`[LoRa] Selection launch failed for ${cand.title || cand.id}:`, error.message);
          }
        }
      }

      const backendUrl = req.app.locals.fastapiUrl;
      const platformAliases = await getPlatformAliasesCached(backendUrl);
      const launchHeaders = {
        'Content-Type': 'application/json',
        'x-panel': 'launchbox',
        'x-device-id': cabinetId,
        'x-user-profile': req.headers['x-user-profile'] || '',
        'x-user-name': req.headers['x-user-name'] || '',
        'x-session-owner': req.headers['x-session-owner'] || ''
      };
      const originalCandidates = Array.isArray(sess.pendingLaunch.originalCandidates)
        ? sess.pendingLaunch.originalCandidates
        : (Array.isArray(sess.pendingLaunch.candidates) ? sess.pendingLaunch.candidates : []);
      const baseCandidates = originalCandidates;

      const directPlatformHint = inferPendingPlatformHint(
        refinementText,
        baseCandidates,
        platformMetadata,
        platformAliases
      );
      const platformFilteredCandidates = directPlatformHint
        ? filterCandidatesByPlatform(baseCandidates, directPlatformHint)
        : [];
      const directTitleCandidate = findBrowseCandidateByTitle(baseCandidates, refinementText) ||
        findExactTitleCandidate(baseCandidates, normalizeBrowseTitleAlias(refinementText));
      if (
        directPlatformHint &&
        directTitleCandidate?.id &&
        !candidateMatchesPlatform(directTitleCandidate, directPlatformHint)
      ) {
        sess.pendingLaunch = buildPendingLaunchEnvelope({
          requestedTitle: normalizeBrowseTitleAlias(msgRaw) || sess.pendingLaunch.requestedTitle,
          candidates: [directTitleCandidate],
          originalCandidates: [directTitleCandidate],
          inputSource: sess.pendingLaunch.inputSource || inputSource,
          source: 'backend_resolve_refinement_platform_mismatch',
          state: LORA_CONVERSATION_STATES.AWAITING_CONFIRMATION,
          originalUserText: msgRaw,
          platformHint: directTitleCandidate.platform || sess.pendingLaunch.platformHint || null,
          selectedCandidate: directTitleCandidate,
          requiresConfirmation: true,
          createdAt: sess.pendingLaunch.createdAt || now,
          updatedAt: now
        });
        sess.loraConversationState = sess.pendingLaunch.state;
        sess.lastCandidates = [directTitleCandidate];
        sess.lastTitle = directTitleCandidate.title || sess.pendingLaunch.requestedTitle;
        sess.lastPlatform = directTitleCandidate.platform || sess.lastPlatform;
        saveSession(req, sess);
        return res.json({
          success: true,
          response: buildPlatformMismatchConfirmationResponse(
            normalizeBrowseTitleAlias(msgRaw) || sess.pendingLaunch.requestedTitle,
            directTitleCandidate,
            directPlatformHint
          ),
          rounds: 0,
          game_launched: false
        });
      }
      let applied = null;
      if (
        directTitleCandidate?.id &&
        (!directPlatformHint || candidateMatchesPlatform(directTitleCandidate, directPlatformHint))
      ) {
        applied = { candidates: [directTitleCandidate], reason: 'title:exact_refinement' };
      }
      const pacManVariant = getCanonicalPacManVariantArcade(
        refinementText,
        refinement,
        sess.pendingLaunch,
        sess.pendingLaunch?.requestedTitle,
        baseCandidates
      );
      if (pacManVariant) {
        try {
          const canonicalPacManCandidate = await resolveCanonicalPacManArcade(backendUrl, launchHeaders, pacManVariant);
          if (
            canonicalPacManCandidate?.id &&
            (!directPlatformHint || candidateMatchesPlatform(canonicalPacManCandidate, directPlatformHint))
          ) {
            applied = { candidates: [canonicalPacManCandidate], reason: `pacman_variant:${pacManVariant}` };
          }
        } catch (error) {
          console.warn('[LoRa] Pac-Man variant exact arcade lookup failed during refinement:', error.message);
        }
      }
      applied = applied || (platformFilteredCandidates.length > 0
        ? { candidates: platformFilteredCandidates, reason: `platform:${directPlatformHint}` }
        : applyRefinement({
          candidates: baseCandidates,
          originalCandidates,
          refinement,
          platformAliases
        }));

      if (directPlatformHint && applied && Array.isArray(applied.candidates) && applied.candidates.length > 1) {
        const exactLocalCandidate = findExactTitleCandidate(
          applied.candidates,
          sess.pendingLaunch?.requestedTitle,
          directPlatformHint
        );
        if (exactLocalCandidate) {
          applied.candidates = [exactLocalCandidate];
        } else {
          try {
            const exactLibraryCandidate = await fetchExactPlatformTitleCandidate(
              backendUrl,
              sess.pendingLaunch?.requestedTitle,
              directPlatformHint,
              launchHeaders
            );
            if (exactLibraryCandidate?.id) {
              applied.candidates = [exactLibraryCandidate];
            }
          } catch (error) {
            // Keep the local narrowed list if the backend exact lookup fails.
            console.warn('[LoRa] Exact platform lookup failed during refinement:', error.message);
          }
        }
      }

      const exactRequestedCandidate = pickExactRequestedTitleCandidate(
        applied?.candidates,
        sess.pendingLaunch?.requestedTitle
      );
      if (exactRequestedCandidate) {
        applied.candidates = [exactRequestedCandidate];
      }

      if (applied && Array.isArray(applied.candidates) && applied.candidates.length === 1) {
        const cand = applied.candidates[0];
        if (cand && cand.id) {
          try {
            const launchData = await launchCandidateFromGateway(backendUrl, cand, {
              'Content-Type': 'application/json',
              'x-panel': 'launchbox',
              'x-device-id': cabinetId
            });
            if (launchData.success) {
              applyLaunchSuccessToSession(sess, cand, launchData, { candidates: originalCandidates });
              saveSession(req, sess);
              return res.json({
                success: true,
                response: appendAutoLaunchUndoOffer(`Launching ${cand.title} (${cand.platform || 'Unknown'})...`),
                rounds: 0,
                game_launched: true
              });
            }
            console.warn(`[LoRa] Refined launch failed for ${cand.title || cand.id}:`, launchData?.message || 'unknown launch failure');
          } catch (error) {
            console.warn(`[LoRa] Refined launch failed for ${cand.title || cand.id}:`, error.message);
          }
        }
      }

      if (applied && Array.isArray(applied.candidates) && applied.candidates.length > 1) {
        sess.pendingLaunch = buildPendingLaunchEnvelope({
          requestedTitle: sess.pendingLaunch.requestedTitle,
          candidates: applied.candidates.slice(0, 5),
          originalCandidates: applied.candidates,
          inputSource: sess.pendingLaunch.inputSource || inputSource,
          source: sess.pendingLaunch.source || 'backend_resolve_refinement',
          originalUserText: sess.pendingLaunch.originalUserText || msgRaw,
          platformHint: directPlatformHint || sess.pendingLaunch.platformHint || null,
          createdAt: sess.pendingLaunch.createdAt || now,
          updatedAt: now
        });
        sess.loraConversationState = sess.pendingLaunch.state;
        saveSession(req, sess);
        return res.json({
          success: true,
          response: buildSelectionReply(applied.candidates, sess.pendingLaunch.requestedTitle),
          rounds: 0,
          game_launched: false
        });
      }

      if (applied && Array.isArray(applied.candidates) && applied.candidates.length === 0) {
        saveSession(req, sess);
        return res.json({
          success: true,
          response: `I could not narrow that down from your last answer. ${buildSelectionReply(originalCandidates, sess.pendingLaunch.requestedTitle)}`,
          rounds: 0,
          game_launched: false
        });
      }

      saveSession(req, sess);
      return res.json({
        success: true,
        response: `${buildSelectionReply(originalCandidates, sess.pendingLaunch.requestedTitle)} You can also say cancel.`,
        rounds: 0,
        game_launched: false
      });
    }

    if (turnRoute.action === LORA_MACHINE_ACTIONS.HANDLE_BROWSE_FOLLOWUP && pendingBrowseFresh) {
      const browse = sess.pendingLibraryBrowse;
      const browseHeaders = {
        'Content-Type': 'application/json',
        'x-panel': 'launchbox',
        'x-device-id': cabinetId,
        'x-user-profile': req.headers['x-user-profile'] || '',
        'x-user-name': req.headers['x-user-name'] || '',
        'x-session-owner': req.headers['x-session-owner'] || ''
      };

      if (/^(?:cancel|never mind|nevermind|stop|new search)\b/i.test(msgRaw)) {
        sess.pendingLibraryBrowse = null;
        saveSession(req, sess);
        return res.json({
          success: true,
          response: 'Okay. What should we look for next?',
          rounds: 0,
          game_launched: false
        });
      }

      const platformHint = extractPlatformHintFromText(msgRaw);
      const offeredCandidates = Array.isArray(browse.originalCandidates)
        ? browse.originalCandidates
        : (Array.isArray(browse.candidates) ? browse.candidates : []);
      let selectedCandidate = null;
      let selectedViaLastOffered = false;
      let lastOfferedRequestedTitle = null;
      let selectedRequestedTitle = null;
      if (numericChoice && Array.isArray(browse.candidates)) {
        const selection = selectCandidateEnvelopeByNumericChoice(browse, msgRaw, now, PENDING_SELECTION_TTL_MS);
        selectedCandidate = selection.candidate;
        selectedRequestedTitle = selectedCandidate?.title || null;
        if (selection.envelope && !selection.expired) {
          sess.pendingLibraryBrowse = selection.envelope;
        }
      }
      if (!selectedCandidate && isOriginalBrowseSelection(msgRaw)) {
        selectedCandidate = selectOriginalBrowseCandidate(
          browse.originalCandidates || browse.candidates,
          browse.subject,
          browse.platform || null
        );
        selectedRequestedTitle = selectedCandidate?.title || null;
      }
      if (!selectedCandidate) {
        selectedCandidate = findBrowseCandidateByTitle(browse.candidates, msgRaw) ||
          findBrowseCandidateByTitle(browse.originalCandidates, msgRaw);
        if (selectedCandidate) {
          selectedRequestedTitle = normalizeBrowseTitleAlias(msgRaw);
        }
      }
      if (!selectedCandidate) {
        const offeredMatch = findDominantLastOfferedCandidate(msgRaw, offeredCandidates, platformHint);
        if (offeredMatch?.candidate) {
          selectedCandidate = offeredMatch.candidate;
          selectedViaLastOffered = true;
          lastOfferedRequestedTitle = offeredMatch.requestedTitle;
          selectedRequestedTitle = offeredMatch.requestedTitle;
        }
      }

      if (selectedCandidate?.id && platformHint && !candidateMatchesPlatform(selectedCandidate, platformHint)) {
        let platformResolved = null;
        try {
          platformResolved = await resolveTitleOnPlatform(
            req.app.locals.fastapiUrl,
            browseHeaders,
            selectedCandidate.title || selectedRequestedTitle || lastOfferedRequestedTitle,
            platformHint,
            10
          );
        } catch (error) {
          console.warn('[LoRa] Browse selected-title platform check failed:', error.message);
        }

        if (platformResolved?.candidate && candidateMatchesPlatform(platformResolved.candidate, platformHint)) {
          selectedCandidate = platformResolved.candidate;
          selectedViaLastOffered = true;
          lastOfferedRequestedTitle = selectedRequestedTitle || lastOfferedRequestedTitle || selectedCandidate.title;
        } else {
          sess.chatState = SessionState.PENDING_SELECTION;
          sess.pendingLibraryBrowse = null;
          sess.pendingLaunch = buildPendingLaunchEnvelope({
            requestedTitle: selectedRequestedTitle || lastOfferedRequestedTitle || selectedCandidate.title || browse.subject,
            candidates: [selectedCandidate],
            originalCandidates: [selectedCandidate],
            inputSource,
            source: 'backend_search_selection_platform_mismatch',
            state: LORA_CONVERSATION_STATES.AWAITING_CONFIRMATION,
            originalUserText: msgRaw,
            platformHint: selectedCandidate.platform || browse.platform || null,
            selectedCandidate,
            requiresConfirmation: true,
            createdAt: now
          });
          sess.loraConversationState = sess.pendingLaunch.state;
          sess.lastCandidates = [selectedCandidate];
          sess.lastTitle = selectedCandidate.title || browse.subject;
          sess.lastPlatform = selectedCandidate.platform || browse.platform || sess.lastPlatform;
          saveSession(req, sess);
          return res.json({
            success: true,
            response: buildPlatformMismatchConfirmationResponse(
              selectedRequestedTitle || lastOfferedRequestedTitle || msgRaw,
              selectedCandidate,
              platformHint
            ),
            rounds: 0,
            game_launched: false
          });
        }
      }

      const platformAlreadyEstablished = platformHint && (
        normalizeTitleForMatch(platformHint) === normalizeTitleForMatch(browse.platform || browse.platformHint) ||
        normalizeTitleForMatch(friendlyPlatformLabel(platformHint)) === normalizeTitleForMatch(browse.subject)
      );
      if (platformHint && !selectedViaLastOffered && !platformAlreadyEstablished) {
        try {
          const narrowed = await fetchLibraryBrowseGames(req.app.locals.fastapiUrl, browse.subject, platformHint, browseHeaders);
          const narrowedCandidate = findBrowseCandidateByTitle(narrowed, msgRaw);
          if (narrowedCandidate) {
            selectedCandidate = narrowedCandidate;
          } else if (!selectedCandidate && narrowed.length === 1) {
            selectedCandidate = narrowed[0];
          } else {
            sess.pendingLibraryBrowse = buildPendingBrowseEnvelope({
              subject: browse.subject,
              candidates: narrowed.slice(0, 10),
              originalCandidates: narrowed,
              source: browse.source || 'backend_search_refinement',
              originalUserText: browse.originalUserText || msgRaw,
              platformHint,
              createdAt: browse.createdAt || now,
              updatedAt: now
            });
            sess.loraConversationState = sess.pendingLibraryBrowse.state;
            sess.lastCandidates = narrowed.slice(0, 10);
            sess.lastTitle = browse.subject;
            sess.lastPlatform = platformHint;
            saveSession(req, sess);
            return res.json({
              success: true,
              response: buildLibraryBrowseNarrowingReply(browse.subject, platformHint, narrowed),
              rounds: 0,
              game_launched: false
            });
          }
        } catch (error) {
          // Keep the existing browse context and ask the user to clarify.
          console.warn('[LoRa] Browse platform narrowing failed:', error.message);
        }
      }

      if (!selectedCandidate) {
        const aliasTitle = normalizeBrowseTitleAlias(msgRaw);
        if (aliasTitle && normalizeTitleForMatch(aliasTitle) !== normalizeTitleForMatch(msgRaw)) {
          try {
            const titleMatches = await fetchLibraryBrowseGames(req.app.locals.fastapiUrl, aliasTitle, browse.platform || null, browseHeaders);
            selectedCandidate = findBrowseCandidateByTitle(titleMatches, aliasTitle) ||
              (titleMatches.length === 1 ? titleMatches[0] : null);
          } catch (error) {
            console.warn('[LoRa] Browse alias lookup failed:', error.message);
          }
        }
      }

      if (selectedCandidate?.id) {
        if (selectedViaLastOffered && platformHint) {
          try {
            const resolved = await resolveTitleOnPlatform(
              req.app.locals.fastapiUrl,
              browseHeaders,
              selectedCandidate.title || lastOfferedRequestedTitle,
              platformHint,
              10
            );
            const selectedCandidateMatchesPlatform = filterCandidatesByPlatform([selectedCandidate], platformHint).length === 1;
            const cand = resolved?.candidate || (selectedCandidateMatchesPlatform ? selectedCandidate : null);
            if (!cand) {
              throw new Error(`no ${platformHint} launchable candidate for ${selectedCandidate.title || lastOfferedRequestedTitle}`);
            }
            const launchData = await launchCandidateFromGateway(req.app.locals.fastapiUrl, cand, browseHeaders);
            if (launchData?.success) {
              applyLaunchSuccessToSession(sess, cand, launchData, { candidates: offeredCandidates });
              saveSession(req, sess);
              return res.json({
                success: true,
                response: appendAutoLaunchUndoOffer(`Launching ${cand.title}${cand.platform ? ` (${cand.platform})` : ''}...`),
                rounds: 0,
                game_launched: true
              });
            }
            console.warn(`[LoRa] Last-offered browse launch failed for ${cand.title || cand.id}:`, launchData?.message || 'unknown launch failure');
          } catch (error) {
            console.warn('[LoRa] Last-offered browse launch failed:', error.message);
          }
        }

        sess.chatState = SessionState.PENDING_SELECTION;
        sess.pendingLibraryBrowse = null;
        sess.pendingLaunch = buildPendingLaunchEnvelope({
          requestedTitle: lastOfferedRequestedTitle || selectedCandidate.title || browse.subject,
          candidates: [selectedCandidate],
          originalCandidates: [selectedCandidate],
          inputSource,
          source: 'backend_search_selection',
          state: LORA_CONVERSATION_STATES.AWAITING_CONFIRMATION,
          originalUserText: msgRaw,
          platformHint: selectedCandidate.platform || browse.platform || null,
          selectedCandidate,
          requiresConfirmation: true,
          createdAt: now
        });
        sess.loraConversationState = sess.pendingLaunch.state;
        sess.lastCandidates = [selectedCandidate];
        sess.lastTitle = selectedCandidate.title || browse.subject;
        sess.lastPlatform = selectedCandidate.platform || browse.platform || sess.lastPlatform;
        saveSession(req, sess);
        return res.json({
          success: true,
          response: buildSingleLaunchConfirmationResponse(
            lastOfferedRequestedTitle || selectedCandidate.title || browse.subject,
            selectedCandidate
          ),
          rounds: 0,
          game_launched: false
        });
      }

      browse.updatedAt = now;
      sess.loraConversationState = browse.state || LORA_CONVERSATION_STATES.BROWSING;
      saveSession(req, sess);
      return res.json({
        success: true,
        response: `I'm still with you on ${browse.subject}. Tell me the platform or exact title, and I will narrow it down.`,
        rounds: 0,
        game_launched: false
      });
    }

    const pendingLibraryFresh =
      sess.pendingLibraryQuestion &&
      (now - (sess.pendingLibraryQuestion.createdAt || 0)) < PENDING_SELECTION_TTL_MS;
    if (sess.pendingLibraryQuestion && !pendingLibraryFresh) {
      sess.pendingLibraryQuestion = null;
    }
    const pendingLibraryResolved = pendingLibraryFresh ? sess.pendingLibraryQuestion?.resolved : null;
    const pendingPlatformClarification = isPendingPlatformLibraryClarification(pendingLibraryResolved);

    if (pendingLibraryFresh && isAffirmativeLaunchConfirmation(msgRaw) && !pendingPlatformClarification) {
      const resolved = sess.pendingLibraryQuestion.resolved;
      try {
        const backendUrl = req.app.locals.fastapiUrl;
        const payload = await fetchLibraryCountForSubject(backendUrl, resolved, buildLaunchboxBackendHeaders(req, cabinetId));
        sess.pendingLibraryQuestion = null;
        sess.chatState = 'IDLE';
        sess.pendingLaunch = null;
        sess.loraConversationState = LORA_CONVERSATION_STATES.IDLE;
        if (resolved?.type === 'title') {
          setActiveGameSubject(sess, resolved.canonical || resolved.raw || resolved.subject);
        }
        saveSession(req, sess);
        return res.json({
          success: true,
          response: buildLibraryCountReply(resolved, payload),
          rounds: 0,
          game_launched: false
        });
      } catch (error) {
        logLibraryCountFailure(resolved, error);
        sess.pendingLibraryQuestion = null;
        saveSession(req, sess);
        return res.json({
          success: true,
          response: 'I could not check the library count right now. Try again in a moment.',
          rounds: 0,
          game_launched: false
        });
      }
    }

    if (pendingLibraryFresh && /^(?:no|nope|cancel|never mind|nevermind|not that)\b/i.test(msgRaw)) {
      sess.pendingLibraryQuestion = null;
      sess.loraConversationState = LORA_CONVERSATION_STATES.CANCELLED;
      saveSession(req, sess);
      return res.json({
        success: true,
        response: 'Okay. What exact game, series, or platform should I check?',
        rounds: 0,
        game_launched: false
      });
    }

    if (pendingLibraryFresh && pendingPlatformClarification && !looksLikeLibraryCountQuestion(msgRaw)) {
      const backendUrl = req.app.locals.fastapiUrl;
      const platformMetadata = await getPlatformMetadata(backendUrl);
      const resolved = resolveLikelyLibrarySubject(msgRaw, platformMetadata);
      if (resolved?.type === 'platform' && resolved.requiresClarification) {
        // Re-resolve the follow-up against live metadata so "Sega" keeps listing the current library platforms.
        sess.pendingLibraryQuestion = {
          kind: 'count',
          subject: msgRaw,
          resolved,
          createdAt: now
        };
        saveSession(req, sess);
        return res.json({
          success: true,
          response: buildLibraryClarificationReply(resolved),
          rounds: 0,
          game_launched: false
        });
      }
      if (resolved?.type === 'platform' && resolved.canonical) {
        try {
          const payload = await fetchLibraryCountForSubject(backendUrl, resolved, buildLaunchboxBackendHeaders(req, cabinetId));
          sess.pendingLibraryQuestion = null;
          sess.chatState = 'IDLE';
          sess.pendingLaunch = null;
          sess.loraConversationState = LORA_CONVERSATION_STATES.IDLE;
          if (resolved?.type === 'title') {
            setActiveGameSubject(sess, resolved.canonical || resolved.raw || resolved.subject);
          }
          saveSession(req, sess);
          return res.json({
            success: true,
            response: buildLibraryCountReply(resolved, payload),
            rounds: 0,
            game_launched: false
          });
        } catch (error) {
          logLibraryCountFailure(resolved, error);
          sess.pendingLibraryQuestion = null;
          saveSession(req, sess);
          return res.json({
            success: true,
            response: 'I could not check the library count right now. Try again in a moment.',
            rounds: 0,
            game_launched: false
          });
        }
      }

      // A list clarification cannot be answered with "yes"; keep the candidate list visible instead of guessing.
      saveSession(req, sess);
      return res.json({
        success: true,
        response: buildLibraryClarificationReply(pendingLibraryResolved),
        rounds: 0,
        game_launched: false
      });
    }

    const readOnlyHandled = await handleClassifiedReadOnlyTurn({
      req,
      res,
      sess,
      cabinetId,
      inputSource,
      msgRaw,
      now,
      platformMetadata,
      verdict: turnVerdict,
      turnRoute
    });
    if (readOnlyHandled) return;

    if (sess.pendingLibraryQuestion && turnRoute.action === LORA_MACHINE_ACTIONS.HANDLE_LAUNCH) {
      sess.pendingLibraryQuestion = null;
    }

    if (turnRoute.action === LORA_MACHINE_ACTIONS.HANDLE_LAUNCH) {
    try {
      const handledContextualPlatformLaunch = await tryHandleContextualPlatformLaunch({
        req,
        res,
        sess,
        cabinetId,
        inputSource,
        now,
        msgRaw,
        platformMetadata
      });
      if (handledContextualPlatformLaunch) {
        return;
      }
    } catch (error) {
      console.warn('[LoRa] Contextual platform launch handler failed:', error.message);
    }

    try {
      const handledContextualBareTitle = await tryHandleContextualBareTitleResolution({
        req,
        res,
        sess,
        cabinetId,
        inputSource,
        now,
        msgRaw
      });
      if (handledContextualBareTitle) {
        return;
      }
    } catch (error) {
      console.warn('[LoRa] Contextual bare-title resolver failed:', error.message);
    }

    // Fast path: pattern matching for simple launch commands
    // Bypasses AI for ~70% of requests, saving ~$0.001 per launch
    // Extract game name from conversational voice input
    let gameName = null;
    let platformHint = null;
    let yearHint = null;

    const wantsRelaunch = /^(?:re\s*-?launch|launch\s+again|play\s+again|start\s+again)\s*(?:please)?\s*$/.test(msg);
    if (wantsRelaunch) {
      if (!sess.lastLaunchedGameId) {
        return res.json({
          success: true,
          response: 'Tell me the game title to launch.',
          rounds: 0,
          game_launched: false
        });
      }
      if (isVoiceInput) {
        const title = sess.lastLaunchedTitle || 'the last game';
        const relaunchCandidate = { id: sess.lastLaunchedGameId, title };
        sess.chatState = 'PENDING_SELECTION';
        sess.pendingLaunch = buildPendingLaunchEnvelope({
          requestedTitle: title,
          candidates: [relaunchCandidate],
          originalCandidates: [relaunchCandidate],
          inputSource,
          source: 'session_relaunch',
          state: LORA_CONVERSATION_STATES.AWAITING_CONFIRMATION,
          originalUserText: msgRaw,
          selectedCandidate: relaunchCandidate,
          requiresConfirmation: true,
          createdAt: Date.now()
        });
        sess.loraConversationState = sess.pendingLaunch.state;
        saveSession(req, sess);
        return res.json({
          success: true,
          response: `I heard a relaunch request for ${title}. Say yes to launch it again, or say cancel.`,
          rounds: 0,
          game_launched: false
        });
      }
      try {
        const backendUrl = req.app.locals.fastapiUrl;
        const relaunchCandidate = {
          id: sess.lastLaunchedGameId,
          title: sess.lastLaunchedTitle || 'the last game'
        };
        const launchData = await launchCandidateFromGateway(backendUrl, relaunchCandidate, {
          'Content-Type': 'application/json',
          'x-panel': 'launchbox',
          'x-device-id': cabinetId
        });
        if (launchData.success) {
          const title = sess.lastLaunchedTitle || launchData.game_title || 'that game';
          applyLaunchSuccessToSession(sess, relaunchCandidate, launchData);
          saveSession(req, sess);
          return res.json({
            success: true,
            response: appendAutoLaunchUndoOffer(`Launching ${title}!`),
            rounds: 0,
            game_launched: true
          });
        }
        console.warn('[LoRa] Relaunch failed:', launchData?.message || 'unknown launch failure');
      } catch (error) {
        console.warn('[LoRa] Relaunch failed:', error.message);
      }
    }

    // Pattern 1: Direct commands
    const directMatch = msg.match(/(?:can you |please |could you |would you )?(?:launch|play|start|run)\s+(.+?)(?:\s+please)?$/i);
    if (directMatch) {
      gameName = directMatch[1].trim();
    }

    // Pattern 2: "I want to play X"
    if (!gameName) {
      const wantMatch = msg.match(/(?:i want to|i would like to|i'd like to|let's|how about)\s+(?:play|launch|start)?\s*(.+?)(?:\s+please)?$/i);
      if (wantMatch) {
        gameName = wantMatch[1].trim();
      }
    }

    // Pattern 3: "I'm in the mood for X"
    if (!gameName) {
      const moodMatch = msg.match(/(?:i'?m|i am|we'?re|we are)\s+(?:in\s+the\s+)?mood\s+for\s+(?:some\s+)?(.+?)(?:\s+please)?$/i);
      if (moodMatch) {
        gameName = moodMatch[1].trim();
      }
    }

    // Pattern 4: Conversational "X can you help" or "how about X"
    if (!gameName) {
      const helpMatch = msg.match(/(.+?)\s+(?:can you help|please|thanks)$/i);
      if (helpMatch) {
        const candidate = helpMatch[1].replace(/^(?:i want to play|i went to play|how about)\s+/i, '').trim();
        if (candidate && !candidate.includes('show') && !candidate.includes('find')) {
          gameName = candidate;
        }
      }
    }

    // Pattern 5: "how about X" at the start
    if (!gameName) {
      const howAboutMatch = msg.match(/^(?:how about|what about)\s+(.+?)(?:\s+please)?$/i);
      if (howAboutMatch) {
        gameName = howAboutMatch[1].trim();
      }
    }

    // Pattern 6: bare title + platform follow-up after cache/process loss.
    if (!gameName) {
      const bareParsed = parseRequestedGame(msgRaw);
      const bareTitle = normalizeBrowseTitleAlias(bareParsed.title || '');
      if (
        bareParsed.platform &&
        bareTitle &&
        looksLikeFreshTitleText(msgRaw) &&
        !isGenericBrowseTitle(bareTitle)
      ) {
        gameName = msgRaw;
      }
    }

    // Clean up common filler words from game name
    if (gameName) {
      const parsed = parseRequestedGame(gameName);
      gameName = parsed.title;
      platformHint = parsed.platform;
      yearHint = parsed.year;
      gameName = gameName
        .replace(/^(?:the|a|an|some)\s+/i, '')
        .replace(/\s+(?:game|please|thanks|thank you|again)$/i, '')
        .trim();
      gameName = normalizeBrowseTitleAlias(gameName);

      if (platformHint && isGenericBrowseTitle(gameName)) {
        try {
          const platformIntent = {
            type: 'platform_browse',
            platform: platformHint,
            subject: platformHint,
            label: friendlyPlatformLabel(platformHint) || platformHint
          };
          const payload = await fetchGamesByPlatform(
            req.app.locals.fastapiUrl,
            platformHint,
            buildLaunchboxBackendHeaders(req, cabinetId)
          );
          const fallbackResponse = applyPlatformBrowseToSession(sess, platformIntent, payload, msgRaw, now);
          const response = await maybePolishDeterministicBrowseReply({
            fallbackReply: fallbackResponse,
            userMessage: msgRaw,
            kind: 'platform_browse',
            label: platformIntent.label,
            total: payload?.total,
            games: payload?.games || [],
            cabinetId
          });
          saveSession(req, sess);
          return res.json({
            success: true,
            response,
            rounds: 0,
            game_launched: false
          });
        } catch (error) {
          console.warn('[LoRa] Direct platform browse guard failed:', error.message);
          saveSession(req, sess);
          return res.json({
            success: true,
            response: `I know you mean ${friendlyPlatformLabel(platformHint) || platformHint} games, but I could not load that LaunchBox shelf right now. Try again in a moment, or tell me a specific title.`,
            rounds: 0,
            game_launched: false
          });
        }
      }

      // Skip if it looks like a complex query (not a game name)
      if (gameName && (gameName.includes('?') || gameName.includes('show me') || gameName.includes('find me') ||
        gameName.includes('what') || gameName.includes('which') || gameName.length > 60 ||
        gameName.split(' ').length > 8)) {
        gameName = null;
      }
    }

    if (gameName) {
      console.log(`[LaunchBox AI] Fast path: Direct launch for "${gameName}"`);

      if (sess.pendingLaunch && normalizeTitleForMatch(sess.pendingLaunch.requestedTitle) !== normalizeTitleForMatch(gameName)) {
        sess.pendingLaunch = null;
        sess.loraConversationState = LORA_CONVERSATION_STATES.CANCELLED;
      }

      try {
        const backendUrl = req.app.locals.fastapiUrl;

        // SUPER OPTIMIZATION: Check user's favorite games first (instant match, no search needed)
        // This gives ~5x speed boost for frequently played games
        let game = null;
        const profileId = req.headers['x-user-profile'] || req.headers['x-profile-id'];

        if (profileId) {
          try {
            // Try to load user's tendencies (top games)
            const tendenciesResp = await fetch(`${req.protocol}://${req.get('host')}/profiles/${profileId}/tendencies.json`);
            if (tendenciesResp.ok) {
              const tendencies = await tendenciesResp.json();
              const topGames = tendencies.top_3_games || tendencies.top_10_games || [];

              // Check if requested game matches any favorite (fuzzy match)
              const gameNameLower = gameName.toLowerCase();
              const favoriteMatch = topGames.find(fav =>
                fav.toLowerCase().includes(gameNameLower) ||
                gameNameLower.includes(fav.toLowerCase())
              );

              if (favoriteMatch) {
                console.log(`[LaunchBox AI] ⚡ SUPER FAST: Found "${favoriteMatch}" in ${profileId}'s favorites!`);
                // Use the exact favorite name for better match
                gameName = favoriteMatch;
              }
            }
          } catch (err) {
            // Silently fail - just means we don't have tendencies, use normal path
          }
        }

        const resolveHeaders = {
          'Content-Type': 'application/json',
          'x-panel': 'launchbox',
          'x-device-id': cabinetId,
          'x-user-profile': req.headers['x-user-profile'] || '',
          'x-user-name': req.headers['x-user-name'] || '',
          'x-session-owner': req.headers['x-session-owner'] || ''
        };
        let resolveData = {};
        let resolveCandidatePool = [];
        let resolvedOutcome = null;
        let platformScopedResolvePool = [];

        if (platformHint) {
          const platformResolvedOutcome = await resolveTitleOnPlatform(backendUrl, resolveHeaders, gameName, platformHint, 25);
          resolveCandidatePool = Array.isArray(platformResolvedOutcome?.candidates)
            ? platformResolvedOutcome.candidates
            : [];
          if (platformResolvedOutcome?.candidate) {
            resolvedOutcome = platformResolvedOutcome;
          } else if (resolveCandidatePool.length > 0) {
            // WHY(LORA-PS2): a platform-scoped multi-match is useful evidence,
            // not a miss; generic fallback would reintroduce NES/RetroArch.
            platformScopedResolvePool = filterCandidatesByPlatform(resolveCandidatePool, platformHint);
            if (platformScopedResolvePool.length > 0) {
              resolveCandidatePool = platformScopedResolvePool;
            }
          }
        }

        if (!resolvedOutcome && resolveCandidatePool.length <= 0) {
          // Step 1: Resolve game name to ID
          const resolveResp = await fetchWithRetry(`${backendUrl}/api/launchbox/resolve`, {
            method: 'POST',
            headers: resolveHeaders,
            body: JSON.stringify({
              title: gameName,
              platform: platformHint || undefined,
              year: Number.isFinite(yearHint) ? yearHint : undefined,
              limit: 25
            })
          });

          resolveData = await resolveResp.json().catch(() => ({}));
          resolveCandidatePool = getResolveCandidatePool(resolveData);
          resolvedOutcome = getPrimaryResolvedCandidate(resolveData);
        }

        if (platformHint && !resolvedOutcome && resolveCandidatePool.length > 0) {
          platformScopedResolvePool = filterCandidatesByPlatform(resolveCandidatePool, platformHint);
          if (platformScopedResolvePool.length === 1) {
            // WHY(LORA-FZERO-GAMECUBE): an explicit platform must win before mixed SNES/GameCube fuzzy choices are shown.
            resolvedOutcome = {
              candidate: platformScopedResolvePool[0],
              candidates: resolveCandidatePool,
              source: 'backend_resolve_platform_pool_single',
              confidence: Number(platformScopedResolvePool[0].confidence || 0),
              cameFromSingleCandidate: true
            };
          } else if (platformScopedResolvePool.length > 1) {
            resolveCandidatePool = platformScopedResolvePool;
          }
        }

        if (platformHint && !resolvedOutcome && platformScopedResolvePool.length <= 0) {
          const crossPlatformOutcome = await resolveTitleAcrossPlatforms(backendUrl, resolveHeaders, gameName, 25);
          if (crossPlatformOutcome?.candidate) {
            const crossPlatformCandidate = crossPlatformOutcome.candidate;
            resolveCandidatePool = Array.isArray(crossPlatformOutcome.candidates)
              ? crossPlatformOutcome.candidates
              : [crossPlatformCandidate];

            if (candidateMatchesPlatform(crossPlatformCandidate, platformHint)) {
              resolvedOutcome = crossPlatformOutcome;
            } else {
              sess.chatState = SessionState.PENDING_SELECTION;
              sess.pendingLibraryBrowse = null;
              sess.pendingLaunch = buildPendingLaunchEnvelope({
                requestedTitle: gameName,
                candidates: [crossPlatformCandidate],
                originalCandidates: resolveCandidatePool,
                inputSource,
                source: 'backend_resolve_wrong_platform_fallback',
                state: LORA_CONVERSATION_STATES.AWAITING_CONFIRMATION,
                originalUserText: msgRaw,
                platformHint: crossPlatformCandidate.platform || null,
                selectedCandidate: crossPlatformCandidate,
                requiresConfirmation: true,
                createdAt: Date.now()
              });
              sess.loraConversationState = sess.pendingLaunch.state;
              sess.lastCandidates = [crossPlatformCandidate];
              sess.lastTitle = crossPlatformCandidate.title || gameName;
              sess.lastPlatform = crossPlatformCandidate.platform || null;
              saveSession(req, sess);
              return res.json({
                success: true,
                response: buildPlatformMismatchConfirmationResponse(
                  gameName,
                  crossPlatformCandidate,
                  platformHint
                ),
                rounds: 0,
                game_launched: false
              });
            }
          }
        }

        if (resolvedOutcome) {
          const resolved = resolvedOutcome.candidate;
          const shouldAutoLaunch = shouldAutoLaunchResolvedCandidate({
            candidate: resolved,
            requestedTitle: gameName,
            source: resolvedOutcome.source,
            confidence: resolvedOutcome.confidence,
            platformHint,
            yearHint,
            isVoiceInput,
            cameFromSingleCandidate: resolvedOutcome.cameFromSingleCandidate
          });

          if (shouldAutoLaunch) {
            const launchData = await launchCandidateFromGateway(backendUrl, resolved, {
              ...resolveHeaders
            });
            if (launchData.success) {
              if (isLaunchUnconfirmed(launchData)) {
                sess.chatState = 'IDLE';
                sess.pendingLaunch = null;
                sess.pendingLibraryBrowse = null;
                sess.loraConversationState = LORA_CONVERSATION_STATES.IDLE;
                setActiveGameSubject(sess, resolved.title || launchData.game_title || sess.lastTitle, resolved.platform || platformHint || null);
                saveSession(req, sess);
                return res.json({
                  success: true,
                  response: buildLaunchIssuedButUnconfirmedReply(resolved, launchData),
                  rounds: 0,
                  game_launched: false,
                  launch_unconfirmed: true
                });
              }
              applyLaunchSuccessToSession(sess, resolved, launchData, { candidates: resolveCandidatePool });
              saveSession(req, sess);
              return res.json({
                success: true,
                response: appendAutoLaunchUndoOffer(`Launching ${resolved.title}!`),
                rounds: 0,
                game_launched: true
              });
            }
            console.warn(`[LoRa] Auto-launch failed for ${resolved.title || resolved.id}:`, launchData?.message || 'unknown launch failure');
          }

          // Resolved but not launch-safe: ask for confirmation instead of guessing.
          sess.chatState = 'PENDING_SELECTION';
          sess.pendingLaunch = buildPendingLaunchEnvelope({
            requestedTitle: gameName,
            candidates: [resolved],
            originalCandidates: [resolved],
            inputSource,
            source: resolvedOutcome.source || 'backend_resolve',
            state: LORA_CONVERSATION_STATES.AWAITING_CONFIRMATION,
            originalUserText: msgRaw,
            platformHint: platformHint || resolved.platform || null,
            selectedCandidate: resolved,
            requiresConfirmation: isVoiceInput || !shouldAutoLaunch,
            createdAt: Date.now()
          });
          sess.loraConversationState = sess.pendingLaunch.state;
          saveSession(req, sess);
          return res.json({
            success: true,
            response: isVoiceInput
              ? buildSingleLaunchConfirmationResponse(gameName, resolved)
              : `I found "${resolved.title}" for "${gameName}". Say yes to launch it, or tell me a platform or year if that is not the one.`,
            rounds: 0,
            game_launched: false
          });
        }

        if (resolveCandidatePool.length > 0) {
          sess.chatState = 'PENDING_SELECTION';
          const shown = resolveCandidatePool.slice(0, 5);
          sess.pendingLaunch = buildPendingLaunchEnvelope({
            requestedTitle: gameName,
            candidates: shown,
            originalCandidates: resolveCandidatePool,
            inputSource,
            source: Array.isArray(resolveData) ? 'backend_resolve_array' : 'backend_resolve_candidates',
            originalUserText: msgRaw,
            platformHint,
            createdAt: Date.now()
          });
          sess.loraConversationState = sess.pendingLaunch.state;
          saveSession(req, sess);
          return res.json({
            success: true,
            response: buildSelectionReply(resolveCandidatePool, gameName),
            rounds: 0,
            game_launched: false
          });
        }

        if (resolveData && resolveData.status === 'multiple_matches' && Array.isArray(resolveData.suggestions)) {
          sess.chatState = 'PENDING_SELECTION';
          const pool = flattenResolveSuggestions(resolveData.suggestions);
          if (pool.length <= 0) {
            saveSession(req, sess);
            return res.json({
              success: true,
              response: `I found a few possible matches for "${gameName}", but none of them had launchable backend IDs. Try the exact title, platform, or year.`,
              rounds: 0,
              game_launched: false
            });
          }
          const shown = pool.slice(0, 5);
          sess.pendingLaunch = buildPendingLaunchEnvelope({
            requestedTitle: gameName,
            candidates: shown,
            originalCandidates: pool,
            inputSource,
            source: 'backend_resolve_multiple',
            originalUserText: msgRaw,
            platformHint,
            createdAt: Date.now()
          });
          sess.loraConversationState = sess.pendingLaunch.state;
          saveSession(req, sess);
          return res.json({
            success: true,
            response: buildSelectionReply(pool, gameName),
            rounds: 0,
            game_launched: false
          });
        }

        // Handle platform disambiguation - game not on requested platform but exists on others
        if (resolveData && resolveData.status === 'platform_disambiguation') {
          sess.chatState = 'PENDING_SELECTION';

          // Flatten suggestions into a pending selection pool, dedupe, and cap display length.
          const dedupe = new Set();
          const allOptions = [];
          for (const group of resolveData.suggestions || []) {
            for (const game of group.games || []) {
              const option = {
                ...game,
                platform: group.platform
              };
              const key = `${normalizeTitleForMatch(option.title || '')}::${(option.platform || '').toLowerCase()}::${option.year || ''}`;
              if (dedupe.has(key)) continue;
              dedupe.add(key);
              allOptions.push(option);
            }
          }

          const shownOptions = allOptions.slice(0, 8);
          sess.pendingLaunch = buildPendingLaunchEnvelope({
            requestedTitle: gameName,
            candidates: shownOptions,
            originalCandidates: allOptions,
            inputSource,
            source: 'backend_platform_disambiguation',
            state: LORA_CONVERSATION_STATES.ASKING_PLATFORM,
            originalUserText: msgRaw,
            platformHint: resolveData.requested_platform || platformHint || null,
            createdAt: Date.now()
          });
          sess.loraConversationState = sess.pendingLaunch.state;

          if (shownOptions.length === 0) {
            saveSession(req, sess);
            return res.json({
              success: true,
              response: `I could not find a confident match for "${gameName}" on ${resolveData.requested_platform}. Try adding platform or year.`,
              rounds: 0,
              game_launched: false
            });
          }

          const platformList = formatChoiceSeries(
            (resolveData.available_on || [])
              .map(platform => friendlyPlatformLabel(platform))
              .filter(Boolean)
          ) || 'another platform';
          const requestedPlatform = friendlyPlatformLabel(resolveData.requested_platform) || resolveData.requested_platform || 'that platform';

          saveSession(req, sess);
          return res.json({
            success: true,
            response: `I could not find "${gameName}" on ${requestedPlatform}, but I did find close matches on ${platformList}. Which platform did you want?`,
            rounds: 0,
            game_launched: false
          });
        }

        if (resolveData && resolveData.status === 'not_found') {
          sess.chatState = 'IDLE';
          sess.pendingLaunch = null;
          sess.loraConversationState = LORA_CONVERSATION_STATES.IDLE;
          return res.json({
            success: true,
            response: `I couldn't find "${gameName}". Try the exact title, or include a platform/year.`,
            rounds: 0,
            game_launched: false
          });
        }

        sess.chatState = 'IDLE';
        sess.pendingLaunch = null;
        sess.loraConversationState = LORA_CONVERSATION_STATES.IDLE;
        return res.json({
          success: true,
          response: `I couldn't safely resolve "${gameName}". Please include the platform or year, or try a more exact title.`,
          rounds: 0,
          game_launched: false
        });
      } catch (error) {
        sess.chatState = 'IDLE';
        sess.pendingLaunch = null;
        sess.loraConversationState = LORA_CONVERSATION_STATES.IDLE;
        return res.json({
          success: true,
          response: `I couldn't safely resolve "${gameName}" right now. Please try again with a platform or year.`,
          rounds: 0,
          game_launched: false
        });
      }
    }
    }

    // Extract profile from headers (sent by frontend)
    const userProfile = req.headers['x-user-profile'] || null;
    // Sanitize username: strip any parenthetical suffix like "(Vicky)" for clean AI greeting
    const rawUserName = req.headers['x-user-name'] || null;
    const userName = rawUserName ? rawUserName.replace(/\s*\([^)]*\)\s*$/, '').trim() : null;

    // Sticky context: rewrite follow-ups for shader workflow and a few common patterns
    let userMessage = normalize(normalizedIncomingMessage);
    const lower = userMessage.toLowerCase();
    const isAffirm = /^(yes|yeah|yep|sure|please do|go ahead|do it)\b/i.test(userMessage);
    const wantsLaunchNow = /(now\s+launch|launch\s+it|start\s+it)\b/i.test(lower);
    const platformMatch = userMessage.match(/the one from (the )?(.+)/i);
    const lastAssistantText = getLastAssistantText(sess);

    // If a shader preview is pending, treat "yes" as apply+launch for that exact game/emulator
    if (isAffirm && sess.pendingShader && sess.pendingShader.game_id) {
      const p = sess.pendingShader;
      userMessage = `Apply shader ${p.shader_name} using ${p.emulator} to game ${p.game_id} then launch`;
    } else if (
      isAffirm &&
      !sess.pendingShader &&
      !wantsLaunchNow &&
      Array.isArray(sess.lastCandidates) &&
      sess.lastCandidates.length === 1 &&
      sess.lastCandidates[0]?.id &&
      looksLikeLaunchConfirmationPrompt(lastAssistantText)
    ) {
      userMessage = `Launch game id ${sess.lastCandidates[0].id}`;
    } else if (wantsLaunchNow && sess.readyToLaunchGameId) {
      // If user said "now launch it" after an apply, use the exact game id we just applied to
      userMessage = `Launch game id ${sess.readyToLaunchGameId}`;
    } else if (platformMatch && sess.lastTitle) {
      const plat = platformMatch[2].trim();
      userMessage = `Launch ${sess.lastTitle} on ${plat}`;
    }

    // Enrich context with session state so the system prompt reflects
    // what's actually happening on this cabinet right now.
    if (sess.lastLaunchedTitle) {
      context.lastLaunchedTitle = sess.lastLaunchedTitle;
      context.lastLaunchedAt = sess.lastLaunchedAt;
    }
    if (sess.lastTitle) {
      context.lastSearchedTitle = sess.lastTitle;
      context.lastSearchedPlatform = sess.lastPlatform || null;
    }

    context = await hydrateHandoffContext(context, req.app.locals.fastapiUrl, {
      'Content-Type': 'application/json',
      'x-panel': 'launchbox',
      'x-device-id': cabinetId,
      'x-user-profile': req.headers['x-user-profile'] || '',
      'x-user-name': req.headers['x-user-name'] || '',
      'x-session-owner': req.headers['x-session-owner'] || ''
    });

    // Build system prompt with context and profile
    const systemPrompt = buildSystemPrompt(context, userName);

    console.log('[LaunchBox AI] User message:', normalizedIncomingMessage);

    // Seed conversation with prior history for this device
    const ignoreHistoryForTurn = looksLikeFreshLibraryQuery(userMessage);
    if (ignoreHistoryForTurn) {
      sess.chatState = SessionState.IDLE;
      sess.pendingLaunch = null;
      sess.pendingLibraryQuestion = null;
      sess.pendingLibraryBrowse = null;
      sess.loraConversationState = LORA_CONVERSATION_STATES.IDLE;
      sess.lastCandidates = [];
      sess.lastTitle = null;
      sess.lastPlatform = null;
      sess.activeGameSubject = null;
    }
    const sessHistory = ignoreHistoryForTurn ? [] : (Array.isArray(sess.history) ? [...sess.history] : []);
    const seedMessages = [
      ...sessHistory,
      { role: 'user', content: [{ type: 'text', text: userMessage }] }
    ];

    // Debug: log seed history
    try {
      console.log('[LoRa Debug] Seed history length:', seedMessages.length);
      console.log('[LoRa Debug] Seed last 3:', seedMessages.slice(-3).map(m => ({ role: m.role, types: (Array.isArray(m.content) ? m.content.map(c => c.type) : typeof m.content) })));
    } catch (error) {
      console.debug('[LoRa Debug] Seed history logging failed:', error.message);
    }

    const toolSelection = selectLaunchboxToolsForMessage(userMessage, {
      allowLaunchTool: !isVoiceInput && turnRoute.action === LORA_MACHINE_ACTIONS.HANDLE_LAUNCH,
      launchIntent: turnVerdict.intent === LORA_INTENTS.LAUNCH
    });

    // Resolve LoRa provider/model from Supabase panel_config.
    let resolvedConfig;
    try {
      resolvedConfig = await resolvePanelConfig('lora', cabinetId);
    } catch (resolveErr) {
      console.warn('[LaunchBox AI] panel_config resolution failed, using configured fallback:', resolveErr.message);
      const fallbackModel = getGeminiModelFallback('lora');
      resolvedConfig = {
        provider: 'gemini',
        model: fallbackModel.model,
        enabled: true,
        source: fallbackModel.source === 'hardcoded' ? 'hardcoded-fallback' : 'env-fallback'
      };
    }

    if (resolvedConfig && resolvedConfig.enabled === false) {
      saveSession(req, sess);
      return res.json({
        success: true,
        response: 'LoRa is temporarily offline for maintenance. Please try again shortly.',
        rounds: 0,
        game_launched: false
      });
    }

    // Execute tool calling loop with seeded history
    const result = await executeToolCallingLoop(systemPrompt, seedMessages, {
      backendUrl: req.app.locals.fastapiUrl,
      headers: {
        'x-device-id': cabinetId,
        'x-panel': 'launchbox',
        'x-turn-mode': turnMode,
        'x-input-source': inputSource,
        'x-user-profile': req.headers['x-user-profile'] || '',
        'x-user-name': req.headers['x-user-name'] || '',
        'x-session-owner': req.headers['x-session-owner'] || ''
      },
      tools: toolSelection.tools,
      callAI: (systemPromptForCall, messagesForCall) => callClaudeAPI(
        systemPromptForCall,
        messagesForCall,
        {
          panel: 'lora',
          cabinetId,
          tools: toolSelection.toolDefinitions,
          _resolvedConfig: resolvedConfig
        }
      )
    });

    // Update sticky session based on tool calls
    try {
      if (Array.isArray(result.toolCallsMade)) {
        for (const tc of result.toolCallsMade) {
            if (tc && tc.name && tc.result) {
              if (tc.name === 'search_games' || tc.name === 'filter_games') {
                const games = tc.result.games || [];
                if (Array.isArray(games) && games.length > 0) {
                  sess.lastCandidates = games;
                  const requestedTitle =
                    tc.name === 'search_games'
                      ? (tc.input?.query || tc.input?.title || '').toString().trim()
                      : '';
                  sess.lastTitle = requestedTitle || games[0].title || sess.lastTitle;
                  sess.lastPlatform = games[0].platform || sess.lastPlatform;
                  if (!isExplicitLaunchRequest(userMessage) && games.length > 1) {
                    const browseSubject = extractLibraryBrowseSubject(userMessage) || requestedTitle;
                    if (browseSubject) {
                      const browseGames = filterBrowseGamesForSubject(browseSubject, games);
                      const browsePlatform = tc.input?.platform || extractPlatformHintFromText(userMessage) || null;
                      sess.pendingLibraryBrowse = buildPendingBrowseEnvelope({
                        subject: browseSubject,
                        candidates: browseGames.slice(0, 10),
                        originalCandidates: browseGames,
                        source: `tool:${tc.name}`,
                        originalUserText: userMessage,
                        platformHint: browsePlatform,
                        createdAt: Date.now()
                      });
                      sess.loraConversationState = sess.pendingLibraryBrowse.state;
                    }
                  }
                }
              }
            if (tc.name === 'get_random_game' && tc.result.game) {
              const g = tc.result.game;
              sess.lastCandidates = [g];
              sess.lastTitle = g.title || sess.lastTitle;
              sess.lastPlatform = g.platform || sess.lastPlatform;
            }
            if (tc.name === 'launch_game' && tc.result.success) {
              sess.pendingShader = null;
              sess.readyToLaunchGameId = null;
              if (tc.result.game_id) {
                applyLaunchSuccessToSession(
                  sess,
                  { id: tc.result.game_id, title: tc.result.game_title || sess.lastLaunchedTitle },
                  tc.result
                );
              }
            }
            // Track shader workflow state explicitly
            if (tc.name === 'manage_shader') {
              try {
                const input = tc.input || {};
                const result = tc.result || {};
                if ((result.status === 'preview_ready' || result.status === 'preview') && input.game_id) {
                  sess.pendingShader = {
                    game_id: input.game_id,
                    emulator: input.emulator,
                    shader_name: input.shader_name
                  };
                }
                if ((result.status === 'applied' || result.success === true) && input.game_id) {
                  sess.readyToLaunchGameId = input.game_id;
                  // Once applied, preview is no longer pending
                  sess.pendingShader = null;
                }
                if (result.status === 'removed' && input.game_id) {
                  // Clear pending if user removed instead
                  if (sess.readyToLaunchGameId === input.game_id) sess.readyToLaunchGameId = null;
                  if (sess.pendingShader?.game_id === input.game_id) sess.pendingShader = null;
                }
              } catch (error) {
                console.warn('[LoRa] Shader workflow state tracking failed:', error.message);
              }
            }
          }
        }
      }
    } catch (error) {
      console.warn('[LoRa] Tool-call session tracking failed:', error.message);
    }

    // Persist trimmed history back to session (ONLY text exchanges, no tool blocks)
    try {
      const MAX_MESSAGES = 10; // smaller window to prevent echo buildup
      const rawHist = Array.isArray(result?.messages) ? result.messages : seedMessages;

      // Filter out tool_use and tool_result blocks to prevent echo
      const cleanHist = rawHist.filter(msg => {
        if (!Array.isArray(msg.content)) return true; // keep simple text
        // Check if this is a tool_result message (user role with tool_result content)
        const hasToolResult = msg.content.some(b => b.type === 'tool_result');
        if (hasToolResult) return false; // drop tool results
        // Check if assistant message has ONLY tool_use (no text)
        if (msg.role === 'assistant') {
          const hasText = msg.content.some(b => b.type === 'text' && b.text?.trim());
          const hasToolUse = msg.content.some(b => b.type === 'tool_use');
          if (hasToolUse && !hasText) return false; // drop tool-only assistant msgs
        }
        return true;
      }).map(msg => {
        // Strip tool_use blocks from assistant messages that also have text
        if (msg.role === 'assistant' && Array.isArray(msg.content)) {
          const textOnly = msg.content.filter(b => b.type === 'text');
          if (textOnly.length > 0) {
            return { role: msg.role, content: textOnly };
          }
        }
        return msg;
      });

      // Keep only last N messages
      while (cleanHist.length > MAX_MESSAGES) cleanHist.shift();
      sess.history = cleanHist;
      console.log('[LoRa Debug] Persisted clean history length:', sess.history.length);
    } catch (error) {
      console.warn('[LoRa] Session history persistence shaping failed:', error.message);
    }

    let finalText = result.finalText;
    if (
      !result.gameLaunched
      && !sess.pendingLaunch
      && shouldPromoteSelectionFromReply(result.finalText, sess.lastCandidates)
      && primePendingSelection(sess, sess.lastCandidates, Date.now(), sess.lastTitle, inputSource)
    ) {
      finalText = buildSelectionReply(
        sess.pendingLaunch.originalCandidates,
        sess.pendingLaunch.requestedTitle
      );
    }

    if (
      !result.gameLaunched &&
      Array.isArray(sess.lastCandidates) &&
      sess.lastCandidates.length === 1 &&
      sess.lastCandidates[0]?.id &&
      looksLikeLaunchConfirmationPrompt(finalText)
    ) {
      sess.readyToLaunchGameId = sess.lastCandidates[0].id;
    } else if (!looksLikeLaunchConfirmationPrompt(finalText)) {
      sess.readyToLaunchGameId = null;
    }

    if (!finalText || finalText === 'I processed your request.') {
      const synthesizedReply = buildToolResultFallback(result.toolCallsMade, userMessage);
      if (synthesizedReply) {
        finalText = synthesizedReply;
      }
    }

    const launchPromptCandidate = !result.gameLaunched && !sess.pendingLaunch
      ? findLaunchConfirmationCandidateFromReply(finalText, sess.lastCandidates)
      : null;
    if (launchPromptCandidate?.id) {
      // WHY(LORA-PRONOUN-CONFIRM): once LoRa asks "launch that one?", the next
      // "yes, launch it" must bind to the exact backend candidate she named.
      sess.chatState = SessionState.PENDING_SELECTION;
      sess.pendingLaunch = buildPendingLaunchEnvelope({
        requestedTitle: launchPromptCandidate.title || sess.lastTitle || 'that game',
        candidates: [launchPromptCandidate],
        originalCandidates: Array.isArray(sess.lastCandidates) ? sess.lastCandidates : [launchPromptCandidate],
        inputSource,
        source: 'assistant_launch_confirmation_prompt',
        state: LORA_CONVERSATION_STATES.AWAITING_CONFIRMATION,
        originalUserText: userMessage,
        platformHint: launchPromptCandidate.platform || sess.lastPlatform || null,
        selectedCandidate: launchPromptCandidate,
        requiresConfirmation: true,
        createdAt: Date.now()
      });
      sess.loraConversationState = sess.pendingLaunch.state;
      sess.lastCandidates = [launchPromptCandidate];
      sess.lastTitle = launchPromptCandidate.title || sess.lastTitle;
      sess.lastPlatform = launchPromptCandidate.platform || sess.lastPlatform;
      sess.readyToLaunchGameId = launchPromptCandidate.id;
    }

    saveSession(req, sess);

    // Send AI telemetry to Supabase (fire-and-forget for performance)
    const telemetryCabinetId = cabinetId;
    if (telemetryCabinetId) {
      const toolNames = (result.toolCallsMade || []).map(t => t.name);
      const telemetryModel = typeof result.model === 'string' && result.model.trim() && result.model !== 'unknown'
        ? result.model.trim()
        : 'unknown';
      if (telemetryModel === 'unknown') {
        console.warn('[LoRa] Tool-loop result missing response model; telemetry will report model=unknown');
      }
      sendTelemetry(
        telemetryCabinetId,
        'INFO',
        'AI_CALL',
        `LoRa: ${result.rounds} round(s), ${toolNames.length} tool(s)`,
        {
          panel: 'launchbox',
          provider: result.provider || 'gemini',
          model: telemetryModel,
          rounds: result.rounds,
          tool_calls: toolNames,
          game_launched: result.gameLaunched || false,
          latency_ms: result.latencyMs || null,
          input_tokens: result.usage?.prompt_tokens || null,
          output_tokens: result.usage?.completion_tokens || null
        },
        'launchbox'
      ).catch(err => console.warn('[LoRa] Telemetry send failed:', err.message));
    }

    res.json({
      success: true,
      response: finalText,
      tool_calls_made: result.toolCallsMade,
      rounds: result.rounds,
      game_launched: result.gameLaunched
    });

  } catch (error) {
    console.error('[LaunchBox AI] Error:', error);

    res.status(500).json({
      success: false,
      error: buildSafeUserFailure('that chat request')
    });
  }
}

// Primary LoRa chat route
router.post('/chat', handleLoRaChat);

// Compatibility alias some builds expect: /api/launchbox/ai/chat
router.post('/ai/chat', handleLoRaChat);

// NOTE: buildSystemPrompt is now imported from '../gems/aa-lora/system_prompt.js'

// NOTE: executeToolCallingLoop is now imported from '../gems/aa-lora/index.js'
//       which delegates to tool_loop.js with shader_handler.js for manage_shader


/**
 * Call AI API with messages - provider/model resolved from Supabase panel_config.
 * Falls back to legacy .env behavior when panel_config is unavailable.
 * Set LAUNCHBOX_FORCE_CLAUDE=true to override panel_config and use Claude.
 */
async function callClaudeAPI(systemPrompt, messages, options = {}) {
  const supabaseConfigured = hasSupabaseProxyAuthConfig();
  const forceClaude = ['1', 'true', 'yes', 'on'].includes(String(process.env.LAUNCHBOX_FORCE_CLAUDE || '').trim().toLowerCase());
  const directKey = process.env.ANTHROPIC_API_KEY || process.env.CLAUDE_API_KEY;
  const hasDirectKey = directKey && directKey !== 'placeholder-boot-only';
  const tools = options.tools || launchboxToolDefinitions;

  const resolved = options._resolvedConfig || null;
  const resolvedProvider = forceClaude ? 'anthropic' : (resolved?.provider || 'gemini');
  const resolvedModel = resolved?.model || null;
  const configSource = resolved?.source || 'legacy';

  if (resolvedProvider === 'gemini' && supabaseConfigured) {
    const geminiModel = resolvedModel || getEnvGeminiModel('lora');
    console.log(`[LaunchBox AI] provider=gemini model=${geminiModel} (source=${configSource})`);
    try {
      return await callGeminiAPI(systemPrompt, messages, { ...options, model: geminiModel });
    } catch (geminiError) {
      console.warn('[LaunchBox AI] Gemini failed:', geminiError.message);
      if (resolved?.fallback_provider === 'anthropic' && hasDirectKey) {
        const fbModel = resolved.fallback_model || getEnvAnthropicModel();
        if (fbModel) {
          console.log(`[LaunchBox AI] Trying fallback provider=anthropic model=${fbModel}`);
          try {
            return await _callAnthropicDirect(systemPrompt, messages, tools, directKey, fbModel);
          } catch (fbErr) {
            console.warn('[LaunchBox AI] Anthropic fallback also failed:', fbErr.message);
          }
        } else {
          console.warn('[LaunchBox AI] Anthropic fallback configured but no fallback model or ANTHROPIC_MODEL is set');
        }
      }
      if (resolved?.fallback_provider === 'gemini' && resolved?.fallback_model) {
        const gemFallbackModel = resolved.fallback_model;
        console.log(`[LaunchBox AI] Trying Gemini fallback model=${gemFallbackModel}`);
        try {
          return await callGeminiAPI(systemPrompt, messages, { ...options, model: gemFallbackModel });
        } catch (gemFallbackErr) {
          console.warn('[LaunchBox AI] Gemini fallback also failed:', gemFallbackErr.message);
        }
      }
    }
  }

  if (resolvedProvider === 'anthropic') {
    const anthropicModel = resolvedModel || getEnvAnthropicModel();
    if (!anthropicModel) {
      throw new Error('LaunchBox AI: Anthropic provider selected but no model is configured');
    }
    console.log(`[LaunchBox AI] provider=anthropic model=${anthropicModel} (source=${configSource})`);
    if (hasDirectKey) {
      try {
        return await _callAnthropicDirect(systemPrompt, messages, tools, directKey, anthropicModel);
      } catch (directErr) {
        console.warn('[LaunchBox AI] Anthropic direct failed:', directErr.message);
      }
    }
    if (supabaseConfigured) {
      try {
        return await _callAnthropicProxy(systemPrompt, messages, tools, anthropicModel);
      } catch (proxyErr) {
        console.warn('[LaunchBox AI] Anthropic proxy failed:', proxyErr.message);
      }
    }
    if (supabaseConfigured) {
      const fbModel = resolved?.fallback_model || getEnvGeminiModel('lora');
      console.warn(`[LaunchBox AI] Anthropic unavailable, last-resort Gemini fallback model=${fbModel}`);
      try {
        return await callGeminiAPI(systemPrompt, messages, { ...options, model: fbModel });
      } catch (geminiFb) {
        console.warn('[LaunchBox AI] Gemini last-resort also failed:', geminiFb.message);
      }
    }
    throw new Error('LaunchBox AI: Anthropic provider selected but no working path available');
  }

  if (resolved && !['gemini', 'anthropic'].includes(resolvedProvider)) {
    console.warn(`[LaunchBox AI] Unsupported provider="${resolvedProvider}" in panel_config, falling back to Gemini`);
    if (supabaseConfigured) {
      return await callGeminiAPI(systemPrompt, messages, options);
    }
  }

  const modelToUse = getEnvAnthropicModel();
  console.log('[LaunchBox AI] Legacy fallback - Using model:', modelToUse);
  if (hasDirectKey && modelToUse) {
    return await _callAnthropicDirect(systemPrompt, messages, tools, directKey, modelToUse);
  }
  if (supabaseConfigured) {
    console.log('[LaunchBox AI] Legacy fallback: routing through Gemini proxy');
    return await callGeminiAPI(systemPrompt, messages, options);
  }
  throw new Error('LaunchBox AI not configured: set ANTHROPIC_API_KEY or SUPABASE_URL + SUPABASE_SERVICE_ROLE_KEY');
}

/**
 * Call Anthropic API directly with API key.
 * @private
 */
async function _callAnthropicDirect(systemPrompt, messages, tools, apiKey, model) {
  const response = await fetchWithRetry(ANTHROPIC_API, {
    method: 'POST',
    headers: {
      'content-type': 'application/json',
      'x-api-key': apiKey,
      'anthropic-version': '2023-06-01',
    },
    body: JSON.stringify({
      model,
      max_tokens: 512,
      system: systemPrompt,
      tools,
      messages
    })
  });
  if (!response.ok) {
    const errorText = await response.text();
    throw new Error(`Anthropic API error ${response.status}: ${errorText}`);
  }
  const data = await response.json();
  return { ...data, provider: 'anthropic', model };
}

/**
 * Call Anthropic API via Supabase anthropic-proxy Edge Function.
 * @private
 */
async function _callAnthropicProxy(systemPrompt, messages, tools, model) {
  const proxyUrl = `${process.env.SUPABASE_URL}/functions/v1/anthropic-proxy`;
  const response = await fetchWithRetry(proxyUrl, {
    method: 'POST',
    headers: {
      ...buildSupabaseProxyHeaders({
        'content-type': 'application/json'
      }),
    },
    body: JSON.stringify({
      model,
      max_tokens: 512,
      system: systemPrompt,
      tools,
      messages
    })
  });
  if (!response.ok) {
    const errorText = await response.text();
    throw new Error(`Anthropic proxy error ${response.status}: ${errorText}`);
  }
  const data = await response.json();
  return { ...data, provider: 'anthropic', model };
}

/**
 * Call Gemini API via Supabase gemini-proxy Edge Function.
 * Model resolved from panel_config (via options.model), then GEMINI_MODEL, then the hardcoded fallback.
 */
async function callGeminiAPI(systemPrompt, messages, options = {}) {
  const geminiModel = options.model || getEnvGeminiModel(options.panel || 'lora');

  if (!hasSupabaseProxyAuthConfig()) {
    throw new Error('Gemini requires SUPABASE_URL + Supabase proxy auth credentials');
  }

  console.log('[LaunchBox AI] Gemini model:', geminiModel);

  const proxyUrl = `${process.env.SUPABASE_URL}/functions/v1/gemini-proxy`;
  const response = await fetchWithRetry(proxyUrl, {
    method: 'POST',
    headers: {
      ...buildSupabaseProxyHeaders({
        'content-type': 'application/json'
      })
    },
    body: JSON.stringify(buildGeminiProxyPayload(systemPrompt, messages, {
      model: geminiModel,
      maxTokens: 1024,
      tools: options.tools || launchboxToolDefinitions,
      panel: options.panel || 'lora',
      cabinetId: options.cabinetId || DEFAULT_CABINET_ID
    }))
  });

  if (!response.ok) {
    const errorText = await response.text();
    throw new Error(`Gemini proxy error ${response.status}: ${errorText}`);
  }

  const data = await response.json();
  const returnedModel = typeof data?.model === 'string' && data.model.trim() ? data.model.trim() : '';
  if (!returnedModel) {
    console.warn(`[LaunchBox AI] Gemini response missing model for panel=${options.panel || 'lora'}; reporting model=unknown`);
  }
  return { ...data, provider: 'gemini', model: returnedModel || 'unknown' };
}
export default router;
