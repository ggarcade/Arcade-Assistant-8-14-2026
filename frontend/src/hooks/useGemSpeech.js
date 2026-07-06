/**
 * Arcade Assistant Human Index
 * Owner: shared browser mic/STT hook
 * Purpose: Captures browser microphone audio and streams chunks to the gateway for transcription.
 * Gateway path: /ws/audio
 * Callers: Dewey and other panels that use shared MediaRecorder-based STT.
 * Owns: Microphone permission flow, MediaRecorder chunk streaming, transcript/error delivery to callers.
 * Does not own: AI persona chat, TTS playback, STT provider secrets, or LaunchBox/emulator behavior.
 * Safety: READ_ONLY in browser, gateway-mediated AI_CALL for transcription.
 * Error behavior: Surfaces structured transcription errors such as NOT_CONFIGURED, NOT_AUTHORIZED, and STT_ERROR.
 *
 * useGemSpeech — Server-side Whisper STT via WebSocket on port 8787
 *
 * Replaces browser-native SpeechRecognition with the gateway's /ws/audio
 * endpoint which streams audio chunks to OpenAI Whisper for transcription.
 *
 * Usage:
 *   const { isRecording, wsConnected, startRecording, stopRecording, transcript, error } = useGemSpeech()
 */
import { useState, useRef, useCallback, useEffect } from 'react'
import { buildGatewayWsIdentityUrl, generateCorrelationId } from '../utils/network'

const DEFAULT_MAX_RECORDING_MS = 28000

const arrayBufferToBase64 = (buffer) => {
  let binary = ''
  const bytes = new Uint8Array(buffer)
  for (let i = 0; i < bytes.byteLength; i++) {
    binary += String.fromCharCode(bytes[i])
  }
  return window.btoa(binary)
}

const pickRecorderOptions = () => {
  if (typeof window === 'undefined' || typeof window.MediaRecorder === 'undefined') return undefined
  const preferred = ['audio/webm;codecs=opus', 'audio/webm', 'audio/ogg;codecs=opus']
  const supported = preferred.find(type =>
    typeof window.MediaRecorder.isTypeSupported === 'function' && window.MediaRecorder.isTypeSupported(type)
  )
  return supported ? { mimeType: supported } : undefined
}

const formatTranscriptionError = (payload = {}) => {
  const code = String(payload.code || '').toUpperCase()
  const rawMessage = String(payload.message || '').trim()
  if (code === 'NOT_CONFIGURED') {
    return 'Voice transcription is not configured. Ask an operator to check the STT settings.'
  }
  if (code === 'NOT_AUTHORIZED' || /invalid\s+jwt/i.test(rawMessage)) {
    return 'Voice transcription is not authorized. Ask an operator to check the Supabase or OpenAI voice key.'
  }
  if (code === 'STT_ERROR') {
    return 'Voice transcription failed before text was returned. Try again, or ask an operator to check the STT provider.'
  }
  if (code === 'AUDIO_TOO_LONG') {
    return 'Recording ran past the voice limit. Try a shorter question.'
  }
  return rawMessage || (code ? `Transcription failed: ${code}` : 'No transcription text returned')
}

export default function useGemSpeech({
  onTranscript,
  onError,
  onNoAudio,
  onRecordingStart,
  onRecordingStop,
  panelName = 'voice',
  autoStopEnabled = true,
  silenceDurationMs = 1200,
  minSpeechMs = 350,
  chunkIntervalMs = 250,
  maxRecordingMs = DEFAULT_MAX_RECORDING_MS,
  // Keep the mic stream open between turns. getUserMedia device-open on
  // Windows costs hundreds of ms AFTER the user clicks the mic on, and people start
  // speaking at that click — those first words were never captured. With a warm
  // stream, every turn after the first starts recording instantly. Off by
  // default: the OS mic indicator stays lit while warm, so each panel opts in.
  keepStreamWarm = false
} = {}) {
  const [isRecording, setIsRecording] = useState(false)
  const [wsConnected, setWsConnected] = useState(false)
  const [transcript, setTranscript] = useState('')
  const [error, setError] = useState(null)

  const callbacksRef = useRef({
    onTranscript,
    onError,
    onNoAudio,
    onRecordingStart,
    onRecordingStop
  })
  const wsRef = useRef(null)
  const recorderRef = useRef(null)
  const streamRef = useRef(null)
  const chunkSeqRef = useRef(0)
  const reconnectRef = useRef(null)
  const backoffRef = useRef(2000)
  const aliveRef = useRef(true)
  const recordingActiveRef = useRef(false)
  const maxRecordingTimerRef = useRef(null)
  const terminalResultHandledRef = useRef(false)
  const skipNextStopMessageRef = useRef(false)
  const vadRef = useRef(null) // Voice Activity Detection state
  const stopRecordingRef = useRef(null) // ref to stopRecording for VAD callback

  useEffect(() => {
    callbacksRef.current = {
      onTranscript,
      onError,
      onNoAudio,
      onRecordingStart,
      onRecordingStop
    }
  }, [onTranscript, onError, onNoAudio, onRecordingStart, onRecordingStop])

  const reportError = useCallback((msg) => {
    setError(msg)
    if (callbacksRef.current.onError) callbacksRef.current.onError(msg)
  }, [])

  const clearMaxRecordingTimer = useCallback(() => {
    if (maxRecordingTimerRef.current) {
      clearTimeout(maxRecordingTimerRef.current)
      maxRecordingTimerRef.current = null
    }
  }, [])

  // Connect to the gateway audio WebSocket
  const connect = useCallback(() => {
    if (!aliveRef.current) return
    if (wsRef.current && (wsRef.current.readyState === WebSocket.OPEN || wsRef.current.readyState === WebSocket.CONNECTING)) return

    const url = buildGatewayWsIdentityUrl('/ws/audio', {
      panel: panelName,
      corrId: generateCorrelationId(`${panelName}-audio`)
    })
    console.log('[useGemSpeech] Connecting to:', url)

    try {
      const ws = new WebSocket(url)
      wsRef.current = ws

      ws.onopen = () => {
        console.log('[useGemSpeech] Connected')
        setWsConnected(true)
        setError(null)
        backoffRef.current = 2000
      }

      ws.onmessage = (event) => {
        try {
          const msg = JSON.parse(event.data)
          if (msg.type === 'transcription') {
            const code = String(msg.code || '').toUpperCase()
            if (terminalResultHandledRef.current) {
              console.warn('[useGemSpeech] Duplicate terminal transcription ignored', { code })
              return
            }
            terminalResultHandledRef.current = true

            // A gateway terminal result means the session is over; stop stale browser capture
            // without sending a second stop_recording command back to the finalized session.
            if (recordingActiveRef.current && stopRecordingRef.current) {
              stopRecordingRef.current({ notifyGateway: false })
            }

            if (msg.text) {
              console.log('[useGemSpeech] Transcript:', msg.text)
              setTranscript(msg.text)
              if (callbacksRef.current.onTranscript) callbacksRef.current.onTranscript(msg.text)
            } else if (code === 'NO_AUDIO') {
              console.log('[useGemSpeech] No audio detected')
              setTranscript('')
              if (callbacksRef.current.onNoAudio) callbacksRef.current.onNoAudio(msg)
            } else {
              const errMsg = formatTranscriptionError(msg)
              console.warn('[useGemSpeech] Transcription error:', errMsg)
              reportError(errMsg)
            }
          } else if (msg.type === 'error') {
            console.warn('[useGemSpeech] Server error:', msg.message)
            const errMsg = msg.message || 'Transcription error'
            reportError(errMsg)
          }
        } catch (err) {
          console.warn('[useGemSpeech] Ignored non-JSON audio websocket message', {
            reason: err?.message || String(err)
          })
        }
      }

      ws.onclose = () => {
        setWsConnected(false)
        if (!aliveRef.current) return
        reconnectRef.current = setTimeout(connect, backoffRef.current)
        backoffRef.current = Math.min(backoffRef.current * 2, 30000)
      }

      ws.onerror = (event) => {
        console.warn('[useGemSpeech] WebSocket error; closing audio socket for reconnect', event)
        try { ws.close() } catch (err) { console.warn('[useGemSpeech] Failed to close errored audio socket', err) }
      }
    } catch (err) {
      console.warn('[useGemSpeech] Failed to create audio WebSocket; scheduling reconnect', err)
      reconnectRef.current = setTimeout(connect, backoffRef.current)
      backoffRef.current = Math.min(backoffRef.current * 2, 30000)
    }
  }, [panelName, reportError])

  // Auto-connect on mount
  useEffect(() => {
    aliveRef.current = true
    connect()
    return () => {
      aliveRef.current = false
      if (reconnectRef.current) clearTimeout(reconnectRef.current)
      clearMaxRecordingTimer()
      // A warm stream outlives individual recordings by design, so the
      // unmount path is the one place that must always release the mic.
      if (streamRef.current) {
        try { streamRef.current.getTracks().forEach(t => t.stop()) } catch (err) { console.warn('[useGemSpeech] Failed to release mic stream during cleanup', err) }
        streamRef.current = null
      }
      if (wsRef.current) try { wsRef.current.close() } catch (err) { console.warn('[useGemSpeech] Failed to close audio socket during cleanup', err) }
    }
  }, [clearMaxRecordingTimer, connect])

  // Start recording: request mic, start MediaRecorder, stream chunks to WS
  const startRecording = useCallback(async () => {
    if (isRecording) return
    if (!wsRef.current || wsRef.current.readyState !== WebSocket.OPEN) {
      const msg = 'Voice WebSocket not connected'
      reportError(msg)
      return
    }

    try {
      const warmStream = keepStreamWarm
        && streamRef.current
        && streamRef.current.getAudioTracks().some((t) => t.readyState === 'live')
        ? streamRef.current
        : null
      const stream = warmStream || await navigator.mediaDevices.getUserMedia({ audio: true })
      streamRef.current = stream
      chunkSeqRef.current = 0
      terminalResultHandledRef.current = false
      clearMaxRecordingTimer()

      // Tell gateway to start recording
      wsRef.current.send(JSON.stringify({ type: 'start_recording' }))

      const options = pickRecorderOptions()
      const recorder = new MediaRecorder(stream, options)
      recorderRef.current = recorder

      recorder.ondataavailable = async (e) => {
        if (e.data.size > 0 && wsRef.current?.readyState === WebSocket.OPEN) {
          const buf = await e.data.arrayBuffer()
          const b64 = arrayBufferToBase64(buf)
          chunkSeqRef.current++
          wsRef.current.send(JSON.stringify({
            type: 'audio_chunk',
            chunk: b64,
            sequence: chunkSeqRef.current
          }))
        }
      }

      recorder.onstop = () => {
        if (skipNextStopMessageRef.current) {
          skipNextStopMessageRef.current = false
          return
        }
        // Tell gateway to stop and finalize
        if (wsRef.current?.readyState === WebSocket.OPEN) {
          wsRef.current.send(JSON.stringify({
            type: 'stop_recording',
            lastSequence: chunkSeqRef.current
          }))
        }
      }

      const chunkMs = Math.max(100, Number(chunkIntervalMs) || 250)
      recorder.start(chunkMs)
      recordingActiveRef.current = true
      setIsRecording(true)
      setError(null)
      if (callbacksRef.current.onRecordingStart) callbacksRef.current.onRecordingStart()
      console.log('[useGemSpeech] Recording started')
      maxRecordingTimerRef.current = setTimeout(() => {
        console.warn('[useGemSpeech] Max recording window reached; stopping before gateway rejects audio')
        if (stopRecordingRef.current) stopRecordingRef.current()
      }, Math.max(1000, Number(maxRecordingMs) || DEFAULT_MAX_RECORDING_MS))

      // --- Voice Activity Detection (VAD) ---
      // Auto-stop when user stops talking after the configured silence window.
      if (autoStopEnabled) {
        try {
          const audioCtx = new (window.AudioContext || window.webkitAudioContext)()
          const source = audioCtx.createMediaStreamSource(stream)
          const analyser = audioCtx.createAnalyser()
          analyser.fftSize = 512
          analyser.smoothingTimeConstant = 0.3
          source.connect(analyser)

          const dataArray = new Uint8Array(analyser.frequencyBinCount)
          const SILENCE_THRESHOLD = 15 // RMS below this = silence
          const SILENCE_DURATION_MS = Math.max(300, Number(silenceDurationMs) || 1200)
          const MIN_SPEECH_MS = Math.max(100, Number(minSpeechMs) || 350)
          let speechDetectedAt = 0
          let silenceStartedAt = 0
          let vadActive = true

          const checkVAD = () => {
            if (!vadActive) return
            analyser.getByteTimeDomainData(dataArray)

            // Calculate RMS
            let sum = 0
            for (let i = 0; i < dataArray.length; i++) {
              const v = (dataArray[i] - 128) / 128
              sum += v * v
            }
            const rms = Math.sqrt(sum / dataArray.length) * 100

            const now = Date.now()
            if (rms > SILENCE_THRESHOLD) {
              // Speech detected
              if (!speechDetectedAt) speechDetectedAt = now
              silenceStartedAt = 0
            } else if (speechDetectedAt && (now - speechDetectedAt > MIN_SPEECH_MS)) {
              // Silence after speech
              if (!silenceStartedAt) silenceStartedAt = now
              if (now - silenceStartedAt > SILENCE_DURATION_MS) {
                console.log('[useGemSpeech] VAD: silence detected, auto-stopping')
                vadActive = false
                if (stopRecordingRef.current) stopRecordingRef.current()
                return
              }
            }

            requestAnimationFrame(checkVAD)
          }

          requestAnimationFrame(checkVAD)
          vadRef.current = { audioCtx, vadActive: true, stop: () => { vadActive = false; try { audioCtx.close() } catch {} } }
        } catch (vadErr) {
          console.warn('[useGemSpeech] VAD setup failed (non-critical):', vadErr.message)
        }
      }
    } catch (err) {
      const msg = err.name === 'NotAllowedError'
        ? 'Microphone permission denied. Please allow microphone access.'
        : `Microphone error: ${err.message}`
      reportError(msg)
      clearMaxRecordingTimer()
      recordingActiveRef.current = false
      setIsRecording(false)
    }
  }, [autoStopEnabled, chunkIntervalMs, clearMaxRecordingTimer, isRecording, keepStreamWarm, maxRecordingMs, minSpeechMs, reportError, silenceDurationMs])

  // Stop recording
  const stopRecording = useCallback((options = {}) => {
    const wasRecording = recordingActiveRef.current ||
      (recorderRef.current && recorderRef.current.state !== 'inactive') ||
      !!streamRef.current
    const notifyGateway = options.notifyGateway !== false

    clearMaxRecordingTimer()

    // Clean up VAD
    if (vadRef.current) {
      vadRef.current.stop()
      vadRef.current = null
    }
    if (recorderRef.current && recorderRef.current.state !== 'inactive') {
      skipNextStopMessageRef.current = !notifyGateway
      recorderRef.current.stop()
    }
    if (streamRef.current && !keepStreamWarm) {
      streamRef.current.getTracks().forEach(t => t.stop())
      streamRef.current = null
    }
    recordingActiveRef.current = false
    setIsRecording(false)
    if (wasRecording && callbacksRef.current.onRecordingStop) callbacksRef.current.onRecordingStop()
    console.log('[useGemSpeech] Recording stopped')
  }, [clearMaxRecordingTimer, keepStreamWarm])

  // Keep stopRecordingRef in sync so VAD callback can call it
  useEffect(() => {
    stopRecordingRef.current = stopRecording
  }, [stopRecording])

  const toggleMic = useCallback(() => {
    if (isRecording) {
      stopRecording()
      return
    }
    startRecording()
  }, [isRecording, startRecording, stopRecording])

  return {
    isRecording,
    wsConnected,
    transcript,
    lastTranscript: transcript,
    error,
    warning: error,
    toggleMic,
    startRecording,
    stopRecording
  }
}
