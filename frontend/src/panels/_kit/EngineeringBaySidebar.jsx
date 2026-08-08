import React, {
    useState,
    useRef,
    useEffect,
    useCallback,
    memo,
} from 'react';
import './EngineeringBaySidebar.css';
import { speak, stopSpeaking } from '../../services/ttsClient';
import { useDiagnosisMode } from '../../hooks/useDiagnosisMode';
import { DiagnosisToggle } from '../controller/DiagnosisToggle';
import { ContextChips } from '../controller/ContextChips';
import { ExecutionCard } from '../controller/ExecutionCard';
import { useProfileContext } from '../../context/ProfileContext';
import useGemSpeech from '../../hooks/useGemSpeech';
import { getGatewayUrl } from '../../services/gateway';
import { buildStandardHeaders } from '../../utils/identity';
import {
    loadActivePreview,
    loadConversation,
    saveActivePreview,
    saveConversation,
    buildConversationKey,
} from '../../services/sessionStore';
import { ensureQuietBeforeListen } from './voiceGuards';
import ProfileBadge from './ProfileBadge';
import StatusLabel, { formatStatusLabel } from './StatusLabel';

const MAX_VISIBLE_DIAG_CHIPS = 3;
const VALID_SIDEBAR_MODES = new Set(['chat', 'voice']);
const VALID_SESSION_AUDIENCES = new Set(['master_prep', 'customer']);
const BLINKY_CONFIRM_PHRASES = new Set(['confirm', 'yes confirm', 'apply it', 'run it', 'repair it']);
const BLINKY_CANCEL_PHRASES = new Set(['cancel', 'stop', 'never mind']);
const MIC_BUTTON_COPY = Object.freeze({
    idle: Object.freeze({ label: 'Mic', title: 'Voice input', ariaLabel: 'Voice input' }),
    recording: Object.freeze({ label: 'Stop', title: 'Stop recording', ariaLabel: 'Stop recording' }),
});
export const ENGINEERING_BAY_HANDS_FREE_HINT = 'Click Mic or say something to start';
export const ENGINEERING_BAY_EMPTY_CHAT_PLACEHOLDER = 'Say something or click the mic to start the conversation';
const BLINKY_PROOF_RESULT_PHRASES = new Map([
    ['yes', 'lit'],
    ['yep', 'lit'],
    ['it lit', 'lit'],
    ['lit', 'lit'],
    ['no', 'not_lit'],
    ['nope', 'not_lit'],
    ['nothing', 'not_lit'],
    ['nothing lit', 'not_lit'],
    ['not lit', 'not_lit'],
    ['did not light', 'not_lit'],
    ['wrong button', 'wrong_led'],
    ['wrong led', 'wrong_led'],
    ['wrong light', 'wrong_led'],
    ['different button', 'wrong_led'],
    ['dim', 'dim'],
    ['too dim', 'dim'],
    ['flickering', 'flickering'],
    ['flicker', 'flickering'],
    ['it flickers', 'flickering'],
    ['not sure', 'unknown'],
    ["can't tell", 'unknown'],
    ['unknown', 'unknown'],
]);

export function getMicButtonCopy(isRecording) {
    return isRecording ? MIC_BUTTON_COPY.recording : MIC_BUTTON_COPY.idle;
}

export function getMicButtonState({
    isRecording = false,
    isBusy = false,
    isUnavailable = false,
    busyReason = 'Voice input is busy',
    unavailableReason = 'Voice input is unavailable',
} = {}) {
    const recording = Boolean(isRecording);
    const busy = !recording && Boolean(isBusy);
    const unavailable = !recording && Boolean(isUnavailable);
    const disabled = busy || unavailable;
    const copy = getMicButtonCopy(recording);
    const reason = disabled
        ? String(unavailable ? unavailableReason : busyReason || '').trim()
        : '';

    return {
        ...copy,
        disabled,
        isBusy: busy,
        isUnavailable: unavailable,
        reason,
        title: reason ? `${copy.title} - ${reason}` : copy.title,
        ariaLabel: reason ? `${copy.ariaLabel} - ${reason}` : copy.ariaLabel,
        ariaBusy: busy ? true : undefined,
    };
}

export function deriveMicHandlersPhase(micHandlers = {}) {
    const explicitPhase = String(micHandlers?.phase || '').trim().toLowerCase();
    if (explicitPhase) return explicitPhase;
    if (micHandlers?.isListening || micHandlers?.isRecording) return 'listening';
    if (micHandlers?.warning || micHandlers?.error) return 'error';
    if (micHandlers?.wsConnected === false) return 'connecting';
    return 'idle';
}

const normalizeSidebarMode = (value, fallback = 'chat') => {
    const text = String(value || '').trim().toLowerCase();
    return VALID_SIDEBAR_MODES.has(text) ? text : fallback;
};

const normalizeSessionAudience = (value, fallback = 'customer') => {
    const text = String(value || '').trim().toLowerCase().replace(/-/g, '_');
    return VALID_SESSION_AUDIENCES.has(text) ? text : fallback;
};

// SESSION_PERSIST: debounce window for the trailing conversation save. Long enough
// to coalesce a burst of turns, short enough that the unmount flush is the rare case.
const CONVERSATION_SAVE_DEBOUNCE_MS = 500;
const PREVIEW_ACTIVE_STATUSES = new Set(['previewing', 'ready', 'blocked', 'error', 'expired', 'applying']);
export const BLINKY_ACTION_CONTRACT_VERSION = 1;
export const BLINKY_COMMERCIAL_ACTION_CONTRACT_VERSION = 2;
const BLINKY_PERSISTENT_PREVIEW_CAPABILITIES = new Set([
    'led.profile.apply',
    'led.channel.apply',
    'led.game_profile.apply',
    'led.design.remember_game',
    'led.design.commercial.publish',
    'led.platform_scheme.apply',
    'led.natural_fit.collection.apply',
    'led.blinky_export.sync',
    'led.device_doctor.repair',
]);
const BLINKY_RETIRED_PREVIEW_CAPABILITIES = new Set([
    'led.design.preference.apply',
]);
// The backend stamps action_contract_version 2 on every chat response; a
// capability joins this map once its card is verified against that contract.
// Without an entry the base version 1 applies and the card is refused.
const BLINKY_CAPABILITY_CONTRACT_VERSIONS = new Map([
    ['led.design.commercial.publish', BLINKY_COMMERCIAL_ACTION_CONTRACT_VERSION],
    ['led.natural_fit.collection.apply', BLINKY_COMMERCIAL_ACTION_CONTRACT_VERSION],
]);
const BLINKY_SUPPORTED_ACTION_CONTRACT_VERSIONS = new Set([
    BLINKY_ACTION_CONTRACT_VERSION,
    BLINKY_COMMERCIAL_ACTION_CONTRACT_VERSION,
]);

const isCompatibleBlinkyActionContract = (capabilityId, contractVersion) => {
    const expected = BLINKY_CAPABILITY_CONTRACT_VERSIONS.get(capabilityId)
        || BLINKY_ACTION_CONTRACT_VERSION;
    return Number(contractVersion) === expected;
};

export function readableActionError(error, fallback = 'The preview request failed.') {
    if (typeof error === 'string' && error.trim()) return error.trim();
    const detail = error?.detail;
    if (typeof detail === 'string' && detail.trim()) return detail.trim();
    if (detail?.message) return String(detail.message);
    if (detail && typeof detail === 'object') {
        try {
            return JSON.stringify(detail);
        } catch {
            // Fall through to the remaining stable fields.
        }
    }
    return String(error?.error || error?.message || fallback);
}

export function normalizeBlinkyActionRequest(actionRequest) {
    if (!actionRequest || typeof actionRequest !== 'object') return null;
    const requestId = String(actionRequest.request_id || actionRequest.requestId || '').trim();
    const capabilityId = String(actionRequest.capability_id || actionRequest.capabilityId || '').trim();
    const rawPayload = actionRequest.payload;
    if (
        !requestId
        || !BLINKY_PERSISTENT_PREVIEW_CAPABILITIES.has(capabilityId)
        || actionRequest.phase !== 'preview'
        || !rawPayload
        || typeof rawPayload !== 'object'
        || Array.isArray(rawPayload)
    ) return null;
    const payload = { ...rawPayload };
    delete payload.previewId;
    delete payload.preview_id;
    delete payload.confirmed;
    return {
        type: 'blinky_capability_action',
        requestId,
        capabilityId,
        contractVersion: Number(
            actionRequest.action_contract_version || actionRequest.contractVersion
        ) || null,
        action: 'preview',
        phase: 'preview',
        title: String(actionRequest.title || 'Review Blinky preview'),
        display: String(actionRequest.title || 'Review Blinky preview'),
        payload,
    };
}

/**
 * WHAT: Maps the sidebar's internal message objects to the frozen persistence
 * envelope shape { role, text, ts }, keeping only user/assistant turns.
 * WHY: Internal messages carry id/mode/sessionAudience/capabilityActions that are
 * not conversation content; the stored format is intentionally minimal and
 * portable so Layer 3 cloud sync can read it unchanged.
 */
function toEnvelopeMessages(internalMessages) {
    if (!Array.isArray(internalMessages)) {
        return [];
    }
    return internalMessages
        .filter((message) => message && (message.role === 'user' || message.role === 'assistant'))
        .map((message) => ({
            role: message.role,
            text: typeof message.content === 'string' ? message.content : String(message.content ?? ''),
            ts: message.timestamp || new Date().toISOString(),
        }));
}

/**
 * WHAT: Maps stored envelope messages back to the sidebar's internal message shape
 * so a restored transcript renders exactly like a live one.
 * WHY: The chat list keys on a stable id and reads content/timestamp; a restored
 * turn gets a deterministic id derived from its persona id, index, and timestamp.
 */
function fromEnvelopeMessages(envelopeMessages, personaId) {
    if (!Array.isArray(envelopeMessages)) {
        return [];
    }
    return envelopeMessages.map((message, index) => ({
        id: `${personaId}-restored-${index}-${message.ts || index}`,
        role: message.role,
        content: typeof message.text === 'string' ? message.text : String(message.text ?? ''),
        timestamp: message.ts || new Date().toISOString(),
    }));
}

const getPersonaTtsOptions = (persona = {}) => {
    if (persona.voiceProfile) return { voice_profile: persona.voiceProfile };
    if (persona.voiceId) return { voice_id: persona.voiceId };
    return {};
};

const WIZ_CHAT_SPEECH_OWNER = 'wiz-chat';
const WIZ_DIAGNOSIS_SPEECH_OWNER = 'wiz-diagnosis';
const WIZ_COORDINATOR_UNAVAILABLE_MESSAGE = 'Voice guidance is unavailable. Your controller and emulator settings were not affected.';
const WIZ_COORDINATOR_UNAVAILABLE_OUTCOME = Object.freeze({
    status: 'provider_failed',
    code: 'TTS_COORDINATOR_UNAVAILABLE',
    message: WIZ_COORDINATOR_UNAVAILABLE_MESSAGE,
});

const normalizeVoiceCommand = (value) => (
    String(value || '')
        .trim()
        .toLowerCase()
        .replace(/[.!?]+$/g, '')
        .replace(/\s+/g, ' ')
);

const isPanelCapabilityAction = (action) => (
    typeof action?.type === 'string'
    && action.type.endsWith('_capability_action')
    && typeof action?.capabilityId === 'string'
);

const resolveBlinkyProofObservedResult = (text) => {
    const normalized = normalizeVoiceCommand(text);
    if (BLINKY_PROOF_RESULT_PHRASES.has(normalized)) {
        return BLINKY_PROOF_RESULT_PHRASES.get(normalized);
    }
    if (/\bwrong\b.*\b(?:button|led|light)\b/.test(normalized)) return 'wrong_led';
    if (/\bflicker(?:ing|s)?\b/.test(normalized)) return 'flickering';
    if (/\bdim\b/.test(normalized)) return 'dim';
    if (/\b(?:not sure|unknown|can't tell)\b/.test(normalized)) return 'unknown';
    if (/\b(?:no|nope|nothing|not lit|did not light|doesn't light)\b/.test(normalized)) return 'not_lit';
    if (/\b(?:yes|yep|lit|lighted|it lit)\b/.test(normalized)) return 'lit';
    return null;
};

const ACTION_ENDPOINT_RULES = [
    { label: 'Controller mapping preview', pattern: /^\/api\/local\/controller\/mapping\/preview$/, scope: 'state' },
    { label: 'Controller mapping apply', pattern: /^\/api\/local\/controller\/mapping\/apply$/, scope: 'config' },
    { label: 'Controller cascade preview', pattern: /^\/api\/local\/controller\/cascade\/preview$/, scope: 'state' },
    { label: 'Controller cascade apply', pattern: /^\/api\/local\/controller\/cascade\/apply$/, scope: 'config' },
    { label: 'Controller board preview', pattern: /^\/api\/local\/controller\/board\/mapping\/preview$/, scope: 'state' },
    { label: 'Controller board apply', pattern: /^\/api\/local\/controller\/board\/mapping\/apply$/, scope: 'config' },
    { label: 'Console Wizard generate', pattern: /^\/api\/local\/console_wizard\/generate-configs$/, scope: 'config' },
    { label: 'Console Wizard auto-configure all', pattern: /^\/api\/local\/console_wizard\/auto-configure-all$/, scope: 'config' },
    { label: 'Console Wizard restore', pattern: /^\/api\/local\/console_wizard\/restore\/[A-Za-z0-9_-]+$/, scope: 'config' },
    { label: 'Console Wizard restore all', pattern: /^\/api\/local\/console_wizard\/restore-all$/, scope: 'config' },
    { label: 'Console Wizard Chuck sync', pattern: /^\/api\/local\/console_wizard\/sync-from-chuck$/, scope: 'config' },
    { label: 'LED channel preview', pattern: /^\/api\/local\/led\/channels\/preview$/, scope: 'config' },
    { label: 'LED channel apply', pattern: /^\/api\/local\/led\/channels\/apply$/, scope: 'config' },
    { label: 'LED profile preview', pattern: /^\/api\/local\/led\/profile\/preview$/, scope: 'config' },
    { label: 'LED profile apply', pattern: /^\/api\/local\/led\/profile\/apply$/, scope: 'config' },
    { label: 'LED game-profile preview', pattern: /^\/api\/local\/led\/game-profile\/preview$/, scope: 'config' },
    { label: 'LED game-profile apply', pattern: /^\/api\/local\/led\/game-profile\/apply$/, scope: 'config' },
    { label: 'LED refresh', pattern: /^\/api\/local\/led\/refresh$/, scope: 'state' },
    { label: 'LED test', pattern: /^\/api\/local\/led\/test$/, scope: 'state' },
    { label: 'LED all-channel test', pattern: /^\/api\/local\/led\/test\/all$/, scope: 'state' },
    { label: 'LED diagnostic channel test', pattern: /^\/api\/local\/led\/diagnostics\/channel-test$/, scope: 'state' },
    { label: 'Gunner tendencies preview', pattern: /^\/api\/local\/gunner\/tendencies\/preview$/, scope: 'state' },
    { label: 'Gunner tendencies apply', pattern: /^\/api\/local\/gunner\/tendencies\/apply$/, scope: 'config' },
    { label: 'Gunner profile apply', pattern: /^\/api\/local\/gunner\/profile\/apply$/, scope: 'config' },
    { label: 'Gunner diagnostic test', pattern: /^\/api\/local\/gunner\/test$/, scope: 'state' },
    { label: 'Health alert dismiss', pattern: /^\/api\/local\/health\/alerts\/[A-Za-z0-9._-]+\/dismiss$/, scope: 'state' },
];

function validateActionEndpoint(endpoint) {
    const value = typeof endpoint === 'string' ? endpoint.trim() : '';
    if (!value) {
        return { ok: false, reason: 'Action endpoint is missing.' };
    }
    if (/^(?:https?:|wss?:|\/\/)/i.test(value)) {
        return { ok: false, reason: 'Absolute or protocol-relative action endpoints are blocked.' };
    }
    if (!value.startsWith('/api/local/')) {
        return { ok: false, reason: 'Action endpoints must begin with /api/local/.' };
    }
    if (/[\\\u0000-\u001F\u007F]/.test(value)) {
        return { ok: false, reason: 'Action endpoint contains invalid path characters.' };
    }

    let pathname;
    try {
        const parsed = new URL(value, window.location.origin);
        if (parsed.search || parsed.hash) {
            return { ok: false, reason: 'Action endpoints may not include query strings or fragments.' };
        }
        pathname = parsed.pathname;
    } catch {
        return { ok: false, reason: 'Action endpoint is not a valid local path.' };
    }

    if (!pathname.startsWith('/api/local/') || pathname.includes('..')) {
        return { ok: false, reason: 'Action endpoint path is not allowed.' };
    }

    const rule = ACTION_ENDPOINT_RULES.find(entry => entry.pattern.test(pathname));
    if (!rule) {
        return { ok: false, reason: `Action endpoint is not on the Diagnostic Mode allowlist: ${pathname}` };
    }

    return { ok: true, endpoint: value, pathname, scope: rule.scope, label: rule.label };
}

function resolveGatewayEndpoint(endpoint) {
    const value = String(endpoint || '').trim();
    if (/^https?:\/\//i.test(value)) return value;
    return value.startsWith('/') ? `${getGatewayUrl()}${value}` : value;
}

async function engineeringBayChat({
    persona,
    panelLabel,
    message,
    history,
    isDiagnosisMode,
    turnMode,
    sessionAudience,
    extraContext,
}) {
    const chatEndpoint = persona?.chatEndpoint || '/api/local/engineering-bay/chat';
    const personaId = persona?.id || 'unknown';
    const res = await fetch(resolveGatewayEndpoint(chatEndpoint), {
        method: 'POST',
        headers: buildStandardHeaders({
            panel: personaId,
            scope: 'state',
            extraHeaders: { 'Content-Type': 'application/json' },
        }),
        body: JSON.stringify({
            persona: personaId,
            message,
            history,
            isDiagnosisMode,
            turnMode,
            sessionAudience,
            extraContext,
        }),
    });
    if (!res.ok) {
        const err = await res.json().catch(() => ({ detail: res.statusText }));
        throw new Error(readableActionError(
            err,
            `${personaId} AI request failed (${res.status})`
        ));
    }
    return res.json();
}

function parseActionBlock(text) {
    const match = text.match(/```action\s*([\s\S]*?)```/);
    if (!match) return { action: null, cleanText: text };
    try {
        const action = JSON.parse(match[1].trim());
        const cleanText = text.replace(/```action[\s\S]*?```/, '').trim();
        return { action, cleanText };
    } catch {
        return { action: null, cleanText: text };
    }
}

const MessageBubble = memo(({ msg, persona }) => {
    const ts = new Date(msg.timestamp).toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' });

    if (msg.role === 'assistant') {
        return (
            <div className="eb-msg eb-msg--assistant">
                <span className="eb-msg__avatar">{persona.icon}</span>
                <div>
                    <p className="eb-msg__text">{msg.content}</p>
                    <span className="eb-msg__time">{ts}</span>
                </div>
            </div>
        );
    }

    if (msg.role === 'system') {
        return (
            <div className="eb-msg eb-msg--system">
                <p className="eb-msg__text">{msg.content}</p>
            </div>
        );
    }

    return (
        <div className="eb-msg eb-msg--user">
            <p className="eb-msg__text">{msg.content}</p>
            <span className="eb-msg__time">{ts}</span>
        </div>
    );
});
MessageBubble.displayName = 'EBMessageBubble';

// Persona config fields consumed here are documented in ../../data/personas.
// Keep this consumer and that contract together when adding a sidebar persona.
export function EngineeringBaySidebar({
    persona,
    contextAssembler,
    preferFreshContext = false,
    className = '',
    isOpen,
    onClose,
    onToggle,
    micHandlers,
    speechCoordinator,
    onSendRef,
    onDiagnosticModeChange,
    initialMessages = [],
    actionFilter,
    onCapabilityAction,
    autoExecuteCapabilityAction,
    onPreviewRecovery,
    onModeChange,
    diagnosticControlsRef,
    onProposedFixFocus,
    allowTypedPreviewCancel = false,
    contextNotice = null,
    focusComposerSignal = null,
}) {
    const { profile, loading: profileLoading } = useProfileContext();
    const [messages, setMessages] = useState([]);
    const [input, setInput] = useState('');
    const [loading, setLoading] = useState(false);
    const [pendingAction, setPendingAction] = useState(null);
    const [executeLoading, setExecuteLoading] = useState(false);

    // WHY(CHUCK-FIXCARD-01): the host panel owns the grid pulse and overlay
    // copy; the sidebar only forwards the proposal explain payload and clears
    // it when the card leaves.
    useEffect(() => {
        if (typeof onProposedFixFocus !== 'function') return undefined;
        onProposedFixFocus(pendingAction?.explain || null);
        return () => onProposedFixFocus(null);
    }, [pendingAction, onProposedFixFocus]);
    const [isSpeaking, setIsSpeaking] = useState(false);
    const [chipPage, setChipPage] = useState(0);

    const bottomRef = useRef(null);
    const inputRef = useRef(null);
    const messagesRef = useRef(messages);
    const sendMessageRef = useRef(null);
    const diagModeRef = useRef(false);
    const sessionAudienceRef = useRef(
        normalizeSessionAudience(persona.sessionAudience, 'customer')
    );
    const pendingAutoListenRef = useRef(false);
    const prevDiagActiveRef = useRef(false);
    const lastMicWarningRef = useRef('');
    const lastSpeakingLightErrorRef = useRef({ message: '', at: 0 });
    const initialMessagesAppliedRef = useRef(false);
    const pendingActionRef = useRef(pendingAction);
    const activePreviewRestoreKeyRef = useRef('');
    // SESSION_PERSIST refs: guard restore-once-per-mount, hold the debounced save
    // timer, and mirror the latest user id / profile-loading state so the
    // synchronous unmount flush can read them without a stale closure.
    const conversationRestoredRef = useRef(false);
    const conversationSaveTimerRef = useRef(null);
    const conversationUserIdRef = useRef('guest');
    const profileLoadingRef = useRef(true);
    const speechTokensRef = useRef(new Map());
    const activeSidebarSpeechRef = useRef(null);
    const wizCoordinatorWarningPostedRef = useRef(false);

    const coordinatorSpeakText = speechCoordinator?.speakText;
    const coordinatorStopSpeaking = speechCoordinator?.stopSpeaking;
    const wizRequiresCoordinator = persona.id === 'wiz' || persona.voiceProfile === 'wiz';

    const speakSidebarText = useCallback(async (
        text,
        {
            owner = WIZ_CHAT_SPEECH_OWNER,
            ttsOptions = {},
        } = {}
    ) => {
        const requestToken = Symbol(owner);
        speechTokensRef.current.set(owner, requestToken);
        activeSidebarSpeechRef.current = { owner, requestToken };
        setIsSpeaking(true);

        try {
            if (wizRequiresCoordinator) {
                if (typeof coordinatorSpeakText !== 'function') {
                    if (!wizCoordinatorWarningPostedRef.current) {
                        wizCoordinatorWarningPostedRef.current = true;
                        setMessages(prev => [
                            ...prev,
                            {
                                id: `wiz-voice-unavailable-${Date.now()}`,
                                role: 'system',
                                content: WIZ_COORDINATOR_UNAVAILABLE_MESSAGE,
                                timestamp: new Date().toISOString(),
                            },
                        ]);
                    }
                    return WIZ_COORDINATOR_UNAVAILABLE_OUTCOME;
                }
                try {
                    return await coordinatorSpeakText(String(text || ''), {
                        owner,
                        requestToken,
                    });
                } catch {
                    return WIZ_COORDINATOR_UNAVAILABLE_OUTCOME;
                }
            }
            return await speak(text, ttsOptions);
        } finally {
            if (speechTokensRef.current.get(owner) === requestToken) {
                speechTokensRef.current.delete(owner);
            }
            const activeSpeech = activeSidebarSpeechRef.current;
            if (
                activeSpeech?.owner === owner
                && activeSpeech?.requestToken === requestToken
            ) {
                activeSidebarSpeechRef.current = null;
                setIsSpeaking(false);
            }
        }
    }, [coordinatorSpeakText, wizRequiresCoordinator]);

    const stopSidebarSpeech = useCallback((owner) => {
        const requestedOwner = owner ? String(owner) : null;

        if (wizRequiresCoordinator) {
            if (typeof coordinatorStopSpeaking !== 'function') {
                if (!requestedOwner) {
                    speechTokensRef.current.clear();
                    activeSidebarSpeechRef.current = null;
                    setIsSpeaking(false);
                }
                return false;
            }

            if (!requestedOwner) {
                speechTokensRef.current.clear();
                activeSidebarSpeechRef.current = null;
                setIsSpeaking(false);
                try {
                    return coordinatorStopSpeaking();
                } catch {
                    return false;
                }
            }

            const requestToken = speechTokensRef.current.get(requestedOwner);
            if (!requestToken) return false;
            let stopped = false;
            try {
                stopped = coordinatorStopSpeaking(requestedOwner, requestToken) === true;
            } catch {
                return false;
            }
            if (!stopped) return false;
            if (speechTokensRef.current.get(requestedOwner) === requestToken) {
                speechTokensRef.current.delete(requestedOwner);
            }
            const activeSpeech = activeSidebarSpeechRef.current;
            if (
                activeSpeech?.owner === requestedOwner
                && activeSpeech?.requestToken === requestToken
            ) {
                activeSidebarSpeechRef.current = null;
                setIsSpeaking(false);
            }
            return true;
        }

        try {
            stopSpeaking();
            speechTokensRef.current.clear();
            activeSidebarSpeechRef.current = null;
            setIsSpeaking(false);
            return true;
        } catch {
            return false;
        }
    }, [coordinatorStopSpeaking, wizRequiresCoordinator]);

    const speakDiagnosisText = useCallback((text, ttsOptions = {}) => (
        speakSidebarText(text, {
            owner: WIZ_DIAGNOSIS_SPEECH_OWNER,
            ttsOptions,
        })
    ), [speakSidebarText]);

    const stopDiagnosisSpeech = useCallback(() => (
        stopSidebarSpeech(WIZ_DIAGNOSIS_SPEECH_OWNER)
    ), [stopSidebarSpeech]);

    useEffect(() => {
        if (!focusComposerSignal) return undefined;
        const frame = window.requestAnimationFrame(() => inputRef.current?.focus());
        return () => window.cancelAnimationFrame(frame);
    }, [focusComposerSignal]);

    const addMessage = useCallback((content, role = 'assistant', metadata = {}) => {
        const timestamp = metadata.timestamp ?? new Date().toISOString();
        const mode = metadata.mode ? normalizeSidebarMode(metadata.mode) : undefined;
        const sessionAudience = metadata.sessionAudience
            ? normalizeSessionAudience(metadata.sessionAudience)
            : undefined;
        setMessages(prev => [
            ...prev,
            {
                id: metadata.turnId ?? Date.now() + Math.random(),
                role,
                content,
                timestamp,
                ...(mode ? { mode } : {}),
                ...(sessionAudience ? { sessionAudience } : {}),
                ...(metadata.capabilityActions ? { capabilityActions: metadata.capabilityActions } : {}),
                ...(metadata.previewEvent ? { previewEvent: true } : {}),
            },
        ]);
    }, []);

    useEffect(() => { messagesRef.current = messages; }, [messages]);
    useEffect(() => { pendingActionRef.current = pendingAction; }, [pendingAction]);

    useEffect(() => {
        if (initialMessagesAppliedRef.current || !Array.isArray(initialMessages) || initialMessages.length === 0) {
            return;
        }

        setMessages(prev => (
            prev.length > 0
                ? prev
                : initialMessages.map((msg, index) => ({
                    id: msg.id ?? `${persona.id}-handoff-${index}`,
                    role: msg.role ?? 'system',
                    content: msg.content ?? '',
                    timestamp: msg.timestamp ?? new Date().toISOString(),
                    mode: msg.mode,
                    sessionAudience: msg.sessionAudience,
                    capabilityActions: msg.capabilityActions,
                }))
        ));
        initialMessagesAppliedRef.current = true;
    }, [initialMessages, persona.id]);

    // SESSION_PERSIST: keep refs in sync for the synchronous unmount flush, which
    // runs in an empty-deps cleanup and would otherwise capture stale values.
    useEffect(() => {
        conversationUserIdRef.current = profile?.userId || 'guest';
    }, [profile]);

    useEffect(() => {
        profileLoadingRef.current = profileLoading;
    }, [profileLoading]);

    // SESSION_PERSIST: restore the saved conversation once per mount, AFTER the
    // profile resolves so we key on the real user id (hole 1: a null profile yields
    // a phantom 'undefined' namespace). Handoff-seed (initialMessages) takes
    // priority over a restored transcript, so if a handoff is present we skip
    // restore entirely and leave the seed effect above to populate the chat.
    useEffect(() => {
        if (conversationRestoredRef.current) {
            return;
        }
        if (profileLoading) {
            // Defer until the active user id is known; restoring under 'guest'
            // prematurely would cross-contaminate a real user's first paint.
            return;
        }
        conversationRestoredRef.current = true;

        if (Array.isArray(initialMessages) && initialMessages.length > 0) {
            return;
        }

        const userId = profile?.userId || 'guest';
        const restoredEnvelopeMessages = loadConversation(persona.id, userId);
        if (restoredEnvelopeMessages.length === 0) {
            return;
        }
        const restoredMessages = fromEnvelopeMessages(restoredEnvelopeMessages, persona.id);
        // Only restore into an empty transcript; never clobber an in-progress one.
        setMessages((prev) => (prev.length > 0 ? prev : restoredMessages));
        console.log(`[Sidebar:${persona.id}] Restored`, restoredMessages.length, 'conversation message(s) from local storage.');
    }, [profileLoading, profile, persona.id, initialMessages]);

    useEffect(() => {
        if (persona.id !== 'blinky' || profileLoading) {
            return;
        }
        const userId = profile?.userId || 'guest';
        const restoreKey = buildConversationKey(userId, persona.id);
        if (activePreviewRestoreKeyRef.current === restoreKey) {
            return;
        }
        activePreviewRestoreKeyRef.current = restoreKey;
        const livePreview = pendingActionRef.current?.preview
            && PREVIEW_ACTIVE_STATUSES.has(pendingActionRef.current.preview.status)
            ? pendingActionRef.current
            : null;
        // Profile resolution can finish after a fresh preview has already been
        // staged. Preserve that reviewed in-memory gate; the persistence effect
        // below will write it under the newly resolved profile key.
        if (livePreview) {
            return;
        }
        const restored = loadActivePreview(persona.id, userId);
        if (!restored?.preview || !PREVIEW_ACTIVE_STATUSES.has(restored.preview.status)) {
            pendingActionRef.current = null;
            setPendingAction(null);
            return;
        }
        const restoredCapabilityId = String(
            restored.preview.capabilityId || restored.capabilityId || ''
        ).trim();
        if (!BLINKY_PERSISTENT_PREVIEW_CAPABILITIES.has(restoredCapabilityId)) {
            saveActivePreview(persona.id, userId, null);
            pendingActionRef.current = null;
            setPendingAction(null);
            return;
        }
        const contractCompatible = isCompatibleBlinkyActionContract(
            restoredCapabilityId,
            restored.contractVersion
        );
        const refreshAction = contractCompatible ? normalizeBlinkyActionRequest({
            ...restored.preview.refreshAction,
            requestId: restored.preview.requestId || restored.requestId,
            capabilityId: restored.preview.capabilityId || restored.capabilityId,
            phase: 'preview',
        }) : null;
        const nextAction = {
            ...restored,
            payload: { ...(restored.payload || {}), previewId: null, preview_id: null },
            preview: {
                ...restored.preview,
                status: refreshAction ? 'expired' : 'blocked',
                previewId: null,
                expiresAt: null,
                summary: !contractCompatible
                    ? 'Preview blocked because it was created with a stale or incompatible Blinky action contract. Cancel it and request a new preview.'
                    : refreshAction
                    ? 'Refreshing the saved preview against current cabinet state.'
                    : 'The saved preview cannot be safely refreshed. Cancel it and request a new preview.',
                refreshAction,
                needsRefresh: Boolean(refreshAction),
            },
        };
        pendingActionRef.current = nextAction;
        setPendingAction(nextAction);
    }, [persona.id, profile, profileLoading]);

    useEffect(() => {
        if (persona.id !== 'blinky' || profileLoading) {
            return;
        }
        const userId = profile?.userId || 'guest';
        if (activePreviewRestoreKeyRef.current !== buildConversationKey(userId, persona.id)) {
            return;
        }
        const currentAction = pendingActionRef.current;
        const activePreview = currentAction?.preview
            && PREVIEW_ACTIVE_STATUSES.has(currentAction.preview.status)
            ? currentAction
            : null;
        saveActivePreview(persona.id, userId, activePreview);
    }, [pendingAction, persona.id, profile, profileLoading]);

    // SESSION_PERSIST: debounced save on every transcript change. Gated so it never
    // runs before restore (which would overwrite stored history with the empty
    // initial state) and never runs under an unresolved profile.
    useEffect(() => {
        if (profileLoading || !conversationRestoredRef.current) {
            return undefined;
        }
        const userId = profile?.userId || 'guest';
        if (conversationSaveTimerRef.current) {
            clearTimeout(conversationSaveTimerRef.current);
        }
        conversationSaveTimerRef.current = setTimeout(() => {
            conversationSaveTimerRef.current = null;
            saveConversation(persona.id, userId, toEnvelopeMessages(messagesRef.current));
        }, CONVERSATION_SAVE_DEBOUNCE_MS);

        return () => {
            if (conversationSaveTimerRef.current) {
                clearTimeout(conversationSaveTimerRef.current);
                conversationSaveTimerRef.current = null;
            }
        };
    }, [messages, profileLoading, profile, persona.id]);

    // SESSION_PERSIST: synchronous flush on unmount (hole 2). A trailing debounced
    // save fires AFTER the panel unmounts on a fast persona switch and is lost, so
    // the latest transcript is written synchronously here. Refs are read to avoid a
    // stale closure. Empty deps so this runs only on a real unmount.
    useEffect(() => () => {
        if (conversationSaveTimerRef.current) {
            clearTimeout(conversationSaveTimerRef.current);
            conversationSaveTimerRef.current = null;
        }
        if (!conversationRestoredRef.current || profileLoadingRef.current) {
            return;
        }
        saveConversation(persona.id, conversationUserIdRef.current, toEnvelopeMessages(messagesRef.current));
        // eslint-disable-next-line react-hooks/exhaustive-deps
    }, []);

    // SESSION_PERSIST: react to another window writing this persona's conversation
    // (hole 3). The persistent overlay and an expanded window share one
    // localStorage origin; a 'storage' event fires only in the OTHER document, so
    // there is no self-loop. Adopt the merged transcript only when it has strictly
    // more turns than ours, so a second window's newer turns appear here without
    // dropping our own (saveConversation already unions by turn signature).
    useEffect(() => {
        if (typeof window === 'undefined') {
            return undefined;
        }
        const handleExternalConversationChange = (event) => {
            if (profileLoadingRef.current) {
                return;
            }
            const userId = conversationUserIdRef.current;
            if (event.key !== buildConversationKey(userId, persona.id)) {
                return;
            }
            const externalEnvelopeMessages = loadConversation(persona.id, userId);
            const localTurnCount = toEnvelopeMessages(messagesRef.current).length;
            if (externalEnvelopeMessages.length > localTurnCount) {
                setMessages(fromEnvelopeMessages(externalEnvelopeMessages, persona.id));
            }
            if (persona.id === 'blinky') {
                const externalPreview = loadActivePreview(persona.id, userId);
                const externalCapabilityId = String(
                    externalPreview?.preview?.capabilityId || externalPreview?.capabilityId || ''
                ).trim();
                const supportedExternalPreview = BLINKY_PERSISTENT_PREVIEW_CAPABILITIES.has(
                    externalCapabilityId
                );
                if (externalPreview && !supportedExternalPreview) {
                    saveActivePreview(persona.id, userId, null);
                }
                const synchronizedPreview = supportedExternalPreview
                    && externalPreview?.preview
                    && PREVIEW_ACTIVE_STATUSES.has(externalPreview.preview.status)
                    ? {
                        ...externalPreview,
                        preview: {
                            ...externalPreview.preview,
                            // Only the window that restored the stale preview regenerates it.
                            needsRefresh: false,
                        },
                    }
                    : null;
                const localPreview = pendingActionRef.current?.preview
                    && PREVIEW_ACTIVE_STATUSES.has(pendingActionRef.current.preview.status)
                    ? pendingActionRef.current
                    : null;
                const localRequestId = localPreview?.preview?.requestId;
                const externalRequestId = synchronizedPreview?.preview?.requestId;
                // A second cabinet renderer can still be finishing a stale
                // conversation write when this window receives a ready preview.
                // Never let that empty or unrelated record dismiss the reviewed
                // local gate; only its explicit Confirm/Cancel lifecycle may do so.
                if (
                    localPreview
                    && (
                        !synchronizedPreview
                        || localRequestId !== externalRequestId
                    )
                ) {
                    return;
                }
                if (
                    JSON.stringify(synchronizedPreview)
                    !== JSON.stringify(pendingActionRef.current)
                ) {
                    pendingActionRef.current = synchronizedPreview;
                    setPendingAction(synchronizedPreview);
                }
            }
        };
        window.addEventListener('storage', handleExternalConversationChange);
        return () => window.removeEventListener('storage', handleExternalConversationChange);
        // eslint-disable-next-line react-hooks/exhaustive-deps
    }, [persona.id]);

    useEffect(() => {
        if (typeof isOpen !== 'undefined' && !isOpen) {
            if (wizRequiresCoordinator) {
                stopSidebarSpeech(WIZ_CHAT_SPEECH_OWNER);
                stopSidebarSpeech(WIZ_DIAGNOSIS_SPEECH_OWNER);
            } else {
                stopSidebarSpeech();
            }
            pendingAutoListenRef.current = false;
            setIsSpeaking(false);
        }
    }, [isOpen, stopSidebarSpeech, wizRequiresCoordinator]);

    useEffect(() => {
        if (!wizRequiresCoordinator) return undefined;
        return () => {
            stopSidebarSpeech(WIZ_CHAT_SPEECH_OWNER);
        };
    }, [stopSidebarSpeech, wizRequiresCoordinator]);

    useEffect(() => {
        if (persona.id !== 'blinky' || typeof window === 'undefined') {
            return undefined;
        }
        const handleSpeakingLightError = (event) => {
            const message = readableActionError(
                event?.detail,
                'Commercial LEDBlinky rejected the speaking-light effect.'
            );
            const now = Date.now();
            const previous = lastSpeakingLightErrorRef.current;
            if (previous.message === message && now - previous.at < 5000) {
                return;
            }
            lastSpeakingLightErrorRef.current = { message, at: now };
            addMessage(`Speaking light unavailable: ${message}`, 'system');
        };
        window.addEventListener('aa:blinky-effect-error', handleSpeakingLightError);
        return () => window.removeEventListener('aa:blinky-effect-error', handleSpeakingLightError);
    }, [addMessage, persona.id]);

    const handleTimeout = useCallback(() => {
        addMessage('Diagnosis mode timed out.', 'system');
    }, [addMessage]);

    const diagnosisContextAssemblerRef = useRef(contextAssembler);
    diagnosisContextAssemblerRef.current = contextAssembler;
    const diagnosisContextAssembler = useCallback((...args) => {
        const assembler = diagnosisContextAssemblerRef.current;
        return typeof assembler === 'function' ? assembler(...args) : null;
    }, []);

    const diag = useDiagnosisMode({
        panelId: persona.id,
        contextAssembler: diagnosisContextAssembler,
        chips: persona.chips ?? [],
        voiceId: persona.voiceId ?? null,
        voiceProfile: persona.voiceProfile ?? null,
        buildGreeting: persona.buildGreeting ?? null,
        exitMessage: persona.exitMessage ?? null,
        // diagPermanent is the behavior flag; this component owns whether a
        // user-facing DiagnosisToggle is rendered in the header.
        forcedActive: Boolean(persona.diagPermanent),
        ttsSpeak: speakDiagnosisText,
        ttsStop: stopDiagnosisSpeech,
        onTimeout: handleTimeout,
        // DIAG_GREETING: post the spoken greeting into the visible chat history so
        // the mode transition is explicit to the user, not just spoken over TTS.
        // addMessage is stable ([] deps) so this does not cause enterDiagMode churn.
        onGreeting: addMessage,
    });

    useEffect(() => {
        if (!preferFreshContext || !diag.diagMode) return;
        void diag.refreshContext?.();
    }, [diag.diagMode, diag.refreshContext, preferFreshContext]);

    const handleDefaultVoiceTranscript = useCallback((text) => {
        const transcript = String(text || '').trim();
        if (!transcript) return;

        diag.resetInteraction?.();
        sendMessageRef.current?.(transcript, { turnMode: 'voice' });
    }, [diag.resetInteraction]);

    const handleDefaultVoiceNoAudio = useCallback(() => {
        addMessage(`${persona.name} did not hear speech. Try again closer to the mic.`, 'system');
    }, [addMessage, persona.name]);

    const defaultMic = useGemSpeech({
        panelName: persona.id || 'engineering-bay',
        autoStopEnabled: true,
        onTranscript: handleDefaultVoiceTranscript,
        onNoAudio: handleDefaultVoiceNoAudio,
    });

    // F-10: surface the current turn mode ('chat' | 'voice') to the host panel so
    // panel-owned writes (mapping apply/reset, config lanes) can send the real
    // x-turn-mode header instead of a hardcoded 'chat'. Optional: personas that do
    // not pass onModeChange are unaffected.
    useEffect(() => {
        if (typeof onModeChange !== 'function') return;
        onModeChange(normalizeSidebarMode((diag.diagMode || persona.diagPermanent) ? 'voice' : 'chat'));
    }, [onModeChange, diag.diagMode, persona.diagPermanent]);

    useEffect(() => {
        if (!diagnosticControlsRef) return undefined;
        diagnosticControlsRef.current = {
            enter: diag.enterDiagMode,
            exit: diag.exitDiagMode,
            toggle: diag.toggleDiagMode,
            refresh: diag.refreshContext,
            isActive: () => diagModeRef.current,
        };
        return () => {
            if (diagnosticControlsRef.current?.enter === diag.enterDiagMode) {
                diagnosticControlsRef.current = null;
            }
        };
    }, [diagnosticControlsRef, diag.enterDiagMode, diag.exitDiagMode, diag.toggleDiagMode, diag.refreshContext]);

    useEffect(() => {
        bottomRef.current?.scrollIntoView({ behavior: 'smooth', block: 'nearest' });
    }, [messages, loading, isSpeaking]);

    const activeProfileName = (profile?.displayName || '').trim() || 'Guest';
    const activeProfileId = (profile?.userId || '').trim() || 'guest';
    const activePlayerPosition = profile?.preferences?.playerPosition || null;

    const stageBlinkyPreview = useCallback(async (
        capabilityAction,
        { mode = 'chat', sessionAudience = 'customer', replace = false } = {}
    ) => {
        const requestedCapabilityId = String(
            capabilityAction?.capabilityId || capabilityAction?.capability_id || ''
        ).trim();
        if (BLINKY_RETIRED_PREVIEW_CAPABILITIES.has(requestedCapabilityId)) {
            addMessage(
                'Browser-local design saving is retired. Ask Blinky to prepare a commercial LEDBlinky preview.',
                'assistant',
                { previewEvent: true }
            );
            return null;
        }
        const safeAction = normalizeBlinkyActionRequest({
            ...capabilityAction,
            phase: 'preview',
        });
        if (!safeAction) {
            throw new Error('Blocked: the saved preview request is invalid or no longer supported.');
        }
        const existing = pendingActionRef.current;
        if (
            !replace
            && existing?.preview
            && PREVIEW_ACTIVE_STATUSES.has(existing.preview.status)
            && existing.preview.requestId !== safeAction.requestId
        ) {
            addMessage(
                'Preview blocked: apply or cancel the visible preview before proposing another lighting change.',
                'assistant',
                { previewEvent: true }
            );
            return null;
        }

        const previewingAction = {
            ...safeAction,
            mode,
            sessionAudience,
            preview: {
                status: 'previewing',
                requestId: safeAction.requestId,
                capabilityId: safeAction.capabilityId,
                summary: `Preparing preview: ${safeAction.title || safeAction.display}`,
                previewId: null,
                expiresAt: null,
                blockers: [],
                affectedTargets: [],
                refreshAction: {
                    ...safeAction,
                    action: 'preview',
                    phase: 'preview',
                },
            },
        };
        pendingActionRef.current = previewingAction;
        setPendingAction(previewingAction);
        addMessage(previewingAction.preview.summary, 'assistant', { previewEvent: true });

        if (typeof onCapabilityAction !== 'function') {
            const message = 'This preview capability is not wired for the Blinky panel.';
            const failed = {
                ...previewingAction,
                preview: {
                    ...previewingAction.preview,
                    status: 'error',
                    summary: message,
                    error: message,
                },
            };
            pendingActionRef.current = failed;
            setPendingAction(failed);
            addMessage(`Preview failed: ${message}`, 'assistant', { previewEvent: true });
            return failed;
        }

        try {
            const result = await onCapabilityAction(safeAction, { mode, sessionAudience });
            if (!result?.pendingAction?.preview) {
                throw new Error('The preview service returned no reviewable preview card.');
            }
            const readyAction = {
                ...result.pendingAction,
                mode,
                sessionAudience,
            };
            pendingActionRef.current = readyAction;
            setPendingAction(readyAction);
            addMessage(
                result.message || readyAction.preview.summary || 'Preview ready for review.',
                'assistant',
                { previewEvent: true }
            );
            return readyAction;
        } catch (error) {
            const message = readableActionError(error);
            const failed = {
                ...previewingAction,
                preview: {
                    ...previewingAction.preview,
                    status: 'error',
                    summary: message,
                    error: message,
                },
            };
            pendingActionRef.current = failed;
            setPendingAction(failed);
            addMessage(`Preview failed: ${message}`, 'assistant', { previewEvent: true });
            return failed;
        }
    }, [addMessage, onCapabilityAction]);

    const sendMessage = useCallback(async (text, options = {}) => {
        const trimmed = (text ?? '').trim();
        if (!trimmed || loading || executeLoading) return;
        const turnMode = normalizeSidebarMode(
            options?.turnMode || ((diag.diagMode || persona.diagPermanent) ? 'voice' : 'chat')
        );
        const sessionAudience = sessionAudienceRef.current;
        const turnTimestamp = new Date().toISOString();
        const turnId = `${persona.id}-${turnTimestamp}-${Math.random().toString(36).slice(2, 8)}`;
        const normalizedVoiceCommand = normalizeVoiceCommand(trimmed);
        const pendingProofRecord = (
            persona.id === 'blinky'
            && turnMode === 'voice'
            && pendingAction
            && isPanelCapabilityAction(pendingAction)
            && pendingAction.capabilityId === 'led.diagnostic_proof.record'
        );
        const proofObservedResult = pendingProofRecord
            ? resolveBlinkyProofObservedResult(normalizedVoiceCommand)
            : null;

        if (pendingProofRecord && proofObservedResult) {
            stopSidebarSpeech();
            setIsSpeaking(false);
            pendingAutoListenRef.current = false;
            setInput('');
            diag.resetInteraction?.();
            addMessage(trimmed, 'user', {
                turnId,
                mode: turnMode,
                sessionAudience,
                timestamp: turnTimestamp,
            });

            if (typeof onCapabilityAction !== 'function') {
                addMessage('Blocked: This capability action is not wired for this panel.', 'system');
                setPendingAction(null);
                return;
            }

            setExecuteLoading(true);
            try {
                const proofAction = {
                    ...pendingAction,
                    mode: turnMode,
                    sessionAudience,
                    payload: {
                        ...(pendingAction.payload || {}),
                        observedResult: proofObservedResult,
                        spokenPhrase: trimmed,
                    },
                };
                const result = await onCapabilityAction(proofAction, {
                    mode: turnMode,
                    sessionAudience,
                });
                if (result?.message) {
                    addMessage(result.message, result.role || 'system');
                    const ttsOpts = getPersonaTtsOptions(persona);
                    try {
                        await speakSidebarText(result.message, {
                            owner: WIZ_CHAT_SPEECH_OWNER,
                            ttsOptions: ttsOpts,
                        });
                    } catch {
                        console.warn('[EngineeringBaySidebar] Voice playback unavailable.');
                    }
                } else {
                    addMessage('OK: LED proof result recorded.', 'system');
                }
                setPendingAction(null);
            } catch (err) {
                addMessage(`Error: Execute failed: ${readableActionError(err)}`, 'system');
            } finally {
                setExecuteLoading(false);
                if (diagModeRef.current) pendingAutoListenRef.current = true;
            }
            return;
        }

        const isBlinkyPendingCommand = (
            persona.id === 'blinky'
            && pendingAction
            && isPanelCapabilityAction(pendingAction)
            && (
                (
                    turnMode === 'voice'
                    && (
                        BLINKY_CONFIRM_PHRASES.has(normalizedVoiceCommand)
                        || BLINKY_CANCEL_PHRASES.has(normalizedVoiceCommand)
                    )
                )
                || (
                    allowTypedPreviewCancel
                    && turnMode === 'chat'
                    && Boolean(pendingAction.preview)
                    && BLINKY_CANCEL_PHRASES.has(normalizedVoiceCommand)
                )
            )
        );
        if (isBlinkyPendingCommand) {
            stopSidebarSpeech();
            setIsSpeaking(false);
            pendingAutoListenRef.current = false;
            setInput('');
            diag.resetInteraction?.();
            addMessage(trimmed, 'user', {
                turnId,
                mode: turnMode,
                sessionAudience,
                timestamp: turnTimestamp,
            });

            if (BLINKY_CANCEL_PHRASES.has(normalizedVoiceCommand)) {
                if (pendingAction?.preview) {
                    addMessage(
                        `Cancelled preview: ${pendingAction.preview.summary || pendingAction.display}`,
                        'assistant',
                        { previewEvent: true }
                    );
                } else {
                    addMessage('Cancelled.', 'system');
                }
                pendingActionRef.current = null;
                setPendingAction(null);
                if (diagModeRef.current) pendingAutoListenRef.current = true;
                return;
            }

            if (typeof onCapabilityAction !== 'function') {
                addMessage('Blocked: This capability action is not wired for this panel.', 'system');
                setPendingAction(null);
                return;
            }

            setExecuteLoading(true);
            const applyingAction = pendingAction?.preview
                ? {
                    ...pendingAction,
                    preview: {
                        ...pendingAction.preview,
                        status: 'applying',
                    },
                }
                : pendingAction;
            if (pendingAction?.preview) {
                pendingActionRef.current = applyingAction;
                setPendingAction(applyingAction);
            }
            try {
                const confirmedAction = {
                    ...pendingAction,
                    mode: turnMode,
                    sessionAudience,
                    voiceConfirmed: true,
                };
                const result = await onCapabilityAction(confirmedAction, {
                    mode: turnMode,
                    sessionAudience,
                    confirmed: true,
                    voiceConfirmed: true,
                });
                if (result?.message) {
                    addMessage(
                        result.message,
                        pendingAction?.preview ? 'assistant' : (result.role || 'system'),
                        { previewEvent: Boolean(pendingAction?.preview) }
                    );
                } else {
                    addMessage(`OK: ${confirmedAction.display || confirmedAction.description || 'Capability action completed.'}`, 'system');
                }
                if (result?.pendingAction && isPanelCapabilityAction(result.pendingAction)) {
                    const nextAction = {
                        ...result.pendingAction,
                        mode: turnMode,
                        sessionAudience,
                    };
                    pendingActionRef.current = nextAction;
                    setPendingAction(nextAction);
                } else {
                    pendingActionRef.current = null;
                    setPendingAction(null);
                }
            } catch (err) {
                const message = readableActionError(err, 'The lighting change could not be applied.');
                if (pendingAction?.preview) {
                    const failed = {
                        ...pendingAction,
                        payload: {
                            ...(pendingAction.payload || {}),
                            previewId: null,
                            preview_id: null,
                        },
                        preview: {
                            ...pendingAction.preview,
                            status: 'error',
                            previewId: null,
                            expiresAt: null,
                            summary: message,
                            error: message,
                        },
                    };
                    pendingActionRef.current = failed;
                    setPendingAction(failed);
                    addMessage(`Apply failed: ${message}`, 'assistant', { previewEvent: true });
                } else {
                    addMessage(`Error: Execute failed: ${message}`, 'system');
                }
            } finally {
                setExecuteLoading(false);
                if (diagModeRef.current) pendingAutoListenRef.current = true;
            }
            return;
        }

        if (pendingAction && !pendingAction.preview) {
            pendingActionRef.current = null;
            setPendingAction(null);
        }

        stopSidebarSpeech();
        setIsSpeaking(false);
        pendingAutoListenRef.current = false;

        setInput('');
        diag.resetInteraction?.();
        addMessage(trimmed, 'user', {
            turnId,
            mode: turnMode,
            sessionAudience,
            timestamp: turnTimestamp,
        });

        if (typeof options?.assistantReply === 'string' && options.assistantReply.trim()) {
            const assistantReply = options.assistantReply.trim();
            addMessage(assistantReply, 'assistant', {
                mode: turnMode,
                sessionAudience,
                timestamp: new Date().toISOString(),
            });
            const ttsOpts = getPersonaTtsOptions(persona);
            try {
                await speakSidebarText(assistantReply, {
                    owner: WIZ_CHAT_SPEECH_OWNER,
                    ttsOptions: ttsOpts,
                });
            } catch {
                console.warn('[EngineeringBaySidebar] Voice playback unavailable.');
            }
            return;
        }

        setLoading(true);

        const history = messagesRef.current
            .filter(m => m.role === 'user' || m.role === 'assistant')
            .slice(-10)
            .map(m => ({
                turnId: String(m.id),
                role: m.role,
                content: m.content,
                mode: normalizeSidebarMode(m.mode, 'chat'),
                sessionAudience: normalizeSessionAudience(m.sessionAudience, sessionAudience),
                timestamp: m.timestamp,
                ...(Array.isArray(m.capabilityActions) ? { capabilityActions: m.capabilityActions } : {}),
            }));

        try {
            let extraContext = preferFreshContext ? null : (diag.context ?? null);
            if (!extraContext && contextAssembler) {
                try {
                    extraContext = await contextAssembler({
                        mode: turnMode,
                        sessionAudience,
                        history,
                    });
                } catch {
                    extraContext = null;
                }
            }

            const profileContext = {
                activeProfile: {
                    displayName: activeProfileName,
                    userId: activeProfileId,
                    initials: profile?.initials || '',
                    consent: !!profile?.consent,
                    playerPosition: activePlayerPosition,
                    preferences: profile?.preferences || {},
                }
            };

            extraContext = extraContext
                ? { ...extraContext, ...profileContext }
                : profileContext;
            extraContext = {
                ...extraContext,
                sessionAudience,
                conversation: {
                    ...(extraContext?.conversation || {}),
                    mode: turnMode,
                    sessionAudience,
                    recentTurns: history,
                    currentTurn: {
                        turnId,
                        mode: turnMode,
                        sessionAudience,
                        timestamp: turnTimestamp,
                        role: 'user',
                        content: trimmed,
                    },
                },
            };

            const chatResult = await engineeringBayChat({
                persona,
                panelLabel: persona.name || persona.id,
                message: trimmed,
                history,
                isDiagnosisMode: diag.diagMode || persona.diagPermanent,
                turnMode,
                sessionAudience,
                extraContext,
            });
            const reply = chatResult?.reply || '';
            const responseContractVersion = Number(chatResult?.action_contract_version);
            const responseCapabilityId = String(
                chatResult?.action_request?.capability_id
                || chatResult?.action_request?.capabilityId
                || chatResult?.action_error?.capability_id
                || ''
            ).trim();
            const responseCapabilityRetired = (
                persona.id === 'blinky'
                && BLINKY_RETIRED_PREVIEW_CAPABILITIES.has(responseCapabilityId)
            );
            const contractCompatible = persona.id !== 'blinky'
                || (
                    responseCapabilityId
                        ? isCompatibleBlinkyActionContract(
                            responseCapabilityId,
                            responseContractVersion
                        )
                        : BLINKY_SUPPORTED_ACTION_CONTRACT_VERSIONS.has(responseContractVersion)
                );
            const structuredAction = persona.id === 'blinky'
                && contractCompatible
                && !responseCapabilityRetired
                ? normalizeBlinkyActionRequest({
                    ...chatResult?.action_request,
                    action_contract_version: responseContractVersion,
                })
                : null;
            const structuredError = persona.id === 'blinky'
                ? responseCapabilityRetired
                    ? null
                    : contractCompatible
                    ? chatResult?.action_error
                    : {
                        request_id: turnId,
                        code: 'action_contract_mismatch',
                        message: `Blinky action contract mismatch for ${responseCapabilityId || 'this response'} (backend ${Number.isFinite(responseContractVersion) ? responseContractVersion : 'missing'}). Apply is disabled until the cabinet app and backend are updated together.`,
                    }
                : null;
            const structuredActionBlockedByExisting = Boolean(
                structuredAction
                && pendingActionRef.current?.preview
                && PREVIEW_ACTIVE_STATUSES.has(pendingActionRef.current.preview.status)
                && pendingActionRef.current.preview.requestId !== structuredAction.requestId
            );

            const { action, cleanText } = persona.id === 'blinky'
                ? { action: null, cleanText: contractCompatible ? reply : '' }
                : parseActionBlock(reply);
            if (responseCapabilityRetired) {
                addMessage(
                    'Browser-local design saving is retired. Ask Blinky to prepare a commercial LEDBlinky preview.',
                    'assistant',
                    { previewEvent: true }
                );
            } else if (cleanText && !structuredActionBlockedByExisting) {
                addMessage(cleanText, 'assistant', {
                    mode: turnMode,
                    sessionAudience,
                    capabilityActions: action ? [action] : undefined,
                });
            }
            const isPurePreferencePreviewReply = (
                structuredAction?.capabilityId === 'led.design.commercial.publish'
                || structuredError?.capability_id === 'led.design.commercial.publish'
            );
            let suppressCleanTextSpeech = isPurePreferencePreviewReply || responseCapabilityRetired;
            if (structuredError) {
                const message = readableActionError(structuredError, 'Blinky could not prepare that preview.');
                const existingPreview = pendingActionRef.current?.preview;
                if (
                    existingPreview
                    && PREVIEW_ACTIVE_STATUSES.has(existingPreview.status)
                    && existingPreview.requestId !== structuredError.request_id
                ) {
                    addMessage(
                        `Preview blocked: ${message} The existing preview remains available.`,
                        'assistant',
                        { previewEvent: true }
                    );
                } else {
                const blockedAction = {
                    type: 'blinky_capability_action',
                    requestId: structuredError.request_id || turnId,
                    capabilityId: structuredError.capability_id || 'led.preview.blocked',
                    action: 'preview',
                    display: 'Preview blocked',
                    mode: turnMode,
                    sessionAudience,
                    payload: {},
                    preview: {
                        status: 'blocked',
                        requestId: structuredError.request_id || turnId,
                        capabilityId: structuredError.capability_id || null,
                        summary: message,
                        previewId: null,
                        expiresAt: null,
                        blockers: [message],
                        affectedTargets: [],
                        refreshAction: null,
                    },
                };
                pendingActionRef.current = blockedAction;
                setPendingAction(blockedAction);
                addMessage(`Preview blocked: ${message}`, 'assistant', { previewEvent: true });
                }
            } else if (structuredAction) {
                await stageBlinkyPreview(structuredAction, {
                    mode: turnMode,
                    sessionAudience,
                });
            } else if (action) {
                const actionVerdict = typeof actionFilter === 'function'
                    ? actionFilter(action, { mode: turnMode, sessionAudience })
                    : { ok: true };
                if (actionVerdict?.ok === false) {
                    addMessage(actionVerdict.message || 'Action belongs in another panel and was not queued.', 'system');
                } else {
                    const capabilityAction = {
                        ...(actionVerdict?.action || action),
                        mode: turnMode,
                        sessionAudience,
                    };
                    const shouldAutoExecute = (
                        typeof autoExecuteCapabilityAction === 'function'
                        && autoExecuteCapabilityAction(capabilityAction, { mode: turnMode, sessionAudience }) === true
                    );

                    if (shouldAutoExecute && typeof onCapabilityAction === 'function') {
                        try {
                            const result = await onCapabilityAction(capabilityAction, {
                                mode: turnMode,
                                sessionAudience,
                            });
                            if (result?.message) {
                                addMessage(result.message, result.role || 'system');
                            } else {
                                addMessage(`OK: ${capabilityAction.display || capabilityAction.description || 'Capability action completed.'}`, 'system');
                            }
                            if (result?.pendingAction && isPanelCapabilityAction(result.pendingAction)) {
                                const nextAction = {
                                    ...result.pendingAction,
                                    mode: turnMode,
                                    sessionAudience,
                                };
                                pendingActionRef.current = nextAction;
                                setPendingAction(nextAction);
                            }
                            suppressCleanTextSpeech = result?.suppressAssistantSpeech === true;
                        } catch (err) {
                            addMessage(`Error: Execute failed: ${readableActionError(err)}`, 'system');
                        }
                    } else {
                        pendingActionRef.current = capabilityAction;
                        setPendingAction(capabilityAction);
                    }
                }
            }

            setLoading(false);

            const ttsOpts = getPersonaTtsOptions(persona);

            if (cleanText?.trim() && !suppressCleanTextSpeech && !structuredActionBlockedByExisting) {
                try {
                    await speakSidebarText(cleanText, {
                        owner: WIZ_CHAT_SPEECH_OWNER,
                        ttsOptions: ttsOpts,
                    });
                } catch {
                    console.warn('[EngineeringBaySidebar] Voice playback unavailable.');
                }
            }

            if (diagModeRef.current) {
                pendingAutoListenRef.current = true;
            }
        } catch (err) {
            setLoading(false);
            const message = readableActionError(err, `${persona.name} is unreachable.`);
            if (persona.id === 'blinky' && !pendingActionRef.current?.preview) {
                const failedAction = {
                    type: 'blinky_capability_action',
                    requestId: turnId,
                    capabilityId: 'led.preview.unavailable',
                    action: 'preview',
                    display: 'Preview unavailable',
                    mode: turnMode,
                    sessionAudience,
                    payload: {},
                    preview: {
                        status: 'error',
                        requestId: turnId,
                        capabilityId: null,
                        summary: message,
                        previewId: null,
                        expiresAt: null,
                        blockers: [],
                        affectedTargets: [],
                        refreshAction: null,
                        error: message,
                    },
                };
                pendingActionRef.current = failedAction;
                setPendingAction(failedAction);
                addMessage(`Preview failed: ${message}`, 'assistant', { previewEvent: true });
            } else {
                addMessage(`Error: ${message}`, 'system');
            }
        }
    }, [
        loading,
        executeLoading,
        diag,
        addMessage,
        persona,
        contextAssembler,
        preferFreshContext,
        actionFilter,
        autoExecuteCapabilityAction,
        onCapabilityAction,
        allowTypedPreviewCancel,
        stageBlinkyPreview,
        speakSidebarText,
        stopSidebarSpeech,
        pendingAction,
        activeProfileName,
        activeProfileId,
        activePlayerPosition,
        profile
    ]);

    useEffect(() => { sendMessageRef.current = sendMessage; }, [sendMessage]);
    // SEND_BRIDGE: parent mic transcripts, chip clicks, and Enter key submits all
    // route through sendMessage. Pass onSendRef only when a host panel needs to
    // hand an external transcript into this canonical sidebar conversation path.
    useEffect(() => { if (onSendRef) onSendRef.current = sendMessage; }, [sendMessage, onSendRef]);

    const handleExecuteAction = useCallback(async (action) => {
        if (persona.id === 'wiz' && diagModeRef.current) {
            addMessage('Blocked: Switch to regular chat before executing Wiz configuration actions.', 'system');
            setPendingAction(null);
            return;
        }

        const panelCapabilityAction = isPanelCapabilityAction(action);

        if (panelCapabilityAction) {
            if (typeof onCapabilityAction !== 'function') {
                addMessage('Blocked: This capability action is not wired for this panel.', 'system');
                setPendingAction(null);
                throw new Error('This capability action is not wired for this panel.');
            }

            setExecuteLoading(true);
            const applyingAction = action?.preview
                ? {
                    ...action,
                    preview: {
                        ...action.preview,
                        status: 'applying',
                    },
                }
                : action;
            if (action?.preview) {
                pendingActionRef.current = applyingAction;
                setPendingAction(applyingAction);
            }
            try {
                const actionMode = normalizeSidebarMode(action.mode, diagModeRef.current ? 'voice' : 'chat');
                const voiceConfirmed = actionMode === 'voice';
                const result = await onCapabilityAction(action, {
                    mode: actionMode,
                    sessionAudience: sessionAudienceRef.current,
                    confirmed: voiceConfirmed,
                    voiceConfirmed,
                });
                if (result?.message) {
                    addMessage(
                        result.message,
                        action?.preview ? 'assistant' : (result.role || 'system'),
                        { previewEvent: Boolean(action?.preview) }
                    );
                } else {
                    addMessage(`OK: ${action.display || action.description || 'Capability action completed.'}`, 'system');
                }
                if (result?.pendingAction && isPanelCapabilityAction(result.pendingAction)) {
                    const nextAction = {
                        ...result.pendingAction,
                        mode: actionMode,
                        sessionAudience: sessionAudienceRef.current,
                    };
                    pendingActionRef.current = nextAction;
                    setPendingAction(nextAction);
                } else {
                    pendingActionRef.current = null;
                    setPendingAction(null);
                }
            } catch (err) {
                const message = readableActionError(err, 'The lighting change could not be applied.');
                if (action?.preview) {
                    const failed = {
                        ...action,
                        payload: {
                            ...(action.payload || {}),
                            previewId: null,
                            preview_id: null,
                        },
                        preview: {
                            ...action.preview,
                            status: 'error',
                            previewId: null,
                            expiresAt: null,
                            summary: message,
                            error: message,
                        },
                    };
                    pendingActionRef.current = failed;
                    setPendingAction(failed);
                    addMessage(`Apply failed: ${message}`, 'assistant', { previewEvent: true });
                } else {
                    addMessage(`Error: Execute failed: ${message}`, 'system');
                }
                throw new Error(message);
            } finally {
                setExecuteLoading(false);
            }
            return;
        }

        const verdict = validateActionEndpoint(action?.endpoint);
        if (!verdict.ok) {
            addMessage(`Blocked: ${verdict.reason}`, 'system');
            setPendingAction(null);
            return;
        }

        setExecuteLoading(true);
        try {
            const payload = action.payload ?? {};
            const actionScope = (
                verdict.pathname === '/api/local/console_wizard/auto-configure-all'
                || verdict.pathname === '/api/local/console_wizard/generate-configs'
            ) && payload.dry_run !== false
                ? 'state'
                : verdict.scope;
            const res = await fetch(resolveGatewayEndpoint(verdict.endpoint), {
                method: 'POST',
                headers: buildStandardHeaders({
                    panel: persona.id,
                    scope: actionScope,
                    extraHeaders: { 'Content-Type': 'application/json' },
                }),
                body: JSON.stringify(payload),
            });
            if (!res.ok) {
                const err = await res.json().catch(() => ({ detail: res.statusText }));
                throw new Error(err.detail ?? 'Action failed');
            }
            addMessage(`OK: ${action.description ?? 'Fix applied.'}`, 'system');
            setPendingAction(null);
        } catch (err) {
            addMessage(`Error: Execute failed: ${readableActionError(err)}`, 'system');
        } finally {
            setExecuteLoading(false);
        }
    }, [addMessage, onCapabilityAction, persona.id]);

    const handleRetryPreview = useCallback(async () => {
        const current = pendingActionRef.current;
        const refreshAction = normalizeBlinkyActionRequest({
            ...current?.preview?.refreshAction,
            requestId: current?.preview?.requestId || current?.requestId,
            capabilityId: current?.preview?.capabilityId || current?.capabilityId,
            phase: 'preview',
        });
        if (!refreshAction) {
            throw new Error('This preview cannot be safely refreshed. Cancel it and request a new preview.');
        }
        await stageBlinkyPreview(refreshAction, {
            mode: current?.mode || 'chat',
            sessionAudience: current?.sessionAudience || sessionAudienceRef.current,
            replace: true,
        });
    }, [stageBlinkyPreview]);

    const handlePreviewRecovery = useCallback(async (recoveryAction) => {
        if (!recoveryAction || typeof onPreviewRecovery !== 'function') {
            throw new Error('This preview does not have an available recovery workflow.');
        }
        await onPreviewRecovery(recoveryAction, pendingActionRef.current);
        addMessage(
            recoveryAction.message || 'Opened the guided recovery workflow. The blocked preview remains available for Refresh Preview.',
            'assistant',
            { previewEvent: true }
        );
    }, [addMessage, onPreviewRecovery]);

    const handleCancelAction = useCallback(() => {
        if (pendingActionRef.current?.preview) {
            addMessage(
                `Cancelled preview: ${pendingActionRef.current.preview.summary || pendingActionRef.current.display}`,
                'assistant',
                { previewEvent: true }
            );
        } else {
            addMessage('Cancelled.', 'system');
        }
        pendingActionRef.current = null;
        setPendingAction(null);
    }, [addMessage]);

    useEffect(() => {
        if (persona.id !== 'blinky' || !pendingAction?.preview?.needsRefresh) {
            return;
        }
        handleRetryPreview();
    }, [handleRetryPreview, pendingAction, persona.id]);

    useEffect(() => {
        if (pendingAction?.preview?.status !== 'ready' || !pendingAction.preview.expiresAt) {
            return undefined;
        }
        const expire = () => {
            const current = pendingActionRef.current;
            if (current?.preview?.status !== 'ready') {
                return;
            }
            const expired = {
                ...current,
                payload: {
                    ...(current.payload || {}),
                    previewId: null,
                    preview_id: null,
                },
                preview: {
                    ...current.preview,
                    status: 'expired',
                    previewId: null,
                    expiresAt: null,
                    summary: 'This preview expired. Refresh it before applying.',
                },
            };
            pendingActionRef.current = expired;
            setPendingAction(expired);
            addMessage('Preview expired. Refresh it before applying.', 'assistant', { previewEvent: true });
        };
        const remaining = new Date(pendingAction.preview.expiresAt).getTime() - Date.now();
        if (!Number.isFinite(remaining) || remaining <= 0) {
            expire();
            return undefined;
        }
        const timer = window.setTimeout(expire, remaining);
        return () => window.clearTimeout(timer);
    }, [addMessage, pendingAction]);

    const handleKeyDown = useCallback((e) => {
        if (e.key === 'Enter' && !e.shiftKey) {
            e.preventDefault();
            sendMessage(input);
        }
    }, [input, sendMessage]);

    useEffect(() => {
        diagModeRef.current = diag.diagMode || persona.diagPermanent;
    }, [diag.diagMode, persona.diagPermanent]);

    useEffect(() => { setChipPage(0); }, [persona.id, diag.diagMode, diag.chips]);

    const isActive = diag.diagMode || persona.diagPermanent;
    const isControlled = typeof isOpen !== 'undefined';
    const isVisible = !isControlled || isOpen;

    useEffect(() => {
        if (typeof onDiagnosticModeChange === 'function') {
            onDiagnosticModeChange(Boolean(isActive));
        }
    }, [isActive, onDiagnosticModeChange]);

    useEffect(() => () => {
        if (typeof onDiagnosticModeChange === 'function') {
            onDiagnosticModeChange(false);
        }
    }, [onDiagnosticModeChange]);

    // MIC_SOURCE: the shared default is useGemSpeech over /ws/audio. Panels may
    // still pass their own useGemSpeech instance when they need panel-owned
    // transcript routing, but the sidebar no longer falls back to Web Speech.
    const activeMicHandlers = micHandlers || defaultMic;
    // Keep phase derived from the handler contract so panels do not mirror it.
    const effectiveMicPhase = deriveMicHandlersPhase(activeMicHandlers);
    const phaseIndicatesRecording = effectiveMicPhase === 'listening' || effectiveMicPhase === 'recording';
    const effectiveMicRecording = Boolean(
        activeMicHandlers?.isListening
        || activeMicHandlers?.isRecording
        || phaseIndicatesRecording
    );
    const effectiveMicWarning = activeMicHandlers?.warning || activeMicHandlers?.error || '';
    const effectiveStartListening = activeMicHandlers?.startListening || activeMicHandlers?.startRecording || null;
    const effectiveStopListening = activeMicHandlers?.stopListening || activeMicHandlers?.stopRecording || null;
    const effectiveToggleListening = activeMicHandlers?.onToggle || activeMicHandlers?.toggleMic || null;

    useEffect(() => {
        const warning = String(effectiveMicWarning || '').trim();
        if (!warning) {
            lastMicWarningRef.current = '';
            return;
        }
        if (lastMicWarningRef.current === warning) {
            return;
        }
        lastMicWarningRef.current = warning;
        addMessage(`Error: ${warning}`, 'system');
    }, [addMessage, effectiveMicWarning]);

    const startEffectiveMic = useCallback(() => {
        const start = effectiveStartListening || effectiveToggleListening;
        if (typeof start !== 'function') {
            addMessage('Error: Voice input is not wired for this panel.', 'system');
            return;
        }

        ensureQuietBeforeListen(activeMicHandlers, stopSidebarSpeech, `${persona.name || persona.id} voice input`);
        setIsSpeaking(false);
        pendingAutoListenRef.current = false;
        Promise.resolve(start()).catch((err) => {
            console.warn('[EngineeringBaySidebar] Failed to start voice input:', err);
            addMessage(`Error: ${err?.message || 'Voice input failed to start.'}`, 'system');
        });
    }, [activeMicHandlers, addMessage, effectiveStartListening, effectiveToggleListening, persona.id, persona.name, stopSidebarSpeech]);

    const stopEffectiveMic = useCallback(() => {
        const stop = effectiveStopListening || effectiveToggleListening;
        if (typeof stop !== 'function') {
            addMessage('Error: Voice input stop is not wired for this panel.', 'system');
            return;
        }

        pendingAutoListenRef.current = false;
        Promise.resolve(stop()).catch((err) => {
            console.warn('[EngineeringBaySidebar] Failed to stop voice input:', err);
            addMessage(`Error: ${err?.message || 'Voice input failed to stop.'}`, 'system');
        });
    }, [addMessage, effectiveStopListening, effectiveToggleListening]);

    useEffect(() => {
        if (typeof isOpen === 'undefined' || isOpen || !effectiveMicRecording) {
            return;
        }
        stopEffectiveMic();
    }, [effectiveMicRecording, isOpen, stopEffectiveMic]);

    useEffect(() => {
        const becameActive = isActive && !prevDiagActiveRef.current;
        const becameInactive = !isActive && prevDiagActiveRef.current;

        if (becameActive) {
            pendingAutoListenRef.current = true;
        }

        if (becameInactive) {
            pendingAutoListenRef.current = false;
            if (effectiveMicRecording) {
                stopEffectiveMic();
            }
        }

        prevDiagActiveRef.current = isActive;
    }, [effectiveMicRecording, isActive, stopEffectiveMic]);

    useEffect(() => {
        if (!isVisible || !isActive) return;
        if (!pendingAutoListenRef.current) return;
        if (loading || executeLoading || isSpeaking || effectiveMicRecording) return;

        pendingAutoListenRef.current = false;
        startEffectiveMic();
    }, [effectiveMicRecording, executeLoading, isActive, isSpeaking, isVisible, loading, startEffectiveMic]);

    const toggleVoiceInput = useCallback(() => {
        if (effectiveMicRecording) {
            stopEffectiveMic();
            return;
        }
        startEffectiveMic();
    }, [effectiveMicRecording, startEffectiveMic, stopEffectiveMic]);

    const sidebarClass = [
        'eb-sidebar',
        isActive ? 'eb-sidebar--active' : '',
        isControlled && !isOpen ? 'eb-sidebar--collapsed' : '',
        className,
    ].join(' ').trim();
    const cssVars = { '--eb-accent': persona.accentColor, '--eb-glow': persona.accentGlow };
    // DiagnosisToggle policy: show by default for Engineering Bay personas.
    // showDiagnosisToggle=false hides only the header control; diagPermanent
    // forces diagnosis mode active and hides the toggle because there is no
    // user-controlled chat/diagnosis switch to expose.
    const showDiagnosisToggle = persona.showDiagnosisToggle !== false && !persona.diagPermanent;

    const pillLabel = persona.diagLabel ?? (persona.diagPermanent ? 'SYS' : 'DIAG');
    const placeholder = isActive
        ? `${persona.name} DIAG - what needs fixing?`
        : `Ask ${persona.name}... (Enter to send)`;

    const micStartUnavailable = effectiveMicPhase === 'connecting'
        || (!effectiveStartListening && !effectiveToggleListening);
    const micButtonState = getMicButtonState({
        isRecording: effectiveMicRecording,
        isBusy: loading || executeLoading,
        isUnavailable: micStartUnavailable,
        busyReason: executeLoading ? 'Action running' : 'Panel is responding',
        unavailableReason: effectiveMicPhase === 'connecting'
            ? (effectiveMicWarning || 'Voice connecting')
            : 'Voice input is not wired',
    });

    const showScanner = loading || isSpeaking || effectiveMicRecording || isActive;
    const scannerLabel = loading
        ? (persona.scannerLabel ?? 'Scanning...')
        : effectiveMicRecording
            ? 'Listening...'
            : isSpeaking
                ? 'Speaking...'
                : 'Standby';

    const modeLabel = isActive ? `${pillLabel} mode` : 'Chat mode';
    const statusLabel = loading
        ? 'Thinking'
        : effectiveMicRecording
            ? 'Listening'
            : isSpeaking
                ? 'Speaking'
                : micButtonState.disabled && micButtonState.reason
                    ? micButtonState.reason
                    : 'Ready';

    const chips = Array.isArray(diag.chips) ? diag.chips : [];
    const chipPageCount = chips.length ? Math.ceil(chips.length / MAX_VISIBLE_DIAG_CHIPS) : 1;
    const chipStart = chipPage * MAX_VISIBLE_DIAG_CHIPS;
    const visibleChips = chips.slice(chipStart, chipStart + MAX_VISIBLE_DIAG_CHIPS);

    const showHandsFreeHint = isActive && !loading && !effectiveMicRecording && !isSpeaking;
    const showSendButton = !isActive;

    return (
        <aside className={sidebarClass} style={cssVars} aria-label={`${persona.name} AI Sidebar`}>
            <div className="eb-header">
                <div className="eb-header__title">
                    <span className="eb-header__icon">{persona.icon}</span>
                    <span>{persona.name}</span>
                    {persona.icon2 && <span className="eb-header__icon2">{persona.icon2}</span>}
                    {isActive && <span className="eb-header__pill">{pillLabel}</span>}
                </div>

                {showDiagnosisToggle && (
                    <DiagnosisToggle
                        active={diag.diagMode}
                        isTransitioning={diag.isTransitioning}
                        onToggle={diag.toggleDiagMode}
                        disabled={loading || executeLoading}
                        accentColor={persona.accentColor}
                    />
                )}

                {isControlled && onClose && (
                    <button
                        type="button"
                        className="eb-header__close"
                        onClick={onClose}
                        aria-label={`Close ${persona.name} chat`}
                        title="Close chat"
                    >X</button>
                )}
            </div>

            <ProfileBadge visible={persona.showProfileBadge !== false} />

            <div className="eb-mode-row">
                <span className={`eb-mode-row__pill ${isActive ? 'eb-mode-row__pill--diag' : ''}`}>{modeLabel}</span>
                <StatusLabel
                    value={statusLabel}
                    className={`eb-mode-row__status ${(loading || effectiveMicRecording || isSpeaking) ? 'eb-mode-row__status--live' : ''}`}
                />
            </div>

            {showHandsFreeHint && (
                <div className="eb-hf-hint">{ENGINEERING_BAY_HANDS_FREE_HINT}</div>
            )}

            <div className="eb-messages" role="log" aria-live="polite">
                {messages.length === 0 && (
                    <div className="eb-empty">
                        <span className="eb-empty__icon">{persona.icon}</span>
                        {persona.emptyHint ?? ENGINEERING_BAY_EMPTY_CHAT_PLACEHOLDER}
                    </div>
                )}

                {messages.map(msg => (
                    <MessageBubble key={msg.id} msg={msg} persona={persona} />
                ))}

                {showScanner && (
                    <div className={`eb-kitt ${(loading || effectiveMicRecording || isSpeaking) ? '' : 'eb-kitt--ambient'}`}
                        aria-label={`${persona.name} ${formatStatusLabel(statusLabel).toLowerCase()}`}>
                        <StatusLabel value={scannerLabel} className="eb-kitt__label" />
                        <div className="eb-kitt__track">
                            <div className="eb-kitt__orb" />
                        </div>
                    </div>
                )}

                <div ref={bottomRef} />
            </div>

            {pendingAction && (
                <div className="eb-preview-dock" aria-label="Active preview">
                    <ExecutionCard
                        proposal={pendingAction}
                        onExecute={() => handleExecuteAction(pendingAction)}
                        onCancel={handleCancelAction}
                        onRetry={handleRetryPreview}
                        onRecovery={handlePreviewRecovery}
                        loading={executeLoading}
                    />
                </div>
            )}

            {isActive && chips.length > 0 && !loading && !effectiveMicRecording && (
                <div className="eb-chipbar">
                    <ContextChips chips={visibleChips} onChipClick={sendMessage} disabled={loading || executeLoading} />
                    {chipPageCount > 1 && (
                        <button
                            type="button"
                            className="eb-chipbar__more"
                            onClick={() => setChipPage(prev => (prev + 1) % chipPageCount)}
                            disabled={loading || executeLoading}
                            aria-label="Show more quick prompts"
                        >
                            More {chipPage + 1}/{chipPageCount}
                        </button>
                    )}
                </div>
            )}

            {contextNotice && (
                <div className="eb-context-notice" role="status">
                    <span className="eb-context-notice__title">
                        {typeof contextNotice === 'string' ? contextNotice : contextNotice.title}
                    </span>
                    {typeof contextNotice !== 'string' && contextNotice.detail && (
                        <span className="eb-context-notice__detail">{contextNotice.detail}</span>
                    )}
                </div>
            )}

            <div className="eb-input-row">
                <textarea
                    ref={inputRef}
                    className="eb-input"
                    value={input}
                    onChange={e => { setInput(e.target.value); diag.resetInteraction?.(); }}
                    onKeyDown={handleKeyDown}
                    placeholder={placeholder}
                    rows={1}
                    disabled={loading || executeLoading}
                    aria-label="Chat input"
                />
                <button
                    type="button"
                    className={[
                        'eb-mic',
                        effectiveMicRecording ? 'eb-mic--recording' : '',
                        micButtonState.isBusy ? 'eb-mic--loading' : '',
                        micButtonState.isUnavailable ? 'eb-mic--unavailable' : '',
                    ].filter(Boolean).join(' ')}
                    onClick={toggleVoiceInput}
                    disabled={micButtonState.disabled}
                    aria-busy={micButtonState.ariaBusy}
                    title={micButtonState.title}
                    aria-label={micButtonState.ariaLabel}
                >
                    {micButtonState.label}
                </button>
                {showSendButton && (
                    <button
                        type="button"
                        className="eb-send"
                        onClick={() => sendMessage(input)}
                        disabled={loading || executeLoading || !input.trim()}
                        aria-label="Send message"
                    >Send</button>
                )}
            </div>
        </aside>
    );
}

export default EngineeringBaySidebar;
