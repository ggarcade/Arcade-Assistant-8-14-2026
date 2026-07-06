import { useState, useEffect, useRef, useCallback, useMemo } from 'react'
import { previewTournamentCreate, applyTournamentCreate, previewTournamentReport, applyTournamentReport, getTournament, listTournaments, archiveTournament } from '../../services/scorekeeperClient'
import { isSamConfirmableAction } from './samActionSafety'
import { ROUND_KEY_MAP, roundKeyFor, createPlayerObject, extractPlayersFromMatches, buildBracketFromMatches, buildLocalBracket, normalizePlayerToken, playerNameIsReady, extractScoreText, inferPlayerCount, deriveCurrentRound } from './bracketHelpers'

const TOURNAMENT_SAVE_FAILURE_MESSAGE = 'Sam advanced that locally, but I could not save the tournament file. Please retry before continuing.'

export function useTournament({ addChatMessage, setActiveView, setLastBackup, setAiStatus, setIsProcessing, lastBackup, speakAsSam, undoLast, restoreFromBackup, setPendingSamActionIntent }) {
  // Tournament State Management
  const [selectedPlayerCount, setSelectedPlayerCount] = useState(8)
  const [playerNames, setPlayerNames] = useState({
    4: ['Player 1', 'Player 2', 'Player 3', 'Player 4'],
    8: ['Mom', 'Dad', 'Sarah', 'Mike', 'Tommy', 'Lisa', 'Alex', 'Jordan'],
    16: Array.from({ length: 16 }, (_, i) => `Player ${i + 1}`),
    32: Array.from({ length: 32 }, (_, i) => `Player ${i + 1}`)
  })

  const [tournament, setTournament] = useState({
    id: null,
    name: `Tournament (8 Players)`,
    status: 'active',
    players: ['Mom', 'Dad', 'Sarah', 'Mike', 'Tommy', 'Lisa', 'Alex', 'Jordan'],
    bracket: null,
    currentRound: 'quarterfinals',
    winner: null,
    createdAt: null
  })
  const [pendingTournamentAction, setPendingTournamentAction] = useState(null)
  const [tournamentList, setTournamentList] = useState([])
  const [archivedTournamentList, setArchivedTournamentList] = useState([])

  const [tournamentSaveWarning, setTournamentSaveWarning] = useState('')
  const [tournamentPersistPending, setTournamentPersistPending] = useState(false)

  const initialBracketInit = useRef(false)
  const suppressAutoBracket = useRef(false)

  const generateBracket = useCallback((playerCount, names) => buildLocalBracket(playerCount, names), [])

  const adaptTournamentFromBackend = useCallback((data) => {
    if (!data || !Array.isArray(data.matches)) return null
    const playerCount = inferPlayerCount(data)
    const players = extractPlayersFromMatches(data.matches, playerCount)
    const bracket = buildBracketFromMatches(data.matches, playerCount) || buildLocalBracket(playerCount, players)
    const currentRound = deriveCurrentRound(data.matches, playerCount)

    const finalKey = ROUND_KEY_MAP[playerCount] ? ROUND_KEY_MAP[playerCount][ROUND_KEY_MAP[playerCount].length - 1] : 'finals'
    const finalMatch = Array.isArray(bracket?.[finalKey]) ? bracket[finalKey][0] : null
    const winnerObject = finalMatch?.winner || (data.winner ? createPlayerObject(data.winner, 'winner') : null)

    return {
      playerCount,
      playerNames: players,
      tournamentState: {
        id: data.id,
        name: data.name || `Tournament (${playerCount} Players)`,
        status: data.status || 'active',
        players,
        bracket,
        currentRound,
        winner: winnerObject,
        createdAt: data.created_at ? new Date(data.created_at) : null,
        game: data.game || 'General'
      }
    }
  }, [])

  const applyBackendTournament = useCallback((serverData, options = {}) => {
    const adapted = adaptTournamentFromBackend(serverData)
    if (!adapted) return false
    suppressAutoBracket.current = true
    initialBracketInit.current = true
    setTournamentSaveWarning('')
    setTournamentPersistPending(false)
    setTournament({
      ...adapted.tournamentState
    })
    setPlayerNames(prev => ({
      ...prev,
      [adapted.playerCount]: adapted.playerNames
    }))
    setSelectedPlayerCount(adapted.playerCount)
    setTournamentList(prev => Array.isArray(prev)
      ? prev.map(item => item.id === serverData.id
        ? {
          ...item,
          status: adapted.tournamentState.status,
          player_count: adapted.playerCount,
          created_at: serverData.created_at ?? item.created_at
        }
        : item)
      : prev
    )
    setTimeout(() => {
      suppressAutoBracket.current = false
    }, 0)
    if (!options?.silent) {
      addChatMessage('system', `Resumed tournament: ${adapted.tournamentState.name}`)
    }
    return true
  }, [adaptTournamentFromBackend, addChatMessage])

  const refreshTournamentLists = useCallback(async () => {
    const [all, archived] = await Promise.all([
      listTournaments(),
      listTournaments({ status: 'archived' })
    ])
    const tournaments = Array.isArray(all?.tournaments) ? all.tournaments : []
    const archivedItems = Array.isArray(archived?.tournaments) ? archived.tournaments : []
    setTournamentList(tournaments)
    setArchivedTournamentList(archivedItems)
    return tournaments
  }, [])

  // Initialize bracket on component mount
  useEffect(() => {
    if (suppressAutoBracket.current) return
    if (initialBracketInit.current) return
    if (tournament.id) return
    initialBracketInit.current = true
    const bracket = generateBracket(selectedPlayerCount, playerNames[selectedPlayerCount])
    setTournament(prev => ({
      ...prev,
      players: playerNames[selectedPlayerCount].slice(0, selectedPlayerCount),
      bracket,
      status: prev.status === 'setup' ? 'setup' : 'active',
      currentRound: roundKeyFor(selectedPlayerCount, 1),
      winner: null
    }))
  }, [generateBracket, playerNames, selectedPlayerCount, tournament.id])

  // Update bracket when player count changes
  useEffect(() => {
    const bracket = generateBracket(selectedPlayerCount, playerNames[selectedPlayerCount])
    setTournament(prev => {
      if (suppressAutoBracket.current) return prev
      if (prev.id) return prev
      return {
        ...prev,
        name: `Tournament (${selectedPlayerCount} Players)`,
        players: playerNames[selectedPlayerCount].slice(0, selectedPlayerCount),
        bracket,
        status: 'active',
        winner: null,
        currentRound: roundKeyFor(selectedPlayerCount, 1)
      }
    })
  }, [selectedPlayerCount, generateBracket, playerNames])

  // Helper: map UI bracket location to backend match_index ordering
  const computeMatchIndex = useCallback((roundType, matchLocalIndex) => {
    // Offsets per player count (single elimination)
    if (selectedPlayerCount === 4) {
      if (roundType === 'semifinals') return matchLocalIndex // 0..1
      if (roundType === 'finals') return 2
    }
    if (selectedPlayerCount === 8) {
      if (roundType === 'quarterfinals') return matchLocalIndex // 0..3
      if (roundType === 'semifinals') return 4 + matchLocalIndex // 4..5
      if (roundType === 'finals') return 6
    }
    if (selectedPlayerCount === 16) {
      if (roundType === 'round1') return matchLocalIndex // 0..7
      if (roundType === 'quarterfinals') return 8 + matchLocalIndex // 8..11
      if (roundType === 'semifinals') return 12 + matchLocalIndex // 12..13
      if (roundType === 'finals') return 14
    }
    if (selectedPlayerCount === 32) {
      if (roundType === 'round1') return matchLocalIndex // 0..15
      if (roundType === 'round2') return 16 + matchLocalIndex // 16..23
      if (roundType === 'quarterfinals') return 24 + matchLocalIndex // 24..27
      if (roundType === 'semifinals') return 28 + matchLocalIndex // 28..29
      if (roundType === 'finals') return 30
    }
    return null
  }, [selectedPlayerCount])

  const getPlayableTournamentMatches = useCallback(() => {
    const keys = ROUND_KEY_MAP[selectedPlayerCount] || []
    const matches = []
    keys.forEach((roundType) => {
      const roundMatches = Array.isArray(tournament.bracket?.[roundType]) ? tournament.bracket[roundType] : []
      roundMatches.forEach((match, localIndex) => {
        const player1Name = match?.player1?.name
        const player2Name = match?.player2?.name
        const matchIndex = computeMatchIndex(roundType, localIndex)
        if (
          matchIndex != null &&
          !match?.winner &&
          playerNameIsReady(player1Name) &&
          playerNameIsReady(player2Name)
        ) {
          matches.push({ match, roundType, localIndex, matchIndex, player1Name, player2Name })
        }
      })
    })
    return matches
  }, [computeMatchIndex, selectedPlayerCount, tournament.bracket])

  const parseTournamentWinnerIntent = useCallback((message) => {
    if (!tournament?.id || tournament.status !== 'active') return null
    const text = normalizePlayerToken(message)
    if (!text) return null

    const hasWinnerVerb = /\b(advance|beat|beats|defeated|over|won|record|winner)\b/.test(text)
    if (!hasWinnerVerb) return null

    const playableMatches = getPlayableTournamentMatches()
    if (playableMatches.length === 0) return null

    const activeRoundMatches = playableMatches.filter(item => item.roundType === tournament.currentRound)
    const candidates = activeRoundMatches.length > 0 ? activeRoundMatches : playableMatches
    const p1Requested = /\b(p1|player 1)\b/.test(text)
    const p2Requested = /\b(p2|player 2)\b/.test(text)

    for (const item of candidates) {
      const p1Token = normalizePlayerToken(item.player1Name)
      const p2Token = normalizePlayerToken(item.player2Name)
      const mentionsP1 = p1Requested || (p1Token.length > 1 && text.includes(p1Token))
      const mentionsP2 = p2Requested || (p2Token.length > 1 && text.includes(p2Token))

      if (mentionsP1 && !mentionsP2) {
        return { ...item, winnerName: item.player1Name, loserName: item.player2Name, scoreText: extractScoreText(message) }
      }
      if (mentionsP2 && !mentionsP1) {
        return { ...item, winnerName: item.player2Name, loserName: item.player1Name, scoreText: extractScoreText(message) }
      }
      if (mentionsP1 && mentionsP2) {
        const p1Pos = text.indexOf(p1Token)
        const p2Pos = text.indexOf(p2Token)
        const winnerIsP1 = p1Requested || (!p2Requested && p1Pos >= 0 && p2Pos >= 0 && p1Pos < p2Pos)
        return {
          ...item,
          winnerName: winnerIsP1 ? item.player1Name : item.player2Name,
          loserName: winnerIsP1 ? item.player2Name : item.player1Name,
          scoreText: extractScoreText(message)
        }
      }
    }

    return null
  }, [getPlayableTournamentMatches, tournament])

  const applyConfirmedTournamentResult = useCallback(async (action) => {
    if (!action?.tournamentId || action.matchIndex == null || !action.winnerName) return
    setIsProcessing(true)
    setAiStatus('Applying result...')
    try {
      await previewTournamentReport({
        tournament_id: action.tournamentId,
        match_index: action.matchIndex,
        winner_player: action.winnerName
      })
      const result = await applyTournamentReport({
        tournament_id: action.tournamentId,
        match_index: action.matchIndex,
        winner_player: action.winnerName
      })
      if (result?.backup_path) setLastBackup(result.backup_path)
      if (result?.tournament) {
        applyBackendTournament(result.tournament, { silent: true })
      } else {
        const serverData = await getTournament(action.tournamentId)
        applyBackendTournament(serverData, { silent: true })
      }
      setPendingTournamentAction(null)
      setActiveView('tournament')
      setTournamentSaveWarning('')
      addChatMessage('assistant', `Official result recorded: ${action.winnerName} over ${action.loserName}.`)
      setAiStatus('AI Ready')
    } catch (err) {
      setTournamentSaveWarning('Sam could not save that tournament result. No bracket changes were applied.')
      addChatMessage('assistant', `Could not apply result: ${err?.message || err?.detail || 'unknown error'}`)
      setAiStatus('AI Ready')
    } finally {
      setIsProcessing(false)
    }
  }, [addChatMessage, applyBackendTournament, getTournament, previewTournamentReport, applyTournamentReport])

  const advancePlayer = useCallback(async (matchId, playerId, roundType) => {
    if (!tournament?.id || tournament.status !== 'active') {
      addChatMessage('assistant', 'Create or load an active saved tournament before applying bracket results.')
      return
    }
    if (tournamentPersistPending) return

    const roundMatches = Array.isArray(tournament.bracket?.[roundType]) ? tournament.bracket[roundType] : []
    const localIdx = roundType === 'finals'
      ? 0
      : roundMatches.findIndex(m => m.id === matchId)
    const match = roundType === 'finals' ? roundMatches[0] : roundMatches[localIdx]
    if (!match || match.winner) return

    const winner = playerId === match.player1?.id ? match.player1 : match.player2
    const loser = winner?.id === match.player1?.id ? match.player2 : match.player1
    const matchIndex = computeMatchIndex(roundType, Math.max(0, localIdx))
    if (!winner?.name || matchIndex == null) {
      setTournamentSaveWarning('Sam could not map that bracket click to the saved tournament file.')
      return
    }

    setTournamentSaveWarning('')
    setTournamentPersistPending(true)
    setAiStatus('Saving tournament result...')

    try {
      const payload = {
        tournament_id: tournament.id,
        match_index: matchIndex,
        winner_player: winner.name
      }
      await previewTournamentReport(payload)
      const result = await applyTournamentReport(payload)
      if (result?.backup_path) {
        setLastBackup(result.backup_path)
      }

      const serverData = result?.tournament || await getTournament(tournament.id)
      applyBackendTournament(serverData, { silent: true })
      await refreshTournamentLists()

      const roundLabels = { round1: 'Round 2', round2: 'the Quarterfinals', quarterfinals: 'the Semifinals', semifinals: 'the Finals', finals: 'the Championship' }
      if (serverData.status === 'completed') {
        const finalWinner = typeof serverData.winner === 'string'
          ? serverData.winner
          : serverData.winner?.name || winner.name
        const champMsg = `And the champion is ${finalWinner}! What a tournament!`
        addChatMessage('assistant', champMsg)
        speakAsSam(champMsg).catch(() => { })
      } else {
        const nextLabel = roundLabels[roundType] || 'the next round'
        const advanceMsg = `${winner.name} takes it over ${loser?.name || 'their opponent'}! They advance to ${nextLabel}.`
        addChatMessage('assistant', advanceMsg)
        speakAsSam(advanceMsg).catch(() => { })
      }
      setAiStatus('AI Ready')
    } catch (err) {
      console.warn('[ScoreKeeper] Tournament report apply failed:', err)
      try {
        const serverData = await getTournament(tournament.id)
        applyBackendTournament(serverData, { silent: true })
      } catch { /* leave the current persisted UI snapshot in place */ }
      setTournamentSaveWarning(TOURNAMENT_SAVE_FAILURE_MESSAGE)
      addChatMessage('assistant', TOURNAMENT_SAVE_FAILURE_MESSAGE)
      setAiStatus('Tournament save failed')
    } finally {
      setTournamentPersistPending(false)
    }
  }, [tournament, tournamentPersistPending, computeMatchIndex, previewTournamentReport, applyTournamentReport, getTournament, addChatMessage, applyBackendTournament, refreshTournamentLists])

  const createCustomBracket = useCallback(async () => {
    const currentNames = playerNames[selectedPlayerCount]

    try {
      const payload = {
        name: tournament.name || `Tournament (${selectedPlayerCount} Players)`,
        game: 'General',
        player_count: selectedPlayerCount,
        players: currentNames.slice(0, selectedPlayerCount)
      }
      await previewTournamentCreate(payload)
      const result = await applyTournamentCreate(payload)

      if (result?.tournament && applyBackendTournament(result.tournament, { silent: true })) {
        setTournamentSaveWarning('')
        setTournamentList(prev => {
          const existing = Array.isArray(prev) ? prev.filter(item => item.id !== result.tournament.id) : []
          return [
            {
              id: result.tournament.id,
              name: result.tournament.name,
              status: result.tournament.status,
              player_count: result.tournament.player_count,
              created_at: result.tournament.created_at,
              path: '--'
            },
            ...existing
          ]
        })
        if (result?.backup_path) {
          setLastBackup(result.backup_path)
        }
        addChatMessage('assistant', `Created ${selectedPlayerCount} player tournament! (ID: ${result.tournament.id})`)
      } else {
        setTournamentSaveWarning('Tournament create did not return a saved bracket.')
        addChatMessage('assistant', 'Tournament create did not return a persisted bracket. Result was not started.')
      }
    } catch (err) {
      setTournamentSaveWarning('Tournament was not saved. Check the local ScoreKeeper service before continuing.')
      setTournament({
        id: null,
        name: `Tournament (${selectedPlayerCount} Players)`,
        status: 'setup',
        players: currentNames.slice(0, selectedPlayerCount),
        bracket: generateBracket(selectedPlayerCount, currentNames),
        currentRound: roundKeyFor(selectedPlayerCount, 1),
        winner: null,
        createdAt: new Date()
      })

      setPlayerNames(prev => ({
        ...prev,
        [selectedPlayerCount]: currentNames.slice(0, selectedPlayerCount)
      }))

      addChatMessage('assistant', `Tournament was not started because local persistence failed: ${err?.message || 'backend unavailable'}`)
    }
  }, [selectedPlayerCount, playerNames, generateBracket, addChatMessage, tournament.name, applyBackendTournament])

  const archiveCurrentTournament = useCallback(async () => {
    if (!tournament?.id) {
      setTournamentSaveWarning('No saved tournament is loaded to archive.')
      return
    }
    if (tournament.status !== 'completed') {
      setTournamentSaveWarning('Only completed local tournaments can be archived from Sam.')
      addChatMessage('assistant', 'Finish the bracket before archiving this tournament.')
      return
    }

    setTournamentSaveWarning('')
    setTournamentPersistPending(true)
    setAiStatus('Archiving tournament...')
    try {
      const result = await archiveTournament(tournament.id)
      if (result?.backup_path) {
        setLastBackup(result.backup_path)
      }
      if (result?.tournament) {
        applyBackendTournament(result.tournament, { silent: true })
      } else {
        const serverData = await getTournament(tournament.id)
        applyBackendTournament(serverData, { silent: true })
      }
      await refreshTournamentLists()
      addChatMessage('assistant', `Archived tournament: ${tournament.name}`)
      setAiStatus('AI Ready')
    } catch (err) {
      setTournamentSaveWarning(`Tournament archive failed: ${err?.message || err?.detail || 'backend unavailable'}`)
      addChatMessage('assistant', 'Tournament archive failed. The local tournament file was not changed.')
      setAiStatus('Tournament archive failed')
    } finally {
      setTournamentPersistPending(false)
    }
  }, [tournament, addChatMessage, applyBackendTournament, getTournament, refreshTournamentLists])

  // Derive current match info for status bar
  const currentMatchInfo = useMemo(() => {
    if (!tournament.bracket || tournament.status !== 'active') return null
    const roundKey = tournament.currentRound
    const roundMatches = tournament.bracket[roundKey]
    if (!Array.isArray(roundMatches)) return null
    const pendingMatch = roundMatches.find(m => !m.winner)
    const completedCount = roundMatches.filter(m => m.winner).length
    const totalCount = roundMatches.length
    const roundLabels = { round1: 'Round 1', round2: 'Round 2', quarterfinals: 'Quarterfinals', semifinals: 'Semifinals', finals: 'Finals' }
    return {
      roundLabel: roundLabels[roundKey] || roundKey,
      matchNumber: completedCount + 1,
      totalMatches: totalCount,
      player1: pendingMatch?.player1?.name || 'TBD',
      player2: pendingMatch?.player2?.name || 'TBD',
      allComplete: completedCount === totalCount
    }
  }, [tournament.bracket, tournament.currentRound, tournament.status])

  const savedTournamentList = useMemo(
    () => (Array.isArray(tournamentList) ? tournamentList.filter(item => item?.status !== 'archived') : []),
    [tournamentList]
  )

  const resetTournamentLocally = useCallback(() => {
    const resetPlayers = playerNames[selectedPlayerCount].slice(0, selectedPlayerCount)
    setTournament({
      id: null,
      name: `Tournament (${selectedPlayerCount} Players)`,
      status: 'setup',
      players: resetPlayers,
      bracket: generateBracket(selectedPlayerCount, resetPlayers),
      currentRound: roundKeyFor(selectedPlayerCount, 1),
      winner: null,
      createdAt: null
    })
  }, [selectedPlayerCount, playerNames, generateBracket])

  const confirmPendingSamAction = useCallback(async (intent) => {
    if (!isSamConfirmableAction(intent)) return

    setIsProcessing(true)
    setAiStatus('Applying confirmed action...')
    try {
      if (intent.type === 'create_tournament') {
        await createCustomBracket()
      } else if (intent.type === 'reset_tournament') {
        resetTournamentLocally()
        addChatMessage('assistant', 'Tournament reset confirmed. Ready to create a new tournament.')
      } else if (intent.type === 'undo_scorekeeper') {
        if (lastBackup) {
          await undoLast()
        } else {
          addChatMessage('assistant', 'No backup is available to undo.')
        }
      } else if (intent.type === 'restore_scorekeeper') {
        await restoreFromBackup()
      } else {
        addChatMessage('assistant', 'That action is not available from Sam chat. Use the visible ScoreKeeper controls.')
      }
    } finally {
      setPendingSamActionIntent(null)
      setAiStatus('AI Ready')
      setIsProcessing(false)
    }
  }, [addChatMessage, createCustomBracket, lastBackup, resetTournamentLocally, restoreFromBackup, undoLast])

  return {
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
    advancePlayer,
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
  }
}

export default useTournament
