import { useState, useEffect, useRef, useCallback } from 'react';
import { speak, stopSpeaking } from '../services/ttsClient';
import { buildStandardHeaders } from '../utils/identity';

const CONTROLLER_BASE = '/api/local/controller';
const POLL_INTERVAL_MS = 200; // Poll backend every 200ms for captured keys

/**
 * Learn Wizard that POLLS the backend for captured inputs.
 * 
 * The backend uses pygame to detect XInput/gamepad inputs.
 * Frontend polls /learn-wizard/status to get captured keys.
 */
export function useLearnWizard({ voiceEnabled = true } = {}) {
    const [isActive, setIsActive] = useState(false);
    const [currentControl, setCurrentControl] = useState(null);
    const [displayName, setDisplayName] = useState('');
    const [currentIndex, setCurrentIndex] = useState(0);
    const [totalControls, setTotalControls] = useState(0);
    const [captures, setCaptures] = useState({});
    const [isComplete, setIsComplete] = useState(false);
    const [chuckPrompt, setChuckPrompt] = useState('');
    const [error, setError] = useState(null);
    const [isLoading, setIsLoading] = useState(false);
    const [lastDetectedKey, setLastDetectedKey] = useState(null);
    const [detectedMode, setDetectedMode] = useState(null);

    const mountedRef = useRef(false);
    const lastSpokenRef = useRef('');
    const speakTimeoutRef = useRef(null);
    const pollIntervalRef = useRef(null);
    const lastIndexRef = useRef(-1);
    const wizardHeaders = useCallback(
        (scope = 'state') => buildStandardHeaders({ panel: 'controller', scope }),
        []
    );

    useEffect(() => {
        mountedRef.current = true;
        return () => {
            mountedRef.current = false;
            if (speakTimeoutRef.current) clearTimeout(speakTimeoutRef.current);
            if (pollIntervalRef.current) clearInterval(pollIntervalRef.current);
        };
    }, []);

    // Debounced speech
    const speakOnce = useCallback((prompt) => {
        if (!voiceEnabled || !prompt) return;
        if (prompt.toLowerCase() === lastSpokenRef.current.toLowerCase()) return;

        if (speakTimeoutRef.current) clearTimeout(speakTimeoutRef.current);

        speakTimeoutRef.current = setTimeout(() => {
            lastSpokenRef.current = prompt;
            try { stopSpeaking(); } catch (e) { console.warn('[LearnWizard] stopSpeaking:', e) }
            speak(prompt, { voice_profile: 'chuck' }).catch(() => { });
        }, 150);
    }, [voiceEnabled]);

    /**
     * Poll the backend for wizard status.
     * The backend's pygame listener captures XInput gamepad inputs.
     */
    const pollStatus = useCallback(async () => {
        if (!isActive) return;

        try {
            const res = await fetch(`${CONTROLLER_BASE}/learn-wizard/status`, {
                headers: wizardHeaders('state')
            });

            if (!res.ok) return;

            const data = await res.json();
            console.log('[LearnWizard] Poll response:', data);
            if (!mountedRef.current) return;

            // Check for captured key from backend
            if (data.captured_key && data.captured_key !== lastDetectedKey) {
                console.log('[LearnWizard] Backend captured key:', data.captured_key);
                setLastDetectedKey(data.captured_key);
                setDetectedMode('gamepad'); // Backend uses pygame for gamepad

                // Auto-confirm and advance
                await confirmCapture();
            }

            // Check for completion
            if (data.status === 'complete') {
                setIsComplete(true);
                setCaptures(data.captures || {});
                speakOnce("All done! Click Save.");
            }

            // Check for wizard advancement (from backend auto-advance)
            if (data.current_index !== undefined && data.current_index !== lastIndexRef.current) {
                lastIndexRef.current = data.current_index;
                setCurrentIndex(data.current_index);
                setCurrentControl(data.current_control);
                setDisplayName(data.display_name || '');
                setCaptures(data.captures || {});
                setLastDetectedKey(null);

                // Only speak if we advanced to a new control (not initial load)
                if (data.current_index > 0 && data.status !== 'complete') {
                    const prompt = `Next: ${data.display_name}`;
                    setChuckPrompt(prompt);
                    speakOnce(prompt);
                }
            }

        } catch (err) {
            console.debug('[LearnWizard] Poll error:', err);
        }
    }, [isActive, lastDetectedKey, speakOnce]);

    /**
     * Confirm the captured key and advance to next control
     */
    const confirmCapture = useCallback(async () => {
        try {
            const res = await fetch(`${CONTROLLER_BASE}/learn-wizard/confirm`, {
                method: 'POST',
                headers: wizardHeaders('state')
            });

            if (!res.ok) return;

            const data = await res.json();
            if (!mountedRef.current) return;

            if (data.status === 'complete') {
                setIsComplete(true);
                setCaptures(data.captures || {});
                speakOnce("All done! Click Save.");
            } else {
                setCurrentControl(data.next_control || null);
                setDisplayName(data.display_name || '');
                setCurrentIndex(data.current_index || 0);
                setCaptures(data.captures || {});
                setLastDetectedKey(null);

                const prompt = data.chuck_prompt || `Got it! Next: ${data.display_name}`;
                setChuckPrompt(prompt);
                speakOnce(prompt);
            }
        } catch (err) {
            console.error('[LearnWizard] Confirm failed:', err);
        }
    }, [speakOnce, wizardHeaders]);

    // Start polling when wizard is active
    useEffect(() => {
        if (isActive && !isComplete) {
            console.log('[LearnWizard] Starting backend polling');
            pollIntervalRef.current = setInterval(pollStatus, POLL_INTERVAL_MS);
            return () => {
                console.log('[LearnWizard] Stopping backend polling');
                if (pollIntervalRef.current) {
                    clearInterval(pollIntervalRef.current);
                    pollIntervalRef.current = null;
                }
            };
        }
    }, [isActive, isComplete, pollStatus]);

    const startWizard = useCallback(async (options = {}) => {
        setIsLoading(true);
        setError(null);
        lastSpokenRef.current = '';
        lastIndexRef.current = -1;
        setCaptures({});
        setLastDetectedKey(null);
        setDetectedMode(null);

        try {
            const params = new URLSearchParams();
            if (options.player) params.set('player', options.player);
            if (options.players) params.set('players', options.players);
            if (options.buttons) params.set('buttons', options.buttons);
            params.set('auto_advance', 'true'); // Backend handles auto-advance now

            const url = `${CONTROLLER_BASE}/learn-wizard/start?${params.toString()}`;
            const res = await fetch(url, {
                method: 'POST',
                headers: wizardHeaders('state')
            });

            if (!res.ok) {
                const errData = await res.json().catch(() => ({}));
                throw new Error(errData.detail || 'Failed to start');
            }

            const data = await res.json();
            if (!mountedRef.current) return;

            setIsActive(true);
            setIsComplete(false);
            setCurrentControl(data.current_control || null);
            setDisplayName(data.display_name || '');
            setCurrentIndex(data.current_index || 0);
            setTotalControls(data.total_controls || 0);

            const prompt = data.chuck_prompt || `First: ${data.display_name}. Press it now!`;
            setChuckPrompt(prompt);
            speakOnce(prompt);
        } catch (err) {
            console.error('[LearnWizard] Start failed:', err);
            if (mountedRef.current) {
                setError(err.message);
                setIsActive(false);
            }
        } finally {
            if (mountedRef.current) setIsLoading(false);
        }
    }, [speakOnce, wizardHeaders]);

    const stopWizard = useCallback(async () => {
        try {
            await fetch(`${CONTROLLER_BASE}/learn-wizard/stop`, {
                method: 'POST',
                headers: wizardHeaders('state')
            });
        } catch (err) { console.warn('[LearnWizard]', err) }

        setIsActive(false);
        setIsComplete(false);
        setCurrentControl(null);
        setDisplayName('');
        setCaptures({});
        setChuckPrompt('');
        setError(null);
        setLastDetectedKey(null);
        setDetectedMode(null);
    }, [wizardHeaders]);

    const skipControl = useCallback(async () => {
        try {
            const res = await fetch(`${CONTROLLER_BASE}/learn-wizard/skip`, {
                method: 'POST',
                headers: wizardHeaders('state')
            });

            const data = await res.json();
            if (!mountedRef.current) return;

            if (data.status === 'complete') {
                setIsComplete(true);
                setCaptures(data.captures || {});
                speakOnce("All done! Click Save.");
            } else {
                setCurrentControl(data.next_control || null);
                setDisplayName(data.display_name || '');
                setCurrentIndex(prev => prev + 1);
                setLastDetectedKey(null);
                speakOnce(data.chuck_prompt || `Next: ${data.display_name}`);
            }
            setChuckPrompt(data.chuck_prompt || '');
        } catch (err) {
            setError(err.message);
        }
    }, [speakOnce, wizardHeaders]);

    const undoCapture = useCallback(async () => {
        try {
            const res = await fetch(`${CONTROLLER_BASE}/learn-wizard/undo`, {
                method: 'POST',
                headers: wizardHeaders('state')
            });

            const data = await res.json();
            if (!mountedRef.current) return;

            setIsComplete(false);
            setCurrentControl(data.current_control || null);
            setDisplayName(data.display_name || '');
            setCurrentIndex(data.current_index || 0);
            setCaptures(data.captures || {});
            setLastDetectedKey(null);

            const prompt = data.chuck_prompt || `Back to ${data.display_name}`;
            setChuckPrompt(prompt);
            speakOnce(prompt);
        } catch (err) {
            setError(err.message);
        }
    }, [speakOnce, wizardHeaders]);

    const saveWizard = useCallback(async () => {
        setIsLoading(true);
        try {
            const res = await fetch(`${CONTROLLER_BASE}/learn-wizard/save`, {
                method: 'POST',
                headers: wizardHeaders('config')
            });

            const data = await res.json();
            if (!mountedRef.current) return data;

            setIsActive(false);
            setIsComplete(false);
            speakOnce(data.chuck_prompt || 'Saved!');
            return data;
        } catch (err) {
            setError(err.message);
            throw err;
        } finally {
            setIsLoading(false);
        }
    }, [speakOnce, wizardHeaders]);

    const progressPercent = totalControls > 0 ? Math.round((currentIndex / totalControls) * 100) : 0;

    return {
        isActive,
        isComplete,
        isLoading,
        currentControl,
        displayName,
        currentIndex,
        totalControls,
        progressPercent,
        captures,
        chuckPrompt,
        error,
        lastDetectedKey,
        detectedMode,
        startWizard,
        stopWizard,
        skipControl,
        undoCapture,
        saveWizard,
    };
}

export default useLearnWizard;
