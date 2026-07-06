/*
 * Arcade Assistant Human Index
 * Owner: LaunchBox LoRa voice input
 * Purpose: Captures LoRa voice commands with browser SpeechRecognition first and /ws/audio fallback.
 * Gateway path: /ws/audio for MediaRecorder fallback transcription.
 * Owns: LoRa microphone state, transcript handoff, and user-facing STT error copy.
 * Does not own: LaunchBox game launching, emulator discovery, hard-drive portability, AI provider secrets, or TTS playback.
 * Safety: READ_ONLY in browser, gateway-mediated AI_CALL for fallback transcription.
 */
import { useCallback, useEffect, useRef, useState } from 'react'
import { stopSpeaking } from '../../../services/ttsClient'
import { buildGatewayWsIdentityUrl, generateCorrelationId } from '../../../utils/network'

const WEB_SPEECH_FAST_FAIL_MS = 1200
const WEB_SPEECH_FALLBACK_ERRORS = new Set(['network', 'service-not-allowed', 'audio-capture'])
// Voice sockets are long-lived; bounded reconnect prevents one dropped /ws/audio close from killing the mic path forever.
const VOICE_WS_MAX_RECONNECT_ATTEMPTS = 3
const VOICE_WS_RECONNECT_BASE_DELAY_MS = 750
const VOICE_WS_USER_STOP_GRACE_MS = 2000
const VOICE_WS_NORMAL_CLOSE_CODES = new Set([1000, 1001])
// WHY(LORA-12 R1): the fallback path needs bounded, auditable waits for the three dead-air phases R0 identified.
const FALLBACK_NO_SPEECH_HINT_MS = 6000
const FALLBACK_MAX_RECORDING_MS = 18000
const FALLBACK_TRANSCRIPT_RESPONSE_TIMEOUT_MS = 12000
// WHY(LORA-12 R2): cabinet microphones vary, so fallback VAD uses adaptive thresholds instead of one hard volume gate.
const FALLBACK_MIN_SPEECH_VOLUME = 4
const FALLBACK_SPEECH_ABOVE_FLOOR = 3
const FALLBACK_SILENCE_ABOVE_FLOOR = 2
// WHY(LORA-VOICE-LATENCY): cabinet voice commands should hand off near one second after speech ends.
const FALLBACK_SILENCE_DURATION_MS = 350
const FALLBACK_POST_SPEECH_AUTO_SEND_MS = 900

const pickRecorderOptions = () => {
  if (typeof window === 'undefined' || typeof window.MediaRecorder === 'undefined') {
    return undefined
  }
  if (typeof window.MediaRecorder.isTypeSupported !== 'function') {
    return undefined
  }
  const preferred = ['audio/wav', 'audio/webm;codecs=opus', 'audio/webm', 'audio/ogg;codecs=opus']
  const supported = preferred.find(type => window.MediaRecorder.isTypeSupported(type))
  return supported ? { mimeType: supported } : undefined
}

const arrayBufferToBase64 = (buffer) => {
  const bytes = new Uint8Array(buffer)
  let binary = ''
  for (let index = 0; index < bytes.byteLength; index += 1) {
    binary += String.fromCharCode(bytes[index])
  }
  return window.btoa(binary)
}

export default function useVoiceRecording({ addMessage, showToast, onTranscript, setLoraState }) {
  const [isRecording, setIsRecording] = useState(false)
  const [isTranscribing, setIsTranscribing] = useState(false)
  const [wsConnected, setWsConnected] = useState(false)
  const [warning, setWarning] = useState('')

  const wsRef = useRef(null)
  const mediaRecorderRef = useRef(null)
  const mediaStreamRef = useRef(null)
  const chunkSequenceRef = useRef(0)
  const startVoiceRecordingRef = useRef(null)
  const reconnectTimerRef = useRef(null)
  const reconnectAttemptRef = useRef(0)
  const closingSocketIntentionallyRef = useRef(false)
  const userStoppedRecordingAtRef = useRef(0)
  const noSpeechHintTimerRef = useRef(null)
  const maxRecordingTimerRef = useRef(null)
  const postSpeechFinalizeTimerRef = useRef(null)
  const transcriptionWatchdogTimerRef = useRef(null)
  const fallbackSpeechDetectedRef = useRef(false)
  const pendingVoiceChunkPromisesRef = useRef(new Set())
  const voiceStopSignalPendingRef = useRef(false)
  const voiceStopSignalSilentRef = useRef(false)

  // Stabilize onTranscript via ref so it never triggers effect dependency
  // cascades. The parent passes an inline arrow — capturing it in a ref
  // keeps processVoiceCommand and downstream effects stable across renders.
  const onTranscriptRef = useRef(onTranscript)
  onTranscriptRef.current = onTranscript

  const cleanupVoiceStream = useCallback(() => {
    if (mediaStreamRef.current) {
      mediaStreamRef.current.getTracks().forEach(track => {
        try { track.stop() } catch (err) {
          console.warn('[LaunchBox Voice] Failed to stop microphone track during cleanup:', err)
        }
      })
      mediaStreamRef.current = null
    }
  }, [])

  const sendVoiceMessage = useCallback((payload) => {
    if (typeof WebSocket === 'undefined') {
      console.error('[LaunchBox Voice] WebSocket not supported')
      return false
    }
    const ws = wsRef.current
    if (!ws) {
      console.error('[LaunchBox Voice] WebSocket not initialized')
      return false
    }
    if (ws.readyState !== WebSocket.OPEN) {
      console.error('[LaunchBox Voice] WebSocket not open. State:', ws.readyState, '(0=CONNECTING, 1=OPEN, 2=CLOSING, 3=CLOSED)')
      return false
    }
    try {
      console.log('[LaunchBox Voice] Sending message:', payload.type)
      ws.send(JSON.stringify(payload))
      return true
    } catch (err) {
      console.error('[LaunchBox Voice] Send failed:', err)
      return false
    }
  }, [])

  const clearVoiceTimer = useCallback((timerRef) => {
    if (!timerRef.current) return
    const timerHost = typeof window !== 'undefined' ? window : globalThis
    timerHost.clearTimeout(timerRef.current)
    timerRef.current = null
  }, [])

  const clearFallbackDeadAirTimers = useCallback(() => {
    // WHY(LORA-12 R1): R0 proved MediaRecorder can strand before a transcript, so every fallback timer clears at one boundary.
    clearVoiceTimer(noSpeechHintTimerRef)
    clearVoiceTimer(maxRecordingTimerRef)
    clearVoiceTimer(postSpeechFinalizeTimerRef)
  }, [clearVoiceTimer])

  const clearTranscriptionWatchdog = useCallback(() => {
    clearVoiceTimer(transcriptionWatchdogTimerRef)
  }, [clearVoiceTimer])

  const requestGatewayTranscription = useCallback((silent = false) => {
    const lastSeq = chunkSequenceRef.current || 0
    const stopSent = sendVoiceMessage({ type: 'stop_recording', lastSequence: lastSeq })
    if (!silent) {
      if (stopSent) {
        setIsTranscribing(true)
        // WHY(LORA-12 R1): the dead-air defect happened after recording stopped but before any final STT payload reached LoRa.
        const timerHost = typeof window !== 'undefined' ? window : globalThis
        transcriptionWatchdogTimerRef.current = timerHost.setTimeout(() => {
          transcriptionWatchdogTimerRef.current = null
          console.error('[LaunchBox Voice] Transcription response timed out after stop_recording')
          setIsRecording(false)
          setIsTranscribing(false)
          setLoraState('idle')
          addMessage('Voice transcription failed before text was returned. Try again, or type the request while an operator checks the voice service.', 'assistant')
          showToast('Voice transcription failed.', 4500)
        }, FALLBACK_TRANSCRIPT_RESPONSE_TIMEOUT_MS)
      } else {
        setIsTranscribing(false)
        setLoraState('idle')
        addMessage('Voice input failed. Try again, or type the request while an operator checks the voice service.', 'assistant')
        showToast('Voice input failed. Try again when you are ready.', 4500)
      }
    }
    return stopSent
  }, [addMessage, sendVoiceMessage, setLoraState, showToast])

  const stopVoiceRecording = useCallback((options = {}) => {
    const { skipSignal = false, silent = false, userInitiated = false } = options
    clearFallbackDeadAirTimers()
    clearTranscriptionWatchdog()
    if (userInitiated) {
      userStoppedRecordingAtRef.current = Date.now()
    }
    const recorder = mediaRecorderRef.current
    voiceStopSignalPendingRef.current = !skipSignal
    voiceStopSignalSilentRef.current = silent
    if (recorder && recorder.state !== 'inactive') {
      try { recorder.stop() } catch (err) {
        console.warn('[LaunchBox Voice] Recorder stop failed while ending voice capture:', err)
        voiceStopSignalPendingRef.current = false
        voiceStopSignalSilentRef.current = false
        if (!skipSignal) {
          requestGatewayTranscription(silent)
        }
      }
    } else if (!skipSignal) {
      requestGatewayTranscription(silent)
      voiceStopSignalPendingRef.current = false
      voiceStopSignalSilentRef.current = false
    } else {
      voiceStopSignalPendingRef.current = false
      voiceStopSignalSilentRef.current = false
    }
    mediaRecorderRef.current = null
    cleanupVoiceStream()

    setIsRecording(false)
    if (!silent && !skipSignal) {
      setLoraState('listening')
    }
  }, [cleanupVoiceStream, clearFallbackDeadAirTimers, clearTranscriptionWatchdog, requestGatewayTranscription, setLoraState])

  const processVoiceCommand = useCallback((transcript) => {
    const sanitized = (transcript || '').trim()
    if (!sanitized) {
      addMessage('No speech detected. Try again closer to the mic.', 'assistant')
      return
    }
    onTranscriptRef.current(sanitized)
  }, [addMessage])

  const startVoiceRecording = useCallback(async (options = {}) => {
    const { forceMediaRecorder = false } = options
    console.log('[LaunchBox Voice] Start recording called')
    userStoppedRecordingAtRef.current = 0
    stopSpeaking()

    const SpeechRecognition = forceMediaRecorder
      ? null
      : (window.SpeechRecognition || window.webkitSpeechRecognition)

    const waitForWsOpen = async (timeoutMs = 1500) => {
      const ws = wsRef.current
      if (!ws) return false
      if (ws.readyState === WebSocket.OPEN) return true
      const start = Date.now()
      return await new Promise(resolve => {
        const t = setInterval(() => {
          if (ws.readyState === WebSocket.OPEN) { clearInterval(t); resolve(true) }
          else if (Date.now() - start > timeoutMs) { clearInterval(t); resolve(false) }
        }, 50)
      })
    }

    if (SpeechRecognition) {
      console.log('[LaunchBox Voice] Using Web Speech API (native pause detection)')
      const recognition = new SpeechRecognition()
      let recognitionStartedAt = 0
      let fallbackAttempted = false
      recognition.continuous = false
      recognition.interimResults = false
      recognition.lang = 'en-US'
      recognition.maxAlternatives = 1

      recognition.onstart = () => {
        console.log('[Web Speech API] 🎙️ Recording started')
        recognitionStartedAt = Date.now()
        setIsRecording(true)
        setLoraState('listening')
      }

      recognition.onresult = (event) => {
        if (!event.results[0].isFinal) return

        const transcript = event.results[0][0].transcript
        console.log('[Web Speech API] ✅ Transcription:', transcript)

        setIsRecording(false)
        setLoraState('processing')
        processVoiceCommand(transcript)
      }

      recognition.onerror = (event) => {
        console.error('[Web Speech API] Error:', event.error)
        setIsRecording(false)
        setLoraState('idle')

        const failedQuickly = !recognitionStartedAt || (Date.now() - recognitionStartedAt) <= WEB_SPEECH_FAST_FAIL_MS
        if (failedQuickly && WEB_SPEECH_FALLBACK_ERRORS.has(event.error)) {
          fallbackAttempted = true
          showToast('Voice input is trying another capture path...')
          window.setTimeout(() => {
            startVoiceRecordingRef.current?.({ forceMediaRecorder: true })
          }, 0)
          return
        }

        if (event.error === 'no-speech') {
          showToast('No speech detected. Try again closer to the mic.')
        } else if (event.error === 'aborted') {
          return
        } else {
          showToast('Voice input failed. Try again when you are ready.')
        }
      }

      recognition.onend = () => {
        if (fallbackAttempted) return
        console.log('[Web Speech API] 🔴 Recording ended')
        setIsRecording(false)
        setLoraState(prev => (prev === 'listening' ? 'idle' : prev))
      }

      try {
        recognition.start()
        mediaRecorderRef.current = { stop: () => recognition.stop() }
      } catch (err) {
        console.error('[Web Speech API] Failed to start:', err)
        fallbackAttempted = true
        showToast('Voice input is trying another capture path...')
        window.setTimeout(() => {
          startVoiceRecordingRef.current?.({ forceMediaRecorder: true })
        }, 0)
        return
      }
      return
    }

    console.log(forceMediaRecorder
      ? '[LaunchBox Voice] Using MediaRecorder fallback after Web Speech failure'
      : '[LaunchBox Voice] Web Speech API unavailable, falling back to MediaRecorder')

    if (typeof navigator === 'undefined' || !navigator?.mediaDevices?.getUserMedia) {
      showToast('Voice input is not supported in this browser.')
      return
    }
    if (typeof window === 'undefined' || typeof window.MediaRecorder === 'undefined') {
      showToast('Voice input is not supported in this browser.')
      return
    }

    try {
      const wsReady = await waitForWsOpen(1500)
      if (!wsReady) {
        showToast('Voice input failed. Try again when you are ready.')
        return
      }

      console.log('[LaunchBox Voice] Requesting microphone access...')
      const stream = await navigator.mediaDevices.getUserMedia({ audio: { echoCancellation: true, noiseSuppression: true, autoGainControl: true, channelCount: 1 } })
      console.log('[LaunchBox Voice] Microphone access granted')
      mediaStreamRef.current = stream
      const options = pickRecorderOptions()
      const recorder = options ? new MediaRecorder(stream, options) : new MediaRecorder(stream)
      mediaRecorderRef.current = recorder
      chunkSequenceRef.current = 0
      pendingVoiceChunkPromisesRef.current.clear()
      voiceStopSignalPendingRef.current = false
      voiceStopSignalSilentRef.current = false

      const audioContext = new (window.AudioContext || window.webkitAudioContext)()
      const source = audioContext.createMediaStreamSource(stream)
      const analyser = audioContext.createAnalyser()
      analyser.fftSize = 512
      analyser.smoothingTimeConstant = 0.1
      source.connect(analyser)

      const dataArray = new Uint8Array(analyser.frequencyBinCount)
      let speechDetected = false
      let silenceStart = null
      let audioContextClosed = false
      let fallbackFinalized = false
      const fallbackVolumeStats = {
        ambientFloor: null,
        peakVolume: 0
      }
      fallbackSpeechDetectedRef.current = false

      const closeFallbackAudioContext = () => {
        if (audioContextClosed) return
        audioContextClosed = true
        audioContext.close().catch(err => {
          console.warn('[Fallback VAD] Failed to close audio context:', err)
        })
      }

      const getAdaptiveSpeechGate = () => {
        const ambientFloor = fallbackVolumeStats.ambientFloor ?? 0
        return Math.max(FALLBACK_MIN_SPEECH_VOLUME, Math.ceil(ambientFloor + FALLBACK_SPEECH_ABOVE_FLOOR))
      }

      const getAdaptiveSilenceThreshold = () => {
        const ambientFloor = fallbackVolumeStats.ambientFloor ?? 0
        return Math.max(1, Math.ceil(ambientFloor + FALLBACK_SILENCE_ABOVE_FLOOR))
      }

      const updateAmbientFloor = (volumePercent) => {
        if (speechDetected) return
        if (fallbackVolumeStats.ambientFloor === null) {
          fallbackVolumeStats.ambientFloor = volumePercent
          return
        }
        // WHY(LORA-12 R2): quiet cabinet mics need the floor to follow room tone without chasing a user's first words.
        fallbackVolumeStats.ambientFloor = (fallbackVolumeStats.ambientFloor * 0.85) + (volumePercent * 0.15)
      }

      const finalizeFallbackRecording = (reason, options = {}) => {
        if (fallbackFinalized) return false
        const recorderState = mediaRecorderRef.current?.state
        if (!mediaRecorderRef.current || recorderState === 'inactive') return false

        fallbackFinalized = true
        clearFallbackDeadAirTimers()
        closeFallbackAudioContext()
        console.warn('[Fallback VAD] Finalizing fallback recording:', {
          reason,
          speechDetected,
          peakVolume: fallbackVolumeStats.peakVolume,
          ambientFloor: fallbackVolumeStats.ambientFloor,
          chunkCount: chunkSequenceRef.current || 0
        })

        if (options.message) {
          addMessage(options.message, 'assistant')
        }
        if (options.toast) {
          showToast(options.toast, 4500)
        }
        stopVoiceRecording()
        return true
      }

      console.log('[Fallback VAD] Waiting for speech with adaptive gate:', {
        minSpeechVolume: FALLBACK_MIN_SPEECH_VOLUME,
        speechAboveFloor: FALLBACK_SPEECH_ABOVE_FLOOR
      })

      clearFallbackDeadAirTimers()
      // WHY(LORA-12 R2): missed VAD should still produce a final STT attempt instead of requiring a second mic press.
      noSpeechHintTimerRef.current = window.setTimeout(() => {
        noSpeechHintTimerRef.current = null
        if (!mediaRecorderRef.current || mediaRecorderRef.current.state === 'inactive' || fallbackSpeechDetectedRef.current) return
        finalizeFallbackRecording('no_speech_gate_timeout', {
          toast: 'Transcribing...'
        })
      }, FALLBACK_NO_SPEECH_HINT_MS)
      // WHY(LORA-12 R1): bound the fallback mic session so ambient cabinet noise cannot leave LoRa listening forever.
      maxRecordingTimerRef.current = window.setTimeout(() => {
        maxRecordingTimerRef.current = null
        if (!mediaRecorderRef.current || mediaRecorderRef.current.state === 'inactive') return
        finalizeFallbackRecording('max_recording_window', {
          toast: 'Transcribing...'
        })
      }, FALLBACK_MAX_RECORDING_MS)

      const checkAudio = () => {
        if (!mediaRecorderRef.current || mediaRecorderRef.current.state === 'inactive') {
          closeFallbackAudioContext()
          return
        }

        analyser.getByteFrequencyData(dataArray)
        const average = dataArray.reduce((sum, value) => sum + value, 0) / dataArray.length
        const volumePercent = Math.round((average / 255) * 100)
        fallbackVolumeStats.peakVolume = Math.max(fallbackVolumeStats.peakVolume, volumePercent)
        updateAmbientFloor(volumePercent)

        if (!speechDetected) {
          const speechGate = getAdaptiveSpeechGate()
          if (volumePercent >= speechGate) {
            speechDetected = true
            fallbackSpeechDetectedRef.current = true
            clearVoiceTimer(noSpeechHintTimerRef)
            console.log('[Fallback VAD] Speech detected, monitoring for pauses:', {
              volumePercent,
              speechGate,
              ambientFloor: fallbackVolumeStats.ambientFloor
            })
            // WHY(LORA-12 R2): arcade-room noise can prevent a clean silence edge after speech, so speech has its own bound.
            postSpeechFinalizeTimerRef.current = window.setTimeout(() => {
              postSpeechFinalizeTimerRef.current = null
              finalizeFallbackRecording('post_speech_window_elapsed', {
                toast: 'Transcribing...'
              })
            }, FALLBACK_POST_SPEECH_AUTO_SEND_MS)
          }
        } else if (volumePercent <= getAdaptiveSilenceThreshold()) {
          if (silenceStart === null) {
            silenceStart = Date.now()
          } else {
            const silenceDuration = Date.now() - silenceStart
            if (silenceDuration > FALLBACK_SILENCE_DURATION_MS) {
              console.log('[Fallback VAD] Auto-stopping after silence:', {
                silenceDuration,
                peakVolume: fallbackVolumeStats.peakVolume,
                ambientFloor: fallbackVolumeStats.ambientFloor,
                chunkCount: chunkSequenceRef.current || 0
              })
              finalizeFallbackRecording('silence_after_speech')
              return
            }
          }
        } else {
          silenceStart = null
        }

        requestAnimationFrame(checkAudio)
      }

      checkAudio()

      recorder.ondataavailable = (event) => {
        if (!event.data || event.data.size === 0) return
        // WHY(LORA-STT-2): waitable, sequenced JSON chunks let /ws/audio wait
        // for the final MediaRecorder blob before it asks STT to transcribe.
        const pendingChunk = (async () => {
          try {
            const buffer = await event.data.arrayBuffer()
            const chunk = arrayBufferToBase64(buffer)
            const sequence = chunkSequenceRef.current + 1
            const sent = sendVoiceMessage({ type: 'audio_chunk', chunk, data: chunk, sequence })
            if (!sent) {
              showToast('Voice input failed. Try again when you are ready.')
              stopVoiceRecording({ skipSignal: true, silent: true })
              return
            }
            chunkSequenceRef.current = sequence
          } catch (err) {
            console.error('Failed to process audio chunk', err)
            showToast('Microphone error: failed to process audio.')
          } finally {
            pendingVoiceChunkPromisesRef.current.delete(pendingChunk)
          }
        })()
        pendingVoiceChunkPromisesRef.current.add(pendingChunk)
      }

      recorder.onstop = async () => {
        const shouldSignalStop = voiceStopSignalPendingRef.current
        const silentStop = voiceStopSignalSilentRef.current
        voiceStopSignalPendingRef.current = false
        voiceStopSignalSilentRef.current = false
        if (!shouldSignalStop) return

        const pendingChunks = Array.from(pendingVoiceChunkPromisesRef.current)
        if (pendingChunks.length > 0) {
          await Promise.allSettled(pendingChunks)
        }
        requestGatewayTranscription(silentStop)
      }

      recorder.onerror = (event) => {
        console.error('MediaRecorder error', event?.error)
        showToast('Microphone error occurred. Recording stopped.')
        finalizeFallbackRecording('media_recorder_error')
      }

      if (!sendVoiceMessage({ type: 'start_recording' })) {
        showToast('Voice input failed. Try again when you are ready.')
        closeFallbackAudioContext()
        stopVoiceRecording({ skipSignal: true, silent: true })
        return
      }

      recorder.start(250)
      setIsRecording(true)
      setLoraState('listening')
    } catch (err) {
      console.error('Unable to access microphone', err)
      showToast(err?.name === 'NotAllowedError' ? 'Microphone permission denied. Please allow microphone access.' : 'Microphone error: Unable to start voice input.')
      stopVoiceRecording({ skipSignal: true, silent: true })
    }
  }, [addMessage, clearFallbackDeadAirTimers, clearVoiceTimer, processVoiceCommand, requestGatewayTranscription, sendVoiceMessage, setLoraState, showToast, stopVoiceRecording])

  startVoiceRecordingRef.current = startVoiceRecording

  const handleVoiceTranscript = useCallback((payload) => {
    console.log('[LaunchBox Voice] Received transcription payload:', payload)
    clearTranscriptionWatchdog()
    setIsRecording(false)
    setIsTranscribing(false)
    setLoraState('idle')

    if (!payload) {
      console.log('[LaunchBox Voice] No payload received')
      return
    }
    if (payload.code === 'NOT_CONFIGURED') {
      addMessage('Voice transcription is not configured. Ask an operator to check the voice settings.', 'assistant')
      showToast('Voice transcription is not configured.')
      return
    }
    if (payload.code === 'NOT_AUTHORIZED') {
      addMessage('Voice transcription is not authorized. Ask an operator to check the voice settings.', 'assistant')
      showToast('Voice transcription is not authorized.')
      return
    }
    if (payload.code === 'STT_ERROR') {
      addMessage('Voice transcription failed before text was returned. Try again, or ask an operator to check the voice service.', 'assistant')
      showToast('Voice transcription failed.')
      return
    }
    if (payload.code === 'AUDIO_TOO_LONG') {
      addMessage('Recording ran past the voice limit. Try a shorter question.', 'assistant')
      showToast('Recording ran past the voice limit. Try a shorter question.', 4500)
      return
    }
    if (payload.code === 'NO_AUDIO') {
      addMessage('No speech detected. Try again closer to the mic.', 'assistant')
      showToast('No speech detected.', 4500)
      return
    }
    if (payload.code) {
      addMessage('Voice transcription failed. Try again when you are ready.', 'assistant')
      showToast('Voice transcription failed.')
      return
    }

    const text = (payload.text || '').trim()
    console.log('[LaunchBox Voice] Transcribed text:', text)
    if (!text) {
      addMessage('No speech detected. Try again closer to the mic.', 'assistant')
      return
    }

    console.log('[LaunchBox Voice] Processing voice command with text:', text)
    processVoiceCommand(text)
  }, [addMessage, clearTranscriptionWatchdog, processVoiceCommand, setLoraState, showToast])

  useEffect(() => {
    if (typeof window === 'undefined' || typeof WebSocket === 'undefined') {
      return
    }

    let disposed = false
    closingSocketIntentionallyRef.current = false
    reconnectAttemptRef.current = 0

    const connectVoiceSocket = () => {
      const wsUrl = buildGatewayWsIdentityUrl('/ws/audio', {
        panel: 'launchbox',
        corrId: generateCorrelationId('launchbox-audio')
      })

      console.log('[LaunchBox Voice] Connecting to WebSocket:', wsUrl)
      const socket = new WebSocket(wsUrl)
      wsRef.current = socket

      socket.onopen = () => {
        // A successful reconnect starts a fresh incident budget, so long cabinet sessions do not exhaust retries cumulatively.
        reconnectAttemptRef.current = 0
        setWsConnected(true)
        setWarning('')
        if (reconnectTimerRef.current) {
          clearTimeout(reconnectTimerRef.current)
          reconnectTimerRef.current = null
        }
        console.log('[LaunchBox Voice] WebSocket connected')
      }

      socket.onmessage = (event) => {
        try {
          const msg = JSON.parse(event.data)
          console.log('[LaunchBox Voice] WebSocket message received:', msg)
          if (msg?.code === 'AUDIO_TOO_LONG') {
            clearTranscriptionWatchdog()
            addMessage('Recording ran past the voice limit. Try a shorter question.', 'assistant')
            showToast('Recording ran past the voice limit. Try a shorter question.', 4500)
            setIsRecording(false)
            setIsTranscribing(false)
            setLoraState('idle')
            return
          }
          if (msg?.type === 'transcription') {
            handleVoiceTranscript(msg)
          }
        } catch (err) {
          console.error('[LaunchBox Voice] WebSocket parse error', err)
        }
      }

      socket.onerror = (err) => {
        console.error('[LaunchBox Voice] WebSocket error:', err)
        setWsConnected(false)
        setWarning('Voice input failed. Try again when you are ready.')
        showToast('Voice input failed. Try again when you are ready.')
      }

      socket.onclose = (event) => {
        console.log('[LaunchBox Voice] WebSocket closed. Code:', event.code, 'Reason:', event.reason)
        setWsConnected(false)
        if (wsRef.current === socket) {
          wsRef.current = null
        }

        // A dropped socket leaves MediaRecorder without a transport; stop capture before any retry.
        stopVoiceRecording({ skipSignal: true, silent: true })
        setIsRecording(false)
        setIsTranscribing(false)
        setLoraState('idle')

        const normalClose = VOICE_WS_NORMAL_CLOSE_CODES.has(event.code)
        const stoppedByUserRecently = Date.now() - userStoppedRecordingAtRef.current < VOICE_WS_USER_STOP_GRACE_MS
        const shouldReconnect = !disposed && !closingSocketIntentionallyRef.current && !normalClose && !stoppedByUserRecently
        if (!shouldReconnect) {
          if (stoppedByUserRecently) {
            console.log('[LaunchBox Voice] WebSocket closed after user stop; reconnect suppressed.')
          } else {
            setWarning('Voice connection is offline.')
          }
          return
        }

        const nextAttempt = reconnectAttemptRef.current + 1
        if (nextAttempt > VOICE_WS_MAX_RECONNECT_ATTEMPTS) {
          console.error('[LaunchBox Voice] WebSocket reconnect exhausted:', {
            code: event.code,
            reason: event.reason,
            attempts: reconnectAttemptRef.current
          })
          setWarning('Voice connection lost.')
          addMessage('Voice connection dropped and could not reconnect. Try again in a moment.', 'assistant')
          showToast('Voice connection lost.')
          return
        }

        reconnectAttemptRef.current = nextAttempt
        const delayMs = VOICE_WS_RECONNECT_BASE_DELAY_MS * nextAttempt
        console.warn('[LaunchBox Voice] WebSocket closed unexpectedly; reconnecting:', {
          code: event.code,
          reason: event.reason,
          attempt: nextAttempt,
          maxAttempts: VOICE_WS_MAX_RECONNECT_ATTEMPTS,
          delayMs
        })
        setWarning('Voice connection dropped. Reconnecting...')
        showToast('Voice connection dropped. Reconnecting...')
        if (reconnectTimerRef.current) {
          clearTimeout(reconnectTimerRef.current)
        }
        reconnectTimerRef.current = window.setTimeout(() => {
          reconnectTimerRef.current = null
          if (!disposed && !closingSocketIntentionallyRef.current) {
            console.log('[LaunchBox Voice] WebSocket reconnect attempt:', nextAttempt)
            connectVoiceSocket()
          }
        }, delayMs)
      }
    }

    connectVoiceSocket()

    return () => {
      disposed = true
      closingSocketIntentionallyRef.current = true
      if (reconnectTimerRef.current) {
        clearTimeout(reconnectTimerRef.current)
        reconnectTimerRef.current = null
      }
      const socket = wsRef.current
      wsRef.current = null
      try {
        socket?.close(1000, 'LaunchBox voice panel unmounted')
      } catch (error) {
        console.debug('[LaunchBox Voice] WebSocket close cleanup failed:', error)
      }
    }
  }, [addMessage, clearTranscriptionWatchdog, handleVoiceTranscript, setLoraState, showToast, stopVoiceRecording])

  useEffect(() => {
    return () => {
      stopVoiceRecording({ skipSignal: true, silent: true })
    }
  }, [stopVoiceRecording])

  return {
    isRecording,
    isTranscribing,
    wsConnected,
    warning,
    startVoiceRecording,
    stopVoiceRecording
  }
}
