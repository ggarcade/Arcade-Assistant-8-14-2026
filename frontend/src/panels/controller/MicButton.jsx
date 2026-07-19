/**
 * MicButton.jsx
 * ═══════════════════════════════════════════════════════════════════
 * Push-to-talk microphone button using server-side Whisper STT.
 *
 * ponytail: migrated from browser SpeechRecognition to server-side useGemSpeech for Electron compat
 *
 * Decision refs (diagnosis_mode_plan.md):
 *   Q3  — No always-on listening; mic is cold until pressed
 *   Q11 — PTT is the gate; TTS auto-disabled while mic is hot
 *
 * startRef — optional ref that the parent can call to programmatically
 *            start listening (used for hands-free diagnostic auto-resume).
 * autoMode — when true, single-click toggles listening on/off instead
 *            of requiring hold-to-speak.
 */

import React, { useCallback, useEffect } from 'react';
import useGemSpeech from '../../hooks/useGemSpeech';
import './MicButton.css';

// ponytail: confidence threshold removed — Whisper handles quality server-side;
// if needed later, filter in the onTranscript callback (Whisper doesn't expose per-result confidence the same way)

export function MicButton({ onTranscript, onListeningChange, disabled, stopTTS, startRef, autoMode = false }) {
    const {
        isRecording,
        error: micError,
        startRecording,
        stopRecording,
    } = useGemSpeech({
        onTranscript: (text) => {
            onTranscript?.(text.trim());
        },
        onError: (msg) => {
            console.warn('[MicButton] useGemSpeech error:', msg);
        },
    });

    // ── Notify parent of listening state changes ─────────────────────────────
    useEffect(() => {
        onListeningChange?.(isRecording);
    }, [isRecording, onListeningChange]);

    // ── Start listening ────────────────────────────────────────────────────────
    const startListening = useCallback(() => {
        if (isRecording) return;
        // Q11: disable TTS while mic is hot — prevents feedback loop
        try { stopTTS?.(); } catch { /* noop */ }
        startRecording();
    }, [isRecording, stopTTS, startRecording]);

    // ── Stop listening ─────────────────────────────────────────────────────────
    const stopListening = useCallback(() => {
        stopRecording();
    }, [stopRecording]);

    // ── Expose startListening to parent via ref ────────────────────────────────
    useEffect(() => {
        if (startRef) startRef.current = startListening;
    }, [startRef, startListening]);

    // ── Toggle handler for autoMode ────────────────────────────────────────────
    const handleClick = useCallback(() => {
        if (isRecording) {
            stopListening();
        } else {
            startListening();
        }
    }, [isRecording, startListening, stopListening]);

    return (
        <div className="mic-btn-wrap">
            <button
                type="button"
                className={`mic-btn ${isRecording ? 'mic-btn--hot' : ''}`}
                {...(autoMode
                    ? { onClick: handleClick }
                    : {
                        onMouseDown: startListening,
                        onMouseUp: stopListening,
                        onMouseLeave: isRecording ? stopListening : undefined,
                        onTouchStart: startListening,
                        onTouchEnd: stopListening,
                    }
                )}
                disabled={disabled}
                aria-label={isRecording ? 'Listening — release to send' : (autoMode ? 'Click to speak' : 'Hold to speak')}
                title={autoMode ? 'Click to speak — auto-listen mode' : 'Push-to-talk — hold while speaking'}
            >
                {/* Ripple rings while hot */}
                {isRecording && (
                    <>
                        <span className="mic-btn__ring mic-btn__ring--1" />
                        <span className="mic-btn__ring mic-btn__ring--2" />
                    </>
                )}
                <span className="mic-btn__icon" aria-hidden="true">
                    {isRecording ? '●' : '[MIC]'}
                </span>
            </button>

            {micError && (
                <span className="mic-btn__error" role="alert">{micError}</span>
            )}
        </div>
    );
}
