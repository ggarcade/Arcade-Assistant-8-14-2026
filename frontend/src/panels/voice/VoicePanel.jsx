import React, { useCallback, useEffect, useRef, useState, useMemo } from 'react'
import { PanelShell } from '../_kit'
import { EngineeringBaySidebar, ENGINEERING_BAY_EMPTY_CHAT_PLACEHOLDER, deriveMicHandlersPhase } from '../_kit/EngineeringBaySidebar'
import '../_kit/EngineeringBaySidebar.css'
import './voice.css'
import { getConsent, getPrimaryProfile, saveAndBroadcastProfile } from '../../services/profileClient'
import { speakAsVicky, stopSpeaking } from '../../services/ttsClient'
import { getPlayerTendencies, startPlayerSession } from '../../services/playerTrackingClient'
import { useProfileContext } from '../../context/ProfileContext'
import useGemSpeech from '../../hooks/useGemSpeech'
import { getGatewayUrl } from '../../services/gateway'
import { buildStandardHeaders } from '../../utils/identity'
import { assembleVickyContext, buildVickyGreeting } from './vickyContextAssembler'

// Use gateway port 8787 in dev mode, or current origin in production
const GATEWAY = window.location.port === '5173' ? getGatewayUrl() : window.location.origin

// Helper functions - must be defined before component
const buildDefaultPlayers = () => ([
  { user: 'None', controller: 'Joystick 1' },
  { user: 'None', controller: 'Joystick 2' },
  { user: 'None', controller: 'Joystick 3' },
  { user: 'None', controller: 'Joystick 4' }
])

const createDefaultPreferences = () => ({
  voiceAssignments: {},
  vocabulary: '',
  players: buildDefaultPlayers()
})

const normalizePlayerId = (raw = '', fallback = 'guest') => {
  const source = String(raw || '').trim().toLowerCase()
  if (!source) return fallback
  const cleaned = source
    .replace(/\s+/g, '_')
    .replace(/[^a-z0-9_-]/g, '')
    .replace(/_+/g, '_')
    .replace(/^_+|_+$/g, '')
  return cleaned || fallback
}

const resolvePrimaryPlayerSlot = (players = [], displayName = '') => {
  const normalizedName = String(displayName || '').trim().toLowerCase()
  if (normalizedName) {
    const exactMatch = players.findIndex(player => String(player?.user || '').trim().toLowerCase() === normalizedName)
    if (exactMatch >= 0) return exactMatch
  }
  const assignedSeat = players.findIndex(player => {
    const user = String(player?.user || '').trim().toLowerCase()
    return user && user !== 'none' && user !== 'guest'
  })
  return assignedSeat >= 0 ? assignedSeat : 0
}

const toSessionPlayers = (players = []) => {
  const seats = []
  for (let index = 0; index < 4; index += 1) {
    const slot = players[index] || {}
    const position = index + 1
    const seat = `P${position}`
    const user = String(slot.user || 'None').trim() || 'None'
    const occupied = user.toLowerCase() !== 'none'
    const name = occupied ? user : `Open Seat ${position}`
    seats.push({
      id: occupied ? normalizePlayerId(user, `player_${position}`) : `guest_p${position}`,
      name,
      user,
      controller: slot.controller || `Joystick ${position}`,
      position,
      seat,
      occupied
    })
  }
  return seats
}
const defaultVocabularyText = 'I call the cabinet "the machine"\nPrefer scanline filter at 50%\nAlways play with sound at 60%'
const DEFAULT_USER_OPTIONS = ['None', 'Dad', 'Mom', 'Kid Y', 'Kid Z', 'Guest']
const FULL_CONSENT_SCOPES = ['network_participation', 'activity_tracking', 'leaderboard_public', 'profile_personalization']
const VICKY_CAPTURE_THRESHOLDS = {
  silenceDurationMs: 1200,
  minSpeechMs: 350,
  chunkIntervalMs: 250,
}
// Preserved prototype listener; disabled until /api/doc/ws/events is exposed through the gateway.
// TODO(vicky-v2): Flip when Doc health WS listener is smoke-tested
const VICKY_DOC_EVENTS_WS_ENABLED = false

const createGuestProfileSnapshot = () => ({
  displayName: 'Guest',
  initials: '',
  favoriteColor: '#c8ff00',
  avatar: '',
  userId: 'guest',
  consent: false,
  preferences: createDefaultPreferences()
})

const isVickyDiagnosticIntent = (value = '') => {
  const text = String(value || '').trim().toLowerCase()
  if (!text) return false
  return (
    text.includes("what's wrong with voice") ||
    text.includes('what is wrong with voice') ||
    text.includes("why didn't you hear me") ||
    text.includes('why did not you hear me') ||
    text.includes('why did you cut me off') ||
    text.includes('voice diagnostic') ||
    text.includes('diagnose my voice') ||
    text.includes('check my microphone') ||
    text.includes('who am i logged in as') ||
    text.includes('who am i using') ||
    text.includes('what profile am i using')
  )
}

/** Vicky persona config for EngineeringBaySidebar */
const VICKY_PERSONA = {
  id: 'vicky',
  name: 'VICKY',
  icon: '\uD83C\uDFA4',
  icon2: '\uD83D\uDDE3\uFE0F',
  // Softened from #c8ff00 / 0.35 glow; the raw lime was too bright
  // against the dark sidebar background.
  accentColor: '#a3e635',
  accentGlow: 'rgba(163, 230, 53, 0.22)',
  scannerLabel: 'Listening.',
  voiceProfile: 'vicky',
  chatEndpoint: '/api/local/vicky/chat',
  buildGreeting: buildVickyGreeting,
  exitMessage: 'Vicky diagnosis mode is closed.',
  emptyHint: ENGINEERING_BAY_EMPTY_CHAT_PLACEHOLDER,
  chips: [
    { id: 'profiles', label: 'Show profiles', prompt: 'Show me all user voice profiles.' },
    { id: 'tts', label: 'Test TTS', prompt: 'Read a test sentence aloud so I can hear the TTS voice.' },
    { id: 'vocab', label: 'Custom vocabulary', prompt: 'Help me set up custom vocabulary for voice commands.' },
    { id: 'consent', label: 'Privacy settings', prompt: 'Show me the current voice consent and privacy settings.' },
  ],
};
const ADD_USER_OPTION_VALUE = '__add_user__'

export default function VoicePanel() {
  // Voice panel state
  const [chatOpen, setChatOpen] = useState(false)
  const [messages, setMessages] = useState([
    { role: 'assistant', text: 'Hi! I\'m your Voice Assistant. You can type or use voice commands to interact with me. How can I help you today?' }
  ])
  const [input, setInput] = useState('')
  const [warn, setWarn] = useState('')
  const [consent, setConsent] = useState({ accepted: false, consentVersion: '2.0', scopes: [] })
  const [showConsent, setShowConsent] = useState(false)
  const [consentReady, setConsentReady] = useState(false)
  const [guestMode, setGuestMode] = useState(false)
  const [consentError, setConsentError] = useState('')
  const [profile, setProfile] = useState(() => ({
    displayName: '',
    initials: '',
    favoriteColor: '#c8ff00',
    avatar: '',
    userId: '',
    consent: false,
    preferences: createDefaultPreferences()
  }))
  const { profile: sharedProfile, refreshProfile, setProfileSnapshot } = useProfileContext()

  // Session management state
  const [players, setPlayers] = useState(() => buildDefaultPlayers())
  const [customUsers, setCustomUsers] = useState([])

  // Voice settings state
  const [vocabText, setVocabText] = useState(defaultVocabularyText)
  // TODO(vicky-v2): Build per-tenant voice assignment form
  const [voiceAssignments, setVoiceAssignments] = useState({})
  // TODO(vicky-v2): Standardize on Literal["P1","P2","P3","P4"]
  const [playerPosition, setPlayerPosition] = useState('P1')

  const [shareInFlight, setShareInFlight] = useState(null)
  const [shareFeedback, setShareFeedback] = useState('')
  const [saveToast, setSaveToast] = useState('')
  const [isSaving, setIsSaving] = useState(false)
  const [addUserModal, setAddUserModal] = useState({ open: false, playerIndex: null, value: '' })

  // Refs
  const vocabRef = useRef(null)
  const welcomedProfileRef = useRef('')
  const handoffProcessedRef = useRef(null)
  const vickySendRef = useRef(null)
  const vickyDiagnosticControlsRef = useRef(null)

  const [isChatLoading, setIsChatLoading] = useState(false)
  const [isSpeaking, setIsSpeaking] = useState(false)
  const [autoStopEnabled, setAutoStopEnabled] = useState(true) // User can toggle this
  const [vickyVoiceWarningMessage, setVickyVoiceWarningMessage] = useState('')
  const [vickyReadiness, setVickyReadiness] = useState(null)
  const primaryUserId = sharedProfile?.userId || profile.userId || 'guest'
  const primaryUserName = ((sharedProfile?.displayName || profile.displayName || 'Guest').trim()) || 'Guest'
  const [tendenciesData, setTendenciesData] = useState(null)
  const [tendenciesStatus, setTendenciesStatus] = useState('idle')
  const userOptions = useMemo(() => {
    const extras = customUsers.filter(name => !DEFAULT_USER_OPTIONS.includes(name))
    return [...DEFAULT_USER_OPTIONS, ...extras]
  }, [customUsers])
  const sessionPlayers = useMemo(() => toSessionPlayers(players), [players])

  const chatWithVicky = useCallback(async ({ text, actionType }) => {
    const profileName = (sharedProfile?.displayName || profile.displayName || '').trim() || 'Guest'
    const profileContext = {
      name: profileName,
      userId: sharedProfile?.userId || profile.userId || 'profile',
      initials: sharedProfile?.initials || profile.initials,
      favoriteColor: sharedProfile?.favoriteColor || profile.favoriteColor,
      preferences: sharedProfile?.preferences || profile.preferences
    }

    const response = await fetch(`${GATEWAY}${VICKY_PERSONA.chatEndpoint}`, {
      method: 'POST',
      headers: buildStandardHeaders({
        panel: 'voice',
        scope: 'state',
        extraHeaders: { 'Content-Type': 'application/json' }
      }),
      body: JSON.stringify({
        message: text,
        extraContext: {
          panel: 'voice',
          actionType,
          profile: profileContext,
          currentPlayers: players
        }
      })
    })

    const body = await response.json().catch(() => ({}))
    if (!response.ok) {
      throw new Error(body?.detail || body?.error || 'Vicky chat request failed')
    }

    if (typeof body?.reply === 'string' && body.reply.trim()) {
      return body.reply.trim()
    }
    return 'Ready.'
  }, [players, profile, sharedProfile])

  const forwardTranscriptToDewey = useCallback(async ({ transcript, profileName }) => {
    const response = await fetch(`${GATEWAY}/api/local/dewey/chat`, {
      method: 'POST',
      headers: buildStandardHeaders({
        panel: 'dewey',
        scope: 'state',
        extraHeaders: { 'Content-Type': 'application/json' }
      }),
      body: JSON.stringify({
        message: [
          `A transcript was forwarded by Vicky for ${profileName}.`,
          'Acknowledge it briefly and offer one helpful follow-up suggestion.',
          '',
          transcript
        ].join('\n'),
        user_name: profileName,
        preference_summary: 'Transcript forwarded from Vicky voice panel. Keep the reply brief, welcoming, and useful.',
        conversation_history: []
      })
    })

    if (!response.ok) {
      const errorText = await response.text().catch(() => '')
      let detail = response.statusText
      if (errorText) {
        try {
          const parsed = JSON.parse(errorText)
          detail = parsed?.detail || detail
        } catch {
          detail = errorText
        }
      }
      throw new Error(detail || 'Dewey handoff request failed')
    }

    if (!response.body) {
      const text = await response.text().catch(() => '')
      return text.trim()
    }

    const reader = response.body.getReader()
    const decoder = new TextDecoder()
    let reply = ''
    let buffer = ''

    const processLine = (line) => {
      const payload = line.slice(6)
      try {
        const parsed = JSON.parse(payload)
        if (parsed?.delta) {
          reply += String(parsed.delta)
        }
      } catch {
        reply += payload
      }
    }

    while (true) {
      const { done, value } = await reader.read()
      if (done) break
      buffer += decoder.decode(value, { stream: true })

      const events = buffer.split('\n\n')
      buffer = events.pop() || ''

      for (const event of events) {
        const lines = event.split('\n').filter(line => line.startsWith('data: '))
        for (const line of lines) processLine(line)
      }
    }

    buffer += decoder.decode()
    if (buffer.trim()) {
      const lines = buffer.split('\n').filter(line => line.startsWith('data: '))
      for (const line of lines) processLine(line)
    }

    return reply.trim()
  }, [])

  // ---- Try voice lighting command via SSE (returns tts_response if recognized) ----
  const tryLightingCommand = useCallback(async (text) => {
    try {
      const response = await fetch(`${GATEWAY}/api/voice/lighting-command`, {
        method: 'POST',
        headers: buildStandardHeaders({
          panel: 'voice',
          scope: 'state',
          turnMode: 'voice',
          extraHeaders: { 'Content-Type': 'application/json' }
        }),
        body: JSON.stringify({ transcript: text, user_id: primaryUserId })
      })
      if (!response.ok) return null

      // Read SSE stream for final result
      const reader = response.body.getReader()
      const decoder = new TextDecoder()
      let lastEvent = null

      while (true) {
        const { done, value } = await reader.read()
        if (done) break
        const chunk = decoder.decode(value, { stream: true })
        // Parse SSE lines: "data: {...}\n\n"
        const lines = chunk.split('\n').filter(l => l.startsWith('data: '))
        for (const line of lines) {
          try {
            const data = JSON.parse(line.slice(6))
            lastEvent = data
          } catch { /* skip malformed lines */ }
        }
      }

      // Check if the command was recognized and completed
      if (lastEvent?.status === 'complete' && lastEvent?.success) {
        return lastEvent  // Has tts_response, intent, etc.
      }
      if (lastEvent?.status === 'error' && lastEvent?.suggestion) {
        return null  // Not a lighting command Ã¢â‚¬â€ fall through to AI chat
      }
      return null
    } catch (err) {
      console.debug('[VoicePanel] Lighting command endpoint unavailable:', err.message)
      return null  // Backend down or error Ã¢â‚¬â€ fall through to AI chat
    }
  }, [primaryUserId])


  // Chat functionality
  const addMessage = useCallback((text, role) => {
    setMessages(prev => [...prev, { role, text: String(text ?? '') }])
  }, [])

  // ---- Voice transcription callback (wires useGemSpeech Ã¢â€ â€™ AI chat) ----
  // Retired: kept for local fallback history only. useGemSpeech is wired to
  // handleVisibleVoiceTranscript below so spoken turns land in the sidebar.
  const retiredVoiceTranscriptHandler = useCallback((text) => {
    if (!text) return
    // Display as user message
    addMessage(text, 'user')

    setIsChatLoading(true)

    // Step 1: Try as a lighting command first (SSE endpoint)
    tryLightingCommand(text).then(async (cmdResult) => {
      if (cmdResult) {
        // Lighting command recognized and applied Ã¢â‚¬â€ speak the confirmation
        const confirmText = cmdResult.tts_response || 'Lighting command applied.'
        addMessage(confirmText, 'assistant')
        try {
          setIsSpeaking(true)
          await speakAsVicky(confirmText)
        } catch (ttsError) {
          console.error('[VoicePanel] TTS playback failed:', ttsError)
        } finally {
          setIsSpeaking(false)
        }
        return  // Done Ã¢â‚¬â€ don't fall through to AI chat
      }

      // Step 2: Not a lighting command Ã¢â‚¬â€ send to AI chat (existing flow)
      try {
        const assistantText = await chatWithVicky({
          text,
          actionType: 'voice_transcript'
        })
        addMessage(String(assistantText), 'assistant')
        try {
          setIsSpeaking(true)
          await speakAsVicky(String(assistantText))
        } catch (ttsError) {
          console.error('[VoicePanel] TTS playback failed:', ttsError)
        } finally {
          setIsSpeaking(false)
        }
      } catch (error) {
        addMessage('Sorry, I encountered an error processing your request.', 'assistant')
        console.error('[VoicePanel] Voice transcript AI error:', error)
      }
    }).catch((error) => {
      addMessage('Sorry, I encountered an error processing your request.', 'assistant')
      console.error('[VoicePanel] Voice command pipeline error:', error)
    }).finally(() => {
      setIsChatLoading(false)
    })
  }, [addMessage, chatWithVicky, tryLightingCommand])

  const handleVisibleVoiceTranscript = useCallback((text) => {
    const transcript = String(text || '').trim()
    if (!transcript) return

    setVickyVoiceWarningMessage('')
    setChatOpen(true)
    setIsChatLoading(true)

    if (isVickyDiagnosticIntent(transcript)) {
      try {
        vickyDiagnosticControlsRef.current?.enter?.()
      } catch {
        // The transcript still flows into the visible chat below.
      }
    }

    tryLightingCommand(transcript).then(async (cmdResult) => {
      const sendToVisibleChat = vickySendRef.current
      if (cmdResult) {
        const confirmText = cmdResult.tts_response || 'Lighting command applied.'
        if (typeof sendToVisibleChat === 'function') {
          await sendToVisibleChat(transcript, {
            turnMode: 'voice',
            assistantReply: confirmText
          })
        } else {
          addMessage(transcript, 'user')
          addMessage(confirmText, 'assistant')
          await speakAsVicky(confirmText)
        }
        return
      }

      if (typeof sendToVisibleChat === 'function') {
        await sendToVisibleChat(transcript, { turnMode: 'voice' })
        return
      }

      const assistantText = await chatWithVicky({
        text: transcript,
        actionType: 'voice_transcript'
      })
      addMessage(transcript, 'user')
      addMessage(String(assistantText), 'assistant')
      await speakAsVicky(String(assistantText))
    }).catch((error) => {
      addMessage('Sorry, I encountered an error processing your request.', 'assistant')
      console.error('[VoicePanel] Voice command pipeline error:', error)
    }).finally(() => {
      setIsChatLoading(false)
    })
  }, [addMessage, chatWithVicky, tryLightingCommand])

  const handleVickyVoiceError = useCallback((message) => {
    const warning = String(message || 'Vicky voice transcription failed.').trim()
    console.warn('[VoicePanel] Voice transcription failed:', warning)
    setVickyVoiceWarningMessage(warning)
    setWarn(warning)
  }, [])

  const handleVickyVoiceNoAudio = useCallback(() => {
    const warning = 'Vicky did not hear speech. Try again closer to the mic.'
    console.warn('[VoicePanel] Voice transcription returned no audio.')
    setVickyVoiceWarningMessage(warning)
    setWarn(warning)
  }, [])

  // ---- Gem Speech Hook ----
  const {
    isRecording,
    wsConnected,
    transcript: vickyVoiceTranscript,
    lastTranscript,
    warning: speechWarning,
    startRecording: startVickyVoiceListening,
    stopRecording: stopVickyVoiceListening,
    toggleMic
  } = useGemSpeech({
    autoStopEnabled,
    panelName: 'voice',
    ...VICKY_CAPTURE_THRESHOLDS,
    maxRecordingMs: 28000,
    onRecordingStart: () => setVickyVoiceWarningMessage(''),
    onTranscript: handleVisibleVoiceTranscript,
    onError: handleVickyVoiceError,
    onNoAudio: handleVickyVoiceNoAudio
  })

  const vickyMicHandlers = useMemo(() => {
    const handlers = {
      isListening: isRecording,
      isRecording,
      wsConnected,
      startListening: startVickyVoiceListening,
      stopListening: stopVickyVoiceListening,
      startRecording: startVickyVoiceListening,
      stopRecording: stopVickyVoiceListening,
      toggleMic,
      onToggle: toggleMic,
      stopSpeaking,
      transcript: vickyVoiceTranscript,
      lastTranscript,
      warning: speechWarning || vickyVoiceWarningMessage
    }
    return {
      ...handlers,
      phase: deriveMicHandlersPhase(handlers)
    }
  }, [
    isRecording,
    lastTranscript,
    speechWarning,
    startVickyVoiceListening,
    stopVickyVoiceListening,
    toggleMic,
    vickyVoiceTranscript,
    vickyVoiceWarningMessage,
    wsConnected
  ])

  const buildVickyDiagnosisContext = useCallback(() => ({
    microphone: {
      permission: 'unknown',
    },
    speech: {
      recording: Boolean(isRecording),
      websocketConnected: Boolean(wsConnected),
      lastTranscript: lastTranscript || null,
      warning: speechWarning || null,
      autoStopEnabled: Boolean(autoStopEnabled),
    },
    vad: {
      autoStopEnabled: Boolean(autoStopEnabled),
      ...VICKY_CAPTURE_THRESHOLDS,
    },
    tts: {
      voiceProfile: 'vicky',
    },
    profile: {
      displayName: (sharedProfile || profile)?.displayName || 'Guest',
      userId: (sharedProfile || profile)?.userId || 'guest',
      initials: (sharedProfile || profile)?.initials || '',
      consent: Boolean((sharedProfile || profile)?.consent),
    },
    consent: {
      accepted: Boolean(consent?.accepted),
      version: consent?.consentVersion || null,
      scopes: Array.isArray(consent?.scopes) ? consent.scopes : [],
      error: consentError || null,
    },
    recentVoiceErrors: [speechWarning, warn, consentError].filter(Boolean),
  }), [
    autoStopEnabled,
    consent,
    consentError,
    isRecording,
    lastTranscript,
    profile,
    sharedProfile,
    speechWarning,
    warn,
    wsConnected,
  ])

  const refreshVickyReadiness = useCallback(async () => {
    try {
      const response = await fetch(`${GATEWAY}/api/local/vicky/diagnose`, {
        method: 'POST',
        headers: buildStandardHeaders({
          panel: 'voice',
          scope: 'state',
          extraHeaders: { 'Content-Type': 'application/json' }
        }),
        body: JSON.stringify({ context: buildVickyDiagnosisContext() })
      })
      if (!response.ok) return
      const body = await response.json()
      setVickyReadiness(body?.readiness || body || null)
    } catch {
      // Readiness is helpful context, not a blocker for using Vicky chat.
    }
  }, [buildVickyDiagnosisContext])

  useEffect(() => {
    if (chatOpen) refreshVickyReadiness()
  }, [chatOpen, refreshVickyReadiness])

  const vickyContextAssembler = useCallback(() => assembleVickyContext({
    profile: sharedProfile || profile,
    consent,
    consentReady,
    consentError,
    warn,
    isRecording,
    wsConnected,
    lastTranscript,
    speechWarning,
    autoStopEnabled,
    ...VICKY_CAPTURE_THRESHOLDS,
    vocabText,
    voiceAssignments,
    players,
  }), [
    sharedProfile,
    profile,
    consent,
    consentReady,
    consentError,
    warn,
    isRecording,
    wsConnected,
    lastTranscript,
    speechWarning,
    autoStopEnabled,
    vocabText,
    voiceAssignments,
    players,
  ])

  // Unified phase indicator: Listening > Thinking > Speaking > Idle
  const currentPhase = useMemo(() => {
    if (isSpeaking) return { label: 'Speaking', icon: '\uD83D\uDD0A', className: 'phase-speaking' }
    if (isChatLoading) return { label: 'Thinking', icon: '\uD83E\uDDE0', className: 'phase-thinking' }
    if (isRecording) return { label: 'Listening', icon: '\uD83C\uDFA4', className: 'phase-listening' }
    return { label: 'Idle', icon: '\uD83D\uDCA4', className: 'phase-idle' }
  }, [isSpeaking, isChatLoading, isRecording])

  // Surface hook warnings into VoicePanel's warn state
  useEffect(() => {
    if (speechWarning) setWarn(speechWarning)
  }, [speechWarning])


  const sendMessage = useCallback(async () => {
    const text = input.trim()
    if (!text) return

    addMessage(text, 'user')
    setInput('')

    const savedName = (sharedProfile?.displayName || profile.displayName || '').trim()
    const normalized = text.toLowerCase()
    const nameQuestion =
      normalized.includes('my name') ||
      normalized.includes('profile name') ||
      normalized.includes('who am i') ||
      normalized.includes('who i am') ||
      normalized.includes('do you know who i am') ||
      normalized.includes('do you know me') ||
      normalized.includes('know who i am') ||
      normalized.includes('what is my name') ||
      normalized.includes('what am i called')

    const profileQuestion =
      normalized.includes('what profile') ||
      normalized.includes('which profile') ||
      normalized.includes('current profile') ||
      normalized.includes('profile am i using') ||
      normalized.includes('profile am i in')

    if (nameQuestion || profileQuestion) {
      if (savedName) {
        addMessage(`Your profile name is ${savedName}.`, 'assistant')
      } else {
        addMessage('I do not see a saved profile name yet. Open the profile section above to set one, then I will remember it automatically.', 'assistant')
      }
      return
    }

    try {
      setIsChatLoading(true)
      const assistantText = await chatWithVicky({
        text,
        actionType: 'chat'
      })
      addMessage(String(assistantText), 'assistant')

      // Speak the response using Vicky's voice
      try {
        await speakAsVicky(String(assistantText))
      } catch (ttsError) {
        console.error('[VoicePanel] TTS playback failed:', ttsError)
        // Don't show warning here since text chat can work without TTS
      }
    } catch (error) {
      const errorMessage = 'Sorry, I encountered an error processing your request.'
      addMessage(errorMessage, 'assistant')
      console.error('[VoicePanel] sendMessage error:', error)
    }
    finally {
      setIsChatLoading(false)
    }
  }, [chatWithVicky, input, profile.displayName, sharedProfile?.displayName, addMessage])

  // Stop any ongoing TTS when this panel unmounts
  useEffect(() => () => { try { stopSpeaking() } catch { } }, [])

  // Session management
  const handleCopySetup = useCallback(async () => {
    try {
      const setupData = { players, timestamp: new Date().toISOString() }
      const link = `${window.location.origin}/assistants?agent=voice#setup=${btoa(JSON.stringify(setupData))}`

      if (navigator.clipboard?.writeText) {
        await navigator.clipboard.writeText(link)
        addMessage('Setup link copied to clipboard!', 'assistant')
      }
    } catch (error) {
      addMessage('Failed to copy setup link.', 'assistant')
    }
  }, [players, addMessage])

  const handleStartSession = useCallback(async () => {
    const activePlayers = players.filter(p => p.user !== 'None')
    addMessage(`Starting session with ${activePlayers.length} player(s): ${activePlayers.map(p => p.user).join(', ')}`, 'assistant')
    try {
      const fallbackUserId = (primaryUserId || profile.userId || profile.initials || primaryUserName || 'guest').trim()
      const resolvedUserId = (fallbackUserId || 'guest').slice(0, 8)
      await startPlayerSession({
        playerName: primaryUserName,
        playerId: resolvedUserId,
        players: sessionPlayers,
        panel: 'voice'
      })
    } catch (sessionError) {
      console.warn('[Voice Panel] Failed to start ScoreKeeper session:', sessionError)
    }
  }, [players, addMessage, primaryUserId, primaryUserName, sessionPlayers])

  // Handoff effect (handles Dewey Ã¢â€ â€™ Voice context handoff)
  useEffect(() => {
    const urlParams = new URLSearchParams(window.location.search)
    const handoffContext = urlParams.get('context')
    const hasHandoff = Boolean((handoffContext || '').trim())
    const noHandoff = urlParams.has('nohandoff')
    const shouldHandoff = hasHandoff && !noHandoff

    if (shouldHandoff && handoffContext !== handoffProcessedRef.current) {
      const welcomeMsg = `Hi! Dewey told me: "${handoffContext}"\n\nI'm Vicky, your voice assistant. I can help you with microphone setup, voice commands, and audio settings. What would you like me to help with?`
      handoffProcessedRef.current = handoffContext

      setMessages(prev => [...prev, { role: 'assistant', content: welcomeMsg, timestamp: Date.now() }])
      setChatOpen(true)
      speakAsVicky(welcomeMsg).catch(err => {
        console.warn('[VoicePanel] URL handoff TTS failed:', err)
      })
    }

    // Check for JSON handoff from Dewey (only when arriving via Dewey URL context)
    if (shouldHandoff) (async () => {
      try {
        const response = await fetch('/api/local/dewey/handoff/voice', {
          method: 'GET',
          headers: buildStandardHeaders({
            panel: 'voice',
            scope: 'state',
            extraHeaders: { 'Content-Type': 'application/json' }
          })
        })
        const text = await response.text()
        let data = null
        if (text) {
          try {
            data = JSON.parse(text)
          } catch {
            data = text
          }
        }

        if (data && data.handoff) {
          const rawSummary = typeof data.handoff.summary === 'string'
            ? data.handoff.summary
            : JSON.stringify(data.handoff)

          const summaryText = (rawSummary || '').trim()
          if (summaryText && summaryText !== handoffProcessedRef.current) {
            handoffProcessedRef.current = summaryText
            const welcomeMsg = `Dewey briefed me: "${summaryText}". I'm Vicky, ready to help with your voice setup!`

            setMessages(prev => [...prev, { role: 'assistant', content: welcomeMsg, timestamp: Date.now() }])
            setChatOpen(true)
            speakAsVicky(welcomeMsg).catch(err => {
              console.warn('[VoicePanel] JSON handoff TTS failed:', err)
            })
          }
        }
      } catch (err) {
        console.warn('[VoicePanel] Handoff fetch failed:', err)
      }
    })()
  }, [])

  // Auto-resize vocab textarea
  useEffect(() => {
    if (vocabRef.current) {
      vocabRef.current.style.height = 'auto'
      vocabRef.current.style.height = vocabRef.current.scrollHeight + 'px'
    }
  }, [vocabText])

  // Surface hook warnings in VoicePanel's warn state
  useEffect(() => {
    if (speechWarning) setWarn(speechWarning)
  }, [speechWarning])

  // Welcome the user when profile loads or changes
  useEffect(() => {
    const profileName = (sharedProfile?.displayName || '').trim()
    if (!profileName) return
    const isGuestProfile = (sharedProfile?.userId || '').toLowerCase() === 'guest' || profileName.toLowerCase() === 'guest'
    if (isGuestProfile) return
    if (welcomedProfileRef.current === profileName) return
    welcomedProfileRef.current = profileName

    startPlayerSession({
      playerName: profileName,
      playerId: sharedProfile?.userId || 'guest',
      players: sessionPlayers,
      panel: 'voice'
    }).then(() => {
      console.log('[VoicePanel] ScoreKeeper session started for:', profileName)
    }).catch((err) => {
      console.warn('[VoicePanel] Failed to auto-start session:', err)
    })

    const welcomeMessage = `Welcome, ${profileName}! I'm Vicky, your voice assistant. How can I help you today?`
    addMessage(welcomeMessage, 'assistant')

    // Speak the welcome message
    speakAsVicky(welcomeMessage).catch((err) => {
      console.error('[VoicePanel] Failed to speak welcome message:', err)
    })
  }, [sharedProfile?.displayName, sharedProfile?.userId, addMessage, sessionPlayers])

  // ---- Doc & LoRa Real-time Event Listener ----
  useEffect(() => {
    if (!VICKY_DOC_EVENTS_WS_ENABLED) return undefined

    let socket = null
    let reconnectTimer = null

    const connectDocWs = () => {
      // Use the same GATEWAY logic but switch to ws/wss protocol
      const wsUrl = GATEWAY.replace(/^http/, 'ws') + '/api/doc/ws/events'
      console.log('[VoicePanel] Connecting to Doc Health stream:', wsUrl)

      try {
        socket = new WebSocket(wsUrl)

        socket.onopen = () => {
          console.log('[VoicePanel] Connected to Doc Health WebSocket')
          socket.send('ping')
        }

        socket.onmessage = async (event) => {
          try {
            const data = JSON.parse(event.data)

            // Handle Remediation Events (LoRa)
            if (data.type === 'remediation') {
              const { game, result } = data
              if (result?.success) {
                const msg = `LoRa detected a crash in ${game}. Applying a JIT workaround: ${result.fix_detail || 'CLI flag injection'}. Re-launching now.`
                addMessage(msg, 'assistant')
                await speakAsVicky(msg)
              } else {
                const msg = `LoRa failed to repair ${game}. The game engine might require manual surgery. I've logged the crash report for Doc.`
                addMessage(msg, 'assistant')
                await speakAsVicky(msg)
              }
            }

            // Handle Hardware Detection Events (Doc)
            if (data.type === 'board_detected') {
              const { board_name } = data
              const msg = `Doc has detected a new ${board_name || 'arcade controller'}. Machine bio updated.`
              addMessage(msg, 'assistant')
              await speakAsVicky(msg)
            }

          } catch (e) {
            console.warn('[VoicePanel] Failed to parse Doc event:', e)
          }
        }

        socket.onclose = () => {
          console.log('[VoicePanel] Doc Health WS closed. Retrying in 5s...')
          reconnectTimer = setTimeout(connectDocWs, 5000)
        }

        socket.onerror = (err) => {
          console.error('[VoicePanel] Doc Health WS error:', err)
          socket.close()
        }
      } catch (err) {
        console.error('[VoicePanel] WebSocket setup failed:', err)
      }
    }

    connectDocWs()

    return () => {
      if (socket) socket.close()
      if (reconnectTimer) clearTimeout(reconnectTimer)
    }
  }, [addMessage])

  const quickCommands = {
    galaga: 'I pronounce "Galaga" as [guh-LAH-guh]',
    fighter: 'When I say "fighter", I mean Street Fighter II',
    continues: 'I call continues "extra guys"',
    cabinet: 'I call the cabinet "the machine"'
  }

  const addQuickCommand = useCallback((type) => {
    const command = quickCommands[type]
    if (vocabText.includes(command)) {
      addMessage('This command is already in your vocabulary!', 'assistant')
      return
    }
    setVocabText(prev => prev + '\n' + command)
  }, [vocabText, addMessage])

  const handlePlayerUserChange = useCallback((playerIndex, selectedValue) => {
    if (selectedValue === ADD_USER_OPTION_VALUE) {
      setAddUserModal({ open: true, playerIndex, value: '' })
      return
    }
    setPlayers(prev => {
      const next = [...prev]
      next[playerIndex] = { ...next[playerIndex], user: selectedValue }
      return next
    })
  }, [])

  const handleAddUserConfirm = useCallback(() => {
    const cleaned = (addUserModal.value || '').trim()
    if (!cleaned) return
    const playerIndex = addUserModal.playerIndex
    setPlayers(prev => {
      const next = [...prev]
      next[playerIndex] = { ...next[playerIndex], user: cleaned }
      return next
    })
    setCustomUsers(prev => (prev.includes(cleaned) ? prev : [...prev, cleaned]))
    addMessage(`Added ${cleaned} to Player ${playerIndex + 1}.`, 'assistant')
    setAddUserModal({ open: false, playerIndex: null, value: '' })
  }, [addUserModal, addMessage])

  // Load consent/profile on mount
  useEffect(() => {
    let isActive = true
    ;(async () => {
      try {
        const [c, primary] = await Promise.all([
          getConsent().catch(() => ({ accepted: false })),
          getPrimaryProfile().catch(() => ({ profile: {}, exists: false }))
        ])
        if (!isActive) return
        const storedConsent = c?.consent || { accepted: false, consentVersion: '2.0', scopes: [] }
        const primaryProfile = primary?.profile || {}
        const primaryName = String(primaryProfile.display_name || primaryProfile.displayName || '').trim()
        const accepted = !!(c?.accepted || storedConsent?.accepted)
        const primaryConsent = typeof primaryProfile.consent === 'boolean'
          ? primaryProfile.consent
          : !!primaryProfile.consent_active
        const hasSavedProfile = Boolean(primaryName) && !/^guest$/i.test(primaryName) && (primaryConsent || accepted)

        setConsent({
          accepted: hasSavedProfile,
          consentVersion: storedConsent?.consentVersion || '2.0',
          scopes: Array.isArray(storedConsent?.scopes) && storedConsent.scopes.length
            ? storedConsent.scopes
            : FULL_CONSENT_SCOPES
        })
        setGuestMode(false)
        setShowConsent(!hasSavedProfile)
        if (primaryProfile.player_position) {
          setPlayerPosition(primaryProfile.player_position)
        }
      } catch {
        if (!isActive) return
        setShowConsent(true)
      } finally {
        if (isActive) setConsentReady(true)
      }
    })()
    return () => {
      isActive = false
    }
  }, [])

  useEffect(() => {
    if (!sharedProfile) return
    const prefs = sharedProfile.preferences || {}
    const normalizedPlayers = Array.isArray(prefs.players) && prefs.players.length
      ? prefs.players.map(player => ({
        user: player?.user || 'Player',
        controller: player?.controller || 'Not Assigned'
      }))
      : buildDefaultPlayers()
    const normalizedAssignments = { ...(prefs.voiceAssignments || {}) }
    const hasSavedVocabulary = Object.prototype.hasOwnProperty.call(prefs || {}, 'vocabulary')
    const vocabularyFromProfile = typeof prefs.vocabulary === 'string' ? prefs.vocabulary : ''

    setPlayers(normalizedPlayers)
    setVoiceAssignments(normalizedAssignments)
    setVocabText(hasSavedVocabulary ? vocabularyFromProfile : defaultVocabularyText)
    setProfile({
      displayName: sharedProfile.displayName || '',
      initials: sharedProfile.initials || (sharedProfile.displayName || '').slice(0, 2).toUpperCase(),
      favoriteColor: sharedProfile.favoriteColor || '#c8ff00',
      avatar: sharedProfile.avatar || '',
      userId: sharedProfile.userId || '',
      consent: !!sharedProfile.consent,
      preferences: {
        voiceAssignments: normalizedAssignments,
        vocabulary: vocabularyFromProfile,
        players: normalizedPlayers,
        playerPosition: prefs.playerPosition || null
      }
    })
    setPlayerPosition(prefs.playerPosition || `P${resolvePrimaryPlayerSlot(normalizedPlayers, sharedProfile.displayName || '') + 1}`)
    setGuestMode((sharedProfile.userId || '').toLowerCase() === 'guest')
  }, [sharedProfile])

  useEffect(() => {
    const tendencyPlayerName = (primaryUserName || '').trim()
    if (!tendencyPlayerName || tendencyPlayerName.toLowerCase() === 'guest') {
      setTendenciesData(null)
      setTendenciesStatus('empty')
      return undefined
    }

    let cancelled = false
    setTendenciesStatus('loading')
    getPlayerTendencies(tendencyPlayerName, { panel: 'voice' })
      .then((data) => {
        if (cancelled) return
        setTendenciesData(data)
        setTendenciesStatus('ready')
      })
      .catch(() => {
        if (cancelled) return
        setTendenciesData(null)
        setTendenciesStatus('empty')
      })
    return () => {
      cancelled = true
    }
  }, [primaryUserName])

  const formatTendencyLabel = (key = '') => {
    return key.replace(/[_-]/g, ' ').replace(/\b\w/g, char => char.toUpperCase())
  }

  const formatTendencyValue = (value) => {
    if (Array.isArray(value)) return value.join(', ')
    if (value && typeof value === 'object') {
      return Object.entries(value).map(([k, v]) => `${formatTendencyLabel(k)}: ${v}`).join(' | ')
    }
    return String(value ?? '')
  }

  const tendencyEntries = useMemo(() => {
    if (!tendenciesData || typeof tendenciesData !== 'object') return []
    return Object.entries(tendenciesData).slice(0, 8)
  }, [tendenciesData])

  useEffect(() => {
    if (!sharedProfile?.displayName) return
    if (welcomedProfileRef.current === sharedProfile.displayName) return
    welcomedProfileRef.current = sharedProfile.displayName
    addMessage(`Profile loaded: ${sharedProfile.displayName}.`, 'assistant')
  }, [sharedProfile?.displayName, addMessage])

  const canSaveProfile = Boolean(
    consent?.accepted &&
    !guestMode &&
    (profile.displayName || '').trim()
  )

  const handleApplyConsent = useCallback(() => {
    setConsent({
      accepted: true,
      consentVersion: '2.0',
      scopes: FULL_CONSENT_SCOPES
    })
    setGuestMode(false)
    setShowConsent(false)
    setConsentError('')
  }, [])

  const handlePlayAsGuest = useCallback(() => {
    const guestProfile = createGuestProfileSnapshot()
    setConsent({ accepted: false, consentVersion: '2.0', scopes: [] })
    setGuestMode(true)
    setShowConsent(false)
    setConsentError('')
    setPlayerPosition('P1')
    setPlayers(buildDefaultPlayers())
    setVoiceAssignments({})
    setVocabText(defaultVocabularyText)
    setProfile(guestProfile)
    setProfileSnapshot(guestProfile)
    addMessage('Guest mode active. No profile will be saved; use Start Session only if you want a temporary guest play session.', 'assistant')
  }, [addMessage, setProfileSnapshot])

  const handleSaveProfile = useCallback(async ({ turnMode = 'chat' } = {}) => {
    if (guestMode) {
      setSaveToast('Guest mode active. No profile was broadcast; Start Session remains temporary.')
      setTimeout(() => setSaveToast(''), 4000)
      return
    }

    if (!consent?.accepted) {
      setConsentError('Choose Accept & Continue before saving a profile.')
      setShowConsent(true)
      return
    }

    const resolvedDisplayName = (profile.displayName || primaryUserName || '').trim()
    if (!resolvedDisplayName) {
      setSaveToast('Profile broadcast failed: display name is required.')
      setTimeout(() => setSaveToast(''), 5000)
      return
    }

    try {
      setIsSaving(true)
      console.log('[Voice Panel] Saving and broadcasting primary profile...')

      const fallbackUserId = (profile.userId || profile.initials || resolvedDisplayName || primaryUserName || 'guest').trim()
      const resolvedUserId = normalizePlayerId(fallbackUserId, 'guest').slice(0, 64)
      const resolvedInitials = (profile.initials || resolvedDisplayName.slice(0, 2)).trim().toUpperCase().slice(0, 8) || 'PL'
      const normalizedVocabulary = vocabText
        .split('\n')
        .map(line => line.trim())
        .filter(Boolean)
      const requestedSlot = /^P[1-4]$/i.test(playerPosition)
        ? Math.max(0, Math.min(3, Number(playerPosition.slice(1)) - 1))
        : resolvePrimaryPlayerSlot(players, resolvedDisplayName)
      const normalizedPlayers = players.map((player, index) => (
        index === requestedSlot
          ? { ...player, user: resolvedDisplayName }
          : player
      ))
      const resolvedPlayerPosition = `P${requestedSlot + 1}`
      const primaryPlayer = normalizedPlayers[requestedSlot] || { controller: 'Not Assigned' }
      const consentPayload = {
        accepted: true,
        consentVersion: consent?.consentVersion || '2.0',
        scopes: Array.isArray(consent?.scopes) && consent.scopes.length ? consent.scopes : FULL_CONSENT_SCOPES,
        userId: resolvedUserId
      }

      const preferencesPayload = {
        ...(profile.preferences || {}),
        voiceAssignments,
        vocabulary: vocabText,
        players: normalizedPlayers,
        playerPosition: resolvedPlayerPosition
      }
      const profilePayload = {
        user_id: resolvedUserId,
        display_name: resolvedDisplayName,
        initials: resolvedInitials,
        voice_prefs: voiceAssignments,
        vocabulary: normalizedVocabulary,
        training_phrases: [],
        // Include the full player assignment list so the broadcast/primary profile
        // round-trips controller assignments (prevents reset-to-None on reload).
        players: normalizedPlayers,
        player_position: resolvedPlayerPosition,
        controller_assignment: primaryPlayer.controller || 'Not Assigned',
        custom_vocabulary: normalizedVocabulary,
        consent: true,
        consent_active: true
      }

      console.log('[Voice Panel] Primary profile payload:', profilePayload)

      await saveAndBroadcastProfile({
        ...profilePayload,
        consent: consentPayload,
        consent_scopes: consentPayload.scopes,
        displayName: profilePayload.display_name,
        userId: profilePayload.user_id,
        voiceAssignments: voiceAssignments,
        playerPosition: resolvedPlayerPosition
      }, {
        panel: 'voice',
        turnMode
      })

      console.log('[Voice Panel] Primary profile saved and broadcast successfully')

      // Also update the local profile using the old method for compatibility
      const legacyPayload = {
        ...profile,
        displayName: profilePayload.display_name,
        initials: profilePayload.initials,
        userId: resolvedUserId,
        consent: true,
        preferences: preferencesPayload
      }

      refreshProfile()
      setConsent(consentPayload)
      setProfile(legacyPayload)
      setPlayers(normalizedPlayers)
      setPlayerPosition(resolvedPlayerPosition)
      setProfileSnapshot(legacyPayload)
      setGuestMode(false)

      // Update ScoreKeeper session context (Vicky is source of truth)
      try {
        await startPlayerSession({
          playerName: profilePayload.display_name,
          playerId: profilePayload.user_id,
          players: toSessionPlayers(normalizedPlayers),
          panel: 'voice'
        })
      } catch (sessionError) {
        console.warn('[Voice Panel] Failed to start ScoreKeeper session:', sessionError)
      }

      // Show success toast
      setSaveToast('Profile broadcast to all panels ✓')
      addMessage('Profile broadcast to all panels ✓', 'assistant')

      console.log('[Vicky] Profile broadcast complete:', profilePayload)

      // Auto-hide toast after 4 seconds
      setTimeout(() => setSaveToast(''), 4000)
    } catch (e) {
      console.error('[Voice Panel] Profile save error:', e)
      const errorMessage = e?.message || 'Failed to save profile'
      setSaveToast(`Profile broadcast failed: ${errorMessage}`)
      addMessage(`Profile broadcast failed: ${errorMessage}`, 'assistant')

      // Auto-hide error toast after 6 seconds
      setTimeout(() => setSaveToast(''), 6000)
    } finally {
      setIsSaving(false)
    }
  }, [
    guestMode,
    consent,
    profile,
    primaryUserName,
    voiceAssignments,
    vocabText,
    players,
    playerPosition,
    addMessage,
    refreshProfile,
    setProfileSnapshot
  ])

  // Dispatch capability_action calls from the EngineeringBaySidebar (Vicky's
  // prompt emits {capabilityId, action, payload}). Every branch maps to an
  // EXISTING endpoint or existing handler; no new routes are created here.
  // Turn mode ('chat' | 'voice') is forwarded as x-turn-mode so any backend
  // voice-write guard stays the authoritative boundary. The client only routes.
  const handleVickyCapabilityAction = useCallback(async (action, context = {}) => {
    const capabilityId = String(action?.capabilityId || '').trim()
    const payload = action?.payload || {}
    const mode = String(context?.mode || 'chat').trim().toLowerCase()

    // voice.status: read the current primary profile (read-only).
    if (capabilityId === 'voice.status') {
      const current = await getPrimaryProfile().catch(() => null)
      const name = current?.display_name || current?.displayName || profile.displayName || 'Guest'
      return { role: 'system', message: `Current voice profile: ${name}.` }
    }

    // voice.profile_save: use the bundled Vicky save lane. Voice is blocked
    // before the write; chat/UI confirmation may persist the active actor.
    if (capabilityId === 'voice.profile_save') {
      if (mode === 'voice') {
        return {
          role: 'system',
          message: 'Blocked: voice cannot save profiles or consent. Use the profile panel controls or regular chat confirmation.'
        }
      }
      await handleSaveProfile({ turnMode: mode })
      return { role: 'system', message: 'Profile save requested. Review the broadcast result above.' }
    }

    // voice.position_assign: set the seat that the next confirmed profile save
    // persists through /api/local/profile/save-and-broadcast.
    if (capabilityId === 'voice.position_assign') {
      const requested = String(payload.position || payload.seat || '').trim().toUpperCase()
      if (!/^P[1-4]$/.test(requested)) {
        return { role: 'system', message: 'Position assign needs a seat P1-P4 in the payload.' }
      }
      setPlayerPosition(requested)
      return { role: 'system', message: `Seat set to ${requested}. Save the profile to persist it.` }
    }

    // voice.vocab_update: existing POST /api/voice/update-user-vocab note.
    if (capabilityId === 'voice.vocab_update') {
      if (mode === 'voice') {
        return {
          role: 'system',
          message: 'Blocked: voice cannot save custom vocabulary. Use regular chat or the panel controls to confirm it.'
        }
      }
      const alias = String(payload.alias || '').trim()
      const canonical = String(payload.canonical || '').trim()
      if (!alias || !canonical) {
        return { role: 'system', message: 'Vocab update needs both alias and canonical words in the payload.' }
      }
      const userId = String(payload.userId || primaryUserId || 'guest').trim()
      const params = new URLSearchParams({ user_id: userId, alias, canonical })
      const response = await fetch(`${GATEWAY}/api/voice/update-user-vocab?${params.toString()}`, {
        method: 'POST',
        headers: buildStandardHeaders({
          panel: 'voice',
          scope: 'config',
          extraHeaders: { 'Content-Type': 'application/json', 'x-turn-mode': mode }
        })
      })
      const body = await response.json().catch(() => ({}))
      if (!response.ok) {
        return { role: 'system', message: `Vocab update failed (${response.status}).` }
      }
      return { role: 'system', message: body?.message || `Vocab alias added: ${alias} -> ${canonical}.` }
    }

    throw new Error(`Unsupported Vicky capability action: ${capabilityId || 'missing capability'}`)
  }, [handleSaveProfile, primaryUserId, profile.displayName])

  const forwardTranscript = useCallback(async (target) => {
    const transcript = (lastTranscript || '').trim()
    if (!transcript) {
      setWarn('No transcript available to share yet.')
      return
    }
    setShareFeedback('')
    setShareInFlight(target)
    const profileName = profile.displayName || 'Guest'
    const profileId = profile.userId || 'profile'
    try {
      if (target === 'launchbox') {
        const response = await fetch(`${GATEWAY}/api/local/lora/chat`, {
          method: 'POST',
          headers: buildStandardHeaders({
            panel: 'voice',
            scope: 'state',
            extraHeaders: {
              'Content-Type': 'application/json',
              'x-user-profile': profileId,
              'x-user-name': profileName
            }
          }),
          body: JSON.stringify({
            messages: [
              {
                role: 'user',
                content: `[Forwarded from Vicky for ${profileName}]\n${transcript}`
              }
            ],
            extraContext: {
              forwardedBy: 'voice',
              sourcePanel: 'voice',
              profile: {
                id: profileId,
                name: profileName
              },
              players,
              vocabulary: vocabText,
              consentAccepted: !!consent?.accepted
            }
          })
        })
        const body = await response.json().catch(() => ({}))
        if (!response.ok) {
          throw new Error(body?.detail || body?.error || 'LoRa rejected transcript')
        }
        if (body?.reply) {
          addMessage(`LoRa replied: ${body.reply}`, 'assistant')
        } else {
          addMessage('Transcript sent to LaunchBox LoRa.', 'assistant')
        }
        setShareFeedback('Transcript shared with LaunchBox LoRa.')
        return
      }

      const reply = await forwardTranscriptToDewey({ transcript, profileName })
      if (reply) {
        addMessage(`Dewey replied: ${reply}`, 'assistant')
      } else {
        addMessage('Transcript sent to Dewey.', 'assistant')
      }
      setShareFeedback('Transcript shared with Dewey.')
    } catch (error) {
      console.error('[VoicePanel] Failed to share transcript', error)
      setWarn(error?.message || 'Failed to share transcript. Try again.')
    } finally {
      setShareInFlight(null)
    }
  }, [lastTranscript, profile, players, vocabText, consent, addMessage, forwardTranscriptToDewey])

  useEffect(() => {
    if (!shareFeedback) return
    const timer = setTimeout(() => setShareFeedback(''), 4000)
    return () => clearTimeout(timer)
  }, [shareFeedback])

  return (
    <div className="eb-layout">
      <div className="eb-layout__main">
        <PanelShell
          title="Voice Assistant"
          subtitle="Personalization & AI Training Hub"
          icon={
            <img
              src="/vicky-avatar.jpeg"
              alt="Vicky"
              style={{
                width: '48px',
                height: '48px',
                borderRadius: '50%',
                border: '2px solid rgba(0, 229, 255, 0.4)',
                boxShadow: '0 0 12px rgba(200, 255, 0, 0.4)',
                objectFit: 'cover'
              }}
            />
          }
          headerActions={
            <button
              className="chat-toggle-btn"
              onClick={() => setChatOpen(prev => !prev)}
              title={chatOpen ? "Close AI Chat" : "Open AI Chat Assistant"}
              aria-label={chatOpen ? "Close AI Chat" : "Open AI Chat Assistant"}
              aria-pressed={chatOpen}
              style={{ color: '#ffffff', fontSize: '15px', fontWeight: 700 }}
            >
              <span className="chat-icon">{chatOpen ? '\u2715' : '\uD83D\uDCAC'}</span>
              <span className="chat-label">{chatOpen ? 'Close Chat' : 'Chat with AI'}</span>
            </button>
          }
        >
          <div className="voice-panel">
            {showConsent && (
              <div className="consent-overlay" role="dialog" aria-modal="true" aria-label="Player consent" style={{ position: 'fixed', inset: 0, background: 'rgba(5,8,16,0.92)', zIndex: 50, display: 'flex', alignItems: 'center', justifyContent: 'center' }}>
                <div style={{ width: '640px', maxWidth: '94vw', background: '#0b1020', border: '1px solid #243144', borderRadius: 12, padding: '28px 32px', color: '#e5e7eb' }}>
                  <p style={{ margin: 0, color: '#c8ff00', fontSize: '0.95em', letterSpacing: '0.08em', textTransform: 'uppercase' }}>G&G Arcade</p>
                  <h2 style={{ marginTop: 10, marginBottom: 12, color: '#ffffff', fontSize: '1.55em' }}>Arcade Assistant Opt-In</h2>
                  <p style={{ marginTop: 0, marginBottom: 18, fontSize: '1em', lineHeight: 1.7, color: '#d1d5db' }}>
                    Arcade Assistant will track your game history, preferences, and session data to personalize your experience across all panels.
                  </p>
                  <p style={{ marginTop: 0, marginBottom: 0, color: '#9ca3af', lineHeight: 1.7 }}>
                    Accept to unlock profile registration. Choose Guest to avoid saving profile data; any play session starts only when you press Start Session.
                  </p>

                  {consentError && (
                    <div style={{ marginTop: 16, padding: '10px 12px', background: 'rgba(239,68,68,0.15)', border: '1px solid #ef4444', borderRadius: 6, color: '#fca5a5' }}>
                      {consentError}
                    </div>
                  )}

                  <div style={{ display: 'flex', gap: 12, marginTop: 22 }}>
                    <button className="btn" onClick={handleApplyConsent} aria-label="Accept and continue">Accept &amp; Continue</button>
                    <button className="btn btn-secondary" onClick={handlePlayAsGuest} aria-label="Play as guest">Play as Guest</button>
                  </div>
                </div>
              </div>
            )}

            {!consentReady && (
              <section className="section">
                <div className="tendencies-note">Loading privacy settings...</div>
              </section>
            )}

            <div style={{ display: consentReady && !showConsent ? undefined : 'none' }}>
            {/* Add User Name Modal */}
            {addUserModal.open && (
              <div role="dialog" aria-modal="true" aria-label="Add new user" style={{ position: 'fixed', inset: 0, background: 'rgba(5,8,16,0.88)', zIndex: 55, display: 'flex', alignItems: 'center', justifyContent: 'center' }}>
                <div style={{ width: '420px', maxWidth: '90vw', background: '#0b1020', border: '1px solid #243144', borderRadius: 12, padding: '24px 28px', color: '#e5e7eb' }}>
                  <h3 style={{ margin: '0 0 8px', color: '#c8ff00', fontSize: '1.15em' }}>Add New Player Name</h3>
                  <p style={{ margin: '0 0 16px', fontSize: '0.9em', color: '#9ca3af' }}>
                    Enter a name for Player {addUserModal.playerIndex !== null ? addUserModal.playerIndex + 1 : ''}:
                  </p>
                  <input
                    type="text"
                    autoFocus
                    value={addUserModal.value}
                    onChange={(e) => setAddUserModal(prev => ({ ...prev, value: e.target.value }))}
                    onKeyDown={(e) => { if (e.key === 'Enter') handleAddUserConfirm() }}
                    placeholder="e.g. Alex, Coach, GamerTag..."
                    maxLength={24}
                    style={{
                      width: '100%', padding: '10px 14px', background: 'rgba(255,255,255,0.06)',
                      border: '1px solid rgba(200,255,0,0.3)', borderRadius: 8, color: '#ffffff',
                      fontSize: '1em', fontFamily: 'inherit', outline: 'none', boxSizing: 'border-box'
                    }}
                  />
                  <div style={{ display: 'flex', gap: 12, marginTop: 18, justifyContent: 'flex-end' }}>
                    <button className="btn btn-secondary" onClick={() => setAddUserModal({ open: false, playerIndex: null, value: '' })}>Cancel</button>
                    <button className="btn" disabled={!(addUserModal.value || '').trim()} onClick={handleAddUserConfirm}>Add Player</button>
                  </div>
                </div>
              </div>
            )}

            {/* Toast Notification */}
            {saveToast && (
              <div
                className="save-toast"
                role="status"
                aria-live="polite"
                style={{
                  position: 'fixed',
                  top: '20px',
                  right: '20px',
                  zIndex: 1000,
                  background: saveToast.toLowerCase().includes('failed') ? '#dc2626' : '#10b981',
                  color: '#ffffff',
                  padding: '12px 20px',
                  borderRadius: '8px',
                  boxShadow: '0 4px 12px rgba(0, 0, 0, 0.3)',
                  fontWeight: '500',
                  maxWidth: '400px'
                }}
              >
                {saveToast}
              </div>
            )}

            {/* Live Transcription */}
            <section className="section">
              <div className="section-header">
                <h2>Live Transcription</h2>
                <span className="badge">WS</span>
              </div>
              {warn && (
                <div className="text-sm" style={{ color: '#fbbf24', marginBottom: 8, display: 'flex', alignItems: 'center', gap: 8 }} role="status" aria-live="polite">
                  <span>{warn}</span>
                  <button type="button" onClick={() => setWarn('')} style={{ background: 'none', border: 'none', color: '#fbbf24', cursor: 'pointer', padding: '0 4px', fontSize: '1.1em' }} aria-label="Dismiss warning">x</button>
                </div>
              )}
              <div className="voice-transcript-box" style={{ padding: '8px', border: '1px solid #374151', borderRadius: 6, background: '#0b1020' }}>
                <div className={`vicky-phase-badge ${currentPhase.className}`}>
                  <span className="phase-icon">{currentPhase.icon}</span>
                  <span className="phase-label">{currentPhase.label}</span>
                </div>
              </div>
              <div style={{ display: 'flex', gap: '12px', marginTop: 12, flexWrap: 'wrap', alignItems: 'center' }}>
                <button
                  className="btn btn-secondary"
                  onClick={() => forwardTranscript('launchbox')}
                  disabled={shareInFlight === 'launchbox'}
                >
                  {shareInFlight === 'launchbox' ? 'Sending to LoRa...' : 'Send to LaunchBox LoRa'}
                </button>
                <button
                  className="btn btn-secondary"
                  onClick={() => forwardTranscript('dewey')}
                  disabled={shareInFlight === 'dewey'}
                >
                  {shareInFlight === 'dewey' ? 'Sending to Dewey...' : 'Send to Dewey'}
                </button>
                {shareFeedback && (
                  <span style={{ fontSize: '13px', color: '#a5f3fc' }}>{shareFeedback}</span>
                )}
              </div>
            </section>

            {/* Player Overview */}
            <section className="section player-overview-section">
              <div className="section-header">
                <h2>Player Overview</h2>
                <span className="badge">Session Context</span>
              </div>
              <div className="player-overview-grid">
                <div className="overview-tile tendencies">
                  <div className="tile-header">
                    <h3>{`${primaryUserName}'s Tendencies`}</h3>
                    <p className="tile-subtitle">Read-only insights</p>
                  </div>
                  {tendenciesStatus === 'loading' && <p className="tendencies-note">Loading tendencies...</p>}
                  {tendenciesStatus === 'empty' && (
                    <p className="tendencies-note">No tendencies saved yet. They will appear here once recorded.</p>
                  )}
                  {tendenciesStatus === 'ready' && tendencyEntries.length === 0 && (
                    <p className="tendencies-note">No tendencies saved yet.</p>
                  )}
                  {tendencyEntries.length > 0 && (
                    <ul className="tendencies-list">
                      {tendencyEntries.map(([key, value]) => (
                        <li key={key}>
                          <span className="label">{formatTendencyLabel(key)}</span>
                          <span className="value">{formatTendencyValue(value)}</span>
                        </li>
                      ))}
                    </ul>
                  )}
                </div>
                <div className="overview-tile permissions">
                  <div className="tile-header">
                    <h3>Permissions</h3>
                    <p className="tile-subtitle">Consent &amp; device access</p>
                  </div>
                  <p className="tendencies-note">
                    {guestMode
                      ? 'Guest mode is active. No profile is saved; Start Session creates a temporary guest session only when pressed.'
                      : consent?.accepted
                      ? 'Consent is active for this session.'
                      : 'Consent required to sync recordings and transcripts.'}
                  </p>
                  <button className="btn btn-secondary" onClick={() => setShowConsent(true)}>
                    Review Permissions
                  </button>
                </div>
              </div>
            </section>

            {/* Current Session */}
            <section className="section">
              <div className="section-header">
                <h2>Current Session</h2>
              </div>
              <div className="player-grid">
                {/* Arcade-authentic layout: P3/P4 top row, P1/P2 bottom row */}
                {[2, 3, 0, 1].map((index) => {
                  const player = players[index]
                  return (
                    <div key={index} className="player-slot">
                      <div className="player-header">
                        <div className="player-number">P{index + 1}</div>
                        <div className="player-label">Player {index + 1}</div>
                      </div>
                      <div className="form-group">
                        <label>User</label>
                        <select
                          className="form-control"
                          value={player.user}
                          onChange={(e) => handlePlayerUserChange(index, e.target.value)}
                        >
                          {userOptions.map(option => (
                            <option key={option} value={option}>
                              {option}
                            </option>
                          ))}
                          <option value={ADD_USER_OPTION_VALUE}>+ Add user</option>
                        </select>
                      </div>
                      <div className="form-group">
                        <label>Controller</label>
                        <select
                          className="form-control"
                          value={player.controller}
                          onChange={(e) => setPlayers(prev => {
                            const next = [...prev]
                            next[index] = { ...next[index], controller: e.target.value }
                            return next
                          })}
                        >
                          <option value="Not Assigned">Not Assigned</option>
                          <option value="Joystick 1">Joystick 1</option>
                          <option value="Joystick 2">Joystick 2</option>
                          <option value="Joystick 3">Joystick 3</option>
                          <option value="Joystick 4">Joystick 4</option>
                          <option value="Xbox Pad 1">Xbox Pad 1</option>
                          <option value="Xbox Pad 2">Xbox Pad 2</option>
                          <option value="Keyboard">Keyboard</option>
                        </select>
                      </div>
                    </div>
                  )
                })}
              </div>
              <div className="action-bar">
                <button className="btn btn-secondary" onClick={handleCopySetup}>
                  Copy Setup Link
                </button>
                <button className="btn" onClick={handleStartSession}>Start Session</button>
              </div>
            </section>

            {/* Primary User Tendencies */}
            <section className="section">
              <div className="section-header">
                <h2>{primaryUserName}'s Tendencies</h2>
                <span className="badge">Auto-Tracked</span>
              </div>
              {tendenciesStatus === 'loading' && (
                <div className="tendencies-note">Loading tendencies...</div>
              )}
              {tendenciesStatus === 'empty' && (
                <div className="tendencies-note">
                  No tendencies recorded yet. Play some games to build your profile!
                </div>
              )}
              {tendenciesStatus === 'ready' && tendenciesData && (
                <div className="tendencies-grid">
                  {tendenciesData.favorite_game && (
                    <div className="tendency-card">
                      <div className="tendency-label">Favorite Game</div>
                      <div className="tendency-value">{tendenciesData.favorite_game}</div>
                    </div>
                  )}
                  {tendenciesData.favorite_genre && (
                    <div className="tendency-card">
                      <div className="tendency-label">Favorite Genre</div>
                      <div className="tendency-value">{tendenciesData.favorite_genre}</div>
                    </div>
                  )}
                  {tendenciesData.total_sessions && (
                    <div className="tendency-card">
                      <div className="tendency-label">Total Sessions</div>
                      <div className="tendency-value">{tendenciesData.total_sessions}</div>
                    </div>
                  )}
                  {tendenciesData.peak_play_time && (
                    <div className="tendency-card">
                      <div className="tendency-label">Peak Play Time</div>
                      <div className="tendency-value">{tendenciesData.peak_play_time}</div>
                    </div>
                  )}
                  {tendenciesData.most_used_platform && (
                    <div className="tendency-card">
                      <div className="tendency-label">Most Used Platform</div>
                      <div className="tendency-value">{tendenciesData.most_used_platform}</div>
                    </div>
                  )}
                </div>
              )}
            </section>

            {/* Primary User */}
            <section className="section">
              <div className="section-header">
                <h2>Primary User</h2>
                <p className="section-subtitle">
                  This is the main profile Arcade Assistant will operate under for this session.
                </p>
                <div className="current-profile-pill">
                  <span className="pill-label">Current Profile</span>
                  <span className="pill-value">
                    {sharedProfile?.displayName || profile.displayName || 'Guest'}
                  </span>
                </div>
              </div>
              {guestMode ? (
                <div className="tendencies-note">
                  Guest mode is active. Arcade Assistant will stay anonymous until you opt in; Start Session is temporary and explicit.
                </div>
              ) : (
                <>
                  <div className="form-group">
                    <label>Custom Vocabulary</label>
                    <div className="quick-commands">
                      {Object.keys(quickCommands).map(cmd => (
                        <button key={cmd} className="quick-command-btn" onClick={() => addQuickCommand(cmd)}>
                          + {cmd === 'galaga' ? '"Galaga" pronunciation' :
                            cmd === 'fighter' ? '"Fighter" means SF2' :
                              cmd === 'continues' ? 'Continues = Extra guys' :
                                'Cabinet nickname'}
                        </button>
                      ))}
                    </div>
                    <textarea
                      ref={vocabRef}
                      className="form-control"
                      value={vocabText}
                      onChange={(e) => setVocabText(e.target.value)}
                      placeholder="e.g., 'I call the cabinet the machine', 'When I say fighter, I mean Street Fighter'"
                      rows={3}
                    />
                  </div>
                  <div className="form-grid">
                    <div className="form-group">
                      <label>Display Name</label>
                      <input className="form-control" value={profile.displayName} onChange={(e) => setProfile(p => ({ ...p, displayName: e.target.value }))} placeholder="e.g., Dad" />
                    </div>
                    <div className="form-group">
                      <label>Initials</label>
                      <input className="form-control" value={profile.initials} onChange={(e) => setProfile(p => ({ ...p, initials: e.target.value }))} placeholder="e.g., DAD" />
                    </div>
                    <div className="form-group">
                      <label>Player Position</label>
                      <select className="form-control" value={playerPosition} onChange={(e) => setPlayerPosition(e.target.value)}>
                        <option value="P1">Player 1</option>
                        <option value="P2">Player 2</option>
                        <option value="P3">Player 3</option>
                        <option value="P4">Player 4</option>
                      </select>
                    </div>
                  </div>
                  <div className="action-bar">
                    <button
                      className="btn"
                      onClick={handleSaveProfile}
                      disabled={isSaving || !canSaveProfile}
                    >
                      {isSaving ? 'Saving & Broadcasting...' : 'Save & Broadcast'}
                    </button>
                  </div>
                </>
              )}
            </section>
            </div>
          </div>
        </PanelShell>
      </div>

      {/* Vicky AI Chat Sidebar */}
      <div
        className={"eb-chat-backdrop " + (chatOpen ? "eb-chat-backdrop--visible" : "")}
        onClick={() => setChatOpen(false)}
      />
      <div className={"eb-chat-drawer " + (chatOpen ? "eb-chat-drawer--open" : "") }>
        <button
          type="button"
          className="eb-chat-drawer__close"
          onClick={() => setChatOpen(false)}
          aria-label="Close Vicky chat"
        >
          X
        </button>
        {vickyReadiness && (
          <div className={`vicky-readiness-card vicky-readiness-card--${vickyReadiness.status || 'unknown'}`}>
            <div className="vicky-readiness-card__header">
              <span>Readiness</span>
              <strong>{String(vickyReadiness.status || 'unknown').toUpperCase()}</strong>
            </div>
            <p>{vickyReadiness.summary || vickyReadiness.next_action || 'Vicky readiness is available.'}</p>
          </div>
        )}
        <EngineeringBaySidebar
          persona={VICKY_PERSONA}
          contextAssembler={vickyContextAssembler}
          micHandlers={vickyMicHandlers}
          onCapabilityAction={handleVickyCapabilityAction}
          onSendRef={vickySendRef}
          diagnosticControlsRef={vickyDiagnosticControlsRef}
        />
      </div>
    </div>
  )
}
