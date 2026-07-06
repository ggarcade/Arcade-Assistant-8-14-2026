/**
 * Parsers Module - Text normalization and game request parsing
 * Part of: aa-lora gem (Gem-Agent Refactor)
 *
 * Extracted from launchboxAI.js lines 139-237
 *
 * REDLINES: API contract maintained via createResponse() in index.js
 */

import { extractPlatformFromText, getCachedPlatformMetadata } from '../../services/platformResolver.js';

/**
 * Basic string normalization - trim whitespace
 * @param {string} str
 * @returns {string}
 */
export function normalize(str) {
    return (str || '').toString().trim();
}

/**
 * Normalize title for fuzzy matching
 * Removes punctuation, lowercase, single spaces
 * @param {string} str
 * @returns {string}
 */
export function normalizeTitleForMatch(str) {
    return normalize(str)
        .toLowerCase()
        .replace(/['']/g, '')
        .replace(/[^a-z0-9]+/g, ' ')
        .replace(/\s+/g, ' ')
        .trim();
}

export function normalizeGameTitleAliases(str) {
    return normalize(str)
        // WHY(LORA-DREAMCAST): speech often hears the LaunchBox title "Ready 2 Rumble" as "Ready to Rumble".
        .replace(/\bready[-\s]+to[-\s]+rumble(?:\s*,?\s+boxing)?\s*,?\s+round\s*(?:2|two|too)\b/gi, 'Ready 2 Rumble Boxing: Round 2')
        .replace(/\bready[-\s]+to[-\s]+rumble\s*,?\s+boxing\s*(?:2|two|too)\b/gi, 'Ready 2 Rumble Boxing: Round 2')
        .replace(/\bready[-\s]+to[-\s]+rumble\s*(?:2|two|too)\b/gi, 'Ready 2 Rumble Boxing: Round 2')
        .replace(/\bready[-\s]+to[-\s]+rumble\s*,?\s+boxing\b/gi, 'Ready 2 Rumble Boxing')
        .replace(/\bready[-\s]+to[-\s]+rumble\b/gi, 'Ready 2 Rumble')
        .replace(/\b(?:ms|miss|miz|mrs)\.?\s*pac[-\s]*man\b/gi, 'Ms. Pac-Man')
        .replace(/\b(?:ms|miss|miz|mrs)\.?\s*pacman\b/gi, 'Ms. Pac-Man');
}

export function stripTrailingVoiceAside(str) {
    return normalize(str)
        // WHY(LORA-VOICE-ASIDE): live STT can append side chatter after a complete command; keep the command clause.
        .replace(/(?:[.!?]\s+|,\s+)(?=(?:come\s+on|hey\b|no\b|nah\b|nope\b|either\s+way\b|bud\b|buddy\b|man\b|zach\b|zack\b)).+$/i, '')
        .trim();
}

function escapeRegexLiteral(str) {
    return String(str || '').replace(/[.*+?^${}()|[\]\\]/g, '\\$&');
}

/**
 * Parse a game request string to extract title, platform, and year hints
 * @param {string} str - Raw user input (e.g., "Galaga arcade 1981")
 * @returns {{ title: string, platform: string|null, year: number|null }}
 */
export function parseRequestedGame(str) {
    const rawInput = normalizeGameTitleAliases(stripTrailingVoiceAside(str));
    const shouldNormalizeSpokenMameAlias = /\b(?:pac\s*man|pacman|ms\.?\s*pac\s*man|jr\.?\s*pac\s*man|super\s+pac\s*man|pac\s*man\s+plus|pac\s*mania|pacmania)\b/i.test(rawInput) ||
        /\b(?:play|launch|start|open|run|load|arcade)\b/i.test(rawInput);
    const raw = shouldNormalizeSpokenMameAlias
        ? rawInput.replace(/\b(?:maim|main|mane)\b/gi, 'mame')
        : rawInput;
    const lower = raw.toLowerCase();

    const platformResult = extractPlatformFromText(raw, getCachedPlatformMetadata());
    const platform = platformResult.canonical;
    const platformMatch = platformResult.matchedText;

    let year = null;
    const cuedYearMatch = lower.match(/\b(?:from|released|release|in|year)\s+(19\d{2}|20\d{2})\b/);
    const trailingYearMatch = raw.match(/^(.+?)\s+(19\d{2}|20\d{2})\b\s*$/);
    if (cuedYearMatch) {
        year = Number(cuedYearMatch[1]);
    } else if (trailingYearMatch) {
        year = Number(trailingYearMatch[2]);
    }

    let title = raw
        .replace(/[\s\.,!?;:]+$/g, '')
        .replace(/\bplease\b/gi, ' ')
        .replace(/\b(?:thanks|thank\s+you)\b/gi, ' ')
        .replace(/\b(?:from|released|release|in|year)\s+(19\d{2}|20\d{2})\b/gi, ' ')
        .replace(/^(.+?)\s+(19\d{2}|20\d{2})\b\s*$/i, (m, p1) => p1);

    // Remove matched platform from title
    if (platformMatch) {
        const platformPattern = new RegExp(`(^|\\s)${escapeRegexLiteral(platformMatch)}(\\s+version)?\\s*`, 'gi');
        title = title.replace(platformPattern, ' ');
    } else {
        // WHY(LORA-PINBALL-FX): bare "Pinball FX" is a family qualifier, not
        // a hard platform. Strip it from the title so FX2/FX3 candidates can
        // compete without drifting to NES/arcade pinball.
        title = title.replace(/\bpinball\s+fx\b(?!\s*(?:2|3|two|three)\b)/gi, ' ');
    }

    title = title
        .replace(/[\s\.,!?;:]+$/g, '')
        .replace(/\s+(?:the\s+)?(?:first|original|classic)\s+(?:game|one|version)\s+(?:on|for)\s*$/i, ' ')
        .replace(/\s+(?:from|on|for)(?:\s+the)?\s*$/i, ' ')
        .replace(/\s+(?:arcade|mame)\s+(?:version|edition)\s*$/i, ' ')
        .replace(/\s+(?:version|edition|release)\s*$/i, ' ')
        .replace(/\s+for\s+(?:me|us)\s*$/i, ' ')
        .replace(/\s+(?:if|when)\s+you\s+can\s*$/i, ' ')
        .replace(/\s+version\s*$/i, ' ')
        .replace(/[\s\.,!?;:]+$/g, '')
        .replace(/\s+/g, ' ')
        .trim();

    title = normalizeGameTitleAliases(title);

    return { title, platform, year };
}

/**
 * Format candidates list for display
 * @param {Array} candidates - Array of game candidates
 * @param {number} limit - Max items to show
 * @returns {string}
 */
export function stringifyCandidates(candidates, limit = 5) {
    const items = Array.isArray(candidates) ? candidates.slice(0, limit) : [];
    return items
        .map((g, idx) => {
            const year = g.year ? `, ${g.year}` : '';
            const platform = g.platform ? ` - ${g.platform}` : '';
            return `${idx + 1}) ${g.title || 'Unknown'}${year}${platform}`;
        })
        .join('\n');
}

/**
 * Format candidate list with overflow message
 * @param {Array} candidates
 * @param {number} limit
 * @returns {string}
 */
export function formatCandidateList(candidates, limit = 5) {
    const total = Array.isArray(candidates) ? candidates.length : 0;
    const preview = stringifyCandidates(candidates, limit);
    if (total > limit) {
        return `${preview}\nShowing ${limit} of ${total} matches. Refine your request (e.g., "the arcade version") to narrow results.`;
    }
    return preview;
}

export default {
    normalize,
    normalizeTitleForMatch,
    parseRequestedGame,
    stringifyCandidates,
    formatCandidateList,
    normalizeGameTitleAliases,
    stripTrailingVoiceAside
};
