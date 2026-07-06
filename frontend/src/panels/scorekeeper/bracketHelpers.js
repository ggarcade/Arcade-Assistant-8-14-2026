export const PLAYER_COUNTS = [4, 8, 16, 32]

export const ROUND_KEY_MAP = {
  4: ['semifinals', 'finals'],
  8: ['quarterfinals', 'semifinals', 'finals'],
  16: ['round1', 'quarterfinals', 'semifinals', 'finals'],
  32: ['round1', 'round2', 'quarterfinals', 'semifinals', 'finals']
}

export function roundKeyFor(playerCount, roundNumber) {
  const keys = ROUND_KEY_MAP[playerCount]
  if (!keys) return `round${roundNumber}`
  return keys[roundNumber - 1] || `round${roundNumber}`
}

export function createPlayerObject(name, fallbackId) {
  if (!name || name === 'TBD') {
    return { id: `${fallbackId}-tbd`, name: 'TBD' }
  }
  return { id: `${fallbackId}-${encodeURIComponent(name)}`, name }
}

export function inferPlayerCount(data) {
  if (data?.player_count && PLAYER_COUNTS.includes(data.player_count)) {
    return data.player_count
  }
  const matches = Array.isArray(data?.matches) ? data.matches.length : 0
  if (matches > 0) {
    const candidate = matches + 1
    if (PLAYER_COUNTS.includes(candidate)) return candidate
    const pow = Math.pow(2, Math.ceil(Math.log2(candidate)))
    if (PLAYER_COUNTS.includes(pow)) return pow
  }
  return 8
}

export function deriveCurrentRound(matches, playerCount) {
  const keys = ROUND_KEY_MAP[playerCount] || []
  if (!Array.isArray(matches) || matches.length === 0) {
    return keys[0] || 'round1'
  }

  const roundProgress = new Map()
  matches.forEach((match) => {
    const key = roundKeyFor(playerCount, match.round || 1)
    if (!roundProgress.has(key)) {
      roundProgress.set(key, { total: 0, completed: 0 })
    }
    const info = roundProgress.get(key)
    info.total += 1
    if (match.status === 'completed' || (match.winner && match.winner !== 'TBD')) {
      info.completed += 1
    }
  })

  for (const key of keys) {
    const info = roundProgress.get(key)
    if (!info) return key
    if (info.completed < info.total) return key
  }

  return keys[keys.length - 1] || 'finals'
}

export function extractPlayersFromMatches(matches, playerCount) {
  const firstRound = Array.isArray(matches)
    ? matches.filter(match => (match.round || 1) === 1).sort((a, b) => (a.match_index ?? 0) - (b.match_index ?? 0))
    : []
  const names = []

  firstRound.forEach(match => {
    const p1 = match.player1 && match.player1 !== 'TBD' ? match.player1 : `Player ${names.length + 1}`
    const p2 = match.player2 && match.player2 !== 'TBD' ? match.player2 : `Player ${names.length + 2}`
    names.push(p1)
    names.push(p2)
  })

  while (names.length < playerCount) {
    names.push(`Player ${names.length + 1}`)
  }

  return names.slice(0, playerCount)
}

export function buildBracketFromMatches(matches, playerCount) {
  if (!Array.isArray(matches) || matches.length === 0) return null

  const grouped = {}
  matches.forEach(match => {
    const key = roundKeyFor(playerCount, match.round || 1)
    if (!grouped[key]) grouped[key] = []
    grouped[key].push(match)
  })

  Object.keys(grouped).forEach(key => {
    grouped[key].sort((a, b) => (a.match_index ?? 0) - (b.match_index ?? 0))
  })

  const bracket = {}
  Object.entries(grouped).forEach(([key, list]) => {
    bracket[key] = list.map(match => {
      const baseId = `${key}-${match.match_index ?? 0}`
      const player1 = createPlayerObject(match.player1, `${baseId}-p1`)
      const player2 = createPlayerObject(match.player2, `${baseId}-p2`)
      let winner = null
      if (match.winner) {
        if (player1.name === match.winner) {
          winner = player1
        } else if (player2.name === match.winner) {
          winner = player2
        } else {
          winner = createPlayerObject(match.winner, `${baseId}-winner`)
        }
      }
      return {
        id: `${baseId}`,
        matchIndex: match.match_index ?? 0,
        player1,
        player2,
        winner,
        status: match.status || (winner ? 'completed' : 'pending')
      }
    })
  })

  return bracket
}

export function buildLocalBracket(playerCount, names) {
  const players = names.slice(0, playerCount).map((name, index) => ({
    id: index + 1,
    name: name || `Player ${index + 1}`,
    active: true
  }))

  let bracket = {}

  if (playerCount === 4) {
    bracket = {
      semifinals: [
        { id: 's1', player1: players[0], player2: players[1], winner: null },
        { id: 's2', player1: players[2], player2: players[3], winner: null }
      ],
      finals: [
        { id: 'f1', player1: { name: 'TBD' }, player2: { name: 'TBD' }, winner: null }
      ]
    }
  } else if (playerCount === 8) {
    bracket = {
      quarterfinals: [
        { id: 'q1', player1: players[0], player2: players[1], winner: null },
        { id: 'q2', player1: players[2], player2: players[3], winner: null },
        { id: 'q3', player1: players[4], player2: players[5], winner: null },
        { id: 'q4', player1: players[6], player2: players[7], winner: null }
      ],
      semifinals: [
        { id: 's1', player1: { name: 'TBD' }, player2: { name: 'TBD' }, winner: null },
        { id: 's2', player1: { name: 'TBD' }, player2: { name: 'TBD' }, winner: null }
      ],
      finals: [
        { id: 'f1', player1: { name: 'TBD' }, player2: { name: 'TBD' }, winner: null }
      ]
    }
  } else if (playerCount === 16) {
    const round1 = []
    for (let i = 0; i < 16; i += 2) {
      round1.push({
        id: `r1-${Math.floor(i / 2)}`,
        player1: players[i],
        player2: players[i + 1],
        winner: null
      })
    }

    bracket = {
      round1: round1,
      quarterfinals: Array.from({ length: 4 }, (_, i) => ({
        id: `q${i + 1}`,
        player1: { name: 'TBD' },
        player2: { name: 'TBD' },
        winner: null
      })),
      semifinals: [
        { id: 's1', player1: { name: 'TBD' }, player2: { name: 'TBD' }, winner: null },
        { id: 's2', player1: { name: 'TBD' }, player2: { name: 'TBD' }, winner: null }
      ],
      finals: [
        { id: 'f1', player1: { name: 'TBD' }, player2: { name: 'TBD' }, winner: null }
      ]
    }
  } else if (playerCount === 32) {
    const round1 = []
    for (let i = 0; i < 32; i += 2) {
      round1.push({
        id: `r1-${Math.floor(i / 2)}`,
        player1: players[i],
        player2: players[i + 1],
        winner: null
      })
    }

    bracket = {
      round1: round1,
      round2: Array.from({ length: 8 }, (_, i) => ({
        id: `r2-${i}`,
        player1: { name: 'TBD' },
        player2: { name: 'TBD' },
        winner: null
      })),
      quarterfinals: Array.from({ length: 4 }, (_, i) => ({
        id: `q${i + 1}`,
        player1: { name: 'TBD' },
        player2: { name: 'TBD' },
        winner: null
      })),
      semifinals: [
        { id: 's1', player1: { name: 'TBD' }, player2: { name: 'TBD' }, winner: null },
        { id: 's2', player1: { name: 'TBD' }, player2: { name: 'TBD' }, winner: null }
      ],
      finals: [
        { id: 'f1', player1: { name: 'TBD' }, player2: { name: 'TBD' }, winner: null }
      ]
    }
  }

  return bracket
}

export function normalizePlayerToken(value) {
  return String(value || '')
    .toLowerCase()
    .replace(/[^a-z0-9]+/g, ' ')
    .trim()
}

export function playerNameIsReady(name) {
  const normalized = normalizePlayerToken(name)
  return Boolean(normalized && normalized !== 'tbd')
}

export function extractScoreText(message) {
  const match = String(message || '').match(/\b(\d+)\s*(?:-|to)\s*(\d+)\b/i)
  return match ? `${match[1]}-${match[2]}` : null
}
