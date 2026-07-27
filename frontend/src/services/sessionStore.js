/**
 * sessionStore.js
 *
 * WHAT: A small, dependency-free localStorage helper for Session Persistence V1
 * (Layer 2 - conversation memory). It reads/writes per-persona conversation
 * transcripts under a frozen envelope format, with a quota guard, a cross-window
 * last-write-wins merge, and a guest namespace that clears on a real app reboot.
 *
 * WHY: Panels fully unmount on a persona switch (react-router has no keep-alive),
 * so an in-memory chat transcript is lost when the user navigates away and back -
 * even inside the persistent Electron window. localStorage is the only
 * reboot-durable web store available here, so it restores the transcript both
 * in-session (across an unmount) and across a cabinet reboot, with zero backend
 * dependency. The backend is intentionally NOT involved in V1; cloud sync is a
 * separate future work order (Layer 3), which is why the envelope below is frozen
 * now and carries userId/updatedAt so a later sync is a clean lift.
 *
 * SCOPE: Conversation memory only. No per-panel view-state (that is Layer 1 /
 * Order B), no AI calls, no backend writes.
 */

// Frozen envelope schema version. Bump ONLY with a documented migration, because
// Layer 3 cloud sync will read these exact records.
const SESSION_SCHEMA_VERSION = 1;

// Key namespace. Conversation records use the 'convo' kind segment so they cannot
// collide with future Layer 1 panel-state records (panel ids equal persona ids,
// e.g. 'chuck' is both a persona AND a panel, so an unsegmented key would clash).
const SESSION_KEY_PREFIX = 'sess:v1';
const CONVERSATION_KIND = 'convo';

// Marker stored in sessionStorage (which is wiped on a real renderer/process
// restart, but survives in-session navigation). Its absence on first use means a
// fresh boot, which is when stale 'guest' conversations should be swept.
const GUEST_BOOT_MARKER_KEY = 'aa:session-boot-marker';

// Transcript cap. When the merged transcript exceeds this, the oldest turns are
// trimmed into the deterministic digest below. Keeps each record small.
const MAX_STORED_MESSAGES = 50;

// Per-turn and total caps for the deterministic (non-AI) digest of dropped turns.
const DIGEST_PER_TURN_CHARS = 160;
const MAX_DIGEST_CHARS = 2000;

// Fallback device id when the Electron main process has not injected one.
const UNKNOWN_DEVICE_ID = 'unknown';

// Module-level guard so the guest boot sweep runs at most once per page load.
let guestBootSweepHasRun = false;

/**
 * WHAT: Returns the live localStorage object, or null if it is unavailable.
 * WHY: localStorage can be absent (SSR) or throw (private mode / disabled), and
 * we must never crash the React render over an environmental absence.
 */
function getLocalStorage() {
    try {
        if (typeof window === 'undefined' || !window.localStorage) {
            return null;
        }
        return window.localStorage;
    } catch (storageAccessError) {
        // Accessing window.localStorage can throw in hardened/private contexts.
        console.warn('[SessionStore] localStorage is unavailable; conversation persistence is disabled this session.', storageAccessError);
        return null;
    }
}

/**
 * WHAT: Returns the cabinet device id injected by the Electron main process, or
 * a fixed 'unknown' fallback.
 * WHY: The envelope records which device wrote it (useful for Layer 3 sync and
 * debugging). Absence is not an error, so it falls back silently to 'unknown'.
 */
function resolveDeviceId() {
    if (typeof window !== 'undefined' && typeof window.__AA_DEVICE_ID__ === 'string' && window.__AA_DEVICE_ID__) {
        return window.__AA_DEVICE_ID__;
    }
    return UNKNOWN_DEVICE_ID;
}

/**
 * WHAT: Builds the localStorage key for a persona's conversation under a user id.
 * WHY: Single source of truth for the key shape, so the sidebar's storage-event
 * listener and the read/write paths cannot drift.
 */
export function buildConversationKey(userId, persona) {
    const safeUserId = userId || 'guest';
    return `${SESSION_KEY_PREFIX}:${safeUserId}:${CONVERSATION_KIND}:${persona}`;
}

/**
 * WHAT: One-time-per-load sweep that deletes all 'guest' conversation records on
 * a fresh app boot.
 * WHY: Named users persist indefinitely, but guest conversations must clear when
 * the cabinet reboots. sessionStorage is wiped on a real renderer/process
 * restart but survives in-session navigation, so a missing boot marker reliably
 * distinguishes "fresh boot" (sweep guest) from "navigated within this session"
 * (keep guest). No Electron main change is required for this.
 */
function ensureGuestBootSweep() {
    if (guestBootSweepHasRun) {
        return;
    }
    guestBootSweepHasRun = true;

    const storage = getLocalStorage();
    if (!storage) {
        return;
    }

    let sessionMarkerStore = null;
    try {
        sessionMarkerStore = typeof window !== 'undefined' ? window.sessionStorage : null;
    } catch (sessionAccessError) {
        // If sessionStorage is unavailable we cannot detect a fresh boot; leave
        // guest records in place rather than wiping them on every navigation.
        console.warn('[SessionStore] sessionStorage is unavailable; skipping guest boot sweep.', sessionAccessError);
        return;
    }
    if (!sessionMarkerStore) {
        return;
    }

    if (sessionMarkerStore.getItem(GUEST_BOOT_MARKER_KEY)) {
        // Marker present means we are navigating within an existing session, not
        // booting fresh. Keep any guest conversation from earlier this session.
        return;
    }

    const guestKeyPrefix = `${SESSION_KEY_PREFIX}:guest:`;
    const keysToRemove = [];
    try {
        for (let index = 0; index < storage.length; index += 1) {
            const key = storage.key(index);
            if (key && key.startsWith(guestKeyPrefix)) {
                keysToRemove.push(key);
            }
        }
        keysToRemove.forEach((key) => storage.removeItem(key));
        sessionMarkerStore.setItem(GUEST_BOOT_MARKER_KEY, new Date().toISOString());
        if (keysToRemove.length > 0) {
            console.log('[SessionStore] Fresh boot detected; cleared', keysToRemove.length, 'guest conversation record(s).');
        }
    } catch (sweepError) {
        // Fail loud (log with context) but do not crash startup over a sweep.
        console.warn('[SessionStore] Guest boot sweep failed; stale guest conversations may persist until next boot.', sweepError);
    }
}

/**
 * WHAT: Reads and validates the stored envelope at a key, returning null if it is
 * missing, corrupt, or a schema version this build does not understand.
 * WHY: Rule 1 (fail loud) - a corrupt record is logged with context rather than
 * silently treated as success, and the caller gets a clean null to fall back on.
 */
function readEnvelope(storage, key) {
    let raw = null;
    try {
        raw = storage.getItem(key);
    } catch (readError) {
        console.warn('[SessionStore] Failed to read key', key, '- treating as empty.', readError);
        return null;
    }
    if (!raw) {
        return null;
    }

    let parsed = null;
    try {
        parsed = JSON.parse(raw);
    } catch (parseError) {
        console.warn('[SessionStore] Corrupt JSON at key', key, '- ignoring this record.', parseError);
        return null;
    }

    if (!parsed || parsed.schemaVersion !== SESSION_SCHEMA_VERSION) {
        console.warn('[SessionStore] Unsupported or missing schemaVersion at key', key, '- ignoring this record.');
        return null;
    }
    if (!Array.isArray(parsed.messages)) {
        console.warn('[SessionStore] Envelope at key', key, 'has no messages array - ignoring this record.');
        return null;
    }
    return parsed;
}

/**
 * WHAT: Normalizes one envelope message to the frozen { role, text, ts } shape,
 * dropping anything that is not a user/assistant turn.
 * WHY: The persisted format is deliberately minimal (role/text/ts) so it is
 * portable to Layer 3; system/greeting/TTS lines are not conversation content.
 */
function normalizeEnvelopeMessage(message) {
    if (!message || (message.role !== 'user' && message.role !== 'assistant')) {
        return null;
    }
    const text = typeof message.text === 'string' ? message.text : String(message.text ?? '');
    const ts = typeof message.ts === 'string' && message.ts ? message.ts : new Date().toISOString();
    return { role: message.role, text, ts };
}

function normalizeActivePreview(activePreview) {
    if (!activePreview || typeof activePreview !== 'object' || Array.isArray(activePreview)) {
        return null;
    }
    if (typeof activePreview.capabilityId !== 'string' || !activePreview.capabilityId.trim()) {
        return null;
    }
    const preview = activePreview.preview;
    if (!preview || typeof preview !== 'object' || Array.isArray(preview)) {
        return null;
    }
    try {
        return JSON.parse(JSON.stringify(activePreview));
    } catch {
        return null;
    }
}

/**
 * WHAT: Merges two envelope message lists into one de-duplicated, time-ordered
 * list (cross-window last-write-wins resolution).
 * WHY: The persistent overlay window and an expanded window share one
 * localStorage origin. Union-by-signature then sort-by-timestamp guarantees no
 * turn from either window is lost on a concurrent write, which is safer than
 * picking one writer by updatedAt and discarding the other's turns.
 */
function mergeEnvelopeMessages(existingMessages, incomingMessages) {
    const seenSignatures = new Set();
    const merged = [];
    const allMessages = [...(existingMessages || []), ...(incomingMessages || [])];
    allMessages.forEach((rawMessage) => {
        const message = normalizeEnvelopeMessage(rawMessage);
        if (!message) {
            return;
        }
        const signature = `${message.role}|${message.ts}|${message.text}`;
        if (seenSignatures.has(signature)) {
            return;
        }
        seenSignatures.add(signature);
        merged.push(message);
    });
    // ISO-8601 timestamps sort correctly with a plain string compare.
    merged.sort((first, second) => String(first.ts).localeCompare(String(second.ts)));
    return merged;
}

/**
 * WHAT: Builds a deterministic, non-AI plain-text digest of the oldest turns that
 * were trimmed when the transcript exceeded the cap, appended to any prior digest.
 * WHY: V1 explicitly forbids an AI summary at save time (call_ai raises on proxy
 * exhaustion and would block the save). A truncated transcript of dropped turns
 * gives later turns some prior context with zero network cost and is identical
 * for identical input. The combined digest is tail-trimmed so it stays bounded.
 */
function buildDigest(priorDigest, droppedMessages) {
    if (!droppedMessages || droppedMessages.length === 0) {
        return priorDigest || '';
    }
    const lines = droppedMessages.map((message) => {
        const collapsedText = String(message.text || '').replace(/\s+/g, ' ').trim();
        const clippedText = collapsedText.length > DIGEST_PER_TURN_CHARS
            ? `${collapsedText.slice(0, DIGEST_PER_TURN_CHARS)}...`
            : collapsedText;
        return `${message.role}: ${clippedText}`;
    });
    const droppedSummary = lines.join('\n');
    const combinedDigest = priorDigest ? `${priorDigest}\n${droppedSummary}` : droppedSummary;
    if (combinedDigest.length > MAX_DIGEST_CHARS) {
        // Keep the most recent context when the digest grows past the cap.
        return combinedDigest.slice(combinedDigest.length - MAX_DIGEST_CHARS);
    }
    return combinedDigest;
}

/**
 * WHAT: Loads a persona's stored conversation for a user id, returning an array of
 * { role, text, ts } envelope messages (empty array when there is nothing valid).
 * WHY: Backwards-compatible by design - a first boot with no record simply yields
 * [], so the sidebar falls back to its normal empty/greeting state.
 */
export function loadConversation(persona, userId) {
    ensureGuestBootSweep();
    const storage = getLocalStorage();
    if (!storage) {
        return [];
    }
    const safeUserId = userId || 'guest';
    const key = buildConversationKey(safeUserId, persona);
    const envelope = readEnvelope(storage, key);
    if (!envelope) {
        return [];
    }
    return envelope.messages
        .map(normalizeEnvelopeMessage)
        .filter((message) => message !== null);
}

export function loadActivePreview(persona, userId) {
    ensureGuestBootSweep();
    const storage = getLocalStorage();
    if (!storage) {
        return null;
    }
    const key = buildConversationKey(userId || 'guest', persona);
    const envelope = readEnvelope(storage, key);
    return normalizeActivePreview(envelope?.activePreview);
}

/**
 * WHAT: Saves a persona's conversation for a user id, merging with any existing
 * record (cross-window safe), capping at MAX_STORED_MESSAGES, and storing a
 * deterministic digest of the trimmed turns.
 * WHY: This is the single write path. It re-reads the existing record first so a
 * concurrent write from another window is merged rather than overwritten, and it
 * wraps the write in a quota guard so a full origin degrades to no-persist
 * instead of throwing into the React render (hard requirement / hole 4).
 *
 * @param {string} persona - persona id, e.g. 'blinky'
 * @param {string} userId - resolved user id, 'guest' for unconfigured cabinets
 * @param {Array<{role:string,text:string,ts:string}>} messages - envelope-shaped turns
 */
export function saveConversation(persona, userId, messages) {
    ensureGuestBootSweep();
    const storage = getLocalStorage();
    if (!storage) {
        return;
    }
    const safeUserId = userId || 'guest';
    const key = buildConversationKey(safeUserId, persona);

    const existingEnvelope = readEnvelope(storage, key);
    const existingMessages = existingEnvelope ? existingEnvelope.messages : [];
    const priorDigest = existingEnvelope && typeof existingEnvelope.digest === 'string'
        ? existingEnvelope.digest
        : '';

    const mergedMessages = mergeEnvelopeMessages(existingMessages, messages);
    if (mergedMessages.length === 0) {
        // Nothing real to persist (e.g. only system/greeting lines were present);
        // do not create an empty record.
        return;
    }

    const cappedMessages = mergedMessages.slice(-MAX_STORED_MESSAGES);
    const droppedMessages = mergedMessages.slice(0, Math.max(0, mergedMessages.length - MAX_STORED_MESSAGES));
    const digest = buildDigest(priorDigest, droppedMessages);

    const envelope = {
        schemaVersion: SESSION_SCHEMA_VERSION,
        userId: safeUserId,
        deviceId: resolveDeviceId(),
        updatedAt: new Date().toISOString(),
        persona,
        messages: cappedMessages,
        digest,
        activePreview: normalizeActivePreview(existingEnvelope?.activePreview),
    };

    try {
        storage.setItem(key, JSON.stringify(envelope));
    } catch (writeError) {
        // QuotaExceededError (or any write failure) must never throw into render.
        // Fail loud with context, then no-op so the chat keeps working unsaved.
        console.warn('[SessionStore] Failed to save conversation for persona', persona, '- storage may be full. Conversation will not persist this turn.', writeError);
    }
}

export function saveActivePreview(persona, userId, activePreview) {
    ensureGuestBootSweep();
    const storage = getLocalStorage();
    if (!storage) {
        return;
    }
    const safeUserId = userId || 'guest';
    const key = buildConversationKey(safeUserId, persona);
    const existingEnvelope = readEnvelope(storage, key);
    const normalized = normalizeActivePreview(activePreview);
    if (!existingEnvelope && !normalized) {
        return;
    }

    const envelope = existingEnvelope || {
        schemaVersion: SESSION_SCHEMA_VERSION,
        userId: safeUserId,
        deviceId: resolveDeviceId(),
        persona,
        messages: [],
        digest: '',
    };
    envelope.updatedAt = new Date().toISOString();
    if (normalized) {
        envelope.activePreview = normalized;
    } else {
        delete envelope.activePreview;
    }

    try {
        storage.setItem(key, JSON.stringify(envelope));
    } catch (writeError) {
        console.warn('[SessionStore] Failed to save active preview for persona', persona, writeError);
    }
}

/**
 * WHAT: Removes a persona's stored conversation for a user id.
 * WHY: Used to clear a transcript explicitly; safe to call when no record exists.
 */
export function clearConversation(persona, userId) {
    const storage = getLocalStorage();
    if (!storage) {
        return;
    }
    const safeUserId = userId || 'guest';
    const key = buildConversationKey(safeUserId, persona);
    try {
        storage.removeItem(key);
    } catch (removeError) {
        console.warn('[SessionStore] Failed to clear conversation for persona', persona, removeError);
    }
}
