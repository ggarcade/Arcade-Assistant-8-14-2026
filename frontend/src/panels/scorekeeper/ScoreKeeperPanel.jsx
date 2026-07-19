/**
 * Arcade Assistant Human Index
 * Owner: ScoreKeeper Sam
 * Panel: sam
 * Layer: Frontend panel/component
 * Purpose: Canonical mounted ScoreKeeper Sam panel for cabinet score,
 * tournament, review, and Sam interaction workflows.
 * Owns: High-score dashboard UI, tournament UI, manual score submission UI,
 * score review UI, profile-aware Sam panel state, and Sam chat/voice surface.
 * Does not own: LaunchBox game launching, emulator score extraction, local file
 * writes, Supabase persistence, controller mapping, LED hardware, light-gun
 * hardware, gateway routing, or backend score/tournament persistence.
 * Primary routes called: Indirectly through scorekeeperClient for
 * /api/local/scorekeeper/..., /api/launchbox/scores/..., /api/scores/live,
 * plus Sam chat path /api/local/sam/chat where used by this panel.
 * Safety: UI must call client/gateway/backend contracts and must not write
 * local files directly. Persistent score and tournament changes must remain
 * preview/apply mediated.
 * Related files: frontend/src/services/scorekeeperClient.js,
 * frontend/src/panels/scorekeeper/LiveScoreWidget.jsx,
 * frontend/src/panels/scorekeeper/CabinetHighScoresPanel.jsx,
 * gateway/routes/launchboxScores.js, backend/routers/scorekeeper.py.
 */
import React, { useState, useEffect, useCallback, useRef, useMemo } from 'react'
import { getMicButtonState } from '../_kit/EngineeringBaySidebar'
import { getLeaderboard, getTopScore, getCurrentGameContext, getMameCaptureStatus, getByGame, previewScoreSubmit, applyScoreSubmit, getTournament, resolveGameByTitle, undoScorekeeper, restoreScorekeeper, getScoreTrackingCoverage, getScoreReviewQueue, reviewScoreAttempt, getActiveArcadeSession, listWinnerCandidates, applyWinnerCandidate, rejectWinnerCandidate } from '../../services/scorekeeperClient'
import { useLocation } from 'react-router-dom'
import { getConsent, getProfile } from '../../services/profileClient'
import { useProfileContext } from '../../context/ProfileContext'
import { subscribeToScores } from '../../services/supabaseClient'
import { speakAsSam, stopSpeaking, isSpeaking } from '../../services/ttsClient'
import { buildStandardHeaders, resolveDeviceId } from '../../utils/identity'
import useGemSpeech from '../../hooks/useGemSpeech'
import LiveScoreWidget from './LiveScoreWidget'
import { useTournament } from './useTournament'
import { PLAYER_COUNTS } from './bracketHelpers'
import { GUEST_SCORE_WARNING, isGuestScoreSubmission, scoreGuestConfirmationKey } from './scoreSubmitSafety'
import {
  classifySamFreeformIntent,
  getSamActionConfirmLabel,
  isSamConfirmableAction,
  normalizeSamAIAction,
  samActionSafetyMessage,
} from './samActionSafety'
import './scorekeeper.css'


// Constants
const SAM_CHAT_CONFIG = {
  chatEndpoint: '/api/local/sam/chat',
  voiceProfile: 'sam',
}
const SAM_CHAT_HISTORY_LIMIT = 12

function formatScoreValue(value, fallback = '--') {
  if (value === '' || value === null || value === undefined) return fallback
  const n = typeof value === 'number' ? value : Number(value)
  return Number.isFinite(n) ? n.toLocaleString() : fallback
}

const EMPTY_SCORE_FORM = { game: '', player: '', score: '' }
const SCORE_PLACEHOLDER_VALUES = new Set(['', '--', 'n/a', 'na', 'none', 'null', 'unknown'])
const SCORE_TITLE_FALLBACK_NOTICE = 'Sam could not verify the LaunchBox game ID, so this score will be saved using the typed title.'

function cleanScoreFormValue(value) {
  if (value === null || value === undefined) return ''
  const text = String(value).trim()
  return SCORE_PLACEHOLDER_VALUES.has(text.toLowerCase()) ? '' : text
}

function parseManualScoreValue(value) {
  const text = cleanScoreFormValue(value).replace(/,/g, '')
  if (!text) return null
  const score = Number(text)
  return Number.isFinite(score) ? Math.trunc(score) : null
}

function isMameLikePlatform(value) {
  const text = String(value || '').trim().toLowerCase()
  return text === 'mame' || text === 'arcade' || text.includes('mame')
}

function currentGameRomName(currentGameContext) {
  const game = currentGameContext?.current_game || {}
  const explicitRom = cleanScoreFormValue(game.game_rom || game.rom_name || game.rom)
  if (explicitRom) return explicitRom

  const gameId = cleanScoreFormValue(game.game_id || game.launchbox_game_id)
  if (gameId.toLowerCase().startsWith('mame_')) return gameId.slice(5)
  return ''
}

function scorePreviewToApplyPayload(preview) {
  const source = preview?.submission || preview?.entry || null
  if (!source) return null
  const payload = {
    game: source.game,
    player: source.player,
    score: source.score
  }
  ;['game_id', 'system', 'platform', 'game_rom', 'rom_name', 'player_userId', 'player_source', 'publicLeaderboardEligible'].forEach((key) => {
    if (source[key] !== undefined && source[key] !== null) payload[key] = source[key]
  })
  return payload
}

function scorekeeperErrorMessage(err, fallback) {
  if (typeof err?.detail === 'string') return err.detail
  if (err?.detail?.message) return err.detail.message
  return err?.message || err?.error || fallback
}

// Memoized BracketMatch component - polished for Step 2: clean animations, live highlight, trophy sparkle support
const BracketMatch = React.memo(({ match, roundType, onPlayerClick, isLive = false }) => (
  <div className={`bracket-match ${isLive ? 'live-highlight' : ''} ${match.winner ? 'match-complete' : ''}`}>
    <div
      className={`player ${match.winner?.id === match.player1.id ? 'winner animate-pop' : ''}`}
      onClick={() => match.player1.id && onPlayerClick(match.id, match.player1.id, roundType)}
      style={{ transition: 'all 0.25s ease-out' }}
    >
      {match.player1.name}
    </div>
    <div
      className={`player ${match.winner?.id === match.player2.id ? 'winner animate-pop' : ''}`}
      onClick={() => match.player2.id && onPlayerClick(match.id, match.player2.id, roundType)}
      style={{ transition: 'all 0.25s ease-out' }}
    >
      {match.player2.name}
    </div>
    {isLive && <div className="live-dot" style={{ animation: 'pulse 1.5s infinite' }} />}
  </div>
))

// Memoized leaderboard podium row (top 3). Consolidates the verbatim
// Gold/Silver/Bronze blocks (formerly the idx===0/1/2 branches of the
// leaderboard .map) into one rank-driven component. rank is 1|2|3.
const LeaderboardRankRow = React.memo(({ rank, playerName, score, dateStr, gid, onSelectGame, isNewRecord = false }) => (
  <tr className={`sam-rank-row rank-${rank} ${rank === 1 ? 'leaderboard-sparkle' : ''} ${isNewRecord ? 'champion-glow' : ''}`} onClick={() => gid && onSelectGame(gid)} style={{ cursor: gid ? 'pointer' : 'default' }}>
    <td colSpan="4">
      <div className="rank-row-inner">
        <div className="rank-info-left">
          <div className="rank-badge">
            <span className="material-symbols-outlined" style={{ fontSize: rank === 1 ? '1.125rem' : '1rem' }}>{rank === 1 ? 'emoji_events' : 'military_tech'}</span>
          </div>
          <span className="rank-number">#{rank}</span>
          <div className="rank-player-section">
            <span className="rank-player-name">{playerName}</span>
            {rank === 1 && <span className="rank-tag">MVP</span>}
          </div>
        </div>
        <div className="rank-info-right">
          <div className="rank-score-section">
            <span className="rank-score">{score}</span>
            {rank === 1 && <div className="rank-new-record sparkle">RECORD HOLDER ✨</div>}
          </div>
          <span className="rank-date">{dateStr}</span>
        </div>
      </div>
    </td>
  </tr>
))

// TODO(sam-v2): Extract this ~2,755-line monolith into focused sub-components
// (LeaderboardView, TournamentView, ScoreSubmitForm, BracketDisplay) so each
// view can be unit-tested and read on its own. V1 keeps the single component.
export default function ScoreKeeperPanel() {
  const location = useLocation()
  const searchParams = new URLSearchParams(location.search)
  const bigBoard = searchParams.get('display') === 'bigboard'
  const { profile: sharedProfile } = useProfileContext()
  const [chatMessages, setChatMessages] = useState([
    {
      id: 1,
      type: 'assistant',
      content: "ScoreKeeper Sam here. I can help with local high scores, manual score review, and basic 4/8/16/32 player brackets. What needs logging?",
      timestamp: new Date()
    }
  ])

  const [inputMessage, setInputMessage] = useState('')
  const [isProcessing, setIsProcessing] = useState(false)
  const [aiStatus, setAiStatus] = useState('AI Ready')
  const [chatOpen, setChatOpen] = useState(false)
  const [activeView, setActiveView] = useState(() => searchParams.get('tournaments') === '1' ? 'tournament' : 'highscores') // 'highscores' or 'tournament'
  const [pendingSamActionIntent, setPendingSamActionIntent] = useState(null)

  // Leaderboard state
  const [leaderboardData, setLeaderboardData] = useState([])
  const [leaderboardLoading, setLeaderboardLoading] = useState(true)
  const [topScoreBanner, setTopScoreBanner] = useState(null)
  const [currentGameContext, setCurrentGameContext] = useState(null)
  const [mameCaptureStatus, setMameCaptureStatus] = useState(null)
  const [topScoreLoading, setTopScoreLoading] = useState(true)
  const [scoresCached, setScoresCached] = useState(false)
  const [pluginPaused, setPluginPaused] = useState(false)
  const [coverage, setCoverage] = useState(null)
  const [reviewQueue, setReviewQueue] = useState([])
  const [reviewBusyId, setReviewBusyId] = useState(null)
  const [activeArcadeSession, setActiveArcadeSession] = useState(null)
  const [winnerCandidates, setWinnerCandidates] = useState([])
  const [winnerCandidateBusyId, setWinnerCandidateBusyId] = useState(null)

  // Per-game summary
  const [byGame, setByGame] = useState(null)
  const [paused, setPaused] = useState(false)
  const [consent, setConsent] = useState({ accepted: false, scopes: [] })
  const [fallbackProfileData, setFallbackProfileData] = useState(null)
  const profileData = sharedProfile || fallbackProfileData
  const [useProfileForScore, setUseProfileForScore] = useState(false)

  // Reactive profile sync: auto-enable profile for scores when broadcast arrives
  useEffect(() => {
    if (profileData?.displayName) {
      setUseProfileForScore(true)
      setScoreForm(prev => ({ ...prev, player: prev.player || profileData.displayName }))
      setScorePreview(null)
      setGuestScoreConfirmKey(null)
    }
  }, [profileData?.displayName])
  // Score submission state
  const [scoreForm, setScoreForm] = useState(EMPTY_SCORE_FORM)
  const [scorePreview, setScorePreview] = useState(null)
  const [scoreIdentityNotice, setScoreIdentityNotice] = useState('')
  const [guestScoreConfirmKey, setGuestScoreConfirmKey] = useState(null)

  // Undo state for tracking last backup
  const [lastBackup, setLastBackup] = useState(null)

  const submitChatMessageRef = useRef(null)
  const sendGuardRef = useRef(false)
  const [isSamSpeaking, setIsSamSpeaking] = useState(false)
  const [voiceDraftMessage, setVoiceDraftMessage] = useState('')
  const [voiceDraftStatus, setVoiceDraftStatus] = useState('')
  const voiceSessionRef = useRef({ id: 0, transcript: '', sent: false, error: false })
  const voiceAutoSendInFlightRef = useRef('')
  const voiceAutoSendTimerRef = useRef(null)
  const lastAutoSentTranscriptRef = useRef({ sessionId: 0, transcript: '' })

  const clearVoiceAutoSendTimer = useCallback(() => {
    if (!voiceAutoSendTimerRef.current) return
    clearTimeout(voiceAutoSendTimerRef.current)
    voiceAutoSendTimerRef.current = null
  }, [])

  const handleSamVoiceTranscript = useCallback((text) => {
    const transcript = String(text || '').trim()
    if (!transcript) return

    const session = voiceSessionRef.current
    session.transcript = transcript
    if (session.sent) return

    session.sent = true
    setInputMessage(transcript)
    setVoiceDraftStatus('final')
    setVoiceDraftMessage(transcript)
    setAiStatus('Transcribing...')

    clearVoiceAutoSendTimer()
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
      const submitVoiceTranscript = submitChatMessageRef.current
      if (!submitVoiceTranscript) {
        console.warn('[ScoreKeeper] Sam voice transcript bridge was not ready.')
        voiceAutoSendInFlightRef.current = ''
        setVoiceDraftStatus('error')
        setVoiceDraftMessage('Voice input failed. Try again when Sam is ready.')
        setAiStatus('Voice input failed')
        return
      }
      const sent = await submitVoiceTranscript(transcript, { source: 'voice', sessionId })
      if (!sent && voiceAutoSendInFlightRef.current === transcript) {
        voiceAutoSendInFlightRef.current = ''
      }
    }, 150)
  }, [clearVoiceAutoSendTimer])

  const handleSamVoiceError = useCallback((message) => {
    const warning = String(message || 'Voice input failed. Try again when you are ready.').trim()
    voiceSessionRef.current.error = true
    console.warn('[ScoreKeeper] Sam voice transcription failed:', warning)
    setVoiceDraftStatus('error')
    setVoiceDraftMessage(warning)
    setAiStatus('Voice input failed')
  }, [])

  const handleSamVoiceNoAudio = useCallback(() => {
    voiceSessionRef.current.error = true
    console.warn('[ScoreKeeper] Sam voice transcription returned no audio.')
    setVoiceDraftStatus('no-audio')
    setVoiceDraftMessage('No speech detected. Try again when you are ready.')
    setAiStatus('No speech detected')
  }, [])

  const handleSamVoiceRecordingStop = useCallback(() => {
    const session = voiceSessionRef.current
    if (session.sent || session.error) return
    setVoiceDraftStatus('transcribing')
    setVoiceDraftMessage('Transcribing...')
  }, [])

  const {
    isRecording: isListening,
    wsConnected: samVoiceWsConnected,
    warning: samVoiceWarning,
    startRecording: startSamRecording,
    stopRecording: stopSamRecording
  } = useGemSpeech({
    panelName: 'sam',
    autoStopEnabled: true,
    silenceDurationMs: 1200,
    minSpeechMs: 350,
    maxRecordingMs: 28000,
    onTranscript: handleSamVoiceTranscript,
    onError: handleSamVoiceError,
    onNoAudio: handleSamVoiceNoAudio,
    onRecordingStop: handleSamVoiceRecordingStop
  })

  const handleSamMicToggle = useCallback(() => {
    if (isListening) {
      setVoiceDraftStatus('transcribing')
      setVoiceDraftMessage('Transcribing...')
      stopSamRecording()
      return
    }

    if (isSamSpeaking) {
      stopSpeaking()
      setIsSamSpeaking(false)
      return
    }

    if (isProcessing) {
      setVoiceDraftStatus('blocked')
      setVoiceDraftMessage('Sam is still responding. Try the mic again when he is ready.')
      setAiStatus('Sam is still responding')
      return
    }

    voiceSessionRef.current = { id: voiceSessionRef.current.id + 1, transcript: '', sent: false, error: false }
    clearVoiceAutoSendTimer()
    voiceAutoSendInFlightRef.current = ''
    setInputMessage('')
    setVoiceDraftStatus('listening')
    setVoiceDraftMessage('Listening...')
    setAiStatus('Listening...')

    startSamRecording().catch((err) => {
      const warning = err?.message || 'Voice input failed. Try again when you are ready.'
      console.warn('[ScoreKeeper] Failed to start Sam voice capture:', err)
      voiceSessionRef.current.error = true
      setVoiceDraftStatus('error')
      setVoiceDraftMessage(warning)
      setAiStatus('Voice input failed')
    })
  }, [clearVoiceAutoSendTimer, isListening, isProcessing, isSamSpeaking, startSamRecording, stopSamRecording])

  useEffect(() => () => {
    clearVoiceAutoSendTimer()
  }, [clearVoiceAutoSendTimer])

  // Refs
  const chatMessagesRef = useRef(null)
  const chatMessageSeqRef = useRef(1)

  const addChatMessage = useCallback((type, content, extra = {}) => {
    setChatMessages(prev => [...prev, {
      id: `${Date.now()}-${chatMessageSeqRef.current++}`,
      type,
      content,
      timestamp: new Date(),
      ...extra
    }])
  }, [])

  const queueSamActionIntent = useCallback((intent, { source = 'chat' } = {}) => {
    if (!intent) return false

    if (intent.ok === false) {
      console.warn('[ScoreKeeper] Ignored Sam action intent:', intent)
      addChatMessage('assistant', samActionSafetyMessage(intent, { source }))
      setAiStatus('AI Ready')
      return true
    }

    if (intent.type === 'switch_view' && intent.classification === 'view_only') {
      const view = intent.payload?.view
      if (view === 'tournament' || view === 'highscores') {
        setActiveView(view)
        addChatMessage('assistant', view === 'tournament'
          ? 'Switched to Tournament view.'
          : 'Switched to High Scores view.'
        )
      } else {
        addChatMessage('assistant', 'Sam ignored a view action with no valid ScoreKeeper target.')
      }
      setAiStatus('AI Ready')
      return true
    }

    if (intent.classification === 'requires_preview' || intent.classification === 'requires_confirm') {
      const queuedIntent = {
        ...intent,
        id: `sam-action-${Date.now()}-${Math.random().toString(36).slice(2, 7)}`,
        source,
      }
      setPendingSamActionIntent(queuedIntent)
      addChatMessage(
        'assistant',
        samActionSafetyMessage(queuedIntent, { source }),
        { actionType: 'samActionIntent', actionId: queuedIntent.id }
      )
      setAiStatus(intent.classification === 'requires_confirm' ? 'Awaiting confirmation' : 'Preview required')
      return true
    }

    addChatMessage('assistant', samActionSafetyMessage(intent, { source }))
    setAiStatus('AI Ready')
    return true
  }, [addChatMessage])

  const updateScoreField = useCallback((field, value) => {
    setScoreForm(prev => ({ ...prev, [field]: value }))
    setScorePreview(null)
    setGuestScoreConfirmKey(null)
    setScoreIdentityNotice('')
  }, [])

  const scorePreviewGuestKey = useMemo(() => scoreGuestConfirmationKey(scorePreview), [scorePreview])
  const scorePreviewIsGuest = useMemo(() => isGuestScoreSubmission(scorePreview), [scorePreview])
  const guestScoreConfirmed = Boolean(scorePreviewIsGuest && scorePreviewGuestKey && guestScoreConfirmKey === scorePreviewGuestKey)
  const guestScoreNeedsConfirmation = Boolean(scorePreviewIsGuest && scorePreviewGuestKey && !guestScoreConfirmed)
  const scorePreviewNotice = useMemo(() => {
    const notices = []
    if (scoreIdentityNotice) notices.push(scoreIdentityNotice)
    if (scorePreviewIsGuest) {
      notices.push(guestScoreConfirmed
        ? 'Guest confirmed. This score will be saved as Guest.'
        : `${GUEST_SCORE_WARNING} Confirm Guest before logging.`
      )
    }
    return notices.join(' ')
  }, [guestScoreConfirmed, scoreIdentityNotice, scorePreviewIsGuest])

  const confirmGuestScore = useCallback(() => {
    if (!scorePreviewIsGuest || !scorePreviewGuestKey) return
    setGuestScoreConfirmKey(scorePreviewGuestKey)
    setScoreIdentityNotice(GUEST_SCORE_WARNING)
    addChatMessage('assistant', 'Guest confirmed. The next Log Score action will save this score as Guest.')
  }, [addChatMessage, scorePreviewGuestKey, scorePreviewIsGuest])

  const refreshScorekeeperLeaderboard = useCallback(async () => {
    const leaderboard = await getLeaderboard({ limit: 10 })
    setLeaderboardData(leaderboard.scores || [])
    setLeaderboardLoading(false)
    setScoresCached(!!leaderboard.cached)
    setPluginPaused(!!leaderboard.cached)
    try {
      const context = await getCurrentGameContext()
      setCurrentGameContext(context)
    } catch {
      // Current-game context is helpful after writes, but leaderboard refresh is the primary local truth.
    }
  }, [])

  // Undo last score submission
  const undoLast = useCallback(async () => {
    if (!lastBackup) return;

    try {
      const result = await undoScorekeeper()
      if (result?.pre_restore_backup) {
        setLastBackup(result.pre_restore_backup)
      } else {
        setLastBackup(null)
      }

      addChatMessage('assistant', result?.message || 'Undo successful - state restored.')

      const leaderboard = await getLeaderboard({ limit: 10 })
      setLeaderboardData(leaderboard.scores || [])
    } catch (err) {
      addChatMessage('assistant', `Undo failed: ${err.message}`)
    }
  }, [lastBackup, addChatMessage])

  const restoreFromBackup = useCallback(async () => {
    if (!lastBackup) {
      addChatMessage('assistant', 'No backup available to restore.')
      return
    }

    try {
      const result = await restoreScorekeeper({ backupPath: lastBackup })
      if (result?.pre_restore_backup) {
        setLastBackup(result.pre_restore_backup)
      }
      addChatMessage('assistant', result?.message || 'Backup restored successfully.')

      const leaderboard = await getLeaderboard({ limit: 10 })
      setLeaderboardData(leaderboard.scores || [])
    } catch (err) {
      addChatMessage('assistant', `Restore failed: ${err.message}`)
    }
  }, [lastBackup, addChatMessage])

  const {
    selectedPlayerCount,
    setSelectedPlayerCount,
    playerNames,
    setPlayerNames,
    tournament,
    setTournament,
    pendingTournamentAction,
    setPendingTournamentAction,
    tournamentList,
    setTournamentList,
    archivedTournamentList,
    setArchivedTournamentList,
    tournamentSaveWarning,
    setTournamentSaveWarning,
    tournamentPersistPending,
    setTournamentPersistPending,
    generateBracket,
    applyBackendTournament,
    refreshTournamentLists,
    advancePlayer: rawAdvancePlayer,
    createCustomBracket,
    archiveCurrentTournament,
    resetTournamentLocally,
    computeMatchIndex,
    getPlayableTournamentMatches,
    parseTournamentWinnerIntent,
    applyConfirmedTournamentResult,
    confirmPendingSamAction,
    currentMatchInfo,
    savedTournamentList,
  } = useTournament({ addChatMessage, setActiveView, setLastBackup, setAiStatus, setIsProcessing, lastBackup, speakAsSam, undoLast, restoreFromBackup, setPendingSamActionIntent })

  // Step 2 polish: wrap advance with natural Gemini-style director voice confirmation
  const advancePlayer = useCallback((matchId, playerId, roundType) => {
    rawAdvancePlayer(matchId, playerId, roundType)
    // Natural voice example (in real flow, call backend service.get_natural_advance_confirmation via Sam)
    const naturalLine = `${playerId} just crushed it in the ${roundType} — advance the bracket?`
    try { speakAsSam(naturalLine) } catch (e) { /* voice optional */ }
  }, [rawAdvancePlayer, speakAsSam])

  const buildManualScorePayload = useCallback(({ allowGuestDefault = false } = {}) => {
    const game = cleanScoreFormValue(scoreForm.game)
    const score = parseManualScoreValue(scoreForm.score)
    const eligible = Boolean(consent?.accepted && (consent?.scopes || []).includes('leaderboard_public'))
    const profilePlayer = useProfileForScore && profileData?.displayName ? profileData.displayName : ''
    const typedPlayer = cleanScoreFormValue(scoreForm.player)
    const player = profilePlayer || typedPlayer || (allowGuestDefault ? 'Guest' : '')

    if (!game) throw new Error('Enter a game title first.')
    if (score === null) throw new Error('Enter a valid score first.')
    if (!player) throw new Error('Enter a player name first.')

    return {
      game,
      player,
      score,
      ...(profilePlayer && profileData ? {
        player_userId: profileData.userId,
        player_source: 'profile',
        publicLeaderboardEligible: eligible
      } : {
        player_source: 'guest',
        publicLeaderboardEligible: false
      })
    }
  }, [consent, profileData, scoreForm, useProfileForScore])

  const resolveManualScorePayload = useCallback(async (payload) => {
    let matches = []
    try {
      matches = await resolveGameByTitle(payload.game)
    } catch (err) {
      console.warn('[ScoreKeeper] LaunchBox title resolution unavailable; using typed title:', err)
      return { payload, notice: SCORE_TITLE_FALLBACK_NOTICE }
    }

    const candidates = Array.isArray(matches)
      ? matches.filter((match) => match?.id || match?.game_id || match?.gameId)
      : []

    if (candidates.length > 1) {
      throw new Error('Multiple LaunchBox matches found. Refine the game title before previewing this score.')
    }

    const match = candidates[0]
    if (!match) return { payload, notice: SCORE_TITLE_FALLBACK_NOTICE }

    return {
      payload: {
        ...payload,
        game: match.title || match.game_title || match.gameTitle || payload.game,
        game_id: match.id || match.game_id || match.gameId,
        system: match.system || match.platform || payload.system,
        platform: match.platform || payload.platform
      },
      notice: ''
    }
  }, [])

  const handleManualScorePreview = useCallback(async (options = {}) => {
    try {
      setScoreIdentityNotice('')
      setGuestScoreConfirmKey(null)
      const payload = buildManualScorePayload(options)
      const { payload: resolvedPayload, notice } = await resolveManualScorePayload(payload)
      const result = await previewScoreSubmit(resolvedPayload)
      setScorePreview(result)
      setScoreIdentityNotice(notice || '')
      addChatMessage('assistant', notice ? `Score preview ready. ${notice}` : 'Score preview ready!')
    } catch (err) {
      setScoreIdentityNotice('')
      addChatMessage('assistant', `Preview failed: ${scorekeeperErrorMessage(err, 'Preview failed')}`)
    }
  }, [addChatMessage, buildManualScorePayload, resolveManualScorePayload])

  const handleManualScoreApply = useCallback(async () => {
    try {
      const payload = scorePreviewToApplyPayload(scorePreview)
      if (!payload) throw new Error('Preview this score before applying it.')
      if (isGuestScoreSubmission(scorePreview)) {
        const guestKey = scoreGuestConfirmationKey(scorePreview)
        if (!guestKey || guestScoreConfirmKey !== guestKey) {
          setScoreIdentityNotice(GUEST_SCORE_WARNING)
          addChatMessage('assistant', `${GUEST_SCORE_WARNING} Confirm Guest before logging.`)
          return
        }
      }
      const result = await applyScoreSubmit(payload)
      if (result?.backup_path) setLastBackup(result.backup_path)
      setScoreForm(EMPTY_SCORE_FORM)
      setScorePreview(null)
      setGuestScoreConfirmKey(null)
      setScoreIdentityNotice('')
      await refreshScorekeeperLeaderboard()
      addChatMessage('assistant', `Score submitted for ${payload.player}!`)
    } catch (err) {
      addChatMessage('assistant', `Submit failed: ${scorekeeperErrorMessage(err, 'Submit failed')}`)
    }
  }, [addChatMessage, guestScoreConfirmKey, refreshScorekeeperLeaderboard, scorePreview])

  const handleQuickScoreAction = useCallback(async () => {
    if (!scorePreview) {
      await handleManualScorePreview({ allowGuestDefault: true })
      return
    }
    if (guestScoreNeedsConfirmation) {
      confirmGuestScore()
      return
    }
    await handleManualScoreApply()
  }, [confirmGuestScore, guestScoreNeedsConfirmation, handleManualScoreApply, handleManualScorePreview, scorePreview])

  const manualScorePlayer = useProfileForScore && profileData?.displayName ? profileData.displayName : cleanScoreFormValue(scoreForm.player)
  const canPreviewManualScore = Boolean(cleanScoreFormValue(scoreForm.game) && manualScorePlayer && parseManualScoreValue(scoreForm.score) !== null)
  const canPreviewQuickScore = Boolean(cleanScoreFormValue(scoreForm.game) && parseManualScoreValue(scoreForm.score) !== null)

  useEffect(() => {
    const params = new URLSearchParams(location.search)
    if (params.get('tournaments') === '1') {
      setActiveView('tournament')
    }
  }, [location.search])

  const refreshTrackingDashboard = useCallback(async () => {
    try {
      const [coverageResult, queueResult, arcadeSessionResult, winnerCandidateResult] = await Promise.all([
        getScoreTrackingCoverage(),
        getScoreReviewQueue(8),
        getActiveArcadeSession(),
        listWinnerCandidates(8)
      ])
      setCoverage(coverageResult)
      setReviewQueue(Array.isArray(queueResult?.items) ? queueResult.items : [])
      setActiveArcadeSession(arcadeSessionResult?.active_arcade_session || null)
      setWinnerCandidates(Array.isArray(winnerCandidateResult?.items) ? winnerCandidateResult.items : [])
    } catch (err) {
      console.warn("[ScoreKeeper] Tracking dashboard unavailable:", err)
    }
  }, [])

  const handleReviewAction = useCallback(async (attemptId, action, attempt) => {
    setReviewBusyId(attemptId)
    try {
      await reviewScoreAttempt(attemptId, {
        action,
        score: attempt?.raw_score ?? attempt?.final_score ?? null,
        player: attempt?.player || undefined
      })
      await refreshTrackingDashboard()
      const leaderboard = await getLeaderboard({ limit: 10 })
      setLeaderboardData(leaderboard.scores || [])
      setScoresCached(!!leaderboard.cached)
      setPluginPaused(!!leaderboard.cached)
    } catch (err) {
      console.warn("[ScoreKeeper] Review action failed:", err)
    } finally {
      setReviewBusyId(null)
    }
  }, [refreshTrackingDashboard])

  const handleWinnerCandidateAction = useCallback(async (candidate, action) => {
    const candidateId = candidate?.candidate_id
    if (!candidateId) return
    setWinnerCandidateBusyId(candidateId)
    try {
      const result = action === 'apply'
        ? await applyWinnerCandidate(candidateId)
        : await rejectWinnerCandidate(candidateId, { reason: 'operator_rejected' })
      if (result?.tournament) {
        applyBackendTournament(result.tournament, { silent: true })
        await refreshTournamentLists()
      }
      await refreshTrackingDashboard()
      addChatMessage('assistant', action === 'apply'
        ? `Winner candidate confirmed: ${candidate.winner_player}.`
        : 'Winner candidate rejected. Sam will leave the bracket unchanged.'
      )
    } catch (err) {
      console.warn('[ScoreKeeper] Winner candidate action failed:', err)
      addChatMessage('assistant', `Winner candidate ${action} failed: ${scorekeeperErrorMessage(err, 'action failed')}`)
    } finally {
      setWinnerCandidateBusyId(null)
    }
  }, [addChatMessage, applyBackendTournament, refreshTournamentLists, refreshTrackingDashboard])

  const refreshTopScoreBanner = useCallback(async () => {
    setTopScoreLoading(true)
    try {
      const result = await getTopScore()
      const numericScore = Number(result?.score)
      if (Number.isFinite(numericScore) && numericScore > 0) {
        setTopScoreBanner({
          score: numericScore,
          player: result?.player || null,
          game: result?.game || null,
          date: result?.date || null
        })
      } else {
        setTopScoreBanner(null)
      }
    } catch (err) {
      console.warn('[ScoreKeeper] Top score banner unavailable:', err)
      setTopScoreBanner(null)
    } finally {
      setTopScoreLoading(false)
    }
  }, [])

  const refreshCurrentGameContext = useCallback(async () => {
    try {
      const result = await getCurrentGameContext()
      setCurrentGameContext(result || null)
    } catch (err) {
      console.warn('[ScoreKeeper] Current game context unavailable:', err)
      setCurrentGameContext(null)
    }
  }, [])

  useEffect(() => {
    let cancelled = false
    const currentGame = currentGameContext?.current_game || {}
    const romName = currentGameRomName(currentGameContext)
    const platform = currentGame.platform || currentGame.system_id

    if (!currentGameContext?.has_current_game || !romName || !isMameLikePlatform(platform)) {
      setMameCaptureStatus(null)
      return () => { cancelled = true }
    }

    getMameCaptureStatus({ romName })
      .then((status) => {
        if (!cancelled) setMameCaptureStatus(status || null)
      })
      .catch((err) => {
        console.warn('[ScoreKeeper] MAME capture status unavailable:', err)
        if (!cancelled) setMameCaptureStatus(null)
      })

    return () => { cancelled = true }
  }, [currentGameContext])

  const scoreTargetBanner = useMemo(() => {
    const rawPointsToBeat = currentGameContext?.points_to_beat
    const pointsToBeat = rawPointsToBeat === null || rawPointsToBeat === undefined || rawPointsToBeat === ''
      ? NaN
      : Number(rawPointsToBeat)

    if (
      currentGameContext?.has_current_game === true &&
      currentGameContext?.fresh === true &&
      Number.isFinite(pointsToBeat)
    ) {
      const currentGame = currentGameContext.current_game || {}
      const gameTitle = currentGame.title || currentGame.platform || 'current game'
      const topScore = currentGameContext.top_score || null
      const topScoreValue = topScore?.score === null || topScore?.score === undefined ? NaN : Number(topScore.score)
      const detailParts = []
      if (topScore?.player) detailParts.push(`${topScore.player} leads`)
      if (Number.isFinite(topScoreValue)) detailParts.push(`top score ${formatScoreValue(topScoreValue)}`)

      return {
        mode: 'current-game',
        main: `Points to beat for ${gameTitle}: ${formatScoreValue(pointsToBeat)}`,
        detail: detailParts.length > 0 ? detailParts.join(' - ') : 'Current game from LaunchBox'
      }
    }

    if (topScoreBanner) {
      return {
        mode: 'cabinet-wide',
        main: `Cabinet-wide top score: ${formatScoreValue(topScoreBanner.score)}`,
        detail: [topScoreBanner.player, topScoreBanner.game].filter(Boolean).join(' - ') || 'All tracked games'
      }
    }

    return null
  }, [currentGameContext, topScoreBanner])

  // Auto-scroll chat to bottom
  useEffect(() => {
    if (chatMessagesRef.current) {
      chatMessagesRef.current.scrollTop = chatMessagesRef.current.scrollHeight
    }
  }, [chatMessages])

  // Load leaderboard on mount (read-only via gateway)
  useEffect(() => {
    (async () => {
      setLeaderboardLoading(true)
      try {
        const result = await getLeaderboard({ limit: 10 })
        setLeaderboardData(result.scores || [])
        setLeaderboardLoading(false)
        setScoresCached(!!result.cached)
        setPluginPaused(!!result.cached)
        await refreshTrackingDashboard()
        // Auto-load per-game summary for the first game if available
        const first = (result.scores || [])[0]
        if (first && (first.gameId || first.game_id)) {
          const gid = first.gameId || first.game_id
          try {
            const details = await getByGame({ gameId: gid })
            setPaused(false)
            setByGame(details)
          } catch (err) {
            console.warn('[ScoreKeeper] Per-game score summary unavailable:', err)
            setByGame(null)
          }
        }
        // Load consent & profile for prefill
        try {
          const c = await getConsent()
          setConsent(c?.consent || { accepted: false, scopes: [] })
        } catch { /* ignore */ }
        // Legacy profile fetch as fallback (reactive sync via useEffect below)
        try {
          const p = await getProfile()
          const prof = p?.profile || null
          if (prof && prof.displayName) {
            setFallbackProfileData(prof)
            setUseProfileForScore(true)
            setScoreForm(prev => ({ ...prev, player: prev.player || prof.displayName }))
            setScorePreview(null)
            setGuestScoreConfirmKey(null)
          }
        } catch { /* ignore */ }
        // List tournaments (for Resume Last)
        try {
          const tournaments = await refreshTournamentLists()

          // Auto-resume most recent active tournament
          const mostRecent = tournaments.find(item => item.status === 'active')
          if (mostRecent) {
              try {
                const tournamentData = await getTournament(mostRecent.id)
                applyBackendTournament(tournamentData)
              } catch (err) {
                console.error('[ScoreKeeper] Failed to resume tournament:', err)
              }
          }
        } catch { /* ignore */ }
      } catch (err) {
        // If the local score source/proxy is unavailable, show a cached-state banner but do not block UI.
        setLeaderboardLoading(false)
        setPluginPaused(true)
      }
    })()
  }, [applyBackendTournament, refreshTournamentLists, refreshTrackingDashboard])

  useEffect(() => {
    let cancelled = false

    const loadTopScore = async () => {
      if (cancelled) return
      await Promise.all([
        refreshTopScoreBanner(),
        refreshCurrentGameContext()
      ])
    }

    loadTopScore()
    const intervalId = window.setInterval(loadTopScore, 60000)

    return () => {
      cancelled = true
      window.clearInterval(intervalId)
    }
  }, [refreshCurrentGameContext, refreshTopScoreBanner])

  // Reactive profile sync: when Vicky or another panel updates the profile, Sam knows immediately
  useEffect(() => {
    if (sharedProfile?.displayName) {
      setFallbackProfileData(prev => ({
        ...prev,
        displayName: sharedProfile.displayName,
        initials: sharedProfile.initials || '--',
        userId: sharedProfile.userId || 'guest'
      }))
      setUseProfileForScore(true)
      setScoreForm(prev => ({ ...prev, player: sharedProfile.displayName }))
      setScorePreview(null)
      setGuestScoreConfirmKey(null)
      console.log('[ScoreKeeper] Profile synced from context:', sharedProfile.displayName)
    }
  }, [sharedProfile])

  async function fetchByGame(gameId) {
    try {
      const j = await getByGame({ gameId })
      setPaused(false)
      setByGame(j)
    } catch (err) {
      console.warn('[ScoreKeeper] Per-game score summary unavailable:', err)
      setByGame(null)
    }
  }

  // WebSocket subscription for live score updates
  useEffect(() => {
    let refreshTimer = null

    const deferredRefresh = () => {
      if (refreshTimer) return
      refreshTimer = setTimeout(async () => {
        refreshTimer = null
        try {
          const result = await getLeaderboard({ limit: 10 })
          setLeaderboardData(result.scores || [])
          setLeaderboardLoading(false)
          setScoresCached(!!result.cached)
          setPluginPaused(!!result.cached)
          await Promise.all([
            refreshTrackingDashboard(),
            refreshCurrentGameContext()
          ])
        } catch { /* ignore background refresh errors */ }
      }, 800)
    }

    const channel = subscribeToScores((event) => {
      if (event?.kind === 'score' && event.score && typeof event.score === 'object') {
        setLeaderboardData(prev => {
          const next = [event.score, ...prev]
          next.sort((a, b) => (b.score ?? 0) - (a.score ?? 0))
          return next.slice(0, 10)
        })
      }
      deferredRefresh()
    })

    const pollId = setInterval(deferredRefresh, 30_000)

    return () => {
      clearInterval(pollId)
      if (refreshTimer) clearTimeout(refreshTimer)
      if (channel) {
        try { channel.unsubscribe() } catch { /* ignore */ }
      }
    }
  }, [refreshCurrentGameContext, refreshTrackingDashboard])

  const updatePlayerName = useCallback((index, name) => {
    setPlayerNames(prev => ({
      ...prev,
      [selectedPlayerCount]: prev[selectedPlayerCount].map((oldName, i) =>
        i === index ? name : oldName
      )
    }))
  }, [selectedPlayerCount])

  const submitChatMessage = useCallback(async (messageText, { source = 'typed', sessionId = null } = {}) => {
    const userMessage = String(messageText || '').trim()
    if (!userMessage) return false

    if (source !== 'voice' && voiceAutoSendInFlightRef.current === userMessage) {
      if (voiceAutoSendTimerRef.current) {
        clearTimeout(voiceAutoSendTimerRef.current)
        voiceAutoSendTimerRef.current = null
      }
      voiceAutoSendInFlightRef.current = ''
      lastAutoSentTranscriptRef.current = {
        sessionId: voiceSessionRef.current.id,
        transcript: userMessage
      }
    }

    if (isProcessing || sendGuardRef.current) {
      if (source === 'voice') {
        setInputMessage(userMessage)
        setVoiceDraftStatus('blocked')
        setVoiceDraftMessage('Sam is still responding. I saved that transcript in the input box.')
        setAiStatus('Sam is still responding')
      }
      return false
    }

    sendGuardRef.current = true

    setInputMessage(prev => (source === 'typed' || prev.trim() === userMessage ? '' : prev))
    if (source === 'voice') {
      lastAutoSentTranscriptRef.current = {
        sessionId: sessionId || voiceSessionRef.current.id,
        transcript: userMessage
      }
      setVoiceDraftMessage('')
      setVoiceDraftStatus('')
    }
    setIsProcessing(true)
    setAiStatus('Processing...')

    addChatMessage('user', userMessage)

    try {
      const proposedResult = parseTournamentWinnerIntent(userMessage)
      if (proposedResult) {
        const action = {
          id: `winner-${Date.now()}`,
          tournamentId: tournament.id,
          tournamentName: tournament.name,
          matchIndex: proposedResult.matchIndex,
          roundType: proposedResult.roundType,
          winnerName: proposedResult.winnerName,
          loserName: proposedResult.loserName,
          scoreText: proposedResult.scoreText
        }
        setPendingTournamentAction(action)
        setActiveView('tournament')
        addChatMessage(
          'assistant',
          `Sam heard: ${action.winnerName} beat ${action.loserName}${action.scoreText ? `, ${action.scoreText}` : ''}. Apply this result?`,
          { actionType: 'confirmTournamentResult', actionId: action.id }
        )
        setAiStatus('Awaiting confirmation')
        return true
      }

      // ScoreKeeper Sam capability-action dispatch (V1).
      // Sam is a bespoke chat panel and does NOT mount EngineeringBaySidebar,
      // so the shared onCapabilityAction prop is intentionally N/A here (the
      // same architecture decision documented for Dewey). Sam instead routes
      // capability actions in-panel through samActionSafety.js: freeform chat
      // is classified by classifySamFreeformIntent and AI action payloads by
      // normalizeSamAIAction, then dispatched via queueSamActionIntent to the
      // existing panel functions (switch_view, create_tournament, undo,
      // restore, score_submit). The backend stays authoritative: persistent
      // writes are hard-guarded by reject_voice_write in backend/routers/scorekeeper.py.
      const guardedIntent = classifySamFreeformIntent(userMessage)
      if (guardedIntent) {
        queueSamActionIntent(guardedIntent, { source: source === 'voice' ? 'voice' : 'chat' })
        return true
      }

      // Build tournament context for AI
      const context = {
        panel: 'scorekeeper',
        current_tournament: tournament.status !== 'setup' ? {
          name: tournament.name,
          status: tournament.status,
          player_count: tournament.players?.length || 0,
          current_round: tournament.currentRound,
          has_bracket: !!tournament.bracket
        } : null,
        player_count: selectedPlayerCount,
        leaderboard_size: leaderboardData?.length || 0
      }

      console.log('[ScoreKeeper] Sending chat message:', userMessage)
      console.log('[ScoreKeeper] Context:', context)

      const deviceId = resolveDeviceId()
      const recentChatHistory = chatMessages
        .filter((message) => message?.type === 'user' || message?.type === 'assistant')
        .map((message) => ({
          role: message.type === 'assistant' ? 'assistant' : 'user',
          content: String(message.content ?? '').trim(),
        }))
        .filter((message) => message.content)
        .slice(-(SAM_CHAT_HISTORY_LIMIT - 1))

      const messages = [
        ...recentChatHistory,
        { role: 'user', content: userMessage },
      ]

      const response = await fetch(SAM_CHAT_CONFIG.chatEndpoint, {
        method: 'POST',
        headers: buildStandardHeaders({
          panel: 'scorekeeper',
          scope: 'state',
          extraHeaders: {
            'content-type': 'application/json',
          },
        }),
        body: JSON.stringify({
          messages,
          cabinet_id: deviceId,
          extraContext: context,
        }),
      })

      const result = await response.json().catch(() => ({}))
      if (!response.ok) {
        throw result
      }

      console.log('[ScoreKeeper] AI response:', result)

      // Extract response
      const responseText = result?.reply || result?.message?.content || result?.response || 'I can help you create and manage tournaments. What would you like to do?'

      console.log('[ScoreKeeper] Extracted text:', responseText)

      addChatMessage('assistant', responseText)

      // Speak the response as Sam (fire-and-forget)
      setIsSamSpeaking(true)
      speakAsSam(responseText)
        .catch(() => { })
        .finally(() => setIsSamSpeaking(false))

      const rawAction = result?.action || result?.tool_action || result?.actionEnvelope || result?.message?.action
      if (rawAction !== undefined) {
        queueSamActionIntent(normalizeSamAIAction(rawAction), { source: 'ai' })
      } else {
        setAiStatus('AI Ready')
      }
      return true
    } catch (error) {
      console.error('[ScoreKeeper] AI chat error:', error)
      console.error('[ScoreKeeper] Error details:', error?.message, error?.code, error)

      // Fallback to mock behavior with error message
      const errorMsg = error?.message || error?.code || 'Unknown error'
      addChatMessage('assistant', `Chat error: ${errorMsg}. Please check console for details.`)
      setAiStatus(`AI Error: ${errorMsg}`)
      return false
    } finally {
      setIsProcessing(false)
      setTimeout(() => {
        sendGuardRef.current = false
        if (source === 'voice' && voiceAutoSendInFlightRef.current === userMessage) {
          voiceAutoSendInFlightRef.current = ''
        }
      }, 500)
    }
  }, [isProcessing, addChatMessage, tournament, selectedPlayerCount, leaderboardData, chatMessages, parseTournamentWinnerIntent, queueSamActionIntent])

  useEffect(() => {
    submitChatMessageRef.current = submitChatMessage
  }, [submitChatMessage])

  const handleSendMessage = useCallback(async () => {
    await submitChatMessage(inputMessage, { source: 'typed' })
  }, [inputMessage, submitChatMessage])

  const handleChatInputChange = useCallback((event) => {
    const nextValue = event.target.value
    if (voiceAutoSendInFlightRef.current && nextValue.trim() !== voiceAutoSendInFlightRef.current) {
      if (voiceAutoSendTimerRef.current) {
        clearTimeout(voiceAutoSendTimerRef.current)
        voiceAutoSendTimerRef.current = null
      }
      voiceAutoSendInFlightRef.current = ''
    }
    setInputMessage(nextValue)
    if (voiceDraftStatus && !isListening) {
      setVoiceDraftMessage('')
      setVoiceDraftStatus('')
    }
  }, [isListening, voiceDraftStatus])

  const handleChatOpen = useCallback(() => setChatOpen(true), [])
  const handleChatClose = useCallback(() => {
    setChatOpen(false)
    if (!isListening) return
    setVoiceDraftStatus('transcribing')
    setVoiceDraftMessage('Transcribing...')
    stopSamRecording()
  }, [isListening, stopSamRecording])

  const samVoiceReliabilityText = samVoiceWarning || (samVoiceWsConnected ? 'Voice connected' : 'Voice connecting')
  const samVoiceReliabilityClass = samVoiceWarning || !samVoiceWsConnected ? 'is-warning' : 'is-ready'
  const samVoiceButtonState = getMicButtonState({
    isRecording: isListening,
    isBusy: !isSamSpeaking && (isProcessing || voiceDraftStatus === 'transcribing' || voiceDraftStatus === 'final'),
    isUnavailable: !isSamSpeaking && samVoiceWsConnected === false,
    busyReason: voiceDraftStatus === 'transcribing' ? 'Transcribing...' : 'Sam is still responding',
    unavailableReason: samVoiceWarning || 'Voice connecting',
  })

  // Big Board full-screen display (read-only)
  if (bigBoard) {
    return (
      <div className="scorekeeper-panel-wrapper" style={{ padding: 24 }}>
        <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', marginBottom: 12 }}>
          <div style={{ display: 'flex', alignItems: 'center', gap: 12 }}>
            <div style={{ fontSize: 32, fontWeight: 800 }}>SAM</div>
            <div>
              <div style={{ fontSize: 28, fontWeight: 700, color: '#c8ff00' }}>ScoreKeeper Sam - Big Board</div>
              <div style={{ color: '#9ca3af' }}>Cabinet leaderboard (read-only)</div>
            </div>
          </div>
          <div style={{ color: '#9ca3af' }}>{new Date().toLocaleString()}</div>
        </div>
        <div style={{ marginTop: 16 }}>
          <table style={{ width: '100%', borderCollapse: 'collapse', fontSize: 18 }}>
            <thead>
              <tr style={{ borderBottom: '2px solid rgba(200,255,0,0.4)' }}>
                <th style={{ textAlign: 'left', padding: 12 }}>Player</th>
                <th style={{ textAlign: 'left', padding: 12 }}>Score</th>
                <th style={{ textAlign: 'left', padding: 12 }}>Time</th>
              </tr>
            </thead>
            <tbody>
              {(leaderboardData || []).slice(0, 10).map((entry, idx) => {
                const isProfile = Boolean(entry?.player_source === 'profile' || entry?.player_userId)
                return (
                  <tr key={idx} style={{ borderBottom: '1px solid rgba(148,163,184,0.2)' }}>
                    <td style={{ padding: 12 }}>
                      {entry.player || entry.bestPlayer || '--'}
                      {(entry.player || entry.bestPlayer) && (
                        <span style={{
                          marginLeft: 8,
                          fontSize: 12,
                          padding: '2px 8px',
                          borderRadius: 12,
                          border: '1px solid rgba(200,255,0,0.3)',
                          background: isProfile ? 'rgba(200,255,0,0.12)' : 'rgba(148,163,184,0.15)',
                          color: isProfile ? '#c8ff00' : '#d1d5db'
                        }}>{isProfile ? 'Profile' : 'Guest'}</span>
                      )}
                    </td>
                    <td style={{ padding: 12 }}>{formatScoreValue(entry.score ?? entry.bestScore)}</td>
                    <td style={{ padding: 12 }}>{entry.timestamp ? new Date(entry.timestamp).toLocaleTimeString() : '--'}</td>
                  </tr>
                )
              })}
            </tbody>
          </table>
        </div>
      </div>
    )
  }

  return (
    <div className="scorekeeper-panel-wrapper">
      <div className="sam-dashboard">
        {/* === HEADER === */}
        <header className="sam-header glass-panel">
          <div className="sam-header-left">
            <div className="sam-header-game">
              <span className="material-symbols-outlined game-icon">videogame_asset</span>
              <div>
                <h1>ScoreKeeper Sam</h1>
                <p className="cabinet-id">HIGH SCORE TRACKER // {aiStatus.toUpperCase()}</p>
              </div>
            </div>
            <div className="sam-header-divider" />
            {(topScoreLoading || scoreTargetBanner) && (
              <div
                className={`sam-header-ticker ${scoreTargetBanner?.mode || ''}`}
                style={topScoreLoading && !scoreTargetBanner ? { opacity: 0.55 } : undefined}
              >
                <span className="material-symbols-outlined">bolt</span>
                <span className="sam-header-ticker-copy">
                  <span className="sam-header-ticker-main">
                    {topScoreLoading && !scoreTargetBanner ? '... PTS TO BEAT!' : scoreTargetBanner?.main}
                  </span>
                  {!topScoreLoading && scoreTargetBanner?.detail && (
                    <span className="sam-header-ticker-detail">
                      {scoreTargetBanner.detail}
                    </span>
                  )}
                </span>
              </div>
            )}
          </div>
          <div className="sam-header-right">
            {/* View Toggle */}
            <div className="sam-view-toggle">
              <button
                className={activeView === 'highscores' ? 'active' : 'inactive'}
                onClick={() => setActiveView('highscores')}
              >
                High Scores
              </button>
              <button
                className={activeView === 'tournament' ? 'active' : 'inactive'}
                onClick={() => setActiveView('tournament')}
              >
                Tournament
              </button>
            </div>
            {/* Resume Last Tournament */}
            {savedTournamentList.length > 0 && (
              <button
                className="chat-toggle-btn"
                onClick={async () => {
                  try {
                    const last = savedTournamentList.find(item => item.status === 'active') || savedTournamentList[0]
                    if (!last?.id) return
                    const srv = await getTournament(last.id)
                    applyBackendTournament(srv, { silent: false })
                    setActiveView('tournament')
                  } catch {
                    addChatMessage('assistant', 'Failed to resume last tournament')
                  }
                }}
                title="Resume Last Tournament"
              >
                Resume
              </button>
            )}
            {/* Chat Toggle */}
            <button className="chat-toggle-btn" onClick={handleChatOpen}>
              Sam
            </button>
            {/* Sam Avatar */}
            <div className="sam-avatar-container">
              <div className="sam-avatar-img" style={{ backgroundImage: "url('/sam-avatar.jpeg')" }} />
              <div className="sam-avatar-status" />
            </div>
          </div>
        </header>

        {/* Local score source status */}
        {(pluginPaused || scoresCached || paused) && (
          <div className="scorekeeper-paused-banner">
            Local score source unavailable -- showing cached results
          </div>
        )}
        {mameCaptureStatus && (
          <div
            className="scorekeeper-paused-banner"
            style={{ borderColor: 'rgba(96,165,250,0.45)', color: '#bfdbfe' }}
          >
            MAME capture: {mameCaptureStatus.ui_label || 'Manual scoring available'}
          </div>
        )}
        {tournamentPersistPending && (
          <div className="scorekeeper-paused-banner">
            Saving tournament result to the local tournament file...
          </div>
        )}
        {tournamentSaveWarning && (
          <div
            className="scorekeeper-paused-banner"
            style={{ borderColor: 'rgba(248,113,113,0.55)', color: '#fecaca' }}
          >
            {tournamentSaveWarning}
          </div>
        )}

        {/* ========== HIGH SCORES VIEW ========== */}
        {activeView === 'highscores' && (
          <div className="sam-main">
            {/* Left Column: Leaderboard (60%) */}
            <section className="sam-leaderboard glass-panel">
              <div className="sam-leaderboard-header">
                <h2>
                  <span className="material-symbols-outlined">leaderboard</span>
                  ALL-TIME LEGENDS
                </h2>
                <div className="sam-time-filters" aria-label="Leaderboard scope">
                  {/* TODO(sam-v2): Only All-Time scope is shown today. Add Today
                      and Weekly time-scoped leaderboards (the backend has no
                      time-window query yet); keep All-Time as the default. */}
                  <span className="active">All-Time Local</span>
                </div>
              </div>
              <div className={`sam-leaderboard-body ${leaderboardData.length > 0 ? 'leaderboard-refresh-sparkle' : ''}`}>
                <table className="sam-leaderboard-table">
                  <thead>
                    <tr>
                      <th>Rank</th>
                      <th>Player</th>
                      <th>Score</th>
                      <th>Date</th>
                    </tr>
                  </thead>
                  <tbody>
                    {(leaderboardData || []).map((entry, idx) => {
                      const playerName = entry.player || entry.bestPlayer || '--'
                      const score = formatScoreValue(entry.score ?? entry.bestScore)
                      const dateStr = entry.timestamp ? new Date(entry.timestamp).toLocaleDateString(undefined, { month: 'short', day: 'numeric' }) : '--'
                      const gid = entry.gameId || entry.game_id

                      // Top 3 podium rows (Gold/Silver/Bronze)
                      if (idx < 3) {
                        const isNewRecord = idx === 0 && !leaderboardLoading; // sparkle on top #1
                        return (<LeaderboardRankRow key={idx} rank={idx + 1} playerName={playerName} score={score} dateStr={dateStr} gid={gid} onSelectGame={fetchByGame} isNewRecord={isNewRecord} />)
                      }

                      // Standard rows (#4+)
                      return (
                        <tr key={idx} className="sam-rank-row rank-standard" onClick={() => gid && fetchByGame(gid)} style={{ cursor: gid ? 'pointer' : 'default' }}>
                          <td>#{idx + 1}</td>
                          <td>{playerName}</td>
                          <td>{score}</td>
                          <td>{dateStr}</td>
                        </tr>
                      )
                    })}
                    {leaderboardLoading && leaderboardData.length === 0 && (
                      <tr>
                        <td colSpan="4" style={{ textAlign: 'center', padding: '2rem', color: 'var(--sam-text-muted)' }}>
                          Loading local scores...
                        </td>
                      </tr>
                    )}
                    {!leaderboardLoading && leaderboardData.length === 0 && (
                      <tr>
                        <td colSpan="4" style={{ textAlign: 'center', padding: '2rem', color: 'var(--sam-text-muted)' }}>
                          No scores recorded yet. Submit a score below to get started!
                        </td>
                      </tr>
                    )}
                  </tbody>
                </table>
              </div>
              {byGame && (
                <div className="sam-selected-game-summary" style={{ padding: '0.75rem 1rem', borderTop: '1px solid rgba(148,163,184,0.18)', color: 'var(--sam-text-muted)', fontSize: '0.85rem' }}>
                  <strong style={{ color: 'white' }}>{byGame.gameTitle || byGame.gameId || 'Selected game'}</strong>
                  {byGame.scores?.length > 0 ? (
                    <span>
                      {' '}top score: {byGame.scores[0]?.player || 'Unknown'} - {formatScoreValue(byGame.scores[0]?.score)}
                    </span>
                  ) : (
                    <span> has no recorded per-game scores yet.</span>
                  )}
                </div>
              )}
            </section>

            {/* Right Column: Sidebar (40%) */}
            <aside className="sam-sidebar">
              {/* Personal Stats Card */}
              <div className="sam-personal-stats glass-panel-highlight">
                <div className="bg-icon">
                  <span className="material-symbols-outlined">person</span>
                </div>
                <h3>
                  <span className="material-symbols-outlined">badge</span>
                  Cabinet Snapshot
                </h3>
                <div className="sam-stats-main">
                  <div>
                    <p className="stat-label">Cabinet Best</p>
                    <p className="stat-value-large">
                      {leaderboardData.length > 0 ? formatScoreValue(leaderboardData[0]?.score ?? leaderboardData[0]?.bestScore) : '--'}
                    </p>
                  </div>
                  <div style={{ textAlign: 'right' }}>
                    <p className="stat-label">Source</p>
                    <p className="stat-value-rank">Local</p>
                  </div>
                </div>
                <div className="sam-progress-bar">
                  <div className="fill" style={{ width: leaderboardData.length > 0 ? '100%' : '0%' }} />
                </div>
                <p className="sam-progress-label">
                  {leaderboardData.length > 0 ? `${leaderboardData.length} scores tracked` : 'No data yet'}
                </p>
                <div className="sam-stats-grid">
                  <div>
                    <p className="stat-mini-label">Total Games</p>
                    <p className="stat-mini-value">{leaderboardData.length}</p>
                  </div>
                  <div>
                    <p className="stat-mini-label">Status</p>
                    <p className="stat-mini-value stat-green">
                      {pluginPaused ? 'Cached local' : 'Local'} <span className="material-symbols-outlined" style={{ fontSize: '0.75rem', verticalAlign: 'middle' }}>{pluginPaused ? 'cloud_off' : 'arrow_upward'}</span>
                    </p>
                  </div>
                </div>
              </div>

              <div className="sam-coverage-card glass-panel">
                <div className="sam-review-header">
                  <h3>
                    <span className="material-symbols-outlined">analytics</span>
                    Score Coverage
                  </h3>
                  <span className="live-label">TRACKING</span>
                </div>
                <div className="sam-coverage-grid">
                  <div className="sam-coverage-stat">
                    <span className="sam-coverage-value">{coverage?.tracked_automatically ?? 0}</span>
                    <span className="sam-coverage-label">Auto</span>
                  </div>
                  <div className="sam-coverage-stat">
                    <span className="sam-coverage-value">{coverage?.pending_review ?? 0}</span>
                    <span className="sam-coverage-label">Review</span>
                  </div>
                  <div className="sam-coverage-stat">
                    <span className="sam-coverage-value">{coverage?.unsupported ?? 0}</span>
                    <span className="sam-coverage-label">Unsupported</span>
                  </div>
                </div>
                <p className="sam-coverage-footnote">
                  {coverage ? `${coverage.attempt_count} attempts logged, ${coverage.active_sessions} active session${coverage.active_sessions === 1 ? "" : "s"}` : "Loading score coverage..."}
                </p>
              </div>

              <div className="sam-review-queue glass-panel">
                <div className="sam-review-header">
                  <h3>
                    <span className="material-symbols-outlined">sports_score</span>
                    Active Arcade Session
                  </h3>
                  <span className="live-label">{activeArcadeSession?.status || 'IDLE'}</span>
                </div>
                <div className="sam-review-body">
                  {activeArcadeSession ? (
                    <div className="sam-review-item">
                      <div className="sam-review-copy">
                        <strong>{activeArcadeSession.game_title || 'Unknown game'}</strong>
                        <span>{activeArcadeSession.rom_name || activeArcadeSession.platform || 'No ROM evidence'}</span>
                        <span>{activeArcadeSession.tournament_binding?.status === 'bound'
                          ? `In play: ${activeArcadeSession.tournament_binding.player1} vs ${activeArcadeSession.tournament_binding.player2}`
                          : 'No bound tournament match'}</span>
                        <span>{activeArcadeSession.baseline_status ? `Baseline: ${activeArcadeSession.baseline_status}` : 'Baseline not captured'}</span>
                      </div>
                    </div>
                  ) : (
                    <div className="sam-review-empty">No LoRa-launched arcade session is active.</div>
                  )}
                </div>
              </div>

              <div className="sam-review-queue glass-panel">
                <div className="sam-review-header">
                  <h3>
                    <span className="material-symbols-outlined">rule_settings</span>
                    Winner Candidates
                  </h3>
                  <span className="live-label">{winnerCandidates.length} PENDING</span>
                </div>
                <div className="sam-review-body">
                  {winnerCandidates.length > 0 ? winnerCandidates.map((candidate) => (
                    <div key={candidate.candidate_id} className="sam-review-item">
                      <div className="sam-review-copy">
                        <strong>{candidate.game_title || candidate.tournament_binding?.game || 'Tournament match'}</strong>
                        <span>{candidate.winner_player ? `Candidate: ${candidate.winner_player}` : 'No single winner found'}</span>
                        <span>{candidate.tournament_binding?.player1 || 'P1'} vs {candidate.tournament_binding?.player2 || 'P2'}</span>
                        <span>{candidate.reason || 'Needs operator confirmation'}</span>
                      </div>
                      <div className="sam-review-actions">
                        <button className="action-btn" disabled={winnerCandidateBusyId === candidate.candidate_id || !candidate.winner_player} onClick={() => handleWinnerCandidateAction(candidate, 'apply')}>Confirm</button>
                        <button className="action-btn ghost-btn" disabled={winnerCandidateBusyId === candidate.candidate_id} onClick={() => handleWinnerCandidateAction(candidate, 'reject')}>Reject</button>
                      </div>
                    </div>
                  )) : (
                    <div className="sam-review-empty">No tournament winner candidates pending.</div>
                  )}
                </div>
              </div>

              <div className="sam-review-queue glass-panel">
                <div className="sam-review-header">
                  <h3>
                    <span className="material-symbols-outlined">fact_check</span>
                    Manual Review Queue
                  </h3>
                  <span className="live-label">{reviewQueue.length} PENDING</span>
                </div>
                <div className="sam-review-body">
                  {reviewQueue.length > 0 ? reviewQueue.map((attempt) => (
                    <div key={attempt.attempt_id} className="sam-review-item">
                      <div className="sam-review-copy">
                        <strong>{attempt.game_title}</strong>
                        <span>{attempt.player || "Unknown Player"}</span>
                        <span>{attempt.raw_score ?? "--"} pts | {attempt.strategy}</span>
                        <span>{attempt.metadata?.reason || "Needs operator confirmation"}</span>
                      </div>
                      <div className="sam-review-actions">
                        <button className="action-btn" disabled={reviewBusyId === attempt.attempt_id} onClick={() => handleReviewAction(attempt.attempt_id, "approve", attempt)}>Approve</button>
                        <button className="action-btn ghost-btn" disabled={reviewBusyId === attempt.attempt_id} onClick={() => handleReviewAction(attempt.attempt_id, "mark_unsupported", attempt)}>Unsupported</button>
                      </div>
                    </div>
                  )) : (
                    <div className="sam-review-empty">No review items pending.</div>
                  )}
                </div>
              </div>

              {/* Recent Records */}
              <div className="sam-recent-records glass-panel">
                <div className="sam-recent-records-header">
                  <h3>
                    <span className="material-symbols-outlined">new_releases</span>
                    Top Scores
                  </h3>
                  <span className="live-label">LOCAL TOP</span>
                </div>
                <div className="sam-recent-records-body">
                  {(leaderboardData || []).slice(0, 5).map((entry, idx) => (
                    <div key={idx} className="sam-record-item">
                      <div style={{ display: 'flex', alignItems: 'center', gap: '0.5rem', overflow: 'hidden', flex: 1 }}>
                        <div className={`record-rank ${idx < 3 ? 'highlight' : 'standard'}`}>#{idx + 1}</div>
                        <span className="record-name">{entry.player || entry.bestPlayer || '--'}</span>
                      </div>
                      <div style={{ textAlign: 'right' }}>
                        <span className="record-score">{formatScoreValue(entry.score ?? entry.bestScore)}</span>
                        {idx === 0 && <span className="record-new">BEST</span>}
                      </div>
                    </div>
                  ))}
                  {leaderboardData.length === 0 && (
                    <div style={{ textAlign: 'center', color: 'var(--sam-text-dim)', fontSize: '0.8rem' }}>
                      No top scores yet
                    </div>
                  )}
                </div>
              </div>

              {/* Cabinet Analytics */}
              <div className="sam-cabinet-analytics glass-panel">
                <h3>Cabinet Analytics</h3>
                <div className="sam-analytics-grid">
                  <div className="sam-analytics-card">
                    <div className="card-icon primary">
                      <span className="material-symbols-outlined">joystick</span>
                    </div>
                    <p className="card-value">{leaderboardData.length}</p>
                    <p className="card-label">Total Scores</p>
                  </div>
                  <div className="sam-analytics-card">
                    <div className="card-icon secondary">
                      <span className="material-symbols-outlined">schedule</span>
                    </div>
                    <p className="card-value">{tournamentList.length}</p>
                    <p className="card-label">Tournaments</p>
                  </div>
                </div>
                <div className="sam-cabinet-health">
                  <div className="health-header">
                    <span className="health-label">SYSTEM STATUS</span>
                    <span className="health-value">{pluginPaused ? 'Cached' : 'Local ready'}</span>
                  </div>
                  <div className="health-bar">
                    <div className="health-bar-fill" style={{ width: pluginPaused ? '50%' : '98%' }} />
                  </div>
                </div>
              </div>
              {/* Live Score */}
              <LiveScoreWidget />
            </aside>
          </div>
        )}

        {/* ========== TOURNAMENT VIEW ========== */}
        {activeView === 'tournament' && (
          <div className="sam-tournament-view">
            {/* Left: Bracket Display */}
            <div className="sam-bracket-display glass-panel">
              <div className="bracket-header">
                <h2>
                  <span className="material-symbols-outlined">trophy</span>
                  {tournament.name}
                </h2>
                <span style={{ fontSize: '0.75rem', color: 'var(--sam-text-muted)' }}>
                  {tournament.status === 'active' ? 'Active' : tournament.status === 'completed' ? 'Completed' : tournament.status === 'archived' ? 'Archived' : 'Setup'}
                </span>
              </div>
              {/* Match Status Bar */}
              {currentMatchInfo && tournament.status === 'active' && (
                <div className="sam-match-status-bar">
                  <div className="match-status-round">
                    <span className="match-status-dot" />
                    {currentMatchInfo.roundLabel}
                  </div>
                  <div className="match-status-vs">
                    <span className="match-status-player">{currentMatchInfo.player1}</span>
                    <span className="match-status-divider">vs</span>
                    <span className="match-status-player">{currentMatchInfo.player2}</span>
                  </div>
                  <div className="match-status-progress">
                    Match {currentMatchInfo.matchNumber} of {currentMatchInfo.totalMatches}
                    {currentMatchInfo.allComplete && ' done'}
                  </div>
                </div>
              )}
              {tournament.winner && (
                <div className="sam-match-status-bar champion">
                  <span className="material-symbols-outlined" style={{ color: '#ffd700' }}>emoji_events</span>
                  <span className="match-status-champion">Champion: {tournament.winner.name}</span>
                </div>
              )}
              {tournament.status === 'archived' && (
                <div className="sam-match-status-bar">
                  <div className="match-status-round">
                    <span className="material-symbols-outlined">inventory_2</span>
                    Archived tournament
                  </div>
                  <div className="match-status-progress">Read-only local record</div>
                </div>
              )}
              <div className="sam-bracket-body">
                {tournament.status === 'setup' ? (
                  <div style={{ display: 'flex', flexDirection: 'column', alignItems: 'center', justifyContent: 'center', height: '100%', gap: '1rem', color: 'var(--sam-text-muted)' }}>
                    <span className="material-symbols-outlined" style={{ fontSize: '4rem', color: 'var(--sam-primary)', opacity: 0.3 }}>emoji_events</span>
                    <h2 style={{ margin: 0, color: 'white' }}>Ready to Create Tournament</h2>
                    <p>Enter player names and click "Create Custom Bracket" to begin</p>
                  </div>
                ) : (
                  <div className="bracket-grid">
                    {tournament.bracket?.round1?.length > 0 && (
                      <div className="round">
                        <div className="round-label">ROUND 1</div>
                        {tournament.bracket.round1.map((match) => (
                          <BracketMatch key={match.id} match={match} roundType="round1" isLive={currentMatchInfo && currentMatchInfo.matchId === match.id} onPlayerClick={tournament.status === 'active' && !tournamentPersistPending ? advancePlayer : () => { }} />
                        ))}
                      </div>
                    )}
                    {tournament.bracket?.round2?.length > 0 && (
                      <div className="round">
                        <div className="round-label">ROUND 2</div>
                        {tournament.bracket.round2.map((match) => (
                          <BracketMatch key={match.id} match={match} roundType="round2" isLive={currentMatchInfo && currentMatchInfo.matchId === match.id} onPlayerClick={tournament.status === 'active' && !tournamentPersistPending ? advancePlayer : () => { }} />
                        ))}
                      </div>
                    )}
                    {tournament.bracket?.quarterfinals?.length > 0 && (
                      <div className="round">
                        <div className="round-label">QUARTERFINALS</div>
                        {tournament.bracket.quarterfinals.map((match) => (
                          <BracketMatch key={match.id} match={match} roundType="quarterfinals" isLive={currentMatchInfo && currentMatchInfo.matchId === match.id} onPlayerClick={tournament.status === 'active' && !tournamentPersistPending ? advancePlayer : () => { }} />
                        ))}
                      </div>
                    )}
                    {tournament.bracket?.semifinals?.length > 0 && (
                      <div className="round">
                        <div className="round-label">SEMIFINALS</div>
                        {tournament.bracket.semifinals.map((match) => (
                          <BracketMatch key={match.id} match={match} roundType="semifinals" isLive={currentMatchInfo && currentMatchInfo.matchId === match.id} onPlayerClick={tournament.status === 'active' && !tournamentPersistPending ? advancePlayer : () => { }} />
                        ))}
                      </div>
                    )}
                    {tournament.bracket?.finals?.length > 0 && (
                      <div className="round">
                        <div className="round-label">FINALS</div>
                        <BracketMatch match={tournament.bracket.finals[0]} roundType="finals" isLive={currentMatchInfo && currentMatchInfo.matchId === tournament.bracket.finals[0].id} onPlayerClick={tournament.status === 'active' && !tournamentPersistPending ? advancePlayer : () => { }} />
                        <div className={`tournament-winner-display${tournament.winner ? ' champion-crowned sparkle champion-animation' : ''}`}>
                          <div className="trophy-icon">
                            <img src="/champion-trophy.png" alt="Champion Trophy" className="trophy-img" />
                            {tournament.winner && <span className="trophy-sparkle" style={{ animation: 'sparkle 1.2s ease-out 3, champion-pulse 2s infinite' }}>🏆</span>}
                          </div>
                          <div style={{ fontSize: '1.25rem', fontWeight: 700, color: tournament.winner ? '#ffd700' : 'var(--sam-text-muted)' }}>
                            {tournament.winner ? tournament.winner.name : 'TBD'}
                          </div>
                        </div>
                      </div>
                    )}
                  </div>
                )}
              </div>
            </div>

            {/* Right: Setup Panel */}
            <div className="sam-setup-panel glass-panel">
              <div className="section-title">Tournament Name</div>
              <input
                type="text"
                className="player-input"
                value={tournament.name}
                onChange={(e) => setTournament(prev => ({ ...prev, name: e.target.value }))}
                placeholder="Tournament Name"
                style={{ marginBottom: '1rem' }}
              />

              <div className="section-title">Quick Start</div>
              <div className="preset-buttons">
                <button className="preset-btn" onClick={() => {
                  const familyNames = ['Mom', 'Dad', 'Sarah', 'Mike', 'Tommy', 'Lisa', 'Alex', 'Jordan']
                  const filled = familyNames.slice(0, selectedPlayerCount)
                  while (filled.length < selectedPlayerCount) filled.push(`Player ${filled.length + 1}`)
                  setPlayerNames(prev => ({ ...prev, [selectedPlayerCount]: filled }))
                  addChatMessage('assistant', 'Family roster loaded! Hit Create Custom Bracket when ready.')
                }}>Family</button>
                <button className="preset-btn" onClick={() => {
                  const names = Array.from({ length: selectedPlayerCount }, (_, i) => `Player ${i + 1}`)
                  setPlayerNames(prev => ({ ...prev, [selectedPlayerCount]: names }))
                  addChatMessage('assistant', 'Generic player names set. Rename them and hit Create!')
                }}>Friends</button>
                <button className="preset-btn" onClick={() => {
                  const current = [...playerNames[selectedPlayerCount]]
                  for (let i = current.length - 1; i > 0; i--) {
                    const j = Math.floor(Math.random() * (i + 1));
                    [current[i], current[j]] = [current[j], current[i]]
                  }
                  setPlayerNames(prev => ({ ...prev, [selectedPlayerCount]: current }))
                  addChatMessage('assistant', 'Players shuffled! Seeding randomized.')
                }}>Random</button>
                <button className="preset-btn" onClick={async () => {
                  if (savedTournamentList.length === 0) {
                    addChatMessage('assistant', 'No saved tournaments found.')
                    return
                  }
                  try {
                    const last = savedTournamentList.find(item => item.status === 'active') || savedTournamentList[0]
                    const srv = await getTournament(last.id)
                    applyBackendTournament(srv, { silent: false })
                  } catch { addChatMessage('assistant', 'Failed to load saved tournament.') }
                }}>Load Saved</button>
                {archivedTournamentList.length > 0 && (
                  <button className="preset-btn" onClick={async () => {
                    try {
                      const last = archivedTournamentList[0]
                      const srv = await getTournament(last.id)
                      applyBackendTournament(srv, { silent: false })
                    } catch { addChatMessage('assistant', 'Failed to load archived tournament.') }
                  }}>Load Archive</button>
                )}
                {tournament.status === 'completed' && (
                  <button className="preset-btn" onClick={archiveCurrentTournament} disabled={tournamentPersistPending}>
                    Archive Completed
                  </button>
                )}
              </div>

              <div className="section-title">Player Count</div>
              <div className="player-count-buttons">
                {PLAYER_COUNTS.map(count => (
                  <button
                    key={count}
                    className={`player-count-btn ${selectedPlayerCount === count ? 'selected' : '--'}`}
                    onClick={() => setSelectedPlayerCount(count)}
                  >
                    {count}P
                  </button>
                ))}
              </div>

              <div className="section-title" style={{ marginTop: '1rem' }}>Submit Score</div>
              <div style={{ display: 'flex', gap: '0.25rem', alignItems: 'center', marginBottom: '0.5rem' }}>
                <label style={{ display: 'flex', alignItems: 'center', gap: '0.375rem', fontSize: '0.8rem' }}>
                  <input
                    type="checkbox"
                    checked={useProfileForScore}
                    onChange={(e) => {
                      const on = e.target.checked
                      setUseProfileForScore(on)
                      setScorePreview(null)
                      setGuestScoreConfirmKey(null)
                      if (on && profileData?.displayName) {
                        setScoreForm(prev => ({ ...prev, player: profileData.displayName }))
                      }
                    }}
                    disabled={!profileData}
                  />
                  Use Profile {profileData?.displayName ? `(${profileData.displayName})` : '--'}
                </label>
              </div>
              <input type="text" className="player-input" placeholder="Game" value={scoreForm.game} onChange={(e) => updateScoreField('game', e.target.value)} />
              <input type="text" className="player-input" placeholder="Player Name" value={useProfileForScore && profileData?.displayName ? profileData.displayName : scoreForm.player} onChange={(e) => updateScoreField('player', e.target.value)} disabled={useProfileForScore && !!profileData?.displayName} />
              <input type="number" className="player-input" placeholder="Score" value={scoreForm.score} onChange={(e) => updateScoreField('score', e.target.value)} />
              <div style={{ display: 'flex', gap: '0.25rem', marginTop: '0.5rem', flexWrap: 'wrap' }}>
                <button className="action-btn" onClick={() => handleManualScorePreview()} disabled={!canPreviewManualScore}>Preview</button>
                {scorePreviewIsGuest && !guestScoreConfirmed && (
                  <button className="action-btn" onClick={confirmGuestScore}>Confirm Guest</button>
                )}
                <button className="action-btn" onClick={handleManualScoreApply} disabled={!scorePreview || guestScoreNeedsConfirmation}>Apply</button>
                <button className="action-btn ghost-btn" onClick={undoLast} disabled={!lastBackup}>Undo</button>
              </div>
              {scorePreview && (
                <div style={{ marginTop: '0.5rem', padding: '0.5rem', background: 'rgba(13, 204, 242, 0.1)', borderRadius: '0.375rem' }}>
                  {scorePreviewNotice && (
                    <div style={{ marginBottom: '0.5rem', color: '#fbbf24', fontSize: '0.75rem' }}>{scorePreviewNotice}</div>
                  )}
                  <pre style={{ fontSize: '0.7rem', color: 'var(--sam-primary)', margin: 0, whiteSpace: 'pre-wrap' }}>{JSON.stringify(scorePreview, null, 2)}</pre>
                </div>
              )}

              <div className="section-title" style={{ marginTop: '1rem' }}>Player Names</div>
              <div style={{ display: 'flex', gap: '0.25rem', marginBottom: '0.5rem' }}>
                <button className="action-btn" onClick={() => {
                  if (!profileData?.displayName) return
                  setPlayerNames(prev => {
                    const copy = { ...prev }
                    const names = [...copy[selectedPlayerCount]]
                    const emptyIndex = names.findIndex(n => !n || n.startsWith('Player '))
                    const idx = emptyIndex >= 0 ? emptyIndex : 0
                    names[idx] = profileData.displayName
                    copy[selectedPlayerCount] = names
                    return copy
                  })
                }} disabled={!profileData?.displayName}>Add Myself</button>
              </div>
              <div className="player-inputs">
                {Array.from({ length: selectedPlayerCount }, (_, index) => (
                  <input key={index} type="text" className="player-input" placeholder={`Player ${index + 1}`} value={playerNames[selectedPlayerCount][index] || '--'} onChange={(e) => updatePlayerName(index, e.target.value)} />
                ))}
              </div>

              <div className="create-bracket-section">
                <button className="create-bracket-btn" onClick={createCustomBracket}>Create Custom Bracket</button>
                <div className="players-entered">{(tournament.players?.length || 0)} players entered</div>
              </div>
            </div>
          </div>
        )}

        {/* ========== FOOTER -- Quick Score Entry (High Scores view only) ========== */}
        {activeView === 'highscores' && (
          <footer className="sam-footer glass-panel">
            <form className="sam-score-form" onSubmit={(e) => { e.preventDefault() }}>
              <div className="sam-game-input">
                <span className="material-symbols-outlined game-icon" style={{ fontSize: '1.25rem' }}>sports_esports</span>
                <input type="text" placeholder="Game title..." value={scoreForm.game} onChange={(e) => updateScoreField('game', e.target.value)} />
              </div>
              <div className="sam-player-select">
                <span className="material-symbols-outlined select-icon">account_circle</span>
                <select
                  value={useProfileForScore && profileData?.displayName ? 'profile' : 'guest'}
                  onChange={(e) => {
                    const isProfile = e.target.value === 'profile'
                    setUseProfileForScore(isProfile)
                    setScorePreview(null)
                    setGuestScoreConfirmKey(null)
                    if (isProfile && profileData?.displayName) {
                      setScoreForm(prev => ({ ...prev, player: profileData.displayName }))
                    }
                  }}
                >
                  <option value="guest">Guest</option>
                  {profileData?.displayName && <option value="profile">{profileData.displayName}</option>}
                </select>
              </div>
              <div className="sam-score-input">
                <span className="input-prefix">PTS:</span>
                <input type="text" placeholder="00,000,000" value={scoreForm.score} onChange={(e) => updateScoreField('score', e.target.value)} />
              </div>
              <button type="button" className="sam-undo-btn" onClick={undoLast} disabled={!lastBackup} title={lastBackup ? 'Undo last score' : 'No backup available'}>
                <span className="material-symbols-outlined">undo</span>
              </button>
              <button
                type="button"
                className="sam-submit-btn"
                disabled={!canPreviewQuickScore}
                onClick={handleQuickScoreAction}
              >
                <span>{scorePreview ? (guestScoreNeedsConfirmation ? 'Confirm Guest' : 'Log Score') : 'Preview Score'}</span>
                <span className="material-symbols-outlined">{scorePreview ? (guestScoreNeedsConfirmation ? 'person_alert' : 'publish') : 'visibility'}</span>
              </button>
            </form>
            {scorePreview && (
              <div style={{ marginTop: '0.5rem', padding: '0.5rem', background: 'rgba(13, 204, 242, 0.1)', borderRadius: '0.375rem' }}>
                {scorePreviewNotice && (
                  <div style={{ marginBottom: '0.5rem', color: '#fbbf24', fontSize: '0.75rem' }}>{scorePreviewNotice}</div>
                )}
                <pre style={{ fontSize: '0.7rem', color: 'var(--sam-primary)', margin: 0, whiteSpace: 'pre-wrap' }}>{JSON.stringify(scorePreview, null, 2)}</pre>
              </div>
            )}
          </footer>
        )}
      </div>

      {/* Chat Sidebar */}
      {chatOpen && (
        <div className="panel-chat-sidebar" role="dialog" aria-label="Chat with Sam" data-voice-profile={SAM_CHAT_CONFIG.voiceProfile}>
          <div className="chat-header">
            <img src="/sam-avatar.jpeg" alt="Sam" className="chat-avatar" />
            <div className="chat-info">
              <h3>ScoreKeeper Sam</h3>
              <div className="chat-status">Ready to assist</div>
              <div className={`chat-voice-status ${samVoiceReliabilityClass}`} aria-live="polite">
                <span className="chat-voice-status-dot" aria-hidden="true" />
                <span>{samVoiceReliabilityText}</span>
              </div>
            </div>
            <button className="chat-close-btn" onClick={handleChatClose} aria-label="Close chat">x</button>
          </div>

          <div className="welcome-message">
            Welcome to ScoreKeeper Sam. I track local high scores, help review manual scores, and run basic 4/8/16/32 player brackets. What needs checking?
          </div>

          <div className="chat-messages" ref={chatMessagesRef}>
            {chatMessages.map((message) => (
              <div key={message.id} className={`message ${message.type}`}>
                <div className="message-avatar">{message.type === 'user' ? 'YOU' : 'SAM'}</div>
                <div className="message-content">
                  <div>{message.content}</div>
                  {message.actionType === 'confirmTournamentResult' && pendingTournamentAction?.id === message.actionId && (
                    <div className="sam-confirm-actions">
                      <button
                        type="button"
                        className="action-btn"
                        onClick={() => applyConfirmedTournamentResult(pendingTournamentAction)}
                        disabled={isProcessing}
                      >
                        Apply Result
                      </button>
                      <button
                        type="button"
                        className="action-btn ghost-btn"
                        onClick={() => {
                          setPendingTournamentAction(null)
                          addChatMessage('assistant', 'Result cancelled. No bracket changes were made.')
                          setAiStatus('AI Ready')
                        }}
                      >
                        Cancel
                      </button>
                    </div>
                  )}
                  {message.actionType === 'samActionIntent' && pendingSamActionIntent?.id === message.actionId && (
                    <div className="sam-confirm-actions">
                      {isSamConfirmableAction(pendingSamActionIntent) && (
                        <button
                          type="button"
                          className="action-btn"
                          onClick={() => confirmPendingSamAction(pendingSamActionIntent)}
                          disabled={isProcessing}
                        >
                          {getSamActionConfirmLabel(pendingSamActionIntent)}
                        </button>
                      )}
                      <button
                        type="button"
                        className="action-btn ghost-btn"
                        onClick={() => {
                          setPendingSamActionIntent(null)
                          addChatMessage('assistant', 'Action dismissed. No ScoreKeeper changes were made.')
                          setAiStatus('AI Ready')
                        }}
                      >
                        Dismiss
                      </button>
                    </div>
                  )}
                </div>
              </div>
            ))}
            {voiceDraftMessage && (
              <div className={`message ${['blocked', 'error', 'no-audio'].includes(voiceDraftStatus) ? 'system' : 'user'} voice-draft ${voiceDraftStatus ? `voice-${voiceDraftStatus}` : ''}`}>
                <div className="message-avatar">{['blocked', 'error', 'no-audio'].includes(voiceDraftStatus) ? 'SAM' : 'YOU'}</div>
                <div className="message-content">
                  <div>{voiceDraftMessage}</div>
                  {voiceDraftStatus === 'final' && (
                    <div className="voice-draft-meta">Sending to Sam...</div>
                  )}
                </div>
              </div>
            )}
            {isProcessing && (
              <div className="message assistant">
                <div className="message-avatar">SAM</div>
                <div className="message-content">Processing command...</div>
              </div>
            )}
          </div>

          <div className="chat-input-area">
            <div className="input-container">
              <button
                className={[
                  'voice-btn',
                  isListening ? 'listening' : '',
                  isSamSpeaking ? 'speaking' : '',
                  samVoiceButtonState.isBusy ? 'is-loading' : '',
                  samVoiceButtonState.isUnavailable ? 'is-unavailable' : '',
                ].filter(Boolean).join(' ')}
                aria-label={samVoiceButtonState.ariaLabel}
                onClick={handleSamMicToggle}
                disabled={samVoiceButtonState.disabled}
                aria-busy={samVoiceButtonState.ariaBusy}
                title={samVoiceButtonState.title}
              >
                {samVoiceButtonState.label}
              </button>
              <input
                type="text"
                className="chat-input"
                placeholder="Type your command..."
                value={inputMessage}
                onChange={handleChatInputChange}
                onKeyPress={(e) => e.key === 'Enter' && handleSendMessage()}
                disabled={isProcessing}
              />
              <button className="execute-btn" onClick={handleSendMessage} disabled={isProcessing || !inputMessage.trim()}>
                {isProcessing ? 'PROCESSING...' : 'EXECUTE'}
              </button>
            </div>
          </div>
        </div>
      )}
    </div>
  )
}
