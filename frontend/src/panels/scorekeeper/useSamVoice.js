/**
 * Arcade Assistant Human Index
 * Owner: ScoreKeeper Sam | Panel: sam | Layer: Frontend hook (extracted from ScoreKeeperPanel.jsx)
 * Purpose: Owns Sam's Web Speech API microphone capture lifecycle (recognition
 * init, transcript handling, auto-send debounce/dedup, mic toggle). Surfaces
 * voice-draft UI state plus the recognition refs the panel's submitChatMessage /
 * handleChatInputChange still read and write.
 * Safety: Behavior-identical extraction; bodies verbatim from ScoreKeeperPanel.jsx;
 * only closure deps (isProcessing, submitChatMessageRef, setAiStatus, setInputMessage) became args.
 * Related files: frontend/src/panels/scorekeeper/ScoreKeeperPanel.jsx.
 */
import { useState, useEffect, useRef, useCallback } from 'react'

export function useSamVoice({ isProcessing, submitChatMessageRef, setAiStatus, setInputMessage }) {
  // Voice / Speech Recognition state
  const [isListening, setIsListening] = useState(false)
  const [isSamSpeaking, setIsSamSpeaking] = useState(false)
  const [voiceDraftMessage, setVoiceDraftMessage] = useState('')
  const [voiceDraftStatus, setVoiceDraftStatus] = useState('')
  const recognitionRef = useRef(null)
  const voiceSessionRef = useRef({ id: 0, transcript: '', sent: false, error: false })
  const voiceAutoSendInFlightRef = useRef('')
  const voiceAutoSendTimerRef = useRef(null)
  const lastAutoSentTranscriptRef = useRef({ sessionId: 0, transcript: '' })

  // Initialize Web Speech API recognition.
  useEffect(() => {
    const SpeechRecognition = window.SpeechRecognition || window.webkitSpeechRecognition
    if (!SpeechRecognition) {
      return undefined
    }

    const recognition = new SpeechRecognition()
    recognition.continuous = false
    recognition.interimResults = false
    recognition.lang = 'en-US'
    let finalTranscript = ''

    recognition.onresult = (event) => {
      const transcript = event.results[0]?.[0]?.transcript?.trim()
      if (transcript) {
        finalTranscript = transcript
        voiceSessionRef.current.transcript = transcript
        setInputMessage(transcript)
        setVoiceDraftStatus('transcribing')
        setVoiceDraftMessage('Transcribing...')
      }
    }

    recognition.onend = () => {
      setIsListening(false)
      const session = voiceSessionRef.current
      const transcript = (session.transcript || finalTranscript || '').trim()
      finalTranscript = ''

      if (session.error && !transcript) return

      if (!transcript) {
        setVoiceDraftStatus('no-audio')
        setVoiceDraftMessage('No speech detected. Try again when you are ready.')
        setAiStatus('No speech detected')
        return
      }

      if (session.sent) return

      session.sent = true
      setInputMessage(transcript)
      setVoiceDraftStatus('final')
      setVoiceDraftMessage(transcript)
      setAiStatus('Transcribing...')

      if (voiceAutoSendTimerRef.current) {
        clearTimeout(voiceAutoSendTimerRef.current)
      }
      voiceAutoSendInFlightRef.current = transcript
      const sessionId = session.id
      voiceAutoSendTimerRef.current = setTimeout(async () => {
        voiceAutoSendTimerRef.current = null
        if (voiceAutoSendInFlightRef.current !== transcript) return
        if (
          lastAutoSentTranscriptRef.current.sessionId === sessionId &&
          lastAutoSentTranscriptRef.current.transcript === transcript
        ) {
          voiceAutoSendInFlightRef.current = ''
          return
        }
        const sent = await submitChatMessageRef.current?.(transcript, { source: 'voice', sessionId })
        if (!sent && voiceAutoSendInFlightRef.current === transcript) {
          voiceAutoSendInFlightRef.current = ''
        }
      }, 150)
    }
    recognition.onerror = (event) => {
      const transcript = (voiceSessionRef.current.transcript || finalTranscript || '').trim()
      voiceSessionRef.current.error = true
      setIsListening(false)
      if (event?.error === 'aborted' && transcript) return
      if (event?.error === 'no-speech' || !transcript) {
        setVoiceDraftStatus('no-audio')
        setVoiceDraftMessage('No speech detected. Try again when you are ready.')
        setAiStatus('No speech detected')
        return
      }
      setVoiceDraftStatus('error')
      setVoiceDraftMessage('Voice input failed. Try again when you are ready.')
      setAiStatus('Voice input failed')
    }

    recognitionRef.current = recognition

    return () => {
      if (voiceAutoSendTimerRef.current) clearTimeout(voiceAutoSendTimerRef.current)
      try { recognition.abort() } catch { /* ignore */ }
    }
  }, [])

  const toggleListening = useCallback(() => {
    const recognition = recognitionRef.current
    if (!recognition) {
      setVoiceDraftStatus('error')
      setVoiceDraftMessage('Voice input is not supported in this browser.')
      setAiStatus('Voice unavailable')
      return
    }

    if (isProcessing) {
      setVoiceDraftStatus('blocked')
      setVoiceDraftMessage('Sam is still responding. Try the mic again when he is ready.')
      setAiStatus('Sam is still responding')
      return
    }

    if (isListening) {
      setVoiceDraftStatus('transcribing')
      setVoiceDraftMessage('Transcribing...')
      try { recognition.stop() } catch { /* already stopped */ }
    } else {
      try {
        voiceSessionRef.current = { id: voiceSessionRef.current.id + 1, transcript: '', sent: false, error: false }
        if (voiceAutoSendTimerRef.current) {
          clearTimeout(voiceAutoSendTimerRef.current)
          voiceAutoSendTimerRef.current = null
        }
        voiceAutoSendInFlightRef.current = ''
        setInputMessage('')
        setVoiceDraftStatus('listening')
        setVoiceDraftMessage('Listening...')
        setAiStatus('Listening...')
        recognition.start()
        setIsListening(true)
      } catch {
        setVoiceDraftStatus('error')
        setVoiceDraftMessage('Voice input is already active.')
      }
    }
  }, [isListening, isProcessing])

  const warning = ['blocked', 'error', 'no-audio'].includes(voiceDraftStatus) ? voiceDraftMessage : ''

  return {
    isListening, isSamSpeaking, setIsSamSpeaking, voiceDraftMessage, voiceDraftStatus, toggleListening,
    wsConnected: null, warning,
    // extra surface the panel's submitChatMessage / handleChatInputChange still read/write:
    setVoiceDraftMessage, setVoiceDraftStatus, voiceSessionRef, voiceAutoSendInFlightRef, voiceAutoSendTimerRef, lastAutoSentTranscriptRef,
  }
}

export default useSamVoice
