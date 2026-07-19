/**
 * Fast-Path Module - Regex patterns for bypass AI on simple launch commands
 * Part of: aa-lora gem (Gem-Agent Refactor)
 * 
 * Extracted from launchboxAI.js lines 440-700
 * 
 * This module bypasses AI for ~70% of requests, saving ~$0.001 per launch.
 * Uses dependency injection - does not access req directly.
 * 
 * REDLINES: 
 * - API contract maintained via createResponse() in index.js
 * - Does NOT touch ledwiz_driver.py or MAME JOYCODE logic
 */

import { parseRequestedGame, normalizeGameTitleAliases } from './parsers.js';
import { fetchWithRetry } from '../../lib/http.js';

/**
 * Context object for fast-path operations (dependency injection)
 * @typedef {Object} FastPathContext
 * @property {string} backendUrl - FastAPI backend URL
 * @property {string} deviceId - Device identifier from x-device-id header
 * @property {Object} identityHeaders - Headers for user identity (x-user-profile, x-user-name, x-session-owner)
 * @property {string} [profileId] - Optional user profile ID for favorites lookup
 */

/**
 * Fast-path regex patterns for extracting game name from conversational input
 * Bypasses AI for simple launch commands
 */
export const FAST_PATH_PATTERNS = {
    // Pattern 1: Direct commands ("launch X", "play X", "start X")
    direct: /(?:can you |please |could you |would you )?(?:launch|play|start|run|open|load|boot)\s+(.+?)(?:\s+please)?$/i,

    // Pattern 2: "I want to play X"
    wantToPlay: /(?:i want to|i'd like to|let's|how about)\s+(?:play|launch|start)?\s*(.+?)(?:\s+please)?$/i,

    // Pattern 3: Conversational "X can you help" or "how about X"
    helpRequest: /(.+?)\s+(?:can you help|please|thanks)$/i,

    // Pattern 4: "how about X" at the start
    howAbout: /^(?:how about|what about)\s+(.+?)(?:\s+please)?$/i,

    // Pattern 5: "I'm in the mood for X"
    moodFor: /^(?:i'?m|i am)\s+in\s+the\s+mood\s+for\s+(.+?)(?:\s+please)?$/i,

    // Relaunch pattern
    relaunch: /^(?:re\s*-?launch|launch\s+again|play\s+again|start\s+again)\s*(?:please)?\s*$/i
};

/**
 * Check if message is a relaunch request
 * @param {string} msg - Lowercase trimmed message
 * @returns {boolean}
 */
export function isRelaunchRequest(msg) {
    return FAST_PATH_PATTERNS.relaunch.test(msg);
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

/**
 * Extract game name from user message using fast-path patterns
 * @param {string} msgRaw - Raw user message
 * @returns {{ gameName: string|null, platformHint: string|null, yearHint: number|null }}
 */
export function extractGameName(msgRaw) {
    const msg = normalizeGameTitleAliases(msgRaw)
        .replace(/^(?:lots|large)\s+(?=(?:ms|miss|miz|mrs)\.?\s*pac)/i, 'launch ')
        .trim()
        .toLowerCase();
    let gameName = null;
    let platformHint = null;
    let yearHint = null;

    // Pattern 1: Direct commands
    const directMatch = msg.match(FAST_PATH_PATTERNS.direct);
    if (directMatch) {
        gameName = directMatch[1].trim();
    }

    // Pattern 2: "I want to play X"
    if (!gameName) {
        const wantMatch = msg.match(FAST_PATH_PATTERNS.wantToPlay);
        if (wantMatch) {
            gameName = wantMatch[1].trim();
        }
    }

    // Pattern 3: Conversational "X can you help"
    if (!gameName) {
        const helpMatch = msg.match(FAST_PATH_PATTERNS.helpRequest);
        if (helpMatch) {
            const candidate = helpMatch[1].replace(/^(?:i want to play|i went to play|how about)\s+/i, '').trim();
            if (candidate && !candidate.includes('show') && !candidate.includes('find')) {
                gameName = candidate;
            }
        }
    }

    // Pattern 4: "how about X"
    if (!gameName) {
        const howAboutMatch = msg.match(FAST_PATH_PATTERNS.howAbout);
        if (howAboutMatch) {
            gameName = howAboutMatch[1].trim();
        }
    }

    if (!gameName) {
        const moodForMatch = msg.match(FAST_PATH_PATTERNS.moodFor);
        if (moodForMatch) {
            gameName = moodForMatch[1].trim();
        }
    }

    // Parse and clean up game name
    if (gameName) {
        const parsed = parseRequestedGame(gameName);
        gameName = parsed.title;
        platformHint = parsed.platform;
        yearHint = parsed.year;

        gameName = gameName
            .replace(/^(?:the|a|an)\s+/i, '')
            .replace(/\s+(?:game|please|thanks|thank you|again|for me)$/i, '')
            .trim();

        // Skip if it looks like a complex query (not a game name)
        if (gameName.includes('?') || gameName.includes('show me') || gameName.includes('find me') ||
            gameName.includes('what') || gameName.includes('which') || gameName.length > 60 ||
            gameName.split(' ').length > 8) {
            gameName = null;
        }
    }

    return { gameName, platformHint, yearHint };
}

/**
 * Check user's favorite games for instant match
 * @param {FastPathContext} ctx - Context object
 * @param {string} gameName - Game name to check
 * @returns {Promise<string>} Updated game name (may be exact favorite match)
 */
async function checkFavorites(ctx, gameName) {
    if (!ctx.profileId) return gameName;

    try {
        // This would need the protocol and host - simplified for gem extraction
        // In practice, favorites lookup happens at the route level
        return gameName;
    } catch (err) {
        return gameName;
    }
}

/**
 * Resolve game name to game ID via /api/launchbox/resolve
 * @param {FastPathContext} ctx - Context object
 * @param {string} gameName - Game name to resolve
 * @param {string|null} platformHint - Platform filter
 * @param {number|null} yearHint - Year filter
 * @returns {Promise<Object>} Resolve response data
 */
export async function resolveGame(ctx, gameName, platformHint = null, yearHint = null) {
    const { backendUrl, deviceId, identityHeaders = {} } = ctx;

    const resolveResp = await fetchWithRetry(`${backendUrl}/api/launchbox/resolve`, {
        method: 'POST',
        headers: {
            'Content-Type': 'application/json',
            'x-panel': 'launchbox',
            'x-device-id': deviceId || 'unknown',
            ...identityHeaders
        },
        body: JSON.stringify({
            title: gameName,
            platform: platformHint || undefined,
            year: Number.isFinite(yearHint) ? yearHint : undefined,
            limit: 25
        })
    });

    return resolveResp.json().catch(() => ({}));
}

/**
 * Launch a game by ID
 * @param {FastPathContext} ctx - Context object
 * @param {string} gameId - Game ID to launch
 * @returns {Promise<Object>} Launch response data
 */
export async function launchGame(ctx, gameId) {
    const { backendUrl, deviceId, identityHeaders = {} } = ctx;

    const launchResp = await fetch(`${backendUrl}/api/launchbox/launch/${gameId}`, {
        method: 'POST',
        headers: {
            'Content-Type': 'application/json',
            'x-panel': 'launchbox',
            'x-device-id': deviceId || 'unknown',
            ...identityHeaders
        }
    });

    return launchResp.json().catch(() => ({}));
}

/**
 * Handle relaunch request
 * @param {FastPathContext} ctx - Context object
 * @param {Object} session - Session object
 * @returns {Promise<Object|null>} Response object or null if can't relaunch
 */
export async function handleRelaunch(ctx, session) {
    if (!session.lastLaunchedGameId) {
        return {
            success: true,
            response: 'Tell me the game title to launch.',
            rounds: 0,
            game_launched: false
        };
    }

    try {
        const launchData = await launchGame(ctx, session.lastLaunchedGameId);
        if (launchData.success) {
            if (isLaunchUnconfirmed(launchData)) {
                const title = session.lastLaunchedTitle || launchData.game_title || 'that game';
                session.pendingLaunch = null;
                session.lastCandidates = [];
                return {
                    success: true,
                    response: buildLaunchIssuedButUnconfirmedReply({ title }, launchData),
                    rounds: 0,
                    game_launched: false,
                    launch_unconfirmed: true
                };
            }
            session.pendingLaunch = null;
            session.lastCandidates = [];
            session.lastLaunchedAt = Date.now();
            const title = session.lastLaunchedTitle || launchData.game_title || 'that game';
            return {
                success: true,
                response: `🎮 Launching ${title}!`,
                rounds: 0,
                game_launched: true
            };
        }
    } catch (_) {
        // Fall through to AI
    }

    return null;
}

export default {
    FAST_PATH_PATTERNS,
    isRelaunchRequest,
    extractGameName,
    resolveGame,
    launchGame,
    handleRelaunch
};

