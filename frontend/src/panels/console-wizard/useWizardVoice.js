import { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import { speak as ttsSpeak, stopSpeaking as stopTTS } from '../../services/ttsClient';
import { buildGatewayWsIdentityUrl, generateCorrelationId } from '../../utils/network';

const arrayBufferToBase64 = (buffer) => {
  let binary = '';
  const bytes = new Uint8Array(buffer);
  for (let i = 0; i < bytes.byteLength; i += 1) {
    binary += String.fromCharCode(bytes[i]);
  }
  if (typeof window !== 'undefined' && typeof window.btoa === 'function') {
    return window.btoa(binary);
  }
  if (typeof Buffer !== 'undefined') {
    return Buffer.from(binary, 'binary').toString('base64');
  }
  throw new Error('No base64 encoder available');
};

/**
 * Helper to select the best supported audio format for MediaRecorder.
 * @returns {object|undefined} Options object with mimeType, or undefined.
 */
function pickRecorderOptions() {
  if (!window?.MediaRecorder) {
    return undefined;
  }
  if (typeof window.MediaRecorder.isTypeSupported !== 'function') {
    return undefined;
  }
  const preferred = ['audio/wav', 'audio/webm;codecs=opus', 'audio/webm', 'audio/ogg;codecs=opus'];
  const supported = preferred.find(type => window.MediaRecorder.isTypeSupported(type));
  return supported ? { mimeType: supported } : undefined;
}

const WIZ_VOICE_RECORDER_TIMESLICE_MS = 250;
const WIZ_VOICE_VAD_POLL_MS = 200;
// Wizard keeps a longer custom window because console setup prompts are often
// multi-step and users pause while naming emulator, controller, and target lane.
const WIZ_VOICE_MIN_CAPTURE_MS = 2500;
const WIZ_VOICE_SILENCE_DURATION_MS = 3500;
const WIZ_VOICE_HARD_STOP_MS = 20000;
const WIZ_VOICE_SILENCE_THRESHOLD = 0.006;
const WIZ_SPEECH_FAILURE_WARNING = 'Voice guidance is unavailable. Your controller and emulator settings were not affected.';
const WIZ_SPEECH_OUTCOMES = new Set([
  'spoken',
  'muted',
  'cancelled',
  'provider_failed',
  'playback_failed',
]);
const WIZ_SAFE_SPEECH_CODES = new Set([
  'TTS_AUDIO_NOT_PLAYABLE',
  'TTS_CANCELLED',
  'TTS_CIRCUIT_OPEN',
  'TTS_DUPLICATE_SUPPRESSED',
  'TTS_EMPTY_AUDIO',
  'TTS_EMPTY_TEXT',
  'TTS_INVALID_OUTCOME',
  'TTS_MUTED',
  'TTS_NOTHING_TO_REPLAY',
  'TTS_NOT_CONFIGURED',
  'TTS_PLAYBACK_FAILED',
  'TTS_PROVIDER_ERROR',
  'TTS_QUOTA_EXCEEDED',
  'TTS_SPOKEN',
  'TTS_STOP_FAILED',
  'TTS_UNEXPECTED_FAILURE',
  'TTS_UNKNOWN',
]);

function safeWizardSpeechCode(value, fallback) {
  const code = String(value || '').trim();
  return WIZ_SAFE_SPEECH_CODES.has(code) ? code : fallback;
}

function normalizeWizardSpeechOutcome(outcome) {
  if (!outcome || typeof outcome !== 'object' || !WIZ_SPEECH_OUTCOMES.has(outcome.status)) {
    return {
      status: 'provider_failed',
      code: 'TTS_INVALID_OUTCOME',
      message: 'Wiz voice guidance did not return a usable playback result',
    };
  }
  return {
    status: outcome.status,
    code: safeWizardSpeechCode(outcome.code, 'TTS_UNKNOWN'),
    message: String(outcome.message || 'Wiz voice guidance returned no detail'),
  };
}

function normalizeWizardSpeechRejection(error) {
  const code = safeWizardSpeechCode(error?.code, 'TTS_UNEXPECTED_FAILURE');
  const playbackFailure = code === 'TTS_PLAYBACK_FAILED' || code === 'TTS_AUDIO_NOT_PLAYABLE';
  return {
    status: playbackFailure ? 'playback_failed' : 'provider_failed',
    code,
    message: playbackFailure
      ? 'Wiz voice playback failed'
      : 'Wiz voice service failed',
  };
}

export function useWizardVoice({ wizSendRef, setChatOpen, setChatInitialMessages, showVoiceToast }) {
  const [isRecording, setIsRecording] = useState(false);
  const [isConnecting, setIsConnecting] = useState(false);
  const [wsConnected, setWsConnected] = useState(false);
  const [inputWarning, setInputWarning] = useState('');
  const [speechWarning, setSpeechWarning] = useState('');
  const [guidanceMuted, setGuidanceMuted] = useState(false);
  const [canReplay, setCanReplay] = useState(false);
  const [listeningLabel, setListeningLabel] = useState(false);

  // Voice recording refs
  const mediaRecorderRef = useRef(null);
  const mediaStreamRef = useRef(null);
  const wsRef = useRef(null);
  const chunkSequenceRef = useRef(0);
  const audioContextRef = useRef(null);
  const silenceCheckIntervalRef = useRef(null);
  const voiceHardStopTimerRef = useRef(null);
  const voiceStopSignalPendingRef = useRef(false);
  const pendingVoiceChunkPromisesRef = useRef(new Set());
  const speechGenerationRef = useRef(0);
  const activeSpeechRequestRef = useRef(null);
  const guidanceMutedRef = useRef(false);
  const lastReplayablePhraseRef = useRef('');

  const stopSpeaking = useCallback((owner, requestToken) => {
    const requestedOwner = owner ? String(owner) : null;
    if (requestedOwner) {
      const activeRequest = activeSpeechRequestRef.current;
      if (
        !requestToken
        || activeRequest?.owner !== requestedOwner
        || activeRequest?.requestToken !== requestToken
      ) {
        return false;
      }
    }
    speechGenerationRef.current += 1;
    activeSpeechRequestRef.current = null;
    try {
      stopTTS();
      return true;
    } catch (err) {
      console.warn('[ConsoleWizard] Failed to stop Wiz speech:', {
        code: safeWizardSpeechCode(err?.code, 'TTS_STOP_FAILED'),
      });
      return false;
    }
  }, []);

  const speakText = useCallback(
    async (text, options = {}) => {
      const phrase = String(text || '').trim();
      const owner = String(options.owner || 'wiz-chat');
      const requestToken = options.requestToken || Symbol(owner);
      const allowRapidRepeat = options.allowRapidRepeat === true;
      if (!phrase) {
        return {
          status: 'cancelled',
          code: 'TTS_EMPTY_TEXT',
          message: 'No narration text was provided',
        };
      }

      lastReplayablePhraseRef.current = phrase;
      setCanReplay(true);
      const generation = speechGenerationRef.current + 1;
      speechGenerationRef.current = generation;
      activeSpeechRequestRef.current = { owner, requestToken, generation };

      let outcome;
      try {
        outcome = normalizeWizardSpeechOutcome(await ttsSpeak(phrase, {
          voice_profile: 'wiz',
          model_id: 'eleven_turbo_v2',
          muted: guidanceMutedRef.current,
          allowRapidRepeat,
        }));
      } catch (err) {
        outcome = normalizeWizardSpeechRejection(err);
        console.warn('[ConsoleWizard] Wiz speech failed:', { code: outcome.code });
      }

      const stillOwnsResult = (
        speechGenerationRef.current === generation
        && activeSpeechRequestRef.current?.generation === generation
        && activeSpeechRequestRef.current?.owner === owner
        && activeSpeechRequestRef.current?.requestToken === requestToken
      );
      if (stillOwnsResult) {
        activeSpeechRequestRef.current = null;
        if (outcome.status === 'spoken') {
          setSpeechWarning('');
        } else if (outcome.status === 'provider_failed' || outcome.status === 'playback_failed') {
          setSpeechWarning(WIZ_SPEECH_FAILURE_WARNING);
          if (typeof showVoiceToast === 'function') {
            showVoiceToast(WIZ_SPEECH_FAILURE_WARNING);
          }
        }
      }
      return outcome;
    },
    [showVoiceToast],
  );

  const replayVoice = useCallback(() => {
    const phrase = lastReplayablePhraseRef.current;
    if (!phrase) {
      return Promise.resolve({
        status: 'cancelled',
        code: 'TTS_NOTHING_TO_REPLAY',
        message: 'No voice guidance is available to replay',
      });
    }
    return speakText(phrase, {
      owner: 'wiz-manual-replay',
      allowRapidRepeat: true,
    });
  }, [speakText]);

  const toggleGuidanceMuted = useCallback(() => {
    const nextMuted = !guidanceMutedRef.current;
    guidanceMutedRef.current = nextMuted;
    setGuidanceMuted(nextMuted);
    if (nextMuted) {
      stopSpeaking();
    }
    return nextMuted;
  }, [stopSpeaking]);

  const surfaceInputWarning = useCallback((message) => {
    const text = String(message || 'Voice input failed. Try again when you are ready.').trim();
    setInputWarning(text);
    if (typeof showVoiceToast === 'function') {
      showVoiceToast(text);
    }
  }, [showVoiceToast]);

  const warning = speechWarning || inputWarning;

  const phase = useMemo(() => {
    if (isRecording) return 'listening';
    if (warning) return 'error';
    if (isConnecting) return 'connecting';
    return 'idle';
  }, [isConnecting, isRecording, warning]);

  const seedSidebarMessage = useCallback(
    (text, options = {}) => {
      const {
        role = 'assistant',
        open = false,
        speak = false,
      } = options;

      if (!text) return;

      setChatInitialMessages((prev) => (
        prev.length > 0
          ? prev
          : [{
              id: `wiz-seed-${Date.now()}`,
              role,
              content: text,
              timestamp: new Date().toISOString(),
            }]
      ));

      if (open) {
        setChatOpen(true);
      }

      if (role === 'assistant' && speak) {
        void speakText(String(text), { owner: 'wiz-chat' });
      }
    },
    [speakText],
  );

  useEffect(() => () => {
    stopSpeaking();
    if (silenceCheckIntervalRef.current) {
      clearInterval(silenceCheckIntervalRef.current);
      silenceCheckIntervalRef.current = null;
    }
    if (voiceHardStopTimerRef.current) {
      clearTimeout(voiceHardStopTimerRef.current);
      voiceHardStopTimerRef.current = null;
    }
    if (audioContextRef.current) {
      try { audioContextRef.current.close(); } catch {}
      audioContextRef.current = null;
    }
    if (wsRef.current) {
      try { wsRef.current.close(); } catch {}
      wsRef.current = null;
    }
  }, [stopSpeaking]);

  // Voice recording functions
  const cleanupVoiceStream = useCallback(() => {
    if (mediaStreamRef.current) {
      mediaStreamRef.current.getTracks().forEach(track => {
        try { track.stop(); } catch (err) { console.warn(err); }
      });
      mediaStreamRef.current = null;
    }
  }, []);

  const sendVoiceMessage = useCallback((payload) => {
    if (typeof WebSocket === 'undefined') return false;
    const ws = wsRef.current;
    if (!ws || ws.readyState !== WebSocket.OPEN) return false;
    try {
      ws.send(JSON.stringify(payload));
      return true;
    } catch (err) {
      console.error('[ConsoleWizard] Voice send failed:', err);
      return false;
    }
  }, []);

  const handleVoiceTranscript = useCallback(async (payload) => {
    setIsRecording(false);
    setListeningLabel(false);
    if (!payload) return;
    if (payload.code === 'NOT_CONFIGURED') {
      surfaceInputWarning('Voice transcription is not configured for this cabinet. Check the scoped voice service credentials.');
      return;
    }
    // Error payloads from gateway/ws/audio.js carry `status` and/or `code`.
    // Drop them silently - do not route error messages into chat.
    if (payload.code || payload.status) {
      console.warn('[ConsoleWizard] STT error payload received', {
        type: 'transcription_error',
        code: 'STT_TRANSCRIPTION_ERROR',
      });
      surfaceInputWarning('Sorry, no transcription was returned.');
      return;
    }
    const text = payload.text || payload.transcript;
    if (typeof text === 'string' && text.trim()) {
      setInputWarning('');
      setChatOpen(true);
      if (wizSendRef.current) {
        wizSendRef.current(text, { turnMode: 'voice' });
      } else {
        console.warn('[ConsoleWizard] Wiz chat send bridge was not ready for transcript delivery.');
        surfaceInputWarning('Wiz chat is opening. Try the mic again once the drawer is ready.');
      }
    } else {
      surfaceInputWarning('Sorry, no transcription was returned.');
    }
  }, [surfaceInputWarning]);

  // Keep a stable ref to handleVoiceTranscript so the lazy WS onmessage handler
  // doesn't need to be rebuilt every time the callback identity changes.
  const handleVoiceTranscriptRef = useRef(handleVoiceTranscript);
  useEffect(() => { handleVoiceTranscriptRef.current = handleVoiceTranscript; }, [handleVoiceTranscript]);

  const stopVoiceRecording = useCallback((options = {}) => {
    const { skipSignal = false } = options;
    // Clear silence detector first so it doesn't re-trigger
    if (silenceCheckIntervalRef.current) {
      clearInterval(silenceCheckIntervalRef.current);
      silenceCheckIntervalRef.current = null;
    }
    if (voiceHardStopTimerRef.current) {
      clearTimeout(voiceHardStopTimerRef.current);
      voiceHardStopTimerRef.current = null;
    }
    if (audioContextRef.current) {
      try { audioContextRef.current.close(); } catch {}
      audioContextRef.current = null;
    }
    const recorder = mediaRecorderRef.current;
    voiceStopSignalPendingRef.current = !skipSignal;
    if (recorder && recorder.state !== 'inactive') {
      try { recorder.stop(); } catch (e) { console.error(e); }
    } else if (!skipSignal) {
      sendVoiceMessage({ type: 'stop_recording', lastSequence: chunkSequenceRef.current });
      voiceStopSignalPendingRef.current = false;
    }
    mediaRecorderRef.current = null;
    cleanupVoiceStream();
    setIsRecording(false);
    setListeningLabel(false);
  }, [cleanupVoiceStream, sendVoiceMessage]);

  const startVoiceRecording = useCallback(async () => {
    // MIC_HARDENING: Skip Web Speech API  it drops immediately in Electron due
    // to onerror/onend being fired before the user can speak (permission model mismatch).
    // Go directly to getUserMedia + MediaRecorder + /ws/audio which is stable.
    setInputWarning('');
    if (!navigator?.mediaDevices?.getUserMedia || typeof window.MediaRecorder === 'undefined') {
      surfaceInputWarning('Microphone capture is not available in this environment. Please check browser permissions.');
      return;
    }

    // LAZY WS: Connect to /ws/audio only when the user presses the mic  not on
    // mount. This prevents early rejection by the gateway when device identity is
    // absent during local Vite/dev startup.
    const existingWs = wsRef.current;
    if (!existingWs || existingWs.readyState === WebSocket.CLOSED || existingWs.readyState === WebSocket.CLOSING) {
      if (typeof WebSocket === 'undefined') {
        surfaceInputWarning('WebSocket is not available in this environment.');
        return;
      }
      let socket;
      setIsConnecting(true);
      try {
        const wsUrl = buildGatewayWsIdentityUrl('/ws/audio', {
          panel: 'console-wizard',
          corrId: generateCorrelationId('console-wizard-audio'),
        });
        socket = new WebSocket(wsUrl);
      } catch (err) {
        setIsConnecting(false);
        setWsConnected(false);
        console.error('[ConsoleWizard] Failed to build voice WebSocket URL:', err);
        surfaceInputWarning('Voice service is not available. Check that Arcade Assistant is running.');
        return;
      }

      wsRef.current = socket;

      socket.onopen = () => {
        if (wsRef.current === socket) {
          setWsConnected(true);
          setIsConnecting(false);
          setInputWarning('');
        }
      };

      socket.onmessage = (event) => {
        try {
          const msg = JSON.parse(event.data);
          if (msg?.type === 'transcription') {
            handleVoiceTranscriptRef.current?.(msg);
          } else if (msg?.type === 'error') {
            // Gateway reported a failure  surface it and unstick recording state
            console.error('[ConsoleWizard] Voice service error', {
              type: 'gateway_error',
              code: 'STT_GATEWAY_ERROR',
            });
            surfaceInputWarning('Voice transcription failed. Try again when you are ready.');
            if (silenceCheckIntervalRef.current) {
              clearInterval(silenceCheckIntervalRef.current);
              silenceCheckIntervalRef.current = null;
            }
            setIsRecording(false);
            setListeningLabel(false);
          }
          // connected / recording_started / chunk_received are informational  console only
        } catch {
          console.error('[ConsoleWizard] Voice socket parse error', {
            code: 'STT_PAYLOAD_PARSE_ERROR',
          });
        }
      };

      socket.onerror = () => {
        setWsConnected(false);
        setIsConnecting(false);
      };

      socket.onclose = () => {
        if (wsRef.current === socket) wsRef.current = null;
        setWsConnected(false);
        setIsConnecting(false);
        setIsRecording(false);
        setListeningLabel(false);
      };

      // Wait up to 3 s for the connection to open.
      const wsReady = await new Promise((resolve) => {
        if (socket.readyState === WebSocket.OPEN) { resolve(true); return; }
        const timer = setTimeout(() => resolve(false), 3000);
        socket.addEventListener('open', () => { clearTimeout(timer); resolve(true); }, { once: true });
        socket.addEventListener('error', () => { clearTimeout(timer); resolve(false); }, { once: true });
      });

      if (!wsReady || socket.readyState !== WebSocket.OPEN) {
        setIsConnecting(false);
        setWsConnected(false);
        surfaceInputWarning('Voice service is not available. Ensure Arcade Assistant is running and try again.');
        try { socket.close(); } catch {}
        if (wsRef.current === socket) wsRef.current = null;
        return;
      }
    }

    let stream;
    try {
      stream = await navigator.mediaDevices.getUserMedia({ audio: true });
    } catch (err) {
      const reason = err?.name === 'NotAllowedError' || err?.name === 'PermissionDeniedError'
        ? 'Microphone permission was denied. Please allow microphone access in your system or browser settings.'
        : `Microphone could not start: ${err?.message ?? 'Unknown error'}`;
      console.error('[ConsoleWizard] getUserMedia failed:', err);
      surfaceInputWarning(reason);
      return;
    }

    mediaStreamRef.current = stream;
    const options = pickRecorderOptions();
    const recorder = options ? new MediaRecorder(stream, options) : new MediaRecorder(stream);
    mediaRecorderRef.current = recorder;
    chunkSequenceRef.current = 0;
    voiceStopSignalPendingRef.current = false;
    pendingVoiceChunkPromisesRef.current.clear();

    recorder.ondataavailable = (event) => {
      if (!event.data || event.data.size === 0) return;
      const pendingChunk = (async () => {
        try {
          const buffer = await event.data.arrayBuffer();
          const chunk = arrayBufferToBase64(buffer);
          chunkSequenceRef.current += 1;
          const ok = sendVoiceMessage({ type: 'audio_chunk', chunk, data: chunk, sequence: chunkSequenceRef.current });
          if (!ok) {
            surfaceInputWarning('Voice service unavailable. Refresh and try again.');
            stopVoiceRecording({ skipSignal: true });
          }
        } catch (err) {
          console.error('[ConsoleWizard] Failed to process audio chunk', err);
          surfaceInputWarning('Failed to process microphone audio.');
        } finally {
          pendingVoiceChunkPromisesRef.current.delete(pendingChunk);
        }
      })();
      pendingVoiceChunkPromisesRef.current.add(pendingChunk);
    };

    recorder.onstop = async () => {
      const shouldSignalStop = voiceStopSignalPendingRef.current;
      voiceStopSignalPendingRef.current = false;
      if (!shouldSignalStop) return;

      const pendingChunks = Array.from(pendingVoiceChunkPromisesRef.current);
      if (pendingChunks.length > 0) {
        await Promise.allSettled(pendingChunks);
      }
      sendVoiceMessage({ type: 'stop_recording', lastSequence: chunkSequenceRef.current });
    };

    recorder.onerror = (event) => {
      console.error('[ConsoleWizard] Recorder error:', event);
      surfaceInputWarning('Microphone error occurred. Recording stopped.');
      stopVoiceRecording({ skipSignal: true });
    };

    if (!sendVoiceMessage({ type: 'start_recording' })) {
      surfaceInputWarning('Voice service unavailable. Refresh and try again.');
      stopVoiceRecording({ skipSignal: true });
      return;
    }

    recorder.start(WIZ_VOICE_RECORDER_TIMESLICE_MS);
    setIsRecording(true);
    setListeningLabel(true);
    voiceHardStopTimerRef.current = setTimeout(() => {
      console.warn('[ConsoleWizard] Voice hard-stop reached; ending recording');
      stopVoiceRecording();
    }, WIZ_VOICE_HARD_STOP_MS);

    // AUTO-STOP: Silence detection via Web Audio API.
    // Polls RMS and only ends after a longer pause, so natural pauses or lower
    // mic levels do not cut off the user's request mid-sentence.
    try {
      const AudioCtxCtor = window.AudioContext || window.webkitAudioContext;
      if (AudioCtxCtor) {
        const audioCtx = new AudioCtxCtor();
        const analyser = audioCtx.createAnalyser();
        analyser.fftSize = 256;
        audioCtx.createMediaStreamSource(stream).connect(analyser);
        audioContextRef.current = audioCtx;

        const dataArray = new Float32Array(analyser.frequencyBinCount);
        const recordingStart = Date.now();
        let lastActivityTime = Date.now();

        silenceCheckIntervalRef.current = setInterval(() => {
          // If the recorder was already stopped (manual press or error), bail out
          if (!mediaRecorderRef.current) {
            clearInterval(silenceCheckIntervalRef.current);
            silenceCheckIntervalRef.current = null;
            return;
          }
          analyser.getFloatTimeDomainData(dataArray);
          const rms = Math.sqrt(
            dataArray.reduce((sum, v) => sum + v * v, 0) / dataArray.length
          );
          if (rms > WIZ_VOICE_SILENCE_THRESHOLD) {
            lastActivityTime = Date.now();
          }
          const elapsed = Date.now() - recordingStart;
          const silenceMs = Date.now() - lastActivityTime;
          if (elapsed > WIZ_VOICE_MIN_CAPTURE_MS && silenceMs > WIZ_VOICE_SILENCE_DURATION_MS) {
            clearInterval(silenceCheckIntervalRef.current);
            silenceCheckIntervalRef.current = null;
            stopVoiceRecording();
          }
        }, WIZ_VOICE_VAD_POLL_MS);
      }
    } catch (silenceErr) {
      // Non-fatal: if Web Audio API is unavailable, user presses mic again to stop
      console.warn('[ConsoleWizard] Silence detection unavailable:', silenceErr);
    }
  }, [sendVoiceMessage, stopVoiceRecording, surfaceInputWarning]);

  const toggleMic = useCallback(() => {
    // If assistant is speaking, stop TTS immediately to prioritize user voice
    stopSpeaking();
    if (isRecording) {
      stopVoiceRecording();
    } else {
      startVoiceRecording();
    }
  }, [isRecording, startVoiceRecording, stopSpeaking, stopVoiceRecording]);

  const speechCoordinator = useMemo(() => ({
    speakText,
    stopSpeaking,
    replayVoice,
    toggleGuidanceMuted,
    guidanceMuted,
    speechWarning,
    canReplay,
  }), [
    canReplay,
    guidanceMuted,
    replayVoice,
    speakText,
    speechWarning,
    stopSpeaking,
    toggleGuidanceMuted,
  ]);

  return {
    isRecording,
    wsConnected,
    phase,
    warning,
    inputWarning,
    speechWarning,
    guidanceMuted,
    canReplay,
    toggleMic,
    speakText,
    stopSpeaking,
    replayVoice,
    toggleGuidanceMuted,
    seedSidebarMessage,
    speechCoordinator,
  };
}
